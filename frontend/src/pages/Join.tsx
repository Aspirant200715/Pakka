import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError, pakka, sessions } from '../api/pakka'
import { IntroPanel, RolesArt } from '../components/StepArt'
import { ActionBar, Button, Check, Header, LangPicker, Notice, ScreenHeader } from '../components/ui'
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
    document.title = `${t('brand')} · ${t('joinTitle')}`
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
    <div className="flex min-h-dvh flex-col">
      <Header wide />
      <div className="mx-auto grid w-full max-w-7xl flex-1 gap-16 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,36rem)] lg:pb-10">
        <IntroPanel />
        <main className="flex w-full flex-col pt-6 lg:pt-10">
        {expired ? (
          <ScreenHeader title={t('expiredTitle')} body={t('expiredBody')} />
        ) : (
          <>
            <ScreenHeader title={t('joinTitle')} body={t('joinBody')} art={<RolesArt selected={null} />} artOnlySmall />
            <LangPicker value={lang} onChange={setLang} label={t('yourLanguage')} />
            <section className="mt-10 max-w-[60ch]">
              <h2 className="text-lg font-semibold">{t('consentTitle')}</h2>
              <p className="mt-2 text-[0.95rem] text-ink-soft">{t('consentBody')}</p>
            </section>
            {error && (
              <div className="mt-6">
                <Notice tone="error" title={error} />
              </div>
            )}
            <div className="flex-1" />
            <ActionBar>
              <div className="w-full">
                <Check checked={agreed} onChange={setAgreed}>
                  {t('consentAgree')}
                </Check>
              </div>
              <Button className="w-full sm:w-auto sm:min-w-48" disabled={!agreed} busy={busy} onClick={open}>
                {t('joinCta')}
              </Button>
            </ActionBar>
          </>
        )}
        </main>
      </div>
    </div>
  )
}
