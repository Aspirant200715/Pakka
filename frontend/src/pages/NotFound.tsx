import { Link } from 'react-router'
import { Header } from '../components/ui'
import { useT } from '../i18n'

export default function NotFound() {
  const { t } = useT()
  return (
    <div className="min-h-dvh">
      <Header />
      <main className="mx-auto max-w-xl px-4 py-20 sm:px-6">
        <h1 className="text-3xl font-bold">{t('notFoundTitle')}</h1>
        <Link className="mt-6 inline-block text-ink-soft underline underline-offset-4 hover:text-ink" to="/">
          {t('goHome')}
        </Link>
      </main>
    </div>
  )
}
