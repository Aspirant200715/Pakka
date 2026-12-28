import { useT } from '../i18n'

export type StepState = 'done' | 'pending' | 'review'

/** The five verification checkpoints. Values come from server state, never from local clicks. */
export function Progress({ steps }: { steps: StepState[] }) {
  const { t } = useT()
  const labels = [t('stepCaptured'), t('stepEvidenced'), t('stepConfirmed'), t('stepCompared'), t('stepResolved')]
  const done = steps.filter((s) => s === 'done').length
  return (
    <nav aria-label={t('stepsDone', { n: done })} className="rounded-[var(--radius-control)] bg-slip px-4 py-4 ring-1 ring-rule">
      <p className="font-semibold">{t('stepsDone', { n: done })}</p>
      <ol className="mt-3 space-y-0">
        {labels.map((label, i) => {
          const s = steps[i]
          return (
            <li key={label} className="relative flex gap-3 pb-4 last:pb-0">
              {i < labels.length - 1 && (
                <span
                  aria-hidden
                  className={`absolute top-7 left-[13px] h-[calc(100%-1.5rem)] w-0.5 ${s === 'done' ? 'bg-match' : 'bg-rule'}`}
                />
              )}
              <span
                aria-hidden
                className={`relative z-10 grid size-7 shrink-0 place-items-center rounded-full text-sm font-semibold ${
                  s === 'done'
                    ? 'bg-match text-paper'
                    : s === 'review'
                      ? 'bg-review-wash text-review ring-2 ring-review'
                      : 'bg-paper text-ink-faint ring-2 ring-rule'
                }`}
              >
                {s === 'done' ? (
                  <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="3">
                    <path d="M5 12.5l4.5 4.5L19 7.5" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                ) : (
                  i + 1
                )}
              </span>
              <span className="pt-0.5">
                <span className={`block font-medium ${s === 'pending' ? 'text-ink-soft' : ''}`}>{label}</span>
                <span className="block text-sm text-ink-faint">
                  {s === 'done' ? t('done') : s === 'review' ? t('needsReview') : t('pending')}
                </span>
              </span>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
