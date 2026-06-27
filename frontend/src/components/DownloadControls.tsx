import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

const FORMATS = ['mp3', 'flac', 'wav', 'm4a', 'opus']

export default function DownloadControls() {
  const { t } = useTranslation()
  const album = useStore((s) => s.album)
  const selected = useStore((s) => s.selected)
  const format = useStore((s) => s.format)
  const setFormat = useStore((s) => s.setFormat)
  const lang = useStore((s) => s.lang)
  const selectedBrowseId = useStore((s) => s.selectedBrowseId)
  const setJob = useStore((s) => s.setJob)
  const setError = useStore((s) => s.setError)

  const canDownload = !!album?.audioPlaylistId && selected.length > 0

  const start = async () => {
    if (!canDownload || !album) return
    setError(null)
    try {
      const body = {
        playlistId: album.audioPlaylistId,
        trackIndices: [...selected].sort((a, b) => a - b),
        format,
        browseId: selectedBrowseId,
        lang,
        albumDetails: album,
      }
      const r = await api.startDownload(body)
      setJob({ id: r.jobId, percent: 0, label: t('progress.preparing'), status: 'running' })
    } catch (e) {
      setError((e as Error).message || 'Download failed')
    }
  }

  if (!album) return null

  return (
    <div className="download-controls">
      <label>{t('controls.format')}</label>
      <select value={format} onChange={(e) => setFormat(e.target.value)}>
        {FORMATS.map((f) => (
          <option key={f} value={f}>
            {f}
          </option>
        ))}
      </select>
      <button disabled={!canDownload} onClick={start}>
        {t('controls.download')}
      </button>
    </div>
  )
}
