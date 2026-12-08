import os
import shutil
import subprocess
import signal
import sys
import json
import re
import hashlib
import hmac
import secrets
import requests
import time
from datetime import datetime
from urllib.parse import urlparse, parse_qs, parse_qsl
from playwright.sync_api import sync_playwright

from utils.task_lock import TaskLock
from utils.task_progress import (
    atomic_write_json,
    empty_progress,
    fingerprint_matches,
    load_progress,
    mark_done,
    progress_path,
    reset_from,
    save_progress,
    source_identity,
    stage_done,
)


TIMESTAMP_LINE_RE = re.compile(r"^\[\d{2}:\d{2}:\d{2},\d{3}\]\s+\S")


# ===== SEEKIN SIGN (port tu bundle JS cua seekin.ai) =====
SEEKIN_API = "https://download.seekin.ai/ikool/media/download"
SEEKIN_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
_SK_RE = [81, 126, 91, 189, 251, 6, 125, 91, 232, 23, 172, 71, 137, 207,
          234, 102, 104, 193, 132, 209, 111, 228, 140]
_SK_XA = [55, 66, 156]
_SK_CHECK = 54


def _seekin_base_key():
    key, total = bytearray(), 0
    for i, r in enumerate(_SK_RE):
        b = (r ^ _SK_XA[i % 3] ^ ((i * 31 + 85) & 255)) & 255
        key.append(b)
        total = (total + b) % 251
    if total != _SK_CHECK:
        raise RuntimeError("seekin sign: key init sai")
    return bytes(key)


_SEEKIN_KEY = _seekin_base_key()


def seekin_sign_headers(method, url, body=b"", lang="en", ts=None, nonce=None):
    """Tao 4 header Lang/Timestamp/Nonce/Sign giong het frontend seekin."""
    ts = int(ts if ts is not None else time.time() * 1000)
    nonce = nonce or secrets.token_hex(16)
    u = urlparse(url)
    pairs = sorted(parse_qsl(u.query, keep_blank_values=True), key=lambda kv: kv[0])
    query = "&".join(f"{k}={v}" for k, v in pairs)
    body_hash = hashlib.sha256(body).hexdigest() if body else ""
    msg = "\n".join([method.upper(), u.path, query, body_hash, str(ts), nonce, lang])
    dyn_key = hmac.new(_SEEKIN_KEY, f"v2|{ts // 10000}".encode(), hashlib.sha256).digest()
    sign = hmac.new(dyn_key, msg.encode("utf-8"), hashlib.sha256).hexdigest()
    return {"Lang": lang, "Timestamp": str(ts), "Nonce": nonce, "Sign": sign}


class MainController:
    def __init__(self):
        self.children = []
        signal.signal(signal.SIGINT, self._terminate_all_children)
        signal.signal(signal.SIGTERM, self._terminate_all_children)

        try:
            from TokenManager import TokenManager
            self.TM = TokenManager()
        except ImportError:
            self.TM = None

        self.BaseDir = os.path.dirname(os.path.abspath(__file__))
        self.OutputDir = os.path.join(self.BaseDir, "final_output")
        os.makedirs(self.OutputDir, exist_ok=True)

    def terminate_children(self):
        """Kill các process con đang chạy (dùng khi đóng app hoặc nhận signal)."""
        for proc in list(self.children):
            if proc.poll() is None:
                try:
                    if sys.platform == "win32":
                        subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
                    else:
                        pgid = os.getpgid(proc.pid)
                        os.killpg(pgid, signal.SIGKILL)
                except Exception:
                    pass
        self.children.clear()

    def _terminate_all_children(self, signum=None, frame=None):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        print("\n[HETHONG] Dung tat ca tien trinh...")
        self.terminate_children()
        print("[HETHONG] Da quet sach. Thoat.")
        os._exit(1)

    def _run_process(self, command):
        kwargs = {}
        if sys.platform != "win32":
            kwargs.update(preexec_fn=os.setsid)
        if command[0] == "python":
            command.insert(1, "-u")
        proc = subprocess.Popen(command, **kwargs)
        self.children.append(proc)
        try:
            return_code = proc.wait()
        finally:
            if proc in self.children:
                self.children.remove(proc)
        if return_code != 0:
            raise subprocess.CalledProcessError(return_code, command)
        return return_code

    def _run_shared_stt(self, input_path, output_path, device, language, model_size, num_workers):
        """Chạy STT trong process chính để các thread dùng chung một WhisperModel."""
        from stt import process_video

        success = process_video(
            input_path,
            output_path,
            device=device,
            language=language,
            model_size=model_size,
            num_workers=num_workers,
        )
        if not success:
            raise RuntimeError(f"Whisper STT thất bại: {input_path}")

    # === J2DOWNLOAD ===
    def _get_j2download_site(self, url):
        """Xac dinh site j2download dua tren loai URL"""
        if "douyin.com" in url or "tiktok.com" in url:
            return "https://j2download.com"
        elif "facebook.com" in url or "fb.watch" in url or "fb.com" in url:
            return "https://j2download.com/facebook"
        elif "youtube.com" in url or "youtu.be" in url:
            return "https://j2download.com/youtube"
        else:
            return "https://j2download.com"

    # --- Helper cho j2download ---
    @staticmethod
    def _is_youtube_url(url):
        return "youtube.com" in url or "youtu.be" in url

    @staticmethod
    def _collect_urls(obj, key=""):
        """Duyet de quy JSON/chuoi, tra ve danh sach (ten_khoa, url)."""
        found = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                found += MainController._collect_urls(v, str(k))
        elif isinstance(obj, list):
            for v in obj:
                found += MainController._collect_urls(v, key)
        elif isinstance(obj, str):
            for u in re.findall(r"https?://[^\s\"'\\<>]+", obj):
                found.append((key, u))
        return found

    def _resolve_j2_stream(self, resp, stream_url):
        """j2 (YouTube) tra ve text/event-stream: doc su kien den het, lay link file that."""
        resp.encoding = "utf-8"
        raw_lines, candidates = [], []
        printed = 0
        for raw in resp.iter_lines(decode_unicode=True):
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            line = (raw or "").strip()
            if not line:
                continue
            raw_lines.append(line)
            if printed < 40:
                print(f"      SSE: {line[:200]}")
                printed += 1
                if printed == 40:
                    print("      SSE: ... (an bot cac dong tiep theo)")
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            try:
                obj = json.loads(payload)
            except ValueError:
                obj = payload
            if isinstance(obj, dict):
                status = str(obj.get("status", "")).lower()
                if obj.get("error") or status in ("error", "failed"):
                    raise RuntimeError(f"j2 bao loi trong luong su kien: {str(obj)[:400]}")
            for k, u in self._collect_urls(obj):
                if u == stream_url or u.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                    continue
                candidates.append((k, u))

        print(f"   Luong su kien: {len(raw_lines)} dong, {len(candidates)} link ung vien")
        if not candidates:
            tail = "\n".join(raw_lines[-8:])[:1500]
            raise RuntimeError(f"Khong tim thay link file trong luong su kien. 8 dong cuoi:\n{tail}")

        good = [u for k, u in candidates if re.search(r"download|file|url|link|result", k, re.I)]
        return (good or [u for _, u in candidates])[-1]

    @staticmethod
    def _j2_height(media):
        found = re.search(r"(\d{3,4})\s*p", str(media.get("quality", "")), re.I)
        return int(found.group(1)) if found else 0

    def _pick_j2_media(self, medias, url):
        """Chon 1 ban video. YouTube: cao nhat <= 1080p. Site khac: giu logic cu."""
        videos = [m for m in medias if m.get("type") == "video" and m.get("url")]
        if self._is_youtube_url(url):
            ok = [m for m in videos if 0 < self._j2_height(m) <= 1080]
            if ok:
                return max(ok, key=self._j2_height)
            return videos[0] if videos else None
        # Douyin / TikTok / Facebook: giu nguyen logic cu
        return (next((m for m in medias if m.get("quality") == "HD No Watermark"),
                     next((m for m in medias if m.get("quality") == "No Watermark"),
                          next((m for m in medias if m.get("type") == "video"), None))))

    def _fetch_j2_file(self, video_url, output_path, headers=None):
        """Tai file tu link j2. Neu link la event-stream thi doc luong de lay link file that."""
        file_url = video_url
        for _ in range(2):
            with requests.get(file_url, stream=True, timeout=(15, 300), headers=headers) as response:
                ctype = response.headers.get("Content-Type", "")
                print(f"   Tai: HTTP {response.status_code} | type={ctype} | size={response.headers.get('Content-Length', '?')}")
                response.raise_for_status()

                if "event-stream" in ctype:
                    print("   j2 dang xu ly video, cho link file that...")
                    file_url = self._resolve_j2_stream(response, file_url)
                    print(f"   Link file that: {file_url[:120]}")
                    continue

                if "text/html" in ctype:
                    raise RuntimeError(f"Link tra ve trang web, khong phai video: {response.text[:300]!r}")

                with open(output_path, "wb") as output_file:
                    for chunk in response.iter_content(chunk_size=1024 * 256):
                        output_file.write(chunk)
                size = os.path.getsize(output_path)
                print(f"   Tai xong: {size / 1048576:.1f} MB")
                if size < 8192:
                    with open(output_path, "r", encoding="utf-8", errors="replace") as fh:
                        print(f"   File rat nho, noi dung: {fh.read(600)!r}")
                return
        raise RuntimeError("j2 tra ve event-stream 2 lan lien tiep, khong lay duoc file")

    # So lan thu lai khi tai qua j2. YouTube: 0 = thu lai vo han cho den khi tai duoc.
    J2_YT_MAX_ATTEMPTS = 10      # YouTube: so lan thu toi da (0 = vo han)
    J2_OTHER_MAX_ATTEMPTS = 10   # Douyin/TikTok/Facebook: so lan thu toi da (0 = vo han)
    J2_RETRY_DELAY = 2  # giay nghi giua cac lan thu
    SEEKIN_MAX_ATTEMPTS = 10  # seekin.ai (fallback): so lan thu toi da
    # YouTube qua seekin: cac ban 720p/480p... la video-only (khong co tieng). True = tai video-only +
    # audio roi ghep bang ffmpeg (net hon, nang hon); False = chi dung ban co san tieng (360p).
    SEEKIN_MERGE_HD = True
    # itag YouTube la file da co ca hinh va tieng
    SEEKIN_MUXED_ITAGS = frozenset({"18", "22", "37", "38", "43", "44", "45", "46", "59", "78"})

    def _download_via_j2download(self, url, output_path, j2_site):
        """Tai video tu j2download bang Playwright (YouTube: j2 tra event-stream)."""
        is_yt = self._is_youtube_url(url)
        max_attempts = self.J2_YT_MAX_ATTEMPTS if is_yt else self.J2_OTHER_MAX_ATTEMPTS
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": j2_site,
        } if is_yt else None

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                    )
                    page = context.new_page()
                    attempt = 0
                    while max_attempts == 0 or attempt < max_attempts:
                        attempt += 1
                        label = f"lan {attempt}" if max_attempts == 0 else f"lan {attempt}/{max_attempts}"
                        step = "mo trang j2"
                        try:
                            page.goto(j2_site, wait_until="networkidle")
                            step = "nhap link"
                            page.fill('input[id="url"]', url)
                            page.wait_for_timeout(500)
                            step = "lay /api/autolink"
                            with page.expect_response("**/api/autolink", timeout=15000) as response_info:
                                page.click('button[type="submit"]')
                            video_data = response_info.value.json()
                            if video_data.get("error"):
                                print(f"J2 bao loi ({j2_site}, {label}): {video_data.get('error')}")
                                time.sleep(self.J2_RETRY_DELAY)
                                continue

                            medias = video_data.get("medias", [])
                            if attempt == 1:
                                print("   J2 tra ve: " + ", ".join(
                                    f"{m.get('type')}/{m.get('quality')}" for m in medias))
                            target = self._pick_j2_media(medias, url)
                            if not target:
                                print(f"J2 khong co ban video phu hop ({label})")
                                time.sleep(self.J2_RETRY_DELAY)
                                continue

                            print(f"   Chon: {target.get('quality')}")
                            step = "tai file"
                            self._fetch_j2_file(target["url"], output_path, headers)
                            if os.path.exists(output_path):
                                return True
                        except Exception as e:
                            print(f"J2 loi o buoc [{step}] ({j2_site}, {label}): {type(e).__name__}: {e}")
                        time.sleep(self.J2_RETRY_DELAY)
                finally:
                    browser.close()
        except Exception as e:
            print(f"Loi J2 Playwright: {type(e).__name__}: {e}")
        return False

    # === SEEKIN.AI (FALLBACK khi j2download that bai het so lan thu) ===
    # --- Helper cho seekin ---
    @staticmethod
    def _seekin_media_height(media):
        """Doan chieu cao (px) tu nhan chat luong; None neu khong doan duoc."""
        label = " ".join(str(media.get(k) or "") for k in
                         ("format", "quality", "label", "resolution", "name")).lower()
        m = re.search(r"\b(8k|4k|2k)\b", label)
        if m:
            return {"8k": 4320, "4k": 2160, "2k": 1440}[m.group(1)]
        m = re.search(r"(\d{3,4})\s*p\b", label)
        if m:
            return int(m.group(1))
        m = re.search(r"\d{3,4}\s*[x\u00d7]\s*(\d{3,4})", label)
        if m:
            return int(m.group(1))
        return None

    @staticmethod
    def _seekin_media_kind(media):
        """'audio' | 'video_only' (YouTube DASH, khong co tieng) | 'video' (da co tieng)."""
        url = str(media.get("url") or "")
        fmt = " ".join(str(media.get(k) or "") for k in ("type", "format", "ext", "extension")).lower()
        q = parse_qs(urlparse(url).query)
        mime = (q.get("mime") or [""])[0].lower()
        if mime.startswith("audio") or any(x in fmt for x in ("audio", "mp3", "m4a", "wav", "opus")):
            return "audio"
        if "googlevideo.com" in url:
            itag = (q.get("itag") or [""])[0]
            ratebypass = (q.get("ratebypass") or [""])[0]
            if itag and itag not in MainController.SEEKIN_MUXED_ITAGS and ratebypass != "yes":
                return "video_only"
        return "video"

    def _seekin_build_plans(self, medias):
        """Tra ve [(nhan, video_media, audio_media | None)] theo thu tu uu tien thu tai.
        Bo qua ban 'locked'. Uu tien <=720p (goi mien phi). Khong bao gio dung video-only don le
        (se mat tieng, STT va tron audio se hong)."""
        videos, only, audios, seen = [], [], [], set()
        for m in medias or []:
            if not isinstance(m, dict) or not m.get("url") or m.get("locked") or m["url"] in seen:
                continue
            seen.add(m["url"])
            kind = self._seekin_media_kind(m)
            (audios if kind == "audio" else only if kind == "video_only" else videos).append(m)

        def rank(m):
            h = self._seekin_media_height(m)
            if h is None:
                return (2, 0)
            return (0, -h) if h <= 720 else (1, h)

        videos.sort(key=rank)
        only.sort(key=rank)
        audios.sort(key=lambda m: -(m.get("fileSize") or 0))

        plans = []
        if self.SEEKIN_MERGE_HD and only and audios and shutil.which("ffmpeg"):
            h_only = self._seekin_media_height(only[0]) or 0
            h_mux = (self._seekin_media_height(videos[0]) or 0) if videos else -1
            if h_only > h_mux:
                plans.append((f"{only[0].get('quality') or h_only} ghep video+audio",
                              only[0], audios[0]))
        for m in videos:
            plans.append((str(m.get("quality") or m.get("format") or "?"), m, None))
        return plans

    def _seekin_fetch_file(self, url, path, headers, size=None):
        """Tai file. Uu tien tai tung doan Range 8MB (tranh googlevideo han che toc do);
        loi thi tai mot mach. Tra ve True neu file co noi dung."""
        def _rm():
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

        try:
            chunk = 8 * 1024 * 1024
            total = int(size) if size else None
            pos, last_print = 0, 0
            with open(path, "wb") as f:
                while total is None or pos < total:
                    end = pos + chunk - 1
                    if total:
                        end = min(end, total - 1)
                    h = dict(headers)
                    h["Range"] = f"bytes={pos}-{end}"
                    with requests.get(url, headers=h, stream=True, timeout=(15, 120)) as r:
                        if r.status_code == 416 and pos > 0:
                            break
                        r.raise_for_status()
                        if r.status_code != 206:
                            raise RuntimeError(f"Server khong ho tro Range (HTTP {r.status_code})")
                        found = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range") or "")
                        if found:
                            total = int(found.group(1))
                        got = 0
                        for part in r.iter_content(chunk_size=1 << 16):
                            if part:
                                f.write(part)
                                got += len(part)
                        if got == 0:
                            raise RuntimeError("Doan tai ve rong")
                        pos += got
                    if pos - last_print >= 64 * 1024 * 1024:
                        last_print = pos
                        print(f"   ... da tai {pos / 1048576:.0f}"
                              f"{'/%.0f' % (total / 1048576) if total else ''} MB")
            if pos > 0:
                return True
        except Exception as e:
            print(f"   Tai theo doan loi ({type(e).__name__}: {e}) -> thu tai mot mach")
        _rm()
        with requests.get(url, headers=headers, stream=True, timeout=(15, 300)) as r:
            r.raise_for_status()
            if "text/html" in (r.headers.get("content-type") or "").lower():
                raise RuntimeError("Link tra ve trang web, khong phai video")
            with open(path, "wb") as f:
                for part in r.iter_content(chunk_size=1 << 18):
                    if part:
                        f.write(part)
        return os.path.exists(path) and os.path.getsize(path) > 0

    def _seekin_fetch_plan(self, vmedia, amedia, output_path, headers):
        """Thuc hien 1 phuong an: tai thang (co san tieng) hoac tai video + audio roi ghep ffmpeg."""
        v_tmp, a_tmp = output_path + ".v.tmp", output_path + ".a.tmp"

        def _rm(*paths):
            for x in paths:
                if os.path.exists(x):
                    try:
                        os.remove(x)
                    except OSError:
                        pass

        try:
            if amedia is None:
                ok = self._seekin_fetch_file(vmedia["url"], output_path, headers, vmedia.get("fileSize"))
                if not ok:
                    _rm(output_path)
                return ok
            if not (self._seekin_fetch_file(vmedia["url"], v_tmp, headers, vmedia.get("fileSize"))
                    and self._seekin_fetch_file(amedia["url"], a_tmp, headers, amedia.get("fileSize"))):
                return False
            print("   Ghep video + audio bang ffmpeg...")
            res = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", v_tmp, "-i", a_tmp,
                 "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
                 "-movflags", "+faststart", "-f", "mp4", output_path],
                capture_output=True, text=True, timeout=1800)
            if res.returncode != 0:
                print(f"   ffmpeg ghep loi: {(res.stderr or '')[-400:]}")
                _rm(output_path)
                return False
            return os.path.exists(output_path) and os.path.getsize(output_path) > 0
        except Exception as e:
            print(f"   seekin: tai loi: {type(e).__name__}: {e}")
            _rm(output_path)
            return False
        finally:
            _rm(v_tmp, a_tmp)

    # --- Goi API seekin truc tiep (co ky sign), khong dung Playwright ---
    def _seekin_request(self, method, url, body_obj=None, timeout=30):
        body = b""
        if body_obj is not None:
            body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        headers = {
            "Accept": "*/*",
            "Content-Type": "application/json",
            "Origin": "https://www.seekin.ai",
            "Referer": "https://www.seekin.ai/",
            "User-Agent": SEEKIN_UA,
        }
        headers.update(seekin_sign_headers(method, url, body, lang="en"))
        resp = requests.request(method, url, headers=headers,
                                data=body or None, timeout=timeout)
        try:
            return resp.json()
        except ValueError:
            raise RuntimeError(f"seekin HTTP {resp.status_code}: {resp.text[:200]}")

    def _seekin_fetch_medias(self, url):
        """Goi API seekin, tra ve list medias. Xu ly ca nhanh YouTube code 5023 (resolve + poll)."""
        d = self._seekin_request("POST", SEEKIN_API, {"url": url})

        if str(d.get("code")) == "5023":
            if not self._is_youtube_url(url):
                raise RuntimeError("seekin: video can xu ly lai (5023)")
            resolve = SEEKIN_API.replace("/media/download", "/youtube/download/resolve")
            r = self._seekin_request("POST", resolve, {"url": url})
            if str(r.get("code")) != "0000":
                raise RuntimeError(f"seekin resolve loi: {r.get('msg')}")
            data = r.get("data") or {}
            if data.get("medias"):
                d = r
            else:
                task_id = data.get("taskId")
                if not task_id:
                    raise RuntimeError("seekin resolve: khong co taskId")
                deadline = time.time() + 35
                while data.get("status") == "processing":
                    if time.time() > deadline:
                        raise RuntimeError("seekin resolve: het thoi gian cho")
                    time.sleep(2)
                    r = self._seekin_request("GET", f"{resolve}/{task_id}")
                    if str(r.get("code")) != "0000" or not r.get("data"):
                        raise RuntimeError(f"seekin poll loi: {r.get('msg')}")
                    data = r["data"]
                d = data.get("result")
                if not d or str(d.get("code")) != "0000":
                    raise RuntimeError(f"seekin resolve that bai: {(d or {}).get('msg')}")

        if str(d.get("code")) != "0000":
            raise RuntimeError(f"seekin loi: code={d.get('code')} msg={d.get('msg')}")
        medias = (d.get("data") or {}).get("medias") or []
        if not medias:
            raise RuntimeError("seekin: khong co medias")
        return medias

    def _download_via_seekin_api(self, url, output_path):
        """Fallback: goi thang API seekin.ai (co ky sign), khong can Playwright."""
        dl_headers = {"User-Agent": SEEKIN_UA, "Referer": "https://www.seekin.ai/"}
        for attempt in range(self.SEEKIN_MAX_ATTEMPTS):
            label = f"lan {attempt + 1}/{self.SEEKIN_MAX_ATTEMPTS}"
            try:
                print(f"Goi API seekin ({label})...")
                medias = self._seekin_fetch_medias(url)
                plans = self._seekin_build_plans(medias)
                if not plans:
                    print(f"seekin: khong co ban tai phu hop ({label}), co {len(medias)} media.")
                    time.sleep(self.J2_RETRY_DELAY)
                    continue
                for tag, vmedia, amedia in plans:
                    print(f"   seekin chon: {tag}")
                    if self._seekin_fetch_plan(vmedia, amedia, output_path, dl_headers):
                        return True
                    print(f"   seekin: ban {tag} that bai, thu ban khac...")
            except Exception as e:
                print(f"Loi seekin API ({label}): {type(e).__name__}: {e}")
            time.sleep(self.J2_RETRY_DELAY)
        return False

    def _download_seekin(self, url, output_path):
        """Tai video bang API seekin.ai (goi truc tiep, co ky sign)."""
        return self._download_via_seekin_api(url, output_path)

    def DownloadVideo(self, url, output_path):
        print(f"Dang tai video tu: {url}")
        # Tải vào file tạm; chỉ thay file chính khi video đã đọc được.
        tmp_path = output_path + ".part.mp4"

        def _clean_tmp():
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        _clean_tmp()

        # 1) j2download (toi da J2_*_MAX_ATTEMPTS lan)
        j2_site = self._get_j2download_site(url)
        ok = self._download_via_j2download(url, tmp_path, j2_site)
        if ok and self._video_ready(tmp_path):
            os.replace(tmp_path, output_path)
            return True
        _clean_tmp()

        # 2) Fallback: seekin.ai (toi da SEEKIN_MAX_ATTEMPTS lan)
        print("j2download that bai -> chuyen sang seekin.ai...")
        ok = self._download_seekin(url, tmp_path)
        if ok and self._video_ready(tmp_path):
            os.replace(tmp_path, output_path)
            return True
        _clean_tmp()
        return False

    def CheckGoogleToken(self):
        key_path = os.path.join(self.BaseDir, "service-account.json")
        if not os.path.exists(key_path):
            raise Exception("Thieu file 'service-account.json'.")
        return True

    @staticmethod
    def _file_ready(path, min_size=1):
        try:
            return os.path.isfile(path) and os.path.getsize(path) >= min_size
        except OSError:
            return False

    @staticmethod
    def _video_ready(path):
        """Chỉ resume video khi ffprobe đọc được và thời lượng lớn hơn 0."""
        if not MainController._file_ready(path, 1024):
            return False
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", path,
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            return float(result.stdout.strip()) > 0
        except (OSError, ValueError, subprocess.SubprocessError):
            return False

    @staticmethod
    def _text_ready(path):
        """File phụ đề/STT hợp lệ: có dòng và mọi dòng đúng [hh:mm:ss,mmm]."""
        try:
            if not MainController._file_ready(path):
                return False
            with open(path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
            return bool(lines) and all(TIMESTAMP_LINE_RE.match(line) for line in lines)
        except (OSError, UnicodeDecodeError):
            return False

    def _final_output_done(self, path, config_fp, source=None):
        """Output cuối đã xong chưa. Có meta thì phải khớp config + nguồn hiện tại."""
        if not self._video_ready(path):
            return False
        meta_path = path + ".meta.json"
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            # Output từ bản cũ chưa có meta: coi như đã xong.
            return True
        if config_fp and meta.get("config_fingerprint") != config_fp:
            return False
        old_source = meta.get("source") or {}
        if source and old_source and old_source != source:
            return False
        return True

    @staticmethod
    def _write_final_meta(path, task_id, config_fp, source):
        atomic_write_json(path + ".meta.json", {
            "version": 1,
            "task_id": task_id,
            "config_fingerprint": config_fp,
            "source": source,
            "completed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        })

    # File cần xoá khi phải làm lại một stage.
    STAGE_ARTIFACTS = {
        "stt": ["stt_raw.txt", "stt_raw.txt.part"],
        "translate": [
            "translated.txt", "translated.txt.tmp",
            "filtered.txt", "filtered.txt.tmp", "filtered.txt.progress.json",
        ],
        "filter": ["filtered.txt", "filtered.txt.tmp"],
        "preprocess": [
            "preprocessed_video.mp4", "cleaned_video.mp4", "cleaned_video.part.mp4",
        ],
        "png_overlay": ["overlayed_video.mp4", "overlayed_video.mp4.part.mp4"],
        "render": [
            "subbed_temp.mp4", "subbed_temp.mp4.part.mp4",
            "rvc_internal_result.mp4", "combined_voice_final.wav",
            "final_sub_generated.ass", "ffmpeg_filter_script.txt",
            "raw_tmp_audio", "rvc_tmp_audio",
        ],
    }

    def _delete_stage_artifacts(self, task_dir, stages):
        for stage in stages:
            for name in self.STAGE_ARTIFACTS.get(stage, []):
                path = os.path.join(task_dir, name)
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path)
                    elif os.path.exists(path):
                        os.remove(path)
                except OSError:
                    pass

    def _stage_ready(self, progress, stage, task_dir, path, validator):
        """True nếu stage đã xong và artifact còn tốt.

        Nếu progress nói xong nhưng file hỏng/mất -> reset stage + phụ thuộc.
        Nếu file tốt nhưng progress chưa kịp ghi (mất điện sau replace) -> mark done.
        """
        if stage_done(progress, stage):
            if validator(path):
                return True
            print(f"[RESUME] Stage {stage}: artifact hong/mat -> lam lai stage + phu thuoc.")
            reset = reset_from(progress, stage)
            self._delete_stage_artifacts(task_dir, reset)
            save_progress(task_dir, progress)
            return False

        if validator(path):
            mark_done(progress, stage)
            save_progress(task_dir, progress)
            print(f"[RESUME] Stage {stage}: file da xong, cap nhat progress.")
            return True
        return False

    @staticmethod
    def _reload_progress(task_dir, fallback):
        """Subprocess có thể đã cập nhật progress.json -> đọc lại trước khi ghi."""
        return load_progress(task_dir) or fallback

    def ExecuteWorkflow(self, *args, **kwargs):
        """Bọc lock theo task để 2 instance app không cùng ghi một TaskDir."""
        task_id = kwargs.get("TaskId")
        if task_id is None and len(args) > 7:
            task_id = args[7]
        if not task_id:
            return self._execute_workflow_inner(*args, **kwargs)

        lock_path = os.path.join(self.BaseDir, "Tasks", ".locks", f"task_{task_id}.lock")
        lock = TaskLock(lock_path)
        if not lock.acquire():
            print(f"[{task_id}] Task dang duoc xu ly boi tien trinh khac -> bo qua.")
            return None
        try:
            return self._execute_workflow_inner(*args, **kwargs)
        finally:
            lock.release()

    def _execute_workflow_inner(self, VideoUrl, VoiceType, RvcModel, AudioMode, BlurSub, BgmFile, MoodStyle, TaskId,
                        TransEngine="FILTER", Speed=1.0, Fps=30, F0Key=0, SttDevice="cuda", RvcDevice="cuda",
                        RvcBase="EDGE", SourceLang="zh", VoiceRate=1.5, GttsRate=1.5, DVoiceRate=1.1, EdgeRate="+25%",
                        NeutralVoiceId="vi-VN-Wavenet-C", EdgeVoiceId="vi-VN-HoaiMyNeural",
                        SttModel="small", Quality="medium", RenderDevice="auto", RvcMode="docker",
                        SubtitlePosition="duoi_giua", FontSize=32, MarginV=40,
                        BlurStartPercent=80, BlurEndPercent=95, BlurIntensity=10,
                        AspectRatio="auto", FontName="Arial",
                        FontColor="#FFFF00", OutlineColor="#000000", BackColor="#80000000",
                        SubBackground=True,
                        TikTokVoice="cutefemale",
                        Brightness=0, CutStart=0, CutEnd=0,
                        EnablePngOverlay=False, PngPath=None, PngPosX=50, PngPosY=10, PngAnchor="center",
                        PngWidthPercent=40, PngStartTime=0, PngEndTime=0, PngFullVideo=False,
                        HasSubtitle=True, SttWorkers=1, ConfigFingerprint=None):

        TaskDir = os.path.join(self.BaseDir, "Tasks", f"Task_{TaskId}")
        os.makedirs(TaskDir, exist_ok=True)

        SourceVideo = os.path.join(TaskDir, "source_video.mp4")
        OriginalVideo = os.path.join(TaskDir, "original_video.mp4")
        CleanedVideo = os.path.join(TaskDir, "cleaned_video.mp4")
        PreprocessedVideo = os.path.join(TaskDir, "preprocessed_video.mp4")
        OverlayedVideo = os.path.join(TaskDir, "overlayed_video.mp4")
        SttPath = os.path.join(TaskDir, "stt_raw.txt")
        TransPath = os.path.join(TaskDir, "translated.txt")
        FilteredPath = os.path.join(TaskDir, "filtered.txt")
        SubbedTemp = os.path.join(TaskDir, "subbed_temp.mp4")
        FinalOutput = os.path.join(self.OutputDir, f"Reup_{TaskId}.mp4")
        ProgressPath = progress_path(TaskDir)

        if os.path.exists(SourceVideo):
            source_for_fp = SourceVideo
        elif not VideoUrl.startswith(("http://", "https://")) and os.path.exists(VideoUrl):
            source_for_fp = VideoUrl
        else:
            source_for_fp = None
        source_id = source_identity(source_for_fp) if source_for_fp else {}
        config_fp = ConfigFingerprint or ""

        try:
            if self._final_output_done(FinalOutput, config_fp, source_id):
                print(f"[{TaskId}] RESUME: final output da hoan tat.")
                shutil.rmtree(TaskDir)
                return FinalOutput

            progress = load_progress(TaskDir)
            if progress is None:
                # TaskDir từ bản cũ (chưa có progress.json): KHÔNG xoá, để các
                # stage bên dưới tự nhận artifact hợp lệ qua _stage_ready().
                progress = empty_progress(TaskId, config_fp, source_id)
                save_progress(TaskDir, progress)
            elif not fingerprint_matches(progress, config_fp, source_id):
                print(f"[{TaskId}] Fingerprint thay doi -> xu ly lai task tu dau.")
                shutil.rmtree(TaskDir)
                os.makedirs(TaskDir, exist_ok=True)
                progress = empty_progress(TaskId, config_fp, source_id)
                save_progress(TaskDir, progress)

            # Có thể app đã dừng sau khi render xong nhưng trước khi move file.
            # subbed_temp hợp lệ chính là tài nguyên cuối nên không cần chạy lại
            # bất kỳ bước nào phía trước.
            if self._video_ready(SubbedTemp):
                print(f"[{TaskId}] RESUME B4: thu hoi video render da hoan tat.")
                if os.path.exists(FinalOutput):
                    os.remove(FinalOutput)
                os.replace(SubbedTemp, FinalOutput)
                self._write_final_meta(FinalOutput, TaskId, config_fp, source_id)
                if not self._video_ready(FinalOutput):
                    raise Exception("Video render da thu hoi nhung khong hop le.")
                shutil.rmtree(TaskDir)
                return FinalOutput

            # --- INPUT ---
            if self._video_ready(SourceVideo):
                print(f"[{TaskId}] RESUME INPUT: dung source_video.mp4 da co.")
            else:
                while True:
                    if os.path.exists(VideoUrl):
                        tmp_source = SourceVideo + ".part.mp4"
                        shutil.copy2(VideoUrl, tmp_source)
                        if not self._video_ready(tmp_source):
                            try:
                                os.remove(tmp_source)
                            except OSError:
                                pass
                            raise Exception("Video nguon copy khong hop le.")
                        os.replace(tmp_source, SourceVideo)
                        break
                    if VideoUrl.startswith(("http://", "https://")):
                        if self.DownloadVideo(VideoUrl, SourceVideo):
                            break
                        print(f"[{TaskId}] Tai that bai. Lap lai...")
                        continue
                    raise Exception("Duong dan video khong hop le.")
                if not self._video_ready(SourceVideo):
                    raise Exception("Video dau vao khong hop le hoac chua tai xong.")

            # Ghi lại danh tính nguồn thật (lần đầu có thể chưa có SourceVideo).
            source_id = source_identity(SourceVideo)
            progress.setdefault("fingerprint", {})["source"] = source_id
            save_progress(TaskDir, progress)

            # --- B1: STT ---
            if self._stage_ready(progress, "stt", TaskDir, SttPath, self._text_ready):
                print(f"[{TaskId}] RESUME B1: bo qua STT, da co stt_raw.txt.")
            else:
                print(f"[{TaskId}] STT (Device: {SttDevice}, Model: {SttModel}, Lang: {SourceLang})...")
                self._run_shared_stt(
                    SourceVideo,
                    SttPath,
                    device=SttDevice,
                    language=SourceLang,
                    model_size=SttModel,
                    num_workers=SttWorkers,
                )
                if not self._text_ready(SttPath):
                    raise Exception("STT khong tao duoc stt_raw.txt hop le.")
                with open(SttPath, "r", encoding="utf-8") as f:
                    line_count = sum(1 for line in f if line.strip())
                mark_done(progress, "stt", file="stt_raw.txt", lines=line_count)
                save_progress(TaskDir, progress)

            # --- B2: Dich & Filter ---
            if TransEngine == "GEMINI":
                if self._stage_ready(progress, "translate", TaskDir, FilteredPath, self._text_ready):
                    print(f"[{TaskId}] RESUME B2: bo qua Gemini + Filter.")
                else:
                    print(f"[{TaskId}] Gemini + Filter...")
                    self._run_process(["python", "gemini_trans.py", "--input", SttPath,
                                       "--output", FilteredPath, "--mood", MoodStyle, "--lang", SourceLang,
                                       "--progress", ProgressPath])
                    if not self._text_ready(FilteredPath):
                        raise Exception("Gemini khong tao duoc filtered.txt hop le.")
                    progress = self._reload_progress(TaskDir, progress)
                    mark_done(progress, "translate", mode="GEMINI", output="filtered.txt")
                    mark_done(progress, "filter", skipped=False)
                    save_progress(TaskDir, progress)
                if not stage_done(progress, "filter"):
                    mark_done(progress, "filter", skipped=False)
                    save_progress(TaskDir, progress)
                SubToRender = FilteredPath
            else:
                if self._stage_ready(progress, "translate", TaskDir, TransPath, self._file_ready):
                    print(f"[{TaskId}] RESUME B2a: bo qua dich, da co translated.txt.")
                else:
                    print(f"[{TaskId}] Dich phu de...")
                    self.HandleSmartTranslation(SttPath, TransPath, TaskId)
                    if not self._file_ready(TransPath):
                        raise Exception("Dich khong tao duoc translated.txt.")
                    progress = self._reload_progress(TaskDir, progress)
                    mark_done(progress, "translate", mode="FILTER", output="translated.txt")
                    save_progress(TaskDir, progress)

                if self._stage_ready(progress, "filter", TaskDir, FilteredPath, self._text_ready):
                    print(f"[{TaskId}] RESUME B2b: bo qua filter.")
                else:
                    print(f"[{TaskId}] Filter phu de...")
                    self._run_process(["python", "filter.py", "--input", TransPath,
                                       "--output", FilteredPath, "--mood", MoodStyle])
                    if self._text_ready(FilteredPath):
                        progress = self._reload_progress(TaskDir, progress)
                        mark_done(progress, "filter", skipped=False)
                        save_progress(TaskDir, progress)
                if self._file_ready(FilteredPath, 11):
                    SubToRender = FilteredPath
                else:
                    SubToRender = TransPath

            # --- B3: Preprocess ---
            if self._stage_ready(progress, "preprocess", TaskDir, PreprocessedVideo, self._video_ready):
                print(f"[{TaskId}] RESUME B3: bo qua preprocess.")
            else:
                if self._video_ready(CleanedVideo):
                    print(f"[{TaskId}] RESUME B3: thu hoi cleaned_video.mp4 da hoan tat.")
                    os.replace(CleanedVideo, PreprocessedVideo)
                else:
                    shutil.copy2(SourceVideo, OriginalVideo)
                    print(
                        f"[{TaskId}] Preprocess "
                        f"(Speed: {Speed}x, Quality: {Quality}, Device: {RenderDevice})..."
                    )
                    pre_cmd = [
                        "python", "pre_process_video.py",
                        "--task_dir", TaskDir, "--mode", AudioMode.lower(),
                        "--speed", str(Speed), "--fps", str(Fps),
                        "--quality", Quality, "--device", RenderDevice,
                        "--brightness", str(Brightness),
                        "--cut_start", str(CutStart),
                        "--cut_end", str(CutEnd)
                    ]
                    if BgmFile:
                        pre_cmd.extend(["--bgm", BgmFile])
                    self._run_process(pre_cmd)
                    if not self._video_ready(CleanedVideo):
                        raise Exception("Preprocess khong tao duoc video hop le.")
                    os.replace(CleanedVideo, PreprocessedVideo)
                if not self._video_ready(PreprocessedVideo):
                    raise Exception("Preprocess khong tao duoc video hop le.")
                mark_done(progress, "preprocess", file="preprocessed_video.mp4")
                save_progress(TaskDir, progress)

            shutil.copy2(PreprocessedVideo, OriginalVideo)

            # --- B3.5: PNG Overlay ---
            if EnablePngOverlay and PngPath and os.path.exists(PngPath):
                if self._stage_ready(progress, "png_overlay", TaskDir, OverlayedVideo, self._video_ready):
                    print(f"[{TaskId}] RESUME B3.5: bo qua PNG overlay.")
                else:
                    print(f"[{TaskId}] Chen PNG overlay...")
                    overlay_cmd = [
                        "python", "subVideo_png_overlay.py",
                        "--input", PreprocessedVideo, "--output", OverlayedVideo,
                        "--png", PngPath,
                        "--pos_x", str(PngPosX), "--pos_y", str(PngPosY),
                        "--anchor", PngAnchor, "--width_percent", str(PngWidthPercent),
                        "--start_time", str(PngStartTime), "--end_time", str(PngEndTime)
                    ]
                    if PngFullVideo:
                        overlay_cmd.append("--full_video")
                    self._run_process(overlay_cmd)
                    if not self._video_ready(OverlayedVideo):
                        raise Exception("PNG overlay khong tao duoc video hop le.")
                    mark_done(progress, "png_overlay", file="overlayed_video.mp4")
                    save_progress(TaskDir, progress)
                shutil.copy2(OverlayedVideo, OriginalVideo)
            else:
                if not stage_done(progress, "png_overlay"):
                    mark_done(progress, "png_overlay", skipped=True)
                    save_progress(TaskDir, progress)

            # --- B4: Render ---
            if VoiceType == "VIENEU":
                script_render = "subVideo_vietNeu.py"
            elif VoiceType == "RVC":
                script_render = "subVideo_rvc.py"
            else:
                script_render = "subVideo_gg.py"

            if self._stage_ready(progress, "render", TaskDir, SubbedTemp, self._video_ready):
                print(f"[{TaskId}] RESUME B4: bo qua render, video da hoan tat.")
            else:
                if VoiceType == "GTTS" or (VoiceType == "RVC" and RvcBase == "NEUTRAL"):
                    self.CheckGoogleToken()
                print(f"[{TaskId}] Render video...")
                render_cmd = [
                    "python", script_render,
                    "--task_dir", TaskDir, "--sub", SubToRender,
                    "--output", SubbedTemp, "--speed", str(Speed),
                    "--progress", ProgressPath,
                    "--tts_engine", VoiceType, "--f0_key", str(F0Key),
                    "--voice_rate", str(VoiceRate), "--gtts_rate", str(GttsRate),
                    "--dvoice_rate", str(DVoiceRate), "--edge_rate", str(EdgeRate),
                    "--neutral_voice", NeutralVoiceId, "--edge_voice", EdgeVoiceId,
                    "--quality", Quality, "--device", RenderDevice,
                    "--subtitle_position", SubtitlePosition,
                    "--font_size", str(FontSize), "--margin_v", str(MarginV),
                    "--blur_start_percent", str(BlurStartPercent), "--blur_end_percent", str(BlurEndPercent),
                    "--blur_intensity", str(BlurIntensity),
                    "--aspect_ratio", AspectRatio, "--font_name", FontName,
                    "--font_color", FontColor, "--outline_color", OutlineColor,
                    "--back_color", BackColor,
                    "--sub_background", str(SubBackground),
                    "--tiktok_voice", TikTokVoice,
                    "--has_subtitle", str(HasSubtitle)
                ]

                if VoiceType == "RVC":
                    render_cmd.extend(["--model", RvcModel, "--device", RvcDevice,
                                       "--base_tts", RvcBase, "--rvc_mode", RvcMode,
                                       "--render_device", RenderDevice])
                    render_cmd.extend(["--subtitle_position", SubtitlePosition,
                                       "--font_size", str(FontSize), "--margin_v", str(MarginV),
                                       "--blur_start_percent", str(BlurStartPercent), "--blur_end_percent", str(BlurEndPercent),
                                       "--blur_intensity", str(BlurIntensity),
                                       "--aspect_ratio", AspectRatio, "--font_name", FontName,
                                       "--font_color", FontColor, "--outline_color", OutlineColor,
                                       "--back_color", BackColor,
                                       "--sub_background", str(SubBackground),
                                       "--has_subtitle", str(HasSubtitle)])

                if BgmFile:
                    render_cmd.extend(["--bgm", BgmFile])
                if BlurSub:
                    render_cmd.append("--blur")

                self._run_process(render_cmd)
                if not self._video_ready(SubbedTemp):
                    raise Exception("Render khong tao duoc video hop le.")
                progress = self._reload_progress(TaskDir, progress)
                mark_done(progress, "render", output="subbed_temp.mp4")
                save_progress(TaskDir, progress)

            if os.path.exists(FinalOutput):
                os.remove(FinalOutput)
            os.replace(SubbedTemp, FinalOutput)
            if not self._video_ready(FinalOutput):
                raise Exception("Final output khong hop le.")
            self._write_final_meta(FinalOutput, TaskId, config_fp, source_id)

            print(f"[{TaskId}] THANH CONG. Don dep tai nguyen task...")
            shutil.rmtree(TaskDir)
            return FinalOutput

        except Exception as e:
            print(f"[{TaskId}] LOI HETHONG: {str(e)}")
            print(f"[{TaskId}] Giu lai tai nguyen de resume: {TaskDir}")
            return None

    def HandleSmartTranslation(self, InputPath, OutputPath, TaskId):
        Token = self.TM.GetValidToken() if self.TM else "YOUR_DEFAULT_TOKEN"
        FileSize = os.path.getsize(InputPath)
        script = "transfile.py" if FileSize > 50 * 1024 else "trans.py"
        self._run_process(["python", script, "--input", InputPath, "--token", Token, "--output", OutputPath])
