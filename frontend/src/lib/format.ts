import type { Period } from './types'

const nf = new Intl.NumberFormat('ko-KR')

export const formatNumber = (n: number) => nf.format(n)

export const formatPercent = (ratio: number) => `${(ratio * 100).toFixed(1)}%`

export function timeAgo(iso: string, now: number = Date.now()): string {
  const sec = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (sec < 10) return '방금 전'
  if (sec < 60) return `${sec}초 전`
  const min = Math.floor(sec / 60)
  if (min < 60) return `${min}분 전`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr}시간 전`
  const day = Math.floor(hr / 24)
  if (day < 30) return `${day}일 전`
  return new Date(iso).toLocaleDateString('ko-KR')
}

export function formatBucket(iso: string, period: Period): string {
  const d = new Date(iso)
  return period === '24h'
    ? d.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false })
    : d.toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' })
}

export const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString('ko-KR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })

/** `<input type="datetime-local">` value (local time) -> ISO string in UTC. */
export const localInputToIso = (value: string) => (value ? new Date(value).toISOString() : undefined)

export function isoToLocalInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
