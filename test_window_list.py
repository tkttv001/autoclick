"""
Test script to verify AutoHotkey window listing functionality
"""
import time
import sys
import os

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.autohotkey_clicker import autohotkey_clicker

def test_window_listing():
    """Test AutoHotkey window listing functionality"""
    print("=== Testing AutoHotkey Window Listing ===")
    
    # Test 1: Start AutoHotkey
    print("\n1. Starting AutoHotkey...")
    if autohotkey_clicker.start_autohotkey():
        print("✅ AutoHotkey started successfully")
    else:
        print("❌ Failed to start AutoHotkey")
        return False
    
    # Test 2: Check if AutoHotkey is running
    print("\n2. Checking AutoHotkey status...")
    if autohotkey_clicker.process and autohotkey_clicker.process.poll() is None:
        print("✅ AutoHotkey process is running")
    else:
        print("❌ AutoHotkey process is not running")
        return False
    
    # Test 3: Get available windows
    print("\n3. Testing window listing...")
    windows = autohotkey_clicker.get_available_windows()
    
    if windows:
        print(f"✅ Found {len(windows)} windows:")
        for i, window in enumerate(windows[:10]):  # Show first 10 windows
            print(f"   {i+1}. {window.get('title', 'No Title')} (HWND: {window.get('hwnd', 'N/A')})")
            print(f"      Class: {window.get('class', 'N/A')}")
            print(f"      Position: {window.get('window_rect', 'N/A')}")
            print()
        
        if len(windows) > 10:
            print(f"   ... and {len(windows) - 10} more windows")
    else:
        print("❌ No windows found")
        return False
    
    # Test 4: Stop AutoHotkey
    print("\n4. Stopping AutoHotkey...")
    autohotkey_clicker.stop_autohotkey()
    print("✅ AutoHotkey stopped")
    
    return True

if __name__ == "__main__":
    try:
        success = test_window_listing()
        if success:
            print("\n🎉 Window listing test completed successfully!")
        else:
            print("\n❌ Window listing test failed!")
    except KeyboardInterrupt:
        print("\n\n⚠️ Test interrupted by user")
        autohotkey_clicker.stop_autohotkey()
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        autohotkey_clicker.stop_autohotkey()
