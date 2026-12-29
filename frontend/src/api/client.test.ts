import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from './client'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const ok = () => new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'Content-Type': 'application/json' } })

describe('api retries', () => {
  it('retries a read after a dropped connection', async () => {
    vi.useFakeTimers()
    const fetch = vi.fn().mockRejectedValueOnce(new TypeError('network changed')).mockResolvedValueOnce(ok())
    vi.stubGlobal('fetch', fetch)
    const p = api('/x')
    await vi.runAllTimersAsync()
    await expect(p).resolves.toEqual({ ok: true })
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('retries a write only when it carries an Idempotency-Key', async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError('network changed'))
    vi.stubGlobal('fetch', fetch)
    await expect(api('/x', { method: 'POST', body: '{}' })).rejects.toBeInstanceOf(ApiError)
    expect(fetch).toHaveBeenCalledTimes(1)

    vi.useFakeTimers()
    fetch.mockReset().mockRejectedValueOnce(new TypeError('x')).mockResolvedValueOnce(ok())
    const p = api('/x', { method: 'POST', body: '{}', headers: { 'Idempotency-Key': 'k-123456789' } })
    await vi.runAllTimersAsync()
    await expect(p).resolves.toEqual({ ok: true })
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('gives up after a few tries and reports a network error', async () => {
    vi.useFakeTimers()
    const fetch = vi.fn().mockRejectedValue(new TypeError('down'))
    vi.stubGlobal('fetch', fetch)
    const p = api('/x').catch((e) => e)
    await vi.runAllTimersAsync()
    const e = await p
    expect(e).toBeInstanceOf(ApiError)
    expect((e as ApiError).status).toBe(0)
    expect(fetch).toHaveBeenCalledTimes(4)
  })
})

describe('apiBlob', () => {
  it('retries an audio download after a dropped connection', async () => {
    vi.useFakeTimers()
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('network changed'))
      .mockResolvedValueOnce(new Response(new Blob(['RIFF']), { status: 200 }))
    vi.stubGlobal('fetch', fetch)
    const { apiBlob } = await import('./client')
    const p = apiBlob('/versions/v/readback/audio', 't')
    await vi.runAllTimersAsync()
    expect((await p).size).toBe(4)
    expect(fetch).toHaveBeenCalledTimes(2)
  })
})
