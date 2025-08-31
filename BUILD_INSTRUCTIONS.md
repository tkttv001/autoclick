# Hướng dẫn đóng gói Auto Click TLBB thành file EXE

## Yêu cầu hệ thống
- Python 3.8+ đã được cài đặt
- Tesseract OCR đã được cài đặt và thêm vào PATH

## Cách 1: Sử dụng script tự động (Khuyến nghị)

1. Mở Command Prompt hoặc PowerShell tại thư mục dự án
2. Chạy lệnh:
   ```
   build.bat
   ```
3. Script sẽ tự động:
   - Cài đặt PyInstaller nếu chưa có
   - Xóa các build cũ
   - Đóng gói ứng dụng
   - Copy các file cần thiết

## Cách 2: Thực hiện thủ công

1. Cài đặt PyInstaller:
   ```
   pip install -r build_requirements.txt
   ```

2. Đóng gói ứng dụng:
   ```
   pyinstaller autoclick.spec
   ```

## Kết quả

Sau khi build thành công, bạn sẽ có:
- File EXE: `dist\AutoClickTLBB.exe`
- Thư mục `img\` với các template ảnh
- File `config.example.json`

## Lưu ý quan trọng

1. **Tesseract OCR**: Đảm bảo Tesseract đã được cài đặt trên máy đích
2. **Font Vietnamese**: Máy đích cần có font tiếng Việt để hiển thị đúng
3. **Antivirus**: Một số antivirus có thể báo false positive, thêm vào whitelist nếu cần

## Phân phối

Để phân phối ứng dụng:
1. Copy toàn bộ thư mục `dist\` 
2. Đảm bảo máy đích có Tesseract OCR
3. Chạy `AutoClickTLBB.exe`

## Troubleshooting

- **Lỗi "No module named"**: Thêm module vào `hiddenimports` trong `autoclick.spec`
- **File không tìm thấy**: Kiểm tra đường dẫn trong `datas` section
- **Antivirus chặn**: Thêm exception cho file EXE
