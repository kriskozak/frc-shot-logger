from __future__ import annotations

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QColor, QPainter, QPen, QFont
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


class TimelineWidget(QWidget):
    """Dual-bar timeline showing match segments (top) and team categories (bottom)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(50)
        self._total_frames: int = 0
        self._current_frame: int = 0
        # list of (start_frame, name) sorted by start_frame
        self._segment_ranges: list[tuple[int, str]] = []
        self._category_ranges: list[tuple[int, str]] = []
        # End frame for the match (next match start or total_frames)
        self._match_end_frame: int = 0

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

    def set_current_frame(self, frame: int):
        self._current_frame = frame
        self.update()

    def clear(self):
        self._segment_ranges = []
        self._category_ranges = []
        self._total_frames = 0
        self._current_frame = 0
        self.update()

    def paintEvent(self, event):
        if self._total_frames <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        bar_h = (h - 10) // 2  # two bars with gap for indicator
        seg_y = 0
        cat_y = bar_h + 2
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
        self._draw_bar(painter, self._segment_ranges, SEGMENT_COLORS, seg_y, bar_h, w, frame_to_x, origin, total)

        # Draw category bar
        self._draw_bar(painter, self._category_ranges, CATEGORY_COLORS, cat_y, bar_h, w, frame_to_x, origin, total)

        # Draw position indicator (vertical line spanning both bars)
        x = frame_to_x(self._current_frame)
        pen = QPen(QColor("white"), 2)
        painter.setPen(pen)
        painter.drawLine(x, 0, x, h)
        pen = QPen(QColor("black"), 1)
        painter.setPen(pen)
        painter.drawLine(x, 0, x, h)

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
        origin: int,
        total: int,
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
            # Label if wide enough
            if rect_w > 30:
                painter.setPen(QColor("white"))
                painter.drawText(
                    QRect(x1 + 2, y, rect_w - 4, bar_h),
                    Qt.AlignmentFlag.AlignCenter,
                    name,
                )
