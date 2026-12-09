# YouTube Music API endpoint reference

**Base URL checked:** `https://yt-apis.vercel.app`  
**OpenAPI version checked:** 3.1.0, service version 0.2.0  
**Checked:** 2026-12-09

## Scope and method

This inventory combines the deployed `/openapi.json`, the API source in `main.py`, direct HTTP checks against the deployed service, and a Chrome DevTools Network summary from the already-open YouTube Music tab. The browser trace is page-specific, not a complete map of every YouTube Music feature. Only methods, hosts, paths, and statuses are recorded; cookies, authorization headers, query values, request bodies, and signed media URLs are excluded.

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

These rows combine user-supplied paths with the page trace below. Per-playback query values are intentionally omitted because they contain session-specific identifiers and playback telemetry.

| Method | Supplied path | Classification | Evidence / notes |
|---|---|---|---|
| `GET` | `https://i.ytimg.com/vi/P5t7wCkNGAg/hqdefault.jpg` | Video thumbnail | Direct `HEAD` check returned `200 OK`, `Content-Type: image/jpeg`. The `sqp` query value is omitted. |
| `POST` (DevTools trace) | `https://music.youtube.com/api/stats/watchtime` | Playback telemetry | Observed status `204`. The earlier pasted URL's method was not verifiable from the URL alone. Query values are omitted. |
| `POST` (DevTools trace) | `https://music.youtube.com/youtubei/v1/log_event` | Event logging | Observed status `200`. Request body and query values are omitted. |
| `GET` | `https://music.youtube.com/watch?v={video_id}&list={list_id}` | Watch page | Opens a YouTube Music page. It is not itself a direct audio-file URL. |

## Chrome DevTools page trace

The existing YouTube Music watch tab's preserved Network summary returned 250 entries, reaching the requested page-size cap; this is not a complete history. The list included repeated telemetry, image, advertising, and media requests. Signed media URLs, media paths, query values, and player request details are omitted. No request headers or bodies were opened.

Unique non-media YouTube Music requests visible in that summary:

| Method | Host and path | Status | Role |
|---|---|---:|---|
| `POST` | `music.youtube.com/api/stats/qoe` | `204` | Playback quality telemetry. |
| `POST` | `music.youtube.com/api/stats/watchtime` | `204` | Playback position/state telemetry. |
| `POST` | `music.youtube.com/api/stats/playback` | `204` | Playback telemetry. |
| `POST` | `music.youtube.com/api/stats/atr` | `204` | Playback telemetry. |
| `GET` | `music.youtube.com/ptracking` | `204` | Playback tracking. |
| `POST` | `music.youtube.com/youtubei/v1/log_event` | `200` | Event logging. |
| `GET` | `music.youtube.com/verify_session` | `200` | Session verification. |
| `GET` | `i.ytimg.com/vi/{video_id}/sddefault.jpg` | `200` | Video thumbnail. |

Other visible request families included thumbnails from `yt3.googleusercontent.com` and advertising measurement from Google ad hosts; their per-item paths and identifiers are omitted. This is a snapshot of one already-open watch page, not an exhaustive capture of all YouTube Music routes, features, or playback states. Query strings and session-specific values were deliberately dropped.

### Isolated home-page trace

I also opened `https://music.youtube.com/` in a separate isolated Chrome context with no shared browser cookies. The filtered Network view returned 95 requests at capture time. These first-party paths were visible:

| Method | Path | Status | Notes |
|---|---|---:|---|
| `POST` | `/youtubei/v1/music/get_search_suggestions` | `200` | Search suggestion request; body not inspected. |
| `POST` | `/youtubei/v1/account/account_menu` | `200` | Account menu request; body not inspected. |
| `POST` | `/youtubei/v1/att/get` | `200` | Path observed; purpose not inferred from the name alone. |
| `POST` | `/youtubei/v1/log_event` | `200` | Event logging. |
| `GET` | `/establish_zw` | `204` | Path observed; request and response bodies not inspected. |

No request bodies or headers were opened in this isolated trace. It was a home-page load, not an exhaustive feature or playback trace; the private player and media-resolution routes are not documented here.

## Redacted payload outline

The watchtime URL pasted in the conversation contains fields describing playback time/duration, playback state, volume/mute, selected format, browser/client context, and video/queue context. It also includes per-playback correlation and session values; those values are excluded. The pasted URL does not establish its HTTP method; the Chrome trace observed `POST` with status `204`.

For `qoe`, `playback`, `atr`, `ptracking`, `verify_session`, and `youtubei/v1/log_event`, this trace records the method, path, and status only. Request and response bodies and headers were not opened, so no payload schema is claimed for those endpoints.

## Not documented

Signed media URLs, media-delivery request paths, player-resolution payloads, and session/authentication values are excluded. The trace was capped at 250 entries and is not a complete site-wide inventory; it should not be used to infer that a particular track will be playable or that a direct media URL will remain valid.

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
