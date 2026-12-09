from __future__ import annotations

from functools import lru_cache
import logging
from pathlib import Path
from time import time
import re
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from pytubefix import YouTube
from ytmusicapi import YTMusic


BASE_DIR = Path(__file__).resolve().parent
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
SEARCH_FILTERS = {
    "songs": "songs",
    "videos": "videos",
    "albums": "albums",
    "artists": "artists",
    "playlists": "playlists",
    "podcasts": "podcasts",
    "episodes": "episodes",
}
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com", "youtu.be", "www.youtube-nocookie.com"}


class ImageItem(BaseModel):
    quality: str
    url: str


class ArtistSummary(BaseModel):
    id: str | None = None
    name: str


class AlbumSummary(BaseModel):
    id: str | None = None
    name: str | None = None


class SearchItem(BaseModel):
    id: str | None = None
    kind: str
    title: str | None = None
    artists: list[ArtistSummary] = Field(default_factory=list)
    album: AlbumSummary | None = None
    duration: str | None = None
    thumbnails: list[ImageItem] = Field(default_factory=list)
    url: str | None = None
    source: dict[str, Any] = Field(default_factory=dict)


class SearchSection(BaseModel):
    position: int
    results: list[SearchItem]


class GlobalSearchData(BaseModel):
    topQuery: SearchSection
    songs: SearchSection
    albums: SearchSection
    artists: SearchSection
    playlists: SearchSection


class GlobalSearchResponse(BaseModel):
    success: bool
    data: GlobalSearchData


class AudioFormat(BaseModel):
    quality: str
    url: str
    mimeType: str
    expiresInSeconds: int | None = None


class ArtistCredit(BaseModel):
    id: str
    name: str
    role: str
    type: str = "artist"
    image: list[ImageItem] = Field(default_factory=list)
    url: str


class ArtistGroups(BaseModel):
    primary: list[ArtistCredit] = Field(default_factory=list)
    featured: list[ArtistCredit] = Field(default_factory=list)
    all: list[ArtistCredit] = Field(default_factory=list)


class SongAlbum(BaseModel):
    id: str | None = None
    name: str | None = None
    url: str | None = None


class SongRecord(BaseModel):
    id: str
    name: str
    type: str = "song"
    year: str | None = None
    releaseDate: str | None = None
    duration: int | None = None
    label: str | None = None
    explicitContent: bool = False
    playCount: int | None = None
    language: str = ""
    hasLyrics: bool = False
    lyricsId: str | None = None
    url: str
    copyright: str | None = None
    album: SongAlbum
    artists: ArtistGroups
    image: list[ImageItem] = Field(default_factory=list)
    downloadUrl: list[AudioFormat] = Field(default_factory=list)
    playability: dict[str, Any] = Field(default_factory=dict)


class SongLookupResponse(BaseModel):
    success: bool
    data: list[SongRecord]


class StreamResponse(BaseModel):
    success: bool
    id: str
    mimeType: str
    quality: str
    expiresInSeconds: int | None = None
    streamUrl: str

app = FastAPI(
    title="YouTube Music Companion API",
    version="0.2.0",
    description=(
        "A self-hostable JSON API for public YouTube Music search, song metadata, "
        "and on-demand audio-format URL resolution."
    ),
    openapi_tags=[
        {"name": "Search", "description": "Search YouTube Music catalog items."},
        {"name": "Songs", "description": "Retrieve song details and resolve temporary audio URLs."},
    ],
)
logger = logging.getLogger(__name__)


@app.middleware("http")
async def restore_vercel_rewrite_path(request: Request, call_next):
    """Remove the function filename prefix added by the Vercel catch-all rewrite."""
    prefix = "/api/index.py"
    path = request.scope.get("path", "")
    if path == prefix or path.startswith(prefix + "/"):
        restored_path = path[len(prefix):] or "/"
        request.scope["path"] = restored_path
        raw_path = request.scope.get("raw_path", b"")
        raw_prefix = prefix.encode("ascii")
        if raw_path.startswith(raw_prefix):
            request.scope["raw_path"] = raw_path[len(raw_prefix):] or b"/"
    return await call_next(request)


@lru_cache(maxsize=1)
def music_client() -> YTMusic:
    """Create one unauthenticated client per warm serverless instance."""
    return YTMusic()


def upstream_call(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except Exception as exc:  # upstream errors vary across ytmusicapi releases
        raise HTTPException(
            status_code=502,
            detail={"code": "upstream_error", "message": "YouTube Music request failed."},
        ) from exc


def normalized_result(item: dict[str, Any]) -> dict[str, Any]:
    artists = item.get("artists") or []
    album = item.get("album")
    return {
        "id": item.get("videoId") or item.get("browseId") or item.get("playlistId"),
        "kind": item.get("resultType") or "unknown",
        "title": item.get("title"),
        "artists": [
            {"name": artist.get("name"), "id": artist.get("id")}
            for artist in artists
            if isinstance(artist, dict)
        ],
        "album": ({"name": album.get("name"), "id": album.get("id")} if isinstance(album, dict) else None),
        "duration": item.get("duration"),
        "thumbnails": image_items(item.get("thumbnails")),
        "url": item.get("videoId") and f"https://music.youtube.com/watch?v={item['videoId']}",
        "source": item,
    }


def image_items(thumbnails: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    result = []
    for thumbnail in thumbnails or []:
        url = thumbnail.get("url")
        if not url:
            continue
        width = thumbnail.get("width")
        height = thumbnail.get("height")
        quality = f"{width}x{height}" if width and height else "default"
        result.append({"quality": quality, "url": url})
    return result


def get_video_id(value: str) -> str:
    if VIDEO_ID_RE.fullmatch(value):
        return value
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid YouTube link.") from exc
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in YOUTUBE_HOSTS:
        raise HTTPException(status_code=400, detail="Expected a YouTube or YouTube Music link.")
    query = parse_qs(parsed.query)
    video_id = query.get("v", [None])[0]
    if not video_id and host in {"youtu.be", "www.youtube-nocookie.com"}:
        video_id = parsed.path.strip("/").split("/")[-1]
    if not video_id and parsed.path.startswith(("/embed/", "/shorts/")):
        video_id = parsed.path.strip("/").split("/")[-1]
    if not video_id or not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=400, detail="The link does not contain a valid video ID.")
    return video_id


def stream_expiry_seconds(stream_url: str) -> int | None:
    try:
        expiry = int(parse_qs(urlsplit(stream_url).query).get("expire", [""])[0])
    except (TypeError, ValueError):
        return None
    return max(0, expiry - int(time()))


def audio_formats(video_id: str, playability: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    status = (playability or {}).get("status")
    if status == "LOGIN_REQUIRED":
        raise HTTPException(
            status_code=503,
            detail={
                "code": "youtube_login_required",
                "message": "YouTube requires sign-in for this video; the server could not resolve an audio URL.",
            },
        )
    if status in {"ERROR", "UNPLAYABLE"}:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "youtube_video_unplayable",
                "message": (playability or {}).get("reason") or "YouTube reports that this video cannot be played.",
            },
        )
    try:
        video = YouTube(f"https://www.youtube.com/watch?v={video_id}")
        streams = list(video.streams.filter(only_audio=True))
    except Exception as exc:
        logger.exception("Audio format resolution failed for video %s", video_id)
        message = str(exc).lower()
        if "sign in to confirm" in message or "not a bot" in message:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "youtube_login_required",
                    "message": "YouTube requires sign-in for this request; the server could not resolve an audio URL.",
                },
            ) from exc
        raise HTTPException(
            status_code=502,
            detail={"code": "audio_resolution_failed", "message": "Could not resolve audio formats for this video."},
        ) from exc

    formats = []
    for stream in streams:
        try:
            stream_url = stream.url
        except Exception:
            continue
        if not stream_url:
            continue
        formats.append({
            "quality": str(stream.abr or stream.subtype),
            "url": stream_url,
            "mimeType": stream.mime_type,
            "expiresInSeconds": stream_expiry_seconds(stream_url),
            "_bitrate": int(re.search(r"\d+", str(stream.abr or "0")).group()) if re.search(r"\d+", str(stream.abr or "0")) else 0,
        })

    formats.sort(key=lambda item: (0 if item["mimeType"] == "audio/mp4" else 1, -item["_bitrate"]))
    for item in formats:
        item.pop("_bitrate", None)
    if not formats:
        raise HTTPException(status_code=404, detail="No audio-only format is available for this video.")
    return formats


def song_metadata(video_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fetch player metadata, falling back to public catalog search metadata."""
    player_result: dict[str, Any] = {}
    try:
        candidate = music_client().get_song(video_id)
        if isinstance(candidate, dict):
            player_result = candidate
    except Exception:
        logger.exception("YouTube Music metadata lookup failed for video %s", video_id)

    details = player_result.get("videoDetails") or {}
    if details.get("title"):
        return details, player_result.get("playabilityStatus") or {}

    try:
        matches = music_client().search(video_id, filter="songs", limit=10)
        match = next(
            (item for item in matches if isinstance(item, dict) and item.get("videoId") == video_id),
            None,
        )
        if match:
            details = {
                "videoId": video_id,
                "title": match.get("title"),
                "author": ", ".join(
                    str(artist.get("name")) for artist in (match.get("artists") or [])
                    if isinstance(artist, dict) and artist.get("name")
                ),
                "lengthSeconds": match.get("duration_seconds"),
                "thumbnail": {"thumbnails": match.get("thumbnails") or []},
            }
    except Exception:
        logger.exception("YouTube Music catalog fallback failed for video %s", video_id)
    return details, player_result.get("playabilityStatus") or {}


def song_record(video_id: str) -> dict[str, Any]:
    details, playability = song_metadata(video_id)
    if not details.get("title"):
        raise HTTPException(status_code=404, detail={
            "code": "song_not_found",
            "message": "No public YouTube Music catalog metadata was found for this video ID.",
            "playability": playability,
        })

    author = details.get("author") or ""
    channel_id = details.get("channelId")
    artist = None
    if author:
        artist = {
            "id": channel_id or author,
            "name": author,
            "role": "Primary",
            "type": "artist",
            "image": image_items(details.get("thumbnail", {}).get("thumbnails")),
            "url": f"https://music.youtube.com/channel/{channel_id}" if channel_id else "https://music.youtube.com/",
        }

    duration = details.get("lengthSeconds")
    view_count = details.get("viewCount")
    try:
        formats = audio_formats(video_id, playability)
    except HTTPException:
        formats = []
    return {
        "id": video_id,
        "name": details.get("title", ""),
        "type": "song",
        "year": None,
        "releaseDate": None,
        "duration": int(duration) if str(duration or "").isdigit() else None,
        "label": None,
        "explicitContent": bool(details.get("isExplicit", False)),
        "playCount": int(view_count) if str(view_count or "").isdigit() else None,
        "language": "",
        "hasLyrics": False,
        "lyricsId": None,
        "url": f"https://music.youtube.com/watch?v={video_id}",
        "copyright": None,
        "album": {"id": None, "name": None, "url": None},
        "artists": {
            "primary": [artist] if artist else [],
            "featured": [],
            "all": [artist] if artist else [],
        },
        "image": image_items(details.get("thumbnail", {}).get("thumbnails")),
        "downloadUrl": formats,
        "playability": playability,
    }


@app.get("/", include_in_schema=False)
def demo_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/v1/health")
def health():
    return {"ok": True, "service": "youtube-music-companion-api", "version": app.version}


@app.get(
    "/api/search",
    response_model=GlobalSearchResponse,
    operation_id="globalSearch",
    tags=["Search"],
    summary="Global catalog search",
    description="Search songs, albums, artists, and playlists and return grouped results.",
    responses={400: {"description": "Missing or invalid query."}, 502: {"description": "YouTube Music search failed."}},
)
def global_search(query: str | None = Query(default=None, max_length=200)):
    if not query or not query.strip():
        raise HTTPException(status_code=400, detail="Query parameter 'query' is required.")
    items = upstream_call(music_client().search, query.strip(), limit=30)
    grouped: dict[str, list[dict[str, Any]]] = {"songs": [], "albums": [], "artists": [], "playlists": []}
    for item in items:
        if not isinstance(item, dict):
            continue
        normalized = normalized_result(item)
        kind = str(normalized.get("kind", "")).lower()
        if kind == "song":
            kind = "songs"
        if kind in grouped:
            grouped[kind].append(normalized)
    first_result = next((item for item in items if isinstance(item, dict)), None)
    top_query = [normalized_result(first_result)] if first_result else []
    return {
        "success": True,
        "data": {
            "topQuery": {"position": 1, "results": top_query},
            **{key: {"position": 1, "results": values} for key, values in grouped.items()},
        },
    }


@app.get("/api/v1/search", tags=["Search"], operation_id="searchCatalog")
def search(
    q: str = Query(min_length=1, max_length=200),
    type: Literal["all", "songs", "videos", "albums", "artists", "playlists", "podcasts", "episodes"] = "all",
    limit: int = Query(default=20, ge=1, le=50),
):
    filter_name = SEARCH_FILTERS.get(type)
    items = upstream_call(music_client().search, q, filter=filter_name, limit=limit)
    results = [normalized_result(item) for item in items if isinstance(item, dict)]
    return {"query": q, "type": type, "count": len(results), "results": results}


@app.get(
    "/api/songs",
    response_model=SongLookupResponse,
    operation_id="getSongByIdsOrLink",
    tags=["Songs"],
    summary="Retrieve songs by ID or YouTube link",
    description="Accepts comma-separated video IDs, a YouTube/YouTube Music link, or both. Returned audio URLs are temporary.",
    responses={400: {"description": "Missing or invalid IDs/link."}, 404: {"description": "Song or audio format not found."}, 502: {"description": "Upstream lookup or audio resolution failed."}},
)
def songs_by_ids_or_link(
    response: Response,
    ids: str | None = Query(default=None, description="Comma-separated YouTube video IDs."),
    link: str | None = Query(default=None, description="A YouTube or YouTube Music song link."),
):
    video_ids: list[str] = []
    if ids:
        video_ids.extend(item.strip() for item in ids.split(",") if item.strip())
    if link:
        video_ids.append(get_video_id(link))
    if not video_ids:
        raise HTTPException(status_code=400, detail="Provide 'ids' or 'link'.")
    if len(video_ids) > 5:
        raise HTTPException(status_code=400, detail="A maximum of 5 song IDs can be requested at once.")
    normalized_ids = list(dict.fromkeys(get_video_id(item) for item in video_ids))
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return {"success": True, "data": [song_record(video_id) for video_id in normalized_ids]}


@app.get(
    "/api/v1/songs/{video_id}/stream",
    response_model=StreamResponse,
    operation_id="resolveAudioStream",
    tags=["Songs"],
    summary="Resolve an audio-only stream URL",
    description="Resolves the requested audio format on demand. The returned media URL expires; request a fresh URL for later playback.",
    responses={
        400: {"description": "Invalid video ID."},
        404: {"description": "No audio-only format is available."},
        422: {"description": "YouTube reports that the video is unplayable."},
        502: {"description": "Audio resolution failed."},
        503: {"description": "YouTube requires sign-in to resolve this video."},
    },
)
def resolve_audio_stream(
    video_id: str,
    response: Response,
    format: Literal["mp4", "webm", "best"] = Query(default="mp4", description="Prefer AAC/MP4, Opus/WebM, or highest bitrate."),
):
    video_id = get_video_id(video_id)
    _, playability = song_metadata(video_id)
    formats = audio_formats(video_id, playability)
    matching = [item for item in formats if item["mimeType"] == f"audio/{format}"] if format != "best" else formats
    if not matching:
        matching = formats
    selected = max(matching, key=lambda item: int(re.search(r"\d+", item["quality"]).group()) if re.search(r"\d+", item["quality"]) else 0) if format == "best" else matching[0]
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return {"success": True, "id": video_id, **selected, "streamUrl": selected["url"]}


@app.get("/api/v1/songs/{video_id}", tags=["Songs"], operation_id="getSongDetails")
def song_details(video_id: str):
    if not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=422, detail="Invalid YouTube video ID.")

    details, status = song_metadata(video_id)
    return {
        "id": details.get("videoId", video_id),
        "title": details.get("title"),
        "artists": [{"name": details.get("author")} ] if details.get("author") else [],
        "durationSeconds": int(details["lengthSeconds"]) if str(details.get("lengthSeconds", "")).isdigit() else None,
        "thumbnails": details.get("thumbnail", {}).get("thumbnails", []),
        "description": details.get("shortDescription"),
        "playability": {
            "status": status.get("status", "UNKNOWN"),
            "reason": status.get("reason"),
        },
        "url": f"https://music.youtube.com/watch?v={video_id}",
        "playback": {
            "mode": "youtube_embed",
            "embedUrl": f"https://www.youtube-nocookie.com/embed/{video_id}",
        },
    }


@app.get(
    "/api/v1/songs/{video_id}/play",
    tags=["Songs"],
    operation_id="getEmbeddedPlayer",
    summary="Get YouTube's official embedded player",
    description="Returns an embed URL for playback in the user's browser. It does not resolve or proxy a direct audio file URL.",
)
def song_playback(video_id: str):
    if not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=422, detail="Invalid YouTube video ID.")

    # Playback happens in YouTube's own player in the user's browser. Do not
    # gate this handoff on a separate server-side player request: that request
    # can receive a bot check even when the browser's official player works.
    return {
        "id": video_id,
        "status": "PLAYER_HANDOFF",
        "reason": None,
        "mode": "youtube_embed",
        "embedUrl": f"https://www.youtube-nocookie.com/embed/{video_id}?autoplay=1",
        "url": f"https://music.youtube.com/watch?v={video_id}",
    }
