"""
Region Picker - GUI component for selecting screen regions
"""
import tkinter as tk
from typing import Tuple, Optional

class RegionPicker:
    """Interactive region picker for selecting screen areas by clicking 4 corners"""
    
    def __init__(self, app_instance=None):
        self.app_instance = app_instance
        self.root = None
        self.canvas = None
        self.points = []  # Store clicked points
        self.markers = []  # Store visual markers
        self.rect = None
        self.text_display = None
        self.result = None
        self.instruction_text = None
    
    def pick_region(self) -> Optional[Tuple[int, int, int, int]]:
        """Show region picker and return selected region as (x, y, w, h)"""
        self.result = None
        # Clear previous selection points
        try:
            self.points.clear()
        except AttributeError:
            # points might not exist yet
            self.points = []
        
        # Create fullscreen overlay (nearly transparent but still captures clicks)
        self.root = tk.Toplevel(self.app_instance) if self.app_instance else tk.Toplevel()
        self.root.attributes('-fullscreen', True)
        self.root.attributes('-topmost', True)
        # Use slight alpha so window receives events without noticeable dimming
        try:
            self.root.attributes('-alpha', 0.05)
        except tk.TclError:
            # Alpha transparency not supported on this platform
            pass
        self.root.configure(bg='black')
        
        # Create canvas covering the whole screen
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bg='black')
        self.canvas.pack(fill='both', expand=True)
        
        # Bind events (drag-based selection)
        self.canvas.bind('<ButtonPress-1>', self.on_button_press)
        self.canvas.bind('<B1-Motion>', self.on_move_press)
        self.canvas.bind('<ButtonRelease-1>', self.on_button_release)
        # Bind to toplevel to ensure keyboard/right-click work regardless of focus
        self.root.bind('<Escape>', lambda e: self.cancel())
        self.root.bind('<Button-3>', lambda e: self.reset_selection())  # Right-click to reset
        self.canvas.focus_set()
        
        # Instructions
        self.instruction_text = self.canvas.create_text(
            self.root.winfo_screenwidth() // 2, 50,
            text="Drag to select region. Release mouse to finish. Right-click to reset. ESC to cancel.",
            fill='white', font=('Arial', 14), width=800
        )
        
        # Focus and wait
        self.root.focus_set()
        self.root.grab_set()
        self.root.wait_window()
        
        return self.result
    
    def on_button_press(self, event):
        """Start drag selection"""
        # Start point
        self.start_x, self.start_y = event.x, event.y
        # Clear previous rect
        try:
            if self.rect:
                self.canvas.delete(self.rect)
        except tk.TclError:
            # Canvas might be destroyed
            pass
        self.rect = None
        # Draw new rectangle (will be updated on motion)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y,
                                                 outline='red', width=5, dash=(5, 3))
        self.canvas.itemconfig(self.instruction_text, text="Dragging... Release to finish")
    
    def on_move_press(self, event):
        """Update rectangle while dragging"""
        try:
            if self.rect:
                self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)
        except tk.TclError:
            # Canvas might be destroyed
            pass
    
    def on_button_release(self, event):
        """Finish drag selection and run OCR"""
        try:
            end_x, end_y = event.x, event.y
            left = min(self.start_x, end_x)
            top = min(self.start_y, end_y)
            width = abs(end_x - self.start_x)
            height = abs(end_y - self.start_y)
            
            if width > 10 and height > 10:
                # Populate points in TL, TR, BR, BL order for compatibility
                self.points = [
                    (left, top),
                    (left + width, top),
                    (left + width, top + height),
                    (left, top + height)
                ]
                self.result = (left, top, width, height)
                self.canvas.itemconfig(self.instruction_text, text="Processing...")
                # Perform OCR and auto-close
                self._perform_ocr_and_update()
                self.root.after(1000, self.finish_selection)
            else:
                self.canvas.itemconfig(self.instruction_text, text="Region too small! Right-click to reset.")
        except (ValueError, tk.TclError) as e:
            self.canvas.itemconfig(self.instruction_text, text=f"Error selecting region: {str(e)[:50]}")
    
    def update_rectangle(self):
        """Update rectangle display based on current points"""
        if len(self.points) < 2:
            return
            
        # Clear any previous shapes/text (we no longer draw outlines or coordinates)
        if self.rect:
            self.canvas.delete(self.rect)
            self.rect = None
        if self.text_display:
            self.canvas.delete(self.text_display)
            self.text_display = None
        # Intentionally do not draw rectangle/polygon or coordinates; keep UI minimal with dots only
    
    def show_coordinates(self):
        """Show coordinate information"""
        if len(self.points) < 2:
            return
            
        # Calculate bounding box
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        left = min(xs)
        right = max(xs)
        top = min(ys)
        bottom = max(ys)
        width = right - left
        height = bottom - top
        
        # Create coordinate text
        coord_text = f"Region: {left},{top},{width},{height}\n"
        coord_text += f"Points selected: {len(self.points)}/4\n"
        
        for i, point in enumerate(self.points):
            labels = ['Top-Left', 'Top-Right', 'Bottom-Right', 'Bottom-Left']
            coord_text += f"{labels[i]}: ({point[0]},{point[1]})\n"
        
        # Display coordinates
        center_x = sum(xs) // len(xs)
        center_y = sum(ys) // len(ys)
        
        self.text_display = self.canvas.create_text(
            center_x, center_y,
            text=coord_text.strip(),
            fill='yellow',
            font=('Arial', 11),
            justify='left',
            anchor='center'
        )
    
    def complete_selection(self):
        """Complete the 4-point selection"""
        if len(self.points) != 4:
            return
            
        # Calculate bounding rectangle from 4 points
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        left = min(xs)
        top = min(ys)
        width = max(xs) - left
        height = max(ys) - top
        
        if width > 10 and height > 10:  # Minimum size
            self.result = (left, top, width, height)
            
            # Perform final OCR update
            self._perform_ocr_and_update()
            
            # Auto-close after 1 second
            self.root.after(1000, self.finish_selection)
        else:
            self.canvas.itemconfig(self.instruction_text, 
                                 text="Region too small! Right-click to reset.")
    
    def reset_selection(self):
        """Reset the selection (right-click)"""
        # Clear all points and markers
        self.points.clear()
        
        for marker in self.markers:
            self.canvas.delete(marker)
        self.markers.clear()
        
        if self.rect:
            self.canvas.delete(self.rect)
            self.rect = None
            
        if self.text_display:
            self.canvas.delete(self.text_display)
            self.text_display = None
            
        # Reset instructions
        self.canvas.itemconfig(self.instruction_text, 
                             text="Drag to select region. Release to finish. ESC to cancel.")

    def _perform_ocr_and_update(self):
        """Perform OCR on selected region and update app display"""
        if not self.app_instance or len(self.points) < 4:
            return
        
        try:
            from core.ocr_engine import screenshot_region, ocr_get_lines_enhanced
            import pytesseract
            
            # Get region coordinates from 4 points
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            left = min(xs)
            top = min(ys)
            width = max(xs) - left
            height = max(ys) - top
            
            if width < 10 or height < 10:
                return
            
            # Set Tesseract path if available
            try:
                if hasattr(self.app_instance, 'var_tess'):
                    tess_path = self.app_instance.var_tess.get().strip()
                    if tess_path:
                        pytesseract.pytesseract.tesseract_cmd = tess_path
            except (ValueError, TypeError):
                pass
                
            # Take screenshot of the region
            region = (left, top, width, height)
            # Hide overlay to avoid capturing dots/text in screenshot
            try:
                if self.root and self.root.winfo_exists():
                    self.root.withdraw()
            except (AttributeError, tk.TclError):
                # Root window doesn't exist or Tk error
                pass
            
            # Add small delay to ensure window is hidden
            import time
            time.sleep(0.1)
            
            img_bgr = screenshot_region(region)
            
            # Detect text using enhanced OCR
            lang = (self.app_instance.var_lang.get().strip() if hasattr(self.app_instance, 'var_lang') else "vie+eng") or "vie+eng"
            # Read yellow-only preference from app (default True if not present)
            only_yellow = True
            try:
                if hasattr(self.app_instance, 'var_only_yellow'):
                    only_yellow = bool(self.app_instance.var_only_yellow.get())
            except (AttributeError, tk.TclError):
                # App instance doesn't have attribute or Tk variable error
                pass
            # Use app's granularity if provided, else default to 'word'
            granularity = 'word'
            try:
                if hasattr(self.app_instance, 'var_granularity'):
                    g = str(self.app_instance.var_granularity.get()).strip().lower()
                    if g in ("line", "word", "char"):
                        granularity = g
            except (AttributeError, tk.TclError):
                # App instance doesn't have attribute or Tk variable error
                pass
            # Letters-only and PSM from app
            letters_only = True
            try:
                if hasattr(self.app_instance, 'var_letters_only'):
                    letters_only = bool(self.app_instance.var_letters_only.get())
            except (AttributeError, tk.TclError):
                # App instance doesn't have attribute or Tk variable error
                pass
            psm = None
            try:
                if hasattr(self.app_instance, 'var_psm'):
                    raw_psm = str(self.app_instance.var_psm.get()).strip()
                    if raw_psm and raw_psm.lower() != 'default':
                        psm = int(raw_psm)
            except (AttributeError, ValueError):
                # App instance doesn't have attribute or invalid value
                psm = None
            lines = ocr_get_lines_enhanced(
                img_bgr,
                lang=lang,
                only_yellow=only_yellow,
                granularity=granularity,
                letters_only=letters_only,
                psm=psm,
                timeout=1.0,
            )
            
            # Extract all text
            detected_texts = []
            detailed_info = []
            for i, line in enumerate(lines, 1):
                if line['text'].strip():
                    text = line['text'].strip()
                    bbox = line['bbox']
                    conf = line.get('confidence', 0)
                    detected_texts.append(text)
                    detailed_info.append(f"{i}. '{text}' (conf {conf}) at ({bbox[0]}, {bbox[1]})")
            
            # Update app display with 4 corner coordinates
            if detected_texts:
                result_text = f"Region: {left},{top},{width},{height}\n"
                result_text += f"4 Corners:\n"
                result_text += f"  Top-Left: ({left},{top})\n"
                result_text += f"  Top-Right: ({left+width},{top})\n"
                result_text += f"  Bottom-Left: ({left},{top+height})\n"
                result_text += f"  Bottom-Right: ({left+width},{top+height})\n\n"
                result_text += f"Detected {len(detected_texts)} text(s):\n"
                result_text += "\n".join(detailed_info)
                
                if hasattr(self.app_instance, '_update_detected_text'):
                    self.app_instance._update_detected_text(result_text)
                if hasattr(self.app_instance, '_log'):
                    self.app_instance._log(f"🔍 Found {len(detected_texts)} text(s) in region")
            else:
                error_msg = f"Region: {left},{top},{width},{height}\n"
                error_msg += f"4 Corners:\n"
                error_msg += f"  Top-Left: ({left},{top})\n"
                error_msg += f"  Top-Right: ({left+width},{top})\n"
                error_msg += f"  Bottom-Left: ({left},{top+height})\n"
                error_msg += f"  Bottom-Right: ({left+width},{top+height})\n\n"
                error_msg += "No text detected"
                if hasattr(self.app_instance, '_update_detected_text'):
                    self.app_instance._update_detected_text(error_msg)
                if hasattr(self.app_instance, '_log'):
                    self.app_instance._log("⚠️ No text found in selected region")
                    
        except (ImportError, AttributeError, ValueError) as e:
            error_msg = f"OCR Error: {str(e)}"
            if "tesseract" in str(e).lower():
                error_msg = "Error: Tesseract not installed or wrong path"
            
            if hasattr(self.app_instance, '_update_detected_text'):
                self.app_instance._update_detected_text(error_msg)
            if hasattr(self.app_instance, '_log'):
                self.app_instance._log(f"❌ {error_msg}")
    
    def finish_selection(self):
        """Close the picker window"""
        if self.root:
            self.root.grab_release()
            self.root.destroy()
    
    def cancel(self):
        """Cancel region selection"""
        self.result = None
        self.finish_selection()
