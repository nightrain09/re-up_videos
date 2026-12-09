import hashlib
import json
import os
import copy
import threading
from contextlib import contextmanager
from datetime import datetime


PROGRESS_VERSION = 1
_WRITE_LOCK = threading.RLock()


@contextmanager
def progress_file_lock(path):
    """Cross-process advisory lock for read/modify/write progress updates."""
    lock_path = path + ".lock"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0)
            if lock_file.tell() == 0:
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

# Thứ tự stage trong pipeline.
STAGE_ORDER = ["stt", "translate", "filter", "preprocess", "png_overlay", "blur", "render"]

# reset stage X thì các stage phụ thuộc cũng phải làm lại.
DEPENDENTS = {
    "stt": ["translate", "filter", "render"],
    "translate": ["filter", "render"],
    "filter": ["render"],
    "preprocess": ["png_overlay", "blur", "render"],
    "png_overlay": ["blur", "render"],
    "blur": ["render"],
}

# Chỉ các key này ảnh hưởng tới nội dung video. Thay đổi chúng => làm lại task.
FINGERPRINT_KEYS = [
    "trans_engine", "source_lang", "mood", "stt_model",
    "voice_type", "rvc_model", "rvc_base", "rvc_mode",
    "edge_voice", "neutral_voice", "tiktok_voice",
    "voice_rate", "gtts_rate", "dvoice_rate", "edge_rate", "f0_key",
    "speed", "quality", "audio_mode", "bgm_file",
    "brightness", "cut_start", "cut_end",
    "blur_sub", "subtitle_position", "font_size", "margin_v",
    "blur_start_percent", "blur_end_percent", "blur_intensity",
    "aspect_ratio", "font_name", "font_color", "outline_color",
    "sub_background", "back_color", "has_subtitle",
    "enable_png_overlay", "png_path", "png_pos_x", "png_pos_y",
    "png_anchor", "png_width_percent", "png_start_time", "png_end_time",
    "png_full_video",
]

# These video options invalidate only their dependent video stages. They are
# tracked in progress.json but excluded from the task-wide resume hash.
STAGE_FINGERPRINT_KEYS = {
    "preprocess": ["speed", "quality", "audio_mode", "bgm_file", "brightness", "cut_start", "cut_end"],
    "png_overlay": ["enable_png_overlay", "png_path", "png_pos_x", "png_pos_y", "png_anchor",
                    "png_width_percent", "png_start_time", "png_end_time", "png_full_video"],
    "blur": ["blur_sub", "blur_start_percent", "blur_end_percent", "blur_intensity"],
}
STAGE_ONLY_FINGERPRINT_KEYS = {key for keys in STAGE_FINGERPRINT_KEYS.values() for key in keys}


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def progress_path(task_dir):
    return os.path.join(task_dir, "progress.json")


def load_progress_file(path):
    """Đọc progress; trả None nếu file thiếu, hỏng hoặc sai version."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != PROGRESS_VERSION:
        return None
    if not isinstance(data.get("stages"), dict):
        return None
    data["_stage_baseline"] = copy.deepcopy(data["stages"])
    return data


def load_progress(task_dir):
    return load_progress_file(progress_path(task_dir))


def atomic_write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = path + ".tmp"
    with _WRITE_LOCK:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)


def atomic_write_text(path, text):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def save_progress_file(path, data):
    with progress_file_lock(path):
        # Merge stage updates from concurrent workers so a stale in-memory
        # snapshot cannot erase another branch's completed stages.
        current = load_progress_file(path) or {}
        merged = dict(current)
        merged.update({k: v for k, v in data.items() if k != "stages"})
        reset_stages = set(data.pop("_reset_stages", []))
        stages = dict(current.get("stages") or {})
        incoming_stages = data.get("stages") or {}
        baseline = data.pop("_stage_baseline", {})
        changed_stages = {
            name for name, value in incoming_stages.items()
            if value != baseline.get(name)
        }
        if not current:
            # Persist the full initial stage map; it equals the baseline but
            # has no prior file to merge with yet.
            changed_stages.update(incoming_stages)
        for name in changed_stages | reset_stages:
            incoming = incoming_stages.get(name)
            stages[name] = dict(incoming or {})
        merged["stages"] = stages
        merged["updated_at"] = _now()
        merged.pop("_stage_baseline", None)
        atomic_write_json(path, merged)
        # Keep existing stage dictionaries alive: callers (for example
        # gemini_trans) retain references to an individual stage while they
        # append checkpoint chunks across several saves.
        for key, value in merged.items():
            if key != "stages":
                data[key] = value
        live_stages = data.setdefault("stages", {})
        for name, value in merged["stages"].items():
            if isinstance(live_stages.get(name), dict):
                live_stages[name].clear()
                live_stages[name].update(value)
            else:
                live_stages[name] = value
        data["_stage_baseline"] = copy.deepcopy(merged["stages"])
    return data


def save_progress(task_dir, data):
    return save_progress_file(progress_path(task_dir), data)


def empty_progress(task_id="", config_fp=None, source=None):
    now = _now()
    progress = {
        "version": PROGRESS_VERSION,
        "task_id": task_id,
        "created_at": now,
        "updated_at": now,
        "fingerprint": {"config": config_fp, "source": source or {}},
        "stages": {name: {"done": False} for name in STAGE_ORDER},
    }
    progress["_stage_baseline"] = copy.deepcopy(progress["stages"])
    return progress


def fingerprint_config(cfg, exclude_keys=()):
    """Hash các key config ảnh hưởng tới nội dung video."""
    excluded = set(exclude_keys)
    raw = json.dumps(
        {key: cfg.get(key) for key in FINGERPRINT_KEYS if key not in excluded},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def stage_fingerprint_values(cfg):
    return {stage: {key: cfg.get(key) for key in keys}
            for stage, keys in STAGE_FINGERPRINT_KEYS.items()}


def changed_video_stage(old_values, new_values):
    if not isinstance(old_values, dict):
        return None
    changed = {stage for stage, values in new_values.items()
               if old_values.get(stage) != values}
    return min(changed, key=STAGE_ORDER.index) if changed else None


def source_identity(path):
    """Danh tính nhẹ của video nguồn: size + mtime (không hash cả file)."""
    try:
        stat = os.stat(path)
        return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    except OSError:
        return {}


def fingerprint_matches(progress, config_fp, source):
    """So fingerprint hiện tại với progress. Config rỗng => bỏ qua kiểm tra."""
    fingerprint = (progress or {}).get("fingerprint") or {}
    if config_fp and fingerprint.get("config") != config_fp:
        return False
    old_source = fingerprint.get("source") or {}
    if source and old_source and old_source != source:
        return False
    return True


def get_stage(progress, stage):
    stages = progress.setdefault("stages", {})
    value = stages.get(stage)
    if not isinstance(value, dict):
        value = {"done": False}
        stages[stage] = value
    return value


def stage_done(progress, stage):
    return bool(get_stage(progress, stage).get("done"))


def mark_done(progress, stage, **fields):
    data = get_stage(progress, stage)
    data.update(fields)
    data["done"] = True
    return data


def reset_from(progress, stage):
    """Reset stage + toàn bộ stage phụ thuộc; trả về set tên các stage bị reset."""
    reset = set()

    def _walk(name):
        if name in reset:
            return
        reset.add(name)
        for child in DEPENDENTS.get(name, []):
            _walk(child)

    _walk(stage)
    stages = progress.setdefault("stages", {})
    for name in reset:
        stages[name] = {"done": False}
    progress["_reset_stages"] = sorted(reset)
    return reset
