; AutoHotkey Click Script for Auto Click TLBB
; Provides precise clicking functionality with window targeting

#NoEnv
#SingleInstance Force
#Persistent
SendMode Input
SetWorkingDir %A_ScriptDir%

; Global variables
TargetWindow := ""
ClickDelay := 100
NumberOfClicks := 1
WaitForClick := 1000

; Command processing loop
Loop {
    ; Read command from stdin
    FileReadLine, Command, CONIN$
    if ErrorLevel
        continue
    
    ; Parse and execute command
    ProcessCommand(Command)
}

ProcessCommand(cmd) {
    ; Split command by pipe separator
    StringSplit, parts, cmd, |
    
    if (parts1 = "CLICK") {
        ; CLICK|x|y|action|window_title|click_delay|number_of_clicks|wait_for_click
        x := parts2
        y := parts3
        action := parts4
        window := parts5
        delay := parts6
        clicks := parts7
        wait := parts8
        
        PerformClick(x, y, action, window, delay, clicks, wait)
    }
    else if (parts1 = "SET_TARGET") {
        ; SET_TARGET|window_title
        TargetWindow := parts2
        FileAppend, TARGET_SET|%TargetWindow%`n, CONOUT$
    }
    else if (parts1 = "GET_WINDOW") {
        ; GET_WINDOW|window_title - check if window exists
        window := parts2
        WinGet, id, ID, %window%
        if id {
            WinGetPos, wx, wy, ww, wh, %window%
            FileAppend, WINDOW_FOUND|%id%|%wx%|%wy%|%ww%|%wh%`n, CONOUT$
        } else {
            FileAppend, WINDOW_NOT_FOUND`n, CONOUT$
        }
    }
    else if (parts1 = "LIST_WINDOWS") {
        ; LIST_WINDOWS - get all visible windows
        ListAllWindows()
    }
    else if (parts1 = "PING") {
        ; PING - health check
        FileAppend, PONG`n, CONOUT$
    }
    else if (parts1 = "EXIT") {
        ; EXIT - terminate script
        ExitApp
    }
}

PerformClick(x, y, action, window, delay, clicks, wait) {
    ; Convert parameters
    x := x + 0
    y := y + 0
    delay := delay + 0
    clicks := clicks + 0
    wait := wait + 0
    
    ; Default values
    if (delay <= 0)
        delay := 100
    if (clicks <= 0)
        clicks := 1
    if (wait <= 0)
        wait := 1000
    
    ; Store current mouse position
    MouseGetPos, origX, origY
    
    ; Target specific window if provided
    if (window != "") {
        WinGet, id, ID, %window%
        if (!id) {
            FileAppend, CLICK_FAILED|Window not found: %window%`n, CONOUT$
            return
        }
        
        ; Activate window for reliable clicking
        WinActivate, %window%
        WinWaitActive, %window%, , 2
        if ErrorLevel {
            FileAppend, CLICK_FAILED|Could not activate window: %window%`n, CONOUT$
            return
        }
        
        ; Convert screen coordinates to window coordinates if needed
        WinGetPos, wx, wy, , , %window%
        ; For now, assume coordinates are already screen coordinates
    }
    
    ; Move to position
    MouseMove, %x%, %y%, 0
    
    ; Wait before clicking
    Sleep, %delay%
    
    ; Perform clicks
    if (action = "double_click") {
        Click, %x%, %y%, 2
    } else {
        ; Multiple single clicks with intervals
        if (clicks > 1) {
            interval := wait // clicks
            Loop, %clicks% {
                Click, %x%, %y%
                if (A_Index < clicks) {
                    Sleep, %interval%
                }
            }
        } else {
            Click, %x%, %y%
        }
    }
    
    ; Restore original mouse position (optional - comment out if not needed)
    ; MouseMove, %origX%, %origY%, 0
    
    FileAppend, CLICK_SUCCESS|%x%|%y%|%action%|%clicks%`n, CONOUT$
}

ListAllWindows() {
    FileAppend, WINDOWS_START`n, CONOUT$
    
    WinGet, windows, List
    Loop, %windows% {
        id := windows%A_Index%
        WinGetTitle, title, ahk_id %id%
        WinGetClass, class, ahk_id %id%
        WinGetPos, x, y, w, h, ahk_id %id%
        
        ; Only include visible windows with titles
        if (title != "" && w > 0 && h > 0) {
            ; Escape pipe characters in title
            StringReplace, title, title, |, {PIPE}, All
            FileAppend, WINDOW|%id%|%title%|%class%|%x%|%y%|%w%|%h%`n, CONOUT$
        }
    }
    
    FileAppend, WINDOWS_END`n, CONOUT$
}

; Hotkeys for manual testing (optional)
F1::
    FileAppend, MANUAL_CLICK|%A_Cursor%`n, CONOUT$
return

F2::
    MouseGetPos, mx, my
    FileAppend, MOUSE_POS|%mx%|%my%`n, CONOUT$
return
