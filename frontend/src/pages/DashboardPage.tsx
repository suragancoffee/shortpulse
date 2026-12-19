import { useEffect, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { BarChart3, Database, Link2, MousePointerClick, TrendingUp } from 'lucide-react'
import { CacheBackendBadge } from '../components/CacheBackendBadge'
import { ChartSkeleton, ClicksChart, DeviceDonut, HorizontalBars } from '../components/Charts'
import { KpiCard } from '../components/KpiCard'
import { RecentClicksTable } from '../components/RecentClicksTable'
import { Card, CardHeader, EmptyState, ErrorBanner, Segmented } from '../components/ui'
import { useLive } from '../hooks/useLive'
import { useQuery } from '../hooks/useQuery'
import { api } from '../lib/api'
import { formatNumber, formatPercent } from '../lib/format'
import type { Period } from '../lib/types'

export const PERIODS = [
  { value: '24h', label: '24시간' },
  { value: '7d', label: '7일' },
  { value: '30d', label: '30일' },
] as const satisfies readonly { value: Period; label: string }[]

const METRICS_POLL_MS = 5000

export function DashboardPage() {
  const [period, setPeriod] = useState<Period>('7d')
  const { version, lastEvent } = useLive()
  const overview = useQuery(() => api.overview(period), [period, version])
  const metrics = useQuery(() => api.metrics(), [version])

  const refetchMetrics = metrics.refetch
  useEffect(() => {
    const id = setInterval(refetchMetrics, METRICS_POLL_MS) // other users' redirects also move the cache counters
    return () => clearInterval(id)
  }, [refetchMetrics])

  const o = overview.data
  const cache = metrics.data?.cache
  const periodLabel = PERIODS.find((p) => p.value === period)?.label

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">대시보드</h1>
          <p className="text-sm text-zinc-500">전체 링크의 트래픽을 실시간으로 확인하세요.</p>
        </div>
        <Segmented label="기간" value={period} onChange={setPeriod} options={PERIODS} />
      </div>

      {overview.error && <ErrorBanner message={overview.error} onRetry={overview.refetch} />}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label={`총 클릭 (${periodLabel})`} icon={MousePointerClick} loading={!o} value={formatNumber(o?.total_clicks ?? 0)} hint={o && `누적 ${formatNumber(o.all_time_clicks)} · 고유 방문자 ${formatNumber(o.unique_visitors)}`} />
        <KpiCard label="활성 링크" icon={Link2} loading={!o} value={formatNumber(o?.active_links ?? 0)} hint={o && `전체 ${formatNumber(o.total_links)}개 중`} />
        <KpiCard label="링크당 평균 클릭" icon={TrendingUp} loading={!o} value={formatNumber(o?.avg_clicks_per_link ?? 0)} hint="누적 기준" />
        <KpiCard
          label="캐시 히트율"
          icon={Database}
          loading={!cache}
          value={cache ? formatPercent(cache.hit_rate) : ''}
          hint={cache && [`hit ${formatNumber(cache.hits)}`, `miss ${formatNumber(cache.misses)}`, cache.size !== null && `${cache.size}/${cache.max_size}`].filter(Boolean).join(' · ')}
          badge={metrics.data && <CacheBackendBadge mode={metrics.data.cache_backend} />}
        />
      </div>

      <Card>
        <CardHeader title="클릭 추이" description={period === '24h' ? '시간대별 (UTC 정시 기준)' : '일별'} />
        <div className="px-3 pb-4 pt-2">{o ? <ClicksChart data={o.timeseries} period={period} /> : <ChartSkeleton />}</div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title="기기별" />
          <div className="p-5">{o ? (o.devices.length ? <DeviceDonut data={o.devices} /> : <NoData />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
        <Card>
          <CardHeader title="상위 유입경로" description="Referer 도메인" />
          <div className="px-3 pb-3 pt-2">{o ? (o.referrers.length ? <HorizontalBars data={o.referrers} label="유입경로별 클릭" /> : <NoData />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
        <Card>
          <CardHeader title="브라우저" />
          <div className="px-3 pb-3 pt-2">{o ? (o.browsers.length ? <HorizontalBars data={o.browsers} label="브라우저별 클릭" /> : <NoData />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader title="인기 링크" description={`${periodLabel} 기준 Top 5`} />
          <ul className="divide-y divide-zinc-100 px-2 py-2">
            {!o && Array.from({ length: 4 }, (_, i) => <li key={i} className="p-3"><ChartSkeleton className="h-5" /></li>)}
            {o?.top_links.length === 0 && <NoData />}
            {o?.top_links.map((l) => (
              <li key={l.id}>
                <RouterLink to={`/links/${l.id}`} className="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-zinc-50">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{l.title ?? `/${l.short_code}`}</p>
                    <p className="font-mono text-xs text-zinc-500">/{l.short_code}</p>
                  </div>
                  <span className="text-sm tabular-nums text-zinc-700">{formatNumber(l.clicks)}</span>
                </RouterLink>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="최근 클릭" description="새 클릭은 실시간으로 추가됩니다" />
          <div className="pb-2 pt-3">
            {o ? <RecentClicksTable clicks={o.recent_clicks.slice(0, 10)} highlightId={lastEvent?.click.id} /> : <div className="p-5"><ChartSkeleton className="h-48" /></div>}
          </div>
        </Card>
      </div>
    </div>
  )
}

function NoData() {
  return <EmptyState icon={BarChart3} title="데이터 없음" description="이 기간에는 클릭이 없습니다." />
}
