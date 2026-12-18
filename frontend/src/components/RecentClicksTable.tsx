import { Link as RouterLink } from 'react-router-dom'
import { Bot, Monitor, MousePointerClick, Smartphone, Tablet } from 'lucide-react'
import { formatDateTime, timeAgo } from '../lib/format'
import type { ClickLog } from '../lib/types'
import { EmptyState, cn } from './ui'

const DEVICE_ICON = { Desktop: Monitor, Mobile: Smartphone, Tablet: Tablet, Bot: Bot } as const

export function RecentClicksTable({ clicks, highlightId, showLink = true }: {
  clicks: ClickLog[]
  highlightId?: number
  showLink?: boolean
}) {
  if (clicks.length === 0) {
    return <EmptyState icon={MousePointerClick} title="아직 클릭이 없습니다" description="단축 URL을 공유하면 여기에서 실시간으로 확인할 수 있어요." />
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-zinc-100 text-xs text-zinc-500">
          <tr>
            <th className="px-5 py-2 font-medium">시간</th>
            {showLink && <th className="px-3 py-2 font-medium">링크</th>}
            <th className="px-3 py-2 font-medium">기기</th>
            <th className="px-3 py-2 font-medium">브라우저 / OS</th>
            <th className="px-5 py-2 font-medium">유입경로</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {clicks.map((c) => {
            const Icon = DEVICE_ICON[c.device_type as keyof typeof DEVICE_ICON] ?? Monitor
            return (
              <tr key={c.id} className={cn('text-zinc-700', c.id === highlightId && 'animate-flash')}>
                <td className="whitespace-nowrap px-5 py-2.5 text-zinc-500" title={formatDateTime(c.clicked_at)}>
                  {timeAgo(c.clicked_at)}
                </td>
                {showLink && (
                  <td className="px-3 py-2.5">
                    <RouterLink to={`/links/${c.link_id}`} className="font-mono text-xs text-brand-600 hover:underline">
                      /{c.short_code}
                    </RouterLink>
                  </td>
                )}
                <td className="whitespace-nowrap px-3 py-2.5">
                  <span className="inline-flex items-center gap-1.5">
                    <Icon className="size-3.5 text-zinc-400" aria-hidden />
                    {c.device_type}
                  </span>
                </td>
                <td className="whitespace-nowrap px-3 py-2.5">
                  {c.browser} <span className="text-zinc-400">·</span> {c.os}
                </td>
                <td className="whitespace-nowrap px-5 py-2.5">{c.referrer_domain}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
