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
        
        # Path to AutoHotkey script - use autoclick.ahk directly
        self.script_path = os.path.join(os.path.dirname(__file__), "..", "autoclick.ahk")
        
    def start_autohotkey(self) -> bool:
        """Start the AutoHotkey script process"""
        with self._lock:
            # Check if process is already running and healthy
            if self.process and self.process.poll() is None:
                print(f"[DEBUG] AutoHotkey process already running (PID: {self.process.pid})")
                # Test if it's responsive
                test_response = self._send_command("PING", timeout=2.0)
                if test_response == "PONG":
                    print("[DEBUG] Existing AutoHotkey process is responsive")
                    return True
                else:
                    print("[DEBUG] Existing process not responsive, restarting...")
                    self.stop_autohotkey()
            
            try:
                # Check if AutoHotkey is installed
                ahk_path = self._find_autohotkey_exe()
                if not ahk_path:
                    print("[ERROR] AutoHotkey not found. Please install AutoHotkey from https://autohotkey.com")
                    return False
                
                script_path = os.path.join(os.path.dirname(__file__), '..', 'autoclick.ahk')
                script_path = os.path.abspath(script_path)
                
                if not os.path.exists(script_path):
                    print(f"[ERROR] AutoHotkey script not found at: {script_path}")
                    return False
                
                print(f"[DEBUG] Starting AutoHotkey with timeout protection...")
                print(f"[DEBUG] Executable: {ahk_path}")
                print(f"[DEBUG] Script: {script_path}")
                
                # Start process with timeout protection
                self._running = True
                try:
                    print("[DEBUG] Creating subprocess...")
                    self.process = subprocess.Popen(
                        [ahk_path, script_path],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        bufsize=0,
                        creationflags=subprocess.CREATE_NO_WINDOW  # Hide AutoHotkey window
                    )
                    print(f"[DEBUG] Process created with PID: {self.process.pid}")
                    
                    # Give process time to initialize
                    time.sleep(0.5)
                    
                    # Check if process is still running
                    if self.process.poll() is not None:
                        print(f"[ERROR] AutoHotkey process exited immediately with code: {self.process.poll()}")
                        stderr_output = self.process.stderr.read()
                        if stderr_output:
                            print(f"[ERROR] AutoHotkey stderr: {stderr_output}")
                        return False
                    
                    print("[DEBUG] Starting response reader thread...")
                    # Start response reader thread
                    self._reader_thread = threading.Thread(target=self._read_responses, daemon=True)
                    self._reader_thread.start()
                    
                    # Test connection with shorter timeout
                    print("[DEBUG] Testing AutoHotkey connection with PING...")
                    ping_response = self._send_command("PING", timeout=5.0)
                    print(f"[DEBUG] PING response: '{ping_response}'")
                    
                    if ping_response == "PONG":
                        print("[INFO] AutoHotkey clicker started successfully")
                        return True
                    else:
                        print(f"[ERROR] AutoHotkey clicker failed to respond. Expected 'PONG', got: '{ping_response}'")
                        # Check process status
                        if self.process.poll() is not None:
                            print(f"[ERROR] Process died with exit code: {self.process.poll()}")
                        self.stop_autohotkey()
                        return False
                        
                except Exception as e:
                    print(f"[ERROR] Exception during process creation: {e}")
                    return False
                    
            except Exception as e:
                print(f"[ERROR] Failed to start AutoHotkey: {e}")
                self.stop_autohotkey()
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
        import os
        
        # AutoHotkey v1.1.37.02 installation paths only
        possible_paths = [
            # User specified AutoHotkey v1.1.37.02 location with U64 variant
            r"C:\Program Files\AutoHotkey\v1.1.37.02\AutoHotkeyU64.exe",
            r"C:\Program Files\AutoHotkey\v1.1.37.02\AutoHotkey.exe",
            r"C:\Program Files (x86)\AutoHotkey\v1.1.37.02\AutoHotkeyU64.exe",
            r"C:\Program Files (x86)\AutoHotkey\v1.1.37.02\AutoHotkey.exe",
            
            # User-specific installations
            os.path.expanduser(r"~\AppData\Local\Programs\AutoHotkey\v1.1.37.02\AutoHotkeyU64.exe"),
            os.path.expanduser(r"~\AppData\Local\Programs\AutoHotkey\v1.1.37.02\AutoHotkey.exe"),
            
            # Standard AutoHotkey v1.1 locations  
            r"C:\Program Files\AutoHotkey\AutoHotkeyU64.exe",
            r"C:\Program Files\AutoHotkey\AutoHotkey.exe",
            r"C:\Program Files (x86)\AutoHotkey\AutoHotkeyU64.exe",
            r"C:\Program Files (x86)\AutoHotkey\AutoHotkey.exe",
            os.path.expanduser(r"~\AppData\Local\Programs\AutoHotkey\AutoHotkeyU64.exe"),
            os.path.expanduser(r"~\AppData\Local\Programs\AutoHotkey\AutoHotkey.exe"),
            
            # Portable installations in common locations
            r"C:\AutoHotkey\v1.1.37.02\AutoHotkeyU64.exe",
            r"C:\AutoHotkey\v1.1.37.02\AutoHotkey.exe",
            r"C:\Tools\AutoHotkey\v1.1.37.02\AutoHotkeyU64.exe",
            r"C:\Tools\AutoHotkey\v1.1.37.02\AutoHotkey.exe",
            r"C:\AutoHotkey\AutoHotkeyU64.exe",
            r"C:\AutoHotkey\AutoHotkey.exe",
            r"C:\Tools\AutoHotkey\AutoHotkeyU64.exe",
            r"C:\Tools\AutoHotkey\AutoHotkey.exe",
            
            # Scoop package manager
            os.path.expanduser(r"~\scoop\apps\autohotkey\current\AutoHotkeyU64.exe"),
            os.path.expanduser(r"~\scoop\apps\autohotkey\current\AutoHotkey.exe"),
            
            # In PATH
            "AutoHotkeyU64.exe",
            "AutoHotkey.exe"
        ]
        
        print(f"[DEBUG] Searching for AutoHotkey executable...")
        
        for path in possible_paths:
            expanded_path = os.path.expandvars(path)
            print(f"[DEBUG] Checking: {expanded_path}")
            if os.path.exists(expanded_path):
                print(f"[DEBUG] Found AutoHotkey at: {expanded_path}")
                return expanded_path
        
        # Try to find in PATH using where command
        try:
            print(f"[DEBUG] Searching in PATH with 'where' command...")
            result = subprocess.run(["where", "AutoHotkey.exe"], 
                                  capture_output=True, text=True, check=True)
            if result.stdout.strip():
                path = result.stdout.strip().split('\n')[0]
                print(f"[DEBUG] Found AutoHotkey in PATH: {path}")
                return path
        except Exception as e:
            print(f"[DEBUG] PATH search failed: {e}")
        
        # Try PowerShell Get-Command as last resort
        try:
            print(f"[DEBUG] Trying PowerShell Get-Command...")
            result = subprocess.run([
                "powershell", "-Command", 
                "Get-Command AutoHotkey -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source"
            ], capture_output=True, text=True, check=True)
            if result.stdout.strip():
                path = result.stdout.strip()
                print(f"[DEBUG] Found AutoHotkey via PowerShell: {path}")
                return path
        except Exception as e:
            print(f"[DEBUG] PowerShell search failed: {e}")
        
        print(f"[ERROR] AutoHotkey v1.1.37.02 not found in any common locations")
        print(f"[INFO] Please install AutoHotkey v1.1.37.02 from https://autohotkey.com/download/1.1/")
        print(f"[INFO] This script requires AutoHotkey v1.1 (not v2) for compatibility")
        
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
            print(f"[DEBUG] Cannot send command - process not running")
            return None
        
        try:
            print(f"[DEBUG] Sending command: '{command}'")
            # Send command
            self.process.stdin.write(f"{command}\n")
            self.process.stdin.flush()
            print(f"[DEBUG] Command sent, waiting for response...")
            
            # Wait for response
            start_time = time.time()
            while time.time() - start_time < timeout:
                try:
                    response = self._response_queue.get(timeout=0.1)
                    print(f"[DEBUG] Received response: '{response}'")
                    return response
                except queue.Empty:
                    continue
            
            print(f"[DEBUG] Command timeout after {timeout} seconds")
            return None
            
        except Exception as e:
            print(f"[ERROR] Failed to send command to AutoHotkey: {e}")
            return None
    
    def bind_to_window(self, title_substring: str = None, process_name: str = None) -> bool:
        """Bind to a specific window for targeted clicking"""
        print(f"[DEBUG] bind_to_window called with title_substring='{title_substring}', process_name='{process_name}'")
        
        # Check if AutoHotkey is already running, don't restart unnecessarily
        if not self.process or self.process.poll() is not None:
            print("[DEBUG] AutoHotkey not running, starting...")
            if not self.start_autohotkey():
                print("[DEBUG] Failed to start AutoHotkey")
                return False
        else:
            print(f"[DEBUG] AutoHotkey already running with PID: {self.process.pid}")
        
        target = title_substring or process_name
        if not target:
            print("[DEBUG] No target specified")
            return False
        
        print(f"[DEBUG] Process status: PID={self.process.pid if self.process else 'None'}, Poll={self.process.poll() if self.process else 'None'}")
        print(f"[DEBUG] Sending GET_WINDOW command for target: '{target}'")
        
        # Check if window exists with extended timeout
        response = self._send_command(f"GET_WINDOW|{target}", timeout=10.0)
        print(f"[DEBUG] GET_WINDOW response: '{response}' (type: {type(response)})")
        
        if response and response.startswith("WINDOW_FOUND"):
            self.target_window = target
            set_response = self._send_command(f"SET_TARGET|{target}", timeout=5.0)
            print(f"[DEBUG] SET_TARGET response: '{set_response}'")
            print(f"[DEBUG] Successfully bound to window: '{target}'")
            return True
        elif response is None:
            print("[DEBUG] No response received from AutoHotkey - communication failed")
        elif response == "WINDOW_NOT_FOUND":
            print(f"[DEBUG] Window '{target}' not found by AutoHotkey")
        else:
            print(f"[DEBUG] Unexpected response: '{response}'")
        
        print(f"[DEBUG] Window binding failed for target: '{target}'")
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
        Click at screen position using AutoHotkey with improved AutoClick function
        
        Args:
            x_screen: Screen X coordinate
            y_screen: Screen Y coordinate  
            action: "click" or "double_click"
            
        Returns:
            True if click was sent successfully
        """
        if not self.start_autohotkey():
            return False
        
        # Use the new AutoClick function format from autoclick.ahk
        delay = 100  # Default click delay
        clicks = 1   # Default number of clicks
        
        # Send AutoClick command with new format
        command = f"AUTOCLICK|{x_screen}|{y_screen}|{action}|{delay}|{clicks}"
        response = self._send_command(command)
        
        if response and response.startswith("CLICK_SUCCESS"):
            print(f"[DEBUG] AutoHotkey AutoClick successful: ({x_screen}, {y_screen})")
            return True
        elif response and response.startswith("CLICK_FAILED"):
            print(f"[DEBUG] AutoHotkey AutoClick failed: {response}")
            return False
        else:
            print(f"[DEBUG] AutoHotkey AutoClick timeout or no response")
            return False
    
    def multi_click_at_position(self, x_screen: int, y_screen: int, click_count: int = 1) -> bool:
        """
        Multi-click at screen position using AutoHotkey
        
        Args:
            x_screen: Screen X coordinate
            y_screen: Screen Y coordinate  
            click_count: Number of clicks to perform
            
        Returns:
            True if multi-click was sent successfully
        """
        if not self.start_autohotkey():
            return False
        
        # Use MultiClickAt function from autoclick.ahk
        command = f"MULTICLICK|{x_screen}|{y_screen}|{click_count}"
        response = self._send_command(command)
        
        if response and response.startswith("CLICK_SUCCESS"):
            print(f"[DEBUG] AutoHotkey MultiClick successful: ({x_screen}, {y_screen}) x{click_count}")
            return True
        elif response and response.startswith("CLICK_FAILED"):
            print(f"[DEBUG] AutoHotkey MultiClick failed: {response}")
            return False
        else:
            print(f"[DEBUG] AutoHotkey MultiClick timeout or no response")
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
                        
                        # Handle hexadecimal HWND values from AutoHotkey
                        try:
                            hwnd_str = parts[1].strip()
                            if hwnd_str.startswith('0x'):
                                hwnd = int(hwnd_str, 16)  # Parse as hexadecimal
                            else:
                                hwnd = int(hwnd_str)      # Parse as decimal
                        except ValueError:
                            print(f"[WARNING] Invalid HWND format: {parts[1]}")
                            continue
                        
                        windows.append({
                            "hwnd": hwnd,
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
