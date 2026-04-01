# FRC Video Analysis Tools

A suite of tools for analyzing FIRST Robotics Competition (FRC) match videos. Includes both an automated ball-shot detector and a manual frame-by-frame annotation GUI.

## Components

### 1. Automated Analysis (`analyze.py`)

Automatically detects ball shots in FRC match video using OpenCV-based HSV color filtering, contour detection, and ball tracking. Attributes shots to field zones and logs results to CSV.

```bash
python analyze.py <youtube_url_or_video_file> [options]

# Examples
python analyze.py https://www.youtube.com/watch?v=XXXX
python analyze.py match_video.mp4 --preview
python analyze.py match_video.mp4 --calibrate
```

**Options:**
- `--calibrate` — Open interactive HSV calibration tool
- `--preview` — Show live preview window during analysis
- `-o DIR` — Output directory
- `--output-csv FILE` — Output CSV filename

Configuration is in `config.py` (HSV ranges, shot detection thresholds, field zones).

### 2. Manual Shot Logger (`shot_logger/`)

A PyQt6-based GUI for manually reviewing FRC match video frame-by-frame and recording shot counts per team.

```bash
python -m shot_logger
```

**Features:**
- Load video from local file or YouTube URL (with optional time range)
- Frame-by-frame navigation via scrollbar, buttons, and keyboard shortcuts
- Match management with frame-based start positions
- Game segment tagging (auto, transition, teleop1-4, endgame)
- Per-team annotation with alliance colors and auto-winner tracking
- Category tagging (shooting, intake, transition) with range-based boundaries
- Per-frame +/- shot counting with cumulative totals (category, segment, match)
- Color-coded dual timeline showing segments and categories
- Auto-save (60s interval) and manual save to JSON
- Matplotlib-based shot visualization with firing rate analysis

**Keyboard Shortcuts:**
| Key | Action |
|-----|--------|
| Left / A | Back 1 frame |
| Right / D | Forward 1 frame |
| Shift+Left / Shift+A | Back N frames |
| Shift+Right / Shift+D | Forward N frames |
| + / = / W | Increment count |
| - / S | Decrement count |
| Ctrl+O | Open file |
| Ctrl+U | Open URL |
| Ctrl+S | Save session |
| Ctrl+L | Load session |

### 3. Shot Visualization (`shot_logger/visualize.py`)

Generates publication-quality plots from annotation JSON files.

```bash
python -m shot_logger.visualize annotations.json [options]

# Examples
python -m shot_logger.visualize data.json --teams 3545 6377
python -m shot_logger.visualize data.json --save plot.png --no-show
```

**Options:**
- `--match ID` — Match to plot (default: first)
- `--teams NUM [NUM ...]` — Filter to specific teams (default: all with data)
- `--save PATH` — Save figure to file
- `--no-show` — Don't open the plot window

Each team gets three plot rows:
1. Shot deltas (stems) with cumulative total (dashed line)
2. Firing rate (shots/second) computed per category range
3. Category color bar timeline

Segment backgrounds are overlaid on the shot and rate rows.

## Data Format

Annotations are saved as JSON with this structure:

```json
{
  "video_source": "url or path",
  "video_file": "filename.mp4",
  "fps": 30.0,
  "total_frames": 54000,
  "matches": {
    "Match_ID": {
      "start_frame": 100,
      "segment_ranges": [
        {"start_frame": 100, "segment": "auto"},
        {"start_frame": 550, "segment": "teleop1"}
      ],
      "alliances": {
        "blue": {
          "won_auto": true,
          "teams": {
            "5572": {
              "category_ranges": [
                {"start_frame": 100, "category": "shooting"}
              ],
              "frame_counts": {
                "150": {"delta": 1, "timestamp": 5.0}
              }
            }
          }
        },
        "red": { "won_auto": false, "teams": {} }
      }
    }
  }
}
```

## Installation

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Dependencies

- `opencv-python` >= 4.8.0 — Video frame extraction
- `numpy` >= 1.24.0
- `yt-dlp` >= 2024.1.0 — YouTube video download
- `PyQt6` >= 6.5.0 — GUI framework
- `matplotlib` >= 3.7.0 — Shot visualization plots

System requirement: `ffmpeg` (used by yt-dlp for merging audio/video streams).
