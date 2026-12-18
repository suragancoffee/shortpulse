import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import type { Link } from '../lib/types'
import { LinkComposer } from './LinkComposer'
import { ToastProvider } from './Toast'

vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return { ...mod, api: { createLink: vi.fn() } }
})

const renderComposer = (onCreated = vi.fn()) =>
  render(
    <ToastProvider>
      <LinkComposer onCreated={onCreated} />
    </ToastProvider>,
  )

describe('LinkComposer', () => {
  it('validates the URL live and disables submit', () => {
    renderComposer()
    const input = screen.getByRole('textbox', { name: '원본 URL' })
    const submit = screen.getByRole('button', { name: /단축하기/ })
    expect(submit).toBeDisabled()

    fireEvent.change(input, { target: { value: 'http://localhost:3000' } })
    expect(screen.getByText('로컬/내부 호스트는 허용되지 않습니다')).toBeInTheDocument()
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(submit).toBeDisabled()

    fireEvent.change(input, { target: { value: 'https://example.com' } })
    expect(submit).toBeEnabled()
  })

  it('blocks reserved aliases', () => {
    renderComposer()
    fireEvent.change(screen.getByRole('textbox', { name: '원본 URL' }), { target: { value: 'https://example.com' } })
    fireEvent.click(screen.getByRole('button', { name: /고급 설정/ }))
    fireEvent.change(screen.getByLabelText('커스텀 별칭'), { target: { value: 'api' } })
    expect(screen.getByText(/예약어/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /단축하기/ })).toBeDisabled()
  })

  it('creates a link and shows copy + QR actions', async () => {
    const created: Link = {
      id: 3, short_code: 'aB3dE9x', short_url: 'http://localhost:8000/r/aB3dE9x', original_url: 'https://example.com',
      title: null, is_active: true, is_custom: false, status: 'active', expires_at: null, click_count: 0, created_at: '2026-01-01T00:00:00Z',
    }
    vi.mocked(api.createLink).mockResolvedValue(created)
    const onCreated = vi.fn()
    renderComposer(onCreated)
    fireEvent.change(screen.getByRole('textbox', { name: '원본 URL' }), { target: { value: ' https://example.com ' } })
    fireEvent.click(screen.getByRole('button', { name: /단축하기/ }))

    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(created))
    expect(api.createLink).toHaveBeenCalledWith({ url: 'https://example.com', alias: undefined, title: undefined, expires_at: undefined })
    expect(screen.getByRole('link', { name: 'localhost:8000/r/aB3dE9x' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /복사/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /QR/ })).toBeInTheDocument()
  })
})
