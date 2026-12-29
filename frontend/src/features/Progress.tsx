import { Circle, CircleAlert, CircleCheck } from 'lucide-react'
import type { Verification } from '../api/pakka'
import { useT } from '../i18n'

const KEYS = ['stepCaptured', 'stepEvidenced', 'stepConfirmed', 'stepCompared', 'stepResolved'] as const

/** Five checkpoints from the server. A thin segmented line; colours mean done / needs a look / not yet. */
export function Progress({ v }: { v: Verification | null }) {
  const { t } = useT()
  const statuses = v?.checkpoints.map((c) => c.status) ?? Array(5).fill('PENDING')
  const done = statuses.filter((s) => s === 'COMPLETE').length
  return (
    <nav data-tour="steps" aria-label={t('stepsDone', { n: done })} className="mx-auto w-full max-w-3xl px-4 sm:px-6">
      <ol className="grid grid-cols-5 gap-1.5">
        {statuses.map((s, i) => (
          <li key={KEYS[i]} className="min-w-0">
            <span
              aria-hidden
              className={`block h-1.5 rounded-full transition-colors duration-500 ${
                s === 'COMPLETE' ? 'bg-match' : s === 'NEEDS_REVIEW' || s === 'STALE' ? 'bg-review' : 'bg-rule'
              }`}
            />
            <span className={`mt-2 hidden truncate text-xs font-medium sm:block ${s === 'COMPLETE' ? 'text-ink' : 'text-ink-faint'}`}>
              {t(KEYS[i])}
            </span>
            <span className="sr-only">
              {t(KEYS[i])}: {s === 'COMPLETE' ? t('done') : s === 'NEEDS_REVIEW' ? t('needsReview') : t('pending')}
            </span>
          </li>
        ))}
      </ol>
    </nav>
  )
}

/** The same five checkpoints as a vertical list, for the desktop side panel. */
export function StepList({ v }: { v: Verification | null }) {
  const { t } = useT()
  const statuses = v?.checkpoints.map((c) => c.status) ?? Array(5).fill('PENDING')
  return (
    <ol data-tour="steps" className="space-y-3">
      {statuses.map((s, i) => {
        const Icon = s === 'COMPLETE' ? CircleCheck : s === 'NEEDS_REVIEW' || s === 'STALE' ? CircleAlert : Circle
        const tone = s === 'COMPLETE' ? 'text-match' : s === 'NEEDS_REVIEW' || s === 'STALE' ? 'text-review' : 'text-ink-faint'
        return (
          <li key={KEYS[i]} className="flex items-center gap-3">
            <Icon aria-hidden className={`size-5 shrink-0 ${tone}`} />
            <span className={s === 'COMPLETE' ? 'font-medium' : 'text-ink-soft'}>{t(KEYS[i])}</span>
          </li>
        )
      })}
    </ol>
  )
}
