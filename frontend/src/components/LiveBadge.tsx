import type { LiveStatus } from '../hooks/useLiveAnalytics'
import { cn } from './ui'

const LABEL: Record<LiveStatus, string> = { live: 'Live', connecting: '연결 중', offline: '오프라인' }

export function LiveBadge({ status }: { status: LiveStatus }) {
  return (
    <span
      title="Server-Sent Events 실시간 연결 상태"
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium',
        status === 'live' && 'border-emerald-200 bg-emerald-50 text-emerald-700',
        status === 'connecting' && 'border-amber-200 bg-amber-50 text-amber-700',
        status === 'offline' && 'border-zinc-200 bg-zinc-100 text-zinc-500',
      )}
    >
      <span className="relative flex size-2">
        {status === 'live' && <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-75" />}
        <span
          className={cn(
            'relative inline-flex size-2 rounded-full',
            status === 'live' ? 'bg-emerald-500' : status === 'connecting' ? 'bg-amber-500' : 'bg-zinc-400',
          )}
        />
      </span>
      {LABEL[status]}
    </span>
  )
}
