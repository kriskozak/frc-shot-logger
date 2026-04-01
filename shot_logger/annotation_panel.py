from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import constants
from .data_model import AnnotationModel, MatchData


class AddTeamDialog(QDialog):
    """Dialog for adding a new team with number and alliance color."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Team")
        layout = QFormLayout(self)

        self.team_spin = QSpinBox()
        self.team_spin.setRange(1, 99999)
        self.team_spin.setValue(1)
        layout.addRow("Team Number:", self.team_spin)

        self.alliance_combo = QComboBox()
        self.alliance_combo.addItems(constants.ALLIANCE_COLORS)
        layout.addRow("Alliance:", self.alliance_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    @property
    def team_number(self) -> int:
        return self.team_spin.value()

    @property
    def alliance(self) -> str:
        return self.alliance_combo.currentText()


class AnnotationPanel(QWidget):
    """Right-side panel with match/segment/team/category selectors and count buttons."""

    match_changed = pyqtSignal(str)       # match_id
    segment_changed = pyqtSignal(str)     # segment name
    team_changed = pyqtSignal(int)        # team number
    category_changed = pyqtSignal(str)    # category name
    count_delta_changed = pyqtSignal(int) # new delta for current frame
    save_requested = pyqtSignal()
    plot_requested = pyqtSignal()
    timeline_dirty = pyqtSignal()  # emitted when segments/categories change
    fetch_tba_requested = pyqtSignal()
    auto_detect_requested = pyqtSignal()

    def __init__(self, model: AnnotationModel, parent=None):
        super().__init__(parent)
        self._model = model
        self._current_frame = 0
        self.setFixedWidth(320)

        layout = QVBoxLayout(self)

        # --- Match ---
        match_group = QGroupBox("Match")
        mg_layout = QVBoxLayout(match_group)
        self._match_combo = QComboBox()
        self._match_combo.currentTextChanged.connect(self._on_match_selected)
        btn_add_match = QPushButton("Add Match")
        btn_add_match.clicked.connect(self._on_add_match)
        mg_layout.addWidget(self._match_combo)
        mg_layout.addWidget(btn_add_match)
        layout.addWidget(match_group)

        # --- Match Info (TBA) ---
        info_group = QGroupBox("Match Info")
        info_layout = QVBoxLayout(info_group)
        btn_row = QHBoxLayout()
        btn_fetch_tba = QPushButton("Fetch from TBA")
        btn_fetch_tba.clicked.connect(self.fetch_tba_requested.emit)
        btn_auto_detect = QPushButton("Auto-Detect Segments")
        btn_auto_detect.clicked.connect(self.auto_detect_requested.emit)
        btn_row.addWidget(btn_fetch_tba)
        btn_row.addWidget(btn_auto_detect)
        info_layout.addLayout(btn_row)
        self._tba_blue_label = QLabel("Blue: --")
        self._tba_red_label = QLabel("Red: --")
        self._tba_blue_label.setStyleSheet("color: #1565C0; font-size: 11px;")
        self._tba_red_label.setStyleSheet("color: #C62828; font-size: 11px;")
        info_layout.addWidget(self._tba_blue_label)
        info_layout.addWidget(self._tba_red_label)
        layout.addWidget(info_group)

        # --- Segment ---
        seg_group = QGroupBox("Segment")
        sg_layout = QVBoxLayout(seg_group)
        self._segment_combo = QComboBox()
        self._segment_combo.addItem("")
        self._segment_combo.addItems(constants.GAME_SEGMENTS)
        self._segment_combo.currentTextChanged.connect(self._on_segment_selected)
        sg_layout.addWidget(self._segment_combo)
        layout.addWidget(seg_group)

        # --- Team ---
        team_group = QGroupBox("Team")
        tg_layout = QVBoxLayout(team_group)
        self._team_combo = QComboBox()
        self._team_combo.currentTextChanged.connect(self._on_team_selected)
        btn_add_team = QPushButton("Add Team")
        btn_add_team.clicked.connect(self._on_add_team)
        self._auto_check = QCheckBox("Won Auto")
        self._auto_check.toggled.connect(self._on_auto_toggled)
        tg_layout.addWidget(self._team_combo)
        tg_layout.addWidget(btn_add_team)
        tg_layout.addWidget(self._auto_check)
        layout.addWidget(team_group)

        # --- Category ---
        cat_group = QGroupBox("Category")
        cg_layout = QVBoxLayout(cat_group)
        self._category_combo = QComboBox()
        self._category_combo.addItem("")
        self._category_combo.addItems(constants.COUNT_CATEGORIES)
        self._category_combo.currentTextChanged.connect(self._on_category_selected)
        cg_layout.addWidget(self._category_combo)
        btn_remove_cat = QPushButton("Remove Category Tag")
        btn_remove_cat.clicked.connect(self._on_remove_category)
        cg_layout.addWidget(btn_remove_cat)
        layout.addWidget(cat_group)

        # --- Count ---
        count_group = QGroupBox("Count")
        cnt_layout = QHBoxLayout(count_group)
        self._btn_minus = QPushButton("-")
        self._btn_minus.setFixedWidth(50)
        self._btn_plus = QPushButton("+")
        self._btn_plus.setFixedWidth(50)
        self._count_label = QLabel("0")
        self._count_label.setStyleSheet("font-size: 20px; font-weight: bold;")
        self._count_label.setMinimumWidth(40)
        from PyQt6.QtCore import Qt
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cnt_layout.addWidget(self._btn_minus)
        cnt_layout.addWidget(self._count_label)
        cnt_layout.addWidget(self._btn_plus)
        self._btn_minus.clicked.connect(self._on_minus)
        self._btn_plus.clicked.connect(self._on_plus)
        layout.addWidget(count_group)

        # --- Cumulative Counts ---
        cumul_group = QGroupBox("Cumulative Counts")
        cumul_layout = QFormLayout(cumul_group)
        self._cumul_category_label = QLabel("0")
        self._cumul_segment_label = QLabel("0")
        self._cumul_match_label = QLabel("0")
        for lbl in (self._cumul_category_label, self._cumul_segment_label, self._cumul_match_label):
            lbl.setStyleSheet("font-weight: bold;")
        cumul_layout.addRow("Category:", self._cumul_category_label)
        cumul_layout.addRow("Segment:", self._cumul_segment_label)
        cumul_layout.addRow("Match:", self._cumul_match_label)
        layout.addWidget(cumul_group)

        # --- Save / Plot ---
        save_row = QHBoxLayout()
        btn_save = QPushButton("Save")
        btn_save.clicked.connect(self.save_requested.emit)
        btn_plot = QPushButton("Plot Shots")
        btn_plot.clicked.connect(self.plot_requested.emit)
        self._save_label = QLabel("Last saved: --")
        save_row.addWidget(btn_save)
        save_row.addWidget(btn_plot)
        layout.addLayout(save_row)
        layout.addWidget(self._save_label)

        layout.addStretch()

        self._update_count_buttons()

    # --- Public API ---

    def set_current_frame(self, frame: int):
        self._current_frame = frame
        self._refresh_display()

    def set_save_time(self, text: str):
        self._save_label.setText(f"Last saved: {text}")

    def set_tba_info(self, tba_info: dict):
        """Display TBA match scores. tba_info has keys like blue_auto, blue_teleop, blue_total, etc."""
        ba = tba_info.get("blue_auto", "?")
        bt = tba_info.get("blue_teleop", "?")
        bs = tba_info.get("blue_total", "?")
        ra = tba_info.get("red_auto", "?")
        rt = tba_info.get("red_teleop", "?")
        rs = tba_info.get("red_total", "?")
        self._tba_blue_label.setText(f"Blue: Auto {ba} | Teleop {bt} | Total {bs}")
        self._tba_red_label.setText(f"Red: Auto {ra} | Teleop {rt} | Total {rs}")

    def refresh_matches(self):
        self._match_combo.blockSignals(True)
        current = self._match_combo.currentText()
        self._match_combo.clear()
        for m in self._model.matches:
            self._match_combo.addItem(m.match_id)
        idx = self._match_combo.findText(current)
        if idx >= 0:
            self._match_combo.setCurrentIndex(idx)
        self._match_combo.blockSignals(False)

    def refresh_teams(self):
        self._team_combo.blockSignals(True)
        current = self._team_combo.currentText()
        self._team_combo.clear()
        match = self._current_match()
        if match:
            for tn in sorted(match.teams.keys()):
                td = match.teams[tn]
                self._team_combo.addItem(f"{tn} ({td.alliance})")
        idx = self._team_combo.findText(current)
        if idx >= 0:
            self._team_combo.setCurrentIndex(idx)
        self._team_combo.blockSignals(False)
        self._update_auto_check()

    def increment_count(self):
        """Programmatic increment (for keyboard shortcut)."""
        if self._btn_plus.isEnabled():
            self._on_plus()

    def decrement_count(self):
        """Programmatic decrement (for keyboard shortcut)."""
        if self._btn_minus.isEnabled():
            self._on_minus()

    # --- Private helpers ---

    def _current_match_id(self) -> str:
        return self._match_combo.currentText()

    def _current_match(self) -> MatchData | None:
        mid = self._current_match_id()
        return self._model.get_match_by_id(mid) if mid else None

    def _current_team_number(self) -> int | None:
        text = self._team_combo.currentText()
        if not text:
            return None
        try:
            return int(text.split(" ")[0])
        except (ValueError, IndexError):
            return None

    def _current_category(self) -> str:
        return self._category_combo.currentText()

    def _current_segment(self) -> str:
        return self._segment_combo.currentText()

    def _all_selections_made(self) -> bool:
        return bool(
            self._current_match_id()
            and self._current_segment()
            and self._current_team_number() is not None
            and self._current_category()
        )

    def _update_count_buttons(self):
        enabled = self._all_selections_made()
        self._btn_plus.setEnabled(enabled)
        self._btn_minus.setEnabled(enabled)

    def _refresh_display(self):
        """Update displayed count and segment for current frame."""
        # Update segment combo to reflect active segment at this frame
        mid = self._current_match_id()
        seg = self._model.get_segment_for_frame(mid, self._current_frame) if mid else None
        if seg:
            idx = self._segment_combo.findText(seg)
            if idx >= 0:
                self._segment_combo.blockSignals(True)
                self._segment_combo.setCurrentIndex(idx)
                self._segment_combo.blockSignals(False)

        # Update category combo to reflect active category at this frame
        mid = self._current_match_id()
        tn = self._current_team_number()
        if mid and tn is not None:
            cat = self._model.get_category_for_frame(mid, tn, self._current_frame)
            if cat:
                idx = self._category_combo.findText(cat)
                if idx >= 0:
                    self._category_combo.blockSignals(True)
                    self._category_combo.setCurrentIndex(idx)
                    self._category_combo.blockSignals(False)

        # Update count display
        self._update_count_display()
        self._update_count_buttons()

    def _update_count_display(self):
        mid = self._current_match_id()
        tn = self._current_team_number()
        if mid and tn is not None:
            delta = self._model.get_count_delta(mid, tn, self._current_frame)
            self._count_label.setText(str(delta))
            self._cumul_category_label.setText(
                str(self._model.get_cumulative_category(mid, tn, self._current_frame))
            )
            self._cumul_segment_label.setText(
                str(self._model.get_cumulative_segment(mid, tn, self._current_frame))
            )
            self._cumul_match_label.setText(
                str(self._model.get_cumulative_match(mid, tn, self._current_frame))
            )
        else:
            self._count_label.setText("0")
            self._cumul_category_label.setText("0")
            self._cumul_segment_label.setText("0")
            self._cumul_match_label.setText("0")

    def _current_alliance(self) -> str | None:
        """Get the alliance color of the currently selected team."""
        match = self._current_match()
        tn = self._current_team_number()
        if match and tn is not None and tn in match.teams:
            return match.teams[tn].alliance
        return None

    def _update_auto_check(self):
        self._auto_check.blockSignals(True)
        match = self._current_match()
        alliance = self._current_alliance()
        if match and alliance:
            self._auto_check.setChecked(match.won_auto.get(alliance, False))
        else:
            self._auto_check.setChecked(False)
        self._auto_check.blockSignals(False)

    def _warn_no_match(self) -> bool:
        """Show warning if current frame has no match. Returns True if no match."""
        m = self._model.get_match_for_frame(self._current_frame)
        if m is None:
            QMessageBox.warning(
                self,
                "No Match",
                "The current frame is not associated with any match.\n"
                "Add a match first at the appropriate starting frame.",
            )
            return True
        return False

    # --- Slots ---

    def _on_add_match(self):
        text, ok = QInputDialog.getText(self, "Add Match", "Match ID:")
        if ok and text.strip():
            mid = text.strip()
            if self._model.get_match_by_id(mid):
                QMessageBox.warning(self, "Duplicate", f"Match '{mid}' already exists.")
                return
            self._model.add_match(mid, self._current_frame)
            self.refresh_matches()
            self._match_combo.setCurrentText(mid)
            self.match_changed.emit(mid)

    def _on_match_selected(self, text: str):
        self.refresh_teams()
        self._update_count_buttons()
        # Update TBA info display
        match = self._current_match()
        if match and match.tba_info:
            self.set_tba_info(match.tba_info)
        else:
            self._tba_blue_label.setText("Blue: --")
            self._tba_red_label.setText("Red: --")
        if text:
            self.match_changed.emit(text)

    def _on_segment_selected(self, text: str):
        if not text:
            return
        mid = self._current_match_id()
        if not mid:
            return
        self._model.set_segment(mid, self._current_frame, text)
        self._update_count_buttons()
        self.segment_changed.emit(text)
        self.timeline_dirty.emit()

    def _on_add_team(self):
        if not self._current_match_id():
            QMessageBox.warning(self, "No Match", "Select or add a match first.")
            return
        dlg = AddTeamDialog(self)
        if dlg.exec():
            tn = dlg.team_number
            alliance = dlg.alliance
            mid = self._current_match_id()
            match = self._model.get_match_by_id(mid)
            if match and tn in match.teams:
                QMessageBox.warning(self, "Duplicate", f"Team {tn} already in this match.")
                return
            self._model.add_team(mid, tn, alliance)
            self.refresh_teams()
            self._team_combo.setCurrentText(f"{tn} ({alliance})")

    def _on_team_selected(self, text: str):
        self._update_auto_check()
        self._update_count_display()
        self._update_count_buttons()
        tn = self._current_team_number()
        if tn is not None:
            self.team_changed.emit(tn)

    def _on_auto_toggled(self, checked: bool):
        mid = self._current_match_id()
        alliance = self._current_alliance()
        if mid and alliance:
            self._model.set_won_auto(mid, alliance, checked)

    def _on_category_selected(self, text: str):
        if not text:
            return
        mid = self._current_match_id()
        tn = self._current_team_number()
        if mid and tn is not None:
            self._model.set_category(mid, tn, self._current_frame, text)
        self._update_count_buttons()
        self.category_changed.emit(text)
        self.timeline_dirty.emit()

    def _on_remove_category(self):
        mid = self._current_match_id()
        tn = self._current_team_number()
        if not mid or tn is None:
            QMessageBox.warning(self, "No Selection", "Select a match and team first.")
            return
        # Find the active category boundary at (or before) the current frame
        match = self._model.get_match_by_id(mid)
        if match is None or tn not in match.teams:
            return
        td = match.teams[tn]
        if not td.category_ranges:
            QMessageBox.information(self, "Nothing to Remove", "No category tags for this team.")
            return
        # Find the boundary whose start_frame is closest to and <= current frame
        import bisect
        starts = [r[0] for r in td.category_ranges]
        idx = bisect.bisect_right(starts, self._current_frame) - 1
        if idx < 0:
            QMessageBox.information(
                self, "Nothing to Remove",
                "No category tag at or before the current frame.",
            )
            return
        boundary_frame, boundary_cat = td.category_ranges[idx]
        reply = QMessageBox.question(
            self,
            "Remove Category Tag",
            f"Remove '{boundary_cat}' tag at frame {boundary_frame}?\n\n"
            "Counts in this range will merge into the surrounding category.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._model.remove_category_at_frame(mid, tn, boundary_frame)
        self._refresh_display()
        self.timeline_dirty.emit()

    def _on_plus(self):
        mid = self._current_match_id()
        tn = self._current_team_number()
        if not mid or tn is None:
            return
        current = self._model.get_count_delta(mid, tn, self._current_frame)
        new_delta = current + 1
        self._model.set_count_delta(mid, tn, self._current_frame, new_delta)
        self._update_count_display()
        self.count_delta_changed.emit(new_delta)

    def _on_minus(self):
        mid = self._current_match_id()
        tn = self._current_team_number()
        if not mid or tn is None:
            return
        current = self._model.get_count_delta(mid, tn, self._current_frame)
        new_delta = current - 1
        self._model.set_count_delta(mid, tn, self._current_frame, new_delta)
        self._update_count_display()
        self.count_delta_changed.emit(new_delta)
