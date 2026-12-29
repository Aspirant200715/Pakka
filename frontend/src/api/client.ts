import type { ApiErrorBody } from '../types/api'

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export class ApiError extends Error {
  readonly status: number
  readonly body: ApiErrorBody

  constructor(status: number, body: ApiErrorBody) {
    super(body.message)
    this.status = status
    this.body = body
  }
}

/** JSON fetch against the Pakka API. Bearer tokens are passed in, never stored in localStorage. */
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))
const RETRY_DELAYS = [700, 1800, 4000]

/** Wakes the API (free hosting sleeps when idle) while the person reads the page. One request, no polling. */
export function wakeApi() {
  if (!import.meta.env.VITE_API_BASE_URL) return // local builds without an API address have nothing to wake
  try {
    fetch(`${new URL(BASE_URL).origin}/health/live`, { mode: 'cors', cache: 'no-store' }).catch(() => undefined)
  } catch {
    /* bad base URL in development: nothing to wake */
  }
}

export async function api<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const { token, headers, ...rest } = init
  // Reads, and writes that carry an Idempotency-Key, are safe to send again: a dropped connection (Wi-Fi to
  // mobile data, a sleeping server) is retried quietly before the person sees an error.
  const method = (rest.method ?? 'GET').toUpperCase()
  const keyed = !!headers && 'Idempotency-Key' in (headers as Record<string, string>)
  const retryable = method === 'GET' || keyed
  let res: Response | null = null
  for (let attempt = 0; ; attempt++) {
    try {
      res = await fetch(`${BASE_URL}${path}`, {
        ...rest,
        headers: {
          Accept: 'application/json',
          ...(rest.body && !(rest.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
      })
      if (!retryable || ![502, 503, 504].includes(res.status) || attempt >= RETRY_DELAYS.length) break
    } catch {
      if (!retryable || attempt >= RETRY_DELAYS.length) {
        throw new ApiError(0, { code: 'NETWORK', message: 'Network unavailable', request_id: null, retryable: true })
      }
    }
    await wait(RETRY_DELAYS[attempt])
  }
  if (!res) throw new ApiError(0, { code: 'NETWORK', message: 'Network unavailable', request_id: null, retryable: true })
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(
      res.status,
      data ?? { code: 'NETWORK', message: 'Unexpected response', request_id: null, retryable: true },
    )
  }
  return data as T
}
