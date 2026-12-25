from __future__ import annotations

import base64
import ctypes
import json
import subprocess
import sys
import threading
import time
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from core.auto_detector import SPOTIFY_IDLE_TITLES

if sys.platform == "win32":
    from ctypes import wintypes


# Win32 constants for media control & window parenting
WM_APPCOMMAND = 0x0319
APPCOMMAND_MEDIA_NEXTTRACK = 11 << 16
APPCOMMAND_MEDIA_PREVIOUSTRACK = 12 << 16
APPCOMMAND_MEDIA_PLAY_PAUSE = 14 << 16

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9

GWL_STYLE = -16
GWL_EXSTYLE = -20
GWLP_HWNDPARENT = -8
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_CLIPSIBLINGS = 0x04000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOP = 0
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
RDW_INVALIDATE = 0x0001
RDW_UPDATENOW = 0x0100
RDW_ALLCHILDREN = 0x0080

_ART_CACHE_LOCK = threading.Lock()
_ART_CACHE: dict[tuple[str, str], tuple[bytes | None, float]] = {}
_ART_CACHE_MAX = 120


@dataclass(frozen=True)
class SpotifyTrackState:
    title: str = ""
    artist: str = ""
    album: str = ""
    is_playing: bool = False
    has_session: bool = False
    position_sec: float = 0.0
    duration_sec: float = 0.0
    thumbnail_bytes: bytes | None = None
    source: str = "none"  # "smtc" | "window" | "none"
    artists: tuple[str, ...] = ()
    artist_urls: tuple[tuple[str, str], ...] = ()  # immutable pairs (name, spotify_url)
    track_url: str = ""

    def artist_url_map(self) -> dict[str, str]:
        return {k: v for k, v in self.artist_urls}

    def full_artists(self) -> tuple[str, ...]:
        if self.artists:
            return self.artists
        return split_artist_credits(self.artist)


def split_artist_credits(raw: str) -> tuple[str, ...]:
    """Split a raw artist credit string into individual unique artist names."""
    clean = (raw or "").strip()
    if not clean or clean.lower() == "spotify":
        return ()
    parts = [
        p.strip()
        for p in re.split(r"\s*,\s*|\s+&\s+|\s+(?:feat\.?|ft\.?|with)\s+", clean, flags=re.IGNORECASE)
    ]
    out: list[str] = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return tuple(out)


def open_spotify_artist(
    artist_name: str, artist_url: str = "", track_title: str = ""
) -> bool:
    """Open a specific artist's profile page inside the Spotify desktop app (with web fallback)."""
    target_uri = ""
    fallback_url = ""
    raw_url = (artist_url or "").strip()
    m = re.search(r"(?:spotify:artist:|/artist/)([A-Za-z0-9]{22})", raw_url)
    if not m and artist_name and artist_name.strip().lower() not in ("spotify", ""):
        try:
            from core.spotify_resolver import resolve_artist_profile_url

            resolved_url = resolve_artist_profile_url(
                artist_name.strip(), track_hint=(track_title or "").strip()
            )
            if resolved_url:
                m = re.search(
                    r"(?:spotify:artist:|/artist/)([A-Za-z0-9]{22})", resolved_url
                )
        except Exception:
            pass

    if m:
        aid = m.group(1)
        target_uri = f"spotify:artist:{aid}"
        fallback_url = f"https://open.spotify.com/artist/{aid}"
    elif artist_name and artist_name.strip().lower() not in ("spotify", ""):
        # Read-only for artists without a resolved direct Spotify URI (never fall back to search)
        return False
    else:
        target_uri = "spotify:"
        fallback_url = "https://open.spotify.com/"

    if sys.platform == "win32":
        import os

        try:
            os.startfile(target_uri)  # type: ignore[attr-defined]
            return True
        except OSError:
            try:
                os.startfile(fallback_url)  # type: ignore[attr-defined]
                return True
            except OSError:
                return False
    else:
        import webbrowser

        try:
            return bool(webbrowser.open(fallback_url))
        except Exception:
            return False


def _find_spotify_windows(include_hidden: bool = False) -> list[tuple[int, str]]:
    """Return list of (hwnd, window_title) for Spotify desktop windows."""
    if sys.platform != "win32":
        return []
    results: list[tuple[int, str]] = []
    hidden_results: list[tuple[int, str]] = []
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.EnumWindows.argtypes = [enum_proc_type, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL

        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        pid_buf = wintypes.DWORD()
        path_buf = ctypes.create_unicode_buffer(1024)

        def callback(hwnd, _lparam):
            try:
                is_vis = bool(user32.IsWindowVisible(hwnd))
                if not is_vis and not include_hidden:
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_buf))
                pid = pid_buf.value
                if not pid:
                    return True
                hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                if not hproc:
                    return True
                try:
                    size = wintypes.DWORD(len(path_buf))
                    if not kernel32.QueryFullProcessImageNameW(hproc, 0, path_buf, ctypes.byref(size)):
                        return True
                    exe = Path(path_buf.value).name.lower()
                finally:
                    kernel32.CloseHandle(hproc)
                if exe != "spotify.exe":
                    return True
                title_buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, title_buf, length + 1)
                title = (title_buf.value or "").strip()
                if title:
                    if is_vis:
                        results.append((int(hwnd), title))
                    elif include_hidden:
                        hidden_results.append((int(hwnd), title))
            except Exception:
                pass
            return True

        cb = enum_proc_type(callback)
        user32.EnumWindows(cb, 0)
    except Exception:
        return []
    return results if results else hidden_results


def _parse_spotify_window_title(raw_title: str) -> tuple[str, str, bool]:
    """Parse Spotify desktop window title into (title, artist, is_playing)."""
    clean = (raw_title or "").strip()
    if not clean or clean.lower() in SPOTIFY_IDLE_TITLES:
        return "", "", False
    if " - " in clean:
        artist, title = clean.split(" - ", 1)
        return title.strip(), artist.strip(), True
    return clean, "Spotify", True


def _query_window_state() -> SpotifyTrackState:
    windows = _find_spotify_windows(include_hidden=True)
    if not windows:
        return SpotifyTrackState(source="none")
    for _hwnd, raw_title in windows:
        title, artist, is_playing = _parse_spotify_window_title(raw_title)
        if title:
            return SpotifyTrackState(
                title=title,
                artist=artist,
                is_playing=is_playing,
                has_session=True,
                source="window",
            )
    return SpotifyTrackState(
        title="Paused",
        artist="Spotify",
        is_playing=False,
        has_session=True,
        source="window",
    )


def _try_query_winsdk_smtc() -> SpotifyTrackState | None:
    """Query Windows SMTC via optional winsdk package for richer metadata & art."""
    try:
        import asyncio
        from winsdk.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as MediaManager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
        )
        from winsdk.windows.storage.streams import DataReader
    except Exception:
        return None

    async def _read_thumbnail_bytes(thumb_ref) -> bytes | None:
        if thumb_ref is None:
            return None
        try:
            stream = await thumb_ref.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 4 * 1024 * 1024:
                return None
            reader = DataReader(stream.get_input_stream_at(0))
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
            reader.detach_stream()
            return bytes(buf)
        except Exception:
            return None

    async def _fetch() -> SpotifyTrackState | None:
        mgr = await MediaManager.request_async()
        sessions = list(mgr.get_sessions() or [])
        target = None
        for s in sessions:
            app_id = (s.source_app_user_model_id or "").lower()
            if "spotify" in app_id:
                target = s
                break
        if target is None:
            current = mgr.get_current_session()
            if current is None:
                return None
            app_id = (current.source_app_user_model_id or "").lower()
            if "spotify" not in app_id:
                return None
            target = current

        props = await target.try_get_media_properties_async()
        pb = target.get_playback_info()
        tl = target.get_timeline_properties()
        is_playing = pb is not None and pb.playback_status == PlaybackStatus.PLAYING
        pos = tl.position.total_seconds() if tl and tl.position else 0.0
        dur = tl.end_time.total_seconds() if tl and tl.end_time else 0.0
        title = (props.title or "").strip() if props else ""
        artist = (props.artist or "").strip() if props else ""
        album = (props.album_title or "").strip() if props else ""
        thumb_bytes = await _read_thumbnail_bytes(props.thumbnail) if props else None
        return SpotifyTrackState(
            title=title or ("Paused" if not is_playing else "Spotify"),
            artist=artist or "Spotify",
            album=album,
            is_playing=is_playing,
            has_session=True,
            position_sec=max(0.0, float(pos)),
            duration_sec=max(0.0, float(dur)),
            thumbnail_bytes=thumb_bytes,
            source="smtc",
        )

    try:
        return asyncio.run(_fetch())
    except Exception:
        return None


_COVER_URL_CACHE_LOCK = threading.Lock()
_COVER_URL_CACHE: dict[str, bytes] = {}
_COVER_URL_CACHE_MAX = 160
_HTTP_SESSION_LOCK = threading.Lock()
_HTTP_SESSION = None


def _http_get(url: str, **kwargs):
    """GET with a shared requests.Session for HTTP keep-alive connection reuse."""
    global _HTTP_SESSION
    import requests

    with _HTTP_SESSION_LOCK:
        if _HTTP_SESSION is None:
            _HTTP_SESSION = requests.Session()
        sess = _HTTP_SESSION
    return sess.get(url, **kwargs)


def _fetch_cover_bytes_cached(cover_url: str, timeout: int = 5) -> bytes | None:
    """Download cover image bytes with in-memory URL caching (0ms for same-album tracks)."""
    u = (cover_url or "").strip()
    if not u:
        return None
    with _COVER_URL_CACHE_LOCK:
        cached = _COVER_URL_CACHE.get(u)
        if cached:
            return cached
    try:
        resp = _http_get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
        if resp.ok and resp.content:
            data = resp.content
            with _COVER_URL_CACHE_LOCK:
                if len(_COVER_URL_CACHE) >= _COVER_URL_CACHE_MAX:
                    oldest = next(iter(_COVER_URL_CACHE))
                    _COVER_URL_CACHE.pop(oldest, None)
                _COVER_URL_CACHE[u] = data
            return data
    except Exception:
        return None
    return None


def _norm_meta_text(text: str) -> str:
    """Normalize track/artist text for loose exact-match comparison."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _fetch_spotify_embed_track_meta(track_url: str) -> tuple[bytes | None, float]:
    """Fetch exact cover artwork bytes and duration (seconds) from Spotify's embed track page."""
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    if not m:
        return None, 0.0
    tid = m.group(1)
    art_bytes: bytes | None = None
    duration_sec: float = 0.0
    try:
        import requests

        resp = requests.get(
            f"https://open.spotify.com/embed/track/{tid}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            timeout=6,
        )
        if not resp.ok:
            return None, 0.0
        nm = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', resp.text, re.S)
        if not nm:
            return None, 0.0
        data = json.loads(nm.group(1))
        entity = (
            data.get("props", {})
            .get("pageProps", {})
            .get("state", {})
            .get("data", {})
            .get("entity", {})
        )
        if not isinstance(entity, dict):
            return None, 0.0
        raw_ms = entity.get("duration")
        if raw_ms:
            try:
                duration_sec = max(0.0, float(raw_ms) / 1000.0)
            except (TypeError, ValueError):
                duration_sec = 0.0

        thumb_url = ""
        imgs = (entity.get("visualIdentity") or {}).get("image") or []
        if imgs and isinstance(imgs[0], dict):
            thumb_url = str(imgs[0].get("url") or "").strip()
        if not thumb_url:
            sources = (entity.get("coverArt") or {}).get("sources") or []
            if sources and isinstance(sources[0], dict):
                thumb_url = str(sources[0].get("url") or "").strip()
        if thumb_url:
            art_bytes = _fetch_cover_bytes_cached(thumb_url, timeout=5)
    except Exception:
        pass
    return art_bytes, duration_sec


def _fetch_spotify_oembed_art(track_url: str) -> bytes | None:
    """Fetch the exact cover artwork for a resolved Spotify track URL via oEmbed."""
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    if not m:
        return None
    canonical = f"https://open.spotify.com/track/{m.group(1)}"
    try:
        import requests

        resp = requests.get(
            "https://open.spotify.com/oembed",
            params={"url": canonical},
            headers={"User-Agent": "Spotube/1.5"},
            timeout=5,
        )
        if not resp.ok:
            return None
        thumb_url = str((resp.json() or {}).get("thumbnail_url") or "").strip()
        if not thumb_url:
            return None
        img_resp = requests.get(
            thumb_url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6,
        )
        if img_resp.ok and img_resp.content:
            return img_resp.content
    except Exception:
        return None
    return None


def _pick_best_itunes_match(results: list[dict], title: str, artist: str) -> dict | None:
    """Pick the iTunes result that actually matches both track title and artist."""
    target_t = _norm_meta_text(title)
    target_a = _norm_meta_text(artist)
    if not target_t:
        return None

    best: dict | None = None
    best_score = -1
    for item in results:
        if not isinstance(item, dict):
            continue
        cand_t = _norm_meta_text(str(item.get("trackName") or ""))
        cand_a = _norm_meta_text(str(item.get("artistName") or ""))
        if not cand_t:
            continue

        # Require a real title match — never blindly accept a different song
        if cand_t == target_t:
            t_score = 10
        elif target_t in cand_t or cand_t in target_t:
            # Penalize cover/instrumental/sped-up mismatches unless requested
            if any(
                tag in cand_t and tag not in target_t
                for tag in ("instrumental", "sped up", "slowed", "remix", "karaoke", "cover")
            ):
                continue
            t_score = 5
        else:
            continue

        a_score = 0
        if target_a:
            if target_a == cand_a:
                a_score = 10
            elif target_a in cand_a or cand_a in target_a:
                a_score = 6
            else:
                first_tok = target_a.split()[0]
                if len(first_tok) >= 3 and first_tok in cand_a.split():
                    a_score = 3
                else:
                    # Wrong artist (e.g., cover version)
                    continue

        score = t_score + a_score
        if score > best_score:
            best_score = score
            best = item
    return best


def fetch_track_metadata(title: str, artist: str) -> tuple[bytes | None, float]:
    """Fetch album cover thumbnail bytes and duration (seconds) via iTunes Search API (no auth)."""
    t = (title or "").strip()
    a = (artist or "").strip()
    if not t or t.lower() in ("paused", "spotify", "not playing"):
        return None, 0.0
    if a.lower() == "spotify":
        a = ""
    cache_key = (t.lower(), a.lower())
    with _ART_CACHE_LOCK:
        if cache_key in _ART_CACHE:
            return _ART_CACHE[cache_key]

    art_bytes: bytes | None = None
    duration_sec: float = 0.0
    try:
        import requests

        query = f"{a} {t}".strip() if a else t
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": query, "entity": "song", "limit": "10"},
            timeout=5,
        )
        if resp.ok:
            data = resp.json()
            results = data.get("results") or []
            matched = _pick_best_itunes_match(results, t, a)
            if matched is not None:
                raw_ms = matched.get("trackTimeMillis")
                if raw_ms:
                    try:
                        duration_sec = max(0.0, float(raw_ms) / 1000.0)
                    except (TypeError, ValueError):
                        duration_sec = 0.0
                art_url = str(matched.get("artworkUrl100") or "").strip()
                if art_url:
                    art_url = art_url.replace("100x100bb", "300x300bb")
                    img_resp = requests.get(art_url, timeout=6)
                    if img_resp.ok and img_resp.content:
                        art_bytes = img_resp.content
    except Exception:
        art_bytes = None

    result = (art_bytes, duration_sec)
    with _ART_CACHE_LOCK:
        if len(_ART_CACHE) >= _ART_CACHE_MAX:
            oldest_key = next(iter(_ART_CACHE))
            _ART_CACHE.pop(oldest_key, None)
        _ART_CACHE[cache_key] = result
    return result


def fetch_deezer_track_metadata(
    title: str, artist: str
) -> tuple[bytes | None, float, tuple[str, ...]]:
    """Fetch album art bytes, duration (sec), and full artist credits from Deezer public API."""
    t = (title or "").strip()
    a = (artist or "").strip()
    if not t or t.lower() in ("paused", "spotify", "not playing"):
        return None, 0.0, ()
    if a.lower() == "spotify":
        a = ""
    norm_t = _norm_meta_text(t)
    norm_a = _norm_meta_text(a)
    if not norm_t:
        return None, 0.0, ()

    art_bytes: bytes | None = None
    duration_sec = 0.0
    full_credits: tuple[str, ...] = ()

    try:
        query = f"{t} {a}".strip() if a else t
        resp = _http_get(
            "https://api.deezer.com/search",
            params={"q": query, "limit": "8"},
            timeout=5,
        )
        if not resp.ok:
            return None, 0.0, ()
        items = (resp.json() or {}).get("data") or []
        best: dict | None = None
        best_score = -1
        for item in items:
            if not isinstance(item, dict):
                continue
            cand_t = _norm_meta_text(str(item.get("title") or ""))
            cand_a = _norm_meta_text(str((item.get("artist") or {}).get("name") or ""))
            if not cand_t:
                continue
            if cand_t == norm_t:
                t_sc = 12
            elif norm_t in cand_t or cand_t in norm_t:
                t_sc = 5
            else:
                continue
            a_sc = 0
            if norm_a:
                if cand_a == norm_a:
                    a_sc = 10
                elif norm_a in cand_a or cand_a in norm_a:
                    a_sc = 6
                else:
                    tok = norm_a.split()[0]
                    if len(tok) >= 3 and tok in cand_a.split():
                        a_sc = 3
                    else:
                        continue
            # Prefer exact variant match (e.g. Ultra Slowed vs Slowed)
            sc = t_sc + a_sc
            if sc > best_score:
                best_score = sc
                best = item

        if best is None:
            return None, 0.0, ()

        try:
            duration_sec = max(0.0, float(best.get("duration") or 0.0))
        except (TypeError, ValueError):
            duration_sec = 0.0

        cover_url = str(
            (best.get("album") or {}).get("cover_medium")
            or (best.get("album") or {}).get("cover")
            or ""
        ).strip()
        if cover_url:
            art_bytes = _fetch_cover_bytes_cached(cover_url, timeout=5)

        tid = best.get("id")
        if tid:
            try:
                t_resp = _http_get(f"https://api.deezer.com/track/{tid}", timeout=5)
                if t_resp.ok:
                    tdata = t_resp.json() or {}
                    raw_contribs = tdata.get("contributors") or []
                    seen: set[str] = set()
                    names: list[str] = []
                    for c in raw_contribs:
                        nm = str((c or {}).get("name") or "").strip()
                        if nm and nm.lower() not in seen:
                            seen.add(nm.lower())
                            names.append(nm)
                    if names:
                        full_credits = tuple(names)
            except Exception:
                pass
    except Exception:
        return None, 0.0, ()

    return art_bytes, duration_sec, full_credits


def fetch_album_art_bytes(title: str, artist: str) -> bytes | None:
    """Backward-compatible wrapper returning album cover thumbnail bytes."""
    art, _dur = fetch_track_metadata(title, artist)
    return art


_PLAYER_MODE = "spotify"  # "spotify" | "any"


def set_player_mode(mode: str) -> None:
    """Switch SMTC tracking between 'spotify' (locked) and 'any' (universal player)."""
    global _PLAYER_MODE
    _PLAYER_MODE = "any" if mode == "any" else "spotify"


def get_player_mode() -> str:
    return _PLAYER_MODE


def get_spotify_track_state() -> SpotifyTrackState:
    """Return current media playback state using SMTC if available, else Win32 Spotify title."""
    if sys.platform != "win32":
        return SpotifyTrackState(source="none")
    if _PLAYER_MODE != "any":
        smtc = _try_query_winsdk_smtc()
        if smtc is not None:
            return smtc
    ps_smtc = _query_ps_smtc(player_mode=_PLAYER_MODE)
    if ps_smtc is not None:
        return ps_smtc
    if _PLAYER_MODE == "any":
        return SpotifyTrackState(has_session=False, source="none")
    return _query_window_state()


_PS_SMTC_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$lastThumbKey = ""
$lastThumbSig = ""
$lastThumbEmpty = $true
while ($null -ne ($cmd = [Console]::In.ReadLine())) {
    try {
        if ($cmd.StartsWith('SEEK:')) {
            $posTicks = [int64]($cmd.Substring(5))
            $seekTarget = $null
            $cur = $mgr.GetCurrentSession()
            if ($null -ne $cur) { $seekTarget = $cur }
            if ($null -ne $seekTarget) {
                $null = Await ($seekTarget.TryChangePlaybackPositionAsync($posTicks)) ([bool])
            }
            [Console]::Out.WriteLine('{"ok":true}')
            [Console]::Out.Flush()
            continue
        }
        $anyMode = ($cmd -eq 'QUERY:any')
        $target = $null
        $sessions = $mgr.GetSessions()
        foreach ($s in $sessions) {
            if ($s.SourceAppUserModelId -and $s.SourceAppUserModelId.ToLower().Contains('spotify')) {
                $target = $s
                break
            }
        }
        if ($null -eq $target) {
            $cur = $mgr.GetCurrentSession()
            if ($null -ne $cur) {
                if ($anyMode) {
                    $target = $cur
                } elseif ($cur.SourceAppUserModelId -and $cur.SourceAppUserModelId.ToLower().Contains('spotify')) {
                    $target = $cur
                }
            }
        }
        if ($null -eq $target -and $anyMode) {
            foreach ($s in $sessions) {
                $spb = $s.GetPlaybackInfo()
                if ($spb -and "$($spb.PlaybackStatus)" -eq 'Playing') {
                    $target = $s
                    break
                }
            }
            if ($null -eq $target -and $sessions.Count -gt 0) {
                $target = $sessions[0]
            }
        }
        if ($null -eq $target) {
            $lastThumbKey = ""
            $lastThumbSig = ""
            $lastThumbEmpty = $true
            [Console]::Out.WriteLine('{"has_session":false}')
            [Console]::Out.Flush()
            continue
        }
        $pb = $target.GetPlaybackInfo()
        $tl = $target.GetTimelineProperties()
        $props = Await ($target.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
        $status = if ($pb) { "$($pb.PlaybackStatus)" } else { "" }
        $isPlaying = ($status -eq 'Playing')
        $title = if ($props -and $props.Title) { [string]$props.Title } else { "" }
        $artist = if ($props -and $props.Artist) { [string]$props.Artist } else { "" }
        $album = if ($props -and $props.AlbumTitle) { [string]$props.AlbumTitle } else { "" }
        $pos = if ($tl -and $tl.Position) { [double]$tl.Position.TotalSeconds } else { 0.0 }
        $dur = if ($tl -and $tl.EndTime) { [double]$tl.EndTime.TotalSeconds } else { 0.0 }
        if ($isPlaying -and $tl -and $tl.LastUpdatedTime) {
            $elapsed = ([DateTimeOffset]::UtcNow - $tl.LastUpdatedTime.ToUniversalTime()).TotalSeconds
            if ($elapsed -gt 0 -and $elapsed -lt 36000) {
                $pos = $pos + $elapsed
            }
        }
        if ($dur -gt 0 -and $pos -gt $dur) { $pos = $dur }
        if ($pos -lt 0) { $pos = 0.0 }
        $thumbKey = "$title|$artist|$album"
        $thumbB64 = ""
        if (($thumbKey -ne $lastThumbKey -or $lastThumbEmpty) -and $props -and $props.Thumbnail) {
            $tstream = $null
            $netStream = $null
            $ms = $null
            try {
                $tstream = Await ($props.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
                if ($tstream -and $tstream.Size -gt 0 -and $tstream.Size -lt 2097152) {
                    $netStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($tstream)
                    $ms = New-Object System.IO.MemoryStream
                    $netStream.CopyTo($ms)
                    $bytes = $ms.ToArray()
                    $sig = "$($bytes.Length):$(if($bytes.Length -gt 0){$bytes[0]}else{0}):$(if($bytes.Length -gt 1){$bytes[$bytes.Length-1]}else{0})"
                    if ($bytes.Length -gt 64 -and ($thumbKey -ne $lastThumbKey -or $sig -ne $lastThumbSig -or $lastThumbEmpty)) {
                        $thumbB64 = [Convert]::ToBase64String($bytes)
                        $lastThumbSig = $sig
                        $lastThumbKey = $thumbKey
                        $lastThumbEmpty = $false
                    } elseif ($bytes.Length -le 64) {
                        $lastThumbEmpty = $true
                    }
                } else {
                    $lastThumbEmpty = $true
                }
            } catch {
                $thumbB64 = ""
                $lastThumbEmpty = $true
            } finally {
                if ($ms) { $ms.Dispose() }
                if ($netStream) { $netStream.Dispose() }
                if ($tstream) { $tstream.Dispose() }
            }
        }
        $obj = @{
            has_session = $true
            title = $title
            artist = $artist
            album = $album
            is_playing = $isPlaying
            pos = [Math]::Round($pos, 3)
            dur = [Math]::Round($dur, 3)
            thumb_b64 = $thumbB64
        }
        [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress))
        [Console]::Out.Flush()
    } catch {
        [Console]::Out.WriteLine('{"error":true}')
        [Console]::Out.Flush()
    }
}
"""


class _PsSmtcBridge:
    """Persistent hidden PowerShell WinRT SMTC bridge (zero extra pip dependencies)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._failed_until: float = 0.0
        self._last_thumb_key: tuple[str, str, str] = ("", "", "")
        self._last_thumb_bytes: bytes | None = None

    def _ensure_proc(self) -> subprocess.Popen[str] | None:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        if time.monotonic() < self._failed_until:
            return None
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._proc = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    _PS_SMTC_SCRIPT,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
            self._last_thumb_key = ("", "", "")
            self._last_thumb_bytes = None
            return self._proc
        except Exception:
            self._proc = None
            self._failed_until = time.monotonic() + 15.0
            return None

    def query(self, player_mode: str = "spotify") -> SpotifyTrackState | None:
        with self._lock:
            proc = self._ensure_proc()
            if proc is None or proc.stdin is None or proc.stdout is None:
                return None
            try:
                cmd = "QUERY:any\n" if player_mode == "any" else "QUERY:spotify\n"
                proc.stdin.write(cmd)
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    self._terminate_locked()
                    self._failed_until = time.monotonic() + 2.0
                    return None
                data = json.loads(line.strip())
                if data.get("error"):
                    return None
                if not data.get("has_session"):
                    self._last_thumb_key = ("", "", "")
                    self._last_thumb_bytes = None
                    return SpotifyTrackState(has_session=False, source="smtc")
                is_playing = bool(data.get("is_playing"))
                title = str(data.get("title") or "").strip()
                artist = str(data.get("artist") or "").strip()
                album = str(data.get("album") or "").strip()
                pos = max(0.0, float(data.get("pos") or 0.0))
                dur = max(0.0, float(data.get("dur") or 0.0))
                tkey = (title.lower(), artist.lower(), album.lower())
                thumb_b64 = str(data.get("thumb_b64") or "").strip()
                if thumb_b64:
                    try:
                        self._last_thumb_bytes = base64.b64decode(thumb_b64)
                        self._last_thumb_key = tkey
                    except Exception:
                        pass
                elif tkey != self._last_thumb_key:
                    self._last_thumb_key = tkey
                    self._last_thumb_bytes = None
                return SpotifyTrackState(
                    title=title or ("Paused" if not is_playing else "Spotify"),
                    artist=artist or "Spotify",
                    album=album,
                    is_playing=is_playing,
                    has_session=True,
                    position_sec=pos,
                    duration_sec=dur,
                    thumbnail_bytes=self._last_thumb_bytes,
                    source="smtc",
                )
            except Exception:
                self._terminate_locked()
                self._failed_until = time.monotonic() + 2.0
                return None

    def _terminate_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=1.0)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def seek(self, position_sec: float) -> bool:
        with self._lock:
            proc = self._ensure_proc()
            if proc is None or proc.stdin is None or proc.stdout is None:
                return False
            try:
                ticks = max(0, int(round(position_sec * 10_000_000)))
                proc.stdin.write(f"SEEK:{ticks}\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                return bool(line)
            except Exception:
                self._terminate_locked()
                self._failed_until = time.monotonic() + 2.0
                return False

    def close(self) -> None:
        with self._lock:
            self._terminate_locked()


_PS_SMTC_BRIDGE = _PsSmtcBridge()


def _query_ps_smtc(player_mode: str = "spotify") -> SpotifyTrackState | None:
    if sys.platform != "win32":
        return None
    return _PS_SMTC_BRIDGE.query(player_mode=player_mode)


def seek_smtc_position(position_sec: float) -> bool:
    """Seek the active Windows SMTC media session without requiring Web API login."""
    if sys.platform != "win32":
        return False
    return _PS_SMTC_BRIDGE.seek(position_sec)


def toggle_spotify_like_hotkey() -> bool:
    """Toggle Spotify's Liked state using Spotify's official Alt+Shift+B shortcut (no login)."""
    if sys.platform != "win32":
        return False
    windows = _find_spotify_windows(include_hidden=True)
    if not windows:
        return False
    hwnd = windows[0][0]
    try:
        user32 = ctypes.windll.user32
        prev = int(user32.GetForegroundWindow() or 0)
        was_iconic = bool(user32.IsIconic(hwnd))
        if was_iconic:
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.22)
        # Brief Alt tap unlocks SetForegroundWindow
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, KEYEVENTF_KEYUP, 0)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.12)
        # Alt+Shift+B
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x10, 0, 0, 0)
        user32.keybd_event(0x42, 0, 0, 0)
        user32.keybd_event(0x42, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(0x10, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(0x12, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.15)
        if was_iconic:
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        if prev and prev != hwnd:
            user32.SetForegroundWindow(prev)
        return True
    except Exception:
        return False


def launch_spotify() -> bool:
    """Focus Spotify if running, otherwise launch Spotify desktop."""
    if send_media_command("focus_spotify"):
        return True
    if sys.platform == "win32":
        import os

        try:
            os.startfile("spotify:")  # type: ignore[attr-defined]
            return True
        except OSError:
            return False
    return False


def shutdown_smtc_bridge() -> None:
    _PS_SMTC_BRIDGE.close()


def _send_media_key(vk: int) -> None:
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
        time.sleep(0.02)
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


def send_media_command(action: str) -> bool:
    """Send a media control command ('play_pause', 'next', 'prev', 'focus_spotify')."""
    if sys.platform != "win32":
        return False
    windows = _find_spotify_windows()
    hwnd = windows[0][0] if windows else 0

    if action == "focus_spotify":
        if not hwnd:
            return False
        try:
            user32 = ctypes.windll.user32
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return True
        except Exception:
            return False

    app_cmd_map = {
        "play_pause": APPCOMMAND_MEDIA_PLAY_PAUSE,
        "next": APPCOMMAND_MEDIA_NEXTTRACK,
        "prev": APPCOMMAND_MEDIA_PREVIOUSTRACK,
    }
    vk_map = {
        "play_pause": VK_MEDIA_PLAY_PAUSE,
        "next": VK_MEDIA_NEXT_TRACK,
        "prev": VK_MEDIA_PREV_TRACK,
    }
    app_cmd = app_cmd_map.get(action)
    vk = vk_map.get(action)
    if app_cmd is None or vk is None:
        return False

    if hwnd:
        try:
            user32 = ctypes.windll.user32
            res = user32.SendMessageW(hwnd, WM_APPCOMMAND, hwnd, app_cmd)
            if res != 0:
                return True
        except Exception:
            pass
    _send_media_key(vk)
    return True


def get_taskbar_hwnd() -> int:
    """Return HWND of the primary Windows taskbar (Shell_TrayWnd), or 0."""
    if sys.platform != "win32":
        return 0
    try:
        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        return int(user32.FindWindowW("Shell_TrayWnd", None) or 0)
    except Exception:
        return 0


def get_windows_taskbar_rect() -> tuple[int, int, int, int] | None:
    """Return physical screen rect (left, top, right, bottom) of the primary Windows taskbar."""
    if sys.platform != "win32":
        return None
    try:
        hwnd = get_taskbar_hwnd()
        if not hwnd:
            return None
        user32 = ctypes.windll.user32
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        if rect.right <= rect.left or rect.bottom <= rect.top:
            return None
        return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    except Exception:
        return None


def get_tray_notify_width() -> int:
    """Return physical pixel width of the system tray notification area (TrayNotifyWnd)."""
    if sys.platform != "win32":
        return 0
    try:
        tb_hwnd = get_taskbar_hwnd()
        if not tb_hwnd:
            return 0
        user32 = ctypes.windll.user32
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        tray_hwnd = user32.FindWindowExW(tb_hwnd, None, "TrayNotifyWnd", None)
        if not tray_hwnd:
            return 0
        rect = wintypes.RECT()
        if user32.GetWindowRect(tray_hwnd, ctypes.byref(rect)) and rect.right > rect.left:
            return int(rect.right - rect.left)
    except Exception:
        pass
    return 0


def _configure_user32_win32_apis():
    """Configure explicit 64-bit-safe argtypes/restype for Win32 windowing functions."""
    user32 = ctypes.windll.user32
    is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
    long_ptr_t = ctypes.c_ssize_t if is_64 else ctypes.c_long

    get_long = user32.GetWindowLongPtrW if is_64 else user32.GetWindowLongW
    set_long = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
    get_long.argtypes = [wintypes.HWND, ctypes.c_int]
    get_long.restype = long_ptr_t
    set_long.argtypes = [wintypes.HWND, ctypes.c_int, long_ptr_t]
    set_long.restype = long_ptr_t

    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND

    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL

    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int

    user32.RedrawWindow.argtypes = [
        wintypes.HWND,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.UINT,
    ]
    user32.RedrawWindow.restype = wintypes.BOOL
    return user32, get_long, set_long


def attach_window_to_taskbar(hwnd: int) -> int:
    """Bind widget window cleanly to the Windows 11 taskbar without fragile SetParent.

    Uses GWLP_HWNDPARENT (owner = Shell_TrayWnd) + WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    + HWND_TOPMOST so the widget stays rock-solid above Shell_TrayWnd's XAML
    DesktopWindowContentBridge across window switches, Alt+Tab, and focus changes.
    """
    if sys.platform != "win32" or not hwnd:
        return 0
    tb_hwnd = get_taskbar_hwnd()
    if not tb_hwnd:
        return 0
    try:
        user32, get_long, set_long = _configure_user32_win32_apis()
        ex_style = int(get_long(hwnd, GWL_EXSTYLE))
        new_ex = ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if new_ex != ex_style:
            set_long(hwnd, GWL_EXSTYLE, new_ex)

        # Set Shell_TrayWnd as owner (NOT parent) so Z-order tracks the taskbar band cleanly
        set_long(hwnd, GWLP_HWNDPARENT, tb_hwnd)

        user32.SetWindowPos(
            hwnd,
            wintypes.HWND(HWND_TOPMOST),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW,
        )
        return tb_hwnd
    except Exception:
        return 0


def detach_window_from_taskbar(hwnd: int) -> None:
    """Clear taskbar ownership on a top-level widget window."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        _user32, _get_long, set_long = _configure_user32_win32_apis()
        set_long(hwnd, GWLP_HWNDPARENT, 0)
    except Exception:
        pass


def is_attached_to_taskbar(hwnd: int, tb_hwnd: int) -> bool:
    """Return True if hwnd is currently owned by tb_hwnd."""
    if sys.platform != "win32" or not hwnd or not tb_hwnd:
        return False
    try:
        _user32, get_long, _set_long = _configure_user32_win32_apis()
        return int(get_long(hwnd, GWLP_HWNDPARENT)) == tb_hwnd
    except Exception:
        return False


def is_foreground_fullscreen() -> bool:
    """Return True only when another app is in true borderless/exclusive fullscreen."""
    if sys.platform != "win32":
        return False
    try:
        user32, get_long, _set_long = _configure_user32_win32_apis()
        fg = int(user32.GetForegroundWindow() or 0)
        if not fg:
            return False
        tb_hwnd = get_taskbar_hwnd()
        if fg == tb_hwnd:
            return False
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(fg, cls_buf, 64)
        cls_name = cls_buf.value
        if cls_name in (
            "Shell_TrayWnd",
            "Shell_SecondaryTrayWnd",
            "Progman",
            "WorkerW",
            "Windows.UI.Core.CoreWindow",
            "TaskSwitcherWnd",
            "MultitaskingViewFrame",
        ):
            return False
        # Normal maximized desktop windows have WS_CAPTION + IsZoomed; never hide for those.
        style = int(get_long(fg, GWL_STYLE))
        if user32.IsZoomed(fg) and (style & WS_CAPTION) == WS_CAPTION:
            return False
        fg_rect = wintypes.RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(fg_rect)):
            return False
        # Multi-monitor fix: compare against the monitor containing the foreground window,
        # not just primary screen metrics (GetSystemMetrics 0/1).
        mon_l, mon_t, mon_r, mon_b = _get_monitor_rect_for_hwnd(fg)
        covers_screen = (
            fg_rect.left <= mon_l
            and fg_rect.top <= mon_t
            and fg_rect.right >= mon_r
            and fg_rect.bottom >= mon_b
        )
        if not covers_screen:
            return False
        # Extra guard: ignore maximized windows whose border bleed extends past screen bounds
        if (style & WS_CAPTION) == WS_CAPTION and fg_rect.bottom <= mon_b:
            return False
        return True
    except Exception:
        return False


def _get_monitor_rect_for_hwnd(hwnd: int) -> tuple[int, int, int, int]:
    """Return physical bounds (left, top, right, bottom) of the monitor hosting hwnd."""
    user32 = ctypes.windll.user32
    try:
        class _MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        hmon = user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)  # MONITOR_DEFAULTTONEAREST
        if hmon:
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcMonitor
                return (int(r.left), int(r.top), int(r.right), int(r.bottom))
    except Exception:
        pass
    scr_w = int(user32.GetSystemMetrics(0))
    scr_h = int(user32.GetSystemMetrics(1))
    return (0, 0, scr_w, scr_h)


def keep_taskbar_overlay_on_top(hwnd: int, x: int, y: int, w: int, h: int) -> None:
    """Move/resize the owned taskbar overlay in physical pixels and keep it above the taskbar."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32, _get_long, _set_long = _configure_user32_win32_apis()
        user32.SetWindowPos(
            hwnd,
            wintypes.HWND(HWND_TOPMOST),
            int(x),
            int(y),
            int(w),
            int(h),
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
    except Exception:
        pass


def set_window_pos_px(hwnd: int, x: int, y: int, w: int, h: int, topmost: bool = False) -> None:
    """Move/resize a window in physical pixels without stealing focus."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32, _get_long, _set_long = _configure_user32_win32_apis()
        z_order = wintypes.HWND(HWND_TOPMOST if topmost else 0)
        flags = SWP_NOACTIVATE | SWP_SHOWWINDOW
        if not topmost:
            flags |= SWP_NOZORDER
        user32.SetWindowPos(hwnd, z_order, int(x), int(y), int(w), int(h), flags)
    except Exception:
        pass


class SpotifyMediaMonitor:
    """Background polling monitor that emits track state updates and fetches album art."""

    def __init__(
        self,
        callback: Callable[[SpotifyTrackState], None],
        interval_sec: float = 0.5,
        *,
        idle_interval_sec: float = 1.5,
        hidden_interval_sec: float = 4.0,
    ) -> None:
        self._callback = callback
        self._interval = max(0.25, float(interval_sec))
        self._active_interval = self._interval
        self._idle_interval = max(self._active_interval, float(idle_interval_sec))
        self._hidden_interval = max(self._idle_interval, float(hidden_interval_sec))
        self._is_visible = True
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._refresh_lock = threading.Lock()
        self._next_refresh_at = 0.0
        self._thread: threading.Thread | None = None
        self._last_state: SpotifyTrackState | None = None
        self._last_track_key: tuple[str, str] = ("", "")
        self._art_thread: threading.Thread | None = None
        self._cached_art: bytes | None = None
        self._cached_duration: float = 0.0
        self._cached_artists: tuple[str, ...] = ()
        self._cached_artist_urls: tuple[tuple[str, str], ...] = ()
        self._cached_track_url: str = ""
        self._est_position: float = 0.0
        self._last_tick_mono: float = time.monotonic()

    def set_visible(self, visible: bool) -> None:
        """Hint whether the widget is currently visible so polling backs off when hidden."""
        vis = bool(visible)
        if self._is_visible != vis:
            self._is_visible = vis
            if vis:
                self._wake_event.set()

    def set_interval(self, active_sec: float, idle_sec: float | None = None, hidden_sec: float | None = None) -> None:
        self._active_interval = max(0.25, float(active_sec))
        self._interval = self._active_interval
        if idle_sec is not None:
            self._idle_interval = max(self._active_interval, float(idle_sec))
        if hidden_sec is not None:
            self._hidden_interval = max(self._idle_interval, float(hidden_sec))
        self._wake_event.set()

    def force_refresh(self, delay_ms: int = 0) -> None:
        """Wake the monitor thread immediately or after delay_ms (e.g. after Play/Next/Prev)."""
        delay_sec = max(0.0, float(delay_ms) / 1000.0)
        if delay_sec <= 0.0:
            self._wake_event.set()
            return
        with self._refresh_lock:
            target = time.monotonic() + delay_sec
            if self._next_refresh_at <= 0.0 or target < self._next_refresh_at:
                self._next_refresh_at = target
        self._wake_event.set()

    def _current_wait_interval(self) -> float:
        with self._refresh_lock:
            if self._next_refresh_at > 0.0:
                remaining = self._next_refresh_at - time.monotonic()
                if remaining <= 0.02:
                    self._next_refresh_at = 0.0
                    return 0.0
                return min(remaining, self._active_interval)
        if not self._is_visible:
            return self._hidden_interval
        if self._last_state is not None and self._last_state.is_playing:
            return self._active_interval
        return self._idle_interval

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self._last_tick_mono = time.monotonic()
        self._thread = threading.Thread(
            target=self._run,
            name="SpotifyMediaMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        shutdown_smtc_bridge()

    def _spawn_meta_fetch(self, base_state: SpotifyTrackState) -> None:
        key = (base_state.title.lower(), base_state.artist.lower())

        def _worker() -> None:
            # Fast parallel art preview: if SMTC has no thumbnail, query validated iTunes
            # concurrently so exact matches (e.g. singles) appear within ~200ms while Spotify resolves.
            if not base_state.thumbnail_bytes and not self._cached_art:
                def _fast_itunes() -> None:
                    it_art, it_dur = fetch_track_metadata(base_state.title, base_state.artist)
                    if self._stop_event.is_set() or key != self._last_track_key:
                        return
                    changed = False
                    if it_art is not None and not self._cached_art:
                        self._cached_art = it_art
                        changed = True
                    if it_dur > 0.0 and base_state.duration_sec <= 0.1 and self._cached_duration <= 0.1:
                        self._cached_duration = it_dur
                        changed = True
                    if changed:
                        effective_artists = self._cached_artists or split_artist_credits(base_state.artist)
                        display_artist = ", ".join(effective_artists) if effective_artists else base_state.artist
                        fast_state = replace(
                            base_state,
                            artist=display_artist,
                            artists=effective_artists,
                            artist_urls=self._cached_artist_urls,
                            track_url=self._cached_track_url,
                            thumbnail_bytes=base_state.thumbnail_bytes or self._cached_art,
                            duration_sec=base_state.duration_sec if base_state.duration_sec > 0.1 else self._cached_duration,
                            position_sec=base_state.position_sec if base_state.source == "smtc" else self._est_position,
                        )
                        self._last_state = fast_state
                        self._callback(fast_state)

                threading.Thread(target=_fast_itunes, name="SpotifyFastArt", daemon=True).start()

            full_artists: tuple[str, ...] = ()
            artist_url_pairs: tuple[tuple[str, str], ...] = ()
            track_url = ""
            try:
                from core.spotify_resolver import resolve_artist_credits

                fa, umap, turl = resolve_artist_credits(
                    base_state.title,
                    base_state.artist,
                    album_hint=base_state.album,
                )
                if fa:
                    full_artists = tuple(fa)
                if umap:
                    artist_url_pairs = tuple(sorted(umap.items()))
                if turl:
                    track_url = turl
            except Exception:
                pass

            if self._stop_event.is_set() or key != self._last_track_key:
                return
            if full_artists:
                self._cached_artists = full_artists
            if artist_url_pairs:
                self._cached_artist_urls = artist_url_pairs
            if track_url:
                self._cached_track_url = track_url

            if full_artists or artist_url_pairs or track_url:
                effective_artists = self._cached_artists or split_artist_credits(base_state.artist)
                display_artist = ", ".join(effective_artists) if effective_artists else base_state.artist
                quick_state = replace(
                    base_state,
                    artist=display_artist,
                    artists=effective_artists,
                    artist_urls=self._cached_artist_urls,
                    track_url=self._cached_track_url,
                    thumbnail_bytes=base_state.thumbnail_bytes or self._cached_art,
                    duration_sec=base_state.duration_sec if base_state.duration_sec > 0.1 else self._cached_duration,
                    position_sec=base_state.position_sec if base_state.source == "smtc" else self._est_position,
                )
                self._last_state = quick_state
                self._callback(quick_state)

            art: bytes | None = None
            dur: float = 0.0
            need_art = not base_state.thumbnail_bytes and not self._cached_art
            need_dur = base_state.duration_sec <= 0.1

            # 0. Reuse exact metadata already collected by the artist catalog scan
            if (need_art or need_dur) and track_url:
                try:
                    from core.spotify_resolver import get_cached_track_meta

                    c_dur_ms, c_cov_url, _c_alb_url = get_cached_track_meta(track_url)
                    if need_dur and c_dur_ms > 0:
                        dur = float(c_dur_ms) / 1000.0
                        need_dur = False
                    if need_art and c_cov_url:
                        cov_bytes = _fetch_cover_bytes_cached(c_cov_url, timeout=5)
                        if cov_bytes:
                            art = cov_bytes
                            need_art = False
                except Exception:
                    pass

            # 1. Exact Spotify embed metadata (exact cover art + exact duration)
            if (need_art or need_dur) and track_url:
                em_art, em_dur = _fetch_spotify_embed_track_meta(track_url)
                if need_art and em_art is not None:
                    art = em_art
                    need_art = False
                if need_dur and em_dur > 0.0:
                    dur = em_dur
                    need_dur = False

            # 2. Spotify oEmbed artwork backup if embed had no image
            if need_art and track_url:
                sp_art = _fetch_spotify_oembed_art(track_url)
                if sp_art is not None:
                    art = sp_art
                    need_art = False

            # 3. Validated iTunes fallback only if art or duration is still missing
            if need_art or need_dur:
                it_art, it_dur = fetch_track_metadata(base_state.title, base_state.artist)
                if need_art and it_art is not None:
                    art = it_art
                    need_art = False
                if need_dur and it_dur > 0.0:
                    dur = it_dur
                    need_dur = False

            # 4. Deezer public API fallback (great for phonk/underground tracks missing from iTunes/Wikidata!)
            # Provides exact album art, duration, AND full credited artist list.
            need_more_credits = len(self._cached_artists) <= 1
            if need_art or need_dur or need_more_credits:
                dz_art, dz_dur, dz_credits = fetch_deezer_track_metadata(base_state.title, base_state.artist)
                if need_art and dz_art is not None:
                    art = dz_art
                    need_art = False
                if need_dur and dz_dur > 0.0:
                    dur = dz_dur
                    need_dur = False
                if dz_credits and len(dz_credits) > len(self._cached_artists):
                    self._cached_artists = dz_credits

            if self._stop_event.is_set() or key != self._last_track_key:
                return
            # Never overwrite exact Spotify SMTC artwork with third-party fallback art
            if art is not None and not base_state.thumbnail_bytes and not self._cached_art:
                self._cached_art = art
            if dur > 0.0 and base_state.duration_sec <= 0.1:
                self._cached_duration = dur

            effective_dur = base_state.duration_sec if base_state.duration_sec > 0.1 else self._cached_duration
            effective_artists = self._cached_artists or split_artist_credits(base_state.artist)
            display_artist = ", ".join(effective_artists) if effective_artists else base_state.artist
            updated = replace(
                base_state,
                artist=display_artist,
                artists=effective_artists,
                artist_urls=self._cached_artist_urls,
                track_url=self._cached_track_url,
                thumbnail_bytes=base_state.thumbnail_bytes or self._cached_art,
                duration_sec=effective_dur,
                position_sec=base_state.position_sec if base_state.source == "smtc" else self._est_position,
            )
            self._last_state = updated
            self._callback(updated)

            # Warm the Single/Album URL cache in the background without blocking art/duration
            if track_url:
                try:
                    from core.spotify_resolver import resolve_track_album_url

                    resolve_track_album_url(track_url)
                except Exception:
                    pass

        t = threading.Thread(target=_worker, name="SpotifyMetaFetcher", daemon=True)
        self._art_thread = t
        t.start()

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                now = time.monotonic()
                dt = max(0.0, min(5.0, now - self._last_tick_mono))
                self._last_tick_mono = now

                state = get_spotify_track_state()
                key = (state.title.lower(), state.artist.lower())

                if key != self._last_track_key:
                    self._last_track_key = key
                    self._cached_art = state.thumbnail_bytes
                    self._cached_duration = state.duration_sec
                    self._cached_artists = split_artist_credits(state.artist)
                    self._cached_artist_urls = ()
                    self._cached_track_url = ""
                    self._est_position = 0.0
                    if state.has_session:
                        # Always fetch full artist credits + artist Spotify IDs (plus missing art/duration)
                        self._spawn_meta_fetch(state)

                effective_artists = self._cached_artists or split_artist_credits(state.artist)
                display_artist = ", ".join(effective_artists) if effective_artists else state.artist
                if state.has_session and state.source != "smtc":
                    if state.is_playing:
                        self._est_position += dt
                        if self._cached_duration > 0.1:
                            self._est_position = min(self._cached_duration, self._est_position)
                    state = replace(
                        state,
                        artist=display_artist,
                        artists=effective_artists,
                        artist_urls=self._cached_artist_urls,
                        track_url=self._cached_track_url,
                        thumbnail_bytes=self._cached_art,
                        duration_sec=self._cached_duration,
                        position_sec=self._est_position,
                    )
                elif state.has_session:
                    if state.thumbnail_bytes and not self._cached_art:
                        self._cached_art = state.thumbnail_bytes
                    if state.duration_sec > 0.1 and self._cached_duration <= 0.1:
                        self._cached_duration = state.duration_sec
                    state = replace(
                        state,
                        artist=display_artist,
                        artists=effective_artists,
                        artist_urls=self._cached_artist_urls,
                        track_url=self._cached_track_url,
                        thumbnail_bytes=state.thumbnail_bytes or self._cached_art,
                    )

                if state != self._last_state:
                    self._last_state = state
                    self._callback(state)
            except Exception:
                pass
            wait_sec = self._current_wait_interval()
            if wait_sec > 0.0:
                self._wake_event.wait(wait_sec)
            self._wake_event.clear()
