"""
Configuration for FRC video analysis.

Tune these values to match the specific game pieces and field layout.
Use the calibration tool (--calibrate flag) to find good HSV ranges.
"""

# --- Game Piece (Ball) Detection ---
# HSV color range for the game piece. Use --calibrate to find these.
# Default: yellow ball
BALL_HSV_LOWER = (20, 100, 100)
BALL_HSV_UPPER = (35, 255, 255)

# Minimum and maximum contour area (in pixels) to be considered a ball.
# Adjust based on video resolution and expected ball size on screen.
BALL_MIN_AREA = 300
BALL_MAX_AREA = 15000

# Minimum circularity (0-1) for a contour to be considered a ball.
BALL_MIN_CIRCULARITY = 0.4

# --- Shot Detection ---
# A "shot" is detected when a tracked ball moves upward rapidly.
# Minimum upward velocity (pixels/frame) to count as a shot.
SHOT_MIN_UPWARD_VELOCITY = 8.0

# Minimum number of consecutive frames a ball must be tracked before
# its movement can be classified as a shot (filters noise).
SHOT_MIN_TRACK_FRAMES = 3

# Maximum distance (pixels) between ball positions in consecutive frames
# to be considered the same ball (for tracking).
BALL_MAX_TRACK_DISTANCE = 120

# Cooldown frames after a shot is detected in a region before another
# can be counted (prevents double-counting).
SHOT_COOLDOWN_FRAMES = 20

# --- Field Layout / Robot Attribution ---
# The field is divided into zones to attribute shots to approximate
# robot positions. Zones are defined as (x_min%, x_max%, y_min%, y_max%)
# as percentages of the frame dimensions.
#
# For a typical FRC broadcast view:
# - Red alliance is on one side, Blue on the other
# - Each alliance has 3 robots
#
# Adjust these zones based on the camera angle of your video.
FIELD_ZONES = {
    "Red-1": (0.0, 0.17, 0.0, 1.0),
    "Red-2": (0.17, 0.33, 0.0, 1.0),
    "Red-3": (0.33, 0.50, 0.0, 1.0),
    "Blue-1": (0.50, 0.67, 0.0, 1.0),
    "Blue-2": (0.67, 0.83, 0.0, 1.0),
    "Blue-3": (0.83, 1.0, 0.0, 1.0),
}

# --- Video Processing ---
# Process every Nth frame (1 = every frame, 2 = every other, etc.)
# Higher values = faster but may miss fast shots.
FRAME_SKIP = 2

# Resize frame to this width for processing (preserves aspect ratio).
# Smaller = faster processing. Set to None to use original resolution.
PROCESSING_WIDTH = 960

# --- Output ---
OUTPUT_CSV_NAME = "shot_log.csv"
