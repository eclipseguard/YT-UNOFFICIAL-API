# YouTube Music Unofficial API

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/eclipseguard/YT-UNOFFICIAL-API)

This repository contains a self-hostable FastAPI service for YouTube Music search and song metadata, plus a browser demo using YouTube's official embedded player. Search and metadata use `ytmusicapi`; optional server-side audio URL resolution uses `pytubefix`. No Google Data API key is needed for public catalog calls.

## Deploy to Vercel

Use the repository root as the Vercel project root. Vercel will build `api/index.py`; `vercel.json` rewrites requests to the FastAPI app and includes the demo page. No environment variables are required for the public routes in this version.

To deploy, connect this GitHub repository to a Vercel project and choose the repository root as the project root. Confirm the Vercel project's **Connected Git Repository** is `eclipseguard/YT-UNOFFICIAL-API`; a successful build from another repository does not deploy this code. The Vercel project can then deploy each push to the selected branch.

## Run locally

Requires Python 3.10 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt uvicorn
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000` for the demo and `http://127.0.0.1:8000/docs` for interactive API documentation.

## API routes

| Method and path | Description |
|---|---|
| `GET /api/v1/health` | Health and version |
| `GET /api/v1/search?q=...&type=songs&limit=20` | Search songs, videos, albums, artists, playlists, podcasts, episodes, or all results |
| `GET /api/search?query=...` | Saavn-style grouped global search response |
| `GET /api/songs?ids=VIDEO_ID_1,VIDEO_ID_2` | Song details with temporary audio format URLs |
| `GET /api/songs?link=YOUTUBE_MUSIC_URL` | Song details resolved from a YouTube or YouTube Music link |
| `GET /api/v1/songs/{videoId}` | Song metadata and embedded-player information |
| `GET /api/v1/songs/{videoId}/stream?format=mp4` | Resolve an audio-only URL (`mp4`, `webm`, or `best`) |
| `GET /api/v1/songs/{videoId}/play` | Return YouTube's official embedded player URL for browser playback |

The interactive OpenAPI schema is served at `/docs` and `/openapi.json`. See [the endpoint reference](docs/ENDPOINT_REFERENCE.md) for the current routes, upstream roles, and observed behavior.

## Audio URL behavior

The `/play` route hands playback to YouTube's official embedded player in the user's browser. It requires no YouTube Data API key and does not depend on the Vercel server resolving an audio URL. The demo uses this route and includes a link to open the track in YouTube Music. YouTube controls whether a specific video is embeddable or playable in the user's region/account.

The separate `/stream` endpoint attempts to resolve a temporary audio-only URL on the server. YouTube may block that request with a sign-in or bot-verification challenge. When that happens, catalog search may still work, but this service cannot produce a direct audio URL for that video. Use `/play` for playback through YouTube's player; the service does not provide a direct YouTube audio file in that case.

YouTube can deny server-side requests with a sign-in or bot-verification challenge. The official embedded player runs in the user's browser and is the supported playback path; direct server-side audio URL resolution is not guaranteed. A successful Vercel build only confirms deployment packaging; check `/api/v1/health`, `/api/v1/search`, and `/api/v1/songs/{videoId}/play` after deployment.

## Project state

This is the initial search-and-play stage. Albums, artists, playlists, lyrics, charts, podcasts, and account-backed endpoints are planned in `../youtube-music-api-plan.md` in the surrounding workspace.
