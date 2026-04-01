"""Detect match segments and read scores from the FRC livestream overlay.

The FRC overlay banner occupies the top ~13% of the frame with two rows:
  Row 1: Team numbers, alliance labels, and center indicator area
  Row 2: Score details, total scores, and countdown timer

The center indicator area (row 1) shows:
  - Nothing (pure white): pre-match or brief gap during transitions
  - Robot head icon: auto period
  - "X / 6" text: teleop/endgame segments (1/6=transition, 2/6=teleop1, ..., 6/6=endgame)
"""
from __future__ import annotations

import re
from collections import Counter

import cv2
import numpy as np
import pytesseract

# Region definitions as (x1_frac, x2_frac, y1_frac, y2_frac) of frame dimensions.
# Tuned for ~1280x716 FRC livestream overlay.

# Narrow center for dark-pixel detection (icon vs empty)
INDICATOR_NARROW = (0.465, 0.535, 0.080, 0.120)
# Tighter indicator for OCR — excludes left blue bar edge that confuses Tesseract
INDICATOR_OCR = (0.45, 0.535, 0.080, 0.120)
# Blue total score (white text on blue bg)
BLUE_SCORE_REGION = (0.32, 0.40, 0.138, 0.190)
# Red total score (white text on red bg)
RED_SCORE_REGION = (0.59, 0.67, 0.138, 0.190)

SEGMENT_MAP = {
    1: "transition",
    2: "teleop1",
    3: "teleop2",
    4: "teleop3",
    5: "teleop4",
    6: "endgame",
}


def _crop(frame: np.ndarray, region: tuple[float, float, float, float]) -> np.ndarray:
    h, w = frame.shape[:2]
    x1f, x2f, y1f, y2f = region
    return frame[int(h * y1f):int(h * y2f), int(w * x1f):int(w * x2f)]


def _indicator_dark_pct(frame: np.ndarray) -> float:
    """Fraction of dark pixels in the narrow center indicator region."""
    crop = _crop(frame, INDICATOR_NARROW)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return np.sum(gray < 100) / gray.size


def _read_segment_number(frame: np.ndarray) -> int | None:
    """OCR the "X / 6" text. Returns X (1-6) or None."""
    crop = _crop(frame, INDICATOR_OCR)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 80, 255, cv2.THRESH_BINARY_INV)
    padded = cv2.copyMakeBorder(thresh, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=0)
    scaled = cv2.resize(padded, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    text = pytesseract.image_to_string(scaled, config="--psm 7").strip()
    # Try exact match first
    m = re.search(r"(\d)\s*[/|]\s*6", text)
    if m:
        d = int(m.group(1))
        if 1 <= d <= 6:
            return d
    # Tolerant: digit followed by anything then 6
    m = re.search(r"(\d).{0,3}6", text)
    if m:
        d = int(m.group(1))
        if 1 <= d <= 6:
            return d
    return None


def _read_score(frame: np.ndarray, region: tuple[float, float, float, float]) -> int | None:
    """OCR a score value (white digits on colored background)."""
    crop = _crop(frame, region)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY)
    padded = cv2.copyMakeBorder(thresh, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=0)
    scaled = cv2.resize(padded, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    text = pytesseract.image_to_string(
        scaled, config="--psm 7 -c tessedit_char_whitelist=0123456789"
    ).strip()
    try:
        return int(text)
    except ValueError:
        return None


def detect_segment(frame: np.ndarray) -> str:
    """Detect the current match segment from a single frame.

    Returns one of: "pre-match", "auto", "transition", "teleop1", ..., "teleop4", "endgame"
    """
    dark_pct = _indicator_dark_pct(frame)
    has_content = dark_pct > 0.05

    if has_content:
        seg_num = _read_segment_number(frame)
        if seg_num is not None:
            return SEGMENT_MAP.get(seg_num, "auto")
        return "auto"
    return "pre-match"


def read_scores(frame: np.ndarray) -> tuple[int | None, int | None]:
    """Read (blue_score, red_score) from a frame."""
    blue = _read_score(frame, BLUE_SCORE_REGION)
    red = _read_score(frame, RED_SCORE_REGION)
    return blue, red


def auto_detect_segments(
    video_path: str,
    fps: float,
    total_frames: int,
    sample_interval_frames: int = 15,
    progress_callback=None,
) -> tuple[list[tuple[int, str]], dict[int, tuple[int | None, int | None]]]:
    """Scan a video and detect segment boundaries + per-frame scores.

    Parameters
    ----------
    video_path : str
        Path to video file.
    fps : float
        Frames per second.
    total_frames : int
        Total frame count.
    sample_interval_frames : int
        Check every N frames (default 15 ≈ 0.5s at 30fps).
    progress_callback : callable, optional
        Called with (current_frame, total_frames) during processing.

    Returns
    -------
    segment_ranges : list of (start_frame, segment_name)
        Detected segment boundaries, sorted by start_frame.
    frame_scores : dict of {frame_num: (blue_score, red_score)}
        Scores at sampled frames (None where OCR failed).
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return [], {}

    # Phase 1: collect raw detections
    raw: list[tuple[int, str]] = []
    frame_scores: dict[int, tuple[int | None, int | None]] = {}

    for fn in range(0, total_frames, sample_interval_frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES, fn)
        ret, frame = cap.read()
        if not ret:
            continue

        segment = detect_segment(frame)
        raw.append((fn, segment))

        if segment != "pre-match":
            blue, red = read_scores(frame)
            if blue is not None or red is not None:
                frame_scores[fn] = (blue, red)

        if progress_callback:
            progress_callback(fn, total_frames)

    cap.release()

    # Phase 2: smooth detections using a sliding window majority vote
    # This eliminates single-frame OCR noise and flickering
    window = 5  # must be odd
    half = window // 2
    smoothed: list[tuple[int, str]] = []
    for i, (fn, seg) in enumerate(raw):
        start = max(0, i - half)
        end = min(len(raw), i + half + 1)
        votes = [raw[j][1] for j in range(start, end)]
        # Majority vote, but never vote for pre-match if any real segment present
        real_votes = [v for v in votes if v != "pre-match"]
        if real_votes:
            winner = Counter(real_votes).most_common(1)[0][0]
        else:
            winner = "pre-match"
        smoothed.append((fn, winner))

    # Phase 3: extract segment boundaries from smoothed sequence
    segment_ranges: list[tuple[int, str]] = []
    prev: str | None = None
    for fn, seg in smoothed:
        if seg != prev and seg != "pre-match":
            segment_ranges.append((fn, seg))
            prev = seg
        elif seg == "pre-match" and prev is not None:
            # Only reset if we've been in pre-match for a while (end of match)
            # The smoothing window handles brief gaps during transitions
            prev = seg

    # Phase 4: deduplicate consecutive identical segments
    if segment_ranges:
        deduped: list[tuple[int, str]] = [segment_ranges[0]]
        for fn, seg in segment_ranges[1:]:
            if seg != deduped[-1][1]:
                deduped.append((fn, seg))
        segment_ranges = deduped

    # Phase 5: enforce expected ordering — segments should progress monotonically
    # auto → transition → teleop1 → teleop2 → teleop3 → teleop4 → endgame
    EXPECTED_ORDER = ["auto", "transition", "teleop1", "teleop2", "teleop3", "teleop4", "endgame"]
    if segment_ranges:
        ordered: list[tuple[int, str]] = []
        for fn, seg in segment_ranges:
            if seg not in EXPECTED_ORDER:
                continue
            if not ordered:
                ordered.append((fn, seg))
            else:
                prev_idx = EXPECTED_ORDER.index(ordered[-1][1])
                curr_idx = EXPECTED_ORDER.index(seg)
                if curr_idx > prev_idx:
                    ordered.append((fn, seg))
                # else: skip out-of-order detection (noise)
        segment_ranges = ordered

    return segment_ranges, frame_scores
