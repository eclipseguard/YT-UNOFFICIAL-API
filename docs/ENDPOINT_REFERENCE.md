# YouTube Music API endpoint reference

**Base URL checked:** `https://yt-apis.vercel.app`  
**OpenAPI version checked:** 3.1.0, service version 0.2.0  
**Checked:** 2026-12-09

## Scope and method

This inventory combines the deployed `/openapi.json`, the API source in `main.py`, and direct HTTP checks against the deployed service. The Chrome inspection bridge was unavailable during this review, so this is **not** a Chrome DevTools network capture and does not claim to enumerate every request made inside YouTube's page. No cookies, authorization headers, signed media URLs, or other session values are included.

## Public service routes

| Method | Path | Inputs | Purpose and response |
|---|---|---|---|
| `GET` | `/` | — | Serves the search and playback demo page. The current page uses YouTube's official iframe player. |
| `GET` | `/api/v1/health` | — | Service health and version. |
| `GET` | `/api/v1/search` | `q` required; `type` optional (`all`, `songs`, `videos`, `albums`, `artists`, `playlists`, `podcasts`, `episodes`); `limit` 1–50 | Searches the YouTube Music catalog and returns normalized results with video IDs, titles, artists, thumbnails, and watch links. |
| `GET` | `/api/search` | `query` required | Saavn-style grouped search response (`topQuery`, `songs`, `albums`, `artists`, `playlists`). |
| `GET` | `/api/songs` | `ids` (comma-separated, up to five) and/or `link` (YouTube or YouTube Music URL) | Returns normalized song metadata. `downloadUrl` contains temporary formats only when server-side resolution succeeds; it can be empty when YouTube blocks that request. |
| `GET` | `/api/v1/songs/{video_id}` | YouTube video ID | Returns song metadata, playability status, and the official embed URL. Metadata can be incomplete when the upstream player response requires sign-in. |
| `GET` | `/api/v1/songs/{video_id}/play` | YouTube video ID | Returns a handoff to YouTube's official `youtube-nocookie.com/embed/{video_id}` player. This response is an **embed URL**, not an audio file URL. |
| `GET` | `/api/v1/songs/{video_id}/stream` | YouTube video ID; `format` optional (`mp4`, `webm`, `best`) | Attempts to resolve a temporary server-side audio URL. This route can fail with `503 youtube_login_required`; it is not the demo's playback path. |
| `GET` | `/docs` | — | Interactive Swagger UI. |
| `GET` | `/openapi.json` | — | OpenAPI document for the public service routes. |

## Verified examples

Searching the supplied song title:

```http
GET /api/v1/search?q=Dilruba%20Dilnasheen&type=songs&limit=2
```

The service returned `cw-Jnb6IIEA`, **Dilruba Dilnasheen**, by Rito Riba and Siddhant Kaushal.

Player handoff for the supplied YouTube Music video:

```http
GET /api/v1/songs/bIBg2o1tyMg/play
```

Observed response:

```json
{
  "id": "bIBg2o1tyMg",
  "status": "PLAYER_HANDOFF",
  "reason": null,
  "mode": "youtube_embed",
  "embedUrl": "https://www.youtube-nocookie.com/embed/bIBg2o1tyMg?autoplay=1",
  "url": "https://music.youtube.com/watch?v=bIBg2o1tyMg"
}
```

Direct stream attempt for the same video returned `503` with code `youtube_login_required`. That means no direct audio URL was returned for this request.

## Supplied `yt3.googleusercontent.com` URL

The image URL supplied with the request returned `200 OK` and `Content-Type: image/jpeg`. Its `w120-h120` size marker is for a 120 × 120 image rendition. It is a thumbnail/image CDN URL, not a song, stream, or metadata endpoint.

## Additional request samples supplied in the conversation

These are classifications of the paths the user pasted, not a DevTools capture by this agent. Per-playback query values are intentionally omitted because they contain session-specific identifiers and playback telemetry.

| Method | Supplied path | Classification | Evidence / notes |
|---|---|---|---|
| `GET` | `https://i.ytimg.com/vi/P5t7wCkNGAg/hqdefault.jpg` | Video thumbnail | Direct `HEAD` check returned `200 OK`, `Content-Type: image/jpeg`. The `sqp` query value is omitted. |
| `GET` (as supplied) | `https://music.youtube.com/api/stats/watchtime` | Playback telemetry | The sample includes watch position/state, player/client information, video ID, and per-playback identifiers. It reports playback; it does not carry audio bytes. All query values are omitted. |
| Not shown in sample | `https://music.youtube.com/youtubei/v1/log_event?alt=json` | Event logging | The pasted sample contains only the URL, so its HTTP method and request body were not verified here. It is not a media URL. |
| `GET` | `https://music.youtube.com/watch?v={video_id}&list={list_id}` | Watch page | Opens a YouTube Music page. It is not itself a direct audio-file URL. |

The Chrome DevTools bridge was not reachable from this agent session: `127.0.0.1:9222/json/version` returned `404`, and the browser automation host was unavailable. A complete page-network capture therefore remains outstanding; the table above only records the user-provided samples and direct checks noted in the evidence column.

## Upstream roles used by this service

| Host | Observed role |
|---|---|
| `music.youtube.com` | Catalog search, watch links, and upstream metadata used by `ytmusicapi`. |
| `youtube-nocookie.com` | Official embedded player used for browser playback. |
| `yt3.googleusercontent.com` | YouTube Music artwork and thumbnail images. |
| `i.ytimg.com` | Video thumbnails. |
| `youtube.com` | Server-side media-format resolution attempted by `pytubefix`; requests may be challenged. |

These host roles describe what the current app uses. Internal YouTube page request paths were not captured in Chrome and are intentionally not guessed here.

## Playback boundary

The `/play` route lets the browser hand playback to YouTube's player and does not require a YouTube Data API key. YouTube still controls whether a video can be embedded or played for a particular viewer or region. The `/stream` route is separate and may not produce an audio URL when YouTube challenges the server request.
