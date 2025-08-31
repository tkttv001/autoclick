# OCR Auto-Click Tool

Công cụ tự động click dựa trên OCR (Optical Character Recognition) với giao diện đồ họa hiện đại để tìm và click vào text trên màn hình.

## Tính năng chính

- **Enhanced OCR Detection**: Phát hiện câu và đoạn văn thay vì từng ký tự riêng lẻ
- **Multiple Detection Methods**: Sử dụng nhiều phương pháp OCR để tăng độ chính xác
- **Image Preprocessing**: Xử lý ảnh trước khi OCR để cải thiện kết quả
- **Modern UI**: Giao diện wireframe với 3 cột và toolbar
- **Click-based Region Selection**: Chọn vùng bằng cách click 4 góc
- **Fuzzy Text Matching**: Tìm kiếm linh hoạt với fuzzy matching
- **Save/Load Configuration**: Lưu và tải cấu hình dưới dạng JSON

## Yêu cầu hệ thống

- Python 3.7+
- Tesseract OCR
- Các thư viện Python (xem requirements.txt)

## Cài đặt

1. Cài đặt Tesseract OCR:
   - Windows: Tải từ https://github.com/UB-Mannheim/tesseract/wiki
   - Linux: `sudo apt-get install tesseract-ocr tesseract-ocr-vie`
   - macOS: `brew install tesseract tesseract-lang`

2. Cài đặt Python dependencies:

```bash
pip install pyautogui opencv-python pillow pytesseract numpy
```

---

# 1) Hướng dẫn cài đặt & chạy

**A. Cài Tesseract OCR (Windows):**

* Tải & cài từ trang chính thức (Google “Tesseract OCR Windows”).
* Mặc định đường dẫn:
  `C:\Program Files\Tesseract-OCR\tesseract.exe`
* Nếu khác, nhập lại đường dẫn trong UI ở ô **Tesseract Path**.

**B. Cài Python packages:**

```bash
pip install pyautogui opencv-python pillow pytesseract numpy
```

> Lưu ý: Nếu bạn dùng **nhiều màn hình** hoặc **Windows scaling ≠ 100%**, nên test vùng **REGION** trong UI để OCR chính xác hơn.

**C. Chạy:**

```bash
python auto_click_tlbb_ui.py
```

**D. Dùng UI:**

1. (Tùy chọn) nhập **Tesseract Path**, **OCR Lang** (mặc định `vie+eng`), **Region** dạng `x,y,w,h` (để trống = toàn màn hình).
2. Nhập **Text** và các **offset** (left/right/up/down), bấm **Add Step**. Thêm nhiều dòng theo thứ tự bạn muốn.
3. Có thể **Up/Down** để sắp lại thứ tự, **Delete** để xóa.
4. Chọn **Wait each (s)** (thời gian chờ tìm thấy từng bước), **Retry (s)** (chu kỳ tìm lại), và **Repeat** nếu muốn lặp vô hạn.
5. Bấm **Start** → bot sẽ tìm text theo thứ tự và click với offset. **Stop** để dừng.
6. Xem log ở panel dưới.

---

# 2) Prompt mẫu (để bạn copy giao cho AI chỉnh/expand)

```
Bạn là trợ lý code Python. Hãy chỉnh sửa app Tkinter auto click OCR sau:
- Giữ nguyên kiến trúc UI (treeview steps, log, start/stop).
- Thêm tính năng: nút “Pick Region” để kéo thả chọn vùng OCR, hiển thị khung overlay.
- Thêm lựa chọn match kiểu “contains” (chứa) thay vì exact match.
- Thêm nút “Screenshot” để chụp ảnh vùng/ toàn màn hình.
- Tối ưu OCR: tự động thử lần lượt psm 6, 7, 11 nếu không thấy text.
- Lưu/Load cấu hình (JSON) gồm steps, lang, region, repeat, wait/retry, tesseract path.

Hãy trả về code hoàn chỉnh 1 file .py, chạy được ngay trên Windows.
```

---

# 3) MÃ NGUỒN (copy nguyên khối vào file `auto_click_tlbb_ui.py`)

```python
import threading
import queue
import time
import random
import json
from typing import List, Dict, Tuple, Optional, Union

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText

import pyautogui as pg
import pytesseract
import numpy as np
import cv2
from PIL import Image

# ===================== Logic OCR & Click =====================

OCR_LANG_DEFAULT = "vie+eng"
TESS_CONFIG = r'--oem 3 --psm 6'  # bạn có thể đổi sang 7/11 nếu UI khác

Step = Dict[str, Union[str, Dict[str, int]]]


def preprocess_for_ocr(img_bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 7, 25, 25)
    thr = cv2.adaptiveThreshold(gray, 255,
                                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 31, 9)
    return thr


def screenshot_region(region: Optional[Tuple[int, int, int, int]]) -> np.ndarray:
    if region:
        x, y, w, h = region
        img = pg.screenshot(region=(x, y, w, h))
    else:
        img = pg.screenshot()
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def ocr_get_lines(img_bgr: np.ndarray, lang: str, tess_config: str) -> List[dict]:
    pre = preprocess_for_ocr(img_bgr)
    data = pytesseract.image_to_data(pre, lang=lang, config=tess_config,
                                     output_type=pytesseract.Output.DICT)
    n = len(data['level'])
    lines = {}
    for i in range(n):
        try:
            conf = float(data['conf'][i])
        except Exception:
            conf = -1
        if conf < 0:
            continue
        key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
        lines.setdefault(key, []).append(i)

    result = []
    for _, idxs in lines.items():
        words = []
        xs, ys, xe, ye = [], [], [], []
        for i in idxs:
            txt = (data['text'][i] or "").strip()
            if not txt:
                continue
            x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
            conf = float(data['conf'][i]) if data['conf'][i] != '' else 0
            words.append({'text': txt, 'conf': conf, 'bbox': (x, y, w, h)})
            xs.append(x); ys.append(y); xe.append(x + w); ye.append(y + h)
        if not words:
            continue
        bbox = (min(xs), min(ys), max(xe) - min(xs), max(ye) - min(ys))
        line_text = " ".join([w['text'] for w in words])
        result.append({'text': line_text, 'bbox': bbox, 'words': words})
    return result


def find_phrase_bbox_in_line(line: dict, phrase: str) -> Optional[Tuple[int, int, int, int]]:
    target = phrase.lower().strip()
    if not target:
        return None
    words = line['words']
    lowers = [w['text'].lower() for w in words]

    for start in range(len(lowers)):
        for end in range(start, len(lowers)):
            candidate = " ".join(lowers[start:end + 1])
            if candidate == target:
                xs, ys, xe, ye = [], [], [], []
                for w in words[start:end + 1]:
                    x, y, ww, hh = w['bbox']
                    xs.append(x); ys.append(y); xe.append(x + ww); ye.append(y + hh)
                gx, gy = min(xs), min(ys)
                gw, gh = max(xe) - gx, max(ye) - gy
                return (gx, gy, gw, gh)
    return None


def find_text_boxes(img_bgr: np.ndarray, phrase: str, lang: str, tess_config: str) -> List[Tuple[int, int, int, int]]:
    boxes = []
    for line in ocr_get_lines(img_bgr, lang=lang, tess_config=tess_config):
        bb = find_phrase_bbox_in_line(line, phrase)
        if bb:
            boxes.append(bb)
    return boxes


def apply_offset_to_center(bbox: Tuple[int, int, int, int], offset: Dict[str, int]) -> Tuple[int, int]:
    x, y, w, h = bbox
    cx = x + w // 2
    cy = y + h // 2
    left = int(offset.get('left', 0))
    right = int(offset.get('right', 0))
    up = int(offset.get('up', 0))
    down = int(offset.get('down', 0))
    dx = right - left
    dy = down - up
    return (cx + dx, cy + dy)


def to_screen_coords(pt: Tuple[int, int], region: Optional[Tuple[int, int, int, int]]) -> Tuple[int, int]:
    if region:
        x, y, _, _ = region
        return (pt[0] + x, pt[1] + y)
    return pt


def click_at(x: int, y: int, jitter: int = 3):
    jx = x + random.randint(-jitter, jitter)
    jy = y + random.randint(-jitter, jitter)
    pg.moveTo(jx, jy, duration=random.uniform(0.03, 0.09))
    pg.click()


def human_sleep(ms_low: int, ms_high: int):
    time.sleep(random.uniform(ms_low, ms_high) / 1000.0)


def click_text_sequence(steps: List[Step],
                        region: Optional[Tuple[int, int, int, int]],
                        lang: str,
                        wait_each: float,
                        retry_interval: float,
                        logger,
                        stop_event: threading.Event):
    for idx, step in enumerate(steps, 1):
        text = str(step.get("text", "")).strip()
        offset = dict(step.get("offset", {}) or {})
        if not text:
            logger(f"[Bước {idx}] Bỏ qua: text rỗng.")
            continue

        logger(f'[Bước {idx}] Tìm: "{text}" ... (wait ≤ {wait_each:.1f}s)')
        deadline = time.time() + wait_each
        found = False

        while time.time() < deadline and not stop_event.is_set():
            frame = screenshot_region(region)
            boxes = find_text_boxes(frame, text, lang=lang, tess_config=TESS_CONFIG)
            if boxes:
                bbox = boxes[0]
                cx, cy = apply_offset_to_center(bbox, offset)
                sx, sy = to_screen_coords((cx, cy), region)
                logger(f'   → Thấy "{text}" tại {bbox}, click ({sx},{sy}) offset={offset or {}}')
                click_at(sx, sy)
                human_sleep(80, 140)
                found = True
                break
            time.sleep(retry_interval)

        if stop_event.is_set():
            logger("Đã dừng theo yêu cầu.")
            return

        if not found:
            logger(f'[Bước {idx}] KHÔNG tìm thấy "{text}" trong {wait_each:.1f}s. Dừng.')
            return

    logger("Hoàn tất chuỗi click.")


# ===================== Tkinter UI =====================

class AutoClickApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Auto Click TLBB (OCR + Tkinter)")
        self.geometry("900x650")
        self.resizable(True, True)

        self.log_q = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None

        # Top settings frame
        self.build_settings_frame()
        # Steps editor
        self.build_steps_frame()
        # Controls
        self.build_controls_frame()
        # Log
        self.build_log_frame()

        self.after(100, self._poll_log_queue)

    # -------- UI Builders --------
    def build_settings_frame(self):
        frm = ttk.LabelFrame(self, text="Cài đặt OCR & Màn hình", padding=10)
        frm.pack(fill="x", padx=10, pady=8)

        # Tesseract Path
        ttk.Label(frm, text="Tesseract Path:").grid(row=0, column=0, sticky="w")
        self.var_tess = tk.StringVar(value=r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        ent_tess = ttk.Entry(frm, textvariable=self.var_tess, width=60)
        ent_tess.grid(row=0, column=1, sticky="we", padx=5)
        btn_browse = ttk.Button(frm, text="Browse", command=self._browse_tesseract)
        btn_browse.grid(row=0, column=2, padx=5)

        # OCR Lang
        ttk.Label(frm, text="OCR Lang:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.var_lang = tk.StringVar(value=OCR_LANG_DEFAULT)
        ttk.Entry(frm, textvariable=self.var_lang, width=20).grid(row=1, column=1, sticky="w", padx=5, pady=(6, 0))

        # Region
        ttk.Label(frm, text="Region (x,y,w,h) hoặc để trống:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.var_region = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=self.var_region, width=30).grid(row=2, column=1, sticky="w", padx=5, pady=(6, 0))

        # Wait/Retry/Repeat
        ttk.Label(frm, text="Wait each (s):").grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.var_wait = tk.DoubleVar(value=3.0)
        ttk.Spinbox(frm, from_=0.5, to=30.0, increment=0.5, textvariable=self.var_wait, width=8)\
            .grid(row=3, column=1, sticky="w", padx=5, pady=(6, 0))

        ttk.Label(frm, text="Retry (s):").grid(row=3, column=2, sticky="w", pady=(6, 0))
        self.var_retry = tk.DoubleVar(value=0.25)
        ttk.Spinbox(frm, from_=0.05, to=5.0, increment=0.05, textvariable=self.var_retry, width=8)\
            .grid(row=3, column=3, sticky="w", padx=5, pady=(6, 0))

        self.var_repeat = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Repeat", variable=self.var_repeat).grid(row=3, column=4, sticky="w", padx=10)

        frm.grid_columnconfigure(1, weight=1)

    def build_steps_frame(self):
        frm = ttk.LabelFrame(self, text="Steps (Text + Offset trái/phải/trên/dưới)", padding=10)
        frm.pack(fill="both", expand=True, padx=10, pady=8)

        cols = ("text", "left", "right", "up", "down")
        self.tree = ttk.Treeview(frm, columns=cols, show="headings", height=10)
        for c in cols:
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=120 if c == "text" else 60, anchor="center")
        self.tree.pack(fill="both", expand=True, side="left")

        vsb = ttk.Scrollbar(frm, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=vsb.set)
        vsb.pack(side="left", fill="y")

        # Input panel
        right = ttk.Frame(frm)
        right.pack(side="left", fill="y", padx=10)

        ttk.Label(right, text="Text:").grid(row=0, column=0, sticky="w")
        self.var_text = tk.StringVar(value="Xem xem")
        ttk.Entry(right, textvariable=self.var_text, width=22).grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(right, text="Left:").grid(row=1, column=0, sticky="w")
        self.var_left = tk.IntVar(value=0)
        ttk.Entry(right, textvariable=self.var_left, width=8).grid(row=1, column=1, sticky="w", pady=2)

        ttk.Label(right, text="Right:").grid(row=2, column=0, sticky="w")
        self.var_right = tk.IntVar(value=0)
        ttk.Entry(right, textvariable=self.var_right, width=8).grid(row=2, column=1, sticky="w", pady=2)

        ttk.Label(right, text="Up:").grid(row=3, column=0, sticky="w")
        self.var_up = tk.IntVar(value=0)
        ttk.Entry(right, textvariable=self.var_up, width=8).grid(row=3, column=1, sticky="w", pady=2)

        ttk.Label(right, text="Down:").grid(row=4, column=0, sticky="w")
        self.var_down = tk.IntVar(value=0)
        ttk.Entry(right, textvariable=self.var_down, width=8).grid(row=4, column=1, sticky="w", pady=2)

        ttk.Button(right, text="Add Step", command=self._add_step).grid(row=5, column=0, columnspan=2, sticky="we", pady=(8, 2))
        ttk.Button(right, text="Delete", command=self._delete_selected).grid(row=6, column=0, columnspan=2, sticky="we", pady=2)
        ttk.Button(right, text="Up", command=lambda: self._move_selected(-1)).grid(row=7, column=0, columnspan=2, sticky="we", pady=2)
        ttk.Button(right, text="Down", command=lambda: self._move_selected(+1)).grid(row=8, column=0, columnspan=2, sticky="we", pady=2)

        # Save/Load
        ttk.Separator(right, orient="horizontal").grid(row=9, column=0, columnspan=2, sticky="we", pady=8)
        ttk.Button(right, text="Save Config", command=self._save_config).grid(row=10, column=0, columnspan=2, sticky="we", pady=2)
        ttk.Button(right, text="Load Config", command=self._load_config).grid(row=11, column=0, columnspan=2, sticky="we", pady=2)

    def build_controls_frame(self):
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="x", padx=10, pady=2)
        self.btn_start = ttk.Button(frm, text="Start", command=self.start_run)
        self.btn_start.pack(side="left", padx=5)
        self.btn_stop = ttk.Button(frm, text="Stop", command=self.stop_run, state="disabled")
        self.btn_stop.pack(side="left", padx=5)

    def build_log_frame(self):
        frm = ttk.LabelFrame(self, text="Log", padding=6)
        frm.pack(fill="both", expand=False, padx=10, pady=8)
        self.txt_log = ScrolledText(frm, height=10)
        self.txt_log.pack(fill="both", expand=True)

    # -------- Actions --------
    def _browse_tesseract(self):
        path = filedialog.askopenfilename(title="Chọn tesseract.exe")
        if path:
            self.var_tess.set(path)

    def _add_step(self):

            ## Lưu ý

            - Đảm bảo Tesseract được cài đặt và có trong PATH
            - Text cần tìm phải rõ ràng và có độ tương phản tốt
            - Sử dụng region selection để tăng tốc độ và độ chính xác
            - Enhanced OCR sẽ tự động thử nhiều phương pháp để tìm text
            - Cấu hình được lưu dưới dạng JSON để tái sử dụng def _parse_region(self) -> Optional[Tuple[int, int, int, int]]:
                raw = self.var_region.get().strip()
                if not raw:
                    return None
                try:
                    parts = [int(p.strip()) for p in raw.split(",")]
                raise ValueError
            x, y, w, h = parts
            if w <= 0 or h <= 0:
                raise ValueError
            return (x, y, w, h)
        except Exception:
            messagebox.showerror("Region sai định dạng", "Điền theo dạng: x,y,w,h (vd: 100,200,900,600)")
            return None

    def start_run(self):
        steps = self._collect_steps()
        if not steps:
            messagebox.showwarning("Chưa có step", "Hãy thêm ít nhất 1 step text cần click.")
            return

        # Set Tesseract path
        tess_path = self.var_tess.get().strip()
        if tess_path:
            pytesseract.pytesseract.tesseract_cmd = tess_path

        region = self._parse_region()  # có thể trả None
        lang = self.var_lang.get().strip() or OCR_LANG_DEFAULT
        wait_each = float(self.var_wait.get())
        retry_interval = float(self.var_retry.get())
        repeat_flag = bool(self.var_repeat.get())

        self.stop_event.clear()
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self._log("=== START ===")

        def logger(msg: str):
            self.log_q.put(msg)

        def worker():
            try:
                while not self.stop_event.is_set():
                    click_text_sequence(
                        steps=steps,
                        region=region,
                        lang=lang,
                        wait_each=wait_each,
                        retry_interval=retry_interval,
                        logger=logger,
                        stop_event=self.stop_event
                    )
                    if not repeat_flag or self.stop_event.is_set():
                        break
                    # nghỉ nhẹ giữa các vòng
                    time.sleep(0.3)
            except Exception as e:
                logger(f"[ERROR] {e}")
            finally:
                self.log_q.put("=== DONE ===")
                self._on_worker_done()

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def stop_run(self):
        self.stop_event.set()
        self._log("Yêu cầu dừng...")

    def _on_worker_done(self):
        # gọi từ thread khác: chuyển sang main thread
        def _done():
            self.btn_start.config(state="normal")
            self.btn_stop.config(state="disabled")
        self.after(0, _done)

    def _log(self, msg: str):
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")

    def _poll_log_queue(self):
        try:
            while True:
                msg = self.log_q.get_nowait()
                self._log(msg)
        except queue.Empty:
            pass
        self.after(100, self._poll_log_queue)

    # -------- Save/Load config --------
    def _save_config(self):
        cfg = {
            "tesseract_path": self.var_tess.get(),
            "lang": self.var_lang.get(),
            "region": self.var_region.get(),
            "wait_each": float(self.var_wait.get()),
            "retry_interval": float(self.var_retry.get()),
            "repeat": bool(self.var_repeat.get()),
            "steps": self._collect_steps()
        }
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("JSON files", "*.json")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("Đã lưu", f"Đã lưu cấu hình vào:\n{path}")

    def _load_config(self):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception as e:
            messagebox.showerror("Lỗi đọc file", str(e))
            return

        self.var_tess.set(cfg.get("tesseract_path", self.var_tess.get()))
        self.var_lang.set(cfg.get("lang", OCR_LANG_DEFAULT))
        self.var_region.set(cfg.get("region", ""))

        self.var_wait.set(float(cfg.get("wait_each", 3.0)))
        self.var_retry.set(float(cfg.get("retry_interval", 0.25)))
        self.var_repeat.set(bool(cfg.get("repeat", False)))

        # Clear & load steps
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for st in cfg.get("steps", []):
            text = st.get("text", "")
            off = st.get("offset", {}) or {}
            left = off.get("left", 0)
            right = off.get("right", 0)
            up = off.get("up", 0)
            down = off.get("down", 0)
            self.tree.insert("", "end", values=(text, left, right, up, down))

        messagebox.showinfo("Đã tải", f"Đã load cấu hình:\n{path}")


if __name__ == "__main__":
    # An toàn: giảm tốc độ pyautogui nếu cần (đỡ spam)
    pg.PAUSE = 0.02  # pause nhỏ sau mỗi lệnh
    app = AutoClickApp()
    app.mainloop()
```

---

## Ghi chú/Best practices

* **Khung nhìn (Region)**: Nếu UI game nhiều chi tiết, set một **vùng hẹp** quanh khu vực có nút/label cần click để OCR nhanh và chính xác.
* **Scaling/DPI**: Đặt Windows **100%** nếu được.
* **Tự nhiên hóa**: Vẫn có jitter vị trí & thời gian nhỏ khi click.
* **Bảo mật/tài khoản**: Dùng ở nơi cho phép, tránh vi phạm điều khoản game.

Muốn mình thêm **“Pick Region” bằng kéo chuột**, chọn **match chứa (contains)**, **PSM fallback**, hay **hotkey tắt khẩn**, mình code tiếp ngay được.
