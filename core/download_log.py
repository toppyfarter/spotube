from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import get_data_dir

_LOCK = threading.Lock()


def get_download_history_path() -> Path:
    return get_data_dir() / "downloads_history.jsonl"


def get_download_log_path() -> Path:
    return get_data_dir() / "downloads.log"


def get_artist_logs_dir() -> Path:
    p = get_data_dir() / "artist_logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_filename(name: str, fallback: str = "artist") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
    return (cleaned or fallback)[:64]


def record_download(
    *,
    title: str,
    file_path: str,
    url: str = "",
    source: str = "",
    artist: str = "",
    fmt: str = "",
    collection: str = "",
    status: str = "completed",
    file_size_bytes: int | None = None,
) -> dict[str, Any]:
    now = datetime.now()
    ts_iso = now.isoformat(timespec="seconds")
    ts_human = now.strftime("%Y-%m-%d %H:%M:%S")

    if file_size_bytes is None and file_path:
        try:
            p = Path(file_path)
            if p.is_file():
                file_size_bytes = p.stat().st_size
        except OSError:
            file_size_bytes = 0

    entry: dict[str, Any] = {
        "timestamp": ts_iso,
        "title": title or Path(file_path).stem or "Unknown",
        "artist": artist or "",
        "source": source or "",
        "format": fmt or Path(file_path).suffix.lstrip(".").lower(),
        "url": url or "",
        "collection": collection or "",
        "file_path": file_path or "",
        "file_size_bytes": int(file_size_bytes or 0),
        "status": status,
    }

    size_mb = entry["file_size_bytes"] / (1024 * 1024) if entry["file_size_bytes"] > 0 else 0.0
    parts = [f"[{ts_human}]", f"[{status.upper()}]"]
    if entry["source"]:
        parts.append(f"[{entry['source']}]")
    if entry["format"]:
        parts.append(f"[{entry['format'].upper()}]")
    display = f"{entry['artist']} - {entry['title']}" if entry["artist"] else entry["title"]
    line = f"{' '.join(parts)} {display}"
    if size_mb > 0:
        line += f" ({size_mb:.2f} MB)"
    if entry["collection"]:
        line += f" | Collection: {entry['collection']}"
    if entry["file_path"]:
        line += f" | File: {entry['file_path']}"
    if entry["url"]:
        line += f" | URL: {entry['url']}"

    with _LOCK:
        try:
            hist_path = get_download_history_path()
            hist_path.parent.mkdir(parents=True, exist_ok=True)
            with open(hist_path, "a", encoding="utf-8") as jf:
                jf.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass

        try:
            log_path = get_download_log_path()
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as tf:
                tf.write(line + "\n")
        except OSError:
            pass

    return entry


def load_download_history(limit: int = 500) -> list[dict[str, Any]]:
    hist_path = get_download_history_path()
    if not hist_path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    with _LOCK:
        try:
            with open(hist_path, "r", encoding="utf-8", errors="replace") as f:
                for raw in f:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        item = json.loads(raw)
                        if isinstance(item, dict):
                            entries.append(item)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            return []
    entries.reverse()
    if limit > 0:
        return entries[:limit]
    return entries


def clear_download_history() -> None:
    with _LOCK:
        try:
            hist_path = get_download_history_path()
            if hist_path.is_file():
                hist_path.write_text("", encoding="utf-8")
        except OSError:
            pass


def record_artist_catalog_log(
    artist_name: str,
    artist_url: str,
    tracks: list[dict[str, Any]],
    source: str = "spotify",
) -> Path | None:
    now = datetime.now()
    ts_slug = now.strftime("%Y%m%d_%H%M%S")
    ts_human = now.strftime("%Y-%m-%d %H:%M:%S")
    safe_name = _safe_filename(artist_name, fallback="artist")
    log_dir = get_artist_logs_dir()

    json_path = log_dir / f"{safe_name}_{ts_slug}.json"
    txt_path = log_dir / f"{safe_name}_{ts_slug}.txt"

    payload = {
        "artist": artist_name,
        "artist_url": artist_url,
        "source": source,
        "logged_at": now.isoformat(timespec="seconds"),
        "track_count": len(tracks),
        "tracks": tracks,
    }

    lines = [
        f"Artist: {artist_name}",
        f"Source: {source}",
        f"URL: {artist_url}",
        f"Logged at: {ts_human}",
        f"Total songs found: {len(tracks)}",
        "-" * 72,
    ]
    for i, t in enumerate(tracks, start=1):
        title = str(t.get("title") or "Unknown")
        artists = str(t.get("artists") or artist_name)
        album = str(t.get("album") or "")
        dur = int(t.get("duration_sec") or 0)
        url = str(t.get("url") or "")
        dur_str = f" [{dur // 60}:{dur % 60:02d}]" if dur > 0 else ""
        alb_str = f" ({album})" if album else ""
        lines.append(f"{i:>3}. {title} — {artists}{alb_str}{dur_str}")
        if url:
            lines.append(f"     {url}")

    with _LOCK:
        try:
            json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            log_path = get_download_log_path()
            with open(log_path, "a", encoding="utf-8") as mf:
                mf.write(
                    f"[{ts_human}] [ARTIST_CATALOG] [{source}] {artist_name} — "
                    f"{len(tracks)} songs logged -> {txt_path}\n"
                )
            return txt_path
        except OSError:
            return None


def open_path_in_os(path: Path | str) -> bool:
    p = str(path)
    if not os.path.exists(p):
        return False
    try:
        if os.name == "nt":
            os.startfile(p)
            return True
        import subprocess, sys

        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, p])
        return True
    except Exception:
        return False
