import { useState } from 'react'
import { Link as RouterLink, useParams } from 'react-router-dom'
import { ArrowLeft, Calendar, ExternalLink, MousePointerClick, QrCode, Users } from 'lucide-react'
import { ChartSkeleton, ClicksChart, DeviceDonut, HorizontalBars } from '../components/Charts'
import { CopyButton } from '../components/CopyButton'
import { KpiCard } from '../components/KpiCard'
import { QrModal } from '../components/QrModal'
import { RecentClicksTable } from '../components/RecentClicksTable'
import { Button, Card, CardHeader, EmptyState, ErrorBanner, Segmented, Skeleton, StatusBadge } from '../components/ui'
import { useLive } from '../hooks/useLive'
import { useQuery } from '../hooks/useQuery'
import { api } from '../lib/api'
import { formatDateTime, formatNumber } from '../lib/format'
import type { Period } from '../lib/types'
import { PERIODS } from './DashboardPage'

export function LinkDetailPage() {
  const id = Number(useParams().id)
  const [period, setPeriod] = useState<Period>('7d')
  const [qrOpen, setQrOpen] = useState(false)
  const { version, lastEvent } = useLive()
  // Only refetch when the live click belongs to this link.
  const relevantVersion = lastEvent?.link_id === id ? version : 0
  const { data: a, error, refetch } = useQuery(() => api.linkAnalytics(id, period), [id, period, relevantVersion])

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink />
        <ErrorBanner message={error} onRetry={refetch} />
      </div>
    )
  }

  const link = a?.link
  return (
    <div className="space-y-6">
      <BackLink />
      <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
        <div className="min-w-0">
          {link ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-xl font-semibold tracking-tight">/{link.short_code}</h1>
                <StatusBadge status={link.status} />
              </div>
              {link.title && <p className="mt-1 text-sm text-zinc-700">{link.title}</p>}
              <a href={link.original_url} target="_blank" rel="noreferrer" className="mt-1 block truncate text-sm text-zinc-500 hover:underline">
                → {link.original_url}
              </a>
            </>
          ) : (
            <div className="space-y-2"><Skeleton className="h-7 w-40" /><Skeleton className="h-4 w-72" /></div>
          )}
        </div>
        {link && (
          <div className="flex flex-wrap gap-2">
            <CopyButton text={link.short_url} label="단축 URL 복사" />
            <Button variant="secondary" size="sm" onClick={() => setQrOpen(true)}><QrCode className="size-3.5" /> QR</Button>
            <Button variant="secondary" size="sm" onClick={() => window.open(link.short_url, '_blank', 'noopener')}>
              <ExternalLink className="size-3.5" /> 리다이렉트 테스트
            </Button>
            <QrModal url={link.short_url} code={link.short_code} open={qrOpen} onClose={() => setQrOpen(false)} />
          </div>
        )}
      </div>

      <div className="flex justify-end">
        <Segmented label="기간" value={period} onChange={setPeriod} options={PERIODS} />
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="기간 내 클릭" icon={MousePointerClick} loading={!a} value={formatNumber(a?.total_clicks ?? 0)} />
        <KpiCard label="고유 방문자" icon={Users} loading={!a} value={formatNumber(a?.unique_visitors ?? 0)} hint="IP 해시 기준" />
        <KpiCard label="누적 클릭" icon={MousePointerClick} loading={!a} value={formatNumber(link?.click_count ?? 0)} />
        <KpiCard label="생성일" icon={Calendar} loading={!a} value={link ? new Date(link.created_at).toLocaleDateString('ko-KR') : ''} hint={link?.expires_at ? `${formatDateTime(link.expires_at)} 만료` : '만료 없음'} />
      </div>

      <Card>
        <CardHeader title="클릭 추이" />
        <div className="px-3 pb-4 pt-2">{a ? <ClicksChart data={a.timeseries} period={period} /> : <ChartSkeleton />}</div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title="기기별" />
          <div className="p-5">{a ? (a.devices.length ? <DeviceDonut data={a.devices} /> : <NoClicks />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
        <Card>
          <CardHeader title="유입경로" />
          <div className="px-3 pb-3 pt-2">{a ? (a.referrers.length ? <HorizontalBars data={a.referrers} label="유입경로별 클릭" /> : <NoClicks />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
        <Card>
          <CardHeader title="브라우저" />
          <div className="px-3 pb-3 pt-2">{a ? (a.browsers.length ? <HorizontalBars data={a.browsers} label="브라우저별 클릭" /> : <NoClicks />) : <ChartSkeleton className="h-40" />}</div>
        </Card>
      </div>

      <Card>
        <CardHeader title="최근 클릭 로그" description="최근 20건" />
        <div className="pb-2 pt-3">{a ? <RecentClicksTable clicks={a.recent_clicks} showLink={false} highlightId={lastEvent?.click.id} /> : <div className="p-5"><ChartSkeleton className="h-48" /></div>}</div>
      </Card>
    </div>
  )
}

function BackLink() {
  return (
    <RouterLink to="/links" className="inline-flex items-center gap-1 text-sm text-zinc-500 hover:text-zinc-900">
      <ArrowLeft className="size-4" /> 링크 목록
    </RouterLink>
  )
}

function NoClicks() {
  return <EmptyState icon={MousePointerClick} title="이 기간에 클릭이 없습니다" />
}
