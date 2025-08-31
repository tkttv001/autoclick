#!/usr/bin/env python3
"""
Script để liệt kê tất cả các cửa sổ hiện tại trên hệ thống
"""
import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import win32gui
    import win32process
    import win32api
    import win32con
    PYWIN32_AVAILABLE = True
except ImportError:
    print("❌ Lỗi: Không thể import win32gui. Hãy cài đặt pywin32:")
    print("pip install pywin32")
    sys.exit(1)

def get_all_windows():
    """Lấy danh sách tất cả các cửa sổ"""
    windows = []
    
    def enum_callback(hwnd, results):
        try:
            # Chỉ lấy cửa sổ hiển thị
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title.strip():  # Chỉ lấy cửa sổ có tiêu đề
                    # Lấy thông tin process
                    try:
                        _, pid = win32process.GetWindowThreadProcessId(hwnd)
                        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, pid)
                        exe_path = win32process.GetModuleFileNameEx(handle, 0)
                        win32api.CloseHandle(handle)
                        exe_name = os.path.basename(exe_path)
                    except:
                        exe_name = "Unknown"
                    
                    # Lấy kích thước cửa sổ
                    try:
                        rect = win32gui.GetWindowRect(hwnd)
                        width = rect[2] - rect[0]
                        height = rect[3] - rect[1]
                        size_info = f"{width}x{height}"
                    except:
                        size_info = "Unknown"
                    
                    results.append({
                        'hwnd': hwnd,
                        'title': title,
                        'exe': exe_name,
                        'pid': pid,
                        'size': size_info
                    })
        except Exception:
            pass
        return True
    
    try:
        win32gui.EnumWindows(enum_callback, windows)
    except Exception as e:
        print(f"❌ Lỗi khi liệt kê cửa sổ: {e}")
        return []
    
    return windows

def main():
    print("🔍 Đang quét tất cả các cửa sổ hiện tại...\n")
    
    windows = get_all_windows()
    
    if not windows:
        print("❌ Không tìm thấy cửa sổ nào!")
        return
    
    print(f"✅ Tìm thấy {len(windows)} cửa sổ:\n")
    print("=" * 100)
    print(f"{'STT':<4} {'HWND':<10} {'Kích thước':<12} {'Process':<20} {'Tiêu đề cửa sổ'}")
    print("=" * 100)
    
    # Sắp xếp theo tên tiêu đề
    windows.sort(key=lambda x: x['title'].lower())
    
    for i, win in enumerate(windows, 1):
        title = win['title'][:50] + "..." if len(win['title']) > 50 else win['title']
        print(f"{i:<4} {win['hwnd']:<10} {win['size']:<12} {win['exe']:<20} {title}")
    
    print("=" * 100)
    print(f"\n📝 Gợi ý: Để bind vào một cửa sổ cụ thể, copy tên tiêu đề và paste vào trường 'Target Window'")
    
    # Tìm các cửa sổ có thể liên quan đến game
    game_keywords = ['thien', 'long', 'tlbb', 'game', 'client', '天龙', '八部']
    potential_games = []
    
    for win in windows:
        title_lower = win['title'].lower()
        for keyword in game_keywords:
            if keyword in title_lower:
                potential_games.append(win)
                break
    
    if potential_games:
        print(f"\n🎮 Các cửa sổ có thể là game ({len(potential_games)} cửa sổ):")
        for win in potential_games:
            print(f"   • {win['title']} ({win['exe']})")

if __name__ == "__main__":
    main()
