import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatBucket, formatNumber } from '../lib/format'
import type { NameCount, Period, TimePoint } from '../lib/types'
import { Skeleton } from './ui'

// Validated categorical palette (dataviz reference, light mode). Colour follows the entity, never its rank.
const SERIES = '#257de0'
const DEVICE_COLORS: Record<string, string> = {
  Desktop: '#257de0',
  Mobile: '#f47230',
  Tablet: '#00b894',
  Bot: '#f2a600',
}
const OTHER = '#a1a1aa'
const AXIS = { fontSize: 11, fill: '#71717a' }

function TooltipBox({ title, value }: { title: string; value: number }) {
  return (
    <div className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs shadow-md">
      <p className="text-zinc-500">{title}</p>
      <p className="mt-0.5 font-semibold text-zinc-900 tabular-nums">{formatNumber(value)} 클릭</p>
    </div>
  )
}

export function ClicksChart({ data, period }: { data: TimePoint[]; period: Period }) {
  return (
    <div className="h-64 w-full" role="img" aria-label={`클릭 추이: 총 ${data.reduce((s, p) => s + p.clicks, 0)}회`}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
          <defs>
            <linearGradient id="clicksFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={SERIES} stopOpacity={0.22} />
              <stop offset="100%" stopColor={SERIES} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="#f4f4f5" />
          <XAxis
            dataKey="ts"
            tickFormatter={(v: string) => formatBucket(v, period)}
            tick={AXIS}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
          />
          <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} width={40} />
          <Tooltip
            cursor={{ stroke: '#a1a1aa', strokeDasharray: '3 3' }}
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <TooltipBox title={formatBucket(String(label), period)} value={Number(payload[0]?.value ?? 0)} />
              ) : null
            }
          />
          <Area
            type="monotone"
            dataKey="clicks"
            stroke={SERIES}
            strokeWidth={2}
            fill="url(#clicksFill)"
            activeDot={{ r: 4, strokeWidth: 2, stroke: '#fff' }}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

export function DeviceDonut({ data }: { data: NameCount[] }) {
  const total = data.reduce((s, d) => s + d.count, 0)
  return (
    <div className="flex items-center gap-4">
      <div className="relative size-32 shrink-0">
        <ResponsiveContainer>
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="name"
              innerRadius="68%"
              outerRadius="100%"
              stroke="#fff"
              strokeWidth={2}
              isAnimationActive={false}
            >
              {data.map((d) => (
                <Cell key={d.name} fill={DEVICE_COLORS[d.name] ?? OTHER} />
              ))}
            </Pie>
            <Tooltip
              content={({ active, payload }) =>
                active && payload?.[0] ? <TooltipBox title={String(payload[0].name)} value={Number(payload[0].value)} /> : null
              }
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="text-lg font-semibold tabular-nums text-zinc-900">{formatNumber(total)}</p>
            <p className="text-[11px] text-zinc-500">클릭</p>
          </div>
        </div>
      </div>
      <ul className="min-w-0 flex-1 space-y-2 text-sm">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-sm" style={{ background: DEVICE_COLORS[d.name] ?? OTHER }} aria-hidden />
            <span className="flex-1 truncate text-zinc-700">{d.name}</span>
            <span className="tabular-nums text-zinc-900">{formatNumber(d.count)}</span>
            <span className="w-9 text-right text-xs tabular-nums text-zinc-500">
              {total ? Math.round((d.count / total) * 100) : 0}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function HorizontalBars({ data, label }: { data: NameCount[]; label: string }) {
  const rows = data.slice(0, 6)
  return (
    <div style={{ height: rows.length * 34 + 8 }} className="w-full" role="img" aria-label={label}>
      <ResponsiveContainer>
        <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 40, left: 0, bottom: 4 }} barCategoryGap={8}>
          <XAxis type="number" hide allowDecimals={false} />
          <YAxis
            type="category"
            dataKey="name"
            width={118}
            tick={{ ...AXIS, fill: '#3f3f46', fontSize: 12 }}
            tickFormatter={(v: string) => (v.length > 16 ? `${v.slice(0, 15)}…` : v)}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            cursor={{ fill: '#f4f4f5' }}
            content={({ active, payload }) =>
              active && payload?.[0] ? (
                <TooltipBox title={String((payload[0].payload as NameCount).name)} value={Number(payload[0].value)} />
              ) : null
            }
          />
          <Bar dataKey="count" fill={SERIES} radius={[0, 4, 4, 0]} maxBarSize={18} isAnimationActive={false}>
            <LabelList dataKey="count" position="right" style={{ fontSize: 12, fill: '#3f3f46' }} formatter={(v) => formatNumber(Number(v))} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ChartSkeleton({ className = 'h-64' }: { className?: string }) {
  return <Skeleton className={`w-full ${className}`} />
}
