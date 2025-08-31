"""
Main entry point for Auto Click TLBB application
"""
from ui.main_window import main
from admin_utils import ensure_admin

if __name__ == "__main__":
    # Ensure admin privileges before starting the application
    ensure_admin()
    main()
