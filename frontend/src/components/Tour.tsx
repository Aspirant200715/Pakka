import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useT } from '../i18n'

export type TourStep = { target: string; title: string; body: string }

/** First element with this tour name that is actually on screen (the same name can mark a mobile and a desktop copy). */
function findTarget(name: string): HTMLElement | null {
  for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
    if (el.getClientRects().length > 0) return el
  }
  return null
}

const seenKey = (id: string) => `pakka.tour.${id}`
// Also remembered in memory, so a browser that blocks storage still shows each tour only once per visit.
const seenThisVisit = new Set<string>()
const ALL = 'pakka.tour.all' // set by "Skip all tips": no screen shows its tour again (replay still works)
function seen(id: string): boolean {
  if (seenThisVisit.has(id) || seenThisVisit.has('*')) return true
  try {
    return localStorage.getItem(seenKey(id)) === '1' || localStorage.getItem(ALL) === '1'
  } catch {
    return false
  }
}
function skipAll() {
  seenThisVisit.add('*')
  try {
    localStorage.setItem(ALL, '1')
  } catch {
    /* storage blocked: the in-memory mark still applies for this visit */
  }
}
function markSeen(id: string) {
  seenThisVisit.add(id)
  try {
    localStorage.setItem(seenKey(id), '1')
  } catch {
    /* storage blocked: the in-memory mark still applies for this visit */
  }
}

// The header's "Show me around" button replays whichever tour the current screen registered.
const TourContext = createContext<{ replay: (() => void) | null; setReplay: (fn: (() => void) | null) => void }>({
  replay: null,
  setReplay: () => undefined,
})

export function TourProvider({ children }: { children: ReactNode }) {
  const [replay, setReplayState] = useState<(() => void) | null>(null)
  const setReplay = useCallback((fn: (() => void) | null) => setReplayState(() => fn), [])
  return <TourContext.Provider value={{ replay, setReplay }}>{children}</TourContext.Provider>
}

export function useTourReplay() {
  return useContext(TourContext).replay
}

/**
 * First-visit guide for one screen: dims the page, outlines one element at a time and explains it.
 * Steps whose target is not on screen are skipped. Shown once per screen per browser; replayable from the header.
 */
export function Tour({ id, steps }: { id: string; steps: TourStep[] }) {
  const { t } = useT()
  const { setReplay } = useContext(TourContext)
  const [open, setOpen] = useState(false)
  const [index, setIndex] = useState(0)
  const [rect, setRect] = useState<DOMRect | null>(null)
  const card = useRef<HTMLDivElement>(null)

  const visible = steps.filter((s) => !!findTarget(s.target))
  const step = visible[Math.min(index, visible.length - 1)]

  // Open once per screen after the screen has rendered. Marked as seen the moment it opens, so leaving
  // the page mid-tour, reloading or coming back later never shows it again (only the help button does).
  useEffect(() => {
    if (seen(id)) return
    const timer = window.setTimeout(() => {
      markSeen(id)
      setOpen(true)
    }, 600)
    return () => window.clearTimeout(timer)
  }, [id])

  useEffect(() => {
    setReplay(() => {
      setIndex(0)
      setOpen(true)
    })
    return () => setReplay(null)
  }, [setReplay])

  // Bring the target into view, then measure it; re-measure on scroll and resize.
  useLayoutEffect(() => {
    if (!open || !step) return
    const el = findTarget(step.target)
    if (!el) return
    el.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    const measure = () => setRect(el.getBoundingClientRect())
    measure()
    const settle = window.setTimeout(measure, 450)
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, { passive: true })
    return () => {
      window.clearTimeout(settle)
      window.removeEventListener('resize', measure)
      window.removeEventListener('scroll', measure)
    }
  }, [open, step])

  // Focus moves into the card while the tour is open and returns to where it was afterwards.
  const returnFocus = useRef<HTMLElement | null>(null)
  useEffect(() => {
    if (!open) return
    returnFocus.current ??= document.activeElement as HTMLElement | null
    card.current?.focus()
  }, [open, index])
  useEffect(() => {
    if (open || !returnFocus.current) return
    returnFocus.current.focus?.()
    returnFocus.current = null
  }, [open])

  const close = useCallback(() => {
    markSeen(id)
    setOpen(false)
  }, [id])
  // The Skip control turns off every tour, not just this screen's; Done finishes only this one.
  const skip = useCallback(() => {
    skipAll()
    close()
  }, [close])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
      // Keep Tab inside the card while it is open.
      if (e.key === 'Tab' && card.current) {
        const items = [...card.current.querySelectorAll<HTMLElement>('button')]
        if (!items.length) return
        const first = items[0]
        const last = items[items.length - 1]
        const inside = card.current.contains(document.activeElement)
        if (e.shiftKey && (document.activeElement === first || !inside)) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
          e.preventDefault()
          first.focus()
        }
      }
      if (e.key === 'ArrowRight') setIndex((i) => Math.min(i + 1, visible.length - 1))
      if (e.key === 'ArrowLeft') setIndex((i) => Math.max(i - 1, 0))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, close, visible.length])

  if (!open || !step || !rect) return null

  const last = index >= visible.length - 1
  const pad = 8
  const below = rect.bottom + 16 + 220 < window.innerHeight || rect.top < 240
  const cardTop = below ? rect.bottom + pad + 12 : undefined
  const cardBottom = below ? undefined : window.innerHeight - rect.top + pad + 12
  const cardLeft = Math.min(Math.max(16, rect.left), window.innerWidth - Math.min(360, window.innerWidth - 32) - 16)

  return (
    <div className="fixed inset-0 z-[100]" role="presentation">
      {/* Dimmed page with a hole around the target. Clicking the dimmed page closes the tour. */}
      <button type="button" aria-label={t('tourClose')} onClick={close} className="absolute inset-0 cursor-default" />
      <div
        aria-hidden
        className="pointer-events-none absolute rounded-2xl transition-all duration-300 ease-out"
        style={{
          top: rect.top - pad,
          left: rect.left - pad,
          width: rect.width + pad * 2,
          height: rect.height + pad * 2,
          boxShadow: '0 0 0 3px var(--color-brand), 0 0 0 9999px rgb(10 12 16 / 0.62)',
        }}
      />
      <div
        ref={card}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        tabIndex={-1}
        className="absolute w-[min(360px,calc(100vw-32px))] rounded-2xl bg-slip p-5 text-ink shadow-[0_24px_60px_-20px_rgb(0_0_0/0.5)] ring-1 ring-rule outline-none"
        style={{ top: cardTop, bottom: cardBottom, left: cardLeft }}
      >
        <div className="flex items-start justify-between gap-3">
          <p className="amount text-sm font-semibold text-brand">{t('tourStepOf', { n: index + 1, m: visible.length })}</p>
          <button
            type="button"
            onClick={close}
            aria-label={t('tourClose')}
            className="-mt-1 -mr-1 grid size-9 place-items-center rounded-full text-ink-soft transition hover:bg-carbon active:scale-90"
          >
            <X aria-hidden className="size-5" />
          </button>
        </div>
        <h2 id="tour-title" className="mt-1 text-lg font-bold">
          {step.title}
        </h2>
        <p className="mt-1.5 text-[0.95rem] text-ink-soft">{step.body}</p>
        <div className="mt-5 flex items-center justify-between gap-3">
          <button type="button" onClick={skip} className="btn btn-quiet min-h-10 px-0">
            {t('tourSkip')}
          </button>
          <div className="flex gap-2">
            {index > 0 && (
              <button type="button" onClick={() => setIndex(index - 1)} aria-label={t('back')} className="btn btn-secondary min-h-10 px-3">
                <ChevronLeft aria-hidden className="size-4" />
              </button>
            )}
            <button type="button" onClick={last ? close : () => setIndex(index + 1)} className="btn btn-primary min-h-10 px-4">
              {last ? t('tourDone') : t('tourNext')}
              {!last && <ChevronRight aria-hidden className="size-4" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
