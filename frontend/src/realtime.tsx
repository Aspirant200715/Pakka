import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import type { Session } from './api/pakka'

export type RealtimeEvent = {
  type: string
  tx_id: string
  job_id?: string
  version_id?: string
  role?: string
  kind?: string
}
type Listener = (e: RealtimeEvent) => void
type Ctx = { connected: boolean; subscribe: (fn: Listener) => () => void }

const RealtimeContext = createContext<Ctx>({ connected: false, subscribe: () => () => undefined })

function wsUrl(): string {
  const base: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'
  return base.replace(/^http/, 'ws') + '/ws'
}

/**
 * One socket per open transaction. The capability token goes in the first message, never in the
 * URL. Events are hints: listeners refetch over HTTP. Reconnects with backoff when the network drops.
 */
export function RealtimeProvider({ session, children }: { session: Session; children: ReactNode }) {
  const listeners = useRef(new Set<Listener>())
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let socket: WebSocket | null = null
    let stopped = false
    let attempt = 0
    let retry: number | undefined

    const open = () => {
      socket = new WebSocket(wsUrl())
      socket.onopen = () => socket?.send(JSON.stringify({ type: 'auth', token: session.token }))
      socket.onmessage = (msg) => {
        let event: RealtimeEvent
        try {
          event = JSON.parse(msg.data)
        } catch {
          return
        }
        if (event.type === 'ready') {
          attempt = 0
          setConnected(true)
          // Catch up on anything that happened while disconnected.
          listeners.current.forEach((fn) => fn({ type: 'resync', tx_id: session.txId }))
          return
        }
        if (event.type === 'ping' || event.tx_id !== session.txId) return
        listeners.current.forEach((fn) => fn(event))
      }
      socket.onclose = (e) => {
        setConnected(false)
        if (stopped || e.code === 4401 || e.code === 4403) return
        const delay = Math.min(1000 * 2 ** attempt, 20_000) + Math.random() * 500
        attempt++
        retry = window.setTimeout(open, delay)
      }
    }
    open()
    const onOnline = () => {
      if (socket?.readyState === WebSocket.CLOSED) {
        window.clearTimeout(retry)
        attempt = 0
        open()
      }
    }
    window.addEventListener('online', onOnline)
    return () => {
      stopped = true
      window.clearTimeout(retry)
      window.removeEventListener('online', onOnline)
      socket?.close()
    }
  }, [session.token, session.txId])

  const value = useRef<Ctx>({
    connected: false,
    subscribe: (fn) => {
      listeners.current.add(fn)
      return () => listeners.current.delete(fn)
    },
  })
  value.current = { ...value.current, connected }

  return <RealtimeContext.Provider value={value.current}>{children}</RealtimeContext.Provider>
}

/** Run `fn` for matching events. Falls back to a slow refresh only while the socket is down. */
export function useRealtime(fn: Listener, fallbackMs = 60_000) {
  const { connected, subscribe } = useContext(RealtimeContext)
  const ref = useRef(fn)
  useEffect(() => {
    ref.current = fn
  })
  useEffect(() => subscribe((e) => ref.current(e)), [subscribe])
  useEffect(() => {
    if (connected) return
    const id = window.setInterval(() => ref.current({ type: 'resync', tx_id: '' }), fallbackMs)
    return () => window.clearInterval(id)
  }, [connected, fallbackMs])
  return connected
}
