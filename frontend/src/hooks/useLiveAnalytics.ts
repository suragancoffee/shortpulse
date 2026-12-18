import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import type { ClickEvent } from '../lib/types'

export type LiveStatus = 'connecting' | 'live' | 'offline'

/**
 * Subscribes to the backend SSE click stream. EventSource reconnects by itself (server sends `retry: 3000`),
 * so we only mirror its state into React and forward parsed click events.
 */
export function useLiveAnalytics(token: string | null, onClick: (event: ClickEvent) => void): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>('connecting')
  const handler = useRef(onClick)
  handler.current = onClick // always call the latest callback without re-subscribing

  useEffect(() => {
    if (!token) {
      setStatus('offline')
      return
    }
    setStatus('connecting')
    const source = new EventSource(api.streamUrl(token))
    source.addEventListener('ready', () => setStatus('live'))
    source.addEventListener('click', (e) => {
      try {
        handler.current(JSON.parse((e as MessageEvent<string>).data) as ClickEvent)
      } catch {
        /* ignore malformed event */
      }
    })
    source.onerror = () => setStatus(source.readyState === EventSource.CLOSED ? 'offline' : 'connecting')
    return () => source.close()
  }, [token])

  return status
}
