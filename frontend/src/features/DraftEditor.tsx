import { useEffect, useRef, useState } from 'react'
import { ApiError, newKey, pakka, type Draft, type Evidence, type Item, type Session, type Version } from '../api/pakka'
import { Button, Check, Notice, Rupees, Spinner, formatInr } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

/** "1,500.50" -> 150050 paise without floating point. Returns null for anything else. */
export function parseRupees(input: string): number | null {
  const s = input.replace(/[₹,\s]/g, '')
  const m = /^(\d{1,9})(?:\.(\d{1,2}))?$/.exec(s)
  if (!m) return null
  return Number(m[1]) * 100 + Number((m[2] ?? '').padEnd(2, '0'))
}

type Row = Item & { priceText: string }

function toRows(d: Draft): Row[] {
  return d.items.map((i) => ({ ...i, priceText: formatInr(i.unit_paise) }))
}

function nextId(rows: Row[]) {
  const used = new Set(rows.map((r) => r.id))
  let n = rows.length + 1
  while (used.has(`l${n}`)) n++
  return `l${n}`
}

export function DraftEditor({
  session,
  currentVersionId,
  onProposed,
}: {
  session: Session
  currentVersionId: string | null
  onProposed: (v: Version) => void
}) {
  const { t } = useT()
  const errorText = useErrorText()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [lock, setLock] = useState(0)
  const [rows, setRows] = useState<Row[]>([])
  const [evidence, setEvidence] = useState<Evidence[]>([])
  const [focus, setFocus] = useState<string | null>(null)
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [proposing, setProposing] = useState(false)
  const [ack, setAck] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const proposeKey = useRef(newKey())

  useEffect(() => {
    Promise.all([pakka.draft(session), pakka.evidence(session)])
      .then(([d, ev]) => {
        setDraft(d.draft)
        setLock(d.lock_version)
        setRows(toRows(d.draft))
        setEvidence(ev.evidence)
      })
      .catch((e) => setLoadError(errorText(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session])

  if (loadError) return <Notice tone="error" title={loadError} />
  if (!draft) return <Spinner label={t('loading')} />

  const update = (patch: Partial<Draft>) => {
    setDraft({ ...draft, ...patch })
    setDirty(true)
  }
  const updateRow = (id: string, patch: Partial<Row>) => {
    setRows(rows.map((r) => (r.id === id ? { ...r, ...patch } : r)))
    setDirty(true)
  }
  const invalid = rows.some((r) => parseRupees(r.priceText) === null || !r.label.trim() || r.quantity < 1)
  const previewTotal = rows.reduce((sum, r) => sum + (parseRupees(r.priceText) ?? 0) * r.quantity, 0) -
    draft.discount_paise + (draft.tax_inclusive === false && draft.tax_paise ? draft.tax_paise : 0)

  async function save(): Promise<boolean> {
    setSaving(true)
    setError(null)
    try {
      const items: Item[] = rows.map(({ priceText, ...r }) => {
        const unit = parseRupees(priceText) ?? 0
        return { ...r, label: r.label.trim(), unit_paise: unit, line_paise: unit * r.quantity }
      })
      const res = await pakka.saveDraft(session, { ...draft!, items }, lock)
      setDraft(res.draft)
      setLock(res.lock_version)
      setRows(toRows(res.draft))
      setDirty(false)
      return true
    } catch (e) {
      setError(e instanceof ApiError && e.body.code === 'STALE_DRAFT' ? e.body.message : errorText(e))
      return false
    } finally {
      setSaving(false)
    }
  }

  async function propose() {
    if (dirty && !(await save())) return
    setProposing(true)
    setError(null)
    try {
      const v = await pakka.propose(session, currentVersionId, ack, proposeKey.current)
      proposeKey.current = newKey()
      onProposed(v)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setProposing(false)
    }
  }

  const focused = rows.find((r) => r.id === focus)
  const issueText = (i: string) =>
    ({
      'It is not clear whether tax is included.': t('issueTax'),
      'The stated total does not match the sum of the lines.': t('issueTotal'),
      'Confirm the delivery date.': t('issueDelivery'),
      'Discount is larger than the quoted amount.': t('issueDiscount'),
    })[i] ?? i

  return (
    <section aria-labelledby="draft-title" className="space-y-6">
      <div>
        <h2 id="draft-title" className="text-2xl font-bold">
          {t('draftTitle')}
        </h2>
        <p className="mt-1 text-ink-soft">{t('draftBody')}</p>
      </div>

      {evidence.filter((e) => e.source_text).map((e) => (
        <Transcript key={e.id} evidence={e} rows={rows} focusSpan={focused?.evidence.find((s) => s.evidence_id === e.id)} />
      ))}

      <div className="slip-carbon isolate">
        <div className="slip px-4 pt-6 pb-5 sm:px-6">
          <div className="hidden grid-cols-[1fr_4.5rem_7.5rem_2rem] gap-3 pb-2 text-sm text-ink-soft sm:grid">
            <span>{t('item')}</span>
            <span>{t('qty')}</span>
            <span className="text-right">{t('price')}</span>
            <span />
          </div>
          <ul className="divide-y divide-rule/70">
            {rows.map((r) => (
              <li
                key={r.id}
                className="py-3"
                onFocusCapture={() => setFocus(r.id)}
                onMouseEnter={() => setFocus(r.id)}
              >
                <div className="grid grid-cols-[4.5rem_1fr_2.5rem] items-center gap-2 sm:grid-cols-[1fr_4.5rem_7.5rem_2.5rem] sm:gap-3">
                  <input
                    aria-label={t('item')}
                    value={r.label}
                    maxLength={120}
                    onChange={(e) => updateRow(r.id, { label: e.target.value })}
                    className="col-span-2 min-h-11 rounded-lg bg-paper px-3 font-medium ring-1 ring-inset ring-rule focus:ring-2 focus:ring-ink focus:outline-none sm:col-span-1"
                  />
                  <button
                    type="button"
                    aria-label={`${t('remove')} ${r.label}`}
                    disabled={rows.length === 1}
                    onClick={() => {
                      setRows(rows.filter((x) => x.id !== r.id))
                      setDirty(true)
                    }}
                    className="grid size-10 place-items-center justify-self-end rounded-full text-ink-faint hover:bg-carbon hover:text-danger disabled:opacity-30 sm:order-last"
                  >
                    <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                    </svg>
                  </button>
                  <input
                    aria-label={t('qty')}
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={1000}
                    value={r.quantity}
                    onChange={(e) => updateRow(r.id, { quantity: Math.max(1, Math.floor(Number(e.target.value) || 1)) })}
                    className="amount min-h-11 w-full rounded-lg bg-paper px-3 ring-1 ring-inset ring-rule focus:ring-2 focus:ring-ink focus:outline-none"
                  />
                  <label className="col-span-2 flex min-h-11 items-center rounded-lg bg-paper px-3 ring-1 ring-inset ring-rule focus-within:ring-2 focus-within:ring-ink sm:col-span-1">
                    <span aria-hidden className="text-ink-soft">₹</span>
                    <input
                      aria-label={t('price')}
                      inputMode="decimal"
                      value={r.priceText}
                      onChange={(e) => updateRow(r.id, { priceText: e.target.value })}
                      aria-invalid={parseRupees(r.priceText) === null}
                      className="amount w-full min-w-0 bg-transparent pl-1 text-right font-semibold focus:outline-none"
                    />
                  </label>
                </div>
                <p className="mt-1.5 text-sm text-ink-faint">
                  {r.provenance.source === 'human'
                    ? t('typedEvidence')
                    : r.evidence[0]
                      ? `“${r.evidence[0].quote}”`
                      : null}
                  {r.estimate && <span className="ml-2 font-semibold text-review">{t('estimate')}</span>}
                </p>
                {r.review.map((note) => (
                  <p key={note} className="mt-1 text-sm font-medium text-review">
                    {note}
                  </p>
                ))}
              </li>
            ))}
          </ul>
          <Button
            tone="quiet"
            className="mt-2"
            onClick={() => {
              const id = nextId(rows)
              setRows([
                ...rows,
                { id, label: '', quantity: 1, unit_paise: 0, line_paise: 0, estimate: false, evidence: [],
                  provenance: { source: 'human' }, review: [], priceText: '' },
              ])
              setDirty(true)
            }}
          >
            + {t('addLine')}
          </Button>

          <div className="mt-4 grid gap-4 border-t border-dashed border-rule pt-4 sm:grid-cols-3">
            <label className="flex flex-col gap-1 text-sm text-ink-soft">
              {t('taxLabel')}
              <select
                value={draft.tax_inclusive === null ? 'unknown' : draft.tax_inclusive ? 'in' : 'out'}
                onChange={(e) =>
                  update({ tax_inclusive: e.target.value === 'unknown' ? null : e.target.value === 'in' })
                }
                className="min-h-11 rounded-lg bg-paper px-3 text-base font-medium text-ink ring-1 ring-inset ring-rule"
              >
                <option value="in">{t('taxIncluded')}</option>
                <option value="out">{t('taxExtra')}</option>
                <option value="unknown">{t('taxUnknown')}</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm text-ink-soft">
              {t('delivery')}
              <input
                type="date"
                value={draft.delivery?.due_date ?? ''}
                onChange={(e) =>
                  update({
                    delivery: e.target.value
                      ? { due_date: e.target.value, source_phrase: draft.delivery?.source_phrase ?? null,
                          needs_confirmation: false, evidence: draft.delivery?.evidence ?? [] }
                      : null,
                  })
                }
                className="min-h-11 rounded-lg bg-paper px-3 text-base font-medium text-ink ring-1 ring-inset ring-rule"
              />
            </label>
            <label className="flex flex-col gap-1 text-sm text-ink-soft">
              {t('warranty')} ({t('months')})
              <input
                type="number"
                inputMode="numeric"
                min={0}
                max={120}
                value={draft.warranty?.unit === 'months' ? draft.warranty.value : draft.warranty ? '' : 0}
                onChange={(e) => {
                  const v = Math.floor(Number(e.target.value))
                  update({ warranty: v > 0 ? { value: Math.min(v, 120), unit: 'months', scope: null, evidence: draft.warranty?.evidence ?? [] } : null })
                }}
                className="amount min-h-11 rounded-lg bg-paper px-3 text-base font-medium text-ink ring-1 ring-inset ring-rule"
              />
            </label>
          </div>

          <div className="mt-5 flex items-baseline justify-between border-t-2 border-ink pt-3">
            <span className="text-lg font-semibold">{t('total')}</span>
            <Rupees paise={Math.max(previewTotal, 0)} className="text-3xl font-bold" />
          </div>
        </div>
      </div>

      {!dirty && draft.issues.length > 0 && (
        <Notice tone="review" title={t('issuesTitle')}>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {draft.issues.map((i) => (
              <li key={i}>{issueText(i)}</li>
            ))}
          </ul>
          <div className="mt-3 text-ink">
            <Check checked={ack} onChange={setAck}>
              {t('acknowledge')}
            </Check>
          </div>
        </Notice>
      )}

      {error && <Notice tone="error" title={error} />}

      <div className="flex flex-wrap items-center gap-3">
        <Button
          busy={proposing}
          disabled={invalid || saving || (!dirty && draft.issues.length > 0 && !ack)}
          onClick={propose}
        >
          {t('propose')}
        </Button>
        {dirty && (
          <Button tone="secondary" busy={saving} disabled={invalid} onClick={save}>
            {t('saveDraft')}
          </Button>
        )}
      </div>
    </section>
  )
}

/** The words that were said or typed, with each line's source words highlighted. */
function Transcript({ evidence, rows, focusSpan }: { evidence: Evidence; rows: Row[]; focusSpan?: { start: number; end: number } }) {
  const { t } = useT()
  const text = evidence.source_text ?? ''
  const spans = rows
    .flatMap((r) => r.evidence.filter((s) => s.evidence_id === evidence.id))
    .sort((a, b) => a.start - b.start)
  const parts: { text: string; mark: boolean; focus: boolean }[] = []
  let pos = 0
  for (const s of spans) {
    if (s.start < pos) continue
    if (s.start > pos) parts.push({ text: text.slice(pos, s.start), mark: false, focus: false })
    parts.push({
      text: text.slice(s.start, s.end),
      mark: true,
      focus: !!focusSpan && focusSpan.start === s.start && focusSpan.end === s.end,
    })
    pos = s.end
  }
  if (pos < text.length) parts.push({ text: text.slice(pos), mark: false, focus: false })

  return (
    <figure className="rounded-2xl rounded-bl-sm bg-carbon px-4 py-3">
      <figcaption className="text-sm text-ink-soft">{evidence.kind === 'text' ? t('typedEvidence') : t('transcript')}</figcaption>
      <blockquote lang={evidence.language?.slice(0, 2)} className="mt-1 text-[1.05rem] leading-relaxed">
        {parts.map((p, i) =>
          p.mark ? (
            <mark key={i} className={`evidence bg-transparent text-ink transition ${p.focus ? 'bg-stamp/25 outline-2 outline-stamp/40 outline-offset-1' : ''}`}>
              {p.text}
            </mark>
          ) : (
            <span key={i}>{p.text}</span>
          ),
        )}
      </blockquote>
    </figure>
  )
}
