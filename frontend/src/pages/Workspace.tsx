import { Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  ApiError,
  pakka,
  sessionFor,
  type BillView,
  type ComparisonView,
  type Session,
  type TransactionView,
  type Verification,
} from '../api/pakka'
import { Button, Header, Notice, ScreenHeader, Spinner } from '../components/ui'
import { BillCheck } from '../features/BillCheck'
import { ReceiptCard } from '../features/ReceiptCard'
import { Capture } from '../features/Capture'
import { DraftEditor } from '../features/DraftEditor'
import { Progress, StepList } from '../features/Progress'
import { Face } from '../components/StepArt'
import { Proposal } from '../features/Proposal'
import { Share } from '../features/Share'
import { useErrorText } from '../hooks'
import { LANGS, useT } from '../i18n'
import { RealtimeProvider, useRealtime } from '../realtime'

export default function Workspace() {
  const { id = '' } = useParams()
  const session = sessionFor(id)
  if (!session) return <Expired />
  return (
    <RealtimeProvider session={session}>
      <WorkspaceInner session={session} />
    </RealtimeProvider>
  )
}

function Shell({ children, top, aside }: { children: ReactNode; top?: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <Header wide={!!aside} />
      <div className={aside ? 'lg:hidden' : ''}>{top}</div>
      <div
        className={`mx-auto flex w-full flex-1 px-4 sm:px-6 ${aside ? 'max-w-3xl lg:grid lg:max-w-7xl lg:grid-cols-[minmax(0,1fr)_19rem] lg:gap-16' : 'max-w-3xl'}`}
      >
        <main className="flex min-w-0 flex-1 flex-col pt-8 pb-10">{children}</main>
        {aside && (
          <aside className="relative z-40 hidden lg:block">
            <div className="sticky top-6 space-y-8 pt-8">{aside}</div>
          </aside>
        )}
      </div>
    </div>
  )
}

/** Desktop side panel: where the quote is, and who is on it. Always in view. */
function SidePanel({ tx, verification, session }: { tx: TransactionView; verification: Verification; session: Session }) {
  const { t } = useT()
  const native = (code?: string) => LANGS.find((l) => l.code === code)?.native ?? ''
  const people = (['provider', 'customer'] as const).map((role) => ({ role, p: tx.participants.find((x) => x.role === role) }))
  return (
    <>
      <section className="rounded-[20px] bg-slip/80 p-5 ring-1 ring-rule backdrop-blur">
        <h2 className="mb-4 text-sm font-semibold text-ink-soft">{t('stepsDone', { n: verification.complete_count })}</h2>
        <StepList v={verification} />
      </section>
      <section className="rounded-[20px] bg-slip/80 p-5 ring-1 ring-rule backdrop-blur">
        <ul className="space-y-4">
          {people.map(({ role, p }) => (
            <li key={role} className="flex items-center gap-3">
              <span className="scale-75 origin-left">
                <Face role={role} done={!!p?.joined} />
              </span>
              <span className="-ml-3 min-w-0">
                <span className="block font-semibold">
                  {role === 'provider' ? t('provider') : t('customer')}
                  {role === session.role && <span className="font-normal text-ink-faint"> ({t('you')})</span>}
                </span>
                <span lang={p?.preferred_lang.slice(0, 2)} className="text-sm text-ink-soft">
                  {p ? native(p.preferred_lang) : t('waiting')}
                </span>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}

function Expired() {
  const { t } = useT()
  return (
    <Shell>
      <ScreenHeader title={t('expiredTitle')} body={t('expiredBody')} />
      <Link to="/" className="btn btn-secondary self-start no-underline">
        {t('goHome')}
      </Link>
    </Shell>
  )
}

type State = {
  tx: TransactionView
  verification: Verification
  bills: BillView[]
  comparisons: ComparisonView[]
}

function WorkspaceInner({ session }: { session: Session }) {
  const { t, lang } = useT()
  const errorText = useErrorText()
  const [state, setState] = useState<State | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)
  const [revising, setRevising] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const [tx, verification, bills, comparisons] = await Promise.all([
        pakka.transaction(session),
        pakka.verification(session),
        pakka.bills(session),
        pakka.comparisons(session),
      ])
      setState({ tx, verification, bills: bills.bills, comparisons: comparisons.comparisons })
      setError(null)
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 404)) setExpired(true)
      else setError(errorText(e))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session])

  useEffect(() => {
    refresh()
  }, [refresh])
  // The server keeps each person's language so the other side can see it and read-backs default to it.
  useEffect(() => {
    pakka.setLanguage(session, lang).catch(() => undefined)
  }, [session, lang])
  // Changes made by the other person arrive as pushed events; there is no polling timer.
  useRealtime((e) => {
    if (e.type === 'transaction_deleted') setExpired(true)
    else if (e.type !== 'job_updated' || e.kind === 'ocr') refresh()
  })

  if (expired) return <Expired />
  if (!state) {
    return (
      <Shell>
        {error ? (
          <Notice tone="error" title={error} action={<Button tone="secondary" onClick={refresh}>{t('retry')}</Button>} />
        ) : (
          <Spinner label={t('loading')} />
        )}
      </Shell>
    )
  }

  const { tx, verification, bills, comparisons } = state
  const isOwner = tx.me.scope === 'owner'
  const otherRole = tx.me.role === 'customer' ? 'provider' : 'customer'
  const other = tx.participants.find((p) => p.role === otherRole)
  const approvedIsCurrent = !!tx.approved_version_id && tx.approved_version_id === tx.current_version_id

  let screen: ReactNode
  if (revising && isOwner && tx.draft) {
    screen = (
      <DraftEditor
        session={session}
        currentVersionId={tx.current_version_id}
        revision
        onProposed={() => {
          setRevising(false)
          refresh()
        }}
      />
    )
  } else if (approvedIsCurrent && tx.approved_version_id) {
    screen = (
      <BillCheck
        session={session}
        isOwner={isOwner}
        approvedVersionId={tx.approved_version_id}
        bills={bills}
        comparisons={comparisons}
        onChanged={refresh}
        onRevise={() => setRevising(true)}
      />
    )
  } else if (tx.current_version_id) {
    screen = (
      <Proposal session={session} versionId={tx.current_version_id} otherLang={other?.preferred_lang ?? null} onChanged={refresh}>
        {isOwner && <Share session={session} otherRole={otherRole} joined={!!other?.joined} />}
      </Proposal>
    )
  } else if (!isOwner) {
    screen = <ScreenHeader title={t('waitingQuoteTitle')} body={t('waitingQuoteBody')} />
  } else if (tx.draft) {
    screen = <DraftEditor session={session} currentVersionId={null} onProposed={refresh} />
  } else {
    screen = <Capture session={session} onExtracted={refresh} />
  }

  return (
    <Shell
      top={<Progress v={verification} />}
      aside={
        <>
          <SidePanel tx={tx} verification={verification} session={session} />
          {isOwner && <DeleteTransaction session={session} compact />}
        </>
      }
    >
      {error && (
        <div className="mb-6">
          <Notice tone="error" title={error} />
        </div>
      )}
      <div className="flex-1">{screen}</div>
      {/* Its own item in the column (not inside the screen box, whose min-h-full fills that box), so it never
          overlaps the screen or the delete control. */}
      {approvedIsCurrent && tx.approved_version_id && !revising && (
        <ReceiptCard key={`${tx.approved_version_id}-${comparisons.length}`} session={session} versionId={tx.approved_version_id} />
      )}
      {isOwner && (
        <div className="lg:hidden">
          <DeleteTransaction session={session} />
        </div>
      )}
    </Shell>
  )
}

/** Two-step delete: the first press asks, the second deletes. No browser dialogs. */
function DeleteTransaction({ session, compact = false }: { session: Session; compact?: boolean }) {
  const { t } = useT()
  const navigate = useNavigate()
  const errorText = useErrorText()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function remove() {
    setBusy(true)
    try {
      await pakka.deleteTransaction(session)
      navigate('/', { replace: true })
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <section className={compact ? '' : 'mt-20 border-t border-rule pt-6'}>
      {!asking ? (
        <Button tone="quiet" onClick={() => setAsking(true)} className="text-danger">
          <Trash2 aria-hidden className="size-4" />
          {t('delete')}
        </Button>
      ) : (
        <div className="space-y-3">
          <p className="font-semibold">{t('deleteConfirmTitle')}</p>
          <p className="max-w-[56ch] text-ink-soft">{t('deleteConfirmBody')}</p>
          <div className="flex flex-wrap gap-3">
            <Button tone="danger" busy={busy} onClick={remove}>
              {t('deleteConfirm')}
            </Button>
            <Button tone="secondary" onClick={() => setAsking(false)}>
              {t('cancel')}
            </Button>
          </div>
          {error && <Notice tone="error" title={error} />}
        </div>
      )}
    </section>
  )
}
