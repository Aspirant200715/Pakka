import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { newKey, pakka, type Readback, type Role, type Session, type Version } from '../api/pakka'
import { Button, Check, Notice, Spinner, Stamp } from '../components/ui'
import { useErrorText } from '../hooks'
import { useRealtime } from '../realtime'
import { useT } from '../i18n'

/** Split "label: ₹1,500" into its label and amount so the slip can right-align amounts. */
function splitAmount(text: string): [string, string | null] {
  const i = text.lastIndexOf(': ₹')
  return i < 0 ? [text, null] : [text.slice(0, i), text.slice(i + 2)]
}

export function Proposal({
  session,
  versionId,
  onChanged,
}: {
  session: Session
  versionId: string
  onChanged: () => void
}) {
  const { t, lang } = useT()
  const errorText = useErrorText()
  const [version, setVersion] = useState<Version | null>(null)
  const [readback, setReadback] = useState<Readback | null>(null)
  const [audioUrl, setAudioUrl] = useState<string | null>(null)
  const [loadingAudio, setLoadingAudio] = useState(false)
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [justConfirmed, setJustConfirmed] = useState(false)
  const [asking, setAsking] = useState(false)
  const [reason, setReason] = useState('')
  const [sent, setSent] = useState(false)
  const approveKey = useRef(newKey())

  const load = useCallback(async () => {
    try {
      const [v, rb] = await Promise.all([pakka.version(session, versionId), pakka.readback(session, versionId, lang)])
      setVersion(v)
      setReadback(rb)
    } catch (e) {
      setError(errorText(e))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session, versionId, lang])

  useEffect(() => {
    load()
    pakka.setLanguage(session, lang).catch(() => undefined)
  }, [load, session, lang])
  useRealtime((e) => {
    if (e.type === 'resync' || (e.type === 'approval_changed' && e.version_id === versionId)) load()
  })

  useEffect(() => {
    setAudioUrl(null)
  }, [lang, versionId])
  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl)
  }, [audioUrl])

  const mine = version?.approvals.find((a) => a.role === session.role)
  const other = version?.approvals.find((a) => a.role !== session.role)
  const confirmed = version?.state === 'CONFIRMED'

  const lines = useMemo(() => readback?.lines ?? [], [readback])

  if (!version || !readback) {
    return error ? <Notice tone="error" title={error} action={<Button tone="secondary" onClick={load}>{t('retry')}</Button>} /> : <Spinner label={t('loading')} />
  }

  async function listen() {
    setLoadingAudio(true)
    setError(null)
    try {
      const blob = await pakka.readbackAudio(session, versionId, lang)
      setAudioUrl(URL.createObjectURL(blob))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setLoadingAudio(false)
    }
  }

  async function confirm() {
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.approve(session, version!, readback!.sha256, approveKey.current)
      approveKey.current = newKey()
      if (r.version_state === 'CONFIRMED') setJustConfirmed(true)
      await load()
      onChanged()
    } catch (e) {
      setError(errorText(e))
      await load()
    } finally {
      setBusy(false)
    }
  }

  async function ask() {
    setBusy(true)
    try {
      await pakka.clarify(session, versionId, 'quote', reason.trim())
      setSent(true)
      setAsking(false)
      setReason('')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const title = lines.find((l) => l.key === 'title')?.text
  const items = lines.filter((l) => l.key.startsWith('item:') || l.key === 'discount')
  const total = lines.find((l) => l.key === 'total')
  const meta = lines.filter((l) => ['tax', 'delivery', 'warranty'].includes(l.key))
  const [totalLabel, totalAmount] = total ? splitAmount(total.text) : ['', null]

  return (
    <section aria-labelledby="proposal-title" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="proposal-title" className="text-2xl font-bold">
          {confirmed ? t('confirmedTitle') : t('readbackTitle')}
        </h2>
        <Button tone="secondary" busy={loadingAudio} onClick={listen}>
          <svg viewBox="0 0 24 24" className="size-5" fill="currentColor" aria-hidden>
            <path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" />
          </svg>
          {t('listen')}
        </Button>
      </div>
      {audioUrl && <audio controls autoPlay src={audioUrl} className="w-full" />}

      {/* Exactly the read-back text whose hash is recorded on approval. */}
      <div className="slip-carbon isolate">
        <article className="slip px-5 pt-6 pb-5 sm:px-7" lang={lang.slice(0, 2)}>
          <h3 className="border-b border-dashed border-rule pb-3 text-lg font-semibold">{title}</h3>
          <ul className="divide-y divide-rule/70">
            {items.map((l) => {
              const [label, amount] = splitAmount(l.text)
              return (
                <li key={l.key} className="flex items-baseline justify-between gap-4 py-3">
                  <span className="min-w-0 font-medium">{label}</span>
                  {amount && <span className="amount shrink-0 text-lg font-semibold">{amount}</span>}
                </li>
              )
            })}
          </ul>
          <div className="flex items-baseline justify-between gap-4 border-t-2 border-ink pt-3">
            <span className="text-lg font-semibold">{totalLabel}</span>
            <span className="amount text-3xl font-bold">{totalAmount}</span>
          </div>
          <ul className="mt-4 space-y-1 text-[0.95rem]">
            {meta.map((m) => (
              <li key={m.key} className="font-medium">
                {m.text}
              </li>
            ))}
          </ul>
          <p className="mt-4 border-t border-dashed border-rule pt-3 text-sm text-ink-faint">
            {t('version', { n: version.version_no })}, <span className="amount">{version.sha256.slice(0, 12)}</span>
          </p>
          {confirmed && (
            <div className="pointer-events-none absolute right-4 bottom-12 sm:right-8">
              <Stamp text={t('stampText')} animate={justConfirmed} />
            </div>
          )}
        </article>
      </div>

      <ul className="space-y-2">
        <ApprovalRow role={session.role} done={!!mine} label={mine ? t('youConfirmed') : t('pending')} />
        <ApprovalRow
          role={session.role === 'customer' ? 'provider' : 'customer'}
          done={!!other}
          label={other ? t('otherConfirmed') : t('waiting')}
        />
      </ul>

      {confirmed ? (
        <Notice tone="match">{t('confirmedBody', { n: version.version_no, d: version.sha256.slice(0, 12) })}</Notice>
      ) : (
        !mine && version.is_current && (
          <div className="space-y-4 rounded-[var(--radius-control)] bg-slip px-4 py-4 ring-1 ring-rule">
            <h3 className="text-lg font-semibold">{t('confirmTitle')}</h3>
            <p className="text-ink-soft">{t('confirmBody', { n: version.version_no })}</p>
            <Check checked={checked} onChange={setChecked}>
              {t('confirmCheck')}
            </Check>
            <div className="flex flex-wrap items-center gap-3">
              <Button disabled={!checked} busy={busy} onClick={confirm}>
                {t('confirm')}
              </Button>
              <Button tone="quiet" onClick={() => setAsking((a) => !a)}>
                {t('requestChange')}
              </Button>
            </div>
            {asking && (
              <div className="space-y-3">
                <label htmlFor="reason" className="font-semibold">
                  {t('changeReason')}
                </label>
                <textarea
                  id="reason"
                  rows={3}
                  maxLength={500}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-[var(--radius-control)] bg-paper px-4 py-3 ring-1 ring-inset ring-rule focus:ring-2 focus:ring-ink focus:outline-none"
                />
                <Button tone="secondary" disabled={!reason.trim()} busy={busy} onClick={ask}>
                  {t('sendRequest')}
                </Button>
              </div>
            )}
          </div>
        )
      )}
      {sent && <Notice tone="info" title={t('requestSent')} />}
      {error && <Notice tone="error" title={error} />}
    </section>
  )
}

function ApprovalRow({ role, done, label }: { role: Role; done: boolean; label: string }) {
  const { t } = useT()
  return (
    <li className="flex items-center gap-3">
      <span
        aria-hidden
        className={`grid size-7 place-items-center rounded-full ${done ? 'bg-match text-paper' : 'border-2 border-dashed border-ink-faint'}`}
      >
        {done && (
          <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="3">
            <path d="M5 12.5l4.5 4.5L19 7.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </span>
      <span>
        <span className="font-semibold">{role === 'customer' ? t('customer') : t('provider')}</span>
        <span className="text-ink-soft">: {label}</span>
      </span>
    </li>
  )
}
