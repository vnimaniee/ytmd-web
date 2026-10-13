"""Audio download + convert + tag pipeline.

Ported from the desktop app's `app/worker.py` (DownloadWorker / TagAudioPP /
get_high_res_thumbnail_url). Qt Signals are replaced by a plain `Job` object
whose `percent`/`label`/`status` fields are updated as work progresses; an SSE
endpoint reads those fields.

The original two-directory flow is preserved: files download into a private
TemporaryDirectory, get tagged, then move into the job's output directory
(`job.out_dir`). Keeping download dir != final dir avoids the rename-on-collision
logic firing against the file itself.
"""
import shutil
import logging
import requests
from pathlib import Path
from tempfile import TemporaryDirectory

import yt_dlp
from yt_dlp.postprocessor.common import PostProcessor

from .tagging import tag_audio

logger = logging.getLogger(__name__)

AUDIO_EXTS = {'.mp3', '.flac', '.wav', '.m4a', '.opus', '.ogg'}


class CancelledError(Exception):
    pass


def get_high_res_thumbnail_url(url: str) -> str:
    if "googleusercontent.com" in url or "ggpht.com" in url:
        if "=" in url:
            base = url.split("=")[0]
            return base + "=w1200-h1200-l90-rj"
    return url


class TagAudioPP(PostProcessor):
    """yt-dlp post-processor: tag the finished file and move it to save_path."""

    def __init__(self, ydl, save_path, album_details=None):
        super().__init__(ydl)
        self.save_path = save_path
        self.album_details = album_details

    def run(self, info):
        filepath = Path(info['filepath'])
        logging.info(f'Checking for tags for {filepath.name}')
        temp_save_path = filepath.parent

        cover_path = None
        album_cover = temp_save_path / 'album_cover.jpg'
        if album_cover.exists():
            cover_path = album_cover
        else:
            for ext in ('.jpg', '.jpeg', '.png', '.webp'):
                p = temp_save_path / ('cover' + ext)
                if p.exists():
                    cover_path = p
                    break

        tags = {}
        if self.album_details:
            playlist_index = info.get('playlist_index')

            track_info = None
            if playlist_index and self.album_details.get('tracks'):
                if 0 < playlist_index <= len(self.album_details['tracks']):
                    track_info = self.album_details['tracks'][playlist_index - 1]

            if track_info:
                logging.info(f"Found metadata for track #{playlist_index}: {track_info.get('title')}")
                tags['title'] = track_info.get('title')
                if track_info.get('artists'):
                    tags['artist'] = ', '.join([a['name'] for a in track_info['artists']])
                tags['album'] = self.album_details.get('title')
                if self.album_details.get('artists'):
                    tags['album_artist'] = ', '.join([a['name'] for a in self.album_details['artists']])

                tags['track_number'] = playlist_index
                if self.album_details.get('trackCount'):
                    tags['total_tracks'] = self.album_details.get('trackCount')
                if self.album_details.get('year'):
                    tags['year'] = self.album_details.get('year')
            else:
                logging.warning(f"Could not find metadata for {filepath.name} in album details.")

        if cover_path or tags:
            try:
                logging.info(f'Applying metadata for {filepath.name}')
                tag_audio(filepath, tags, cover_path)
            except NotImplementedError:
                logging.warning(f'Skipping tagging for {filepath.name}: unsupported file type')
            except Exception as e:
                logging.error(f'Could not tag {filepath.name}: {e}')
        else:
            logging.info('No cover art or metadata found.')

        dest_dir = Path(self.save_path)
        dest_path = dest_dir / filepath.name

        counter = 1
        while dest_path.exists():
            dest_path = dest_dir / f"{filepath.stem} ({counter}){filepath.suffix}"
            counter += 1

        logging.info(f"Moving {filepath} to {dest_path}")
        shutil.move(filepath, dest_path)

        return [], info


def run_download(job, playlist_id, track_indices, audio_format, album_details=None):
    """Blocking download of selected playlist items into job.out_dir.

    Intended to be run in a worker thread (asyncio.to_thread). Updates
    job.percent / job.label as it goes and sets job.status + job.files at the end.
    Publish terminal status last, after all final event/result fields are ready.
    Raises nothing on cancel/error — instead sets job.status accordingly.
    """
    final_dir = Path(job.out_dir)
    logging.info(
        f"Starting download playlist_id={playlist_id} indices={track_indices} "
        f"format={audio_format} -> {final_dir}"
    )

    total_tracks = len(track_indices)
    downloaded_count = 0

    def progress_hook(d):
        nonlocal downloaded_count
        if job.cancelled:
            raise CancelledError("Download cancelled by user.")

        if d['status'] == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate')
            downloaded = d.get('downloaded_bytes')
            if total and downloaded:
                file_fraction = downloaded / total
                file_contribution = (1 / total_tracks) * file_fraction
                completed_fraction = downloaded_count / total_tracks
                total_fraction = completed_fraction + file_contribution
                job.percent = int(total_fraction * 95)
                info = d.get('info_dict', {})
                artist = info.get('artist')
                track = info.get('track') or info.get('title')
                if artist and track:
                    job.label = (
                        f"Downloading {downloaded_count + 1}/{total_tracks}: "
                        f"{artist} - {track} ({file_fraction:.0%})"
                    )
                else:
                    job.label = (
                        f"Downloading track {downloaded_count + 1}/{total_tracks} "
                        f"({file_fraction:.0%})"
                    )
        elif d['status'] == 'finished':
            downloaded_count += 1
            job.percent = int((downloaded_count / total_tracks) * 95)
            info = d.get('info_dict', {})
            artist = info.get('artist')
            track = info.get('track') or info.get('title')
            job.label = f"Processing {downloaded_count}/{total_tracks}: {artist} - {track}"

    with TemporaryDirectory() as temp_save_path_str:
        temp_save_path = Path(temp_save_path_str)
        try:
            if album_details and album_details.get('thumbnails'):
                try:
                    thumb_url = album_details['thumbnails'][-1]['url']
                    high_res_url = get_high_res_thumbnail_url(thumb_url)
                    logging.info(f"Downloading high-res album art from: {high_res_url}")
                    img_data = requests.get(high_res_url, timeout=30).content
                    (temp_save_path / 'album_cover.jpg').write_bytes(img_data)
                except Exception as e:
                    logging.warning(f"Failed to pre-download high-res album art: {e}")

            playlist_url = f"https://youtube.com/playlist?list={playlist_id}"
            output_template = {
                'default': str(temp_save_path / '%(artist)s - %(track)s.%(ext)s'),
                'pl_thumbnail': str(temp_save_path / 'cover'),
                'thumbnail': ''
            }
            items_to_download = ",".join(map(str, track_indices))

            ydl_opts = {
                'format': 'bestaudio/best',
                'postprocessors': [
                    {
                        'key': 'FFmpegExtractAudio',
                        'nopostoverwrites': False,
                        'preferredcodec': audio_format,
                        'preferredquality': '0'
                    },
                    {
                        'key': 'FFmpegConcat',
                        'only_multi_video': True,
                        'when': 'playlist'
                    }
                ],
                'outtmpl': output_template,
                'playlist_items': items_to_download,
                'writethumbnail': True,
                'progress_hooks': [progress_hook],
                'quiet': True,
                'no_warnings': True,
                'noprogress': True,
            }
            # NOTE: ffmpeg is expected on PATH (installed in the container). The
            # desktop app's PyInstaller _MEIPASS ffmpeg_location branch is dropped.

            job.label = "Preparing to download..."
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.add_post_processor(TagAudioPP(ydl, str(final_dir), album_details), when='post_process')
                logging.info("Starting yt-dlp download")
                ydl.download([playlist_url])
                logging.info("Finished yt-dlp download")

            job.files = sorted(
                [p for p in final_dir.iterdir() if p.suffix.lower() in AUDIO_EXTS]
            )
            job.percent = 100
            job.label = f"Successfully downloaded {len(job.files)} track(s)!"
            logging.info(job.label)
            job.status = "done"

        except CancelledError:
            logging.info("Download was cancelled by the user.")
            job.label = "Download cancelled."
            job.status = "cancelled"
        except Exception:
            import traceback
            tb = traceback.format_exc()
            logging.error(f"An error occurred during processing:\n{tb}")
            job.error = tb
            job.label = "An error occurred during processing."
            job.status = "error"
