"""
AutomationApp.py - Giao diện CHÍNH cho tự động hóa
Thiết kế lại toàn bộ giao diện (bố cục dạng Tab, theme hiện đại, thẻ nhóm rõ ràng)
Giữ nguyên toàn bộ tên biến / thuộc tính / hàm để không ảnh hưởng tới logic xử lý.
"""
import sys
import os
import json
import shutil
import threading

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QPushButton, QComboBox, QLabel, QGroupBox,
    QRadioButton, QCheckBox, QMessageBox, QSlider, QSpinBox,
    QProgressBar, QTextEdit, QFileDialog, QDialog, QListWidget,
    QColorDialog, QTabWidget, QFrame, QScrollArea, QSizePolicy
)
from PyQt6.QtGui import QColor, QPainter, QBrush, QPen, QFont, QIcon, QPixmap, QShortcut, QKeySequence
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QRect, QSize
from concurrent.futures import ThreadPoolExecutor, as_completed

from MainController import MainController
from utils.task_progress import (
    fingerprint_config, source_identity, stage_fingerprint_values,
    STAGE_ONLY_FINGERPRINT_KEYS,
)


CONFIG_FILE = "automation_config.json"

# ============================================================
#  BẢNG MÀU / THEME
# ============================================================
COLOR_BG = "#F4F6FA"
COLOR_CARD = "#FFFFFF"
COLOR_BORDER = "#E2E6ED"
COLOR_TEXT = "#1F2937"
COLOR_MUTED = "#6B7280"
COLOR_PRIMARY = "#4F46E5"
COLOR_PRIMARY_DARK = "#4338CA"
COLOR_ACCENT = "#0EA5A5"
COLOR_WARN = "#F59E0B"
COLOR_DANGER = "#EF4444"
COLOR_SUCCESS = "#22C55E"

APP_STYLESHEET = f"""
QMainWindow {{
    background: {COLOR_BG};
}}
QWidget {{
    color: {COLOR_TEXT};
    font-family: "Segoe UI", "Tahoma", sans-serif;
    font-size: 13px;
}}
QLabel#TitleLabel {{
    font-size: 19px;
    font-weight: 700;
    color: {COLOR_PRIMARY_DARK};
    padding: 4px 0px;
}}
QLabel#SubTitleLabel {{
    font-size: 12px;
    color: {COLOR_MUTED};
    padding-bottom: 6px;
}}
QFrame#Card {{
    background: {COLOR_CARD};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QLabel#CardTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {COLOR_PRIMARY_DARK};
    padding: 0px;
}}
QFrame#CardSep {{
    background: {COLOR_BORDER};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QFrame#VSep {{
    background: {COLOR_BORDER};
    border: none;
    max-width: 1px;
    min-width: 1px;
}}
QLabel#SectionLabel {{
    color: {COLOR_MUTED};
    font-weight: 700;
    font-size: 11px;
    padding-top: 4px;
}}
QLabel {{
    color: {COLOR_TEXT};
}}
QLineEdit, QComboBox, QSpinBox {{
    background: #FFFFFF;
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 24px;
}}
QComboBox {{
    min-width: 108px;
}}
QSpinBox {{
    min-width: 70px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 1px solid {COLOR_PRIMARY};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: white;
    border: 1px solid {COLOR_BORDER};
    selection-background-color: {COLOR_PRIMARY};
    selection-color: white;
}}
QRadioButton, QCheckBox {{
    spacing: 8px;
    padding: 3px 2px;
}}
QRadioButton::indicator, QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: 1.5px solid {COLOR_BORDER};
    background: #FFFFFF;
}}
QRadioButton::indicator {{
    border-radius: 9px;
}}
QCheckBox::indicator {{
    border-radius: 4px;
}}
QRadioButton::indicator:hover, QCheckBox::indicator:hover {{
    border: 1.5px solid {COLOR_PRIMARY};
}}
QRadioButton::indicator:checked {{
    border: 1.5px solid {COLOR_PRIMARY};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {COLOR_PRIMARY}, stop:0.5 {COLOR_PRIMARY}, stop:0.6 white, stop:1 white);
}}
QCheckBox::indicator:checked {{
    border: 1.5px solid {COLOR_PRIMARY};
    background: {COLOR_PRIMARY};
    image: none;
}}
QRadioButton::indicator:disabled, QCheckBox::indicator:disabled {{
    border: 1.5px solid {COLOR_BORDER};
    background: #F0F1F5;
}}
QSlider {{
    min-width: 110px;
    min-height: 22px;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: {COLOR_BORDER};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {COLOR_PRIMARY};
    width: 16px;
    height: 16px;
    margin: -7px 0;
    border-radius: 9px;
}}
QSlider::sub-page:horizontal {{
    background: {COLOR_PRIMARY};
    border-radius: 3px;
}}
QTabWidget::pane {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 10px;
    background: {COLOR_BG};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {COLOR_MUTED};
    padding: 10px 20px;
    margin-right: 4px;
    border-radius: 8px 8px 0 0;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background: {COLOR_CARD};
    color: {COLOR_PRIMARY_DARK};
    border: 1px solid {COLOR_BORDER};
    border-bottom: none;
}}
QTabBar::tab:hover {{
    color: {COLOR_PRIMARY};
}}
QProgressBar {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    background: {COLOR_CARD};
    height: 22px;
    text-align: center;
    font-weight: 600;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {COLOR_ACCENT}, stop:1 {COLOR_PRIMARY});
    border-radius: 8px;
}}
QTextEdit#LogArea {{
    background-color: #0F172A;
    color: #34D399;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
    border-radius: 8px;
    border: 1px solid {COLOR_BORDER};
    padding: 8px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
}}
QScrollBar::handle:vertical {{
    background: {COLOR_BORDER};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {COLOR_MUTED};
}}
"""


def _make_card(title_text, icon="", show_title=True):
    """Tạo 1 khối 'card' thay cho QGroupBox để tránh lỗi chồng tiêu đề/nội dung.
    Trả về (frame, body_layout) - body_layout là nơi chứa nội dung bên trong.
    show_title=False: không hiển thị dòng tiêu đề + đường kẻ phân cách phía trên."""
    card = QFrame()
    card.setObjectName("Card")
    outer = QVBoxLayout(card)
    outer.setContentsMargins(18, 16, 18, 18)
    outer.setSpacing(12)

    if show_title:
        head = QLabel(f"{icon}  {title_text}" if icon else title_text)
        head.setObjectName("CardTitle")
        outer.addWidget(head)

        sep = QFrame()
        sep.setObjectName("CardSep")
        sep.setFrameShape(QFrame.Shape.HLine)
        outer.addWidget(sep)

    body = QVBoxLayout()
    body.setContentsMargins(0, 2, 0, 0)
    body.setSpacing(12)
    outer.addLayout(body)

    return card, body


def _push_btn_style(bg, fg="white", radius=6, pad="6px 14px", weight=600):
    return (f"QPushButton {{ background:{bg}; color:{fg}; border:none; "
            f"border-radius:{radius}px; padding:{pad}; font-weight:{weight}; }}"
            f"QPushButton:hover {{ background:{_darken(bg)}; }}"
            f"QPushButton:pressed {{ background:{_darken(bg, 0.85)}; }}"
            f"QPushButton:disabled {{ background:#B7BCC7; color:#EEE; }}")


def _darken(hex_color, factor=0.9):
    hex_color = hex_color.lstrip('#')
    if len(hex_color) != 6:
        return hex_color
    r = int(int(hex_color[0:2], 16) * factor)
    g = int(int(hex_color[2:4], 16) * factor)
    b = int(int(hex_color[4:6], 16) * factor)
    return f"#{max(0,min(r,255)):02x}{max(0,min(g,255)):02x}{max(0,min(b,255)):02x}"


def load_saved_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {}


def save_config(config):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Không thể lưu config: {e}")


def export_config_to_file(config):
    """Xuất cấu hình ra file JSON riêng"""
    path, _ = QFileDialog.getSaveFileName(
        None, "Xuất cấu hình", "config.json", "JSON files (*.json)")
    if path:
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            QMessageBox.warning(None, "Lỗi", f"Không thể xuất: {e}")
    return False


def import_config_from_file():
    """Nhập cấu hình từ file JSON"""
    path, _ = QFileDialog.getOpenFileName(
        None, "Nhập cấu hình", "", "JSON files (*.json)")
    if path and os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            QMessageBox.warning(None, "Lỗi", f"Không thể nhập: {e}")
    return None


def get_system_fonts():
    """Lấy danh sách font có sẵn (dùng danh sách tĩnh)"""
    return ["Arial", "Times New Roman", "Tahoma", "Verdana", "Calibri",
            "Roboto", "Noto Sans", "Open Sans", "DejaVu Sans", "Ubuntu",
            "Helvetica", "Courier New", "Georgia", "Trebuchet MS", "Comic Sans MS"]


def _section_label(text):
    lbl = QLabel(text)
    lbl.setObjectName("SectionLabel")
    return lbl


def _wrap_scroll(widget):
    """Bọc 1 widget (trang tab) trong QScrollArea để nội dung luôn đủ chỗ hiển thị,
    tránh bị co ép / chồng lấn khi panel không đủ chiều cao."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(widget)
    scroll.setStyleSheet("QScrollArea { background: transparent; }")
    return scroll


# ============================================================
#  WORKER
# ============================================================
class AutomationWorker(QThread):
    LogSignal = pyqtSignal(str)
    ProgressSignal = pyqtSignal(int)
    FinishedSignal = pyqtSignal(int, int)

    def __init__(self, config, controller):
        super().__init__()
        self.config = config
        self.controller = controller
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _log(self, message):
        """Write worker progress to the terminal and the UI log pane."""
        print(message, flush=True)
        self.LogSignal.emit(message)

    def _task_is_complete(self, task_id, source_path):
        """Output cuối đã xong và đúng config hiện tại hay chưa."""
        final_name = os.path.join(self.controller.OutputDir, f"{task_id}.mp4")
        if not self.controller._video_ready(final_name):
            return False

        try:
            with open(final_name + ".meta.json", "r", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            # Output từ bản cũ chưa có meta -> coi như đã xong.
            return True

        if meta.get("config_fingerprint") != fingerprint_config(self.config):
            return False

        current_source = source_identity(source_path) if source_path else {}
        old_source = meta.get("source") or {}
        if current_source and old_source and current_source != old_source:
            return False
        return True

    def process_one_video(self, task_id, local_path):
        cfg = self.config
        config_fp = fingerprint_config(cfg)
        resume_fp = fingerprint_config(cfg, exclude_keys=STAGE_ONLY_FINGERPRINT_KEYS)
        try:
            self._log(f"[{task_id}][WORKFLOW] Bắt đầu xử lý video")
            result_path = self.controller.ExecuteWorkflow(
                VideoUrl=local_path,
                VoiceType=cfg['voice_type'],
                RvcModel=cfg['rvc_model'] if cfg['voice_type'] == "RVC" else "None",
                RvcBase=cfg['rvc_base'],
                RvcDevice=cfg['rvc_device'],
                AudioMode=cfg['audio_mode'],
                BlurSub=cfg['blur_sub'],
                BgmFile=cfg.get('bgm_file'),
                MoodStyle=cfg['mood'],
                TaskId=task_id,
                TransEngine=cfg['trans_engine'],
                Speed=cfg['speed'],
                Fps=30,
                F0Key=cfg['f0_key'],
                SourceLang=cfg['source_lang'],
                VoiceRate=cfg.get('voice_rate', 1.0),
                GttsRate=cfg.get('gtts_rate', 1.0),
                DVoiceRate=cfg.get('dvoice_rate', 1.0),
                EdgeRate=cfg.get('edge_rate', '+25%'),
                NeutralVoiceId=cfg['neutral_voice'],
                EdgeVoiceId=cfg['edge_voice'],
                SttModel=cfg['stt_model'],
                Quality=cfg['quality'],
                ProcessingMode=cfg.get('processing_mode', 'auto'),
                ParallelSafe=cfg.get('parallel_safe', True),
                RenderDevice=cfg['render_device'],
                RvcMode=cfg['rvc_mode'],
                SttDevice=cfg.get('stt_device', 'cuda'),
                SttWorkers=cfg['max_concurrent'],
                SubtitlePosition=cfg.get('subtitle_position', 'duoi_giua'),
                FontSize=cfg.get('font_size', 32),
                MarginV=cfg.get('margin_v', 40),
                BlurStartPercent=cfg.get('blur_start_percent', 80),
                BlurEndPercent=cfg.get('blur_end_percent', 95),
                BlurIntensity=cfg.get('blur_intensity', 10),
                AspectRatio=cfg.get('aspect_ratio', 'auto'),
                FontName=cfg.get('font_name', 'Arial'),
                FontColor=cfg.get('font_color', '#FFFF00'),
                OutlineColor=cfg.get('outline_color', '#000000'),
                SubBackground=cfg.get('sub_background', True),
                BackColor=cfg.get('back_color', '#80000000'),
                TikTokVoice=cfg.get('tiktok_voice', 'cutefemale'),
                Brightness=cfg.get('brightness', 0),
                CutStart=cfg.get('cut_start', 0),
                CutEnd=cfg.get('cut_end', 0),
                EnablePngOverlay=cfg.get('enable_png_overlay', False),
                PngPath=cfg.get('png_path', None),
                PngPosX=cfg.get('png_pos_x', 50),
                PngPosY=cfg.get('png_pos_y', 10),
                PngAnchor=cfg.get('png_anchor', 'center'),
                PngWidthPercent=cfg.get('png_width_percent', 40),
                PngStartTime=cfg.get('png_start_time', 0),
                PngEndTime=cfg.get('png_end_time', 0),
                PngFullVideo=cfg.get('png_full_video', False),
                HasSubtitle=cfg.get('has_subtitle', True),
                ConfigFingerprint=resume_fp,
                OutputFingerprint=config_fp,
                ConfigValues=stage_fingerprint_values(cfg),
            )
            if result_path and os.path.exists(result_path):
                final_name = os.path.join(self.controller.OutputDir, f"{task_id}.mp4")
                final_meta = final_name + ".meta.json"
                result_meta = result_path + ".meta.json"
                if os.path.exists(final_name):
                    os.remove(final_name)
                if os.path.exists(final_meta):
                    os.remove(final_meta)
                os.replace(result_path, final_name)
                if os.path.exists(result_meta):
                    os.replace(result_meta, final_meta)
                self._log(f"OK {task_id} -> {final_name}")
                return True
            else:
                self._log(f"FAIL {task_id}")
                return False
        except Exception as e:
            self._log(f"ERROR {task_id}: {str(e)}")
            return False

    def run(self):
        cfg = self.config
        file_path = cfg['file_path']

        with open(file_path, 'r', encoding='utf-8') as f:
            urls = [line.strip() for line in f if line.strip()]

        total = len(urls)
        download_dir = os.path.join(self.controller.BaseDir, "downloaded_videos")
        os.makedirs(download_dir, exist_ok=True)

        self._log(f"Đọc file: {file_path} ({total} URLs)")
        self._log(f"=== GIAI ĐOẠN 1: Kiểm tra {total} video (local/online) ===")

        downloaded = []
        skipped_done = 0
        for i, url in enumerate(urls):
            if self._stop_event.is_set():
                self._log("Đã yêu cầu dừng, không nhận thêm task mới.")
                break

            task_id = f"tap{cfg['start_index'] + i}"
            out_path = os.path.join(download_dir, f"{task_id}.mp4")

            # Task đã hoàn tất với đúng config hiện tại -> bỏ qua hẳn.
            if self._task_is_complete(task_id, out_path if os.path.exists(out_path) else None):
                self._log(f"[{i+1}/{total}] Bỏ qua {task_id} (đã hoàn tất)")
                skipped_done += 1
                continue

            if os.path.exists(out_path):
                if not self.controller._video_ready(out_path):
                    self._log(f"[{i+1}/{total}] {task_id}: file tải dở/hỏng -> tải lại")
                    try:
                        os.remove(out_path)
                    except OSError:
                        pass
                else:
                    self._log(f"[{i+1}/{total}] Bỏ qua {task_id} (đã có trong download_dir)")
                    downloaded.append((task_id, out_path))
                    continue

            if os.path.exists(url):
                self._log(f"[{i+1}/{total}] Copy local {task_id}: {url}")
                tmp_copy = out_path + ".part.mp4"
                try:
                    shutil.copy2(url, tmp_copy)
                    if not self.controller._video_ready(tmp_copy):
                        raise RuntimeError("video copy khong hop le")
                    os.replace(tmp_copy, out_path)
                    self._log(f"[{i+1}/{total}] OK {task_id} (local)")
                    downloaded.append((task_id, out_path))
                except Exception as e:
                    self._log(f"[{i+1}/{total}] LỖI copy {task_id}: {e}")
                    for path in (tmp_copy, out_path):
                        try:
                            os.remove(path)
                        except OSError:
                            pass
                continue

            self._log(f"[{i+1}/{total}] Đang tải {task_id}...")
            ok = self.controller.DownloadVideo(url, out_path)
            if ok:
                self._log(f"[{i+1}/{total}] OK {task_id}")
                downloaded.append((task_id, out_path))
            else:
                self._log(f"[{i+1}/{total}] THẤT BẠI {task_id}")

        self._log(f"\n=== GIAI ĐOẠN 2: Xử lý {len(downloaded)} video (song song={cfg['max_concurrent']}) ===")
        if skipped_done:
            self._log(f"Đã bỏ qua {skipped_done} task hoàn tất từ lần chạy trước.")
        success = skipped_done
        completed = 0

        with ThreadPoolExecutor(max_workers=cfg['max_concurrent']) as executor:
            future_map = {}
            for task_id, local_path in downloaded:
                if self._stop_event.is_set():
                    break
                future = executor.submit(self.process_one_video, task_id, local_path)
                future_map[future] = task_id

            for future in as_completed(future_map):
                completed += 1
                if future.result():
                    success += 1
                self.ProgressSignal.emit(int(completed / max(len(downloaded), 1) * 100))

        self.FinishedSignal.emit(success, total)


# ============================================================
#  XEM TRƯỚC BỐ CỤC KHUNG HÌNH (PHỤ ĐỀ + BLUR + PNG) - 1 CANVAS DUY NHẤT
# ============================================================
class LayoutPreviewCanvas(QWidget):
    """Canvas gộp: khung video + vùng blur + vị trí phụ đề + ảnh PNG overlay."""
    def __init__(self, parent=None, ref_canvas=None):
        super().__init__(parent)
        # ref_canvas: canvas gốc để so tỉ lệ -> chữ/nhãn trong cửa sổ phóng to co giãn theo
        self._ref_canvas = ref_canvas
        if ref_canvas is None:
            self.setMinimumSize(250, 400)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # --- Blur / phụ đề ---
        self._blur_on = True
        self._blur_start = 80
        self._blur_end = 95
        self._has_sub = True
        self._font_name = "Arial"
        self._font_size = 32
        self._font_color = "#FFD700"
        # --- PNG ---
        self._png_on = False
        self._png_full = False
        self._png_path = None
        self._pixmap = None
        self._pixmap_src = None
        self._pos_x = 50
        self._pos_y = 10
        self._width_percent = 40
        self._anchor = "center"
        self._aspect = "16:9"

    def set_state(self, **kw):
        for k, v in kw.items():
            setattr(self, "_" + k, v)
        # Chỉ nạp lại pixmap khi đường dẫn đổi
        if self._png_path != self._pixmap_src:
            self._pixmap_src = self._png_path
            if self._png_path and os.path.isfile(self._png_path):
                self._pixmap = QPixmap(self._png_path)
            else:
                self._pixmap = None
        self.update()

    def _font_scale(self):
        """Hệ số phóng so với canvas gốc (1.0 nếu là canvas gốc)."""
        ref = self._ref_canvas
        if ref is None:
            return 1.0
        rh = ref._video_rect()[3]
        vh = self._video_rect()[3]
        if rh <= 0 or vh <= 0:
            return 1.0
        return max(0.6, min(vh / rh, 6.0))

    def _video_rect(self):
        w, h, margin = self.width(), self.height(), 16
        vw = w - 2 * margin
        vh = h - 2 * margin
        if self._aspect == "9:16":
            vw = min(vw, int(vh * 9 / 16))
            vh = int(vw * 16 / 9)
            if vh > h - 2 * margin:
                vh = h - 2 * margin
                vw = int(vh * 9 / 16)
        else:
            vh = min(vh, int(vw * 9 / 16))
            vw = int(vh * 16 / 9)
            if vw > w - 2 * margin:
                vw = w - 2 * margin
                vh = int(vw * 9 / 16)
        return (w - vw) // 2, (h - vh) // 2, vw, vh

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        ox, oy, vw, vh = self._video_rect()
        k = self._font_scale()

        painter.fillRect(0, 0, w, h, QColor("#161B29"))
        painter.fillRect(ox, oy, vw, vh, QColor(45, 50, 70))

        # ---- Vùng blur ----
        blur_top = oy + int(vh * self._blur_start / 100)
        blur_h = int(vh * (self._blur_end - self._blur_start) / 100)
        if self._blur_on:
            painter.setPen(QPen(QColor("#FF9466"), 1))
            painter.setBrush(QBrush(QColor(255, 148, 102, 65)))
            painter.drawRect(ox, blur_top, vw, blur_h)
            painter.setPen(QPen(QColor(255, 148, 102, 40), 1))
            painter.setClipRect(ox, blur_top, vw, blur_h)
            for i in range(0, vw + blur_h, 10):
                painter.drawLine(ox + i, blur_top, ox + i - blur_h, blur_top + blur_h)
            painter.setClipping(False)
        else:
            painter.setPen(QPen(QColor("#6B7280"), 1, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(ox, blur_top, vw, blur_h)

        # ---- Phụ đề (nằm trong vùng blur) ----
        if self._has_sub:
            preview_size = max(8, min(int(self._font_size * k), max(blur_h - 6, 8)))
            fn = self._font_name
            if fn.lower().endswith('.ttf'):
                fn = os.path.splitext(os.path.basename(fn))[0]
            painter.setFont(QFont(fn, preview_size, QFont.Weight.Bold))
            painter.setPen(QColor(self._font_color))
            painter.drawText(QRect(ox + 6, blur_top, vw - 12, max(blur_h, preview_size + 6)),
                             Qt.AlignmentFlag.AlignCenter, "Phụ đề mới")

        # ---- PNG overlay ----
        if self._png_on:
            if self._pixmap and not self._pixmap.isNull():
                png_w = max(4, int(vw * self._width_percent / 100))
                scaled = self._pixmap.scaledToWidth(png_w, Qt.TransformationMode.SmoothTransformation)
                pw, ph = scaled.width(), scaled.height()
                if self._anchor == "top_left":
                    px = ox + int(vw * self._pos_x / 100)
                    py = oy + int(vh * self._pos_y / 100)
                else:
                    px = ox + int((vw - pw) * self._pos_x / 100)
                    py = oy + int((vh - ph) * self._pos_y / 100)
                painter.setClipRect(ox, oy, vw, vh)
                painter.drawPixmap(px, py, scaled)
                painter.setPen(QPen(QColor("#FFD700"), 1, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(px, py, pw, ph)
                painter.setClipping(False)
            else:
                painter.setPen(QColor("#FFD700"))
                painter.setFont(QFont("Segoe UI", max(7, int(round(8 * k)))))
                painter.drawText(QRect(ox, oy + int(24 * k), vw, int(18 * k) + 6), Qt.AlignmentFlag.AlignCenter,
                                 "(chưa chọn ảnh PNG)")

        # ---- Viền khung + nhãn ----
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#4AD8C2"), 2))
        painter.drawRect(ox, oy, vw, vh)

        lf = max(7, int(round(8 * k)))
        off = int(6 * k)
        painter.setFont(QFont("Segoe UI", lf, QFont.Weight.Bold))
        painter.setPen(QColor("#4AD8C2"))
        painter.drawText(ox + off, oy + int(14 * k), self._aspect)
        if self._blur_on:
            painter.setPen(QColor("#FF9466"))
            painter.drawText(ox + off, blur_top - int(4 * k), f"▲ {self._blur_start}%")
            painter.drawText(ox + off, blur_top + blur_h + int(13 * k), f"▼ {self._blur_end}%")
        if self._png_on and self._pixmap:
            painter.setPen(QColor("#FFD700"))
            painter.drawText(ox + off, oy + vh - off,
                             f"PNG {self._pos_x}%, {self._pos_y}% • rộng {self._width_percent}%")


class PreviewWindow(QWidget):
    """Cửa sổ riêng chỉ chứa phần XEM TRƯỚC bố cục. Kéo cạnh/góc để đổi kích cỡ tự do,
    có nút Toàn màn hình / Chuyển màn hình / Đóng. Nội dung đồng bộ trực tiếp với giao diện chính."""
    closed = pyqtSignal()

    def __init__(self, parent, ref_canvas):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Xem trước bố cục khung hình")
        self.setMinimumSize(320, 300)          # nhỏ -> co giãn thoải mái
        self._normal_geo = None

        lo = QVBoxLayout(self)
        lo.setContentsMargins(12, 10, 12, 10)
        lo.setSpacing(8)

        # ---- Thanh nút ----
        bar = QHBoxLayout()
        bar.setSpacing(8)
        title = QLabel("🖼  Xem trước bố cục khung hình")
        title.setObjectName("CardTitle")
        bar.addWidget(title)
        bar.addStretch()

        self.BtnFullscreen = QPushButton("⛶  Toàn màn hình")
        self.BtnFullscreen.setStyleSheet(_push_btn_style(COLOR_PRIMARY))
        self.BtnFullscreen.setToolTip("Bật/tắt toàn màn hình (F11)")
        self.BtnFullscreen.clicked.connect(self.toggle_fullscreen)
        bar.addWidget(self.BtnFullscreen)

        self.BtnMoveScreen = QPushButton("🖥  Chuyển màn hình")
        self.BtnMoveScreen.setStyleSheet(_push_btn_style(COLOR_ACCENT))
        self.BtnMoveScreen.setToolTip("Chuyển cửa sổ sang màn hình khác")
        self.BtnMoveScreen.clicked.connect(self.move_to_next_screen)
        bar.addWidget(self.BtnMoveScreen)

        self.BtnClose = QPushButton("✕  Đóng")
        self.BtnClose.setStyleSheet(_push_btn_style(COLOR_DANGER))
        self.BtnClose.setToolTip("Đóng cửa sổ preview (Esc)")
        self.BtnClose.clicked.connect(self.close)
        bar.addWidget(self.BtnClose)
        lo.addLayout(bar)

        # ---- Canvas ----
        frame = QFrame()
        frame.setObjectName("PreviewFrame")
        frame.setStyleSheet(
            f"QFrame#PreviewFrame {{ background:{COLOR_CARD}; border:1px solid {COLOR_BORDER}; "
            f"border-radius:10px; }}")
        flo = QVBoxLayout(frame)
        flo.setContentsMargins(6, 6, 6, 6)
        self.canvas = LayoutPreviewCanvas(ref_canvas=ref_canvas)
        self.canvas.setMinimumSize(200, 200)
        flo.addWidget(self.canvas, 1)
        lo.addWidget(frame, 1)

        hint = QLabel(
            "<span style='color:#FF9466'>■</span> Vùng blur / sub &nbsp; "
            "<span style='color:#FFD700'>■</span> Ảnh PNG &nbsp;&nbsp;•&nbsp;&nbsp; "
            "Kéo cạnh/góc cửa sổ để đổi kích cỡ • F11: toàn màn hình • Esc: thoát / đóng")
        hint.setStyleSheet(f"color:{COLOR_MUTED}; font-size:11px;")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lo.addWidget(hint)

        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self, activated=self._on_escape)

    # ---------------------------------------------------
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.BtnFullscreen.setText("⛶  Toàn màn hình")
        else:
            self.showFullScreen()
            self.BtnFullscreen.setText("🗗  Thu nhỏ")

    def _on_escape(self):
        if self.isFullScreen():
            self.toggle_fullscreen()
        else:
            self.close()

    def move_to_next_screen(self):
        screens = QApplication.screens()
        if len(screens) < 2:
            return
        cur = self.screen()
        idx = screens.index(cur) if cur in screens else 0
        nxt = screens[(idx + 1) % len(screens)]
        was_full = self.isFullScreen()
        if was_full:
            self.showNormal()
        geo = nxt.availableGeometry()
        w = min(self.width(), geo.width() - 40)
        h = min(self.height(), geo.height() - 40)
        self.resize(w, h)
        self.move(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2)
        if was_full:
            self.showFullScreen()

    def showEvent(self, event):
        self.BtnMoveScreen.setVisible(len(QApplication.screens()) > 1)
        super().showEvent(event)

    def closeEvent(self, event):
        if self.isFullScreen():
            self.showNormal()
            self.BtnFullscreen.setText("⛶  Toàn màn hình")
        event.accept()
        self.closed.emit()


# ============================================================
#  CỬA SỔ CHÍNH
# ============================================================
class AutomationWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.controller = MainController()
        self.worker = None
        self.saved_config = load_saved_config()
        self.custom_font_path = None
        self._font_color = QColor("#FFFF00")
        self._outline_color = QColor("#000000")
        self._back_color = QColor("#80000000")

        self.setWindowTitle("MMO SubVideo AI - Tự Động Hóa")
        self.resize(1180, 980)
        self.setMinimumSize(980, 820)
        self.setStyleSheet(APP_STYLESHEET)

        self._preview_win = None
        self.InitUI()
        self.RestoreConfig()
        self._refresh_preview()

    # ---------------------------------------------------
    def ScanDir(self, Path, Extension):
        if not os.path.exists(Path):
            return []
        if Extension == "dir":
            return [d for d in os.listdir(Path)
                    if os.path.isdir(os.path.join(Path, d))
                    and any(f.endswith(".pth") for f in os.listdir(os.path.join(Path, d)))]
        else:
            return [f for f in os.listdir(Path) if f.lower().endswith(Extension)]

    def OnBgmToggled(self, Checked):
        self.BgmCombo.setEnabled(Checked)

    def _update_color_btn(self, btn, color):
        btn.setStyleSheet(
            f"background-color: {color.name()}; border: 1px solid {COLOR_BORDER}; border-radius: 6px;")

    def _pick_font_color(self):
        color = QColorDialog.getColor(self._font_color, self, "Chọn màu chữ")
        if color.isValid():
            self._font_color = color
            self._update_color_btn(self.FontColorBtn, color)
            self._refresh_preview()

    def _pick_outline_color(self):
        color = QColorDialog.getColor(self._outline_color, self, "Chọn màu viền")
        if color.isValid():
            self._outline_color = color
            self._update_color_btn(self.OutlineColorBtn, color)

    def _pick_back_color(self):
        color = QColorDialog.getColor(self._back_color, self, "Chọn màu nền sub")
        if color.isValid():
            self._back_color = color
            self._update_color_btn(self.BackColorBtn, color)

    def _get_font_data_for_preview(self):
        fn = self.FontCombo.currentText()
        if self.custom_font_path:
            fn = self.custom_font_path
        fs = self.FontSizeSpin.value()
        fc = self._font_color.name()
        return fn, fs, fc

    # ---------------------------------------------------
    #  PHÓNG TO PREVIEW RA CỬA SỔ RIÊNG (tự co giãn kích cỡ)
    # ---------------------------------------------------
    def _toggle_editor_window(self):
        if self._preview_win is not None and self._preview_win.isVisible():
            self._close_preview_window()
        else:
            self._open_preview_window()

    def _open_preview_window(self):
        if self._preview_win is None:
            win = PreviewWindow(self, self.LayoutPreview)
            win.closed.connect(self._on_preview_closed)
            self._preview_win = win

            # Lần đầu: ưu tiên màn hình khác với cửa sổ chính (nếu có)
            cur = self.screen()
            other = next((sc for sc in QApplication.screens() if sc != cur), None)
            geo = (other or cur).availableGeometry()
            w = min(900, geo.width() - 80)
            h = min(900, geo.height() - 80)
            win.resize(w, h)
            win.move(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2)

        win = self._preview_win
        self._refresh_preview()
        self.BtnPopOut.setText("⤡  Đóng cửa sổ preview")
        self.BtnPopOut.setStyleSheet(_push_btn_style(COLOR_DANGER))
        win.show()
        win.raise_()
        win.activateWindow()

    def _close_preview_window(self):
        win = self._preview_win
        if win is not None and win.isVisible():
            win.close()          # -> phát tín hiệu closed -> _on_preview_closed

    def _on_preview_closed(self):
        self.BtnPopOut.setText("⤢  Phóng to preview")
        self.BtnPopOut.setStyleSheet(_push_btn_style(COLOR_PRIMARY))

    def _refresh_preview(self, *_args):
        """Vẽ lại canvas xem trước gộp (phụ đề + blur + PNG)."""
        canvas = getattr(self, "LayoutPreview", None)
        if canvas is None:
            return
        # Các widget có thể chưa được tạo xong khi đang dựng UI
        needed = ("BlurStartSlider", "BlurEndSlider", "PngPosXSlider", "PngPosYSlider",
                  "PngWidthSlider", "PngAnchorCombo", "PngPathEdit", "PngOverlayCheck",
                  "PngFullVideoCheck", "BlurCheck", "AspectRatioCombo", "FontCombo",
                  "FontSizeSpin")
        if not all(hasattr(self, n) for n in needed):
            return
        fn, fs, fc = self._get_font_data_for_preview()
        has_sub = self.HasSubtitleCheck.isChecked() if hasattr(self, "HasSubtitleCheck") else True
        state = dict(
            blur_on=self.BlurCheck.isChecked(),
            blur_start=self.BlurStartSlider.value(),
            blur_end=self.BlurEndSlider.value(),
            aspect=self.AspectRatioCombo.currentText(),
            has_sub=has_sub,
            font_name=fn, font_size=fs, font_color=fc,
            png_on=self.PngOverlayCheck.isChecked(),
            png_full=self.PngFullVideoCheck.isChecked(),
            png_path=self.PngPathEdit.text().strip(),
            pos_x=self.PngPosXSlider.value(),
            pos_y=self.PngPosYSlider.value(),
            width_percent=self.PngWidthSlider.value(),
            anchor=self.PngAnchorCombo.currentText(),
        )
        canvas.set_state(**state)
        win = getattr(self, "_preview_win", None)
        if win is not None:
            win.canvas.set_state(**state)

    def _on_blur_changed(self, *_args):
        start_val = self.BlurStartSlider.value()
        end_val = self.BlurEndSlider.value()
        if start_val >= end_val:
            if self.sender() == self.BlurStartSlider:
                self.BlurStartSlider.setValue(end_val - 1)
                return
            else:
                self.BlurEndSlider.setValue(start_val + 1)
                return
        self.BlurStartLabel.setText(f"{start_val}%")
        self.BlurEndLabel.setText(f"{end_val}%")
        self._refresh_preview()

    def BrowseFont(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Chọn Font Chữ")
        dialog.resize(420, 320)
        dialog.setStyleSheet(f"QDialog {{ background:{COLOR_BG}; }}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        layout.addWidget(_section_label("FONT HỆ THỐNG"))
        system_fonts = get_system_fonts()
        font_combo = QComboBox()
        font_combo.addItems(system_fonts)
        current = self.FontCombo.currentText()
        idx = font_combo.findText(current)
        if idx >= 0:
            font_combo.setCurrentIndex(idx)
        layout.addWidget(font_combo)

        layout.addWidget(_section_label("HOẶC FILE .TTF BÊN NGOÀI"))
        btn_browse = QPushButton("📁  Chọn file font...")
        btn_browse.setStyleSheet(_push_btn_style(COLOR_ACCENT))
        ext_font_path = [None]

        def browse_external():
            path, _ = QFileDialog.getOpenFileName(
                dialog, "Chọn file font", "", "TrueType Font (*.ttf);;All files (*)")
            if path:
                ext_font_path[0] = path
                font_name = os.path.splitext(os.path.basename(path))[0]
                font_combo.setCurrentText(font_name)
                QMessageBox.information(dialog, "Đã chọn", f"Font: {font_name}\n{path}")

        btn_browse.clicked.connect(browse_external)
        layout.addWidget(btn_browse)
        layout.addStretch()

        btn_ok = QPushButton("Áp dụng")
        btn_ok.setStyleSheet(_push_btn_style(COLOR_PRIMARY))

        def apply_font():
            if ext_font_path[0]:
                self.FontCombo.setCurrentText(os.path.splitext(os.path.basename(ext_font_path[0]))[0])
                self.custom_font_path = ext_font_path[0]
            else:
                self.FontCombo.setCurrentText(font_combo.currentText())
                self.custom_font_path = None
            self._refresh_preview()
            dialog.accept()

        btn_ok.clicked.connect(apply_font)
        layout.addWidget(btn_ok)
        dialog.exec()

    # ---------------------------------------------------
    #  XÂY DỰNG GIAO DIỆN
    # ---------------------------------------------------
    def InitUI(self):
        mw = QWidget()
        self.setCentralWidget(mw)
        root = QVBoxLayout(mw)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        # ===== HÀNG TRÊN: FILE + CẤU HÌNH CHẠY (luôn hiển thị) =====
        top_card, top_body = _make_card("Nguồn dữ liệu & Cấu hình chạy", "📂", show_title=False)
        top_lo = QHBoxLayout()
        top_lo.setSpacing(20)
        top_body.addLayout(top_lo)

        file_box = QVBoxLayout()
        file_box.setSpacing(8)
        file_box.addWidget(_section_label("DANH SÁCH LINK / VIDEO (.txt)"))
        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        self.FilePathInput = QLineEdit()
        self.FilePathInput.setPlaceholderText("Chọn file .txt chứa danh sách link hoặc đường dẫn video...")
        bb = QPushButton("Chọn file")
        bb.setStyleSheet(_push_btn_style(COLOR_ACCENT))
        bb.clicked.connect(self.BrowseFile)
        file_row.addWidget(self.FilePathInput, 1)
        file_row.addWidget(bb)
        file_box.addLayout(file_row)
        top_lo.addLayout(file_box, 2)

        sep = QFrame()
        sep.setObjectName("VSep")
        sep.setFrameShape(QFrame.Shape.VLine)
        top_lo.addWidget(sep)

        run_box = QVBoxLayout()
        run_box.setSpacing(8)
        run_box.addWidget(_section_label("THAM SỐ CHẠY"))
        run_row = QHBoxLayout()
        run_row.setSpacing(8)
        run_row.addWidget(QLabel("Bắt đầu từ:"))
        self.StartIndexSpin = QSpinBox()
        self.StartIndexSpin.setRange(1, 999999)
        self.StartIndexSpin.setValue(1)
        run_row.addWidget(self.StartIndexSpin)
        run_row.addSpacing(10)
        run_row.addWidget(QLabel("Song song:"))
        self.ParallelSpin = QSpinBox()
        self.ParallelSpin.setRange(1, 10)
        self.ParallelSpin.setValue(2)
        run_row.addWidget(self.ParallelSpin)
        run_box.addLayout(run_row)
        top_lo.addLayout(run_box, 1)

        root.addWidget(top_card)

        # ===== TABS NỘI DUNG CHI TIẾT =====
        tabs = QTabWidget()
        tabs.addTab(_wrap_scroll(self._build_voice_tab()), "🎙  Giọng nói && Âm thanh")
        tabs.addTab(_wrap_scroll(self._build_video_tab()), "🌐  Dịch thuật && Phụ đề")
        tabs.addTab(_wrap_scroll(self._build_process_tab()), "⚙️  Xử lý video && Phần cứng")
        root.addWidget(tabs, 5)

        # ===== NÚT CẤU HÌNH =====
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.BtnSaveConfig = QPushButton("💾  Lưu cấu hình")
        self.BtnSaveConfig.setStyleSheet(_push_btn_style(COLOR_PRIMARY))
        self.BtnSaveConfig.clicked.connect(self.SaveCurrentConfig)
        btn_row.addWidget(self.BtnSaveConfig)

        self.BtnLoadConfig = QPushButton("↺  Đặt lại")
        self.BtnLoadConfig.setStyleSheet(_push_btn_style("#9AA3B2"))
        self.BtnLoadConfig.clicked.connect(self.ResetConfig)
        btn_row.addWidget(self.BtnLoadConfig)

        self.BtnExportConfig = QPushButton("⭳  Xuất config")
        self.BtnExportConfig.setStyleSheet(_push_btn_style(COLOR_SUCCESS))
        self.BtnExportConfig.clicked.connect(self.ExportConfig)
        btn_row.addWidget(self.BtnExportConfig)

        self.BtnImportConfig = QPushButton("⭱  Nhập config")
        self.BtnImportConfig.setStyleSheet(_push_btn_style("#8B5CF6"))
        self.BtnImportConfig.clicked.connect(self.ImportConfig)
        btn_row.addWidget(self.BtnImportConfig)
        btn_row.addStretch()
        root.addLayout(btn_row)

        # ===== NÚT BẮT ĐẦU =====
        self.BtnStart = QPushButton("▶   BẮT ĐẦU CHẠY HÀNG LOẠT")
        self.BtnStart.setMinimumHeight(48)
        self.BtnStart.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {COLOR_WARN}, stop:1 #EA580C); color:white; font-weight:700; "
            f"font-size:15px; border:none; border-radius:10px; }}"
            f"QPushButton:hover {{ background:#EA580C; }}"
            f"QPushButton:disabled {{ background:#C9CDD6; color:#F2F2F2; }}")
        self.BtnStart.clicked.connect(self.StartAutomation)
        root.addWidget(self.BtnStart)

        # ===== PROGRESS =====
        self.Progress = QProgressBar()
        self.Progress.setFormat("%p%  •  %v/%m video")
        root.addWidget(self.Progress)

        # ===== LOG =====
        log_head = QHBoxLayout()
        lgl = QLabel("🧾  Nhật ký tiến trình")
        lgl.setStyleSheet(f"font-weight:700; color:{COLOR_PRIMARY_DARK};")
        log_head.addWidget(lgl)
        log_head.addStretch()
        root.addLayout(log_head)

        self.LogArea = QTextEdit()
        self.LogArea.setObjectName("LogArea")
        self.LogArea.setReadOnly(True)
        self.LogArea.setMinimumHeight(110)
        self.LogArea.setMaximumHeight(130)
        root.addWidget(self.LogArea)

    # ---------------------------------------------------
    #  TAB 1: GIỌNG NÓI & ÂM THANH
    # ---------------------------------------------------
    def _build_voice_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(6, 14, 6, 6)
        outer.setSpacing(14)
        cols = QHBoxLayout()
        cols.setSpacing(18)

        # ---- Giọng nói ----
        vg, vl = _make_card("Giọng nói", "🗣")
        vl.setSpacing(12)

        vl.addWidget(_section_label("NGUỒN GIỌNG NÓI"))
        rr = QHBoxLayout()
        rr.setSpacing(10)
        self.RadioGtts = QRadioButton("GTTS")
        self.RadioEdge = QRadioButton("Edge")
        self.RadioTikTok = QRadioButton("TikTok")
        self.RadioVietNeu = QRadioButton("VN Cloud")
        self.RadioRvc = QRadioButton("RVC")
        self.RadioEdge.setChecked(True)
        for r in (self.RadioGtts, self.RadioEdge, self.RadioTikTok, self.RadioVietNeu, self.RadioRvc):
            rr.addWidget(r)
        vl.addLayout(rr)

        tiktok_layout = QHBoxLayout()
        tiktok_layout.setSpacing(8)
        tiktok_layout.addWidget(QLabel("TikTok Voice:"))
        self.TikTokVoiceCombo = QComboBox()
        self.TikTokVoiceCombo.addItems(["cutefemale", "confidentmale"])
        self.TikTokVoiceCombo.setCurrentText("cutefemale")
        self.TikTokVoiceCombo.setEnabled(False)
        tiktok_layout.addWidget(self.TikTokVoiceCombo)
        tiktok_layout.addStretch()
        vl.addLayout(tiktok_layout)

        vc1 = QHBoxLayout()
        vc1.setSpacing(8)
        vc1.addWidget(QLabel("Edge:"))
        self.EdgeVoiceCombo = QComboBox()
        self.EdgeVoiceCombo.addItems(["vi-VN-HoaiMyNeural (Nữ)", "vi-VN-NamMinhNeural (Nam)"])
        vc1.addWidget(self.EdgeVoiceCombo, 1)
        vl.addLayout(vc1)

        vc2 = QHBoxLayout()
        vc2.setSpacing(8)
        vc2.addWidget(QLabel("GCloud:"))
        self.NeutralVoiceCombo = QComboBox()
        self.NeutralVoiceCombo.addItems(["vi-VN-Wavenet-C (Nam)", "vi-VN-Wavenet-A (Nữ)", "vi-VN-Neural2-A (Nữ)", "vi-VN-Neural2-B (Nam)"])
        vc2.addWidget(self.NeutralVoiceCombo, 1)
        vl.addLayout(vc2)

        vl.addWidget(_section_label("RVC (VOICE CLONE)"))
        rv1 = QHBoxLayout()
        rv1.setSpacing(8)
        rv1.addWidget(QLabel("Engine:"))
        self.RvcBaseCombo = QComboBox()
        self.RvcBaseCombo.addItems(["Edge TTS", "Google TTS Free", "Google Cloud Token"])
        self.RvcBaseCombo.setEnabled(False)
        rv1.addWidget(self.RvcBaseCombo, 1)
        rv1.addSpacing(6)
        rv1.addWidget(QLabel("Model:"))
        self.ModelCombo = QComboBox()
        self.ModelCombo.addItems(self.ScanDir("rvc", "dir"))
        self.ModelCombo.setEnabled(False)
        rv1.addWidget(self.ModelCombo, 1)
        vl.addLayout(rv1)

        rv2 = QHBoxLayout()
        rv2.setSpacing(8)
        rv2.addWidget(QLabel("Mode:"))
        self.RvcModeCombo = QComboBox()
        self.RvcModeCombo.addItems(["docker", "native"])
        self.RvcModeCombo.setEnabled(False)
        rv2.addWidget(self.RvcModeCombo, 1)
        rv2.addSpacing(6)
        rv2.addWidget(QLabel("F0 Key:"))
        self.F0Spin = QSpinBox()
        self.F0Spin.setRange(-24, 24)
        self.F0Spin.setValue(8)
        rv2.addWidget(self.F0Spin, 1)
        vl.addLayout(rv2)

        def update_voice_ui():
            ir = self.RadioRvc.isChecked()
            self.RvcBaseCombo.setEnabled(ir)
            self.ModelCombo.setEnabled(ir)
            self.RvcModeCombo.setEnabled(ir)
            self.TikTokVoiceCombo.setEnabled(self.RadioTikTok.isChecked())
            if ir:
                self.F0Spin.setValue(4)
            elif self.RadioGtts.isChecked():
                self.F0Spin.setValue(8)
            else:
                self.F0Spin.setValue(0)

        self.RadioGtts.toggled.connect(update_voice_ui)
        self.RadioEdge.toggled.connect(update_voice_ui)
        self.RadioTikTok.toggled.connect(update_voice_ui)
        self.RadioVietNeu.toggled.connect(update_voice_ui)
        self.RadioRvc.toggled.connect(update_voice_ui)

        vl.addWidget(_section_label("TỐC ĐỘ ĐỌC"))
        r0 = QHBoxLayout()
        r0.setSpacing(8)
        r0.addWidget(QLabel("EdgeRate:"))
        self.EdgeRateInput = QLineEdit("+25%")
        self.EdgeRateInput.setFixedWidth(70)
        r0.addWidget(self.EdgeRateInput)
        r0.addStretch()
        vl.addLayout(r0)

        r1 = QHBoxLayout()
        r1.setSpacing(8)
        r1.addWidget(QLabel("Voice:"))
        self.VoiceRateSlider = QSlider(Qt.Orientation.Horizontal)
        self.VoiceRateSlider.setRange(5, 30)
        self.VoiceRateSlider.setValue(16)
        self.VoiceRateLabel = QLabel("1.6")
        self.VoiceRateLabel.setFixedWidth(30)
        self.VoiceRateSlider.valueChanged.connect(lambda v: self.VoiceRateLabel.setText(f"{v/10.0}"))
        r1.addWidget(self.VoiceRateSlider, 1)
        r1.addWidget(self.VoiceRateLabel)
        vl.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setSpacing(8)
        r2.addWidget(QLabel("GTTS:"))
        self.GttsRateSlider = QSlider(Qt.Orientation.Horizontal)
        self.GttsRateSlider.setRange(5, 30)
        self.GttsRateSlider.setValue(19)
        self.GttsRateLabel = QLabel("1.9")
        self.GttsRateLabel.setFixedWidth(30)
        self.GttsRateSlider.valueChanged.connect(lambda v: self.GttsRateLabel.setText(f"{v/10.0}"))
        r2.addWidget(self.GttsRateSlider, 1)
        r2.addWidget(self.GttsRateLabel)
        vl.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setSpacing(8)
        r3.addWidget(QLabel("Cloud:"))
        self.DVoiceRateSlider = QSlider(Qt.Orientation.Horizontal)
        self.DVoiceRateSlider.setRange(5, 30)
        self.DVoiceRateSlider.setValue(10)
        self.DVoiceRateLabel = QLabel("1.0")
        self.DVoiceRateLabel.setFixedWidth(30)
        self.DVoiceRateSlider.valueChanged.connect(lambda v: self.DVoiceRateLabel.setText(f"{v/10.0}"))
        r3.addWidget(self.DVoiceRateSlider, 1)
        r3.addWidget(self.DVoiceRateLabel)
        vl.addLayout(r3)

        cols.addWidget(vg, 3)

        # ---- Âm thanh ----
        ag, al = _make_card("Âm thanh gốc & Nhạc nền", "🔊")
        al.setSpacing(12)
        al.addWidget(_section_label("XỬ LÝ ÂM GỐC"))
        arow = QHBoxLayout()
        arow.setSpacing(10)
        self.RadioMute = QRadioButton("Tắt tiếng")
        self.RadioDuck = QRadioButton("Giảm âm")
        self.RadioDuck.setChecked(True)
        arow.addWidget(self.RadioMute)
        arow.addWidget(self.RadioDuck)
        arow.addStretch()
        al.addLayout(arow)

        al.addWidget(_section_label("NHẠC NỀN (BGM)"))
        brow = QHBoxLayout()
        brow.setSpacing(8)
        self.BgmCheck = QCheckBox("Bật nhạc nền")
        brow.addWidget(self.BgmCheck)
        brow.addStretch()
        al.addLayout(brow)
        self.BgmCombo = QComboBox()
        self.BgmCombo.addItems(self.ScanDir("bgm", (".mp3", ".wav", ".m4a")))
        self.BgmCombo.setEnabled(False)
        self.BgmCheck.setEnabled(self.BgmCombo.count() > 0)
        if self.BgmCombo.count() == 0:
            self.BgmCheck.setToolTip("Thêm file nhạc vào thư mục bgm để bật tùy chọn này")
        self.BgmCheck.toggled.connect(self.OnBgmToggled)
        al.addWidget(self.BgmCombo)
        al.addStretch()

        cols.addWidget(ag, 2)
        outer.addLayout(cols)
        outer.addStretch()
        return page

    # ---------------------------------------------------
    #  TAB 2: DỊCH THUẬT & PHỤ ĐỀ
    # ---------------------------------------------------
    def _build_video_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(6, 14, 6, 6)
        outer.setSpacing(14)

        # ---- Dịch thuật ----
        tg, tl = _make_card("Dịch thuật", "🌐")
        tl.setSpacing(12)

        tr0 = QHBoxLayout()
        tr0.setSpacing(14)
        self.RadioFilter = QRadioButton("Bộ lọc")
        self.RadioGemini = QRadioButton("Gemini AI")
        self.RadioFilter.setChecked(True)
        tr0.addWidget(self.RadioFilter)
        tr0.addWidget(self.RadioGemini)
        tr0.addStretch()
        tl.addLayout(tr0)

        tr1 = QHBoxLayout()
        tr1.setSpacing(8)
        tr1.addWidget(QLabel("Kiểu lọc (Bộ lọc):"))
        self.StyleCombo = QComboBox()
        self.StyleCombo.addItems(["tinh_cam", "hai_huoc", "giang_ho", "xa_giao"])
        self.RadioGemini.toggled.connect(lambda c: self.StyleCombo.setEnabled(not c))
        tr1.addWidget(self.StyleCombo, 1)
        tr1.addSpacing(10)
        tr1.addWidget(QLabel("Ngôn ngữ nguồn:"))
        self.LangCombo = QComboBox()
        self.LangCombo.addItems(["zh", "en", "ja", "ko", "vi"])
        tr1.addWidget(self.LangCombo, 1)
        tl.addLayout(tr1)

        tr2 = QHBoxLayout()
        tr2.setSpacing(8)
        tr2.addWidget(QLabel("Model STT:"))
        self.SttModelCombo = QComboBox()
        self.SttModelCombo.addItems(["tiny", "base", "small", "medium", "large-v3"])
        self.SttModelCombo.setCurrentText("small")
        tr2.addWidget(self.SttModelCombo, 1)
        tr2.addStretch(1)
        tl.addLayout(tr2)

        outer.addWidget(tg)

        # ---- Video & Phụ đề ----
        vg2, vl2 = _make_card("Video & Phụ đề", "🎞")
        vl2.setSpacing(14)

        vl2.addWidget(_section_label("HIỂN THỊ CHUNG"))
        vr1b = QHBoxLayout()
        vr1b.setSpacing(8)
        vr1b.addWidget(QLabel("Tỷ lệ khung hình:"))
        self.AspectRatioCombo = QComboBox()
        self.AspectRatioCombo.addItems(["auto", "16:9", "9:16"])
        self.AspectRatioCombo.setCurrentText("auto")
        vr1b.addWidget(self.AspectRatioCombo)
        self.AspectRatioCombo.currentTextChanged.connect(self._refresh_preview)
        vr1b.addSpacing(16)
        vr1b.addWidget(QLabel("Cỡ chữ phụ đề:"))
        self.FontSizeSpin = QSpinBox()
        self.FontSizeSpin.setRange(16, 60)
        self.FontSizeSpin.setValue(32)
        self.FontSizeSpin.valueChanged.connect(self._refresh_preview)
        vr1b.addWidget(self.FontSizeSpin)
        vr1b.addStretch()
        vl2.addLayout(vr1b)

        vr2 = QHBoxLayout()
        vr2.setSpacing(8)
        vr2.addWidget(QLabel("Vị trí phụ đề:"))
        self.SubPosLabel = QLabel("Tự động (theo vùng blur)")
        self.SubPosLabel.setStyleSheet(f"color:{COLOR_MUTED}; font-style:italic;")
        vr2.addWidget(self.SubPosLabel)
        vr2.addStretch()
        vl2.addLayout(vr2)

        # ============================================================
        #  BỐ CỤC KHUNG HÌNH: PHỤ ĐỀ + VÙNG BLUR + PNG  (1 giao diện duy nhất)
        #  Trái: xem trước trực tiếp | Phải: toàn bộ thông số
        # ============================================================
        effects_group = QGroupBox("Bố cục khung hình: Phụ đề • Vùng blur • Ảnh PNG")
        effects_group.setObjectName("ImageEffectsGroup")
        effects_group.setStyleSheet(
            f"QGroupBox {{ border:1px solid {COLOR_BORDER}; border-radius:8px; "
            f"margin-top:8px; padding:12px 8px 8px 8px; font-weight:600; }} "
            f"QGroupBox::title {{ subcontrol-origin:margin; left:10px; padding:0 5px; "
            f"color:{COLOR_PRIMARY_DARK}; }}"
        )
        lg = QHBoxLayout(effects_group)
        lg.setContentsMargins(10, 14, 10, 10)
        lg.setSpacing(16)

        # ---- Cột trái: xem trước trực tiếp ----
        prev_col = QVBoxLayout()
        prev_col.setSpacing(6)

        zoom_row = QHBoxLayout()
        zoom_row.addStretch()
        self.BtnPopOut = QPushButton("⤢  Phóng to preview")
        self.BtnPopOut.setStyleSheet(_push_btn_style(COLOR_PRIMARY))
        self.BtnPopOut.setToolTip(
            "Mở phần xem trước ở cửa sổ riêng, kéo cạnh/góc để đổi kích cỡ tự do\n"
            "(có nút Toàn màn hình / Chuyển màn hình)")
        self.BtnPopOut.clicked.connect(self._toggle_editor_window)
        zoom_row.addWidget(self.BtnPopOut)
        prev_col.addLayout(zoom_row)

        prev_frame = QFrame()
        prev_frame.setObjectName("PreviewFrame")
        prev_frame.setStyleSheet(
            f"QFrame#PreviewFrame {{ background:{COLOR_CARD}; border:1px solid {COLOR_BORDER}; "
            f"border-radius:10px; }}")
        pf_lo = QVBoxLayout(prev_frame)
        pf_lo.setContentsMargins(6, 6, 6, 6)
        self.LayoutPreview = LayoutPreviewCanvas()
        pf_lo.addWidget(self.LayoutPreview, 1)
        prev_col.addWidget(prev_frame, 1)
        legend = QLabel(
            "<span style='color:#FF9466'>■</span> Vùng blur / sub &nbsp; "
            "<span style='color:#FFD700'>■</span> Ảnh PNG")
        legend.setStyleSheet(f"color:{COLOR_MUTED}; font-size:11px;")
        legend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prev_col.addWidget(legend)
        lg.addLayout(prev_col, 2)

        # ---- Cột phải: thông số ----
        ctl = QVBoxLayout()
        ctl.setSpacing(8)
        lg.addLayout(ctl, 3)

        # --- 1) PHỤ ĐỀ ---
        ctl.addWidget(_section_label("① PHỤ ĐỀ: FONT & MÀU SẮC"))
        vr4 = QHBoxLayout()
        vr4.setSpacing(8)
        vr4.addWidget(QLabel("Font:"))
        self.FontCombo = QComboBox()
        system_fonts = get_system_fonts()
        preferred = ["Arial", "Times New Roman", "Tahoma", "Verdana", "Calibri",
                      "Roboto", "Noto Sans", "Open Sans", "DejaVu Sans", "Ubuntu"]
        available = [f for f in preferred if f in system_fonts]
        if not available:
            available = system_fonts[:20]
        self.FontCombo.addItems(available)
        if "Arial" in available:
            self.FontCombo.setCurrentText("Arial")
        vr4.addWidget(self.FontCombo, 1)
        self.BtnBrowseFont = QPushButton("Chọn font...")
        self.BtnBrowseFont.setStyleSheet(_push_btn_style(COLOR_ACCENT))
        self.BtnBrowseFont.clicked.connect(self.BrowseFont)
        self.FontCombo.currentTextChanged.connect(self._refresh_preview)
        vr4.addWidget(self.BtnBrowseFont)
        ctl.addLayout(vr4)

        vr5 = QHBoxLayout()
        vr5.setSpacing(10)
        vr5.addWidget(QLabel("Màu chữ:"))
        self.FontColorBtn = QPushButton()
        self.FontColorBtn.setFixedSize(48, 28)
        self._update_color_btn(self.FontColorBtn, self._font_color)
        self.FontColorBtn.clicked.connect(self._pick_font_color)
        vr5.addWidget(self.FontColorBtn)

        vr5.addSpacing(18)
        vr5.addWidget(QLabel("Viền:"))
        self.OutlineColorBtn = QPushButton()
        self.OutlineColorBtn.setFixedSize(48, 28)
        self._update_color_btn(self.OutlineColorBtn, self._outline_color)
        self.OutlineColorBtn.clicked.connect(self._pick_outline_color)
        vr5.addWidget(self.OutlineColorBtn)

        vr5.addSpacing(18)
        vr5.addWidget(QLabel("Nền phụ đề:"))
        self.SubBgCheck = QCheckBox("Bật")
        self.SubBgCheck.setChecked(True)
        vr5.addWidget(self.SubBgCheck)
        self.BackColorBtn = QPushButton()
        self.BackColorBtn.setFixedSize(48, 28)
        self._update_color_btn(self.BackColorBtn, self._back_color)
        self.BackColorBtn.clicked.connect(self._pick_back_color)
        vr5.addWidget(self.BackColorBtn)
        vr5.addStretch()
        ctl.addLayout(vr5)

        sep_a = QFrame()
        sep_a.setObjectName("CardSep")
        sep_a.setFrameShape(QFrame.Shape.HLine)
        ctl.addWidget(sep_a)

        # --- 2) VÙNG BLUR / VỊ TRÍ PHỤ ĐỀ ---
        ctl.addWidget(_section_label("② VÙNG BLUR / VỊ TRÍ PHỤ ĐỀ"))
        blur_toggle_row = QHBoxLayout()
        self.BlurCheck = QCheckBox("Làm mờ phụ đề cũ")
        self.BlurCheck.setChecked(True)
        self.BlurCheck.toggled.connect(self._refresh_preview)
        blur_toggle_row.addWidget(self.BlurCheck)
        blur_toggle_row.addStretch()
        ctl.addLayout(blur_toggle_row)

        b1 = QHBoxLayout()
        b1.setSpacing(8)
        b1.addWidget(QLabel("Bắt đầu:"))
        self.BlurStartSlider = QSlider(Qt.Orientation.Horizontal)
        self.BlurStartSlider.setRange(50, 95)
        self.BlurStartSlider.setValue(80)
        self.BlurStartLabel = QLabel("80%")
        self.BlurStartLabel.setFixedWidth(40)
        self.BlurStartSlider.valueChanged.connect(self._on_blur_changed)
        b1.addWidget(self.BlurStartSlider, 1)
        b1.addWidget(self.BlurStartLabel)
        ctl.addLayout(b1)

        b2 = QHBoxLayout()
        b2.setSpacing(8)
        b2.addWidget(QLabel("Kết thúc:"))
        self.BlurEndSlider = QSlider(Qt.Orientation.Horizontal)
        self.BlurEndSlider.setRange(55, 100)
        self.BlurEndSlider.setValue(95)
        self.BlurEndLabel = QLabel("95%")
        self.BlurEndLabel.setFixedWidth(40)
        self.BlurEndSlider.valueChanged.connect(self._on_blur_changed)
        b2.addWidget(self.BlurEndSlider, 1)
        b2.addWidget(self.BlurEndLabel)
        ctl.addLayout(b2)

        b3 = QHBoxLayout()
        b3.setSpacing(8)
        b3.addWidget(QLabel("Cường độ:"))
        self.BlurIntensitySlider = QSlider(Qt.Orientation.Horizontal)
        self.BlurIntensitySlider.setRange(1, 15)
        self.BlurIntensitySlider.setValue(10)
        self.BlurIntensityLabel = QLabel("10")
        self.BlurIntensityLabel.setFixedWidth(40)
        self.BlurIntensitySlider.valueChanged.connect(lambda v: self.BlurIntensityLabel.setText(str(v)))
        b3.addWidget(self.BlurIntensitySlider, 1)
        b3.addWidget(self.BlurIntensityLabel)
        ctl.addLayout(b3)

        sep_b = QFrame()
        sep_b.setObjectName("CardSep")
        sep_b.setFrameShape(QFrame.Shape.HLine)
        ctl.addWidget(sep_b)

        # --- 3) PNG OVERLAY ---
        ctl.addWidget(_section_label("③ ẢNH PNG OVERLAY"))
        png_row1 = QHBoxLayout()
        png_row1.setSpacing(8)
        self.PngOverlayCheck = QCheckBox("Bật chèn ảnh PNG")
        self.PngOverlayCheck.setChecked(False)
        png_row1.addWidget(self.PngOverlayCheck)
        self.PngFullVideoCheck = QCheckBox("Kéo dài toàn bộ video")
        self.PngFullVideoCheck.setChecked(False)
        png_row1.addWidget(self.PngFullVideoCheck)
        png_row1.addStretch()
        ctl.addLayout(png_row1)

        png_file_row = QHBoxLayout()
        png_file_row.setSpacing(8)
        self.PngPathEdit = QLineEdit()
        self.PngPathEdit.setPlaceholderText("Chọn file PNG...")
        self.PngPathEdit.setReadOnly(True)
        self.PngPathEdit.textChanged.connect(self._refresh_preview)
        self.BtnBrowsePng = QPushButton("📁  Chọn PNG")
        self.BtnBrowsePng.setStyleSheet(_push_btn_style(COLOR_ACCENT))
        self.BtnBrowsePng.clicked.connect(self._browse_png)
        png_file_row.addWidget(self.PngPathEdit, 1)
        png_file_row.addWidget(self.BtnBrowsePng)
        ctl.addLayout(png_file_row)

        png_pos_row = QHBoxLayout()
        png_pos_row.setSpacing(8)
        png_pos_row.addWidget(QLabel("Vị trí X%:"))
        self.PngPosXSlider = QSlider(Qt.Orientation.Horizontal)
        self.PngPosXSlider.setRange(0, 100)
        self.PngPosXSlider.setValue(50)
        self.PngPosXLabel = QLabel("50%")
        self.PngPosXLabel.setFixedWidth(34)
        self.PngPosXSlider.valueChanged.connect(lambda v: self._on_png_slider_changed(v, "pos_x"))
        png_pos_row.addWidget(self.PngPosXSlider, 1)
        png_pos_row.addWidget(self.PngPosXLabel)
        ctl.addLayout(png_pos_row)

        png_pos_row2 = QHBoxLayout()
        png_pos_row2.setSpacing(8)
        png_pos_row2.addWidget(QLabel("Vị trí Y%:"))
        self.PngPosYSlider = QSlider(Qt.Orientation.Horizontal)
        self.PngPosYSlider.setRange(0, 100)
        self.PngPosYSlider.setValue(10)
        self.PngPosYLabel = QLabel("10%")
        self.PngPosYLabel.setFixedWidth(34)
        self.PngPosYSlider.valueChanged.connect(lambda v: self._on_png_slider_changed(v, "pos_y"))
        png_pos_row2.addWidget(self.PngPosYSlider, 1)
        png_pos_row2.addWidget(self.PngPosYLabel)
        ctl.addLayout(png_pos_row2)

        png_size_row = QHBoxLayout()
        png_size_row.setSpacing(8)
        png_size_row.addWidget(QLabel("Rộng%:"))
        self.PngWidthSlider = QSlider(Qt.Orientation.Horizontal)
        self.PngWidthSlider.setRange(5, 500)
        self.PngWidthSlider.setValue(40)
        self.PngWidthLabel = QLabel("40%")
        self.PngWidthLabel.setFixedWidth(34)
        self.PngWidthSlider.valueChanged.connect(lambda v: self._on_png_slider_changed(v, "width"))
        png_size_row.addWidget(self.PngWidthSlider, 1)
        png_size_row.addWidget(self.PngWidthLabel)
        ctl.addLayout(png_size_row)

        png_time_row = QHBoxLayout()
        png_time_row.setSpacing(8)
        png_time_row.addWidget(QLabel("Bắt đầu (s):"))
        self.PngStartTimeSpin = QSpinBox()
        self.PngStartTimeSpin.setRange(0, 9999)
        self.PngStartTimeSpin.setValue(0)
        self.PngStartTimeSpin.setSuffix(" s")
        png_time_row.addWidget(self.PngStartTimeSpin)
        png_time_row.addSpacing(6)
        png_time_row.addWidget(QLabel("Kết thúc (s):"))
        self.PngEndTimeSpin = QSpinBox()
        self.PngEndTimeSpin.setRange(0, 9999)
        self.PngEndTimeSpin.setValue(0)
        self.PngEndTimeSpin.setSuffix(" s")
        png_time_row.addWidget(self.PngEndTimeSpin)
        png_time_row.addSpacing(10)
        png_time_row.addWidget(QLabel("Anchor:"))
        self.PngAnchorCombo = QComboBox()
        self.PngAnchorCombo.addItems(["center", "top_left"])
        self.PngAnchorCombo.setCurrentText("center")
        self.PngAnchorCombo.currentTextChanged.connect(self._refresh_preview)
        png_time_row.addWidget(self.PngAnchorCombo)
        png_time_row.addStretch()
        ctl.addLayout(png_time_row)
        ctl.addStretch()

        vl2.addWidget(effects_group)
        self.EditorGroup = effects_group

        self.PngOverlayCheck.toggled.connect(self._update_png_controls_enabled)
        self.PngFullVideoCheck.toggled.connect(self._update_png_controls_enabled)
        self.PngOverlayCheck.toggled.connect(self._refresh_preview)
        self.PngFullVideoCheck.toggled.connect(self._refresh_preview)
        self.SubBgCheck.toggled.connect(self.BackColorBtn.setEnabled)
        self._update_png_controls_enabled()
        self.BackColorBtn.setEnabled(self.SubBgCheck.isChecked())

        # HasSubtitle checkbox
        sep4 = QFrame()
        sep4.setObjectName("CardSep")
        sep4.setFrameShape(QFrame.Shape.HLine)
        vl2.addWidget(sep4)

        sub_opt_row = QHBoxLayout()
        sub_opt_row.setSpacing(8)
        self.HasSubtitleCheck = QCheckBox("Có phụ đề")
        self.HasSubtitleCheck.setChecked(True)
        self.HasSubtitleCheck.toggled.connect(self._refresh_preview)
        sub_opt_row.addWidget(self.HasSubtitleCheck)
        sub_opt_row.addStretch()
        vl2.addLayout(sub_opt_row)

        outer.addWidget(vg2, 1)
        outer.addStretch()
        return page

    # ---------------------------------------------------
    #  TAB 3: XỬ LÝ VIDEO & PHẦN CỨNG
    # ---------------------------------------------------
    def _build_process_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(6, 14, 6, 6)
        outer.setSpacing(14)
        cols = QHBoxLayout()
        cols.setSpacing(18)

        # ---- Xử lý video ----
        vg3, vg3l = _make_card("Xử lý video", "🎛")
        vg3l.setSpacing(14)

        vg3l.addWidget(_section_label("ĐỘ SÁNG"))
        br_row = QHBoxLayout()
        br_row.setSpacing(8)
        br_row.addWidget(QLabel("−100"))
        self.BrightnessSlider = QSlider(Qt.Orientation.Horizontal)
        self.BrightnessSlider.setRange(-100, 100)
        self.BrightnessSlider.setValue(0)
        self.BrightnessLabel = QLabel("0")
        self.BrightnessLabel.setFixedWidth(34)
        self.BrightnessSlider.valueChanged.connect(lambda v: self.BrightnessLabel.setText(str(v)))
        br_row.addWidget(self.BrightnessSlider, 1)
        br_row.addWidget(QLabel("+100"))
        br_row.addSpacing(6)
        br_row.addWidget(self.BrightnessLabel)
        vg3l.addLayout(br_row)

        sep3 = QFrame()
        sep3.setObjectName("CardSep")
        sep3.setFrameShape(QFrame.Shape.HLine)
        vg3l.addWidget(sep3)

        vg3l.addWidget(_section_label("CẮT ĐẦU / CUỐI VIDEO"))
        cut_row1 = QHBoxLayout()
        cut_row1.setSpacing(8)
        cut_row1.addWidget(QLabel("Cắt đầu:"))
        self.CutStartSpin = QSpinBox()
        self.CutStartSpin.setRange(0, 600)
        self.CutStartSpin.setValue(0)
        self.CutStartSpin.setSuffix(" giây")
        cut_row1.addWidget(self.CutStartSpin, 1)
        vg3l.addLayout(cut_row1)

        cut_row2 = QHBoxLayout()
        cut_row2.setSpacing(8)
        cut_row2.addWidget(QLabel("Cắt cuối:"))
        self.CutEndSpin = QSpinBox()
        self.CutEndSpin.setRange(0, 600)
        self.CutEndSpin.setValue(0)
        self.CutEndSpin.setSuffix(" giây")
        cut_row2.addWidget(self.CutEndSpin, 1)
        vg3l.addLayout(cut_row2)
        vg3l.addStretch()

        cols.addWidget(vg3, 1)

        # ---- Phần cứng & chất lượng ----
        hg, hl = _make_card("Phần cứng & Chất lượng", "🖥")
        hl.setSpacing(14)

        hl.addWidget(_section_label("THIẾT BỊ XỬ LÝ"))
        hrow_stt = QHBoxLayout()
        hrow_stt.setSpacing(8)
        hrow_stt.addWidget(QLabel("STT:"))
        self.SttDeviceCombo = QComboBox()
        self.SttDeviceCombo.addItems(["cuda", "cpu"])
        hrow_stt.addWidget(self.SttDeviceCombo, 1)
        hl.addLayout(hrow_stt)

        hrow_rvc = QHBoxLayout()
        hrow_rvc.setSpacing(8)
        hrow_rvc.addWidget(QLabel("RVC:"))
        self.RvcDeviceCombo = QComboBox()
        self.RvcDeviceCombo.addItems(["cuda", "cpu"])
        hrow_rvc.addWidget(self.RvcDeviceCombo, 1)
        hl.addLayout(hrow_rvc)

        sep4 = QFrame()
        sep4.setObjectName("CardSep")
        sep4.setFrameShape(QFrame.Shape.HLine)
        hl.addWidget(sep4)

        hl.addWidget(_section_label("CHẤT LƯỢNG DỰNG"))
        hrow_render = QHBoxLayout()
        hrow_render.setSpacing(8)
        hrow_render.addWidget(QLabel("Render:"))
        self.RenderDeviceCombo = QComboBox()
        self.RenderDeviceCombo.addItems(["auto", "cuda (GPU)", "cpu"])
        hrow_render.addWidget(self.RenderDeviceCombo, 1)
        hl.addLayout(hrow_render)

        hrow_quality = QHBoxLayout()
        hrow_quality.setSpacing(8)
        hrow_quality.addWidget(QLabel("Preset:"))
        self.QualityCombo = QComboBox()
        self.QualityCombo.addItems(["p1", "p2", "p3", "p4", "p5", "p6", "p7"])
        self.QualityCombo.setCurrentText("p4")
        hrow_quality.addWidget(self.QualityCombo, 1)
        hrow_quality.addWidget(QLabel("Chế độ:"))
        self.ProcessingModeCombo = QComboBox()
        self.ProcessingModeCombo.addItems(["auto", "safe", "merged"])
        hrow_quality.addWidget(self.ProcessingModeCombo, 1)
        hl.addLayout(hrow_quality)
        self.ParallelSafeCheck = QCheckBox("Chạy song song STT và xử lý video (safe)")
        self.ParallelSafeCheck.setChecked(True)
        hl.addWidget(self.ParallelSafeCheck)
        hl.addStretch()

        cols.addWidget(hg, 1)
        outer.addLayout(cols)
        outer.addStretch()
        return page

    # ---------------------------------------------------
    #  FILE / CONFIG / RUN — logic giữ nguyên
    # ---------------------------------------------------
    def _on_png_slider_changed(self, value, field_name):
        """Cập nhật label và preview khi slider PNG thay đổi"""
        if field_name == "pos_x":
            self.PngPosXLabel.setText(f"{value}%")
        elif field_name == "pos_y":
            self.PngPosYLabel.setText(f"{value}%")
        elif field_name == "width":
            self.PngWidthLabel.setText(f"{value}%")
        self._refresh_preview()

    def _update_png_preview(self):
        """Giữ tên cũ cho tương thích - dùng preview gộp."""
        self._refresh_preview()

    def _update_png_controls_enabled(self, *_args):
        """Chỉ bật các thông số PNG khi overlay được chọn."""
        enabled = self.PngOverlayCheck.isChecked()
        for widget in (
            self.PngFullVideoCheck, self.PngPathEdit, self.BtnBrowsePng,
            self.PngPosXSlider, self.PngPosYSlider, self.PngWidthSlider,
            self.PngAnchorCombo,
        ):
            widget.setEnabled(enabled)

        timed_overlay = enabled and not self.PngFullVideoCheck.isChecked()
        self.PngStartTimeSpin.setEnabled(timed_overlay)
        self.PngEndTimeSpin.setEnabled(timed_overlay)

    def _browse_png(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn file PNG", "", "PNG Files (*.png);;All files (*)")
        if path:
            self.PngPathEdit.setText(path)

    def BrowseFile(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn file danh sách link", "", "Text files (*.txt);;All files (*)")
        if path:
            self.FilePathInput.setText(path)
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    lines = [l.strip() for l in f if l.strip()]
                self.LogArea.append(f"Đã chọn file: {path} ({len(lines)} URL)")
            except:
                pass

    def GetCurrentConfig(self):
        if self.RadioGtts.isChecked():
            vt = "GTTS"
        elif self.RadioEdge.isChecked():
            vt = "EDGE"
        elif self.RadioTikTok.isChecked():
            vt = "TIKTOKTTS"
        elif self.RadioVietNeu.isChecked():
            vt = "VIENEU"
        elif self.RadioRvc.isChecked():
            vt = "RVC"
        else:
            vt = "EDGE"

        am = "mute" if self.RadioMute.isChecked() else "duck"
        bgm = self.BgmCombo.currentText() if self.BgmCheck.isChecked() and self.BgmCombo.count() > 0 else None
        te = "GEMINI" if self.RadioGemini.isChecked() else "FILTER"

        rb = self.RvcBaseCombo.currentText()
        if rb == "Edge TTS":
            rvc_b = "EDGE"
        elif rb == "Google TTS Free":
            rvc_b = "GTTS"
        else:
            rvc_b = "NEUTRAL"

        font_name = self.FontCombo.currentText()
        if self.custom_font_path:
            font_name = self.custom_font_path

        cfg = {
            "file_path": self.FilePathInput.text().strip(),
            "start_index": self.StartIndexSpin.value(),
            "max_concurrent": self.ParallelSpin.value(),
            "speed": 1.0,
            "voice_type": vt,
            "rvc_model": self.ModelCombo.currentText() if self.ModelCombo.count() > 0 else "",
            "rvc_base": rvc_b,
            "rvc_mode": self.RvcModeCombo.currentText().lower(),
            "f0_key": self.F0Spin.value(),
            "edge_voice": self.EdgeVoiceCombo.currentText().split(" (")[0],
            "neutral_voice": self.NeutralVoiceCombo.currentText().split(" (")[0],
            "audio_mode": am,
            "bgm_file": bgm,
            "voice_rate": self.VoiceRateSlider.value() / 10.0,
            "gtts_rate": self.GttsRateSlider.value() / 10.0,
            "dvoice_rate": self.DVoiceRateSlider.value() / 10.0,
            "edge_rate": self.EdgeRateInput.text().strip() or "+25%",
            "trans_engine": te,
            "mood": self.StyleCombo.currentText(),
            "source_lang": self.LangCombo.currentText(),
            "blur_sub": self.BlurCheck.isChecked(),
            "subtitle_position": "auto_blur",
            "font_size": self.FontSizeSpin.value(),
            "blur_start_percent": self.BlurStartSlider.value(),
            "blur_end_percent": self.BlurEndSlider.value(),
            "blur_intensity": self.BlurIntensitySlider.value(),
            "aspect_ratio": self.AspectRatioCombo.currentText(),
            "font_name": font_name,
            "font_color": self._font_color.name(),
            "outline_color": self._outline_color.name(),
            "sub_background": self.SubBgCheck.isChecked(),
            "back_color": self._back_color.name(),
            "stt_device": self.SttDeviceCombo.currentText(),
            "rvc_device": self.RvcDeviceCombo.currentText(),
            "render_device": self.RenderDeviceCombo.currentText().split()[0],
            "quality": self.QualityCombo.currentText(),
            "processing_mode": self.ProcessingModeCombo.currentText(),
            "parallel_safe": self.ParallelSafeCheck.isChecked(),
            "stt_model": self.SttModelCombo.currentText(),
            "tiktok_voice": self.TikTokVoiceCombo.currentText(),
            "brightness": self.BrightnessSlider.value(),
            "cut_start": self.CutStartSpin.value(),
            "cut_end": self.CutEndSpin.value(),
            "enable_png_overlay": self.PngOverlayCheck.isChecked(),
            "png_path": self.PngPathEdit.text().strip(),
            "png_pos_x": self.PngPosXSlider.value(),
            "png_pos_y": self.PngPosYSlider.value(),
            "png_anchor": self.PngAnchorCombo.currentText(),
            "png_width_percent": self.PngWidthSlider.value(),
            "png_start_time": self.PngStartTimeSpin.value(),
            "png_end_time": self.PngEndTimeSpin.value(),
            "png_full_video": self.PngFullVideoCheck.isChecked(),
            "has_subtitle": self.HasSubtitleCheck.isChecked(),
        }
        # Key nay khong co tren UI: giu gia tri nguoi dung sua truc tiep trong JSON,
        # tranh bi ghi de moi lan Save/dong app.
        cfg["gemini_max_retries"] = self.saved_config.get("gemini_max_retries", 5)
        return cfg

    def RestoreConfig(self):
        c = self.saved_config
        if not c:
            return
        try:
            if c.get("file_path"):
                self.FilePathInput.setText(c["file_path"])
            for k, sp in [("start_index", self.StartIndexSpin),
                          ("max_concurrent", self.ParallelSpin),
                          ("f0_key", self.F0Spin),
                          ("font_size", self.FontSizeSpin)]:
                if k in c:
                    sp.setValue(c[k])
            if "voice_rate" in c:
                self.VoiceRateSlider.setValue(int(c["voice_rate"] * 10))
            if "gtts_rate" in c:
                self.GttsRateSlider.setValue(int(c["gtts_rate"] * 10))
            if "dvoice_rate" in c:
                self.DVoiceRateSlider.setValue(int(c["dvoice_rate"] * 10))
            if "edge_rate" in c:
                self.EdgeRateInput.setText(c["edge_rate"])
            if "voice_type" in c:
                vt = c["voice_type"]
                if vt == "GTTS":
                    self.RadioGtts.setChecked(True)
                elif vt == "EDGE":
                    self.RadioEdge.setChecked(True)
                elif vt == "TIKTOKTTS":
                    self.RadioTikTok.setChecked(True)
                elif vt == "VIENEU":
                    self.RadioVietNeu.setChecked(True)
                elif vt == "RVC":
                    self.RadioRvc.setChecked(True)
            if "rvc_base" in c:
                rb = c["rvc_base"]
                if rb == "EDGE":
                    self.RvcBaseCombo.setCurrentText("Edge TTS")
                elif rb == "GTTS":
                    self.RvcBaseCombo.setCurrentText("Google TTS Free")
                else:
                    self.RvcBaseCombo.setCurrentText("Google Cloud Token")
            if c.get("rvc_mode"):
                self.RvcModeCombo.setCurrentText(c["rvc_mode"].lower())
            for k, co in [("neutral_voice", self.NeutralVoiceCombo),
                          ("edge_voice", self.EdgeVoiceCombo),
                          ("rvc_model", self.ModelCombo),
                          ("stt_model", self.SttModelCombo),
                          ("quality", self.QualityCombo),
                          ("processing_mode", self.ProcessingModeCombo),
                          ("aspect_ratio", self.AspectRatioCombo),
                          ("font_name", self.FontCombo),
                          ("tiktok_voice", self.TikTokVoiceCombo)]:
                if c.get(k):
                    idx = co.findText(c[k])
                    if idx >= 0:
                        co.setCurrentIndex(idx)
            self.ParallelSafeCheck.setChecked(c.get("parallel_safe", True))
            if "blur_start_percent" in c:
                self.BlurStartSlider.setValue(c["blur_start_percent"])
            if "blur_end_percent" in c:
                self.BlurEndSlider.setValue(c["blur_end_percent"])
            if "blur_intensity" in c:
                self.BlurIntensitySlider.setValue(c["blur_intensity"])
            if c.get("stt_device"):
                idx = self.SttDeviceCombo.findText(c["stt_device"])
                if idx >= 0:
                    self.SttDeviceCombo.setCurrentIndex(idx)
            if c.get("rvc_device"):
                idx = self.RvcDeviceCombo.findText(c["rvc_device"])
                if idx >= 0:
                    self.RvcDeviceCombo.setCurrentIndex(idx)
            if c.get("render_device"):
                idx = self.RenderDeviceCombo.findText(c["render_device"])
                if idx >= 0:
                    self.RenderDeviceCombo.setCurrentIndex(idx)
            if "blur_sub" in c:
                self.BlurCheck.setChecked(c["blur_sub"])
            if "audio_mode" in c:
                if c["audio_mode"] == "mute":
                    self.RadioMute.setChecked(True)
                else:
                    self.RadioDuck.setChecked(True)
            saved_bgm = c.get("bgm_file")
            bgm_index = self.BgmCombo.findText(saved_bgm) if saved_bgm else -1
            if bgm_index >= 0:
                self.BgmCombo.setCurrentIndex(bgm_index)
                self.BgmCheck.setChecked(True)
            else:
                self.BgmCheck.setChecked(False)
                if saved_bgm:
                    self.LogArea.append(f"Không tìm thấy BGM đã lưu: {saved_bgm}")
            if "sub_background" in c:
                self.SubBgCheck.setChecked(c["sub_background"])
            if "has_subtitle" in c:
                self.HasSubtitleCheck.setChecked(c["has_subtitle"])
            if "enable_png_overlay" in c:
                self.PngOverlayCheck.setChecked(c["enable_png_overlay"])
            if "png_path" in c:
                self.PngPathEdit.setText(c["png_path"] or "")
            for key, widget in [
                ("png_pos_x", self.PngPosXSlider),
                ("png_pos_y", self.PngPosYSlider),
                ("png_width_percent", self.PngWidthSlider),
                ("png_start_time", self.PngStartTimeSpin),
                ("png_end_time", self.PngEndTimeSpin),
            ]:
                if key in c:
                    widget.setValue(c[key])
            if c.get("png_anchor"):
                self.PngAnchorCombo.setCurrentText(c["png_anchor"])
            if "png_full_video" in c:
                self.PngFullVideoCheck.setChecked(c["png_full_video"])
            self._update_png_controls_enabled()
            if c.get("trans_engine") == "GEMINI":
                self.RadioGemini.setChecked(True)
            else:
                self.RadioFilter.setChecked(True)
            if c.get("mood"):
                idx = self.StyleCombo.findText(c["mood"])
                if idx >= 0:
                    self.StyleCombo.setCurrentIndex(idx)
            if c.get("source_lang"):
                idx = self.LangCombo.findText(c["source_lang"])
                if idx >= 0:
                    self.LangCombo.setCurrentIndex(idx)
            if c.get("font_color"):
                self._font_color = QColor(c["font_color"])
                self._update_color_btn(self.FontColorBtn, self._font_color)
            if c.get("outline_color"):
                self._outline_color = QColor(c["outline_color"])
                self._update_color_btn(self.OutlineColorBtn, self._outline_color)
            if c.get("back_color"):
                self._back_color = QColor(c["back_color"])
                self._update_color_btn(self.BackColorBtn, self._back_color)
            if "brightness" in c:
                self.BrightnessSlider.setValue(c["brightness"])
            if "cut_start" in c:
                self.CutStartSpin.setValue(c["cut_start"])
            if "cut_end" in c:
                self.CutEndSpin.setValue(c["cut_end"])
            self.LogArea.append(f"Đã khôi phục cấu hình từ {CONFIG_FILE}")
        except Exception as e:
            self.LogArea.append(f"Lỗi khôi phục cấu hình: {e}")

    def SaveCurrentConfig(self):
        config = self.GetCurrentConfig()
        save_config(config)
        self.saved_config = config
        QMessageBox.information(self, "Thành công", f"Đã lưu cấu hình vào {CONFIG_FILE}")

    def ExportConfig(self):
        config = self.GetCurrentConfig()
        if export_config_to_file(config):
            QMessageBox.information(self, "Thành công", "Đã xuất cấu hình thành công!")

    def ImportConfig(self):
        config = import_config_from_file()
        if config:
            self.saved_config = config
            save_config(config)
            self.RestoreConfig()
            self._refresh_preview()
            QMessageBox.information(self, "Thành công", "Đã nhập cấu hình thành công!")

    def ResetConfig(self):
        self.FilePathInput.clear()
        self.StartIndexSpin.setValue(1)
        self.ParallelSpin.setValue(2)
        self.RadioEdge.setChecked(True)
        self.EdgeVoiceCombo.setCurrentIndex(0)
        self.NeutralVoiceCombo.setCurrentIndex(0)
        self.EdgeRateInput.setText("+25%")
        self.VoiceRateSlider.setValue(16)
        self.GttsRateSlider.setValue(19)
        self.DVoiceRateSlider.setValue(10)
        self.RadioDuck.setChecked(True)
        self.BgmCheck.setChecked(False)
        if self.BgmCombo.count() > 0:
            self.BgmCombo.setCurrentIndex(0)
        self.RadioFilter.setChecked(True)
        self.StyleCombo.setCurrentIndex(0)
        self.LangCombo.setCurrentIndex(0)
        self.F0Spin.setValue(8)
        self.BlurCheck.setChecked(True)
        self.SubBgCheck.setChecked(True)
        self.HasSubtitleCheck.setChecked(True)
        self.AspectRatioCombo.setCurrentText("auto")
        self.FontSizeSpin.setValue(32)
        self.BlurStartSlider.setValue(80)
        self.BlurEndSlider.setValue(95)
        self.BlurIntensitySlider.setValue(10)
        if self.FontCombo.count() > 0:
            self.FontCombo.setCurrentText("Arial")
        self.custom_font_path = None
        self._font_color = QColor("#FFFF00")
        self._update_color_btn(self.FontColorBtn, self._font_color)
        self._outline_color = QColor("#000000")
        self._update_color_btn(self.OutlineColorBtn, self._outline_color)
        self._back_color = QColor("#80000000")
        self._update_color_btn(self.BackColorBtn, self._back_color)
        self.SttDeviceCombo.setCurrentIndex(0)
        self.RvcDeviceCombo.setCurrentIndex(0)
        self.RenderDeviceCombo.setCurrentIndex(0)
        self.QualityCombo.setCurrentText("p4")
        self.ProcessingModeCombo.setCurrentText("auto")
        self.ParallelSafeCheck.setChecked(True)
        self.SttModelCombo.setCurrentText("small")
        self.RvcModeCombo.setCurrentText("docker")
        self.BrightnessSlider.setValue(0)
        self.CutStartSpin.setValue(0)
        self.CutEndSpin.setValue(0)
        self.PngOverlayCheck.setChecked(False)
        self.PngFullVideoCheck.setChecked(False)
        self.PngPathEdit.clear()
        self.PngPosXSlider.setValue(50)
        self.PngPosYSlider.setValue(10)
        self.PngWidthSlider.setValue(40)
        self.PngStartTimeSpin.setValue(0)
        self.PngEndTimeSpin.setValue(0)
        self.PngAnchorCombo.setCurrentText("center")
        self._update_png_controls_enabled()
        self._refresh_preview()
        self.LogArea.append("Đặt lại về mặc định")

    def StartAutomation(self):
        config = self.GetCurrentConfig()
        if not config["file_path"] or not os.path.exists(config["file_path"]):
            QMessageBox.warning(self, "Lỗi", "Vui lòng chọn file danh sách link hợp lệ!")
            return
        if config["enable_png_overlay"] and not (
            config["png_path"] and os.path.isfile(config["png_path"])
        ):
            QMessageBox.warning(self, "Thiếu ảnh PNG", "Đang bật PNG overlay nhưng chưa chọn file PNG hợp lệ.")
            return
        if config["voice_type"] == "GTTS" or (config["voice_type"] == "RVC" and config["rvc_base"] == "NEUTRAL"):
            if not os.path.exists("service-account.json"):
                # Vẫn cho workflow resume: task đã render xong không cần token.
                # Controller chỉ kiểm tra token nếu thật sự phải chạy lại B4.
                self.LogArea.append(
                    "CẢNH BÁO: chưa có service-account.json; "
                    "các task cần chạy mới bước render Google TTS sẽ tạm lỗi."
                )

        self.BtnStart.setEnabled(False)
        self.BtnStart.setText("⏳  ĐANG XỬ LÝ...")
        self.Progress.setValue(0)
        self.LogArea.append("\n" + "="*50)
        self.LogArea.append(f"BẮT ĐẦU CHẠY: {config['max_concurrent']} luồng song song")
        self.worker = AutomationWorker(config, self.controller)
        self.worker.LogSignal.connect(lambda m: self.LogArea.append(m))
        self.worker.ProgressSignal.connect(self.Progress.setValue)
        self.worker.FinishedSignal.connect(self.OnFinished)
        self.worker.start()

    def OnFinished(self, success, total):
        self.BtnStart.setEnabled(True)
        self.BtnStart.setText("▶   BẮT ĐẦU CHẠY HÀNG LOẠT")
        self.LogArea.append("="*50)
        self.LogArea.append(f"HOÀN TẤT: {success}/{total} video thành công!")
        QMessageBox.information(self, "Hoàn tất", f"Xử lý xong {success}/{total} video!")

    def closeEvent(self, event):
        worker = getattr(self, "worker", None)
        if worker is not None and worker.isRunning():
            reply = QMessageBox.question(
                self, "Đang xử lý",
                "Đang xử lý video. Dừng và thoát?\n"
                "Tiến độ đã được lưu; lần sau bấm Bắt đầu sẽ chạy tiếp.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.LogArea.append("Đang dừng tiến trình con và lưu tiến độ...")
            worker.stop()
            self.controller.terminate_children()
            worker.wait(5000)

        self._close_preview_window()
        try:
            save_config(self.GetCurrentConfig())
        except:
            pass
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = AutomationWindow()
    window.show()
    sys.exit(app.exec())
