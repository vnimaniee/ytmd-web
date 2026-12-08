// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { useStore, type AlbumDetails as AlbumDetailsType } from '../store'
import AlbumDetails from './AlbumDetails'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

const album: AlbumDetailsType = {
  title: 'Test Album',
  year: '2025',
  audioPlaylistId: 'OLAK5uy_test',
  artists: [{ name: 'Test Artist' }],
  thumbnails: [
    { url: 'https://yt3.googleusercontent.com/cover=w120-h120-l90-rj', width: 120, height: 120 },
    { url: 'https://yt3.googleusercontent.com/cover=w544-h544-l90-rj', width: 544, height: 544 },
  ],
}

beforeEach(() => {
  useStore.setState(useStore.getInitialState(), true)
})
afterEach(cleanup)

describe('AlbumDetails', () => {
  it('renders album art through the backend proxy with no-referrer policy', () => {
    useStore.getState().setAlbum(album, 'MPRE_test')
    render(<AlbumDetails />)

    const img = screen.getByRole('img', { name: 'Test Album' }) as HTMLImageElement
    expect(img.getAttribute('src')).toBe(
      api.artUrl('https://yt3.googleusercontent.com/cover=w544-h544-l90-rj'),
    )
    expect(img.getAttribute('referrerpolicy')).toBe('no-referrer')
  })

  it('falls back to placeholder when the image fails to load and resets on album change', () => {
    useStore.getState().setAlbum(album, 'MPRE_test')
    render(<AlbumDetails />)

    const img = screen.getByRole('img', { name: 'Test Album' })
    fireEvent.error(img)

    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByText('album.imageNotAvailable')).toBeTruthy()

    act(() => {
      useStore.getState().setAlbum(
        {
          ...album,
          title: 'Second Album',
          thumbnails: [{ url: 'https://yt3.googleusercontent.com/other=w544-h544-l90-rj' }],
        },
        'MPRE_other',
      )
    })

    const nextImg = screen.getByRole('img', { name: 'Second Album' })
    expect(nextImg.getAttribute('src')).toBe(
      api.artUrl('https://yt3.googleusercontent.com/other=w544-h544-l90-rj'),
    )
  })

  it('renders placeholder when thumbnails are missing', () => {
    useStore.getState().setAlbum({ ...album, thumbnails: [] }, 'MPRE_test')
    render(<AlbumDetails />)

    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByText('album.imageNotAvailable')).toBeTruthy()
  })
})
