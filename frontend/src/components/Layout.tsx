import { useCallback, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { BookOpen, LayoutDashboard, Link2, LogOut } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { LiveContext } from '../hooks/useLive'
import { useLiveAnalytics } from '../hooks/useLiveAnalytics'
import type { ClickEvent } from '../lib/types'
import { LiveBadge } from './LiveBadge'
import { useToast } from './Toast'
import { Button, cn } from './ui'

const NAV = [
  { to: '/', label: '대시보드', icon: LayoutDashboard, end: true },
  { to: '/links', label: '링크 관리', icon: Link2, end: false },
] as const

export function Logo() {
  return (
    <span className="flex items-center gap-2 font-semibold tracking-tight">
      <img src="/favicon.svg" alt="" className="size-6" />
      <span className="hidden sm:inline">ShortPulse</span>
    </span>
  )
}

export function Layout() {
  const { user, token, logout } = useAuth()
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const [lastEvent, setLastEvent] = useState<ClickEvent | null>(null)

  const onClick = useCallback(
    (e: ClickEvent) => {
      setLastEvent(e)
      setVersion((v) => v + 1)
      toast('live', `/${e.short_code} 클릭 발생`, [e.title, e.click.device_type, e.click.browser, e.click.referrer_domain].filter(Boolean).join(' · '))
    },
    [toast],
  )
  const status = useLiveAnalytics(token, onClick)

  const navCls = ({ isActive }: { isActive: boolean }) =>
    cn(
      'flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm font-medium transition-colors',
      isActive ? 'bg-white text-zinc-900 shadow-xs ring-1 ring-zinc-200' : 'text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-900',
    )

  return (
    <LiveContext.Provider value={{ status, version, lastEvent }}>
      <div className="min-h-screen md:flex">
        <aside className="hidden w-56 shrink-0 flex-col border-r border-zinc-200 bg-zinc-100/60 p-3 md:flex md:sticky md:top-0 md:h-screen">
          <div className="px-2 py-2"><Logo /></div>
          <nav className="mt-4 space-y-0.5">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink key={to} to={to} end={end} className={navCls}>
                <Icon className="size-4" aria-hidden /> {label}
              </NavLink>
            ))}
            <a href="/docs" target="_blank" rel="noreferrer" className={navCls({ isActive: false })}>
              <BookOpen className="size-4" aria-hidden /> API 문서
            </a>
          </nav>
          <div className="mt-auto rounded-lg border border-zinc-200 bg-white p-3">
            <p className="truncate text-sm font-medium">{user?.name}</p>
            <p className="truncate text-xs text-zinc-500">{user?.email}</p>
            <Button variant="ghost" size="sm" className="-ml-2 mt-2" onClick={logout}>
              <LogOut className="size-3.5" /> 로그아웃
            </Button>
          </div>
        </aside>

        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-zinc-200 bg-white/80 px-4 backdrop-blur md:px-8">
            <div className="md:hidden"><Logo /></div>
            <nav className="flex gap-1 md:hidden">
              {NAV.map(({ to, label, end }) => (
                <NavLink key={to} to={to} end={end} className={({ isActive }) => cn('whitespace-nowrap rounded-md px-2 py-1 text-xs font-medium', isActive ? 'bg-zinc-100 text-zinc-900' : 'text-zinc-500')}>
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="ml-auto flex items-center gap-2">
              <LiveBadge status={status} />
              <Button variant="ghost" size="icon" className="md:hidden" onClick={logout} aria-label="로그아웃">
                <LogOut className="size-4" />
              </Button>
            </div>
          </header>
          <main className="mx-auto max-w-6xl px-4 py-6 md:px-8 md:py-8">
            <Outlet />
          </main>
        </div>
      </div>
    </LiveContext.Provider>
  )
}
