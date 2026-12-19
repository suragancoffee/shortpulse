import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Card, Skeleton } from './ui'

export function KpiCard({ label, value, hint, icon: Icon, loading, badge }: {
  label: string
  value: string
  hint?: string
  icon: LucideIcon
  loading?: boolean
  badge?: ReactNode
}) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-zinc-500">{label}</p>
        {badge ?? <Icon className="size-4 text-zinc-400" aria-hidden />}
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-20" />
      ) : (
        <p className="mt-1.5 text-2xl font-semibold tracking-tight tabular-nums text-zinc-900">{value}</p>
      )}
      {hint && <p className="mt-1 truncate text-xs text-zinc-500">{hint}</p>}
    </Card>
  )
}
