// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from './client'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

describe('API client', () => {
  it('sends credentials and safely encodes search parameters', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ results: [] })))
    expect(await api.search('음악 & live', 'ko')).toEqual({ results: [] })
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/search?q=${encodeURIComponent('음악 & live')}&lang=ko`,
      expect.objectContaining({ credentials: 'include' }),
    )
  })

  it('signals an expired session for protected requests', async () => {
    const dispatch = vi.spyOn(window, 'dispatchEvent')
    fetchMock.mockResolvedValue(new Response(null, { status: 401 }))
    await expect(api.languages()).rejects.toMatchObject({ message: 'Unauthorized', status: 401 })
    expect(dispatch).toHaveBeenCalledOnce()
    expect(dispatch.mock.calls[0][0].type).toBe('unauthorized')
  })

  it('reports failed login without triggering a global logout', async () => {
    const dispatch = vi.spyOn(window, 'dispatchEvent')
    fetchMock.mockResolvedValue(new Response(null, { status: 401 }))
    await expect(api.login('user', 'wrong-password')).rejects.toBeInstanceOf(ApiError)
    expect(fetchMock).toHaveBeenCalledWith('/api/auth/login', expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ username: 'user', password: 'wrong-password' }),
    }))
    expect(dispatch).not.toHaveBeenCalled()
  })

  it('preserves the backend error detail and status', async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ detail: 'Job not ready' }), { status: 409 }))
    await expect(api.cancel('job-id')).rejects.toMatchObject({ message: 'Job not ready', status: 409 })
  })

  it('handles non-JSON error responses from a proxy', async () => {
    fetchMock.mockResolvedValue(new Response('<html>Unavailable</html>', {
      status: 502, statusText: 'Bad Gateway',
    }))
    await expect(api.search('album', 'en')).rejects.toMatchObject({ message: 'Bad Gateway', status: 502 })
  })

  it('encodes pasted YouTube links without losing query parameters', async () => {
    const url = 'https://music.youtube.com/watch?v=12345678901&list=OLAK5uy_test'
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ browseId: 'MPRE_test' })))
    await api.resolve(url, 'ko')
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/resolve?url=${encodeURIComponent(url)}&lang=ko`, expect.anything(),
    )
  })
})
