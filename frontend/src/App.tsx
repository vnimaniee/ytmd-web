import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from './store'
import { api } from './api/client'
import LoginPage from './components/LoginPage'
import SearchBar from './components/SearchBar'
import ResultsTable from './components/ResultsTable'
import ArtistResults from './components/ArtistResults'
import AlbumDetails from './components/AlbumDetails'
import Tracklist from './components/Tracklist'
import DownloadControls from './components/DownloadControls'
import ProgressModal from './components/ProgressModal'
import Player from './components/Player'

export default function App() {
  const { t, i18n } = useTranslation()
  const authed = useStore((s) => s.authed)
  const setAuthed = useStore((s) => s.setAuthed)
  const error = useStore((s) => s.error)
  const setError = useStore((s) => s.setError)
  const mode = useStore((s) => s.mode)
  const selectedArtistId = useStore((s) => s.selectedArtistId)
  const setSelectedArtistId = useStore((s) => s.setSelectedArtistId)
  const setResults = useStore((s) => s.setResults)
  const setAlbum = useStore((s) => s.setAlbum)
  const [versions, setVersions] = useState<Record<string, string | null> | null>(null)

  useEffect(() => {
    api
      .me()
      .then((r) => setAuthed(!!r.authenticated))
      .catch(() => setAuthed(false))

    api
      .versions()
      .then(setVersions)
      .catch(() => setVersions(null))

    const onUnauth = () => setAuthed(false)
    window.addEventListener('unauthorized', onUnauth)
    return () => window.removeEventListener('unauthorized', onUnauth)
  }, [setAuthed])

  if (authed === null) return <div className="center muted">…</div>
  if (!authed) return <LoginPage />

  const uiLang = i18n.language?.startsWith('ko') ? 'ko' : 'en'

  return (
    <div className="app">
      <header className="topbar">
        <h1>{t('appTitle')}</h1>
        <div className="topbar-right">
          <select value={uiLang} onChange={(e) => i18n.changeLanguage(e.target.value)} title="UI language">
            <option value="en">EN</option>
            <option value="ko">한국어</option>
          </select>
          <button
            className="btn-ghost"
            onClick={async () => {
              try {
                await api.logout()
              } finally {
                setAuthed(false)
              }
            }}
          >
            {t('logout')}
          </button>
        </div>
      </header>

      {error && (
        <div className="error-banner" onClick={() => setError(null)} title="dismiss">
          {error}
        </div>
      )}

      <main className="layout">
        <section className="left panel">
          <SearchBar />
          {mode === 'artist' && !selectedArtistId ? (
            <ArtistResults />
          ) : (
            <>
              {mode === 'artist' && selectedArtistId && (
                <button
                  className="btn-ghost back-artists"
                  onClick={() => {
                    setSelectedArtistId(null)
                    setResults([])
                    setAlbum(null, null)
                  }}
                >
                  {t('artist.backToList')}
                </button>
              )}
              <ResultsTable />
            </>
          )}
        </section>
        <section className="right panel">
          <AlbumDetails />
          <Tracklist />
          <DownloadControls />
        </section>
      </main>

      <ProgressModal />

      <Player />

      {versions && (
        <footer className="footer muted">
          {versions.app && (
            <a
              href="https://github.com/vnimaniee/ytmd-web"
              target="_blank"
              rel="noopener noreferrer"
            >
              v{versions.app}
            </a>
          )}
          {versions['yt-dlp'] && (
            <a
              href="https://pypi.org/project/yt-dlp/"
              target="_blank"
              rel="noopener noreferrer"
            >
              yt-dlp {versions['yt-dlp']}
            </a>
          )}
          {versions.ytmusicapi && (
            <a
              href="https://pypi.org/project/ytmusicapi/"
              target="_blank"
              rel="noopener noreferrer"
            >
              ytmusicapi {versions.ytmusicapi}
            </a>
          )}
        </footer>
      )}
    </div>
  )
}
