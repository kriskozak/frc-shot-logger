from __future__ import annotations

import bisect
import json
import os
import tempfile
from dataclasses import dataclass, field


@dataclass
class TeamData:
    team_number: int
    alliance: str  # "blue" or "red"
    category_ranges: list[tuple[int, str]] = field(default_factory=list)
    frame_counts: dict[int, int] = field(default_factory=dict)


@dataclass
class MatchData:
    match_id: str
    start_frame: int
    teams: dict[int, TeamData] = field(default_factory=dict)
    segment_ranges: list[tuple[int, str]] = field(default_factory=list)
    won_auto: dict[str, bool] = field(default_factory=lambda: {"blue": False, "red": False})
    tba_match_key: str = ""
    tba_info: dict = field(default_factory=dict)  # cached TBA scores


@dataclass
class AnnotationModel:
    video_source: str = ""
    video_file: str = ""
    fps: float = 30.0
    total_frames: int = 0
    matches: list[MatchData] = field(default_factory=list)
    frame_scores: dict[int, tuple[int | None, int | None]] = field(default_factory=dict)

    # --- Match operations ---

    def add_match(self, match_id: str, start_frame: int) -> MatchData:
        m = MatchData(match_id=match_id, start_frame=start_frame)
        self.matches.append(m)
        self.matches.sort(key=lambda x: x.start_frame)
        return m

    def get_match_for_frame(self, frame: int) -> MatchData | None:
        if not self.matches:
            return None
        starts = [m.start_frame for m in self.matches]
        idx = bisect.bisect_right(starts, frame) - 1
        if idx < 0:
            return None
        return self.matches[idx]

    def get_match_by_id(self, match_id: str) -> MatchData | None:
        for m in self.matches:
            if m.match_id == match_id:
                return m
        return None

    # --- Team operations ---

    def add_team(self, match_id: str, team_number: int, alliance: str) -> TeamData | None:
        m = self.get_match_by_id(match_id)
        if m is None:
            return None
        td = TeamData(team_number=team_number, alliance=alliance)
        m.teams[team_number] = td
        return td

    def set_won_auto(self, match_id: str, alliance: str, won: bool):
        m = self.get_match_by_id(match_id)
        if m is None:
            return
        m.won_auto[alliance] = won
        # Only one alliance can win auto
        if won:
            for color in m.won_auto:
                if color != alliance:
                    m.won_auto[color] = False

    # --- Segment operations ---

    def set_segment(self, match_id: str, frame: int, segment: str):
        m = self.get_match_by_id(match_id)
        if m is None:
            return
        m.segment_ranges = [(f, s) for f, s in m.segment_ranges if f != frame]
        m.segment_ranges.append((frame, segment))
        m.segment_ranges.sort(key=lambda x: x[0])

    def get_segment_for_frame(self, match_id: str, frame: int) -> str | None:
        m = self.get_match_by_id(match_id)
        if m is None:
            return None
        if not m.segment_ranges:
            return None
        starts = [r[0] for r in m.segment_ranges]
        idx = bisect.bisect_right(starts, frame) - 1
        if idx < 0:
            return None
        return m.segment_ranges[idx][1]

    # --- Category operations ---

    def set_category(self, match_id: str, team_number: int, frame: int, category: str):
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return
        td = m.teams[team_number]
        td.category_ranges = [(f, c) for f, c in td.category_ranges if f != frame]
        td.category_ranges.append((frame, category))
        td.category_ranges.sort(key=lambda x: x[0])

    def get_category_for_frame(self, match_id: str, team_number: int, frame: int) -> str | None:
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return None
        ranges = m.teams[team_number].category_ranges
        if not ranges:
            return None
        starts = [r[0] for r in ranges]
        idx = bisect.bisect_right(starts, frame) - 1
        if idx < 0:
            return None
        return ranges[idx][1]

    def remove_category_at_frame(self, match_id: str, team_number: int, frame: int) -> bool:
        """Remove the category boundary at exactly *frame*.

        Any frame_counts that were in the removed range are kept — they now
        fall into the preceding (or following) category range naturally,
        since removing the boundary merges the two adjacent ranges.

        Returns True if a boundary was actually removed.
        """
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return False
        td = m.teams[team_number]
        original_len = len(td.category_ranges)
        td.category_ranges = [(f, c) for f, c in td.category_ranges if f != frame]
        return len(td.category_ranges) < original_len

    # --- Count operations ---

    def set_count_delta(self, match_id: str, team_number: int, frame: int, delta: int):
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return
        m.teams[team_number].frame_counts[frame] = delta

    def get_count_delta(self, match_id: str, team_number: int, frame: int) -> int:
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return 0
        return m.teams[team_number].frame_counts.get(frame, 0)

    # --- Cumulative count queries ---

    def get_cumulative_category(self, match_id: str, team_number: int, frame: int) -> int:
        """Sum of deltas for the currently active category range up to and including frame."""
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return 0
        td = m.teams[team_number]
        if not td.category_ranges:
            return 0
        # Find active category range boundaries
        starts = [r[0] for r in td.category_ranges]
        idx = bisect.bisect_right(starts, frame) - 1
        if idx < 0:
            return 0
        range_start = td.category_ranges[idx][0]
        range_end = td.category_ranges[idx + 1][0] if idx + 1 < len(td.category_ranges) else None
        total = 0
        for f, d in td.frame_counts.items():
            if f < range_start:
                continue
            if range_end is not None and f >= range_end:
                continue
            if f <= frame:
                total += d
        return total

    def get_cumulative_segment(self, match_id: str, team_number: int, frame: int) -> int:
        """Sum of deltas for the current match segment up to and including frame."""
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return 0
        if not m.segment_ranges:
            return 0
        starts = [r[0] for r in m.segment_ranges]
        idx = bisect.bisect_right(starts, frame) - 1
        if idx < 0:
            return 0
        seg_start = m.segment_ranges[idx][0]
        seg_end = m.segment_ranges[idx + 1][0] if idx + 1 < len(m.segment_ranges) else None
        td = m.teams[team_number]
        total = 0
        for f, d in td.frame_counts.items():
            if f < seg_start:
                continue
            if seg_end is not None and f >= seg_end:
                continue
            if f <= frame:
                total += d
        return total

    def get_cumulative_match(self, match_id: str, team_number: int, frame: int) -> int:
        """Sum of all deltas for this team in this match up to and including frame."""
        m = self.get_match_by_id(match_id)
        if m is None or team_number not in m.teams:
            return 0
        td = m.teams[team_number]
        total = 0
        for f, d in td.frame_counts.items():
            if f >= m.start_frame and f <= frame:
                total += d
        return total

    # --- Serialization ---

    def to_json(self) -> dict:
        matches = {}
        for m in self.matches:
            alliances: dict[str, dict] = {
                "blue": {"won_auto": m.won_auto.get("blue", False), "teams": {}},
                "red": {"won_auto": m.won_auto.get("red", False), "teams": {}},
            }
            for tn, td in m.teams.items():
                team_obj = {
                    "category_ranges": [
                        {"start_frame": f, "category": c} for f, c in td.category_ranges
                    ],
                    "frame_counts": {
                        str(f): {"delta": d, "timestamp": round(f / self.fps, 4)}
                        for f, d in sorted(td.frame_counts.items())
                    },
                }
                alliances[td.alliance]["teams"][str(tn)] = team_obj
            match_obj: dict = {
                "start_frame": m.start_frame,
                "segment_ranges": [
                    {"start_frame": f, "segment": s} for f, s in m.segment_ranges
                ],
                "alliances": alliances,
            }
            if m.tba_match_key:
                match_obj["tba_match_key"] = m.tba_match_key
            if m.tba_info:
                match_obj["tba_info"] = m.tba_info
            matches[m.match_id] = match_obj

        frame_scores_json = {
            str(f): [b, r] for f, (b, r) in sorted(self.frame_scores.items())
        }
        result: dict = {
            "video_source": self.video_source,
            "video_file": self.video_file,
            "fps": self.fps,
            "total_frames": self.total_frames,
            "matches": matches,
        }
        if frame_scores_json:
            result["frame_scores"] = frame_scores_json
        return result

    @classmethod
    def from_json(cls, data: dict) -> AnnotationModel:
        model = cls(
            video_source=data.get("video_source", ""),
            video_file=data.get("video_file", ""),
            fps=data.get("fps", 30.0),
            total_frames=data.get("total_frames", 0),
        )

        for mid, mdata in data.get("matches", {}).items():
            m = MatchData(match_id=mid, start_frame=mdata["start_frame"])
            m.tba_match_key = mdata.get("tba_match_key", "")
            m.tba_info = mdata.get("tba_info", {})
            for sr in mdata.get("segment_ranges", []):
                m.segment_ranges.append((sr["start_frame"], sr["segment"]))
            m.segment_ranges.sort(key=lambda x: x[0])
            for alliance_color, adata in mdata.get("alliances", {}).items():
                m.won_auto[alliance_color] = adata.get("won_auto", False)
                for tn_str, tdata in adata.get("teams", {}).items():
                    tn = int(tn_str)
                    td = TeamData(
                        team_number=tn,
                        alliance=alliance_color,
                    )
                    for cr in tdata.get("category_ranges", []):
                        td.category_ranges.append((cr["start_frame"], cr["category"]))
                    td.category_ranges.sort(key=lambda x: x[0])
                    for f_str, fc in tdata.get("frame_counts", {}).items():
                        td.frame_counts[int(f_str)] = fc["delta"]
                    m.teams[tn] = td
            model.matches.append(m)
        model.matches.sort(key=lambda x: x.start_frame)

        for f_str, pair in data.get("frame_scores", {}).items():
            model.frame_scores[int(f_str)] = (pair[0], pair[1])

        return model

    def save(self, path: str):
        dirname = os.path.dirname(path) or "."
        fd, tmp = tempfile.mkstemp(dir=dirname, suffix=".json")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self.to_json(), f, indent=2)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    @classmethod
    def load(cls, path: str) -> AnnotationModel:
        with open(path) as f:
            return cls.from_json(json.load(f))
