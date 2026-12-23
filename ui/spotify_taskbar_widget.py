from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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
    send_media_command,
)
from ui.fluent import PALETTES, ThemeMode

SPOTIFY_GREEN = "#1DB954"


class _TaskbarIconButton(QPushButton):
    """Compact vector-icon button styled for the Windows taskbar mini-player."""

    def __init__(self, icon_kind: str, size: int = 26, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_kind = icon_kind
        self._theme: ThemeMode = "dark"
        self._hovered = False
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)

    def set_icon_kind(self, kind: str) -> None:
        if self._icon_kind != kind:
            self._icon_kind = kind
            self.update()

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._pressed:
            bg = QColor(p["text"])
            bg.setAlpha(46)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 6, 6)
        elif self._hovered:
            bg = QColor(p["text"])
            bg.setAlpha(26)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 6, 6)

        fg = QColor(p["text"]) if self._icon_kind in ("play", "pause") else QColor(p["text_sec"])
        if self._hovered:
            fg = QColor(p["text"])
        painter.setPen(Qt.NoPen)
        painter.setBrush(fg)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r = min(self.width(), self.height()) * 0.27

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
        # Center-crop to square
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
    """Crisp, properly spaced title and artist label with click-to-focus-Spotify support."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = "Spotify"
        self._artist = "Not playing"
        self._theme: ThemeMode = "dark"
        self._font_size = 10
        self._show_artist = True
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(90)

    def set_track(self, title: str, artist: str) -> None:
        self._title = title or "Spotify"
        self._artist = artist or ""
        tip = f"{self._title}\n{self._artist}" if self._artist else self._title
        self.setToolTip(tip)
        self.update()

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self.update()

    def set_style_options(self, font_size: int, show_artist: bool) -> None:
        self._font_size = max(8, min(14, int(font_size)))
        self._show_artist = bool(show_artist)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        w = self.width()
        h = self.height()

        title_font = QFont("Segoe UI Variable Text", self._font_size)
        title_font.setWeight(QFont.DemiBold)
        artist_pt = max(7, self._font_size - 1)
        artist_font = QFont("Segoe UI Variable Text", artist_pt)

        title_fm = QFontMetrics(title_font)
        artist_fm = QFontMetrics(artist_font)

        if self._show_artist and self._artist:
            t_h = title_fm.height()
            a_h = artist_fm.height()
            gap = 0 if (t_h + a_h) > h else min(2, max(0, h - t_h - a_h))
            total_h = t_h + gap + a_h
            top_y = (h - total_h) / 2.0

            painter.setFont(title_font)
            painter.setPen(QColor(p["text"]))
            t_elided = title_fm.elidedText(self._title, Qt.ElideRight, w)
            painter.drawText(QRectF(0, top_y, w, t_h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)

            painter.setFont(artist_font)
            artist_col = QColor(p["text_sec"])
            artist_col.setAlpha(235)
            painter.setPen(artist_col)
            a_elided = artist_fm.elidedText(self._artist, Qt.ElideRight, w)
            painter.drawText(QRectF(0, top_y + t_h + gap, w, a_h), Qt.AlignVCenter | Qt.AlignLeft, a_elided)
        else:
            painter.setFont(title_font)
            painter.setPen(QColor(p["text"]))
            t_elided = title_fm.elidedText(self._title, Qt.ElideRight, w)
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignVCenter | Qt.AlignLeft, t_elided)


class SpotifyTaskbarWidget(QWidget):
    """Windows 10/11 taskbar mini-player widget for Spotify (hard-attached or floating)."""

    _state_signal = Signal(object)
    disable_requested = Signal()
    open_app_requested = Signal()

    DEFAULT_WIDTH = 320
    DEFAULT_HEIGHT = 40

    def __init__(self, theme: ThemeMode = "dark", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme: ThemeMode = theme
        self._track = SpotifyTrackState()
        self._monitor = SpotifyMediaMonitor(self._on_monitor_update, interval_sec=1.0)
        self._running = False
        self._attached_tb_hwnd = 0
        self._menu_open = False

        # Configurable options (always hard-attached inside Windows taskbar)
        self._position = "left"  # "left" | "right"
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
        self._info.clicked.connect(lambda: send_media_command("focus_spotify"))
        row.addWidget(self._info, 1)

        self._controls_wrap = QWidget(self)
        controls = QHBoxLayout(self._controls_wrap)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(1)

        self._btn_prev = _TaskbarIconButton("prev", size=26, parent=self._controls_wrap)
        self._btn_prev.setToolTip("Previous track")
        self._btn_prev.clicked.connect(lambda: send_media_command("prev"))

        self._btn_play = _TaskbarIconButton("play", size=28, parent=self._controls_wrap)
        self._btn_play.setToolTip("Play / Pause")
        self._btn_play.clicked.connect(self._on_play_pause)

        self._btn_next = _TaskbarIconButton("next", size=26, parent=self._controls_wrap)
        self._btn_next.setToolTip("Next track")
        self._btn_next.clicked.connect(lambda: send_media_command("next"))

        controls.addWidget(self._btn_prev)
        controls.addWidget(self._btn_play)
        controls.addWidget(self._btn_next)
        row.addWidget(self._controls_wrap)

        root.addLayout(row)
        self.set_theme(self._theme)

    def apply_options(
        self,
        *,
        position: str = "left",
        offset_x: int = 12,
        width: int = 320,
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

    def _on_monitor_update(self, state: SpotifyTrackState) -> None:
        self._state_signal.emit(state)

    def _on_play_pause(self) -> None:
        send_media_command("play_pause")
        self._btn_play.set_icon_kind("pause" if not self._track.is_playing else "play")

    def _apply_state(self, state: SpotifyTrackState) -> None:
        self._track = state
        if state.has_session and state.title:
            self._info.set_track(state.title, state.artist)
            self._btn_play.set_icon_kind("pause" if state.is_playing else "play")
            self._art_badge.set_thumbnail_bytes(state.thumbnail_bytes)
        else:
            self._info.set_track("Spotify", "Not playing")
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
        # Yield cleanly when another app (e.g. game or video) is true fullscreen
        if sys.platform == "win32" and is_foreground_fullscreen():
            if self.isVisible():
                self.hide()
            return
        if not self.isVisible():
            self.show()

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

        # Non-Windows / fallback positioning
        sgeo = screen.geometry()
        x = sgeo.x() + (sgeo.width() - self.width() - self._offset_x if self._position == "right" else self._offset_x)
        y = sgeo.y() + sgeo.height() - self.height() - 4
        x = max(sgeo.x() + 4, min(x, sgeo.x() + sgeo.width() - self.width() - 4))
        y = max(sgeo.y() + 4, min(y, sgeo.y() + sgeo.height() - self.height() - 4))
        if self.x() != x or self.y() != y:
            self.move(x, y)

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        act_spotify = menu.addAction("Open Spotify")
        act_app = menu.addAction("Open StreamVault")
        menu.addSeparator()
        act_disable = menu.addAction("Disable Taskbar Widget")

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
            chosen = menu.exec(menu.mapToParent(menu.rect().topLeft()) * 0 + self._point(x, y))
        finally:
            self._menu_open = False

        if chosen == act_spotify:
            send_media_command("focus_spotify")
        elif chosen == act_app:
            self.open_app_requested.emit()
        elif chosen == act_disable:
            self.disable_requested.emit()

    @staticmethod
    def _point(x: int, y: int):
        from PySide6.QtCore import QPoint

        return QPoint(int(x), int(y))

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
