import type { ReactNode } from 'react'
import { Rupees, Stamp } from './ui'

export type SlipLine = { key: string; label: string; original?: string; qty?: number; paise: number; estimate?: boolean }
export type SlipMeta = { label: string; value: string; unknown?: boolean }

/** The quote as a torn-off bill-book slip with its carbon copy underneath. */
export function QuoteSlip({
  heading,
  lines,
  totalLabel,
  totalPaise,
  meta = [],
  footer,
  stamp,
  stampAnimate = false,
  estimateLabel = 'estimate',
  children,
}: {
  heading: string
  lines: SlipLine[]
  totalLabel: string
  totalPaise: number
  meta?: SlipMeta[]
  footer?: ReactNode
  stamp?: string
  stampAnimate?: boolean
  estimateLabel?: string
  children?: ReactNode
}) {
  return (
    <div className="slip-carbon isolate">
      <article className="slip px-5 pt-6 pb-5 sm:px-7" aria-label={heading}>
        <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-rule pb-3">
          <h3 className="text-lg font-semibold">{heading}</h3>
        </div>
        <ul className="divide-y divide-rule/70">
          {lines.map((l) => (
            <li key={l.key} className="flex items-baseline justify-between gap-4 py-3">
              <span className="min-w-0">
                <span className="block font-medium">
                  {l.label}
                  {l.qty && l.qty > 1 ? <span className="text-ink-soft"> × {l.qty}</span> : null}
                  {l.estimate && (
                    <span className="ml-2 rounded-full bg-review-wash px-2 py-0.5 text-xs font-semibold text-review">
                      {estimateLabel}
                    </span>
                  )}
                </span>
                {l.original && l.original !== l.label && (
                  <span className="block text-sm text-ink-faint">{l.original}</span>
                )}
              </span>
              <Rupees paise={l.paise} className="shrink-0 text-lg font-semibold" />
            </li>
          ))}
        </ul>
        <div className="flex items-baseline justify-between gap-4 border-t-2 border-ink pt-3">
          <span className="text-lg font-semibold">{totalLabel}</span>
          <Rupees paise={totalPaise} className="text-3xl font-bold" />
        </div>
        {meta.length > 0 && (
          <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[0.95rem]">
            {meta.map((m) => (
              <div key={m.label} className="contents">
                <dt className="text-ink-soft">{m.label}</dt>
                <dd className={m.unknown ? 'font-medium text-review' : 'font-medium'}>{m.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {children}
        {footer && <div className="mt-4 border-t border-dashed border-rule pt-3 text-sm text-ink-faint">{footer}</div>}
        {stamp && (
          <div className="pointer-events-none absolute right-4 bottom-14 sm:right-8">
            <Stamp text={stamp} animate={stampAnimate} />
          </div>
        )}
      </article>
    </div>
  )
}
