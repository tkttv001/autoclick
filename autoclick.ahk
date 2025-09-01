
; AutoHotkey v1.1 Click Script for Auto Click TLBB
; Provides precise clicking functionality with stdin command processing

#SingleInstance Force
#NoTrayIcon
#Persistent

; Global variables for click configuration
TargetWindow := ""
ClickDelay := 100
NumberOfClicks := 1
WaitForClick := 1000

; Command processing loop
Loop {
    ; Read command from stdin using FileReadLine with proper syntax
    FileReadLine, Command, *, 1
    if (ErrorLevel = 0 && Command != "") {
        ProcessCommand(Command)
    }
    Sleep, 10
}

ProcessCommand(cmd) {
    ; Split command by pipe separator
    StringSplit, parts, cmd, |
    
    if (parts1 = "AUTOCLICK") {
        ; AUTOCLICK|x|y|action|delay|clicks - New AutoClick function
        x := parts2
        y := parts3
        action := parts4
        delay := parts5
        clicks := parts6
        
        ; Call the AutoClick function
        result := AutoClick(x, y, action, delay, clicks)
        if (result) {
            FileAppend, CLICK_SUCCESS|%x%|%y%|%action%|%clicks%`n, *
        } else {
            FileAppend, CLICK_FAILED|AutoClick function failed`n, *
        }
    }
    else if (parts1 = "MULTICLICK") {
        ; MULTICLICK|x|y|count - Multi-click function
        x := parts2
        y := parts3
        count := parts4
        
        ; Call the MultiClickAt function
        result := MultiClickAt(x, y, count)
        if (result) {
            FileAppend, CLICK_SUCCESS|%x%|%y%|multi|%count%`n, *
        } else {
            FileAppend, CLICK_FAILED|MultiClickAt function failed`n, *
        }
    }
    else if (parts1 = "LIST_WINDOWS") {
        ; LIST_WINDOWS - get all visible windows
        ListAllWindows()
    }
    else if (parts1 = "GET_WINDOW") {
        ; GET_WINDOW|window_title - check if window exists
        window := parts2
        WinGet, id, ID, %window%
        if (id) {
            WinGetPos, wx, wy, ww, wh, %window%
            FileAppend, WINDOW_FOUND|%id%|%wx%|%wy%|%ww%|%wh%`n, *
        } else {
            FileAppend, WINDOW_NOT_FOUND`n, *
        }
    }
    else if (parts1 = "SET_TARGET") {
        ; SET_TARGET|window_title
        TargetWindow := parts2
        FileAppend, TARGET_SET|%TargetWindow%`n, *
    }
    else if (parts1 = "PING") {
        ; PING - health check
        FileAppend, PONG`n, *
    }
    else if (parts1 = "EXIT") {
        ; EXIT - terminate script
        ExitApp
    }
}

; AutoClick function - can be called from external scripts
AutoClick(x := 0, y := 0, action := "click", delay := 100, clicks := 1) {
    ; Store original mouse position
    MouseGetPos, origX, origY
    
    ; Use provided coordinates or current position
    targetX := (x > 0) ? x : origX
    targetY := (y > 0) ? y : origY
    
    ; Move to target position
    MouseMove, %targetX%, %targetY%, 0
    
    ; Wait before clicking
    Sleep, %delay%
    
    ; Perform clicks based on action
    if (action = "double_click") {
        Click, %targetX%, %targetY%, Left, 2
    } else {
        ; Multiple single clicks if specified
        if (clicks > 1) {
            interval := 200  ; 200ms between clicks
            Loop, %clicks% {
                Click, %targetX%, %targetY%
                if (A_Index < clicks) {
                    Sleep, %interval%
                }
            }
        } else {
            Click, %targetX%, %targetY%
        }
    }
    
    ; Optional: restore original position (commented out for now)
    ; MouseMove, %origX%, %origY%, 0
    
    return true
}

; Simple click at current position (original functionality)
SimpleClick() {
    Click
    return true
}

; Click at specific coordinates
ClickAt(x, y) {
    return AutoClick(x, y, "click", 100, 1)
}

; Double click at specific coordinates  
DoubleClickAt(x, y) {
    return AutoClick(x, y, "double_click", 100, 1)
}

; Multi-click at specific coordinates
MultiClickAt(x, y, count) {
    return AutoClick(x, y, "click", 100, count)
}

; List all visible windows function for AutoHotkey v1.1
ListAllWindows() {
    FileAppend, WINDOWS_START`n, *
    
    ; Get all windows
    WinGet, windows, List
    
    Loop, %windows% {
        id := windows%A_Index%
        
        ; Get window properties
        WinGetTitle, title, ahk_id %id%
        WinGetClass, class, ahk_id %id%
        WinGetPos, x, y, w, h, ahk_id %id%
        
        ; Only include visible windows with titles and positive dimensions
        if (title != "" && w > 0 && h > 0) {
            ; Escape pipe characters in title
            StringReplace, title, title, |, {PIPE}, All
            FileAppend, WINDOW|%id%|%title%|%class%|%x%|%y%|%w%|%h%`n, *
        }
    }
    
    FileAppend, WINDOWS_END`n, *
}
