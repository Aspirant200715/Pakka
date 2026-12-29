import { CircleCheck, CirclePlus, FileX, Pause, Play, Volume2, VolumeX } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useT } from '../i18n'
import { Person } from './StepArt'
import { Rupees, Stamp } from './ui'

const BEATS = ['p1', 'p2', 'p3', 'p4'] as const
const BEAT_MS = 5200

function Bubble({
  show,
  lang,
  tone = 'plain',
  side,
  className,
  children,
}: {
  show: boolean
  lang: string
  tone?: 'plain' | 'conflict'
  side: 'left' | 'right'
  className: string
  children: ReactNode
}) {
  return (
    <span
      lang={lang}
      className={`absolute z-20 max-w-[46%] rounded-2xl px-3 py-2 text-sm font-semibold text-ink shadow-[0_12px_28px_-14px_rgb(0_0_0/0.5)] ring-1 transition duration-500 sm:px-4 sm:py-2.5 sm:text-base motion-reduce:transition-none ${
        side === 'left' ? 'rounded-bl-sm' : 'rounded-br-sm'
      } ${tone === 'conflict' ? 'bg-slip ring-review/50' : 'bg-slip ring-rule'} ${show ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0'} ${className}`}
    >
      {children}
    </span>
  )
}

/**
 * The problem in four short scenes, before anyone has heard of Pakka: a price agreed by voice, a bill that does not match,
 * two honest memories, then the same moment with a confirmed quote. Plays while on screen; never under reduced motion.
 * Optional narration (off by default) reads each caption in the page language: public/story/{lang}-{n}.mp3, voiced by
 * Sarvam Bulbul with backend/scripts/render_story_voice.py. With the voice on, each scene lasts as long as its narration.
 */
export function ProblemStory() {
  const { t, lang } = useT()
  const root = useRef<HTMLElement>(null)
  const audio = useRef<HTMLAudioElement | null>(null)
  const [voice, setVoice] = useState(false)
  // Narration length for the clip now loaded; a scene never runs shorter than BEAT_MS.
  const [clip, setClip] = useState<{ src: string; ms: number } | null>(null)
  const [beat, setBeat] = useState(0)
  const [paused, setPaused] = useState(false)
  const [inView, setInView] = useState(false)
  const [reduced] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches)

  useEffect(() => {
    const el = root.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), {
      threshold: 0.35,
    })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  const src = `/story/${lang.slice(0, 2)}-${beat + 1}.mp3`
  const known = !voice || clip?.src === src
  const sceneMs = voice && clip ? clip.ms : BEAT_MS
  const running = inView && !paused && !reduced && known

  // Load the current scene's narration and learn its length.
  useEffect(() => {
    const a = audio.current
    if (!voice || !a) return
    a.src = src
    const onMeta = () => setClip({ src, ms: Math.max(BEAT_MS, a.duration * 1000 + 800) })
    a.addEventListener('loadedmetadata', onMeta)
    return () => {
      a.removeEventListener('loadedmetadata', onMeta)
      a.pause()
    }
  }, [voice, src])

  // Speak while the scene is playing; stop when paused or scrolled away. Narration also works under reduced motion,
  // where scenes only change when the reader picks one.
  useEffect(() => {
    const a = audio.current
    if (!a) return
    if (voice && inView && !paused && known) a.play().catch(() => undefined)
    else a.pause()
  }, [voice, inView, paused, known, src])

  useEffect(() => () => audio.current?.pause(), [])

  const toggleVoice = () => {
    audio.current ??= Object.assign(new Audio(), { preload: 'auto' })
    setVoice((v) => !v)
    setPaused(false)
  }
  const at = (...beats: number[]) => beats.includes(beat)
  const fade = (show: boolean) =>
    `transition duration-500 motion-reduce:transition-none ${show ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-4 opacity-0'}`

  return (
    <section ref={root} aria-labelledby="problem-title" className="mx-auto max-w-7xl px-4 py-[72px] sm:px-6 md:py-[120px]">
      <div className="grid items-center gap-10 md:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] md:gap-16">
        <div>
          <h2 id="problem-title" className="max-w-[18ch] text-[2rem] font-bold sm:text-[2.6rem]">
            {t('probTitle')}
          </h2>

          {/* One bar per scene. The running bar's fill drives the story forward. */}
          <div className="mt-8 flex gap-2">
            {BEATS.map((k, i) => (
              <button
                key={k}
                type="button"
                aria-label={t(`${k}Title`)}
                aria-current={i === beat ? 'step' : undefined}
                onClick={() => setBeat(i)}
                className="group flex-1 py-3"
              >
                <span className="block h-1.5 overflow-hidden rounded-full bg-rule transition group-hover:bg-ink-faint">
                  <span
                    key={i === beat ? `run-${beat}-${voice}-${known}` : 'idle'}
                    className="block h-full origin-left rounded-full bg-brand"
                    onAnimationEnd={() => setBeat((b) => (b + 1) % BEATS.length)}
                    style={
                      i < beat || (i === beat && reduced)
                        ? { transform: 'scaleX(1)' }
                        : i === beat && known
                          ? {
                              animation: `story-fill ${sceneMs}ms linear forwards`,
                              animationPlayState: running ? 'running' : 'paused',
                            }
                          : { transform: 'scaleX(0)' }
                    }
                  />
                </span>
              </button>
            ))}
          </div>

          <div className="mt-4 grid">
            {BEATS.map((k, i) => (
              <div key={k} aria-hidden={i !== beat} className={`[grid-area:1/1] ${fade(i === beat)}`}>
                <p className="amount text-sm font-semibold text-ink-faint">{i + 1} / 4</p>
                <h3 className="mt-1 text-2xl font-bold">{t(`${k}Title`)}</h3>
                <p className="mt-2 max-w-[42ch] text-lg text-ink-soft">{t(`${k}Body`)}</p>
              </div>
            ))}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            {!reduced && (
              <button type="button" onClick={() => setPaused((p) => !p)} className="btn btn-secondary min-h-10 px-4">
                {paused ? <Play aria-hidden className="size-4" /> : <Pause aria-hidden className="size-4" />}
                {paused ? t('play') : t('pause')}
              </button>
            )}
            <button type="button" aria-pressed={voice} onClick={toggleVoice} className="btn btn-secondary min-h-10 px-4">
              {voice ? <VolumeX aria-hidden className="size-4" /> : <Volume2 aria-hidden className="size-4" />}
              {voice ? t('voiceOff') : t('voiceOn')}
            </button>
          </div>
        </div>

        {/* The scene. Decorative: the captions carry the story for screen readers. */}
        <div aria-hidden className="relative h-[380px] overflow-hidden rounded-[28px] bg-stage sm:h-[460px]">
          <Person
            role="provider"
            className={`absolute bottom-0 -left-[4%] h-[42%] w-auto transition duration-500 sm:left-[2%] sm:h-[60%] motion-reduce:transition-none ${at(1) ? 'opacity-40' : ''}`}
          />
          <Person
            role="customer"
            className={`absolute -right-[4%] bottom-0 h-[42%] w-auto transition duration-500 sm:right-[2%] sm:h-[60%] motion-reduce:transition-none ${at(1) ? 'opacity-40' : ''}`}
          />

          {/* 1. Agreed by voice, nothing written. */}
          <span
            className={`absolute top-[4%] left-1/2 z-20 flex -translate-x-1/2 items-center gap-2 rounded-full bg-carbon px-3 py-1.5 text-sm font-semibold whitespace-nowrap text-ink-soft ${fade(at(0))}`}
          >
            <FileX className="size-4" />
            {t('probNoPaper')}
          </span>
          <Bubble show={at(0)} lang="kn" side="left" className="top-[18%] left-[4%]">
            ಕೀಬೋರ್ಡ್ ₹1,500, ಸರ್ವೀಸ್ ₹300
          </Bubble>
          <Bubble show={at(0)} lang="bn" side="right" className="top-[32%] right-[4%]">
            ঠিক আছে
          </Bubble>

          {/* 2. The bill arrives. */}
          <img
            src="/images/bill-sri-laptop-care.jpg"
            alt=""
            width={600}
            height={971}
            className={`absolute top-[5%] left-1/2 z-10 h-[56%] w-auto -translate-x-1/2 -rotate-3 rounded-[4px] shadow-[0_24px_48px_-20px_rgb(0_0_0/0.55)] sm:h-[60%] ${fade(at(1))}`}
          />

          {/* 3. Two honest memories. */}
          <span
            className={`absolute top-[5%] left-1/2 z-20 grid size-10 -translate-x-1/2 place-items-center rounded-full bg-review text-xl font-bold text-white ${fade(at(2))}`}
          >
            ?
          </span>
          <Bubble show={at(2)} lang="kn" tone="conflict" side="left" className="top-[18%] left-[4%]">
            ಕ್ಲೀನಿಂಗ್ ಬೇರೆ ಅಂತ ಹೇಳಿದ್ದೆ
          </Bubble>
          <Bubble show={at(2)} lang="bn" tone="conflict" side="right" className="top-[32%] right-[4%]">
            আপনি ₹1,800 বলেছিলেন
          </Bubble>

          {/* 4. The same bill, checked against the quote both confirmed. */}
          <div className={`absolute top-[8%] left-1/2 z-20 w-[84%] max-w-[340px] -translate-x-1/2 ${fade(at(3))}`}>
            <div className="relative rounded-[var(--radius-slip)] bg-slip px-4 pt-6 pb-2 text-sm text-ink shadow-[0_24px_48px_-20px_rgb(0_0_0/0.55)] ring-1 ring-rule sm:text-base">
              <div className="divide-y divide-rule">
                {(
                  [
                    ['Keyboard replacement', 150000, true],
                    ['Service charge', 30000, true],
                    ['Deep cleaning', 40000, false],
                  ] as const
                ).map(([label, paise, same]) => (
                  <div key={label} className="flex items-start gap-2.5 py-2">
                    {same ? (
                      <CircleCheck className="mt-0.5 size-4 shrink-0 text-match" />
                    ) : (
                      <CirclePlus className="mt-0.5 size-4 shrink-0 text-review" />
                    )}
                    <span className="min-w-0 flex-1 leading-snug">
                      <span className="block font-semibold">{label}</span>
                      <span className={`text-xs ${same ? 'text-match' : 'text-review'}`}>{same ? t('billSame') : t('billExtra')}</span>
                    </span>
                    <Rupees paise={paise} className="font-semibold" />
                  </div>
                ))}
              </div>
              <span className="absolute -top-5 -right-3 scale-75 sm:scale-90">
                <Stamp text={t('stampText')} />
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
