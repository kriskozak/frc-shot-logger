#!/usr/bin/env python3
"""
FRC Video Analysis Tool

Analyzes FRC competition video to detect ball shots, attribute them to
field zones (approximate robot positions), and log results with timestamps.

Usage:
    python analyze.py <youtube_url_or_video_file> [options]

Examples:
    python analyze.py https://www.youtube.com/watch?v=XXXX
    python analyze.py match_video.mp4
    python analyze.py https://www.youtube.com/watch?v=XXXX --calibrate
    python analyze.py match_video.mp4 --preview
"""

import argparse
import csv
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

import config


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class TrackedBall:
    """A ball being tracked across frames."""
    id: int
    positions: list = field(default_factory=list)  # [(x, y, frame_num), ...]
    shot_detected: bool = False
    last_seen_frame: int = 0


@dataclass
class ShotEvent:
    """A detected shot event."""
    frame_number: int
    timestamp_sec: float
    x: int
    y: int
    zone: str
    velocity: float


# ---------------------------------------------------------------------------
# Video acquisition
# ---------------------------------------------------------------------------

def download_youtube_video(url: str, output_dir: str) -> str:
    """Download a YouTube video using yt-dlp. Returns path to downloaded file."""
    output_template = os.path.join(output_dir, "%(title)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", output_template,
        "--no-playlist",
        "--print", "after_move:filepath",
        url,
    ]
    print(f"Downloading video from: {url}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"yt-dlp error:\n{result.stderr}")
        sys.exit(1)

    # Last non-empty line of stdout is the filepath
    filepath = result.stdout.strip().split("\n")[-1].strip()
    if not os.path.isfile(filepath):
        # Fallback: look for mp4 files in output_dir
        for f in sorted(os.listdir(output_dir), key=lambda x: os.path.getmtime(os.path.join(output_dir, x)), reverse=True):
            if f.endswith(".mp4"):
                filepath = os.path.join(output_dir, f)
                break
    print(f"Video saved to: {filepath}")
    return filepath


def get_video_path(source: str, output_dir: str) -> str:
    """Resolve source to a local video file path."""
    if os.path.isfile(source):
        return source
    if "youtube.com" in source or "youtu.be" in source:
        return download_youtube_video(source, output_dir)
    print(f"Error: '{source}' is not a valid file or YouTube URL.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Ball detection
# ---------------------------------------------------------------------------

def detect_balls(frame: np.ndarray) -> list[tuple[int, int, int]]:
    """Detect balls in a frame using HSV color filtering.

    Returns list of (x, y, radius) for each detected ball.
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(config.BALL_HSV_LOWER), np.array(config.BALL_HSV_UPPER))

    # Morphological cleanup
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    balls = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < config.BALL_MIN_AREA or area > config.BALL_MAX_AREA:
            continue

        perimeter = cv2.arcLength(cnt, True)
        if perimeter == 0:
            continue
        circularity = 4 * np.pi * area / (perimeter * perimeter)
        if circularity < config.BALL_MIN_CIRCULARITY:
            continue

        (cx, cy), radius = cv2.minEnclosingCircle(cnt)
        balls.append((int(cx), int(cy), int(radius)))

    return balls


# ---------------------------------------------------------------------------
# Ball tracking
# ---------------------------------------------------------------------------

def match_balls_to_tracks(
    detections: list[tuple[int, int, int]],
    tracks: list[TrackedBall],
    frame_num: int,
    next_id: int,
) -> int:
    """Match current detections to existing tracks using nearest-neighbor.

    Returns updated next_id.
    """
    used_tracks = set()
    used_detections = set()

    # Greedy nearest-neighbor matching
    pairs = []
    for di, (dx, dy, _) in enumerate(detections):
        for ti, track in enumerate(tracks):
            if track.shot_detected:
                continue
            lx, ly, _ = track.positions[-1]
            dist = np.hypot(dx - lx, dy - ly)
            if dist < config.BALL_MAX_TRACK_DISTANCE:
                pairs.append((dist, di, ti))

    pairs.sort()
    for dist, di, ti in pairs:
        if di in used_detections or ti in used_tracks:
            continue
        dx, dy, _ = detections[di]
        tracks[ti].positions.append((dx, dy, frame_num))
        tracks[ti].last_seen_frame = frame_num
        used_tracks.add(ti)
        used_detections.add(di)

    # Create new tracks for unmatched detections
    for di, (dx, dy, dr) in enumerate(detections):
        if di not in used_detections:
            tracks.append(TrackedBall(
                id=next_id,
                positions=[(dx, dy, frame_num)],
                last_seen_frame=frame_num,
            ))
            next_id += 1

    return next_id


# ---------------------------------------------------------------------------
# Shot detection
# ---------------------------------------------------------------------------

def get_zone(x: int, y: int, frame_w: int, frame_h: int) -> str:
    """Determine which field zone a point falls in."""
    rx = x / frame_w
    ry = y / frame_h
    for zone_name, (x1, x2, y1, y2) in config.FIELD_ZONES.items():
        if x1 <= rx < x2 and y1 <= ry < y2:
            return zone_name
    return "Unknown"


def check_for_shots(
    tracks: list[TrackedBall],
    frame_w: int,
    frame_h: int,
    cooldown_map: dict[str, int],
    frame_num: int,
) -> list[ShotEvent]:
    """Check all tracks for shot events (rapid upward ball movement)."""
    shots = []
    for track in tracks:
        if track.shot_detected:
            continue
        if len(track.positions) < config.SHOT_MIN_TRACK_FRAMES:
            continue

        # Look at recent movement
        recent = track.positions[-config.SHOT_MIN_TRACK_FRAMES:]
        # Upward velocity: negative dy means upward in image coords
        dy_total = recent[-1][1] - recent[0][1]
        n_frames = recent[-1][2] - recent[0][2]
        if n_frames == 0:
            continue

        velocity = -dy_total / n_frames  # positive = upward

        if velocity >= config.SHOT_MIN_UPWARD_VELOCITY:
            x, y = recent[0][0], recent[0][1]
            zone = get_zone(x, y, frame_w, frame_h)

            # Check cooldown
            if zone in cooldown_map and (frame_num - cooldown_map[zone]) < config.SHOT_COOLDOWN_FRAMES:
                continue

            cooldown_map[zone] = frame_num
            track.shot_detected = True
            shots.append(ShotEvent(
                frame_number=recent[0][2],
                timestamp_sec=0.0,  # filled in by caller
                x=x, y=y,
                zone=zone,
                velocity=velocity,
            ))

    return shots


# ---------------------------------------------------------------------------
# Calibration mode
# ---------------------------------------------------------------------------

def run_calibration(video_path: str):
    """Interactive HSV calibration tool.

    Opens the video with trackbars to adjust HSV thresholds in real time.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print("Error: cannot open video.")
        return

    cv2.namedWindow("Calibration", cv2.WINDOW_NORMAL)
    cv2.namedWindow("Mask", cv2.WINDOW_NORMAL)

    cv2.createTrackbar("H Low", "Calibration", config.BALL_HSV_LOWER[0], 179, lambda x: None)
    cv2.createTrackbar("S Low", "Calibration", config.BALL_HSV_LOWER[1], 255, lambda x: None)
    cv2.createTrackbar("V Low", "Calibration", config.BALL_HSV_LOWER[2], 255, lambda x: None)
    cv2.createTrackbar("H High", "Calibration", config.BALL_HSV_UPPER[0], 179, lambda x: None)
    cv2.createTrackbar("S High", "Calibration", config.BALL_HSV_UPPER[1], 255, lambda x: None)
    cv2.createTrackbar("V High", "Calibration", config.BALL_HSV_UPPER[2], 255, lambda x: None)
    cv2.createTrackbar("Min Area", "Calibration", config.BALL_MIN_AREA, 20000, lambda x: None)

    paused = False
    print("\nCalibration Controls:")
    print("  SPACE  - pause/resume")
    print("  N      - next frame (when paused)")
    print("  Q/ESC  - quit and print current values")
    print("  S      - skip forward 5 seconds")

    while True:
        if not paused:
            ret, frame = cap.read()
            if not ret:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue

        if config.PROCESSING_WIDTH:
            h, w = frame.shape[:2]
            scale = config.PROCESSING_WIDTH / w
            frame = cv2.resize(frame, (config.PROCESSING_WIDTH, int(h * scale)))

        hl = cv2.getTrackbarPos("H Low", "Calibration")
        sl = cv2.getTrackbarPos("S Low", "Calibration")
        vl = cv2.getTrackbarPos("V Low", "Calibration")
        hh = cv2.getTrackbarPos("H High", "Calibration")
        sh = cv2.getTrackbarPos("S High", "Calibration")
        vh = cv2.getTrackbarPos("V High", "Calibration")
        min_area = cv2.getTrackbarPos("Min Area", "Calibration")

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([hl, sl, vl]), np.array([hh, sh, vh]))
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=2)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        display = frame.copy()
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            (cx, cy), radius = cv2.minEnclosingCircle(cnt)
            cv2.circle(display, (int(cx), int(cy)), int(radius), (0, 255, 0), 2)
            cv2.putText(display, f"A:{int(area)}", (int(cx) - 30, int(cy) - int(radius) - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

        cv2.imshow("Calibration", display)
        cv2.imshow("Mask", mask)

        key = cv2.waitKey(30) & 0xFF
        if key in (ord('q'), 27):
            break
        elif key == ord(' '):
            paused = not paused
        elif key == ord('n') and paused:
            ret, frame = cap.read()
        elif key == ord('s'):
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            current = cap.get(cv2.CAP_PROP_POS_FRAMES)
            cap.set(cv2.CAP_PROP_POS_FRAMES, current + fps * 5)

    cap.release()
    cv2.destroyAllWindows()

    print(f"\n--- Copy these values to config.py ---")
    print(f"BALL_HSV_LOWER = ({hl}, {sl}, {vl})")
    print(f"BALL_HSV_UPPER = ({hh}, {sh}, {vh})")
    print(f"BALL_MIN_AREA = {min_area}")


# ---------------------------------------------------------------------------
# Main analysis
# ---------------------------------------------------------------------------

def analyze_video(video_path: str, preview: bool = False, output_dir: str = ".") -> list[ShotEvent]:
    """Run the full analysis pipeline on a video file."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: cannot open video '{video_path}'")
        sys.exit(1)

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / fps
    print(f"Video: {os.path.basename(video_path)}")
    print(f"  Resolution: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    print(f"  FPS: {fps:.1f}, Duration: {duration:.1f}s, Frames: {total_frames}")
    print(f"  Processing every {config.FRAME_SKIP} frame(s)")
    print()

    tracks: list[TrackedBall] = []
    all_shots: list[ShotEvent] = []
    cooldown_map: dict[str, int] = {}
    next_id = 0
    frame_num = 0
    processed = 0
    start_time = time.time()

    if preview:
        cv2.namedWindow("Analysis", cv2.WINDOW_NORMAL)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_num += 1
        if frame_num % config.FRAME_SKIP != 0:
            continue

        processed += 1

        # Resize for processing
        proc_frame = frame
        if config.PROCESSING_WIDTH:
            h, w = frame.shape[:2]
            scale = config.PROCESSING_WIDTH / w
            proc_frame = cv2.resize(frame, (config.PROCESSING_WIDTH, int(h * scale)))

        fh, fw = proc_frame.shape[:2]

        # Detect balls
        balls = detect_balls(proc_frame)

        # Track balls
        next_id = match_balls_to_tracks(balls, tracks, frame_num, next_id)

        # Prune stale tracks (not seen for 15 frames)
        tracks = [t for t in tracks if (frame_num - t.last_seen_frame) < 15 or not t.shot_detected]

        # Check for shots
        new_shots = check_for_shots(tracks, fw, fh, cooldown_map, frame_num)
        for shot in new_shots:
            shot.timestamp_sec = shot.frame_number / fps
        all_shots.extend(new_shots)

        # Print shot detections live
        for shot in new_shots:
            mins = int(shot.timestamp_sec // 60)
            secs = shot.timestamp_sec % 60
            print(f"  SHOT @ {mins}:{secs:05.2f} | Zone: {shot.zone} | "
                  f"Pos: ({shot.x},{shot.y}) | Vel: {shot.velocity:.1f} px/f")

        # Preview window
        if preview:
            display = proc_frame.copy()
            # Draw zone boundaries
            for zone_name, (x1, x2, y1, y2) in config.FIELD_ZONES.items():
                px1, px2 = int(x1 * fw), int(x2 * fw)
                py1, py2 = int(y1 * fh), int(y2 * fh)
                cv2.rectangle(display, (px1, py1), (px2, py2), (100, 100, 100), 1)
                cv2.putText(display, zone_name, (px1 + 5, py1 + 20),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 1)

            # Draw detected balls
            for bx, by, br in balls:
                cv2.circle(display, (bx, by), br, (0, 255, 0), 2)

            # Draw tracks
            for track in tracks:
                if len(track.positions) > 1 and not track.shot_detected:
                    pts = [(p[0], p[1]) for p in track.positions[-10:]]
                    for i in range(1, len(pts)):
                        cv2.line(display, pts[i - 1], pts[i], (255, 255, 0), 2)

            # Draw shot markers
            for shot in new_shots:
                cv2.circle(display, (shot.x, shot.y), 20, (0, 0, 255), 3)
                cv2.putText(display, "SHOT!", (shot.x - 25, shot.y - 25),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            # Status bar
            progress = frame_num / total_frames * 100 if total_frames > 0 else 0
            elapsed = time.time() - start_time
            status = f"Frame {frame_num}/{total_frames} ({progress:.1f}%) | Shots: {len(all_shots)} | Time: {elapsed:.0f}s"
            cv2.putText(display, status, (10, fh - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

            cv2.imshow("Analysis", display)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), 27):
                print("\nAnalysis stopped by user.")
                break

        # Progress update every 500 processed frames
        if processed % 500 == 0:
            progress = frame_num / total_frames * 100 if total_frames > 0 else 0
            elapsed = time.time() - start_time
            fps_proc = processed / elapsed if elapsed > 0 else 0
            print(f"  Progress: {progress:.1f}% | Shots so far: {len(all_shots)} | {fps_proc:.0f} frames/s")

    cap.release()
    if preview:
        cv2.destroyAllWindows()

    elapsed = time.time() - start_time
    print(f"\nDone. Processed {processed} frames in {elapsed:.1f}s")
    print(f"Total shots detected: {len(all_shots)}")
    return all_shots


def save_results(shots: list[ShotEvent], output_path: str, video_name: str):
    """Save shot events to a CSV file."""
    with open(output_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "shot_number", "timestamp", "timestamp_sec", "frame",
            "zone", "x", "y", "velocity", "video"
        ])
        for i, shot in enumerate(shots, 1):
            mins = int(shot.timestamp_sec // 60)
            secs = shot.timestamp_sec % 60
            timestamp_str = f"{mins}:{secs:05.2f}"
            writer.writerow([
                i, timestamp_str, f"{shot.timestamp_sec:.2f}",
                shot.frame_number, shot.zone, shot.x, shot.y,
                f"{shot.velocity:.1f}", video_name,
            ])
    print(f"Results saved to: {output_path}")

    # Print summary by zone
    zone_counts: dict[str, int] = {}
    for shot in shots:
        zone_counts[shot.zone] = zone_counts.get(shot.zone, 0) + 1

    if zone_counts:
        print("\n--- Shots by Zone ---")
        for zone, count in sorted(zone_counts.items()):
            print(f"  {zone}: {count} shots")
        print(f"  Total: {len(shots)} shots")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Analyze FRC competition video to count ball shots per robot.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s https://www.youtube.com/watch?v=XXXX
  %(prog)s match.mp4 --preview
  %(prog)s match.mp4 --calibrate
  %(prog)s match.mp4 -o results/
        """,
    )
    parser.add_argument("source", help="YouTube URL or path to local video file")
    parser.add_argument("--calibrate", action="store_true",
                        help="Open HSV calibration tool instead of running analysis")
    parser.add_argument("--preview", action="store_true",
                        help="Show live preview window during analysis")
    parser.add_argument("-o", "--output-dir", default=".",
                        help="Directory for output files (default: current dir)")
    parser.add_argument("--output-csv", default=None,
                        help=f"Output CSV filename (default: {config.OUTPUT_CSV_NAME})")

    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    # Get video file
    video_path = get_video_path(args.source, args.output_dir)

    if args.calibrate:
        run_calibration(video_path)
        return

    # Run analysis
    shots = analyze_video(video_path, preview=args.preview, output_dir=args.output_dir)

    # Save results
    csv_name = args.output_csv or config.OUTPUT_CSV_NAME
    output_path = os.path.join(args.output_dir, csv_name)
    save_results(shots, output_path, os.path.basename(video_path))


if __name__ == "__main__":
    main()
