from __future__ import annotations

import ctypes
import math
import sys
from typing import Literal

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

ThemeMode = Literal["dark", "light", "midnight", "amoled", "spotify", "nord", "sunset"]

THEME_LABELS: dict[str, str] = {
    "dark": "Obsidian Dark",
    "light": "Fluent Light",
    "midnight": "Midnight Blue",
    "amoled": "AMOLED Black",
    "spotify": "Spotify Dark",
    "nord": "Nord Frost",
    "sunset": "Rose Sunset",
}

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#161616",
        "nav_bg": "#161616",
        "content_bg": "#202020",
        "card": "#2B2B2B",
        "card_hover": "#333333",
        "card_alt": "#262626",
        "input_bg": "#1D1D1D",
        "border": "#353535",
        "border_strong": "#484848",
        "border_highlight": "#5A5A5A",
        "divider": "#383838",
        "text": "#FFFFFF",
        "text_sec": "#CFCFCF",
        "text_muted": "#9E9E9E",
        "accent": "#60CDFF",
        "accent_hover": "#54C0F0",
        "accent_pressed": "#44B0DC",
        "accent_text": "#000000",
        "accent_subtle": "#1A3342",
        "btn_bg": "#353535",
        "btn_hover": "#404040",
        "btn_pressed": "#2C2C2C",
        "btn_border": "#484848",
        "danger": "#FF99A4",
        "danger_solid": "#E85564",
        "danger_bg": "#442726",
        "success": "#6CCB5F",
        "success_bg": "#253B24",
        "warning": "#FCE100",
        "warning_bg": "#433519",
        "info_bg": "#20313E",
        "nav_hover": "#242424",
        "nav_active": "#2D2D2D",
        "seg_bg": "#1A1A1A",
        "seg_pill": "#383838",
        "scroll_thumb": "#5A5A5A",
    },
    "light": {
        "bg": "#EAEAEA",
        "nav_bg": "#EAEAEA",
        "content_bg": "#F6F6F6",
        "card": "#FFFFFF",
        "card_hover": "#F8F8F8",
        "card_alt": "#F2F2F2",
        "input_bg": "#FFFFFF",
        "border": "#E1E1E1",
        "border_strong": "#C8C8C8",
        "border_highlight": "#FFFFFF",
        "divider": "#E8E8E8",
        "text": "#1A1A1A",
        "text_sec": "#5A5A5A",
        "text_muted": "#828282",
        "accent": "#0067C0",
        "accent_hover": "#005FB8",
        "accent_pressed": "#0053A0",
        "accent_text": "#FFFFFF",
        "accent_subtle": "#E6F0FA",
        "btn_bg": "#FBFBFB",
        "btn_hover": "#F2F2F2",
        "btn_pressed": "#E8E8E8",
        "btn_border": "#D8D8D8",
        "danger": "#C42B1C",
        "danger_solid": "#C42B1C",
        "danger_bg": "#FDE7E9",
        "success": "#0F7B0F",
        "success_bg": "#DFF6DD",
        "warning": "#9D5D00",
        "warning_bg": "#FFF4CE",
        "info_bg": "#E6F0FA",
        "nav_hover": "#DFDFDF",
        "nav_active": "#FFFFFF",
        "seg_bg": "#E6E6E6",
        "seg_pill": "#FFFFFF",
        "scroll_thumb": "#B8B8B8",
    },
    "midnight": {
        "bg": "#0B1220",
        "nav_bg": "#0B1220",
        "content_bg": "#111A2E",
        "card": "#18233C",
        "card_hover": "#202E4D",
        "card_alt": "#141E34",
        "input_bg": "#0E1626",
        "border": "#243352",
        "border_strong": "#334770",
        "border_highlight": "#476094",
        "divider": "#263657",
        "text": "#F1F5FF",
        "text_sec": "#BAC8E8",
        "text_muted": "#8294BC",
        "accent": "#58A6FF",
        "accent_hover": "#4995EC",
        "accent_pressed": "#3B84D8",
        "accent_text": "#050B14",
        "accent_subtle": "#162C4A",
        "btn_bg": "#21304F",
        "btn_hover": "#2B3E66",
        "btn_pressed": "#1B2842",
        "btn_border": "#334770",
        "danger": "#FF99A4",
        "danger_solid": "#E85564",
        "danger_bg": "#3F212B",
        "success": "#56D364",
        "success_bg": "#1A3528",
        "warning": "#F2CC60",
        "warning_bg": "#3A311B",
        "info_bg": "#162A44",
        "nav_hover": "#152038",
        "nav_active": "#1D2B49",
        "seg_bg": "#0E1626",
        "seg_pill": "#243558",
        "scroll_thumb": "#465D8A",
    },
    "amoled": {
        "bg": "#000000",
        "nav_bg": "#000000",
        "content_bg": "#070707",
        "card": "#111111",
        "card_hover": "#1A1A1A",
        "card_alt": "#0C0C0C",
        "input_bg": "#080808",
        "border": "#222222",
        "border_strong": "#363636",
        "border_highlight": "#4A4A4A",
        "divider": "#262626",
        "text": "#FFFFFF",
        "text_sec": "#CFCFCF",
        "text_muted": "#8A8A8A",
        "accent": "#76D7FF",
        "accent_hover": "#62C8F2",
        "accent_pressed": "#4FB7E2",
        "accent_text": "#000000",
        "accent_subtle": "#0F2936",
        "btn_bg": "#1B1B1B",
        "btn_hover": "#262626",
        "btn_pressed": "#141414",
        "btn_border": "#333333",
        "danger": "#FF99A4",
        "danger_solid": "#E85564",
        "danger_bg": "#33171A",
        "success": "#6CCB5F",
        "success_bg": "#142B14",
        "warning": "#FCE100",
        "warning_bg": "#2E240E",
        "info_bg": "#10232E",
        "nav_hover": "#121212",
        "nav_active": "#1A1A1A",
        "seg_bg": "#0D0D0D",
        "seg_pill": "#262626",
        "scroll_thumb": "#444444",
    },
    "spotify": {
        "bg": "#0E0E0E",
        "nav_bg": "#0E0E0E",
        "content_bg": "#121212",
        "card": "#1A1A1A",
        "card_hover": "#242424",
        "card_alt": "#161616",
        "input_bg": "#141414",
        "border": "#2A2A2A",
        "border_strong": "#3D3D3D",
        "border_highlight": "#4F4F4F",
        "divider": "#2C2C2C",
        "text": "#FFFFFF",
        "text_sec": "#B3B3B3",
        "text_muted": "#878787",
        "accent": "#1DB954",
        "accent_hover": "#1ED760",
        "accent_pressed": "#169C46",
        "accent_text": "#000000",
        "accent_subtle": "#132E1C",
        "btn_bg": "#262626",
        "btn_hover": "#333333",
        "btn_pressed": "#1F1F1F",
        "btn_border": "#3B3B3B",
        "danger": "#FF8E9B",
        "danger_solid": "#E85564",
        "danger_bg": "#3A1F21",
        "success": "#1DB954",
        "success_bg": "#142E1D",
        "warning": "#F5C518",
        "warning_bg": "#362C11",
        "info_bg": "#152B1E",
        "nav_hover": "#181818",
        "nav_active": "#242424",
        "seg_bg": "#121212",
        "seg_pill": "#2E2E2E",
        "scroll_thumb": "#4D4D4D",
    },
    "nord": {
        "bg": "#242933",
        "nav_bg": "#242933",
        "content_bg": "#2E3440",
        "card": "#3B4252",
        "card_hover": "#434C5E",
        "card_alt": "#353B49",
        "input_bg": "#2A303C",
        "border": "#434C5E",
        "border_strong": "#4C566A",
        "border_highlight": "#616E88",
        "divider": "#465063",
        "text": "#ECEFF4",
        "text_sec": "#D8DEE9",
        "text_muted": "#9AA5B8",
        "accent": "#88C0D0",
        "accent_hover": "#7BB4C5",
        "accent_pressed": "#6DA6B7",
        "accent_text": "#1D222B",
        "accent_subtle": "#314652",
        "btn_bg": "#434C5E",
        "btn_hover": "#4C566A",
        "btn_pressed": "#384050",
        "btn_border": "#525D73",
        "danger": "#E08790",
        "danger_solid": "#BF616A",
        "danger_bg": "#433036",
        "success": "#A3BE8C",
        "success_bg": "#344137",
        "warning": "#EBCB8B",
        "warning_bg": "#474031",
        "info_bg": "#324250",
        "nav_hover": "#313845",
        "nav_active": "#3B4252",
        "seg_bg": "#282E3A",
        "seg_pill": "#4C566A",
        "scroll_thumb": "#616E88",
    },
    "sunset": {
        "bg": "#1A1118",
        "nav_bg": "#1A1118",
        "content_bg": "#231721",
        "card": "#2F202C",
        "card_hover": "#3A2837",
        "card_alt": "#291B26",
        "input_bg": "#1E141C",
        "border": "#422E3E",
        "border_strong": "#573E52",
        "border_highlight": "#6E4F68",
        "divider": "#473142",
        "text": "#FDF2F8",
        "text_sec": "#E2C6D8",
        "text_muted": "#AB8CA0",
        "accent": "#FF7A9E",
        "accent_hover": "#FF6690",
        "accent_pressed": "#E8527B",
        "accent_text": "#1A0B12",
        "accent_subtle": "#432132",
        "btn_bg": "#3A2736",
        "btn_hover": "#473042",
        "btn_pressed": "#30202D",
        "btn_border": "#573E52",
        "danger": "#FF99A4",
        "danger_solid": "#E85564",
        "danger_bg": "#47212A",
        "success": "#7DD89B",
        "success_bg": "#1F3B2B",
        "warning": "#FFC86B",
        "warning_bg": "#47341B",
        "info_bg": "#392238",
        "nav_hover": "#281A25",
        "nav_active": "#342231",
        "seg_bg": "#1D131B",
        "seg_pill": "#493144",
        "scroll_thumb": "#6E4F68",
    },
}


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def draw_fluent_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: QColor,
    stroke_width: float = 1.6,
) -> None:
    """Draw crisp monochrome Fluent vector icons at any DPI."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(color, stroke_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    cx = rect.center().x()
    cy = rect.center().y()
    s = min(rect.width(), rect.height())
    r = s * 0.42

    if name == "download":
        painter.drawLine(QPointF(cx, cy - r * 0.85), QPointF(cx, cy + r * 0.35))
        painter.drawLine(QPointF(cx - r * 0.42, cy - r * 0.05), QPointF(cx, cy + r * 0.38))
        painter.drawLine(QPointF(cx + r * 0.42, cy - r * 0.05), QPointF(cx, cy + r * 0.38))
        path = QPainterPath()
        path.moveTo(cx - r * 0.8, cy + r * 0.45)
        path.lineTo(cx - r * 0.8, cy + r * 0.82)
        path.lineTo(cx + r * 0.8, cy + r * 0.82)
        path.lineTo(cx + r * 0.8, cy + r * 0.45)
        painter.drawPath(path)

    elif name == "history":
        arc_rect = QRectF(cx - r * 0.82, cy - r * 0.82, r * 1.64, r * 1.64)
        painter.drawArc(arc_rect, 45 * 16, 275 * 16)
        painter.drawLine(QPointF(cx - r * 0.82, cy - r * 0.3), QPointF(cx - r * 0.82, cy - r * 0.72))
        painter.drawLine(QPointF(cx - r * 0.42, cy - r * 0.72), QPointF(cx - r * 0.82, cy - r * 0.72))
        painter.drawLine(QPointF(cx, cy - r * 0.42), QPointF(cx, cy + r * 0.05))
        painter.drawLine(QPointF(cx, cy + r * 0.05), QPointF(cx + r * 0.35, cy + r * 0.25))

    elif name == "settings":
        painter.drawEllipse(QPointF(cx, cy), r * 0.34, r * 0.34)
        outer_r = r * 0.86
        inner_r = r * 0.64
        pts: list[QPointF] = []
        teeth = 8
        for i in range(teeth * 4):
            ang = (i * 2.0 * math.pi) / (teeth * 4)
            rad = outer_r if (i % 4 in (0, 1)) else inner_r
            pts.append(QPointF(cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        path = QPainterPath()
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        painter.drawPath(path)

    elif name == "menu":
        w = r * 0.85
        for dy in (-r * 0.5, 0.0, r * 0.5):
            painter.drawLine(QPointF(cx - w, cy + dy), QPointF(cx + w, cy + dy))

    elif name == "paste":
        bw, bh = r * 0.72, r * 0.88
        painter.drawRoundedRect(QRectF(cx - bw, cy - bh + r * 0.14, bw * 2, bh * 1.85 - r * 0.14), 2.5, 2.5)
        painter.drawRoundedRect(QRectF(cx - r * 0.32, cy - bh - r * 0.04, r * 0.64, r * 0.32), 1.5, 1.5)

    elif name == "search":
        painter.drawEllipse(QPointF(cx - r * 0.16, cy - r * 0.16), r * 0.54, r * 0.54)
        painter.drawLine(QPointF(cx + r * 0.24, cy + r * 0.24), QPointF(cx + r * 0.78, cy + r * 0.78))

    elif name == "folder":
        path = QPainterPath()
        path.moveTo(cx - r * 0.85, cy - r * 0.6)
        path.lineTo(cx - r * 0.2, cy - r * 0.6)
        path.lineTo(cx, cy - r * 0.35)
        path.lineTo(cx + r * 0.85, cy - r * 0.35)
        path.lineTo(cx + r * 0.85, cy + r * 0.68)
        path.lineTo(cx - r * 0.85, cy + r * 0.68)
        path.closeSubpath()
        painter.drawPath(path)

    elif name == "video":
        painter.drawRoundedRect(QRectF(cx - r * 0.86, cy - r * 0.62, r * 1.72, r * 1.24), 2.5, 2.5)
        tri = QPainterPath()
        tri.moveTo(cx - r * 0.2, cy - r * 0.28)
        tri.lineTo(cx + r * 0.36, cy)
        tri.lineTo(cx - r * 0.2, cy + r * 0.28)
        tri.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(tri)

    elif name == "audio":
        painter.drawEllipse(QPointF(cx - r * 0.36, cy + r * 0.48), r * 0.24, r * 0.2)
        painter.drawEllipse(QPointF(cx + r * 0.44, cy + r * 0.34), r * 0.24, r * 0.2)
        painter.drawLine(QPointF(cx - r * 0.12, cy + r * 0.45), QPointF(cx - r * 0.12, cy - r * 0.55))
        painter.drawLine(QPointF(cx + r * 0.68, cy + r * 0.31), QPointF(cx + r * 0.68, cy - r * 0.7))
        painter.drawLine(QPointF(cx - r * 0.12, cy - r * 0.55), QPointF(cx + r * 0.68, cy - r * 0.7))

    elif name == "sliders":
        for dy, knob_x in ((-r * 0.48, -r * 0.25), (0.0, r * 0.3), (r * 0.48, -r * 0.1)):
            painter.drawLine(QPointF(cx - r * 0.82, cy + dy), QPointF(cx + r * 0.82, cy + dy))
            painter.setBrush(color)
            painter.drawEllipse(QPointF(cx + knob_x, cy + dy), r * 0.18, r * 0.18)
            painter.setBrush(Qt.NoBrush)

    elif name == "check":
        painter.drawLine(QPointF(cx - r * 0.62, cy + r * 0.05), QPointF(cx - r * 0.14, cy + r * 0.52))
        painter.drawLine(QPointF(cx - r * 0.14, cy + r * 0.52), QPointF(cx + r * 0.68, cy - r * 0.42))

    elif name == "close":
        d = r * 0.52
        painter.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
        painter.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))

    elif name == "chevron_down":
        painter.drawLine(QPointF(cx - r * 0.52, cy - r * 0.2), QPointF(cx, cy + r * 0.32))
        painter.drawLine(QPointF(cx, cy + r * 0.32), QPointF(cx + r * 0.52, cy - r * 0.2))

    elif name == "chevron_up":
        painter.drawLine(QPointF(cx - r * 0.52, cy + r * 0.2), QPointF(cx, cy - r * 0.32))
        painter.drawLine(QPointF(cx, cy - r * 0.32), QPointF(cx + r * 0.52, cy + r * 0.2))

    elif name == "info":
        painter.drawEllipse(QPointF(cx, cy), r * 0.82, r * 0.82)
        painter.drawLine(QPointF(cx, cy - r * 0.08), QPointF(cx, cy + r * 0.42))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy - r * 0.4), r * 0.07, r * 0.07)

    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(QPointF(cx, cy), r * 0.78, r * 0.78)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + r * 0.38, cy - r * 0.28), r * 0.66, r * 0.66)
        crescent = path.subtracted(cut)
        painter.drawPath(crescent)

    elif name == "external":
        painter.drawLine(QPointF(cx - r * 0.1, cy + r * 0.1), QPointF(cx + r * 0.72, cy - r * 0.72))
        painter.drawLine(QPointF(cx + r * 0.18, cy - r * 0.72), QPointF(cx + r * 0.72, cy - r * 0.72))
        painter.drawLine(QPointF(cx + r * 0.72, cy - r * 0.72), QPointF(cx + r * 0.72, cy - r * 0.18))
        p = QPainterPath()
        p.moveTo(cx - r * 0.1, cy - r * 0.65)
        p.lineTo(cx - r * 0.72, cy - r * 0.65)
        p.lineTo(cx - r * 0.72, cy + r * 0.72)
        p.lineTo(cx + r * 0.65, cy + r * 0.72)
        p.lineTo(cx + r * 0.65, cy + r * 0.1)
        painter.drawPath(p)

    elif name == "trash":
        painter.drawLine(QPointF(cx - r * 0.65, cy - r * 0.45), QPointF(cx + r * 0.65, cy - r * 0.45))
        painter.drawLine(QPointF(cx - r * 0.25, cy - r * 0.72), QPointF(cx + r * 0.25, cy - r * 0.72))
        painter.drawRoundedRect(QRectF(cx - r * 0.5, cy - r * 0.45, r, r * 1.18), 2.0, 2.0)

    elif name == "link":
        painter.drawRoundedRect(QRectF(cx - r * 0.78, cy - r * 0.28, r * 0.9, r * 0.56), 3.0, 3.0)
        painter.drawRoundedRect(QRectF(cx - r * 0.12, cy - r * 0.28, r * 0.9, r * 0.56), 3.0, 3.0)

    elif name == "globe":
        painter.drawEllipse(QPointF(cx, cy), r * 0.82, r * 0.82)
        painter.drawEllipse(QPointF(cx, cy), r * 0.38, r * 0.82)
        painter.drawLine(QPointF(cx - r * 0.82, cy), QPointF(cx + r * 0.82, cy))

    painter.restore()


class FluentIconLabel(QWidget):
    """Standalone vector Fluent icon widget that adapts automatically to theme."""

    def __init__(
        self,
        icon_name: str,
        size: int = 18,
        accent: bool = False,
        muted: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._accent = accent
        self._muted = muted
        self.setFixedSize(size, size)

    def setIconName(self, name: str) -> None:
        self._icon_name = name
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        if self._accent:
            color = QColor(p["accent"])
        elif self._muted:
            color = QColor(p["text_sec"])
        else:
            color = QColor(p["text"])
        draw_fluent_icon(painter, self._icon_name, QRectF(1, 1, self.width() - 2, self.height() - 2), color)


def apply_win11_dwm(widget: QWidget, theme: ThemeMode = "dark") -> None:
    """Apply native DWM dark mode, rounded corners, and Mica backdrop."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        use_dark = ctypes.c_int(0 if theme == "light" else 1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(use_dark), ctypes.sizeof(use_dark))
        corner_pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))
        backdrop = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
    except Exception:
        pass


def build_qss(theme: ThemeMode) -> str:
    p = PALETTES.get(theme, PALETTES["dark"])
    return f"""
    QMainWindow, QWidget#RootWindow {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {p['text']};
        font-family: "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", sans-serif;
    }}
    QFrame#NavRail {{
        background-color: {p['nav_bg']};
        border: none;
    }}
    QFrame#ContentViewport {{
        background-color: {p['content_bg']};
        border-top: 1px solid {p['border']};
        border-left: 1px solid {p['border']};
        border-top-left-radius: 12px;
    }}
    QFrame#IconTile {{
        background-color: {p['accent_subtle']};
        border: 1px solid {p['border']};
        border-radius: 8px;
    }}
    QFrame#CardDivider {{
        background-color: {p['divider']};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}
    QLabel#PageTitle {{
        font-family: "Segoe UI Variable Display", "Segoe UI Variable", "Segoe UI", sans-serif;
        font-size: 28px;
        font-weight: 600;
        color: {p['text']};
        letter-spacing: -0.3px;
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 600;
        color: {p['text']};
    }}
    QLabel#MutedLabel {{
        font-size: 12px;
        color: {p['text_sec']};
    }}
    QLabel#PillBadge {{
        background-color: {p['accent_subtle']};
        color: {p['accent']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 2px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLineEdit, QPlainTextEdit, QTextEdit {{
        background-color: {p['input_bg']};
        color: {p['text']};
        border: 1px solid {p['border_strong']};
        border-bottom: 2px solid {p['text_muted']};
        border-radius: 8px;
        padding: 8px 13px;
        font-size: 13px;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_text']};
    }}
    QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover {{
        border: 1px solid {p['border_highlight']};
        border-bottom: 2px solid {p['text_sec']};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border: 1px solid {p['border_strong']};
        border-bottom: 2px solid {p['accent']};
    }}
    QComboBox {{
        background-color: {p['btn_bg']};
        color: {p['text']};
        border: 1px solid {p['btn_border']};
        border-radius: 6px;
        padding: 6px 12px;
        min-height: 22px;
        font-size: 13px;
    }}
    QComboBox:hover {{
        background-color: {p['btn_hover']};
    }}
    QComboBox:disabled {{
        color: {p['text_muted']};
        background-color: {p['card']};
        border-color: {p['border']};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 26px;
    }}
    QComboBox::down-arrow {{
        image: none;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {p['text_sec']};
        margin-right: 8px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['card']};
        color: {p['text']};
        border: 1px solid {p['border_strong']};
        border-radius: 8px;
        selection-background-color: {p['nav_active']};
        selection-color: {p['text']};
        padding: 4px;
        outline: 0;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 28px;
        padding: 4px 10px;
        border-radius: 5px;
    }}
    QComboBox QAbstractItemView::item:hover {{
        background-color: {p['nav_hover']};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 6px 2px 6px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p['scroll_thumb']};
        border-radius: 3px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p['text_muted']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
    """


class CardDivider(QFrame):
    """Subtle 1px WinUI 3 horizontal divider inside cards."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CardDivider")
        self.setFixedHeight(1)


class FluentComboBox(QComboBox):
    """ComboBox with smooth hover/open transitions and rotating chevron arrow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(34)

        self._hover_t = 0.0
        self._open_t = 0.0
        self._arrow_angle = 0.0
        self._content_alpha = 1.0

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(130)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._open_anim = QPropertyAnimation(self, b"open_t", self)
        self._open_anim.setDuration(180)
        self._open_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._arrow_anim = QPropertyAnimation(self, b"arrow_angle", self)
        self._arrow_anim.setDuration(200)
        self._arrow_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._pulse_anim = QPropertyAnimation(self, b"content_alpha", self)
        self._pulse_anim.setDuration(220)
        self._pulse_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._popup_anim: QPropertyAnimation | None = None

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = val
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def get_open_t(self) -> float:
        return self._open_t

    def set_open_t(self, val: float) -> None:
        self._open_t = val
        self.update()

    open_t = Property(float, get_open_t, set_open_t)

    def get_arrow_angle(self) -> float:
        return self._arrow_angle

    def set_arrow_angle(self, val: float) -> None:
        self._arrow_angle = val
        self.update()

    arrow_angle = Property(float, get_arrow_angle, set_arrow_angle)

    def get_content_alpha(self) -> float:
        return self._content_alpha

    def set_content_alpha(self, val: float) -> None:
        self._content_alpha = val
        self.update()

    content_alpha = Property(float, get_content_alpha, set_content_alpha)

    def pulseTransition(self) -> None:
        """Smoothly fade-pulse text & highlight when combo options change."""
        self._pulse_anim.stop()
        self._pulse_anim.setStartValue(0.25)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.start()

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_t)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def showPopup(self) -> None:
        self._arrow_anim.stop()
        self._arrow_anim.setStartValue(self._arrow_angle)
        self._arrow_anim.setEndValue(180.0)
        self._arrow_anim.start()

        self._open_anim.stop()
        self._open_anim.setStartValue(self._open_t)
        self._open_anim.setEndValue(1.0)
        self._open_anim.start()

        super().showPopup()

        popup = self.view().window()
        if popup and popup is not self.window():
            popup.setWindowOpacity(0.0)
            anim = QPropertyAnimation(popup, b"windowOpacity", self)
            anim.setDuration(140)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            self._popup_anim = anim
            anim.start()

    def hidePopup(self) -> None:
        super().hidePopup()
        self._arrow_anim.stop()
        self._arrow_anim.setStartValue(self._arrow_angle)
        self._arrow_anim.setEndValue(0.0)
        self._arrow_anim.start()

        self._open_anim.stop()
        self._open_anim.setStartValue(self._open_t)
        self._open_anim.setEndValue(0.0)
        self._open_anim.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        enabled = self.isEnabled()

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        if not enabled:
            bg = QColor(p["card"])
            border = QColor(p["border"])
            fg = QColor(p["text_muted"])
        else:
            bg = _lerp_color(QColor(p["btn_bg"]), QColor(p["btn_hover"]), self._hover_t)
            bg = _lerp_color(bg, QColor(p["card_alt"]), self._open_t * 0.6)
            border = _lerp_color(QColor(p["btn_border"]), QColor(p["border_highlight"]), self._hover_t)
            fg = QColor(p["text"])

        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, 6.0, 6.0)

        if enabled:
            spec = QColor(255, 255, 255, 22 if theme == "dark" else 160)
            painter.setPen(QPen(spec, 1.0))
            painter.drawLine(QPointF(7.0, 1.2), QPointF(self.width() - 7.0, 1.2))

        if enabled and self._open_t > 0.01:
            accent = QColor(p["accent"])
            accent.setAlpha(int(255 * self._open_t))
            painter.setPen(Qt.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(
                QRectF(6.0, self.height() - 2.5, self.width() - 12.0, 2.0),
                1.0,
                1.0,
            )

        text_fg = QColor(fg)
        text_fg.setAlpha(int(fg.alpha() * self._content_alpha))
        painter.setPen(text_fg)
        font = QFont("Segoe UI Variable Text", 10)
        painter.setFont(font)
        avail_w = max(10, self.width() - 42)
        elided = painter.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, avail_w)
        painter.drawText(QRectF(12.0, 0.0, float(avail_w), float(self.height())), Qt.AlignVCenter | Qt.AlignLeft, elided)

        arrow_color = _lerp_color(QColor(p["text_sec"]), QColor(p["accent"]), self._open_t) if enabled else QColor(p["text_muted"])
        cx = self.width() - 18.0
        cy = self.height() / 2.0
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._arrow_angle)
        draw_fluent_icon(painter, "chevron_down", QRectF(-6.0, -6.0, 12.0, 12.0), arrow_color, stroke_width=1.65)
        painter.restore()


class FluentCard(QFrame):
    """rounded card container with subtle top elevation highlight and optional hover lift."""

    def __init__(
        self,
        parent: QWidget | None = None,
        alt: bool = False,
        interactive: bool = False,
    ) -> None:
        super().__init__(parent)
        self._alt = alt
        self._interactive = interactive
        self._hover_t = 0.0
        self._anim = QPropertyAnimation(self, b"hover_t", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setAttribute(Qt.WA_Hover, interactive)

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = val
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def enterEvent(self, event) -> None:
        if self._interactive:
            self._anim.stop()
            self._anim.setStartValue(self._hover_t)
            self._anim.setEndValue(1.0)
            self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._interactive:
            self._anim.stop()
            self._anim.setStartValue(self._hover_t)
            self._anim.setEndValue(0.0)
            self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        base = QColor(p["card_alt"] if self._alt else p["card"])
        hover = QColor(p["card_hover"])
        fill = _lerp_color(base, hover, self._hover_t)

        border_base = QColor(p["border"])
        border_hover = QColor(p["border_strong"])
        border = _lerp_color(border_base, border_hover, self._hover_t)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 10.0, 10.0)

        if theme == "dark":
            painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
            painter.drawLine(QPointF(11.0, 1.5), QPointF(self.width() - 11.0, 1.5))
        else:
            painter.setPen(QPen(QColor(0, 0, 0, 22), 1.0))
            painter.drawLine(QPointF(11.0, self.height() - 1.0), QPointF(self.width() - 11.0, self.height() - 1.0))


class FluentButton(QPushButton):
    """Animated WinUI 3 button ('standard', 'accent', 'danger', 'subtle')."""

    def __init__(
        self,
        text: str = "",
        variant: Literal["standard", "accent", "danger", "subtle"] = "standard",
        icon_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._variant: Literal["standard", "accent", "danger", "subtle"] = variant
        self._icon_name = icon_name
        self._hover_t = 0.0
        self._press_t = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(34)

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(120)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._press_anim = QPropertyAnimation(self, b"press_t", self)
        self._press_anim.setDuration(80)
        self._press_anim.setEasingCurve(QEasingCurve.OutCubic)

        self.setVariant(variant)

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = val
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def get_press_t(self) -> float:
        return self._press_t

    def set_press_t(self, val: float) -> None:
        self._press_t = val
        self.update()

    press_t = Property(float, get_press_t, set_press_t)

    def setIconName(self, icon_name: str | None) -> None:
        self._icon_name = icon_name
        self.updateGeometry()
        self.update()

    def setVariant(self, variant: Literal["standard", "accent", "danger", "subtle"]) -> None:
        self._variant = variant
        self.update()

    def sizeHint(self) -> QSize:
        font = QFont("Segoe UI Variable Text", 10)
        font.setWeight(QFont.DemiBold if self._variant in ("accent", "danger") else QFont.Medium)
        fm = QFontMetrics(font)
        text = self.text()
        w = fm.horizontalAdvance(text) + (38 if text else 18)
        if self._icon_name:
            w += 22 if text else 16
        return QSize(max(34, w), 34)

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_t)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.LeftButton:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        enabled = self.isEnabled()

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)

        if self._variant == "accent":
            if not enabled:
                bg = QColor(p["border"])
                fg = QColor(p["text_muted"])
                border = bg
            else:
                bg = _lerp_color(QColor(p["accent"]), QColor(p["accent_hover"]), self._hover_t)
                bg = _lerp_color(bg, QColor(p["accent_pressed"]), self._press_t)
                fg = QColor(p["accent_text"])
                border = bg
        elif self._variant == "danger":
            base_bg = QColor(p["danger_bg"])
            base_bg.setAlpha(0)
            hover_bg = QColor(p["danger_solid"])
            bg = _lerp_color(base_bg, hover_bg, self._hover_t)
            if not enabled:
                fg = QColor(p["text_muted"])
                border = QColor(p["border"])
            else:
                fg = _lerp_color(QColor(p["danger"]), QColor("#FFFFFF"), self._hover_t)
                border = _lerp_color(QColor(p["danger"]), hover_bg, self._hover_t)
        elif self._variant == "subtle":
            base_bg = QColor(p["nav_hover"])
            base_bg.setAlpha(0)
            bg = _lerp_color(base_bg, QColor(p["nav_hover"]), self._hover_t)
            bg = _lerp_color(bg, QColor(p["nav_active"]), self._press_t)
            fg = QColor(p["text"] if enabled else p["text_muted"])
            border = QColor(0, 0, 0, 0)
        else:
            if not enabled:
                bg = QColor(p["card"])
                fg = QColor(p["text_muted"])
                border = QColor(p["border"])
            else:
                bg = _lerp_color(QColor(p["btn_bg"]), QColor(p["btn_hover"]), self._hover_t)
                bg = _lerp_color(bg, QColor(p["btn_pressed"]), self._press_t)
                fg = QColor(p["text"])
                border = QColor(p["btn_border"])

        painter.setPen(QPen(border, 1.0) if border.alpha() > 0 else Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, 6.0, 6.0)

        if enabled and self._variant in ("standard", "accent"):
            spec = QColor(255, 255, 255, 48 if self._variant == "accent" else (24 if theme == "dark" else 180))
            painter.setPen(QPen(spec, 1.0))
            painter.drawLine(QPointF(7.0, 1.2), QPointF(self.width() - 7.0, 1.2))

        y_off = 0.8 * self._press_t
        font = QFont("Segoe UI Variable Text", 10)
        font.setWeight(QFont.DemiBold if self._variant in ("accent", "danger") else QFont.Medium)
        painter.setFont(font)
        painter.setPen(fg)

        text = self.text()
        if self._icon_name and text:
            fm = painter.fontMetrics()
            icon_sz = 14.0
            gap = 7.0
            total_w = icon_sz + gap + fm.horizontalAdvance(text)
            start_x = (self.width() - total_w) / 2.0
            icon_rect = QRectF(start_x, (self.height() - icon_sz) / 2.0 + y_off, icon_sz, icon_sz)
            draw_fluent_icon(painter, self._icon_name, icon_rect, fg, stroke_width=1.6)
            text_rect = QRectF(start_x + icon_sz + gap, y_off, fm.horizontalAdvance(text) + 4, self.height())
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)
        elif self._icon_name:
            icon_sz = 16.0
            icon_rect = QRectF(
                (self.width() - icon_sz) / 2.0,
                (self.height() - icon_sz) / 2.0 + y_off,
                icon_sz,
                icon_sz,
            )
            draw_fluent_icon(painter, self._icon_name, icon_rect, fg, stroke_width=1.6)
        else:
            painter.drawText(QRectF(0, y_off, self.width(), self.height()), Qt.AlignCenter, text)


class FluentToggle(QCheckBox):
    """Animated WinUI 3 ToggleSwitch with color, position, and knob-scale animation."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 22)
        self._knob_pos = 23.0 if checked else 4.0
        self._color_t = 1.0 if checked else 0.0
        self._knob_r = 6.0

        self._pos_anim = QPropertyAnimation(self, b"knob_pos", self)
        self._pos_anim.setDuration(170)
        self._pos_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._col_anim = QPropertyAnimation(self, b"color_t", self)
        self._col_anim.setDuration(170)
        self._col_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._r_anim = QPropertyAnimation(self, b"knob_r", self)
        self._r_anim.setDuration(110)
        self._r_anim.setEasingCurve(QEasingCurve.OutCubic)

        self.toggled.connect(self._animate)

    def get_knob_pos(self) -> float:
        return self._knob_pos

    def set_knob_pos(self, value: float) -> None:
        self._knob_pos = value
        self.update()

    knob_pos = Property(float, get_knob_pos, set_knob_pos)

    def get_color_t(self) -> float:
        return self._color_t

    def set_color_t(self, value: float) -> None:
        self._color_t = value
        self.update()

    color_t = Property(float, get_color_t, set_color_t)

    def get_knob_r(self) -> float:
        return self._knob_r

    def set_knob_r(self, value: float) -> None:
        self._knob_r = value
        self.update()

    knob_r = Property(float, get_knob_r, set_knob_r)

    def _animate(self, checked: bool) -> None:
        self._pos_anim.stop()
        self._pos_anim.setStartValue(self._knob_pos)
        self._pos_anim.setEndValue(23.0 if checked else 4.0)
        self._pos_anim.start()

        self._col_anim.stop()
        self._col_anim.setStartValue(self._color_t)
        self._col_anim.setEndValue(1.0 if checked else 0.0)
        self._col_anim.start()

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._r_anim.stop()
            self._r_anim.setStartValue(self._knob_r)
            self._r_anim.setEndValue(7.0)
            self._r_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._r_anim.stop()
        self._r_anim.setStartValue(self._knob_r)
        self._r_anim.setEndValue(6.0)
        self._r_anim.start()
        super().leaveEvent(event)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        off_bg = QColor(p["input_bg"])
        on_bg = QColor(p["accent"])
        bg = _lerp_color(off_bg, on_bg, self._color_t)

        off_border = QColor(p["border_strong"])
        border = _lerp_color(off_border, on_bg, self._color_t)

        off_knob = QColor(p["text_sec"])
        on_knob = QColor(p["accent_text"])
        knob = _lerp_color(off_knob, on_knob, self._color_t)

        if not self.isEnabled():
            bg.setAlpha(110)
            border.setAlpha(110)
            knob.setAlpha(120)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        painter.setPen(QPen(border, 1.2))
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, 10.0, 10.0)

        painter.setPen(Qt.NoPen)
        painter.setBrush(knob)
        cy = self.height() / 2.0
        cx = self._knob_pos + 7.0
        painter.drawEllipse(QPointF(cx, cy), self._knob_r, self._knob_r)


class FluentSegmentedControl(QWidget):
    """segmented pill control with smoothly sliding indicator."""

    currentIndexChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, object, str | None]] = []
        self._current_index = 0
        self._hover_index = -1
        self._pill_x = 3.0
        self._pill_w = 0.0

        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

        self._anim_x = QPropertyAnimation(self, b"pill_x", self)
        self._anim_x.setDuration(210)
        self._anim_x.setEasingCurve(QEasingCurve.OutCubic)

        self._anim_w = QPropertyAnimation(self, b"pill_w", self)
        self._anim_w.setDuration(210)
        self._anim_w.setEasingCurve(QEasingCurve.OutCubic)

    def sizeHint(self) -> QSize:
        n = max(1, len(self._items))
        fm = QFontMetrics(QFont("Segoe UI Variable Text", 10, QFont.DemiBold))
        max_seg = 76
        for label, _, icon_name in self._items:
            w = fm.horizontalAdvance(label) + 28
            if icon_name:
                w += 19
            max_seg = max(max_seg, w)
        return QSize(max(140, max_seg * n + 8), 36)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def get_pill_x(self) -> float:
        return self._pill_x

    def set_pill_x(self, val: float) -> None:
        self._pill_x = val
        self.update()

    pill_x = Property(float, get_pill_x, set_pill_x)

    def get_pill_w(self) -> float:
        return self._pill_w

    def set_pill_w(self, val: float) -> None:
        self._pill_w = val
        self.update()

    pill_w = Property(float, get_pill_w, set_pill_w)

    def addItem(self, label: str, data: object = None, icon_name: str | None = None) -> None:
        self._items.append((label, data, icon_name))
        self.updateGeometry()
        self._snap_pill()
        self.update()

    def setItemText(self, index: int, label: str) -> None:
        if 0 <= index < len(self._items):
            _, data, icon_name = self._items[index]
            self._items[index] = (label, data, icon_name)
            self.updateGeometry()
            self._snap_pill()
            self.update()

    def currentIndex(self) -> int:
        return self._current_index

    def currentData(self) -> object:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][1]
        return None

    def findData(self, data: object) -> int:
        for i, (_, d, _) in enumerate(self._items):
            if d == data:
                return i
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if not self._items:
            return
        index = max(0, min(len(self._items) - 1, index))
        if index == self._current_index:
            self._snap_pill()
            return
        self._current_index = index
        if self.isVisible():
            self._animate_pill()
        else:
            self._snap_pill()
        if not self.signalsBlocked():
            self.currentIndexChanged.emit(index)

    def _segment_rect(self, index: int) -> QRectF:
        n = max(1, len(self._items))
        pad = 3.0
        usable_w = max(10.0, self.width() - pad * 2)
        seg_w = usable_w / n
        return QRectF(pad + index * seg_w, pad, seg_w, self.height() - pad * 2)

    def _snap_pill(self) -> None:
        if not self._items:
            return
        self._anim_x.stop()
        self._anim_w.stop()
        r = self._segment_rect(self._current_index)
        self._pill_x = r.x()
        self._pill_w = r.width()
        self.update()

    def _animate_pill(self) -> None:
        if not self._items:
            return
        target = self._segment_rect(self._current_index)
        self._anim_x.stop()
        self._anim_x.setStartValue(self._pill_x)
        self._anim_x.setEndValue(target.x())
        self._anim_x.start()

        self._anim_w.stop()
        self._anim_w.setStartValue(self._pill_w)
        self._anim_w.setEndValue(target.width())
        self._anim_w.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._snap_pill()

    def resizeEvent(self, event) -> None:
        self._snap_pill()
        super().resizeEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        hovered = -1
        for i in range(len(self._items)):
            if self._segment_rect(i).contains(pos):
                hovered = i
                break
        if hovered != self._hover_index:
            self._hover_index = hovered
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_index = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            pos = event.position()
            for i in range(len(self._items)):
                if self._segment_rect(i).contains(pos):
                    self.setCurrentIndex(i)
                    break
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        outer = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setPen(QPen(QColor(p["border"]), 1.0))
        painter.setBrush(QColor(p["seg_bg"]))
        painter.drawRoundedRect(outer, 7.0, 7.0)

        if not self._items:
            return

        if self._pill_w <= 1.0:
            r0 = self._segment_rect(self._current_index)
            self._pill_x = r0.x()
            self._pill_w = r0.width()

        # Hover tint on inactive segment
        if 0 <= self._hover_index < len(self._items) and self._hover_index != self._current_index:
            hr = self._segment_rect(self._hover_index)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(p["nav_hover"]))
            painter.drawRoundedRect(hr, 5.0, 5.0)

        pill_rect = QRectF(self._pill_x, 3.0, max(10.0, self._pill_w), self.height() - 6.0)
        painter.setPen(QPen(QColor(p["border_strong"]), 1.0))
        painter.setBrush(QColor(p["seg_pill"]))
        painter.drawRoundedRect(pill_rect, 5.0, 5.0)

        bar_w = min(22.0, pill_rect.width() * 0.35)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["accent"]))
        painter.drawRoundedRect(
            QRectF(pill_rect.center().x() - bar_w / 2.0, pill_rect.bottom() - 2.5, bar_w, 2.5),
            1.2,
            1.2,
        )

        font = QFont("Segoe UI Variable Text", 10)
        for i, (label, _, icon_name) in enumerate(self._items):
            sr = self._segment_rect(i)
            is_active = i == self._current_index
            font.setWeight(QFont.DemiBold if is_active else QFont.Normal)
            painter.setFont(font)
            fg = QColor(p["text"] if is_active else p["text_sec"])
            painter.setPen(fg)
            if icon_name:
                fm = painter.fontMetrics()
                icon_sz = 13.0
                gap = 6.0
                total_w = icon_sz + gap + fm.horizontalAdvance(label)
                sx = sr.center().x() - total_w / 2.0
                draw_fluent_icon(
                    painter,
                    icon_name,
                    QRectF(sx, sr.center().y() - icon_sz / 2.0, icon_sz, icon_sz),
                    QColor(p["accent"]) if is_active else fg,
                    stroke_width=1.55,
                )
                painter.drawText(
                    QRectF(sx + icon_sz + gap, sr.y(), fm.horizontalAdvance(label) + 4, sr.height()),
                    Qt.AlignVCenter | Qt.AlignLeft,
                    label,
                )
            else:
                painter.drawText(sr, Qt.AlignCenter, label)


class FluentSlider(QSlider):
    """WinUI 3 slider with animated expanding inner accent thumb."""

    def __init__(self, orientation=Qt.Horizontal, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self._inner_r = 4.5
        self._anim = QPropertyAnimation(self, b"inner_r", self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setFixedHeight(26)
        self.setCursor(Qt.PointingHandCursor)

    def get_inner_r(self) -> float:
        return self._inner_r

    def set_inner_r(self, val: float) -> None:
        self._inner_r = val
        self.update()

    inner_r = Property(float, get_inner_r, set_inner_r)

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._anim.stop()
            self._anim.setStartValue(self._inner_r)
            self._anim.setEndValue(6.5)
            self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._inner_r)
        self._anim.setEndValue(4.5)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.LeftButton:
            self._anim.stop()
            self._anim.setStartValue(self._inner_r)
            self._anim.setEndValue(3.8)
            self._anim.start()
            # Click-to-seek for smooth slider behavior
            span = max(1, self.width() - 20)
            ratio = max(0.0, min(1.0, (event.position().x() - 10.0) / span))
            val = self.minimum() + round(ratio * (self.maximum() - self.minimum()))
            self.setValue(val)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._inner_r)
        self._anim.setEndValue(6.5 if self.underMouse() else 4.5)
        self._anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        cy = self.height() / 2.0
        pad = 10.0
        track_w = max(10.0, self.width() - pad * 2)
        span = max(1, self.maximum() - self.minimum())
        ratio = (self.value() - self.minimum()) / span
        thumb_x = pad + ratio * track_w

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["border_strong"]))
        painter.drawRoundedRect(QRectF(pad, cy - 2.0, track_w, 4.0), 2.0, 2.0)

        fill_color = QColor(p["accent"] if self.isEnabled() else p["text_muted"])
        painter.setBrush(fill_color)
        painter.drawRoundedRect(QRectF(pad, cy - 2.0, max(0.0, thumb_x - pad), 4.0), 2.0, 2.0)

        painter.setPen(QPen(QColor(p["border_strong"]), 1.0))
        painter.setBrush(QColor(p["seg_pill"]))
        painter.drawEllipse(QPointF(thumb_x, cy), 9.0, 9.0)

        painter.setPen(Qt.NoPen)
        painter.setBrush(fill_color)
        painter.drawEllipse(QPointF(thumb_x, cy), self._inner_r, self._inner_r)


class FluentProgressBar(QWidget):
    """Animated progress bar with smooth interpolation, shimmer, and indeterminate mode."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._minimum = 0
        self._maximum = 100
        self._target_val = 0.0
        self._visual_val = 0.0
        self._indeterminate = False
        self._shimmer_pos = -0.35

        self.setFixedHeight(6)

        self._val_anim = QPropertyAnimation(self, b"visual_val", self)
        self._val_anim.setDuration(220)
        self._val_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick_shimmer)

    def get_visual_val(self) -> float:
        return self._visual_val

    def set_visual_val(self, val: float) -> None:
        self._visual_val = val
        self.update()

    visual_val = Property(float, get_visual_val, set_visual_val)

    def setRange(self, minimum: int, maximum: int) -> None:
        self._minimum = minimum
        self._maximum = max(minimum + 1, maximum)
        self.update()

    def setTextVisible(self, visible: bool) -> None:
        pass

    def value(self) -> int:
        return int(round(self._target_val))

    def setIndeterminate(self, active: bool) -> None:
        self._indeterminate = active
        if active:
            if not self._timer.isActive():
                self._timer.start()
        elif not (0 < self._target_val < self._maximum):
            self._timer.stop()
        self.update()

    def setValue(self, val: int) -> None:
        clamped = float(max(self._minimum, min(self._maximum, val)))
        if 0 < clamped < self._maximum:
            self._indeterminate = False
            if not self._timer.isActive():
                self._timer.start()
        elif not self._indeterminate:
            self._timer.stop()

        if abs(clamped - self._target_val) < 0.01 and (
            self._val_anim.state() == QPropertyAnimation.Running
            or abs(self._visual_val - clamped) < 0.01
        ):
            return

        self._target_val = clamped
        self._val_anim.stop()
        self._val_anim.setStartValue(self._visual_val)
        self._val_anim.setEndValue(clamped)
        self._val_anim.start()

    def _tick_shimmer(self) -> None:
        self._shimmer_pos += 0.024
        if self._shimmer_pos > 1.35:
            self._shimmer_pos = -0.35
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        w = float(self.width())
        h = float(self.height())
        track = QRectF(0.0, 0.0, w, h)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["border"]))
        painter.drawRoundedRect(track, h / 2.0, h / 2.0)

        accent = QColor(p["accent"])

        if self._indeterminate:
            bar_w = w * 0.34
            bx = (self._shimmer_pos + 0.35) / 1.7 * (w + bar_w) - bar_w
            painter.save()
            clip = QPainterPath()
            clip.addRoundedRect(track, h / 2.0, h / 2.0)
            painter.setClipPath(clip)
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(bx, 0.0, bar_w, h), h / 2.0, h / 2.0)
            painter.restore()
            return

        span = max(1.0, float(self._maximum - self._minimum))
        frac = max(0.0, min(1.0, (self._visual_val - self._minimum) / span))
        if frac <= 0.0:
            return

        fill_w = max(h, w * frac)
        fill_rect = QRectF(0.0, 0.0, fill_w, h)
        painter.setBrush(accent)
        painter.drawRoundedRect(fill_rect, h / 2.0, h / 2.0)

        if 0.0 < frac < 1.0:
            painter.save()
            clip = QPainterPath()
            clip.addRoundedRect(fill_rect, h / 2.0, h / 2.0)
            painter.setClipPath(clip)
            sx = self._shimmer_pos * fill_w
            grad = QLinearGradient(sx - 45, 0, sx + 45, 0)
            grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            grad.setColorAt(0.5, QColor(255, 255, 255, 95))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(grad)
            painter.drawRect(fill_rect)
            painter.restore()


class FluentSpinner(QWidget):
    """WinUI 3 ProgressRing indeterminate spinner."""

    def __init__(self, size: int = 18, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._span = 90.0
        self._dir = 1
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._step)
        self._running = False

    def start(self) -> None:
        self._running = True
        self.setVisible(True)
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        self.setVisible(False)

    def _step(self) -> None:
        self._angle = (self._angle + 6.5) % 360.0
        self._span += 2.2 * self._dir
        if self._span >= 220.0:
            self._dir = -1
        elif self._span <= 45.0:
            self._dir = 1
        self.update()

    def paintEvent(self, event) -> None:
        if not self._running:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        pen = QPen(QColor(p["accent"]), 2.2, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        m = 2.5
        rect = QRectF(m, m, self.width() - m * 2, self.height() - m * 2)
        painter.drawArc(rect, int(-self._angle * 16), int(-self._span * 16))


class CollapsibleSection(QWidget):
    """Smoothly expanding/collapsing container with height + opacity animation."""

    def __init__(self, expanded: bool = False, duration_ms: int = 220, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = expanded
        self._duration_ms = duration_ms

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        self._content = QWidget()
        self._root.addWidget(self._content)

        self._height_anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._height_anim.setDuration(duration_ms)
        self._height_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._height_anim.finished.connect(self._on_anim_finished)

        self._opacity_anim: QPropertyAnimation | None = None

        if not expanded:
            self.setMaximumHeight(0)
            self.setVisible(False)

    def contentWidget(self) -> QWidget:
        return self._content

    def isExpanded(self) -> bool:
        return self._expanded

    def setExpanded(self, expanded: bool, animate: bool = True) -> None:
        if expanded == self._expanded and (not animate or self._height_anim.state() == QPropertyAnimation.Stopped):
            return
        self._expanded = expanded
        self._height_anim.stop()
        if self._opacity_anim:
            self._opacity_anim.stop()

        if self._content.layout():
            self._content.layout().activate()
        w = self.width()
        if w > 0 and self._content.hasHeightForWidth():
            target_h = self._content.heightForWidth(w)
        else:
            target_h = self._content.sizeHint().height()
        if target_h <= 0:
            self._content.adjustSize()
            target_h = self._content.sizeHint().height()

        if not animate:
            self.setVisible(expanded)
            self.setMaximumHeight(16777215 if expanded else 0)
            self.setGraphicsEffect(None)
            return

        effect = self._content.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(self._content)
            self._content.setGraphicsEffect(effect)

        if expanded:
            self.setVisible(True)
            start_h = max(0, self.height())
            self._height_anim.setStartValue(start_h)
            self._height_anim.setEndValue(target_h)
            effect.setOpacity(0.0)
            op = QPropertyAnimation(effect, b"opacity", self)
            op.setDuration(self._duration_ms)
            op.setStartValue(0.0)
            op.setEndValue(1.0)
            op.setEasingCurve(QEasingCurve.OutCubic)
            self._opacity_anim = op
            self._height_anim.start()
            op.start()
        else:
            start_h = max(0, self.height() or target_h)
            self.setMaximumHeight(start_h)
            self._height_anim.setStartValue(start_h)
            self._height_anim.setEndValue(0)
            effect.setOpacity(1.0)
            op = QPropertyAnimation(effect, b"opacity", self)
            op.setDuration(int(self._duration_ms * 0.8))
            op.setStartValue(1.0)
            op.setEndValue(0.0)
            op.setEasingCurve(QEasingCurve.OutCubic)
            self._opacity_anim = op
            self._height_anim.start()
            op.start()

    def _on_anim_finished(self) -> None:
        self._content.setGraphicsEffect(None)
        if self._expanded:
            self.setMaximumHeight(16777215)
        else:
            self.setVisible(False)
            self.setMaximumHeight(0)


class FluentInfoBar(CollapsibleSection):
    """WinUI 3 InfoBar banner with animated reveal and dismiss."""

    actionClicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(expanded=False, duration_ms=200, parent=parent)
        self._severity = "info"

        self._box = QFrame()
        lay = QHBoxLayout(self._box)
        lay.setContentsMargins(14, 10, 12, 10)
        lay.setSpacing(10)

        self._icon = FluentIconLabel("info", size=16)
        lay.addWidget(self._icon)

        self._msg_lbl = QLabel("")
        self._msg_lbl.setWordWrap(True)
        lay.addWidget(self._msg_lbl, 1)

        self._action_btn = FluentButton("", variant="standard")
        self._action_btn.setVisible(False)
        self._action_btn.clicked.connect(self.actionClicked.emit)
        lay.addWidget(self._action_btn)

        self._close_btn = FluentButton("", variant="subtle", icon_name="close")
        self._close_btn.setFixedSize(28, 28)
        self._close_btn.clicked.connect(lambda: self.setExpanded(False))
        lay.addWidget(self._close_btn)

        wrap = QVBoxLayout(self.contentWidget())
        wrap.setContentsMargins(0, 0, 0, 0)
        wrap.addWidget(self._box)

    def showMessage(
        self,
        message: str,
        severity: Literal["info", "success", "warning", "error"] = "info",
        action_text: str = "",
    ) -> None:
        self._severity = severity
        self._msg_lbl.setText(message)
        icon_map = {
            "info": "info",
            "success": "check",
            "warning": "info",
            "error": "close",
        }
        self._icon.setIconName(icon_map[severity])
        if action_text:
            self._action_btn.setText(action_text)
            self._action_btn.setVisible(True)
        else:
            self._action_btn.setVisible(False)
        self._refresh_style()
        self.setExpanded(True)

    def _refresh_style(self) -> None:
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        bg_map = {
            "info": p["info_bg"],
            "success": p["success_bg"],
            "warning": p["warning_bg"],
            "error": p["danger_bg"],
        }
        accent_map = {
            "info": p["accent"],
            "success": p["success"],
            "warning": p["warning"],
            "error": p["danger"],
        }
        bg = bg_map[self._severity]
        bd = accent_map[self._severity]
        self._box.setStyleSheet(
            f"QFrame {{ background-color: {bg}; border: 1px solid {bd}; border-radius: 8px; }}"
        )


class NavRailButton(QPushButton):
    """NavigationView item with vector icon, hover fade, and compact-mode support."""

    def __init__(self, icon_name: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self._icon_name = icon_name
        self._label = label
        self._compact = False
        self._hover_t = 0.0
        self.setToolTip(label)
        self.setText("")

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(120)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = val
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def setCompact(self, compact: bool) -> None:
        self._compact = compact
        self.update()

    def setLabel(self, label: str) -> None:
        self._label = label
        self.setToolTip(label)
        self.update()

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        bg_rect = QRectF(self.rect().adjusted(4, 2, -4, -2))
        if self.isChecked():
            base = QColor(p["nav_active"])
            hover = QColor(p["nav_active"])
            bg = _lerp_color(base, hover, self._hover_t)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(bg_rect, 6.0, 6.0)
        elif self._hover_t > 0.01:
            bg = QColor(p["nav_hover"])
            bg.setAlpha(int(255 * self._hover_t))
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(bg_rect, 6.0, 6.0)

        fg = QColor(p["text"] if self.isChecked() else p["text_sec"])
        icon_fg = QColor(p["accent"] if self.isChecked() else p["text_sec"])
        icon_rect = QRectF(17.0, (self.height() - 16.0) / 2.0, 16.0, 16.0)
        draw_fluent_icon(painter, self._icon_name, icon_rect, icon_fg, stroke_width=1.65)

        if not self._compact and self.width() > 95:
            painter.setPen(fg)
            font = QFont("Segoe UI Variable Text", 10)
            font.setWeight(QFont.DemiBold if self.isChecked() else QFont.Normal)
            painter.setFont(font)
            painter.drawText(
                QRectF(44.0, 0.0, self.width() - 52.0, float(self.height())),
                Qt.AlignVCenter | Qt.AlignLeft,
                self._label,
            )


class NavRail(QFrame):
    """NavigationView rail with animated sliding accent indicator and collapsible width."""

    def __init__(self, expanded_width: int = 222, compact_width: int = 60, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NavRail")
        self._expanded_width = expanded_width
        self._compact_width = compact_width
        self._is_compact = False
        self._buttons: list[NavRailButton] = []

        self.setFixedWidth(expanded_width)

        self._pill_y = 0.0
        self._pill_h = 16.0
        self._pill_visible = False

        self._pill_y_anim = QPropertyAnimation(self, b"pill_y", self)
        self._pill_y_anim.setDuration(230)
        self._pill_y_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._width_anim = QPropertyAnimation(self, b"rail_width", self)
        self._width_anim.setDuration(220)
        self._width_anim.setEasingCurve(QEasingCurve.OutCubic)

    def get_pill_y(self) -> float:
        return self._pill_y

    def set_pill_y(self, val: float) -> None:
        self._pill_y = val
        self.update()

    pill_y = Property(float, get_pill_y, set_pill_y)

    def get_rail_width(self) -> int:
        return self.width()

    def set_rail_width(self, val: int) -> None:
        self.setFixedWidth(val)

    rail_width = Property(int, get_rail_width, set_rail_width)

    def registerButtons(self, buttons: list[NavRailButton]) -> None:
        self._buttons = buttons
        QTimer.singleShot(0, self.snapIndicator)

    def snapIndicator(self) -> None:
        for btn in self._buttons:
            if btn.isChecked():
                self._pill_y = float(btn.y()) + (btn.height() - self._pill_h) / 2.0
                self._pill_visible = True
                self.update()
                return

    def animateIndicatorTo(self, index: int) -> None:
        if not (0 <= index < len(self._buttons)):
            return
        btn = self._buttons[index]
        target_y = float(btn.y()) + (btn.height() - self._pill_h) / 2.0
        if not self._pill_visible:
            self._pill_y = target_y
            self._pill_visible = True
            self.update()
            return
        self._pill_y_anim.stop()
        self._pill_y_anim.setStartValue(self._pill_y)
        self._pill_y_anim.setEndValue(target_y)
        self._pill_y_anim.start()

    def setCompact(self, compact: bool, animate: bool = True) -> None:
        self._is_compact = bool(compact)
        for btn in self._buttons:
            btn.setCompact(self._is_compact)
        target_w = self._compact_width if self._is_compact else self._expanded_width
        self._width_anim.stop()
        if animate:
            self._width_anim.setStartValue(self.width())
            self._width_anim.setEndValue(target_w)
            self._width_anim.start()
        else:
            self.setFixedWidth(target_w)

    def toggleCompact(self) -> None:
        self.setCompact(not self._is_compact, animate=True)

    def isCompact(self) -> bool:
        return self._is_compact

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._pill_visible:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["accent"]))
        painter.drawRoundedRect(QRectF(10.0, self._pill_y, 3.0, self._pill_h), 1.5, 1.5)


class SlideFadeStackedWidget(QStackedWidget):
    """QStackedWidget with WinUI 3 entrance slide + fade-in page transitions."""

    def __init__(self, parent: QWidget | None = None, duration_ms: int = 210) -> None:
        super().__init__(parent)
        self._duration_ms = duration_ms
        self._group: QParallelAnimationGroup | None = None
        self._active_widget: QWidget | None = None

    def setCurrentIndex(self, index: int) -> None:
        if index == self.currentIndex():
            return

        # Clean up any in-flight animation cleanly
        if self._group and self._group.state() == QParallelAnimationGroup.Running:
            self._group.stop()
        if self._active_widget is not None:
            self._active_widget.setGraphicsEffect(None)
            self._active_widget.move(0, 0)
            self._active_widget = None

        super().setCurrentIndex(index)
        widget = self.currentWidget()
        if widget is None:
            return

        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)

        widget.move(0, 14)

        op_anim = QPropertyAnimation(effect, b"opacity", self)
        op_anim.setDuration(self._duration_ms)
        op_anim.setStartValue(0.0)
        op_anim.setEndValue(1.0)
        op_anim.setEasingCurve(QEasingCurve.OutCubic)

        pos_anim = QPropertyAnimation(widget, b"pos", self)
        pos_anim.setDuration(self._duration_ms)
        pos_anim.setStartValue(QPoint(0, 14))
        pos_anim.setEndValue(QPoint(0, 0))
        pos_anim.setEasingCurve(QEasingCurve.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(op_anim)
        group.addAnimation(pos_anim)

        def _cleanup() -> None:
            widget.setGraphicsEffect(None)
            widget.move(0, 0)
            self._active_widget = None

        group.finished.connect(_cleanup)
        self._active_widget = widget
        self._group = group
        group.start()


FadeStackedWidget = SlideFadeStackedWidget


class FluentWindow(QMainWindow):
    """Base Fluent Window with theme switching and DWM Mica."""

    theme_changed = Signal(str)

    def __init__(self, title: str, theme: ThemeMode = "dark") -> None:
        super().__init__()
        self.theme_mode: ThemeMode = theme if theme in PALETTES else "dark"
        self.setWindowTitle(title)
        self.setObjectName("RootWindow")
        self.apply_theme(self.theme_mode)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_win11_dwm(self, self.theme_mode)

    def apply_theme(self, theme: ThemeMode) -> None:
        self.theme_mode = theme if theme in PALETTES else "dark"
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_qss(self.theme_mode))
        if self.isVisible():
            apply_win11_dwm(self, self.theme_mode)
        self.theme_changed.emit(self.theme_mode)
        self.update()


def animate_window_fade_in(widget: QWidget, duration_ms: int = 160, target_opacity: float = 1.0) -> None:
    """Smoothly fade in a top-level dialog, popup, or overlay window."""
    try:
        existing = getattr(widget, "_fade_in_anim", None)
        if existing is not None:
            existing.stop()
        widget.setWindowOpacity(0.0)
        anim = QPropertyAnimation(widget, b"windowOpacity", widget)
        anim.setDuration(max(60, int(duration_ms)))
        anim.setStartValue(0.0)
        anim.setEndValue(float(target_opacity))
        anim.setEasingCurve(QEasingCurve.OutCubic)
        widget._fade_in_anim = anim  # type: ignore[attr-defined]
        anim.start()
    except Exception:
        try:
            widget.setWindowOpacity(float(target_opacity))
        except Exception:
            pass


def animate_fade_visibility(widget: QWidget, visible: bool, duration_ms: int = 180) -> None:
    """Smoothly animate widget opacity when showing or hiding in-place UI panels."""
    if visible == widget.isVisible() and not hasattr(widget, "_vis_anim_active"):
        return
    try:
        old_anim = getattr(widget, "_vis_anim", None)
        if old_anim is not None:
            old_anim.stop()
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        start_op = effect.opacity() if widget.isVisible() else 0.0
        end_op = 1.0 if visible else 0.0
        if visible:
            effect.setOpacity(start_op)
            widget.setVisible(True)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(max(60, int(duration_ms)))
        anim.setStartValue(start_op)
        anim.setEndValue(end_op)
        anim.setEasingCurve(QEasingCurve.OutCubic if visible else QEasingCurve.InCubic)
        widget._vis_anim = anim  # type: ignore[attr-defined]
        widget._vis_anim_active = True  # type: ignore[attr-defined]

        def _done() -> None:
            if not visible:
                widget.setVisible(False)
            effect.setOpacity(1.0)
            widget.setGraphicsEffect(None)
            if hasattr(widget, "_vis_anim_active"):
                delattr(widget, "_vis_anim_active")

        anim.finished.connect(_done)
        anim.start()
    except Exception:
        widget.setVisible(visible)


class FluentCheckBox(QCheckBox):
    """Crisp WinUI 3 CheckBox with smooth animated hover fill and checkmark reveal."""

    def __init__(self, text: str = "", checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._hover_t = 0.0
        self._check_t = 1.0 if checked else 0.0

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._check_anim = QPropertyAnimation(self, b"check_t", self)
        self._check_anim.setDuration(170)
        self._check_anim.setEasingCurve(QEasingCurve.OutCubic)

        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(26)
        self.toggled.connect(self._animate_check)

    def get_hover_t(self) -> float:
        return self._hover_t

    def set_hover_t(self, val: float) -> None:
        self._hover_t = max(0.0, min(1.0, float(val)))
        self.update()

    hover_t = Property(float, get_hover_t, set_hover_t)

    def get_check_t(self) -> float:
        return self._check_t

    def set_check_t(self, val: float) -> None:
        self._check_t = max(0.0, min(1.0, float(val)))
        self.update()

    check_t = Property(float, get_check_t, set_check_t)

    def _animate_check(self, checked: bool) -> None:
        self._check_anim.stop()
        self._check_anim.setStartValue(self._check_t)
        self._check_anim.setEndValue(1.0 if checked else 0.0)
        if self.isVisible():
            self._check_anim.start()
        else:
            self._check_t = 1.0 if checked else 0.0
            self.update()

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_t)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        w = 26 + (fm.horizontalAdvance(self.text()) + 8 if self.text() else 0)
        return QSize(w, 26)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme = getattr(self.window(), "theme_mode", "dark")
        p = PALETTES[theme]

        box_sz = 18.0
        box_y = (self.height() - box_sz) / 2.0
        box_rect = QRectF(1.0, box_y, box_sz, box_sz)

        unchecked_bg = _lerp_color(QColor(p["input_bg"]), QColor(p["btn_hover"]), self._hover_t)
        unchecked_bd = _lerp_color(QColor(p["border_strong"]), QColor(p["accent"]), self._hover_t)
        accent = QColor(p["accent"])

        bg = _lerp_color(unchecked_bg, accent, self._check_t)
        bd = _lerp_color(unchecked_bd, accent, self._check_t)

        painter.setPen(QPen(bd, 1.2))
        painter.setBrush(bg)
        painter.drawRoundedRect(box_rect, 4.5, 4.5)

        if self._check_t > 0.05:
            check_col = QColor(p["accent_text"])
            check_col.setAlpha(int(round(255 * self._check_t)))
            scale = 0.72 + 0.28 * self._check_t
            cx = box_rect.center().x()
            cy = box_rect.center().y()
            painter.save()
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx, -cy)
            draw_fluent_icon(
                painter,
                "check",
                QRectF(box_rect.x() + 2.5, box_rect.y() + 2.5, box_sz - 5.0, box_sz - 5.0),
                check_col,
                stroke_width=2.0,
            )
            painter.restore()

        if self.text():
            painter.setPen(QColor(p["text"] if self.isEnabled() else p["text_muted"]))
            font = QFont("Segoe UI Variable Text", 10)
            painter.setFont(font)
            avail = max(10, self.width() - 28)
            elided = painter.fontMetrics().elidedText(self.text(), Qt.ElideRight, avail)
            painter.drawText(
                QRectF(27.0, 0.0, float(avail), float(self.height())),
                Qt.AlignVCenter | Qt.AlignLeft,
                elided,
            )
