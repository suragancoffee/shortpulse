import type { CacheMode } from '../lib/types'
import { cn } from './ui'

const BADGE: Record<CacheMode, { label: string; title: string; cls: string; dot: string }> = {
  redis: {
    label: 'Redis',
    title: '분산 Redis 캐시 사용 중 (모든 인스턴스가 공유)',
    cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    dot: 'bg-emerald-500',
  },
  memory: {
    label: 'In-Memory',
    title: 'REDIS_URL 미설정: 프로세스 내 LRU 캐시 사용 중',
    cls: 'border-zinc-200 bg-zinc-100 text-zinc-600',
    dot: 'bg-zinc-400',
  },
  memory_fallback: {
    label: 'Fallback',
    title: 'Redis 연결 실패: 인메모리 LRU 캐시로 자동 전환되어 서비스 중',
    cls: 'border-amber-200 bg-amber-50 text-amber-800',
    dot: 'bg-amber-500',
  },
}

export function CacheBackendBadge({ mode }: { mode: CacheMode }) {
  const b = BADGE[mode]
  return (
    <span title={b.title} className={cn('inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 text-[10px] font-medium leading-none', b.cls)}>
      <span className={cn('size-1.5 rounded-full', b.dot)} aria-hidden />
      {b.label}
    </span>
  )
}
