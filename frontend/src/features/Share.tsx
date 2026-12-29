import { Check, Copy, Link2, MessageCircle } from 'lucide-react'
import { useState } from 'react'
import { pakka, type Role, type Session } from '../api/pakka'
import { ShareArt } from '../components/StepArt'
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
    <section data-tour="share" aria-labelledby="share-title" className="border-t border-rule pt-8">
      <ShareArt other={otherRole} joined={joined} />
      <h2 id="share-title" className="mt-3 text-2xl font-bold">
        {t('inviteTitle')}
      </h2>
      {joined ? (
        <p className="mt-2 inline-flex items-center gap-2 font-medium text-match">
          <Check aria-hidden className="size-5" />
          {otherRole === 'provider' ? t('provider') : t('customer')}: {t('joined')}
        </p>
      ) : (
        <>
          <p className="mt-2 max-w-[56ch] text-ink-soft">{t('inviteBody')}</p>
          {link ? (
            <div className="mt-5 space-y-4">
              <input
                readOnly
                value={link}
                onFocus={(e) => e.target.select()}
                aria-label={t('copyLink')}
                className="field truncate text-sm"
              />
              <div className="flex flex-wrap gap-3">
                <Button tone="secondary" onClick={copy}>
                  {copied ? <Check aria-hidden className="size-4 text-match" /> : <Copy aria-hidden className="size-4" />}
                  {copied ? t('copied') : t('copyLink')}
                </Button>
                <a
                  href={`https://wa.me/?text=${encodeURIComponent(message)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-secondary no-underline"
                >
                  <MessageCircle aria-hidden className="size-4" />
                  {t('shareWhatsapp')}
                </a>
              </div>
              <p className="text-sm text-ink-soft">{t('linkExpires')}</p>
            </div>
          ) : (
            <Button className="mt-5" busy={busy} onClick={create}>
              <Link2 aria-hidden className="size-4" />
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
