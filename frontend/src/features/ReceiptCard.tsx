import { FileCheck2, Printer, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { pakka, type Readback, type Receipt, type Session } from '../api/pakka'
import { Button, Notice, Wordmark } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

/** Split "label: ₹1,500" into its label and amount (same text the read-back shows and both confirmed). */
function splitAmount(text: string): [string, string | null] {
  const i = text.lastIndexOf(': ₹')
  return i < 0 ? [text, null] : [text.slice(0, i), text.slice(i + 2)]
}

/**
 * Receipt for a confirmed quote (or a bill that matched it): signed on the server, checkable by anyone through
 * the QR code. The browser prints it, so every Indian script renders properly in the saved PDF.
 */
export function ReceiptCard({ session, versionId }: { session: Session; versionId: string }) {
  const { t, lang } = useT()
  const errorText = useErrorText()
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [readback, setReadback] = useState<Readback | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function get() {
    setBusy(true)
    setError(null)
    try {
      const [r, rb] = await Promise.all([pakka.issueReceipt(session), pakka.readback(session, versionId, lang)])
      setReceipt(r)
      setReadback(rb)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const items = readback?.lines.filter((l) => l.key.startsWith('item:') || l.key === 'discount') ?? []
  const total = readback?.lines.find((l) => l.key === 'total')
  const meta = readback?.lines.filter((l) => ['tax', 'delivery', 'warranty'].includes(l.key)) ?? []
  const [totalLabel, totalAmount] = total ? splitAmount(total.text) : ['', null]
  const issued = receipt ? new Date(receipt.issued_at).toLocaleString(lang, { dateStyle: 'medium', timeStyle: 'short' }) : ''

  return (
    <section aria-labelledby="receipt-title" className="mt-10 space-y-5 border-t border-rule pt-8">
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-full bg-carbon text-ink-soft">
          <FileCheck2 aria-hidden className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="receipt-title" className="text-xl font-bold">
            {t('rcTitle')}
          </h2>
          <p className="mt-1 text-ink-soft">{t('rcBody')}</p>
        </div>
      </div>
      {!receipt && (
        <Button tone="secondary" busy={busy} onClick={get}>
          {t('rcGet')}
        </Button>
      )}

      {receipt && readback && (
        <>
          <article className="receipt-print slip px-5 py-6 sm:px-8" lang={lang.slice(0, 2)}>
            <div className="flex items-center justify-between gap-4 border-b border-dashed border-rule pb-4">
              <Wordmark />
              <span className="text-sm font-semibold text-ink-soft">{t('rcTitle')}</span>
            </div>
            <p className="mt-4 flex items-start gap-2 font-semibold">
              <ShieldCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-match" />
              {receipt.kind === 'bill_matched' ? t('rcScopeBill') : t('rcScopeQuote')}
            </p>

            <ul className="mt-4 divide-y divide-rule">
              {items.map((l) => {
                const [label, amount] = splitAmount(l.text)
                return (
                  <li key={l.key} className="flex items-baseline justify-between gap-4 py-2.5">
                    <span className="min-w-0">{label}</span>
                    {amount && <span className="amount shrink-0 font-semibold">{amount}</span>}
                  </li>
                )
              })}
            </ul>
            <div className="flex items-baseline justify-between gap-4 border-t-2 border-ink pt-2.5">
              <span className="font-semibold">{totalLabel}</span>
              <span className="amount text-2xl font-bold">{totalAmount}</span>
            </div>
            {meta.length > 0 && (
              <ul className="mt-3 space-y-0.5 text-sm">
                {meta.map((m) => (
                  <li key={m.key}>{m.text}</li>
                ))}
              </ul>
            )}

            <div className="mt-6 grid gap-5 border-t border-dashed border-rule pt-5 sm:grid-cols-[1fr_auto]">
              <dl className="grid grid-cols-[auto_1fr] content-start gap-x-4 gap-y-1.5 text-sm">
                <dt className="text-ink-soft">{t('rcVersion')}</dt>
                <dd className="font-semibold">{receipt.version_no}</dd>
                <dt className="text-ink-soft">{t('rcIssued')}</dt>
                <dd>{issued}</dd>
                <dt className="text-ink-soft">{t('rcDigest')}</dt>
                <dd className="amount break-all">{receipt.version_sha256.slice(0, 24)}</dd>
                <dt className="text-ink-soft">{t('rcCode')}</dt>
                <dd className="amount font-semibold break-all">{receipt.check}</dd>
              </dl>
              <figure className="justify-self-start text-center sm:justify-self-end">
                <img src={receipt.qr} alt={t('rcScan')} width={132} height={132} className="size-33 rounded-md bg-white p-1 ring-1 ring-rule" />
                <figcaption className="mt-1.5 max-w-36 text-xs text-ink-soft">{t('rcScan')}</figcaption>
              </figure>
            </div>
            <p className="mt-5 border-t border-dashed border-rule pt-3 text-xs text-ink-faint">{t('rcDisclaimer')}</p>
            <p className="mt-2 text-xs font-semibold text-ink-soft">{t('tagline')}</p>
          </article>

          <div className="flex flex-wrap items-center gap-3">
            <Button tone="secondary" onClick={() => window.print()}>
              <Printer aria-hidden className="size-4" />
              {t('rcPrint')}
            </Button>
            <a href={receipt.verify_url} target="_blank" rel="noopener noreferrer" className="btn btn-quiet">
              {t('rcOpenVerify')}
            </a>
          </div>
        </>
      )}
      {error && <Notice tone="error" title={error} />}
    </section>
  )
}
