"""Channel phase-out rule: a falling share of a channel's videos stays visible.

Pure functions, no I/O. A video is visible while share > hide_key, where hide_key is a
fixed number in [0, 1) made from the video id and the start time. The share only falls,
so a hidden video never returns, and nothing needs to be stored per video.
"""

import hashlib
from typing import Optional


def share(now: float, started_at: float, ends_at: float) -> float:
    """Linear share of the channel still visible, clamped to [0, 1]."""
    if ends_at <= started_at:
        return 0.0
    return max(0.0, min(1.0, 1.0 - (now - started_at) / (ends_at - started_at)))


def hide_key(video_id: str, started_at: float) -> float:
    """Stable pseudo-random number in [0, 1) for a video in one phase-out."""
    digest = hashlib.sha256(f"{started_at}:{video_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def is_hidden(video_id: str, now: float, started_at: float, ends_at: float) -> bool:
    return not (share(now, started_at, ends_at) > hide_key(video_id, started_at))


def visible_pct(now: float, started_at: float, ends_at: float) -> int:
    return round(share(now, started_at, ends_at) * 100)


def match(phaseouts: list[dict], channel_name: Optional[str],
          channel_id: Optional[str]) -> Optional[dict]:
    """The phase-out for a channel: by channel id first, then by name (case-insensitive)."""
    if channel_id:
        for p in phaseouts:
            if p.get("channel_id") and p["channel_id"] == channel_id:
                return p
    name = (channel_name or "").casefold()
    if name:
        for p in phaseouts:
            if p["channel_name"].casefold() == name:
                return p
    return None


def is_video_hidden(video: dict, phaseouts: list[dict], now: float) -> bool:
    """Is this video hidden by any phase-out in the list?"""
    p = match(phaseouts, video.get("channel_name"), video.get("channel_id"))
    return bool(p) and is_hidden(video.get("video_id", ""), now, p["started_at"], p["ends_at"])


def filter_videos(videos: list[dict], phaseouts: list[dict], now: float) -> list[dict]:
    """Drop hidden videos. With no phase-outs the list is returned unchanged."""
    if not phaseouts:
        return videos
    return [v for v in videos if not is_video_hidden(v, phaseouts, now)]
