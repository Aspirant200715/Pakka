// Static checks on the built site: no secrets in the bundle, strict headers configured.
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

const failures = []
const files = []
const walk = (dir) => {
  for (const f of readdirSync(dir)) {
    const p = join(dir, f)
    statSync(p).isDirectory() ? walk(p) : files.push(p)
  }
}
walk('dist')

// Anything shaped like a provider key, a private key or the server-only header must never ship.
const forbidden = [/sk_[A-Za-z0-9_]{16,}/, /api-subscription-key/i, /SARVAM_API_KEY/, /BEGIN [A-Z ]*PRIVATE KEY/, /RECEIPT_HMAC_KEY|APP_SECRET/]
for (const f of files.filter((f) => /\.(js|html|css|json|map)$/.test(f))) {
  const text = readFileSync(f, 'utf8')
  for (const re of forbidden) if (re.test(text)) failures.push(`${f} matches ${re}`)
}
if (files.some((f) => f.endsWith('.map'))) failures.push('source maps must not be published')

const vercel = JSON.parse(readFileSync('vercel.json', 'utf8'))
const headers = Object.fromEntries(vercel.headers[0].headers.map((h) => [h.key, h.value]))
const csp = headers['Content-Security-Policy'] ?? ''
for (const d of ["script-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'"])
  if (!csp.includes(d)) failures.push(`CSP missing ${d}`)
if (/unsafe-(inline|eval)/.test(csp)) failures.push('CSP must not allow unsafe-inline or unsafe-eval')
if (headers['Referrer-Policy'] !== 'no-referrer') failures.push('Referrer-Policy must be no-referrer')
if (!/microphone=\(self\)/.test(headers['Permissions-Policy'] ?? '')) failures.push('Permissions-Policy must limit the microphone to self')

const html = readFileSync('dist/index.html', 'utf8')
if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(html)) failures.push('index.html has an inline script (blocked by CSP)')

if (failures.length) {
  console.error('Security check failed:\n- ' + failures.join('\n- '))
  process.exit(1)
}
console.log(`Security check passed (${files.length} files scanned).`)
