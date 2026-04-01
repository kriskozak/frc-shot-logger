from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import constants


class ControlsWidget(QWidget):
    """Frame navigation: scrollbar, +/-1 and +/-N buttons, jump-N spinbox."""

    frame_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_frames = 0
        self._current_frame = 0
        self._fps = 30.0
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(50)
        self._debounce_timer.timeout.connect(self._emit_slider_frame)

        # --- Left nav buttons ---
        self._btn_back_n = QPushButton("<<")
        self._btn_back_1 = QPushButton("<")
        self._btn_back_n.setFixedWidth(50)
        self._btn_back_1.setFixedWidth(50)
        self._btn_back_n.clicked.connect(self._go_back_n)
        self._btn_back_1.clicked.connect(self._go_back_1)

        left_nav = QVBoxLayout()
        left_nav.addStretch()
        left_nav.addWidget(self._btn_back_1)
        left_nav.addWidget(self._btn_back_n)
        left_nav.addStretch()

        # --- Right nav buttons + jump spinbox ---
        self._btn_fwd_1 = QPushButton(">")
        self._btn_fwd_n = QPushButton(">>")
        self._btn_fwd_1.setFixedWidth(50)
        self._btn_fwd_n.setFixedWidth(50)
        self._btn_fwd_1.clicked.connect(self._go_fwd_1)
        self._btn_fwd_n.clicked.connect(self._go_fwd_n)

        self._jump_spin = QSpinBox()
        self._jump_spin.setRange(1, 1000)
        self._jump_spin.setValue(constants.DEFAULT_JUMP_N)
        self._jump_spin.setPrefix("N: ")
        self._jump_spin.setFixedWidth(80)

        right_nav = QVBoxLayout()
        right_nav.addStretch()
        right_nav.addWidget(self._btn_fwd_1)
        right_nav.addWidget(self._btn_fwd_n)
        right_nav.addWidget(self._jump_spin)
        right_nav.addStretch()

        # --- Slider + label ---
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, 0)
        self._slider.valueChanged.connect(self._on_slider_changed)

        self._frame_label = QLabel("Frame 0 / 0  |  0:00.000")

        center = QVBoxLayout()
        center.addWidget(self._slider)
        center.addWidget(self._frame_label)

        # --- Assemble ---
        layout = QHBoxLayout(self)
        layout.addLayout(left_nav)
        layout.addLayout(center, stretch=1)
        layout.addLayout(right_nav)

    # --- Public API ---

    def set_video_info(self, total_frames: int, fps: float):
        self._total_frames = total_frames
        self._fps = fps
        self._slider.setRange(0, max(0, total_frames - 1))
        self._slider.setValue(0)
        self._update_label(0)

    def set_frame(self, frame: int):
        """Set slider position without emitting a request (used for sync)."""
        self._current_frame = frame
        self._slider.blockSignals(True)
        self._slider.setValue(frame)
        self._slider.blockSignals(False)
        self._update_label(frame)

    @property
    def jump_n(self) -> int:
        return self._jump_spin.value()

    # --- Private ---

    def _clamp(self, frame: int) -> int:
        return max(0, min(frame, self._total_frames - 1))

    def _go_back_1(self):
        self._navigate(self._current_frame - 1)

    def _go_fwd_1(self):
        self._navigate(self._current_frame + 1)

    def _go_back_n(self):
        self._navigate(self._current_frame - self._jump_spin.value())

    def _go_fwd_n(self):
        self._navigate(self._current_frame + self._jump_spin.value())

    def _navigate(self, frame: int):
        frame = self._clamp(frame)
        self._current_frame = frame
        self._slider.blockSignals(True)
        self._slider.setValue(frame)
        self._slider.blockSignals(False)
        self._update_label(frame)
        self.frame_requested.emit(frame)

    def _on_slider_changed(self, value: int):
        self._current_frame = value
        self._update_label(value)
        self._debounce_timer.start()

    def _emit_slider_frame(self):
        self.frame_requested.emit(self._current_frame)

    def _update_label(self, frame: int):
        ts = frame / self._fps if self._fps > 0 else 0.0
        mins = int(ts // 60)
        secs = ts % 60
        self._frame_label.setText(
            f"Frame {frame} / {self._total_frames}  |  {mins}:{secs:06.3f}"
        )
