from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

APP_NAME = "Spotube"
APP_VERSION = "1.5.3"
APP_PUBLISHER = "Spotube"


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    path = Path(appdata) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_default_install_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Programs" / APP_NAME


def get_default_download_dir() -> Path:
    dl = Path.home() / "Downloads" / APP_NAME
    dl.mkdir(parents=True, exist_ok=True)
    return dl


def find_binary(name: str) -> str | None:
    exe_name = f"{name}.exe" if os.name == "nt" and not name.endswith(".exe") else name
    candidates = [
        get_app_dir() / "bin" / exe_name,
        get_default_install_dir() / "bin" / exe_name,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name)


@dataclass
class AppConfig:
    theme: str = "dark"
    language: str = "default"
    download_dir: str = ""
    download_settings_tier: str = "default"
    auto_detect_enabled: bool = True
    run_at_startup: bool = False
    spotify_taskbar_widget: bool = False
    spotify_widget_position: str = "left"
    spotify_widget_offset_x: int = 12
    spotify_widget_width: int = 320
    spotify_widget_font_size: int = 10
    spotify_widget_opacity: int = 94
    spotify_widget_show_thumb: bool = True
    spotify_widget_show_controls: bool = True
    spotify_widget_show_artist: bool = True
    spotify_widget_show_progress: bool = True
    spotify_widget_auto_hide: bool = False
    spotify_widget_dynamic_accent: bool = True
    spotify_widget_ctrl_scale: float = 1.0
    spotify_widget_show_eq: bool = True
    spotify_widget_show_time: bool = True
    spotify_widget_show_extra_controls: bool = True
    spotify_widget_player_mode: str = "spotify"  # "spotify" | "any"
    spotify_widget_scroll_once: bool = False
    spotify_widget_show_launcher: bool = False
    spotify_widget_show_play: bool = True
    spotify_widget_show_prev: bool = True
    spotify_widget_show_next: bool = True
    spotify_widget_client_id: str = ""
    spotify_prefer_video: bool = False
    mode: str = "video"
    video_format: str = "mp4"
    audio_format: str = "mp3"
    video_quality: str = "1080p"
    audio_quality: str = "320"
    codec: str = "auto"
    compression_crf: int = 23
    embed_thumbnail: bool = True
    embed_metadata: bool = True
    search_style: str = "strict"
    strict_spotify_match: bool = True
    log_verbose: bool = False
    log_autoscroll: bool = True
    nav_compact: bool = False
    active_tab: int = 0
    window_width: int = 1080
    window_height: int = 790
    window_maximized: bool = False

    def __post_init__(self) -> None:
        if self.theme not in ("dark", "light", "midnight", "amoled", "spotify", "nord", "sunset"):
            self.theme = "dark"
        if not self.download_dir:
            self.download_dir = str(get_default_download_dir())
        if self.download_settings_tier not in ("default", "advanced"):
            self.download_settings_tier = "default"
        if self.spotify_widget_position not in ("left", "right"):
            self.spotify_widget_position = "left"
        try:
            self.spotify_widget_offset_x = max(0, min(600, int(self.spotify_widget_offset_x)))
        except (TypeError, ValueError):
            self.spotify_widget_offset_x = 12
        try:
            self.spotify_widget_width = max(220, min(520, int(self.spotify_widget_width)))
        except (TypeError, ValueError):
            self.spotify_widget_width = 320
        try:
            self.spotify_widget_font_size = max(8, min(14, int(self.spotify_widget_font_size)))
        except (TypeError, ValueError):
            self.spotify_widget_font_size = 10
        try:
            self.spotify_widget_opacity = max(20, min(100, int(self.spotify_widget_opacity)))
        except (TypeError, ValueError):
            self.spotify_widget_opacity = 94
        if self.spotify_widget_player_mode not in ("spotify", "any"):
            self.spotify_widget_player_mode = "spotify"
        try:
            scale = float(self.spotify_widget_ctrl_scale)
            if scale != scale:  # NaN guard
                scale = 1.0
            self.spotify_widget_ctrl_scale = max(0.55, min(1.0, scale))
        except (TypeError, ValueError):
            self.spotify_widget_ctrl_scale = 1.0
        self.spotify_widget_client_id = str(self.spotify_widget_client_id or "").strip()
        if self.search_style not in ("simple", "strict"):
            self.search_style = "strict" if self.strict_spotify_match else "simple"
        self.strict_spotify_match = self.search_style == "strict"
        try:
            self.active_tab = max(0, min(2, int(self.active_tab)))
        except (TypeError, ValueError):
            self.active_tab = 0
        try:
            self.window_width = max(960, int(self.window_width))
        except (TypeError, ValueError):
            self.window_width = 1080
        try:
            self.window_height = max(700, int(self.window_height))
        except (TypeError, ValueError):
            self.window_height = 790

    def effective_download_config(self, is_spotify: bool = False) -> "AppConfig":
        """Return balanced default settings when in 'default' tier, or full custom settings in 'advanced'."""
        if self.download_settings_tier == "advanced":
            return self
        return AppConfig(
            theme=self.theme,
            language=self.language,
            download_dir=self.download_dir,
            download_settings_tier="default",
            auto_detect_enabled=self.auto_detect_enabled,
            run_at_startup=self.run_at_startup,
            spotify_taskbar_widget=self.spotify_taskbar_widget,
            spotify_widget_position=self.spotify_widget_position,
            spotify_widget_offset_x=self.spotify_widget_offset_x,
            spotify_widget_width=self.spotify_widget_width,
            spotify_widget_font_size=self.spotify_widget_font_size,
            spotify_widget_opacity=self.spotify_widget_opacity,
            spotify_widget_show_thumb=self.spotify_widget_show_thumb,
            spotify_widget_show_controls=self.spotify_widget_show_controls,
            spotify_widget_show_artist=self.spotify_widget_show_artist,
            spotify_widget_show_progress=self.spotify_widget_show_progress,
            spotify_widget_auto_hide=self.spotify_widget_auto_hide,
            spotify_widget_dynamic_accent=self.spotify_widget_dynamic_accent,
            spotify_widget_ctrl_scale=self.spotify_widget_ctrl_scale,
            spotify_widget_show_eq=self.spotify_widget_show_eq,
            spotify_widget_show_time=self.spotify_widget_show_time,
            spotify_widget_show_extra_controls=self.spotify_widget_show_extra_controls,
            spotify_widget_client_id=self.spotify_widget_client_id,
            spotify_prefer_video=self.spotify_prefer_video,
            mode="audio" if is_spotify else "video",
            video_format="mp4",
            audio_format="mp3",
            video_quality="1080p",
            audio_quality="320",
            codec="auto",
            compression_crf=23,
            embed_thumbnail=True,
            embed_metadata=True,
            search_style="strict",
            strict_spotify_match=True,
            log_verbose=self.log_verbose,
            log_autoscroll=self.log_autoscroll,
            nav_compact=self.nav_compact,
            active_tab=self.active_tab,
            window_width=self.window_width,
            window_height=self.window_height,
            window_maximized=self.window_maximized,
        )

    @classmethod
    def config_path(cls) -> Path:
        return get_data_dir() / "config.json"

    @classmethod
    def load(cls) -> "AppConfig":
        path = cls.config_path()
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                valid_fields = {f for f in cls.__dataclass_fields__}
                filtered = {k: v for k, v in raw.items() if k in valid_fields}
                if "search_style" not in raw and "strict_spotify_match" in raw:
                    filtered["search_style"] = "strict" if raw["strict_spotify_match"] else "simple"
                elif filtered.get("search_style") == "ai-assisted":
                    filtered["search_style"] = "strict"
                return cls(**filtered)
            except Exception:
                pass
        cfg = cls()
        cfg.save()
        return cfg

    def save(self) -> None:
        self.strict_spotify_match = self.search_style == "strict"
        path = self.config_path()
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        payload = json.dumps(asdict(self), indent=2)
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, path)
        except OSError:
            try:
                path.write_text(payload, encoding="utf-8")
            finally:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
