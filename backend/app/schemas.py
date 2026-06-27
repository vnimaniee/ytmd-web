from typing import Any
from pydantic import BaseModel, Field

ALLOWED_FORMATS = {"mp3", "flac", "wav", "m4a", "opus"}


class AlbumSearchResult(BaseModel):
    browseId: str | None = None
    title: str = "N/A"
    artists: str = "N/A"
    year: str = "N/A"
    type: str = "N/A"


class DownloadRequest(BaseModel):
    playlistId: str
    trackIndices: list[int] = Field(..., min_length=1)
    format: str = "mp3"
    # Either send the full albumDetails (already fetched by the client for
    # display) or just browseId + lang and the server re-fetches it for tagging.
    browseId: str | None = None
    lang: str | None = None
    albumDetails: dict[str, Any] | None = None


class DownloadStarted(BaseModel):
    jobId: str


class LoginRequest(BaseModel):
    username: str
    password: str
