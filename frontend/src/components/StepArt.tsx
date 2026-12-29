import { ArrowRight, BadgeCheck, Check, FileText, Languages, MessageCircle, Mic, ReceiptText, ScanLine, Smartphone } from 'lucide-react'
import type { Role } from '../api/pakka'
import { LANGS, useT, type Lang } from '../i18n'
import { Rupees } from './ui'

/** Drawn figure for a role: the technician is Ravi, the customer is Meera. */
export function Person({ role, className = '' }: { role: Role; className?: string }) {
  return (
    <img
      src={role === 'provider' ? '/people/ravi.svg' : '/people/meera.svg'}
      alt=""
      width={850}
      height={1200}
      className={`pointer-events-none select-none ${className}`}
    />
  )
}

export function Face({ role, done = false }: { role: Role; done?: boolean }) {
  return (
    <span className="relative block size-16 shrink-0">
      <span className="block size-16 overflow-hidden rounded-full bg-white ring-2 ring-rule">
        <Person role={role} className="w-full origin-top scale-[1.45]" />
      </span>
      {done && (
        <span className="absolute -right-1 -bottom-1 grid size-6 place-items-center rounded-full bg-match text-slip ring-2 ring-paper">
          <Check className="size-3.5" strokeWidth={3.5} />
        </span>
      )}
    </span>
  )
}

const box = 'relative mx-auto h-32 w-full max-w-[16rem] shrink-0 overflow-hidden md:mx-0 md:h-44 md:max-w-[18rem]'

/** Start: both people; the chosen role steps forward. */
export function RolesArt({ selected }: { selected: Role | null }) {
  const cls = (r: Role) =>
    `absolute bottom-0 h-full transition-all duration-300 ${selected && selected !== r ? 'scale-90 opacity-35 grayscale' : selected === r ? 'scale-105' : ''}`
  return (
    <div aria-hidden className={box}>
      <span className={`${cls('provider')} left-0 origin-bottom`}>
        <Person role="provider" className="h-full w-auto" />
      </span>
      <span className={`${cls('customer')} right-0 origin-bottom`}>
        <Person role="customer" className="h-full w-auto" />
      </span>
    </div>
  )
}

/** Capture: the person on this phone speaking, with a live waveform while recording. */
export function SpeakArt({ role, active }: { role: Role; active: boolean }) {
  return (
    <div aria-hidden className={box}>
      <Person role={role} className="absolute bottom-0 left-0 h-full w-auto" />
      <span className="absolute top-2 right-0 flex items-center gap-2 rounded-2xl rounded-bl-sm bg-slip px-3 py-2.5 text-stamp shadow-[0_12px_28px_-14px_rgb(0_0_0/0.5)] ring-1 ring-rule">
        <Mic className="size-4" />
        <span className={`voice-bars ${active ? 'is-active' : ''}`}>
          {Array.from({ length: 9 }, (_, i) => (
            <span key={i} style={{ animationDelay: `${(i % 5) * 0.11}s`, height: `${30 + ((i * 37) % 60)}%` }} />
          ))}
        </span>
      </span>
    </div>
  )
}

/** Working: speech becomes text becomes priced lines. The current stage is highlighted. */
export function FlowArt({ stage }: { stage: 0 | 1 | 2 }) {
  const steps = [Mic, FileText, ReceiptText]
  return (
    <div aria-hidden className="flex items-center gap-2 py-6">
      {steps.map((Icon, i) => (
        <span key={i} className="flex items-center gap-2">
          <span
            className={`grid size-14 place-items-center rounded-full transition-colors duration-500 ${
              i < stage ? 'bg-match text-slip' : i === stage ? 'bg-brand text-on-brand' : 'bg-carbon text-ink-faint'
            }`}
          >
            {i < stage ? <Check className="size-6" strokeWidth={3} /> : <Icon className={`size-6 ${i === stage ? 'animate-pulse' : ''}`} />}
          </span>
          {i < steps.length - 1 && (
            <span className="relative h-1 w-10 overflow-hidden rounded-full bg-rule sm:w-16">
              <span className={`absolute inset-y-0 left-0 bg-match transition-[width] duration-700 ${i < stage ? 'w-full' : 'w-0'}`} />
            </span>
          )}
        </span>
      ))}
    </div>
  )
}

/** Draft: a spoken phrase becomes a priced line. */
export function CheckArt() {
  return (
    <div aria-hidden className="flex items-center gap-3 py-2">
      <span className="rounded-2xl rounded-bl-sm bg-slip px-3 py-2 text-sm shadow-sm ring-1 ring-rule">
        <span className="evidence whitespace-nowrap">“keyboard 1500”</span>
      </span>
      <ArrowRight className="size-5 shrink-0 text-ink-faint" />
      <span className="flex items-baseline gap-3 rounded-[var(--radius-slip)] bg-slip px-3 py-2 text-sm font-semibold whitespace-nowrap shadow-sm ring-1 ring-rule">
        Keyboard <Rupees paise={150000} />
      </span>
    </div>
  )
}

/** Read-back: both people, each with their language and whether they confirmed. */
export function ConfirmArt({
  me,
  myLang,
  otherLang,
  mineDone,
  otherDone,
}: {
  me: Role
  myLang: Lang
  otherLang: Lang | null
  mineDone: boolean
  otherDone: boolean
}) {
  const other: Role = me === 'customer' ? 'provider' : 'customer'
  const native = (l: Lang | null) => LANGS.find((x) => x.code === l)?.native ?? ''
  const both = mineDone && otherDone
  return (
    <div aria-hidden className="flex items-center gap-3 py-2">
      <span className="flex flex-col items-center gap-1.5">
        <Face role={me} done={mineDone} />
        <span lang={myLang.slice(0, 2)} className="text-xs font-semibold text-ink-soft">
          {native(myLang)}
        </span>
      </span>
      <span className="relative mb-6 h-0.5 w-12 border-t-2 border-dashed border-ink-faint sm:w-20">
        <span
          className={`absolute -top-3.5 left-1/2 grid size-6 -translate-x-1/2 place-items-center rounded-full transition-colors duration-500 ${both ? 'bg-stamp text-white' : 'bg-carbon text-ink-faint'}`}
        >
          <Check className="size-3.5" strokeWidth={3} />
        </span>
      </span>
      <span className="flex flex-col items-center gap-1.5">
        <Face role={other} done={otherDone} />
        <span lang={otherLang?.slice(0, 2)} className="text-xs font-semibold text-ink-soft">
          {native(otherLang) || '…'}
        </span>
      </span>
    </div>
  )
}

/** Share: your phone, a link, their phone. */
export function ShareArt({ other, joined }: { other: Role; joined: boolean }) {
  return (
    <div aria-hidden className="flex items-center gap-3 py-2 text-ink-soft">
      <span className="grid size-14 place-items-center rounded-2xl bg-slip ring-1 ring-rule">
        <Smartphone className="size-7" />
      </span>
      <span className="flex items-center gap-1">
        <span className="h-0.5 w-5 bg-ink-faint" />
        <span className="grid size-9 place-items-center rounded-full bg-match/15 text-match">
          {joined ? <Check className="size-4" strokeWidth={3} /> : <MessageCircle className="size-4" />}
        </span>
        <span className="h-0.5 w-5 bg-ink-faint" />
      </span>
      <span className={`transition-opacity duration-500 ${joined ? '' : 'opacity-60'}`}>
        <Face role={other} done={joined} />
      </span>
    </div>
  )
}

/** Bill upload: a photo of the bill is read into lines. */
export function BillArt() {
  return (
    <div aria-hidden className="flex items-center gap-3 py-2">
      <img
        src="/images/bill-sri-laptop-care.jpg"
        alt=""
        width={600}
        height={971}
        className="h-24 w-auto -rotate-3 rounded-[4px] shadow-[0_12px_24px_-12px_rgb(0_0_0/0.5)]"
      />
      <ScanLine className="size-6 shrink-0 text-ink-faint" />
      <span className="space-y-1.5 rounded-[var(--radius-slip)] bg-slip px-3 py-2.5 shadow-sm ring-1 ring-rule">
        {[70, 52, 60].map((w, i) => (
          <span key={i} className="flex items-center gap-3">
            <span className="h-1.5 rounded-full bg-rule" style={{ width: w }} />
            <span className="h-1.5 w-6 rounded-full bg-ink-faint" />
          </span>
        ))}
      </span>
    </div>
  )
}

/** Large-screen intro panel beside the Start and Join forms: both people and the three steps in brief. */
export function IntroPanel() {
  const { t } = useT()
  const points = [
    [Mic, t('point1')],
    [Languages, t('point2')],
    [BadgeCheck, t('point3')],
  ] as const
  return (
    <aside aria-hidden className="sticky top-6 hidden h-fit flex-col gap-12 overflow-hidden rounded-[28px] bg-stage p-10 lg:mt-10 lg:flex">
      <div className="flex items-end justify-center gap-6">
        <Person role="provider" className="h-64 w-auto" />
        <Person role="customer" className="h-64 w-auto" />
      </div>
      <ul className="space-y-5">
        {points.map(([Icon, text]) => (
          <li key={text} className="flex items-center gap-4 text-lg font-medium text-on-stage">
            <span className="grid size-11 shrink-0 place-items-center rounded-full bg-slip text-brand shadow-sm">
              <Icon className="size-5" />
            </span>
            {text}
          </li>
        ))}
      </ul>
    </aside>
  )
}
