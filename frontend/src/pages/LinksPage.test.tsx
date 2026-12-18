import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../components/Toast'
import { ApiError, api } from '../lib/api'
import type { Link } from '../lib/types'
import { LinksPage } from './LinksPage'

vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return { ...mod, api: { listLinks: vi.fn(), updateLink: vi.fn(), deleteLink: vi.fn(), createLink: vi.fn() } }
})

const link: Link = {
  id: 1,
  short_code: 'github',
  short_url: 'http://localhost:8000/r/github',
  original_url: 'https://github.com/',
  title: 'GitHub',
  is_active: true,
  is_custom: true,
  status: 'active',
  expires_at: null,
  click_count: 42,
  created_at: '2026-01-01T00:00:00Z',
}

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

const renderPage = () =>
  render(
    <MemoryRouter>
      <ToastProvider>
        <LinksPage />
      </ToastProvider>
    </MemoryRouter>,
  )

describe('LinksPage', () => {
  beforeEach(() => {
    vi.mocked(api.listLinks).mockReset().mockResolvedValue([link])
    vi.mocked(api.updateLink).mockReset()
  })

  it('renders links from the API', async () => {
    renderPage()
    const row = await screen.findByTestId('link-github')
    expect(within(row).getByText('GitHub')).toBeInTheDocument()
    expect(within(row).getByText(/42 클릭/)).toBeInTheDocument()
  })

  it('toggles optimistically before the server responds', async () => {
    const pending = deferred<Link>()
    vi.mocked(api.updateLink).mockReturnValue(pending.promise)
    renderPage()
    const toggle = await screen.findByRole('switch', { name: '/github 활성화' })
    expect(toggle).toHaveAttribute('aria-checked', 'true')

    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'false') // flipped instantly
    expect(within(screen.getByTestId('link-github')).getByText('비활성')).toBeInTheDocument()
    expect(api.updateLink).toHaveBeenCalledWith(1, { is_active: false })

    pending.resolve({ ...link, is_active: false, status: 'inactive' })
    await waitFor(() => expect(screen.getByText('링크를 비활성화했습니다')).toBeInTheDocument())
    expect(toggle).toHaveAttribute('aria-checked', 'false')
  })

  it('rolls back and shows an error toast when the update fails', async () => {
    vi.mocked(api.updateLink).mockRejectedValue(new ApiError(500, 'boom'))
    renderPage()
    const toggle = await screen.findByRole('switch', { name: '/github 활성화' })
    fireEvent.click(toggle)
    await waitFor(() => expect(screen.getByText('상태 변경 실패 — 원래 상태로 되돌렸습니다')).toBeInTheDocument())
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(within(screen.getByTestId('link-github')).getByText('활성')).toBeInTheDocument()
  })

  it('debounces search before querying', async () => {
    renderPage()
    await screen.findByTestId('link-github')
    vi.mocked(api.listLinks).mockClear()
    fireEvent.change(screen.getByRole('searchbox', { name: '링크 검색' }), { target: { value: 'git' } })
    expect(api.listLinks).not.toHaveBeenCalled()
    await waitFor(() => expect(api.listLinks).toHaveBeenCalledWith({ q: 'git', status: 'all', sort: 'recent' }))
    expect(api.listLinks).toHaveBeenCalledTimes(1)
  })

  it('shows an empty state when nothing matches', async () => {
    vi.mocked(api.listLinks).mockResolvedValue([])
    renderPage()
    expect(await screen.findByText('아직 만든 링크가 없습니다')).toBeInTheDocument()
  })
})
