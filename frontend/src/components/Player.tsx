import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore, type NowPlaying } from '../store'
import { api } from '../api/client'

interface StreamInfo {
  codec: string | null
  bitrate: number | null // kbps
  ext: string | null
  sampleRate: number | null // Hz
  channels: number | null
}

function fmt(sec: number): string {
  if (!isFinite(sec) || sec < 0) return '0:00'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

// e.g. "opus · 153 kbps · 48 kHz · stereo"
function fmtInfo(info: StreamInfo): string {
  const parts: string[] = []
  if (info.codec) parts.push(info.codec)
  if (info.bitrate) parts.push(`${info.bitrate} kbps`)
  if (info.sampleRate) parts.push(`${(info.sampleRate / 1000).toFixed(info.sampleRate % 1000 ? 1 : 0)} kHz`)
  if (info.channels === 1) parts.push('mono')
  else if (info.channels === 2) parts.push('stereo')
  else if (info.channels) parts.push(`${info.channels}ch`)
  return parts.join(' · ')
}

export default function Player() {
  const { t } = useTranslation()
  const album = useStore((s) => s.album)
  const nowPlaying = useStore((s) => s.nowPlaying)
  const setNowPlaying = useStore((s) => s.setNowPlaying)

  const audioRef = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [current, setCurrent] = useState(0)
  const [duration, setDuration] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [info, setInfo] = useState<StreamInfo | null>(null)
  // Scrubbing: while dragging the bar, show the drag position but keep playing
  // from the old spot; the seek is applied only on release.
  const [seeking, setSeeking] = useState(false)
  const [seekValue, setSeekValue] = useState(0)

  const playlistId = nowPlaying?.playlistId ?? null
  const trackIndex = nowPlaying?.index ?? null

  // Adjacent track in the current album. Only meaningful while the album that
  // owns the playing track is still open; otherwise there is no prev/next.
  const neighbor = (dir: -1 | 1): NowPlaying | null => {
    if (!nowPlaying) return null
    const tracks = album?.tracks
    if (!tracks || album?.audioPlaylistId !== nowPlaying.playlistId) return null
    const i = nowPlaying.index + dir // 1-based
    if (i < 1 || i > tracks.length) return null
    const tr = tracks[i - 1]
    const artist =
      tr.artists?.map((a) => a.name).join(', ') ||
      album?.artists?.map((a) => a.name).join(', ') ||
      ''
    return { playlistId: nowPlaying.playlistId, index: i, title: tr.title, artist }
  }

  const prev = neighbor(-1)
  const next = neighbor(1)

  // Keep the latest neighbours reachable from the (mount-time) media-session
  // action handlers without re-registering them on every render.
  const prevRef = useRef<NowPlaying | null>(null)
  const nextRef = useRef<NowPlaying | null>(null)
  prevRef.current = prev
  nextRef.current = next

  // Load + autoplay whenever the selected track changes.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio || !playlistId || !trackIndex) return
    setError(false)
    setCurrent(0)
    setDuration(0)
    setSeeking(false)
    setInfo(null)
    audio.src = api.streamUrl(playlistId, trackIndex)
    audio.load()
    audio.play().catch(() => {
      /* autoplay may be blocked; user can press play */
    })

    let cancelled = false
    api
      .streamInfo(playlistId, trackIndex)
      .then((i: StreamInfo) => !cancelled && setInfo(i))
      .catch(() => !cancelled && setInfo(null))
    return () => {
      cancelled = true
    }
  }, [playlistId, trackIndex])

  // --- Browser / OS media controls (Media Session API) --------------------
  // Show what's playing (title, artist, album, art) in Chrome's media hub,
  // the OS lock screen, keyboard media keys, etc.
  useEffect(() => {
    if (!('mediaSession' in navigator)) return
    if (!nowPlaying) {
      navigator.mediaSession.metadata = null
      return
    }
    const sameAlbum = album?.audioPlaylistId === nowPlaying.playlistId
    const artwork = (sameAlbum ? album?.thumbnails : undefined)
      ?.filter((th) => th.url)
      .map((th) => ({
        src: th.url,
        sizes: th.width && th.height ? `${th.width}x${th.height}` : undefined,
        type: '',
      }))
    navigator.mediaSession.metadata = new MediaMetadata({
      title: nowPlaying.title,
      artist: nowPlaying.artist,
      album: sameAlbum ? album?.title ?? '' : '',
      artwork: artwork ?? [],
    })
  }, [nowPlaying, album])

  // Register action handlers once; they read the latest neighbours via refs.
  useEffect(() => {
    if (!('mediaSession' in navigator)) return
    const ms = navigator.mediaSession
    const set = (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
      try {
        ms.setActionHandler(action, handler)
      } catch {
        /* action not supported by this browser */
      }
    }
    set('play', () => audioRef.current?.play())
    set('pause', () => audioRef.current?.pause())
    set('previoustrack', () => prevRef.current && setNowPlaying(prevRef.current))
    set('nexttrack', () => nextRef.current && setNowPlaying(nextRef.current))
    set('seekto', (d) => {
      const audio = audioRef.current
      if (audio && typeof d.seekTime === 'number') {
        audio.currentTime = d.seekTime
        setCurrent(d.seekTime)
      }
    })
    return () => {
      ;(['play', 'pause', 'previoustrack', 'nexttrack', 'seekto'] as MediaSessionAction[]).forEach(
        (a) => set(a, null),
      )
    }
  }, [setNowPlaying])

  // Reflect play/pause state and the playback position in the OS UI.
  useEffect(() => {
    if (!('mediaSession' in navigator)) return
    navigator.mediaSession.playbackState = nowPlaying ? (playing ? 'playing' : 'paused') : 'none'
  }, [playing, nowPlaying])

  useEffect(() => {
    if (!('mediaSession' in navigator) || !('setPositionState' in navigator.mediaSession)) return
    if (!nowPlaying || !duration || !isFinite(duration)) return
    try {
      navigator.mediaSession.setPositionState({
        duration,
        position: Math.min(current, duration),
        playbackRate: 1,
      })
    } catch {
      /* ignore invalid position state */
    }
  }, [current, duration, nowPlaying])

  if (!nowPlaying) return null

  const toggle = () => {
    const audio = audioRef.current
    if (!audio) return
    if (audio.paused) audio.play().catch(() => setError(true))
    else audio.pause()
  }

  // Dragging updates only the visual position (audio keeps playing).
  const onSeekChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSeeking(true)
    setSeekValue(Number(e.target.value))
  }
  // Releasing (mouse/touch/keyboard) commits the new position to the audio.
  const commitSeek = () => {
    if (!seeking) return
    const audio = audioRef.current
    if (audio) audio.currentTime = seekValue
    // Reflect the new position immediately: seeking a network stream can stall
    // `timeupdate` while it re-buffers, which would otherwise leave the bar
    // frozen at the old spot until playback resumes.
    setCurrent(seekValue)
    setSeeking(false)
  }

  const displayTime = seeking ? seekValue : current

  return (
    <div className="player">
      <audio
        ref={audioRef}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => !seeking && setCurrent(e.currentTarget.currentTime)}
        onSeeked={(e) => setCurrent(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onWaiting={() => setLoading(true)}
        onPlaying={() => setLoading(false)}
        onCanPlay={() => setLoading(false)}
        onEnded={() => (next ? setNowPlaying(next) : setPlaying(false))}
        onError={() => {
          setError(true)
          setLoading(false)
        }}
      />

      <div className="player-controls">
        <button
          type="button"
          className="player-btn"
          disabled={!prev}
          title={t('player.prev')}
          aria-label={t('player.prev')}
          onClick={() => prev && setNowPlaying(prev)}
        >
          ⏮
        </button>
        <button
          type="button"
          className="player-btn play"
          title={playing ? t('player.pause') : t('player.play')}
          aria-label={playing ? t('player.pause') : t('player.play')}
          onClick={toggle}
        >
          {playing ? '⏸' : '▶'}
        </button>
        <button
          type="button"
          className="player-btn"
          disabled={!next}
          title={t('player.next')}
          aria-label={t('player.next')}
          onClick={() => next && setNowPlaying(next)}
        >
          ⏭
        </button>
      </div>

      <div className="player-main">
        <div className="player-meta">
          <span className="player-title" title={nowPlaying.title}>
            {nowPlaying.title}
          </span>
          {nowPlaying.artist && <span className="player-artist">{nowPlaying.artist}</span>}
          {info && fmtInfo(info) && (
            <span className="player-codec" title={info.ext || undefined}>
              {fmtInfo(info)}
            </span>
          )}
        </div>
        <div className="player-seek">
          <span className="player-time">{fmt(displayTime)}</span>
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={0.1}
            value={displayTime}
            onChange={onSeekChange}
            onMouseUp={commitSeek}
            onTouchEnd={commitSeek}
            onKeyUp={commitSeek}
            disabled={!duration}
            aria-label={t('player.play')}
          />
          <span className="player-time">{fmt(duration)}</span>
        </div>
        {error && <div className="player-error">{t('player.error')}</div>}
        {loading && !error && <div className="player-status">{t('player.loading')}</div>}
      </div>

      <button
        type="button"
        className="player-btn close"
        title={t('player.close')}
        aria-label={t('player.close')}
        onClick={() => setNowPlaying(null)}
      >
        ✕
      </button>
    </div>
  )
}
