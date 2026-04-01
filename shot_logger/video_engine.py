from __future__ import annotations

import os
import subprocess
import sys
from collections import OrderedDict

import cv2
import numpy as np

from . import constants


class FrameCache:
    def __init__(self, maxsize: int = constants.FRAME_CACHE_SIZE):
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()
        self._maxsize = maxsize

    def get(self, frame_num: int) -> np.ndarray | None:
        if frame_num in self._cache:
            self._cache.move_to_end(frame_num)
            return self._cache[frame_num]
        return None

    def put(self, frame_num: int, frame: np.ndarray):
        if frame_num in self._cache:
            self._cache.move_to_end(frame_num)
        else:
            if len(self._cache) >= self._maxsize:
                self._cache.popitem(last=False)
            self._cache[frame_num] = frame

    def clear(self):
        self._cache.clear()


class VideoEngine:
    def __init__(self):
        self._cap: cv2.VideoCapture | None = None
        self._cache = FrameCache()
        self._fps: float = 30.0
        self._total_frames: int = 0
        self._width: int = 0
        self._height: int = 0
        self._source: str = ""
        self._file_path: str = ""

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def total_frames(self) -> int:
        return self._total_frames

    @property
    def frame_width(self) -> int:
        return self._width

    @property
    def frame_height(self) -> int:
        return self._height

    @property
    def source(self) -> str:
        return self._source

    @property
    def file_path(self) -> str:
        return self._file_path

    def frame_to_timestamp(self, frame: int) -> float:
        return frame / self._fps if self._fps > 0 else 0.0

    def open_file(self, path: str) -> bool:
        self.close()
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            return False
        self._cap = cap
        self._fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self._width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._file_path = path
        self._source = path
        self._cache.clear()
        return True

    def get_frame(self, frame_num: int) -> np.ndarray | None:
        if not self.is_open:
            return None
        frame_num = max(0, min(frame_num, self._total_frames - 1))
        cached = self._cache.get(frame_num)
        if cached is not None:
            return cached
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = self._cap.read()
        if not ret:
            return None
        self._cache.put(frame_num, frame)
        return frame

    def close(self):
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._cache.clear()
        self._total_frames = 0

    @staticmethod
    def download_youtube(
        url: str,
        output_dir: str,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> str | None:
        """Download a YouTube video, optionally a time range.

        start_time / end_time: strings like "1:30" or "0:00" (MM:SS or HH:MM:SS).
        Returns file path or None on failure.
        """
        os.makedirs(output_dir, exist_ok=True)
        output_template = os.path.join(output_dir, "%(title)s.%(ext)s")
        cmd = [
            "yt-dlp",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
            "--merge-output-format", "mp4",
            "-o", output_template,
            "--no-playlist",
            "--print", "after_move:filepath",
        ]
        if start_time or end_time:
            section = f"*{start_time or ''}-{end_time or ''}"
            cmd += ["--download-sections", section, "--force-keyframes-at-cuts"]
        cmd.append(url)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            return None
        filepath = result.stdout.strip().split("\n")[-1].strip()
        if not os.path.isfile(filepath):
            for f in sorted(
                os.listdir(output_dir),
                key=lambda x: os.path.getmtime(os.path.join(output_dir, x)),
                reverse=True,
            ):
                if f.endswith(".mp4"):
                    return os.path.join(output_dir, f)
            return None
        return filepath
