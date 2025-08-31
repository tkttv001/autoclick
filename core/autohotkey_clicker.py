"""
AutoHotkey Clicker - Python wrapper for AutoHotkey clicking functionality
Replaces the existing window_clicker.py with AutoHotkey-based clicking
"""
import subprocess
import threading
import time
import os
from typing import Optional, Tuple, List, Dict, Any
import queue


class AutoHotkeyClicker:
    """Python wrapper for AutoHotkey clicking functionality"""
    
    def __init__(self):
        self.process = None
        self.target_window = ""
        self.click_backend = "autohotkey"
        self._lock = threading.Lock()
        self._response_queue = queue.Queue()
        self._reader_thread = None
        self._running = False
        
        # Path to AutoHotkey script
        self.script_path = os.path.join(os.path.dirname(__file__), "..", "autohotkey_clicker.ahk")
        
    def start_autohotkey(self) -> bool:
        """Start the AutoHotkey script process"""
        with self._lock:
            if self.process and self.process.poll() is None:
                return True  # Already running
            
            try:
                # Check if AutoHotkey is installed
                ahk_path = self._find_autohotkey_exe()
                if not ahk_path:
                    print("[ERROR] AutoHotkey not found. Please install AutoHotkey from https://autohotkey.com")
                    return False
                
                # Start AutoHotkey script
                self.process = subprocess.Popen(
                    [ahk_path, self.script_path],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=0
                )
                
                self._running = True
                
                # Start response reader thread
                self._reader_thread = threading.Thread(target=self._read_responses, daemon=True)
                self._reader_thread.start()
                
                # Test connection
                if self._send_command("PING", timeout=2.0):
                    print("[INFO] AutoHotkey clicker started successfully")
                    return True
                else:
                    print("[ERROR] AutoHotkey clicker failed to respond")
                    self.stop_autohotkey()
                    return False
                    
            except Exception as e:
                print(f"[ERROR] Failed to start AutoHotkey: {e}")
                return False
    
    def stop_autohotkey(self):
        """Stop the AutoHotkey script process"""
        with self._lock:
            self._running = False
            
            if self.process:
                try:
                    # Send exit command
                    if self.process.poll() is None:
                        self.process.stdin.write("EXIT|\n")
                        self.process.stdin.flush()
                        
                    # Wait for graceful shutdown
                    self.process.wait(timeout=3.0)
                except Exception:
                    # Force terminate if needed
                    try:
                        self.process.terminate()
                        self.process.wait(timeout=1.0)
                    except Exception:
                        try:
                            self.process.kill()
                        except Exception:
                            pass
                
                self.process = None
            
            # Clear response queue
            while not self._response_queue.empty():
                try:
                    self._response_queue.get_nowait()
                except queue.Empty:
                    break
    
    def _find_autohotkey_exe(self) -> Optional[str]:
        """Find AutoHotkey executable"""
        possible_paths = [
            r"C:\Program Files\AutoHotkey\AutoHotkey.exe",
            r"C:\Program Files (x86)\AutoHotkey\AutoHotkey.exe",
            "AutoHotkey.exe"  # In PATH
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                return path
        
        # Try to find in PATH
        try:
            result = subprocess.run(["where", "AutoHotkey.exe"], 
                                  capture_output=True, text=True, check=True)
            return result.stdout.strip().split('\n')[0]
        except Exception:
            pass
        
        return None
    
    def _read_responses(self):
        """Read responses from AutoHotkey script"""
        while self._running and self.process and self.process.poll() is None:
            try:
                line = self.process.stdout.readline()
                if line:
                    self._response_queue.put(line.strip())
                else:
                    time.sleep(0.01)
            except Exception as e:
                if self._running:
                    print(f"[ERROR] AutoHotkey response reader error: {e}")
                break
    
    def _send_command(self, command: str, timeout: float = 5.0) -> Optional[str]:
        """Send command to AutoHotkey and wait for response"""
        if not self.process or self.process.poll() is not None:
            return None
        
        try:
            # Send command
            self.process.stdin.write(f"{command}\n")
            self.process.stdin.flush()
            
            # Wait for response
            start_time = time.time()
            while time.time() - start_time < timeout:
                try:
                    response = self._response_queue.get(timeout=0.1)
                    return response
                except queue.Empty:
                    continue
            
            return None
            
        except Exception as e:
            print(f"[ERROR] Failed to send command to AutoHotkey: {e}")
            return None
    
    def bind_to_window(self, title_substring: str = None, process_name: str = None) -> bool:
        """Bind to a specific window for targeted clicking"""
        if not self.start_autohotkey():
            return False
        
        target = title_substring or process_name
        if not target:
            return False
        
        # Check if window exists
        response = self._send_command(f"GET_WINDOW|{target}")
        if response and response.startswith("WINDOW_FOUND"):
            self.target_window = target
            self._send_command(f"SET_TARGET|{target}")
            return True
        
        return False
    
    def is_bound(self) -> bool:
        """Check if currently bound to a valid window"""
        if not self.target_window:
            return False
        
        if not self.process or self.process.poll() is not None:
            return False
        
        # Check if window still exists
        response = self._send_command(f"GET_WINDOW|{self.target_window}", timeout=1.0)
        return response and response.startswith("WINDOW_FOUND")
    
    def click_at_position(self, x_screen: int, y_screen: int, action: str = "click") -> bool:
        """
        Click at screen position using AutoHotkey
        
        Args:
            x_screen: Screen X coordinate
            y_screen: Screen Y coordinate  
            action: "click" or "double_click"
            
        Returns:
            True if click was sent successfully
        """
        if not self.start_autohotkey():
            return False
        
        # Prepare command parameters
        window = self.target_window if self.target_window else ""
        delay = 100  # Default click delay
        clicks = 1   # Default number of clicks
        wait = 1000  # Default wait for click
        
        # Send click command
        command = f"CLICK|{x_screen}|{y_screen}|{action}|{window}|{delay}|{clicks}|{wait}"
        response = self._send_command(command)
        
        if response and response.startswith("CLICK_SUCCESS"):
            print(f"[DEBUG] AutoHotkey click successful: ({x_screen}, {y_screen})")
            return True
        elif response and response.startswith("CLICK_FAILED"):
            print(f"[DEBUG] AutoHotkey click failed: {response}")
            return False
        else:
            print(f"[DEBUG] AutoHotkey click timeout or no response")
            return False
    
    def get_available_windows(self) -> List[Dict[str, Any]]:
        """Get list of all visible windows for selection"""
        if not self.start_autohotkey():
            return []
        
        # Send list windows command
        response = self._send_command("LIST_WINDOWS", timeout=10.0)
        if not response or response != "WINDOWS_START":
            return []
        
        windows = []
        timeout = time.time() + 10.0
        
        while time.time() < timeout:
            try:
                line = self._response_queue.get(timeout=0.5)
                if line == "WINDOWS_END":
                    break
                elif line.startswith("WINDOW|"):
                    parts = line.split("|")
                    if len(parts) >= 8:
                        # Restore pipe characters in title
                        title = parts[2].replace("{PIPE}", "|")
                        windows.append({
                            "hwnd": int(parts[1]),
                            "title": title,
                            "class": parts[3],
                            "window_rect": (int(parts[4]), int(parts[5]), 
                                          int(parts[4]) + int(parts[6]), 
                                          int(parts[5]) + int(parts[7])),
                            "visible": True,
                            "exists": True
                        })
            except queue.Empty:
                break
        
        return windows
    
    def set_click_backend(self, backend: str):
        """Set the clicking backend (compatibility method)"""
        self.click_backend = "autohotkey"  # Always use AutoHotkey
    
    def __del__(self):
        """Cleanup when object is destroyed"""
        self.stop_autohotkey()


# Global instance for the application (replaces window_clicker)
autohotkey_clicker = AutoHotkeyClicker()
