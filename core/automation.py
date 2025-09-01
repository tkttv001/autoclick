"""
Automation Engine - Core click automation and sequence execution
"""
import threading
import time
import random
from typing import List, Dict, Tuple, Optional, Union, Callable
import pyautogui as pg
from .ocr_engine import (
    screenshot_region,
    ocr_get_lines_enhanced,
    find_text_in_lines,
    group_chars_by_axis,
    group_coords_by_y,
    normalize_vietnamese,
    load_image_templates,
    match_templates_any,
    match_templates_all,
)
from .autohotkey_clicker import autohotkey_clicker

# Type definitions
Step = Dict[str, Union[str, float, int, Dict, None]]

def human_sleep(ms_low: int, ms_high: int):
    """Sleep for a random duration between ms_low and ms_high milliseconds"""
    time.sleep(random.uniform(ms_low, ms_high) / 1000.0)

def move_mouse_to_position(x: int, y: int):
    """Move mouse to specified position with maximum speed"""
    pg.moveTo(x, y, duration=0)

def perform_clicks(x: int, y: int, action: str = "click", wait_for_click: float = 1.0, number_of_clicks: int = 1):
    """Perform clicks at (x, y) with timing control via window_clicker backends"""
    print(f"[DEBUG] perform_clicks: ({x}, {y}), action={action}, clicks={number_of_clicks}")
    print(f"[DEBUG] window_clicker backend: {autohotkey_clicker.click_backend}")
    print(f"[DEBUG] window_clicker bound: {autohotkey_clicker.is_bound()}")
    
    if number_of_clicks > 1:
        interval = wait_for_click / max(1, number_of_clicks)
        print(f"[DEBUG] Multiple clicks: {number_of_clicks} with interval {interval:.3f}s")
        for i in range(number_of_clicks):
            result = autohotkey_clicker.click_at_position(x, y, "double_click" if action == "double_click" else "click")
            print(f"[DEBUG] Click {i+1}/{number_of_clicks} result: {result}")
            if i < number_of_clicks - 1:  # Don't wait after last click
                time.sleep(interval)
    else:
        result = autohotkey_clicker.click_at_position(x, y, action)
        print(f"[DEBUG] Single click result: {result}")

def click_at_position(x: int, y: int, action: str = "click", wait_for_click: float = 1.0, number_of_clicks: int = 1):
    """Move mouse and perform clicks with timing control"""
    print(f"[DEBUG] click_at_position called: ({x}, {y}), action={action}")
    
    # Skip moving the real mouse when using AutoHotkey (it handles positioning internally)
    should_move = autohotkey_clicker.click_backend != "autohotkey"

    if should_move:
        print(f"[DEBUG] Moving mouse to ({x}, {y})")
        move_mouse_to_position(x, y)
    
    # Wait for click duration (pause at position before clicking)
    if wait_for_click > 0:
        print(f"[DEBUG] Waiting {wait_for_click}s at position before clicking")
        time.sleep(wait_for_click)
    
    # Perform clicks with intervals
    print(f"[DEBUG] Calling perform_clicks...")
    perform_clicks(x, y, action, wait_for_click, number_of_clicks)

def click_text_sequence(steps: List[Step],
                        region: Optional[Tuple[int, int, int, int]],
                        lang: str,
                        wait_each: float,
                        retry_interval: float,
                        logger: Callable[[str], None],
                        stop_event: threading.Event,
                        match_type: str = "exact",
                        only_yellow: bool = False,
                        granularity: str = "line",
                        timeout_seconds: float = 1.0,
                        letters_only: bool = False,
                        psm: Optional[int] = None):
    """
    Execute a sequence of text-based click actions
    
    Args:
        steps: List of step dictionaries containing text, action, time, etc.
        region: Optional region to limit OCR scanning (x, y, w, h)
        lang: OCR language setting
        wait_each: Wait time between steps
        retry_interval: Retry interval for failed text detection
        logger: Function to log messages
        stop_event: Threading event to stop execution
        match_type: "exact" or "contains" text matching
        only_yellow: Filter OCR results to yellow-like text regions
        granularity: "line", "word", or "char"
        timeout_seconds: Maximum seconds to wait per step before timeout
        letters_only: Keep only alphabetic characters in OCR results
        psm: Optional Tesseract Page Segmentation Mode override
        
        Step-level optional keys:
        - row_require_any: list[str] or comma-separated string. If provided, only click
          when the row (horizontal group) that contains the target also contains ANY
          of these texts (case-insensitive, substring match).
        - row_tolerance: int pixel tolerance for grouping into rows when granularity is
          'word' or 'char' (default: 5)
    """
    def responsive_sleep(total_seconds: float):
        """Sleep in small chunks to allow stop_event responsiveness."""
        end_t = time.time() + max(0.0, float(total_seconds))
        while time.time() < end_t and not stop_event.is_set():
            time.sleep(min(0.1, end_t - time.time()))

    for idx, step in enumerate(steps, 1):
        if stop_event.is_set():
            logger(" Stopped by user")
            return
        
        text = str(step.get("text", "")).strip()
        action = str(step.get("action", "click"))
        wait_time = float(step.get("time", step.get("wait_for_click", wait_each)))
        step_region = step.get("region")
        offset = step.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0})
        # Row gating options
        row_require_any = step.get("row_require_any")
        if isinstance(row_require_any, str):
            row_require_any = [s.strip() for s in row_require_any.split(",") if s.strip()]
        elif not isinstance(row_require_any, list):
            row_require_any = None
        try:
            row_tolerance = int(step.get("row_tolerance", 5))
        except (TypeError, ValueError):
            row_tolerance = 5
        # Allow per-step timeout override
        try:
            step_timeout_seconds = float(step.get("timeout_seconds", timeout_seconds))
        except (TypeError, ValueError):
            step_timeout_seconds = float(timeout_seconds)
        
        # Precompute normalized forms for accent-insensitive matching
        t_norm = normalize_vietnamese(text).strip()
        req_norms = [normalize_vietnamese(s).strip() for s in row_require_any] if row_require_any else []
        
        if not text:
            logger(f" Step {idx}: Empty text, skipping")
            continue
        
        logger(f" Step {idx}/{len(steps)}: Looking for '{text}'...")
        
        # Determine scan region
        scan_region = None
        if step_region and isinstance(step_region, str):
            try:
                parts = [int(p.strip()) for p in step_region.split(",")]
                if len(parts) == 4:
                    scan_region = tuple(parts)
            except (ValueError, AttributeError):
                pass
        
        if not scan_region:
            scan_region = region
        
        # Retry loop for finding text
        found = False
        start_time = time.time()
        groups_logged = False
        
        while not found and not stop_event.is_set():
            try:
                # Take screenshot and perform enhanced OCR
                if scan_region:
                    # Compute remaining time and set per-call OCR timeout to stay responsive
                    elapsed_before = time.time() - start_time
                    time_remaining = float(step_timeout_seconds) - elapsed_before
                    if time_remaining <= 0:
                        logger(f" Step {idx}: Timeout - '{text}' not found after {int(step_timeout_seconds)}s")
                        break
                    # Bound each OCR call to at most 2s and not exceed remaining time; minimum 0.05s
                    ocr_timeout = min(2.0, max(0.05, time_remaining))

                    img_bgr = screenshot_region(scan_region)
                    lines = ocr_get_lines_enhanced(
                        img_bgr,
                        lang=lang,
                        only_yellow=only_yellow,
                        granularity=granularity,
                        letters_only=letters_only,
                        psm=psm,
                        timeout=ocr_timeout,
                    )
                    
                    # Find target text with optional row gating
                    result = None
                    if not row_require_any:
                        # Default behavior: plain search
                        result = find_text_in_lines(lines, text, match_type)
                    else:
                        # Row-gated behavior
                        if granularity == "line":
                            # Each line is a row; scan by confidence
                            for ln in sorted(lines, key=lambda x: x.get('confidence', 0), reverse=True):
                                line_text_norm = normalize_vietnamese(str(ln.get('text', ''))).strip()
                                if any(r in line_text_norm for r in req_norms):
                                    # Check target match within this line
                                    if match_type == "exact":
                                        if line_text_norm == t_norm:
                                            result = ln
                                            break
                                    else:  # contains (default)
                                        if t_norm and (t_norm in line_text_norm):
                                            result = ln
                                            break
                        else:
                            # Group tokens (word/char) into rows using Y alignment
                            groups = group_chars_by_axis(lines, axis="y", tolerance=row_tolerance, letters_only=False)
                            for grp in groups:
                                row_text = " ".join(str(tok.get('text', '')) for tok in grp).strip()
                                row_text_norm = normalize_vietnamese(row_text)
                                if not any(r in row_text_norm for r in req_norms):
                                    continue
                                # Find target within this row
                                if match_type == "exact":
                                    cand = next((tok for tok in grp if normalize_vietnamese(str(tok.get('text', ''))).strip() == t_norm), None)
                                else:  # contains (default)
                                    cand = next((tok for tok in grp if (t_norm and (t_norm in normalize_vietnamese(str(tok.get('text', ''))))) ), None)
                                if cand:
                                    result = cand
                                    break
                    
                    # Always collect matching boxes for potential multi-click, but use different logic
                    match_boxes: List[Tuple[int, int, int, int]] = []
                    is_multi = step.get("isMulti", False)
                    
                    # Collect all matches regardless of isMulti setting for better control
                    if not row_require_any:
                        if granularity == "line":
                            for ln in lines:
                                line_text_norm = normalize_vietnamese(str(ln.get('text', ''))).strip()
                                if any(r in line_text_norm for r in req_norms):
                                    if match_type == "exact":
                                        if line_text_norm == t_norm:
                                            match_boxes.append(tuple(ln.get('bbox', (0, 0, 0, 0))))
                                    else:  # contains or fuzzy -> treat as contains
                                        if t_norm and (t_norm in line_text_norm):
                                            match_boxes.append(tuple(ln.get('bbox', (0, 0, 0, 0))))
                        elif granularity == "token":
                            for ln in lines:
                                for tok in ln.get('tokens', []):
                                    tok_text_norm = normalize_vietnamese(str(tok.get('text', ''))).strip()
                                    if any(r in tok_text_norm for r in req_norms):
                                        if match_type == "exact":
                                            if tok_text_norm == t_norm:
                                                match_boxes.append(tuple(tok.get('bbox', (0, 0, 0, 0))))
                                        else:
                                            if t_norm and (t_norm in tok_text_norm):
                                                match_boxes.append(tuple(tok.get('bbox', (0, 0, 0, 0))))
                        else:  # granularity == "row"
                            groups = group_chars_by_axis(lines, axis="y", tolerance=row_tolerance, letters_only=False)
                            for grp in groups:
                                row_text = " ".join(str(tok.get('text', '')) for tok in grp).strip()
                                row_text_norm = normalize_vietnamese(row_text)
                                if not any(r in row_text_norm for r in req_norms):
                                    continue
                                for tok in grp:
                                    tok_text_norm = normalize_vietnamese(str(tok.get('text', ''))).strip()
                                    if match_type == "exact":
                                        if tok_text_norm == t_norm:
                                            match_boxes.append(tuple(tok.get('bbox', (0, 0, 0, 0))))
                                    else:
                                        if t_norm and (t_norm in tok_text_norm):
                                            match_boxes.append(tuple(tok.get('bbox', (0, 0, 0, 0))))
                    
                    # If we have matches and haven't logged groups yet, log grouped absolute click coords by Y
                    if match_boxes and not groups_logged and scan_region:
                        coords: List[Tuple[int, int]] = []
                        for bx, by, bw, bh in match_boxes:
                            if bw > 0 and bh > 0:
                                cx = scan_region[0] + int(bx + bw // 2)
                                cy = scan_region[1] + int(by + bh // 2)
                                # Apply same offset semantics as clicking
                                cx += offset.get("right", 0) - offset.get("left", 0)
                                cy += offset.get("down", 0) - offset.get("up", 0)
                                coords.append((cx, cy))
                        if coords:
                            y_groups = group_coords_by_y(coords, tolerance=row_tolerance)
                            ordered_keys = sorted(y_groups.keys())
                            parts = [f"{y}: {y_groups[y]}" for y in ordered_keys]
                            logger("🧮 Step " + str(idx) + ": grouped matches by Y -> " + "; ".join(parts))
                            groups_logged = True
                    
                    # Check if we found any matches
                    if result:
                        wait_for_click = step.get("wait_for_click", 1.0)
                        number_of_clicks = step.get("number_of_clicks", 1)
                        
                        # New logic: Use isMulti to determine click behavior, not match collection
                        logger(f"🔍 Debug: is_multi={is_multi}, total_matches={len(match_boxes) if match_boxes else 0}")
                        
                        if is_multi and len(match_boxes) > 1:
                            # Multi-click mode: click all positions
                            logger(f"✅ Multi-click mode: Found {len(match_boxes)} matches for '{text}'")
                            
                            for i, (bx, by, bw, bh) in enumerate(match_boxes):
                                if bw > 0 and bh > 0:
                                    click_x = scan_region[0] + int(bx + bw // 2)
                                    click_y = scan_region[1] + int(by + bh // 2)
                                    
                                    # Apply offset
                                    click_x += offset.get("right", 0) - offset.get("left", 0)
                                    click_y += offset.get("down", 0) - offset.get("up", 0)
                                    
                                    logger(f"🖱️ Multi-click {i+1}/{len(match_boxes)} at ({click_x}, {click_y})")
                                    click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
                                    
                                    # Small delay between multiple clicks (user configurable)
                                    multi_click_delay = step.get("multi_click_delay", 100) / 1000.0  # Convert ms to seconds
                                    if i < len(match_boxes) - 1:
                                        time.sleep(multi_click_delay)
                        else:
                            # Single click mode: always use the first result from find_text_in_lines
                            bbox = result['bbox']
                            click_x = scan_region[0] + bbox[0] + bbox[2] // 2
                            click_y = scan_region[1] + bbox[1] + bbox[3] // 2
                            
                            # Apply offset
                            click_x += offset.get("right", 0) - offset.get("left", 0)
                            click_y += offset.get("down", 0) - offset.get("up", 0)
                            
                            # Perform single click
                            logger(f"✅ Single-click mode: Found '{text}' at ({click_x}, {click_y})")
                            click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
                        
                        found = True
                        
                        # Wait before next step
                        if wait_time > 0:
                            logger(f"⏳ Waiting {wait_time}s...")
                            responsive_sleep(wait_time)
                    else:
                        # Text not found, wait and retry
                        elapsed = time.time() - start_time
                        if elapsed > float(step_timeout_seconds):
                            logger(f"❌ Step {idx}: Timeout - '{text}' not found after {int(step_timeout_seconds)}s")
                            break
                        
                        responsive_sleep(retry_interval)
                else:
                    logger(f"⚠️ Step {idx}: No scan region specified")
                    break
                    
            except RuntimeError as e:
                # pytesseract raises RuntimeError on timeout
                msg = str(e)
                if "timeout" in msg.lower():
                    logger(f"⏱️ Step {idx}: OCR call timed out; retrying...")
                    responsive_sleep(min(0.1, retry_interval))
                    continue
                logger(f"❌ Step {idx} error: {e}")
                break
            except (OSError, ValueError) as e:
                logger(f"❌ Step {idx} error: {e}")
                break
            except Exception as e:  # pylint: disable=broad-except
                # Catch-all to avoid any unexpected exception causing a hang
                logger(f"❌ Step {idx} unexpected error: {e}")
                break

        if not found and not stop_event.is_set():
            logger(f"❌ Step {idx}: Failed to find '{text}'")

    if not stop_event.is_set():
        logger("🎉 Sequence completed!")

def click_image_sequence(
    steps: List[Step],
    region: Optional[Tuple[int, int, int, int]],
    wait_each: float,
    retry_interval: float,
    logger: Callable[[str], None],
    stop_event: threading.Event,
    image_folder: str,
    threshold: float = 0.88,
    scales: Optional[List[float]] = None,
    color_verify: bool = False,
    color_tolerance_hsv: Tuple[int, int, int] = (10, 10, 10),
    timeout_seconds: float = 1.0,
):
    """Execute a sequence of image-based click actions using template matching.

    - Each step may optionally provide 'text' as a substring filter for template filenames.
    - 'action' and 'time' are used similarly to text steps.
    - 'offset' applies the same way.
    - Per-step 'timeout_seconds' override is supported.
    """
    def responsive_sleep(total_seconds: float):
        end_t = time.time() + max(0.0, float(total_seconds))
        while time.time() < end_t and not stop_event.is_set():
            time.sleep(min(0.1, end_t - time.time()))

    # Load templates once
    templates = load_image_templates(image_folder or "", as_gray=True, max_dim=128)
    if not templates:
        logger(f"❌ No templates loaded from folder: {image_folder}")
        return

    logger(f"🧩 Loaded {len(templates)} templates from: {image_folder}")
    scales = scales or [1.0]

    for idx, step in enumerate(steps, 1):
        if stop_event.is_set():
            logger(" Stopped by user")
            return

        text_filter = str(step.get("text", "") or "").strip()
        action = str(step.get("action", "click"))
        wait_time = float(step.get("time", step.get("wait_for_click", wait_each)))
        step_region = step.get("region")
        offset = step.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0})
        # Per-step timeout override
        try:
            step_timeout_seconds = float(step.get("timeout_seconds", timeout_seconds))
        except (TypeError, ValueError):
            step_timeout_seconds = float(timeout_seconds)

        # Build candidate template list for this step
        if text_filter:
            cand = [t for t in templates if text_filter.lower() in str(t.get('name', '')).lower()]
            if not cand:
                logger(f" Step {idx}: No templates match filter '{text_filter}' -> skipping")
                continue
        else:
            cand = templates

        # Determine scan region
        scan_region = None
        if step_region and isinstance(step_region, str):
            try:
                parts = [int(p.strip()) for p in step_region.split(",")]
                if len(parts) == 4:
                    scan_region = tuple(parts)
            except (ValueError, AttributeError):
                pass
        if not scan_region:
            scan_region = region

        logger(f" Step {idx}/{len(steps)}: Matching templates (filter='{text_filter or 'ANY'}', thr={threshold:.2f}, scales={scales})")

        found = False
        start_time = time.time()
        while not found and not stop_event.is_set():
            try:
                if scan_region:
                    elapsed_before = time.time() - start_time
                    time_remaining = float(step_timeout_seconds) - elapsed_before
                    if time_remaining <= 0:
                        logger(f" Step {idx}: Timeout - templates not found after {int(step_timeout_seconds)}s")
                        break

                    img_bgr = screenshot_region(scan_region)
                    result = match_templates_any(
                        img_bgr,
                        cand,
                        threshold=float(threshold),
                        use_gray=True,
                        scales=scales,
                        color_verify=bool(color_verify),
                        color_tolerance_hsv=(
                            int(color_tolerance_hsv[0]),
                            int(color_tolerance_hsv[1]),
                            int(color_tolerance_hsv[2]),
                        ),
                    )

                    # Check if isMulti is enabled for this step
                    is_multi = step.get("isMulti", False)
                    wait_for_click = step.get("wait_for_click", 1.0)
                    number_of_clicks = step.get("number_of_clicks", 1)
                    
                    if is_multi:
                        # Get all matches for multi-click
                        all_results = match_templates_all(
                            img_bgr,
                            cand,
                            threshold=float(threshold),
                            use_gray=True,
                            scales=scales,
                            color_verify=bool(color_verify),
                            color_tolerance_hsv=(
                                int(color_tolerance_hsv[0]),
                                int(color_tolerance_hsv[1]),
                                int(color_tolerance_hsv[2]),
                            ),
                        )
                        
                        if all_results:
                            if len(all_results) > 1:
                                logger(f"✅ Found {len(all_results)} template matches - clicking all positions")
                                for i, match in enumerate(all_results):
                                    bx, by, bw, bh = match['bbox']
                                    click_x = scan_region[0] + bx + bw // 2
                                    click_y = scan_region[1] + by + bh // 2
                                    # Apply offset
                                    click_x += offset.get("right", 0) - offset.get("left", 0)
                                    click_y += offset.get("down", 0) - offset.get("up", 0)

                                    logger(f"🖱️ Clicking match {i+1}/{len(all_results)}: '{match['template']}' (score={match['score']:.2f}) at ({click_x}, {click_y})")
                                    click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
                                    
                                    # Small delay between multiple clicks (user configurable)
                                    multi_click_delay = step.get("multi_click_delay", 100) / 1000.0  # Convert ms to seconds
                                    if i < len(all_results) - 1:
                                        time.sleep(multi_click_delay)
                            else:
                                # Single match
                                match = all_results[0]
                                bx, by, bw, bh = match['bbox']
                                click_x = scan_region[0] + bx + bw // 2
                                click_y = scan_region[1] + by + bh // 2
                                # Apply offset
                                click_x += offset.get("right", 0) - offset.get("left", 0)
                                click_y += offset.get("down", 0) - offset.get("up", 0)

                                logger(f"✅ Found template '{match['template']}' (score={match['score']:.2f}) at ({click_x}, {click_y})")
                                click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
                            
                            found = True
                    else:
                        # Single click mode (original behavior)
                        if result:
                            bx, by, bw, bh = result['bbox']
                            click_x = scan_region[0] + bx + bw // 2
                            click_y = scan_region[1] + by + bh // 2
                            # Apply offset
                            click_x += offset.get("right", 0) - offset.get("left", 0)
                            click_y += offset.get("down", 0) - offset.get("up", 0)

                            logger(f"✅ Found template '{result['template']}' (score={result['score']:.2f}) at ({click_x}, {click_y})")
                            click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
                            found = True

                    if found and wait_time > 0:
                        logger(f"⏳ Waiting {wait_time}s...")
                        responsive_sleep(wait_time)
                    else:
                        # Not found, check timeout then retry
                        if (time.time() - start_time) > float(step_timeout_seconds):
                            logger(f"❌ Step {idx}: Timeout - no match after {int(step_timeout_seconds)}s")
                            break
                        responsive_sleep(retry_interval)
                else:
                    logger(f"⚠️ Step {idx}: No scan region specified")
                    break
            except Exception as e:  # pylint: disable=broad-except
                logger(f"❌ Step {idx} unexpected error: {e}")
                break

        if not found and not stop_event.is_set():
            if text_filter:
                logger(f"❌ Step {idx}: Failed to match any template containing '{text_filter}'")
            else:
                logger(f"❌ Step {idx}: Failed to match any template")

    if not stop_event.is_set():
        logger("🎉 Sequence completed!")

def reorder_steps_by_position(steps: List[Step], found_positions: Dict[int, Tuple[int, int]], logger: Callable[[str], None]) -> List[Step]:
    """Reorder steps based on their found Y positions (top to bottom)"""
    if not found_positions:
        return steps
    
    # Create list of (step_index, step, y_position) for steps that were found
    found_steps = []
    not_found_steps = []
    
    for i, step in enumerate(steps):
        if i in found_positions:
            x, y = found_positions[i]
            found_steps.append((i, step, y))
        else:
            not_found_steps.append((i, step))
    
    # Sort found steps by Y position (top to bottom)
    found_steps.sort(key=lambda x: x[2])  # Sort by Y coordinate
    
    # Log the reordering
    if found_steps:
        logger("📍 Reordering steps by Y position (top to bottom):")
        for original_idx, step, y_pos in found_steps:
            step_text = step.get('text', 'Unknown')
            logger(f"  Step {original_idx + 1}: '{step_text}' at Y={y_pos}")
    
    # Return reordered list: found steps (sorted by Y) + not found steps (original order)
    reordered = [step for _, step, _ in found_steps] + [step for _, step in not_found_steps]
    return reordered

def click_optimized_sequence(
    steps: List[Step],
    region: Optional[Tuple[int, int, int, int]],
    lang: str,
    logger: Callable[[str], None],
    stop_event: threading.Event,
    match_type: str = "exact",
    only_yellow: bool = False,
    granularity: str = "line",
    timeout_seconds: float = 5.0,
    letters_only: bool = False,
    psm: Optional[int] = None,
    image_folder: str = "",
    image_threshold: float = 0.88,
    image_scales: Optional[List[float]] = None,
    image_color_verify: bool = False,
    image_color_tolerance_hsv: Tuple[int, int, int] = (10, 10, 10),
    scan_mode: str = "Image and Text",
    enable_logging: bool = True,
):
    """Execute an optimized sequence with single-pass scanning and verification logic
    
    New logic:
    1. Process verification steps first - if any verification step fails, skip all subsequent steps
    2. Collect all image/text targets from remaining steps into a source list
    3. Perform single screen scan to detect all available targets
    4. If no targets found, stop immediately
    5. Execute steps in priority order based on what's available
    """
    if stop_event.is_set():
        logger("⏹ Stopped by user")
        return
    
    if not steps:
        logger("⚠️ No steps to execute")
        return

    # Filter steps based on scan_mode
    original_step_count = len(steps)
    if scan_mode == "Only Image":
        steps = [step for step in steps if step.get("mode") == "image"]
        logger(f"🔍 Scan mode: Only Image. Filtered {original_step_count} steps to {len(steps)} image steps.")
    elif scan_mode == "Only Text":
        steps = [step for step in steps if step.get("mode") == "text"]
        logger(f"🔍 Scan mode: Only Text. Filtered {original_step_count} steps to {len(steps)} text steps.")
    else:
        logger(f"🔍 Scan mode: Image and Text. Executing all {original_step_count} steps.")

    if not steps:
        logger("⚠️ No steps to execute after filtering by scan mode.")
        return
    
    # Load image templates once
    templates = load_image_templates(image_folder or "", as_gray=True, max_dim=128)
    image_scales = image_scales or [1.0]
    
    logger(f"🔍 Starting optimized scan for {len(steps)} steps...")
    
    # Execute steps in sequence, handling verification steps as blockers
    executed_count = 0
    
    for idx, step in enumerate(steps, 1):
        if stop_event.is_set():
            logger("⏹ Stopped by user")
            return
            
        is_verify = step.get("isStepVerify", False)
        
        if is_verify:
            # VERIFICATION STEP - blocks all subsequent steps until complete
            logger(f"🔍 Step {idx}: Verification step - blocking subsequent steps...")
            
            # Get verification parameters from step
            verify_interval = step.get("verify_interval", 30)  # Default 30ms
            verify_count_limit = step.get("verify_count_limit", 30)  # Default 30 iterations
            
            # Use verification-specific region if available, otherwise fall back to main region
            verify_region_str = step.get("verify_region", "")
            if verify_region_str and verify_region_str.strip():
                try:
                    # Parse verification region: "x,y,w,h"
                    parts = [int(x.strip()) for x in verify_region_str.split(",")]
                    if len(parts) == 4:
                        scan_region = tuple(parts)
                        logger(f"📍 Step {idx}: Using verification region: {scan_region}")
                    else:
                        logger(f"⚠️ Step {idx}: Invalid verification region format, using main region")
                        scan_region = region
                except (ValueError, TypeError) as e:
                    logger(f"⚠️ Step {idx}: Error parsing verification region '{verify_region_str}', using main region: {e}")
                    scan_region = region
            else:
                scan_region = region
                logger(f"📍 Step {idx}: Using main region for verification: {scan_region}")
            
            if not scan_region:
                logger("⚠️ No scan region specified for verification")
                logger("❌ Verification failed - stopping all subsequent steps")
                return
            
            # First scan verification: Check if subsequent step images exist
            logger(f"🔍 Step {idx}: First scan - checking if subsequent step images exist...")
            try:
                current_img = screenshot_region(scan_region)
                if current_img is None:
                    logger("❌ Failed to capture screenshot for first scan verification")
                    logger("❌ Verification failed - stopping all subsequent steps")
                    return
                
                # Get all subsequent steps that have images
                subsequent_steps = steps[idx:]  # Include current step and all after it
                subsequent_images = []
                for s in subsequent_steps:
                    s_text = str(s.get("text", "")).strip()
                    s_mode = s.get("mode", "image")
                    if s_text and s_mode == "image":
                        subsequent_images.append(s_text)
                
                if subsequent_images:
                    logger(f"📋 Step {idx}: Checking for {len(subsequent_images)} subsequent images: {subsequent_images}")
                    
                    # Check if any subsequent step images exist in current scan
                    found_any_subsequent = False
                    for img_name in subsequent_images:
                        cand = [t for t in templates if img_name.lower() in str(t.get('name', '')).lower()]
                        if cand:
                            result = match_templates_any(
                                current_img,
                                cand,
                                threshold=float(image_threshold),
                                use_gray=True,
                                scales=image_scales,
                                color_verify=bool(image_color_verify),
                                color_tolerance_hsv=(
                                    int(image_color_tolerance_hsv[0]),
                                    int(image_color_tolerance_hsv[1]),
                                    int(image_color_tolerance_hsv[2]),
                                ),
                            )
                            if result:
                                logger(f"✅ Step {idx}: Found subsequent image '{img_name}' in scan region")
                                found_any_subsequent = True
                                break
                    
                    if not found_any_subsequent:
                        logger(f"❌ Step {idx}: No subsequent step images found in scan region - stopping sequence")
                        return
                    else:
                        logger(f"✅ Step {idx}: Subsequent images detected - proceeding with verification")
                        
                        # REORDER STEPS: Scan all subsequent steps and reorder by Y position
                        logger(f"🔄 Step {idx}: Scanning all subsequent steps for position-based reordering...")
                        found_positions = {}
                        
                        for s_idx, s_step in enumerate(subsequent_steps):
                            s_text = str(s_step.get("text", "")).strip()
                            s_mode = s_step.get("mode", "image")
                            
                            if not s_text:
                                continue
                                
                            try:
                                if s_mode == "text":
                                    # OCR scan for text
                                    lines = ocr_get_lines_enhanced(
                                        current_img,
                                        lang=lang,
                                        only_yellow=only_yellow,
                                        granularity=granularity,
                                        letters_only=letters_only,
                                        psm=psm,
                                        timeout=1.0,
                                    )
                                    result = find_text_in_lines(lines, s_text, match_type)
                                    if result:
                                        bbox = result['bbox']
                                        center_x = bbox[0] + bbox[2] // 2
                                        center_y = bbox[1] + bbox[3] // 2
                                        actual_step_idx = idx - 1 + s_idx  # Convert to actual step index
                                        found_positions[actual_step_idx] = (center_x, center_y)
                                        logger(f"📍 Found text '{s_text}' at Y={center_y}")
                                        
                                elif s_mode == "image":
                                    # Template matching for image
                                    cand = [t for t in templates if s_text.lower() in str(t.get('name', '')).lower()]
                                    if cand:
                                        result = match_templates_any(
                                            current_img,
                                            cand,
                                            threshold=float(image_threshold),
                                            use_gray=True,
                                            scales=image_scales,
                                            color_verify=bool(image_color_verify),
                                            color_tolerance_hsv=(
                                                int(image_color_tolerance_hsv[0]),
                                                int(image_color_tolerance_hsv[1]),
                                                int(image_color_tolerance_hsv[2]),
                                            ),
                                        )
                                        if result:
                                            bx, by, bw, bh = result['bbox']
                                            center_x = bx + bw // 2
                                            center_y = by + bh // 2
                                            actual_step_idx = idx - 1 + s_idx  # Convert to actual step index
                                            found_positions[actual_step_idx] = (center_x, center_y)
                                            logger(f"📍 Found image '{s_text}' at Y={center_y}")
                            except Exception as e:
                                logger(f"⚠️ Error scanning step '{s_text}': {str(e)}")
                        
                        # Reorder the remaining steps based on found positions
                        if found_positions:
                            remaining_steps = steps[idx:]  # Steps from current verification step onwards
                            reordered_remaining = reorder_steps_by_position(remaining_steps, 
                                                                           {k - idx: v for k, v in found_positions.items()}, 
                                                                           logger)
                            # Update the steps list with reordered remaining steps
                            steps[idx:] = reordered_remaining
                            logger(f"✅ Step {idx}: Reordered {len(found_positions)} steps by Y position")
                        else:
                            logger(f"⚠️ Step {idx}: No positions found for reordering")
                else:
                    logger(f"⚠️ Step {idx}: No subsequent image steps found - proceeding with verification")
                
                # Prepare for image stability verification
                import cv2
                if enable_logging:
                    logger(f"✅ Step {idx}: Starting verification process...")
                
            except Exception as e:
                if enable_logging:
                    logger(f"❌ Step {idx}: Error in verification setup: {str(e)}")
                    logger("❌ Verification failed - stopping all subsequent steps")
                return
            
            # Interval-based verification with count limit (no verify_delay)
            previous_image = None
            stable_count = 0
            required_stable_scans = 3
            verification_count = 0
            
            if enable_logging:
                logger(f"🔄 Step {idx}: Starting verification (interval: {verify_interval}ms, max count: {verify_count_limit})")
            
            while verification_count < verify_count_limit:
                if stop_event.is_set():
                    if enable_logging:
                        logger("⏹ Stopped by user during verification")
                    return
                
                verification_count += 1
                
                # Wait for interval before next scan
                time.sleep(verify_interval / 1000.0)
                
                try:
                    # Capture new screenshot
                    current_img = screenshot_region(scan_region)
                    if current_img is None:
                        if enable_logging:
                            logger(f"❌ Step {idx}: Failed to capture screenshot (attempt {verification_count})")
                        continue
                    
                    current_gray = cv2.cvtColor(current_img, cv2.COLOR_BGR2GRAY)
                    
                    # Compare with previous image if available
                    if previous_image is not None:
                        from skimage.metrics import structural_similarity as ssim
                        similarity = ssim(previous_image, current_gray)
                        
                        # If images are similar enough (threshold 0.95), count as stable
                        if similarity >= 0.95:
                            stable_count += 1
                            if enable_logging:
                                logger(f"✅ Step {idx}: Stable scan {stable_count}/{required_stable_scans} (similarity: {similarity:.3f})")
                            
                            # If we have enough consecutive stable scans, verification passes
                            if stable_count >= required_stable_scans:
                                if enable_logging:
                                    logger(f"🎉 Step {idx}: Verification complete - image stable after {verification_count} scans")
                                break
                        else:
                            stable_count = 0  # Reset stable count if image changed
                            if enable_logging:
                                logger(f"🔄 Step {idx}: Image changing (similarity: {similarity:.3f})")
                    
                    previous_image = current_gray  # Update for next comparison
                    
                except Exception as e:
                    if enable_logging:
                        logger(f"❌ Step {idx}: Error during verification: {e}")
                    stable_count = 0
            
            # Store the last verification image for reuse in subsequent steps
            last_verify_image = current_img if 'current_img' in locals() else None
            
            if enable_logging:
                if verification_count >= verify_count_limit:
                    logger(f"⏰ Step {idx}: Verification reached count limit ({verify_count_limit}) - proceeding anyway")
                else:
                    logger(f"✅ Step {idx}: Verification complete - proceeding with subsequent steps")
                    
            # Make the last verify image available to subsequent steps
            if last_verify_image is not None:
                step['_cached_verify_image'] = last_verify_image
                logger(f"💾 Step {idx}: Cached verification image for reuse")
        
        # Regular step processing (non-verification)
        mode = step.get("mode", "image")
        text = str(step.get("text", "")).strip()
        action = str(step.get("action", "click"))
        offset = step.get("offset", {"left": 0, "right": 0, "up": 0, "down": 0})
        wait_for_click = step.get("wait_for_click", 1.0)
        number_of_clicks = step.get("number_of_clicks", 1)
        
        if not text:
            continue
        
        logger(f"🎯 Step {idx}: Scanning for {mode} target '{text}'...")
        
        # Scan region
        scan_region = region
        if not scan_region:
            logger(f"⚠️ Step {idx}: No scan region specified")
            continue
        
        try:
            # Check if we can reuse cached verify image from previous step
            cached_image = None
            if idx > 1:
                prev_step = steps[idx-2]  # Previous step (0-indexed)
                cached_image = prev_step.get('_cached_verify_image')
                
            if cached_image is not None:
                img_bgr = cached_image
                if enable_logging:
                    logger(f"🔄 Step {idx}: Reusing cached verification image (performance optimization)")
            else:
                # Capture screenshot for this step
                img_bgr = screenshot_region(scan_region)
                if img_bgr is None:
                    if enable_logging:
                        logger(f"❌ Step {idx}: Failed to capture screenshot")
                    continue
            
            click_x, click_y = None, None
            
            # Search for target
            if mode == "text":
                lines = ocr_get_lines_enhanced(
                    img_bgr,
                    lang=lang,
                    only_yellow=only_yellow,
                    granularity=granularity,
                    letters_only=letters_only,
                    psm=psm,
                    timeout=timeout_seconds,
                )
                
                result = find_text_in_lines(lines, text, match_type)
                if result:
                    bbox = result['bbox']
                    click_x = scan_region[0] + bbox[0] + bbox[2] // 2
                    click_y = scan_region[1] + bbox[1] + bbox[3] // 2
                    logger(f"✅ Step {idx}: Found text '{text}' at ({click_x}, {click_y})")
                else:
                    logger(f"❌ Step {idx}: Text '{text}' not found, skipping")
                    continue
            
            elif mode == "image":
                # Filter templates for this target
                cand = [t for t in templates if text.lower() in str(t.get('name', '')).lower()]
                if cand:
                    result = match_templates_any(
                        img_bgr,
                        cand,
                        threshold=float(image_threshold),
                        use_gray=True,
                        scales=image_scales,
                        color_verify=bool(image_color_verify),
                        color_tolerance_hsv=(
                            int(image_color_tolerance_hsv[0]),
                            int(image_color_tolerance_hsv[1]),
                            int(image_color_tolerance_hsv[2]),
                        ),
                    )
                    
                    if result:
                        bx, by, bw, bh = result['bbox']
                        click_x = scan_region[0] + bx + bw // 2
                        click_y = scan_region[1] + by + bh // 2
                        logger(f"✅ Step {idx}: Found image '{text}' at ({click_x}, {click_y})")
                    else:
                        logger(f"❌ Step {idx}: Image '{text}' not found, skipping")
                        continue
                else:
                    logger(f"❌ Step {idx}: No template found for '{text}', skipping")
                    continue
            
            # Apply offset
            click_x += offset.get("right", 0) - offset.get("left", 0)
            click_y += offset.get("down", 0) - offset.get("up", 0)
            
            # Perform click
            logger(f"🖱️ Step {idx}: Clicking at ({click_x}, {click_y})")
            click_at_position(click_x, click_y, action, wait_for_click, number_of_clicks)
            executed_count += 1
            
        except Exception as e:
            logger(f"❌ Step {idx}: Error during execution: {str(e)}")
            continue
    
    if executed_count > 0:
        logger(f"🎉 Sequence completed! Executed {executed_count} steps")
    else:
        logger("⚠️ No steps were executed")

def _execute_text_step(idx, step, text, scan_region, lang, match_type, only_yellow,
                      granularity, letters_only, psm, step_timeout_seconds,
                      retry_interval, offset, action, wait_time, logger, stop_event, responsive_sleep):
    """Execute a single text-based step"""
    # Row gating options
    row_require_any = step.get("row_require_any")
    if isinstance(row_require_any, str):
        row_require_any = [s.strip() for s in row_require_any.split(",") if s.strip()]
    elif not isinstance(row_require_any, list):
        row_require_any = None
    try:
        row_tolerance = int(step.get("row_tolerance", 5))
    except (TypeError, ValueError):
        row_tolerance = 5
    
    # Get verification delay
    verify_delay = step.get("verify_delay", 0)
    if not isinstance(verify_delay, (int, float)):
        verify_delay = 0
    
    # Precompute normalized forms for accent-insensitive matching
    t_norm = normalize_vietnamese(text).strip()
    req_norms = [normalize_vietnamese(s).strip() for s in row_require_any] if row_require_any else []
    
    found = False
    start_time = time.time()
    groups_logged = False
    
    while not found and not stop_event.is_set():
        try:
            if scan_region:
                # Compute remaining time and set per-call OCR timeout
                elapsed_before = time.time() - start_time
                time_remaining = float(step_timeout_seconds) - elapsed_before
                if time_remaining <= 0:
                    logger(f"⏱️ Step {idx}: Timeout - '{text}' not found after {int(step_timeout_seconds)}s")
                    break
                ocr_timeout = min(5.0, max(0.05, time_remaining))

                img_bgr = screenshot_region(scan_region)
                lines = ocr_get_lines_enhanced(
                    img_bgr,
                    lang=lang,
                    only_yellow=only_yellow,
                    granularity=granularity,
                    letters_only=letters_only,
                    psm=psm,
                    timeout=ocr_timeout,
                )
                
                # Find target text with optional row gating
                result = None
                if not row_require_any:
                    result = find_text_in_lines(lines, text, match_type)
                else:
                    # Row-gated behavior (simplified version)
                    if granularity == "line":
                        for ln in sorted(lines, key=lambda x: x.get('confidence', 0), reverse=True):
                            line_text_norm = normalize_vietnamese(str(ln.get('text', ''))).strip()
                            if any(r in line_text_norm for r in req_norms):
                                if match_type == "exact":
                                    if line_text_norm == t_norm:
                                        result = ln
                                        break
                                else:
                                    if t_norm and (t_norm in line_text_norm):
                                        result = ln
                                        break
                    else:
                        groups = group_chars_by_axis(lines, axis="y", tolerance=row_tolerance, letters_only=False)
                        for grp in groups:
                            row_text = " ".join(str(tok.get('text', '')) for tok in grp).strip()
                            row_text_norm = normalize_vietnamese(row_text)
                            if not any(r in row_text_norm for r in req_norms):
                                continue
                            if match_type == "exact":
                                cand = next((tok for tok in grp if normalize_vietnamese(str(tok.get('text', ''))).strip() == t_norm), None)
                            else:
                                cand = next((tok for tok in grp if (t_norm and (t_norm in normalize_vietnamese(str(tok.get('text', '')))))), None)
                            if cand:
                                result = cand
                                break
                
                if result:
                    # Calculate click position with offset
                    bbox = result['bbox']
                    click_x = scan_region[0] + bbox[0] + bbox[2] // 2
                    click_y = scan_region[1] + bbox[1] + bbox[3] // 2
                    
                    # Apply offset
                    click_x += offset.get("right", 0) - offset.get("left", 0)
                    click_y += offset.get("down", 0) - offset.get("up", 0)
                    
                    # Found text - exit search loop immediately
                    logger(f"✅ Found text '{text}' at ({click_x}, {click_y})")
                    found = True
                    break  # Exit the while loop immediately
                else:
                    # Text not found, wait and retry
                    elapsed = time.time() - start_time
                    if elapsed > float(step_timeout_seconds):
                        logger(f"⏱️ Step {idx}: Timeout - '{text}' not found after {int(step_timeout_seconds)}s")
                        break
                    responsive_sleep(retry_interval)
            else:
                logger(f"⚠️ Step {idx}: No scan region specified")
                break
                
        except RuntimeError as e:
            msg = str(e)
            if "timeout" in msg.lower():
                logger(f"⏱️ Step {idx}: OCR timeout - '{text}' not found")
                break
            else:
                logger(f"❌ Step {idx} OCR error: {e}")
                break
        except Exception as e:
            logger(f"❌ Step {idx} unexpected error: {e}")
            break
    
    # After exiting the search loop, handle verification and clicking
    if found and not stop_event.is_set():
        # Verification delay workflow
        if verify_delay > 0:
            logger(f"⏳ Verification delay: waiting {verify_delay}ms for user input...")
            responsive_sleep(verify_delay / 1000.0)
            
            if not stop_event.is_set():
                logger(f"🔍 Re-verifying text '{text}' after delay...")
                # Re-scan to verify target still exists
                img_bgr = screenshot_region(scan_region)
                if img_bgr is not None:
                    remaining_time = max(0.1, step_timeout_seconds - (time.time() - start_time))
                    lines = ocr_get_lines_enhanced(
                        img_bgr, lang, only_yellow=only_yellow, 
                        granularity=granularity, letters_only=letters_only,
                        psm=psm, timeout_seconds=remaining_time
                    )
                    
                    # Re-check if text still exists
                    match_result = find_text_in_lines(lines, text, match_type=match_type)
                    if not match_result:
                        logger(f"⚠️ Re-verification failed: '{text}' no longer found")
                        found = False
                    else:
                        logger(f"✅ Re-verification successful: '{text}' still present")
                        # Update click coordinates from re-verification
                        bbox = match_result["bbox"]
                        click_x = scan_region[0] + bbox[0] + bbox[2] // 2
                        click_y = scan_region[1] + bbox[1] + bbox[3] // 2
                        click_x += offset.get("right", 0) - offset.get("left", 0)
                        click_y += offset.get("down", 0) - offset.get("up", 0)
        
        # Perform click if still found after verification
        if found and not stop_event.is_set():
            click_delay = step.get("click_delay", 100)
            wait_for_click = step.get("wait_for_click", 1.0)
            number_of_clicks = step.get("number_of_clicks", 1)
            click_at_position(click_x, click_y, action, click_delay, wait_for_click, number_of_clicks)
            
            # Wait before next step
            if wait_time > 0:
                logger(f"⏳ Waiting {wait_time}s...")
                responsive_sleep(wait_time)
    
    return found

def _execute_image_step(idx, step, text, scan_region, templates, image_threshold,
                       image_scales, image_color_verify, image_color_tolerance_hsv,
                       step_timeout_seconds, retry_interval, offset, action, wait_time,
                       logger, stop_event, responsive_sleep):
    """Execute a single image-based step"""
    # Build candidate template list for this step
    if text:
        cand = [t for t in templates if text.lower() in str(t.get('name', '')).lower()]
        if not cand:
            logger(f"⚠️ Step {idx}: No templates match filter '{text}' -> skipping")
            return False
    else:
        cand = templates
    
    if not cand:
        logger(f"❌ Step {idx}: No image templates available")
        return False
    
    # Get verification delay
    verify_delay = step.get("verify_delay", 0)
    if not isinstance(verify_delay, (int, float)):
        verify_delay = 0
    
    found = False
    start_time = time.time()
    
    while not found and not stop_event.is_set():
        try:
            if scan_region:
                elapsed_before = time.time() - start_time
                time_remaining = float(step_timeout_seconds) - elapsed_before
                if time_remaining <= 0:
                    logger(f"⏱️ Step {idx}: Timeout - image '{text}' not found after {int(step_timeout_seconds)}s")
                    break

                img_bgr = screenshot_region(scan_region)
                result = match_templates_any(
                    img_bgr,
                    cand,
                    threshold=float(image_threshold),
                    use_gray=True,
                    scales=image_scales,
                    color_verify=bool(image_color_verify),
                    color_tolerance_hsv=(
                        int(image_color_tolerance_hsv[0]),
                        int(image_color_tolerance_hsv[1]),
                        int(image_color_tolerance_hsv[2]),
                    ),
                )

                if result:
                    bx, by, bw, bh = result['bbox']
                    click_x = scan_region[0] + bx + bw // 2
                    click_y = scan_region[1] + by + bh // 2
                    # Apply offset
                    click_x += offset.get("right", 0) - offset.get("left", 0)
                    click_y += offset.get("down", 0) - offset.get("up", 0)

                    # Found image - exit search loop immediately
                    logger(f"✅ Found image '{result['template']}' (score={result['score']:.2f}) at ({click_x}, {click_y})")
                    found = True
                    break  # Exit the while loop immediately
                else:
                    # Not found, check timeout then retry
                    if (time.time() - start_time) > float(step_timeout_seconds):
                        logger(f"⏱️ Step {idx}: Timeout - no image match after {int(step_timeout_seconds)}s")
                        break
                    responsive_sleep(retry_interval)
            else:
                logger(f"⚠️ Step {idx}: No scan region specified")
                break
        except Exception as e:
            logger(f"❌ Step {idx} unexpected error: {e}")
            break
    
    # After exiting the search loop, handle verification and clicking
    if found and not stop_event.is_set():
        # Verification delay workflow
        if verify_delay > 0:
            logger(f"⏳ Verification delay: waiting {verify_delay}ms for user input...")
            responsive_sleep(verify_delay / 1000.0)
            
            if not stop_event.is_set():
                logger(f"🔍 Re-verifying image '{text}' after delay...")
                # Re-scan to verify target still exists
                img_bgr = screenshot_region(scan_region)
                if img_bgr is not None:
                    re_result = match_templates_any(
                        img_bgr,
                        cand,
                        threshold=float(image_threshold),
                        use_gray=True,
                        scales=image_scales,
                        color_verify=bool(image_color_verify),
                        color_tolerance_hsv=(
                            int(image_color_tolerance_hsv[0]),
                            int(image_color_tolerance_hsv[1]),
                            int(image_color_tolerance_hsv[2]),
                        ),
                    )
                    
                    if not re_result:
                        logger(f"⚠️ Re-verification failed: image '{text}' no longer found")
                        found = False
                    else:
                        logger(f"✅ Re-verification successful: image '{text}' still present")
                        # Update click coordinates from re-verification
                        bx, by, bw, bh = re_result['bbox']
                        click_x = scan_region[0] + bx + bw // 2
                        click_y = scan_region[1] + by + bh // 2
                        click_x += offset.get("right", 0) - offset.get("left", 0)
                        click_y += offset.get("down", 0) - offset.get("up", 0)
        
        # Perform click if still found after verification
        if found and not stop_event.is_set():
            click_delay = step.get("click_delay", 100)
            wait_for_click = step.get("wait_for_click", 1.0)
            number_of_clicks = step.get("number_of_clicks", 1)
            click_at_position(click_x, click_y, action, click_delay, wait_for_click, number_of_clicks)
            
            # Wait before next step
            if wait_time > 0:
                logger(f"⏳ Waiting {wait_time}s...")
                responsive_sleep(wait_time)
    
    return found

class AutomationEngine:
    """Main automation engine class"""
    
    def __init__(self):
        self.stop_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None
        self.is_running = False
    
    def start_sequence(self, steps: List[Step], config: Dict, logger: Callable[[str], None]):
        """Start automation sequence in background thread"""
        if self.is_running:
            logger("⚠️ Automation already running")
            return False
        
        self.stop_event.clear()
        self.is_running = True
        
        # Extract config
        region = config.get("region")
        lang = config.get("language", "vie+eng")
        wait_each = 3.0  # Default wait time between steps
        retry_interval = config.get("retry_interval", 0.1)  # Reduced from 0.25 for faster retries
        match_type = config.get("match_type", "exact")
        repeat = config.get("repeat", False)
        repeat_interval_ms = config.get("repeat_interval_ms", 1)  # Default 1ms
        # Support either explicit boolean or a color label
        only_yellow = bool(config.get("only_yellow", False)) or (str(config.get("color_filter", "")).lower() == "yellow")
        granularity = str(config.get("granularity", "line")).lower()
        if granularity not in ("line", "word", "char"):
            granularity = "line"
        timeout_seconds = float(config.get("timeout_seconds", 1.0))
        # Letters-only and PSM
        letters_only = bool(config.get("letters_only", False))
        psm_raw = config.get("psm", None)
        psm: Optional[int] = None
        if psm_raw is not None:
            try:
                psm = int(psm_raw)
            except (TypeError, ValueError):
                psm = None
        # Image matching config
        image_mode = bool(config.get("use_image_mode", False))
        image_folder = str(config.get("image_folder", ""))
        try:
            image_threshold = float(config.get("image_threshold", 0.88))
        except (TypeError, ValueError):
            image_threshold = 0.88
        # Scales may come as list or string
        scales_raw = config.get("image_scales", [1.0])
        image_scales: List[float] = []
        if isinstance(scales_raw, str):
            for p in scales_raw.split(','):
                try:
                    val = float(p.strip())
                    if val > 0:
                        image_scales.append(val)
                except (TypeError, ValueError):
                    pass
        elif isinstance(scales_raw, (list, tuple)):
            for v in scales_raw:
                try:
                    val = float(v)
                    if val > 0:
                        image_scales.append(val)
                except (TypeError, ValueError):
                    pass
        if not image_scales:
            image_scales = [1.0]
        image_color_verify = bool(config.get("image_color_verify", True))
        ict = config.get("image_color_tolerance_hsv", [10, 10, 10])
        try:
            image_color_tolerance_hsv: Tuple[int, int, int] = (
                int(ict[0]), int(ict[1]), int(ict[2])
            )
        except (TypeError, ValueError, IndexError):
            image_color_tolerance_hsv = (10, 10, 10)
        
        def worker():
            try:
                if repeat:
                    logger("🔄 Starting repeat mode...")
                    while not self.stop_event.is_set():
                        if image_mode:
                            click_image_sequence(
                                steps,
                                region,
                                wait_each,
                                retry_interval,
                                logger,
                                self.stop_event,
                                image_folder,
                                image_threshold,
                                image_scales,
                                image_color_verify,
                                image_color_tolerance_hsv,
                                timeout_seconds,
                            )
                        else:
                            click_text_sequence(
                                steps,
                                region,
                                lang,
                                wait_each,
                                retry_interval,
                                logger,
                                self.stop_event,
                                match_type,
                                only_yellow,
                                granularity,
                                timeout_seconds,
                                letters_only,
                                psm,
                            )
                        if not self.stop_event.is_set():
                            logger("🔄 Repeating sequence...")
                            time.sleep(repeat_interval_ms / 1000.0)
                else:
                    if image_mode:
                        click_image_sequence(
                            steps,
                            region,
                            wait_each,
                            retry_interval,
                            logger,
                            self.stop_event,
                            image_folder,
                            image_threshold,
                            image_scales,
                            image_color_verify,
                            image_color_tolerance_hsv,
                            timeout_seconds,
                        )
                    else:
                        click_text_sequence(
                            steps,
                            region,
                            lang,
                            wait_each,
                            retry_interval,
                            logger,
                            self.stop_event,
                            match_type,
                            only_yellow,
                            granularity,
                            timeout_seconds,
                            letters_only,
                            psm,
                        )
            finally:
                self.is_running = False
        
        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()
        return True
    
    def start_optimized_sequence(self, steps: List[Step], config: Dict, logger: Callable[[str], None]):
        """Start optimized automation sequence with single-pass scanning in background thread"""
        if self.is_running:
            logger("⚠️ Automation already running")
            return False
        
        self.stop_event.clear()
        self.is_running = True
        
        # Extract config
        region = config.get("region")
        lang = config.get("language", "vie+eng")
        match_type = config.get("match_type", "exact")
        repeat = config.get("repeat", False)
        repeat_interval_ms = config.get("repeat_interval_ms", 1)  # Default 1ms
        only_yellow = bool(config.get("only_yellow", False)) or (str(config.get("color_filter", "")).lower() == "yellow")
        granularity = str(config.get("granularity", "line")).lower()
        if granularity not in ("line", "word", "char"):
            granularity = "line"
        timeout_seconds = float(config.get("timeout_seconds", 5.0))
        letters_only = bool(config.get("letters_only", False))
        psm_raw = config.get("psm", None)
        psm: Optional[int] = None
        if psm_raw is not None:
            try:
                psm = int(psm_raw)
            except (TypeError, ValueError):
                psm = None
        
        # Image matching config
        image_folder = str(config.get("image_folder", ""))
        try:
            image_threshold = float(config.get("image_threshold", 0.88))
        except (TypeError, ValueError):
            image_threshold = 0.88
        
        # Scales may come as list or string
        scales_raw = config.get("image_scales", [1.0])
        image_scales: List[float] = []
        if isinstance(scales_raw, str):
            for p in scales_raw.split(','):
                try:
                    val = float(p.strip())
                    if val > 0:
                        image_scales.append(val)
                except (TypeError, ValueError):
                    pass
        elif isinstance(scales_raw, (list, tuple)):
            for v in scales_raw:
                try:
                    val = float(v)
                    if val > 0:
                        image_scales.append(val)
                except (TypeError, ValueError):
                    pass
        if not image_scales:
            image_scales = [1.0]
        
        image_color_verify = bool(config.get("image_color_verify", True))
        ict = config.get("image_color_tolerance_hsv", [10, 10, 10])
        try:
            image_color_tolerance_hsv: Tuple[int, int, int] = (
                int(ict[0]), int(ict[1]), int(ict[2])
            )
        except (TypeError, ValueError, IndexError):
            image_color_tolerance_hsv = (10, 10, 10)
        
        # Additional config
        scan_mode = config.get("scan_mode", "Image and Text")
        enable_logging = bool(config.get("enable_logging", True))
        
        def worker():
            try:
                if repeat:
                    logger("🔄 Starting repeat mode...")
                    while not self.stop_event.is_set():
                        click_optimized_sequence(
                            steps,
                            region,
                            lang,
                            logger,
                            self.stop_event,
                            match_type,
                            only_yellow,
                            granularity,
                            timeout_seconds,
                            letters_only,
                            psm,
                            image_folder,
                            image_threshold,
                            image_scales,
                            image_color_verify,
                            image_color_tolerance_hsv,
                            scan_mode,
                            enable_logging,
                        )
                        if not self.stop_event.is_set():
                            logger("🔄 Repeating sequence...")
                            time.sleep(repeat_interval_ms / 1000.0)
                else:
                    click_optimized_sequence(
                        steps,
                        region,
                        lang,
                        logger,
                        self.stop_event,
                        match_type,
                        only_yellow,
                        granularity,
                        timeout_seconds,
                        letters_only,
                        psm,
                        image_folder,
                        image_threshold,
                        image_scales,
                        image_color_verify,
                        image_color_tolerance_hsv,
                        scan_mode,
                        enable_logging,
                    )
            finally:
                self.is_running = False
        
        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()
        return True
    
    def stop_sequence(self):
        """Stop automation sequence"""
        if self.is_running:
            self.stop_event.set()
            if self.worker_thread:
                self.worker_thread.join(timeout=2)
            self.is_running = False
            return True
        return False
