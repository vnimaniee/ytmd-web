import { create } from 'zustand'

export interface SearchResult {
  browseId: string | null
  title: string
  artists: string
  year: string
  type: string
}

export type SearchMode = 'album' | 'artist'
export interface ArtistResult {
  browseId: string
  name: string
  thumbnail: string | null
}

export interface Thumbnail { url: string; width?: number; height?: number }
export interface Artist { name: string; id?: string | null }
export interface Track {
  title: string
  artists?: Artist[] | null
  duration?: string | null
}

// Tracks are streamed by (audioPlaylistId, 1-based index) — unauthenticated
// ytmusicapi returns null per-track videoIds, so we reuse the playlist model
// the download path already relies on.
export interface NowPlaying {
  playlistId: string
  index: number // 1-based track index within the current album
  title: string
  artist: string
}

export interface AlbumDetails {
  title: string
  type?: string
  year?: string | number
  trackCount?: number
  audioPlaylistId?: string | null
  thumbnails?: Thumbnail[]
  artists?: Artist[]
  tracks?: Track[]
}

export type JobStatus = 'idle' | 'running' | 'done' | 'error' | 'cancelled'
export interface JobState {
  id: string
  percent: number
  label: string
  status: JobStatus
  error?: string
}

interface AppState {
  authed: boolean | null // null = not yet checked
  setAuthed: (v: boolean | null) => void

  lang: string // ytmusicapi search language
  setLang: (l: string) => void

  // 'album' searches releases directly; 'artist' searches artists, then their
  // discography (which surfaces 1-track singles that album search omits).
  mode: SearchMode
  setMode: (m: SearchMode) => void

  results: SearchResult[]
  setResults: (r: SearchResult[]) => void

  artists: ArtistResult[]
  setArtists: (a: ArtistResult[]) => void

  // True once a query has actually completed, so an empty list can be shown as
  // "no results" instead of the untouched initial state.
  searched: boolean
  setSearched: (v: boolean) => void

  selectedArtistId: string | null
  setSelectedArtistId: (id: string | null) => void

  loadingAlbum: boolean
  setLoadingAlbum: (v: boolean) => void

  selectedBrowseId: string | null
  album: AlbumDetails | null
  setAlbum: (a: AlbumDetails | null, browseId: string | null) => void

  selected: number[] // 1-based playlist indices
  toggleTrack: (i: number) => void
  setAllTracks: (indices: number[], on: boolean) => void

  format: string
  setFormat: (f: string) => void

  job: JobState | null
  setJob: (j: JobState | null) => void

  nowPlaying: NowPlaying | null
  setNowPlaying: (n: NowPlaying | null) => void

  error: string | null
  setError: (e: string | null) => void
}

const defaultLang =
  typeof navigator !== 'undefined' && navigator.language && navigator.language.startsWith('ko')
    ? 'ko'
    : 'en'

export const useStore = create<AppState>((set) => ({
  authed: null,
  setAuthed: (v) => set({ authed: v }),

  lang: defaultLang,
  setLang: (l) => set({ lang: l }),

  mode: 'album',
  setMode: (m) => set({ mode: m }),

  results: [],
  setResults: (r) => set({ results: r }),

  artists: [],
  setArtists: (a) => set({ artists: a }),

  searched: false,
  setSearched: (v) => set({ searched: v }),

  selectedArtistId: null,
  setSelectedArtistId: (id) => set({ selectedArtistId: id }),

  loadingAlbum: false,
  setLoadingAlbum: (v) => set({ loadingAlbum: v }),

  selectedBrowseId: null,
  album: null,
  setAlbum: (a, browseId) => set({ album: a, selectedBrowseId: browseId, selected: [] }),

  selected: [],
  toggleTrack: (i) =>
    set((s) => ({
      selected: s.selected.includes(i) ? s.selected.filter((x) => x !== i) : [...s.selected, i],
    })),
  setAllTracks: (indices, on) => set({ selected: on ? [...indices] : [] }),

  format: 'mp3',
  setFormat: (f) => set({ format: f }),

  job: null,
  setJob: (j) => set({ job: j }),

  nowPlaying: null,
  setNowPlaying: (n) => set({ nowPlaying: n }),

  error: null,
  setError: (e) => set({ error: e }),
}))
