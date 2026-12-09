# YouTube Music Unofficial API

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/eclipseguard/YT-UNOFFICIAL-API)

This repository contains a self-hostable FastAPI service for public YouTube Music search and song metadata, plus a browser demo. Public catalog calls use `ytmusicapi`; they do not need a Google Data API key. Playback is handed to YouTube's embedded player in the client.

## Deploy to Vercel

Use the repository root as the Vercel project root. Vercel will build `api/index.py`; `vercel.json` rewrites requests to the FastAPI app and includes the demo page. No environment variables are required for the public routes in this version.

To deploy, connect this GitHub repository to a Vercel project and choose the repository root as the project root. The Vercel project can then deploy each push to the selected branch.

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
| `GET /api/v1/songs/{videoId}` | Song metadata, current availability, and player information |
| `GET /api/v1/songs/{videoId}/play` | Check upstream availability and return a YouTube embed URL |

The full interactive schema is served at `/docs`.

## Playback

The play route returns a YouTube embedded-player URL. It does not return a direct audio-file URL. A track may be unavailable for embedding or playback, and the demo displays the player response.

## Project state

This is the initial search-and-play stage. Albums, artists, playlists, lyrics, charts, podcasts, and account-backed endpoints are planned in `../youtube-music-api-plan.md` in the surrounding workspace.
