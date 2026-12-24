from __future__ import annotations

import html as html_lib
import json
import re
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import List
from urllib.parse import quote, urlparse

import requests

from core.download_log import record_artist_catalog_log

SPOTIFY_URL_RE = re.compile(
    r"https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist|artist|episode|show)/([A-Za-z0-9]+)"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
APP_API_HEADERS = {
    "User-Agent": "Spotube/1.5 (https://github.com/toppyfarter/streamvault)",
    "Accept-Language": "en-US,en;q=0.9",
}

_CREDITS_CACHE_LOCK = threading.Lock()
_CREDITS_CACHE: dict[tuple[str, str], tuple[tuple[str, ...], dict[str, str], str]] = {}
_CREDITS_CACHE_MAX = 160

_ARTIST_URL_CACHE_LOCK = threading.Lock()
_ARTIST_URL_CACHE: dict[tuple[str, str], str] = {}
_ARTIST_URL_CACHE_MAX = 200

_ALBUM_URL_CACHE_LOCK = threading.Lock()
_ALBUM_URL_CACHE: dict[str, str] = {}
_ALBUM_URL_CACHE_MAX = 200

_ARTIST_CATALOG_CACHE_LOCK = threading.Lock()
# artist_id -> list[(norm_title, title, track_url, album_url, norm_album, duration_ms, cover_url)]
_ARTIST_CATALOG_CACHE: dict[str, list[tuple[str, str, str, str, str, int, str]]] = {}
_ARTIST_CATALOG_CACHE_MAX = 40

_TRACK_META_CACHE_LOCK = threading.Lock()
# track_id -> (duration_ms, cover_url, album_url)
_TRACK_META_CACHE: dict[str, tuple[int, str, str]] = {}
_TRACK_META_CACHE_MAX = 300

_ARTIST_ID_CACHE_LOCK = threading.Lock()
_ARTIST_ID_CACHE: dict[str, str] = {}
_ARTIST_ID_CACHE_MAX = 200

_ARTIST_TOP_CACHE_LOCK = threading.Lock()
# artist_id -> list[(norm_title, title, track_url)]
_ARTIST_TOP_CACHE: dict[str, list[tuple[str, str, str]]] = {}
_ARTIST_TOP_CACHE_MAX = 100


def _match_track_in_catalog(
    sp_id: str,
    catalog: list[tuple[str, str, str, str, str, int, str]],
    norm_track: str,
    norm_album: str,
) -> str:
    """Find best matching track URL in a cached artist catalog and populate track meta cache."""
    if not catalog or not norm_track:
        return ""
    best_entry: tuple[int, tuple[str, str, str, str, str, int, str]] | None = None
    for entry in catalog:
        nt, _t_title, _t_url, _a_url, na, _t_dur, _cov = entry
        if nt == norm_track:
            sc = 10
        elif len(norm_track) >= 3 and (norm_track in nt or nt in norm_track):
            sc = 5
        else:
            continue
        if norm_album and na:
            if na == norm_album:
                sc += 8
            elif norm_album in na or na in norm_album:
                sc += 4
        if best_entry is None or sc > best_entry[0]:
            best_entry = (sc, entry)
    if best_entry is not None:
        _nt, _t_title, t_url, a_url, _na, t_dur, cov = best_entry[1]
        _cache_track_meta(t_url, t_dur, cov, a_url)
        return t_url
    return ""


def _get_artist_top_tracks_cached(sp_id: str) -> list[tuple[str, str, str]]:
    """Fetch and cache an artist embed's top-10 tracks."""
    with _ARTIST_TOP_CACHE_LOCK:
        cached = _ARTIST_TOP_CACHE.get(sp_id)
        if cached is not None:
            return cached
    rows: list[tuple[str, str, str]] = []
    try:
        col = _parse_embed_entity("artist", sp_id)
        for tr in col.tracks:
            rows.append((_norm_compare(tr.title), tr.title, tr.track_url))
    except Exception:
        return rows
    if rows:
        with _ARTIST_TOP_CACHE_LOCK:
            if len(_ARTIST_TOP_CACHE) >= _ARTIST_TOP_CACHE_MAX:
                oldest = next(iter(_ARTIST_TOP_CACHE))
                _ARTIST_TOP_CACHE.pop(oldest, None)
            _ARTIST_TOP_CACHE[sp_id] = rows
    return rows


def _remember_artist_id(norm_target: str, sp_id: str) -> None:
    if not norm_target or not sp_id:
        return
    with _ARTIST_ID_CACHE_LOCK:
        if len(_ARTIST_ID_CACHE) >= _ARTIST_ID_CACHE_MAX:
            oldest = next(iter(_ARTIST_ID_CACHE))
            _ARTIST_ID_CACHE.pop(oldest, None)
        _ARTIST_ID_CACHE[norm_target] = sp_id


def _cache_track_meta(track_url: str, duration_ms: int, cover_url: str, album_url: str) -> None:
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    if not m:
        return
    tid = m.group(1)
    with _TRACK_META_CACHE_LOCK:
        if len(_TRACK_META_CACHE) >= _TRACK_META_CACHE_MAX:
            oldest = next(iter(_TRACK_META_CACHE))
            _TRACK_META_CACHE.pop(oldest, None)
        _TRACK_META_CACHE[tid] = (int(duration_ms or 0), cover_url or "", album_url or "")
    if album_url:
        with _ALBUM_URL_CACHE_LOCK:
            if len(_ALBUM_URL_CACHE) >= _ALBUM_URL_CACHE_MAX:
                oldest = next(iter(_ALBUM_URL_CACHE))
                _ALBUM_URL_CACHE.pop(oldest, None)
            _ALBUM_URL_CACHE[tid] = album_url


def get_cached_track_meta(track_url: str) -> tuple[int, str, str]:
    """Return cached (duration_ms, cover_url, album_url) for a track URL, or (0, '', '')."""
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    if not m:
        return 0, "", ""
    with _TRACK_META_CACHE_LOCK:
        return _TRACK_META_CACHE.get(m.group(1), (0, "", ""))


def _fetch_album_embed_tracks(
    album_id: str,
) -> list[tuple[str, str, str, str, str, int, str]]:
    """Return track entries from a Spotify album/single embed page."""
    entries: list[tuple[str, str, str, str, str, int, str]] = []
    try:
        resp = requests.get(
            f"https://open.spotify.com/embed/album/{album_id}",
            headers=HEADERS,
            timeout=6,
        )
        if not resp.ok:
            return entries
        data = _extract_next_data(resp.text)
        entity = (
            data.get("props", {})
            .get("pageProps", {})
            .get("state", {})
            .get("data", {})
            .get("entity", {})
        )
        if not isinstance(entity, dict):
            return entries
        album_url = f"https://open.spotify.com/album/{album_id}"
        norm_album = _norm_compare(str(entity.get("name") or ""))
        cover_url = ""
        imgs = (entity.get("visualIdentity") or {}).get("image") or []
        if imgs and isinstance(imgs[0], dict):
            cover_url = str(imgs[0].get("url") or "").strip()
        if not cover_url:
            sources = (entity.get("coverArt") or {}).get("sources") or []
            if sources and isinstance(sources[0], dict):
                cover_url = str(sources[0].get("url") or "").strip()
        for t in entity.get("trackList") or []:
            if not isinstance(t, dict):
                continue
            t_uri = str(t.get("uri") or "")
            t_id = t_uri.split(":")[-1] if ":" in t_uri else ""
            if not re.fullmatch(r"[A-Za-z0-9]{22}", t_id):
                continue
            t_title = _clean_text(str(t.get("title") or ""))
            if not t_title:
                continue
            t_dur = int(t.get("duration") or 0)
            t_url = f"https://open.spotify.com/track/{t_id}"
            entries.append(
                (_norm_compare(t_title), t_title, t_url, album_url, norm_album, t_dur, cover_url)
            )
    except Exception:
        return entries
    return entries


def _get_artist_catalog_tracks(
    artist_id: str,
) -> list[tuple[str, str, str, str, str, int, str]]:
    """Fetch and cache all tracks across an artist's Spotify SSR album/single releases."""
    with _ARTIST_CATALOG_CACHE_LOCK:
        cached = _ARTIST_CATALOG_CACHE.get(artist_id)
        if cached is not None:
            return cached

    album_ids: list[str] = []
    try:
        resp = requests.get(
            f"https://open.spotify.com/artist/{artist_id}",
            headers=APP_API_HEADERS,
            timeout=6,
        )
        if resp.ok:
            seen: set[str] = set()
            for am in re.finditer(r"(?:spotify:album:|/album/)([A-Za-z0-9]{22})", resp.text):
                aid = am.group(1)
                if aid not in seen:
                    seen.add(aid)
                    album_ids.append(aid)
    except Exception:
        album_ids = []

    catalog: list[tuple[str, str, str, str, str, int, str]] = []
    if album_ids:
        # Cap at 40 releases so massive discographies stay fast
        batch = album_ids[:40]
        with ThreadPoolExecutor(max_workers=8) as ex:
            for chunk in ex.map(_fetch_album_embed_tracks, batch):
                catalog.extend(chunk)

    if catalog:
        with _ARTIST_CATALOG_CACHE_LOCK:
            if len(_ARTIST_CATALOG_CACHE) >= _ARTIST_CATALOG_CACHE_MAX:
                oldest = next(iter(_ARTIST_CATALOG_CACHE))
                _ARTIST_CATALOG_CACHE.pop(oldest, None)
            _ARTIST_CATALOG_CACHE[artist_id] = catalog
    return catalog

_MUSIC_DESC_WORDS = (
    "singer",
    "rapper",
    "songwriter",
    "musician",
    "band",
    "producer",
    "record producer",
    "guitarist",
    "vocalist",
    "composer",
    "dj",
    "hip hop",
    "hip-hop",
    "pop",
    "rock",
    "r&b",
    "indie",
    "electronic",
    "country",
    "jazz",
    "musical",
    "duo",
    "trio",
    "group",
    "boy band",
    "girl group",
    "recording artist",
    "pianist",
    "drummer",
    "bassist",
    "violinist",
    "k-pop",
    "j-pop",
)

_ITUNES_NS = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


@dataclass
class SpotifyTrack:
    title: str
    artist: str
    album: str = ""
    duration_ms: int = 0
    cover_url: str = ""
    track_url: str = ""
    artist_urls: dict[str, str] = field(default_factory=dict)
    audio_url: str = ""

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


def _norm_compare(raw: str) -> str:
    s = _clean_text(raw).lower()
    s = re.sub(r"\s*\((?:feat|ft|with)\.?\s+[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s*\[(?:feat|ft|with)\.?\s+[^\]]*\]", "", s, flags=re.I)
    s = re.sub(r"[^\w]+", " ", s).strip()
    return s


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


def _fetch_oembed_meta(spotify_url: str) -> tuple[str, str]:
    """Return (title, thumbnail_url) from Spotify oEmbed."""
    try:
        resp = requests.get(
            f"https://open.spotify.com/oembed?url={quote(spotify_url, safe='')}",
            headers=HEADERS,
            timeout=10,
        )
        if not resp.ok:
            return "", ""
        data = resp.json()
        title = _clean_text(data.get("title") or "")
        thumb = str(data.get("thumbnail_url") or "").strip()
        return title, thumb
    except Exception:
        return "", ""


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
    if not cover_url and entity.get("relatedEntityCoverArt"):
        rel_art = entity["relatedEntityCoverArt"]
        if isinstance(rel_art, list) and rel_art:
            cover_url = rel_art[0].get("url", "")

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
        elif kind == "artist" and title and title not in t_artist_urls:
            t_artist_urls[title] = f"https://open.spotify.com/artist/{item_id}"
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

    if kind == "episode":
        show_name = subtitle or "Spotify Podcast"
        tracks.append(
            SpotifyTrack(
                title=title,
                artist=show_name,
                album=show_name,
                duration_ms=int(entity.get("duration", 0) or 0),
                cover_url=cover_url,
                track_url=f"https://open.spotify.com/episode/{item_id}",
            )
        )
        return SpotifyCollection(
            kind="episode",
            title=title,
            subtitle=show_name,
            cover_url=cover_url,
            tracks=tracks,
            source_url=f"https://open.spotify.com/episode/{item_id}",
        )

    if kind == "show":
        # Spotify's show embed returns the latest episode as entity when type == "episode".
        ent_type = str(entity.get("type") or "").lower()
        show_title = subtitle if (ent_type == "episode" and subtitle) else title
        latest_ep_title = title if ent_type == "episode" else ""
        if latest_ep_title:
            tracks.append(
                SpotifyTrack(
                    title=latest_ep_title,
                    artist=show_title,
                    album=show_title,
                    duration_ms=int(entity.get("duration", 0) or 0),
                    cover_url=cover_url,
                    track_url=f"https://open.spotify.com/show/{item_id}",
                )
            )
        return SpotifyCollection(
            kind="show",
            title=show_title,
            subtitle=subtitle or "Podcast",
            cover_url=cover_url,
            tracks=tracks,
            source_url=f"https://open.spotify.com/show/{item_id}",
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


def _expand_artist_tracks_via_itunes(
    artist_name: str,
    artist_url: str,
    cover_url: str,
    known_track_titles: set[str],
) -> list[SpotifyTrack]:
    """Fetch an artist's broader discography from the public iTunes Search/Lookup API."""
    if not artist_name:
        return []
    norm_artist = _norm_compare(artist_name)
    if not norm_artist:
        return []

    candidate_ids: list[tuple[int, int, str]] = []  # (score, itunes_artist_id, name)
    try:
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": artist_name, "entity": "musicArtist", "limit": "8"},
            headers=APP_API_HEADERS,
            timeout=10,
        )
        if not resp.ok:
            return []
        results = resp.json().get("results") or []
    except Exception:
        return []

    for a in results:
        if not isinstance(a, dict):
            continue
        aid = a.get("artistId")
        aname = _clean_text(a.get("artistName") or "")
        if not aid or not aname:
            continue
        na = _norm_compare(aname)
        score = 0
        if na == norm_artist:
            score += 20
        elif norm_artist in na or na in norm_artist:
            score += 8
        else:
            continue
        candidate_ids.append((score, int(aid), aname))

    if not candidate_ids:
        return []

    candidate_ids.sort(key=lambda x: -x[0])

    best_songs: list[dict] = []
    best_overlap = -1
    best_total = -1

    # Check top matching artists and pick the one whose songs overlap with Spotify's top tracks
    for _base_score, aid, _aname in candidate_ids[:5]:
        try:
            lu = requests.get(
                "https://itunes.apple.com/lookup",
                params={"id": str(aid), "entity": "song", "limit": "200"},
                headers=APP_API_HEADERS,
                timeout=12,
            )
            if not lu.ok:
                continue
            rows = [
                r
                for r in (lu.json().get("results") or [])
                if isinstance(r, dict)
                and r.get("wrapperType") == "track"
                and r.get("kind") == "song"
            ]
        except Exception:
            continue
        if not rows:
            continue

        row_titles = {_norm_compare(r.get("trackName") or "") for r in rows}
        row_titles.discard("")
        overlap = len(known_track_titles & row_titles) if known_track_titles else 0

        if overlap > best_overlap or (overlap == best_overlap and len(rows) > best_total):
            best_overlap = overlap
            best_total = len(rows)
            best_songs = rows
        if overlap >= min(3, max(1, len(known_track_titles))):
            break

    if not best_songs:
        return []
    # If Spotify gave us known top tracks and there is zero overlap across candidates, don't mix a wrong artist
    if known_track_titles and best_overlap == 0 and len(candidate_ids) > 1:
        return []

    out: list[SpotifyTrack] = []
    artist_urls = {artist_name: artist_url} if artist_url else {}
    for r in best_songs:
        t_title = _clean_text(r.get("trackName") or "")
        t_artist = _clean_text(r.get("artistName") or artist_name)
        if not t_title:
            continue
        # Skip unrelated artists that appear in search results
        na = _norm_compare(t_artist)
        if norm_artist not in na and na not in norm_artist:
            continue
        t_album = _clean_text(r.get("collectionName") or "")
        t_dur = int(r.get("trackTimeMillis") or 0)
        art = str(r.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
        out.append(
            SpotifyTrack(
                title=t_title,
                artist=t_artist,
                album=t_album,
                duration_ms=t_dur,
                cover_url=art or cover_url,
                track_url="",
                artist_urls=dict(artist_urls),
            )
        )
    return out


def _resolve_artist_full_catalog(artist_id: str) -> SpotifyCollection:
    """Resolve artist name and all discoverable songs from Spotify embed + iTunes discography."""
    artist_url = f"https://open.spotify.com/artist/{artist_id}"
    artist_name = ""
    cover_url = ""
    seen_track_ids: set[str] = set()
    seen_norm_titles: set[str] = set()
    tracks: list[SpotifyTrack] = []

    def _add_track(t: SpotifyTrack, allow_title_dedupe: bool = True) -> None:
        tid = ""
        if t.track_url:
            m = re.search(r"/track/([A-Za-z0-9]+)", t.track_url)
            if m:
                tid = m.group(1)
        if tid and tid in seen_track_ids:
            return
        nt = _norm_compare(t.title)
        if allow_title_dedupe and nt and nt in seen_norm_titles:
            return
        if tid:
            seen_track_ids.add(tid)
        if nt:
            seen_norm_titles.add(nt)
        if artist_name and not t.artist:
            t.artist = artist_name
        if not t.cover_url and cover_url:
            t.cover_url = cover_url
        tracks.append(t)

    # 1. Spotify embed artist page (reliable artist name, cover art, top 10 tracks with Spotify IDs)
    try:
        base_col = _parse_embed_entity("artist", artist_id)
        artist_name = base_col.title
        cover_url = base_col.cover_url
        for t in base_col.tracks:
            _add_track(t, allow_title_dedupe=True)
    except Exception:
        pass

    # 2. oEmbed fallback for artist name / cover art
    if not artist_name or not cover_url:
        oe_title, oe_thumb = _fetch_oembed_meta(artist_url)
        if not artist_name and oe_title:
            artist_name = oe_title
        if not cover_url and oe_thumb:
            cover_url = oe_thumb

    # 3. Public artist HTML page fallback (SSR metadata & any embedded album/track IDs)
    album_ids: list[str] = []
    extra_track_ids: list[str] = []
    try:
        resp = requests.get(artist_url, headers=HEADERS, timeout=12)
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

    # 4. Expand any Spotify album IDs discovered on the page
    for aid in album_ids[:20]:
        try:
            alb_col = _parse_embed_entity("album", aid)
            for t in alb_col.tracks:
                if artist_name:
                    low_art = artist_name.lower()
                    if t.artist and low_art not in t.artist.lower():
                        continue
                _add_track(t, allow_title_dedupe=True)
        except Exception:
            continue

    # 5. Fill any standalone track IDs discovered directly on the page
    for tid in extra_track_ids:
        if tid in seen_track_ids or len(tracks) >= 200:
            continue
        try:
            tr_col = _parse_embed_entity("track", tid)
            for t in tr_col.tracks:
                if artist_name and t.artist and artist_name.lower() not in t.artist.lower():
                    continue
                _add_track(t, allow_title_dedupe=True)
        except Exception:
            continue

    # 6. Expand full discography via iTunes Search/Lookup API (Spotify web HTML is now an SPA shell
    #    with no album/track IDs, so this ensures users see all of the artist's songs to pick from.)
    if artist_name:
        known_titles = {_norm_compare(t.title) for t in tracks if t.title}
        known_titles.discard("")
        itunes_tracks = _expand_artist_tracks_via_itunes(
            artist_name=artist_name,
            artist_url=artist_url,
            cover_url=cover_url,
            known_track_titles=known_titles,
        )
        for t in itunes_tracks:
            _add_track(t, allow_title_dedupe=True)

    if not artist_name:
        artist_name = f"Artist {artist_id[:8]}"

    if not tracks:
        raise ValueError(f"No songs could be discovered for artist: {artist_name}")

    # 7. Persist complete artist song catalog log to disk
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
        subtitle=f"{artist_name} · {len(tracks)} songs",
        cover_url=cover_url,
        tracks=tracks,
        source_url=artist_url,
        catalog_log_path=str(log_path) if log_path else "",
    )


def _parse_itunes_duration_ms(raw: str) -> int:
    s = (raw or "").strip()
    if not s:
        return 0
    if s.isdigit():
        return int(s) * 1000
    parts = [p for p in s.split(":") if p.isdigit()]
    if len(parts) == 3:
        return (int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])) * 1000
    if len(parts) == 2:
        return (int(parts[0]) * 60 + int(parts[1])) * 1000
    return 0


def _find_podcast_rss_feed(show_name: str) -> tuple[str, str, str]:
    """Return (feed_url, matched_show_name, artwork_url) from iTunes Podcast Search API."""
    clean = _clean_text(show_name)
    if not clean:
        return "", "", ""
    try:
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": clean, "entity": "podcast", "limit": "6"},
            headers=APP_API_HEADERS,
            timeout=10,
        )
        if not resp.ok:
            return "", "", ""
        results = resp.json().get("results") or []
    except Exception:
        return "", "", ""

    target = _norm_compare(clean)
    best_score = -1
    best_item: tuple[str, str, str] = ("", "", "")
    for r in results:
        if not isinstance(r, dict):
            continue
        feed = str(r.get("feedUrl") or "").strip()
        if not feed:
            continue
        name = _clean_text(r.get("collectionName") or r.get("trackName") or "")
        cand = _norm_compare(name)
        score = 0
        if cand == target:
            score += 20
        elif target and (target in cand or cand in target):
            score += 10
        else:
            continue
        if score > best_score:
            best_score = score
            art = str(r.get("artworkUrl600") or r.get("artworkUrl100") or "").strip()
            best_item = (feed, name, art)
    return best_item


def _parse_podcast_rss_episodes(
    feed_url: str,
    show_name: str,
    default_cover: str = "",
    max_episodes: int = 250,
) -> list[SpotifyTrack]:
    """Parse podcast episodes and direct audio enclosure URLs from an RSS feed."""
    if not feed_url:
        return []
    try:
        resp = requests.get(feed_url, headers=APP_API_HEADERS, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except Exception:
        return []

    channel = root.find("channel")
    if channel is None:
        return []

    episodes: list[SpotifyTrack] = []
    for item in channel.findall("item"):
        ep_title = _clean_text(item.findtext("title") or "")
        if not ep_title:
            continue
        enc = item.find("enclosure")
        audio_url = str(enc.attrib.get("url") or "").strip() if enc is not None else ""
        if not audio_url:
            continue
        dur_ms = _parse_itunes_duration_ms(item.findtext(f"{_ITUNES_NS}duration") or "")
        ep_img_el = item.find(f"{_ITUNES_NS}image")
        ep_cover = (
            str(ep_img_el.attrib.get("href") or "").strip()
            if ep_img_el is not None
            else ""
        )
        ep_link = _clean_text(item.findtext("link") or "")
        episodes.append(
            SpotifyTrack(
                title=ep_title,
                artist=show_name,
                album=show_name,
                duration_ms=dur_ms,
                cover_url=ep_cover or default_cover,
                track_url=ep_link,
                audio_url=audio_url,
            )
        )
        if len(episodes) >= max_episodes:
            break
    return episodes


def _resolve_spotify_episode(episode_id: str) -> SpotifyCollection:
    """Resolve a single Spotify podcast episode and attach its direct RSS audio URL when available."""
    ep_url = f"https://open.spotify.com/episode/{episode_id}"
    base = _parse_embed_entity("episode", episode_id)
    ep_track = base.tracks[0]
    show_name = base.subtitle or ep_track.artist or "Spotify Podcast"

    feed_url, matched_show, rss_cover = _find_podcast_rss_feed(show_name)
    if feed_url:
        rss_eps = _parse_podcast_rss_episodes(
            feed_url,
            matched_show or show_name,
            default_cover=base.cover_url or rss_cover,
            max_episodes=400,
        )
        target_t = _norm_compare(ep_track.title)
        best_ep: SpotifyTrack | None = None
        best_score = -1
        for cand in rss_eps:
            ct = _norm_compare(cand.title)
            if not ct:
                continue
            score = 0
            if ct == target_t:
                score = 20
            elif target_t and (target_t in ct or ct in target_t):
                score = 10
            if score > best_score:
                best_score = score
                best_ep = cand
                if score == 20:
                    break
        if best_ep and best_ep.audio_url:
            ep_track.audio_url = best_ep.audio_url
            if not ep_track.duration_ms and best_ep.duration_ms:
                ep_track.duration_ms = best_ep.duration_ms
            if not ep_track.cover_url and best_ep.cover_url:
                ep_track.cover_url = best_ep.cover_url

    return SpotifyCollection(
        kind="episode",
        title=base.title,
        subtitle=show_name,
        cover_url=base.cover_url or rss_cover,
        tracks=[ep_track],
        source_url=ep_url,
    )


def _resolve_spotify_show(show_id: str) -> SpotifyCollection:
    """Resolve a Spotify podcast show into downloadable episodes via its RSS feed."""
    show_url = f"https://open.spotify.com/show/{show_id}"
    show_name = ""
    cover_url = ""
    fallback_tracks: list[SpotifyTrack] = []

    try:
        base = _parse_embed_entity("show", show_id)
        show_name = base.title
        cover_url = base.cover_url
        fallback_tracks = list(base.tracks)
    except Exception:
        pass

    # Prefer og:title / oEmbed when Spotify's show embed returned the latest episode's title
    try:
        resp = requests.get(show_url, headers=HEADERS, timeout=10)
        if resp.ok:
            og_title = re.search(r'<meta property="og:title" content="([^"]+)"', resp.text)
            if og_title:
                parsed_name = _clean_text(og_title.group(1))
                if parsed_name:
                    show_name = parsed_name
            if not cover_url:
                og_img = re.search(r'<meta property="og:image" content="([^"]+)"', resp.text)
                if og_img:
                    cover_url = og_img.group(1)
    except Exception:
        pass

    if not show_name:
        oe_title, oe_thumb = _fetch_oembed_meta(show_url)
        if oe_title:
            show_name = oe_title
        if not cover_url and oe_thumb:
            cover_url = oe_thumb

    episodes: list[SpotifyTrack] = []
    if show_name:
        feed_url, matched_show, rss_cover = _find_podcast_rss_feed(show_name)
        if feed_url:
            episodes = _parse_podcast_rss_episodes(
                feed_url,
                matched_show or show_name,
                default_cover=cover_url or rss_cover,
                max_episodes=250,
            )
            if not cover_url and rss_cover:
                cover_url = rss_cover

    tracks = episodes if episodes else fallback_tracks
    if not tracks:
        raise ValueError(f"No episodes could be found for Spotify podcast: {show_name or show_id}")

    return SpotifyCollection(
        kind="show",
        title=show_name or f"Podcast {show_id[:8]}",
        subtitle=f"Podcast · {len(tracks)} episodes",
        cover_url=cover_url,
        tracks=tracks,
        source_url=show_url,
    )


def resolve_spotify_url(url: str) -> SpotifyCollection:
    """Resolve a Spotify track, album, playlist, artist, episode, or show URL."""
    clean_url = url.strip()
    match = SPOTIFY_URL_RE.search(clean_url)
    if not match:
        parsed = urlparse(clean_url)
        raise ValueError(f"Unsupported Spotify URL: {parsed.path}")
    kind, item_id = match.group(1).lower(), match.group(2)
    if kind == "artist":
        return _resolve_artist_full_catalog(item_id)
    if kind == "episode":
        return _resolve_spotify_episode(item_id)
    if kind == "show":
        return _resolve_spotify_show(item_id)
    return _parse_embed_entity(kind, item_id)


def _resolve_artist_id_via_wikidata(
    artist_name: str,
    track_hint: str = "",
    album_hint: str = "",
) -> tuple[str, str]:
    """Resolve a Spotify artist ID via Wikidata P1902, disambiguated against track_hint.

    Returns (spotify_artist_id, matched_track_url).
    """
    clean_name = _clean_text(artist_name)
    if not clean_name:
        return "", ""
    norm_target = _norm_compare(clean_name)
    norm_track = _norm_compare(track_hint)
    norm_album = _norm_compare(album_hint)

    # Fast path: reuse previously resolved Spotify artist ID (skips Wikidata completely)
    with _ARTIST_ID_CACHE_LOCK:
        cached_sp_id = _ARTIST_ID_CACHE.get(norm_target, "")
    if cached_sp_id:
        if not norm_track:
            return cached_sp_id, ""
        # Check cached catalog first (also fills album_url, cover_url, duration_ms)
        with _ARTIST_CATALOG_CACHE_LOCK:
            cached_cat = _ARTIST_CATALOG_CACHE.get(cached_sp_id)
        if cached_cat:
            t_url = _match_track_in_catalog(cached_sp_id, cached_cat, norm_track, norm_album)
            if t_url:
                return cached_sp_id, t_url
        # Check cached top-10 tracks
        for nt, _tt, t_url in _get_artist_top_tracks_cached(cached_sp_id):
            if nt == norm_track or (
                len(norm_track) >= 3 and (norm_track in nt or nt in norm_track)
            ):
                return cached_sp_id, t_url
        # Scan cached/uncached full catalog for the known artist before hitting Wikidata again
        catalog = _get_artist_catalog_tracks(cached_sp_id)
        t_url = _match_track_in_catalog(cached_sp_id, catalog, norm_track, norm_album)
        if t_url:
            return cached_sp_id, t_url

    try:
        search_resp = requests.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbsearchentities",
                "search": clean_name,
                "language": "en",
                "format": "json",
                "limit": "8",
            },
            headers=APP_API_HEADERS,
            timeout=6,
        )
        if not search_resp.ok:
            return "", ""
        search_items = [
            item
            for item in (search_resp.json().get("search") or [])
            if isinstance(item, dict) and item.get("id")
        ]
        ids = [item["id"] for item in search_items]
        search_labels = {
            item["id"]: _clean_text(item.get("label") or "")
            for item in search_items
        }
        if not ids:
            return "", ""

        ent_resp = requests.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbgetentities",
                "ids": "|".join(ids),
                "props": "claims|labels|descriptions|sitelinks",
                "languages": "en|mul",
                "format": "json",
            },
            headers=APP_API_HEADERS,
            timeout=6,
        )
        if not ent_resp.ok:
            return "", ""
        entities = ent_resp.json().get("entities") or {}
    except Exception:
        return "", ""

    candidates: list[tuple[float, str, str]] = []  # (score, spotify_artist_id, desc)
    for eid in ids:
        ent = entities.get(eid)
        if not isinstance(ent, dict):
            continue
        p1902 = ent.get("claims", {}).get("P1902") or []
        if not p1902:
            continue
        try:
            sp_id = str(p1902[0]["mainsnak"]["datavalue"]["value"]).strip()
        except Exception:
            continue
        if not re.fullmatch(r"[A-Za-z0-9]{22}", sp_id):
            continue

        labels = ent.get("labels") or {}
        label = _clean_text(
            (labels.get("en") or {}).get("value")
            or (labels.get("mul") or {}).get("value")
            or search_labels.get(eid, "")
        )
        desc = _clean_text(ent.get("descriptions", {}).get("en", {}).get("value") or "")
        low_desc = desc.lower()
        norm_label = _norm_compare(label)

        score = 0
        if norm_label == norm_target:
            score += 20
        elif norm_label and (norm_target in norm_label or norm_label in norm_target):
            score += 8
        elif not norm_label:
            # Some valid Wikidata entries lack an en label but have a strong en description
            score += 12

        if any(w in low_desc for w in _MUSIC_DESC_WORDS):
            score += 10
        # Slight preference for living/modern artists when disambiguating same-name musicians
        if re.search(r"\(\d{4}[–-]\d{4}\)", desc):
            score -= 4
        elif re.search(r"\(born\s+(?:19[7-9]\d|20\d{2})\)", low_desc):
            score += 3

        sitelink_count = len(ent.get("sitelinks") or {})
        candidates.append((score + min(sitelink_count, 100) * 0.01, sp_id, desc))

    if not candidates:
        return "", ""

    # Deduplicate by Spotify artist ID keeping highest score
    best_by_id: dict[str, tuple[float, str]] = {}
    for score, sp_id, desc in candidates:
        if sp_id not in best_by_id or score > best_by_id[sp_id][0]:
            best_by_id[sp_id] = (score, desc)
    ordered = sorted(
        ((sc, sid, dsc) for sid, (sc, dsc) in best_by_id.items()),
        key=lambda x: -x[0],
    )

    # If we have a currently playing track title, check top candidates' embed top-10 in parallel
    if norm_track:
        top_ids = [sp_id for _score, sp_id, _desc in ordered[:3]]
        with ThreadPoolExecutor(max_workers=len(top_ids)) as ex:
            top_results = list(ex.map(_get_artist_top_tracks_cached, top_ids))
        for sp_id, rows in zip(top_ids, top_results):
            for nt, _tt, t_url in rows:
                if nt == norm_track or (
                    len(norm_track) >= 3 and (norm_track in nt or nt in norm_track)
                ):
                    _remember_artist_id(norm_target, sp_id)
                    return sp_id, t_url

        # Not in top 10 — scan the artist's full SSR album/single catalog (cached per artist)
        for _score, sp_id, _desc in ordered[:2]:
            catalog = _get_artist_catalog_tracks(sp_id)
            t_url = _match_track_in_catalog(sp_id, catalog, norm_track, norm_album)
            if t_url:
                _remember_artist_id(norm_target, sp_id)
                return sp_id, t_url

    # Otherwise, return the highest-scoring candidate if it clearly matches the name
    top_score, top_id, _top_desc = ordered[0]
    if top_score >= 12:
        _remember_artist_id(norm_target, top_id)
        return top_id, ""
    return "", ""


def resolve_artist_profile_url(artist_name: str, track_hint: str = "") -> str:
    """Resolve an artist name (with optional playing track hint) to a Spotify artist profile URL."""
    clean_name = _clean_text(artist_name)
    if not clean_name or clean_name.lower() in ("spotify", "not playing", "paused"):
        return ""
    cache_key = (clean_name.lower(), _norm_compare(track_hint))
    with _ARTIST_URL_CACHE_LOCK:
        if cache_key in _ARTIST_URL_CACHE:
            return _ARTIST_URL_CACHE[cache_key]

    result_url = ""
    sp_id, _ = _resolve_artist_id_via_wikidata(clean_name, track_hint=track_hint)
    if sp_id:
        result_url = f"https://open.spotify.com/artist/{sp_id}"

    # Fast fallback: try Spotify search HTML in case SSR links are returned
    if not result_url:
        try:
            resp = requests.get(
                f"https://open.spotify.com/search/{quote(clean_name)}",
                headers=HEADERS,
                timeout=5,
            )
            if resp.ok:
                m = re.search(r"(?:spotify:artist:|/artist/)([A-Za-z0-9]{22})", resp.text)
                if m:
                    result_url = f"https://open.spotify.com/artist/{m.group(1)}"
        except Exception:
            pass

    if result_url:
        with _ARTIST_URL_CACHE_LOCK:
            if len(_ARTIST_URL_CACHE) >= _ARTIST_URL_CACHE_MAX:
                oldest = next(iter(_ARTIST_URL_CACHE))
                _ARTIST_URL_CACHE.pop(oldest, None)
            _ARTIST_URL_CACHE[cache_key] = result_url
    return result_url


def resolve_artist_credits(
    title: str, artist_hint: str = "", album_hint: str = ""
) -> tuple[tuple[str, ...], dict[str, str], str]:
    """Fetch full credited artists and each artist's Spotify profile URL for a playing track.

    Returns (artists_tuple, {artist_name: 'https://open.spotify.com/artist/<id>'}, track_url).
    """
    t = (title or "").strip()
    a = (artist_hint or "").strip()
    alb = (album_hint or "").strip()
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

    # Resolve each credited artist's real Spotify artist ID via Wikidata P1902
    # and verify against the artist's embed top-10 or full SSR album catalog.
    if a and not urls_out:
        split_names = [
            p.strip()
            for p in re.split(r"\s*,\s*|\s+&\s+|\s+feat\.?\s+|\s+ft\.?\s+", a, flags=re.I)
            if p.strip()
        ]
        if split_names:
            artists_out = tuple(split_names)
            for name in split_names[:4]:
                sp_id, matched_turl = _resolve_artist_id_via_wikidata(
                    name, track_hint=t, album_hint=alb
                )
                if sp_id:
                    urls_out[name] = f"https://open.spotify.com/artist/{sp_id}"
                if matched_turl and not track_url:
                    track_url = matched_turl

    result = (artists_out, urls_out, track_url)
    if urls_out or track_url:
        with _CREDITS_CACHE_LOCK:
            if len(_CREDITS_CACHE) >= _CREDITS_CACHE_MAX:
                oldest = next(iter(_CREDITS_CACHE))
                _CREDITS_CACHE.pop(oldest, None)
            _CREDITS_CACHE[cache_key] = result
    return result


def resolve_track_album_url(track_url: str) -> str:
    """Resolve a Spotify track URL/URI to its Single/Album page URL via the music:album meta tag."""
    m = re.search(r"(?:spotify:track:|/track/)([A-Za-z0-9]{22})", (track_url or "").strip())
    if not m:
        return ""
    tid = m.group(1)

    with _ALBUM_URL_CACHE_LOCK:
        cached = _ALBUM_URL_CACHE.get(tid)
        if cached:
            return cached

    album_url = ""
    try:
        resp = requests.get(
            f"https://open.spotify.com/track/{tid}",
            headers=APP_API_HEADERS,
            timeout=6,
        )
        if resp.ok:
            am = re.search(
                r'<meta[^>]+name=["\']music:album["\'][^>]+content=["\']https?://open\.spotify\.com/album/([A-Za-z0-9]{22})["\']',
                resp.text,
                re.I,
            )
            if not am:
                am = re.search(
                    r'<meta[^>]+content=["\']https?://open\.spotify\.com/album/([A-Za-z0-9]{22})["\'][^>]+name=["\']music:album["\']',
                    resp.text,
                    re.I,
                )
            if am:
                album_url = f"https://open.spotify.com/album/{am.group(1)}"
    except Exception:
        album_url = ""

    if album_url:
        with _ALBUM_URL_CACHE_LOCK:
            if len(_ALBUM_URL_CACHE) >= _ALBUM_URL_CACHE_MAX:
                oldest = next(iter(_ALBUM_URL_CACHE))
                _ALBUM_URL_CACHE.pop(oldest, None)
            _ALBUM_URL_CACHE[tid] = album_url
    return album_url
