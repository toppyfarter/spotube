from __future__ import annotations

import base64
import math
import os
import re
import sys
import threading
import time
import webbrowser
from typing import Any, Callable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSlider,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.spotify_media import (
    SpotifyMediaMonitor,
    SpotifyTrackState,
    attach_window_to_taskbar,
    detach_window_from_taskbar,
    get_player_mode,
    get_spotify_app_volume,
    get_taskbar_hwnd,
    get_tray_notify_width,
    get_windows_taskbar_rect,
    is_attached_to_taskbar,
    is_foreground_fullscreen,
    keep_taskbar_overlay_on_top,
    launch_spotify,
    open_spotify_artist,
    seek_smtc_position,
    send_media_command,
    set_player_mode,
    set_smtc_repeat,
    set_smtc_shuffle,
    set_spotify_app_volume,
    split_artist_credits,
    toggle_spotify_like_hotkey,
)
from core.spotify_web_api import ApiResult, SpotifyWebApiClient
from ui.fluent import PALETTES, ThemeMode, animate_window_fade_in
from ui.taskbar_widget_helpers import (
    AdaptivePollPolicy,
    CachedWidgetState,
    LIGHT_THEME_GREEN_HEX,
    MonitorRect,
    OptimisticLock,
    SPOTIFY_GREEN_HEX,
    WidgetCacheStore,
    apply_split_drag_delta,
    clamp_ctrl_scale,
    clamp_popup_geometry,
    clamp_seek_ratio,
    compute_button_metrics,
    ensure_contrast_hex,
    format_duration_sec,
    hex_to_rgb,
    lerp_rgb,
    next_repeat_state,
    pick_dominant_accent_rgb,
    rank_search_tracks,
    rgb_to_hex,
)

SPOTIFY_GREEN = SPOTIFY_GREEN_HEX


def _default_cache_path():
    try:
        from core.config import get_data_dir

        return get_data_dir() / "spotify_taskbar_cache.json"
    except Exception:
        from pathlib import Path

        return Path.home() / ".spotube" / "spotify_taskbar_cache.json"


def _extract_track_id(track_url: str) -> str:
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    return m.group(1) if m else ""


def _extract_accent_from_bytes(data: bytes | None, light_theme: bool) -> str:
    """Sample album artwork into a small grid and return a vivid, contrast-safe hex color."""
    fallback = LIGHT_THEME_GREEN_HEX if light_theme else SPOTIFY_GREEN_HEX
    if not data:
        return fallback
    img = QImage.fromData(data)
    if img.isNull():
        return fallback
    tiny = img.scaled(16, 16, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    pixels: list[tuple[int, int, int]] = []
    for y in range(tiny.height()):
        for x in range(tiny.width()):
            c = tiny.pixelColor(x, y)
            if c.alpha() >= 128:
                pixels.append((c.red(), c.green(), c.blue()))
    if not pixels:
        return fallback
    return rgb_to_hex(pick_dominant_accent_rgb(pixels, light_theme=light_theme))


def _open_spotify_track(
    title: str, artist: str = "", track_url: str = "", album: str = ""
) -> bool:
    """Open the currently playing track's direct Playlist, Single/Album, or Track page in Spotify."""
    clean_title = (title or "").strip()
    clean_artist = (artist or "").strip()
    if not clean_title or clean_title.lower() == "spotify":
        return False

    raw_url = (track_url or "").strip()
    pl_m = re.search(r"(?:spotify:playlist:|/playlist/)([A-Za-z0-9]{22})", raw_url)
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", raw_url)
    album_m = re.search(r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", raw_url)

    if not pl_m:
        try:
            from core.auto_detector import _recheck_song_in_spotify_playlists

            sp_hint = f"{clean_artist} - {clean_title}" if clean_artist else clean_title
            hints = [album] if (album or "").strip() else []
            matched_pl = _recheck_song_in_spotify_playlists(
                sp_hint,
                f"https://open.spotify.com/track/{m.group(1)}" if m else raw_url or None,
                hints,
                view_kind="playlist",
            )
            if matched_pl:
                found_pl = re.search(
                    r"(?:spotify:playlist:|/playlist/)([A-Za-z0-9]{22})", matched_pl
                )
                found_alb = re.search(
                    r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", matched_pl
                )
                if found_pl:
                    pl_m = found_pl
                elif found_alb and not album_m:
                    album_m = found_alb
        except Exception:
            pass

    if not pl_m and not m and not album_m:
        try:
            from core.spotify_resolver import resolve_artist_credits

            _, _, resolved_url = resolve_artist_credits(
                clean_title,
                clean_artist,
                album_hint=(album or "").strip(),
            )
            if resolved_url:
                raw_url = resolved_url.strip()
                m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", raw_url)
                album_m = re.search(r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", raw_url)
        except Exception:
            pass

    if not pl_m and not album_m and m:
        try:
            from core.spotify_resolver import resolve_track_album_url

            resolved_album = resolve_track_album_url(
                f"https://open.spotify.com/track/{m.group(1)}"
            )
            if resolved_album:
                album_m = re.search(
                    r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", resolved_album
                )
        except Exception:
            pass

    if pl_m:
        pid = pl_m.group(1)
        target_uri = f"spotify:playlist:{pid}"
        fallback_url = f"https://open.spotify.com/playlist/{pid}"
    elif album_m:
        aid = album_m.group(1)
        target_uri = f"spotify:album:{aid}"
        fallback_url = f"https://open.spotify.com/album/{aid}"
    elif m:
        tid = m.group(1)
        target_uri = f"spotify:track:{tid}"
        fallback_url = f"https://open.spotify.com/track/{tid}"
    else:
        return False

    if sys.platform == "win32":
        try:
            os.startfile(target_uri)  # type: ignore[attr-defined]
            return True
        except OSError:
            try:
                os.startfile(fallback_url)  # type: ignore[attr-defined]
                return True
            except OSError:
                return False
    try:
        return bool(webbrowser.open(fallback_url))
    except Exception:
        return False


def _screen_monitor_rect(screen) -> MonitorRect:
    geo = screen.geometry()
    return MonitorRect(
        x=int(geo.x()),
        y=int(geo.y()),
        width=int(geo.width()),
        height=int(geo.height()),
        scale_factor=max(1.0, float(screen.devicePixelRatio())),
    )


def _find_screen_for_rect(tb_rect: tuple[int, int, int, int] | None):
    screens = QApplication.screens()
    if tb_rect is not None and screens:
        cx = (tb_rect[0] + tb_rect[2]) // 2
        cy = (tb_rect[1] + tb_rect[3]) // 2
        for scr in screens:
            geo = scr.geometry()
            dpr = max(1.0, float(scr.devicePixelRatio()))
            if (
                geo.x() * dpr <= cx <= (geo.x() + geo.width()) * dpr
                and geo.y() * dpr <= cy <= (geo.y() + geo.height()) * dpr
            ):
                return scr
    return QApplication.primaryScreen()


# ---------------------------------------------------------------------------
# Vector Equalizer Bars (animated while playing)
# ---------------------------------------------------------------------------


class _EqualizerBars(QWidget):
    """Subtle animated 3-bar equalizer inspired by the reference widget's active indicator."""

    def __init__(self, width: int = 12, height: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accent = QColor(SPOTIFY_GREEN)
        self._active = False
        self._phase = 0.0
        self.setFixedSize(width, height)
        self._timer = QTimer(self)
        self._timer.setInterval(75)
        self._timer.timeout.connect(self._tick)

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self.update()

    def set_active(self, active: bool) -> None:
        flag = bool(active)
        if self._active == flag:
            return
        self._active = flag
        if flag and not self._timer.isActive():
            self._timer.start()
        elif not flag and self._timer.isActive():
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._phase += 0.34
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._accent)
        w = float(self.width())
        h = float(self.height())
        bar_w = max(1.8, (w - 4.0) / 3.0)
        gap = max(1.2, (w - 3.0 * bar_w) / 2.0)
        offsets = (0.0, 2.1, 4.2)
        static_fracs = (0.38, 0.72, 0.50)
        for i in range(3):
            if self._active:
                frac = 0.28 + 0.68 * (0.5 + 0.5 * math.sin(self._phase + offsets[i]))
            else:
                frac = static_fracs[i]
            bh = max(2.0, h * frac)
            x = i * (bar_w + gap)
            y = h - bh
            painter.drawRoundedRect(QRectF(x, y, bar_w, bh), bar_w / 2.0, bar_w / 2.0)


# ---------------------------------------------------------------------------
# Vector Icon Button (supports playback + extra Spotify Connect actions)
# ---------------------------------------------------------------------------


class _TaskbarIconButton(QPushButton):
    """Compact vector-icon button with hover/press animations & dynamic accent states."""

    def __init__(self, icon_kind: str, size: int = 26, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_kind = icon_kind
        self._theme: ThemeMode = "dark"
        self._accent = QColor(SPOTIFY_GREEN)
        self._active = False
        self._hover_t = 0.0
        self._press_t = 0.0

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(130)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setDuration(90)
        self._press_anim.setEasingCurve(QEasingCurve.OutCubic)

        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = max(0.0, min(1.0, float(val)))
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def get_press_t(self) -> float:
        return self._press_t

    def set_press_t(self, val: float) -> None:
        self._press_t = max(0.0, min(1.0, float(val)))
        self.update()

    press_t = Property(float, get_press_t, set_press_t)

    def set_icon_kind(self, kind: str) -> None:
        if self._icon_kind != kind:
            self._icon_kind = kind
            self.update()

    def set_active(self, active: bool) -> None:
        flag = bool(active)
        if self._active != flag:
            self._active = flag
            self.update()

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self.update()

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self.update()

    def _anim_to(self, anim: QPropertyAnimation, current: float, target: float) -> None:
        anim.stop()
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event) -> None:
        self._anim_to(self._hover_anim, self._hover_t, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim_to(self._hover_anim, self._hover_t, 0.0)
        self._anim_to(self._press_anim, self._press_t, 0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._anim_to(self._press_anim, self._press_t, 1.0)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._anim_to(self._press_anim, self._press_t, 0.0)
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        alpha = int(round(28 * self._hover_t + 26 * self._press_t))
        if alpha > 0:
            bg = QColor(p["text"])
            bg.setAlpha(min(64, alpha))
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 6, 6)

        is_primary = self._icon_kind in ("play", "pause")
        if self._active:
            fg = QColor(self._accent)
        else:
            base_fg = QColor(p["text"]) if is_primary else QColor(p["text_sec"])
            hover_fg = QColor(p["text"])
            t = self._hover_t
            fg = QColor(
                int(base_fg.red() + (hover_fg.red() - base_fg.red()) * t),
                int(base_fg.green() + (hover_fg.green() - base_fg.green()) * t),
                int(base_fg.blue() + (hover_fg.blue() - base_fg.blue()) * t),
            )

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        scale = 1.0 - 0.10 * self._press_t
        r = min(self.width(), self.height()) * 0.27 * scale

        kind = self._icon_kind
        if kind == "play":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            tri = QPainterPath()
            tri.moveTo(cx - r * 0.55, cy - r * 0.90)
            tri.lineTo(cx + r * 0.95, cy)
            tri.lineTo(cx - r * 0.55, cy + r * 0.90)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif kind == "pause":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            bw = max(2.2, r * 0.42)
            bh = r * 1.65
            gap = max(2.2, r * 0.42)
            painter.drawRoundedRect(QRectF(cx - gap / 2.0 - bw, cy - bh / 2.0, bw, bh), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(cx + gap / 2.0, cy - bh / 2.0, bw, bh), 1.0, 1.0)
        elif kind == "prev":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            bw = max(1.8, r * 0.28)
            bh = r * 1.45
            painter.drawRoundedRect(QRectF(cx - r * 0.95, cy - bh / 2.0, bw, bh), 0.8, 0.8)
            tri = QPainterPath()
            tri.moveTo(cx + r * 0.85, cy - bh / 2.0)
            tri.lineTo(cx - r * 0.52, cy)
            tri.lineTo(cx + r * 0.85, cy + bh / 2.0)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif kind == "next":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            bw = max(1.8, r * 0.28)
            bh = r * 1.45
            painter.drawRoundedRect(QRectF(cx + r * 0.95 - bw, cy - bh / 2.0, bw, bh), 0.8, 0.8)
            tri = QPainterPath()
            tri.moveTo(cx - r * 0.85, cy - bh / 2.0)
            tri.lineTo(cx + r * 0.52, cy)
            tri.lineTo(cx - r * 0.85, cy + bh / 2.0)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif kind == "like":
            heart = QPainterPath()
            hs = r * 0.92
            heart.moveTo(cx, cy + hs * 0.86)
            heart.cubicTo(cx - hs * 1.25, cy + hs * 0.08, cx - hs * 1.15, cy - hs * 0.92, cx, cy - hs * 0.30)
            heart.cubicTo(cx + hs * 1.15, cy - hs * 0.92, cx + hs * 1.25, cy + hs * 0.08, cx, cy + hs * 0.86)
            if self._active:
                painter.setPen(Qt.NoPen)
                painter.setBrush(fg)
                painter.drawPath(heart)
            else:
                painter.setPen(QPen(fg, max(1.3, r * 0.22), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(Qt.NoBrush)
                painter.drawPath(heart)
        elif kind == "shuffle":
            pen = QPen(fg, max(1.25, r * 0.21), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            w = r * 0.92
            h = r * 0.56
            p1 = QPainterPath()
            p1.moveTo(cx - w, cy + h)
            p1.cubicTo(cx - w * 0.2, cy + h, cx + w * 0.2, cy - h, cx + w, cy - h)
            painter.drawPath(p1)
            p2 = QPainterPath()
            p2.moveTo(cx - w, cy - h)
            p2.cubicTo(cx - w * 0.2, cy - h, cx + w * 0.2, cy + h, cx + w, cy + h)
            painter.drawPath(p2)
            # Arrow heads
            ah = r * 0.30
            painter.drawLine(QPointF(cx + w - ah, cy - h - ah * 0.8), QPointF(cx + w, cy - h))
            painter.drawLine(QPointF(cx + w - ah, cy - h + ah * 0.8), QPointF(cx + w, cy - h))
            painter.drawLine(QPointF(cx + w - ah, cy + h - ah * 0.8), QPointF(cx + w, cy + h))
            painter.drawLine(QPointF(cx + w - ah, cy + h + ah * 0.8), QPointF(cx + w, cy + h))
            if self._active:
                painter.setPen(Qt.NoPen)
                painter.setBrush(fg)
                painter.drawEllipse(QPointF(cx, cy + r * 1.18), 1.4, 1.4)
        elif kind in ("repeat", "repeat_one"):
            pen = QPen(fg, max(1.25, r * 0.21), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            w = r * 0.88
            h = r * 0.55
            box = QRectF(cx - w, cy - h, 2 * w, 2 * h)
            painter.drawRoundedRect(box, h * 0.6, h * 0.6)
            # Arrow notch on top-right
            ah = r * 0.26
            painter.drawLine(QPointF(cx + w * 0.25 - ah, cy - h - ah * 0.8), QPointF(cx + w * 0.25, cy - h))
            painter.drawLine(QPointF(cx + w * 0.25 - ah, cy - h + ah * 0.8), QPointF(cx + w * 0.25, cy - h))
            if kind == "repeat_one":
                f = QFont("Segoe UI Variable Text", max(5, int(round(r * 0.92))))
                f.setBold(True)
                painter.setFont(f)
                painter.drawText(box, Qt.AlignCenter, "1")
            if self._active:
                painter.setPen(Qt.NoPen)
                painter.setBrush(fg)
                painter.drawEllipse(QPointF(cx, cy + r * 1.18), 1.4, 1.4)
        elif kind == "devices":
            pen = QPen(fg, max(1.25, r * 0.21), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            w = r * 0.95
            h = r * 0.72
            painter.drawRoundedRect(QRectF(cx - w, cy - h, w * 2, h * 1.75), 1.6, 1.6)
            # Cast arcs bottom-left
            for rad in (r * 0.45, r * 0.82):
                painter.drawArc(
                    QRectF(cx - w - rad, cy + h * 0.75 - rad, rad * 2, rad * 2),
                    0,
                    90 * 16,
                )
        elif kind == "playlists":
            pen = QPen(fg, max(1.3, r * 0.22), Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            w = r * 0.92
            painter.drawLine(QPointF(cx - w, cy - r * 0.56), QPointF(cx + w * 0.65, cy - r * 0.56))
            painter.drawLine(QPointF(cx - w, cy), QPointF(cx + w * 0.65, cy))
            painter.drawLine(QPointF(cx - w, cy + r * 0.56), QPointF(cx + w * 0.15, cy + r * 0.56))
            # Mini note stem
            painter.drawLine(QPointF(cx + w * 0.82, cy - r * 0.05), QPointF(cx + w * 0.82, cy + r * 0.62))
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(cx + w * 0.62, cy + r * 0.65), r * 0.24, r * 0.20)
        elif kind == "close":
            pen = QPen(fg, max(1.35, r * 0.24), Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            d = r * 0.62
            painter.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            painter.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))
        elif kind == "volume":
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            speaker = QPainterPath()
            speaker.moveTo(cx - r * 0.85, cy - r * 0.34)
            speaker.lineTo(cx - r * 0.42, cy - r * 0.34)
            speaker.lineTo(cx + r * 0.08, cy - r * 0.78)
            speaker.lineTo(cx + r * 0.08, cy + r * 0.78)
            speaker.lineTo(cx - r * 0.42, cy + r * 0.34)
            speaker.lineTo(cx - r * 0.85, cy + r * 0.34)
            speaker.closeSubpath()
            painter.drawPath(speaker)
            pen = QPen(fg, max(1.25, r * 0.20), Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for rad in (r * 0.42, r * 0.78):
                painter.drawArc(
                    QRectF(cx + r * 0.08 - rad * 0.45, cy - rad, rad * 1.4, rad * 2),
                    -42 * 16,
                    84 * 16,
                )


# ---------------------------------------------------------------------------
# Draggable Internal Split Handle (title vs. controls ratio)
# ---------------------------------------------------------------------------


class _SplitHandle(QWidget):
    """Thin drag handle trading horizontal space between track info & playback controls."""

    drag_delta = Signal(float)
    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accent = QColor(SPOTIFY_GREEN)
        self._hovered = False
        self._dragging = False
        self._drag_start_x = 0.0
        self.setFixedWidth(7)
        self.setCursor(Qt.SplitHCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip("Drag to resize title vs. buttons")

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_start_x = event.globalPosition().x()
            self.drag_started.emit()
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            dx = event.globalPosition().x() - self._drag_start_x
            self.drag_delta.emit(dx)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            self.drag_finished.emit()
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        cx = self.width() / 2.0
        if self._dragging or self._hovered:
            col = QColor(self._accent)
            col.setAlpha(235 if self._dragging else 190)
            bar_w = 2.5 if self._dragging else 2.0
            bar_h = min(self.height() - 10.0, 22.0)
        else:
            col = QColor(255, 255, 255, 34)
            bar_w = 1.5
            bar_h = min(self.height() - 16.0, 14.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(col)
        painter.drawRoundedRect(
            QRectF(cx - bar_w / 2.0, (self.height() - bar_h) / 2.0, bar_w, bar_h),
            bar_w / 2.0,
            bar_w / 2.0,
        )


# ---------------------------------------------------------------------------
# Album Art Badge (with optional accent ring glow)
# ---------------------------------------------------------------------------


class _SpotifyArtBadge(QWidget):
    """Rounded album art thumbnail with Spotify emblem fallback and subtle accent border."""

    def __init__(self, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._accent = QColor(SPOTIFY_GREEN)
        self.setFixedSize(size, size)

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self.update()

    def set_thumbnail_bytes(self, data: bytes | None) -> None:
        if not data:
            if self._pixmap is not None:
                self._pixmap = None
                self.update()
            return
        img = QImage.fromData(data)
        if img.isNull():
            return
        target = self.width() * 2
        scaled = img.scaled(
            target,
            target,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation,
        )
        cx = max(0, (scaled.width() - target) // 2)
        cy = max(0, (scaled.height() - target) // 2)
        cropped = scaled.copy(cx, cy, target, target)
        self._pixmap = QPixmap.fromImage(cropped)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = QRectF(0, 0, self.width(), self.height())

        clip = QPainterPath()
        clip.addRoundedRect(rect, 6.0, 6.0)
        painter.setClipPath(clip)

        if self._pixmap is not None and not self._pixmap.isNull():
            painter.drawPixmap(rect, self._pixmap, QRectF(self._pixmap.rect()))
            painter.setClipping(False)
            ring = QColor(self._accent)
            ring.setAlpha(95)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ring, 1.0))
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 6.0, 6.0)
            return

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(SPOTIFY_GREEN))
        painter.drawRoundedRect(rect, 6.0, 6.0)

        cx = rect.center().x()
        cy = rect.center().y()
        s = self.width() / 26.0
        pen = QPen(QColor("#0B0B0B"), 1.75 * s, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        for dy, half_w, curve in ((-3.4, 6.1, -1.7), (0.2, 5.1, -1.5), (3.6, 4.2, -1.2)):
            path = QPainterPath()
            path.moveTo(cx - half_w * s, cy + (dy + 0.6) * s)
            path.quadTo(cx, cy + (dy + curve) * s, cx + half_w * s, cy + (dy + 0.6) * s)
            painter.drawPath(path)


# ---------------------------------------------------------------------------
# Track Info Widget (preserves Spotube's clickable full artist credits + dynamic accent)
# ---------------------------------------------------------------------------


class _TrackInfoWidget(QWidget):
    """Displays title and FULL credited artist list where every artist is clickable."""

    artist_clicked = Signal(str, str)  # (artist_name, artist_url)
    title_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = "Spotify"
        self._artists: tuple[str, ...] = ()
        self._artist_urls: dict[str, str] = {}
        self._track_url = ""
        self._fallback_artist_label = "Not playing"
        self._time_label = ""
        self._show_time = True
        self._theme: ThemeMode = "dark"
        self._accent = QColor(SPOTIFY_GREEN)
        self._font_size = 10
        self._show_artist = True
        self._hovered_artist_idx = -1
        self._hovered_title = False
        self._artist_hit_rects: list[tuple[int, str, QRectF]] = []
        self._title_hit_rect = QRectF()
        self._scroll_offset = 0.0
        self._scroll_dir = 1
        self._scroll_pause_ticks = 30
        self._is_hovering = False

        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)
        self.setMinimumWidth(64)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(40)
        self._scroll_timer.timeout.connect(self._tick_scroll)

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self.update()

    def set_time_label(self, label: str, show_time: bool = True) -> None:
        clean = (label or "").strip()
        if clean != self._time_label or bool(show_time) != self._show_time:
            self._time_label = clean
            self._show_time = bool(show_time)
            self.update()

    def set_track(
        self,
        title: str,
        artists: tuple[str, ...],
        artist_urls: dict[str, str] | None = None,
        fallback_artist: str = "",
        track_url: str = "",
    ) -> None:
        self._title = title or "Spotify"
        self._artists = tuple(a for a in artists if a.strip())
        self._artist_urls = dict(artist_urls or {})
        self._track_url = (track_url or "").strip()
        self._fallback_artist_label = fallback_artist or ""
        self._scroll_offset = 0.0
        self._scroll_dir = 1
        self._scroll_pause_ticks = 30
        self._hovered_artist_idx = -1
        self._hovered_title = False
        self.setCursor(Qt.ArrowCursor)

        full_credits = ", ".join(self._artists) if self._artists else self._fallback_artist_label
        tip = f"{self._title}\n{full_credits}" if full_credits else self._title
        self.setToolTip(tip)
        self._sync_scroll_timer()
        self.update()

    def _has_direct_track_url(self) -> bool:
        return bool(
            re.search(
                r"(?:spotify:(?:track|album|playlist):|/(?:track|album|playlist)/)[A-Za-z0-9]{22}",
                self._track_url,
            )
        )

    def _has_direct_artist_url(self, artist_name: str) -> bool:
        raw = (self._artist_urls.get(artist_name) or "").strip()
        return bool(re.search(r"(?:spotify:artist:|/artist/)[A-Za-z0-9]{22}", raw))

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self.update()

    def set_style_options(self, font_size: int, show_artist: bool) -> None:
        self._font_size = max(8, min(14, int(font_size)))
        self._show_artist = bool(show_artist)
        self._sync_scroll_timer()
        self.update()

    def _artist_font(self) -> QFont:
        return QFont("Segoe UI Variable Text", max(7, self._font_size - 1))

    def _total_artist_width(self) -> float:
        if not self._artists:
            return 0.0
        fm = QFontMetrics(self._artist_font())
        return float(fm.horizontalAdvance(", ".join(self._artists)))

    def _artist_viewport_width(self) -> float:
        if self._show_time and self._time_label and self.width() >= 135:
            fm = QFontMetrics(QFont("Segoe UI Variable Text", max(7, self._font_size - 2)))
            return max(24.0, float(self.width()) - fm.horizontalAdvance(self._time_label) - 8.0)
        return float(self.width())

    def _sync_scroll_timer(self) -> None:
        vp_w = self._artist_viewport_width()
        needs_scroll = (
            self._show_artist
            and bool(self._artists)
            and vp_w > 20
            and self._total_artist_width() > vp_w + 2
        )
        if needs_scroll and not self._scroll_timer.isActive():
            self._scroll_timer.start()
        elif not needs_scroll and self._scroll_timer.isActive():
            self._scroll_timer.stop()
            self._scroll_offset = 0.0

    def _tick_scroll(self) -> None:
        if self._is_hovering or not self._artists:
            return
        overflow = self._total_artist_width() - self._artist_viewport_width()
        if overflow <= 2:
            self._scroll_offset = 0.0
            self._scroll_timer.stop()
            return
        if self._scroll_pause_ticks > 0:
            self._scroll_pause_ticks -= 1
            return
        self._scroll_offset += 0.85 * self._scroll_dir
        if self._scroll_offset >= overflow + 8:
            self._scroll_offset = overflow + 8
            self._scroll_dir = -1
            self._scroll_pause_ticks = 35
        elif self._scroll_offset <= 0:
            self._scroll_offset = 0.0
            self._scroll_dir = 1
            self._scroll_pause_ticks = 35
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_scroll_timer()

    def enterEvent(self, event) -> None:
        self._is_hovering = True
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._is_hovering = False
        if self._hovered_artist_idx != -1 or self._hovered_title:
            self._hovered_artist_idx = -1
            self._hovered_title = False
            self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        hit_idx = -1
        for idx, _name, rect in self._artist_hit_rects:
            if rect.contains(pos):
                hit_idx = idx
                break
        hit_title = hit_idx == -1 and not self._title_hit_rect.isEmpty() and self._title_hit_rect.contains(pos)
        if hit_idx != self._hovered_artist_idx or hit_title != self._hovered_title:
            self._hovered_artist_idx = hit_idx
            self._hovered_title = hit_title
            self.setCursor(Qt.PointingHandCursor if (hit_idx != -1 or hit_title) else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            pos = event.position()
            for _idx, name, rect in self._artist_hit_rects:
                if rect.contains(pos):
                    self.artist_clicked.emit(name, self._artist_urls.get(name, ""))
                    super().mouseReleaseEvent(event)
                    return
            if not self._title_hit_rect.isEmpty() and self._title_hit_rect.contains(pos):
                self.title_clicked.emit()
                super().mouseReleaseEvent(event)
                return
            self.artist_clicked.emit("", "")
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        w = self.width()
        h = self.height()
        self._artist_hit_rects = []
        self._title_hit_rect = QRectF()

        title_font = QFont("Segoe UI Variable Text", self._font_size)
        title_font.setWeight(QFont.DemiBold)
        artist_font = self._artist_font()
        time_font = QFont("Segoe UI Variable Text", max(7, self._font_size - 2))

        title_fm = QFontMetrics(title_font)
        artist_fm = QFontMetrics(artist_font)
        time_fm = QFontMetrics(time_font)

        has_artist_line = self._show_artist and (bool(self._artists) or bool(self._fallback_artist_label))
        show_inline_time = self._show_time and bool(self._time_label) and w >= 135
        time_w = float(time_fm.horizontalAdvance(self._time_label) + 6.0) if show_inline_time else 0.0
        accent_col = QColor(self._accent)

        if has_artist_line:
            t_h = title_fm.height()
            a_h = artist_fm.height()
            gap = 0 if (t_h + a_h) > h else min(2, max(0, h - t_h - a_h))
            total_h = t_h + gap + a_h
            top_y = (h - total_h) / 2.0

            t_elided = title_fm.elidedText(self._title, Qt.ElideRight, w)
            t_w = min(float(w), float(title_fm.horizontalAdvance(t_elided)))
            can_click_title = self._has_direct_track_url()
            if can_click_title:
                self._title_hit_rect = QRectF(0, top_y, t_w, t_h)
            is_title_hov = can_click_title and self._hovered_title
            draw_title_font = QFont(title_font)
            draw_title_font.setUnderline(is_title_hov)
            painter.setFont(draw_title_font)
            painter.setPen(accent_col if is_title_hov else QColor(p["text"]))
            painter.drawText(QRectF(0, top_y, w, t_h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)

            artist_y = top_y + t_h + gap
            artist_clip_w = max(24.0, float(w) - time_w)

            painter.save()
            painter.setClipRect(QRectF(0, artist_y - 1, artist_clip_w, a_h + 2))
            painter.setFont(artist_font)

            if self._artists:
                x_cursor = -self._scroll_offset
                sep_text = ", "
                sep_w = float(artist_fm.horizontalAdvance(sep_text))
                base_col = QColor(p["text_sec"])
                base_col.setAlpha(235)

                for idx, name in enumerate(self._artists):
                    nw = float(artist_fm.horizontalAdvance(name))
                    hit_rect = QRectF(x_cursor, artist_y, nw, a_h)
                    can_click_artist = self._has_direct_artist_url(name)
                    if can_click_artist:
                        visible_hit = hit_rect.intersected(QRectF(0, artist_y, artist_clip_w, a_h))
                        if not visible_hit.isEmpty():
                            self._artist_hit_rects.append((idx, name, visible_hit))

                    is_hov = can_click_artist and idx == self._hovered_artist_idx
                    draw_font = QFont(artist_font)
                    draw_font.setUnderline(is_hov)
                    painter.setFont(draw_font)
                    painter.setPen(accent_col if is_hov else base_col)
                    painter.drawText(hit_rect, Qt.AlignVCenter | Qt.AlignLeft, name)
                    x_cursor += nw

                    if idx < len(self._artists) - 1:
                        painter.setFont(artist_font)
                        painter.setPen(base_col)
                        painter.drawText(QRectF(x_cursor, artist_y, sep_w, a_h), Qt.AlignVCenter | Qt.AlignLeft, sep_text)
                        x_cursor += sep_w
            else:
                painter.setPen(QColor(p["text_sec"]))
                a_elided = artist_fm.elidedText(self._fallback_artist_label, Qt.ElideRight, int(artist_clip_w))
                painter.drawText(QRectF(0, artist_y, artist_clip_w, a_h), Qt.AlignVCenter | Qt.AlignLeft, a_elided)

            painter.restore()

            if show_inline_time:
                tcol = QColor(p["text_muted"])
                tcol.setAlpha(210)
                painter.setFont(time_font)
                painter.setPen(tcol)
                painter.drawText(
                    QRectF(w - time_w, artist_y, time_w, a_h),
                    Qt.AlignVCenter | Qt.AlignRight,
                    self._time_label,
                )
        else:
            t_elided = title_fm.elidedText(self._title, Qt.ElideRight, w)
            t_h = title_fm.height()
            t_w = min(float(w), float(title_fm.horizontalAdvance(t_elided)))
            can_click_title = self._has_direct_track_url()
            if can_click_title:
                self._title_hit_rect = QRectF(0, (h - t_h) / 2.0, t_w, t_h)
            is_title_hov = can_click_title and self._hovered_title
            draw_title_font = QFont(title_font)
            draw_title_font.setUnderline(is_title_hov)
            painter.setFont(draw_title_font)
            painter.setPen(accent_col if is_title_hov else QColor(p["text"]))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)


# ---------------------------------------------------------------------------
# Floating Popup Card Base (caret arrow, click-outside close, theme + accent)
# ---------------------------------------------------------------------------


class _FloatingPopupCard(QWidget):
    """Frameless floating card anchored above/below a taskbar widget icon."""

    closed = Signal()

    def __init__(self, width: int = 276, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme: ThemeMode = "dark"
        self._accent = QColor(SPOTIFY_GREEN)
        self._caret_x = width // 2
        self._placed_above = True
        self._popup_width = width

        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        self._apply_style()
        self.update()

    def set_accent(self, color: QColor) -> None:
        self._accent = QColor(color)
        self._apply_style()
        self.update()

    def _apply_style(self) -> None:
        pass

    def anchor_to_widget(self, anchor_btn: QWidget, bar_widget: QWidget, content_height: int) -> None:
        anchor_global = anchor_btn.mapToGlobal(QPoint(anchor_btn.width() // 2, 0))
        bar_top_global = bar_widget.mapToGlobal(QPoint(0, 0)).y()
        bar_bottom_global = bar_top_global + bar_widget.height()

        screen = QApplication.screenAt(anchor_global) or QApplication.primaryScreen()
        if screen is None:
            return
        scr_rect = _screen_monitor_rect(screen)
        popup_h = max(84, min(320, int(content_height)))
        px, py, caret_x, placed_above = clamp_popup_geometry(
            anchor_center_x=anchor_global.x(),
            bar_top_y=bar_top_global,
            bar_bottom_y=bar_bottom_global,
            popup_width=self._popup_width,
            popup_height=popup_h,
            screen_rect=scr_rect,
        )
        self._caret_x = caret_x
        self._placed_above = placed_above
        self.setFixedSize(self._popup_width, popup_h)
        self.move(px, py)
        self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.closed.emit()

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        bg = QColor("#F8F8F8" if self._theme == "light" else p["card"])
        bg.setAlpha(246)
        border = QColor(p["border_strong"])
        border.setAlpha(220)

        caret_h = 6.0
        body_top = caret_h if not self._placed_above else 0.5
        body_h = self.height() - caret_h - 1.0
        body_rect = QRectF(0.5, body_top, self.width() - 1.0, body_h)

        path = QPainterPath()
        path.addRoundedRect(body_rect, 10.0, 10.0)

        cx = float(max(16, min(self.width() - 16, self._caret_x)))
        tri = QPainterPath()
        if self._placed_above:
            by = body_rect.bottom()
            tri.moveTo(cx - 6.0, by - 0.5)
            tri.lineTo(cx, by + caret_h - 0.5)
            tri.lineTo(cx + 6.0, by - 0.5)
        else:
            ty = body_rect.top()
            tri.moveTo(cx - 6.0, ty + 0.5)
            tri.lineTo(cx, ty - caret_h + 0.5)
            tri.lineTo(cx + 6.0, ty + 0.5)
        tri.closeSubpath()

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path.united(tri))


# ---------------------------------------------------------------------------
# Spotify Connect Device Switcher Popup
# ---------------------------------------------------------------------------


_DEVICE_BADGES: dict[str, str] = {
    "computer": "PC",
    "smartphone": "PH",
    "speaker": "SP",
    "tv": "TV",
    "tablet": "TB",
    "game_console": "GC",
    "cast_video": "CV",
    "cast_audio": "CA",
}


class _DevicePopup(_FloatingPopupCard):
    """Floating Spotify Connect device switcher card."""

    device_selected = Signal(str)  # device_id

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(width=260, parent=parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 14)
        lay.setSpacing(6)

        self._header = QLabel("Connect to a Device")
        self._header.setFont(QFont("Segoe UI Variable Text", 9, QFont.DemiBold))
        lay.addWidget(self._header)

        self._list = QListWidget(self)
        self._list.setFrameShape(QFrame.NoFrame)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self._list)

        self._status = QLabel("")
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setWordWrap(True)
        lay.addWidget(self._status)
        self._apply_style()

    def _apply_style(self) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        acc = self._accent.name()
        self._header.setStyleSheet(f"color: {p['text']}; background: transparent;")
        self._status.setStyleSheet(f"color: {p['text_muted']}; font-size: 9pt; background: transparent;")
        self._list.setStyleSheet(
            f"""
            QListWidget {{ background: transparent; color: {p['text']}; outline: none; }}
            QListWidget::item {{ padding: 6px 8px; border-radius: 6px; margin: 1px 0; }}
            QListWidget::item:hover {{ background: {p['card_hover']}; }}
            QListWidget::item:selected {{ background: transparent; color: {acc}; }}
            """
        )

    def set_loading(self, text: str = "Loading devices…") -> None:
        self._list.clear()
        self._list.hide()
        self._status.setText(text)
        self._status.show()

    def set_devices(self, devices: list[dict[str, Any]]) -> int:
        self._list.clear()
        if not devices:
            self._list.hide()
            self._status.setText("No active Spotify devices found.")
            self._status.show()
            return 108

        self._status.hide()
        self._list.show()
        for dev in devices:
            dev_id = str(dev.get("id") or "")
            name = str(dev.get("name") or "Unknown Device")
            dtype = str(dev.get("type") or "").lower()
            is_active = bool(dev.get("is_active"))
            badge = _DEVICE_BADGES.get(dtype, "DV")
            prefix = "● " if is_active else "   "
            item = QListWidgetItem(f"{prefix}[{badge}]  {name}")
            item.setData(Qt.UserRole, (dev_id, is_active))
            if is_active:
                item.setForeground(self._accent)
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            self._list.addItem(item)

        return min(260, 58 + len(devices) * 34)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        payload = item.data(Qt.UserRole)
        if not payload:
            return
        dev_id, is_active = payload
        if dev_id and not is_active:
            self.device_selected.emit(dev_id)
        self.close()


class _VolumePopup(_FloatingPopupCard):
    """Compact popup slider for Spotify's per-app Windows mixer volume."""

    volume_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(width=206, parent=parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 14)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        self._title = QLabel("Spotify Volume")
        self._title.setStyleSheet("font-size: 11px; font-weight: 600;")
        self._pct_lbl = QLabel("100%")
        self._pct_lbl.setStyleSheet("font-size: 11px;")
        hdr.addWidget(self._title, 1)
        hdr.addWidget(self._pct_lbl)
        lay.addLayout(hdr)

        self._slider = QSlider(Qt.Horizontal)
        self._slider.setRange(0, 100)
        self._slider.setValue(100)
        self._slider.valueChanged.connect(self._on_slider_changed)
        lay.addWidget(self._slider)
        self.set_theme("dark")

    def set_theme(self, theme: ThemeMode) -> None:
        super().set_theme(theme)
        p = PALETTES.get(self._theme, PALETTES["dark"])
        acc = self._accent.name()
        self._title.setStyleSheet(f"color: {p['text']}; font-size: 11px; font-weight: 600; background: transparent;")
        self._pct_lbl.setStyleSheet(f"color: {p['text_sec']}; font-size: 11px; background: transparent;")
        self._slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{ height: 4px; background: {p['border_strong']}; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {acc}; border-radius: 2px; }}
            QSlider::handle:horizontal {{
                background: {acc}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px;
            }}
            """
        )

    def set_volume_value(self, pct: int) -> None:
        clamped = max(0, min(100, int(pct)))
        self._slider.blockSignals(True)
        self._slider.setValue(clamped)
        self._slider.blockSignals(False)
        self._pct_lbl.setText(f"{clamped}%")

    def _on_slider_changed(self, val: int) -> None:
        self._pct_lbl.setText(f"{val}%")
        self.volume_changed.emit(int(val))


# ---------------------------------------------------------------------------
# Floating Playlists & Search Popup (Liked Songs, browse, drill-in, search)
# ---------------------------------------------------------------------------


class _PlaylistPopup(_FloatingPopupCard):
    """Floating library browser: search tracks, Liked Songs, playlists, drill into tracks."""

    search_requested = Signal(str)
    playlist_play_requested = Signal(str)  # context_uri
    liked_play_requested = Signal()
    playlist_open_requested = Signal(str, str)  # (playlist_id, name)
    track_play_requested = Signal(dict)  # track dict

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(width=296, parent=parent)
        self._view = "list"  # "list" | "tracks"
        self._cached_playlists: list[dict[str, Any]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 14)
        lay.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)

        self._back_btn = QPushButton("←", self)
        self._back_btn.setFixedSize(22, 22)
        self._back_btn.setCursor(Qt.PointingHandCursor)
        self._back_btn.clicked.connect(self.show_playlists_view)
        self._back_btn.hide()
        header_row.addWidget(self._back_btn)

        self._header = QLabel("Library & Search")
        self._header.setFont(QFont("Segoe UI Variable Text", 9, QFont.DemiBold))
        header_row.addWidget(self._header, 1)
        lay.addLayout(header_row)

        self._search = QLineEdit(self)
        self._search.setPlaceholderText("Search songs on Spotify…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._on_search_changed)
        lay.addWidget(self._search)

        self._list = QListWidget(self)
        self._list.setFrameShape(QFrame.NoFrame)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.itemDoubleClicked.connect(self._on_item_double_clicked)
        lay.addWidget(self._list, 1)

        self._status = QLabel("")
        self._status.setAlignment(Qt.AlignCenter)
        self._status.setWordWrap(True)
        lay.addWidget(self._status)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)
        self._search_timer.timeout.connect(self._emit_search)
        self._apply_style()

    def _apply_style(self) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        acc = self._accent.name()
        self._header.setStyleSheet(f"color: {p['text']}; background: transparent;")
        self._status.setStyleSheet(f"color: {p['text_muted']}; font-size: 9pt; background: transparent;")
        self._back_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {p['text_sec']}; border: none; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {p['card_hover']}; color: {acc}; }}"
        )
        self._search.setStyleSheet(
            f"QLineEdit {{ background: {p['input_bg']}; color: {p['text']}; "
            f"border: 1px solid {p['border']}; border-radius: 6px; padding: 4px 8px; font-size: 9pt; }}"
            f"QLineEdit:focus {{ border-color: {acc}; }}"
        )
        self._list.setStyleSheet(
            f"""
            QListWidget {{ background: transparent; color: {p['text']}; outline: none; }}
            QListWidget::item {{ padding: 6px 8px; border-radius: 6px; margin: 1px 0; }}
            QListWidget::item:hover {{ background: {p['card_hover']}; }}
            QListWidget::item:selected {{ background: {p['card_hover']}; color: {acc}; }}
            """
        )

    def _on_search_changed(self, text: str) -> None:
        if not text.strip():
            self._search_timer.stop()
            self.show_playlists_view()
            return
        self._search_timer.start()

    def _emit_search(self) -> None:
        q = self._search.text().strip()
        if q:
            self.set_loading(f"Searching “{q}”…")
            self.search_requested.emit(q)

    def set_loading(self, text: str) -> None:
        self._list.clear()
        self._list.hide()
        self._status.setText(text)
        self._status.show()

    def set_playlists(self, playlists: list[dict[str, Any]]) -> None:
        self._cached_playlists = list(playlists)
        if not self._search.text().strip() and self._view == "list":
            self.show_playlists_view()

    def show_playlists_view(self) -> None:
        self._view = "list"
        self._back_btn.hide()
        self._header.setText("Library & Search")
        self._list.clear()

        liked_item = QListWidgetItem("♥  Liked Songs   (click: browse · dbl-click: play)")
        liked_item.setData(Qt.UserRole, {"kind": "liked"})
        liked_item.setForeground(self._accent)
        self._list.addItem(liked_item)

        for pl in self._cached_playlists:
            name = str(pl.get("name") or "Playlist")
            uri = str(pl.get("uri") or "")
            pid = str(pl.get("id") or "")
            total = (pl.get("tracks") or {}).get("total")
            suffix = f" ({total})" if isinstance(total, int) else ""
            item = QListWidgetItem(f"♪  {name}{suffix}")
            item.setData(Qt.UserRole, {"kind": "playlist", "id": pid, "uri": uri, "name": name})
            self._list.addItem(item)

        self._status.hide()
        self._list.show()

    def show_tracks_view(self, heading: str, tracks: list[dict[str, Any]], *, show_back: bool = True) -> None:
        self._view = "tracks"
        self._header.setText(heading)
        self._back_btn.setVisible(show_back)
        self._list.clear()
        if not tracks:
            self._list.hide()
            self._status.setText("No tracks found.")
            self._status.show()
            return
        for trk in tracks:
            name = str(trk.get("name") or "Track")
            artists = ", ".join(str(a.get("name") or "") for a in (trk.get("artists") or []) if a.get("name"))
            dur = format_duration_sec(float(trk.get("duration_ms") or 0) / 1000.0)
            label = f"{name}\n{artists}  ·  {dur}" if artists else f"{name}  ·  {dur}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, {"kind": "track", "track": trk})
            self._list.addItem(item)
        self._status.hide()
        self._list.show()

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole) or {}
        kind = data.get("kind")
        if kind == "liked":
            self.set_loading("Loading Liked Songs…")
            self.playlist_open_requested.emit("__liked__", "Liked Songs")
        elif kind == "playlist":
            pid = str(data.get("id") or "")
            name = str(data.get("name") or "Playlist")
            if pid:
                self.set_loading(f"Loading {name}…")
                self.playlist_open_requested.emit(pid, name)
        elif kind == "track":
            self.track_play_requested.emit(data["track"])
            self.close()

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole) or {}
        kind = data.get("kind")
        if kind == "liked":
            self.liked_play_requested.emit()
            self.close()
        elif kind == "playlist" and data.get("uri"):
            self.playlist_play_requested.emit(str(data["uri"]))
            self.close()


# ---------------------------------------------------------------------------
# Main Upgraded Spotify Taskbar Widget
# ---------------------------------------------------------------------------


class SpotifyTaskbarWidget(QWidget):
    """Upgraded Windows 10/11 taskbar mini-player for Spotify (pure Python / PySide6).

    Combines Spotube's zero-login SMTC monitoring, full clickable artist credits,
    i18n, and theme palettes with reference-inspired upgrades:
      - Dynamic album-art accent color extraction (HSV boosted, contrast safe)
      - Hover-expandable interactive progress bar with live timestamp tooltip
      - Draggable internal split handle (title vs. controls ratio, persisted)
      - Smooth local position tick + optimistic action locks (zero flicker)
      - Animated 3-bar EQ visualizer
      - Instant-paint startup cache
      - Adaptive polling intervals + force_refresh()
      - Optional pure-Python Spotify Web API PKCE remote control (Like, Shuffle,
        Repeat, Seek, Device Switcher popup, Playlists & Search popup)
    """

    _state_signal = Signal(object)
    _web_result_signal = Signal(str, object)
    disable_requested = Signal()
    open_app_requested = Signal()
    ctrl_scale_changed = Signal(float)

    DEFAULT_WIDTH = 400
    DEFAULT_HEIGHT = 40
    PROGRESS_HIT_HEIGHT = 9

    def __init__(
        self,
        theme: ThemeMode = "dark",
        lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: ThemeMode = theme if theme in PALETTES else "dark"
        self._lang: str = lang or "en"
        self._track = SpotifyTrackState()
        self._poll_policy = AdaptivePollPolicy()
        self._monitor = SpotifyMediaMonitor(
            self._on_monitor_update,
            interval_sec=self._poll_policy.active_interval_sec,
            idle_interval_sec=self._poll_policy.idle_interval_sec,
            hidden_interval_sec=self._poll_policy.hidden_interval_sec,
        )
        self._running = False
        self._attached_tb_hwnd = 0
        self._menu_open = False
        self._popup_open = False

        # Core display options (all backwards compatible with existing Spotube AppConfig)
        self._position = "left"
        self._offset_x = 12
        self._widget_width = self.DEFAULT_WIDTH
        self._font_size = 10
        self._opacity = 94
        self._show_thumb = True
        self._show_controls = True
        self._show_artist = True
        self._show_progress = True
        self._auto_hide = False

        # New upgraded options
        self._dynamic_accent = True
        self._show_eq = True
        self._show_time = True
        self._show_extra_controls = True
        self._ctrl_scale = 1.0
        self._split_drag_start_scale = 1.0

        # Dynamic accent transition state
        self._accent_hex = self._default_accent_hex()
        self._accent_cur_rgb = hex_to_rgb(self._accent_hex)
        self._accent_start_rgb = self._accent_cur_rgb
        self._accent_target_rgb = self._accent_cur_rgb
        self._accent_blend = 1.0
        self._last_art_hash = 0

        # Optimistic locks & local smooth playback clock
        self._locks = OptimisticLock()
        self._display_pos_sec = 0.0
        self._display_dur_sec = 0.0
        self._last_pos_tick_mono = time.monotonic()

        # Progress bar hover/scrub state
        self._progress_hover = False
        self._progress_dragging = False
        self._progress_hover_ratio = 0.0

        # Optional Spotify Web API state (zero-config when not connected)
        self._web_api = SpotifyWebApiClient()
        self._active_device_id: str | None = None
        self._current_track_id = ""
        self._liked = False
        self._shuffle = False
        self._repeat = "off"
        self._auth_in_progress = False
        self._cached_playlists: list[dict[str, Any]] = []
        self._pending_playlist_heading = "Playlist Tracks"

        # Startup cache persistence
        self._cache_store = WidgetCacheStore(_default_cache_path())
        self._cache = self._cache_store.load()
        self._ctrl_scale = clamp_ctrl_scale(self._cache.ctrl_scale)

        # now-playing-taskbar-widget feature flags
        self._move_mode = False
        self._dragging_widget = False
        self._drag_start_global_x = 0.0
        self._drag_start_offset_x = 12
        self._player_mode = get_player_mode()
        self._show_play = True
        self._show_prev = True
        self._show_next = True
        self._show_like = True
        self._show_shuffle = True
        self._show_repeat = True
        self._show_volume = True
        self._scroll_once = False
        self._show_launcher = False

        flags = (
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setFixedSize(self._widget_width, self.DEFAULT_HEIGHT)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._device_popup = _DevicePopup(self)
        self._device_popup.device_selected.connect(self._on_device_selected)
        self._device_popup.closed.connect(self._on_popup_closed)

        self._playlist_popup = _PlaylistPopup(self)
        self._playlist_popup.search_requested.connect(self._on_search_requested)
        self._playlist_popup.playlist_open_requested.connect(self._on_playlist_open_requested)
        self._playlist_popup.playlist_play_requested.connect(self._on_playlist_play_requested)
        self._playlist_popup.liked_play_requested.connect(self._on_liked_play_requested)
        self._playlist_popup.track_play_requested.connect(self._on_track_play_requested)
        self._playlist_popup.closed.connect(self._on_popup_closed)

        self._volume_popup = _VolumePopup(self)
        self._volume_popup.volume_changed.connect(self._on_volume_slider_changed)
        self._volume_popup.closed.connect(self._on_popup_closed)

        self._dock_timer = QTimer(self)
        self._dock_timer.setInterval(350)
        self._dock_timer.timeout.connect(self._reposition_on_taskbar)

        self._seek_tick_timer = QTimer(self)
        self._seek_tick_timer.setInterval(150)
        self._seek_tick_timer.timeout.connect(self._tick_local_progress)

        self._web_poll_timer = QTimer(self)
        self._web_poll_timer.setInterval(int(self._poll_policy.web_idle_interval_sec * 1000))
        self._web_poll_timer.timeout.connect(self._poll_web_api_state)

        self._accent_anim_timer = QTimer(self)
        self._accent_anim_timer.setInterval(24)
        self._accent_anim_timer.timeout.connect(self._step_accent_blend)

        self._build_ui()
        self._apply_ctrl_scale(self._ctrl_scale, persist=False)
        self._restore_cached_startup_state()

        self._state_signal.connect(self._apply_state)
        self._web_result_signal.connect(self._on_web_result)

    def _default_accent_hex(self) -> str:
        return LIGHT_THEME_GREEN_HEX if self._theme == "light" else SPOTIFY_GREEN_HEX

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def set_language(self, lang: str) -> None:
        self._lang = lang or "en"
        self._btn_prev.setToolTip(self._t("tb_prev_tip"))
        self._btn_play.setToolTip(self._t("tb_play_pause_tip"))
        self._btn_next.setToolTip(self._t("tb_next_tip"))
        if not self._track.has_session and not self._cache.title:
            self._info.set_track("Spotify", (), {}, self._t("tb_not_playing"))

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        row = QHBoxLayout()
        row.setContentsMargins(8, 3, 6, 5)
        row.setSpacing(6)

        self._art_badge = _SpotifyArtBadge(size=30, parent=self)
        row.addWidget(self._art_badge)

        self._eq_bars = _EqualizerBars(width=11, height=11, parent=self)
        row.addWidget(self._eq_bars)

        self._info = _TrackInfoWidget(self)
        self._info.artist_clicked.connect(self._on_artist_clicked)
        self._info.title_clicked.connect(self._on_title_clicked)
        row.addWidget(self._info, 1)

        self._split_handle = _SplitHandle(self)
        self._split_handle.drag_started.connect(self._on_split_drag_started)
        self._split_handle.drag_delta.connect(self._on_split_drag_delta)
        self._split_handle.drag_finished.connect(self._on_split_drag_finished)
        row.addWidget(self._split_handle)

        self._controls_wrap = QWidget(self)
        self._controls_layout = QHBoxLayout(self._controls_wrap)
        self._controls_layout.setContentsMargins(0, 0, 0, 0)
        self._controls_layout.setSpacing(1)

        self._btn_devices = _TaskbarIconButton("devices", size=22, parent=self._controls_wrap)
        self._btn_devices.setToolTip("Spotify Connect Devices")
        self._btn_devices.clicked.connect(self._toggle_device_popup)

        self._btn_playlists = _TaskbarIconButton("playlists", size=22, parent=self._controls_wrap)
        self._btn_playlists.setToolTip("Playlists & Search")
        self._btn_playlists.clicked.connect(self._toggle_playlist_popup)

        self._btn_like = _TaskbarIconButton("like", size=22, parent=self._controls_wrap)
        self._btn_like.setToolTip("Like / Unlike Track")
        self._btn_like.clicked.connect(self._on_like_clicked)

        self._btn_shuffle = _TaskbarIconButton("shuffle", size=22, parent=self._controls_wrap)
        self._btn_shuffle.setToolTip("Toggle Shuffle")
        self._btn_shuffle.clicked.connect(self._on_shuffle_clicked)

        self._btn_prev = _TaskbarIconButton("prev", size=24, parent=self._controls_wrap)
        self._btn_prev.setToolTip(self._t("tb_prev_tip"))
        self._btn_prev.clicked.connect(self._on_prev_clicked)

        self._btn_play = _TaskbarIconButton("play", size=28, parent=self._controls_wrap)
        self._btn_play.setToolTip(self._t("tb_play_pause_tip"))
        self._btn_play.clicked.connect(self._on_play_pause)

        self._btn_next = _TaskbarIconButton("next", size=24, parent=self._controls_wrap)
        self._btn_next.setToolTip(self._t("tb_next_tip"))
        self._btn_next.clicked.connect(self._on_next_clicked)

        self._btn_repeat = _TaskbarIconButton("repeat", size=22, parent=self._controls_wrap)
        self._btn_repeat.setToolTip("Cycle Repeat")
        self._btn_repeat.clicked.connect(self._on_repeat_clicked)

        self._btn_volume = _TaskbarIconButton("volume", size=22, parent=self._controls_wrap)
        self._btn_volume.setToolTip("Spotify Volume")
        self._btn_volume.clicked.connect(self._toggle_volume_popup)

        self._extra_buttons = (
            self._btn_devices,
            self._btn_playlists,
            self._btn_like,
            self._btn_shuffle,
            self._btn_repeat,
            self._btn_volume,
        )

        self._controls_layout.addWidget(self._btn_devices)
        self._controls_layout.addWidget(self._btn_playlists)
        self._controls_layout.addWidget(self._btn_like)
        self._controls_layout.addWidget(self._btn_shuffle)
        self._controls_layout.addWidget(self._btn_prev)
        self._controls_layout.addWidget(self._btn_play)
        self._controls_layout.addWidget(self._btn_next)
        self._controls_layout.addWidget(self._btn_repeat)
        self._controls_layout.addWidget(self._btn_volume)
        row.addWidget(self._controls_wrap)

        root.addLayout(row)
        self._sync_extra_controls_visibility()
        self.set_theme(self._theme)
        self.set_language(self._lang)
        self._apply_accent_to_children(QColor(self._accent_hex))

    # ------------------------------------------------------------------
    # Startup Cache (instant paint before first SMTC/API poll completes)
    # ------------------------------------------------------------------

    def _restore_cached_startup_state(self) -> None:
        c = self._cache
        if c.accent_hex:
            safe_hex = ensure_contrast_hex(c.accent_hex, light_theme=(self._theme == "light"))
            self._set_accent_target(safe_hex, animate=False)
        if c.title:
            artists = tuple(c.artists) if c.artists else split_artist_credits(c.artist)
            self._info.set_track(
                c.title,
                artists,
                dict(c.artist_urls),
                fallback_artist=c.artist,
                track_url=c.track_url,
            )
            if c.art_b64:
                try:
                    raw = base64.b64decode(c.art_b64.encode("ascii"))
                    self._art_badge.set_thumbnail_bytes(raw)
                except Exception:
                    pass
            if c.duration_sec > 0.1:
                self._display_dur_sec = c.duration_sec
                self._info.set_time_label(f"0:00 / {format_duration_sec(c.duration_sec)}", self._show_time)

    def _persist_cache_state(self) -> None:
        art_b64 = ""
        if self._track.thumbnail_bytes and len(self._track.thumbnail_bytes) <= 48_000:
            art_b64 = base64.b64encode(self._track.thumbnail_bytes).decode("ascii")
        elif self._cache.art_b64 and self._track.title == self._cache.title:
            art_b64 = self._cache.art_b64
        self._cache = CachedWidgetState(
            title=self._track.title or self._cache.title,
            artist=self._track.artist or self._cache.artist,
            album=self._track.album or self._cache.album,
            track_url=self._track.track_url or self._cache.track_url,
            artists=list(self._track.full_artists()) or list(self._cache.artists),
            artist_urls=self._track.artist_url_map() or dict(self._cache.artist_urls),
            duration_sec=self._display_dur_sec or self._cache.duration_sec,
            accent_hex=self._accent_hex,
            ctrl_scale=self._ctrl_scale,
            art_b64=art_b64,
            win_x=self.x(),
            win_y=self.y(),
            win_w=self.width(),
            win_h=self.height(),
        )
        self._cache_store.save(self._cache)

    # ------------------------------------------------------------------
    # Dynamic Accent Color Animation
    # ------------------------------------------------------------------

    def _set_accent_target(self, target_hex: str, animate: bool = True) -> None:
        clean_hex = ensure_contrast_hex(target_hex, light_theme=(self._theme == "light"))
        self._accent_hex = clean_hex
        target_rgb = hex_to_rgb(clean_hex)
        if not animate or target_rgb == self._accent_cur_rgb:
            self._accent_cur_rgb = target_rgb
            self._accent_start_rgb = target_rgb
            self._accent_target_rgb = target_rgb
            self._accent_blend = 1.0
            self._accent_anim_timer.stop()
            self._apply_accent_to_children(QColor(*target_rgb))
            return
        self._accent_start_rgb = self._accent_cur_rgb
        self._accent_target_rgb = target_rgb
        self._accent_blend = 0.0
        if not self._accent_anim_timer.isActive():
            self._accent_anim_timer.start()

    def _step_accent_blend(self) -> None:
        self._accent_blend = min(1.0, self._accent_blend + 0.14)
        eased = 1.0 - (1.0 - self._accent_blend) ** 3
        self._accent_cur_rgb = lerp_rgb(self._accent_start_rgb, self._accent_target_rgb, eased)
        self._apply_accent_to_children(QColor(*self._accent_cur_rgb))
        if self._accent_blend >= 1.0:
            self._accent_anim_timer.stop()

    def _apply_accent_to_children(self, color: QColor) -> None:
        self._art_badge.set_accent(color)
        self._eq_bars.set_accent(color)
        self._info.set_accent(color)
        self._split_handle.set_accent(color)
        self._device_popup.set_accent(color)
        self._playlist_popup.set_accent(color)
        self._volume_popup.set_accent(color)
        for btn in (
            self._btn_devices,
            self._btn_playlists,
            self._btn_like,
            self._btn_shuffle,
            self._btn_prev,
            self._btn_play,
            self._btn_next,
            self._btn_repeat,
            self._btn_volume,
        ):
            btn.set_accent(color)
        self.update()

    # ------------------------------------------------------------------
    # Split Handle Scaling
    # ------------------------------------------------------------------

    def _apply_ctrl_scale(self, scale: float, persist: bool = True) -> None:
        clamped = clamp_ctrl_scale(scale)
        self._ctrl_scale = clamped
        m = compute_button_metrics(clamped)
        self._controls_layout.setSpacing(m["spacing"])
        self._btn_prev.setFixedSize(m["icon_btn"], m["icon_btn"])
        self._btn_next.setFixedSize(m["icon_btn"], m["icon_btn"])
        self._btn_play.setFixedSize(m["play_btn"], m["play_btn"])
        for b in self._extra_buttons:
            b.setFixedSize(m["mini_btn"], m["mini_btn"])
        if persist:
            self._cache.ctrl_scale = clamped
            self._cache_store.save(self._cache)
            self.ctrl_scale_changed.emit(clamped)

    def _on_split_drag_started(self) -> None:
        self._split_drag_start_scale = self._ctrl_scale

    def _on_split_drag_delta(self, dx: float) -> None:
        nat_w = max(120.0, float(self._controls_wrap.sizeHint().width()) / max(0.55, self._ctrl_scale))
        next_scale = apply_split_drag_delta(self._split_drag_start_scale, dx, nat_w)
        self._apply_ctrl_scale(next_scale, persist=False)

    def _on_split_drag_finished(self) -> None:
        self._apply_ctrl_scale(self._ctrl_scale, persist=True)

    # ------------------------------------------------------------------
    # Extra Controls Visibility (clean zero-login mode when Web API off)
    # ------------------------------------------------------------------

    def _sync_extra_controls_visibility(self) -> None:
        base_show = self._show_controls and self._show_extra_controls
        show_web = base_show and self._web_api.is_authenticated
        self._btn_devices.setVisible(show_web)
        self._btn_playlists.setVisible(show_web)
        self._btn_like.setVisible(base_show and self._show_like)
        self._btn_shuffle.setVisible(base_show and self._show_shuffle)
        self._btn_repeat.setVisible(base_show and self._show_repeat)
        self._btn_volume.setVisible(base_show and self._show_volume)
        self._btn_prev.setVisible(self._show_controls and self._show_prev)
        self._btn_play.setVisible(self._show_controls and self._show_play)
        self._btn_next.setVisible(self._show_controls and self._show_next)
        self._split_handle.setVisible(self._show_controls)
        self._eq_bars.setVisible(self._show_eq and self._track.has_session)

    # ------------------------------------------------------------------
    # Progress Bar Hover / Scrub / Local Smooth Tick
    # ------------------------------------------------------------------

    def _progress_bar_rect(self) -> QRectF:
        bar_margin = 10.0
        track_w = max(2.0, self.width() - 2 * bar_margin)
        track_h = 4.5 if (self._progress_hover or self._progress_dragging) else 2.5
        track_y = self.height() - (track_h + 2.0)
        return QRectF(bar_margin, track_y, track_w, track_h)

    def _pos_to_seek_ratio(self, x: float) -> float:
        r = self._progress_bar_rect()
        return clamp_seek_ratio((x - r.left()) / max(1.0, r.width()))

    def _tick_local_progress(self) -> None:
        now = time.monotonic()
        dt = max(0.0, min(1.5, now - self._last_pos_tick_mono))
        self._last_pos_tick_mono = now
        if self._progress_dragging:
            return
        if self._track.has_session and self._track.is_playing and self._display_dur_sec > 0.1:
            self._display_pos_sec = min(self._display_dur_sec, self._display_pos_sec + dt)
            self._update_time_label()
            if self._show_progress:
                self.update()

    def _update_time_label(self) -> None:
        if not self._show_time or self._display_dur_sec <= 0.1:
            self._info.set_time_label("", self._show_time)
            return
        label = f"{format_duration_sec(self._display_pos_sec)} / {format_duration_sec(self._display_dur_sec)}"
        self._info.set_time_label(label, self._show_time)

    def _can_seek_current_session(self) -> bool:
        if self._web_api.is_authenticated:
            return True
        if self._player_mode == "any":
            return bool(self._track.can_seek)
        return bool(self._track.is_premium and self._track.can_seek)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging_widget:
            dx = int(round(event.globalPosition().x() - self._drag_start_global_x))
            if self._position == "right":
                new_off = self._drag_start_offset_x - dx
            else:
                new_off = self._drag_start_offset_x + dx
            self._offset_x = max(0, min(1400, new_off))
            self._reposition_on_taskbar()
            event.accept()
            return
        pos = event.position()
        in_bar = (
            self._show_progress
            and self._display_dur_sec > 0.1
            and pos.y() >= self.height() - self.PROGRESS_HIT_HEIGHT
        )
        if in_bar or self._progress_dragging:
            self._progress_hover = True
            self._progress_hover_ratio = self._pos_to_seek_ratio(pos.x())
            target_sec = self._progress_hover_ratio * self._display_dur_sec
            tip = f"{format_duration_sec(target_sec)} / {format_duration_sec(self._display_dur_sec)}"
            if self._can_seek_current_session():
                self.setCursor(Qt.PointingHandCursor)
            else:
                self.setCursor(Qt.ArrowCursor)
                tip += "  (Seeking requires Spotify Premium)"
            QToolTip.showText(QCursor.pos(), tip, self)
            if self._progress_dragging:
                self._display_pos_sec = target_sec
                self._update_time_label()
            self.update()
            event.accept()
            return
        if self._progress_hover:
            self._progress_hover = False
            self.setCursor(Qt.ArrowCursor)
            QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.LeftButton
            and self._move_mode
        ):
            self._dragging_widget = True
            self._drag_start_global_x = event.globalPosition().x()
            self._drag_start_offset_x = self._offset_x
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        if (
            event.button() == Qt.LeftButton
            and self._show_progress
            and self._display_dur_sec > 0.1
            and event.position().y() >= self.height() - self.PROGRESS_HIT_HEIGHT
            and self._can_seek_current_session()
        ):
            self._progress_dragging = True
            self._progress_hover_ratio = self._pos_to_seek_ratio(event.position().x())
            self._display_pos_sec = self._progress_hover_ratio * self._display_dur_sec
            self._update_time_label()
            self.update()
            event.accept()
            return
        if (
            event.button() == Qt.LeftButton
            and self._show_launcher
            and not self._track.has_session
        ):
            launch_spotify()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging_widget and event.button() == Qt.LeftButton:
            self._dragging_widget = False
            self.setCursor(Qt.OpenHandCursor if self._move_mode else Qt.ArrowCursor)
            event.accept()
            return
        if self._progress_dragging and event.button() == Qt.LeftButton:
            self._progress_dragging = False
            ratio = self._pos_to_seek_ratio(event.position().x())
            target_sec = ratio * self._display_dur_sec
            self._display_pos_sec = target_sec
            self._locks.set("position", target_sec, duration_sec=1.6)
            self._update_time_label()
            if self._web_api.is_authenticated:
                self._run_web_async("seek", lambda: self._web_api.seek(int(target_sec * 1000)))
            else:
                threading.Thread(
                    target=lambda: seek_smtc_position(target_sec),
                    name="SMTCSeek",
                    daemon=True,
                ).start()
            self._monitor.force_refresh(delay_ms=500)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            super().wheelEvent(event)
            return
        step = 5 if delta > 0 else -5
        if event.modifiers() & Qt.ShiftModifier:
            # Shift + wheel adjusts widget brightness/opacity (20% - 100%)
            self._opacity = max(20, min(100, self._opacity + step))
            self.update()
            QToolTip.showText(event.globalPosition().toPoint(), f"Brightness: {self._opacity}%", self)
            event.accept()
            return
        super().wheelEvent(event)

    def leaveEvent(self, event) -> None:
        if self._progress_hover and not self._progress_dragging:
            self._progress_hover = False
            self.setCursor(Qt.ArrowCursor)
            QToolTip.hideText()
            self.update()
        super().leaveEvent(event)

    # ------------------------------------------------------------------
    # Playback Commands (with optimistic locks — eliminates flicker!)
    # ------------------------------------------------------------------

    def _on_artist_clicked(self, artist_name: str, artist_url: str) -> None:
        if artist_name:
            open_spotify_artist(artist_name, artist_url, track_title=self._track.title)
        else:
            send_media_command("focus_spotify")

    def _on_title_clicked(self) -> None:
        if self._track.has_session and self._track.title:
            _open_spotify_track(
                self._track.title,
                self._track.artist,
                self._track.track_url,
                self._track.album,
            )
        else:
            send_media_command("focus_spotify")

    def _on_play_pause(self) -> None:
        cur_playing = bool(self._locks.resolve("is_playing", self._track.is_playing))
        new_playing = not cur_playing
        self._locks.set("is_playing", new_playing, duration_sec=1.4)
        self._btn_play.set_icon_kind("pause" if new_playing else "play")
        self._eq_bars.set_active(new_playing)
        if self._web_api.is_authenticated:
            fn = (
                (lambda: self._web_api.play(device_id=self._active_device_id))
                if new_playing
                else (lambda: self._web_api.pause(device_id=self._active_device_id))
            )
            self._run_web_async("playback_cmd", fn)
        else:
            send_media_command("play_pause")
        self._monitor.force_refresh(delay_ms=260)

    def _on_next_clicked(self) -> None:
        if self._web_api.is_authenticated:
            self._run_web_async("playback_cmd", lambda: self._web_api.next_track(self._active_device_id))
        else:
            send_media_command("next")
        self._monitor.force_refresh(delay_ms=320)

    def _on_prev_clicked(self) -> None:
        if self._web_api.is_authenticated:
            self._run_web_async("playback_cmd", lambda: self._web_api.prev_track(self._active_device_id))
        else:
            send_media_command("prev")
        self._monitor.force_refresh(delay_ms=320)

    def _on_like_clicked(self) -> None:
        target = not self._liked
        self._liked = target
        self._locks.set("liked", target, duration_sec=2.5)
        self._btn_like.set_active(target)
        if self._web_api.is_authenticated and self._current_track_id:
            tid = self._current_track_id
            self._run_web_async("like", lambda: self._web_api.set_track_liked(tid, target))
        else:
            def _toggle() -> None:
                ok = toggle_spotify_like_hotkey()
                if not ok:
                    self._web_result_signal.emit(
                        "like_hotkey",
                        ApiResult(0, error="Could not toggle like hotkey."),
                    )

            threading.Thread(
                target=_toggle,
                name="SpotifyLikeHotkey",
                daemon=True,
            ).start()

    def _on_shuffle_clicked(self) -> None:
        target = not self._shuffle
        self._shuffle = target
        self._locks.set("shuffle", target, duration_sec=4.5)
        self._btn_shuffle.set_active(target)
        if self._web_api.is_authenticated:
            self._run_web_async("shuffle", lambda: self._web_api.set_shuffle(target, self._active_device_id))
        else:
            def _set_shuf() -> None:
                ok = set_smtc_shuffle(target)
                if not ok:
                    # Revert if SMTC explicitly failed
                    self._locks.clear("shuffle")

            threading.Thread(
                target=_set_shuf,
                name="SMTCShuffle",
                daemon=True,
            ).start()
            self._monitor.force_refresh(delay_ms=80)

    def _on_repeat_clicked(self) -> None:
        if not self._track.is_premium and not self._web_api.is_authenticated:
            # Spotify Free: cycle Off <-> Context (Repeat Track is Premium-only)
            target = "context" if self._repeat == "off" else "off"
        else:
            target = next_repeat_state(self._repeat)
        self._repeat = target
        self._locks.set("repeat", target, duration_sec=4.5)
        self._sync_repeat_icon()
        if self._web_api.is_authenticated:
            self._run_web_async("repeat", lambda: self._web_api.set_repeat(target, self._active_device_id))
        else:
            def _set_rep() -> None:
                ok = set_smtc_repeat(target)
                if not ok:
                    self._locks.clear("repeat")

            threading.Thread(
                target=_set_rep,
                name="SMTCRepeat",
                daemon=True,
            ).start()
            self._monitor.force_refresh(delay_ms=80)

    def _sync_repeat_icon(self) -> None:
        self._btn_repeat.set_icon_kind("repeat_one" if self._repeat == "track" else "repeat")
        self._btn_repeat.set_active(self._repeat != "off")

    # ------------------------------------------------------------------
    # Popups: Devices, Playlists/Search, & Volume
    # ------------------------------------------------------------------

    def _on_popup_closed(self) -> None:
        self._popup_open = (
            self._device_popup.isVisible()
            or self._playlist_popup.isVisible()
            or self._volume_popup.isVisible()
        )
        self._btn_devices.set_active(self._device_popup.isVisible())
        self._btn_playlists.set_active(self._playlist_popup.isVisible())
        self._btn_volume.set_active(self._volume_popup.isVisible())

    def _toggle_volume_popup(self) -> None:
        if self._volume_popup.isVisible():
            self._volume_popup.close()
            return
        self._device_popup.close()
        self._playlist_popup.close()
        self._popup_open = True
        self._btn_volume.set_active(True)
        vol = get_spotify_app_volume()
        if vol is not None:
            self._volume_popup.set_volume_value(vol)
        self._volume_popup.anchor_to_widget(self._btn_volume, self, 74)
        self._volume_popup.show()

    def _on_volume_slider_changed(self, pct: int) -> None:
        self._pending_vol_pct = int(pct)
        if not getattr(self, "_vol_worker_running", False):
            self._vol_worker_running = True

            def _drain() -> None:
                try:
                    while True:
                        target = self._pending_vol_pct
                        self._pending_vol_pct = None
                        if target is None:
                            break
                        set_spotify_app_volume(target)
                finally:
                    self._vol_worker_running = False

            threading.Thread(target=_drain, name="SpotifyVolSet", daemon=True).start()

    def _toggle_device_popup(self) -> None:
        if self._device_popup.isVisible():
            self._device_popup.close()
            return
        self._playlist_popup.close()
        self._popup_open = True
        self._btn_devices.set_active(True)
        self._device_popup.set_loading("Loading devices…")
        self._device_popup.anchor_to_widget(self._btn_devices, self, 110)
        self._device_popup.show()
        self._run_web_async("devices", self._web_api.get_devices)

    def _toggle_playlist_popup(self) -> None:
        if self._playlist_popup.isVisible():
            self._playlist_popup.close()
            return
        self._device_popup.close()
        self._popup_open = True
        self._btn_playlists.set_active(True)
        self._playlist_popup.anchor_to_widget(self._btn_playlists, self, 286)
        self._playlist_popup.show()
        if self._cached_playlists:
            self._playlist_popup.set_playlists(self._cached_playlists)
        else:
            self._playlist_popup.set_loading("Loading playlists…")
        self._run_web_async("playlists", self._web_api.get_playlists)

    def _on_device_selected(self, device_id: str) -> None:
        self._active_device_id = device_id
        self._run_web_async("transfer", lambda: self._web_api.transfer_playback(device_id, play=True))

    def _on_search_requested(self, query: str) -> None:
        self._run_web_async("search", lambda: self._web_api.search_tracks(query, limit=12))

    def _on_playlist_open_requested(self, playlist_id: str, name: str) -> None:
        self._pending_playlist_heading = name or "Playlist Tracks"
        if playlist_id == "__liked__":
            self._run_web_async("liked_tracks", lambda: self._web_api.get_saved_tracks(limit=40))
        else:
            self._run_web_async(
                "playlist_tracks",
                lambda: self._web_api.get_playlist_tracks(playlist_id, limit=40),
            )

    def _on_playlist_play_requested(self, context_uri: str) -> None:
        self._run_web_async(
            "playback_cmd",
            lambda: self._web_api.play(device_id=self._active_device_id, context_uri=context_uri),
        )

    def _on_liked_play_requested(self) -> None:
        def _play_saved() -> ApiResult:
            res = self._web_api.get_saved_tracks(limit=30)
            if not res.ok or not isinstance(res.data, dict):
                return res
            uris = [
                str(item["track"]["uri"])
                for item in (res.data.get("items") or [])
                if isinstance(item, dict) and isinstance(item.get("track"), dict) and item["track"].get("uri")
            ]
            if not uris:
                return ApiResult(404, error="No liked songs found.")
            return self._web_api.play(device_id=self._active_device_id, uris=uris)

        self._run_web_async("playback_cmd", _play_saved)

    def _on_track_play_requested(self, track: dict[str, Any]) -> None:
        uri = str(track.get("uri") or "")
        tid = str(track.get("id") or "")
        artists = track.get("artists") or []
        first_artist_id = str(artists[0].get("id") or "") if artists and isinstance(artists[0], dict) else ""
        if not uri:
            return

        def _play_and_queue() -> ApiResult:
            res = self._web_api.play(device_id=self._active_device_id, uris=[uri])
            if res.ok and first_artist_id:
                self._web_api.queue_similar_tracks(
                    first_artist_id,
                    exclude_track_id=tid,
                    device_id=self._active_device_id,
                    max_tracks=4,
                )
            return res

        self._run_web_async("playback_cmd", _play_and_queue)

    # ------------------------------------------------------------------
    # Async Web API Bridge
    # ------------------------------------------------------------------

    def _run_web_async(self, tag: str, fn: Callable[[], Any]) -> None:
        def _worker() -> None:
            try:
                res = fn()
            except Exception as exc:
                res = ApiResult(0, error=str(exc))
            self._web_result_signal.emit(tag, res)

        threading.Thread(target=_worker, name=f"SpotifyWeb_{tag}", daemon=True).start()

    def _poll_web_api_state(self) -> None:
        if not self._running or not self._web_api.is_authenticated:
            return
        interval = self._poll_policy.web_interval(
            is_playing=self._track.is_playing,
            is_visible=self.isVisible(),
        )
        self._web_poll_timer.setInterval(int(interval * 1000))
        self._run_web_async("playback_state", self._web_api.get_playback_state)

    def _on_web_result(self, tag: str, result: Any) -> None:
        if tag == "auth":
            self._auth_in_progress = False
            self._sync_extra_controls_visibility()
            if isinstance(result, ApiResult) and result.ok:
                self._web_poll_timer.start()
                self._poll_web_api_state()
            return

        if not isinstance(result, ApiResult):
            return

        if tag == "playback_state" and result.ok and isinstance(result.data, dict):
            data = result.data
            dev = data.get("device") or {}
            if dev.get("id"):
                self._active_device_id = str(dev["id"])
            polled_shuffle = bool(data.get("shuffle_state"))
            polled_repeat = str(data.get("repeat_state") or "off")
            self._shuffle = bool(self._locks.resolve("shuffle", polled_shuffle))
            self._repeat = str(self._locks.resolve("repeat", polled_repeat))
            self._btn_shuffle.set_active(self._shuffle)
            self._sync_repeat_icon()

            item = data.get("item") or {}
            tid = str(item.get("id") or "")
            if tid and tid != self._current_track_id:
                self._current_track_id = tid
                self._run_web_async("like_check", lambda: self._web_api.is_track_liked(tid))

            if data.get("progress_ms") is not None and not self._progress_dragging:
                pos_s = float(data["progress_ms"]) / 1000.0
                self._display_pos_sec = float(self._locks.resolve("position", pos_s))
                self._last_pos_tick_mono = time.monotonic()
            if item.get("duration_ms"):
                self._display_dur_sec = max(self._display_dur_sec, float(item["duration_ms"]) / 1000.0)
            self._update_time_label()
        elif tag == "like_check" and result.ok and isinstance(result.data, bool):
            self._liked = bool(self._locks.resolve("liked", result.data))
            self._btn_like.set_active(self._liked)
        elif tag in ("like", "like_hotkey"):
            if not result.ok:
                self._locks.clear("liked")
                self._liked = not self._liked
                self._btn_like.set_active(self._liked)
        elif tag == "devices":
            if result.ok and isinstance(result.data, dict):
                devices = result.data.get("devices") or []
                h = self._device_popup.set_devices(devices)
            else:
                self._device_popup.set_loading(result.error or "Could not load devices.")
                h = 108
            if self._device_popup.isVisible():
                self._device_popup.anchor_to_widget(self._btn_devices, self, h)
        elif tag == "playlists":
            if result.ok and isinstance(result.data, dict):
                items = result.data.get("items") or []
                self._cached_playlists = [it for it in items if isinstance(it, dict)]
                self._playlist_popup.set_playlists(self._cached_playlists)
            else:
                self._playlist_popup.set_loading(result.error or "Could not load playlists.")
        elif tag == "search":
            if result.ok and isinstance(result.data, dict):
                tracks = (result.data.get("tracks") or {}).get("items") or []
                ranked = rank_search_tracks(tracks, self._playlist_popup._search.text())
                self._playlist_popup.show_tracks_view("Search Results", ranked, show_back=True)
            else:
                self._playlist_popup.set_loading(result.error or "Search failed.")
        elif tag == "playlist_tracks":
            if result.ok and isinstance(result.data, dict):
                tracks = [
                    it["track"]
                    for it in (result.data.get("items") or [])
                    if isinstance(it, dict) and isinstance(it.get("track"), dict)
                ]
                self._playlist_popup.show_tracks_view(self._pending_playlist_heading, tracks, show_back=True)
            else:
                self._playlist_popup.set_loading(result.error or "Could not load tracks.")
        elif tag == "liked_tracks":
            if result.ok and isinstance(result.data, dict):
                tracks = [
                    it["track"]
                    for it in (result.data.get("items") or [])
                    if isinstance(it, dict) and isinstance(it.get("track"), dict)
                ]
                self._playlist_popup.show_tracks_view("Liked Songs", tracks, show_back=True)
            else:
                self._playlist_popup.set_loading(result.error or "Could not load Liked Songs.")
        elif tag in ("playback_cmd", "transfer"):
            self._monitor.force_refresh(delay_ms=450)
            QTimer.singleShot(650, self._poll_web_api_state)

    # ------------------------------------------------------------------
    # Options, Theme & Lifecycle (100% backwards compatible with Spotube)
    # ------------------------------------------------------------------

    def apply_options(
        self,
        *,
        position: str = "left",
        offset_x: int = 12,
        width: int = 360,
        font_size: int = 10,
        opacity: int = 94,
        show_thumb: bool = True,
        show_controls: bool = True,
        show_artist: bool = True,
        show_progress: bool = True,
        auto_hide: bool = False,
        dynamic_accent: bool | None = None,
        ctrl_scale: float | None = None,
        show_eq: bool | None = None,
        show_time: bool | None = None,
        show_extra_controls: bool | None = None,
        client_id: str | None = None,
    ) -> None:
        self._position = "right" if position == "right" else "left"
        self._offset_x = max(0, min(600, int(offset_x)))
        self._widget_width = max(220, min(560, int(width)))
        self._font_size = max(8, min(14, int(font_size)))
        self._opacity = max(40, min(100, int(opacity)))
        self._show_thumb = bool(show_thumb)
        self._show_controls = bool(show_controls)
        self._show_artist = bool(show_artist)
        self._show_progress = bool(show_progress)
        self._auto_hide = bool(auto_hide)

        if dynamic_accent is not None:
            self._dynamic_accent = bool(dynamic_accent)
            if self._dynamic_accent and self._track.thumbnail_bytes:
                self._set_accent_target(
                    _extract_accent_from_bytes(self._track.thumbnail_bytes, self._theme == "light"),
                    animate=True,
                )
            elif not self._dynamic_accent:
                self._set_accent_target(self._default_accent_hex(), animate=True)
        if ctrl_scale is not None:
            self._apply_ctrl_scale(ctrl_scale, persist=False)
        if show_eq is not None:
            self._show_eq = bool(show_eq)
        if show_time is not None:
            self._show_time = bool(show_time)
            self._update_time_label()
        if show_extra_controls is not None:
            self._show_extra_controls = bool(show_extra_controls)
        if client_id is not None:
            self._web_api.set_client_id(client_id)

        self._art_badge.setVisible(self._show_thumb)
        self._controls_wrap.setVisible(self._show_controls)
        self._sync_extra_controls_visibility()
        self._info.set_style_options(self._font_size, self._show_artist)
        self.setFixedSize(self._widget_width, self.DEFAULT_HEIGHT)

        if self._running:
            self._sync_attachment()
            self._sync_visibility_for_session()
            self._reposition_on_taskbar()
        self.update()

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        self._info.set_theme(self._theme)
        self._device_popup.set_theme(self._theme)
        self._playlist_popup.set_theme(self._theme)
        self._volume_popup.set_theme(self._theme)
        for btn in (
            self._btn_devices,
            self._btn_playlists,
            self._btn_like,
            self._btn_shuffle,
            self._btn_prev,
            self._btn_play,
            self._btn_next,
            self._btn_repeat,
            self._btn_volume,
        ):
            btn.set_theme(self._theme)
        target_hex = (
            _extract_accent_from_bytes(self._track.thumbnail_bytes, self._theme == "light")
            if (self._dynamic_accent and self._track.thumbnail_bytes)
            else self._default_accent_hex()
        )
        self._set_accent_target(target_hex, animate=False)
        self.update()

    def _sync_attachment(self) -> None:
        if sys.platform != "win32":
            self._attached_tb_hwnd = 0
            return
        hwnd = int(self.winId())
        current_tb = get_taskbar_hwnd()
        if not current_tb:
            self._attached_tb_hwnd = 0
            return
        if self._attached_tb_hwnd != current_tb or not is_attached_to_taskbar(hwnd, current_tb):
            self._attached_tb_hwnd = attach_window_to_taskbar(hwnd)

    def _sync_visibility_for_session(self) -> None:
        if not self._running:
            self._monitor.set_visible(False)
            self.hide()
            return
        should_hide = self._auto_hide and not self._track.has_session
        if should_hide:
            if self.isVisible():
                self.hide()
            self._monitor.set_visible(False)
        else:
            if not self.isVisible():
                self.show()
                animate_window_fade_in(self, duration_ms=170)
            self._monitor.set_visible(True)

    def _on_monitor_update(self, state: SpotifyTrackState) -> None:
        self._state_signal.emit(state)

    def _apply_state(self, state: SpotifyTrackState) -> None:
        prev_key = (self._track.title.lower(), self._track.artist.lower())
        new_key = (state.title.lower(), state.artist.lower())
        track_changed = prev_key != new_key
        self._track = state

        if state.has_session and state.title:
            artists = state.full_artists()
            if not artists and state.artist:
                artists = split_artist_credits(state.artist)
            self._info.set_track(
                state.title,
                artists,
                state.artist_url_map(),
                fallback_artist=state.artist,
                track_url=state.track_url,
            )

            eff_playing = bool(self._locks.resolve("is_playing", state.is_playing))
            self._btn_play.set_icon_kind("pause" if eff_playing else "play")
            self._eq_bars.set_active(eff_playing)
            self._eq_bars.setVisible(self._show_eq)

            if not self._web_api.is_authenticated:
                eff_shuf = bool(self._locks.resolve("shuffle", state.is_shuffle))
                if eff_shuf != self._shuffle:
                    self._shuffle = eff_shuf
                    self._btn_shuffle.set_active(eff_shuf)
                eff_rep = str(self._locks.resolve("repeat", state.repeat_mode))
                if eff_rep != self._repeat:
                    self._repeat = eff_rep
                    self._sync_repeat_icon()

            tid = _extract_track_id(state.track_url)
            if tid and tid != self._current_track_id:
                self._current_track_id = tid
                if self._web_api.is_authenticated:
                    self._run_web_async("like_check", lambda: self._web_api.is_track_liked(tid))

            if state.duration_sec > 0.1:
                self._display_dur_sec = state.duration_sec
            elif track_changed:
                self._display_dur_sec = 0.0

            if track_changed and not self._progress_dragging:
                self._display_pos_sec = max(0.0, state.position_sec)
                self._last_pos_tick_mono = time.monotonic()
            elif not self._progress_dragging and state.position_sec >= 0.0:
                resolved_pos = float(self._locks.resolve("position", state.position_sec))
                # Snap only if drift exceeds 1.5s to keep the local 150ms tick silky smooth
                if abs(resolved_pos - self._display_pos_sec) > 1.5 or not eff_playing:
                    self._display_pos_sec = resolved_pos
                    self._last_pos_tick_mono = time.monotonic()

            if eff_playing and not self._seek_tick_timer.isActive():
                self._last_pos_tick_mono = time.monotonic()
                self._seek_tick_timer.start()
            elif not eff_playing and self._seek_tick_timer.isActive():
                self._seek_tick_timer.stop()
            self._update_time_label()

            self._art_badge.set_thumbnail_bytes(state.thumbnail_bytes)
            art_hash = hash(state.thumbnail_bytes) if state.thumbnail_bytes else 0
            if art_hash != self._last_art_hash:
                self._last_art_hash = art_hash
                if self._dynamic_accent and state.thumbnail_bytes:
                    self._set_accent_target(
                        _extract_accent_from_bytes(state.thumbnail_bytes, self._theme == "light"),
                        animate=True,
                    )
                elif not state.thumbnail_bytes:
                    self._set_accent_target(self._default_accent_hex(), animate=True)
                self._persist_cache_state()
            elif track_changed:
                self._persist_cache_state()
        else:
            self._info.set_track("Spotify", (), {}, self._t("tb_not_playing"))
            self._info.set_time_label("", self._show_time)
            self._btn_play.set_icon_kind("play")
            self._eq_bars.set_active(False)
            self._eq_bars.setVisible(False)
            self._seek_tick_timer.stop()
            self._display_pos_sec = 0.0
            self._display_dur_sec = 0.0
            self._art_badge.set_thumbnail_bytes(None)
            self._last_art_hash = 0
            self._set_accent_target(self._default_accent_hex(), animate=True)

        self._sync_extra_controls_visibility()
        self._sync_visibility_for_session()
        self.update()

    def start(self) -> None:
        if self._running:
            self._sync_attachment()
            self._sync_visibility_for_session()
            self._reposition_on_taskbar()
            return
        self._running = True
        self.show()
        animate_window_fade_in(self, duration_ms=180)
        self._sync_attachment()
        self._reposition_on_taskbar()
        self._sync_visibility_for_session()
        self._monitor.set_visible(self.isVisible())
        self._monitor.start()
        self._dock_timer.start()
        if self._web_api.is_authenticated:
            self._web_poll_timer.start()
            self._poll_web_api_state()

    def stop(self) -> None:
        self._running = False
        self._persist_cache_state()
        self._dock_timer.stop()
        self._seek_tick_timer.stop()
        self._web_poll_timer.stop()
        self._accent_anim_timer.stop()
        self._device_popup.close()
        self._playlist_popup.close()
        self._monitor.stop()
        if sys.platform == "win32" and self._attached_tb_hwnd:
            detach_window_from_taskbar(int(self.winId()))
            self._attached_tb_hwnd = 0
        self.hide()

    def _reposition_on_taskbar(self) -> None:
        if not self._running or self._menu_open or self._popup_open:
            return
        if self._auto_hide and not self._track.has_session:
            if self.isVisible():
                self.hide()
            self._monitor.set_visible(False)
            return
        if sys.platform == "win32" and is_foreground_fullscreen():
            if self.isVisible():
                self.hide()
            self._monitor.set_visible(False)
            return
        if not self.isVisible():
            self.show()
            self._monitor.set_visible(True)
            animate_window_fade_in(self, duration_ms=160)

        tb = get_windows_taskbar_rect() if sys.platform == "win32" else None
        screen = _find_screen_for_rect(tb) or QApplication.primaryScreen()
        if screen is None:
            return
        dpr = max(1.0, float(screen.devicePixelRatio()))
        w_px = int(round(self.width() * dpr))
        h_px = int(round(self.height() * dpr))
        offset_px = int(round(self._offset_x * dpr))

        if sys.platform == "win32":
            self._sync_attachment()

        if tb is not None:
            left_px, top_px, right_px, bottom_px = tb
            tb_w = right_px - left_px
            tb_h = bottom_px - top_px
            if tb_w >= tb_h:
                y_px = top_px + max(1, (tb_h - h_px) // 2)
                if self._position == "right":
                    tray_w = get_tray_notify_width()
                    x_px = max(left_px + 4, right_px - tray_w - w_px - offset_px)
                else:
                    x_px = max(left_px + 4, min(left_px + offset_px, right_px - w_px - 4))
            else:
                x_px = left_px + max(1, (tb_w - w_px) // 2)
                y_px = top_px + max(4, offset_px)
            keep_taskbar_overlay_on_top(int(self.winId()), x_px, y_px, w_px, h_px)
            return

        sgeo = screen.geometry()
        x = sgeo.x() + (sgeo.width() - self.width() - self._offset_x if self._position == "right" else self._offset_x)
        y = sgeo.y() + sgeo.height() - self.height() - 4
        x = max(sgeo.x() + 4, min(x, sgeo.x() + sgeo.width() - self.width() - 4))
        y = max(sgeo.y() + 4, min(y, sgeo.y() + sgeo.height() - self.height() - 4))
        if self.x() != x or self.y() != y:
            self.move(x, y)

    # ------------------------------------------------------------------
    # Context Menu (artist links, dynamic accent, optional Web API auth)
    # ------------------------------------------------------------------

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        artist_actions: dict[object, tuple[str, str]] = {}
        full_artists = self._track.full_artists()
        umap = self._track.artist_url_map()
        if full_artists:
            for nm in full_artists:
                url = umap.get(nm, "")
                if url and re.search(r"(?:spotify:artist:|/artist/)[A-Za-z0-9]{22}", url):
                    act = menu.addAction(self._t("tb_open_artist", artist=nm))
                    artist_actions[act] = (nm, url)
            if artist_actions:
                menu.addSeparator()

        # Move / lock / reset position (from now-playing-taskbar-widget)
        act_move = menu.addAction("Move widget (drag)")
        act_move.setCheckable(True)
        act_move.setChecked(self._move_mode)
        act_reset_pos = menu.addAction("Reset to automatic position")
        menu.addSeparator()

        # Player submenu (Universal SMTC support)
        player_menu = menu.addMenu("Player")
        act_player_any = player_menu.addAction("Any player (Universal)")
        act_player_any.setCheckable(True)
        act_player_any.setChecked(self._player_mode == "any")
        act_player_sp = player_menu.addAction("Spotify only")
        act_player_sp.setCheckable(True)
        act_player_sp.setChecked(self._player_mode != "any")

        # Size presets submenu
        size_menu = menu.addMenu("Size")
        act_size_sm = size_menu.addAction("Small (0.8×)")
        act_size_sm.setCheckable(True)
        act_size_sm.setChecked(self._ctrl_scale < 0.9)
        act_size_md = size_menu.addAction("Normal (1.0×)")
        act_size_md.setCheckable(True)
        act_size_md.setChecked(0.9 <= self._ctrl_scale <= 1.08)
        act_size_lg = size_menu.addAction("Large (1.15×)")
        act_size_lg.setCheckable(True)
        act_size_lg.setChecked(self._ctrl_scale > 1.08)

        # Brightness / Opacity submenu (20% - 100%)
        bright_menu = menu.addMenu(f"Brightness ({self._opacity}%)")
        bright_actions: dict[object, int] = {}
        for pct in (100, 85, 70, 50, 35, 20):
            ba = bright_menu.addAction(f"{pct}%")
            ba.setCheckable(True)
            ba.setChecked(abs(self._opacity - pct) <= 4)
            bright_actions[ba] = pct

        # Individual Buttons submenu
        btn_menu = menu.addMenu("Buttons")
        act_btn_like = btn_menu.addAction("Like (+)")
        act_btn_like.setCheckable(True)
        act_btn_like.setChecked(self._show_like)
        act_btn_shuffle = btn_menu.addAction("Shuffle")
        act_btn_shuffle.setCheckable(True)
        act_btn_shuffle.setChecked(self._show_shuffle)
        act_btn_prev = btn_menu.addAction("Previous")
        act_btn_prev.setCheckable(True)
        act_btn_prev.setChecked(self._show_prev)
        act_btn_play = btn_menu.addAction("Play / Pause")
        act_btn_play.setCheckable(True)
        act_btn_play.setChecked(self._show_play)
        act_btn_next = btn_menu.addAction("Next")
        act_btn_next.setCheckable(True)
        act_btn_next.setChecked(self._show_next)
        act_btn_repeat = btn_menu.addAction("Repeat")
        act_btn_repeat.setCheckable(True)
        act_btn_repeat.setChecked(self._show_repeat)
        act_btn_vol = btn_menu.addAction("Volume")
        act_btn_vol.setCheckable(True)
        act_btn_vol.setChecked(self._show_volume)
        btn_menu.addSeparator()
        act_btn_thumb = btn_menu.addAction("Album art")
        act_btn_thumb.setCheckable(True)
        act_btn_thumb.setChecked(self._show_thumb)
        act_btn_artist = btn_menu.addAction("Artist credits")
        act_btn_artist.setCheckable(True)
        act_btn_artist.setChecked(self._show_artist)
        act_btn_prog = btn_menu.addAction("Progress bar")
        act_btn_prog.setCheckable(True)
        act_btn_prog.setChecked(self._show_progress)
        act_eq = btn_menu.addAction("Equalizer bars")
        act_eq.setCheckable(True)
        act_eq.setChecked(self._show_eq)

        menu.addSeparator()
        act_accent = menu.addAction("Dynamic Album-Art Accent")
        act_accent.setCheckable(True)
        act_accent.setChecked(self._dynamic_accent)

        act_scroll_once = menu.addAction("Scroll title only once")
        act_scroll_once.setCheckable(True)
        act_scroll_once.setChecked(self._scroll_once)

        act_launcher = menu.addAction("Show launcher when closed")
        act_launcher.setCheckable(True)
        act_launcher.setChecked(self._show_launcher)

        act_reset_split = menu.addAction("Reset Button Split Ratio")

        menu.addSeparator()
        act_spotify = menu.addAction(self._t("tb_open_spotify"))
        act_app = menu.addAction(self._t("tb_open_app"))
        menu.addSeparator()
        act_disable = menu.addAction(self._t("tb_disable_widget"))

        menu.adjustSize()
        menu_sz = menu.sizeHint()
        global_pos = self.mapToGlobal(pos)
        widget_top_left = self.mapToGlobal(self.rect().topLeft())
        widget_bottom_left = self.mapToGlobal(self.rect().bottomLeft())

        x = global_pos.x()
        y = widget_top_left.y() - menu_sz.height() - 6

        screen = QApplication.screenAt(global_pos) or QApplication.primaryScreen()
        if screen is not None:
            sgeo = screen.geometry()
            x = max(sgeo.x() + 4, min(x, sgeo.x() + sgeo.width() - menu_sz.width() - 4))
            if y < sgeo.y() + 4:
                y = widget_bottom_left.y() + 6

        self._menu_open = True
        try:
            chosen = menu.exec(QPoint(int(x), int(y)))
        finally:
            self._menu_open = False

        if chosen in artist_actions:
            nm, url = artist_actions[chosen]
            open_spotify_artist(nm, url, track_title=self._track.title)
        elif chosen == act_move:
            self._move_mode = act_move.isChecked()
            self.setCursor(Qt.OpenHandCursor if self._move_mode else Qt.ArrowCursor)
        elif chosen == act_reset_pos:
            self._move_mode = False
            self._offset_x = 12
            self._position = "left"
            self.setCursor(Qt.ArrowCursor)
            self._reposition_on_taskbar()
        elif chosen == act_player_any:
            self._player_mode = "any"
            set_player_mode("any")
            self._monitor.force_refresh(delay_ms=100)
        elif chosen == act_player_sp:
            self._player_mode = "spotify"
            set_player_mode("spotify")
            self._monitor.force_refresh(delay_ms=100)
        elif chosen == act_size_sm:
            self._apply_ctrl_scale(0.8, persist=True)
        elif chosen == act_size_md:
            self._apply_ctrl_scale(1.0, persist=True)
        elif chosen == act_size_lg:
            self._apply_ctrl_scale(1.15, persist=True)
        elif chosen in bright_actions:
            self._opacity = bright_actions[chosen]
            self.update()
        elif chosen == act_btn_like:
            self._show_like = act_btn_like.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_shuffle:
            self._show_shuffle = act_btn_shuffle.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_prev:
            self._show_prev = act_btn_prev.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_play:
            self._show_play = act_btn_play.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_next:
            self._show_next = act_btn_next.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_repeat:
            self._show_repeat = act_btn_repeat.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_vol:
            self._show_volume = act_btn_vol.isChecked()
            self._sync_extra_controls_visibility()
        elif chosen == act_btn_thumb:
            self._show_thumb = act_btn_thumb.isChecked()
            self._art_badge.setVisible(self._show_thumb)
        elif chosen == act_btn_artist:
            self._show_artist = act_btn_artist.isChecked()
            self._info.set_style_options(self._font_size, self._show_artist)
        elif chosen == act_btn_prog:
            self._show_progress = act_btn_prog.isChecked()
            self.update()
        elif chosen == act_eq:
            self._show_eq = act_eq.isChecked()
            self._eq_bars.setVisible(self._show_eq and self._track.has_session)
        elif chosen == act_accent:
            self.apply_options(
                position=self._position,
                offset_x=self._offset_x,
                width=self._widget_width,
                font_size=self._font_size,
                opacity=self._opacity,
                show_thumb=self._show_thumb,
                show_controls=self._show_controls,
                show_artist=self._show_artist,
                show_progress=self._show_progress,
                auto_hide=self._auto_hide,
                dynamic_accent=act_accent.isChecked(),
            )
        elif chosen == act_scroll_once:
            self._scroll_once = act_scroll_once.isChecked()
        elif chosen == act_launcher:
            self._show_launcher = act_launcher.isChecked()
            self.update()
        elif chosen == act_reset_split:
            self._apply_ctrl_scale(1.0, persist=True)
        elif chosen == act_spotify:
            launch_spotify()
        elif chosen == act_app:
            self.open_app_requested.emit()
        elif chosen == act_disable:
            self.disable_requested.emit()

    def sizeHint(self) -> QSize:
        return QSize(self._widget_width, self.DEFAULT_HEIGHT)

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        accent = QColor(*self._accent_cur_rgb)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        bg = QColor("#F7F7F7" if self._theme == "light" else p["card"])
        bg.setAlpha(int(round(255 * (self._opacity / 100.0))))

        # Subtle dynamic accent tint mixed into the widget border
        base_border = QColor(p["border_strong"])
        border = QColor(
            int(round(base_border.red() * 0.72 + accent.red() * 0.28)),
            int(round(base_border.green() * 0.72 + accent.green() * 0.28)),
            int(round(base_border.blue() * 0.72 + accent.blue() * 0.28)),
            min(225, int(round(215 * (self._opacity / 100.0)))),
        )

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(rect, 9, 9)

        if self._show_progress:
            bar_rect = self._progress_bar_rect()
            if bar_rect.width() > 2.0:
                track_bg = QColor(p["text"])
                track_bg.setAlpha(58 if (self._progress_hover or self._progress_dragging) else 44)
                radius = bar_rect.height() / 2.0
                painter.setPen(Qt.NoPen)
                painter.setBrush(track_bg)
                painter.drawRoundedRect(bar_rect, radius, radius)

                if self._display_dur_sec > 0.1 and self._display_pos_sec >= 0.0:
                    ratio = clamp_seek_ratio(self._display_pos_sec / self._display_dur_sec)
                    bar_w = bar_rect.width() * ratio
                    if bar_w > 1.0:
                        painter.setBrush(accent)
                        painter.drawRoundedRect(
                            QRectF(bar_rect.left(), bar_rect.top(), bar_w, bar_rect.height()),
                            radius,
                            radius,
                        )
                    if self._progress_hover or self._progress_dragging:
                        knob_x = bar_rect.left() + bar_w
                        knob_y = bar_rect.center().y()
                        painter.setBrush(QColor("#FFFFFF" if self._theme != "light" else "#1A1A1A"))
                        painter.setPen(QPen(accent, 1.5))
                        painter.drawEllipse(QPointF(knob_x, knob_y), 4.0, 4.0)
