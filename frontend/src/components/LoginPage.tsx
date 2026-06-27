import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

export default function LoginPage() {
  const { t } = useTranslation()
  const setAuthed = useStore((s) => s.setAuthed)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      await api.login(username, password)
      setAuthed(true)
    } catch {
      setErr(t('login.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <h1>{t('appTitle')}</h1>
        <input
          placeholder={t('login.username')}
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoFocus
          autoComplete="username"
        />
        <input
          type="password"
          placeholder={t('login.password')}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />
        {err && <div className="err">{err}</div>}
        <button type="submit" disabled={busy}>
          {t('login.submit')}
        </button>
      </form>
    </div>
  )
}
