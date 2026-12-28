import { useCallback, useEffect, useState } from 'react'
import { ApiError, pakka, type Job, type Session } from './api/pakka'
import { useT } from './i18n'
import { useRealtime } from './realtime'

const ACTIVE = new Set(['QUEUED', 'RUNNING', 'SUBMITTED'])

/**
 * Follow one job. Fetches once, then refetches only when the server pushes `job_updated` for it
 * (or on reconnect). A slow fallback refresh runs only while the realtime socket is down.
 */
export function useJob(session: Session | null, jobId: string | null) {
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  const fetchJob = useCallback(async () => {
    if (!session || !jobId) return
    try {
      setJob(await pakka.job(session, jobId))
      setError(null)
    } catch (e) {
      setError(e as ApiError)
    }
  }, [session, jobId])

  useEffect(() => {
    fetchJob()
  }, [fetchJob])

  useRealtime(
    (e) => {
      if (!jobId || (job && !ACTIVE.has(job.state))) return
      if (e.type === 'resync' || (e.type === 'job_updated' && e.job_id === jobId)) fetchJob()
    },
    8000,
  )

  return { job, error, stalled: false, resume: fetchJob }
}

/** Human message for an API error, in the viewer's language where we have one. */
export function useErrorText() {
  const { t } = useT()
  return (e: unknown) => {
    if (e instanceof ApiError) {
      if (e.status === 0) return t('errorOffline')
      return e.body.message || t('errorGeneric')
    }
    return t('errorGeneric')
  }
}
