import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../lib/api'
import type { Link } from '../lib/types'
import { LinkEditModal } from './LinkEditModal'
import { ToastProvider } from './Toast'

vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return { ...mod, api: { updateLink: vi.fn() } }
})

const expired: Link = {
  id: 6,
  short_code: 'launch',
  short_url: 'http://localhost:8000/r/launch',
  original_url: 'https://www.producthunt.com/',
  title: '런칭 이벤트',
  is_active: true,
  is_custom: true,
  status: 'expired',
  expires_at: '2026-01-01T00:00:00Z',
  click_count: 16,
  created_at: '2025-12-01T00:00:00Z',
}

const renderModal = () =>
  render(
    <ToastProvider>
      <LinkEditModal link={expired} onClose={vi.fn()} onSaved={vi.fn()} />
    </ToastProvider>,
  )

describe('LinkEditModal', () => {
  beforeEach(() => {
    vi.mocked(api.updateLink).mockReset().mockResolvedValue(expired)
  })

  it('does not re-send an unchanged (already past) expiry when editing an expired link', async () => {
    renderModal()
    fireEvent.change(screen.getByLabelText('제목'), { target: { value: '새 제목' } })
    fireEvent.click(screen.getByRole('button', { name: '저장' }))
    await waitFor(() => expect(api.updateLink).toHaveBeenCalledOnce())
    expect(api.updateLink).toHaveBeenCalledWith(6, { url: 'https://www.producthunt.com/', title: '새 제목' })
  })

  it('sends the expiry when the user changes or clears it', async () => {
    renderModal()
    fireEvent.change(screen.getByLabelText('만료일'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: '저장' }))
    await waitFor(() => expect(api.updateLink).toHaveBeenCalledOnce())
    expect(vi.mocked(api.updateLink).mock.calls[0]?.[1]).toMatchObject({ expires_at: null })
  })
})
