import asyncio
import logging
from importlib.metadata import PackageNotFoundError, version as pkg_version
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import __version__
from .config import settings
from .auth import require_auth
from .jobs import job_manager
from .routes import auth as auth_routes
from .routes import search as search_routes
from .routes import download as download_routes
from .routes import stream as stream_routes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Built React SPA is copied here in the Docker image (see Dockerfile).
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def sweeper():
        while True:
            await asyncio.sleep(300)
            try:
                job_manager.sweep()
            except Exception:
                logger.exception("Job sweep failed")

    task = asyncio.create_task(sweeper())
    logger.info(f"YT Music Downloader Web v{__version__} started")
    if settings.app_password_hash is None:
        logger.warning(
            "Plaintext password authentication is enabled. Set APP_PASSWORD_HASH "
            "to an Argon2id hash and remove APP_PASSWORD from your configuration."
        )
    elif "app_password" in settings.model_fields_set:
        # Ignore the legacy default when only a hash was explicitly configured.
        logger.warning(
            "APP_PASSWORD_HASH is configured, but plaintext APP_PASSWORD is still set. "
            "Remove APP_PASSWORD from your configuration."
        )
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="YT Music Downloader Web", version=__version__, lifespan=lifespan)

# CORS only matters in dev, when the Vite dev server is a separate origin.
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Public auth endpoints; everything else requires a valid auth cookie.
app.include_router(auth_routes.router)
app.include_router(search_routes.router, dependencies=[Depends(require_auth)])
app.include_router(download_routes.router, dependencies=[Depends(require_auth)])
app.include_router(stream_routes.router, dependencies=[Depends(require_auth)])


def _pkg_version(name: str) -> str | None:
    try:
        return pkg_version(name)
    except PackageNotFoundError:
        return None


@app.get("/api/versions")
def versions():
    """Versions of the app and its key backend dependencies (for the UI footer)."""
    return {
        "app": __version__,
        "yt-dlp": _pkg_version("yt-dlp"),
        "ytmusicapi": _pkg_version("ytmusicapi"),
    }


@app.get("/healthz")
def healthz():
    return {"status": "ok", "version": __version__}


# --- Serve the SPA (production single-container deploy) ---------------------
# In dev there is no ./static dir; the Vite dev server serves the frontend and
# proxies /api to this backend, so this block is simply skipped.
if STATIC_DIR.is_dir():

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        # Never let the SPA fallback shadow the API.
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        index = STATIC_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse({"detail": "Not found"}, status_code=404)
