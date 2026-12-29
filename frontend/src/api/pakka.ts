import { api, ApiError } from './client'

export type Role = 'customer' | 'provider'
export type Lang = 'en-IN' | 'hi-IN' | 'bn-IN' | 'kn-IN' | 'te-IN' | 'gu-IN'

export type Session = { txId: string; token: string; role: Role; scope: 'owner' | 'participant' }

// Tab-scoped: survives a reload of this tab, never shared across tabs or sent anywhere but our API.
const KEY = 'pakka.sessions'

function readAll(): Record<string, Session> {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) || '{}')
  } catch {
    return {}
  }
}

export const sessions = {
  get(txId: string): Session | null {
    return readAll()[txId] ?? null
  },
  set(s: Session) {
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ ...readAll(), [s.txId]: s }))
    } catch {
      /* storage blocked: the session lives for this page view only */
    }
    memory[s.txId] = s
  },
}
const memory: Record<string, Session> = {}
export const sessionFor = (txId: string) => memory[txId] ?? sessions.get(txId)

export function newKey() {
  return crypto.randomUUID().replaceAll('-', '')
}

// ---- types mirroring the API -----------------------------------------------------------

export type Participant = { role: Role; preferred_lang: Lang; display_name: string | null; joined: boolean }
export type TransactionView = {
  id: string
  state: string
  created_at: string
  me: { role: Role; scope: 'owner' | 'participant'; preferred_lang: Lang }
  participants: Participant[]
  current_version_id: string | null
  approved_version_id: string | null
  draft: { draft: Draft; meta: Record<string, unknown> } | null
}

export type Span = { evidence_id: string; start: number; end: number; quote: string }
export type Item = {
  id: string
  label: string
  quantity: number
  unit_paise: number
  line_paise: number
  estimate: boolean
  evidence: Span[]
  provenance: { source: 'ai' | 'human' | 'bill'; role?: Role | null; at?: string | null }
  review: string[]
}
export type Draft = {
  schema_version: 1
  currency: 'INR'
  items: Item[]
  tax_paise: number | null
  tax_inclusive: boolean | null
  discount_paise: number
  declared_total_paise: number | null
  delivery: { due_date: string | null; source_phrase: string | null; needs_confirmation: boolean; evidence: Span[] } | null
  warranty: { value: number; unit: 'days' | 'weeks' | 'months' | 'years'; scope: string | null; evidence: Span[] } | null
  computed_total_paise: number
  unknown_fields: string[]
  issues: string[]
}
export type DraftOut = { draft: Draft; meta: Record<string, unknown>; lock_version: number }
export type Evidence = { id: string; kind: 'audio' | 'text'; language: string | null; source_text: string | null; created_at: string }
export type Job = {
  id: string
  kind: string
  state: 'QUEUED' | 'RUNNING' | 'SUBMITTED' | 'SUCCEEDED' | 'FAILED' | 'UNKNOWN_SUBMISSION' | 'CANCELLED'
  error_code: string | null
  result: Record<string, unknown> | null
  poll_after_ms: number | null
}
export type Version = {
  id: string
  version_no: number
  state: string
  sha256: string
  terms: {
    items: { id: string; label: string; quantity: number; unit_paise: number; line_paise: number; estimate: boolean }[]
    computed_total_paise: number
  }
  is_current: boolean
  is_approved: boolean
  approvals: { role: Role; confirmed_at: string }[]
  created_at: string
  reason: string | null
}
export type Readback = {
  version_id: string
  version_sha256: string
  lang: Lang
  lines: { key: string; text: string }[]
  text: string
  sha256: string
}


export type BillLine = {
  id: string
  label: string
  quantity: number
  unit_paise: number
  line_paise: number
  provenance: { source: 'ai' | 'human' | 'bill'; role?: Role | null; at?: string | null }
  review: string[]
}
export type BillData = {
  lines: BillLine[]
  tax_paise: number | null
  printed_total_paise: number | null
  computed_total_paise: number
  issues: string[]
}
export type BillView = {
  id: string
  version_no: number
  approved_version_id: string
  state: 'OCR_PENDING' | 'NEEDS_REVIEW' | 'REVIEWED' | 'FAILED'
  candidate: BillData | null
  reviewed: BillData | null
  total_paise: number | null
  created_at: string
}
export type MappingProposal = {
  bill_line_id: string
  quote_line_id: string | null
  method: 'exact' | 'similar' | 'prism' | 'none'
  confidence: number
  needs_review: boolean
}
export type CompareRow = {
  status: 'MATCHED' | 'CHANGED' | 'EXTRA' | 'MISSING' | 'UNKNOWN'
  bill_line_id: string | null
  quote_line_id: string | null
  label: string
  billed_paise: number | null
  agreed_paise: number | null
  billed_quantity: number | null
  agreed_quantity: number | null
  changes: string[]
  reason: string
}
export type ComparisonView = {
  id: string
  approved_version_id: string
  bill_id: string
  rows: CompareRow[]
  approved_total_paise: number
  billed_total_paise: number
  delta_paise: number
  notes: string[]
  resolved: boolean
  created_at: string
}
export type Checkpoint = {
  id: string
  label: string
  status: 'COMPLETE' | 'PENDING' | 'NEEDS_REVIEW' | 'STALE' | 'NOT_AVAILABLE' | 'REVOKED'
  reason: string
}
export type Verification = {
  version_id: string | null
  approved_version_id: string | null
  bill_id: string | null
  comparison_id: string | null
  checkpoints: Checkpoint[]
  complete_count: number
  overall_status: string
}

export type TeachbackResult = 'PENDING' | 'MATCH' | 'CONFLICT' | 'APPROXIMATE' | 'UNKNOWN' | 'ERROR'
export type Teachback = {
  id: string
  field: 'total'
  prompt: string
  prompt_lang: Lang
  status: 'OPEN' | 'PROCESSING' | 'PASSED' | 'RETRY' | 'MANUAL_REVIEWED' | 'UNRESOLVED' | 'SUPERSEDED'
  attempts: number
  attempts_left: number
  can_review_together: boolean
  last: { result: TeachbackResult; answer_text: string | null; heard_paise: number | null; agreed_paise: number | null } | null
}

function audioName(blob: Blob, base: string) {
  const ext = blob.type.includes('mp4') ? 'm4a' : blob.type.includes('mpeg') ? 'mp3' : blob.type.includes('wav') ? 'wav' : blob.type.includes('ogg') ? 'ogg' : 'webm'
  return `${base}.${ext}`
}

export type Receipt = {
  id: string
  kind: 'quote_confirmed' | 'bill_matched'
  version_id: string
  version_no: number
  version_sha256: string
  comparison_sha256: string | null
  issued_at: string
  content_sha256: string
  check: string
  verify_url: string
  qr: string
  revoked: boolean
}
export type ReceiptCheck =
  | { status: 'VALID'; kind: Receipt['kind']; version_no: number; version_digest_prefix: string; issued_on: string; superseded: boolean }
  | { status: 'MISMATCH' | 'REVOKED' | 'UNKNOWN' }

// ---- calls ------------------------------------------------------------------------------

const auth = (s: Session) => ({ token: s.token })

export const pakka = {
  createTransaction: (owner_role: Role, owner_lang: Lang) =>
    api<{ transaction_id: string; role: Role; owner_token: string; expires_at: string }>('/transactions', {
      method: 'POST',
      // Teach-back is on for every quote made in the app: the customer says the total back before confirming.
      body: JSON.stringify({ owner_role, owner_lang, consent: { accepted: true, version: 'v1' }, teachback: true }),
    }),
  exchange: (token: string, preferred_lang: Lang) =>
    api<{ transaction_id: string; role: Role; session_token: string; expires_at: string }>('/invites/exchange', {
      method: 'POST',
      body: JSON.stringify({ token, preferred_lang }),
    }),
  transaction: (s: Session) => api<TransactionView>(`/transactions/${s.txId}`, auth(s)),
  setLanguage: (s: Session, preferred_lang: Lang) =>
    api(`/transactions/${s.txId}/participants/me`, { ...auth(s), method: 'POST', body: JSON.stringify({ preferred_lang }) }),
  invite: (s: Session, role: Role) =>
    api<{ invite_token: string; role: Role; expires_at: string }>(`/transactions/${s.txId}/invites`, {
      ...auth(s),
      method: 'POST',
      body: JSON.stringify({ role }),
    }),
  addAudio: (s: Session, blob: Blob) => {
    const form = new FormData()
    form.set('kind', 'audio')
    form.set('consent', 'true')
    form.set('consent_version', 'v1')
    form.set('file', blob, audioName(blob, 'quote'))
    return api<{ evidence_id: string; job_id: string | null }>(`/transactions/${s.txId}/evidence`, {
      ...auth(s),
      method: 'POST',
      body: form,
    })
  },
  addText: (s: Session, text: string) => {
    const form = new FormData()
    form.set('kind', 'text')
    form.set('text', text)
    return api<{ evidence_id: string }>(`/transactions/${s.txId}/evidence`, { ...auth(s), method: 'POST', body: form })
  },
  evidence: (s: Session) => api<{ evidence: Evidence[] }>(`/transactions/${s.txId}/evidence`, auth(s)),
  issueReceipt: (s: Session) => api<Receipt>(`/transactions/${s.txId}/receipts`, { ...auth(s), method: 'POST' }),
  /** Public: no session. Only status, scope, version, date and a digest prefix come back. */
  checkReceipt: (publicId: string, check: string | null) =>
    api<ReceiptCheck>(`/verify/${encodeURIComponent(publicId)}`, { method: 'POST', body: JSON.stringify(check ? { check } : {}) }),
  teachback: (s: Session, versionId: string, lang: Lang) =>
    api<{ required: boolean; challenges: Teachback[] }>(`/versions/${versionId}/teachback`, {
      ...auth(s),
      method: 'POST',
      body: JSON.stringify({ lang }),
    }),
  teachbackAnswer: (s: Session, id: string, answer: string | Blob, key: string) => {
    const form = new FormData()
    if (typeof answer === 'string') form.set('answer_text', answer)
    else {
      form.set('consent', 'true')
      form.set('consent_version', 'v1')
      form.set('file', answer, audioName(answer, 'answer'))
    }
    return api<Teachback>(`/teachback/${id}/attempts`, { ...auth(s), method: 'POST', body: form, headers: { 'Idempotency-Key': key } })
  },
  teachbackTogether: (s: Session, id: string) =>
    api<Teachback>(`/teachback/${id}/review-together`, { ...auth(s), method: 'POST', body: JSON.stringify({ confirm: true }) }),
  teachbackAudio: async (s: Session, id: string): Promise<Blob> => {
    const base = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'
    const res = await fetch(`${base}/teachback/${id}/audio`, { headers: { Authorization: `Bearer ${s.token}` } })
    if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => ({ code: 'AUDIO', message: 'Audio unavailable', request_id: null, retryable: true })))
    return res.blob()
  },
  job: (s: Session, id: string) => api<Job>(`/jobs/${id}`, auth(s)),
  retryJob: (s: Session, id: string) => api<Job>(`/jobs/${id}/retry`, { ...auth(s), method: 'POST' }),
  extract: (s: Session, evidence_id: string) =>
    api<{ job_id: string }>(`/transactions/${s.txId}/extractions`, {
      ...auth(s),
      method: 'POST',
      body: JSON.stringify({ evidence_id }),
    }),
  draft: (s: Session) => api<DraftOut>(`/transactions/${s.txId}/draft`, auth(s)),
  saveDraft: (s: Session, draft: Draft, expected_lock_version: number) =>
    api<DraftOut>(`/transactions/${s.txId}/draft`, {
      ...auth(s),
      method: 'POST',
      body: JSON.stringify({ draft, expected_lock_version }),
    }),
  propose: (s: Session, expected: string | null, acknowledge_issues: boolean, key: string, reason?: string) =>
    api<Version>(`/transactions/${s.txId}/versions`, {
      ...auth(s),
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body: JSON.stringify({ expected_current_version_id: expected, acknowledge_issues, reason }),
    }),
  version: (s: Session, id: string) => api<Version>(`/versions/${id}`, auth(s)),
  versions: (s: Session) => api<{ versions: Version[] }>(`/transactions/${s.txId}/versions`, auth(s)),
  readback: (s: Session, id: string, lang: Lang) => api<Readback>(`/versions/${id}/readback?lang=${lang}`, auth(s)),
  readbackAudio: async (s: Session, id: string, lang: Lang): Promise<Blob> => {
    const base = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'
    const res = await fetch(`${base}/versions/${id}/readback/audio?lang=${lang}`, {
      headers: { Authorization: `Bearer ${s.token}` },
    })
    if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => ({ code: 'AUDIO', message: 'Audio unavailable', request_id: null, retryable: true })))
    return res.blob()
  },
  approve: (s: Session, v: Version, shown: string, key: string) =>
    api<{ version_state: string; transaction_state: string; approved_roles: Role[]; approved_version_id: string | null }>(
      `/versions/${v.id}/approvals`,
      {
        ...auth(s),
        method: 'POST',
        headers: { 'Idempotency-Key': key },
        body: JSON.stringify({ digest: v.sha256, shown_content_hash: shown, confirm: true, consent_version: 'v1' }),
      },
    ),
  clarify: (s: Session, versionId: string, field: string, reason: string) =>
    api(`/versions/${versionId}/clarifications`, { ...auth(s), method: 'POST', body: JSON.stringify({ field, reason }) }),
  verification: (s: Session) => api<Verification>(`/transactions/${s.txId}/verification`, auth(s)),
  bills: (s: Session) => api<{ bills: BillView[] }>(`/transactions/${s.txId}/bills`, auth(s)),
  bill: (s: Session, id: string) => api<BillView>(`/bills/${id}`, auth(s)),
  uploadBill: (s: Session, versionId: string, file: File, language: Lang) => {
    const form = new FormData()
    form.set('approved_version_id', versionId)
    form.set('consent', 'true')
    form.set('consent_version', 'v1')
    form.set('language', language)
    form.set('file', file, file.name)
    return api<{ bill_id: string; job_id: string }>(`/transactions/${s.txId}/bills`, { ...auth(s), method: 'POST', body: form })
  },
  reviewBill: (s: Session, id: string, bill: Omit<BillData, 'computed_total_paise' | 'issues'>) =>
    api<BillView>(`/bills/${id}/review`, { ...auth(s), method: 'POST', body: JSON.stringify({ bill }) }),
  mapping: (s: Session, billId: string, versionId?: string) =>
    api<{ proposals: MappingProposal[] }>(
      `/bills/${billId}/mapping${versionId ? `?approved_version_id=${versionId}` : ''}`,
      auth(s),
    ),
  compare: (s: Session, billId: string, mappings: { bill_line_id: string; quote_line_id: string | null }[], versionId?: string) =>
    api<ComparisonView>(`/bills/${billId}/compare`, {
      ...auth(s),
      method: 'POST',
      body: JSON.stringify({ mappings, approved_version_id: versionId ?? null }),
    }),
  comparisons: (s: Session) => api<{ comparisons: ComparisonView[] }>(`/transactions/${s.txId}/comparisons`, auth(s)),
  revise: (s: Session, comparisonId: string) =>
    api<DraftOut>(`/comparisons/${comparisonId}/revise`, { ...auth(s), method: 'POST' }),
  deleteTransaction: (s: Session) => api<{ state: string }>(`/transactions/${s.txId}`, { ...auth(s), method: 'DELETE' }),
}

export { ApiError }
