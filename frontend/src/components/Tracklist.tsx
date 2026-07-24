import { useTranslation } from 'react-i18next'
import { useStore } from '../store'

export default function Tracklist() {
  const { t } = useTranslation()
  const album = useStore((s) => s.album)
  const selected = useStore((s) => s.selected)
  const toggleTrack = useStore((s) => s.toggleTrack)
  const setAllTracks = useStore((s) => s.setAllTracks)
  const nowPlaying = useStore((s) => s.nowPlaying)
  const setNowPlaying = useStore((s) => s.setNowPlaying)

  if (!album || !album.tracks?.length) return null

  const downloadable = !!album.audioPlaylistId
  const allIndices = album.tracks.map((_, i) => i + 1)
  const allChecked = downloadable && selected.length === allIndices.length && allIndices.length > 0
  const someChecked = selected.length > 0 && !allChecked

  return (
    <div className="tracklist">
      <table>
        <thead>
          <tr>
            <th className="col-play"></th>
            <th className="col-check">
              <input
                type="checkbox"
                disabled={!downloadable}
                ref={(el) => {
                  if (el) el.indeterminate = someChecked
                }}
                checked={allChecked}
                onChange={(e) => setAllTracks(allIndices, e.target.checked)}
              />
            </th>
            <th className="col-num">#</th>
            <th>{t('table.title')}</th>
            <th className="col-dur">{t('table.duration')}</th>
          </tr>
        </thead>
        <tbody>
          {album.tracks.map((tr, i) => {
            const idx = i + 1
            const playlistId = album.audioPlaylistId
            const isPlaying = !!playlistId && nowPlaying?.playlistId === playlistId && nowPlaying?.index === idx
            const artist =
              tr.artists?.map((a) => a.name).join(', ') ||
              album.artists?.map((a) => a.name).join(', ') ||
              ''
            return (
              <tr
                key={idx}
                className={`${!downloadable ? 'disabled' : ''}${isPlaying ? ' playing' : ''}`}
                title={!downloadable ? t('album.notAvailable') : tr.title}
              >
                <td className="col-play">
                  <button
                    type="button"
                    className="play-btn"
                    disabled={!playlistId}
                    title={t('player.play')}
                    aria-label={t('player.play')}
                    onClick={() =>
                      playlistId &&
                      setNowPlaying({ playlistId, index: idx, title: tr.title, artist })
                    }
                  >
                    {isPlaying ? '♪' : '▶'}
                  </button>
                </td>
                <td className="col-check">
                  <input
                    type="checkbox"
                    disabled={!downloadable}
                    checked={selected.includes(idx)}
                    onChange={() => toggleTrack(idx)}
                  />
                </td>
                <td className="col-num">{idx}</td>
                <td title={tr.title}>{tr.title}</td>
                <td className="col-dur">{tr.duration || ''}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
