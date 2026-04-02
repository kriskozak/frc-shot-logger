# FRC Video Analysis Tools

A tool for analyzing FIRST Robotics Competition (FRC) match videos through manual frame-by-frame annotation.

## Manual Shot Logger (`shot_logger/`)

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

## Shot Visualization (`shot_logger/visualize.py`)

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

### Prerequisites

The following must be installed before setting up the project:

- **Python 3.10+** — [python.org/downloads](https://www.python.org/downloads/)
- **ffmpeg** — Required by yt-dlp for merging audio/video streams
- **Tesseract OCR** — Required for auto-detecting match segments from video overlay

### Linux (Ubuntu/Debian)

```bash
sudo apt install ffmpeg tesseract-ocr
git clone <repo-url> && cd video_analysis_code
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m shot_logger
```

### macOS

Install prerequisites via [Homebrew](https://brew.sh/):

```bash
brew install ffmpeg tesseract
git clone <repo-url> && cd video_analysis_code
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m shot_logger
```

### Windows

1. Install **ffmpeg**: Download from [gyan.dev/ffmpeg](https://www.gyan.dev/ffmpeg/builds/) (get the "essentials" build), extract, and add the `bin` folder to your system PATH.

2. Install **Tesseract OCR**: Download the installer from [github.com/UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki) and run it. Note the install path (default: `C:\Program Files\Tesseract-OCR`). Add this path to your system PATH, or set the environment variable:
   ```
   set TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
   ```

3. Set up the project:
   ```
   git clone <repo-url>
   cd video_analysis_code
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   python -m shot_logger
   ```

### Verify Installation

After installation, verify the dependencies are available:

```bash
python -c "import cv2, PyQt6, matplotlib, pytesseract; print('Python packages OK')"
ffmpeg -version
tesseract --version
```

### Python Dependencies

- `opencv-python` >= 4.8.0 — Video frame extraction
- `numpy` >= 1.24.0
- `yt-dlp` >= 2024.1.0 — YouTube video download
- `PyQt6` >= 6.5.0 — GUI framework
- `matplotlib` >= 3.7.0 — Shot visualization plots
- `pytesseract` >= 0.3.10 — OCR for overlay reading
- `requests` >= 2.28.0 — The Blue Alliance API client
