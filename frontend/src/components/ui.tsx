import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'
import { LANGS, useT, type Lang } from '../i18n'
import { ThemeToggle } from './ThemeToggle'

type Tone = 'primary' | 'secondary' | 'quiet' | 'danger'

const tones: Record<Tone, string> = {
  primary:
    'bg-ink text-paper hover:bg-ink/90 active:translate-y-px disabled:bg-ink-faint disabled:text-paper shadow-[0_2px_0_0_rgb(0_0_0/0.18)]',
  secondary: 'bg-slip text-ink ring-1 ring-inset ring-rule hover:ring-ink-soft active:translate-y-px',
  quiet: 'text-ink-soft underline decoration-rule underline-offset-4 hover:text-ink hover:decoration-ink',
  danger: 'text-danger underline decoration-current/30 underline-offset-4 hover:decoration-current',
}

export function Button({
  tone = 'primary',
  busy = false,
  className = '',
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: Tone; busy?: boolean }) {
  const shape = tone === 'quiet' || tone === 'danger' ? 'px-1 py-1' : 'min-h-12 px-5 rounded-[var(--radius-control)]'
  return (
    <button
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy || undefined}
      className={`inline-flex items-center justify-center gap-2 font-semibold transition disabled:cursor-not-allowed ${shape} ${tones[tone]} ${className}`}
    >
      {busy && <Spinner small />}
      {children}
    </button>
  )
}

export function Spinner({ small = false, label }: { small?: boolean; label?: string }) {
  return (
    <span role={label ? 'status' : undefined} className="inline-flex items-center gap-2">
      <span
        aria-hidden
        className={`${small ? 'size-4 border-2' : 'size-6 border-[3px]'} animate-spin rounded-full border-current border-r-transparent`}
      />
      {label && <span>{label}</span>}
    </span>
  )
}

export function Wordmark({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="group inline-flex items-center gap-2 no-underline" aria-label="Pakka home">
      <span
        aria-hidden
        className="grid size-8 place-items-center rounded-full border-2 border-stamp text-stamp transition group-hover:-rotate-12"
      >
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="3.2">
          <path d="M5 12.5l4.5 4.5L19 7.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      <span className="font-[family-name:var(--font-stamp)] text-2xl font-extrabold tracking-tight text-ink">Pakka</span>
    </Link>
  )
}

export function LangPicker({ value, onChange, label }: { value: Lang; onChange: (l: Lang) => void; label?: string }) {
  return (
    <label className="inline-flex items-center gap-2 text-sm text-ink-soft">
      {label && <span>{label}</span>}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Lang)}
        className="min-h-10 rounded-[var(--radius-control)] bg-slip px-3 text-base font-medium text-ink ring-1 ring-inset ring-rule"
      >
        {LANGS.map((l) => (
          <option key={l.code} value={l.code} lang={l.short}>
            {l.native}
          </option>
        ))}
      </select>
    </label>
  )
}

export function Header({ right }: { right?: ReactNode }) {
  const { lang, setLang } = useT()
  return (
    <header className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-4 pt-4 pb-2 sm:px-6">
      <Wordmark />
      <div className="flex items-center gap-2 sm:gap-3">
        {right}
        <LangPicker value={lang} onChange={setLang} />
        <ThemeToggle />
      </div>
    </header>
  )
}

type NoticeTone = 'info' | 'review' | 'error' | 'match'
const noticeTones: Record<NoticeTone, string> = {
  info: 'bg-carbon text-ink',
  review: 'bg-review-wash text-ink [&_strong]:text-review',
  error: 'bg-danger/10 text-ink [&_strong]:text-danger',
  match: 'bg-match-wash text-ink [&_strong]:text-match',
}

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
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-[var(--radius-control)] px-4 py-3 ${noticeTones[tone]}`}
    >
      {title && <strong className="block font-semibold">{title}</strong>}
      {children && <div className="text-[0.95rem] text-ink-soft">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function Check({
  checked,
  onChange,
  children,
}: {
  checked: boolean
  onChange: (v: boolean) => void
  children: ReactNode
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-[var(--radius-control)] py-1">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1 size-5 shrink-0 accent-[var(--color-ink)]"
      />
      <span>{children}</span>
    </label>
  )
}

export function Choice({
  name,
  checked,
  onChange,
  title,
  hint,
}: {
  name: string
  checked: boolean
  onChange: () => void
  title: string
  hint: string
}) {
  return (
    <label
      className={`flex cursor-pointer items-start gap-3 rounded-[var(--radius-control)] bg-slip px-4 py-3 ring-inset transition ${checked ? 'ring-2 ring-ink' : 'ring-1 ring-rule hover:ring-ink-soft'}`}
    >
      <input type="radio" name={name} checked={checked} onChange={onChange} className="mt-1.5 size-4 accent-[var(--color-ink)]" />
      <span>
        <span className="block font-semibold">{title}</span>
        <span className="block text-[0.95rem] text-ink-soft">{hint}</span>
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
  const rupees = Math.floor(paise / 100)
  const rem = paise % 100
  const s = rupees.toLocaleString('en-IN')
  return rem ? `${s}.${String(rem).padStart(2, '0')}` : s
}
