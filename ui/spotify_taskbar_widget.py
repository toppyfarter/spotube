from __future__ import annotations

import os
import re
import sys
import webbrowser
from urllib.parse import quote

from PySide6.QtCore import Property, QEasingCurve, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.spotify_media import (
    SpotifyMediaMonitor,
    SpotifyTrackState,
    attach_window_to_taskbar,
    detach_window_from_taskbar,
    get_taskbar_hwnd,
    get_tray_notify_width,
    get_windows_taskbar_rect,
    is_attached_to_taskbar,
    is_foreground_fullscreen,
    keep_taskbar_overlay_on_top,
    open_spotify_artist,
    send_media_command,
    split_artist_credits,
)
from ui.fluent import PALETTES, ThemeMode, animate_window_fade_in

SPOTIFY_GREEN = "#1DB954"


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

    # Prefer the user's direct Spotify playlist containing this track if available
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

    # Resolve track/album on demand if background metadata fetch hasn't populated track_url yet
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
        # Read-only for tracks without a resolved direct Spotify URI (never fall back to search)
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


class _TaskbarIconButton(QPushButton):
    """Compact vector-icon button with smooth hover and press animations."""

    def __init__(self, icon_kind: str, size: int = 26, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_kind = icon_kind
        self._theme: ThemeMode = "dark"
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

        alpha = int(round(26 * self._hover_t + 24 * self._press_t))
        if alpha > 0:
            bg = QColor(p["text"])
            bg.setAlpha(min(60, alpha))
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 6, 6)

        base_fg = QColor(p["text"]) if self._icon_kind in ("play", "pause") else QColor(p["text_sec"])
        hover_fg = QColor(p["text"])
        t = self._hover_t
        fg = QColor(
            int(base_fg.red() + (hover_fg.red() - base_fg.red()) * t),
            int(base_fg.green() + (hover_fg.green() - base_fg.green()) * t),
            int(base_fg.blue() + (hover_fg.blue() - base_fg.blue()) * t),
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(fg)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        scale = 1.0 - 0.1 * self._press_t
        r = min(self.width(), self.height()) * 0.27 * scale

        if self._icon_kind == "play":
            tri = QPainterPath()
            tri.moveTo(cx - r * 0.55, cy - r * 0.9)
            tri.lineTo(cx + r * 0.95, cy)
            tri.lineTo(cx - r * 0.55, cy + r * 0.9)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif self._icon_kind == "pause":
            bw = max(2.2, r * 0.42)
            bh = r * 1.65
            gap = max(2.2, r * 0.42)
            painter.drawRoundedRect(QRectF(cx - gap / 2.0 - bw, cy - bh / 2.0, bw, bh), 1.0, 1.0)
            painter.drawRoundedRect(QRectF(cx + gap / 2.0, cy - bh / 2.0, bw, bh), 1.0, 1.0)
        elif self._icon_kind == "prev":
            bw = max(1.8, r * 0.28)
            bh = r * 1.45
            painter.drawRoundedRect(QRectF(cx - r * 0.95, cy - bh / 2.0, bw, bh), 0.8, 0.8)
            tri = QPainterPath()
            tri.moveTo(cx + r * 0.85, cy - bh / 2.0)
            tri.lineTo(cx - r * 0.52, cy)
            tri.lineTo(cx + r * 0.85, cy + bh / 2.0)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif self._icon_kind == "next":
            bw = max(1.8, r * 0.28)
            bh = r * 1.45
            painter.drawRoundedRect(QRectF(cx + r * 0.95 - bw, cy - bh / 2.0, bw, bh), 0.8, 0.8)
            tri = QPainterPath()
            tri.moveTo(cx - r * 0.85, cy - bh / 2.0)
            tri.lineTo(cx + r * 0.52, cy)
            tri.lineTo(cx - r * 0.85, cy + bh / 2.0)
            tri.closeSubpath()
            painter.drawPath(tri)


class _SpotifyArtBadge(QWidget):
    """Rounded album art thumbnail with Spotify emblem fallback."""

    def __init__(self, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setFixedSize(size, size)

    def set_thumbnail_bytes(self, data: bytes | None) -> None:
        if not data:
            if self._pixmap is not None:
                self._pixmap = None
                self.update()
            return
        img = QImage.fromData(data)
        if img.isNull():
            return
        scaled = img.scaled(
            self.width() * 2,
            self.height() * 2,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation,
        )
        cx = max(0, (scaled.width() - self.width() * 2) // 2)
        cy = max(0, (scaled.height() - self.height() * 2) // 2)
        cropped = scaled.copy(cx, cy, self.width() * 2, self.height() * 2)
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


class _TrackInfoWidget(QWidget):
    """Displays title and FULL credited artist list where every artist is clickable to open their Spotify page."""

    artist_clicked = Signal(str, str)  # (artist_name, artist_url)
    title_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = "Spotify"
        self._artists: tuple[str, ...] = ()
        self._artist_urls: dict[str, str] = {}
        self._track_url = ""
        self._fallback_artist_label = "Not playing"
        self._theme: ThemeMode = "dark"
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
        self.setMinimumWidth(90)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(40)
        self._scroll_timer.timeout.connect(self._tick_scroll)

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

    def _sync_scroll_timer(self) -> None:
        needs_scroll = (
            self._show_artist
            and bool(self._artists)
            and self.width() > 20
            and self._total_artist_width() > self.width() + 2
        )
        if needs_scroll and not self._scroll_timer.isActive():
            self._scroll_timer.start()
        elif not needs_scroll and self._scroll_timer.isActive():
            self._scroll_timer.stop()
            self._scroll_offset = 0.0

    def _tick_scroll(self) -> None:
        if self._is_hovering or not self._artists:
            return
        overflow = self._total_artist_width() - self.width()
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
            # Clicking blank space focuses Spotify instead of redirecting to the artist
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

        title_fm = QFontMetrics(title_font)
        artist_fm = QFontMetrics(artist_font)

        has_artist_line = self._show_artist and (bool(self._artists) or bool(self._fallback_artist_label))
        title_accent = QColor(SPOTIFY_GREEN if self._theme != "light" else "#12843C")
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
            painter.setPen(title_accent if is_title_hov else QColor(p["text"]))
            painter.drawText(QRectF(0, top_y, w, t_h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)

            artist_y = top_y + t_h + gap
            painter.save()
            painter.setClipRect(QRectF(0, artist_y - 1, w, a_h + 2))
            painter.setFont(artist_font)

            if self._artists:
                x_cursor = -self._scroll_offset
                sep_text = ", "
                sep_w = float(artist_fm.horizontalAdvance(sep_text))
                base_col = QColor(p["text_sec"])
                base_col.setAlpha(235)
                accent_col = QColor(SPOTIFY_GREEN if self._theme != "light" else "#12843C")

                for idx, name in enumerate(self._artists):
                    nw = float(artist_fm.horizontalAdvance(name))
                    hit_rect = QRectF(x_cursor, artist_y, nw, a_h)
                    can_click_artist = self._has_direct_artist_url(name)
                    if can_click_artist:
                        visible_hit = hit_rect.intersected(QRectF(0, artist_y, w, a_h))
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
                a_elided = artist_fm.elidedText(self._fallback_artist_label, Qt.ElideRight, w)
                painter.drawText(QRectF(0, artist_y, w, a_h), Qt.AlignVCenter | Qt.AlignLeft, a_elided)

            painter.restore()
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
            painter.setPen(title_accent if is_title_hov else QColor(p["text"]))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)


class SpotifyTaskbarWidget(QWidget):
    """Windows 10/11 taskbar mini-player widget for Spotify with full clickable artist credits."""

    _state_signal = Signal(object)
    disable_requested = Signal()
    open_app_requested = Signal()

    DEFAULT_WIDTH = 340
    DEFAULT_HEIGHT = 40

    def __init__(
        self,
        theme: ThemeMode = "dark",
        lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: ThemeMode = theme
        self._lang: str = lang or "en"
        self._track = SpotifyTrackState()
        self._monitor = SpotifyMediaMonitor(self._on_monitor_update, interval_sec=0.25)
        self._running = False
        self._attached_tb_hwnd = 0
        self._menu_open = False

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

        flags = (
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(self._widget_width, self.DEFAULT_HEIGHT)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._build_ui()
        self._state_signal.connect(self._apply_state)

        self._dock_timer = QTimer(self)
        self._dock_timer.setInterval(350)
        self._dock_timer.timeout.connect(self._reposition_on_taskbar)

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def set_language(self, lang: str) -> None:
        self._lang = lang or "en"
        self._btn_prev.setToolTip(self._t("tb_prev_tip"))
        self._btn_play.setToolTip(self._t("tb_play_pause_tip"))
        self._btn_next.setToolTip(self._t("tb_next_tip"))
        if not self._track.has_session:
            self._info.set_track("Spotify", (), {}, self._t("tb_not_playing"))

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        row = QHBoxLayout()
        row.setContentsMargins(8, 3, 7, 4)
        row.setSpacing(9)

        self._art_badge = _SpotifyArtBadge(size=30, parent=self)
        row.addWidget(self._art_badge)

        self._info = _TrackInfoWidget(self)
        self._info.artist_clicked.connect(self._on_artist_clicked)
        self._info.title_clicked.connect(self._on_title_clicked)
        row.addWidget(self._info, 1)

        self._controls_wrap = QWidget(self)
        controls = QHBoxLayout(self._controls_wrap)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(1)

        self._btn_prev = _TaskbarIconButton("prev", size=26, parent=self._controls_wrap)
        self._btn_prev.setToolTip(self._t("tb_prev_tip"))
        self._btn_prev.clicked.connect(lambda: send_media_command("prev"))

        self._btn_play = _TaskbarIconButton("play", size=28, parent=self._controls_wrap)
        self._btn_play.setToolTip(self._t("tb_play_pause_tip"))
        self._btn_play.clicked.connect(self._on_play_pause)

        self._btn_next = _TaskbarIconButton("next", size=26, parent=self._controls_wrap)
        self._btn_next.setToolTip(self._t("tb_next_tip"))
        self._btn_next.clicked.connect(lambda: send_media_command("next"))

        controls.addWidget(self._btn_prev)
        controls.addWidget(self._btn_play)
        controls.addWidget(self._btn_next)
        row.addWidget(self._controls_wrap)

        root.addLayout(row)
        self.set_theme(self._theme)
        self.set_language(self._lang)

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

    def apply_options(
        self,
        *,
        position: str = "left",
        offset_x: int = 12,
        width: int = 340,
        font_size: int = 10,
        opacity: int = 94,
        show_thumb: bool = True,
        show_controls: bool = True,
        show_artist: bool = True,
        show_progress: bool = True,
        auto_hide: bool = False,
    ) -> None:
        self._position = "right" if position == "right" else "left"
        self._offset_x = max(0, min(600, int(offset_x)))
        self._widget_width = max(220, min(520, int(width)))
        self._font_size = max(8, min(14, int(font_size)))
        self._opacity = max(40, min(100, int(opacity)))
        self._show_thumb = bool(show_thumb)
        self._show_controls = bool(show_controls)
        self._show_artist = bool(show_artist)
        self._show_progress = bool(show_progress)
        self._auto_hide = bool(auto_hide)

        self._art_badge.setVisible(self._show_thumb)
        self._controls_wrap.setVisible(self._show_controls)
        self._info.set_style_options(self._font_size, self._show_artist)
        self.setFixedSize(self._widget_width, self.DEFAULT_HEIGHT)

        if self._running:
            self._sync_attachment()
            self._sync_visibility_for_session()
            self._reposition_on_taskbar()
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
            self.hide()
            return
        should_hide = self._auto_hide and not self._track.has_session
        if should_hide:
            if self.isVisible():
                self.hide()
        else:
            if not self.isVisible():
                self.show()
                animate_window_fade_in(self, duration_ms=170)

    def _on_monitor_update(self, state: SpotifyTrackState) -> None:
        self._state_signal.emit(state)

    def _on_play_pause(self) -> None:
        send_media_command("play_pause")
        self._btn_play.set_icon_kind("pause" if not self._track.is_playing else "play")

    def _apply_state(self, state: SpotifyTrackState) -> None:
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
            self._btn_play.set_icon_kind("pause" if state.is_playing else "play")
            self._art_badge.set_thumbnail_bytes(state.thumbnail_bytes)
        else:
            self._info.set_track("Spotify", (), {}, self._t("tb_not_playing"))
            self._btn_play.set_icon_kind("play")
            self._art_badge.set_thumbnail_bytes(None)
        self._sync_visibility_for_session()
        self.update()

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme if theme in PALETTES else "dark"
        self._info.set_theme(self._theme)
        self._btn_prev.set_theme(self._theme)
        self._btn_play.set_theme(self._theme)
        self._btn_next.set_theme(self._theme)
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
        self._monitor.start()
        self._dock_timer.start()

    def stop(self) -> None:
        self._running = False
        self._dock_timer.stop()
        self._monitor.stop()
        if sys.platform == "win32" and self._attached_tb_hwnd:
            detach_window_from_taskbar(int(self.winId()))
            self._attached_tb_hwnd = 0
        self.hide()

    def _reposition_on_taskbar(self) -> None:
        if not self._running or self._menu_open:
            return
        if self._auto_hide and not self._track.has_session:
            if self.isVisible():
                self.hide()
            return
        if sys.platform == "win32" and is_foreground_fullscreen():
            if self.isVisible():
                self.hide()
            return
        if not self.isVisible():
            self.show()
            animate_window_fade_in(self, duration_ms=160)

        screen = QApplication.primaryScreen()
        if screen is None:
            return
        dpr = max(1.0, float(screen.devicePixelRatio()))
        w_px = int(round(self.width() * dpr))
        h_px = int(round(self.height() * dpr))
        offset_px = int(round(self._offset_x * dpr))

        tb = get_windows_taskbar_rect() if sys.platform == "win32" else None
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

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        artist_actions: dict[object, tuple[str, str]] = {}
        full_artists = self._track.full_artists()
        umap = self._track.artist_url_map()
        if full_artists:
            for nm in full_artists:
                act = menu.addAction(self._t("tb_open_artist", artist=nm))
                artist_actions[act] = (nm, umap.get(nm, ""))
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

        screen = QApplication.primaryScreen()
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
        elif chosen == act_spotify:
            send_media_command("focus_spotify")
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

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        bg = QColor("#F7F7F7" if self._theme == "light" else p["card"])
        bg.setAlpha(int(round(255 * (self._opacity / 100.0))))
        border = QColor(p["border_strong"])
        border.setAlpha(min(220, int(round(210 * (self._opacity / 100.0)))))

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(rect, 9, 9)

        if self._show_progress:
            bar_margin = 10.0
            track_w = self.width() - 2 * bar_margin
            track_y = self.height() - 4.0
            track_h = 2.5
            if track_w > 2.0:
                track_bg = QColor(p["text"])
                track_bg.setAlpha(46)
                painter.setPen(Qt.NoPen)
                painter.setBrush(track_bg)
                painter.drawRoundedRect(
                    QRectF(bar_margin, track_y, track_w, track_h),
                    1.25,
                    1.25,
                )
                if self._track.duration_sec > 0.1 and self._track.position_sec >= 0:
                    ratio = max(0.0, min(1.0, self._track.position_sec / self._track.duration_sec))
                    bar_w = track_w * ratio
                    if bar_w > 1.0:
                        painter.setBrush(QColor(SPOTIFY_GREEN))
                        painter.drawRoundedRect(
                            QRectF(bar_margin, track_y, bar_w, track_h),
                            1.25,
                            1.25,
                        )
