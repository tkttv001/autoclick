"""
Main Window - Primary GUI application window with wireframe layout
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
import threading
import queue
import time
import json
import os
from typing import List, Dict, Optional
import keyboard

from core.automation import AutomationEngine
from core.ocr_engine import download_vietnamese_traineddata
from ui.region_picker import RegionPicker
from admin_utils import get_admin_status_text
import pytesseract

class AutoClickApp(tk.Tk):
    """Main application window with modern wireframe layout"""
    
    def __init__(self):
        super().__init__()
        admin_status = get_admin_status_text()
        self.title(f"Auto Click TLBB - OCR Text Detection - {admin_status}")
        self.geometry("1400x900")
        self.configure(bg="#f0f0f0")

        # Core components
        self.automation_engine = AutomationEngine()
        self.log_q = queue.Queue()
        self.hotkey_thread: Optional[threading.Thread] = None
        
        # UI state
        self.steps_data = []
        self.is_running = False
        
        # Start hotkey listener
        self.start_hotkey_listener()

        # Create wireframe layout
        self._create_top_toolbar()
        self._create_main_layout()
        
        self.after(100, self._poll_log_queue)

    def _create_top_toolbar(self):
        """Create top toolbar with Tesseract path, Quick Add, language, and Start/Stop button"""
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", padx=5, pady=5)
        
        # Row 1: Tesseract path
        row1 = ttk.Frame(toolbar)
        row1.pack(fill="x")
        ttk.Label(row1, text="Tesseract Path:").pack(side="left")
        self.var_tess = tk.StringVar(value=r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe")
        ttk.Entry(row1, textvariable=self.var_tess, width=50).pack(side="left", padx=5)
        ttk.Button(row1, text="Browse", command=self._browse_tesseract).pack(side="left")
        
        # Row 2: Quick Add (moved here to save vertical space in Steps panel)
        quick_frame = ttk.LabelFrame(toolbar, text="Quick Add", padding=5)
        quick_frame.pack(fill="x", pady=5)
        
        quick_row = ttk.Frame(quick_frame)
        quick_row.pack(fill="x")
        
        # Mode selection (Image/Text)
        ttk.Label(quick_row, text="Mode:").pack(side="left", padx=(0, 2))
        self.var_quick_mode = tk.StringVar(value="image")
        mode_combo = ttk.Combobox(quick_row, textvariable=self.var_quick_mode, 
                                 values=["image", "text"], width=8, state="readonly")
        mode_combo.pack(side="left", padx=2)
        
        self.var_quick_text = tk.StringVar()
        ttk.Entry(quick_row, textvariable=self.var_quick_text, width=15).pack(side="left", padx=2)
        
        self.var_quick_action = tk.StringVar(value="click")
        action_combo = ttk.Combobox(quick_row, textvariable=self.var_quick_action, 
                                   values=["click", "double_click"], width=10, state="readonly")
        action_combo.pack(side="left", padx=2)
        
        ttk.Button(quick_row, text="+", command=self._quick_add_step).pack(side="left", padx=2)
        
        # Spacer to push config buttons to the right on the same row
        ttk.Frame(quick_row).pack(side="left", fill="x", expand=True)
        # Config buttons on same row to save space
        ttk.Button(quick_row, text="Save Config", command=self._save_config).pack(side="left", padx=2)
        ttk.Button(quick_row, text="Load Config", command=self._load_config).pack(side="left", padx=2)
        ttk.Button(quick_row, text="Clear All", command=self._clear_all_steps).pack(side="left", padx=2)
        
        # Row 3: Language selection + Only Yellow + Start/Stop
        row3 = ttk.Frame(toolbar)
        row3.pack(fill="x")
        ttk.Label(row3, text="Lang:").pack(side="left", padx=(0, 5))
        self.var_lang = tk.StringVar(value="vie+eng")
        lang_combo = ttk.Combobox(row3, textvariable=self.var_lang, 
                                 values=["vie+eng", "vie", "eng", "chi_sim", "jpn"], 
                                 width=10, state="readonly")
        lang_combo.pack(side="left", padx=5)
        
        # Only Yellow toggle (default ON)
        self.var_only_yellow = tk.BooleanVar(value=True)
        ttk.Checkbutton(row3, text="Only yellow text", variable=self.var_only_yellow).pack(side="left", padx=(20, 0))
        
        # Enable logging toggle (default ON)
        self.var_enable_logging = tk.BooleanVar(value=True)
        ttk.Checkbutton(row3, text="Enable logging", variable=self.var_enable_logging).pack(side="left", padx=(20, 0))
        
        # Start/Stop button (large and prominent)
        self.btn_start_stop = ttk.Button(row3, text="▶ Start", 
                                        command=self._toggle_start_stop,
                                        style="Accent.TButton")
        self.btn_start_stop.pack(side="right", padx=10)
        
        # Configure button style
        style = ttk.Style()
        style.configure("Accent.TButton", font=("Arial", 12, "bold"))
    
    def _create_main_layout(self):
        """Create 3-column main layout"""
        main_frame = ttk.Frame(self)
        main_frame.pack(fill="both", expand=True, padx=5, pady=5)
        
        # Left column - OCR Settings
        self._create_ocr_settings_panel(main_frame)
        
        # Middle column - Steps
        self._create_steps_panel(main_frame)
        
        # Right column - Result Panel
        self._create_result_panel(main_frame)
    
    def _create_ocr_settings_panel(self, parent):
        """Create OCR Settings panel (left column) - scrollable with fixed height"""
        # Container to hold LabelFrame + scrollbar
        container = ttk.Frame(parent)
        container.pack(side="left", fill="y", padx=(0, 5))

        # LabelFrame for visual grouping
        outer_lf = ttk.LabelFrame(container, text="OCR Settings", padding=0)
        outer_lf.pack(fill="y")

        # Canvas + vertical scrollbar for scrolling content
        canvas = tk.Canvas(outer_lf, height=500, borderwidth=0, highlightthickness=0)
        vscroll = ttk.Scrollbar(outer_lf, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vscroll.set)
        canvas.pack(side="left", fill="y")
        vscroll.pack(side="right", fill="y")

        # Inner frame that holds all settings content
        settings_frame = ttk.Frame(canvas, padding=10)
        canvas_window = canvas.create_window((0, 0), window=settings_frame, anchor="nw")

        # Keep scrollregion in sync with content size
        def _on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
        settings_frame.bind("<Configure>", _on_frame_configure)

        # Ensure inner width tracks canvas width
        def _on_canvas_configure(event):
            try:
                canvas.itemconfigure(canvas_window, width=event.width)
            except Exception:
                pass
        canvas.bind("<Configure>", _on_canvas_configure)

        # Mousewheel scrolling when hovered
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        def _bind_mousewheel(event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
        def _unbind_mousewheel(event):
            canvas.unbind_all("<MouseWheel>")
        settings_frame.bind("<Enter>", _bind_mousewheel)
        settings_frame.bind("<Leave>", _unbind_mousewheel)
        
        # Region settings
        region_frame = ttk.LabelFrame(settings_frame, text="Region", padding=5)
        region_frame.pack(fill="x", pady=5)
        
        self.var_region = tk.StringVar(value="")
        ttk.Entry(region_frame, textvariable=self.var_region, width=20).pack(pady=2)
        ttk.Button(region_frame, text="Pick", command=self._pick_region).pack(pady=2)
        
        # Wait/Retry/Match settings
        
        # Match type
        match_frame = ttk.LabelFrame(settings_frame, text="Match Type", padding=5)
        match_frame.pack(fill="x", pady=5)
        
        self.var_match_type = tk.StringVar(value="contains")
        ttk.Radiobutton(match_frame, text="Contains", variable=self.var_match_type, 
                       value="contains").pack(anchor="w")
        ttk.Radiobutton(match_frame, text="Exact", variable=self.var_match_type, 
                       value="exact").pack(anchor="w")
        
        # OCR granularity
        gran_frame = ttk.LabelFrame(settings_frame, text="Granularity", padding=5)
        gran_frame.pack(fill="x", pady=5)
        self.var_granularity = tk.StringVar(value="word")
        ttk.Radiobutton(gran_frame, text="Characters", variable=self.var_granularity, value="char").pack(anchor="w")
        ttk.Radiobutton(gran_frame, text="Words", variable=self.var_granularity, value="word").pack(anchor="w")
        ttk.Radiobutton(gran_frame, text="Lines", variable=self.var_granularity, value="line").pack(anchor="w")

        # OCR Filters & PSM
        adv_frame = ttk.LabelFrame(settings_frame, text="Recognition", padding=5)
        adv_frame.pack(fill="x", pady=5)
        # Letters-only filter (no digits)
        self.var_letters_only = tk.BooleanVar(value=True)
        ttk.Checkbutton(adv_frame, text="Letters only (no digits)", variable=self.var_letters_only).pack(anchor="w")
        # PSM selection
        ttk.Label(adv_frame, text="PSM:").pack(anchor="w")
        self.var_psm = tk.StringVar(value="Default")
        psm_values = ["Default", "3", "4", "6", "7", "11", "13"]
        ttk.Combobox(adv_frame, textvariable=self.var_psm, values=psm_values, state="readonly", width=12).pack(anchor="w", pady=2)
        # Yellow filter advanced options (used when Only yellow is ON)
        # Defaults match OCR engine sensible defaults
        self.var_yellow_target = tk.StringVar(value="#FFD200")
        self.var_yellow_tol_h = tk.IntVar(value=10)
        self.var_yellow_tol_s = tk.IntVar(value=10)
        self.var_yellow_tol_v = tk.IntVar(value=10)
        self.var_yellow_min_ratio = tk.DoubleVar(value=0.08)
        self.var_yellow_min_s = tk.IntVar(value=50)
        self.var_yellow_min_v = tk.IntVar(value=120)

        yellow_frame = ttk.LabelFrame(adv_frame, text="Yellow Filter (Only yellow)", padding=5)
        yellow_frame.pack(fill="x", pady=5)

        # Target color row
        row_t = ttk.Frame(yellow_frame)
        row_t.pack(fill="x", pady=2)
        ttk.Label(row_t, text="Target (#RRGGBB):").pack(side="left")
        ttk.Entry(row_t, textvariable=self.var_yellow_target, width=12).pack(side="left", padx=5)

        # HSV tolerance row
        row_tol = ttk.Frame(yellow_frame)
        row_tol.pack(fill="x", pady=2)
        ttk.Label(row_tol, text="HSV tol H/S/V:").pack(side="left")
        ttk.Spinbox(row_tol, from_=0, to=90, increment=1, textvariable=self.var_yellow_tol_h, width=5).pack(side="left", padx=2)
        ttk.Spinbox(row_tol, from_=0, to=255, increment=1, textvariable=self.var_yellow_tol_s, width=5).pack(side="left", padx=2)
        ttk.Spinbox(row_tol, from_=0, to=255, increment=1, textvariable=self.var_yellow_tol_v, width=5).pack(side="left", padx=2)

        # Min ratio row
        row_ratio = ttk.Frame(yellow_frame)
        row_ratio.pack(fill="x", pady=2)
        ttk.Label(row_ratio, text="Min ratio:").pack(side="left")
        ttk.Spinbox(row_ratio, from_=0.0, to=1.0, increment=0.01, textvariable=self.var_yellow_min_ratio, width=6, format="%.2f").pack(side="left", padx=5)

        # Min S/V row
        row_sv = ttk.Frame(yellow_frame)
        row_sv.pack(fill="x", pady=2)
        ttk.Label(row_sv, text="Min S/V:").pack(side="left")
        ttk.Spinbox(row_sv, from_=0, to=255, increment=1, textvariable=self.var_yellow_min_s, width=5).pack(side="left", padx=2)
        ttk.Spinbox(row_sv, from_=0, to=255, increment=1, textvariable=self.var_yellow_min_v, width=5).pack(side="left", padx=2)
        
        # Window Binding settings
        window_frame = ttk.LabelFrame(settings_frame, text="Window Binding", padding=5)
        window_frame.pack(fill="x", pady=5)
        
        # Click backend selection
        ttk.Label(window_frame, text="Click Method:").pack(anchor="w")
        self.var_click_backend = tk.StringVar(value="winmsg")
        backend_frame = ttk.Frame(window_frame)
        backend_frame.pack(fill="x", pady=2)
        ttk.Radiobutton(backend_frame, text="WinMsg (No mouse move)", variable=self.var_click_backend, value="winmsg").pack(anchor="w")
        ttk.Radiobutton(backend_frame, text="Global (Move mouse)", variable=self.var_click_backend, value="global").pack(anchor="w")
        
        # Target window
        ttk.Label(window_frame, text="Target Window:").pack(anchor="w")
        self.var_target_window = tk.StringVar(value="Thien Long")
        target_frame = ttk.Frame(window_frame)
        target_frame.pack(fill="x", pady=2)
        ttk.Entry(target_frame, textvariable=self.var_target_window, width=20).pack(side="left", padx=(0, 5))
        ttk.Button(target_frame, text="Bind", command=self._bind_to_window).pack(side="left", padx=2)
        ttk.Button(target_frame, text="List", command=self._show_window_list).pack(side="left", padx=2)
        ttk.Button(target_frame, text="All Windows", command=self._show_all_windows).pack(side="left", padx=2)
        ttk.Button(target_frame, text="Refresh", command=self._refresh_window_binding).pack(side="left", padx=2)
        
        # Window status
        self.var_window_status = tk.StringVar(value="Not bound")
        self.window_status_label = ttk.Label(window_frame, textvariable=self.var_window_status, foreground="red")
        self.window_status_label.pack(anchor="w", pady=2)

        # Scan mode setting
        scan_mode_frame = ttk.LabelFrame(settings_frame, text="Scan Mode", padding=5)
        scan_mode_frame.pack(fill="x", pady=5)

        self.var_scan_mode = tk.StringVar(value="Image and Text")
        scan_mode_combo = ttk.Combobox(scan_mode_frame, textvariable=self.var_scan_mode,
                                     values=["Image and Text", "Only Image", "Only Text"],
                                     state="readonly", width=20)
        scan_mode_combo.pack(pady=2)
        
        # Repeat option (default ON)
        self.var_repeat = tk.BooleanVar(value=True)
        ttk.Checkbutton(settings_frame, text="Repeat", variable=self.var_repeat).pack(pady=10)
        
        # Repeat interval setting
        repeat_interval_frame = ttk.Frame(settings_frame)
        repeat_interval_frame.pack(fill="x", pady=5)
        ttk.Label(repeat_interval_frame, text="Repeat Interval (ms):").pack(side="left")
        self.var_repeat_interval_ms = tk.IntVar(value=1)
        ttk.Spinbox(repeat_interval_frame, from_=1, to=10000, increment=1, 
                   textvariable=self.var_repeat_interval_ms, width=8).pack(side="left", padx=5)

        # Image Matching settings
        # Variables
        self.var_use_image_mode = tk.BooleanVar(value=False)
        self.var_image_folder = tk.StringVar(value=r"c:\\best\\autoclick\\img")
        self.var_image_threshold = tk.DoubleVar(value=0.88)
        self.var_image_scales = tk.StringVar(value="1.0,0.9,1.1")
        self.var_image_color_verify = tk.BooleanVar(value=True)
        self.var_image_tol_h = tk.IntVar(value=10)
        self.var_image_tol_s = tk.IntVar(value=10)
        self.var_image_tol_v = tk.IntVar(value=10)

        img_frame = ttk.LabelFrame(settings_frame, text="Image Matching", padding=5)
        img_frame.pack(fill="x", pady=5)

        ttk.Checkbutton(img_frame, text="Use Image Matching (templates from folder)", variable=self.var_use_image_mode).pack(anchor="w")

        row_f = ttk.Frame(img_frame)
        row_f.pack(fill="x", pady=2)
        ttk.Label(row_f, text="Folder:").pack(side="left")
        ttk.Entry(row_f, textvariable=self.var_image_folder, width=28).pack(side="left", padx=5)
        ttk.Button(row_f, text="Browse", command=self._browse_image_folder).pack(side="left")

        row_thr = ttk.Frame(img_frame)
        row_thr.pack(fill="x", pady=2)
        ttk.Label(row_thr, text="Threshold:").pack(side="left")
        ttk.Spinbox(row_thr, from_=0.50, to=0.99, increment=0.01, textvariable=self.var_image_threshold, width=8, format="%.2f").pack(side="left", padx=5)
        ttk.Label(row_thr, text="Scales (comma):").pack(side="left", padx=(10, 2))
        ttk.Entry(row_thr, textvariable=self.var_image_scales, width=16).pack(side="left")

        row_cv = ttk.Frame(img_frame)
        row_cv.pack(fill="x", pady=2)
        ttk.Checkbutton(row_cv, text="Verify color (HSV mean)", variable=self.var_image_color_verify).pack(side="left")
        ttk.Label(row_cv, text="Tol H/S/V:").pack(side="left", padx=(10, 2))
        ttk.Spinbox(row_cv, from_=0, to=90, increment=1, textvariable=self.var_image_tol_h, width=5).pack(side="left", padx=2)
        ttk.Spinbox(row_cv, from_=0, to=255, increment=1, textvariable=self.var_image_tol_s, width=5).pack(side="left", padx=2)
        ttk.Spinbox(row_cv, from_=0, to=255, increment=1, textvariable=self.var_image_tol_v, width=5).pack(side="left", padx=2)
    
    def _create_steps_panel(self, parent):
        """Create Steps panel (middle column)"""
        steps_frame = ttk.LabelFrame(parent, text="Steps", padding=10)
        steps_frame.pack(side="left", fill="both", expand=True, padx=5)
        
        # Steps table with Mode column (enable multi-selection)
        columns = ("#", "Mode", "Text", "Action", "Wait for Click")
        self.steps_tree = ttk.Treeview(steps_frame, columns=columns, show="headings", height=15, selectmode="extended")
        
        # Configure columns
        self.steps_tree.heading("#", text="#")
        self.steps_tree.heading("Mode", text="Mode")
        self.steps_tree.heading("Text", text="Text/Image")
        self.steps_tree.heading("Action", text="Action")
        self.steps_tree.heading("Wait for Click", text="Wait for Click")
        
        self.steps_tree.column("#", width=30, minwidth=30)
        self.steps_tree.column("Mode", width=60, minwidth=50)
        self.steps_tree.column("Text", width=180, minwidth=100)
        self.steps_tree.column("Action", width=80, minwidth=60)
        self.steps_tree.column("Wait for Click", width=100, minwidth=80)
        
        # Scrollbar for table
        scrollbar = ttk.Scrollbar(steps_frame, orient="vertical", command=self.steps_tree.yview)
        self.steps_tree.configure(yscrollcommand=scrollbar.set)
        
        self.steps_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Bind events for step management
        self.steps_tree.bind("<Double-1>", lambda e: self._edit_selected_step())
        
        # Add keyboard shortcuts
        self.steps_tree.bind("<Control-d>", lambda e: self._duplicate_selected_steps())
        self.steps_tree.bind("<Delete>", lambda e: self._delete_selected_steps())
        self.steps_tree.bind("<Button-3>", self._show_context_menu)  # Right-click
        
        # Create context menu
        self.context_menu = tk.Menu(self, tearoff=0)
        self.context_menu.add_command(label="Edit Step", command=self._edit_selected_step)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Duplicate Step(s)", command=self._duplicate_selected_steps)
        self.context_menu.add_command(label="Delete Step(s)", command=self._delete_selected_steps)
    
    def _create_result_panel(self, parent):
        """Create Result panel (right column)"""
        self.result_frame = ttk.LabelFrame(parent, text="Log", padding=10)
        self.result_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))
        
        # Log only (full height)
        self.log_text = ScrolledText(self.result_frame, height=20, font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)
        
        # Bind logging toggle to show/hide panel
        self.var_enable_logging.trace_add("write", self._toggle_log_panel)
    
    def _toggle_log_panel(self, *args):
        """Show/hide log panel based on logging setting"""
        if self.var_enable_logging.get():
            self.result_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))
        else:
            self.result_frame.pack_forget()

    # -------- Event Handlers --------
    def _toggle_start_stop(self):
        """Toggle between start and stop"""
        if not self.is_running:
            self.start_run()
        else:
            self.stop_run()
    
    def _quick_add_step(self):
        """Add step from quick add controls"""
        text = self.var_quick_text.get().strip()
        mode = self.var_quick_mode.get()
        
        if not text:
            if mode == "image":
                messagebox.showwarning("Empty Input", "Please enter image filename to search for")
            else:
                messagebox.showwarning("Empty Input", "Please enter text to search for")
            return
        
        action = self.var_quick_action.get()
        row_any_raw = ""
        row_tol = 5
        
        # Add to steps tree
        step_num = len(self.steps_data) + 1
        display_text = text if mode == "text" else f"🖼️ {text}"
        item_id = self.steps_tree.insert("", "end", values=(step_num, mode.title(), display_text, action, "1.0s"))
        
        # Store step data
        step_data = {
            "mode": mode,
            "text": text,
            "action": action,
            "wait_for_click": 1.0,
            "number_of_clicks": 1,
            "verify_delay": 0,
            "isStepVerify": False,
            "isMulti": True,  # Default to true for new steps
            "row_any": row_any_raw,
            "row_tolerance": row_tol,
            "offset": {"left": 0, "right": 0, "up": 0, "down": 0},
            "item_id": item_id
        }
        self.steps_data.append(step_data)
        
        # Clear quick add fields
        self.var_quick_text.set("")
        # Keep row_any and tol for subsequent adds (do not clear)
        
        mode_desc = "image" if mode == "image" else "text"
        self._log(f"✅ Added step {step_num}: {mode_desc} '{text}' -> {action}")
    
    def _clear_all_steps(self):
        """Clear all steps"""
        if messagebox.askyesno("Clear All", "Are you sure you want to clear all steps?"):
            self.steps_tree.delete(*self.steps_tree.get_children())
            self.steps_data.clear()
            self._log("🗑️ Cleared all steps")
    
    def _pick_region(self):
        """Pick screen region using RegionPicker"""
        # Hide main window to avoid obstructing selection
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            picker = RegionPicker(app_instance=self)
            region = picker.pick_region()
            if region:
                x, y, w, h = region
                self.var_region.set(f"{x},{y},{w},{h}")
                self._log(f"📍 Selected region: {x},{y},{w},{h}")
        finally:
            # Restore main window
            try:
                self.deiconify()
                self.lift()
                self.focus_force()
            except Exception:
                pass
    
    def _browse_tesseract(self):
        """Browse for Tesseract executable"""
        filename = filedialog.askopenfilename(
            title="Select Tesseract executable",
            filetypes=[("Executable files", "*.exe"), ("All files", "*.*")]
        )
        if filename:
            self.var_tess.set(filename)
            self._log(f"📁 Set Tesseract path: {filename}")
    
    def _browse_image_folder(self):
        """Browse for image templates folder"""
        dirname = filedialog.askdirectory(
            title="Select Image Templates Folder",
            mustexist=True,
        )
        if dirname:
            self.var_image_folder.set(dirname)
            self._log(f"📁 Set image templates folder: {dirname}")
    
    def _save_config(self):
        """Save current configuration to JSON file"""
        try:
            # Normalize PSM value
            try:
                psm_raw = str(self.var_psm.get()).strip()
                psm = int(psm_raw) if psm_raw.lower() != "default" else None
            except Exception:
                psm = None
            config = {
                "tesseract_path": self.var_tess.get(),
                "language": self.var_lang.get(),
                "region": self.var_region.get(),
                "match_type": self.var_match_type.get(),
                "repeat": self.var_repeat.get(),
                "repeat_interval_ms": self.var_repeat_interval_ms.get(),
                "only_yellow": bool(self.var_only_yellow.get()),
                "granularity": self.var_granularity.get(),
                "letters_only": bool(self.var_letters_only.get()),
                "psm": psm,
                # Yellow similarity parameters
                "yellow_target": self.var_yellow_target.get(),
                "yellow_tolerance_hsv": [
                    int(self.var_yellow_tol_h.get()),
                    int(self.var_yellow_tol_s.get()),
                    int(self.var_yellow_tol_v.get()),
                ],
                "yellow_min_ratio": float(self.var_yellow_min_ratio.get()),
                "yellow_min_sv": [
                    int(self.var_yellow_min_s.get()),
                    int(self.var_yellow_min_v.get()),
                ],
                # Image matching configuration
                "use_image_mode": bool(self.var_use_image_mode.get()),
                "image_folder": self.var_image_folder.get(),
                "image_threshold": float(self.var_image_threshold.get()),
                "image_scales": self.var_image_scales.get(),  # string; engine accepts string or list
                "image_color_verify": bool(self.var_image_color_verify.get()),
                "image_color_tolerance_hsv": [
                    int(self.var_image_tol_h.get()),
                    int(self.var_image_tol_s.get()),
                    int(self.var_image_tol_v.get()),
                ],
                # Window binding configuration
                "click_backend": self.var_click_backend.get(),
                "target_window": self.var_target_window.get(),
                "scan_mode": self.var_scan_mode.get(), # Added scan mode
                "enable_logging": self.var_enable_logging.get(),
                "steps": [{
                    "mode": step.get("mode", "image"),
                    "text": step["text"],
                    "action": step.get("action", "click"),
                    "wait_for_click": step.get("wait_for_click", 1.0),
                    "number_of_clicks": step.get("number_of_clicks", 1),
                    "verify_delay": step.get("verify_delay", 0),
                    "isStepVerify": step.get("isStepVerify", False),
                    "isMulti": step.get("isMulti", False),
                    "verify_interval": step.get("verify_interval", 30),
                    "verify_count_limit": step.get("verify_count_limit", 30),
                    "verify_region": step.get("verify_region", ""),
                    "row_any": step.get("row_any", ""),
                    "row_tolerance": step.get("row_tolerance", 5),
                    "offset": step.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0})
                } for step in self.steps_data]
            }
            
            filename = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
                title="Save Configuration"
            )
            
            if filename:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)
                self._log(f"💾 Saved config to: {filename}")
                messagebox.showinfo("Saved", f"Configuration saved to:\n{filename}")
                
        except Exception as e:
            self._log(f"❌ Error saving config: {e}")
            messagebox.showerror("Save Error", f"Failed to save configuration:\n{e}")

    def start_run(self):
        """Start the auto-click process"""
        if not self.steps_data:
            messagebox.showwarning("No Steps", "Please add at least one step before starting.")
            return
        
        # Check Tesseract setup
        tess_path = self.var_tess.get().strip()
        if not tess_path or not os.path.isfile(tess_path):
            messagebox.showerror("Tesseract Error", "Please set a valid Tesseract path.")
            return
        
        # Prepare config
        config = {
            "scan_mode": self.var_scan_mode.get(),
            "enable_logging": self.var_enable_logging.get(),
            "region": self._parse_region(),
            "language": self.var_lang.get() or "vie+eng",
            "repeat": self.var_repeat.get(),
            "repeat_interval_ms": self.var_repeat_interval_ms.get(),
            "only_yellow": bool(self.var_only_yellow.get()),
            "granularity": self.var_granularity.get(),
            "timeout_seconds": 2.0,  # Reduced from 5.0 for faster scanning
            "letters_only": bool(self.var_letters_only.get()),
            "psm": self._get_psm_value(),
            # Yellow similarity parameters
            "yellow_target": self.var_yellow_target.get(),
            "yellow_tolerance_hsv": [
                int(self.var_yellow_tol_h.get()),
                int(self.var_yellow_tol_s.get()),
                int(self.var_yellow_tol_v.get()),
            ],
            "yellow_min_ratio": float(self.var_yellow_min_ratio.get()),
            "yellow_min_sv": [
                int(self.var_yellow_min_s.get()),
                int(self.var_yellow_min_v.get()),
            ],
            "use_image_mode": self.var_use_image_mode.get(),
            "image_folder": self.var_image_folder.get(),
            "image_threshold": float(self.var_image_threshold.get()),
            "image_scales": self.var_image_scales.get(),
            "image_color_verify": bool(self.var_image_color_verify.get()),
            "image_color_tolerance_hsv": [
                int(self.var_image_tol_h.get()),
                int(self.var_image_tol_s.get()),
                int(self.var_image_tol_v.get()),
            ],
            "click_backend": self.var_click_backend.get(),
            "target_window": self.var_target_window.get(),
        }
        
        # Convert steps to engine format
        steps = [
            {
                "mode": step_data.get("mode", "image"),
                "text": step_data["text"],
                "action": step_data["action"],
                "time": step_data.get("wait_for_click", 1.0),
                "region": None,
                "offset": step_data.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0}),
                # Pass row gating to engine (engine accepts str or list)
                "row_require_any": step_data.get("row_any", ""),
                "row_tolerance": step_data.get("row_tolerance", 5),
                "wait_for_click": step_data.get("wait_for_click", 1.0),
                "number_of_clicks": step_data.get("number_of_clicks", 1),
                "verify_delay": step_data.get("verify_delay", 0),
                "verify_interval": step_data.get("verify_interval", 1000),
                "verify_region": step_data.get("verify_region", ""),
                "isStepVerify": step_data.get("isStepVerify", False),
                "isMulti": step_data.get("isMulti", False),
            }
            for step_data in self.steps_data
        ]
        
        # Update UI state
        self.is_running = True
        self.btn_start_stop.configure(text="⏹ Stop", style="Stop.TButton")
        
        # Configure stop button style
        style = ttk.Style()
        style.configure("Stop.TButton", font=("Arial", 12, "bold"))
        
        # Start automation with optimized single-pass scanning
        if self.automation_engine.start_optimized_sequence(steps, config, self._log):
            self._log("🚀 Started optimized auto-click process...")
        else:
            self._log("❌ Failed to start automation")
            self.stop_run()
    
    def _load_config(self):
        """Load configuration from JSON file"""
        try:
            filename = filedialog.askopenfilename(
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
                title="Load Configuration"
            )
            
            if not filename:
                return
                
            with open(filename, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # Load settings
            self.var_tess.set(config.get("tesseract_path", ""))
            self.var_lang.set(config.get("language", "vie+eng"))
            self.var_region.set(config.get("region", ""))
            self.var_match_type.set(config.get("match_type", "contains"))
            self.var_repeat.set(config.get("repeat", True))
            self.var_repeat_interval_ms.set(config.get("repeat_interval_ms", 1))
            self.var_only_yellow.set(config.get("only_yellow", True))
            self.var_granularity.set(config.get("granularity", "word"))
            self.var_letters_only.set(config.get("letters_only", True))
            self.var_psm.set(config.get("psm", ""))
            
            # Load yellow filter settings
            self.var_yellow_target.set(config.get("yellow_target", "#FFD200"))
            yellow_tol = config.get("yellow_tolerance_hsv", [10, 10, 10])
            self.var_yellow_tol_h.set(yellow_tol[0])
            self.var_yellow_tol_s.set(yellow_tol[1])
            self.var_yellow_tol_v.set(yellow_tol[2])
            self.var_yellow_min_ratio.set(config.get("yellow_min_ratio", 0.08))
            yellow_min_sv = config.get("yellow_min_sv", [50, 120])
            self.var_yellow_min_s.set(yellow_min_sv[0])
            self.var_yellow_min_v.set(yellow_min_sv[1])
            
            # Load image settings
            self.var_use_image_mode.set(config.get("use_image_mode", False))
            self.var_image_folder.set(config.get("image_folder", "c:/best/autoclick/img"))
            self.var_image_threshold.set(config.get("image_threshold", 0.88))
            self.var_image_scales.set(config.get("image_scales", "1.0,0.9,1.1"))
            self.var_image_color_verify.set(config.get("image_color_verify", True))
            image_tol = config.get("image_color_tolerance_hsv", [10, 10, 10])
            self.var_image_tol_h.set(image_tol[0])
            self.var_image_tol_s.set(image_tol[1])
            self.var_image_tol_v.set(image_tol[2])
            
            # Load window binding settings
            self.var_click_backend.set(config.get("click_backend", "global"))
            if config.get("target_window"):
                self.var_target_window.set(config.get("target_window"))
            else:
                self.var_target_window.set("Thien Long")

            # Load scan mode
            self.var_scan_mode.set(config.get("scan_mode", "Image and Text"))
            
            # Load logging setting
            self.var_enable_logging.set(config.get("enable_logging", True))
            
            # Clear and load steps
            self.steps_tree.delete(*self.steps_tree.get_children())
            self.steps_data.clear()
            
            for i, step in enumerate(config.get("steps", []), 1):
                mode = step.get("mode", "image")
                text = step["text"]
                action = step["action"]
                
                # Handle legacy timing parameters - convert old wait_time to wait_for_click if needed
                wait_for_click = step.get("wait_for_click")
                if wait_for_click is None:
                    # Fallback to legacy wait_time if wait_for_click not present
                    wait_for_click = step.get("wait_time", 1.0)
                
                display_text = text if mode == "text" else f"🖼️ {text}"
                item_id = self.steps_tree.insert("", "end", values=(
                    i, mode.title(), display_text, 
                    action, f"{wait_for_click}s"
                ))
                
                step_data = {
                    "mode": mode,
                    "text": text,
                    "action": action,
                    "wait_for_click": wait_for_click,
                    "number_of_clicks": step.get("number_of_clicks", 1),
                    "verify_delay": step.get("verify_delay", 0),
                    "isStepVerify": step.get("isStepVerify", False),
                    "isMulti": step.get("isMulti", False),  # Default to True for backward compatibility
                    # Handle legacy row parameter names
                    "row_any": step.get("row_any", step.get("row_require_any", "")),
                    "row_tolerance": step.get("row_tolerance", 5),
                    "offset": step.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0}),
                    "item_id": item_id
                }
                self.steps_data.append(step_data)
            
            self._log(f"📂 Loaded config from: {filename}")
            self._log(f"✅ Loaded {len(self.steps_data)} steps")
            
            # Check for legacy format and inform user
            has_legacy_steps = any("wait_time" in step or "click_delay" in step for step in config.get("steps", []))
            if has_legacy_steps:
                messagebox.showinfo("Legacy Config Loaded", f"Configuration loaded from:\n{filename}\n\nLoaded {len(self.steps_data)} steps\n\n⚠️ Legacy timing parameters were automatically converted to the new format.")
            else:
                messagebox.showinfo("Loaded", f"Configuration loaded from:\n{filename}\n\nLoaded {len(self.steps_data)} steps")
            
        except Exception as e:
            self._log(f"❌ Error loading config: {e}")
            messagebox.showerror("Load Error", f"Failed to load configuration:\n{e}\n\nNote: If this is an old config file, some legacy parameters may not be compatible.")
    
    def _update_detected_text(self, text: str):
        """Legacy method - now just logs the text"""
        # Convert detected text to log message
        self._log(f"📍 Region scan result: {text.split('Detected')[0].strip()}")
        if "Detected" in text:
            detected_part = text.split("Detected")[1]
            self._log(f"🔍 {detected_part.strip()}")
    
    def _get_psm_value(self):
        """Get PSM value with proper error handling"""
        try:
            psm_raw = str(self.var_psm.get()).strip()
            if psm_raw.lower() == "default" or psm_raw.lower() == "none" or not psm_raw:
                return None
            return int(psm_raw)
        except (ValueError, AttributeError):
            return None
    
    def _show_edit_dialog(self, step_data):
        """Show edit dialog for a step"""
        dialog = tk.Toplevel(self)
        dialog.title("Edit Step")
        dialog.geometry("500x600")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f"+{x}+{y}")
        
        # Create scrollable frame
        canvas = tk.Canvas(dialog)
        scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Main content frame
        main_frame = ttk.Frame(scrollable_frame)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Step Info Section
        info_frame = ttk.LabelFrame(main_frame, text="📝 Step Information", padding=10)
        info_frame.pack(fill="x", pady=(0, 10))
        
        # Mode and Action (side by side)
        mode_action_frame = ttk.Frame(info_frame)
        mode_action_frame.pack(fill="x", pady=5)
        
        ttk.Label(mode_action_frame, text="🖼️ Mode:").pack(side="left")
        mode_var = tk.StringVar(value=step_data.get("mode", "image"))
        mode_combo = ttk.Combobox(mode_action_frame, textvariable=mode_var, 
                                 values=["image", "text"], width=10, state="readonly")
        mode_combo.pack(side="left", padx=(5, 20))
        
        ttk.Label(mode_action_frame, text="⚡ Action:").pack(side="left")
        action_var = tk.StringVar(value=step_data.get("action", "click"))
        action_combo = ttk.Combobox(mode_action_frame, textvariable=action_var,
                                   values=["click", "double_click"], width=12, state="readonly")
        action_combo.pack(side="left", padx=5)
        
        # Text/Image input
        ttk.Label(info_frame, text="Text/Image:").pack(anchor="w", pady=(10, 2))
        text_var = tk.StringVar(value=step_data.get("text", ""))
        ttk.Entry(info_frame, textvariable=text_var, width=50).pack(fill="x", pady=(0, 5))
        
        # Timing Section
        timing_frame = ttk.LabelFrame(main_frame, text="⏱️ Timing Settings", padding=10)
        timing_frame.pack(fill="x", pady=(0, 10))
        
        # Wait for Click and Number of Clicks (side by side)
        timing_grid = ttk.Frame(timing_frame)
        timing_grid.pack(fill="x", pady=5)
        
        ttk.Label(timing_grid, text="Wait for Click (s):").grid(row=0, column=0, sticky="w", padx=(0, 5))
        wait_var = tk.DoubleVar(value=step_data.get("wait_for_click", 1.0))
        ttk.Spinbox(timing_grid, from_=0.1, to=10.0, increment=0.1, textvariable=wait_var, width=8).grid(row=0, column=1, sticky="w")
        
        ttk.Label(timing_grid, text="Number of Clicks:").grid(row=0, column=2, sticky="w", padx=(20, 5))
        clicks_var = tk.IntVar(value=step_data.get("number_of_clicks", 1))
        ttk.Spinbox(timing_grid, from_=1, to=20, increment=1, textvariable=clicks_var, width=8).grid(row=0, column=3, sticky="w")
        
        # Multi-Click Section
        multi_frame = ttk.LabelFrame(main_frame, text="🎯 Multi-Click Settings", padding=10)
        multi_frame.pack(fill="x", pady=(0, 10))
        
        is_multi_var = tk.BooleanVar(value=step_data.get("isMulti", False))
        multi_check = ttk.Checkbutton(multi_frame, text="Click all found positions (when multiple matches)", variable=is_multi_var)
        multi_check.pack(anchor="w", pady=5)
        
        # Info label for multi-click logic
        multi_info_frame = ttk.Frame(multi_frame)
        multi_info_frame.pack(fill="x", pady=2)
        ttk.Label(multi_info_frame, text="ℹ️ When enabled: clicks all matching positions. When disabled: clicks only first match", 
                 foreground="gray").pack(anchor="w")
        
        # Verification Section
        verify_frame = ttk.LabelFrame(main_frame, text="🔍 Verification Settings", padding=10)
        verify_frame.pack(fill="x", pady=(0, 10))
        
        verify_var = tk.BooleanVar(value=step_data.get("isStepVerify", False))
        verify_check = ttk.Checkbutton(verify_frame, text="This is a verification step", variable=verify_var)
        verify_check.pack(anchor="w", pady=5)
        
        # Verification content frame (initially hidden)
        verify_content = ttk.Frame(verify_frame)
        
        # Verification parameters (compact)
        verify_params_frame = ttk.Frame(verify_content)
        verify_params_frame.pack(fill="x", pady=2)
        
        ttk.Label(verify_params_frame, text="Interval (ms):").grid(row=0, column=0, sticky="w", padx=(0, 5))
        verify_interval_var = tk.IntVar(value=step_data.get("verify_interval", 30))
        ttk.Spinbox(verify_params_frame, from_=10, to=1000, increment=10, 
                   textvariable=verify_interval_var, width=6).grid(row=0, column=1, sticky="w")
        
        ttk.Label(verify_params_frame, text="Count Limit:").grid(row=0, column=2, sticky="w", padx=(10, 5))
        verify_count_var = tk.IntVar(value=step_data.get("verify_count_limit", 30))
        ttk.Spinbox(verify_params_frame, from_=5, to=100, increment=5, 
                   textvariable=verify_count_var, width=6).grid(row=0, column=3, sticky="w")
        
        # Verification region (compact)
        region_frame = ttk.Frame(verify_content)
        region_frame.pack(fill="x", pady=2)
        ttk.Label(region_frame, text="Verify Region:").pack(side="left")
        verify_region_var = tk.StringVar(value=step_data.get("verify_region", ""))
        verify_region_entry = ttk.Entry(region_frame, textvariable=verify_region_var, width=15)
        verify_region_entry.pack(side="left", padx=5)
        
        def pick_verify_region():
            """Open region picker for verification region"""
            try:
                # Hide dialog window to make region picking easier
                dialog.withdraw()
                
                from ui.region_picker import RegionPicker
                picker = RegionPicker(self)  # Pass main app instance instead of dialog
                result = picker.pick_region()
                if result:
                    x, y, w, h = result
                    region_str = f"{x},{y},{w},{h}"
                    verify_region_var.set(region_str)
                    self._log(f"📍 Verification region set: {region_str}")
            except Exception as e:
                messagebox.showerror("Region Picker Error", f"Failed to open region picker: {str(e)}")
            finally:
                # Restore dialog window
                dialog.deiconify()
                dialog.lift()
                dialog.focus_force()
        
        verify_region_btn = ttk.Button(region_frame, text="📍 Pick", command=pick_verify_region, width=6)
        verify_region_btn.pack(side="left", padx=2)
        
        def toggle_verify_params():
            if verify_var.get():
                verify_content.pack(fill="x", pady=5)
            else:
                verify_content.pack_forget()
        
        verify_check.config(command=toggle_verify_params)
        toggle_verify_params()  # Initial state
        
        # Button frame (fixed at bottom)
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill="x", pady=(20, 0))
        
        def save_changes():
            # Update step data
            step_data["mode"] = mode_var.get()
            step_data["text"] = text_var.get()
            step_data["action"] = action_var.get()
            step_data["wait_for_click"] = wait_var.get()
            step_data["number_of_clicks"] = clicks_var.get()
            step_data["isMulti"] = is_multi_var.get()
            step_data["isStepVerify"] = verify_var.get()
            step_data["verify_interval"] = verify_interval_var.get()
            step_data["verify_count_limit"] = verify_count_var.get()
            step_data["verify_region"] = verify_region_var.get()
            
            # Update tree display
            step_num = self.steps_data.index(step_data) + 1
            mode = step_data["mode"]
            text = step_data["text"]
            display_text = text if mode == "text" else f"🖼️ {text}"
            
            self.steps_tree.item(step_data["item_id"], values=(
                step_num, mode.title(), display_text, 
                step_data["action"], f"{step_data['wait_for_click']}s"
            ))
            
            # Calculate interval for logging
            interval = step_data["wait_for_click"] / step_data["number_of_clicks"] if step_data["number_of_clicks"] > 1 else 0
            self._log(f"✏️ Updated step {step_num}: {mode} '{text}' (wait: {step_data['wait_for_click']}s, clicks: {step_data['number_of_clicks']}, interval: {interval:.2f}s)")
            dialog.destroy()
        
        # Button layout (fixed at bottom)
        ttk.Button(btn_frame, text="❌ Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(btn_frame, text="💾 Save", command=save_changes).pack(side="right", padx=(0, 5))
        
        # Enable mouse wheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        
        canvas.bind("<MouseWheel>", _on_mousewheel)
        
        # Pack canvas and scrollbar
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Focus on text entry
        text_var.trace_add("write", lambda *args: None)  # Placeholder for validation if needed
        dialog.focus_set()
    
    def _renumber_steps(self):
        """Renumber all steps in the tree view"""
        for idx, step_data in enumerate(self.steps_data, 1):
            mode = step_data["mode"]
            text = step_data["text"]
            display_text = text if mode == "text" else f"🖼️ {text}"
            
            self.steps_tree.item(step_data["item_id"], values=(
                idx, mode.title(), display_text, 
                step_data["action"], f"{step_data['wait_for_click']}s"
            ))
    
    def _log(self, message: str):
        """Add message to log panel"""
        # Check if logging is enabled
        if not self.var_enable_logging.get():
            return
            
        timestamp = time.strftime("%H:%M:%S")
        log_message = f"[{timestamp}] {message}\n"
        
        self.log_text.insert(tk.END, log_message)
        self.log_text.see(tk.END)
    
    def _show_context_menu(self, event):
        """Show context menu on right-click"""
        # Select the item under cursor if not already selected
        item = self.steps_tree.identify_row(event.y)
        if item:
            # If item is not in current selection, select only this item
            if item not in self.steps_tree.selection():
                self.steps_tree.selection_set(item)
            
            # Update context menu labels based on selection count
            selection_count = len(self.steps_tree.selection())
            if selection_count > 1:
                self.context_menu.entryconfig(0, label=f"Edit Step (select 1 only)")
                self.context_menu.entryconfig(2, label=f"Duplicate {selection_count} Steps")
                self.context_menu.entryconfig(3, label=f"Delete {selection_count} Steps")
            else:
                self.context_menu.entryconfig(0, label="Edit Step")
                self.context_menu.entryconfig(2, label="Duplicate Step")
                self.context_menu.entryconfig(3, label="Delete Step")
            
            self.context_menu.post(event.x_root, event.y_root)
    
    def _delete_selected_steps(self):
        """Delete the selected steps from the table"""
        selection = self.steps_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select step(s) to delete")
            return
        
        count = len(selection)
        step_word = "step" if count == 1 else "steps"
        if messagebox.askyesno("Delete Steps", f"Are you sure you want to delete {count} selected {step_word}?"):
            # Remove from steps_data (in reverse order to maintain indices)
            items_to_remove = []
            for item_id in selection:
                for i, step_data in enumerate(self.steps_data):
                    if step_data["item_id"] == item_id:
                        items_to_remove.append(i)
                        break
            
            # Sort in reverse order and remove
            for i in sorted(items_to_remove, reverse=True):
                del self.steps_data[i]
            
            # Remove from tree
            for item_id in selection:
                self.steps_tree.delete(item_id)
            
            # Renumber remaining steps
            self._renumber_steps()
            self._log(f"🗑️ Deleted {count} selected {step_word}")
    
    def _edit_selected_step(self):
        """Edit the selected step (only works with single selection)"""
        selection = self.steps_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select a step to edit")
            return
        
        if len(selection) > 1:
            messagebox.showwarning("Multiple Selection", "Please select only one step to edit")
            return
        
        item_id = selection[0]
        
        # Find step data
        step_data = None
        for data in self.steps_data:
            if data["item_id"] == item_id:
                step_data = data
                break
        
        if not step_data:
            return
        
        # Create edit dialog
        self._show_edit_dialog(step_data)
    
    def _duplicate_selected_steps(self):
        """Duplicate the selected steps"""
        selection = self.steps_tree.selection()
        if not selection:
            messagebox.showwarning("No Selection", "Please select step(s) to duplicate")
            return
        
        # Get selected step data in order
        selected_steps = []
        for item_id in selection:
            for step_data in self.steps_data:
                if step_data["item_id"] == item_id:
                    selected_steps.append(step_data)
                    break
        
        # Sort by current position in steps_data to maintain order
        selected_steps.sort(key=lambda x: self.steps_data.index(x))
        
        # Duplicate each step
        duplicated_count = 0
        for step_data in selected_steps:
            new_step_data = {
                "mode": step_data["mode"],
                "text": step_data["text"],
                "action": step_data["action"],
                "wait_for_click": step_data.get("wait_for_click", 1.0),
                "number_of_clicks": step_data.get("number_of_clicks", 1),
                "verify_delay": step_data.get("verify_delay", 0),
                "isStepVerify": step_data.get("isStepVerify", False),
                "isMulti": step_data.get("isMulti", False),
                "verify_interval": step_data.get("verify_interval", 30),
                "verify_count_limit": step_data.get("verify_count_limit", 30),
                "verify_region": step_data.get("verify_region", ""),
                "row_any": step_data.get("row_any", ""),
                "row_tolerance": step_data.get("row_tolerance", 5),
                "offset": step_data.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0}),
            }
            
            # Add to steps tree
            step_num = len(self.steps_data) + 1
            mode = new_step_data["mode"]
            text = new_step_data["text"]
            display_text = text if mode == "text" else f"🖼️ {text}"
            item_id = self.steps_tree.insert("", "end", values=(
                step_num, mode.title(), display_text, 
                new_step_data["action"], f"{new_step_data['wait_for_click']}s"
            ))
            
            new_step_data["item_id"] = item_id
            self.steps_data.append(new_step_data)
            duplicated_count += 1
        
        # Renumber all steps
        self._renumber_steps()
        
        step_word = "step" if duplicated_count == 1 else "steps"
        self._log(f"📋 Duplicated {duplicated_count} {step_word}")
    
    def stop_run(self):
        """Stop the auto-click process"""
        self.automation_engine.stop_sequence()
        self.is_running = False
        self.btn_start_stop.configure(text="▶ Start", style="Accent.TButton")
        self._log("⏹ Stopped auto-click process")
    
    def _parse_region(self):
        """Parse region string to tuple"""
        raw = self.var_region.get().strip()
        if not raw:
            return None
        try:
            parts = [int(p.strip()) for p in raw.split(",")]
            if len(parts) == 4:
                return tuple(parts)
        except Exception:
            pass
        return None
    
    # -------- Hotkey Support --------
    def start_hotkey_listener(self):
        """Start hotkey listener in background thread"""
        def hotkey_worker():
            try:
                keyboard.add_hotkey('f9', self._toggle_start_stop)
                keyboard.add_hotkey('f10', self.stop_run)
                keyboard.wait()  # Keep thread alive
            except Exception as e:
                self._log(f"Hotkey error: {e}")
        
        self.hotkey_thread = threading.Thread(target=hotkey_worker, daemon=True)
        self.hotkey_thread.start()
    
    def _bind_to_window(self):
        """Bind to target window"""
        def bind_worker():
            try:
                self.after(0, lambda: self._log("🔄 Starting window binding process..."))
                
                from core.autohotkey_clicker import autohotkey_clicker
                
                target = self.var_target_window.get().strip()
                if not target:
                    self.after(0, lambda: messagebox.showwarning("Warning", "Please enter a window title"))
                    return
                
                self.after(0, lambda: self._log(f"🔍 Searching for window: '{target}'"))
                
                # Set click backend
                backend = self.var_click_backend.get()
                autohotkey_clicker.set_click_backend(backend)
                self.after(0, lambda: self._log(f"🔧 Using backend: {backend}"))
                
                # Try to bind to window (this will start AutoHotkey internally)
                self.after(0, lambda: self._log(f"🔗 Attempting to bind to window..."))
                success = autohotkey_clicker.bind_to_window(title_substring=target)
                
                # Update UI in main thread
                if success:
                    self.after(0, lambda: self.var_window_status.set(f"✅ Bound to: {target}"))
                    self.after(0, lambda: self.window_status_label.configure(foreground="green"))
                    self.after(0, lambda: self._log(f"🎯 Successfully bound to window: {target}"))
                    self.after(0, lambda: self._log(f"🔧 Click backend: AutoHotkey"))
                else:
                    self.after(0, lambda: self.var_window_status.set("❌ Window not found"))
                    self.after(0, lambda: self.window_status_label.configure(foreground="red"))
                    self.after(0, lambda: self._log(f"❌ Failed to bind to window: {target}"))
                    self.after(0, lambda: self._log("💡 Check console output for detailed debug information"))
                    self.after(0, lambda: self._log("💡 Try using 'List' or 'All Windows' to find the correct window name"))
                    
            except Exception as e:
                self.after(0, lambda: self._log(f"❌ Error binding to window: {e}"))
                self.after(0, lambda: self.var_window_status.set("❌ Binding error"))
                self.after(0, lambda: self.window_status_label.configure(foreground="red"))
        
        # Run binding in separate thread to prevent UI freeze
        threading.Thread(target=bind_worker, daemon=True).start()
    
    def _refresh_window_binding(self):
        """Refresh window binding status and try to reconnect"""
        def refresh_worker():
            try:
                from core.autohotkey_clicker import autohotkey_clicker
                
                target = self.var_target_window.get().strip()
                if not target:
                    self.after(0, lambda: self.var_window_status.set("❌ No target window"))
                    self.after(0, lambda: self.window_status_label.configure(foreground="red"))
                    return
                
                # Check if window is available now
                windows = autohotkey_clicker.get_available_windows()
                matching_windows = [w for w in windows if target.lower() in w.get('title', '').lower()]
                
                if matching_windows:
                    # Try to bind to the first matching window
                    success = autohotkey_clicker.bind_to_window(target)
                    if success:
                        self.after(0, lambda: self.var_window_status.set("✅ Window bound"))
                        self.after(0, lambda: self.window_status_label.configure(foreground="green"))
                        self.after(0, lambda: self._log(f"✅ Successfully bound to window: {matching_windows[0].get('title', '')}"))
                    else:
                        self.after(0, lambda: self.var_window_status.set("❌ Bind failed"))
                        self.after(0, lambda: self.window_status_label.configure(foreground="red"))
                        self.after(0, lambda: self._log(f"❌ Failed to bind to available window"))
                else:
                    self.after(0, lambda: self.var_window_status.set("❌ Window not available"))
                    self.after(0, lambda: self.window_status_label.configure(foreground="red"))
                    self.after(0, lambda: self._log(f"❌ Window '{target}' not found in available windows"))
                    
            except Exception as e:
                self.after(0, lambda: self._log(f"❌ Error refreshing window binding: {e}"))
        
        # Run refresh in separate thread to prevent UI freeze
        threading.Thread(target=refresh_worker, daemon=True).start()
    
    def _show_all_windows(self):
        """Show detailed list of ALL visible windows with process info"""
        def show_windows_worker():
            try:
                from core.autohotkey_clicker import autohotkey_clicker
                
                # Use the existing autohotkey_clicker functionality
                windows = autohotkey_clicker.get_available_windows()
                
                if not windows:
                    self.after(0, lambda: messagebox.showinfo("No Windows", 
                                      "No visible windows found.\n\n" +
                                      "Possible causes:\n" +
                                      "- AutoHotkey not installed\n" +
                                      "- AutoHotkey script not running"))
                    return
                
                # Process windows data in worker thread
                all_windows = []
                for win in windows:
                    all_windows.append({
                        'hwnd': win.get('hwnd', 0),
                        'title': win.get('title', 'No Title'),
                        'exe': 'Unknown',  # Process info not available from basic autohotkey_clicker
                        'pid': win.get('pid', 0),
                        'size': f"{win.get('client_size', (0,0))[0]}x{win.get('client_size', (0,0))[1]}" if win.get('client_size') else 'Unknown'
                    })
                
                # Show dialog in main thread
                self.after(0, lambda: self._create_windows_dialog(all_windows))
                
            except Exception as e:
                self.after(0, lambda: self._log(f"❌ Error showing windows: {e}"))
        
        # Run in separate thread to prevent UI freeze
        threading.Thread(target=show_windows_worker, daemon=True).start()
    
    def _create_windows_dialog(self, all_windows):
        """Create and show the windows selection dialog"""
        # Create detailed window display dialog
        dialog = tk.Toplevel(self)
        dialog.title(f"Tất cả cửa sổ hiện tại ({len(all_windows)} cửa sổ)")
        dialog.geometry("900x600")
        dialog.transient(self)
        dialog.grab_set()
        
        # Main frame
        main_frame = ttk.Frame(dialog, padding=10)
        main_frame.pack(fill="both", expand=True)
        
        # Info label
        info_label = ttk.Label(main_frame, text=f"Tìm thấy {len(all_windows)} cửa sổ hiển thị:")
        info_label.pack(anchor="w", pady=(0, 5))
        
        # Treeview for detailed display
        tree_frame = ttk.Frame(main_frame)
        tree_frame.pack(fill="both", expand=True, pady=5)
        
        # Create treeview with columns
        columns = ("STT", "HWND", "Size", "Process", "Title")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
        
        # Configure columns
        tree.heading("STT", text="STT")
        tree.heading("HWND", text="HWND")
        tree.heading("Size", text="Kích thước")
        tree.heading("Process", text="Process")
        tree.heading("Title", text="Tiêu đề cửa sổ")
        
        tree.column("STT", width=50, anchor="center")
        tree.column("HWND", width=80, anchor="center")
        tree.column("Size", width=100, anchor="center")
        tree.column("Process", width=150, anchor="w")
        tree.column("Title", width=400, anchor="w")
        
        # Add scrollbars
        v_scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        h_scrollbar = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)
        
        # Pack treeview and scrollbars
        tree.pack(side="left", fill="both", expand=True)
        v_scrollbar.pack(side="right", fill="y")
        h_scrollbar.pack(side="bottom", fill="x")
        
        # Sort windows by title
        all_windows.sort(key=lambda x: x['title'].lower())
        
        # Populate treeview
        for i, win in enumerate(all_windows, 1):
            tree.insert("", "end", values=(
                i,
                win['hwnd'],
                win['size'],
                win['exe'],
                win['title']
            ))
        
        # Buttons frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill="x", pady=10)
        
        def use_selected():
            selection = tree.selection()
            if selection:
                item = tree.item(selection[0])
                title = item['values'][4]  # Title column
                self.var_target_window.set(title)
                dialog.destroy()
                self._bind_to_window()
        
        def copy_title():
            selection = tree.selection()
            if selection:
                item = tree.item(selection[0])
                title = item['values'][4]
                dialog.clipboard_clear()
                dialog.clipboard_append(title)
                messagebox.showinfo("Copied", f"Đã copy: {title}")
        
        # Find potential game windows
        game_keywords = ['thien', 'long', 'tlbb', 'game', 'client', '天龙', '八部']
        potential_games = []
        for win in all_windows:
            title_lower = win['title'].lower()
            for keyword in game_keywords:
                if keyword in title_lower:
                    potential_games.append(win)
                    break
        
        if potential_games:
            game_info = ttk.Label(main_frame, 
                                text=f"🎮 Tìm thấy {len(potential_games)} cửa sổ có thể là game",
                                foreground="green")
            game_info.pack(anchor="w", pady=5)
        
        ttk.Button(btn_frame, text="Sử dụng cửa sổ được chọn", command=use_selected).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Copy tên cửa sổ", command=copy_title).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Đóng", command=dialog.destroy).pack(side="right", padx=5)
        
        # Log to console as well
        self._log(f"📋 Hiển thị {len(all_windows)} cửa sổ trong dialog")
    
    def _show_window_list(self):
        """Show list of available windows"""
        def show_list_worker():
            try:
                from core.autohotkey_clicker import autohotkey_clicker
                
                windows = autohotkey_clicker.get_available_windows()
                if not windows:
                    self.after(0, lambda: messagebox.showinfo("No Windows", 
                                      "No visible windows found.\n\n" +
                                      "Possible solutions:\n" +
                                      "• Open the Thien Long game first\n" +
                                      "• Try using 'Global (Move mouse)' mode instead\n" +
                                      "• Check if the game window has a different title"))
                    return
                
                # Show dialog in main thread
                self.after(0, lambda: self._create_window_list_dialog(windows))
                
            except Exception as e:
                self.after(0, lambda: self._log(f"❌ Error showing window list: {e}"))
        
        # Run in separate thread to prevent UI freeze
        threading.Thread(target=show_list_worker, daemon=True).start()
    
    def _create_window_list_dialog(self, windows):
        """Create and show the window list dialog"""
        # Create window selection dialog
        dialog = tk.Toplevel(self)
        dialog.title("Select Target Window")
        dialog.geometry("600x400")
        dialog.transient(self)
        dialog.grab_set()
        
        # Window list
        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)
        
        ttk.Label(frame, text="Available Windows:").pack(anchor="w")
        
        # Listbox with scrollbar
        list_frame = ttk.Frame(frame)
        list_frame.pack(fill="both", expand=True, pady=5)
        
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        
        listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set)
        listbox.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=listbox.yview)
        
        # Populate list
        for i, win in enumerate(windows):
            title = win.get('title', 'No Title')
            hwnd = win.get('hwnd', 0)
            listbox.insert(tk.END, f"{title} (HWND: {hwnd})")
        
        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", pady=5)
        
        def select_window():
            selection = listbox.curselection()
            if selection:
                win = windows[selection[0]]
                title = win.get('title', '')
                self.var_target_window.set(title)
                dialog.destroy()
                self._bind_to_window()
        
        ttk.Button(btn_frame, text="Select", command=select_window).pack(side="right", padx=2)
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side="right")
    
    def _poll_log_queue(self):
        """Poll log queue for messages (placeholder for future use)"""
        self.after(100, self._poll_log_queue)
    
    def on_closing(self):
        """Handle window closing"""
        self.stop_run()
        self.destroy()

def main():
    """Main entry point"""
    app = AutoClickApp()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()

if __name__ == "__main__":
    main()
