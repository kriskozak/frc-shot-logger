from __future__ import annotations

import os
import time
from datetime import datetime

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QVBoxLayout,
    QWidget,
)

from . import constants
from .annotation_panel import AnnotationPanel
from .controls_widget import ControlsWidget
from .data_model import AnnotationModel
from .video_engine import VideoEngine
from .timeline_widget import TimelineWidget
from .video_widget import VideoWidget


class DownloadThread(QThread):
    """Downloads a YouTube video in a background thread."""

    finished = pyqtSignal(str)  # file path or empty on failure
    error = pyqtSignal(str)

    def __init__(
        self,
        url: str,
        output_dir: str,
        start_time: str | None = None,
        end_time: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._url = url
        self._output_dir = output_dir
        self._start_time = start_time
        self._end_time = end_time

    def run(self):
        path = VideoEngine.download_youtube(
            self._url, self._output_dir, self._start_time, self._end_time
        )
        if path:
            self.finished.emit(path)
        else:
            self.error.emit("Failed to download video. Check the URL and that yt-dlp is installed.")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FRC Shot Logger")
        self.resize(1280, 800)

        self._engine = VideoEngine()
        self._model = AnnotationModel()
        self._save_path: str = ""
        self._current_frame = 0

        self._setup_ui()
        self._setup_menu()
        self._setup_shortcuts()
        self._setup_autosave()

    # --- UI setup ---

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        outer = QHBoxLayout(central)

        # Center: video + controls + timeline
        center_layout = QVBoxLayout()
        self._video_widget = VideoWidget()
        self._controls = ControlsWidget()
        self._controls.frame_requested.connect(self._on_frame_requested)
        self._timeline = TimelineWidget()
        center_layout.addWidget(self._video_widget, stretch=1)
        center_layout.addWidget(self._controls)
        center_layout.addWidget(self._timeline)

        # Right: annotation panel
        self._annotation_panel = AnnotationPanel(self._model)
        self._annotation_panel.save_requested.connect(self._save)
        self._annotation_panel.plot_requested.connect(self._plot_shots)
        self._annotation_panel.timeline_dirty.connect(self._refresh_timeline)
        self._annotation_panel.match_changed.connect(lambda _: self._refresh_timeline())
        self._annotation_panel.team_changed.connect(lambda _: self._refresh_timeline())
        self._annotation_panel.fetch_tba_requested.connect(self._fetch_tba)
        self._annotation_panel.auto_detect_requested.connect(self._auto_detect_segments)

        outer.addLayout(center_layout, stretch=1)
        outer.addWidget(self._annotation_panel)

    def _setup_menu(self):
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")

        open_file = QAction("Open &File...", self)
        open_file.setShortcut(QKeySequence("Ctrl+O"))
        open_file.triggered.connect(self._open_file_dialog)
        file_menu.addAction(open_file)

        open_url = QAction("Open &URL...", self)
        open_url.setShortcut(QKeySequence("Ctrl+U"))
        open_url.triggered.connect(self._open_url_dialog)
        file_menu.addAction(open_url)

        open_tba = QAction("Open from &TBA Match...", self)
        open_tba.setShortcut(QKeySequence("Ctrl+T"))
        open_tba.triggered.connect(self._open_tba_dialog)
        file_menu.addAction(open_tba)

        file_menu.addSeparator()

        load_session = QAction("&Load Session...", self)
        load_session.setShortcut(QKeySequence("Ctrl+L"))
        load_session.triggered.connect(self._load_session_dialog)
        file_menu.addAction(load_session)

        save_session = QAction("&Save Session", self)
        save_session.setShortcut(QKeySequence("Ctrl+S"))
        save_session.triggered.connect(self._save)
        file_menu.addAction(save_session)

        save_as = QAction("Save Session &As...", self)
        save_as.triggered.connect(self._save_as_dialog)
        file_menu.addAction(save_as)

    def _setup_shortcuts(self):
        # Frame navigation: arrow keys
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, self._controls._go_back_1)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, self._controls._go_fwd_1)
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_Left),
            self,
            self._controls._go_back_n,
        )
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_Right),
            self,
            self._controls._go_fwd_n,
        )
        # Frame navigation: A/D keys
        QShortcut(QKeySequence(Qt.Key.Key_A), self, self._controls._go_back_1)
        QShortcut(QKeySequence(Qt.Key.Key_D), self, self._controls._go_fwd_1)
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_A),
            self,
            self._controls._go_back_n,
        )
        QShortcut(
            QKeySequence(Qt.KeyboardModifier.ShiftModifier | Qt.Key.Key_D),
            self,
            self._controls._go_fwd_n,
        )
        # Count: +/- keys and W/S keys
        QShortcut(QKeySequence(Qt.Key.Key_Plus), self, self._annotation_panel.increment_count)
        QShortcut(QKeySequence(Qt.Key.Key_Equal), self, self._annotation_panel.increment_count)
        QShortcut(QKeySequence(Qt.Key.Key_Minus), self, self._annotation_panel.decrement_count)
        QShortcut(QKeySequence(Qt.Key.Key_W), self, self._annotation_panel.increment_count)
        QShortcut(QKeySequence(Qt.Key.Key_S), self, self._annotation_panel.decrement_count)

    def _setup_autosave(self):
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(constants.AUTOSAVE_INTERVAL_MS)
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start()

    # --- Frame navigation ---

    def _on_frame_requested(self, frame: int):
        frame_data = self._engine.get_frame(frame)
        if frame_data is not None:
            self._current_frame = frame
            self._video_widget.set_frame(frame_data)
            self._controls.set_frame(frame)
            self._annotation_panel.set_current_frame(frame)
            self._timeline.set_current_frame(frame)

    # --- Timeline ---

    def _refresh_timeline(self):
        mid = self._annotation_panel._current_match_id()
        match = self._model.get_match_by_id(mid) if mid else None
        if match is None:
            self._timeline.clear()
            return
        # Determine match end frame (next match start or total_frames)
        match_end = self._model.total_frames
        for m in self._model.matches:
            if m.start_frame > match.start_frame:
                match_end = m.start_frame
                break
        tn = self._annotation_panel._current_team_number()
        cat_ranges: list[tuple[int, str]] = []
        if tn is not None and tn in match.teams:
            cat_ranges = match.teams[tn].category_ranges
        self._timeline.set_data(
            total_frames=self._model.total_frames,
            segment_ranges=match.segment_ranges,
            category_ranges=cat_ranges,
            match_start_frame=match.start_frame,
            match_end_frame=match_end,
        )
        self._timeline.set_scores(self._model.frame_scores)
        self._timeline.set_current_frame(self._current_frame)

    # --- File operations ---

    def _open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Video", "", "Video Files (*.mp4 *.avi *.mkv *.mov);;All Files (*)"
        )
        if path:
            self._open_video(path, path)

    def _open_url_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Open YouTube URL")
        form = QFormLayout(dlg)

        url_edit = QLineEdit()
        url_edit.setPlaceholderText("https://www.youtube.com/watch?v=...")
        url_edit.setMinimumWidth(400)
        form.addRow("YouTube URL:", url_edit)

        start_edit = QLineEdit()
        start_edit.setPlaceholderText("e.g. 1:30 (leave blank for start)")
        form.addRow("Start time:", start_edit)

        end_edit = QLineEdit()
        end_edit.setPlaceholderText("e.g. 5:00 (leave blank for end)")
        form.addRow("End time:", end_edit)

        hint = QLabel("Time format: MM:SS or HH:MM:SS. Leave both blank to download the full video.")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        form.addRow(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if not dlg.exec():
            return

        url = url_edit.text().strip()
        if not url:
            return
        if "youtube.com" not in url and "youtu.be" not in url:
            QMessageBox.warning(self, "Invalid URL", "Please enter a valid YouTube URL.")
            return

        start_time = start_edit.text().strip() or None
        end_time = end_edit.text().strip() or None

        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "downloads")
        progress = QProgressDialog("Downloading video...", None, 0, 0, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()

        self._download_thread = DownloadThread(url, output_dir, start_time, end_time)
        self._download_thread.finished.connect(lambda path: self._on_download_done(path, url, progress))
        self._download_thread.error.connect(lambda msg: self._on_download_error(msg, progress))
        self._download_thread.start()

    def _on_download_done(self, path: str, url: str, progress: QProgressDialog):
        progress.close()
        self._open_video(path, url)

    def _on_download_error(self, msg: str, progress: QProgressDialog):
        progress.close()
        QMessageBox.critical(self, "Download Error", msg)

    def _open_video(self, path: str, source: str):
        if not self._engine.open_file(path):
            QMessageBox.critical(self, "Error", f"Cannot open video:\n{path}")
            return

        self._model = AnnotationModel(
            video_source=source,
            video_file=os.path.basename(path),
            fps=self._engine.fps,
            total_frames=self._engine.total_frames,
        )
        self._annotation_panel._model = self._model

        self._save_path = os.path.splitext(path)[0] + "_annotations.json"

        # Check if existing session file exists
        if os.path.isfile(self._save_path):
            reply = QMessageBox.question(
                self,
                "Load Session?",
                f"Found existing annotations:\n{self._save_path}\n\nLoad them?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                try:
                    self._model = AnnotationModel.load(self._save_path)
                    self._annotation_panel._model = self._model
                except Exception as e:
                    QMessageBox.warning(self, "Load Error", f"Failed to load session:\n{e}")

        self._controls.set_video_info(self._engine.total_frames, self._engine.fps)
        self._annotation_panel.refresh_matches()
        self._annotation_panel.refresh_teams()
        # Restore TBA info display if saved in session
        mid = self._annotation_panel._current_match_id()
        match = self._model.get_match_by_id(mid) if mid else None
        if match and match.tba_info:
            self._annotation_panel.set_tba_info(match.tba_info)

        self.setWindowTitle(f"FRC Shot Logger - {os.path.basename(path)}")
        self._on_frame_requested(0)
        self._refresh_timeline()

    # --- Session save/load ---

    def _save(self):
        if not self._save_path:
            self._save_as_dialog()
            return
        try:
            self._model.save(self._save_path)
            now = datetime.now().strftime("%H:%M:%S")
            self._annotation_panel.set_save_time(now)
        except Exception as e:
            QMessageBox.critical(self, "Save Error", f"Failed to save:\n{e}")

    def _save_as_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Session As", self._save_path or "annotations.json", "JSON Files (*.json)"
        )
        if path:
            self._save_path = path
            self._save()

    def _autosave(self):
        if self._save_path and self._engine.is_open:
            self._save()

    def _load_session_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Session", "", "JSON Files (*.json);;All Files (*)"
        )
        if not path:
            return
        try:
            self._model = AnnotationModel.load(path)
            self._annotation_panel._model = self._model
            self._save_path = path

            # Try to open the video if we can find it
            video_file = self._model.video_file
            video_dir = os.path.dirname(path)
            video_path = os.path.join(video_dir, video_file)
            if os.path.isfile(video_path):
                self._engine.open_file(video_path)
                self._controls.set_video_info(self._engine.total_frames, self._engine.fps)
                self.setWindowTitle(f"FRC Shot Logger - {video_file}")
                self._on_frame_requested(0)
            else:
                QMessageBox.information(
                    self,
                    "Video Not Found",
                    f"Session loaded but video not found:\n{video_path}\n\n"
                    "Use File > Open File to open the video manually.",
                )

            self._annotation_panel.refresh_matches()
            self._annotation_panel.refresh_teams()
            # Restore TBA info display if saved in session
            mid = self._annotation_panel._current_match_id()
            match = self._model.get_match_by_id(mid) if mid else None
            if match and match.tba_info:
                self._annotation_panel.set_tba_info(match.tba_info)
            self._refresh_timeline()
        except Exception as e:
            QMessageBox.critical(self, "Load Error", f"Failed to load session:\n{e}")

    # --- TBA Integration ---

    def _get_tba_client(self):
        from .tba_client import TBAClient, load_api_key, save_api_key
        key = load_api_key()
        if not key:
            key, ok = QInputDialog.getText(
                self, "TBA API Key",
                "Enter your The Blue Alliance API key:\n"
                "(Get one at thebluealliance.com/account)",
            )
            if not ok or not key.strip():
                return None
            save_api_key(key.strip())
            key = key.strip()
        return TBAClient(key)

    def _apply_tba_info(self, match_info, match_id: str | None = None):
        """Apply TBA match info to the model — create/update match, add teams, store scores."""
        from .tba_client import TBAMatchInfo
        info: TBAMatchInfo = match_info

        mid = match_id or info.match_key
        match = self._model.get_match_by_id(mid)
        if match is None:
            self._model.add_match(mid, self._current_frame)
            match = self._model.get_match_by_id(mid)

        match.tba_match_key = info.match_key
        match.tba_info = {
            "blue_auto": info.blue_auto_points,
            "blue_teleop": info.blue_teleop_points,
            "blue_total": info.blue_score,
            "red_auto": info.red_auto_points,
            "red_teleop": info.red_teleop_points,
            "red_total": info.red_score,
        }

        for tn in info.blue_teams:
            if tn not in match.teams:
                self._model.add_team(mid, tn, "blue")
        for tn in info.red_teams:
            if tn not in match.teams:
                self._model.add_team(mid, tn, "red")

        self._annotation_panel.refresh_matches()
        self._annotation_panel.refresh_teams()
        self._annotation_panel.set_tba_info(match.tba_info)
        self._annotation_panel._match_combo.setCurrentText(mid)

    def _open_tba_dialog(self):
        from .tba_client import parse_tba_url

        dlg = QDialog(self)
        dlg.setWindowTitle("Open from TBA Match")
        form = QFormLayout(dlg)

        key_edit = QLineEdit()
        key_edit.setPlaceholderText("e.g. 2026txman_qm7 or TBA match page URL")
        key_edit.setMinimumWidth(450)
        form.addRow("TBA match key or URL:", key_edit)

        hint = QLabel("If the match has a linked video, it will be downloaded automatically.\nOtherwise you'll be prompted for a YouTube URL.")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        form.addRow(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if not dlg.exec():
            return

        text = key_edit.text().strip()
        if not text:
            return

        match_key = parse_tba_url(text)
        if not match_key:
            QMessageBox.warning(self, "Invalid Input", "Could not parse TBA match key from input.")
            return

        client = self._get_tba_client()
        if not client:
            return

        try:
            info = client.get_match(match_key)
        except Exception as e:
            QMessageBox.critical(self, "TBA Error", f"Failed to fetch match:\n{e}")
            return

        # Prompt for video download with time range support
        if info.video_url:
            title = "Download Video"
            header = f"Found video for {match_key}:"
            default_url = info.video_url
        else:
            title = "No Video Found"
            header = f"No video linked on TBA for {match_key}.\nEnter a YouTube URL:"
            default_url = ""

        result = self._prompt_video_download(title, header, default_url)
        if result:
            url, start_time, end_time = result
            output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "downloads")
            progress = QProgressDialog("Downloading video...", None, 0, 0, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()

            self._tba_pending_info = info
            self._download_thread = DownloadThread(url, output_dir, start_time, end_time)
            self._download_thread.finished.connect(
                lambda path: self._on_tba_download_done(path, info, progress)
            )
            self._download_thread.error.connect(lambda msg: self._on_download_error(msg, progress))
            self._download_thread.start()
            return

        # If no video downloaded, just apply the TBA info
        self._apply_tba_info(info)

    def _prompt_video_download(self, title: str, header: str, default_url: str) -> tuple[str, str | None, str | None] | None:
        """Show a dialog to enter a YouTube URL with optional time range.

        Returns (url, start_time, end_time) or None if cancelled.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        form = QFormLayout(dlg)

        form.addRow(QLabel(header))

        url_edit = QLineEdit(default_url)
        url_edit.setMinimumWidth(450)
        form.addRow("YouTube URL:", url_edit)

        start_edit = QLineEdit()
        start_edit.setPlaceholderText("e.g. 1:30 (leave blank for start)")
        form.addRow("Start time:", start_edit)

        end_edit = QLineEdit()
        end_edit.setPlaceholderText("e.g. 5:00 (leave blank for end)")
        form.addRow("End time:", end_edit)

        hint = QLabel("Time format: MM:SS or HH:MM:SS. Use to extract a match from a full livestream.")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        form.addRow(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if not dlg.exec():
            return None

        url = url_edit.text().strip()
        if not url:
            return None

        start_time = start_edit.text().strip() or None
        end_time = end_edit.text().strip() or None
        return url, start_time, end_time

    def _on_tba_download_done(self, path: str, info, progress: QProgressDialog):
        progress.close()
        self._open_video(path, info.video_url or path)
        self._apply_tba_info(info)

    def _fetch_tba(self):
        """Fetch TBA data for the current match.

        If the match already has a tba_match_key, re-fetches silently without prompting.
        Otherwise asks for a key/URL.
        """
        from .tba_client import parse_tba_url

        mid = self._annotation_panel._current_match_id()
        if not mid:
            QMessageBox.warning(self, "No Match", "Select or create a match first.")
            return

        match = self._model.get_match_by_id(mid)
        existing_key = match.tba_match_key if match else ""

        if existing_key:
            # Already have a key — just re-fetch scores silently
            match_key = existing_key
        else:
            key_text, ok = QInputDialog.getText(
                self, "Fetch from TBA",
                "TBA match key or URL:",
                text="",
            )
            if not ok or not key_text.strip():
                return
            match_key = parse_tba_url(key_text.strip())
            if not match_key:
                match_key = key_text.strip()

        client = self._get_tba_client()
        if not client:
            return

        try:
            info = client.get_match(match_key)
        except Exception as e:
            QMessageBox.critical(self, "TBA Error", f"Failed to fetch match:\n{e}")
            return

        self._apply_tba_info(info, match_id=mid)
        QMessageBox.information(
            self, "TBA Data Loaded",
            f"Loaded data for {match_key}:\n"
            f"Blue ({', '.join(str(t) for t in info.blue_teams)}): {info.blue_score}\n"
            f"Red ({', '.join(str(t) for t in info.red_teams)}): {info.red_score}",
        )

    # --- Auto-Detect Segments ---

    def _auto_detect_segments(self):
        if not self._engine.is_open:
            QMessageBox.warning(self, "No Video", "Open a video first.")
            return

        mid = self._annotation_panel._current_match_id()
        if not mid:
            QMessageBox.warning(self, "No Match", "Select or create a match first.")
            return

        reply = QMessageBox.question(
            self, "Auto-Detect Segments",
            "This will scan the video overlay to detect segment boundaries and scores.\n"
            "It may take a minute. Existing segments for this match will be replaced.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        progress = QProgressDialog("Detecting segments...", "Cancel", 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()

        def on_progress(current, total):
            if total > 0:
                progress.setValue(int(current / total * 100))
            from PyQt6.QtWidgets import QApplication
            QApplication.processEvents()

        from .overlay_reader import auto_detect_segments
        segs, frame_scores = auto_detect_segments(
            self._engine.file_path,
            self._engine.fps,
            self._engine.total_frames,
            sample_interval_frames=max(1, int(self._engine.fps // 2)),
            progress_callback=on_progress,
        )

        progress.close()

        if not segs:
            QMessageBox.information(self, "No Segments", "Could not detect any segments.")
            return

        # Apply detected segments to the match
        match = self._model.get_match_by_id(mid)
        match.segment_ranges = segs

        # Store frame scores
        self._model.frame_scores.update(frame_scores)

        self._annotation_panel.refresh_matches()
        self._refresh_timeline()
        self._annotation_panel.set_current_frame(self._current_frame)

        seg_summary = "\n".join(f"  {seg} @ frame {fn}" for fn, seg in segs)
        QMessageBox.information(
            self, "Segments Detected",
            f"Detected {len(segs)} segments:\n{seg_summary}\n\n"
            f"Scores read for {len(frame_scores)} frames.",
        )

    # --- Plotting ---

    def _plot_shots(self):
        from .visualize import plot_match

        data = self._model.to_json()
        if not data.get("matches"):
            QMessageBox.information(self, "No Data", "No match data to plot.")
            return

        match_id = self._annotation_panel._current_match_id() or None
        match = self._model.get_match_by_id(match_id) if match_id else None
        if match is None:
            QMessageBox.information(self, "No Match", "Select a match first.")
            return

        # Build team selection dialog
        dlg = QDialog(self)
        dlg.setWindowTitle("Plot Shots — Select Teams")
        layout = QVBoxLayout(dlg)

        layout.addWidget(QLabel("Select teams to plot (none checked = all with data):"))
        team_list = QListWidget()
        for tn in sorted(match.teams.keys()):
            td = match.teams[tn]
            item = QListWidgetItem(f"{tn} ({td.alliance})")
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, str(tn))
            team_list.addItem(item)
        layout.addWidget(team_list)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)

        if not dlg.exec():
            return

        selected: list[str] = []
        for idx in range(team_list.count()):
            item = team_list.item(idx)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(item.data(Qt.ItemDataRole.UserRole))

        try:
            plot_match(
                data, match_id=match_id,
                teams=selected if selected else None,
                show=True, save_path=None,
            )
        except ValueError as e:
            QMessageBox.warning(self, "Plot Error", str(e))

    # --- Cleanup ---

    def closeEvent(self, event):
        if self._save_path and self._engine.is_open:
            self._save()
        self._engine.close()
        super().closeEvent(event)
