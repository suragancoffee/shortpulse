import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CacheBackendBadge } from './CacheBackendBadge'

describe('CacheBackendBadge', () => {
  it.each([
    ['redis', 'Redis'],
    ['memory', 'In-Memory'],
    ['memory_fallback', 'Fallback'],
  ] as const)('%s -> %s', (mode, label) => {
    render(<CacheBackendBadge mode={mode} />)
    expect(screen.getByText(label)).toBeInTheDocument()
  })
})
