import { describe, expect, it } from 'vitest'
import { formatPercent, isoToLocalInput, localInputToIso, timeAgo } from './format'

describe('timeAgo', () => {
  const now = Date.parse('2026-01-10T12:00:00Z')
  it.each([
    ['2026-01-10T11:59:55Z', '방금 전'],
    ['2026-01-10T11:59:30Z', '30초 전'],
    ['2026-01-10T11:55:00Z', '5분 전'],
    ['2026-01-10T09:00:00Z', '3시간 전'],
    ['2026-01-08T12:00:00Z', '2일 전'],
  ])('%s -> %s', (iso, expected) => {
    expect(timeAgo(iso, now)).toBe(expected)
  })
})

describe('formatting helpers', () => {
  it('formats ratios as percentages', () => {
    expect(formatPercent(0.8767)).toBe('87.7%')
    expect(formatPercent(0)).toBe('0.0%')
  })

  it('round-trips datetime-local values', () => {
    const iso = localInputToIso('2030-05-01T09:30')!
    expect(isoToLocalInput(iso)).toBe('2030-05-01T09:30')
    expect(localInputToIso('')).toBeUndefined()
    expect(isoToLocalInput(null)).toBe('')
  })
})
