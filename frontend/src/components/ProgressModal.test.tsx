// @vitest-environment jsdom
import { StrictMode } from 'react'
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { useStore } from '../store'
import ProgressModal from './ProgressModal'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))

class FakeEventSource {
  static instances: FakeEventSource[] = []
  onmessage: ((event: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  close = vi.fn()

  constructor(readonly url: string, readonly options: EventSourceInit) {
    FakeEventSource.instances.push(this)
  }

  emit(data: unknown) {
    act(() => this.onmessage?.({ data: JSON.stringify(data) }))
  }
}

const navigate = vi.fn()
const startJob = (id = 'job-1') => useStore.getState().setJob({
  id, percent: 0, label: 'Preparing', status: 'running',
})

beforeEach(() => {
  useStore.setState(useStore.getInitialState(), true)
  FakeEventSource.instances = []
  vi.stubGlobal('EventSource', FakeEventSource)
  // Keep jsdom's DOM APIs, but observe attachment navigation without navigating.
  const location = { set href(value: string) { navigate(value) } }
  vi.stubGlobal('window', new Proxy(window, {
    get: (target, key) => key === 'location' ? location : Reflect.get(target, key, target),
  }))
})

afterEach(cleanup)

describe('download progress', () => {
  it('does not connect when there is no job', () => {
    const { container } = render(<ProgressModal />)
    expect(container.childElementCount).toBe(0)
    expect(FakeEventSource.instances).toHaveLength(0)
  })

  it('shows progress updates without reconnecting for the same job', () => {
    startJob()
    const { container } = render(<ProgressModal />)
    const events = FakeEventSource.instances[0]
    expect(events.url).toBe('/api/download/job-1/events')
    expect(events.options).toEqual({ withCredentials: true })

    events.emit({ percent: 35, label: 'Downloading track 2/3', status: 'running' })
    expect(screen.getByText('Downloading track 2/3 (35%)')).toBeTruthy()
    expect((container.querySelector('.progress-fill') as HTMLElement).style.width).toBe('35%')
    events.emit({ percent: 70, label: 'Tagging audio', status: 'running' })
    expect(screen.getByText('Tagging audio (70%)')).toBeTruthy()
    expect(FakeEventSource.instances).toHaveLength(1)
    expect(events.close).not.toHaveBeenCalled()
  })

  it('downloads the result only once even if completion arrives twice', () => {
    startJob()
    render(<ProgressModal />)
    const events = FakeEventSource.instances[0]
    const done = { percent: 100, label: 'Finished', status: 'done' }
    events.emit(done)
    events.emit(done) // A completion message already queued before close.

    expect(navigate).toHaveBeenCalledExactlyOnceWith('/api/download/job-1/result')
    expect(screen.getByRole('link', { name: 'progress.download' }).getAttribute('href'))
      .toBe('/api/download/job-1/result')
    expect(screen.queryByRole('button', { name: 'progress.cancel' })).toBeNull()
    expect(events.close).toHaveBeenCalled()
  })

  it('closes the old subscription and permits one download for each new job', () => {
    startJob()
    render(<ProgressModal />)
    const first = FakeEventSource.instances[0]
    first.emit({ percent: 100, label: 'Finished', status: 'done' })
    act(() => startJob('job-2'))
    const second = FakeEventSource.instances[1]
    expect(first.close).toHaveBeenCalled()
    expect(second.url).toBe('/api/download/job-2/events')
    second.emit({ percent: 100, label: 'Finished', status: 'done' })
    expect(navigate.mock.calls).toEqual([
      ['/api/download/job-1/result'], ['/api/download/job-2/result'],
    ])
  })

  it.each(['error', 'cancelled'] as const)('closes %s events without downloading and lets the user dismiss', async (status) => {
    startJob()
    render(<ProgressModal />)
    const events = FakeEventSource.instances[0]
    events.emit({ percent: 40, label: 'Stopped', status, error: status === 'error' ? 'Upstream unavailable' : undefined })

    expect(events.close).toHaveBeenCalled()
    expect(navigate).not.toHaveBeenCalled()
    expect(screen.getByText(`progress.${status}`)).toBeTruthy()
    if (status === 'error') expect(screen.getByText('Upstream unavailable')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'common.close' }))
    expect(useStore.getState().job).toBeNull()
    expect(screen.queryByRole('heading')).toBeNull()
  })

  it('requests cancellation and waits for the server event to confirm it', async () => {
    const cancel = vi.spyOn(api, 'cancel').mockResolvedValue({ cancelled: true })
    startJob()
    render(<ProgressModal />)
    await userEvent.click(screen.getByRole('button', { name: 'progress.cancel' }))
    expect(cancel).toHaveBeenCalledExactlyOnceWith('job-1')
    expect(useStore.getState().job?.status).toBe('running')
    FakeEventSource.instances[0].emit({ percent: 15, label: 'Cancelled', status: 'cancelled' })
    expect(screen.getByText('progress.cancelled')).toBeTruthy()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('keeps progress open when a cancellation request fails', async () => {
    const cancel = vi.spyOn(api, 'cancel').mockRejectedValue(new Error('Request failed'))
    startJob()
    render(<ProgressModal />)
    await userEvent.click(screen.getByRole('button', { name: 'progress.cancel' }))
    await waitFor(() => expect(cancel).toHaveBeenCalled())
    expect(useStore.getState().job?.status).toBe('running')
    expect(FakeEventSource.instances[0].close).not.toHaveBeenCalled()
  })

  it('ignores malformed messages and closes failed or unmounted connections', () => {
    startJob()
    const { unmount } = render(<ProgressModal />)
    const events = FakeEventSource.instances[0]
    act(() => events.onmessage?.({ data: '{broken JSON' }))
    expect(useStore.getState().job?.percent).toBe(0)
    expect(navigate).not.toHaveBeenCalled()
    act(() => events.onerror?.())
    expect(events.close).toHaveBeenCalledTimes(1)
    unmount()
    expect(events.close).toHaveBeenCalledTimes(2)
  })

  it('cleans up StrictMode subscriptions and downloads once from the active connection', () => {
    startJob()
    const { unmount } = render(<StrictMode><ProgressModal /></StrictMode>)
    expect(FakeEventSource.instances).toHaveLength(2)
    const [discarded, active] = FakeEventSource.instances
    expect(discarded.close).toHaveBeenCalledOnce()
    active.emit({ percent: 100, label: 'Finished', status: 'done' })
    expect(navigate).toHaveBeenCalledExactlyOnceWith('/api/download/job-1/result')
    unmount()
    expect(active.close).toHaveBeenCalled()
  })
})
