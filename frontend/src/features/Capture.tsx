import { useEffect, useMemo, useRef, useState } from 'react'
import { pakka, type Session } from '../api/pakka'
import { Button, Check, Notice, Spinner } from '../components/ui'
import { LiveWave } from '../components/LiveWave'
import { useErrorText, useJob } from '../hooks'
import { useT } from '../i18n'

const LIMIT_S = 30

function pickMime(): string | undefined {
  const options = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return options.find((m) => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m))
}

/** Record or type the quote, upload it, transcribe it, then start extraction. */
export function Capture({ session, onExtracted }: { session: Session; onExtracted: () => void }) {
  const { t } = useT()
  const errorText = useErrorText()
  const canRecord = typeof window !== 'undefined' && 'MediaRecorder' in window && !!navigator.mediaDevices
  const [mode, setMode] = useState<'record' | 'type'>(canRecord ? 'record' : 'type')
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [blob, setBlob] = useState<Blob | null>(null)
  const [consent, setConsent] = useState(false)
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [sttJob, setSttJob] = useState<string | null>(null)
  const [extractJob, setExtractJob] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const [liveStream, setLiveStream] = useState<MediaStream | null>(null)
  const timer = useRef<number | null>(null)
  const audioUrl = useMemo(() => (blob ? URL.createObjectURL(blob) : null), [blob])
  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl) }, [audioUrl])

  const stt = useJob(session, sttJob)
  const extraction = useJob(session, extractJob)

  useEffect(() => () => {
    if (timer.current) clearInterval(timer.current)
    recorder.current?.stream.getTracks().forEach((tr) => tr.stop())
  }, [])

  // Transcript ready -> start extraction once.
  useEffect(() => {
    const evidenceId = stt.job?.state === 'SUCCEEDED' ? (stt.job.result?.evidence_id as string) : null
    if (evidenceId && !extractJob) startExtraction(evidenceId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stt.job?.state])

  useEffect(() => {
    if (extraction.job?.state === 'SUCCEEDED') onExtracted()
  }, [extraction.job?.state, onExtracted])

  async function startRecording() {
    setError(null)
    setBlob(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      setLiveStream(stream)
      const mime = pickMime()
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
      const chunks: Blob[] = []
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop())
        setLiveStream(null)
        setBlob(new Blob(chunks, { type: rec.mimeType || mime || 'audio/webm' }))
        setRecording(false)
        if (timer.current) clearInterval(timer.current)
      }
      recorder.current = rec
      rec.start()
      setSeconds(0)
      setRecording(true)
      const startedAt = Date.now()
      timer.current = window.setInterval(() => {
        const s = Math.floor((Date.now() - startedAt) / 1000)
        setSeconds(s)
        if (s >= LIMIT_S && rec.state === 'recording') rec.stop()
      }, 250)
    } catch (e) {
      setError((e as DOMException)?.name === 'NotAllowedError' ? t('micDenied') : t('micUnsupported'))
      setMode('type')
    }
  }

  async function startExtraction(evidenceId: string) {
    try {
      const r = await pakka.extract(session, evidenceId)
      setExtractJob(r.job_id)
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function submitAudio() {
    if (!blob) return
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.addAudio(session, blob)
      setSttJob(r.job_id)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function submitText() {
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.addText(session, text.trim())
      await startExtraction(r.evidence_id)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const failedJob = [stt.job, extraction.job].find((j) => j && (j.state === 'FAILED' || j.state === 'UNKNOWN_SUBMISSION'))
  const working = (sttJob && !stt.job) || stt.job?.state === 'QUEUED' || stt.job?.state === 'RUNNING' ||
    (extractJob && extraction.job?.state !== 'SUCCEEDED' && !failedJob)

  if (working) {
    const label = extractJob ? t('extracting') : t('transcribing')
    return (
      <section className="rounded-[var(--radius-control)] bg-slip px-5 py-8 ring-1 ring-rule">
        <Spinner label={label} />
        <Button tone="quiet" className="mt-4 block" onClick={() => (extractJob ? extraction.resume() : stt.resume())}>
          {t('checkStatus')}
        </Button>
      </section>
    )
  }

  return (
    <section aria-labelledby="capture-title">
      <h2 id="capture-title" className="text-2xl font-bold">
        {mode === 'record' ? t('record') : t('typeInstead')}
      </h2>

      {failedJob && (
        <div className="mt-4">
          <Notice
            tone="error"
            title={t('errorGeneric')}
            action={
              <Button
                tone="secondary"
                onClick={async () => {
                  await pakka.retryJob(session, failedJob.id)
                  if (failedJob.kind === 'stt') stt.resume()
                  else extraction.resume()
                }}
              >
                {t('retry')}
              </Button>
            }
          />
        </div>
      )}
      {error && (
        <div className="mt-4">
          <Notice tone="error" title={error} />
        </div>
      )}

      {mode === 'record' ? (
        <div className="mt-4">
          <p className="text-ink-soft">{t('recordHint')}</p>
          <p className="mt-1 text-sm text-ink-faint">{t('tipCapture')}</p>
          <div className="mt-6 flex flex-col items-center gap-4 rounded-[var(--radius-control)] bg-slip px-4 py-8 ring-1 ring-rule">
            <RecordButton
              recording={recording}
              seconds={seconds}
              onStart={startRecording}
              onStop={() => recorder.current?.stop()}
              labels={{ start: blob ? t('recordAgain') : t('record'), stop: t('stop'), recording: t('recording') }}
            />
            {recording && <LiveWave stream={liveStream} />}
            {audioUrl && !recording && <audio controls src={audioUrl} className="w-full max-w-sm" />}
          </div>
          {blob && !recording && (
            <div className="mt-6 space-y-4">
              <Check checked={consent} onChange={setConsent}>
                {t('recordConsent')}
              </Check>
              <Button disabled={!consent} busy={busy} onClick={submitAudio} className="w-full sm:w-auto">
                {t('upload')}
              </Button>
            </div>
          )}
          <Button tone="quiet" className="mt-6" onClick={() => setMode('type')}>
            {t('typeInstead')}
          </Button>
        </div>
      ) : (
        <div className="mt-4">
          <label htmlFor="typed" className="font-semibold">
            {t('typeLabel')}
          </label>
          <textarea
            id="typed"
            rows={4}
            maxLength={4000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t('typePlaceholder')}
            className="mt-2 w-full rounded-[var(--radius-control)] bg-slip px-4 py-3 text-lg ring-1 ring-inset ring-rule placeholder:text-ink-faint focus:ring-2 focus:ring-ink focus:outline-none"
          />
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button disabled={text.trim().length < 3} busy={busy} onClick={submitText} className="w-full sm:w-auto">
              {t('saveTyped')}
            </Button>
            {!text && (
              <Button tone="secondary" onClick={() => setText(t('typePlaceholder'))}>
                {t('trySample')}
              </Button>
            )}
          </div>
          {canRecord && (
            <Button tone="quiet" className="mt-4 block" onClick={() => setMode('record')}>
              {t('record')}
            </Button>
          )}
        </div>
      )}
    </section>
  )
}

function RecordButton({
  recording,
  seconds,
  onStart,
  onStop,
  labels,
}: {
  recording: boolean
  seconds: number
  onStart: () => void
  onStop: () => void
  labels: { start: string; stop: string; recording: string }
}) {
  const r = 46
  const c = 2 * Math.PI * r
  const progress = Math.min(seconds / LIMIT_S, 1)
  return (
    <div className="flex flex-col items-center gap-3">
      <button
        type="button"
        onClick={recording ? onStop : onStart}
        aria-label={recording ? labels.stop : labels.start}
        className="relative grid size-28 place-items-center rounded-full bg-paper transition active:scale-95"
      >
        <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" aria-hidden>
          <circle cx="50" cy="50" r={r} fill="none" stroke="var(--color-rule)" strokeWidth="5" />
          <circle
            cx="50"
            cy="50"
            r={r}
            fill="none"
            stroke="var(--color-stamp)"
            strokeWidth="5"
            strokeDasharray={c}
            strokeDashoffset={c * (1 - progress)}
            strokeLinecap="round"
            className="transition-[stroke-dashoffset] duration-300"
          />
        </svg>
        {recording ? (
          <span className="size-8 rounded-md bg-stamp" aria-hidden />
        ) : (
          <svg viewBox="0 0 24 24" className="size-10 text-ink" fill="currentColor" aria-hidden>
            <path d="M12 15a3.5 3.5 0 0 0 3.5-3.5v-6a3.5 3.5 0 1 0-7 0v6A3.5 3.5 0 0 0 12 15Zm6-3.5a.9.9 0 1 0-1.8 0 4.2 4.2 0 0 1-8.4 0 .9.9 0 1 0-1.8 0 6 6 0 0 0 5.1 5.93V20H8.6a.9.9 0 1 0 0 1.8h6.8a.9.9 0 1 0 0-1.8h-2.5v-2.57A6 6 0 0 0 18 11.5Z" />
          </svg>
        )}
      </button>
      <span className="amount text-lg font-semibold" aria-live="polite">
        {recording ? `${labels.recording} 0:${String(seconds).padStart(2, '0')} / 0:30` : labels.start}
      </span>
    </div>
  )
}
