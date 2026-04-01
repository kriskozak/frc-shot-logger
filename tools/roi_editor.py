"""Interactive ROI editor for tuning overlay reader regions.

Click and drag to draw rectangles on a video frame. Each ROI is labeled
and its fractional coordinates are printed to the console.

Usage:
    python tools/roi_editor.py [video_path] [frame_number]

Controls:
    1-4     Select which ROI to edit:
              1 = Indicator (narrow) - icon/empty detection
              2 = Indicator (OCR) - X/6 segment text
              3 = Blue Score
              4 = Red Score
    Click+Drag  Draw the selected ROI
    S       Save current regions to console as Python code
    Q/ESC   Quit
"""
import sys
import cv2
import numpy as np

DEFAULT_VIDEO = "downloads/Manor 2026 Q7： DiscoBots 2587 vs. HowdyBots 6377.mp4"
DEFAULT_FRAME = 1500

ROI_NAMES = {
    1: "INDICATOR_NARROW",
    2: "INDICATOR_OCR",
    3: "BLUE_SCORE_REGION",
    4: "RED_SCORE_REGION",
}

ROI_COLORS = {
    1: (0, 255, 255),    # yellow
    2: (0, 140, 255),    # orange
    3: (255, 180, 0),    # blue
    4: (0, 0, 255),      # red
}

# Current regions as pixel coords (x1, y1, x2, y2) — initialized from existing values
regions_px = {}
drawing = False
draw_start = (0, 0)
active_roi = 1
frame_clean = None
h, w = 0, 0


def frac_to_px(x1f, x2f, y1f, y2f):
    return (int(w * x1f), int(h * y1f), int(w * x2f), int(h * y2f))


def px_to_frac(x1, y1, x2, y2):
    return (x1 / w, x2 / w, y1 / h, y2 / h)


def init_regions():
    global regions_px
    # Current values from overlay_reader.py
    regions_px[1] = frac_to_px(0.447, 0.502, 0.078, 0.124)
    regions_px[2] = frac_to_px(0.447, 0.502, 0.078, 0.124)
    regions_px[3] = frac_to_px(0.336, 0.422, 0.149, 0.225)
    regions_px[4] = frac_to_px(0.581, 0.665, 0.147, 0.228)


def draw_overlay():
    display = frame_clean.copy()
    for roi_id, (x1, y1, x2, y2) in regions_px.items():
        color = ROI_COLORS[roi_id]
        name = ROI_NAMES[roi_id]
        # Semi-transparent fill
        sub = display[y1:y2, x1:x2]
        if sub.size > 0:
            tint = np.full_like(sub, color)
            cv2.addWeighted(tint, 0.3, sub, 0.7, 0, sub)
        thickness = 3 if roi_id == active_roi else 1
        cv2.rectangle(display, (x1, y1), (x2, y2), color, thickness)
        cv2.putText(display, f"{roi_id}: {name}", (x1, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1, cv2.LINE_AA)

    # Show active ROI name
    cv2.putText(display, f"Active: {active_roi} ({ROI_NAMES[active_roi]}) | Keys: 1-4 select, S save, Q quit",
                (10, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return display


def mouse_cb(event, x, y, flags, param):
    global drawing, draw_start, regions_px

    if event == cv2.EVENT_LBUTTONDOWN:
        drawing = True
        draw_start = (x, y)
    elif event == cv2.EVENT_MOUSEMOVE and drawing:
        # Live preview
        temp = draw_overlay()
        cv2.rectangle(temp, draw_start, (x, y), ROI_COLORS[active_roi], 2)
        cv2.imshow("ROI Editor", temp)
    elif event == cv2.EVENT_LBUTTONUP:
        drawing = False
        x1 = min(draw_start[0], x)
        y1 = min(draw_start[1], y)
        x2 = max(draw_start[0], x)
        y2 = max(draw_start[1], y)
        if x2 - x1 > 5 and y2 - y1 > 5:
            regions_px[active_roi] = (x1, y1, x2, y2)
            frac = px_to_frac(x1, y1, x2, y2)
            print(f"{ROI_NAMES[active_roi]} = ({frac[0]:.3f}, {frac[1]:.3f}, {frac[2]:.3f}, {frac[3]:.3f})")


def print_all_regions():
    print("\n# --- Updated region definitions ---")
    for roi_id in sorted(regions_px.keys()):
        x1, y1, x2, y2 = regions_px[roi_id]
        frac = px_to_frac(x1, y1, x2, y2)
        print(f"{ROI_NAMES[roi_id]} = ({frac[0]:.3f}, {frac[1]:.3f}, {frac[2]:.3f}, {frac[3]:.3f})")
    print()


def main():
    global frame_clean, h, w, active_roi

    video_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_VIDEO
    frame_num = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_FRAME

    cap = cv2.VideoCapture(video_path)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
    ret, frame_clean = cap.read()
    cap.release()

    if not ret:
        print(f"Failed to read frame {frame_num} from {video_path}")
        return

    print(f"Frame: {w}x{h}, frame #{frame_num}")
    print("Controls: 1-4 to select ROI, click+drag to draw, S to save, Q to quit")

    init_regions()

    cv2.namedWindow("ROI Editor", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("ROI Editor", w, h)
    cv2.setMouseCallback("ROI Editor", mouse_cb)

    while True:
        display = draw_overlay()
        cv2.imshow("ROI Editor", display)
        key = cv2.waitKey(30) & 0xFF

        if key in (ord('q'), 27):
            break
        elif key == ord('s'):
            print_all_regions()
        elif key in (ord('1'), ord('2'), ord('3'), ord('4')):
            active_roi = key - ord('0')
            print(f"Selected: {active_roi} ({ROI_NAMES[active_roi]})")

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
