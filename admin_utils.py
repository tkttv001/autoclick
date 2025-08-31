"""
Admin privilege utilities for Windows applications
"""
import sys
import ctypes
import os


def is_admin():
    """Check if the current process is running with administrator privileges"""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except (OSError, AttributeError):
        return False


def run_as_admin():
    """Restart the current script with administrator privileges"""
    if is_admin():
        # Already running as admin
        return True
    else:
        # Re-run the program with admin rights
        try:
            # Get the current script path
            script_path = os.path.abspath(sys.argv[0])
            
            # Use ShellExecuteW to run with elevated privileges
            ctypes.windll.shell32.ShellExecuteW(
                None, 
                "runas", 
                sys.executable, 
                f'"{script_path}"', 
                None, 
                1  # SW_SHOWNORMAL
            )
            return False  # Current process should exit
        except (OSError, AttributeError) as e:
            print(f"Failed to elevate privileges: {e}")
            return False


def ensure_admin():
    """Ensure the application is running with admin privileges, restart if needed"""
    if not is_admin():
        print("Application requires administrator privileges. Requesting elevation...")
        if run_as_admin():
            return True
        else:
            # Current process should exit, new elevated process will start
            sys.exit(0)
    return True


def get_admin_status_text():
    """Get text description of current admin status"""
    if is_admin():
        return "✅ Running as Administrator"
    else:
        return "⚠️ Not running as Administrator"
