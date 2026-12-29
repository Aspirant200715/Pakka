import { FileAudio, Keyboard, Mic, RotateCcw, Sparkles, Square } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { pakka, type Session } from '../api/pakka'
import { LiveWave } from '../components/LiveWave'
import { CheckArt, FlowArt, SpeakArt } from '../components/StepArt'
import { Tour } from '../components/Tour'
import { ActionBar, Button, Check, Notice, ScreenHeader, Spinner } from '../components/ui'
import { useErrorText, useJob } from '../hooks'
import { useT } from '../i18n'

const LIMIT_S = 30

function pickMime(): string | undefined {
  const options = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return options.find((m) => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m))
}

/** Step 1: record or type the quote, then transcription and extraction run on the server. */
export function Capture({ session, onExtracted }: { session: Session; onExtracted: () => void }) {
  const { t, lang } = useT()
  const errorText = useErrorText()
  const fileInput = useRef<HTMLInputElement>(null)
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
  const [liveStream, setLiveStream] = useState<MediaStream | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)
  const audioUrl = useMemo(() => (blob ? URL.createObjectURL(blob) : null), [blob])
  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl) }, [audioUrl])

  const stt = useJob(session, sttJob)
  const extraction = useJob(session, extractJob)

  useEffect(
    () => () => {
      if (timer.current) clearInterval(timer.current)
      recorder.current?.stream.getTracks().forEach((tr) => tr.stop())
    },
    [],
  )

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

  const [loadingSample, setLoadingSample] = useState(false)
  /** Loads the sample spoken quote for the current language, as if it had just been recorded. */
  async function loadSample() {
    setLoadingSample(true)
    setError(null)
    try {
      const r = await fetch(`/samples/quote-${lang.slice(0, 2)}.mp3`)
      if (!r.ok) throw new Error('sample')
      setBlob(await r.blob())
    } catch {
      setError(t('errorGeneric'))
    } finally {
      setLoadingSample(false)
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
  const working =
    (sttJob && !stt.job) ||
    stt.job?.state === 'QUEUED' ||
    stt.job?.state === 'RUNNING' ||
    (extractJob && extraction.job?.state !== 'SUCCEEDED' && !failedJob)

  if (working) {
    const label = extractJob ? t('extracting') : t('transcribing')
    return (
      <div>
        <ScreenHeader step={t('stepOf', { n: 1 })} title={label} body={t('workingBody')} />
        <FlowArt stage={extractJob ? 2 : 1} />
        <Spinner label={label} />
        <Button tone="quiet" className="mt-6" onClick={() => (extractJob ? extraction.resume() : stt.resume())}>
          {t('checkStatus')}
        </Button>
      </div>
    )
  }

  const clock = `0:${String(seconds).padStart(2, '0')}`

  return (
    <div className="flex min-h-full flex-col">
      <ScreenHeader
        step={t('stepOf', { n: 1 })}
        title={mode === 'record' ? t('record') : t('typeInstead')}
        body={mode === 'record' ? t('recordHint') : t('tipCapture')}
        art={mode === 'record' ? <SpeakArt role={session.role} active={recording} /> : <CheckArt />}
      />

      {failedJob && (
        <div className="mb-6">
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
        <div className="mb-6">
          <Notice tone="error" title={error} />
        </div>
      )}

      {mode === 'record' ? (
        <>
          <div className="flex flex-col items-center gap-5 py-6">
            <button
              type="button"
              onClick={recording ? () => recorder.current?.stop() : startRecording}
              aria-label={recording ? t('stop') : blob ? t('recordAgain') : t('record')}
              aria-pressed={recording}
              data-tour="record"
              className={`grid size-28 place-items-center rounded-full transition-[transform,box-shadow] duration-100 active:translate-y-1.5 ${
                recording
                  ? 'bg-stamp text-white shadow-[0_6px_0_0_color-mix(in_srgb,var(--color-stamp)_60%,black)] active:shadow-none'
                  : 'bg-brand text-on-brand shadow-[0_6px_0_0_var(--color-brand-press)] active:shadow-none'
              }`}
            >
              {recording ? <Square aria-hidden className="size-9" fill="currentColor" /> : <Mic aria-hidden className="size-11" />}
            </button>
            <p className="amount text-lg font-semibold" aria-live="polite">
              {recording ? `${t('recording')} ${clock} / 0:30` : blob ? t('recordAgain') : t('tapToRecord')}
            </p>
            <div className="h-16 w-full max-w-sm text-stamp">{recording && <LiveWave stream={liveStream} />}</div>
            {audioUrl && !recording && <audio controls src={audioUrl} className="w-full max-w-sm" />}
          </div>
          {!blob && !recording && (
            <div data-tour="say" className="mx-auto w-full max-w-md rounded-2xl bg-stage px-5 py-4">
              <p className="text-sm font-semibold text-ink-soft">{t('sayTitle')}</p>
              <ul className="mt-2 flex flex-wrap gap-2 text-sm font-medium">
                {(['sayPart', 'sayTax', 'sayDate', 'sayWarranty'] as const).map((k) => (
                  <li key={k} className="rounded-full bg-slip px-3 py-1 ring-1 ring-rule">
                    {t(k)}
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[1.05rem] leading-relaxed">“{t('sayExample')}”</p>
              <div className="mt-4 flex flex-wrap gap-2 border-t border-rule pt-4">
                <Button tone="secondary" data-tour="sample" className="min-h-10 px-3 text-sm" busy={loadingSample} onClick={loadSample}>
                  {!loadingSample && <Sparkles aria-hidden className="size-4" />}
                  {t('sampleRec')}
                </Button>
                <Button tone="secondary" className="min-h-10 px-3 text-sm" onClick={() => fileInput.current?.click()}>
                  <FileAudio aria-hidden className="size-4" />
                  {t('uploadRec')}
                </Button>
                <input
                  ref={fileInput}
                  type="file"
                  accept="audio/*"
                  className="sr-only"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) setBlob(f)
                  }}
                />
              </div>
            </div>
          )}
          <div className="flex-1" />
          <ActionBar>
            {blob && !recording && (
              <div className="w-full">
                <Check checked={consent} onChange={setConsent}>
                  {t('recordConsent')}
                </Check>
              </div>
            )}
            {blob && !recording && (
              <Button className="w-full sm:w-auto sm:min-w-48" disabled={!consent} busy={busy} onClick={submitAudio}>
                {t('upload')}
              </Button>
            )}
            {blob && !recording && (
              <Button tone="secondary" onClick={startRecording}>
                <RotateCcw aria-hidden className="size-4" />
                {t('recordAgain')}
              </Button>
            )}
            <Button tone="quiet" data-tour="type" onClick={() => setMode('type')}>
              <Keyboard aria-hidden className="size-4" />
              {t('typeInstead')}
            </Button>
          </ActionBar>
          <Tour
            id="capture"
            steps={[
              { target: 'record', title: t('tRecT'), body: t('tRecB') },
              { target: 'say', title: t('tSayT'), body: t('tSayB') },
              { target: 'sample', title: t('tSampleT'), body: t('tSampleB') },
              { target: 'type', title: t('tTypeT'), body: t('tTypeB') },
              { target: 'steps', title: t('tStepsT'), body: t('tStepsB') },
            ]}
          />
        </>
      ) : (
        <>
          <label htmlFor="typed" className="mb-2 font-semibold">
            {t('typeLabel')}
          </label>
          <textarea
            id="typed"
            rows={5}
            maxLength={4000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t('typePlaceholder')}
            className="field py-3 text-lg placeholder:text-ink-faint"
          />
          {!text && (
            <Button tone="quiet" className="mt-3 self-start" onClick={() => setText(t('typePlaceholder'))}>
              {t('trySample')}
            </Button>
          )}
          <div className="flex-1" />
          <ActionBar>
            <Button className="w-full sm:w-auto sm:min-w-48" disabled={text.trim().length < 3} busy={busy} onClick={submitText}>
              {t('saveTyped')}
            </Button>
            {canRecord && (
              <Button tone="quiet" onClick={() => setMode('record')}>
                <Mic aria-hidden className="size-4" />
                {t('record')}
              </Button>
            )}
          </ActionBar>
        </>
      )}
    </div>
  )
}
