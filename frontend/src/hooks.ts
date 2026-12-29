import { useCallback, useEffect, useState } from 'react'
import { ApiError, pakka, type Job, type Session } from './api/pakka'
import { useT } from './i18n'
import { useRealtime } from './realtime'

const ACTIVE = new Set(['QUEUED', 'RUNNING', 'SUBMITTED'])

/**
 * Follow one job. Fetches once, then refetches only when the server pushes `job_updated` for it
 * (or on reconnect). There is no polling timer.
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

  useRealtime((e) => {
    if (!jobId || (job && !ACTIVE.has(job.state))) return
    if (e.type === 'resync' || (e.type === 'job_updated' && e.job_id === jobId)) fetchJob()
  })

  return { job, error, stalled: false, resume: fetchJob }
}

/** Human message for an API error, in the viewer's language where we have one. */
export function useErrorText() {
  const { t } = useT()
  return (e: unknown) => {
    if (e instanceof ApiError) {
      // Online but the request failed: the server is unreachable or waking up, not the phone being offline.
      if (e.status === 0) return navigator.onLine === false ? t('errorOffline') : t('errorUnreachable')
      if (e.status === 429) return t('errorBusy')
      return e.body.message || t('errorGeneric')
    }
    return t('errorGeneric')
  }
}


/**
 * Line labels (bill lines, quote items) in the viewer's language, with the original kept beside them:
 * "ডিপ ক্লিনিং (Deep cleaning)". Falls back to the original when no translation is available.
 */
export function useLabels(session: Session | null, labels: string[]) {
  const { lang } = useT()
  const [map, setMap] = useState<Record<string, string | null>>({})
  const key = `${lang}|${[...new Set(labels)].sort().join('\u0001')}`
  useEffect(() => {
    if (!session || lang === 'en-IN' || !labels.length) return
    let live = true
    pakka
      .translateLabels(session, lang, [...new Set(labels)].slice(0, 40))
      .then((r) => live && setMap((m) => ({ ...m, ...Object.fromEntries(Object.entries(r.labels).map(([k, v]) => [`${lang}|${k}`, v])) })))
      .catch(() => undefined) // originals stay on screen
    return () => {
      live = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, session])
  return (label: string) => {
    const tr = lang === 'en-IN' ? null : map[`${lang}|${label.trim()}`]
    return tr ? `${tr} (${label})` : label
  }
}
