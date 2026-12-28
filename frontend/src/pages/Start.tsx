import { useState } from 'react'
import { useNavigate } from 'react-router'
import { pakka, sessions, type Role } from '../api/pakka'
import { Button, Check, Choice, Header, LangPicker, Notice } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

export default function Start() {
  const { t, lang, setLang } = useT()
  const navigate = useNavigate()
  const errorText = useErrorText()
  const [role, setRole] = useState<Role | null>(null)
  const [agreed, setAgreed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function start() {
    if (!role) return
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.createTransaction(role, lang)
      sessions.set({ txId: r.transaction_id, token: r.owner_token, role: r.role, scope: 'owner' })
      navigate(`/t/${r.transaction_id}`, { replace: true })
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  return (
    <div className="min-h-dvh">
      <Header />
      <main className="mx-auto max-w-xl px-4 pt-6 pb-16 sm:px-6">
        <h1 className="text-3xl font-bold">{t('start')}</h1>

        <fieldset className="mt-8">
          <legend className="text-lg font-semibold">{t('whoAreYou')}</legend>
          <div className="mt-3 grid gap-3">
            <Choice
              name="role"
              checked={role === 'customer'}
              onChange={() => setRole('customer')}
              title={t('roleCustomer')}
              hint={t('roleCustomerHint')}
            />
            <Choice
              name="role"
              checked={role === 'provider'}
              onChange={() => setRole('provider')}
              title={t('roleProvider')}
              hint={t('roleProviderHint')}
            />
          </div>
        </fieldset>

        <div className="mt-8">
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

        <Button className="mt-8 w-full sm:w-auto" disabled={!role || !agreed} busy={busy} onClick={start}>
          {t('continue')}
        </Button>
      </main>
    </div>
  )
}
