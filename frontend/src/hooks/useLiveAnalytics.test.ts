import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ClickEvent } from '../lib/types'
import { useLiveAnalytics } from './useLiveAnalytics'

class FakeEventSource {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSED = 2
  static instances: FakeEventSource[] = []
  readyState = FakeEventSource.CONNECTING
  onerror: (() => void) | null = null
  closed = false
  private listeners = new Map<string, ((e: MessageEvent<string>) => void)[]>()

  constructor(public url: string) {
    FakeEventSource.instances.push(this)
  }
  addEventListener(type: string, fn: (e: MessageEvent<string>) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), fn])
  }
  emit(type: string, data = '{}') {
    for (const fn of this.listeners.get(type) ?? []) fn(new MessageEvent(type, { data }))
  }
  close() {
    this.closed = true
  }
}

const event: ClickEvent = {
  type: 'click',
  link_id: 1,
  short_code: 'github',
  title: 'GitHub',
  click: { id: 9, link_id: 1, short_code: 'github', clicked_at: '2026-01-01T00:00:00Z', device_type: 'Mobile', browser: 'Safari', os: 'iOS', referrer_domain: 'Direct' },
}

describe('useLiveAnalytics', () => {
  beforeEach(() => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('connects with the token, goes live, forwards clicks and closes on unmount', () => {
    const onClick = vi.fn()
    const { result, unmount } = renderHook(() => useLiveAnalytics('abc', onClick))
    const source = FakeEventSource.instances[0]!
    expect(source.url).toBe('/api/v1/analytics/stream?token=abc')
    expect(result.current).toBe('connecting')

    act(() => source.emit('ready'))
    expect(result.current).toBe('live')

    act(() => source.emit('click', JSON.stringify(event)))
    expect(onClick).toHaveBeenCalledWith(event)

    act(() => source.emit('click', 'not json'))
    expect(onClick).toHaveBeenCalledTimes(1)

    unmount()
    expect(source.closed).toBe(true)
  })

  it('reports reconnecting vs offline on errors', () => {
    const { result } = renderHook(() => useLiveAnalytics('abc', vi.fn()))
    const source = FakeEventSource.instances[0]!
    act(() => source.emit('ready'))
    act(() => source.onerror?.())
    expect(result.current).toBe('connecting')
    source.readyState = FakeEventSource.CLOSED
    act(() => source.onerror?.())
    expect(result.current).toBe('offline')
  })

  it('does not connect without a token', () => {
    const { result } = renderHook(() => useLiveAnalytics(null, vi.fn()))
    expect(FakeEventSource.instances).toHaveLength(0)
    expect(result.current).toBe('offline')
  })
})
