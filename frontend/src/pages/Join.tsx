import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, pakka, sessions } from '../api/pakka'
import { Button, Check, Header, LangPicker, Notice } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

// Read the invite secret from the URL fragment once, then drop it from history and the address bar.
// Cached at module level so React StrictMode's double render cannot lose it.
let captured: string | null | undefined
function takeFragmentToken(): string | null {
  if (captured === undefined) {
    captured = window.location.hash.slice(1) || null
    if (captured) window.history.replaceState(null, '', window.location.pathname)
  }
  return captured
}

export default function Join() {
  const { t, lang, setLang } = useT()
  const navigate = useNavigate()
  const errorText = useErrorText()
  const [token] = useState(takeFragmentToken)
  const [agreed, setAgreed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [expired, setExpired] = useState(!token)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    document.title = 'Pakka · ' + t('joinTitle')
  }, [t])

  async function open() {
    if (!token) return
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.exchange(token, lang)
      sessions.set({ txId: r.transaction_id, token: r.session_token, role: r.role, scope: 'participant' })
      navigate(`/t/${r.transaction_id}`, { replace: true })
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setExpired(true)
      else setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <div className="min-h-dvh">
      <Header />
      <main className="mx-auto max-w-xl px-4 pt-6 pb-16 sm:px-6">
        {expired ? (
          <>
            <h1 className="text-3xl font-bold">{t('expiredTitle')}</h1>
            <p className="mt-3 text-lg text-ink-soft">{t('expiredBody')}</p>
          </>
        ) : (
          <>
            <h1 className="text-3xl font-bold">{t('joinTitle')}</h1>
            <p className="mt-3 text-lg text-ink-soft">{t('joinBody')}</p>
            <div className="mt-6">
              <LangPicker value={lang} onChange={setLang} label={t('yourLanguage')} />
            </div>
            <section className="mt-8 rounded-[var(--radius-control)] bg-carbon px-4 py-4">
              <h2 className="font-semibold">{t('consentTitle')}</h2>
              <p className="mt-1 text-[0.95rem] text-ink-soft">{t('consentBody')}</p>
              <div className="mt-3">
                <Check checked={agreed} onChange={setAgreed}>
                  {t('consentAgree')}
                </Check>
              </div>
            </section>
            {error && (
              <div className="mt-6">
                <Notice tone="error" title={error} />
              </div>
            )}
            <Button className="mt-8 w-full sm:w-auto" disabled={!agreed} busy={busy} onClick={open}>
              {t('joinCta')}
            </Button>
          </>
        )}
      </main>
    </div>
  )
}
