import { UserRound, Wrench } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { pakka, sessions, type Role } from '../api/pakka'
import { IntroPanel, RolesArt } from '../components/StepArt'
import { Tour } from '../components/Tour'
import { ActionBar, Button, Check, Header, LangPicker, Notice, OptionRow, ScreenHeader } from '../components/ui'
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
    <div className="flex min-h-dvh flex-col">
      <Header wide />
      <div className="mx-auto grid w-full max-w-7xl flex-1 gap-16 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,36rem)] lg:pb-10">
        <IntroPanel />
        <main className="flex w-full flex-col pt-6 lg:pt-10">
        <ScreenHeader title={t('start')} body={t('whoAreYou')} art={<RolesArt selected={role} />} artOnlySmall />

        <fieldset data-tour="roles" className="divide-y divide-rule border-y border-rule">
          <legend className="sr-only">{t('whoAreYou')}</legend>
          <OptionRow
            name="role"
            checked={role === 'customer'}
            onChange={() => setRole('customer')}
            title={t('roleCustomer')}
            hint={t('roleCustomerHint')}
            icon={<UserRound className="size-5" />}
          />
          <OptionRow
            name="role"
            checked={role === 'provider'}
            onChange={() => setRole('provider')}
            title={t('roleProvider')}
            hint={t('roleProviderHint')}
            icon={<Wrench className="size-5" />}
          />
        </fieldset>

        <div className="mt-8">
          <LangPicker value={lang} onChange={setLang} label={t('yourLanguage')} />
        </div>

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
          <div data-tour="agree" className="w-full">
            <Check checked={agreed} onChange={setAgreed}>
              {t('consentAgree')}
            </Check>
          </div>
          <Button className="w-full sm:w-auto sm:min-w-48" disabled={!role || !agreed} busy={busy} onClick={start}>
            {t('continue')}
          </Button>
        </ActionBar>
        <Tour
          id="start"
          steps={[
            { target: 'roles', title: t('tStartRoleT'), body: t('tStartRoleB') },
            { target: 'lang', title: t('tStartLangT'), body: t('tStartLangB') },
            { target: 'agree', title: t('tStartAgreeT'), body: t('tStartAgreeB') },
          ]}
        />
        </main>
      </div>
    </div>
  )
}
