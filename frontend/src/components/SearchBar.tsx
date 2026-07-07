import { useEffect, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

const FALLBACK_LANGS = [
  'zh_TW', 'tr', 'hi', 'es', 'ar', 'de', 'fr', 'it',
  'nl', 'ja', 'ur', 'ko', 'zh_CN', 'pt', 'en', 'ru',
]

export default function SearchBar() {
  const { t } = useTranslation()
  const lang = useStore((s) => s.lang)
  const setLang = useStore((s) => s.setLang)
  const setResults = useStore((s) => s.setResults)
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

  // A pasted YT Music link or raw album/playlist/video id. Single-track singles
  // are missing from album search, so we let users reach them by link/id and
  // reuse the normal album -> download flow via /api/resolve.
  const looksLikeUrlOrId = (s: string) =>
    /music\.youtube\.com|youtu\.?be|^MPRE[\w-]+$|OLAK5uy_/.test(s)

  const loadByUrlOrId = async (value: string) => {
    setSearching(true)
    setError(null)
    setResults([])
    setAlbum(null, null)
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
    setAlbum(null, null)
    try {
      const r = await api.search(value, lang)
      setResults(r.results || [])
    } catch (e) {
      setError((e as Error).message || 'Search failed')
      setResults([])
    } finally {
      setSearching(false)
    }
  }

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') doSearch()
  }

  return (
    <div className="searchbar">
      <input
        value={q}
        placeholder={t('search.placeholder')}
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
  )
}
