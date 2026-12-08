#!/usr/bin/env python3
"""
Tai video YouTube qua j2download.com (Playwright) - co che lay tu MainController.py.
Chi ho tro YouTube: playlist (theo index) hoac link video le.

Cai dat:
    pip install playwright requests
    playwright install chromium

Chay:
    python playlist_downloader.py                      # dung PLAYLIST_URL + START/END o duoi
    python playlist_downloader.py "<link>" --start 1 --end 51
    python playlist_downloader.py --file links.txt     # moi dong 1 link video
"""
import argparse
import json
import os
import re
import subprocess
import time
import traceback
from datetime import datetime

import requests
from playwright.sync_api import sync_playwright

# ======================= CAU HINH =======================
IS_DEBUG = True      # True  = hien trinh duyet + log chi tiet + chup anh/luu HTML khi loi
                     # False = chay an, chi in log ngan (loi chi tiet van ghi vao LOG_FILE)
PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLrLWRzcmSe0XJX1HD0VwDWZteI1IJkUYY"
START_INDEX = 1
END_INDEX = 51
MAX_HEIGHT = 1080    # do phan giai toi da
OUT_DIR = "downloads"
RETRIES = 3          # so lan thu lai moi video
DELAY = 2.0          # nghi giua cac video (giay)
LOG_FILE = "download_log.txt"
DEBUG_DIR = "debug"  # noi luu anh chup man hinh + HTML khi loi (chi khi IS_DEBUG)
J2_SITE = "https://j2download.com/youtube"
# ========================================================

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
HEADERS = {"User-Agent": UA, "Referer": "https://j2download.com/youtube"}


# ---------- Log ----------
def log(msg, debug_only=False):
    """In ra man hinh (neu debug_only thi chi in khi IS_DEBUG) va luon ghi vao file log."""
    line = f"{datetime.now():%H:%M:%S} {msg}"
    if not debug_only or IS_DEBUG:
        print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def snapshot(page, name):
    """Chup anh + luu HTML de xem trang luc bi loi (chi khi IS_DEBUG)."""
    if not IS_DEBUG:
        return
    os.makedirs(DEBUG_DIR, exist_ok=True)
    base = os.path.join(DEBUG_DIR, name)
    try:
        page.screenshot(path=base + ".png", full_page=True)
        log(f"      da chup anh: {base}.png", debug_only=True)
    except Exception as e:
        log(f"      khong chup duoc anh: {e}", debug_only=True)
    try:
        with open(base + ".html", "w", encoding="utf-8") as f:
            f.write(page.content())
        log(f"      da luu HTML: {base}.html", debug_only=True)
    except Exception as e:
        log(f"      khong luu duoc HTML: {e}", debug_only=True)


def attach_page_listeners(page):
    """Ghi lai loi JS / request hong cua trinh duyet de biet j2 co van de gi."""
    page.on("pageerror", lambda e: log(f"   [browser pageerror] {e}", debug_only=True))
    page.on("console", lambda m: log(f"   [browser console.{m.type}] {m.text[:300]}", debug_only=True)
            if m.type in ("error", "warning") else None)
    page.on("requestfailed", lambda r: log(f"   [request failed] {r.url[:120]} -> {r.failure}", debug_only=True))


# ---------- Playlist ----------
def get_playlist_entries(page, playlist_url):
    log(f"Mo playlist: {playlist_url}")
    page.goto(playlist_url, wait_until="domcontentloaded")
    page.wait_for_timeout(3000)

    for label in ("Accept all", "Reject all", "Tu choi tat ca", "Chap nhan tat ca"):
        try:
            page.click(f'button:has-text("{label}")', timeout=1500)
            log(f"   da bam nut cookie: {label}", debug_only=True)
            break
        except Exception:
            pass

    last = -1
    for _ in range(40):
        count = page.locator("ytd-playlist-video-renderer").count()
        log(f"   da load {count} video...", debug_only=True)
        if count == last:
            break
        last = count
        page.mouse.wheel(0, 20000)
        page.wait_for_timeout(1200)

    items = page.evaluate("""() => [...document.querySelectorAll('ytd-playlist-video-renderer')].map((el, i) => {
        const a = el.querySelector('a#video-title');
        const idx = el.querySelector('#index');
        return {
            pos: i + 1,
            index: idx ? idx.textContent.trim() : '',
            title: a ? (a.getAttribute('title') || a.textContent.trim()) : '',
            href: a ? a.href : ''
        };
    })""")

    title = (page.title() or "playlist").replace(" - YouTube", "")
    entries, skipped = [], []
    for it in items:
        m = re.search(r"[?&]v=([\w-]{11})", it["href"] or "")
        if not m:
            skipped.append(it["pos"])
            continue
        idx = int(it["index"]) if it["index"].isdigit() else it["pos"]
        entries.append({
            "index": idx,
            "title": it["title"] or m.group(1),
            "url": f"https://www.youtube.com/watch?v={m.group(1)}",
        })
    if skipped:
        log(f"   bo qua vi tri khong co link (video an/xoa/private): {skipped}")
    if not entries:
        snapshot(page, "playlist_0_video")
    return title, entries


# ---------- Kiem tra file ----------
def video_ready(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) < 1024:
            return False
    except OSError:
        return False
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=15, check=True,
        )
        return float(r.stdout.strip()) > 0
    except FileNotFoundError:
        log("   (may khong co ffprobe nen bo qua buoc kiem tra file)", debug_only=True)
        return True
    except (ValueError, subprocess.SubprocessError, OSError) as e:
        log(f"   ffprobe loi: {e}", debug_only=True)
        return False


# ---------- Chon chat luong ----------
def _height(m):
    found = re.search(r"(\d{3,4})\s*p", str(m.get("quality", "")), re.I)
    return int(found.group(1)) if found else 0


def pick_media(medias):
    videos = [m for m in medias if m.get("type") == "video" and m.get("url")]
    ok = [m for m in videos if 0 < _height(m) <= MAX_HEIGHT]
    if ok:
        return max(ok, key=_height)
    return videos[0] if videos else None


# ---------- j2 tra ve text/event-stream: doc su kien de lay link file that ----------
_IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")
_URL_RE = re.compile(r"https?://[^\s\"'\\<>]+")


def _collect_urls(obj, key=""):
    """Duyet de quy JSON/chuoi, tra ve danh sach (ten_khoa, url)."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            found += _collect_urls(v, str(k))
    elif isinstance(obj, list):
        for v in obj:
            found += _collect_urls(v, key)
    elif isinstance(obj, str):
        for u in _URL_RE.findall(obj):
            found.append((key, u))
    return found


def resolve_stream_url(resp, stream_url, name):
    """Doc luong SSE den het, tra ve link file video that."""
    raw_lines, candidates = [], []
    for raw in resp.iter_lines(decode_unicode=True):
        line = (raw or "").strip()
        if not line:
            continue
        raw_lines.append(line)
        log(f"      SSE: {line[:300]}", debug_only=True)
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        try:
            obj = json.loads(payload)
        except ValueError:
            obj = payload
        if isinstance(obj, dict):
            err = obj.get("error") or (obj.get("status") if str(obj.get("status", "")).lower() in ("error", "failed") else None)
            if err:
                raise RuntimeError(f"j2 bao loi trong luong su kien: {str(obj)[:400]}")
        for k, u in _collect_urls(obj):
            if u == stream_url or u.lower().split("?")[0].endswith(_IMG_EXT):
                continue
            candidates.append((k, u))

    if IS_DEBUG:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        path = os.path.join(DEBUG_DIR, f"{name}_sse.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(raw_lines))
        log(f"      da luu toan bo luong su kien: {path}", debug_only=True)

    log(f"   luong su kien: {len(raw_lines)} dong, {len(candidates)} link ung vien", debug_only=True)
    for k, u in candidates:
        log(f"      ung vien [{k}]: {u[:200]}", debug_only=True)

    if not candidates:
        head = "\n".join(raw_lines[-8:])[:1500]
        raise RuntimeError(f"khong tim thay link file trong luong su kien. 8 dong cuoi:\n{head}")

    # Uu tien link co khoa giong download/file/url/link, lay cai xuat hien cuoi cung
    good = [u for k, u in candidates if re.search(r"download|file|url|link|result", k, re.I)]
    return (good or [u for _, u in candidates])[-1]


# ---------- Tai 1 video qua j2 (co ghi log tung buoc) ----------
def download_via_j2(page, url, output_path, name):
    for attempt in range(1, RETRIES + 1):
        step = "bat dau"
        log(f"   --- Lan thu {attempt}/{RETRIES} ---")
        try:
            step = f"1. mo trang {J2_SITE}"
            page.goto(J2_SITE, wait_until="networkidle", timeout=45000)
            log(f"   [{step}] OK | title='{page.title()}' | url={page.url}", debug_only=True)

            step = "2. nhap link vao o input#url"
            page.fill('input[id="url"]', url, timeout=15000)
            page.wait_for_timeout(500)
            log(f"   [{step}] OK", debug_only=True)

            step = "3. bam nut submit va cho response /api/autolink"
            with page.expect_response("**/api/autolink", timeout=25000) as info:
                page.click('button[type="submit"]', timeout=15000)
            resp = info.value
            log(f"   [{step}] HTTP {resp.status} {resp.url}", debug_only=True)

            step = "4. doc JSON tu j2"
            try:
                data = resp.json()
            except Exception:
                body = ""
                try:
                    body = resp.text()[:500]
                except Exception:
                    pass
                raise RuntimeError(f"j2 khong tra JSON (HTTP {resp.status}). Noi dung: {body!r}")

            if data.get("error"):
                raise RuntimeError(f"j2 bao loi: {data.get('error')} | day du: {str(data)[:500]}")

            medias = data.get("medias", [])
            log("   [4. j2 tra ve] " + ", ".join(
                f"{m.get('type')}/{m.get('quality')}/{m.get('extension') or m.get('ext') or '?'}"
                for m in medias) if medias else "   [4. j2 tra ve] (rong)", debug_only=True)

            step = "5. chon ban video"
            target = pick_media(medias)
            if not target:
                raise RuntimeError(f"khong co ban video nao phu hop. Du lieu: {str(data)[:500]}")
            log(f"   chon: {target.get('quality')} ({target.get('extension') or target.get('ext') or '?'})")

            step = "6. lay file tu link j2"
            file_url = target["url"]
            for hop in range(2):
                with requests.get(file_url, stream=True, timeout=(15, 300), headers=HEADERS) as r:
                    ctype = r.headers.get("Content-Type", "")
                    clen = r.headers.get("Content-Length", "?")
                    log(f"   [{step}] HTTP {r.status_code} | type={ctype} | size={clen}", debug_only=True)
                    r.raise_for_status()

                    if "event-stream" in ctype:
                        step = "6a. doc luong su kien (SSE) cua j2"
                        log("   j2 dang xu ly video, cho link file that...")
                        file_url = resolve_stream_url(r, file_url, name)
                        log(f"   link file that: {file_url[:150]}", debug_only=True)
                        step = "6b. tai file that"
                        continue

                    if "text/html" in ctype:
                        raise RuntimeError(f"link tra ve trang web, khong phai video. Dau: {r.text[:300]!r}")

                    got, next_mark = 0, 5 * 1048576
                    with open(output_path, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1024 * 256):
                            f.write(chunk)
                            got += len(chunk)
                            if got >= next_mark:
                                log(f"      ... {got / 1048576:.0f} MB", debug_only=True)
                                next_mark += 5 * 1048576
                    return True
            raise RuntimeError("j2 tra ve event-stream 2 lan lien tiep, khong lay duoc file")

        except Exception as e:
            log(f"   LOI o buoc [{step}]: {type(e).__name__}: {e}")
            log("   Chi tiet:\n" + traceback.format_exc())
            snapshot(page, f"{name}_try{attempt}")
            time.sleep(2)
    return False


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', "_", s).strip().rstrip(".")[:80]


# ---------- Main ----------
def main():
    ap = argparse.ArgumentParser(description="Tai video YouTube qua j2download")
    ap.add_argument("urls", nargs="*", help="Link playlist hoac video YouTube (bo trong = dung PLAYLIST_URL)")
    ap.add_argument("--file", help="File .txt chua link, moi dong 1 link")
    ap.add_argument("--start", type=int, default=START_INDEX)
    ap.add_argument("--end", type=int, default=END_INDEX)
    args = ap.parse_args()

    urls = list(args.urls)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            urls += [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    if not urls:
        urls = [PLAYLIST_URL]

    os.makedirs(OUT_DIR, exist_ok=True)
    log("=" * 60)
    log(f"Bat dau | IS_DEBUG={IS_DEBUG} | out={OUT_DIR} | log={LOG_FILE}")

    ok_list, fail_list = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not IS_DEBUG, slow_mo=250 if IS_DEBUG else 0)
        page = browser.new_context(user_agent=UA, viewport={"width": 1280, "height": 900}).new_page()
        attach_page_listeners(page)

        tasks = []
        for u in urls:
            m = re.search(r"[?&]list=([\w-]+)", u)
            if m:
                pl = f"https://www.youtube.com/playlist?list={m.group(1)}"
                title, entries = get_playlist_entries(page, pl)
                sel = [e for e in entries if args.start <= e["index"] <= args.end]
                log(f"Playlist '{title}': {len(entries)} video kha dung, chon {len(sel)} "
                    f"(index {args.start}-{args.end})")
                tasks += sel
            else:
                n = len(tasks) + 1
                tail = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", u)
                tasks.append({"index": n, "title": tail.group(1) if tail else f"video{n}", "url": u})

        if not tasks:
            log("KHONG co video nao de tai. Xem anh trong thu muc debug/ (neu IS_DEBUG=True).")

        for n, e in enumerate(tasks, start=1):
            final = os.path.join(OUT_DIR, f"{e['index']:02d} - {safe_name(e['title'])}.mp4")
            tmp = final + ".part"
            log(f"[{n}/{len(tasks)}] #{e['index']:02d} {e['title']}")
            log(f"   link: {e['url']}", debug_only=True)

            if video_ready(final):
                log("   Da co, bo qua")
                ok_list.append(e["index"])
                continue
            if os.path.exists(tmp):
                os.remove(tmp)

            downloaded = download_via_j2(page, e["url"], tmp, f"{e['index']:02d}")
            size = os.path.getsize(tmp) if os.path.exists(tmp) else 0

            if downloaded and video_ready(tmp):
                try:
                    os.replace(tmp, final)
                    log(f"   OK ({size / 1048576:.1f} MB) -> {final}")
                    ok_list.append(e["index"])
                except OSError as ex:
                    log(f"   Tai xong nhung KHONG DOI TEN duoc: {ex} | file van o: {tmp}")
                    fail_list.append(e["index"])
            elif downloaded:
                bad = final + ".bad"
                if size < 8192:
                    try:
                        with open(tmp, "r", encoding="utf-8", errors="replace") as fh:
                            log(f"   Noi dung file (nho, co the khong phai video): {fh.read(600)!r}")
                    except OSError:
                        pass
                log(f"   Tai xong ({size / 1048576:.1f} MB) nhung ffprobe khong doc duoc -> giu lai: {bad}")
                try:
                    os.replace(tmp, bad)
                except OSError:
                    pass
                fail_list.append(e["index"])
            else:
                if os.path.exists(tmp):
                    os.remove(tmp)
                log("   THAT BAI (xem loi chi tiet o tren / trong file log)")
                fail_list.append(e["index"])
            time.sleep(DELAY)

        log(f"\nXong: {len(ok_list)} thanh cong, {len(fail_list)} that bai")
        if fail_list:
            log(f"Index that bai: {fail_list}")
            log("Chay lai cung lenh de tai tiep cac video con thieu.")
            if IS_DEBUG:
                input("\n[IS_DEBUG] Trinh duyet dang mo de ban xem. Nhan Enter de dong...")
        browser.close()


if __name__ == "__main__":
    main()
