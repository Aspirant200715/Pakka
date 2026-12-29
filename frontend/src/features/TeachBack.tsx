import { CircleCheck, Mic, Play, Square } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { newKey, pakka, type Session, type Teachback } from '../api/pakka'
import { LiveWave } from '../components/LiveWave'
import { Button, Check, formatInr, Notice, Rupees } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

const LIMIT_S = 15

function pickMime(): string | undefined {
  const options = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return options.find((m) => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m))
}

/**
 * Teach-back: before confirming, the customer says (or types) the total they agreed to. The server checks the
 * amount against the frozen quote; Confirm stays locked until it matches or both went through it together.
 */
export function TeachBack({ session, challenge, onChange }: { session: Session; challenge: Teachback; onChange: (c: Teachback) => void }) {
  const { t } = useT()
  const errorText = useErrorText()
  const canRecord = typeof window !== 'undefined' && 'MediaRecorder' in window && !!navigator.mediaDevices
  const [consent, setConsent] = useState(false)
  const [recording, setRecording] = useState(false)
  const [stream, setStream] = useState<MediaStream | null>(null)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // The spoken question, kept with the text it was made from so a language change never plays the old one.
  const [questionAudio, setQuestionAudio] = useState<{ prompt: string; url: string } | null>(null)
  const [loadingAudio, setLoadingAudio] = useState(false)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)

  useEffect(() => () => { if (questionAudio) URL.revokeObjectURL(questionAudio.url) }, [questionAudio])
  useEffect(
    () => () => {
      if (timer.current) clearInterval(timer.current)
      recorder.current?.stream.getTracks().forEach((tr) => tr.stop())
    },
    [],
  )

  const done = challenge.status === 'PASSED' || challenge.status === 'MANUAL_REVIEWED'
  const open = challenge.status === 'OPEN' || challenge.status === 'RETRY'
  const outOfTries = open && challenge.attempts_left === 0
  const last = challenge.last

  async function send(answer: string | Blob) {
    setBusy(true)
    setError(null)
    try {
      onChange(await pakka.teachbackAnswer(session, challenge.id, answer, newKey()))
      setTyped('')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function record() {
    setError(null)
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      const mime = pickMime()
      const rec = new MediaRecorder(s, mime ? { mimeType: mime } : undefined)
      const chunks: Blob[] = []
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
      rec.onstop = () => {
        s.getTracks().forEach((tr) => tr.stop())
        setStream(null)
        setRecording(false)
        if (timer.current) clearInterval(timer.current)
        send(new Blob(chunks, { type: rec.mimeType || mime || 'audio/webm' }))
      }
      recorder.current = rec
      rec.start()
      setStream(s)
      setRecording(true)
      const startedAt = Date.now()
      timer.current = window.setInterval(() => {
        if (Date.now() - startedAt >= LIMIT_S * 1000 && rec.state === 'recording') rec.stop()
      }, 250)
    } catch (e) {
      setError((e as DOMException)?.name === 'NotAllowedError' ? t('micDenied') : t('micUnsupported'))
    }
  }

  async function listen() {
    setLoadingAudio(true)
    setError(null)
    try {
      setQuestionAudio({ prompt: challenge.prompt, url: URL.createObjectURL(await pakka.teachbackAudio(session, challenge.id)) })
    } catch (e) {
      setError(errorText(e))
    } finally {
      setLoadingAudio(false)
    }
  }

  async function together() {
    setBusy(true)
    setError(null)
    try {
      onChange(await pakka.teachbackTogether(session, challenge.id))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const result = useMemo(() => {
    if (challenge.status === 'MANUAL_REVIEWED') return <Notice tone="match" title={t('tbReviewed')} />
    if (!last || challenge.status === 'PROCESSING') return null
    if (last.result === 'MATCH' && last.heard_paise != null)
      return (
        <Notice tone="match" title={t('tbMatchTitle')}>
          {t('tbMatch', { amount: `₹${formatInr(last.heard_paise)}` })}
        </Notice>
      )
    if (last.result === 'CONFLICT' && last.heard_paise != null && last.agreed_paise != null)
      return (
        <Notice tone="review" title={t('tbConflictTitle')}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5">
            <dt>{t('tbYouSaid')}</dt>
            <dd>
              <Rupees paise={last.heard_paise} className="font-semibold" />
            </dd>
            <dt>{t('tbAgreed')}</dt>
            <dd>
              <Rupees paise={last.agreed_paise} className="font-semibold" />
            </dd>
          </dl>
          <span className="mt-2 block">{t('tbConflict')}</span>
        </Notice>
      )
    if (last.result === 'APPROXIMATE') return <Notice tone="review" title={t('tbApprox')} />
    if (last.result === 'UNKNOWN') return <Notice tone="review" title={t('tbUnknown')} />
    return null
  }, [challenge.status, last, t])

  return (
    <section data-tour="teachback" aria-labelledby="tb-title" className="space-y-4 rounded-[var(--radius-slip)] bg-slip p-5 ring-1 ring-rule sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="tb-title" className="text-lg font-bold">
            {t('tbTitle')}
          </h3>
          {!done && <p className="mt-1 text-ink-soft">{t('tbBody')}</p>}
        </div>
        {done && <CircleCheck aria-hidden className="size-7 shrink-0 text-match" />}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <p lang={challenge.prompt_lang.slice(0, 2)} className="rounded-2xl rounded-bl-sm bg-carbon px-4 py-3 text-[1.05rem] font-semibold">
          {challenge.prompt}
        </p>
        {!done && (
          <Button tone="quiet" busy={loadingAudio} onClick={listen} className="min-h-10 px-2">
            {!loadingAudio && <Play aria-hidden className="size-4" fill="currentColor" />}
            {t('listen')}
          </Button>
        )}
        {questionAudio?.prompt === challenge.prompt && <audio controls autoPlay src={questionAudio.url} className="h-10 min-w-0 flex-1" />}
      </div>

      {result}

      {open && !outOfTries && (
        <div className="space-y-4">
          {canRecord && (
            <div className="space-y-3">
              <Check checked={consent} onChange={setConsent}>
                {t('tbConsent')}
              </Check>
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  tone={recording ? 'danger' : 'primary'}
                  disabled={!consent || busy}
                  busy={busy && !recording}
                  onClick={() => (recording ? recorder.current?.stop() : record())}
                >
                  {recording ? <Square aria-hidden className="size-4" fill="currentColor" /> : <Mic aria-hidden className="size-4" />}
                  {recording ? t('tbStop') : t('tbRecord')}
                </Button>
                {recording && (
                  <div className="h-10 w-40 text-stamp">
                    <LiveWave stream={stream} />
                  </div>
                )}
              </div>
            </div>
          )}
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              if (typed.trim()) send(typed.trim())
            }}
          >
            <label className="min-w-0 flex-1 basis-56">
              <span className="text-sm font-semibold text-ink-soft">{t('tbTypeLabel')}</span>
              <input value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={300} className="field mt-1.5" />
            </label>
            <Button type="submit" tone="secondary" disabled={!typed.trim() || recording} busy={busy && !recording}>
              {t('tbCheck')}
            </Button>
          </form>
          {challenge.attempts > 0 && <p className="text-sm text-ink-faint">{t('tbLeft', { n: challenge.attempts_left })}</p>}
        </div>
      )}

      {challenge.can_review_together && (
        <div className="space-y-3 border-t border-dashed border-rule pt-4">
          <p className="text-ink-soft">{t('tbTogetherBody')}</p>
          <Button tone="secondary" busy={busy} onClick={together}>
            {t('tbTogether')}
          </Button>
        </div>
      )}
      {error && <Notice tone="error" title={error} />}
    </section>
  )
}
