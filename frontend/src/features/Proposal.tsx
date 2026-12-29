import { Check as CheckIcon, Play } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { newKey, pakka, type Lang, type Readback, type Role, type Session, type Teachback, type Version } from '../api/pakka'
import { ConfirmArt } from '../components/StepArt'
import { Tour } from '../components/Tour'
import { ActionBar, Button, Check, formatInr, Notice, ScreenHeader, Spinner, Stamp } from '../components/ui'
import { useErrorText, useLabels } from '../hooks'
import { useRealtime } from '../realtime'
import { useT } from '../i18n'
import { TeachBack } from './TeachBack'

/** Split "label: ₹1,500" into its label and amount so the slip can right-align amounts. */
function splitAmount(text: string): [string, string | null] {
  const i = text.lastIndexOf(': ₹')
  return i < 0 ? [text, null] : [text.slice(0, i), text.slice(i + 2)]
}

export function Proposal({
  session,
  versionId,
  otherLang,
  onChanged,
  children,
}: {
  session: Session
  versionId: string
  otherLang: Lang | null
  onChanged: () => void
  /** Shown after the quote and before the confirm bar, so the sticky bar never covers it. */
  children?: ReactNode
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
  // Teach-back (customer only, when the quote asks for it): null until the server says whether it is required.
  const [teachback, setTeachback] = useState<{ required: boolean; challenge: Teachback | null } | null>(null)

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
  }, [load])
  useRealtime((e) => {
    if (e.type === 'resync' || (e.type === 'approval_changed' && e.version_id === versionId)) load()
  })

  useEffect(() => {
    setAudioUrl(null)
  }, [lang, versionId])
  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl)
  }, [audioUrl])

  const needsTeachback = session.role === 'customer' && !!version?.is_current && version.state !== 'CONFIRMED'
  useEffect(() => {
    if (!needsTeachback) return
    let live = true
    pakka
      .teachback(session, versionId, lang)
      .then((r) => live && setTeachback({ required: r.required, challenge: r.challenges[0] ?? null }))
      .catch(() => live && setTeachback({ required: false, challenge: null }))
    return () => {
      live = false
    }
  }, [needsTeachback, session, versionId, lang])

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

  const saidBack =
    !needsTeachback || (teachback !== null && (!teachback.required || ['PASSED', 'MANUAL_REVIEWED'].includes(teachback.challenge?.status ?? '')))
  const title = lines.find((l) => l.key === 'title')?.text
  const items = lines.filter((l) => l.key.startsWith('item:') || l.key === 'discount')
  const total = lines.find((l) => l.key === 'total')
  const meta = lines.filter((l) => ['tax', 'delivery', 'warranty'].includes(l.key))
  const [totalLabel, totalAmount] = total ? splitAmount(total.text) : ['', null]

  return (
    <section aria-labelledby="proposal-title" className="space-y-8">
      <ScreenHeader
        step={t('stepOf', { n: 3 })}
        title={confirmed ? t('confirmedTitle') : t('readbackTitle')}
        body={confirmed ? undefined : t('readbackBody')}
        art={<ConfirmArt me={session.role} myLang={lang} otherLang={otherLang} mineDone={!!mine} otherDone={!!other} />}
      />
      <div className="-mt-4 flex flex-wrap items-center gap-4">
        <Button tone="secondary" data-tour="listen" busy={loadingAudio} onClick={listen}>
          {!loadingAudio && <Play aria-hidden className="size-4" fill="currentColor" />}
          {t('listen')}
        </Button>
        {audioUrl && <audio controls autoPlay src={audioUrl} className="h-11 min-w-0 flex-1" />}
      </div>

      {/* Exactly the read-back text whose hash is recorded on approval. */}
      <div className="slip-carbon isolate">
        <article className="slip px-5 pt-6 pb-5 sm:px-7" lang={lang.slice(0, 2)}>
          <h3 className="border-b border-dashed border-rule pb-3 text-lg font-semibold">{title}</h3>
          <ul className="divide-y divide-rule">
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

      {version.version_no > 1 && <VersionChanges session={session} version={version} />}

      <ul className="space-y-2">
        <ApprovalRow role={session.role} done={!!mine} label={mine ? t('youConfirmed') : t('pending')} />
        <ApprovalRow
          role={session.role === 'customer' ? 'provider' : 'customer'}
          done={!!other}
          label={other ? t('otherConfirmed') : t('waiting')}
        />
      </ul>

      {!mine && needsTeachback && teachback?.required && teachback.challenge && (
        <TeachBack session={session} challenge={teachback.challenge} onChange={(c) => setTeachback({ required: true, challenge: c })} />
      )}

      {children}
      {confirmed ? (
        <Notice tone="match">{t('confirmedBody', { n: version.version_no, d: version.sha256.slice(0, 12) })}</Notice>
      ) : (
        !mine && version.is_current && (
          <>
            {asking && (
              <div className="space-y-3 border-t border-rule pt-6">
                <label htmlFor="reason" className="font-semibold">
                  {t('changeReason')}
                </label>
                <textarea
                  id="reason"
                  rows={3}
                  maxLength={500}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="field py-3"
                />
                <Button tone="secondary" disabled={!reason.trim()} busy={busy} onClick={ask}>
                  {t('sendRequest')}
                </Button>
              </div>
            )}
            {/* Everything needed to confirm stays on screen. */}
            <ActionBar>
              <div data-tour="confirm" className="w-full">
                <Check checked={checked} onChange={setChecked}>
                  {t('confirmCheck')}
                </Check>
              </div>
              {!saidBack && <p className="w-full text-sm font-medium text-review">{t('tbFirst')}</p>}
              <Button className="flex-1 sm:min-w-48 sm:flex-none" disabled={!checked || !saidBack} busy={busy} onClick={confirm}>
                {t('confirm')}
              </Button>
              <Button tone="quiet" onClick={() => setAsking((a) => !a)}>
                {t('requestChange')}
              </Button>
            </ActionBar>
          </>
        )
      )}
      {sent && <Notice tone="info" title={t('requestSent')} />}
      <Tour
        id="proposal"
        steps={[
          { target: 'listen', title: t('tListenT'), body: t('tListenB') },
          { target: 'teachback', title: t('tbTitle'), body: t('tbBody') },
          { target: 'share', title: t('tShareT'), body: t('tShareB') },
          { target: 'confirm', title: t('tConfirmT'), body: t('tConfirmB') },
        ]}
      />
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
        className={`grid size-7 place-items-center rounded-full transition-colors duration-500 ${done ? 'bg-match text-slip' : 'border-2 border-dashed border-ink-faint'}`}
      >
        {done && <CheckIcon className="size-4" strokeWidth={3} />}
      </span>
      <span>
        <span className="font-semibold">{role === 'customer' ? t('customer') : t('provider')}</span>
        <span className="text-ink-soft">: {label}</span>
      </span>
    </li>
  )
}

/** Version 2 onward: what differs from the version before it, line by line. Amounts from the frozen terms. */
function VersionChanges({ session, version }: { session: Session; version: Version }) {
  const { t } = useT()
  const [prev, setPrev] = useState<Version | null>(null)
  const name = useLabels(session, [...version.terms.items, ...(prev?.terms.items ?? [])].map((i) => i.label))
  useEffect(() => {
    let live = true
    pakka
      .versions(session)
      .then((r) => live && setPrev(r.versions.find((v) => v.version_no === version.version_no - 1) ?? null))
      .catch(() => undefined)
    return () => {
      live = false
    }
  }, [session, version.version_no])
  if (!prev) return null
  const before = new Map(prev.terms.items.map((i) => [i.id, i]))
  const after = new Map(version.terms.items.map((i) => [i.id, i]))
  const rows: { key: string; kind: 'added' | 'removed' | 'changed'; label: string; from?: number; to?: number }[] = []
  for (const i of version.terms.items) {
    const old = before.get(i.id)
    if (!old) rows.push({ key: i.id, kind: 'added', label: i.label, to: i.line_paise })
    else if (old.line_paise !== i.line_paise || old.quantity !== i.quantity)
      rows.push({ key: i.id, kind: 'changed', label: i.label, from: old.line_paise, to: i.line_paise })
  }
  for (const i of prev.terms.items) if (!after.has(i.id)) rows.push({ key: i.id, kind: 'removed', label: i.label, from: i.line_paise })
  const delta = version.terms.computed_total_paise - prev.terms.computed_total_paise
  if (!rows.length && !delta) return null
  return (
    <section aria-labelledby="changes-title" className="rounded-[var(--radius-slip)] bg-slip px-5 py-4 ring-1 ring-rule">
      <h3 id="changes-title" className="font-semibold">
        {t('changesTitle', { n: prev.version_no })}
      </h3>
      <ul className="mt-2 divide-y divide-rule text-[0.95rem]">
        {rows.map((r) => (
          <li key={r.key} className="flex items-baseline justify-between gap-4 py-2">
            <span className="min-w-0">
              <span className={`mr-2 text-sm font-semibold ${r.kind === 'removed' ? 'text-danger' : 'text-review'}`}>
                {t(r.kind === 'added' ? 'changeAdded' : r.kind === 'removed' ? 'changeRemoved' : 'changeChanged')}
              </span>
              {name(r.label)}
            </span>
            <span className="amount shrink-0">
              {r.from !== undefined && <span className={r.to !== undefined ? 'mr-1.5 text-ink-faint line-through' : ''}>₹{formatInr(r.from)}</span>}
              {r.to !== undefined && <span className="font-semibold">₹{formatInr(r.to)}</span>}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 flex justify-between border-t border-rule pt-2 text-sm">
        <span className="text-ink-soft">{t('changeTotal')}</span>
        <span className="amount font-semibold">
          ₹{formatInr(prev.terms.computed_total_paise)} → ₹{formatInr(version.terms.computed_total_paise)}
        </span>
      </p>
    </section>
  )
}
