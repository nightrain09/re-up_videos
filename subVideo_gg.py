import os
os.environ['GRPC_VERBOSITY'] = 'ERROR'
os.environ['GLOG_minloglevel'] = '2'

import subprocess
import re
import argparse
import shutil
import asyncio
import aiohttp
import tempfile
import hashlib
import wave
import time
import numpy as np
from utils.audio_mixer import overlay_int16_mono
from datetime import datetime
from pydub import AudioSegment
from pydub.effects import normalize
from google.cloud import texttospeech
import edge_tts
from gtts import gTTS

from utils.audio import speed_change, trim_silence
from utils.subtitle import parse_txt, ms_to_ass_time, generate_ass
from utils.ffmpeg import get_video_duration, get_codec_config, get_best_codec
from utils.tts_cache import get_cache
from utils.video_profiles import (
    detect_aspect_ratio,
    get_blur_filter_params,
    get_png_overlay_position_expr,
    get_preprocess_color_params,
)
from utils.task_progress import (
    empty_progress,
    get_stage,
    load_progress_file,
    save_progress_file,
)

# Default config
KEY_PATH = "service-account.json"
SELECT_TYPE = "EDGE"
FINAL_VOICE_ID = "vi-VN-Chirp3-HD-Aoede"
NEUTRAL_VOICE_ID = "vi-VN-Wavenet-C"
EDGE_VOICE = "vi-VN-HoaiMyNeural"
LANGUAGE_CODE = "vi-VN"
PITCH = 8.0
AUDIO_ENCODING = texttospeech.AudioEncoding.LINEAR16
SAMPLE_RATE = 44100
DVOICE_RATE = 1.1
VOICE_RATE = 1.5
GTTSVOICE_RATE = 1.5
EDGE_RATE = "+25%"
MAX_CONCURRENT_TTS = 50
CHUNK_SIZE = 30
MAX_RETRIES = 5  # Gioi han retry de tranh loop vo han


def _atempo_chain(speed):
    speed = float(speed)
    filters = []
    while speed > 2.0:
        filters.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5
    filters.append(f"atempo={speed:.6f}")
    return ",".join(filters)

# TikTokTTS config
TIKTOKTTS_HOST = "http://localhost:8080"
TIKTOKTTS_VOICE = "cutefemale"
TIKTOKTTS_PITCH = 0
TIKTOKTTS_SPEED = 10

client = None


def init_google_client():
    global client
    if SELECT_TYPE in ["CHIRP", "NEUTRAL"]:
        try:
            if os.path.exists(KEY_PATH):
                client = texttospeech.TextToSpeechClient.from_service_account_json(KEY_PATH)
            else:
                root_key = os.path.join(os.path.dirname(os.path.abspath(__file__)), KEY_PATH)
                if os.path.exists(root_key):
                    client = texttospeech.TextToSpeechClient.from_service_account_json(root_key)
                else:
                    raise Exception(f"Khong tim thay file token {KEY_PATH}.")
        except Exception as e:
            print(f"Loi Google Cloud: {e}")
            raise e


def _tts_part_path(path):
    """File tạm giữ nguyên đuôi (.mp3/.wav) để thư viện TTS nhận đúng format."""
    base, ext = os.path.splitext(path)
    return f"{base}.tmp{ext}"


def _commit_tts(tmp_path, output_path):
    os.replace(tmp_path, output_path)


async def generate_tts_safe(text, output_path, semaphore):
    async with semaphore:
        for attempt in range(MAX_RETRIES):
            tmp_path = _tts_part_path(output_path)
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                success = False
                if SELECT_TYPE in ["CHIRP", "NEUTRAL"]:
                    if not client:
                        print("LOI: Google Cloud Client chua duoc khoi tao.")
                        exit(1)
                    synthesis_input = texttospeech.SynthesisInput(text=text)
                    v_id = FINAL_VOICE_ID if SELECT_TYPE == "CHIRP" else NEUTRAL_VOICE_ID
                    voice = texttospeech.VoiceSelectionParams(language_code=LANGUAGE_CODE, name=v_id)
                    audio_config = texttospeech.AudioConfig(
                        audio_encoding=AUDIO_ENCODING, sample_rate_hertz=SAMPLE_RATE,
                        speaking_rate=DVOICE_RATE, pitch=PITCH
                    )
                    loop = asyncio.get_event_loop()
                    response = await loop.run_in_executor(
                        None, lambda: client.synthesize_speech(input=synthesis_input, voice=voice, audio_config=audio_config)
                    )
                    if response.audio_content:
                        with open(tmp_path, "wb") as out:
                            out.write(response.audio_content)
                            out.flush()
                            os.fsync(out.fileno())
                        success = True

                elif SELECT_TYPE == "EDGE":
                    communicate = edge_tts.Communicate(text=text, voice=EDGE_VOICE, rate=EDGE_RATE, volume="+0%")
                    with open(tmp_path, "wb") as f:
                        async for chunk in communicate.stream():
                            if chunk["type"] == "audio":
                                f.write(chunk["data"])
                        f.flush()
                        os.fsync(f.fileno())
                    success = True

                elif SELECT_TYPE == "GTTS":
                    tts = gTTS(text=text, lang='vi', slow=False)
                    tts.save(tmp_path)
                    success = True

                elif SELECT_TYPE == "TIKTOKTTS":
                    async with aiohttp.ClientSession() as session:
                        url = f"{TIKTOKTTS_HOST}/v2/synthesize"
                        body = {
                            "text": text, "speaker": TIKTOKTTS_VOICE,
                            "speed": TIKTOKTTS_SPEED, "volume": 1000, "method": "buffer"
                        }
                        async with session.post(url, json=body, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                            if resp.status == 200:
                                data = await resp.read()
                                if data:
                                    with open(tmp_path, "wb") as f:
                                        f.write(data)
                                        f.flush()
                                        os.fsync(f.fileno())
                                    success = True

                if success:
                    _commit_tts(tmp_path, output_path)
                    return True

                if os.path.exists(tmp_path):
                    os.remove(tmp_path)

                # Retry with backoff
                await asyncio.sleep(min(2 * (attempt + 1), 10))

            except Exception as e:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                if "429" in str(e):
                    await asyncio.sleep(10)
                else:
                    await asyncio.sleep(2)

        print(f"[TTS] Da thu {MAX_RETRIES} lan van that bai cho: {text[:30]}...")
        return False


async def run_tts_batch(subs, raw_p, progress=None, progress_file=None,
                        start_index=0, tts_total=None):
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_TTS)
    ext = ".wav" if SELECT_TYPE in ["CHIRP", "NEUTRAL"] and AUDIO_ENCODING == texttospeech.AudioEncoding.LINEAR16 else ".mp3"
    render = get_stage(progress, "render") if progress is not None else None
    tts_done = set(render.get("tts_done") or []) if render is not None else set()

    def _line_path(index):
        return os.path.join(raw_p, f"{index}{ext}")

    def _ready(index):
        path = _line_path(index)
        return os.path.exists(path) and os.path.getsize(path) > 100

    for i in range(0, len(subs), CHUNK_SIZE):
        end = min(i + CHUNK_SIZE, len(subs))
        tasks = []
        for local_index in range(i, end):
            index = start_index + local_index
            if _ready(index):
                tts_done.add(index)
                continue
            tasks.append(generate_tts_safe(subs[local_index]['text'], _line_path(index), semaphore))

        if tasks:
            await asyncio.gather(*tasks)

        for index in range(start_index + i, start_index + end):
            if _ready(index):
                tts_done.add(index)

        if render is not None:
            render["tts_done"] = sorted(tts_done)
            render["tts_total"] = tts_total if tts_total is not None else start_index + len(subs)
            if progress_file:
                save_progress_file(progress_file, progress)

        #await asyncio.sleep(0.5)


def _parse_subtitle_chunk(chunk_text):
    pattern = re.compile(r'\[(\d{1,2}):(\d{2}):(\d{2}),(\d{3})\]\s*(.*)')
    subs = []
    for line in chunk_text.splitlines():
        match = pattern.match(line.strip())
        if not match:
            continue
        h, m, s, ms = map(int, match.groups()[:4])
        start_ms = (h * 3600 + m * 60 + s) * 1000 + ms
        subs.append({"start_ms": start_ms, "text": match.group(5)})
    return subs


def prefetch_translation_chunks(progress_file, task_dir, poll_interval=0.5):
    """Generate TTS files as Gemini translation checkpoints become available."""
    raw_p = os.path.join(os.path.abspath(task_dir), "raw_tmp_audio")
    os.makedirs(raw_p, exist_ok=True)
    processed_chunks = set()
    while True:
        progress = load_progress_file(progress_file) or {}
        translate = (progress.get("stages") or {}).get("translate") or {}
        chunks = translate.get("chunks") or []
        line_offset = 0
        for chunk_index, chunk_text in enumerate(chunks):
            subs = _parse_subtitle_chunk(chunk_text) if isinstance(chunk_text, str) else []
            if chunk_index not in processed_chunks and subs:
                processed_chunks.add(chunk_index)
                total_known_lines = line_offset + len(subs)
                print(
                    f"[TTS_PREFETCH] Dịch xong chunk {chunk_index + 1}; "
                    f"tạo TTS cho dòng {line_offset + 1}-{total_known_lines} song song...",
                    flush=True,
                )
                asyncio.run(run_tts_batch(
                    subs, raw_p, progress, progress_file,
                    start_index=line_offset, tts_total=total_known_lines,
                ))
            line_offset += len(subs)
        if translate.get("done"):
            return
        time.sleep(poll_interval)


def detect_video_aspect(video_path):
    """Doc kich thuoc video tu ffprobe de phat hien ty le"""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height",
             "-of", "csv=p=0", video_path],
            capture_output=True, text=True, check=True
        )
        parts = result.stdout.strip().split(",")
        if len(parts) == 2:
            w, h = int(parts[0]), int(parts[1])
            return detect_aspect_ratio(w, h)
    except:
        pass
    return "16:9"  # default


def process_video_only_tts(task_dir, blur_sub, final_output_path, sub_file, speed,
                           quality="medium", device="auto",
                           subtitle_position="duoi_giua", font_size=32, margin_v=40,
                           blur_start_percent=80, blur_end_percent=95, blur_intensity=10,
                           aspect_ratio="auto", font_name="Arial",
                           font_color="#FFFF00", outline_color="#000000", back_color="#80000000", bold=True,
                           sub_background=True, has_subtitle=True, progress_file=None,
                           merged_source=None, cut_start=0, cut_end=0, brightness=0,
                           bgm_file=None, audio_mode="duck", fps=30,
                           png_path=None, png_pos_x=50, png_pos_y=10,
                           png_anchor="center",
                           png_width_percent=40, png_start_time=0, png_end_time=0,
                           png_full_video=False):
    task_dir = os.path.abspath(task_dir)
    video_in = os.path.abspath(merged_source) if merged_source else os.path.join(task_dir, "original_video.mp4")
    txt_in = sub_file if sub_file else os.path.join(task_dir, "translated.txt")
    
    # Phát hiện tỷ lệ video: auto hoặc chọn tay
    if aspect_ratio == "auto":
        aspect_ratio = detect_video_aspect(video_in)
    print(f"[VIDEO] Tỷ lệ: {aspect_ratio}, Blur: {blur_start_percent}%->{blur_end_percent}% (độ: {blur_intensity}), Font: {font_name}, Màu: {font_color}")
    blur_params = get_blur_filter_params(blur_start_percent, blur_end_percent, blur_intensity)

    subs = parse_txt(txt_in)
    if not subs and has_subtitle:
        print("[!] Khong tim thay subtitle.")
        return False

    raw_p = os.path.join(task_dir, "raw_tmp_audio")
    os.makedirs(raw_p, exist_ok=True)

    progress_file = progress_file or os.path.join(task_dir, "progress.json")
    progress = load_progress_file(progress_file)
    if progress is None:
        progress = empty_progress()
    render = get_stage(progress, "render")

    subs_hash = hashlib.sha256((
        "\n".join(f"{s['start_ms']}|{s['text']}" for s in subs)
        + f"|{SELECT_TYPE}|{EDGE_VOICE}|{NEUTRAL_VOICE_ID}|{VOICE_RATE}|{GTTSVOICE_RATE}"
          f"|{DVOICE_RATE}|{EDGE_RATE}|{PITCH}|{TIKTOKTTS_VOICE}|{TIKTOKTTS_SPEED}"
    ).encode("utf-8")).hexdigest()

    if render.get("subs_hash") and render.get("subs_hash") != subs_hash:
        print("[RESUME] Subtitle/voice thay doi -> tao lai TTS.")
        shutil.rmtree(raw_p, ignore_errors=True)
        os.makedirs(raw_p, exist_ok=True)
        render.clear()
    render["subs_hash"] = subs_hash
    render["done"] = False
    save_progress_file(progress_file, progress)

    # Use TTS cache
    cache = get_cache()
    asyncio.run(run_tts_batch(subs, raw_p, progress, progress_file))

    ext = ".wav" if SELECT_TYPE in ["CHIRP", "NEUTRAL"] and AUDIO_ENCODING == texttospeech.AudioEncoding.LINEAR16 else ".mp3"

    source_duration = get_video_duration(video_in)
    video_dur = (max(0.0, source_duration - cut_start - cut_end) / speed
                 if merged_source else source_duration)
    sample_count = max(0, int(video_dur * SAMPLE_RATE))
    combined_samples = np.zeros(sample_count, dtype=np.int16)

    events = []
    is_speed_one = float(speed) == 1.0

    for i, sub in enumerate(subs):
        start_sub_ms = int(sub['start_ms']) if is_speed_one else int(sub['start_ms'] / speed)
        f_path = os.path.join(raw_p, f"{i}{ext}")
        duration_ms = 2000

        if os.path.exists(f_path) and os.path.getsize(f_path) > 100:
            try:
                seg = AudioSegment.from_file(f_path)
                seg = normalize(seg)
                seg = trim_silence(seg)
                vr = GTTSVOICE_RATE if SELECT_TYPE == "GTTS" else VOICE_RATE
                seg = speed_change(seg, vr)
                duration_ms = len(seg)
                # Sum each utterance into its destination window. This avoids
                # copying the entire video-length pydub buffer for every line.
                samples = np.asarray(seg.set_frame_rate(SAMPLE_RATE).set_channels(1).set_sample_width(2).get_array_of_samples(), dtype=np.int16)
                offset = int(start_sub_ms * SAMPLE_RATE / 1000)
                overlay_int16_mono(combined_samples, samples, offset)
            except Exception as e:
                print(f"[!] Loi audio cau {i}: {e}")

        if has_subtitle:
            end_sub_ms = start_sub_ms + duration_ms + 300
            if i + 1 < len(subs):
                next_start = int(subs[i + 1]['start_ms']) if is_speed_one else int(subs[i + 1]['start_ms'] / speed)
                if end_sub_ms > next_start:
                    end_sub_ms = next_start - 10
            events.append(f"Dialogue: 0,{ms_to_ass_time(start_sub_ms)},{ms_to_ass_time(end_sub_ms)},Default,,0,0,0,,{sub['text']}")

    combined_audio_file = os.path.join(task_dir, "combined_voice_final.wav")
    pcm = combined_samples.astype('<i2', copy=False)
    with wave.open(combined_audio_file, 'wb') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(pcm.tobytes())

    # Build one video graph in merged mode; safe mode uses the already
    # preprocessed input and keeps its established render filters.
    if has_subtitle:
        temp_ass = os.path.join(task_dir, "final_sub_generated.ass")
        # Luôn đặt phụ đề trong vùng blur, bất kể flag --blur có bật hay không
        from utils.video_profiles import get_subtitle_alignment_from_blur, get_subtitle_margin_from_blur
        alignment = get_subtitle_alignment_from_blur(blur_start_percent, blur_end_percent)
        margin_v = get_subtitle_margin_from_blur(blur_start_percent, blur_end_percent, alignment, font_size)
        border_style = 3 if sub_background else 1
        outline_val = 2 if sub_background else 3
        shadow_val = 0 if sub_background else 1
        generate_ass(events, temp_ass, font_size=font_size, alignment=alignment, margin_v=margin_v,
                     font_name=font_name, font_color=font_color, outline_color=outline_color, back_color=back_color, bold=bold,
                     border_style=border_style, outline=outline_val, shadow=shadow_val)

        v_filter = f"ass='{temp_ass}'"
        if blur_sub and not merged_source:
            blur_crop = blur_params["crop"]
            blur_overlay = blur_params["overlay"]
            v_filter = f"split[m][s];[s]crop={blur_crop},{blur_params['blur']}[sb];[m][sb]overlay={blur_overlay},{v_filter}[vout]"
        elif merged_source:
            pass  # the merged graph attaches the final [vout] label itself
        else:
            v_filter = f"{v_filter}[vout]"
    else:
        # Khong co subtitle: bo qua ASS, chi xu ly blur neu co
        temp_ass = None
        if blur_sub and not merged_source:
            blur_crop = blur_params["crop"]
            blur_overlay = blur_params["overlay"]
            v_filter = f"split[m][s];[s]crop={blur_crop},{blur_params['blur']}[sb];[m][sb]overlay={blur_overlay}[vout]"
        else:
            v_filter = "null[vout]"

    codec_cfg = get_codec_config(quality, device)

    inputs = []
    graph = []
    video_label = "0:v"
    if merged_source:
        if cut_start > 0:
            inputs.extend(["-ss", str(cut_start)])
        kept_duration = max(0.0, source_duration - cut_start - cut_end)
        if cut_end > 0 or cut_start > 0:
            inputs.extend(["-t", str(kept_duration)])
        inputs.extend(["-i", video_in, "-i", combined_audio_file])

        contrast, saturation = get_preprocess_color_params(video_in)
        brightness_filter = f":brightness={round(brightness / 100.0, 3)}" if brightness else ""
        video_filters = (
            "hflip,crop=iw*0.99:ih:iw*0.01:0,"
            f"eq=contrast={contrast}:saturation={saturation}:brightness=0.01{brightness_filter},"
            f"fps={min(max(int(fps), 1), 60)},setpts={round(1.0 / speed, 3)}*PTS"
        )
        graph.append(f"[0:v]{video_filters}[vpre]")
        video_label = "vpre"

        next_input_index = 2
        if png_path and os.path.exists(png_path):
            inputs.extend(["-i", png_path])
            scale = f"scale=iw*{png_width_percent}/100:-1,format=rgba"
            enable = ""
            if not png_full_video and png_end_time > 0:
                enable = f":enable='between(t,{png_start_time},{png_end_time})'"
            elif not png_full_video and png_start_time > 0:
                enable = f":enable='gte(t,{png_start_time})'"
            graph.append(f"[{next_input_index}:v]{scale}[wm]")
            next_input_index += 1
            png_x, png_y = get_png_overlay_position_expr(
                png_anchor, png_pos_x, png_pos_y
            )
            graph.append(
                f"[{video_label}][wm]overlay={png_x}:{png_y}{enable}[vpng]"
            )
            video_label = "vpng"

        if blur_sub:
            graph.append(
                f"[{video_label}]split[vmain][vblur_src]"
            )
            graph.append(
                f"[vblur_src]crop={blur_params['crop']},{blur_params['blur']}[vblur]"
            )
            graph.append(
                f"[vmain][vblur]overlay={blur_params['overlay']}[vblurred]"
            )
            video_label = "vblurred"

        if has_subtitle:
            graph.append(f"[{video_label}]{v_filter}[vout]")
        else:
            graph.append(f"[{video_label}]null[vout]")

        bgm_path = os.path.abspath(os.path.join("bgm", bgm_file)) if bgm_file else None
        has_bgm = bool(bgm_path and os.path.exists(bgm_path))
        audio_speed_filter = _atempo_chain(speed)
        if has_bgm:
            inputs.extend(["-stream_loop", "-1", "-i", bgm_path])
            bgm_input_index = next_input_index
        if has_bgm and audio_mode != "mute":
            graph.extend([
                f"[0:a]volume=0.4,{audio_speed_filter}[aorig]",
                f"[{bgm_input_index}:a]{audio_speed_filter},volume=0.2[abgm]",
                "[aorig][abgm]amix=inputs=2:duration=first,aresample=48000[abase]",
            ])
        elif has_bgm:
            graph.append(f"[{bgm_input_index}:a]{audio_speed_filter},volume=0.5,aresample=48000[abase]")
        elif audio_mode == "mute":
            graph.append(f"[0:a]volume=0,{audio_speed_filter},aresample=48000[abase]")
        else:
            graph.append(f"[0:a]{audio_speed_filter},aresample=48000[abase]")
        graph.extend([
            f"[abase]volume=0.1,apad=whole_dur={video_dur:.6f}[orig]",
            "[1:a]volume=2[v_tts]",
            "[orig][v_tts]amix=inputs=2:duration=first[aout]",
        ])
        a_filter = ";".join(graph)
    else:
        inputs = ["-i", video_in, "-i", combined_audio_file]
        a_filter = (
            f"[0:a]volume=0.1,apad=whole_dur={video_dur:.6f}[orig];"
            "[1:a]volume=2[v_tts];[orig][v_tts]amix=inputs=2:duration=first[aout]"
        )
    filter_script_path = os.path.join(task_dir, "ffmpeg_filter_script.txt")
    with open(filter_script_path, "w", encoding='utf-8') as f:
        f.write((a_filter if merged_source else f"[0:v]{v_filter};{a_filter}"))

    tmp_output_path = final_output_path + ".part.mp4"
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", (a_filter if merged_source else f"[0:v]{v_filter};{a_filter}"),
        "-map", "[vout]", "-map", "[aout]",
        *( ["-t", f"{video_dur:.6f}"] if merged_source else [] ),
        "-c:v", codec_cfg["codec"],
        "-preset", codec_cfg["preset"],
        "-cq", codec_cfg["cq"],
        "-b:v", codec_cfg["b:v"],
        "-maxrate", codec_cfg["maxrate"],
        "-c:a", "aac", "-b:a", "320k",
        tmp_output_path
    ]

    try:
        subprocess.run(cmd, check=True)
        os.replace(tmp_output_path, final_output_path)
    except Exception:
        if os.path.exists(tmp_output_path):
            try:
                os.remove(tmp_output_path)
            except OSError:
                pass
        raise
    print(f"[DONE] Video saved: {final_output_path}")

    cleanup_list = [raw_p, filter_script_path, combined_audio_file]
    if temp_ass:
        cleanup_list.append(temp_ass)
    for p in cleanup_list:
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)

    render["done"] = True
    save_progress_file(progress_file, progress)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task_dir", required=True)
    parser.add_argument("--blur", action="store_true")
    parser.add_argument("--output", default=None)
    parser.add_argument("--sub", default=None)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--tts_engine", default="EDGE")
    parser.add_argument("--f0_key", type=float, default=8.0)
    parser.add_argument("--voice_rate", type=float, default=1.5)
    parser.add_argument("--gtts_rate", type=float, default=1.5)
    parser.add_argument("--dvoice_rate", type=float, default=1.1)
    parser.add_argument("--edge_rate", default="+25%")
    parser.add_argument("--neutral_voice", default="vi-VN-Wavenet-C")
    parser.add_argument("--edge_voice", default="vi-VN-HoaiMyNeural")
    parser.add_argument("--quality", default="medium")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--tiktok_voice", default="cutefemale")
    parser.add_argument("--subtitle_position", default="duoi_giua")
    parser.add_argument("--font_size", type=int, default=32)
    parser.add_argument("--margin_v", type=int, default=40)
    parser.add_argument("--blur_start_percent", type=int, default=80)
    parser.add_argument("--blur_end_percent", type=int, default=95)
    parser.add_argument("--aspect_ratio", default="auto")
    parser.add_argument("--font_name", default="Arial")
    parser.add_argument("--font_color", default="#FFFF00")
    parser.add_argument("--outline_color", default="#000000")
    parser.add_argument("--back_color", default="#80000000", help="Màu nền subtitle (#AARRGGBB)")
    parser.add_argument("--blur_intensity", type=int, default=10, help="Độ đậm nhạt blur (0-20)")
    parser.add_argument("--sub_background", default="True", help="Bật/tắt nền phụ đề (True/False)")
    parser.add_argument("--has_subtitle", default="True", help="Co chay TTS+chen phu de hay khong (True/False)")
    parser.add_argument("--progress", default=None, help="File progress.json cua task")
    parser.add_argument("--merged_source", default=None)
    parser.add_argument("--cut_start", type=float, default=0)
    parser.add_argument("--cut_end", type=float, default=0)
    parser.add_argument("--brightness", type=int, default=0)
    parser.add_argument("--audio_mode", choices=["duck", "mute"], default="duck")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--png", default=None)
    parser.add_argument("--png_pos_x", type=float, default=50)
    parser.add_argument("--png_pos_y", type=float, default=10)
    parser.add_argument("--png_anchor", choices=["center", "top_left"], default="center")
    parser.add_argument("--png_width_percent", type=float, default=40)
    parser.add_argument("--png_start_time", type=float, default=0)
    parser.add_argument("--png_end_time", type=float, default=0)
    parser.add_argument("--png_full_video", action="store_true")
    parser.add_argument("--bgm", default=None)
    parser.add_argument("--prefetch_translation_chunks", action="store_true")
    args = parser.parse_args()

    SELECT_TYPE = args.tts_engine.upper()
    PITCH = args.f0_key
    VOICE_RATE = args.voice_rate
    GTTSVOICE_RATE = args.gtts_rate
    DVOICE_RATE = args.dvoice_rate
    EDGE_RATE = args.edge_rate
    NEUTRAL_VOICE_ID = args.neutral_voice
    EDGE_VOICE = args.edge_voice
    TIKTOKTTS_SPEED = int(args.dvoice_rate * 10)
    TIKTOKTTS_VOICE = args.tiktok_voice

    init_google_client()
    if args.prefetch_translation_chunks:
        if not args.progress:
            parser.error("--progress is required for TTS prefetch mode")
        prefetch_translation_chunks(args.progress, args.task_dir)
        raise SystemExit(0)
    if not args.output:
        parser.error("--output is required for render mode")
    sub_bg = args.sub_background.lower() in ("true", "1", "yes")
    has_subtitle = args.has_subtitle.lower() in ("true", "1", "yes")
    process_video_only_tts(args.task_dir, args.blur, args.output, args.sub, args.speed,
                           args.quality, args.device,
                           subtitle_position=args.subtitle_position,
                           font_size=args.font_size, margin_v=args.margin_v,
                           blur_start_percent=args.blur_start_percent,
                           blur_end_percent=args.blur_end_percent,
                           blur_intensity=args.blur_intensity,
                           aspect_ratio=args.aspect_ratio, font_name=args.font_name,
                           font_color=args.font_color, outline_color=args.outline_color,
                           back_color=args.back_color,
                            bold=True, sub_background=sub_bg, has_subtitle=has_subtitle,
                            progress_file=args.progress, merged_source=args.merged_source,
                            cut_start=args.cut_start, cut_end=args.cut_end,
                            brightness=args.brightness, bgm_file=args.bgm,
                            audio_mode=args.audio_mode, fps=args.fps, png_path=args.png,
                            png_pos_x=args.png_pos_x, png_pos_y=args.png_pos_y,
                            png_anchor=args.png_anchor,
                            png_width_percent=args.png_width_percent,
                            png_start_time=args.png_start_time, png_end_time=args.png_end_time,
                            png_full_video=args.png_full_video)
