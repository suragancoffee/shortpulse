import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from 'react'
import { AlertCircle, CheckCircle2, MousePointerClick, X } from 'lucide-react'
import { cn } from './ui'

type ToastKind = 'success' | 'error' | 'live'
interface Toast {
  id: number
  kind: ToastKind
  title: string
  description?: string
}
type Notify = (kind: ToastKind, title: string, description?: string) => void

const ToastContext = createContext<Notify | null>(null)
const ICONS = { success: CheckCircle2, error: AlertCircle, live: MousePointerClick }
const ICON_CLS = { success: 'text-emerald-600', error: 'text-red-600', live: 'text-brand-500' }
const MAX_TOASTS = 4

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const seq = useRef(0)

  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const notify = useCallback<Notify>(
    (kind, title, description) => {
      const id = ++seq.current
      setToasts((t) => [...t.slice(-(MAX_TOASTS - 1)), { id, kind, title, description }])
      setTimeout(() => dismiss(id), kind === 'error' ? 6000 : 3500)
    },
    [dismiss],
  )
  const value = useMemo(() => notify, [notify])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:inset-x-auto sm:right-4 sm:items-end">
        {toasts.map((t) => {
          const Icon = ICONS[t.kind]
          return (
            <div
              key={t.id}
              role={t.kind === 'error' ? 'alert' : 'status'}
              className="pointer-events-auto flex w-full max-w-sm animate-toast-in items-start gap-3 rounded-xl border border-zinc-200 bg-white p-3.5 shadow-lg"
            >
              <Icon className={cn('mt-0.5 size-4 shrink-0', ICON_CLS[t.kind])} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-zinc-900">{t.title}</p>
                {t.description && <p className="mt-0.5 truncate text-xs text-zinc-500">{t.description}</p>}
              </div>
              <button type="button" onClick={() => dismiss(t.id)} className="text-zinc-400 hover:text-zinc-700" aria-label="알림 닫기">
                <X className="size-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): Notify {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}
