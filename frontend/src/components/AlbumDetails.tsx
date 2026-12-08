import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../api/client'
import { useStore } from '../store'

// Quality presets for the album art. Google's image CDN serves a resized
// variant via a `=w{W}-h{H}` suffix; `=s0` returns the original (it never
// upscales beyond the source, so this is the true max resolution).
const ART_PRESETS = [
  { key: 'low', size: 226, labelKey: 'album.qualityLow' },
  { key: 'medium', size: 544, labelKey: 'album.qualityMedium' },
  { key: 'high', size: 1200, labelKey: 'album.qualityHigh' },
  { key: 'original', size: 0, labelKey: 'album.qualityOriginal' },
] as const

function artUrlAtSize(url: string, size: number): string {
  const base = url.includes('=') ? url.split('=')[0] : url
  return size > 0 ? `${base}=w${size}-h${size}-l90-rj` : `${base}=s0`
}

export default function AlbumDetails() {
  const { t } = useTranslation()
  const album = useStore((s) => s.album)
  const loading = useStore((s) => s.loadingAlbum)
  const [quality, setQuality] = useState<string>('high')
  const [imgError, setImgError] = useState<boolean>(false)

  const thumbs = (album?.thumbnails || []).filter((th) => th.url)
  const art = thumbs.length ? thumbs[thumbs.length - 1].url : null

  useEffect(() => {
    setImgError(false)
  }, [art])

  if (loading) return <div className="album-details center muted">{t('album.loading')}</div>
  if (!album) return <div className="album-details center muted">{t('album.selectPrompt')}</div>

  const artists = (album.artists || []).map((a) => a.name).join(', ')
  const playlistUrl = album.audioPlaylistId
    ? `https://youtube.com/playlist?list=${album.audioPlaylistId}`
    : null

  const openArt = () => {
    if (!art) return
    const preset = ART_PRESETS.find((p) => p.key === quality) ?? ART_PRESETS[ART_PRESETS.length - 1]
    window.open(api.artUrl(artUrlAtSize(art, preset.size)), '_blank', 'noopener,noreferrer')
  }

  return (
    <div className="album-details">
      {art && !imgError ? (
        <img
          className="album-art"
          src={api.artUrl(art)}
          alt={album.title}
          referrerPolicy="no-referrer"
          onError={() => setImgError(true)}
        />
      ) : (
        <div className="album-art placeholder">{t('album.imageNotAvailable')}</div>
      )}
      <h2 className="album-title">
        {playlistUrl ? (
          <a href={playlistUrl} target="_blank" rel="noreferrer">
            {album.title}
          </a>
        ) : (
          album.title
        )}
      </h2>
      <div className="album-artist">{artists}</div>
      <div className="album-year">{album.year ?? ''}</div>
      {art && (
        <div className="album-art-actions">
          <label className="art-quality">
            {t('album.artQuality')}
            <select value={quality} onChange={(e) => setQuality(e.target.value)}>
              {ART_PRESETS.map((p) => (
                <option key={p.key} value={p.key}>
                  {t(p.labelKey)}
                  {p.size ? ` (${p.size}px)` : ''}
                </option>
              ))}
            </select>
          </label>
          <button className="btn-ghost" onClick={openArt}>
            {t('album.openArt')}
          </button>
        </div>
      )}
      {!album.audioPlaylistId && <div className="warn">{t('album.notAvailable')}</div>}
    </div>
  )
}
