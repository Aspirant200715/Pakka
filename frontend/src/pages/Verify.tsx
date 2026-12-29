import { CircleAlert, CircleCheck, CircleHelp, CircleSlash } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { pakka, type ReceiptCheck } from '../api/pakka'
import { Header, Spinner } from '../components/ui'
import { useT } from '../i18n'

// The check code travels after '#', so it never reaches server logs; read it once and clean the address bar.
let code: string | null = null
if (typeof window !== 'undefined' && window.location.pathname.startsWith('/verify/')) {
  code = window.location.hash.slice(1) || null
  if (code) window.history.replaceState(null, '', window.location.pathname)
}

/** Public receipt check behind the QR code. Shows status only: never names, items or amounts. */
export default function Verify() {
  const { t, lang } = useT()
  const { publicId = '' } = useParams()
  const [result, setResult] = useState<ReceiptCheck | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    pakka
      .checkReceipt(publicId, code)
      .then(setResult)
      .catch(() => setFailed(true))
  }, [publicId])

  const view = !result
    ? null
    : result.status === 'VALID'
      ? { Icon: CircleCheck, tone: 'text-match', title: t('vValid'), body: t('vValidBody') }
      : result.status === 'MISMATCH'
        ? { Icon: CircleAlert, tone: 'text-danger', title: t('vMismatch'), body: t('vMismatchBody') }
        : result.status === 'REVOKED'
          ? { Icon: CircleSlash, tone: 'text-review', title: t('vRevoked'), body: t('vRevokedBody') }
          : { Icon: CircleHelp, tone: 'text-ink-soft', title: t('vUnknown'), body: t('vUnknownBody') }

  return (
    <div className="min-h-dvh">
      <Header />
      <main className="mx-auto max-w-xl px-4 py-10 sm:px-6">
        <h1 className="text-[2rem] font-bold">{t('vTitle')}</h1>
        {!result && !failed && <Spinner label={t('loading')} />}
        {failed && <p className="mt-6 text-ink-soft">{t('errorGeneric')}</p>}
        {view && (
          <section className="slip mt-6 px-5 py-6 sm:px-7" aria-live="polite">
            <p className={`flex items-center gap-3 text-xl font-bold ${view.tone}`}>
              <view.Icon aria-hidden className="size-7 shrink-0" />
              <span className="text-ink">{view.title}</span>
            </p>
            <p className="mt-2 text-ink-soft">{view.body}</p>
            {result?.status === 'VALID' && result.superseded && (
              <p className="mt-3 border-l-4 border-review bg-review-wash py-2 pr-3 pl-3 text-sm font-medium">{t('vSuperseded')}</p>
            )}
            {result?.status === 'VALID' && (
              <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 border-t border-dashed border-rule pt-4 text-sm">
                <dt className="text-ink-soft">{t('rcScope')}</dt>
                <dd className="font-semibold">{result.kind === 'bill_matched' ? t('rcScopeBill') : t('rcScopeQuote')}</dd>
                <dt className="text-ink-soft">{t('rcVersion')}</dt>
                <dd>{result.version_no}</dd>
                <dt className="text-ink-soft">{t('rcIssued')}</dt>
                <dd>{new Date(result.issued_on).toLocaleDateString(lang, { dateStyle: 'medium' })}</dd>
                <dt className="text-ink-soft">{t('rcDigest')}</dt>
                <dd className="amount">{result.version_digest_prefix}…</dd>
              </dl>
            )}
            <p className="mt-5 text-xs text-ink-faint">{t('rcDisclaimer')}</p>
            <p className="mt-2 text-xs font-semibold text-ink-soft">{t('tagline')}</p>
          </section>
        )}
      </main>
    </div>
  )
}
