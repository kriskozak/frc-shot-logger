"""The Blue Alliance API client for fetching FRC match data."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import requests

TBA_BASE_URL = "https://www.thebluealliance.com/api/v3"
TBA_KEY_PATH = os.path.expanduser("~/.config/shot_logger/tba_key.txt")


@dataclass
class TBAMatchInfo:
    match_key: str
    blue_teams: list[int]
    red_teams: list[int]
    blue_score: int
    red_score: int
    blue_auto_points: int
    red_auto_points: int
    blue_teleop_points: int
    red_teleop_points: int
    video_url: str | None


def load_api_key() -> str | None:
    """Load TBA API key from config file. Returns None if not found."""
    if os.path.isfile(TBA_KEY_PATH):
        return open(TBA_KEY_PATH).read().strip()
    return None


def save_api_key(key: str):
    """Save TBA API key to config file."""
    os.makedirs(os.path.dirname(TBA_KEY_PATH), exist_ok=True)
    with open(TBA_KEY_PATH, "w") as f:
        f.write(key.strip())


def parse_tba_url(url: str) -> str | None:
    """Extract a TBA match key from a URL like thebluealliance.com/match/2026txman_qm7.

    Returns the match key string or None if not parseable.
    """
    m = re.search(r"thebluealliance\.com/match/([a-zA-Z0-9_]+)", url)
    if m:
        return m.group(1)
    # Also accept bare match keys
    if re.match(r"^\d{4}[a-z]+_[a-z]+\d+$", url):
        return url
    return None


class TBAClient:
    def __init__(self, api_key: str):
        self._session = requests.Session()
        self._session.headers["X-TBA-Auth-Key"] = api_key

    def _get(self, path: str) -> dict | list:
        resp = self._session.get(f"{TBA_BASE_URL}{path}")
        resp.raise_for_status()
        return resp.json()

    def get_match(self, match_key: str) -> TBAMatchInfo:
        """Fetch match data and return structured info."""
        data = self._get(f"/match/{match_key}")
        alliances = data.get("alliances", {})
        blue = alliances.get("blue", {})
        red = alliances.get("red", {})

        def team_nums(team_keys: list[str]) -> list[int]:
            return [int(k.replace("frc", "")) for k in team_keys]

        # Score breakdown varies by year; try common fields
        sb = data.get("score_breakdown") or {}
        blue_sb = sb.get("blue", {})
        red_sb = sb.get("red", {})

        # Try year-agnostic field names, fall back to 0
        blue_auto = blue_sb.get("autoPoints", blue_sb.get("auto_points", 0))
        red_auto = red_sb.get("autoPoints", red_sb.get("auto_points", 0))
        blue_teleop = blue_sb.get("teleopPoints", blue_sb.get("teleop_points", 0))
        red_teleop = red_sb.get("teleopPoints", red_sb.get("teleop_points", 0))

        # Extract video URL (prefer YouTube)
        video_url = None
        for v in data.get("videos", []):
            if v.get("type") == "youtube":
                video_url = f"https://www.youtube.com/watch?v={v['key']}"
                break

        return TBAMatchInfo(
            match_key=match_key,
            blue_teams=team_nums(blue.get("team_keys", [])),
            red_teams=team_nums(red.get("team_keys", [])),
            blue_score=blue.get("score", 0),
            red_score=red.get("score", 0),
            blue_auto_points=blue_auto,
            red_auto_points=red_auto,
            blue_teleop_points=blue_teleop,
            red_teleop_points=red_teleop,
            video_url=video_url,
        )

    def get_event_matches(self, event_key: str) -> list[dict]:
        """List all matches for an event."""
        return self._get(f"/event/{event_key}/matches")

    def search_match(self, event_key: str, comp_level: str, match_number: int) -> TBAMatchInfo | None:
        """Find a specific match by event, level, and number.

        comp_level: 'qm' (qual), 'sf' (semifinal), 'f' (final)
        """
        match_key = f"{event_key}_{comp_level}{match_number}"
        try:
            return self.get_match(match_key)
        except requests.HTTPError:
            return None
