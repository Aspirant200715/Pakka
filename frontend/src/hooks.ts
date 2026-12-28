import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, pakka, type Job, type Session } from './api/pakka'
import { useT } from './i18n'

const ACTIVE = new Set(['QUEUED', 'RUNNING', 'SUBMITTED'])

/** Poll a job with backoff (2s, 4s, capped at 10s); give up after ~2 minutes and offer Resume. */
export function useJob(session: Session | null, jobId: string | null) {
  const [job, setJob] = useState<Job | null>(null)
  const [stalled, setStalled] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    if (!session || !jobId) return
    let cancelled = false
    let delay = 1500
    const started = Date.now()
    setStalled(false)
    const tick = async () => {
      try {
        const j = await pakka.job(session, jobId)
        if (cancelled) return
        setJob(j)
        setError(null)
        if (!ACTIVE.has(j.state)) return
      } catch (e) {
        if (cancelled) return
        setError(e as ApiError)
      }
      if (Date.now() - started > 120_000) {
        setStalled(true)
        return
      }
      delay = Math.min(delay * 2, 10_000)
      setTimeout(tick, delay)
    }
    tick()
    return () => {
      cancelled = true
    }
  }, [session, jobId, nonce])

  const resume = useCallback(() => setNonce((n) => n + 1), [])
  return { job, stalled, error, resume }
}

/** Re-run `fn` every `ms` while `active`, plus on window focus. */
export function useInterval(fn: () => void, ms: number, active: boolean) {
  const ref = useRef(fn)
  ref.current = fn
  useEffect(() => {
    if (!active) return
    const id = setInterval(() => ref.current(), ms)
    const onFocus = () => ref.current()
    window.addEventListener('focus', onFocus)
    return () => {
      clearInterval(id)
      window.removeEventListener('focus', onFocus)
    }
  }, [ms, active])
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
