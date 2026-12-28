import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Customer, Technician, VoiceBars } from '../components/Characters'
import { QuoteSlip } from '../components/QuoteSlip'
import { Header, Rupees, Stamp } from '../components/ui'
import { LANGS, useT, type Lang } from '../i18n'

gsap.registerPlugin(ScrollTrigger, useGSAP)

const SAMPLE: Record<Lang, { kb: string; svc: string; date: string; months: string; tax: string }> = {
  'en-IN': { kb: 'Keyboard replacement', svc: 'Service charge', date: '31 December', months: '3 months', tax: 'Included' },
  'hi-IN': { kb: 'कीबोर्ड बदलना', svc: 'सर्विस चार्ज', date: '31 दिसंबर', months: '3 महीने', tax: 'शामिल' },
  'bn-IN': { kb: 'কীবোর্ড বদল', svc: 'সার্ভিস চার্জ', date: '৩১ ডিসেম্বর', months: '৩ মাস', tax: 'অন্তর্ভুক্ত' },
  'kn-IN': { kb: 'ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆ', svc: 'ಸರ್ವೀಸ್ ಚಾರ್ಜ್', date: '31 ಡಿಸೆಂಬರ್', months: '3 ತಿಂಗಳು', tax: 'ಸೇರಿದೆ' },
  'te-IN': { kb: 'కీబోర్డ్ మార్పు', svc: 'సర్వీస్ చార్జ్', date: '31 డిసెంబర్', months: '3 నెలలు', tax: 'కలిపి ఉంది' },
  'gu-IN': { kb: 'કીબોર્ડ બદલવું', svc: 'સર્વિસ ચાર્જ', date: '31 ડિસેમ્બર', months: '3 મહિના', tax: 'સામેલ છે' },
}

const SPOKEN = ['ಕೀಬೋರ್ಡ್', 'ಬದಲಾವಣೆಗೆ', '1500', 'ರೂಪಾಯಿ,', 'ಸರ್ವೀಸ್', 'ಚಾರ್ಜ್', '300.', 'ನಾಳೆ', 'ಕೊಡ್ತೀನಿ.']
const EVIDENCE = new Set([0, 1, 2, 4, 5, 6])

function CtaLink({ children }: { children: React.ReactNode }) {
  return (
    <Link
      to="/new"
      className="group inline-flex min-h-13 items-center gap-3 rounded-[var(--radius-control)] bg-ink px-6 text-lg font-semibold text-paper no-underline shadow-[0_3px_0_0_rgb(0_0_0/0.25)] transition hover:-translate-y-0.5 hover:shadow-[0_5px_0_0_rgb(0_0_0/0.25)] active:translate-y-px active:shadow-none"
    >
      <svg viewBox="0 0 24 24" className="size-5 transition group-hover:scale-110" fill="currentColor" aria-hidden>
        <path d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 1 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a.9.9 0 1 0-1.8 0 4.2 4.2 0 0 1-8.4 0 .9.9 0 1 0-1.8 0 6 6 0 0 0 5.1 5.93V20H8.6a.9.9 0 1 0 0 1.8h6.8a.9.9 0 1 0 0-1.8h-2.5v-2.57A6 6 0 0 0 18 11.5Z" />
      </svg>
      {children}
    </Link>
  )
}

function Hero() {
  const { t } = useT()
  return (
    <section className="mx-auto grid max-w-6xl gap-10 px-4 pt-6 pb-20 sm:px-6 md:grid-cols-[1.1fr_1fr] md:items-center md:gap-12 md:pt-14">
      <div>
        <p className="font-[family-name:var(--font-stamp)] text-xl font-semibold text-stamp">{t('tagline')}</p>
        <h1 className="mt-3 text-[2.4rem] leading-[1.08] font-bold tracking-tight sm:text-[3.4rem]">{t('heroTitle')}</h1>
        <p className="mt-5 max-w-[38ch] text-lg text-ink-soft sm:text-xl">{t('heroBody')}</p>
        <div className="mt-8 flex flex-wrap items-center gap-5">
          <CtaLink>{t('start')}</CtaLink>
          <a href="#listen" className="font-medium text-ink-soft underline decoration-rule underline-offset-4 hover:text-ink">
            {t('demoTitle')}
          </a>
        </div>
        <ul className="mt-8 flex flex-wrap gap-2" aria-label="Languages">
          {LANGS.map((l) => (
            <li key={l.code} lang={l.short} className="chip">
              {l.native}
            </li>
          ))}
        </ul>
      </div>

      <div className="relative mx-auto w-full max-w-md">
        <div className="grid grid-cols-2 items-end gap-4">
          <figure className="relative">
            <Technician talking className="w-full drop-shadow-sm" title={t('techName')} />
            <figcaption className="mt-2 text-center text-sm text-ink-soft">{t('techName')}</figcaption>
            <div className="absolute -top-4 left-1/2 flex -translate-x-1/2 items-center gap-2 rounded-full bg-slip px-3 py-1.5 shadow-sm ring-1 ring-rule">
              <VoiceBars />
            </div>
          </figure>
          <figure>
            <Customer listening className="w-full drop-shadow-sm" title={t('custName')} />
            <figcaption className="mt-2 text-center text-sm text-ink-soft">{t('custName')}</figcaption>
          </figure>
        </div>
        <div className="relative mt-6 rotate-[-1.5deg]">
          <QuoteSlip
            heading={t('version', { n: 1 })}
            lines={[
              { key: 'l1', label: SAMPLE['en-IN'].kb, paise: 150000 },
              { key: 'l2', label: SAMPLE['en-IN'].svc, paise: 30000 },
            ]}
            totalLabel={t('total')}
            totalPaise={180000}
            footer={<span>{t('sampleLabel')}</span>}
            stamp={t('stampText')}
          />
        </div>
      </div>
    </section>
  )
}

/** Pinned, scroll-scrubbed story: spoken, written, heard in two languages, confirmed. */
function Story() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)
  const steps = [
    [t('s1Title'), t('s1Body')],
    [t('s2Title'), t('s2Body')],
    [t('s3Title'), t('s3Body')],
    [t('s4Title'), t('s4Body')],
  ]

  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        gsap.set('.st-text', { autoAlpha: 0, y: 24 })
        gsap.set('.st-text-0', { autoAlpha: 1, y: 0 })
        gsap.set(['.st-transcript', '.st-slip', '.st-bn', '.st-stamp', '.st-tick'], { autoAlpha: 0 })
        gsap.set('.st-word', { opacity: 0.12 })
        gsap.set('.st-line', { y: 28, autoAlpha: 0 })

        const tl = gsap.timeline({
          defaults: { ease: 'power2.out' },
          scrollTrigger: { trigger: root.current, start: 'top top', end: '+=320%', scrub: 0.6, pin: true },
        })
        tl.to('.st-bars', { scale: 1.25, duration: 0.6 })
          .to('.st-text-0', { autoAlpha: 0, y: -24, duration: 0.4 }, '+=0.3')
          .to('.st-text-1', { autoAlpha: 1, y: 0, duration: 0.4 })
          .to('.st-transcript', { autoAlpha: 1, duration: 0.3 }, '<')
          .to('.st-word', { opacity: 1, stagger: 0.08, duration: 0.2 })
          .to('.st-slip', { autoAlpha: 1, duration: 0.3 })
          .to('.st-line', { y: 0, autoAlpha: 1, stagger: 0.15, duration: 0.4 })
          .to('.st-text-1', { autoAlpha: 0, y: -24, duration: 0.4 }, '+=0.2')
          .to('.st-text-2', { autoAlpha: 1, y: 0, duration: 0.4 })
          .to('.story .char-phones', { opacity: 1, y: 0, duration: 0.4 }, '<')
          .to('.st-kn', { autoAlpha: 0, duration: 0.3 })
          .to('.st-bn', { autoAlpha: 1, duration: 0.3 }, '<')
          .to('.st-text-2', { autoAlpha: 0, y: -24, duration: 0.4 }, '+=0.3')
          .to('.st-text-3', { autoAlpha: 1, y: 0, duration: 0.4 })
          .to('.st-tick', { autoAlpha: 1, scale: 1, stagger: 0.25, duration: 0.3 })
          .fromTo(
            '.st-stamp',
            { autoAlpha: 0, scale: 2, rotate: -26 },
            { autoAlpha: 1, scale: 1, rotate: -11, duration: 0.5, ease: 'back.out(2.2)' },
          )
          .to({}, { duration: 0.4 })
      })
      return () => mm.revert()
    },
    { scope: root },
  )

  return (
    <section ref={root} aria-label={t('howTitle')} className="story relative overflow-hidden border-y border-rule bg-slip/50">
      <div className="mx-auto grid min-h-svh max-w-6xl content-center gap-10 px-4 py-10 sm:px-6 md:grid-cols-[1fr_1.25fr] md:items-center md:gap-12">
        <div className="relative order-2 min-h-48 md:order-1 md:min-h-64">
          {steps.map(([title, body], i) => (
            <div key={title} className={`st-text st-text-${i} absolute inset-x-0 top-0 md:top-1/2 md:-translate-y-1/2`}>
              <p className="amount text-sm font-semibold text-stamp">{i + 1} / 4</p>
              <h2 className="mt-1 text-3xl font-bold sm:text-4xl">{title}</h2>
              <p className="mt-3 max-w-[42ch] text-lg text-ink-soft">{body}</p>
            </div>
          ))}
        </div>

        <div className="order-1 md:order-2">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-[8rem_1fr_8rem] md:items-start md:gap-4">
            <div className="flex items-center gap-3 md:col-start-1 md:row-start-1 md:flex-col">
              <Technician talking className="w-16 shrink-0 md:w-full" title={t('techName')} />
              <span className="st-bars inline-block origin-center">
                <VoiceBars />
              </span>
              <span aria-hidden className="st-tick inline-grid size-7 scale-50 place-items-center rounded-full bg-match text-paper">
                ✓
              </span>
            </div>
            <div className="flex items-center justify-end gap-3 md:col-start-3 md:row-start-1 md:flex-col md:justify-start">
              <span aria-hidden className="st-tick order-first inline-grid size-7 scale-50 place-items-center rounded-full bg-match text-paper md:order-last">
                ✓
              </span>
              <Customer className="w-16 shrink-0 md:w-full" title={t('custName')} />
            </div>
            <div className="col-span-2 space-y-3 md:col-span-1 md:col-start-2 md:row-start-1">
              <p className="st-transcript rounded-2xl rounded-tl-sm bg-carbon px-3 py-2 text-[0.95rem] leading-relaxed" lang="kn">
                {SPOKEN.map((w, i) => (
                  <span key={i} className={`st-word ${EVIDENCE.has(i) ? 'evidence' : ''}`}>
                    {w}{' '}
                  </span>
                ))}
              </p>
              <div className="st-slip slip relative rounded-b-md px-4 pt-5 pb-4">
                {(
                  [
                    ['ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆ', SAMPLE['bn-IN'].kb, 150000],
                    ['ಸರ್ವೀಸ್ ಚಾರ್ಜ್', SAMPLE['bn-IN'].svc, 30000],
                  ] as const
                ).map(([kn, bn, paise]) => (
                  <div key={kn} className="st-line flex items-baseline justify-between gap-3 border-b border-rule/70 py-2">
                    <span className="relative min-w-0 font-medium">
                      <span className="st-kn" lang="kn">
                        {kn}
                      </span>
                      <span className="st-bn absolute inset-0 whitespace-nowrap" lang="bn">
                        {bn}
                      </span>
                    </span>
                    <Rupees paise={paise} className="font-semibold" />
                  </div>
                ))}
                <div className="st-line flex items-baseline justify-between pt-2">
                  <span className="font-semibold">{t('total')}</span>
                  <Rupees paise={180000} className="text-2xl font-bold" />
                </div>
                <div className="st-stamp pointer-events-none absolute -bottom-7 -left-3">
                  <Stamp text={t('stampText')} />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

/** Real Sarvam voices, pre-recorded, with a live waveform drawn from the audio itself. */
function VoiceDemo() {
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
    <section id="listen" className="mx-auto max-w-6xl scroll-mt-6 px-4 py-20 sm:px-6">
      <div className="grid gap-10 md:grid-cols-[1fr_1.1fr] md:items-center">
        <div>
          <h2 className="text-3xl font-bold sm:text-4xl">{t('demoTitle')}</h2>
          <p className="mt-3 max-w-[40ch] text-lg text-ink-soft">{t('demoBody')}</p>
          <div role="tablist" aria-label={t('yourLanguage')} className="mt-6 inline-flex flex-wrap gap-1 rounded-full bg-carbon p-1">
            {LANGS.map((l) => (
              <button
                key={l.code}
                role="tab"
                aria-selected={demoLang === l.code}
                lang={l.short}
                onClick={() => setDemoLang(l.code)}
                className={`min-h-10 rounded-full px-4 font-semibold transition ${demoLang === l.code ? 'bg-ink text-paper shadow-sm' : 'text-ink-soft hover:text-ink'}`}
              >
                {l.native}
              </button>
            ))}
          </div>
          <div className="mt-6 flex items-center gap-4">
            <button
              type="button"
              onClick={toggle}
              aria-label={playing ? t('pause') : t('play')}
              className="grid size-16 shrink-0 place-items-center rounded-full bg-stamp text-white shadow-[0_8px_24px_-8px_var(--color-stamp)] transition hover:scale-105 active:scale-95"
            >
              {playing ? (
                <svg viewBox="0 0 24 24" className="size-7" fill="currentColor" aria-hidden>
                  <rect x="6" y="5" width="4" height="14" rx="1" />
                  <rect x="14" y="5" width="4" height="14" rx="1" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" className="ml-1 size-7" fill="currentColor" aria-hidden>
                  <path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" />
                </svg>
              )}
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
            heading={t('version', { n: 1 })}
            lines={[
              { key: 'l1', label: s.kb, original: demoLang === 'en-IN' ? undefined : 'Keyboard replacement', paise: 150000 },
              { key: 'l2', label: s.svc, original: demoLang === 'en-IN' ? undefined : 'Service charge', paise: 30000 },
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

function BillPreview() {
  const { t } = useT()
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add('(prefers-reduced-motion: no-preference)', () => {
        gsap.from('.bill-row', {
          x: -24,
          autoAlpha: 0,
          stagger: 0.15,
          duration: 0.5,
          ease: 'power2.out',
          scrollTrigger: { trigger: root.current, start: 'top 70%', once: true },
        })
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
    <section ref={root} className="border-t border-rule bg-slip/50">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-20 sm:px-6 md:grid-cols-[1fr_1.1fr] md:items-center">
        <div>
          <h2 className="text-3xl font-bold sm:text-4xl">{t('billTitle')}</h2>
          <p className="mt-3 max-w-[44ch] text-lg text-ink-soft">{t('billBody')}</p>
        </div>
        <div className="slip-carbon isolate">
          <div className="slip px-5 pt-6 pb-5">
            <ul className="divide-y divide-rule/70">
              {rows.map(([label, paise, same]) => (
                <li key={label} className="bill-row flex items-center justify-between gap-3 py-3">
                  <span className="min-w-0">
                    <span className="block font-medium">{label}</span>
                    <span className={`mt-0.5 inline-flex items-center gap-1.5 text-sm font-semibold ${same ? 'text-match' : 'text-review'}`}>
                      <span aria-hidden className={`size-2 rounded-full ${same ? 'bg-match' : 'bg-review'}`} />
                      {same ? t('billSame') : t('billExtra')}
                    </span>
                  </span>
                  <Rupees paise={paise} className={`font-semibold ${same ? '' : 'text-review'}`} />
                </li>
              ))}
            </ul>
            <div className="mt-2 grid grid-cols-2 gap-3 border-t-2 border-ink pt-3">
              <div>
                <p className="text-sm text-ink-soft">{t('version', { n: 1 })}</p>
                <Rupees paise={180000} className="text-xl font-bold" />
              </div>
              <div className="text-right">
                <p className="text-sm text-ink-soft">{t('billTitle')}</p>
                <Rupees paise={220000} className="text-xl font-bold text-review" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

export default function Home() {
  const { t } = useT()
  const steps = [t('how1'), t('how2'), t('how3'), t('how4')]
  return (
    <div className="min-h-dvh overflow-x-clip">
      <Header />
      <main>
        <Hero />
        <Story />
        <VoiceDemo />
        <BillPreview />
        <section className="mx-auto grid max-w-6xl gap-12 px-4 py-20 sm:px-6 md:grid-cols-2">
          <div>
            <h2 className="text-2xl font-bold">{t('howTitle')}</h2>
            <ol className="mt-6 space-y-5">
              {steps.map((s, i) => (
                <li key={s} className="flex gap-4">
                  <span aria-hidden className="amount grid size-9 shrink-0 place-items-center rounded-full border-2 border-ink font-semibold">
                    {i + 1}
                  </span>
                  <span className="pt-1 text-lg">{s}</span>
                </li>
              ))}
            </ol>
          </div>
          <div>
            <h2 className="text-2xl font-bold">{t('limitsTitle')}</h2>
            <p className="mt-6 max-w-[52ch] text-lg text-ink-soft">{t('limits')}</p>
          </div>
        </section>
        <section className="mx-auto max-w-6xl px-4 pb-24 sm:px-6">
          <div className="relative overflow-hidden rounded-[28px] bg-ink px-6 py-12 text-paper sm:px-12">
            <h2 className="max-w-[20ch] text-3xl font-bold sm:text-4xl">{t('ctaTitle')}</h2>
            <p className="mt-3 max-w-[44ch] text-lg opacity-80">{t('ctaBody')}</p>
            <Link
              to="/new"
              className="mt-8 inline-flex min-h-13 items-center rounded-[var(--radius-control)] bg-paper px-6 text-lg font-semibold text-ink no-underline shadow-[0_3px_0_0_rgb(0_0_0/0.25)] transition hover:-translate-y-0.5 active:translate-y-px"
            >
              {t('start')}
            </Link>
            <span aria-hidden className="absolute -right-6 -bottom-8 rotate-[-14deg] rounded-full border-4 border-stamp/40 px-8 py-3 font-[family-name:var(--font-stamp)] text-5xl font-extrabold text-stamp/40">
              {t('stampText')}
            </span>
          </div>
        </section>
      </main>
      <footer className="border-t border-rule">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-6 text-sm text-ink-soft sm:px-6">
          <span>{t('footer')}</span>
          <span>Speech, translation and reading by Sarvam AI</span>
        </div>
      </footer>
    </div>
  )
}
