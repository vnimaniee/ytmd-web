import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

export default function ArtistResults() {
  const { t } = useTranslation()
  const artists = useStore((s) => s.artists)
  const searched = useStore((s) => s.searched)
  const lang = useStore((s) => s.lang)
  const setResults = useStore((s) => s.setResults)
  const setSelectedArtistId = useStore((s) => s.setSelectedArtistId)
  const setAlbum = useStore((s) => s.setAlbum)
  const setError = useStore((s) => s.setError)

  const [loadingId, setLoadingId] = useState<string | null>(null)

  const openArtist = async (browseId: string) => {
    setLoadingId(browseId)
    setError(null)
    setAlbum(null, null)
    try {
      const r = await api.artistAlbums(browseId, lang)
      setResults(r.results || [])
      setSelectedArtistId(browseId)
    } catch (e) {
      setError((e as Error).message || 'Failed to load discography')
    } finally {
      setLoadingId(null)
    }
  }

  if (!artists.length) {
    if (searched) return <div className="empty-state">{t('search.noResults')}</div>
    return null
  }

  return (
    <ul className="artist-list">
      {artists.map((a) => (
        <li
          key={a.browseId}
          className={loadingId === a.browseId ? 'loading' : ''}
          onClick={() => openArtist(a.browseId)}
        >
          {a.thumbnail ? (
            <img
              src={api.artUrl(a.thumbnail)}
              alt=""
              className="artist-thumb"
              loading="lazy"
              referrerPolicy="no-referrer"
            />
          ) : (
            <span className="artist-thumb placeholder" aria-hidden="true" />
          )}
          <span className="artist-name" title={a.name}>
            {a.name}
          </span>
        </li>
      ))}
    </ul>
  )
}
