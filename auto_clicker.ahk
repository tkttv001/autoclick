#Requires AutoHotkey v2.0

interval := 3000      ; 3000 ms = 3 giây
running  := false

F6:: {  ; bật/tắt auto-click
    global running, interval
    running := !running
    SetTimer DoClick, running ? interval : 0
    ToolTip running ? "Auto-click: ON" : "Auto-click: OFF"
    SetTimer () => ToolTip(), -800
}

; F7: click ngay 1 lần (thủ công)
F7:: Click "Left"

; Esc: thoát ứng dụng
Esc:: ExitApp

DoClick() {
    Click "Left"     ; click chuột trái tại vị trí hiện tại
}
