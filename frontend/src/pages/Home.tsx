import { Link } from 'react-router'
import { QuoteSlip } from '../components/QuoteSlip'
import { Header } from '../components/ui'
import { useT, type Lang } from '../i18n'

const SAMPLE_LABELS: Record<Lang, [string, string, string, string, string]> = {
  'en-IN': ['Keyboard replacement', 'Service charge', '31 December', '3 months', 'Included'],
  'hi-IN': ['कीबोर्ड बदलना', 'सर्विस चार्ज', '31 दिसंबर', '3 महीने', 'शामिल'],
  'bn-IN': ['কীবোর্ড বদল', 'সার্ভিস চার্জ', '৩১ ডিসেম্বর', '৩ মাস', 'অন্তর্ভুক্ত'],
  'kn-IN': ['ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆ', 'ಸರ್ವೀಸ್ ಚಾರ್ಜ್', '31 ಡಿಸೆಂಬರ್', '3 ತಿಂಗಳು', 'ಸೇರಿದೆ'],
}

/** What a Kannada-speaking technician said; highlighted words are what each line was taken from. */
function SpokenQuote() {
  return (
    <figure className="max-w-md rounded-2xl rounded-bl-sm bg-carbon px-4 py-3" lang="kn">
      <blockquote className="text-[1.05rem] leading-relaxed">
        "<mark className="evidence bg-transparent text-ink">ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆಗೆ 1500</mark> ರೂಪಾಯಿ,{' '}
        <mark className="evidence bg-transparent text-ink">ಸರ್ವೀಸ್ ಚಾರ್ಜ್ 300</mark>. ನಾಳೆ ಕೊಡ್ತೀನಿ, ಮೂರು ತಿಂಗಳು ವಾರಂಟಿ."
      </blockquote>
      <figcaption className="mt-1 text-sm text-ink-soft" lang="en">
        Technician, Kannada
      </figcaption>
    </figure>
  )
}

export default function Home() {
  const { t, lang } = useT()
  const [kb, svc, date, months, taxIn] = SAMPLE_LABELS[lang]
  const steps = [t('how1'), t('how2'), t('how3'), t('how4')]

  return (
    <div className="min-h-dvh">
      <Header />
      <main>
        <section className="mx-auto grid max-w-5xl gap-10 px-4 pt-8 pb-16 sm:px-6 md:grid-cols-[1.05fr_1fr] md:items-center md:gap-14 md:pt-16">
          <div>
            <p className="font-[family-name:var(--font-stamp)] text-xl font-semibold text-stamp">{t('tagline')}</p>
            <h1 className="mt-3 text-[2.35rem] font-bold tracking-tight sm:text-5xl">{t('heroTitle')}</h1>
            <p className="mt-5 max-w-[36ch] text-lg text-ink-soft sm:text-xl">{t('heroBody')}</p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                to="/new"
                className="inline-flex min-h-13 items-center rounded-[var(--radius-control)] bg-ink px-6 text-lg font-semibold text-paper no-underline shadow-[0_2px_0_0_rgb(0_0_0/0.18)] transition hover:bg-ink/90 active:translate-y-px"
              >
                {t('start')}
              </Link>
              <a href="#sample" className="text-ink-soft underline decoration-rule underline-offset-4 hover:text-ink">
                {t('sample')}
              </a>
            </div>
          </div>

          <div id="sample" className="flex flex-col gap-4">
            <SpokenQuote />
            <QuoteSlip
              heading={t('version', { n: 1 })}
              lines={[
                { key: 'l1', label: kb, original: lang === 'en-IN' ? undefined : 'Keyboard replacement', paise: 150000 },
                { key: 'l2', label: svc, original: lang === 'en-IN' ? undefined : 'Service charge', paise: 30000 },
              ]}
              totalLabel={t('total')}
              totalPaise={180000}
              meta={[
                { label: t('taxLabel'), value: taxIn },
                { label: t('delivery'), value: date },
                { label: t('warranty'), value: months },
              ]}
              footer={<span>{t('sampleLabel')}</span>}
              stamp={t('stampText')}
            />
          </div>
        </section>

        <section className="border-t border-rule bg-slip/60">
          <div className="mx-auto grid max-w-5xl gap-12 px-4 py-14 sm:px-6 md:grid-cols-2">
            <div>
              <h2 className="text-2xl font-bold">{t('howTitle')}</h2>
              <ol className="mt-6 space-y-5">
                {steps.map((s, i) => (
                  <li key={s} className="flex gap-4">
                    <span
                      aria-hidden
                      className="grid size-9 shrink-0 place-items-center rounded-full border-2 border-ink font-semibold amount"
                    >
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
              <p className="mt-6 text-sm text-ink-faint">
                Speech, translation, reading and document understanding by Sarvam AI.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
