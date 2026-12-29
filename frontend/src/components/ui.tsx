import { Check as CheckIcon, ChevronDown, CircleHelp, Loader2 } from 'lucide-react'
import { useEffect, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Link } from 'react-router'
import { LANGS, useT, type Lang } from '../i18n'
import { ThemeToggle } from './ThemeToggle'
import { useTourReplay } from './Tour'

type Tone = 'primary' | 'secondary' | 'quiet' | 'danger'

/** Press-down button. Shows a spinner and stays disabled while its request runs. */
export function Button({
  tone = 'primary',
  busy = false,
  className = '',
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: Tone; busy?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy || undefined}
      className={`btn btn-${tone} ${className}`}
    >
      {busy && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {children}
    </button>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span role={label ? 'status' : undefined} className="inline-flex items-center gap-3 text-ink-soft">
      <Loader2 aria-hidden className="size-5 animate-spin" />
      {label && <span>{label}</span>}
    </span>
  )
}

export function Wordmark({ to = '/' }: { to?: string }) {
  const { t } = useT()
  return (
    <Link to={to} className="group inline-flex items-center gap-2 rounded-lg no-underline" aria-label={t('brand')}>
      <span
        aria-hidden
        className="grid size-8 place-items-center rounded-full border-2 border-stamp text-stamp transition group-hover:-rotate-12 group-active:scale-90"
      >
        <CheckIcon className="size-4" strokeWidth={3.2} />
      </span>
      <span className="font-[family-name:var(--font-stamp)] text-2xl font-extrabold tracking-tight text-ink">{t('brand')}</span>
    </Link>
  )
}

export function LangPicker({ value, onChange, label }: { value: Lang; onChange: (l: Lang) => void; label?: string }) {
  return (
    <label className="inline-flex items-center gap-3 text-sm text-ink-soft">
      {label && <span className="font-medium">{label}</span>}
      <span className="relative inline-flex items-center">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value as Lang)}
          aria-label={label ? undefined : 'Language'}
          className="field min-h-10 w-auto cursor-pointer appearance-none pr-8 pl-3 text-center text-base font-medium text-ink sm:min-w-32 sm:pr-9 sm:pl-4"
        >
          {LANGS.map((l) => (
            <option key={l.code} value={l.code} lang={l.short}>
              {l.native}
            </option>
          ))}
        </select>
        <ChevronDown aria-hidden className="pointer-events-none absolute right-2.5 size-4 text-ink-soft sm:right-3" />
      </span>
    </label>
  )
}

export function Header({ right, wide = false }: { right?: ReactNode; wide?: boolean }) {
  const { t, lang, setLang } = useT()
  const replay = useTourReplay()
  return (
    <header className={`mx-auto flex w-full items-center justify-between gap-2 px-4 py-4 sm:gap-4 sm:px-6 ${wide ? 'max-w-7xl' : 'max-w-3xl'}`}>
      <Wordmark />
      <div className="flex items-center gap-1.5 sm:gap-3">
        {right}
        {replay && (
          <button
            type="button"
            onClick={replay}
            aria-label={t('tourHelp')}
            title={t('tourHelp')}
            className="grid size-10 place-items-center rounded-full bg-slip text-ink shadow-[inset_0_0_0_1.5px_var(--color-rule),0_2px_0_0_var(--color-rule)] transition hover:shadow-[inset_0_0_0_1.5px_var(--color-ink-faint),0_2px_0_0_var(--color-ink-faint)] active:translate-y-0.5 active:shadow-[inset_0_0_0_1.5px_var(--color-ink-faint)]"
          >
            <CircleHelp aria-hidden className="size-5" />
          </button>
        )}
        <span data-tour="lang">
          <LangPicker value={lang} onChange={setLang} />
        </span>
        <ThemeToggle />
      </div>
    </header>
  )
}

type NoticeTone = 'info' | 'review' | 'error' | 'match'
const noticeTones: Record<NoticeTone, string> = {
  info: 'border-ink-faint',
  review: 'border-review bg-review-wash',
  error: 'border-danger bg-danger-wash',
  match: 'border-match bg-match-wash',
}

/** Inline message with a coloured rule, not a floating card. */
export function Notice({
  tone = 'info',
  title,
  children,
  action,
}: {
  tone?: NoticeTone
  title?: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`border-l-4 py-3 pr-4 pl-4 ${noticeTones[tone]}`}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className="mt-0.5 text-[0.95rem] text-ink-soft">{children}</div>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

export function Check({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <label className="group flex cursor-pointer items-start gap-3 py-1">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden
        className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-md bg-slip text-on-brand shadow-[inset_0_0_0_1.5px_var(--color-ink-faint)] transition group-active:scale-90 peer-checked:bg-brand peer-checked:shadow-none peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand/50"
      >
        {checked && <CheckIcon className="size-4" strokeWidth={3} />}
      </span>
      <span>{children}</span>
    </label>
  )
}

/** A selectable row in a list: radio semantics, divider layout, no card. */
export function OptionRow({
  name,
  checked,
  onChange,
  title,
  hint,
  icon,
}: {
  name: string
  checked: boolean
  onChange: () => void
  title: string
  hint: string
  icon?: ReactNode
}) {
  return (
    <label
      className={`flex cursor-pointer items-center gap-4 px-1 py-4 transition active:translate-y-px ${checked ? 'text-ink' : 'text-ink-soft hover:text-ink'}`}
    >
      <input type="radio" name={name} checked={checked} onChange={onChange} className="peer sr-only" />
      {icon && (
        <span
          aria-hidden
          className={`grid size-11 shrink-0 place-items-center rounded-full transition ${checked ? 'bg-brand text-on-brand' : 'bg-carbon text-ink-soft'}`}
        >
          {icon}
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="block font-semibold text-ink">{title}</span>
        <span className="block text-[0.95rem]">{hint}</span>
      </span>
      <span
        aria-hidden
        className={`grid size-6 shrink-0 place-items-center rounded-full transition peer-focus-visible:outline-3 peer-focus-visible:outline-brand/50 ${checked ? 'bg-brand text-on-brand' : 'shadow-[inset_0_0_0_1.5px_var(--color-ink-faint)]'}`}
      >
        {checked && <CheckIcon className="size-4" strokeWidth={3} />}
      </span>
    </label>
  )
}

export function Stamp({ text, animate = false, className = '' }: { text: string; animate?: boolean; className?: string }) {
  return (
    <span
      aria-hidden
      className={`stamp inline-grid place-items-center px-5 py-1.5 text-2xl font-extrabold leading-none ${animate ? 'stamp-land' : 'rotate-[-11deg] opacity-90'} ${className}`}
    >
      {text}
    </span>
  )
}

export function Rupees({ paise, className = '' }: { paise: number; className?: string }) {
  return <span className={`amount ${className}`}>₹{formatInr(paise)}</span>
}

export function formatInr(paise: number): string {
  const rupees = Math.floor(Math.abs(paise) / 100)
  const rem = Math.abs(paise) % 100
  const s = rupees.toLocaleString('en-IN')
  return (paise < 0 ? '−' : '') + (rem ? `${s}.${String(rem).padStart(2, '0')}` : s)
}

/** Screen title block: a short step label, one concise heading, one line of help. */
export function ScreenHeader({
  step,
  title,
  body,
  art,
  artOnlySmall = false,
}: {
  step?: string
  title: string
  body?: string
  art?: ReactNode
  /** Hide the art on large screens where a side panel already shows it. */
  artOnlySmall?: boolean
}) {
  return (
    <div className="mb-8 flex flex-col gap-5 md:flex-row md:items-end md:justify-between md:gap-8">
      <div className="min-w-0">
        {step && <p className="amount mb-2 text-sm font-semibold text-ink-faint">{step}</p>}
        <h1 className="text-[2rem] font-bold sm:text-4xl">{title}</h1>
        {body && <p className="mt-3 max-w-[46ch] text-lg text-ink-soft">{body}</p>}
      </div>
      {art && <div className={`order-first shrink-0 md:order-last md:w-72 ${artOnlySmall ? 'lg:hidden' : ''}`}>{art}</div>}
    </div>
  )
}

/** Sticky bottom bar for the screen's main action; stays above the on-screen keyboard. */
export function ActionBar({ children }: { children: ReactNode }) {
  useKeyboardInset()
  return (
    <div className="action-bar">
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  )
}

/** Sets --kb-inset to the on-screen keyboard height where the browser does not resize the page (iOS). */
export function useKeyboardInset() {
  useEffect(() => {
    const vv = window.visualViewport
    if (!vv) return
    const update = () => {
      const inset = Math.max(0, window.innerHeight - vv.height - vv.offsetTop)
      document.documentElement.style.setProperty('--kb-inset', `${Math.round(inset)}px`)
    }
    vv.addEventListener('resize', update)
    vv.addEventListener('scroll', update)
    update()
    return () => {
      vv.removeEventListener('resize', update)
      vv.removeEventListener('scroll', update)
      document.documentElement.style.removeProperty('--kb-inset')
    }
  }, [])
}
