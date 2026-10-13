import { beforeEach, describe, expect, it } from 'vitest'
import { useStore } from './store'

beforeEach(() => useStore.setState(useStore.getInitialState(), true))

describe('track selection', () => {
  it('clears the previous selection when changing albums', () => {
    useStore.getState().setAlbum({ title: 'First' }, 'first')
    useStore.getState().toggleTrack(2)
    useStore.getState().setAlbum({ title: 'Second' }, 'second')
    expect(useStore.getState()).toMatchObject({
      album: { title: 'Second' }, selectedBrowseId: 'second', selected: [],
    })
  })

  it('toggles individual tracks without changing the other selected indices', () => {
    useStore.getState().toggleTrack(3)
    useStore.getState().toggleTrack(1)
    useStore.getState().toggleTrack(3)
    expect(useStore.getState().selected).toEqual([1])
  })

  it('selects all tracks using a copy and can clear the selection', () => {
    const indices = [1, 2, 3]
    useStore.getState().setAllTracks(indices, true)
    indices.push(4)
    expect(useStore.getState().selected).toEqual([1, 2, 3])
    useStore.getState().setAllTracks(indices, false)
    expect(useStore.getState().selected).toEqual([])
  })
})
