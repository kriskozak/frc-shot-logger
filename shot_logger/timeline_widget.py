from __future__ import annotations

import bisect

from PyQt6.QtCore import Qt, QRect, QPoint
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QPainterPath, QPolygonF
from PyQt6.QtWidgets import QWidget, QSizePolicy

SEGMENT_COLORS = {
    "auto": QColor("#4CAF50"),
    "transition": QColor("#BDBDBD"),
    "teleop1": QColor("#2196F3"),
    "teleop2": QColor("#1976D2"),
    "teleop3": QColor("#1565C0"),
    "teleop4": QColor("#0D47A1"),
    "endgame": QColor("#FF9800"),
}

CATEGORY_COLORS = {
    "shooting": QColor("#E53935"),
    "intake": QColor("#43A047"),
    "transition": QColor("#9E9E9E"),
}

DEFAULT_COLOR = QColor("#DDDDDD")
BLUE_LINE = QColor("#1565C0")
RED_LINE = QColor("#C62828")


class TimelineWidget(QWidget):
    """Timeline with segment bar, category bar, and score sparkline."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(90)
        self.setMouseTracking(True)
        self._total_frames: int = 0
        self._current_frame: int = 0
        self._segment_ranges: list[tuple[int, str]] = []
        self._category_ranges: list[tuple[int, str]] = []
        self._match_start: int = 0
        self._match_end_frame: int = 0
        # frame_scores: sorted list of (frame, blue_score, red_score)
        self._score_points: list[tuple[int, int | None, int | None]] = []
        self._hover_x: int | None = None
        self._hover_text: str | None = None

    def set_data(
        self,
        total_frames: int,
        segment_ranges: list[tuple[int, str]],
        category_ranges: list[tuple[int, str]],
        match_start_frame: int,
        match_end_frame: int,
    ):
        self._total_frames = total_frames
        self._segment_ranges = segment_ranges
        self._category_ranges = category_ranges
        self._match_start = match_start_frame
        self._match_end_frame = match_end_frame
        self.update()

    def set_scores(self, frame_scores: dict[int, tuple[int | None, int | None]]):
        """Set per-frame score data for the sparkline.

        Filters out OCR misreads by clamping to the last valid score — scores
        should be monotonically non-decreasing, so any value above the final
        known score is replaced with the previous valid reading.
        """
        raw = sorted(
            (f, b, r) for f, (b, r) in frame_scores.items()
        )
        if not raw:
            self._score_points = []
            self.update()
            return

        # Find the final valid score for each alliance (last non-None)
        final_blue = None
        final_red = None
        for _, b, r in reversed(raw):
            if final_blue is None and b is not None:
                final_blue = b
            if final_red is None and r is not None:
                final_red = r
            if final_blue is not None and final_red is not None:
                break

        # Filter: replace any value exceeding the final score with previous valid
        cleaned: list[tuple[int, int | None, int | None]] = []
        prev_b: int | None = None
        prev_r: int | None = None
        for f, b, r in raw:
            if b is not None:
                if final_blue is not None and b > final_blue:
                    b = prev_b
                else:
                    prev_b = b
            if r is not None:
                if final_red is not None and r > final_red:
                    r = prev_r
                else:
                    prev_r = r
            cleaned.append((f, b, r))

        self._score_points = cleaned
        self.update()

    def set_current_frame(self, frame: int):
        self._current_frame = frame
        self.update()

    def clear(self):
        self._segment_ranges = []
        self._category_ranges = []
        self._score_points = []
        self._total_frames = 0
        self._current_frame = 0
        self.update()

    def mouseMoveEvent(self, event):
        self._hover_x = event.position().x()
        if self._score_points and self._total_frames > 0:
            frame = self._x_to_frame(int(self._hover_x))
            blue, red = self._score_at_frame(frame)
            if blue is not None or red is not None:
                b = str(blue) if blue is not None else "?"
                r = str(red) if red is not None else "?"
                self._hover_text = f"F{frame}  B:{b}  R:{r}"
            else:
                self._hover_text = None
        else:
            self._hover_text = None
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover_x = None
        self.update()
        super().leaveEvent(event)

    def _x_to_frame(self, x: int) -> int:
        w = self.width()
        total = self._match_end_frame - self._match_start if self._match_end_frame > self._match_start else self._total_frames
        if w <= 0 or total <= 0:
            return 0
        return int(x / w * total) + self._match_start

    def _score_at_frame(self, frame: int) -> tuple[int | None, int | None]:
        """Find the most recent score at or before the given frame."""
        if not self._score_points:
            return None, None
        frames = [p[0] for p in self._score_points]
        idx = bisect.bisect_right(frames, frame) - 1
        if idx < 0:
            return None, None
        return self._score_points[idx][1], self._score_points[idx][2]

    def paintEvent(self, event):
        if self._total_frames <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()

        has_scores = bool(self._score_points)
        if has_scores:
            bar_h = 15
            seg_y = 0
            cat_y = bar_h + 1
            spark_y = cat_y + bar_h + 2
            spark_h = h - spark_y - 1
        else:
            bar_h = (h - 10) // 2
            seg_y = 0
            cat_y = bar_h + 2
            spark_y = 0
            spark_h = 0

        label_font = QFont()
        label_font.setPointSize(7)
        painter.setFont(label_font)

        total = self._match_end_frame - self._match_start if self._match_end_frame > self._match_start else self._total_frames
        origin = self._match_start

        def frame_to_x(f: int) -> int:
            if total <= 0:
                return 0
            return int((f - origin) / total * w)

        # Draw segment bar
        self._draw_bar(painter, self._segment_ranges, SEGMENT_COLORS, seg_y, bar_h, w, frame_to_x)

        # Draw category bar
        self._draw_bar(painter, self._category_ranges, CATEGORY_COLORS, cat_y, bar_h, w, frame_to_x)

        # Draw score sparkline
        if has_scores and spark_h > 5:
            self._draw_sparkline(painter, spark_y, spark_h, w, frame_to_x)

        # Draw position indicator
        x = frame_to_x(self._current_frame)
        pen = QPen(QColor("white"), 2)
        painter.setPen(pen)
        painter.drawLine(x, 0, x, h)
        pen = QPen(QColor("black"), 1)
        painter.setPen(pen)
        painter.drawLine(x, 0, x, h)

        # Draw hover indicator with inline label
        if self._hover_x is not None and has_scores:
            hx = int(self._hover_x)
            pen = QPen(QColor(255, 255, 255, 120), 1, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(hx, spark_y, hx, spark_y + spark_h)
            if self._hover_text:
                tip_font = QFont()
                tip_font.setPointSize(7)
                painter.setFont(tip_font)
                fm = painter.fontMetrics()
                tw = fm.horizontalAdvance(self._hover_text) + 8
                th = fm.height() + 4
                tx = min(hx + 4, w - tw - 2)
                ty = spark_y + 2
                painter.fillRect(QRect(tx, ty, tw, th), QColor(0, 0, 0, 180))
                painter.setPen(QColor("white"))
                painter.drawText(QRect(tx + 4, ty + 2, tw, th), Qt.AlignmentFlag.AlignLeft, self._hover_text)

        painter.end()

    def _draw_bar(
        self,
        painter: QPainter,
        ranges: list[tuple[int, str]],
        color_map: dict[str, QColor],
        y: int,
        bar_h: int,
        total_w: int,
        frame_to_x,
    ):
        if not ranges:
            painter.fillRect(QRect(0, y, total_w, bar_h), DEFAULT_COLOR)
            return

        for i, (start_f, name) in enumerate(ranges):
            x1 = max(0, frame_to_x(start_f))
            if i + 1 < len(ranges):
                x2 = frame_to_x(ranges[i + 1][0])
            else:
                x2 = total_w
            x2 = min(x2, total_w)
            rect_w = max(x2 - x1, 1)
            color = color_map.get(name, DEFAULT_COLOR)
            painter.fillRect(QRect(x1, y, rect_w, bar_h), color)
            if rect_w > 30:
                painter.setPen(QColor("white"))
                painter.drawText(
                    QRect(x1 + 2, y, rect_w - 4, bar_h),
                    Qt.AlignmentFlag.AlignCenter,
                    name,
                )

    def _draw_sparkline(self, painter: QPainter, y: int, h: int, w: int, frame_to_x):
        """Draw blue and red score lines in the sparkline area."""
        # Background
        painter.fillRect(QRect(0, y, w, h), QColor(30, 30, 30))

        if len(self._score_points) < 2:
            return

        # Find max score for scaling
        max_score = 1
        for _, b, r in self._score_points:
            if b is not None:
                max_score = max(max_score, b)
            if r is not None:
                max_score = max(max_score, r)
        max_score = max(max_score, 1)

        def score_to_y(score: int | None) -> int | None:
            if score is None:
                return None
            return y + h - 2 - int((score / max_score) * (h - 4))

        # Build point lists, skipping None values
        blue_points: list[tuple[int, int]] = []
        red_points: list[tuple[int, int]] = []
        for f, b, r in self._score_points:
            px = frame_to_x(f)
            by = score_to_y(b)
            ry = score_to_y(r)
            if by is not None:
                blue_points.append((px, by))
            if ry is not None:
                red_points.append((px, ry))

        # Draw lines
        for points, color in [(blue_points, BLUE_LINE), (red_points, RED_LINE)]:
            if len(points) < 2:
                continue
            pen = QPen(color, 1.5)
            pen.setCosmetic(True)
            painter.setPen(pen)
            for i in range(1, len(points)):
                painter.drawLine(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1])

        # Draw scale labels
        painter.setPen(QColor(180, 180, 180))
        tiny_font = QFont()
        tiny_font.setPointSize(6)
        painter.setFont(tiny_font)
        painter.drawText(2, y + 9, str(max_score))
        painter.drawText(2, y + h - 2, "0")
