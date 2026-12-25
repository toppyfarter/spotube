from __future__ import annotations

import colorsys
import json
import math
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


SPOTIFY_GREEN_HEX = "#1DB954"
LIGHT_THEME_GREEN_HEX = "#12843C"

CTRL_SCALE_MIN = 0.55
CTRL_SCALE_MAX = 1.00

REPEAT_CYCLE: tuple[str, ...] = ("off", "context", "track")

def rgb_to_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    return colorsys.rgb_to_hsv(
        max(0, min(255, int(r))) / 255.0,
        max(0, min(255, int(g))) / 255.0,
        max(0, min(255, int(b))) / 255.0,
    )


def hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    rf, gf, bf = colorsys.hsv_to_rgb(
        h % 1.0,
        max(0.0, min(1.0, float(s))),
        max(0.0, min(1.0, float(v))),
    )
    return (
        int(round(max(0.0, min(1.0, rf)) * 255)),
        int(round(max(0.0, min(1.0, gf)) * 255)),
        int(round(max(0.0, min(1.0, bf)) * 255)),
    )


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_rgb(color_hex: str, fallback: tuple[int, int, int] = (29, 185, 84)) -> tuple[int, int, int]:
    s = (color_hex or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _lin(c: int) -> float:
        v = max(0.0, min(1.0, c / 255.0))
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def boost_accent_rgb(rgb: tuple[int, int, int], light_theme: bool = False) -> tuple[int, int, int]:
    h, s, v = rgb_to_hsv(*rgb)
    if s < 0.08:
        base = hex_to_rgb(LIGHT_THEME_GREEN_HEX if light_theme else SPOTIFY_GREEN_HEX)
        return base
    if light_theme:
        accent = hsv_to_rgb(h, max(s, 0.72), min(max(v, 0.45), 0.62))
        if relative_luminance(accent) > 0.35:
            accent = hsv_to_rgb(h, max(s, 0.78), 0.48)
        return accent
    return hsv_to_rgb(h, max(s, 0.70), max(v, 0.80))


def pick_dominant_accent_rgb(
    pixels: list[tuple[int, int, int]],
    light_theme: bool = False,
) -> tuple[int, int, int]:
    if not pixels:
        return hex_to_rgb(LIGHT_THEME_GREEN_HEX if light_theme else SPOTIFY_GREEN_HEX)

    total_w = 0.0
    sum_r = 0.0
    sum_g = 0.0
    sum_b = 0.0
    fallback_r = 0.0
    fallback_g = 0.0
    fallback_b = 0.0

    for r, g, b in pixels:
        fallback_r += r
        fallback_g += g
        fallback_b += b
        _, s, v = rgb_to_hsv(r, g, b)
        if v < 0.12 or (v > 0.94 and s < 0.15):
            continue
        weight = 0.2 + (s ** 1.4) * 2.5 + (0.6 - abs(v - 0.55))
        weight = max(0.05, weight)
        sum_r += r * weight
        sum_g += g * weight
        sum_b += b * weight
        total_w += weight

    if total_w <= 0.0:
        n = float(len(pixels))
        avg = (int(round(fallback_r / n)), int(round(fallback_g / n)), int(round(fallback_b / n)))
    else:
        avg = (
            int(round(sum_r / total_w)),
            int(round(sum_g / total_w)),
            int(round(sum_b / total_w)),
        )
    return boost_accent_rgb(avg, light_theme=light_theme)


def ensure_contrast_hex(color_hex: str, light_theme: bool = False) -> str:
    return rgb_to_hex(boost_accent_rgb(hex_to_rgb(color_hex), light_theme=light_theme))


def lerp_rgb(
    start: tuple[int, int, int],
    end: tuple[int, int, int],
    t: float,
) -> tuple[int, int, int]:
    clamped = max(0.0, min(1.0, float(t)))
    return (
        int(round(start[0] + (end[0] - start[0]) * clamped)),
        int(round(start[1] + (end[1] - start[1]) * clamped)),
        int(round(start[2] + (end[2] - start[2]) * clamped)),
    )

def format_duration_sec(seconds: float) -> str:
    """Format seconds as M:SS or H:MM:SS cleanly."""
    if not math.isfinite(seconds) or seconds < 0:
        seconds = 0.0
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_duration_ms(ms: int | float) -> str:
    try:
        val = float(ms)
    except (TypeError, ValueError):
        return "0:00"
    return format_duration_sec(max(0.0, val) / 1000.0)


def clamp_seek_ratio(ratio: float) -> float:
    if not math.isfinite(ratio):
        return 0.0
    return max(0.0, min(1.0, float(ratio)))

def clamp_ctrl_scale(scale: float) -> float:
    try:
        val = float(scale)
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(val):
        return 1.0
    return max(CTRL_SCALE_MIN, min(CTRL_SCALE_MAX, val))


def compute_button_metrics(scale: float) -> dict[str, int]:
    s = clamp_ctrl_scale(scale)
    return {
        "icon_btn": max(15, int(round(24 * s))),
        "play_btn": max(18, int(round(28 * s))),
        "mini_btn": max(14, int(round(22 * s))),
        "spacing": max(0, int(round(2 * s))),
    }


def apply_split_drag_delta(
    start_scale: float,
    delta_x: float,
    natural_controls_width: float = 180.0,
) -> float:
    denom = max(60.0, float(natural_controls_width))
    return clamp_ctrl_scale(float(start_scale) - (float(delta_x) / denom))

def next_repeat_state(current: str) -> str:
    norm = (current or "off").strip().lower()
    try:
        idx = REPEAT_CYCLE.index(norm)
    except ValueError:
        return "context"
    return REPEAT_CYCLE[(idx + 1) % len(REPEAT_CYCLE)]


class OptimisticLock:

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._locks: dict[str, tuple[Any, float]] = {}

    def set(self, key: str, value: Any, duration_sec: float = 1.5) -> None:
        self._locks[key] = (value, self._clock() + max(0.0, float(duration_sec)))

    def resolve(self, key: str, polled_value: Any) -> Any:
        entry = self._locks.get(key)
        if entry is None:
            return polled_value
        expected, until = entry
        if polled_value == expected or self._clock() >= until:
            self._locks.pop(key, None)
            return polled_value
        return expected

    def is_locked(self, key: str) -> bool:
        entry = self._locks.get(key)
        if entry is None:
            return False
        if self._clock() >= entry[1]:
            self._locks.pop(key, None)
            return False
        return True

    def clear(self, key: str | None = None) -> None:
        if key is None:
            self._locks.clear()
        else:
            self._locks.pop(key, None)

@dataclass(frozen=True)
class AdaptivePollPolicy:
    active_interval_sec: float = 0.45
    idle_interval_sec: float = 1.50
    hidden_interval_sec: float = 4.00
    web_active_interval_sec: float = 3.00
    web_idle_interval_sec: float = 8.00
    web_hidden_interval_sec: float = 15.00

    def local_interval(self, *, is_playing: bool, is_visible: bool) -> float:
        if not is_visible:
            return self.hidden_interval_sec
        return self.active_interval_sec if is_playing else self.idle_interval_sec

    def web_interval(self, *, is_playing: bool, is_visible: bool) -> float:
        if not is_visible:
            return self.web_hidden_interval_sec
        return self.web_active_interval_sec if is_playing else self.web_idle_interval_sec

@dataclass(frozen=True)
class MonitorRect:
    x: int
    y: int
    width: int
    height: int
    scale_factor: float = 1.0

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def contains(self, px: int, py: int) -> bool:
        return self.x <= px < self.right and self.y <= py < self.bottom


def is_position_valid_on_monitors(x: int, y: int, monitors: list[MonitorRect]) -> bool:
    return any(m.contains(x, y) for m in monitors)


def scale_factor_at_position(
    x: int,
    y: int,
    monitors: list[MonitorRect],
    default_scale: float = 1.0,
) -> float:
    for m in monitors:
        if m.contains(x, y):
            return max(1.0, float(m.scale_factor))
    return max(1.0, float(default_scale))


def recompute_collapsed_y(
    saved_y: int,
    saved_height: int,
    collapsed_height_phys: int,
) -> int:

    safe_h = max(1, min(0x7FFF_FFFF, int(saved_height)))
    safe_collapsed = max(1, int(collapsed_height_phys))
    bottom = int(saved_y) + safe_h
    return bottom - safe_collapsed


def clamp_popup_geometry(
    *,
    anchor_center_x: int,
    bar_top_y: int,
    bar_bottom_y: int,
    popup_width: int,
    popup_height: int,
    screen_rect: MonitorRect,
    margin: int = 8,
    gap: int = 6,
) -> tuple[int, int, int, bool]:

    max_x = screen_rect.right - popup_width - margin
    min_x = screen_rect.x + margin
    if max_x < min_x:
        popup_x = screen_rect.x + margin
    else:
        desired_x = int(round(anchor_center_x - popup_width / 2.0))
        popup_x = max(min_x, min(desired_x, max_x))

    above_y = bar_top_y - popup_height - gap
    if above_y >= screen_rect.y + margin:
        popup_y = above_y
        placed_above = True
    else:
        below_y = bar_bottom_y + gap
        popup_y = min(below_y, max(screen_rect.y + margin, screen_rect.bottom - popup_height - margin))
        placed_above = False

    caret_x = max(14, min(popup_width - 14, int(round(anchor_center_x - popup_x))))
    return (popup_x, popup_y, caret_x, placed_above)

@dataclass
class CachedWidgetState:
    title: str = ""
    artist: str = ""
    album: str = ""
    track_url: str = ""
    artists: list[str] = field(default_factory=list)
    artist_urls: dict[str, str] = field(default_factory=dict)
    duration_sec: float = 0.0
    accent_hex: str = SPOTIFY_GREEN_HEX
    ctrl_scale: float = 1.0
    art_b64: str = ""
    win_x: int | None = None
    win_y: int | None = None
    win_w: int = 0
    win_h: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "artist": self.artist,
            "album": self.album,
            "track_url": self.track_url,
            "artists": list(self.artists),
            "artist_urls": dict(self.artist_urls),
            "duration_sec": float(self.duration_sec) if math.isfinite(self.duration_sec) else 0.0,
            "accent_hex": self.accent_hex,
            "ctrl_scale": clamp_ctrl_scale(self.ctrl_scale),
            "art_b64": self.art_b64,
            "win_x": self.win_x,
            "win_y": self.win_y,
            "win_w": max(0, int(self.win_w)),
            "win_h": max(0, int(self.win_h)),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CachedWidgetState":
        if not isinstance(raw, dict):
            return cls()
        def _opt_int(v: Any) -> int | None:
            if isinstance(v, bool) or v is None:
                return None
            try:
                return int(v)
            except (TypeError, ValueError):
                return None

        def _safe_int(v: Any, default: int = 0) -> int:
            out = _opt_int(v)
            return default if out is None else max(0, out)

        def _safe_float(v: Any, default: float = 0.0) -> float:
            if isinstance(v, bool):
                return default
            try:
                f = float(v)
                return f if math.isfinite(f) and f >= 0.0 else default
            except (TypeError, ValueError):
                return default

        raw_artists = raw.get("artists")
        artists = [str(a) for a in raw_artists if str(a).strip()] if isinstance(raw_artists, list) else []
        raw_urls = raw.get("artist_urls")
        artist_urls = (
            {str(k): str(v) for k, v in raw_urls.items() if str(k).strip()}
            if isinstance(raw_urls, dict)
            else {}
        )
        accent = str(raw.get("accent_hex") or SPOTIFY_GREEN_HEX)
        if not accent.startswith("#") or len(accent) not in (4, 7):
            accent = SPOTIFY_GREEN_HEX
        return cls(
            title=str(raw.get("title") or ""),
            artist=str(raw.get("artist") or ""),
            album=str(raw.get("album") or ""),
            track_url=str(raw.get("track_url") or ""),
            artists=artists,
            artist_urls=artist_urls,
            duration_sec=_safe_float(raw.get("duration_sec"), 0.0),
            accent_hex=accent,
            ctrl_scale=clamp_ctrl_scale(raw.get("ctrl_scale", 1.0)),
            art_b64=str(raw.get("art_b64") or ""),
            win_x=_opt_int(raw.get("win_x")),
            win_y=_opt_int(raw.get("win_y")),
            win_w=_safe_int(raw.get("win_w"), 0),
            win_h=_safe_int(raw.get("win_h"), 0),
        )


class WidgetCacheStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def load(self) -> CachedWidgetState:
        if not self.path.is_file():
            return CachedWidgetState()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return CachedWidgetState.from_dict(data)
        except Exception:
            return CachedWidgetState()

    def save(self, state: CachedWidgetState) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(state.to_dict(), indent=2)
            fd, tmp_name = tempfile.mkstemp(
                prefix=".tb_cache_",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                os.replace(tmp_name, self.path)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
            return True
        except Exception:
            return False

def rank_search_tracks(tracks: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """Light client-side boost placing exact/prefix title matches first."""
    q = (query or "").strip().lower()
    if not q:
        return list(tracks)

    def _score(item: dict[str, Any]) -> tuple[int, int]:
        title = str(item.get("name") or item.get("title") or "").strip().lower()
        if title == q:
            return (0, len(title))
        if title.startswith(q):
            return (1, len(title))
        if q in title:
            return (2, len(title))
        return (3, len(title))

    return sorted(tracks, key=_score)
