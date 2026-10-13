// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { useStore, type AlbumDetails } from '../store'
import DownloadControls from './DownloadControls'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const album: AlbumDetails = {
  title: 'Test Album',
  audioPlaylistId: 'OLAK5uy_test',
  tracks: [{ title: 'First' }, { title: 'Second' }, { title: 'Third' }],
}

beforeEach(() => {
  useStore.setState(useStore.getInitialState(), true)
  useStore.getState().setAlbum(album, 'MPRE_test')
  useStore.getState().setLang('ko')
})
afterEach(cleanup)

describe('download controls', () => {
  it('prevents downloads until a track is selected', async () => {
    const start = vi.spyOn(api, 'startDownload')
    render(<DownloadControls />)
    const button = screen.getByRole('button', { name: 'controls.download' })
    expect(button).toHaveProperty('disabled', true)
    await userEvent.click(button)
    expect(start).not.toHaveBeenCalled()
  })

  it('prevents downloads for albums without a playlist', () => {
    useStore.getState().setAlbum({ ...album, audioPlaylistId: null }, 'MPRE_test')
    useStore.getState().toggleTrack(1)
    render(<DownloadControls />)
    expect(screen.getByRole('button')).toHaveProperty('disabled', true)
  })

  it('submits sorted track indices, chosen format and metadata, then starts progress', async () => {
    const start = vi.spyOn(api, 'startDownload').mockResolvedValue({ jobId: 'job-123' })
    useStore.getState().setAllTracks([3, 1], true)
    render(<DownloadControls />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'flac')
    await userEvent.click(screen.getByRole('button'))
    expect(start).toHaveBeenCalledWith({
      playlistId: 'OLAK5uy_test', trackIndices: [1, 3], format: 'flac',
      browseId: 'MPRE_test', lang: 'ko', albumDetails: album,
    })
    await waitFor(() => expect(useStore.getState().job).toMatchObject({
      id: 'job-123', percent: 0, status: 'running',
    }))
    expect(useStore.getState().selected).toEqual([3, 1])
  })

  it('exposes a failed request without starting a progress job', async () => {
    vi.spyOn(api, 'startDownload').mockRejectedValue(new Error('Download unavailable'))
    useStore.getState().toggleTrack(1)
    render(<DownloadControls />)
    await userEvent.click(screen.getByRole('button'))
    await waitFor(() => expect(useStore.getState().error).toBe('Download unavailable'))
    expect(useStore.getState().job).toBeNull()
  })
})
