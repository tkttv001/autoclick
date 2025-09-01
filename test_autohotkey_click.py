"""
Test script to verify AutoHotkey click functionality
"""
import time
import sys
import os

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.autohotkey_clicker import autohotkey_clicker

def test_autohotkey_click():
    """Test AutoHotkey click functionality"""
    print("=== Testing AutoHotkey Click Functionality ===")
    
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
    
    # Test 3: Test click at current mouse position
    print("\n3. Testing click at current position in 3 seconds...")
    print("   Move your mouse to where you want to test click...")
    for i in range(3, 0, -1):
        print(f"   {i}...")
        time.sleep(1)
    
    # Get current mouse position
    import pyautogui
    x, y = pyautogui.position()
    print(f"   Clicking at ({x}, {y})")
    
    result = autohotkey_clicker.click_at_position(x, y, "click")
    if result:
        print("✅ Click executed successfully")
    else:
        print("❌ Click failed")
    
    # Test 4: Test multi-click
    print("\n4. Testing multi-click (3 clicks) in 3 seconds...")
    for i in range(3, 0, -1):
        print(f"   {i}...")
        time.sleep(1)
    
    x, y = pyautogui.position()
    print(f"   Multi-clicking at ({x}, {y})")
    
    if hasattr(autohotkey_clicker, 'multi_click_at_position'):
        result = autohotkey_clicker.multi_click_at_position(x, y, 3)
        if result:
            print("✅ Multi-click executed successfully")
        else:
            print("❌ Multi-click failed")
    else:
        print("⚠️ multi_click_at_position method not available")
    
    # Test 5: Stop AutoHotkey
    print("\n5. Stopping AutoHotkey...")
    autohotkey_clicker.stop_autohotkey()
    print("✅ AutoHotkey stopped")
    
    return True

if __name__ == "__main__":
    try:
        test_autohotkey_click()
    except KeyboardInterrupt:
        print("\n\n⚠️ Test interrupted by user")
        autohotkey_clicker.stop_autohotkey()
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        autohotkey_clicker.stop_autohotkey()
