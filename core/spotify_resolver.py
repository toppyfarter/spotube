from __future__ import annotations

import html as html_lib
import json
import re
import threading
from dataclasses import dataclass, field
from typing import List
from urllib.parse import quote, urlparse

import requests

from core.download_log import record_artist_catalog_log

SPOTIFY_URL_RE = re.compile(
    r"https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist|artist)/([A-Za-z0-9]+)"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_CREDITS_CACHE_LOCK = threading.Lock()
_CREDITS_CACHE: dict[tuple[str, str], tuple[tuple[str, ...], dict[str, str], str]] = {}
_CREDITS_CACHE_MAX = 160


@dataclass
class SpotifyTrack:
    title: str
    artist: str
    album: str = ""
    duration_ms: int = 0
    cover_url: str = ""
    track_url: str = ""
    artist_urls: dict[str, str] = field(default_factory=dict)

    @property
    def artists_list(self) -> list[str]:
        parts = [
            p.strip()
            for p in re.split(r",|&|\bfeat\.?\b|\bft\.?\b", self.artist, flags=re.I)
        ]
        return [p for p in parts if p]

    @property
    def primary_artist(self) -> str:
        artists = self.artists_list
        return artists[0] if artists else self.artist.strip()

    @property
    def search_query(self) -> str:
        if self.primary_artist:
            return f"{self.primary_artist} - {self.title}"
        return self.title

    @property
    def display_name(self) -> str:
        return f"{self.artist} - {self.title}" if self.artist else self.title


@dataclass
class SpotifyCollection:
    kind: str
    title: str
    subtitle: str
    cover_url: str
    tracks: List[SpotifyTrack]
    source_url: str = ""
    catalog_log_path: str = ""


def is_spotify_url(url: str) -> bool:
    return bool(SPOTIFY_URL_RE.search(url.strip()))


def _clean_text(raw: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(str(raw or "")).replace("\xa0", " ")).strip()


def _extract_next_data(html: str) -> dict | None:
    match = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _extract_artist_id_from_uri(uri: str) -> str:
    if not uri:
        return ""
    m = re.search(r"(?:spotify:artist:|/artist/)([A-Za-z0-9]{22})", str(uri))
    return m.group(1) if m else ""


def _extract_track_artists(entity_like: dict) -> tuple[str, dict[str, str]]:
    """Return (comma-separated artist credits, {artist_name: 'https://open.spotify.com/artist/<id>'})."""
    names: list[str] = []
    urls: dict[str, str] = {}
    raw_artists = entity_like.get("artists")
    if isinstance(raw_artists, list) and raw_artists:
        for a in raw_artists:
            if not isinstance(a, dict):
                continue
            nm = _clean_text(a.get("name") or "")
            if not nm:
                continue
            if nm not in names:
                names.append(nm)
            aid = _extract_artist_id_from_uri(a.get("uri") or a.get("url") or a.get("id") or "")
            if not aid and re.fullmatch(r"[A-Za-z0-9]{22}", str(a.get("id") or "")):
                aid = str(a.get("id"))
            if aid:
                urls[nm] = f"https://open.spotify.com/artist/{aid}"
    if names:
        return ", ".join(names), urls
    sub = _clean_text(entity_like.get("subtitle") or "")
    return sub, urls


def _parse_embed_entity(kind: str, item_id: str) -> SpotifyCollection:
    embed_url = f"https://open.spotify.com/embed/{kind}/{item_id}"
    resp = requests.get(embed_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = _extract_next_data(resp.text)
    if not data:
        raise ValueError("Could not extract metadata from Spotify embed page.")

    entity = (
        data.get("props", {})
        .get("pageProps", {})
        .get("state", {})
        .get("data", {})
        .get("entity", {})
    )
    if not entity:
        raise ValueError("Spotify entity metadata was empty.")

    title = _clean_text(entity.get("name") or entity.get("title") or "Spotify Item")
    cover_url = ""
    visual_identity = entity.get("visualIdentity", {})
    images = visual_identity.get("image") or []
    if images:
        cover_url = images[0].get("url", "")
    if not cover_url and entity.get("coverArt", {}).get("sources"):
        cover_url = entity["coverArt"]["sources"][0].get("url", "")

    tracks: List[SpotifyTrack] = []
    if kind == "track":
        artists, artist_urls = _extract_track_artists(entity)
        tracks.append(
            SpotifyTrack(
                title=title,
                artist=artists,
                album="",
                duration_ms=int(entity.get("duration", 0) or 0),
                cover_url=cover_url,
                track_url=f"https://open.spotify.com/track/{item_id}",
                artist_urls=artist_urls,
            )
        )
        return SpotifyCollection(
            kind="track",
            title=title,
            subtitle=artists,
            cover_url=cover_url,
            tracks=tracks,
            source_url=f"https://open.spotify.com/track/{item_id}",
        )

    subtitle = _clean_text(entity.get("subtitle") or "")
    for t in entity.get("trackList", []):
        if not isinstance(t, dict):
            continue
        t_title = _clean_text(t.get("title") or "Unknown Track")
        t_artist, t_artist_urls = _extract_track_artists(t)
        if not t_artist and kind == "artist":
            t_artist = title
            t_artist_urls = {title: f"https://open.spotify.com/artist/{item_id}"}
        t_dur = int(t.get("duration", 0) or 0)
        t_uri = t.get("uri", "")
        t_id = t_uri.split(":")[-1] if ":" in t_uri else ""
        tracks.append(
            SpotifyTrack(
                title=t_title,
                artist=t_artist,
                album=title if kind == "album" else "",
                duration_ms=t_dur,
                cover_url=cover_url,
                track_url=f"https://open.spotify.com/track/{t_id}" if t_id else "",
                artist_urls=t_artist_urls,
            )
        )

    if not tracks and kind != "artist":
        raise ValueError(f"No tracks found in Spotify {kind}.")

    return SpotifyCollection(
        kind=kind,
        title=title,
        subtitle=subtitle or f"{len(tracks)} tracks",
        cover_url=cover_url,
        tracks=tracks,
        source_url=f"https://open.spotify.com/{kind}/{item_id}",
    )


def _resolve_artist_full_catalog(artist_id: str) -> SpotifyCollection:
    """Resolve all discoverable songs from a Spotify artist page + embed, then log them to disk."""
    artist_url = f"https://open.spotify.com/artist/{artist_id}"
    artist_name = ""
    cover_url = ""
    seen_track_keys: set[str] = set()
    tracks: list[SpotifyTrack] = []

    def _add_track(t: SpotifyTrack) -> None:
        key = ""
        if t.track_url:
            m = re.search(r"/track/([A-Za-z0-9]+)", t.track_url)
            if m:
                key = f"id:{m.group(1)}"
        if not key:
            key = f"nm:{t.title.lower().strip()}|{t.primary_artist.lower().strip()}"
        if key in seen_track_keys:
            return
        seen_track_keys.add(key)
        tracks.append(t)

    # 1. Start with Spotify's embed artist page (reliable top tracks + name + cover)
    try:
        base_col = _parse_embed_entity("artist", artist_id)
        artist_name = base_col.title
        cover_url = base_col.cover_url
        for t in base_col.tracks:
            _add_track(t)
    except Exception:
        pass

    # 2. Fetch the public artist HTML page to discover additional album/single releases & track IDs
    album_ids: list[str] = []
    extra_track_ids: list[str] = []
    try:
        resp = requests.get(artist_url, headers=HEADERS, timeout=15)
        if resp.ok:
            page_html = resp.text
            if not artist_name:
                og_title = re.search(
                    r'<meta property="og:title" content="([^"]+)"', page_html
                )
                if og_title:
                    artist_name = _clean_text(og_title.group(1))
            if not cover_url:
                og_img = re.search(
                    r'<meta property="og:image" content="([^"]+)"', page_html
                )
                if og_img:
                    cover_url = og_img.group(1)

            for m in re.finditer(
                r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", page_html
            ):
                aid = m.group(1)
                if aid not in album_ids:
                    album_ids.append(aid)

            for m in re.finditer(
                r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", page_html
            ):
                tid = m.group(1)
                if tid not in extra_track_ids:
                    extra_track_ids.append(tid)
    except Exception:
        pass

    # 3. Expand artist albums/singles via embed endpoint (bounded to avoid rate limits)
    for aid in album_ids[:20]:
        try:
            alb_col = _parse_embed_entity("album", aid)
            for t in alb_col.tracks:
                if artist_name:
                    low_art = artist_name.lower()
                    if t.artist and low_art not in t.artist.lower():
                        # Skip unrelated recommendation albums if scraped from footer
                        continue
                    if not t.artist:
                        t.artist = artist_name
                if not t.cover_url and cover_url:
                    t.cover_url = cover_url
                _add_track(t)
        except Exception:
            continue

    # 4. Fill any standalone track IDs found directly on the artist page
    existing_ids = {
        m.group(1)
        for t in tracks
        for m in [re.search(r"/track/([A-Za-z0-9]+)", t.track_url or "")]
        if m
    }
    for tid in extra_track_ids:
        if tid in existing_ids or len(tracks) >= 120:
            continue
        try:
            tr_col = _parse_embed_entity("track", tid)
            for t in tr_col.tracks:
                if artist_name and t.artist and artist_name.lower() not in t.artist.lower():
                    continue
                if not t.cover_url and cover_url:
                    t.cover_url = cover_url
                _add_track(t)
                existing_ids.add(tid)
        except Exception:
            continue

    if not artist_name:
        artist_name = f"Artist {artist_id[:8]}"

    if not tracks:
        raise ValueError(f"No songs could be discovered for artist: {artist_name}")

    # 5. Persist complete artist song catalog log to disk before returning list to the app
    log_path = record_artist_catalog_log(
        artist_name=artist_name,
        artist_url=artist_url,
        tracks=[
            {
                "title": t.title,
                "artists": t.artist,
                "album": t.album,
                "duration_sec": int(t.duration_ms / 1000) if t.duration_ms else 0,
                "url": t.track_url,
            }
            for t in tracks
        ],
        source="spotify",
    )

    return SpotifyCollection(
        kind="artist",
        title=artist_name,
        subtitle=f"Artist · {len(tracks)} songs",
        cover_url=cover_url,
        tracks=tracks,
        source_url=artist_url,
        catalog_log_path=str(log_path) if log_path else "",
    )


def resolve_spotify_url(url: str) -> SpotifyCollection:
    """Resolve a Spotify track, album, playlist, or artist URL into tracks."""
    clean_url = url.strip()
    match = SPOTIFY_URL_RE.search(clean_url)
    if not match:
        parsed = urlparse(clean_url)
        raise ValueError(f"Unsupported Spotify URL: {parsed.path}")
    kind, item_id = match.group(1).lower(), match.group(2)
    if kind == "artist":
        return _resolve_artist_full_catalog(item_id)
    return _parse_embed_entity(kind, item_id)


def resolve_artist_credits(
    title: str, artist_hint: str = ""
) -> tuple[tuple[str, ...], dict[str, str], str]:
    """Fetch full credited artists and each artist's Spotify URL for a playing track.

    Returns (artists_tuple, {artist_name: 'https://open.spotify.com/artist/<id>'}, track_url).
    """
    t = (title or "").strip()
    a = (artist_hint or "").strip()
    if not t or t.lower() in ("paused", "spotify", "not playing"):
        return (), {}, ""
    if a.lower() == "spotify":
        a = ""

    cache_key = (t.lower(), a.lower())
    with _CREDITS_CACHE_LOCK:
        if cache_key in _CREDITS_CACHE:
            return _CREDITS_CACHE[cache_key]

    artists_out: tuple[str, ...] = ()
    urls_out: dict[str, str] = {}
    track_url = ""

    try:
        query = f"{a} {t}".strip() if a else t
        search_url = f"https://open.spotify.com/search/{quote(query)}"
        resp = requests.get(search_url, headers=HEADERS, timeout=6)
        if resp.ok:
            track_ids: list[str] = []
            for m in re.finditer(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", resp.text):
                tid = m.group(1)
                if tid not in track_ids:
                    track_ids.append(tid)
                if len(track_ids) >= 5:
                    break

            target_t = re.sub(r"[^\w]+", " ", t.lower()).strip()
            target_a = re.sub(r"[^\w]+", " ", a.lower()).strip()
            best_score = -1
            best_result: tuple[tuple[str, ...], dict[str, str], str] | None = None

            for tid in track_ids:
                try:
                    col = _parse_embed_entity("track", tid)
                except Exception:
                    continue
                if not col.tracks:
                    continue
                tr = col.tracks[0]
                cand_t = re.sub(r"[^\w]+", " ", tr.title.lower()).strip()
                cand_a = re.sub(r"[^\w]+", " ", tr.artist.lower()).strip()
                score = 0
                if cand_t == target_t:
                    score += 10
                elif target_t and (target_t in cand_t or cand_t in target_t):
                    score += 6
                if target_a:
                    if target_a in cand_a:
                        score += 8
                    else:
                        first_hint = target_a.split()[0]
                        if first_hint and first_hint in cand_a:
                            score += 4
                if len(tr.artists_list) > 1:
                    score += 1
                if score > best_score and score >= 6:
                    best_score = score
                    best_result = (
                        tuple(tr.artists_list),
                        dict(tr.artist_urls),
                        tr.track_url,
                    )
                if score >= 18:
                    break

            if best_result:
                artists_out, urls_out, track_url = best_result
    except Exception:
        pass

    result = (artists_out, urls_out, track_url)
    with _CREDITS_CACHE_LOCK:
        if len(_CREDITS_CACHE) >= _CREDITS_CACHE_MAX:
            oldest = next(iter(_CREDITS_CACHE))
            _CREDITS_CACHE.pop(oldest, None)
        _CREDITS_CACHE[cache_key] = result
    return result
