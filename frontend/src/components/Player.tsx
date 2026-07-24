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

  if (!nowPlaying) return null

  // Adjacent track in the current album. Only meaningful while the album that
  // owns the playing track is still open; otherwise there is no prev/next.
  const neighbor = (dir: -1 | 1): NowPlaying | null => {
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
