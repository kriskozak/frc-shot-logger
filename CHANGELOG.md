# Changelog

All notable changes to this project are documented in this file.

## [Unreleased]

### Added — Automated Analysis
- `analyze.py`: Automated ball-shot detection using OpenCV HSV filtering, contour detection, and ball tracking
- `config.py`: Configurable detection parameters (HSV ranges, shot velocity thresholds, field zones)
- Interactive HSV calibration tool (`--calibrate` flag)
- Live preview mode (`--preview` flag)
- CSV output with shot timestamps, zones, and velocities
- YouTube video download via yt-dlp

### Added — Manual Shot Logger GUI
- **Core GUI** (`shot_logger/`): PyQt6-based frame-by-frame video annotation tool
  - `main_window.py`: Main application window with menu bar, keyboard shortcuts, autosave
  - `video_widget.py`: Video frame display with aspect-ratio-preserving scaling
  - `video_engine.py`: OpenCV video backend with LRU frame cache (64 frames)
  - `controls_widget.py`: Frame scrollbar, +/-1 and +/-N navigation buttons with configurable jump size
  - `annotation_panel.py`: Match, segment, team, category selectors with count +/- buttons
  - `timeline_widget.py`: Color-coded dual timeline bar (segments + categories) with position indicator
  - `data_model.py`: Annotation data model with JSON serialization/deserialization
  - `constants.py`: Game segments, count categories, and default values

- **Match management**: Add matches tied to start frames; frames auto-associate with preceding match
- **Game segments**: Tag frame ranges as auto, transition, teleop1-4, endgame (per match)
- **Team management**: Add teams per match with alliance color (blue/red) and auto-winner flag per alliance
- **Category tagging**: Range-based categories (shooting, intake, transition) with add and remove support
  - Remove category merges counts into the surrounding range
- **Per-frame counting**: +/- buttons with per-frame delta storage
- **Cumulative counts**: Live display of totals for current category range, segment, and match
- **YouTube time-range download**: Optional start/end time fields for downloading partial videos
- **Keyboard shortcuts**: Arrow keys and A/D for navigation, W/S and +/- for counting, Shift+arrows for jump-N
- **Auto-save**: Periodic save every 60 seconds with crash-safe temp-file-then-rename pattern
- **Session persistence**: JSON format storing matches, alliances, teams, categories, and frame-indexed counts

### Added — Shot Visualization
- `shot_logger/visualize.py`: Matplotlib-based shot timeline plots
  - Standalone CLI: `python -m shot_logger.visualize <json_file>`
  - Integrated GUI button ("Plot Shots") with team selection dialog
  - Per-team subplots with three rows: shot deltas (stems), firing rate (line+points), category color bar
  - Segment background bands with labels
  - Cumulative shot count as dashed overlay line
  - Firing rate computed per contiguous category range (no cross-category connections)
  - Average firing rate indicator line
  - Combined legend for segments and categories
  - `--teams` CLI flag to filter which teams to plot
  - `--save` and `--no-show` flags for batch/headless usage
