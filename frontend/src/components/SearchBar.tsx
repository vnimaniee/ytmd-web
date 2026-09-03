import { useEffect, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore, type SearchMode } from '../store'
import { api } from '../api/client'

const FALLBACK_LANGS = [
  'zh_TW', 'tr', 'hi', 'es', 'ar', 'de', 'fr', 'it',
  'nl', 'ja', 'ur', 'ko', 'zh_CN', 'pt', 'en', 'ru',
]

export default function SearchBar() {
  const { t } = useTranslation()
  const lang = useStore((s) => s.lang)
  const setLang = useStore((s) => s.setLang)
  const mode = useStore((s) => s.mode)
  const setMode = useStore((s) => s.setMode)
  const setResults = useStore((s) => s.setResults)
  const setArtists = useStore((s) => s.setArtists)
  const setSearched = useStore((s) => s.setSearched)
  const setSelectedArtistId = useStore((s) => s.setSelectedArtistId)
  const setAlbum = useStore((s) => s.setAlbum)
  const setLoadingAlbum = useStore((s) => s.setLoadingAlbum)
  const setError = useStore((s) => s.setError)

  const [q, setQ] = useState('')
  const [langs, setLangs] = useState<string[]>(FALLBACK_LANGS)
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    api
      .languages()
      .then((r) => {
        if (r.languages?.length) setLangs(r.languages)
      })
      .catch(() => {})
  }, [])

  const clearResults = () => {
    setResults([])
    setArtists([])
    setSearched(false)
    setSelectedArtistId(null)
    setAlbum(null, null)
  }

  const switchMode = (m: SearchMode) => {
    if (m === mode) return
    setMode(m)
    clearResults()
    setError(null)
  }

  // A pasted YT Music link or raw album/playlist/video id. Single-track singles
  // are missing from album search, so we let users reach them by link/id and
  // reuse the normal album -> download flow via /api/resolve.
  const looksLikeUrlOrId = (s: string) =>
    /music\.youtube\.com|youtu\.?be|^MPRE[\w-]+$|OLAK5uy_/.test(s)

  const loadByUrlOrId = async (value: string) => {
    setSearching(true)
    setError(null)
    clearResults()
    setLoadingAlbum(true)
    try {
      const { browseId } = await api.resolve(value, lang)
      const album = await api.album(browseId, lang)
      setAlbum(album, browseId)
    } catch (e) {
      setError((e as Error).message || t('search.resolveError'))
    } finally {
      setLoadingAlbum(false)
      setSearching(false)
    }
  }

  const doSearch = async () => {
    const value = q.trim()
    if (!value) return
    if (looksLikeUrlOrId(value)) {
      loadByUrlOrId(value)
      return
    }
    setSearching(true)
    setError(null)
    clearResults()
    try {
      if (mode === 'artist') {
        const r = await api.artists(value, lang)
        setArtists(r.results || [])
      } else {
        const r = await api.search(value, lang)
        setResults(r.results || [])
      }
      setSearched(true)
    } catch (e) {
      setError((e as Error).message || 'Search failed')
    } finally {
      setSearching(false)
    }
  }

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') doSearch()
  }

  return (
    <div className="searchbar-wrap">
      <div className="search-modes" role="tablist">
        <button
          role="tab"
          aria-selected={mode === 'album'}
          className={mode === 'album' ? 'active' : ''}
          onClick={() => switchMode('album')}
        >
          {t('search.modeAlbum')}
        </button>
        <button
          role="tab"
          aria-selected={mode === 'artist'}
          className={mode === 'artist' ? 'active' : ''}
          onClick={() => switchMode('artist')}
        >
          {t('search.modeArtist')}
        </button>
      </div>
      <div className="searchbar">
        <input
          value={q}
          placeholder={mode === 'artist' ? t('search.artistPlaceholder') : t('search.placeholder')}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKey}
        />
        <select value={lang} onChange={(e) => setLang(e.target.value)} title="Search language">
          {langs.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
        <button onClick={doSearch} disabled={searching}>
          {searching ? t('search.searching') : t('search.button')}
        </button>
      </div>
      {mode === 'album' && <p className="search-hint">{t('search.singleHint')}</p>}
    </div>
  )
}
