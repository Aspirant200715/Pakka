import { useState } from 'react'
import { pakka, type Role, type Session } from '../api/pakka'
import { Button, Notice } from '../components/ui'
import { useErrorText } from '../hooks'
import { useT } from '../i18n'

/** Create a single-use, role-scoped link for the other party. The secret lives only in the URL fragment. */
export function Share({ session, otherRole, joined }: { session: Session; otherRole: Role; joined: boolean }) {
  const { t } = useT()
  const errorText = useErrorText()
  const [link, setLink] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function create() {
    setBusy(true)
    setError(null)
    try {
      const r = await pakka.invite(session, otherRole)
      setLink(`${window.location.origin}/join#${r.invite_token}`)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!link) return
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      /* clipboard blocked: the link is still selectable on screen */
    }
  }

  const message = link ? `${t('joinTitle')}: ${link}` : ''

  return (
    <section aria-labelledby="share-title" className="rounded-[var(--radius-control)] bg-carbon px-4 py-4">
      <h2 id="share-title" className="text-lg font-semibold">
        {t('inviteTitle')}
      </h2>
      {joined ? (
        <p className="mt-1 text-match font-medium">
          {otherRole === 'provider' ? t('provider') : t('customer')}: {t('joined')}
        </p>
      ) : (
        <>
          <p className="mt-1 text-ink-soft">{t('inviteBody')}</p>
          <p className="mt-1 text-sm text-ink-faint">{t('tipShare')}</p>
          {link ? (
            <div className="mt-3 space-y-3">
              <input
                readOnly
                value={link}
                onFocus={(e) => e.target.select()}
                aria-label={t('copyLink')}
                className="w-full truncate rounded-lg bg-slip px-3 py-2 text-sm ring-1 ring-inset ring-rule"
              />
              <div className="flex flex-wrap gap-3">
                <Button tone="secondary" onClick={copy}>
                  {copied ? t('copied') : t('copyLink')}
                </Button>
                <a
                  href={`https://wa.me/?text=${encodeURIComponent(message)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-12 items-center rounded-[var(--radius-control)] bg-match px-5 font-semibold text-paper no-underline hover:opacity-90"
                >
                  {t('shareWhatsapp')}
                </a>
              </div>
              <p className="text-sm text-ink-soft">{t('linkExpires')}</p>
            </div>
          ) : (
            <Button className="mt-3" busy={busy} onClick={create}>
              {t('createLink')}
            </Button>
          )}
        </>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error" title={error} />
        </div>
      )}
    </section>
  )
}
