# YT Music Downloader — Web

Search YouTube Music albums, pick tracks, and download them (converted + tagged with metadata
and high-res album art) straight from the browser. Deployable as a single Docker container.

- **Backend:** FastAPI
- **Frontend:** React + Vite + TypeScript
- **Auth:** single user (id/pw) via a signed httpOnly cookie

## Features

- Album search with selectable result language (16 ytmusicapi languages)
- Album details: art, title (links to the YT Music playlist), artist, year, tracklist
- Per-track selection + select-all; albums without an `audioPlaylistId` are flagged non-downloadable
- Format choice: `mp3`, `flac`, `wav`, `m4a`, `opus`
- Server-side download → convert (ffmpeg) → tag (mutagen) → deliver to the browser
  (single file directly, multiple as a zip)
- Live progress over Server-Sent Events, with cancel
- Multi-format tagging (ID3v2.4 / FLAC / Ogg-Opus / MP4) + embedded 1200×1200 cover art

## Project layout

```text
backend/   FastAPI app (app/), requirements.txt
frontend/  React SPA (src/), Vite config
Dockerfile docker-compose.yml .env.example
```

## Configuration

Copy `.env.example` to `.env` and edit:

| Variable | Default | Notes |
| --- | --- | --- |
| `APP_USERNAME` / `APP_PASSWORD` | `admin` / `change-me` | login credentials — **change these** |
| `SECRET_KEY` | (placeholder) | cookie signing key; set a long random value (`openssl rand -hex 32`) |
| `TOKEN_TTL_HOURS` | `24` | login session lifetime |
| `COOKIE_SECURE` | `false` | set `true` when serving over HTTPS |
| `MAX_CONCURRENT_DOWNLOADS` | `2` | parallel download jobs |
| `JOB_TTL_MINUTES` | `60` | abandoned-job cleanup window |

## Run with Docker (recommended)

```bash
cp .env.example .env        # then edit credentials + SECRET_KEY
docker compose up --build
```

Open <http://localhost:8000> and log in. ffmpeg is installed inside the image —
no host dependencies needed.

## Local development

Two processes. The Vite dev server proxies `/api` to the backend, so the browser
sees one origin and the auth cookie works.

**Backend** (needs `ffmpeg` on your PATH):

```bash
cd backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
# minimal env for dev:
export APP_USERNAME=admin APP_PASSWORD=admin SECRET_KEY=dev-secret   # Windows: $env:NAME='...'
uvicorn app.main:app --reload --port 8000
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```
