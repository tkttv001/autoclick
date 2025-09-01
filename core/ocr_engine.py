"""
OCR Engine - Core image analysis and text detection functionality
"""
import cv2
import numpy as np
import pytesseract
from typing import List, Dict, Tuple, Optional, Union
import pyautogui as pg
from PIL import Image
import re
import unicodedata
import os

# OCR Configuration
TESS_CONFIG = "--oem 3 --psm 6"  # Default config
TESS_CONFIG_SENTENCES = "--oem 3 --psm 3"  # Better for sentences/paragraphs
TESS_CONFIG_BLOCKS = "--oem 3 --psm 1"  # Better for text blocks
OCR_LANG_DEFAULT = "vie+eng"

def _build_tess_config(psm: Optional[int] = None, letters_only: bool = False) -> str:
    """Build a Tesseract config string with optional PSM and digit blacklist.
    If psm is None, fall back to the default TESS_CONFIG.
    If letters_only is True, blacklist digits to bias OCR away from numbers.
    """
    base = TESS_CONFIG if psm is None else f"--oem 3 --psm {int(psm)}"
    if letters_only:
        # Blacklist digits; keep punctuation/space so Tesseract can still segment words/lines
        base += " -c tessedit_char_blacklist=0123456789"
    return base

def screenshot_region(region: Tuple[int, int, int, int]) -> np.ndarray:
    """Take screenshot of specified region and return as BGR numpy array"""
    x, y, w, h = region
    screenshot = pg.screenshot(region=(x, y, w, h))
    img_rgb = np.array(screenshot)
    img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
    return img_bgr

def ocr_get_lines(img_bgr: np.ndarray, lang: str = OCR_LANG_DEFAULT, 
                  tess_config: str = TESS_CONFIG,
                  granularity: str = "line",
                  strict_config: bool = False,
                  timeout: Optional[float] = None) -> List[Dict]:
    """
    Perform OCR on image and return list of detected text lines with bounding boxes
    Uses multiple detection methods to capture more text
    
    Returns:
        List of dicts with keys: 'text', 'bbox' (x, y, w, h), 'confidence'
    """
    try:
        # Convert BGR to RGB for Tesseract
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(img_rgb)
        
        # Try multiple OCR approaches to capture more text
        all_results = []
        
        # Method 1: Line/word detection (depending on granularity) - optimized timeout
        try:
            fast_timeout = min(1.0, timeout) if timeout else 1.0
            data1 = pytesseract.image_to_data(pil_img, lang=lang, config=tess_config, output_type=pytesseract.Output.DICT, timeout=fast_timeout)
            results1 = _extract_text_from_data(data1, min_confidence=25, granularity=granularity)
            all_results.extend(results1)
        except Exception:
            pass
        
        # Method 2: Sentence/paragraph detection
        # Skip sentence-level detection for faster scanning unless specifically needed
        # Only add sentence-level if we're grouping lines and not forcing strict config
        if granularity == "line" and not strict_config and len(all_results) < 5:  # Only if first method found few results
            try:
                fast_timeout = min(0.8, timeout) if timeout else 0.8
                data2 = pytesseract.image_to_data(pil_img, lang=lang, config=TESS_CONFIG_SENTENCES, output_type=pytesseract.Output.DICT, timeout=fast_timeout)
                results2 = _extract_text_from_data(data2, min_confidence=20, granularity=granularity)
                all_results.extend(results2)
            except Exception:
                pass
        
        # Skip block detection for faster scanning unless needed
        # Method 3: Block detection for larger text areas - only if previous methods found few results
        if granularity == "line" and not strict_config and len(all_results) < 3:
            try:
                fast_timeout = min(0.6, timeout) if timeout else 0.6
                data3 = pytesseract.image_to_data(pil_img, lang=lang, config=TESS_CONFIG_BLOCKS, output_type=pytesseract.Output.DICT, timeout=fast_timeout)
                results3 = _extract_text_from_data(data3, min_confidence=15, granularity=granularity)
                all_results.extend(results3)
            except Exception:
                pass
        
        # Method 4: Simple string extraction (fallback)
        if granularity == "line":
            try:
                simple_text = pytesseract.image_to_string(pil_img, lang=lang, config=tess_config, timeout=timeout)
                if simple_text.strip():
                    # Create a single result for the entire text
                    h, w = img_rgb.shape[:2]
                    simple_result = {
                        'text': simple_text.strip(),
                        'bbox': (0, 0, w, h),
                        'confidence': 50  # Default confidence
                    }
                    all_results.append(simple_result)
            except Exception:
                pass
        
        # Remove duplicates and merge overlapping results
        final_results = _merge_and_deduplicate_results(all_results)
        
        return final_results
        
    except Exception as e:
        print(f"OCR Error: {e}")
        return []

def _extract_text_from_data(data: dict, min_confidence: int = 30, granularity: str = "line") -> List[Dict]:
    """Extract text from Tesseract image_to_data output.
    - granularity='word': return individual words.
    - granularity='line': group words by line and merge.
    """
    results: List[Dict] = []
    n_boxes = len(data.get('level', []))
    if n_boxes == 0:
        return results
    
    if granularity == "word":
        # Return word-level boxes directly
        for i in range(n_boxes):
            level = data['level'][i]
            conf_raw = data['conf'][i]
            confidence = int(conf_raw) if isinstance(conf_raw, (int, str)) and str(conf_raw).isdigit() else 0
            text = str(data['text'][i]).strip()
            if level == 5 and confidence >= (min_confidence - 10) and text:
                x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
                results.append({'text': text, 'bbox': (x, y, w, h), 'confidence': confidence})
        return results
    
    # Group words into lines for 'line' granularity
    line_groups: Dict[Tuple[int, int, int], Dict[str, List]] = {}
    for i in range(n_boxes):
        level = data['level'][i]
        conf_raw = data['conf'][i]
        confidence = int(conf_raw) if isinstance(conf_raw, (int, str)) and str(conf_raw).isdigit() else 0
        text = str(data['text'][i]).strip()
        if level != 5 or confidence < (min_confidence - 10) or not text:
            continue
        x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
        key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
        group = line_groups.setdefault(key, {'texts': [], 'boxes': [], 'confidences': []})
        group['texts'].append(text)
        group['boxes'].append((x, y, w, h))
        group['confidences'].append(confidence)
    
    for _, group in line_groups.items():
        if not group['texts']:
            continue
        combined = list(zip(group['texts'], group['boxes'], group['confidences']))
        combined.sort(key=lambda item: item[1][0])  # sort by x
        texts = [t for t, _, _ in combined]
        boxes = [b for _, b, _ in combined]
        confs = [c for _, _, c in combined]
        combined_text = ' '.join(texts).strip()
        if len(combined_text) < 1:
            continue
        min_x = min(b[0] for b in boxes)
        min_y = min(b[1] for b in boxes)
        max_x = max(b[0] + b[2] for b in boxes)
        max_y = max(b[1] + b[3] for b in boxes)
        avg_conf = sum(confs) // len(confs) if confs else 0
        results.append({'text': combined_text, 'bbox': (min_x, min_y, max_x - min_x, max_y - min_y), 'confidence': avg_conf})
    
    return results

def _ocr_get_chars_from_pil(pil_img: Image, img_w: int, img_h: int, lang: str, config: str = TESS_CONFIG, timeout: Optional[float] = None) -> List[Dict]:
    """Use Tesseract image_to_boxes to return character-level boxes.
    Coordinates from image_to_boxes have origin at bottom-left; convert to top-left.
    """
    results: List[Dict] = []
    try:
        boxes_str = pytesseract.image_to_boxes(pil_img, lang=lang, config=config, timeout=timeout)
        if not boxes_str:
            return results
        for line in boxes_str.strip().splitlines():
            parts = line.strip().split(" ")
            if len(parts) < 6:
                continue
            ch = parts[0]
            try:
                x0, y0, x1, y1 = map(int, parts[1:5])
            except ValueError:
                continue
            # Convert bottom-left origin to top-left origin
            x = x0
            y = img_h - y1
            w = max(0, x1 - x0)
            h = max(0, y1 - y0)
            if w <= 0 or h <= 0:
                continue
            results.append({
                'text': ch,
                'bbox': (x, y, w, h),
                'confidence': 70  # image_to_boxes has no confidence; use default
            })
    except Exception:
        pass
    return results

def group_chars_by_axis(chars: List[Dict], axis: str = "y", tolerance: int = 3, letters_only: bool = True) -> List[List[Dict]]:
    """Group character-level OCR results by approximate alignment along an axis.
    - axis='y': group into horizontal rows (same Y ~ same line)
    - axis='x': group into vertical columns (same X ~ same column)
    - tolerance: max pixel difference along the chosen axis to be in the same group
    - letters_only: if True, drop any character that is not alphabetic (removes digits/symbols)

    Returns a list of groups, where each group is a list of char dicts [{'text','bbox','confidence'}]
    sorted left-to-right (for rows) or top-to-bottom (for columns).
    """
    if not chars:
        return []

    axis = str(axis).lower()
    axis_idx = 1 if axis == "y" else 0  # index 1 for Y (rows), 0 for X (columns)
    perp_idx = 0 if axis == "y" else 1

    # Filter invalid and non-letter chars if requested, and precompute centers
    filtered: List[Dict] = []
    for r in chars:
        try:
            t = str(r.get('text', '')).strip()
            if not t:
                continue
            if letters_only and not all(ch.isalpha() for ch in t):
                continue
            x, y, w, h = r.get('bbox', (0, 0, 0, 0))
            if w <= 0 or h <= 0:
                continue
            cx = int(x + w / 2)
            cy = int(y + h / 2)
            r2 = dict(r)
            r2['_center'] = (cx, cy)
            filtered.append(r2)
        except Exception:
            continue

    if not filtered:
        return []

    # Sort by the primary axis center
    filtered.sort(key=lambda r: r['_center'][axis_idx])

    groups: List[List[Dict]] = []
    last_key: Optional[int] = None
    for r in filtered:
        key = r['_center'][axis_idx]
        if not groups:
            groups.append([r])
            last_key = key
        else:
            if abs(key - (last_key if last_key is not None else key)) <= int(tolerance):
                groups[-1].append(r)
            else:
                # finalize previous group ordering along perpendicular axis
                groups[-1].sort(key=lambda rr: rr['_center'][perp_idx])
                groups.append([r])
                last_key = key

    # Finalize last group ordering
    if groups:
        groups[-1].sort(key=lambda rr: rr['_center'][perp_idx])

    # Remove helper keys before returning
    cleaned: List[List[Dict]] = []
    for g in groups:
        cleaned_group = []
        for r in g:
            r_clean = {k: v for (k, v) in r.items() if k != '_center'}
            cleaned_group.append(r_clean)
        cleaned.append(cleaned_group)

    return cleaned

def group_results_by_y(results: List[Dict], tolerance: int = 0, use_center: bool = True) -> Dict[int, List[Dict]]:
    """Group OCR result dicts (having 'bbox') by approximate Y coordinate.
    Returns a dict mapping representative Y -> list of result dicts sorted by X.
    - use_center: if True, group using bbox center Y; otherwise use top-left Y.
    - tolerance: maximum pixel difference along Y to be considered the same row.
    """
    if not results:
        return {}

    triples = []  # (cy, cx, result)
    for r in results:
        try:
            x, y, w, h = r.get('bbox', (0, 0, 0, 0))
            if w <= 0 or h <= 0:
                continue
            cy = int(y + h / 2) if use_center else int(y)
            cx = int(x + w / 2)
            triples.append((cy, cx, r))
        except Exception:
            continue

    if not triples:
        return {}

    triples.sort(key=lambda t: t[0])

    groups: Dict[int, List[Dict]] = {}
    current_y: Optional[int] = None
    buf: List[Tuple[int, Dict]] = []
    tol = int(tolerance)

    for cy, cx, r in triples:
        if current_y is None:
            current_y = cy
            buf = [(cx, r)]
        elif abs(cy - current_y) <= tol:
            buf.append((cx, r))
        else:
            buf.sort(key=lambda item: item[0])
            groups[int(current_y)] = [item[1] for item in buf]
            current_y = cy
            buf = [(cx, r)]

    if buf:
        buf.sort(key=lambda item: item[0])
        groups[int(current_y)] = [item[1] for item in buf]

    return groups

def group_coords_by_y(coords: List[Tuple[int, int]], tolerance: int = 0) -> Dict[int, List[Tuple[int, int]]]:
    """Group raw (x, y) coordinate pairs by approximate Y.
    Returns a dict mapping representative Y -> list of (x, y) sorted by X.
    """
    if not coords:
        return {}

    pts = []
    for xy in coords:
        try:
            x, y = xy
            pts.append((int(x), int(y)))
        except Exception:
            continue

    if not pts:
        return {}

    pts.sort(key=lambda p: p[1])  # sort by Y
    groups: Dict[int, List[Tuple[int, int]]] = {}
    current_y: Optional[int] = None
    buf: List[Tuple[int, int]] = []
    tol = int(tolerance)

    for x, y in pts:
        if current_y is None:
            current_y = y
            buf = [(x, y)]
        elif abs(y - current_y) <= tol:
            buf.append((x, y))
        else:
            buf.sort(key=lambda p: p[0])
            groups[int(current_y)] = buf
            current_y = y
            buf = [(x, y)]

    if buf:
        buf.sort(key=lambda p: p[0])
        groups[int(current_y)] = buf

    return groups

def _merge_and_deduplicate_results(results: List[Dict]) -> List[Dict]:
    """Merge overlapping results and remove duplicates"""
    if not results:
        return []
    
    # Sort by confidence (highest first)
    results.sort(key=lambda x: x['confidence'], reverse=True)
    
    merged = []
    
    for result in results:
        text = result['text'].strip().lower()
        
        # Skip very short text (likely noise)
        if len(text) < 2:
            continue
        
        # Check if this text is already captured by a better result
        is_duplicate = False
        for existing in merged:
            existing_text = existing['text'].strip().lower()
            
            # Check if texts are similar or one contains the other
            if (text in existing_text or existing_text in text or 
                _text_similarity(text, existing_text) > 0.8):
                is_duplicate = True
                break
        
        if not is_duplicate:
            merged.append(result)
    
    return merged

def _filter_letters_only(results: List[Dict], granularity: str = "line") -> List[Dict]:
    """Filter OCR results to keep only letters (Unicode alphabetic) and spaces for word/line results.
    - For char granularity: keep only single characters where ch.isalpha() is True.
    - For word/line: remove all non-letter and non-space characters from text; drop if empty.
    """
    filtered: List[Dict] = []
    if not results:
        return filtered
    if granularity == "char":
        for r in results:
            t = str(r.get('text', '')).strip()
            if t and all(ch.isalpha() for ch in t):
                filtered.append(r)
        return filtered
    # word/line
    for r in results:
        t = str(r.get('text', ''))
        # Keep letters and spaces only
        kept = ''.join(ch for ch in t if ch.isalpha() or ch.isspace())
        if kept.strip():
            r2 = dict(r)
            r2['text'] = kept
            filtered.append(r2)
    return filtered

def _text_similarity(text1: str, text2: str) -> float:
    """Calculate similarity between two text strings"""
    if not text1 or not text2:
        return 0.0
    
    # Simple similarity based on common characters
    set1 = set(text1.lower())
    set2 = set(text2.lower())
    
    intersection = len(set1.intersection(set2))
    union = len(set1.union(set2))
    
    return intersection / union if union > 0 else 0.0

def _parse_color_to_bgr(color: Optional[Union[str, Tuple[int, int, int]]]) -> Optional[Tuple[int, int, int]]:
    """Parse a color specification into a BGR tuple.
    - Accepts hex string like '#FFD200' or 'FFD200' (assumed sRGB), or a 3-tuple (assumed RGB).
    - Returns BGR order as used by OpenCV, or None if input is invalid/None.
    """
    if color is None:
        return None
    try:
        if isinstance(color, str):
            s = color.strip()
            if s.startswith('#'):
                s = s[1:]
            if len(s) == 6 and all(ch in '0123456789aAbBcCdDeEfF' for ch in s):
                r = int(s[0:2], 16)
                g = int(s[2:4], 16)
                b = int(s[4:6], 16)
                return (b, g, r)
            return None
        if isinstance(color, (tuple, list)) and len(color) == 3:
            r, g, b = [int(max(0, min(255, int(v)))) for v in color]
            return (b, g, r)
    except Exception:
        return None
    return None

def normalize_vietnamese(text: str) -> str:
    """Return a lowercase, accent/diacritic-free version of Vietnamese text.
    - Maps 'đ'/'Đ' to 'd'/'D'.
    - Removes combining diacritics via NFD decomposition.
    """
    if not isinstance(text, str):
        return ""
    s = text.replace("Đ", "D").replace("đ", "d")
    s = unicodedata.normalize('NFD', s)
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return s.lower()

def find_text_in_lines(lines: List[Dict], target_text: str, match_type: str = "exact") -> Optional[Dict]:
    """
    Find target text in OCR results with improved matching
    
    Args:
        lines: List of OCR line results
        target_text: Text to search for
        match_type: "exact", "contains", or "fuzzy"
    
    Returns:
        Dict with text info if found, None otherwise
    """
    target_norm = normalize_vietnamese(target_text).strip()
    
    # Sort lines by confidence (highest first)
    sorted_lines = sorted(lines, key=lambda x: x['confidence'], reverse=True)
    
    for line in sorted_lines:
        text_norm = normalize_vietnamese(line['text']).strip()
        
        if match_type == "exact":
            if text_norm == target_norm:
                return line
        elif match_type == "contains":
            if (target_norm and target_norm in text_norm) or (text_norm and text_norm in target_norm):
                return line
        elif match_type == "fuzzy":
            # Fuzzy matching using similarity
            similarity = _text_similarity(text_norm, target_norm)
            if similarity > 0.7:  # 70% similarity threshold
                return line
    
    return None

def preprocess_image(img_bgr: np.ndarray, method: str = "adaptive") -> np.ndarray:
    """
    Preprocess image to improve OCR accuracy for Vietnamese game interface text
    """
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    
    if method == "adaptive":
        # Adaptive threshold with larger block size for game text
        processed = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 3)
    elif method == "otsu":
        # OTSU with blur to handle game interface noise
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        _, processed = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    elif method == "morphology":
        # Enhanced morphological operations for game text
        # First enhance contrast
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
        enhanced = clahe.apply(gray)
        
        # Apply morphological operations
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 1))
        processed = cv2.morphologyEx(enhanced, cv2.MORPH_CLOSE, kernel)
        _, processed = cv2.threshold(processed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    elif method == "game_optimized":
        # Special preprocessing for game interfaces with yellow text on dark background
        # Enhance contrast specifically for yellow/bright text
        lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        
        # Enhance L channel (lightness)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
        l = clahe.apply(l)
        
        # Merge back
        enhanced_lab = cv2.merge([l, a, b])
        enhanced_bgr = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
        enhanced_gray = cv2.cvtColor(enhanced_bgr, cv2.COLOR_BGR2GRAY)
        
        # Apply threshold to get white text on black background
        _, processed = cv2.threshold(enhanced_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        # Apply basic enhancement even for "no preprocessing"
        clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8,8))
        processed = clahe.apply(gray)
    
    # Convert back to BGR for consistency
    processed_bgr = cv2.cvtColor(processed, cv2.COLOR_GRAY2BGR)
    
    return processed_bgr

def _yellow_mask(
    img_bgr: np.ndarray,
    target_color: Optional[Union[str, Tuple[int, int, int]]] = None,
    hsv_tolerance: Optional[Union[Tuple[int, int, int], List[int]]] = None,
    min_sv: Tuple[int, int] = (50, 120),
) -> np.ndarray:
    """Return binary mask of yellow-like pixels in BGR image.
    - Default: broad HSV range tuned for game UI (backwards compatible).
    - If target_color is provided (hex or RGB), select pixels "similar" to that color
      using per-channel HSV tolerances (dh, ds, dv). Hue distance is circular on [0,179].
    - min_sv enforces minimum saturation and value to avoid dull/dark backgrounds.
    """
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    # Default yellow mask when no target is provided
    # Updated to narrow window centered around typical game UI yellow (OpenCV HSV):
    # H≈27, S≈149, V≈182 with ±10 tolerance → H:[17,37], S:[139,159], V:[172,192]
    if target_color is None:
        lower = np.array([17, 139, 172], dtype=np.uint8)
        upper = np.array([37, 159, 192], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
    else:
        bgr = _parse_color_to_bgr(target_color)
        if bgr is None:
            # Fallback to default window if parsing failed
            lower = np.array([17, 139, 172], dtype=np.uint8)
            upper = np.array([37, 159, 192], dtype=np.uint8)
            mask = cv2.inRange(hsv, lower, upper)
        else:
            # Convert single BGR color to HSV
            sample = np.uint8([[list(bgr)]])  # shape (1,1,3)
            target_hsv = cv2.cvtColor(sample, cv2.COLOR_BGR2HSV)[0, 0]
            th, ts, tv = int(target_hsv[0]), int(target_hsv[1]), int(target_hsv[2])

            # Tolerances (dh, ds, dv)
            if hsv_tolerance is None:
                # Align with requested narrow window: ±10 on Hue, Saturation, and Value
                dh, ds, dv = (10, 10, 10)
            else:
                try:
                    dh, ds, dv = [int(v) for v in hsv_tolerance]
                except Exception:
                    dh, ds, dv = (10, 10, 10)

            # Compute per-pixel HSV distances
            H = hsv[:, :, 0].astype(np.int16)
            S = hsv[:, :, 1].astype(np.int16)
            V = hsv[:, :, 2].astype(np.int16)

            # Circular hue distance on 0..179
            dH = np.abs(H - th)
            dH = np.minimum(dH, 180 - dH)
            dS = np.abs(S - ts)
            dV = np.abs(V - tv)

            min_s, min_v = int(min_sv[0]), int(min_sv[1])
            cond = (dH <= int(dh)) & (dS <= int(ds)) & (dV <= int(dv)) & (S >= min_s) & (V >= min_v)
            mask = np.where(cond, 255, 0).astype(np.uint8)

    # Optional small cleanup
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    return mask

def filter_lines_by_yellow(
    img_bgr: np.ndarray,
    lines: List[Dict],
    min_ratio: float = 0.08,
    target_color: Optional[Union[str, Tuple[int, int, int]]] = None,
    hsv_tolerance: Optional[Union[Tuple[int, int, int], List[int]]] = None,
    min_sv: Tuple[int, int] = (50, 120),
) -> List[Dict]:
    """Filter OCR results to keep only boxes that contain enough yellow/similar-color pixels.
    Args:
        img_bgr: source image
        lines: OCR results [{'text','bbox','confidence'}]
        min_ratio: minimum ratio of target-colored pixels inside bbox to keep
        target_color: optional hex string (e.g. '#FFD200') or RGB tuple specifying the yellow to match
        hsv_tolerance: (dh, ds, dv) HSV tolerances; if None uses broad yellow range
        min_sv: (min_s, min_v) thresholds to avoid dull/dark matches when using target_color
    """
    if not lines:
        return []
    h, w = img_bgr.shape[:2]
    mask = _yellow_mask(img_bgr, target_color=target_color, hsv_tolerance=hsv_tolerance, min_sv=min_sv)
    kept = []
    for line in lines:
        x, y, bw, bh = line.get('bbox', (0, 0, 0, 0))
        if bw <= 0 or bh <= 0:
            continue
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(w, x + bw)
        y1 = min(h, y + bh)
        if x1 <= x0 or y1 <= y0:
            continue
        roi = mask[y0:y1, x0:x1]
        area = roi.size
        if area == 0:
            continue
        yellow_ratio = float((roi > 0).sum()) / float(area)
        if yellow_ratio >= float(min_ratio):
            kept.append(line)
    return kept

def ocr_get_lines_enhanced(
    img_bgr: np.ndarray,
    lang: str = OCR_LANG_DEFAULT,
    only_yellow: bool = False,
    granularity: str = "line",
    letters_only: bool = False,
    psm: Optional[int] = None,
    timeout: Optional[float] = None,
    yellow_target: Optional[Union[str, Tuple[int, int, int]]] = None,
    yellow_tolerance_hsv: Optional[Union[Tuple[int, int, int], List[int]]] = None,
    yellow_min_ratio: Optional[float] = None,
    yellow_min_sv: Tuple[int, int] = (50, 120),
) -> List[Dict]:
    """
    Enhanced OCR with preprocessing optimized for Vietnamese game interface text
    Optionally filter results to only yellow-colored text regions.
    """
    all_results = []
    
    # Try different preprocessing methods optimized for game interfaces
    preprocessing_methods = ["game_optimized", "adaptive", "otsu", "morphology", None]
    
    for method in preprocessing_methods:
        try:
            if method:
                processed_img = preprocess_image(img_bgr, method)
            else:
                processed_img = img_bgr  # No preprocessing
            
            # Build config for this run
            config = _build_tess_config(psm=psm, letters_only=letters_only)
            # Get OCR results with selected granularity
            if granularity == "char":
                # Convert to PIL for image_to_boxes
                img_rgb = cv2.cvtColor(processed_img, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(img_rgb)
                h, w = processed_img.shape[:2]
                char_results = _ocr_get_chars_from_pil(pil_img, w, h, lang, config, timeout=timeout)
                all_results.extend(char_results)
            else:
                results = ocr_get_lines(processed_img, lang, config, granularity=granularity, strict_config=(psm is not None), timeout=timeout)
                all_results.extend(results)
            
            # Also try with sentence-optimized config when not forcing a specific PSM
            if method == "game_optimized" and granularity == "line" and psm is None:
                sentence_results = ocr_get_lines(processed_img, lang, TESS_CONFIG_SENTENCES, granularity=granularity, strict_config=False, timeout=timeout)
                all_results.extend(sentence_results)
            
        except Exception as e:
            print(f"Error with preprocessing method {method}: {e}")
            continue
    
    # Merge and deduplicate all results
    final_results = _merge_and_deduplicate_results(all_results) if granularity == "line" else all_results
    
    # Optional color filter: only keep yellow-like (or target-similar) text
    if only_yellow:
        min_ratio = 0.08 if yellow_min_ratio is None else float(yellow_min_ratio)
        final_results = filter_lines_by_yellow(
            img_bgr,
            final_results,
            min_ratio=min_ratio,
            target_color=yellow_target,
            hsv_tolerance=yellow_tolerance_hsv,
            min_sv=yellow_min_sv,
        )
    
    # Optional letters-only filter: keep only alphabetic characters (and spaces for words/lines)
    if letters_only:
        final_results = _filter_letters_only(final_results, granularity)
    
    # Sort by confidence and return top results
    final_results.sort(key=lambda x: x['confidence'], reverse=True)
    
    return final_results

def _mean_hsv(img_bgr: np.ndarray) -> Tuple[int, int, int]:
    """Compute mean HSV of a BGR image, returning integer HSV averages."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    mean_vals = hsv.mean(axis=(0, 1))
    return int(mean_vals[0]), int(mean_vals[1]), int(mean_vals[2])

def load_image_templates(
    folder: str,
    as_gray: bool = True,
    max_dim: Optional[int] = None,
) -> List[Dict]:
    """Load image templates from a folder.
    Returns a list of dicts: {'name','bgr','gray','w','h'}
    - as_gray: also compute and store grayscale version for fast matching
    - max_dim: if provided, downscale templates so max(width,height) <= max_dim
    """
    try:
        templates: List[Dict] = []
        if not folder or not os.path.isdir(folder):
            return templates
        exts = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
        for fname in os.listdir(folder):
            fpath = os.path.join(folder, fname)
            if not os.path.isfile(fpath):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext not in exts:
                continue
            img_bgr = cv2.imread(fpath, cv2.IMREAD_COLOR)
            if img_bgr is None:
                continue
            h, w = img_bgr.shape[:2]
            if max_dim and max(h, w) > int(max_dim):
                scale = float(max_dim) / float(max(h, w))
                new_w = max(1, int(w * scale))
                new_h = max(1, int(h * scale))
                img_bgr = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
                h, w = img_bgr.shape[:2]
            img_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if as_gray else None
            templates.append({
                'name': fname,
                'bgr': img_bgr,
                'gray': img_gray,
                'w': w,
                'h': h,
            })
        return templates
    except Exception:
        return []

def match_templates_any(
    img_bgr: np.ndarray,
    templates: List[Dict],
    threshold: float = 0.85,
    use_gray: bool = True,
    scales: Optional[List[float]] = None,
    color_verify: bool = False,
    color_tolerance_hsv: Tuple[int, int, int] = (10, 10, 10),
) -> Optional[Dict]:
    """Find the best match of ANY template in the given image using cv2.matchTemplate.
    Returns dict {'template','bbox','score'} in local coordinates, or None.
    - use_gray: convert both src and template to gray before matching (robust + fast)
    - scales: list of scale factors for templates (e.g., [0.9,1.0,1.1])
    - color_verify: if True, also verify mean HSV similarity between matched ROI and template
    - color_tolerance_hsv: (dh, ds, dv) tolerance for HSV mean difference (hue is circular)
    """
    try:
        if not isinstance(templates, list) or not templates:
            return None
        src_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if use_gray else None
        scales = scales or [1.0]
        best = None
        best_score = -1.0

        # Helper hue distance
        def _hue_dist(a: int, b: int) -> int:
            d = abs(int(a) - int(b))
            return min(d, 180 - d)

        for t in templates:
            base_gray = t.get('gray') if use_gray else None
            base_bgr = t.get('bgr')
            if base_bgr is None:
                continue
            for s in scales:
                try:
                    s = float(s)
                except Exception:
                    s = 1.0
                if s <= 0:
                    continue
                # Prepare template at this scale
                if s != 1.0:
                    tw = max(1, int(base_bgr.shape[1] * s))
                    th = max(1, int(base_bgr.shape[0] * s))
                    templ_bgr = cv2.resize(base_bgr, (tw, th), interpolation=cv2.INTER_AREA)
                    templ = cv2.cvtColor(templ_bgr, cv2.COLOR_BGR2GRAY) if use_gray else templ_bgr
                else:
                    templ_bgr = base_bgr
                    templ = base_gray if use_gray else base_bgr
                if templ is None:
                    continue

                # Ensure source is large enough
                ih, iw = (src_gray.shape[:2] if use_gray else img_bgr.shape[:2])
                thh, tww = templ.shape[:2]
                if ih < thh or iw < tww or thh <= 0 or tww <= 0:
                    continue

                # Perform normalized correlation matching
                res = cv2.matchTemplate(src_gray if use_gray else img_bgr, templ, cv2.TM_CCOEFF_NORMED)
                min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
                score = float(max_val)
                if score < float(threshold):
                    continue

                x, y = max_loc
                w, h = int(tww), int(thh)

                # Optional color verification via mean HSV similarity
                if color_verify:
                    roi = img_bgr[y:y+h, x:x+w]
                    if roi.size == 0:
                        continue
                    th_, ts_, tv_ = _mean_hsv(templ_bgr)
                    rh_, rs_, rv_ = _mean_hsv(roi)
                    dh, ds, dv = [int(v) for v in color_tolerance_hsv]
                    if not (_hue_dist(th_, rh_) <= dh and abs(int(ts_) - int(rs_)) <= ds and abs(int(tv_) - int(rv_)) <= dv):
                        continue

                if score > best_score:
                    best_score = score
                    best = {
                        'template': str(t.get('name', 'unknown')),
                        'bbox': (int(x), int(y), int(w), int(h)),
                        'score': best_score,
                    }
        return best
    except Exception:
        return None

def match_templates_all(
    img_bgr: np.ndarray,
    templates: List[Dict],
    threshold: float = 0.85,
    use_gray: bool = True,
    scales: Optional[List[float]] = None,
    color_verify: bool = False,
    color_tolerance_hsv: Tuple[int, int, int] = (10, 10, 10),
) -> List[Dict]:
    """Find ALL matches of templates in the given image above threshold.
    Returns list of dicts [{'template','bbox','score'}, ...] in local coordinates.
    Similar to match_templates_any but returns all matches instead of just the best one.
    """
    try:
        if not isinstance(templates, list) or not templates:
            return []
        src_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if use_gray else None
        scales = scales or [1.0]
        all_matches = []

        # Helper hue distance
        def _hue_dist(a: int, b: int) -> int:
            d = abs(int(a) - int(b))
            return min(d, 180 - d)

        for t in templates:
            base_gray = t.get('gray') if use_gray else None
            base_bgr = t.get('bgr')
            if base_bgr is None:
                continue
            for s in scales:
                try:
                    s = float(s)
                except Exception:
                    s = 1.0
                if s <= 0:
                    continue
                # Prepare template at this scale
                if s != 1.0:
                    tw = max(1, int(base_bgr.shape[1] * s))
                    th = max(1, int(base_bgr.shape[0] * s))
                    templ_bgr = cv2.resize(base_bgr, (tw, th), interpolation=cv2.INTER_AREA)
                    templ = cv2.cvtColor(templ_bgr, cv2.COLOR_BGR2GRAY) if use_gray else templ_bgr
                else:
                    templ_bgr = base_bgr
                    templ = base_gray if use_gray else base_bgr
                if templ is None:
                    continue

                # Ensure source is large enough
                ih, iw = (src_gray.shape[:2] if use_gray else img_bgr.shape[:2])
                thh, tww = templ.shape[:2]
                if ih < thh or iw < tww or thh <= 0 or tww <= 0:
                    continue

                # Perform normalized correlation matching
                res = cv2.matchTemplate(src_gray if use_gray else img_bgr, templ, cv2.TM_CCOEFF_NORMED)
                
                # Find all locations above threshold using non-maximum suppression
                locations = np.where(res >= float(threshold))
                for pt in zip(*locations[::-1]):  # Switch x,y coordinates
                    x, y = pt
                    w, h = int(tww), int(thh)
                    score = float(res[y, x])

                    # Optional color verification via mean HSV similarity
                    if color_verify:
                        roi = img_bgr[y:y+h, x:x+w]
                        if roi.size == 0:
                            continue
                        th_, ts_, tv_ = _mean_hsv(templ_bgr)
                        rh_, rs_, rv_ = _mean_hsv(roi)
                        dh, ds, dv = [int(v) for v in color_tolerance_hsv]
                        if not (_hue_dist(th_, rh_) <= dh and abs(int(ts_) - int(rs_)) <= ds and abs(int(tv_) - int(rv_)) <= dv):
                            continue

                    all_matches.append({
                        'template': str(t.get('name', 'unknown')),
                        'bbox': (int(x), int(y), int(w), int(h)),
                        'score': score,
                    })
        
        # Sort by score (highest first) and remove overlapping matches
        all_matches.sort(key=lambda x: x['score'], reverse=True)
        
        # Simple non-maximum suppression to avoid clicking overlapping regions
        filtered_matches = []
        for match in all_matches:
            x1, y1, w1, h1 = match['bbox']
            is_overlapping = False
            
            for existing in filtered_matches:
                x2, y2, w2, h2 = existing['bbox']
                # Check if rectangles overlap significantly (>50% area)
                overlap_x = max(0, min(x1 + w1, x2 + w2) - max(x1, x2))
                overlap_y = max(0, min(y1 + h1, y2 + h2) - max(y1, y2))
                overlap_area = overlap_x * overlap_y
                area1 = w1 * h1
                area2 = w2 * h2
                if overlap_area > 0.5 * min(area1, area2):
                    is_overlapping = True
                    break
            
            if not is_overlapping:
                filtered_matches.append(match)
        
        return filtered_matches
    except Exception:
        return []

def download_vietnamese_traineddata(tesseract_path: str) -> bool:
    """Download Vietnamese traineddata file if missing"""
    import os
    import requests
    
    try:
        # Find tessdata directory
        tessdata_path = os.path.join(os.path.dirname(tesseract_path), "tessdata")
        if not os.path.exists(tessdata_path):
            print(f"❌ Không tìm thấy thư mục tessdata: {tessdata_path}")
            return False
        
        vie_file = os.path.join(tessdata_path, "vie.traineddata")
        if os.path.exists(vie_file):
            print("✅ vie.traineddata đã tồn tại")
            return True
        
        print("⬇️ Đang tải vie.traineddata...")
        url = "https://github.com/tesseract-ocr/tessdata/raw/main/vie.traineddata"
        
        response = requests.get(url, stream=True)
        response.raise_for_status()
        
        with open(vie_file, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        print("✅ Đã tải thành công vie.traineddata")
        return True
        
    except Exception as e:
        print(f"❌ Lỗi tải vie.traineddata: {e}")
        return False
