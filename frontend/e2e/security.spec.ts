import { expect, test, type Page, type Request } from '@playwright/test'

/**
 * Browser-side security checks against a mocked API (no backend needed):
 * invite secrets, token storage, HTML injection through transcripts and labels.
 */
const TX = '11111111-1111-4111-8111-111111111111'
const SECRET = 'invite-secret-' + 'x'.repeat(30)
const XSS = `<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>`

async function mockApi(page: Page, overrides: Record<string, unknown> = {}) {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname.replace(/.*\/api\/v1/, '')
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    if (path in overrides) return json(overrides[path])
    if (path === '/invites/exchange')
      return json({ transaction_id: TX, role: 'provider', session_token: 'session-' + 'y'.repeat(40), expires_at: '2099-01-01T00:00:00Z' })
    if (path === `/transactions/${TX}`)
      return json({
        id: TX, state: 'DRAFT', created_at: '2026-12-29T00:00:00Z',
        me: { role: 'customer', scope: 'owner', preferred_lang: 'en-IN' },
        participants: [{ role: 'customer', preferred_lang: 'en-IN', display_name: null, joined: true }],
        current_version_id: null, approved_version_id: null,
        draft: { draft: {}, meta: {} },
      })
    if (path === `/transactions/${TX}/draft`)
      return json({
        lock_version: 1, meta: {},
        draft: {
          schema_version: 1, currency: 'INR', tax_paise: null, tax_inclusive: true, discount_paise: 0,
          declared_total_paise: null, delivery: null, warranty: null, computed_total_paise: 150000,
          unknown_fields: [], issues: [XSS],
          items: [{ id: 'l1', label: XSS, quantity: 1, unit_paise: 150000, line_paise: 150000, estimate: false,
            evidence: [{ evidence_id: 'e1', start: 0, end: 10, quote: XSS }], provenance: { source: 'ai' }, review: [XSS] }],
        },
      })
    if (path === `/transactions/${TX}/verification`)
      return json({
        version_id: null, approved_version_id: null, bill_id: null, comparison_id: null, complete_count: 1, overall_status: 'PENDING',
        checkpoints: ['captured', 'evidenced', 'confirmed', 'compared', 'resolved'].map((id, i) => ({ id, label: id, status: i ? 'PENDING' : 'COMPLETE', reason: '' })),
      })
    if (path === `/transactions/${TX}/bills`) return json({ bills: [] })
    if (path === `/transactions/${TX}/comparisons`) return json({ comparisons: [] })
    if (path === `/transactions/${TX}/evidence`)
      return json({ evidence: [{ id: 'e1', kind: 'text', language: 'en-IN', source_text: XSS, created_at: '2026-12-29T00:00:00Z' }] })
    return json({ code: 'NOT_FOUND', message: 'Not found', request_id: null, retryable: false }, 404)
  })
}

test('invite secret is read from the fragment, removed, and never sent in a URL', async ({ page }) => {
  const requests: Request[] = []
  page.on('request', (r) => requests.push(r))
  await mockApi(page)
  await page.goto(`/join#${SECRET}`)
  await expect(page).toHaveURL(/\/join$/)
  expect(await page.evaluate(() => window.location.hash)).toBe('')
  await page.getByText('I understand and agree').click()
  await page.getByRole('button', { name: 'Open the quote' }).click()
  await expect(page).toHaveURL(new RegExp(`/t/${TX}`))
  const exchange = requests.find((r) => r.url().endsWith('/invites/exchange'))!
  expect(exchange.method()).toBe('POST')
  expect(JSON.parse(exchange.postData()!).token).toBe(SECRET)
  for (const r of requests) expect(r.url()).not.toContain(SECRET)
  // No credential is ever written to localStorage (only display preferences).
  const keys = await page.evaluate(() => Object.keys(localStorage))
  for (const k of keys) expect(['pakka.lang', 'pakka.theme'].includes(k) || k.startsWith('pakka.tour.')).toBe(true)
})

test('transcript, labels and issues are rendered as text, never as HTML', async ({ page }) => {
  await page.addInitScript((tx) => {
    sessionStorage.setItem('pakka.sessions', JSON.stringify({ [tx]: { txId: tx, token: 't'.repeat(43), role: 'customer', scope: 'owner' } }))
    localStorage.setItem('pakka.lang', 'en-IN')
  }, TX)
  let dialog = false
  page.on('dialog', async (d) => {
    dialog = true
    await d.dismiss()
  })
  await mockApi(page)
  await page.goto(`/t/${TX}`)
  await expect(page.getByRole('heading', { name: 'Check the quote' })).toBeVisible()
  await expect(page.getByText('<img src=x', { exact: false }).first()).toBeVisible()
  expect(await page.locator('img[src="x"]').count()).toBe(0)
  expect(await page.locator('main script').count()).toBe(0)
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined()
  expect(dialog).toBe(false)
})

test('a missing or expired session shows the expired screen without calling the API', async ({ page }) => {
  const calls: string[] = []
  page.on('request', (r) => r.url().includes('/api/v1/') && calls.push(r.url()))
  await page.goto(`/t/${TX}`)
  await expect(page.getByRole('heading', { name: /expired|already used/ })).toBeVisible()
  expect(calls).toEqual([])
})

test('the landing page runs under the production Content-Security-Policy without violations', async ({ page }) => {
  const { readFileSync } = await import('node:fs')
  const vercel = JSON.parse(readFileSync('vercel.json', 'utf8'))
  const csp = vercel.headers[0].headers.find((h: { key: string }) => h.key === 'Content-Security-Policy').value
    .replace('upgrade-insecure-requests', '') // local preview is plain http
  const violations: string[] = []
  page.on('console', (m) => /Content Security Policy|Refused to/.test(m.text()) && violations.push(m.text()))
  await page.route('**/*', async (route) => {
    if (route.request().resourceType() !== 'document') return route.continue()
    const res = await route.fetch()
    await route.fulfill({ response: res, headers: { ...res.headers(), 'content-security-policy': csp } })
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await page.waitForTimeout(500)
  expect(violations).toEqual([])
})
