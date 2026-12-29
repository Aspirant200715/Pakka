import { Camera, CircleAlert, ImageDown, CircleCheck, CircleDot, CircleMinus, CirclePlus, FileUp, RefreshCw } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  pakka,
  type BillLine,
  type BillView,
  type CompareRow,
  type ComparisonView,
  type MappingProposal,
  type Session,
  type Version,
} from '../api/pakka'
import { BillArt } from '../components/StepArt'
import { Tour } from '../components/Tour'
import { ActionBar, Button, Check, Notice, Rupees, ScreenHeader, Spinner, Stamp, formatInr } from '../components/ui'
import { useErrorText, useLabels } from '../hooks'
import { useT } from '../i18n'
import { parseRupees } from './DraftEditor'

type Props = {
  session: Session
  isOwner: boolean
  approvedVersionId: string
  bills: BillView[]
  comparisons: ComparisonView[]
  onChanged: () => void
  onRevise: () => void
}

/** After both confirm: upload the final bill, check its lines, match them, see what differs. */
export function BillCheck({ session, isOwner, approvedVersionId, bills, comparisons, onChanged, onRevise }: Props) {
  const { t } = useT()
  const [version, setVersion] = useState<Version | null>(null)
  const [uploadAgain, setUploadAgain] = useState(false)
  const bill = bills.at(-1) ?? null
  const comparison = useMemo(
    () => (bill ? comparisons.filter((c) => c.bill_id === bill.id && c.approved_version_id === approvedVersionId).at(-1) : undefined),
    [bill, comparisons, approvedVersionId],
  )

  useEffect(() => {
    pakka.version(session, approvedVersionId).then(setVersion).catch(() => setVersion(null))
  }, [session, approvedVersionId])

  if (!bill || uploadAgain) {
    return <BillUpload session={session} versionId={approvedVersionId} version={version} onDone={() => { setUploadAgain(false); onChanged() }} />
  }
  if (bill.state === 'OCR_PENDING') {
    return (
      <div>
        <ScreenHeader step={t('stepOf', { n: 4 })} title={t('billReading')} body={t('billReadingBody')} art={<BillArt />} />
        <Spinner label={t('billReading')} />
      </div>
    )
  }
  if (bill.state === 'FAILED') {
    return (
      <div>
        <ScreenHeader step={t('stepOf', { n: 4 })} title={t('billFailed')} body={t('billFailedBody')} />
        <Button tone="secondary" onClick={() => setUploadAgain(true)}>
          <RefreshCw aria-hidden className="size-4" />
          {t('uploadAnother')}
        </Button>
      </div>
    )
  }
  if (bill.state === 'NEEDS_REVIEW') return <BillReview session={session} bill={bill} onDone={onChanged} />
  if (!comparison) {
    return version ? <Match session={session} bill={bill} version={version} onDone={onChanged} /> : <Spinner label={t('loading')} />
  }
  return (
    <Result
      session={session}
      comparison={comparison}
      isOwner={isOwner}
      onRevise={async () => {
        await pakka.revise(session, comparison.id)
        onRevise()
        onChanged()
      }}
      onUploadAnother={() => setUploadAgain(true)}
    />
  )
}

function BillUpload({ session, versionId, version, onDone }: { session: Session; versionId: string; version: Version | null; onDone: () => void }) {
  const { t, lang } = useT()
  const errorText = useErrorText()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  /** Loads one of the sample bill photos as if it had just been taken. */
  async function loadSampleBill(name: string) {
    setError(null)
    try {
      const r = await fetch(`/samples/${name}`)
      if (!r.ok) throw new Error('sample')
      pick(new File([await r.blob()], name, { type: 'image/jpeg' }))
    } catch {
      setError(t('errorGeneric'))
    }
  }

  function pick(f: File | undefined) {
    if (!f) return
    setFile(f)
    setPreview(f.type.startsWith('image/') ? URL.createObjectURL(f) : null)
  }

  async function upload() {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      await pakka.uploadBill(session, versionId, file, lang)
      onDone()
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full flex-col">
      <ScreenHeader step={t('stepOf', { n: 4 })} title={t('confirmedHeading')} body={t('billUploadBody')} art={<BillArt />} />
      {version && (
        <p className="-mt-4 mb-8 text-ink-soft">
          {t('version', { n: version.version_no })}: <Rupees paise={version.terms.computed_total_paise} className="font-semibold text-ink" />
        </p>
      )}

      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp,application/pdf"
        capture="environment"
        className="sr-only"
        onChange={(e) => pick(e.target.files?.[0])}
      />
      {preview ? (
        <figure className="mb-6 w-full max-w-sm overflow-hidden rounded-[var(--radius-slip)] bg-carbon">
          <img src={preview} alt={t('billPreviewAlt')} className="aspect-[1/1.618] w-full object-contain" />
        </figure>
      ) : file ? (
        <p className="mb-6 font-medium">{file.name}</p>
      ) : null}

      <div className="flex flex-wrap gap-3">
        <Button tone="secondary" data-tour="billphoto" onClick={() => input.current?.click()}>
          {file ? <RefreshCw aria-hidden className="size-4" /> : <Camera aria-hidden className="size-4" />}
          {file ? t('billChooseAgain') : t('billChoose')}
        </Button>
      </div>
      {!file && (
        <div data-tour="samplebill" className="mt-8 max-w-md rounded-2xl bg-stage px-5 py-4">
          <p className="text-sm font-semibold text-ink-soft">{t('sampleBillTitle')}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {(
              [
                ['bill-extra-charge.jpg', 'sampleBillExtra'],
                ['bill-matches.jpg', 'sampleBillMatch'],
              ] as const
            ).map(([name, label]) => (
              <Button key={name} tone="secondary" className="min-h-10 px-3 text-sm" onClick={() => loadSampleBill(name)}>
                <ImageDown aria-hidden className="size-4" />
                {t(label)}
              </Button>
            ))}
          </div>
        </div>
      )}
      {error && (
        <div className="mt-6">
          <Notice tone="error" title={error} />
        </div>
      )}
      <Tour
        id="bill"
        steps={[
          { target: 'billphoto', title: t('tBillT'), body: t('tBillB') },
          { target: 'samplebill', title: t('tSampleBillT'), body: t('tSampleBillB') },
        ]}
      />
      <div className="flex-1" />
      {file && (
        <ActionBar>
          <div className="w-full">
            <Check checked={consent} onChange={setConsent}>
              {t('billConsent')}
            </Check>
          </div>
          <Button className="w-full sm:w-auto sm:min-w-48" disabled={!consent} busy={busy} onClick={upload}>
            <FileUp aria-hidden className="size-4" />
            {t('billUpload')}
          </Button>
        </ActionBar>
      )}
    </div>
  )
}

type Row = BillLine & { priceText: string }

function BillReview({ session, bill, onDone }: { session: Session; bill: BillView; onDone: () => void }) {
  const { t } = useT()
  const errorText = useErrorText()
  const source = bill.candidate!
  const [rows, setRows] = useState<Row[]>(source.lines.map((l) => ({ ...l, priceText: formatInr(l.line_paise) })))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const invalid = rows.some((r) => parseRupees(r.priceText) === null || !r.label.trim())
  const total = rows.reduce((s, r) => s + (parseRupees(r.priceText) ?? 0), 0) + (source.tax_paise ?? 0)

  async function confirm() {
    setBusy(true)
    setError(null)
    try {
      await pakka.reviewBill(session, bill.id, {
        lines: rows.map(({ priceText, ...r }) => {
          const line = parseRupees(priceText) ?? 0
          const qty = line % r.quantity === 0 ? r.quantity : 1
          return { ...r, label: r.label.trim(), quantity: qty, unit_paise: line / qty, line_paise: line }
        }),
        tax_paise: source.tax_paise,
        printed_total_paise: source.printed_total_paise,
      })
      onDone()
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full flex-col">
      <ScreenHeader step={t('stepOf', { n: 4 })} title={t('billReviewTitle')} body={t('billReviewBody')} />
      <div className="slip-carbon isolate">
        <div className="slip px-4 pt-6 pb-5 sm:px-6">
          <ul className="divide-y divide-rule">
            {rows.map((r) => (
              <li key={r.id} className="grid items-center gap-2 py-3 sm:grid-cols-[1fr_8rem] sm:gap-3">
                <input
                  aria-label={t('item')}
                  value={r.label}
                  maxLength={120}
                  onChange={(e) => setRows(rows.map((x) => (x.id === r.id ? { ...x, label: e.target.value } : x)))}
                  className="field"
                />
                <label className="field flex items-center">
                  <span aria-hidden className="text-ink-soft">₹</span>
                  <input
                    aria-label={t('price')}
                    inputMode="decimal"
                    value={r.priceText}
                    aria-invalid={parseRupees(r.priceText) === null}
                    onChange={(e) => setRows(rows.map((x) => (x.id === r.id ? { ...x, priceText: e.target.value } : x)))}
                    className="amount w-full min-w-0 bg-transparent pl-1 text-right font-semibold focus:outline-none"
                  />
                </label>
                {r.review.map((note) => (
                  <p key={note} className="text-sm font-medium text-review sm:col-span-2">{note}</p>
                ))}
              </li>
            ))}
          </ul>
          <div className="mt-2 flex items-baseline justify-between border-t-2 border-ink pt-3">
            <span className="text-lg font-semibold">{t('total')}</span>
            <Rupees paise={total} className="text-3xl font-bold" />
          </div>
          {source.printed_total_paise !== null && source.printed_total_paise !== total && (
            <p className="mt-2 text-sm font-medium text-review">
              {t('printedTotal')}: <Rupees paise={source.printed_total_paise} />
            </p>
          )}
        </div>
      </div>
      {error && <div className="mt-6"><Notice tone="error" title={error} /></div>}
      <div className="flex-1" />
      <ActionBar>
        <Button className="w-full sm:w-auto sm:min-w-48" disabled={invalid} busy={busy} onClick={confirm}>
          {t('billConfirm')}
        </Button>
      </ActionBar>
    </div>
  )
}

function Match({ session, bill, version, onDone }: { session: Session; bill: BillView; version: Version; onDone: () => void }) {
  const { t } = useT()
  const errorText = useErrorText()
  const [proposals, setProposals] = useState<MappingProposal[] | null>(null)
  const [choice, setChoice] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lines = bill.reviewed?.lines ?? []
  const name = useLabels(session, [...lines.map((l) => l.label), ...version.terms.items.map((q) => q.label)])

  useEffect(() => {
    pakka
      .mapping(session, bill.id, version.id)
      .then((r) => {
        setProposals(r.proposals)
        setChoice(initialChoice(r.proposals))
      })
      .catch((e) => setError(errorText(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session, bill.id, version.id])

  const taken = Object.values(choice).filter((v) => v !== 'none')
  const duplicate = taken.length !== new Set(taken).size

  async function compare() {
    setBusy(true)
    setError(null)
    try {
      await pakka.compare(
        session,
        bill.id,
        lines.map((l) => ({ bill_line_id: l.id, quote_line_id: choice[l.id] === 'none' ? null : choice[l.id] })),
        version.id,
      )
      onDone()
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  if (!proposals) return error ? <Notice tone="error" title={error} /> : <Spinner label={t('loading')} />

  return (
    <div className="flex min-h-full flex-col">
      <ScreenHeader step={t('stepOf', { n: 4 })} title={t('mapTitle')} body={t('mapBody')} />
      <ul className="divide-y divide-rule border-y border-rule">
        {lines.map((l) => {
          const p = proposals.find((x) => x.bill_line_id === l.id)
          return (
            <li key={l.id} className="grid gap-3 py-4 sm:grid-cols-[1fr_15rem] sm:items-center">
              <div>
                <p className="font-semibold">
                  {name(l.label)} <Rupees paise={l.line_paise} className="ml-2 font-normal text-ink-soft" />
                </p>
                {p?.needs_review && (
                  <p className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium text-review">
                    <CircleAlert aria-hidden className="size-4" />
                    {t('checkMatch')}
                  </p>
                )}
              </div>
              <select
                aria-label={`${t('mapTitle')}: ${l.label}`}
                value={choice[l.id] ?? 'none'}
                onChange={(e) => setChoice({ ...choice, [l.id]: e.target.value })}
                className="field cursor-pointer"
              >
                {version.terms.items.map((q) => (
                  <option key={q.id} value={q.id}>
                    {name(q.label)} (₹{formatInr(q.line_paise)})
                  </option>
                ))}
                <option value="none">{t('notInQuote')}</option>
              </select>
            </li>
          )
        })}
      </ul>
      {duplicate && <div className="mt-6"><Notice tone="review" title={t('duplicateMatch')} /></div>}
      {error && <div className="mt-6"><Notice tone="error" title={error} /></div>}
      <div className="flex-1" />
      <ActionBar>
        <Button className="w-full sm:w-auto sm:min-w-48" disabled={duplicate} busy={busy} onClick={compare}>
          {t('compareCta')}
        </Button>
      </ActionBar>
    </div>
  )
}

/** Most confident proposal wins a quoted item; a weaker guess for an item already taken starts as "not in the quote". */
export function initialChoice(proposals: MappingProposal[]): Record<string, string> {
  const taken = new Set<string>()
  const choice: Record<string, string> = {}
  for (const p of [...proposals].sort((a, b) => b.confidence - a.confidence)) {
    const free = p.quote_line_id !== null && !taken.has(p.quote_line_id)
    if (free) taken.add(p.quote_line_id!)
    choice[p.bill_line_id] = free ? p.quote_line_id! : 'none'
  }
  return choice
}

const STATUS = {
  MATCHED: { icon: CircleCheck, tone: 'text-match', key: 'statusMatched' },
  CHANGED: { icon: CircleDot, tone: 'text-review', key: 'statusChanged' },
  EXTRA: { icon: CirclePlus, tone: 'text-review', key: 'statusExtra' },
  MISSING: { icon: CircleMinus, tone: 'text-ink-soft', key: 'statusMissing' },
  UNKNOWN: { icon: CircleAlert, tone: 'text-review', key: 'statusUnknown' },
} as const

function Result({
  session,
  comparison,
  isOwner,
  onRevise,
  onUploadAnother,
}: {
  session: Session
  comparison: ComparisonView
  isOwner: boolean
  onRevise: () => Promise<void>
  onUploadAnother: () => void
}) {
  const { t } = useT()
  const errorText = useErrorText()
  const [busy, setBusy] = useState(false)
  const [asked, setAsked] = useState(false)
  const name = useLabels(session, comparison.rows.map((r) => r.label))
  const [error, setError] = useState<string | null>(null)
  const c = comparison
  // Every line and the total agree, but something (such as unclear tax) still needs a look: not "different".
  const linesMatch = !c.resolved && c.delta_paise === 0 && c.rows.every((r) => r.status === 'MATCHED')

  async function ask() {
    setBusy(true)
    try {
      await pakka.clarify(session, c.approved_version_id, 'bill', t('billQuestion'))
      setAsked(true)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full flex-col">
      <div className="mb-8 flex items-start justify-between gap-6">
        <ScreenHeader
          step={t('stepOf', { n: 5 })}
          title={c.resolved ? t('resolvedTitle') : linesMatch ? t('linesMatchTitle') : t('resultTitle')}
          body={c.resolved ? t('resolvedBody') : linesMatch ? t('linesMatchBody') : t('resultBody')}
        />
        {c.resolved && <Stamp text={t('stampText')} animate className="mt-2 shrink-0" />}
      </div>

      <ul className="divide-y divide-rule border-y border-rule">
        {c.rows.map((r, i) => (
          <ResultRow key={`${r.status}-${r.bill_line_id ?? r.quote_line_id}-${i}`} row={r} name={name} />
        ))}
      </ul>

      <dl className="mt-8 grid grid-cols-3 gap-4">
        <div>
          <dt className="text-sm text-ink-soft">{t('agreedTotal')}</dt>
          <dd><Rupees paise={c.approved_total_paise} className="text-xl font-bold" /></dd>
        </div>
        <div>
          <dt className="text-sm text-ink-soft">{t('billedTotal')}</dt>
          <dd><Rupees paise={c.billed_total_paise} className="text-xl font-bold" /></dd>
        </div>
        <div>
          <dt className="text-sm text-ink-soft">{t('difference')}</dt>
          <dd className={c.delta_paise === 0 ? 'text-match' : 'text-review'}>
            <span className="amount text-xl font-bold">
              {c.delta_paise > 0 ? '+' : ''}
              {c.delta_paise === 0 ? '₹0' : `₹${formatInr(c.delta_paise)}`}
            </span>
          </dd>
        </div>
      </dl>
      {c.notes.map((n) => (
        <p key={n} className="mt-4 text-sm text-ink-soft">{n}</p>
      ))}

      {asked && <div className="mt-6"><Notice tone="info" title={t('requestSent')} /></div>}
      {error && <div className="mt-6"><Notice tone="error" title={error} /></div>}
      <div className="flex-1" />
      <ActionBar>
        {!c.resolved && isOwner && (
          <Button
            className="w-full sm:w-auto"
            busy={busy}
            onClick={async () => {
              setBusy(true)
              try {
                await onRevise()
              } catch (e) {
                setError(errorText(e))
                setBusy(false)
              }
            }}
          >
            {t('reviseCta')}
          </Button>
        )}
        {!c.resolved && !isOwner && !asked && (
          <Button className="w-full sm:w-auto" busy={busy} onClick={ask}>
            {t('askAboutBill')}
          </Button>
        )}
        <Button tone="secondary" onClick={onUploadAnother}>
          {t('uploadAnother')}
        </Button>
      </ActionBar>
    </div>
  )
}

function ResultRow({ row, name }: { row: CompareRow; name: (label: string) => string }) {
  const { t } = useT()
  const s = STATUS[row.status]
  const Icon = s.icon
  return (
    <li className="flex items-start gap-3 py-4">
      <Icon aria-hidden className={`mt-0.5 size-5 shrink-0 ${s.tone}`} />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{name(row.label)}</p>
        <p className={`text-sm font-medium ${s.tone}`}>{t(s.key)}</p>
      </div>
      <div className="text-right">
        {row.billed_paise !== null && <Rupees paise={row.billed_paise} className="block font-semibold" />}
        {row.status === 'CHANGED' && row.agreed_paise !== null && (
          <span className="text-sm text-ink-soft line-through">
            <Rupees paise={row.agreed_paise} />
          </span>
        )}
        {row.status === 'MISSING' && row.agreed_paise !== null && (
          <Rupees paise={row.agreed_paise} className="block text-ink-soft line-through" />
        )}
      </div>
    </li>
  )
}
