import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { ArrowRight, Check, Download, CircleCheck, CirclePlus, Gavel, IdCard, Mic, Pause, Play, Plus, Scale, Wallet } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ProblemStory } from '../components/ProblemStory'
import { QuoteSlip } from '../components/QuoteSlip'
import { Header, Rupees, Stamp } from '../components/ui'
import { LANGS, useT, type Lang } from '../i18n'

gsap.registerPlugin(ScrollTrigger, useGSAP)

// One realistic sample repair used across the page.
const SHOP = 'Sri Laptop Care, Jayanagar'
const TECH = 'Ravi Kumar'
const CUST = 'Meera Das'

const SAMPLE: Record<Lang, { kb: string; svc: string; date: string; months: string; tax: string }> = {
  'en-IN': { kb: 'Keyboard replacement', svc: 'Service charge', date: '31 December', months: '3 months', tax: 'Included' },
  'hi-IN': { kb: 'कीबोर्ड बदलना', svc: 'सर्विस चार्ज', date: '31 दिसंबर', months: '3 महीने', tax: 'शामिल' },
  'bn-IN': { kb: 'কীবোর্ড বদল', svc: 'সার্ভিস চার্জ', date: '৩১ ডিসেম্বর', months: '৩ মাস', tax: 'অন্তর্ভুক্ত' },
  'kn-IN': { kb: 'ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆ', svc: 'ಸರ್ವೀಸ್ ಚಾರ್ಜ್', date: '31 ಡಿಸೆಂಬರ್', months: '3 ತಿಂಗಳು', tax: 'ಸೇರಿದೆ' },
  'te-IN': { kb: 'కీబోర్డ్ మార్పు', svc: 'సర్వీస్ చార్జ్', date: '31 డిసెంబర్', months: '3 నెలలు', tax: 'కలిపి ఉంది' },
  'gu-IN': { kb: 'કીબોર્ડ બદલવું', svc: 'સર્વિસ ચાર્જ', date: '31 ડિસેમ્બર', months: '3 મહિના', tax: 'સામેલ છે' },
}

// What the technician says, in Kannada. Marked words are the evidence each line is tied to.
const WORDS = ['ಕೀಬೋರ್ಡ್', 'ಬದಲಾವಣೆಗೆ', '1500', 'ರೂಪಾಯಿ,', 'ಸರ್ವೀಸ್', 'ಚಾರ್ಜ್', '300.', 'ಡಿಸೆಂಬರ್', '31ಕ್ಕೆ', 'ಕೊಡ್ತೀನಿ,', 'ಮೂರು', 'ತಿಂಗಳು', 'ವಾರಂಟಿ.']
const EVIDENCE = new Set([0, 1, 2, 4, 5, 6, 7, 8, 10, 11, 12])
const BARS = [0.35, 0.6, 0.9, 0.55, 1, 0.7, 0.4, 0.8, 0.5, 0.95, 0.6, 0.3, 0.7, 0.45]
const SCENES = ['s1', 's2', 's3', 's4'] as const

function StartLink({ className = '' }: { className?: string }) {
  const { t } = useT()
  return (
    <Link to="/new" className={`btn btn-primary min-h-13 px-6 text-lg no-underline ${className}`}>
      <Mic aria-hidden className="size-5" />
      {t('start')}
    </Link>
  )
}

/** A face from the drawn cast, cropped to a circle. */
function Avatar({ name }: { name: string }) {
  return (
    <span aria-hidden className="block size-8 shrink-0 overflow-hidden rounded-full bg-white ring-1 ring-rule">
      <img src={`/people/${name}.svg`} alt="" width={850} height={1200} className="w-full origin-top scale-[1.45] object-cover" />
    </span>
  )
}

// Five people at five counters. Amounts stay as numbers; only the words change language.
const CAST = [
  { face: 'ravi', name: 'Ravi Kumar', role: 'castLaptop', city: 'Bengaluru', lang: 'kn', item: 'ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆ', paise: 150000 },
  { face: 'meera', name: 'Meera Das', role: 'customer', city: 'Bengaluru', lang: 'bn', item: 'কীবোর্ড বদল', paise: 150000 },
  { face: 'harpreet', name: 'Harpreet Singh', role: 'castAc', city: 'Delhi', lang: 'hi', item: 'गैस रीफ़िल', paise: 250000 },
  { face: 'lakshmi', name: 'Lakshmi Reddy', role: 'customer', city: 'Hyderabad', lang: 'te', item: 'వాషింగ్ మెషిన్ మోటార్', paise: 320000 },
  { face: 'imran', name: 'Imran Shaikh', role: 'castMobile', city: 'Ahmedabad', lang: 'gu', item: 'સ્ક્રીન બદલવી', paise: 480000 },
] as const

/** A phone-shaped frame around a live mini screen of the app. */
function Phone({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <figure data-phone className="w-[220px] shrink-0 snap-center sm:w-[240px]">
      <div className="aspect-[1/2] rounded-[36px] bg-bezel p-2.5 shadow-[0_30px_60px_-30px_rgb(0_0_0/0.45)]">
        <div className="relative flex h-full flex-col overflow-hidden rounded-[28px] bg-paper text-ink">
          <span aria-hidden className="mx-auto mt-2 h-1.5 w-16 rounded-full bg-bezel/80" />
          {children}
        </div>
      </div>
      <figcaption className="mt-4 text-center font-semibold">{label}</figcaption>
    </figure>
  )
}

/** Product view: the three moments of a quote, as they look on a phone. */
function Phones() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        gsap.from('[data-phone]', {
          y: 80,
          rotate: (i) => [-6, 0, 6][i],
          autoAlpha: 0,
          stagger: 0.15,
          duration: 0.8,
          ease: 'power3.out',
          scrollTrigger: { trigger: root.current, start: 'top 70%', once: true },
        })
        gsap.from('[data-phone-arrow]', { x: -16, autoAlpha: 0, stagger: 0.2, delay: 0.5, scrollTrigger: { trigger: root.current, start: 'top 70%', once: true } })
        const bars = gsap.to('[data-phone-bar]', { scaleY: 0.3, duration: 0.35, ease: 'sine.inOut', stagger: { each: 0.05, yoyo: true, repeat: -1 }, paused: true })
        ScrollTrigger.create({ trigger: root.current, start: 'top bottom', end: 'bottom top', onToggle: (self) => (self.isActive ? bars.play() : bars.pause()) })
        gsap.fromTo('[data-phone-stamp]', { scale: 1.9, rotate: -24, autoAlpha: 0 }, {
          scale: 1, rotate: -11, autoAlpha: 0.92, duration: 0.45, ease: 'back.out(1.6)',
          scrollTrigger: { trigger: root.current, start: 'top 40%', once: true },
        })
      })
      return () => mm.revert()
    },
    { scope: root },
  )
  const arrow = (
    <ArrowRight data-phone-arrow aria-hidden className="hidden size-8 shrink-0 self-center text-ink-faint md:block" />
  )
  return (
    <section ref={root} className="py-[72px] md:py-[120px]">
      <h2 className="mx-auto max-w-7xl px-4 text-[2rem] font-bold sm:px-6 sm:text-[2.6rem]">{t('phonesTitle')}</h2>
      <div className="mt-10 flex snap-x snap-mandatory gap-6 overflow-x-auto px-4 pb-6 sm:px-6 md:justify-center md:gap-8 md:overflow-visible">
        <Phone label={t('phoneRecord')}>
          <div className="flex flex-1 flex-col items-center justify-center gap-5 px-4">
            <span className="flex items-center gap-2 text-xs text-ink-soft">
              <Avatar name="ravi" />
              {TECH}
            </span>
            <span className="grid size-20 place-items-center rounded-full bg-stamp text-white shadow-[0_5px_0_0_color-mix(in_srgb,var(--color-stamp)_55%,black)]">
              <Mic className="size-9" />
            </span>
            <span className="flex h-10 items-center gap-1 text-stamp">
              {BARS.map((h, i) => (
                <span key={i} data-phone-bar className="w-1 origin-center rounded-full bg-current" style={{ height: `${h * 100}%` }} />
              ))}
            </span>
            <span className="amount font-semibold">0:12 / 0:30</span>
          </div>
        </Phone>
        {arrow}
        <Phone label={t('phoneCheck')}>
          <div className="flex flex-1 flex-col justify-center gap-3 px-3">
            <p lang="kn" className="rounded-xl rounded-bl-sm bg-carbon px-3 py-2 text-[0.8rem] leading-snug">
              <span className="evidence">ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆಗೆ 1500</span> ರೂಪಾಯಿ, <span className="evidence">ಸರ್ವೀಸ್ ಚಾರ್ಜ್ 300</span>
            </p>
            <div className="slip rounded-[var(--radius-slip)] px-3 pt-3 pb-2 text-[0.8rem]">
              {[
                [SAMPLE['en-IN'].kb, 150000],
                [SAMPLE['en-IN'].svc, 30000],
              ].map(([label, paise]) => (
                <p key={label} className="flex justify-between gap-2 border-b border-rule py-1.5">
                  <span>{label}</span>
                  <Rupees paise={paise as number} className="font-semibold" />
                </p>
              ))}
              <p className="flex justify-between pt-1.5 font-bold">
                <span>{t('total')}</span>
                <Rupees paise={180000} />
              </p>
            </div>
          </div>
        </Phone>
        {arrow}
        <Phone label={t('phoneConfirm')}>
          <div className="flex flex-1 flex-col justify-center gap-4 px-3">
            <div className="slip rounded-[var(--radius-slip)] px-3 py-3 text-[0.8rem]">
              <p className="font-semibold">{SHOP}</p>
              <p className="mt-2 flex justify-between border-t-2 border-ink pt-1.5 font-bold">
                <span>{t('total')}</span>
                <Rupees paise={180000} />
              </p>
            </div>
            {/* The stamp gets its own row so it never covers the total or the names. */}
            <div className="flex justify-center py-1">
              <span data-phone-stamp>
                <Stamp text={t('stampText')} className="text-lg" />
              </span>
            </div>
            {[
              ['meera', CUST],
              ['ravi', TECH],
            ].map(([face, name]) => (
              <p key={face} className="flex items-center gap-2 text-xs font-semibold">
                <Avatar name={face} />
                {name}
                <span className="ml-auto grid size-5 place-items-center rounded-full bg-match text-slip">
                  <Check className="size-3" strokeWidth={3.5} />
                </span>
              </p>
            ))}
          </div>
        </Phone>
      </div>
    </section>
  )
}

/** Price line in every language, sliding sideways as the page scrolls. The number never changes. */
function Ticker() {
  const root = useRef<HTMLDivElement>(null)
  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        gsap.fromTo(
          '[data-track]',
          { xPercent: 0 },
          { xPercent: -50, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'bottom top', scrub: 0.4 } },
        )
      })
      return () => mm.revert()
    },
    { scope: root },
  )
  const items = [...LANGS, ...LANGS]
  return (
    <div ref={root} aria-hidden className="overflow-hidden border-y border-rule bg-slip py-6">
      <div data-track className="flex w-max gap-14 pl-4">
        {items.map((l, i) => (
          <span key={i} lang={l.short} className="flex items-baseline gap-4 whitespace-nowrap text-[1.75rem] font-semibold text-ink-soft sm:text-[2.4rem]">
            <Rupees paise={150000} className="font-bold text-ink" />
            {SAMPLE[l.code].kb}
          </span>
        ))}
      </div>
    </div>
  )
}

/** The people Pakka is for. Scrolls sideways while pinned on wide screens; swipes on phones. */
function Cast() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(min-width: 768px) and (prefers-reduced-motion: no-preference)', () => {
        const track = root.current!.querySelector<HTMLElement>('[data-cast-track]')!
        const distance = () => Math.max(0, track.scrollWidth - window.innerWidth + 48)
        gsap.to(track, {
          x: () => -distance(),
          ease: 'none',
          scrollTrigger: { trigger: root.current, start: 'top top', end: () => `+=${distance()}`, pin: true, scrub: 0.5, invalidateOnRefresh: true },
        })
        gsap.from('[data-cast-card]', {
          y: 60,
          autoAlpha: 0,
          stagger: 0.1,
          duration: 0.6,
          ease: 'power3.out',
          scrollTrigger: { trigger: root.current, start: 'top 75%', once: true },
        })
      })
      return () => mm.revert()
    },
    { scope: root },
  )
  return (
    <section ref={root} className="overflow-hidden py-[72px] md:flex md:min-h-[100svh] md:flex-col md:justify-center md:py-16">
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
        <h2 className="max-w-[20ch] text-[2rem] font-bold sm:text-[2.6rem]">{t('castTitle')}</h2>
        <p className="mt-3 max-w-[52ch] text-lg text-ink-soft">{t('castBody')}</p>
      </div>
      <ul
        data-cast-track
        className="mt-10 flex snap-x snap-mandatory gap-5 overflow-x-auto px-4 pb-4 sm:px-6 md:w-max md:snap-none md:overflow-visible md:pl-[max(1.5rem,calc((100vw-80rem)/2+1.5rem))]"
      >
        {CAST.map((c) => (
          <li
            key={c.name}
            data-cast-card
            className="group w-[78vw] max-w-[300px] shrink-0 snap-start overflow-hidden rounded-[20px] bg-slip ring-1 ring-rule transition-shadow hover:shadow-[0_24px_48px_-28px_rgb(0_0_0/0.45)] md:w-[300px]"
          >
            <div className="aspect-[1.618/1] overflow-hidden bg-carbon">
              <img
                src={`/people/${c.face}.svg`}
                alt=""
                width={850}
                height={1200}
                loading="lazy"
                className="mx-auto h-[150%] w-auto translate-y-[6%] transition-transform duration-500 group-hover:-translate-y-[2%]"
              />
            </div>
            <div className="p-5">
              <p className="font-semibold">{c.name}</p>
              <p className="text-sm text-ink-soft">
                {t(c.role)}, {c.city}
              </p>
              <p lang={c.lang} className="mt-4 flex items-baseline justify-between gap-3 border-t border-dashed border-rule pt-3">
                <span className="min-w-0 truncate">{c.item}</span>
                <Rupees paise={c.paise} className="shrink-0 font-bold" />
              </p>
              <p className="mt-1 text-sm font-medium text-ink-faint">{LANGS.find((l) => l.short === c.lang)?.native}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

/**
 * Hero with a "portal": a phone-sized window that, on scroll, opens to fill the screen.
 * Inside it a pinned, scrubbed story plays: spoken, written down, heard in every language, confirmed.
 * Under reduced motion the same content renders as a plain static section.
 */
function PortalHero() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)

  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        const section = root.current!
        const q = gsap.utils.selector(section)
        const frame = q('[data-frame]')[0] as HTMLElement
        const preview = q('[data-preview]')[0] as HTMLElement
        const rect = () => {
          const s = section.getBoundingClientRect()
          const f = frame.getBoundingClientRect()
          return { top: f.top - s.top, left: f.left - s.left, right: s.right - f.right, bottom: s.bottom - f.bottom, w: f.width, h: f.height }
        }
        const place = () => {
          const r = rect()
          gsap.set(preview, { top: r.top, left: r.left, width: r.w, height: r.h })
        }
        const clip = () => {
          const r = rect()
          return `inset(${r.top}px ${r.right}px ${r.bottom}px ${r.left}px round 28px)`
        }

        place()
        gsap.set(q('[data-portal]'), { autoAlpha: 1 })
        gsap.set(q('[data-main]'), { autoAlpha: 0 })
        gsap.set(q('[data-caption]'), { autoAlpha: 0, y: 24 })
        gsap.set(q('[data-word]'), { autoAlpha: 0.12 })
        gsap.set(q('[data-mark]'), { scaleX: 0 })
        gsap.set(q('[data-line]'), { autoAlpha: 0, y: 14 })
        gsap.set(q('[data-layer]:not([data-layer="0"])'), { autoAlpha: 0, y: 10 })
        gsap.set(q('[data-tick]'), { scale: 0 })
        gsap.set(q('[data-stamp]'), { autoAlpha: 0, scale: 1.9, rotate: -24 })

        const tl = gsap.timeline({
          defaults: { ease: 'power2.out' },
          scrollTrigger: {
            trigger: section,
            start: 'top top',
            end: '+=420%',
            pin: true,
            scrub: 0.6,
            invalidateOnRefresh: true,
            onRefresh: place,
          },
        })

        // One load sequence: headline rises, people step in, Ravi starts talking.
        const intro = gsap.timeline({ defaults: { ease: 'power3.out' } })
        intro
          .from(q('[data-hword]'), { yPercent: 110, duration: 0.7, stagger: 0.05 })
          .from(q('[data-rise]'), { y: 80, autoAlpha: 0, duration: 0.8, stagger: 0.15 }, 0.2)
          .from(q('[data-bubble]'), { scale: 0.6, autoAlpha: 0, transformOrigin: '0% 100%', duration: 0.45, ease: 'back.out(2)' }, 0.8)

        // While the first screen is visible, the bubble cycles through languages and the phone listens.
        const say = gsap.timeline({ repeat: -1, paused: true })
        gsap.set(q('[data-say]:not([data-say="0"])'), { autoAlpha: 0, y: 8 })
        LANGS.forEach((_, i) => {
          const next = (i + 1) % LANGS.length
          say.to(q(`[data-say="${i}"]`), { autoAlpha: 0, y: -8, duration: 0.25 }, i * 1.8 + 1.5).to(
            q(`[data-say="${next}"]`),
            { autoAlpha: 1, y: 0, duration: 0.25 },
            i * 1.8 + 1.6,
          )
        })
        const bars = gsap.to(q('[data-live-bar]'), {
          scaleY: 0.25,
          duration: 0.35,
          ease: 'sine.inOut',
          stagger: { each: 0.06, yoyo: true, repeat: -1 },
          paused: true,
        })
        ScrollTrigger.create({
          start: -1,
          end: () => window.innerHeight * 0.4,
          onToggle: (self) => {
            if (self.isActive) {
              say.play()
              bars.play()
            } else {
              say.pause()
              bars.pause()
            }
          },
        })

        tl.to(q('[data-person="left"]'), { xPercent: -80, autoAlpha: 0, duration: 0.5 }, 0)
          .to(q('[data-person="right"]'), { xPercent: 80, autoAlpha: 0, duration: 0.5 }, 0)
          .to(q('[data-bubble]'), { y: -30, autoAlpha: 0, duration: 0.3 }, 0)
          .fromTo(q('[data-portal]'), { clipPath: clip }, { clipPath: 'inset(0px 0px 0px 0px round 0px)', ease: 'power2.inOut', duration: 1.2 }, 0)
          .to(q('[data-copy]'), { autoAlpha: 0, y: -48, duration: 0.6 }, 0)
          .to(preview, { autoAlpha: 0, scale: 1.12, duration: 0.5 }, 0.55)
          .to(q('[data-main]'), { autoAlpha: 1, duration: 0.5 }, 0.9)

          // 1. The technician says the price.
          .to(q('[data-caption="0"]'), { autoAlpha: 1, y: 0, duration: 0.4 }, 1.3)
          .to(q('[data-word]'), { autoAlpha: 1, stagger: 0.09, duration: 0.2 }, 1.4)
          .fromTo(q('[data-bar]'), { scaleY: 0.3 }, { scaleY: 1, stagger: { each: 0.05, yoyo: true, repeat: 3 }, duration: 0.18 }, 1.4)

          // 2. Pakka writes it down, tied to the words.
          .to(q('[data-caption="0"]'), { autoAlpha: 0, y: -24, duration: 0.3 }, 3)
          .to(q('[data-caption="1"]'), { autoAlpha: 1, y: 0, duration: 0.4 }, 3.1)
          .to(q('[data-mark]'), { scaleX: 1, stagger: 0.06, duration: 0.25 }, 3.2)
          .to(q('[data-line]'), { autoAlpha: 1, y: 0, stagger: 0.15, duration: 0.35 }, 3.5)

        // 3. Each person hears it in their language: the labels change, the numbers never do.
        tl.to(q('[data-caption="1"]'), { autoAlpha: 0, y: -24, duration: 0.3 }, 4.8).to(
          q('[data-caption="2"]'),
          { autoAlpha: 1, y: 0, duration: 0.4 },
          4.9,
        )
        for (let i = 1; i < LANGS.length; i++) {
          const at = 5 + (i - 1) * 0.45
          tl.to(q(`[data-layer="${i - 1}"]`), { autoAlpha: 0, y: -10, duration: 0.2 }, at).to(
            q(`[data-layer="${i}"]`),
            { autoAlpha: 1, y: 0, duration: 0.2 },
            at + 0.1,
          )
        }

        // 4. Both confirm the same version.
        tl.to(q('[data-caption="2"]'), { autoAlpha: 0, y: -24, duration: 0.3 }, 7.4)
          .to(q('[data-caption="3"]'), { autoAlpha: 1, y: 0, duration: 0.4 }, 7.5)
          .to(q('[data-tick]'), { scale: 1, stagger: 0.35, duration: 0.3, ease: 'back.out(2.5)' }, 7.7)
          .to(q('[data-stamp]'), { autoAlpha: 0.92, scale: 1, rotate: -11, duration: 0.35, ease: 'back.out(1.6)' }, 8.5)
          .to({}, { duration: 0.8 })
      })
      return () => mm.revert()
    },
    { scope: root },
  )

  return (
    <section ref={root} aria-label={t('howTitle')} className="relative h-[100svh] min-h-[640px] overflow-hidden motion-reduce:h-auto">
      {/* The first screen: headline and the closed portal. */}
      <div className="flex h-full flex-col motion-reduce:h-auto">
        <Header wide />
        <div className="mx-auto grid w-full max-w-7xl flex-1 content-center items-center gap-6 px-4 pb-6 sm:gap-8 sm:pb-10 sm:px-6 md:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] md:gap-24 xl:gap-32 motion-reduce:py-12">
          <div data-copy>
            <h1 className="max-w-[14ch] text-[2.1rem] font-bold sm:mt-3 sm:text-[3.5rem] xl:text-[4rem]">
              {t('heroTitle')
                .split(' ')
                .map((w, i) => (
                  <span key={i} className="inline-block overflow-hidden pb-[0.08em] align-bottom">
                    <span data-hword className="inline-block">
                      {w}&nbsp;
                    </span>
                  </span>
                ))}
            </h1>
            <p className="mt-4 max-w-[30ch] text-xl font-semibold text-ink sm:mt-5 sm:text-2xl">{t('heroPitch')}</p>
            <p className="mt-2 max-w-[44ch] text-ink-soft sm:text-lg">{t('heroBody')}</p>
            <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 sm:mt-8">
              <StartLink />
              <a href="#listen" className="btn btn-quiet">
                {t('heroListen')}
              </a>
            </div>
            <p className="mt-5 text-sm text-ink-faint">{t('heroFine')}</p>
          </div>
          <div aria-hidden className="relative mx-auto w-[78%] max-w-sm md:w-auto md:max-w-none motion-reduce:hidden">
            <div
              data-frame
              className="aspect-[1.618/1] w-full rounded-[28px] bg-stage shadow-[0_0_0_8px_var(--color-bezel),0_40px_80px_-40px_rgb(0_0_0/0.5)] md:aspect-[1/1.618] md:shadow-[0_0_0_12px_var(--color-bezel),0_40px_80px_-40px_rgb(0_0_0/0.5)] md:h-[min(62svh,560px)] md:w-auto xl:h-[min(66svh,620px)]"
            />
            {/* Ravi quotes, Meera listens. Drawn people in front of the phone. */}
            <span data-person="left" className="pointer-events-none absolute -bottom-2 -left-[22%] z-20 block w-[38%] md:-left-[46%] md:w-[64%]">
              <img data-rise src="/people/ravi.svg" alt="" width={850} height={1200} className="w-full" />
            </span>
            <span data-person="right" className="pointer-events-none absolute -right-[22%] -bottom-2 z-20 block w-[38%] md:-right-[38%] md:w-[58%]">
              <img data-rise src="/people/meera.svg" alt="" width={850} height={1200} className="w-full" />
            </span>
            <span
              data-bubble
              className="absolute top-3 left-[10%] z-30 grid rounded-2xl rounded-bl-sm bg-slip px-4 py-2.5 text-sm font-semibold text-ink shadow-[0_12px_28px_-14px_rgb(0_0_0/0.5)] ring-1 ring-rule md:top-[10%] md:-left-[40%] md:text-base"
            >
              {LANGS.map((l, i) => (
                <span key={l.code} data-say={i} lang={l.short} className="flex items-baseline gap-2 whitespace-nowrap [grid-area:1/1]">
                  {SAMPLE[l.code].kb}
                  <Rupees paise={150000} />
                </span>
              ))}
            </span>
          </div>
        </div>
      </div>

      {/* The portal stage. Clipped to the frame at first; opens to the full screen on scroll. */}
      <div
        data-portal
        className="invisible absolute inset-0 bg-stage text-on-stage motion-reduce:visible motion-reduce:static motion-reduce:py-20"
      >
        {/* What shows through the closed portal: a recording in progress. */}
        <div data-preview aria-hidden className="absolute flex flex-col items-center justify-center gap-3 p-4 text-center md:gap-6 md:p-6 motion-reduce:hidden">
          <p className="hidden text-sm text-on-stage-soft md:block">{SHOP}</p>
          <span className="mt-6 grid size-14 md:mt-0 place-items-center rounded-full bg-stamp text-white md:size-20">
            <Mic className="size-7 md:size-9" />
          </span>
          <span className="flex h-10 items-center gap-1">
            {BARS.map((h, i) => (
              <span key={i} data-live-bar className="w-1 origin-center rounded-full bg-on-stage" style={{ height: `${h * 100}%` }} />
            ))}
          </span>
          <p className="amount font-semibold">
            {t('recording')} 0:12
          </p>
        </div>

        <div data-main className="mx-auto grid h-full w-full max-w-7xl content-center items-center gap-6 px-4 sm:px-6 md:grid-cols-[0.9fr_1.1fr] md:gap-16">
          <ol className="grid motion-reduce:gap-8">
            {SCENES.map((k, i) => (
              <li key={k} data-caption={i} className="[grid-area:1/1] motion-reduce:[grid-area:auto]">
                <p className="amount text-sm font-semibold text-on-stage-soft">{i + 1} / 4</p>
                <h2 className="mt-2 text-[1.75rem] font-bold sm:text-[2.6rem]">{t(`${k}Title`)}</h2>
                <p className="mt-3 max-w-[38ch] text-on-stage-soft sm:text-lg">{t(`${k}Body`)}</p>
              </li>
            ))}
          </ol>

          <div className="mx-auto w-full max-w-md space-y-4">
            <figure className="rounded-2xl bg-slip/85 px-4 py-3 ring-1 ring-rule">
              <figcaption className="flex items-center gap-3 text-sm text-on-stage-soft">
                <span className="flex h-5 items-center gap-0.5" aria-hidden>
                  {BARS.slice(0, 8).map((h, i) => (
                    <span key={i} data-bar className="w-0.5 origin-center rounded-full bg-stamp" style={{ height: `${h * 100}%` }} />
                  ))}
                </span>
                <Avatar name="ravi" />
                {TECH}, {t('provider')}
              </figcaption>
              <blockquote lang="kn" className="mt-1.5 text-[1.05rem] leading-relaxed sm:text-lg">
                {WORDS.map((w, i) => (
                  <span key={i} data-word className="relative mr-[0.3em] inline-block">
                    {EVIDENCE.has(i) && (
                      <span data-mark aria-hidden className="absolute inset-x-0 bottom-[0.15em] h-[0.42em] origin-left rounded-sm bg-stamp/50" />
                    )}
                    <span className="relative">{w}</span>
                  </span>
                ))}
              </blockquote>
              <p className="mt-1 text-sm text-on-stage-soft">{t('spokenGloss')}</p>
            </figure>

            <div className="slip-carbon isolate">
              <article className="slip px-5 pt-5 pb-4 text-ink ring-1 ring-on-stage/10 sm:px-6">
                <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-rule pb-2.5">
                  <h3 className="font-semibold">{SHOP}</h3>
                  <span className="grid text-right text-sm font-semibold text-ink-soft">
                    {LANGS.map((l, i) => (
                      <span key={l.code} data-layer={i} lang={l.short} aria-hidden={i > 0} className={`[grid-area:1/1] ${i > 0 ? 'motion-reduce:hidden' : ''}`}>
                        {l.native}
                      </span>
                    ))}
                  </span>
                </div>
                <ul className="divide-y divide-rule">
                  {(['kb', 'svc'] as const).map((key, row) => (
                    <li key={key} data-line className="flex items-baseline justify-between gap-4 py-2.5">
                      <span className="grid min-w-0 font-medium">
                        {LANGS.map((l, i) => (
                          <span key={l.code} data-layer={i} lang={l.short} aria-hidden={i > 0} className={`[grid-area:1/1] ${i > 0 ? 'motion-reduce:hidden' : ''}`}>
                            {SAMPLE[l.code][key]}
                          </span>
                        ))}
                      </span>
                      <Rupees paise={row === 0 ? 150000 : 30000} className="shrink-0 font-semibold" />
                    </li>
                  ))}
                </ul>
                <div data-line className="flex items-baseline justify-between border-t-2 border-ink pt-2.5">
                  <span className="font-semibold">{t('total')}</span>
                  <Rupees paise={180000} className="text-2xl font-bold" />
                </div>
                <ul className="mt-4 grid grid-cols-2 gap-3 border-t border-dashed border-rule pt-3 text-sm">
                  {[
                    [CUST, t('customer'), 'meera'],
                    [TECH, t('provider'), 'ravi'],
                  ].map(([name, role, face]) => (
                    <li key={name} className="flex items-center gap-2">
                      <span className="relative grid size-6 shrink-0 place-items-center rounded-full border-2 border-dashed border-ink-faint">
                        <span data-tick className="absolute inset-[-2px] grid place-items-center rounded-full bg-match text-slip">
                          <Check aria-hidden className="size-3.5" strokeWidth={3.5} />
                        </span>
                      </span>
                      <Avatar name={face} />
                      <span className="min-w-0 leading-tight">
                        <span className="block font-semibold">{name}</span>
                        <span className="text-ink-soft">{role}</span>
                      </span>
                    </li>
                  ))}
                </ul>
                <div data-stamp className="pointer-events-none absolute top-[42%] right-[28%]">
                  <Stamp text={t('stampText')} />
                </div>
              </article>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

/** The same quote read aloud in each language, with a live waveform drawn from the audio. */
function Listen() {
  const { t, lang } = useT()
  const [demoLang, setDemoLang] = useState<Lang>(lang)
  const [playing, setPlaying] = useState(false)
  const audio = useRef<HTMLAudioElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const graph = useRef<{ ctx: AudioContext; analyser: AnalyserNode } | null>(null)
  const s = SAMPLE[demoLang]

  useEffect(() => setDemoLang(lang), [lang])
  useEffect(() => {
    audio.current?.pause()
  }, [demoLang])

  useEffect(() => {
    if (!playing) return
    let raf = 0
    const draw = () => {
      const g = graph.current
      const c = canvas.current
      if (g && c) {
        const data = new Uint8Array(g.analyser.frequencyBinCount)
        g.analyser.getByteFrequencyData(data)
        const ctx2d = c.getContext('2d')!
        const { width, height } = c
        ctx2d.clearRect(0, 0, width, height)
        const bars = 40
        ctx2d.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--color-stamp').trim() || '#c2234a'
        for (let i = 0; i < bars; i++) {
          const v = data[Math.floor((i / bars) * data.length * 0.7)] / 255
          const h = Math.max(4, v * height)
          ctx2d.fillRect(i * (width / bars) + 2, (height - h) / 2, width / bars - 4, h)
        }
      }
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(raf)
  }, [playing])

  async function toggle() {
    const el = audio.current
    if (!el) return
    if (!graph.current) {
      const ctx = new AudioContext()
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      ctx.createMediaElementSource(el).connect(analyser).connect(ctx.destination)
      graph.current = { ctx, analyser }
    }
    await graph.current.ctx.resume()
    if (el.paused) await el.play()
    else el.pause()
  }

  return (
    <section id="listen" className="mx-auto max-w-7xl scroll-mt-6 px-4 py-[72px] sm:px-6 md:py-[120px]">
      <div className="grid gap-12 md:grid-cols-[1fr_1.1fr] md:items-center md:gap-16">
        <div>
          <h2 className="text-[2rem] font-bold sm:text-[2.6rem]">{t('demoTitle')}</h2>
          <p className="mt-3 max-w-[40ch] text-lg text-ink-soft">{t('demoBody')}</p>
          <div role="group" aria-label={t('yourLanguage')} className="mt-8 flex flex-wrap gap-2">
            {LANGS.map((l) => (
              <button
                key={l.code}
                type="button"
                aria-pressed={demoLang === l.code}
                lang={l.short}
                onClick={() => setDemoLang(l.code)}
                className={`btn min-h-11 px-4 ${demoLang === l.code ? 'btn-primary' : 'btn-secondary'}`}
              >
                {l.native}
              </button>
            ))}
          </div>
          <div className="mt-8 flex items-center gap-5">
            <button
              type="button"
              onClick={toggle}
              aria-label={playing ? t('pause') : t('play')}
              aria-pressed={playing}
              className="grid size-16 shrink-0 place-items-center rounded-full bg-stamp text-white shadow-[0_5px_0_0_color-mix(in_srgb,var(--color-stamp)_55%,black)] transition-[transform,box-shadow] duration-75 active:translate-y-[5px] active:shadow-none"
            >
              {playing ? <Pause aria-hidden className="size-7" fill="currentColor" /> : <Play aria-hidden className="ml-1 size-7" fill="currentColor" />}
            </button>
            <canvas ref={canvas} width={320} height={56} className="h-14 w-full max-w-xs" aria-hidden />
          </div>
          <audio
            ref={audio}
            src={`/demo/quote-${demoLang.slice(0, 2)}.mp3`}
            preload="none"
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onEnded={() => setPlaying(false)}
          />
        </div>
        <div lang={demoLang.slice(0, 2)}>
          <QuoteSlip
            heading={SHOP}
            lines={[
              { key: 'l1', label: s.kb, original: demoLang === 'en-IN' ? undefined : SAMPLE['en-IN'].kb, paise: 150000 },
              { key: 'l2', label: s.svc, original: demoLang === 'en-IN' ? undefined : SAMPLE['en-IN'].svc, paise: 30000 },
            ]}
            totalLabel={t('total')}
            totalPaise={180000}
            meta={[
              { label: t('taxLabel'), value: s.tax },
              { label: t('delivery'), value: s.date },
              { label: t('warranty'), value: s.months },
            ]}
            footer={<span>{t('sampleLabel')}</span>}
          />
        </div>
      </div>
    </section>
  )
}

/** The final bill, photographed, lined up against the confirmed quote. */
function BillShowcase() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        const tl = gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 65%', once: true } })
        tl.from('[data-photo]', { autoAlpha: 0, y: 32, rotate: -4, duration: 0.6, ease: 'power3.out' })
          .from('[data-row]', { autoAlpha: 0, x: -20, stagger: 0.18, duration: 0.4, ease: 'power2.out' }, '-=0.2')
          .from('[data-sum]', { autoAlpha: 0, y: 12, duration: 0.4 }, '-=0.1')
      })
      return () => mm.revert()
    },
    { scope: root },
  )
  const rows: [string, number, boolean][] = [
    [SAMPLE['en-IN'].kb, 150000, true],
    [SAMPLE['en-IN'].svc, 30000, true],
    [t('billCleaning'), 40000, false],
  ]
  return (
    <section ref={root} className="border-y border-rule bg-slip">
      <div className="mx-auto grid max-w-7xl gap-12 px-4 py-[72px] sm:px-6 md:grid-cols-[0.8fr_1.2fr] md:items-center md:gap-16 md:py-[120px]">
        <figure data-photo className="mx-auto w-full max-w-[300px] rotate-[-2deg]">
          <img
            src="/images/bill-sri-laptop-care.jpg"
            alt={t('billPhotoAlt')}
            width={600}
            height={971}
            loading="lazy"
            className="aspect-[1/1.618] w-full rounded-[var(--radius-slip)] object-cover shadow-[0_24px_48px_-28px_rgb(0_0_0/0.55)]"
          />
        </figure>
        <div>
          <h2 className="text-[2rem] font-bold sm:text-[2.6rem]">{t('billTitle')}</h2>
          <p className="mt-3 max-w-[46ch] text-lg text-ink-soft">{t('billBody')}</p>
          <ul className="mt-8 divide-y divide-rule border-y border-rule">
            {rows.map(([label, paise, same]) => {
              const Icon = same ? CircleCheck : CirclePlus
              return (
                <li key={label} data-row className="flex items-center gap-3 py-4">
                  <Icon aria-hidden className={`size-5 shrink-0 ${same ? 'text-match' : 'text-review'}`} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold">{label}</span>
                    <span className={`text-sm font-medium ${same ? 'text-match' : 'text-review'}`}>
                      {same ? t('billSame') : t('billExtra')}
                    </span>
                  </span>
                  <Rupees paise={paise} className="font-semibold" />
                </li>
              )
            })}
          </ul>
          <dl data-sum className="mt-6 grid grid-cols-3 gap-4">
            <div>
              <dt className="text-sm text-ink-soft">{t('agreedTotal')}</dt>
              <dd>
                <Rupees paise={180000} className="text-xl font-bold" />
              </dd>
            </div>
            <div>
              <dt className="text-sm text-ink-soft">{t('billedTotal')}</dt>
              <dd>
                <Rupees paise={220000} className="text-xl font-bold" />
              </dd>
            </div>
            <div>
              <dt className="text-sm text-ink-soft">{t('difference')}</dt>
              <dd className="text-review">
                <span className="amount text-xl font-bold">+₹400</span>
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </section>
  )
}

/** Downloadable samples so anyone can run the full flow: spoken quotes in every language and two bill photos. */
function Samples() {
  const { t } = useT()
  const steps = ['samplesStep1', 'samplesStep2', 'samplesStep3', 'samplesStep4'] as const
  const bills = [
    ['bill-extra-charge.jpg', 'billExtraLabel'],
    ['bill-matches.jpg', 'billMatchLabel'],
  ] as const
  return (
    <section id="samples" className="mx-auto max-w-7xl scroll-mt-6 px-4 py-[72px] sm:px-6 md:py-[120px]">
      <div className="grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:gap-16">
        <div>
          <h2 className="text-[2rem] font-bold sm:text-[2.6rem]">{t('samplesTitle')}</h2>
          <p className="mt-3 max-w-[46ch] text-lg text-ink-soft">{t('samplesBody')}</p>
          <ol className="mt-8 space-y-4">
            {steps.map((k, i) => (
              <li key={k} className="flex gap-4">
                <span className="amount grid size-8 shrink-0 place-items-center rounded-full bg-brand text-sm font-bold text-on-brand">
                  {i + 1}
                </span>
                <span className="pt-1">{t(k)}</span>
              </li>
            ))}
          </ol>
          <StartLink className="mt-8" />
        </div>
        <div className="space-y-10">
          <div>
            <h3 className="text-lg font-semibold">{t('samplesAudio')}</h3>
            <ul className="mt-4 grid gap-3 sm:grid-cols-2">
              {LANGS.map((l) => (
                <li key={l.code} className="rounded-2xl bg-slip p-4 ring-1 ring-rule">
                  <div className="flex items-center justify-between gap-3">
                    <span lang={l.short} className="font-semibold">
                      {l.native}
                    </span>
                    <a
                      href={`/samples/quote-${l.short}.mp3`}
                      download={`pakka-sample-quote-${l.short}.mp3`}
                      className="btn btn-quiet min-h-9 px-0 text-sm"
                    >
                      <Download aria-hidden className="size-4" />
                      {t('download')}
                    </a>
                  </div>
                  <audio controls preload="none" src={`/samples/quote-${l.short}.mp3`} className="mt-3 h-10 w-full" />
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="text-lg font-semibold">{t('samplesBills')}</h3>
            <ul className="mt-4 grid grid-cols-2 gap-4">
              {bills.map(([name, label]) => (
                <li key={name}>
                  <a href={`/samples/${name}`} download={`pakka-sample-${name}`} className="group block no-underline">
                    <img
                      src={`/samples/${name}`}
                      alt={t(label)}
                      width={600}
                      height={971}
                      loading="lazy"
                      className="aspect-[1/1.618] w-full rounded-[var(--radius-slip)] object-cover shadow-[0_16px_32px_-20px_rgb(0_0_0/0.45)] ring-1 ring-rule transition group-hover:-translate-y-1 group-active:translate-y-0"
                    />
                    <span className="mt-3 block text-sm font-medium text-ink">{t(label)}</span>
                    <span className="mt-1 inline-flex items-center gap-1.5 text-sm text-ink-soft group-hover:text-ink">
                      <Download aria-hidden className="size-4" />
                      {t('download')}
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}

/** Short answers to what people ask at the counter. Native disclosure, one open at a time is not enforced. */
function Faq() {
  const { t } = useT()
  const items = [1, 2, 3, 4, 5] as const
  return (
    <section className="mx-auto max-w-7xl px-4 pb-[72px] sm:px-6 md:pb-[120px]">
      <div className="grid gap-10 md:grid-cols-[0.8fr_1.2fr] md:gap-16">
        <h2 className="text-[1.75rem] font-bold sm:text-[2.2rem]">{t('faqTitle')}</h2>
        <div className="divide-y divide-rule border-y border-rule">
          {items.map((n) => (
            <details key={n} className="group py-1">
              <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-3 font-semibold transition-colors hover:text-ink-soft [&::-webkit-details-marker]:hidden">
                {t(`faq${n}q`)}
                <Plus aria-hidden className="size-5 shrink-0 transition-transform duration-200 group-open:rotate-45" />
              </summary>
              <p className="max-w-[60ch] pb-5 text-ink-soft">{t(`faq${n}a`)}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}

export default function Home() {
  const { t } = useT()
  return (
    <div className="min-h-dvh overflow-x-clip">
      <main>
        <PortalHero />
        <Ticker />
        <ProblemStory />
        <Phones />
        <Cast />
        <Listen />
        <BillShowcase />
        <section className="mx-auto max-w-7xl px-4 py-[72px] sm:px-6 md:py-[120px]">
          <h2 className="text-[1.75rem] font-bold">{t('limitsTitle')}</h2>
          <ul className="mt-8 grid grid-cols-2 gap-6 md:grid-cols-4">
            {(
              [
                [Wallet, 'limitPay'],
                [IdCard, 'limitId'],
                [Scale, 'limitFair'],
                [Gavel, 'limitLegal'],
              ] as const
            ).map(([Icon, key]) => (
              <li key={key} className="flex flex-col gap-3">
                <span className="relative grid size-14 place-items-center rounded-full bg-carbon text-ink-soft">
                  <Icon aria-hidden className="size-6" />
                  <span aria-hidden className="absolute h-0.5 w-12 rotate-45 rounded-full bg-danger/70" />
                </span>
                <span className="font-semibold">{t(key)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-8 max-w-[52ch] text-ink-soft">{t('limitNote')}</p>
        </section>
        <Samples />
        <Faq />
        <section className="bg-stage text-on-stage">
          <div className="mx-auto flex max-w-7xl flex-col items-start gap-8 px-4 py-[72px] sm:px-6 md:flex-row md:items-end md:justify-between md:py-[120px]">
            <div>
              <h2 className="max-w-[18ch] text-[2rem] font-bold sm:text-[2.6rem]">{t('ctaTitle')}</h2>
              <p className="mt-3 max-w-[44ch] text-lg text-on-stage-soft">{t('ctaBody')}</p>
            </div>
            <Link
              to="/new"
              className="btn btn-primary min-h-13 px-6 text-lg no-underline"
            >
              <Mic aria-hidden className="size-5" />
              {t('start')}
            </Link>
          </div>
        </section>
      </main>
      <footer className="bg-stage text-on-stage-soft">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 border-t border-on-stage/10 px-4 py-6 text-sm sm:px-6">
          <span>
            <span className="font-semibold text-on-stage">{t('tagline')}</span>
          </span>
          <span>{t('footer')}</span>
        </div>
      </footer>
    </div>
  )
}
