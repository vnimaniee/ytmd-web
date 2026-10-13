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
backend/   FastAPI app (app/), pytest tests (tests/), requirements files
frontend/  React SPA (src/), Vitest tests, Vite config
scripts/   Container smoke test and online compatibility check
.github/   Test, GHCR publishing and online compatibility workflows
Dockerfile docker-compose.yml .env.example
```

## Configuration

Copy `.env.example` to `.env` and edit:

| Variable | Default | Notes |
| --- | --- | --- |
| `APP_PORT` | `8799` | host port used by Docker Compose |
| `APP_IMAGE` | `ytmd-web:latest` | optional GHCR image tag for Compose; see below |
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

Open <http://localhost:8799> and log in (or the port set by `APP_PORT`). ffmpeg is installed inside the image —
no host dependencies needed.

## Run a published GHCR image

Release images are published to `ghcr.io/vnimaniee/ytmd-web` for **linux/amd64**.
Copy `.env.example` to `.env`, configure the credentials and signing key, and set:

```dotenv
APP_IMAGE=ghcr.io/vnimaniee/ytmd-web:latest
```

Then pull and run the published image without building locally:

```bash
docker compose pull app
docker compose up -d --no-build app
```

Repeat these commands to update. For a fixed release or rollback, set `APP_IMAGE`
to a published version such as `ghcr.io/vnimaniee/ytmd-web:1.2.3` and run the same
commands. The tag must have been published by a successful release workflow.

New GHCR packages are private by default. After the first publish, make the package
public in its package settings for anonymous pulls, or authenticate locally with
`docker login ghcr.io` using a personal access token (classic) with `read:packages`.
See [GitHub's Container registry documentation](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

## Local development

Use **Python 3.14** and **Node.js 24**, matching CI and the Docker image.

Two processes. The Vite dev server proxies `/api` to the backend, so the browser
sees one origin and the auth cookie works.

**Backend** (needs `ffmpeg` on your PATH):

```bash
cd backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# minimal env for dev:
export APP_USERNAME=admin APP_PASSWORD=admin SECRET_KEY=dev-secret   # Windows: $env:NAME='...'
uvicorn app.main:app --reload --port 8000
```

**Frontend:**

```bash
cd frontend
npm ci
npm run dev          # http://localhost:5173
```

## Tests

Backend (from `backend/`, with the development virtual environment activated):

```bash
python -m pip install -r requirements-test.txt
python -m pip check
python -m pytest
```

The pytest suite checks authentication, protected routes, localized search and
link parsing, download validation and progress, cancellation and failures,
track-to-metadata mapping, filename collisions, and file/ZIP delivery. Streaming
tests cover Range forwarding, expired-URL retries, cache expiry, upstream errors
and connection cleanup on client disconnect. Progress-event tests include status
changes that occur while the previous event is still being sent.

Tagging tests write and reopen real MP3, FLAC, M4A, Opus and Ogg files to check
metadata and JPEG/PNG artwork replacement. The tiny checked-in
[fixtures](backend/tests/fixtures/audio/README.md) contain synthesized silence;
these tests do not require ffmpeg. Tests use test credentials, temporary
directories and mocked YouTube/download calls; they do not download music.

`pytest-socket` is required by the test configuration. Python socket connections
are restricted to `127.0.0.1` and `::1`, allowing Windows event-loop communication
while rejecting external connections. Regression tests verify both the rejected
connections and the permitted loopback connections. This is a Python socket
connection guard, not an OS firewall or a DNS/subprocess network sandbox.
The HTTP test client uses `httpx2`.

Frontend (from `frontend/`):

```bash
npm ci
npm run typecheck
npm test
npm run build
```

Vitest covers API requests, session expiry, track selection and download controls.
`ProgressModal` tests use a fake EventSource to verify progress updates, one
automatic download per job, cancellation, errors and subscription cleanup,
including React StrictMode. Use `npm run test:watch` while editing.

Container smoke test (from the repository root, with Docker running):

```bash
docker build --platform linux/amd64 -t ytmd-web:test .
python scripts/smoke_test.py ytmd-web:test
```

The script starts an isolated container on a temporary localhost port, checks
`/healthz`, the built SPA and its assets, authentication, API routing, and ffmpeg,
then removes the container. It needs no Python packages and does not publish an image.

## Backend dependencies

Edit `backend/requirements.txt` for runtime dependencies and
`backend/requirements-test.txt` for test tools. Both Linux and Windows install
these files directly with pip; there is no lock-file generation step.

`ytmusicapi==1.12.1` remains pinned because version 1.12.2 regressed localized
album/artist searches (commit `e29ed9d`). Other runtime dependencies are unpinned.

## Online compatibility checks

[Online YouTube compatibility](.github/workflows/online-compatibility.yml) is a
separate workflow that runs **on pushes to `main` and on manual dispatch**.
To run it manually, open **Actions → Online YouTube compatibility → Run workflow**
in GitHub. It does not run on pull requests, tag pushes or a schedule, and it is
not a dependency of the release workflow. Do not
make this optional online check a required branch-protection status check.
GitHub requires the workflow to exist on the default branch before it can be
[run manually](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).

The defaults use the search query `Daft Punk`, the public *Random Access Memories*
album, English and Korean responses (`en,ko`), and track 1. Pushes to `main` use
these defaults. Manual workflow inputs let you change the query, album URL/ID,
languages and one-based track index.
The query is shared by album and artist searches, so an artist name works best.

Both push and manual GitHub runs exercise real album/artist searches and
normalization, album lookup and playlist-link resolution. They explicitly pass
`--skip-audio-extraction` because YouTube bot checks can block audio extraction
on GitHub runners independently of the deployment environment. The JSON report
has `scope: "metadata-only"`, and the excluded audio stage is marked `skipped`
with a reason in both the report and logs. A successful GitHub run validates
only the selected metadata checks, not audio playback or downloads. Package
versions, failures and the limited scope also appear in the GitHub job summary.
The live-check step has a five-minute timeout.

For the full check, run the script manually on your local machine or service
host, with the backend virtual environment activated, from the repository root.
By default it also exercises the production yt-dlp audio URL extractor with
`extract_info(download=False)`; it does not fetch the audio URL or run ffmpeg:

```bash
python scripts/check_online_compatibility.py
# Optional overrides:
python scripts/check_online_compatibility.py --query "Daft Punk" --languages en,ko --track-index 2
# Match the metadata-only scope used by GitHub:
python scripts/check_online_compatibility.py --skip-audio-extraction
```

Use `--album-url` to override the public album link and `--report PATH` to save
JSON diagnostics. Full checks report `scope: "full"`. Missing search results,
lookup errors or a failed/unusable audio URL extraction in a full check produce
a nonzero exit code. Explicitly excluding audio extraction never suppresses
search or lookup failures. Network failures, rate limits, region restrictions
or YouTube bot checks can also cause failures; inspect the failed stage and
repeat manually when appropriate. These failures never block GHCR publishing.
The ordinary pytest suite tests the checker itself using mocks and retains its
external-network connection guard.

## CI and automatic image publishing

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs the backend checks on
Linux and Windows using the same requirements files, and the frontend checks.
Only after all checks pass does it build the AMD64 image and run the
container smoke test. The exact image that passed the smoke test is published.

| Event | Tests, frontend build and container verification | GHCR publish |
| --- | --- | --- |
| Pull request | Yes | No |
| Push to `main` | Yes | No |
| Push a `v*` version tag | Yes | Yes, after all checks pass |

Version tags must use `vMAJOR.MINOR.PATCH`, optionally with a prerelease suffix
or build metadata, such as `v1.3.0-rc.1`. A release such as `v1.2.3` publishes:

- `ghcr.io/vnimaniee/ytmd-web:v1.2.3`
- `ghcr.io/vnimaniee/ytmd-web:1.2.3`
- `ghcr.io/vnimaniee/ytmd-web:sha-<full-commit-sha>`
- `ghcr.io/vnimaniee/ytmd-web:latest`

`latest` follows the most recently published stable release. Prereleases receive
their version and commit tags but never update `latest`. Images in forks use
`ghcr.io/<owner>/<repository>` automatically.

To publish, push the workflow changes first, then create and push a new version
tag on the intended commit (choose an unused version):

```bash
git tag v1.2.3
git push origin v1.2.3
```

The workflow uses GitHub's automatic `GITHUB_TOKEN` with `contents: read` and
`packages: write`; no custom publishing secret is needed. GitHub Actions must be
enabled for the repository. If the GHCR package already exists, grant this
repository Actions access in the package settings. See
[GitHub's publishing guide](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images).

This workflow publishes images to GHCR. Updating a running server uses the
Compose commands above.
