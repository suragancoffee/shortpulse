import type {
  Link,
  LinkAnalytics,
  LinkCreateInput,
  LinkUpdateInput,
  Metrics,
  Overview,
  Period,
  SortKey,
  StatusFilter,
  TokenResponse,
  User,
} from './types'

const TOKEN_KEY = 'shortpulse.token'
export const UNAUTHORIZED_EVENT = 'shortpulse:unauthorized'

export const tokenStore = {
  get: (): string | null => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** FastAPI returns `{detail: string}` or, for 422, `{detail: [{msg}]}`. */
export function parseErrorDetail(body: unknown, fallback: string): string {
  if (typeof body !== 'object' || body === null || !('detail' in body)) return fallback
  const { detail } = body as { detail: unknown }
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first: unknown = detail[0]
    if (typeof first === 'object' && first !== null && 'msg' in first && typeof first.msg === 'string') {
      return first.msg.replace(/^Value error, /, '')
    }
  }
  return fallback
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | undefined>
}

async function request<T>(path: string, { method = 'GET', body, query }: RequestOptions = {}): Promise<T> {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query ?? {})) if (v) params.set(k, v)
  const qs = params.toString()
  const token = tokenStore.get()
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  let res: Response
  try {
    res = await fetch(`/api/v1${path}${qs ? `?${qs}` : ''}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, '서버에 연결할 수 없습니다. 백엔드가 실행 중인지 확인해 주세요.')
  }
  if (res.status === 401 && token) {
    tokenStore.clear()
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (!res.ok) {
    const data: unknown = await res.json().catch(() => null)
    throw new ApiError(res.status, parseErrorDetail(data, `요청에 실패했습니다 (${res.status})`))
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export interface LinkListParams {
  q?: string
  status?: StatusFilter
  sort?: SortKey
}

export const api = {
  login: (email: string, password: string) =>
    request<TokenResponse>('/auth/login', { method: 'POST', body: { email, password } }),
  register: (email: string, password: string, name: string) =>
    request<TokenResponse>('/auth/register', { method: 'POST', body: { email, password, name } }),
  me: () => request<User>('/auth/me'),

  listLinks: ({ q, status, sort }: LinkListParams = {}) =>
    request<Link[]>('/links', { query: { q, status, sort } }),
  getLink: (id: number) => request<Link>(`/links/${id}`),
  createLink: (input: LinkCreateInput) => request<Link>('/links', { method: 'POST', body: input }),
  updateLink: (id: number, input: LinkUpdateInput) =>
    request<Link>(`/links/${id}`, { method: 'PATCH', body: input }),
  deleteLink: (id: number) => request<void>(`/links/${id}`, { method: 'DELETE' }),

  overview: (period: Period) => request<Overview>('/analytics/overview', { query: { period } }),
  linkAnalytics: (id: number, period: Period) =>
    request<LinkAnalytics>(`/analytics/links/${id}`, { query: { period } }),
  metrics: () => request<Metrics>('/system/metrics'),
  streamUrl: (token: string) => `/api/v1/analytics/stream?token=${encodeURIComponent(token)}`,
}
