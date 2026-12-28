import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError, pakka, sessionFor, type TransactionView } from '../api/pakka'
import { Header, Notice, Spinner, Button } from '../components/ui'
import { Capture } from '../features/Capture'
import { DraftEditor } from '../features/DraftEditor'
import { Progress, type StepState } from '../features/Progress'
import { Proposal } from '../features/Proposal'
import { Share } from '../features/Share'
import { useErrorText } from '../hooks'
import { RealtimeProvider, useRealtime } from '../realtime'
import { useT } from '../i18n'

function stepsFor(tx: TransactionView): StepState[] {
  const proposed = !!tx.current_version_id
  const confirmed = !!tx.approved_version_id
  // shortcut: derived from transaction state until the server verification endpoint (#12) lands.
  return [proposed ? 'done' : 'pending', proposed ? 'done' : 'pending', confirmed ? 'done' : 'pending', 'pending', 'pending']
}

export default function Workspace() {
  const { id = '' } = useParams()
  const session = sessionFor(id)
  if (!session) return <Expired />
  return (
    <RealtimeProvider session={session}>
      <WorkspaceInner id={id} />
    </RealtimeProvider>
  )
}

function Expired() {
  const { t } = useT()
  return (
    <Shell>
      <h1 className="text-3xl font-bold">{t('expiredTitle')}</h1>
      <p className="mt-3 text-lg text-ink-soft">{t('expiredBody')}</p>
      <Link to="/" className="mt-6 inline-block text-ink-soft underline underline-offset-4 hover:text-ink">
        {t('goHome')}
      </Link>
    </Shell>
  )
}

function WorkspaceInner({ id }: { id: string }) {
  const { t } = useT()
  const errorText = useErrorText()
  const session = sessionFor(id)
  const [tx, setTx] = useState<TransactionView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)

  const refresh = useCallback(async () => {
    if (!session) return
    try {
      setTx(await pakka.transaction(session))
      setError(null)
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 404)) setExpired(true)
      else setError(errorText(e))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  useEffect(() => {
    refresh()
  }, [refresh])
  // The other person's actions arrive as pushed events; no fixed-interval polling.
  const live = useRealtime((e) => {
    if (e.type !== 'job_updated') refresh()
  })

  if (!session || expired) return <Expired />
  if (!tx) {
    return (
      <Shell>
        {error ? <Notice tone="error" title={error} action={<Button tone="secondary" onClick={refresh}>{t('retry')}</Button>} /> : <Spinner label={t('loading')} />}
      </Shell>
    )
  }

  const isOwner = tx.me.scope === 'owner'
  const otherRole = tx.me.role === 'customer' ? 'provider' : 'customer'
  const other = tx.participants.find((p) => p.role === otherRole)

  let main
  if (tx.current_version_id) {
    main = (
      <div className="space-y-8">
        {isOwner && <Share session={session} otherRole={otherRole} joined={!!other?.joined} />}
        <Proposal session={session} versionId={tx.current_version_id} onChanged={refresh} />
      </div>
    )
  } else if (!isOwner) {
    main = <Notice tone="info" title={t('waiting')} />
  } else if (tx.draft) {
    main = <DraftEditor session={session} currentVersionId={tx.current_version_id} onProposed={refresh} />
  } else {
    main = <Capture session={session} onExtracted={refresh} />
  }

  return (
    <div className="min-h-dvh">
      <Header
        right={
          <span className="hidden items-center gap-2 rounded-full bg-carbon px-3 py-1 text-sm font-medium sm:inline-flex">
            <span
              aria-hidden
              className={`size-2 rounded-full ${live ? 'bg-match shadow-[0_0_0_3px] shadow-match/25' : 'bg-ink-faint'}`}
            />
            {tx.me.role === 'customer' ? t('customer') : t('provider')}
          </span>
        }
      />
      <main className="mx-auto grid max-w-5xl gap-8 px-4 pt-4 pb-16 sm:px-6 md:grid-cols-[1fr_17rem] md:items-start">
        <div className="min-w-0">{main}</div>
        <aside className="md:sticky md:top-6">
          <Progress steps={stepsFor(tx)} />
          {error && (
            <div className="mt-4">
              <Notice tone="error" title={error} />
            </div>
          )}
        </aside>
      </main>
    </div>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-dvh">
      <Header />
      <main className="mx-auto max-w-xl px-4 py-16 sm:px-6">{children}</main>
    </div>
  )
}
