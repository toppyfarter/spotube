from __future__ import annotations

import base64
import hashlib
import html
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

try:
    import requests
except ImportError:
    requests = None

try:
    import keyring
except ImportError:
    keyring = None


SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"

DEFAULT_REDIRECT_PORT = 43819
DEFAULT_REDIRECT_URI = f"http://127.0.0.1:{DEFAULT_REDIRECT_PORT}/callback"
DEFAULT_SCOPES = " ".join(
    (
        "user-read-currently-playing",
        "user-read-playback-state",
        "user-modify-playback-state",
        "user-library-read",
        "user-library-modify",
        "playlist-read-private",
        "playlist-read-collaborative",
    )
)

KEYRING_SERVICE = "SpotubeTaskbarWidget"
KEYRING_USERNAME = "spotify_oauth_tokens"
TOKEN_REFRESH_BUFFER_SEC = 60

def generate_code_verifier(byte_count: int = 48) -> str:
    raw = secrets.token_bytes(max(32, min(96, int(byte_count))))
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def derive_code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def generate_state_token(byte_count: int = 24) -> str:
    raw = secrets.token_bytes(max(16, int(byte_count)))
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@dataclass
class OAuthTokens:
    access_token: str
    refresh_token: str | None = None
    expires_in: int = 3600
    obtained_at: int = 0
    scope: str = ""

    def is_expired(self, now: float | None = None, buffer_sec: int = TOKEN_REFRESH_BUFFER_SEC) -> bool:
        ts = time.time() if now is None else float(now)
        return ts >= (self.obtained_at + max(0, int(self.expires_in)) - max(0, int(buffer_sec)))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OAuthTokens | None":
        if not isinstance(data, dict):
            return None
        access = str(data.get("access_token") or "").strip()
        if not access:
            return None
        try:
            expires_in = int(data.get("expires_in", 3600))
        except (TypeError, ValueError):
            expires_in = 3600
        try:
            obtained_at = int(data.get("obtained_at", 0))
        except (TypeError, ValueError):
            obtained_at = 0
        refresh = data.get("refresh_token")
        return cls(
            access_token=access,
            refresh_token=str(refresh) if refresh else None,
            expires_in=max(0, expires_in),
            obtained_at=obtained_at,
            scope=str(data.get("scope") or ""),
        )


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    scopes: str,
    state: str,
    code_challenge: str,
) -> str:
    params = {
        "response_type": "code",
        "client_id": client_id.strip(),
        "scope": scopes.strip(),
        "redirect_uri": redirect_uri.strip(),
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": code_challenge,
    }
    return f"{SPOTIFY_AUTH_URL}?{urllib.parse.urlencode(params)}"

class TokenStore:
    """Stores Spotify OAuth tokens in the OS keyring when available, with JSON fallback."""

    def __init__(self, fallback_path: Path | str | None = None) -> None:
        if fallback_path is None:
            try:
                from core.config import get_data_dir

                fallback_path = get_data_dir() / "spotify_widget_tokens.json"
            except Exception:
                fallback_path = Path.home() / ".spotube" / "spotify_widget_tokens.json"
        self.fallback_path = Path(fallback_path)

    def load(self) -> OAuthTokens | None:
        if keyring is not None:
            try:
                raw = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
                if raw:
                    tok = OAuthTokens.from_dict(json.loads(raw))
                    if tok is not None:
                        return tok
            except Exception:
                pass
        if self.fallback_path.is_file():
            try:
                raw_text = self.fallback_path.read_text(encoding="utf-8")
                tok = OAuthTokens.from_dict(json.loads(raw_text))
                if tok is not None:
                    if keyring is not None:
                        try:
                            keyring.set_password(
                                KEYRING_SERVICE,
                                KEYRING_USERNAME,
                                json.dumps(tok.to_dict()),
                            )
                            self.fallback_path.unlink(missing_ok=True)
                        except Exception:
                            pass
                    return tok
            except Exception:
                return None
        return None

    def save(self, tokens: OAuthTokens) -> None:
        payload = json.dumps(tokens.to_dict())
        if keyring is not None:
            try:
                keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, payload)
                self.fallback_path.unlink(missing_ok=True)
                return
            except Exception:
                pass
        try:
            self.fallback_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.fallback_path.with_suffix(".tmp")
            tmp.write_text(payload, encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.fallback_path)
        except Exception:
            pass

    def clear(self) -> None:
        if keyring is not None:
            try:
                keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
            except Exception:
                pass
        try:
            self.fallback_path.unlink(missing_ok=True)
        except OSError:
            pass

@dataclass(frozen=True)
class ApiResult:
    status: int
    data: Any = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and 200 <= self.status < 300


class SpotifyWebApiClient:

    def __init__(
        self,
        client_id: str = "",
        *,
        redirect_port: int = DEFAULT_REDIRECT_PORT,
        scopes: str = DEFAULT_SCOPES,
        token_store: TokenStore | None = None,
    ) -> None:
        self._client_id = (client_id or os.environ.get("SPOTIFY_CLIENT_ID") or "").strip()
        self._redirect_port = int(redirect_port)
        self._redirect_uri = f"http://127.0.0.1:{self._redirect_port}/callback"
        self._scopes = scopes
        self._store = token_store or TokenStore()
        self._lock = threading.RLock()
        self._tokens: OAuthTokens | None = self._store.load()
        self._session = requests.Session() if requests is not None else None
        self._market: str | None = None
        self._auth_cancel = threading.Event()

    def set_client_id(self, client_id: str) -> None:
        with self._lock:
            self._client_id = (client_id or os.environ.get("SPOTIFY_CLIENT_ID") or "").strip()

    @property
    def client_id(self) -> str:
        with self._lock:
            return self._client_id

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id) and requests is not None

    @property
    def is_authenticated(self) -> bool:
        with self._lock:
            return self._tokens is not None and bool(self._tokens.access_token)

    def logout(self) -> None:
        with self._lock:
            self._tokens = None
            self._market = None
        self._store.clear()

    def cancel_authorize(self) -> None:
        self._auth_cancel.set()

    def authorize(
        self,
        *,
        timeout_sec: float = 150.0,
        open_browser: Callable[[str], Any] | None = None,
    ) -> ApiResult:
        """Open system browser for Spotify PKCE authorization and exchange code."""
        if not self.client_id:
            return ApiResult(0, error="No Spotify Client ID configured. Set it in Settings or SPOTIFY_CLIENT_ID.")
        if self._session is None:
            return ApiResult(0, error="The 'requests' package is required for Spotify Web API.")

        self._auth_cancel.clear()
        verifier = generate_code_verifier()
        challenge = derive_code_challenge(verifier)
        expected_state = generate_state_token()
        auth_url = build_authorize_url(
            client_id=self.client_id,
            redirect_uri=self._redirect_uri,
            scopes=self._scopes,
            state=expected_state,
            code_challenge=challenge,
        )

        result_box: dict[str, str] = {}
        received = threading.Event()

        class _CallbackHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: Any) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                state = (qs.get("state") or [""])[0]
                code = (qs.get("code") or [""])[0]
                err = (qs.get("error") or [""])[0]
                if err:
                    result_box["error"] = err
                    msg = f"Authorization failed: {html.escape(err)}. You may close this tab."
                    status_code = 400
                elif not secrets.compare_digest(state, expected_state):
                    result_box["error"] = "state_mismatch"
                    msg = "Invalid OAuth state. Please try connecting again."
                    status_code = 400
                elif not code:
                    result_box["error"] = "missing_code"
                    msg = "Missing authorization code. You may close this tab."
                    status_code = 400
                else:
                    result_box["code"] = code
                    msg = "Spotify connected to Spotube Taskbar Widget. You may close this tab."
                    status_code = 200
                body = (
                    "<!doctype html><html><body style='font-family:Segoe UI,sans-serif;"
                    "background:#121212;color:#fff;display:flex;align-items:center;"
                    "justify-content:center;height:100vh;margin:0'>"
                    f"<div style='padding:24px 32px;border-radius:12px;background:#1e1e1e;"
                    f"border:1px solid #333;text-align:center'><h2>Spotube</h2><p>{msg}</p>"
                    "</div></body></html>"
                ).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                received.set()

        try:
            server = http.server.HTTPServer(("127.0.0.1", self._redirect_port), _CallbackHandler)
            server.timeout = 0.5
        except OSError as exc:
            return ApiResult(0, error=f"Could not bind loopback port {self._redirect_port}: {exc}")

        def _serve() -> None:
            deadline = time.monotonic() + max(10.0, float(timeout_sec))
            while not received.is_set() and not self._auth_cancel.is_set() and time.monotonic() < deadline:
                server.handle_request()
            server.server_close()

        thread = threading.Thread(target=_serve, name="SpotifyOAuthCallback", daemon=True)
        thread.start()

        launcher = open_browser or webbrowser.open
        try:
            launcher(auth_url)
        except Exception as exc:
            self._auth_cancel.set()
            return ApiResult(0, error=f"Could not open browser: {exc}")

        deadline = time.monotonic() + max(10.0, float(timeout_sec))
        while not received.is_set() and not self._auth_cancel.is_set() and time.monotonic() < deadline:
            received.wait(0.25)

        if self._auth_cancel.is_set():
            return ApiResult(0, error="Authorization cancelled.")
        if "error" in result_box:
            return ApiResult(400, error=f"Spotify authorization error: {result_box['error']}")
        code = result_box.get("code")
        if not code:
            return ApiResult(408, error="Authorization timed out.")

        try:
            res = self._session.post(
                SPOTIFY_TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._redirect_uri,
                    "code_verifier": verifier,
                },
                timeout=12,
            )
            if res.status_code != 200:
                return ApiResult(res.status_code, error=f"Token exchange failed ({res.status_code}).")
            payload = res.json()
            tokens = OAuthTokens(
                access_token=str(payload["access_token"]),
                refresh_token=payload.get("refresh_token"),
                expires_in=int(payload.get("expires_in", 3600)),
                obtained_at=int(time.time()),
                scope=str(payload.get("scope") or self._scopes),
            )
            with self._lock:
                self._tokens = tokens
                self._market = None
            self._store.save(tokens)
            return ApiResult(200, data={"connected": True})
        except Exception as exc:
            return ApiResult(0, error=str(exc))

    def _get_valid_access_token(self) -> tuple[str | None, str]:
        with self._lock:
            tok = self._tokens
            if tok is None:
                return (None, "Not connected to Spotify.")
            if not tok.is_expired():
                return (tok.access_token, "")
            if not tok.refresh_token or not self._client_id or self._session is None:
                return (tok.access_token, "")
            refresh_token = tok.refresh_token
            client_id = self._client_id

        try:
            res = self._session.post(
                SPOTIFY_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": client_id,
                },
                timeout=10,
            )
        except Exception:
            with self._lock:
                return (self._tokens.access_token if self._tokens else None, "")

        if res.status_code in (400, 401):
            self.logout()
            return (None, "Spotify session expired. Please reconnect.")
        if res.status_code != 200:
            with self._lock:
                return (self._tokens.access_token if self._tokens else None, "")

        try:
            data = res.json()
            new_tok = OAuthTokens(
                access_token=str(data["access_token"]),
                refresh_token=data.get("refresh_token") or refresh_token,
                expires_in=int(data.get("expires_in", 3600)),
                obtained_at=int(time.time()),
                scope=str(data.get("scope") or tok.scope),
            )
        except Exception:
            with self._lock:
                return (self._tokens.access_token if self._tokens else None, "")

        with self._lock:
            self._tokens = new_tok
        self._store.save(new_tok)
        return (new_tok.access_token, "")

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: int = 8,
    ) -> ApiResult:
        if self._session is None:
            return ApiResult(0, error="The 'requests' package is not installed.")
        token, err = self._get_valid_access_token()
        if not token:
            return ApiResult(401, error=err or "Unauthorized")

        url = f"{SPOTIFY_API_BASE}{endpoint}"
        headers = {"Authorization": f"Bearer {token}"}
        method_u = method.upper()
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        elif method_u in ("POST", "PUT", "DELETE"):
            headers["Content-Length"] = "0"

        try:
            res = self._session.request(
                method_u,
                url,
                params=params,
                json=json_body,
                headers=headers,
                timeout=timeout,
            )
        except Exception as exc:
            return ApiResult(0, error=str(exc))

        if res.status_code == 204 or not res.text:
            return ApiResult(res.status_code, data=None)
        if res.status_code == 401:
            return ApiResult(401, error="Spotify authorization expired.")
        if res.status_code == 429:
            return ApiResult(429, error="Rate limited by Spotify API. Try again shortly.")
        try:
            body = res.json()
        except ValueError:
            body = res.text
        if res.status_code >= 400:
            msg = ""
            if isinstance(body, dict):
                e_obj = body.get("error")
                if isinstance(e_obj, dict):
                    msg = str(e_obj.get("message") or "")
                elif e_obj:
                    msg = str(e_obj)
            return ApiResult(res.status_code, data=body, error=msg or f"HTTP {res.status_code}")
        return ApiResult(res.status_code, data=body)

    def get_playback_state(self) -> ApiResult:
        return self.request("GET", "/me/player")

    def get_currently_playing(self) -> ApiResult:
        return self.request("GET", "/me/player/currently-playing")

    def play(
        self,
        *,
        device_id: str | None = None,
        context_uri: str | None = None,
        uris: list[str] | None = None,
        offset_uri: str | None = None,
        position_ms: int | None = None,
    ) -> ApiResult:
        params = {"device_id": device_id} if device_id else None
        body: dict[str, Any] | None = None
        if context_uri or uris or offset_uri or position_ms is not None:
            body = {}
            if context_uri:
                body["context_uri"] = context_uri
            if uris:
                body["uris"] = list(uris)
            if offset_uri:
                body["offset"] = {"uri": offset_uri}
            if position_ms is not None:
                body["position_ms"] = max(0, int(position_ms))
        return self.request("PUT", "/me/player/play", params=params, json_body=body)

    def pause(self, device_id: str | None = None) -> ApiResult:
        params = {"device_id": device_id} if device_id else None
        return self.request("PUT", "/me/player/pause", params=params)

    def next_track(self, device_id: str | None = None) -> ApiResult:
        params = {"device_id": device_id} if device_id else None
        return self.request("POST", "/me/player/next", params=params)

    def prev_track(self, device_id: str | None = None) -> ApiResult:
        params = {"device_id": device_id} if device_id else None
        return self.request("POST", "/me/player/previous", params=params)

    def seek(self, position_ms: int, device_id: str | None = None) -> ApiResult:
        params: dict[str, Any] = {"position_ms": max(0, int(position_ms))}
        if device_id:
            params["device_id"] = device_id
        return self.request("PUT", "/me/player/seek", params=params)

    def set_shuffle(self, state: bool, device_id: str | None = None) -> ApiResult:
        params: dict[str, Any] = {"state": "true" if state else "false"}
        if device_id:
            params["device_id"] = device_id
        return self.request("PUT", "/me/player/shuffle", params=params)

    def set_repeat(self, state: str, device_id: str | None = None) -> ApiResult:
        norm = state if state in ("off", "context", "track") else "off"
        params: dict[str, Any] = {"state": norm}
        if device_id:
            params["device_id"] = device_id
        return self.request("PUT", "/me/player/repeat", params=params)

    def is_track_liked(self, track_id: str) -> ApiResult:
        tid = (track_id or "").strip()
        if not tid:
            return ApiResult(400, error="Missing track id")
        res = self.request("GET", "/me/tracks/contains", params={"ids": tid})
        if res.ok and isinstance(res.data, list) and res.data:
            return ApiResult(res.status, data=bool(res.data[0]))
        return res

    def set_track_liked(self, track_id: str, liked: bool) -> ApiResult:
        tid = (track_id or "").strip()
        if not tid:
            return ApiResult(400, error="Missing track id")
        method = "PUT" if liked else "DELETE"
        return self.request(method, "/me/tracks", params={"ids": tid})

    def get_devices(self) -> ApiResult:
        return self.request("GET", "/me/player/devices")

    def transfer_playback(self, device_id: str, play: bool = True) -> ApiResult:
        return self.request(
            "PUT",
            "/me/player",
            json_body={"device_ids": [device_id], "play": bool(play)},
        )

    def get_market(self) -> str:
        if self._market:
            return self._market
        res = self.request("GET", "/me")
        if res.ok and isinstance(res.data, dict):
            country = str(res.data.get("country") or "").strip()
            if country:
                self._market = country
                return country
        return "US"

    def get_playlists(self, limit: int = 30) -> ApiResult:
        return self.request("GET", "/me/playlists", params={"limit": max(1, min(50, int(limit)))})

    def get_playlist_tracks(self, playlist_id: str, limit: int = 40) -> ApiResult:
        return self.request(
            "GET",
            f"/playlists/{playlist_id}/tracks",
            params={"limit": max(1, min(50, int(limit)))},
        )

    def get_saved_tracks(self, limit: int = 40) -> ApiResult:
        return self.request(
            "GET",
            "/me/tracks",
            params={"limit": max(1, min(50, int(limit)))},
        )

    def search_tracks(self, query: str, limit: int = 12) -> ApiResult:
        q = (query or "").strip()
        if not q:
            return ApiResult(200, data={"tracks": {"items": []}})
        return self.request(
            "GET",
            "/search",
            params={
                "q": q,
                "type": "track",
                "limit": max(1, min(25, int(limit))),
                "market": self.get_market(),
            },
        )

    def add_to_queue(self, uri: str, device_id: str | None = None) -> ApiResult:
        params: dict[str, Any] = {"uri": uri}
        if device_id:
            params["device_id"] = device_id
        return self.request("POST", "/me/player/queue", params=params)

    def queue_similar_tracks(
        self,
        artist_id: str,
        exclude_track_id: str = "",
        device_id: str | None = None,
        max_tracks: int = 4,
    ) -> int:
        if not artist_id:
            return 0
        res = self.request(
            "GET",
            f"/artists/{artist_id}/top-tracks",
            params={"market": self.get_market()},
        )
        if not res.ok or not isinstance(res.data, dict):
            return 0
        queued = 0
        for item in res.data.get("tracks") or []:
            if queued >= max_tracks:
                break
            tid = str(item.get("id") or "")
            uri = str(item.get("uri") or "")
            if not uri or (exclude_track_id and tid == exclude_track_id):
                continue
            q_res = self.add_to_queue(uri, device_id=device_id)
            if q_res.ok:
                queued += 1
        return queued
