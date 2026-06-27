import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api/client'

export default function ProgressModal() {
  const { t } = useTranslation()
  const job = useStore((s) => s.job)
  const setJob = useStore((s) => s.setJob)
  const jobId = job?.id ?? null
  const downloadedRef = useRef(false)

  useEffect(() => {
    if (!jobId) return
    downloadedRef.current = false

    const es = new EventSource(api.eventsUrl(jobId), { withCredentials: true })

    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data)
        setJob({
          id: jobId,
          percent: data.percent,
          label: data.label,
          status: data.status,
          error: data.error,
        })
        if (data.status === 'done' && !downloadedRef.current) {
          downloadedRef.current = true
          // attachment response => browser downloads without navigating away
          window.location.href = api.resultUrl(jobId)
        }
        if (data.status === 'done' || data.status === 'error' || data.status === 'cancelled') {
          es.close()
        }
      } catch {
        /* ignore malformed event */
      }
    }
    es.onerror = () => es.close()

    return () => es.close()
    // Re-subscribe only when the job id changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId])

  if (!job) return null

  const cancel = async () => {
    try {
      await api.cancel(job.id)
    } catch {
      /* ignore */
    }
  }
  const close = () => setJob(null)

  return (
    <div className="modal-overlay">
      <div className="modal">
        <h3>{t('progress.title')}</h3>
        <div className="progress-bar">
          <div className="progress-fill" style={{ width: `${job.percent}%` }} />
        </div>
        <div className="progress-label">
          {job.label} ({job.percent}%)
        </div>

        {job.status === 'running' && (
          <button className="btn-ghost" onClick={cancel}>
            {t('progress.cancel')}
          </button>
        )}

        {job.status === 'done' && (
          <div className="modal-actions">
            <div className="ok">{t('progress.done')}</div>
            <a className="btn-link" href={api.resultUrl(job.id)}>
              {t('progress.download')}
            </a>
            <button onClick={close}>{t('common.close')}</button>
          </div>
        )}

        {job.status === 'cancelled' && (
          <div className="modal-actions">
            <div>{t('progress.cancelled')}</div>
            <button onClick={close}>{t('common.close')}</button>
          </div>
        )}

        {job.status === 'error' && (
          <div className="modal-actions">
            <div className="err">{t('progress.error')}</div>
            {job.error && <pre className="err-detail">{job.error}</pre>}
            <button onClick={close}>{t('common.close')}</button>
          </div>
        )}
      </div>
    </div>
  )
}
