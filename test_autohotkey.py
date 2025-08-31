"""
Test script for AutoHotkey integration
Tests the basic functionality of the AutoHotkey clicker
"""
import time
from core.autohotkey_clicker import autohotkey_clicker

def test_autohotkey_basic():
    """Test basic AutoHotkey functionality"""
    print("=== Testing AutoHotkey Integration ===")
    
    # Test 1: Start AutoHotkey
    print("\n1. Starting AutoHotkey...")
    if autohotkey_clicker.start_autohotkey():
        print("✅ AutoHotkey started successfully")
    else:
        print("❌ Failed to start AutoHotkey")
        return False
    
    # Test 2: List windows
    print("\n2. Testing window listing...")
    windows = autohotkey_clicker.get_available_windows()
    if windows:
        print(f"✅ Found {len(windows)} windows:")
        for i, win in enumerate(windows[:5]):  # Show first 5
            print(f"   {i+1}. {win.get('title', 'No Title')}")
        if len(windows) > 5:
            print(f"   ... and {len(windows) - 5} more windows")
    else:
        print("❌ No windows found")
    
    # Test 3: Try to bind to a common window (like Windows Explorer)
    print("\n3. Testing window binding...")
    test_targets = ["Explorer", "Desktop", "Taskbar", "Chrome", "Firefox", "Notepad"]
    bound = False
    
    for target in test_targets:
        if autohotkey_clicker.bind_to_window(title_substring=target):
            print(f"✅ Successfully bound to window containing '{target}'")
            bound = True
            break
    
    if not bound:
        print("⚠️ Could not bind to any common windows (this is normal)")
    
    # Test 4: Test click at safe position (center of screen)
    print("\n4. Testing click functionality...")
    print("⚠️ Moving mouse to center of screen and clicking in 3 seconds...")
    time.sleep(3)
    
    # Get screen center (safe position)
    screen_x, screen_y = 960, 540  # Assume 1920x1080 screen
    
    if autohotkey_clicker.click_at_position(screen_x, screen_y, "click"):
        print(f"✅ Click successful at ({screen_x}, {screen_y})")
    else:
        print(f"❌ Click failed at ({screen_x}, {screen_y})")
    
    # Test 5: Cleanup
    print("\n5. Cleaning up...")
    autohotkey_clicker.stop_autohotkey()
    print("✅ AutoHotkey stopped")
    
    print("\n=== Test Complete ===")
    return True

if __name__ == "__main__":
    try:
        test_autohotkey_basic()
    except KeyboardInterrupt:
        print("\n\n⚠️ Test interrupted by user")
        autohotkey_clicker.stop_autohotkey()
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        autohotkey_clicker.stop_autohotkey()
