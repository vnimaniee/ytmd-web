const BASE = '/api'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

interface ReqOpts extends RequestInit {
  // When true (default), a 401 dispatches a global 'unauthorized' event so the
  // app can drop back to the login screen. Disabled for the login call itself.
  signalUnauthorized?: boolean
}

async function req(path: string, opts: ReqOpts = {}): Promise<Response> {
  const { signalUnauthorized = true, headers, ...rest } = opts
  const res = await fetch(BASE + path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(headers || {}) },
    ...rest,
  })
  if (res.status === 401) {
    if (signalUnauthorized) window.dispatchEvent(new CustomEvent('unauthorized'))
    throw new ApiError('Unauthorized', 401)
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json()).detail || detail
    } catch {
      /* ignore */
    }
    throw new ApiError(detail, res.status)
  }
  return res
}

export const api = {
  me: () => req('/auth/me', { signalUnauthorized: false }).then((r) => r.json()),
  login: (username: string, password: string) =>
    req('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
      signalUnauthorized: false,
    }).then((r) => r.json()),
  logout: () => req('/auth/logout', { method: 'POST' }).then((r) => r.json()),
  versions: () => req('/versions', { signalUnauthorized: false }).then((r) => r.json()),
  languages: () => req('/languages').then((r) => r.json()),
  search: (q: string, lang: string) =>
    req(`/search?q=${encodeURIComponent(q)}&lang=${encodeURIComponent(lang)}`).then((r) => r.json()),
  artists: (q: string, lang: string) =>
    req(`/artists?q=${encodeURIComponent(q)}&lang=${encodeURIComponent(lang)}`).then((r) => r.json()),
  artistAlbums: (channelId: string, lang: string) =>
    req(`/artist/${encodeURIComponent(channelId)}/albums?lang=${encodeURIComponent(lang)}`).then((r) =>
      r.json(),
    ),
  album: (browseId: string, lang: string) =>
    req(`/album/${encodeURIComponent(browseId)}?lang=${encodeURIComponent(lang)}`).then((r) => r.json()),
  artUrl: (url: string) => `${BASE}/art?url=${encodeURIComponent(url)}`,
  resolve: (url: string, lang: string) =>
    req(`/resolve?url=${encodeURIComponent(url)}&lang=${encodeURIComponent(lang)}`).then((r) => r.json()),
  startDownload: (body: unknown) =>
    req('/download', { method: 'POST', body: JSON.stringify(body) }).then((r) => r.json()),
  cancel: (jobId: string) => req(`/download/${jobId}/cancel`, { method: 'POST' }).then((r) => r.json()),
  resultUrl: (jobId: string) => `${BASE}/download/${jobId}/result`,
  eventsUrl: (jobId: string) => `${BASE}/download/${jobId}/events`,
  streamUrl: (playlistId: string, index: number) =>
    `${BASE}/stream/${encodeURIComponent(playlistId)}/${index}`,
  streamInfo: (playlistId: string, index: number) =>
    req(`/stream/${encodeURIComponent(playlistId)}/${index}/info`).then((r) => r.json()),
}
