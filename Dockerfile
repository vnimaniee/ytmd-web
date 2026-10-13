# syntax=docker/dockerfile:1

# ---- 1) Build the React SPA -------------------------------------------------
FROM node:24-bookworm-slim AS frontend
WORKDIR /fe
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build                       # -> /fe/dist

# ---- 2) Python runtime ------------------------------------------------------
FROM python:3.14-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg is required by yt-dlp for audio extraction/conversion.
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./
RUN python3 -m pip install -U pip && pip install -r requirements.txt

COPY backend/app ./app
# Built SPA served by FastAPI as static files (see app/main.py).
COPY --from=frontend /fe/dist ./static

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
