export type Period = '24h' | '7d' | '30d'
export type LinkStatus = 'active' | 'inactive' | 'expired'
export type StatusFilter = 'all' | LinkStatus
export type SortKey = 'recent' | 'clicks'

export interface User {
  id: number
  email: string
  name: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  user: User
}

export interface Link {
  id: number
  short_code: string
  short_url: string
  original_url: string
  title: string | null
  is_active: boolean
  is_custom: boolean
  status: LinkStatus
  expires_at: string | null
  click_count: number
  created_at: string
}

export interface LinkCreateInput {
  url: string
  alias?: string
  title?: string
  expires_at?: string
}

export interface LinkUpdateInput {
  url?: string
  title?: string | null
  is_active?: boolean
  expires_at?: string | null
}

export interface TimePoint {
  ts: string
  clicks: number
}

export interface NameCount {
  name: string
  count: number
}

export interface ClickLog {
  id: number
  link_id: number
  short_code: string
  clicked_at: string
  device_type: string
  browser: string
  os: string
  referrer_domain: string
}

export interface AnalyticsSummary {
  period: Period
  total_clicks: number
  unique_visitors: number
  timeseries: TimePoint[]
  referrers: NameCount[]
  devices: NameCount[]
  browsers: NameCount[]
  os: NameCount[]
  recent_clicks: ClickLog[]
}

export interface Overview extends AnalyticsSummary {
  total_links: number
  active_links: number
  all_time_clicks: number
  avg_clicks_per_link: number
  top_links: { id: number; short_code: string; title: string | null; clicks: number }[]
}

export interface LinkAnalytics extends AnalyticsSummary {
  link: Link
}

/** `memory_fallback`: Redis is configured but unreachable, so the in-process LRU is serving. */
export type CacheMode = 'redis' | 'memory' | 'memory_fallback'

export interface Metrics {
  cache: {
    backend: string
    hits: number
    misses: number
    hit_rate: number
    /** null when Redis is the active backend (Redis manages its own memory). */
    size: number | null
    max_size: number | null
    ttl_seconds: number
    evictions: number | null
  }
  cache_backend: CacheMode
  redis_connected: boolean
  sse_subscribers: number
  uptime_seconds: number
}

export interface ClickEvent {
  type: 'click'
  link_id: number
  short_code: string
  title: string | null
  click: ClickLog
}
