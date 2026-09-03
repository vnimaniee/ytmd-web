import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

export default function ResultsTable() {
  const { t } = useTranslation()
  const results = useStore((s) => s.results)
  const searched = useStore((s) => s.searched)
  const lang = useStore((s) => s.lang)
  const selectedBrowseId = useStore((s) => s.selectedBrowseId)
  const setAlbum = useStore((s) => s.setAlbum)
  const setLoadingAlbum = useStore((s) => s.setLoadingAlbum)
  const setError = useStore((s) => s.setError)

  const select = async (browseId: string | null) => {
    if (!browseId) return
    setLoadingAlbum(true)
    setError(null)
    try {
      const album = await api.album(browseId, lang)
      setAlbum(album, browseId)
    } catch (e) {
      setError((e as Error).message || 'Failed to load album')
      setAlbum(null, null)
    } finally {
      setLoadingAlbum(false)
    }
  }

  if (searched && !results.length) {
    return <div className="empty-state">{t('search.noResults')}</div>
  }

  return (
    <div className="results">
      <table>
        <thead>
          <tr>
            <th>{t('table.title')}</th>
            <th>{t('table.artist')}</th>
            <th className="col-year">{t('table.year')}</th>
            <th className="col-type">{t('table.type')}</th>
          </tr>
        </thead>
        <tbody>
          {results.map((r, i) => (
            <tr
              key={(r.browseId || '') + i}
              className={r.browseId === selectedBrowseId ? 'selected' : ''}
              onClick={() => select(r.browseId)}
            >
              <td title={r.title}>{r.title}</td>
              <td title={r.artists}>{r.artists}</td>
              <td className="col-year">{r.year}</td>
              <td className="col-type">{r.type}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
