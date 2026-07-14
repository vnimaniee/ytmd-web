import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from './store'
import { api } from './api/client'
import LoginPage from './components/LoginPage'
import SearchBar from './components/SearchBar'
import ResultsTable from './components/ResultsTable'
import AlbumDetails from './components/AlbumDetails'
import Tracklist from './components/Tracklist'
import DownloadControls from './components/DownloadControls'
import ProgressModal from './components/ProgressModal'

export default function App() {
  const { t, i18n } = useTranslation()
  const authed = useStore((s) => s.authed)
  const setAuthed = useStore((s) => s.setAuthed)
  const error = useStore((s) => s.error)
  const setError = useStore((s) => s.setError)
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
          <ResultsTable />
        </section>
        <section className="right panel">
          <AlbumDetails />
          <Tracklist />
          <DownloadControls />
        </section>
      </main>

      <ProgressModal />

      {versions && (
        <footer className="footer muted">
          {versions.app && <span>v{versions.app}</span>}
          {versions['yt-dlp'] && <span>yt-dlp {versions['yt-dlp']}</span>}
          {versions.ytmusicapi && <span>ytmusicapi {versions.ytmusicapi}</span>}
        </footer>
      )}
    </div>
  )
}
