from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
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

app = FastAPI(
    title="YouTube Music Companion API",
    version="0.1.0",
    description=(
        "A small, self-hostable JSON API for public YouTube Music search and metadata. "
        "Playback is handed to YouTube's embedded player in the client."
    ),
)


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
        "thumbnails": item.get("thumbnails") or [],
        "url": item.get("videoId") and f"https://music.youtube.com/watch?v={item['videoId']}",
        "source": item,
    }


@app.get("/", include_in_schema=False)
def demo_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/v1/health")
def health():
    return {"ok": True, "service": "youtube-music-companion-api", "version": app.version}


@app.get("/api/v1/search")
def search(
    q: str = Query(min_length=1, max_length=200),
    type: Literal["all", "songs", "videos", "albums", "artists", "playlists", "podcasts", "episodes"] = "all",
    limit: int = Query(default=20, ge=1, le=50),
):
    filter_name = SEARCH_FILTERS.get(type)
    items = upstream_call(music_client().search, q, filter=filter_name, limit=limit)
    results = [normalized_result(item) for item in items if isinstance(item, dict)]
    return {"query": q, "type": type, "count": len(results), "results": results}


@app.get("/api/v1/songs/{video_id}")
def song_details(video_id: str):
    if not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=422, detail="Invalid YouTube video ID.")

    result = upstream_call(music_client().get_song, video_id)
    details = result.get("videoDetails") or {}
    status = result.get("playabilityStatus") or {}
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


@app.get("/api/v1/songs/{video_id}/play")
def song_playback(video_id: str):
    if not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=422, detail="Invalid YouTube video ID.")

    # Check upstream playability, then hand playback to YouTube's official embed player.
    result = upstream_call(music_client().get_song, video_id)
    status = result.get("playabilityStatus") or {}
    return {
        "id": video_id,
        "status": status.get("status", "UNKNOWN"),
        "reason": status.get("reason"),
        "mode": "youtube_embed",
        "embedUrl": f"https://www.youtube-nocookie.com/embed/{video_id}?autoplay=1",
        "url": f"https://music.youtube.com/watch?v={video_id}",
    }
