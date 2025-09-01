#!/usr/bin/env python3
"""
Test script to verify AutoHotkey detection and installation
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from core.autohotkey_clicker import AutoHotkeyClicker

def test_autohotkey_detection():
    """Test AutoHotkey detection and basic functionality"""
    print("=== AutoHotkey Detection Test ===")
    
    clicker = AutoHotkeyClicker()
    
    # Test 1: Find AutoHotkey executable
    print("\n1. Testing AutoHotkey executable detection...")
    ahk_path = clicker._find_autohotkey_exe()
    
    if ahk_path:
        print(f"✓ AutoHotkey found at: {ahk_path}")
    else:
        print("✗ AutoHotkey not found!")
        return False
    
    # Test 2: Start AutoHotkey process
    print("\n2. Testing AutoHotkey process startup...")
    if clicker.start_autohotkey():
        print("✓ AutoHotkey process started successfully")
        
        # Test 3: Basic communication
        print("\n3. Testing communication with AutoHotkey...")
        response = clicker._send_command("PING", timeout=3.0)
        if response == "PONG":
            print("✓ Communication working - received PONG")
        else:
            print(f"✗ Communication failed - received: {response}")
        
        # Test 4: Window listing
        print("\n4. Testing window listing...")
        windows = clicker.get_available_windows()
        print(f"✓ Found {len(windows)} windows")
        if windows:
            print("Sample windows:")
            for i, window in enumerate(windows[:3]):
                print(f"  - {window['title'][:50]}...")
        
        # Cleanup
        clicker.stop_autohotkey()
        print("\n✓ AutoHotkey process stopped")
        return True
    else:
        print("✗ Failed to start AutoHotkey process")
        return False

if __name__ == "__main__":
    success = test_autohotkey_detection()
    if success:
        print("\n🎉 All tests passed! AutoHotkey is working correctly.")
    else:
        print("\n❌ Tests failed. Please check AutoHotkey installation.")
        print("\nTroubleshooting:")
        print("1. Download AutoHotkey v1.1 from https://autohotkey.com")
        print("2. Install it to the default location")
        print("3. Make sure the installation completed successfully")
    
    input("\nPress Enter to exit...")
