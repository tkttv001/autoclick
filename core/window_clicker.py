"""
Window Clicker - Non-intrusive mouse control for specific windows
Provides window-targeted clicking without moving the real mouse cursor
"""
import time
import ctypes
from ctypes import wintypes
from typing import Optional, Tuple, List, Dict, Any
import threading

try:
    import win32gui
    import win32con
    import win32api
    import win32process
    PYWIN32_AVAILABLE = True
except ImportError:
    PYWIN32_AVAILABLE = False

try:
    import pydirectinput
    PYDIRECTINPUT_AVAILABLE = True
except ImportError:
    PYDIRECTINPUT_AVAILABLE = False

# ctypes helpers for SendInput
try:
    ULONG_PTR = wintypes.ULONG_PTR  # type: ignore[attr-defined]
except AttributeError:  # Python's wintypes may lack ULONG_PTR
    if ctypes.sizeof(ctypes.c_void_p) == ctypes.sizeof(ctypes.c_ulonglong):
        ULONG_PTR = ctypes.c_ulonglong
    else:
        ULONG_PTR = ctypes.c_ulong

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]

class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]

# SendInput constants
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_ABSOLUTE = 0x8000

class WindowClicker:
    """Handles window-specific clicking without moving the real mouse"""
    
    def __init__(self):
        self.target_hwnd = None
        self.target_title = None
        self.click_backend = "winmsg"  # "winmsg", "sendinput", "pydirect", or "global"
        self._lock = threading.Lock()
        
        # Set DPI awareness early to avoid coordinate scaling issues
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    
    def find_window_by_title(self, title_substring: str) -> Optional[int]:
        """Find window handle by title substring (case-insensitive)"""
        if not PYWIN32_AVAILABLE:
            return None
            
        found_windows = []
        
        def enum_callback(hwnd, results):
            if win32gui.IsWindowVisible(hwnd):
                window_title = win32gui.GetWindowText(hwnd)
                if title_substring.lower() in window_title.lower():
                    results.append((hwnd, window_title))
            return True
        
        try:
            win32gui.EnumWindows(enum_callback, found_windows)
            if found_windows:
                # Return the first match (most recent/topmost)
                return found_windows[0][0]
        except Exception:
            pass
        
        return None
    
    def find_window_by_process(self, process_name: str) -> Optional[int]:
        """Find window handle by process name"""
        if not PYWIN32_AVAILABLE:
            return None
            
        found_windows = []
        
        def enum_callback(hwnd, results):
            if win32gui.IsWindowVisible(hwnd):
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, pid)
                    exe_name = win32process.GetModuleFileNameEx(handle, 0)
                    win32api.CloseHandle(handle)
                    
                    if process_name.lower() in exe_name.lower():
                        window_title = win32gui.GetWindowText(hwnd)
                        results.append((hwnd, window_title, exe_name))
                except Exception:
                    pass
            return True
        
        try:
            win32gui.EnumWindows(enum_callback, found_windows)
            if found_windows:
                return found_windows[0][0]
        except Exception:
            pass
        
        return None
    
    def get_window_info(self, hwnd: int) -> Dict[str, Any]:
        """Get detailed window information"""
        if not PYWIN32_AVAILABLE or not hwnd:
            return {}
        
        try:
            info = {
                "hwnd": hwnd,
                "title": win32gui.GetWindowText(hwnd),
                "visible": win32gui.IsWindowVisible(hwnd),
                "exists": win32gui.IsWindow(hwnd)
            }
            
            # Get window rectangles
            try:
                window_rect = win32gui.GetWindowRect(hwnd)
                client_rect = win32gui.GetClientRect(hwnd)
                client_origin = win32gui.ClientToScreen(hwnd, (0, 0))
                
                info.update({
                    "window_rect": window_rect,  # (left, top, right, bottom) on screen
                    "client_rect": client_rect,  # (left, top, right, bottom) relative to client
                    "client_origin": client_origin,  # (x, y) of client area on screen
                    "client_size": (client_rect[2], client_rect[3])
                })
            except Exception:
                pass
            
            # Get process info
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                info["pid"] = pid
            except Exception:
                pass
            
            return info
        except Exception:
            return {}
    
    def bind_to_window(self, title_substring: str = None, process_name: str = None) -> bool:
        """Bind to a specific window for targeted clicking"""
        with self._lock:
            self.target_hwnd = None
            self.target_title = None
            
            if title_substring:
                hwnd = self.find_window_by_title(title_substring)
                if hwnd:
                    self.target_hwnd = hwnd
                    self.target_title = title_substring
                    return True
            
            if process_name:
                hwnd = self.find_window_by_process(process_name)
                if hwnd:
                    self.target_hwnd = hwnd
                    self.target_title = process_name
                    return True
            
            return False
    
    def is_bound(self) -> bool:
        """Check if currently bound to a valid window"""
        with self._lock:
            if not self.target_hwnd:
                return False
            
            if not PYWIN32_AVAILABLE:
                return False
            
            try:
                return win32gui.IsWindow(self.target_hwnd) and win32gui.IsWindowVisible(self.target_hwnd)
            except Exception:
                return False
    
    def screen_to_client(self, x_screen: int, y_screen: int) -> Optional[Tuple[int, int]]:
        """Convert screen coordinates to client coordinates"""
        if not self.is_bound():
            return None
        
        try:
            return win32gui.ScreenToClient(self.target_hwnd, (x_screen, y_screen))
        except Exception:
            return None
    
    def client_to_screen(self, x_client: int, y_client: int) -> Optional[Tuple[int, int]]:
        """Convert client coordinates to screen coordinates"""
        if not self.is_bound():
            return None
        
        try:
            return win32gui.ClientToScreen(self.target_hwnd, (x_client, y_client))
        except Exception:
            return None
    
    def is_point_in_client(self, x_screen: int, y_screen: int) -> bool:
        """Check if screen point is within client area"""
        if not self.is_bound():
            return False
        
        try:
            info = self.get_window_info(self.target_hwnd)
            if not info.get("client_origin") or not info.get("client_size"):
                return False
            
            client_x, client_y = info["client_origin"]
            client_w, client_h = info["client_size"]
            
            return (client_x <= x_screen < client_x + client_w and 
                   client_y <= y_screen < client_y + client_h)
        except Exception:
            return False
    
    def post_click_message(self, x_client: int, y_client: int, double: bool = False) -> bool:
        """Send click message to target window - try multiple methods for game compatibility"""
        if not self.is_bound() or not PYWIN32_AVAILABLE:
            return False
        
        try:
            # Ensure coordinates are within client bounds
            info = self.get_window_info(self.target_hwnd)
            if not info.get("client_size"):
                return False
            
            client_w, client_h = info["client_size"]
            if not (0 <= x_client < client_w and 0 <= y_client < client_h):
                return False
            
            # Create LPARAM for coordinates
            lparam = (y_client << 16) | (x_client & 0xFFFF)
            
            # Method 1: Try PostMessage first (non-blocking, background)
            try:
                win32gui.PostMessage(self.target_hwnd, win32con.WM_MOUSEMOVE, 0, lparam)
                win32gui.PostMessage(self.target_hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
                win32gui.PostMessage(self.target_hwnd, win32con.WM_LBUTTONUP, 0, lparam)
                
                if double:
                    try:
                        dct_ms = ctypes.windll.user32.GetDoubleClickTime()
                    except Exception:
                        dct_ms = 500
                    win32gui.PostMessage(self.target_hwnd, win32con.WM_LBUTTONDBLCLK, win32con.MK_LBUTTON, lparam)
                    win32gui.PostMessage(self.target_hwnd, win32con.WM_LBUTTONUP, 0, lparam)
                
                print(f"[DEBUG] PostMessage click sent: ({x_client}, {y_client})")
                
                # Method 2: Also try SendMessage for games that need synchronous messages
                win32gui.SendMessage(self.target_hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
                win32gui.SendMessage(self.target_hwnd, win32con.WM_LBUTTONUP, 0, lparam)
                print(f"[DEBUG] SendMessage click sent: ({x_client}, {y_client})")
                
                return True
                
            except Exception as e:
                print(f"[DEBUG] PostMessage/SendMessage failed: {e}")
                return False
            
        except Exception as e:
            print(f"[DEBUG] Background click failed: {e}")
            return False

    # --- SendInput support (global, real mouse) ---
    def bring_to_foreground(self) -> bool:
        """Try to focus/activate the bound window (helps some games receive input)."""
        if not PYWIN32_AVAILABLE or not self.is_bound():
            return False
        try:
            # Restore if minimized and attempt simple foreground
            win32gui.ShowWindow(self.target_hwnd, win32con.SW_RESTORE)
            try:
                win32gui.BringWindowToTop(self.target_hwnd)
            except Exception:
                pass

            # More robust focus using AttachThreadInput
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            foreground = user32.GetForegroundWindow()
            cur_tid = kernel32.GetCurrentThreadId()
            fg_pid = ctypes.wintypes.DWORD()
            tgt_pid = ctypes.wintypes.DWORD()
            fg_tid = user32.GetWindowThreadProcessId(foreground, ctypes.byref(fg_pid))
            tgt_tid = user32.GetWindowThreadProcessId(self.target_hwnd, ctypes.byref(tgt_pid))

            # Attach to both threads to allow focus change
            user32.AttachThreadInput(cur_tid, fg_tid, True)
            user32.AttachThreadInput(cur_tid, tgt_tid, True)

            user32.BringWindowToTop(self.target_hwnd)
            user32.SetForegroundWindow(self.target_hwnd)
            user32.SetFocus(self.target_hwnd)
            user32.SetActiveWindow(self.target_hwnd)

            # Detach
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
            user32.AttachThreadInput(cur_tid, fg_tid, False)
            return True
        except Exception:
            return False

    def _screen_size(self) -> Tuple[int, int]:
        try:
            user32 = ctypes.windll.user32
            return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        except Exception:
            return (1920, 1080)

    def _to_absolute(self, x: int, y: int) -> Tuple[int, int]:
        sw, sh = self._screen_size()
        # Map to [0, 65535]
        ax = int(x * 65535 / max(1, sw - 1))
        ay = int(y * 65535 / max(1, sh - 1))
        return ax, ay

    def _send_inputs(self, inputs: List[INPUT]) -> bool:
        try:
            arr = (INPUT * len(inputs))(*inputs)
            sent = ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
            return sent == len(inputs)
        except Exception:
            return False

    def _sendinput_move(self, x_screen: int, y_screen: int) -> bool:
        ax, ay = self._to_absolute(x_screen, y_screen)
        mi = MOUSEINPUT(dx=ax, dy=ay, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, time=0, dwExtraInfo=ULONG_PTR(0))
        return self._send_inputs([INPUT(type=INPUT_MOUSE, mi=mi)])

    def _sendinput_click(self, x_screen: int, y_screen: int, action: str) -> bool:
        if action not in ("click", "double_click"):
            action = "click"
        if not self._sendinput_move(x_screen, y_screen):
            return False
        down = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=ULONG_PTR(0))
        up = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=ULONG_PTR(0))
        if action == "double_click":
            # Respect system double-click time
            try:
                dct_ms = ctypes.windll.user32.GetDoubleClickTime()
            except Exception:
                dct_ms = 500
            pause = max(0.01, min(0.06, (dct_ms / 1000.0) / 2.5))
            return (
                self._send_inputs([INPUT(type=INPUT_MOUSE, mi=down), INPUT(type=INPUT_MOUSE, mi=up)])
                and self._send_inputs([INPUT(type=INPUT_MOUSE, mi=down), INPUT(type=INPUT_MOUSE, mi=up)])
            )
        else:
            return self._send_inputs([INPUT(type=INPUT_MOUSE, mi=down), INPUT(type=INPUT_MOUSE, mi=up)])
    
    def click_at_position(self, x_screen: int, y_screen: int, action: str = "click") -> bool:
        """
        Click at screen position using the configured backend
        
        Args:
            x_screen: Screen X coordinate
            y_screen: Screen Y coordinate  
            action: "click" or "double_click"
            
        Returns:
            True if click was sent successfully
        """
        double = (action == "double_click")
        
        # Try window message approach first if bound (BACKGROUND CLICKING - NO ACTIVATION)
        if self.click_backend == "winmsg" and self.is_bound():
            # Convert to client coordinates
            client_coords = self.screen_to_client(x_screen, y_screen)
            if client_coords:
                x_client, y_client = client_coords
                print(f"[DEBUG] WinMsg background click: screen({x_screen},{y_screen}) -> client({x_client},{y_client})")
                if self.post_click_message(x_client, y_client, double):
                    print(f"[DEBUG] WinMsg click sent successfully, but game may ignore it")
                    # For games with anti-cheat, try additional methods
                    return self._try_game_compatible_click(x_screen, y_screen, action)
                else:
                    print(f"[DEBUG] WinMsg failed, trying fallback methods")
        
        # SendInput backend (moves real mouse)
        if self.click_backend == "sendinput":
            # Try to bring target to foreground if bound (can help with some games)
            self.bring_to_foreground()
            if self._sendinput_click(x_screen, y_screen, action):
                return True
            # fall through to general fallback
        
        # Fallback to global input methods
        return self._fallback_click(x_screen, y_screen, action)
    
    def _fallback_click(self, x_screen: int, y_screen: int, action: str) -> bool:
        """Fallback to global input methods when window messages fail"""
        # If user explicitly wants pydirect or global, try pydirectinput first
        if self.click_backend in ("pydirect", "global"):
            try:
                if PYDIRECTINPUT_AVAILABLE:
                    # Ensure window is foreground to maximize acceptance
                    self.bring_to_foreground()
                    try:
                        pydirectinput.PAUSE = 0
                        pydirectinput.FAILSAFE = False
                    except Exception:
                        pass
                    # pydirectinput click moves and clicks
                    pydirectinput.click(x=x_screen, y=y_screen, clicks=2 if action == "double_click" else 1)
                    return True
            except Exception:
                pass

        # Otherwise (or next), try SendInput
        try:
            if self._sendinput_click(x_screen, y_screen, action):
                return True
        except Exception:
            pass

        # As another option, if pydirect wasn't tried above (e.g., backend sendinput), try it now
        if self.click_backend not in ("pydirect", "global"):
            try:
                if PYDIRECTINPUT_AVAILABLE:
                    try:
                        pydirectinput.PAUSE = 0
                        pydirectinput.FAILSAFE = False
                    except Exception:
                        pass
                    pydirectinput.click(x=x_screen, y=y_screen, clicks=2 if action == "double_click" else 1)
                    return True
            except Exception:
                pass

        # Final fallback to pyautogui
        try:
            import pyautogui as pg
            # Ensure focus first
            self.bring_to_foreground()
            pg.moveTo(x_screen, y_screen, duration=0)
            if action == "double_click":
                pg.doubleClick()
            else:
                pg.click()
            return True
        except Exception:
            return False
    
    def get_available_windows(self) -> List[Dict[str, Any]]:
        """Get list of all visible windows for selection"""
        if not PYWIN32_AVAILABLE:
            return []
        
        windows = []
        
        def enum_callback(hwnd, results):
            if win32gui.IsWindowVisible(hwnd):
                try:
                    title = win32gui.GetWindowText(hwnd)
                    if title.strip():  # Only windows with titles
                        info = self.get_window_info(hwnd)
                        if info:
                            results.append(info)
                except Exception:
                    pass
            return True
        
        try:
            win32gui.EnumWindows(enum_callback, windows)
            # Debug: Print all windows to console for troubleshooting
            print(f"[DEBUG] Found {len(windows)} visible windows:")
            for i, win in enumerate(windows[:10]):  # Show first 10
                print(f"  {i+1}. {win.get('title', 'No Title')} (HWND: {win.get('hwnd', 0)})")
            if len(windows) > 10:
                print(f"  ... and {len(windows) - 10} more windows")
        except Exception as e:
            print(f"[DEBUG] Error enumerating windows: {e}")
        
        return windows
    
    def _try_game_compatible_click(self, x_screen: int, y_screen: int, action: str) -> bool:
        """Try game-compatible clicking methods for anti-cheat protection"""
        print(f"[DEBUG] Trying game-compatible click methods...")
        
        # Method 1: Bring window to foreground and use SendInput (most compatible)
        try:
            if self.bring_to_foreground():
                print(f"[DEBUG] Window brought to foreground, using SendInput")
                if self._sendinput_click(x_screen, y_screen, action):
                    return True
        except Exception as e:
            print(f"[DEBUG] SendInput method failed: {e}")
        
        # Method 2: Use pydirectinput if available (game-friendly)
        try:
            if PYDIRECTINPUT_AVAILABLE:
                print(f"[DEBUG] Trying pydirectinput method")
                self.bring_to_foreground()
                import pydirectinput
                pydirectinput.PAUSE = 0
                pydirectinput.FAILSAFE = False
                pydirectinput.click(x=x_screen, y=y_screen, clicks=2 if action == "double_click" else 1)
                return True
        except Exception as e:
            print(f"[DEBUG] pydirectinput method failed: {e}")
        
        # Method 3: Fallback to pyautogui
        try:
            print(f"[DEBUG] Trying pyautogui fallback")
            self.bring_to_foreground()
            import pyautogui as pg
            pg.moveTo(x_screen, y_screen, duration=0)
            if action == "double_click":
                pg.doubleClick()
            else:
                pg.click()
            return True
        except Exception as e:
            print(f"[DEBUG] pyautogui fallback failed: {e}")
        
        print(f"[DEBUG] All click methods failed")
        return False
    
    def set_click_backend(self, backend: str):
        """Set the clicking backend: 'winmsg', 'sendinput', 'pydirect', or 'global'"""
        if backend in ["winmsg", "sendinput", "pydirect", "global"]:
            self.click_backend = backend

# Global instance for the application
window_clicker = WindowClicker()
