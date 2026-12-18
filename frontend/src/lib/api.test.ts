import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, UNAUTHORIZED_EVENT, api, parseErrorDetail, tokenStore } from './api'

const jsonResponse = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

afterEach(() => vi.unstubAllGlobals())

describe('parseErrorDetail', () => {
  it('reads string and FastAPI validation details', () => {
    expect(parseErrorDetail({ detail: 'Alias taken' }, 'x')).toBe('Alias taken')
    expect(parseErrorDetail({ detail: [{ msg: 'Value error, Only http and https URLs are allowed' }] }, 'x')).toBe(
      'Only http and https URLs are allowed',
    )
    expect(parseErrorDetail(null, 'fallback')).toBe('fallback')
    expect(parseErrorDetail({ detail: [] }, 'fallback')).toBe('fallback')
  })
})

describe('api client', () => {
  it('sends the bearer token and query string', async () => {
    tokenStore.set('tkn')
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, []))
    vi.stubGlobal('fetch', fetchMock)
    await api.listLinks({ q: 'gh', status: 'active', sort: 'clicks' })
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/links?q=gh&status=active&sort=clicks')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tkn')
  })

  it('throws ApiError with the server message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(409, { detail: "Alias 'x' is already taken" })))
    const err = await api.createLink({ url: 'https://a.io' }).catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 409, message: "Alias 'x' is already taken" })
  })

  it('clears the token and broadcasts on 401', async () => {
    tokenStore.set('expired')
    const listener = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(401, { detail: 'Invalid or expired token' })))
    await expect(api.me()).rejects.toThrow('Invalid or expired token')
    expect(tokenStore.get()).toBeNull()
    expect(listener).toHaveBeenCalledOnce()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
  })

  it('returns undefined for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(api.deleteLink(1)).resolves.toBeUndefined()
  })
})
