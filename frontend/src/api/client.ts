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

/** fetch with quiet retries for safe requests: a dropped connection or a 502/503/504 is tried again. */
async function send(url: string, init: RequestInit, retryable: boolean): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    try {
      const res = await fetch(url, init)
      if (!retryable || ![502, 503, 504].includes(res.status) || attempt >= RETRY_DELAYS.length) return res
    } catch {
      if (!retryable || attempt >= RETRY_DELAYS.length) {
        throw new ApiError(0, { code: 'NETWORK', message: 'Network unavailable', request_id: null, retryable: true })
      }
    }
    await wait(RETRY_DELAYS[attempt])
  }
}

/** Audio and other binary reads, with the same retries as JSON reads. */
export async function apiBlob(path: string, token: string): Promise<Blob> {
  const res = await send(`${BASE_URL}${path}`, { headers: { Authorization: `Bearer ${token}` } }, true)
  if (!res.ok) {
    throw new ApiError(res.status, await res.json().catch(() => ({ code: 'AUDIO', message: 'Audio unavailable', request_id: null, retryable: true })))
  }
  return res.blob()
}

/** JSON fetch against the Pakka API. Bearer tokens are passed in, never stored in localStorage. */
export async function api<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const { token, headers, ...rest } = init
  // Reads, and writes that carry an Idempotency-Key, are safe to send again (Wi-Fi to mobile data, a waking server).
  const method = (rest.method ?? 'GET').toUpperCase()
  const keyed = !!headers && 'Idempotency-Key' in (headers as Record<string, string>)
  const res = await send(
    `${BASE_URL}${path}`,
    {
      ...rest,
      headers: {
        Accept: 'application/json',
        ...(rest.body && !(rest.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
    },
    method === 'GET' || keyed,
  )
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(
      res.status,
      data ?? { code: 'NETWORK', message: 'Unexpected response', request_id: null, retryable: true },
    )
  }
  return data as T
}
