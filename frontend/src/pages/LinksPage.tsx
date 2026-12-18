import { useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { BarChart3, CalendarClock, ExternalLink, Link2, Pencil, QrCode, Search, Trash2 } from 'lucide-react'
import { CopyButton } from '../components/CopyButton'
import { LinkComposer } from '../components/LinkComposer'
import { LinkEditModal } from '../components/LinkEditModal'
import { ConfirmModal } from '../components/Modal'
import { QrModal } from '../components/QrModal'
import { useToast } from '../components/Toast'
import { Button, Card, EmptyState, ErrorBanner, Segmented, Skeleton, StatusBadge, cn, inputCls } from '../components/ui'
import { useDebounce } from '../hooks/useDebounce'
import { useLive } from '../hooks/useLive'
import { useQuery } from '../hooks/useQuery'
import { ApiError, api } from '../lib/api'
import { formatDateTime, formatNumber, timeAgo } from '../lib/format'
import type { Link, SortKey, StatusFilter } from '../lib/types'

const STATUS_OPTIONS = [
  { value: 'all', label: '전체' },
  { value: 'active', label: '활성' },
  { value: 'inactive', label: '비활성' },
  { value: 'expired', label: '만료' },
] as const satisfies readonly { value: StatusFilter; label: string }[]

const SORT_OPTIONS = [
  { value: 'recent', label: '최신순' },
  { value: 'clicks', label: '클릭순' },
] as const satisfies readonly { value: SortKey; label: string }[]

export function LinksPage() {
  const toast = useToast()
  const { version } = useLive()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<StatusFilter>('all')
  const [sort, setSort] = useState<SortKey>('recent')
  const q = useDebounce(search.trim(), 300)
  const links = useQuery(() => api.listLinks({ q, status, sort }), [q, status, sort, version])
  const [pending, setPending] = useState<ReadonlySet<number>>(new Set())
  const [editing, setEditing] = useState<Link | null>(null)
  const [deleting, setDeleting] = useState<Link | null>(null)
  const [deleteLoading, setDeleteLoading] = useState(false)
  const [qrLink, setQrLink] = useState<Link | null>(null)

  const replace = (link: Link) => links.setData((prev) => prev?.map((l) => (l.id === link.id ? link : l)))

  /** Optimistic UI: flip the switch immediately, reconcile with the server response, roll back on failure. */
  const toggle = async (link: Link) => {
    if (pending.has(link.id)) return
    const nextActive = !link.is_active
    replace({ ...link, is_active: nextActive, status: nextActive ? 'active' : 'inactive' })
    setPending((s) => new Set(s).add(link.id))
    try {
      replace(await api.updateLink(link.id, { is_active: nextActive }))
      toast('success', nextActive ? '링크를 활성화했습니다' : '링크를 비활성화했습니다', `/${link.short_code}`)
    } catch (e) {
      replace(link)
      toast('error', '상태 변경 실패 — 원래 상태로 되돌렸습니다', e instanceof ApiError ? e.message : undefined)
    } finally {
      setPending((s) => {
        const n = new Set(s)
        n.delete(link.id)
        return n
      })
    }
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteLoading(true)
    try {
      await api.deleteLink(deleting.id)
      links.setData((prev) => prev?.filter((l) => l.id !== deleting.id))
      toast('success', '링크를 삭제했습니다', `/${deleting.short_code}`)
      setDeleting(null)
    } catch (e) {
      toast('error', '삭제 실패', e instanceof ApiError ? e.message : undefined)
    } finally {
      setDeleteLoading(false)
    }
  }

  const filtered = q !== '' || status !== 'all'

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">링크 관리</h1>
        <p className="text-sm text-zinc-500">단축 URL을 만들고, 상태를 관리하고, 성과를 추적하세요.</p>
      </div>

      <LinkComposer onCreated={() => links.refetch()} />

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
          <input
            type="search"
            aria-label="링크 검색"
            placeholder="제목, URL, 코드 검색"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={cn(inputCls, 'pl-9')}
          />
        </div>
        <div className="flex gap-2">
          <Segmented label="상태 필터" value={status} onChange={setStatus} options={STATUS_OPTIONS} />
          <Segmented label="정렬" value={sort} onChange={setSort} options={SORT_OPTIONS} />
        </div>
      </div>

      {links.error && <ErrorBanner message={links.error} onRetry={links.refetch} />}

      <Card className="overflow-hidden">
        {links.loading && !links.data ? (
          <ul className="divide-y divide-zinc-100">
            {Array.from({ length: 4 }, (_, i) => (
              <li key={i} className="flex items-center gap-4 p-4">
                <Skeleton className="size-9 rounded-lg" />
                <div className="flex-1 space-y-2"><Skeleton className="h-4 w-1/3" /><Skeleton className="h-3 w-1/2" /></div>
              </li>
            ))}
          </ul>
        ) : links.data?.length === 0 ? (
          <EmptyState
            icon={filtered ? Search : Link2}
            title={filtered ? '조건에 맞는 링크가 없습니다' : '아직 만든 링크가 없습니다'}
            description={filtered ? '검색어나 필터를 바꿔 보세요.' : '위 입력창에 URL을 붙여넣고 첫 단축 URL을 만들어 보세요.'}
            action={filtered ? <Button variant="secondary" size="sm" onClick={() => { setSearch(''); setStatus('all') }}>필터 초기화</Button> : undefined}
          />
        ) : (
          <ul className="divide-y divide-zinc-100">
            {links.data?.map((link) => (
              <LinkRow
                key={link.id}
                link={link}
                pending={pending.has(link.id)}
                onToggle={() => void toggle(link)}
                onEdit={() => setEditing(link)}
                onDelete={() => setDeleting(link)}
                onQr={() => setQrLink(link)}
              />
            ))}
          </ul>
        )}
      </Card>

      <LinkEditModal link={editing} onClose={() => setEditing(null)} onSaved={replace} />
      <ConfirmModal
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => void confirmDelete()}
        loading={deleteLoading}
        title="링크를 삭제할까요?"
        description={`/${deleting?.short_code ?? ''} 링크와 모든 클릭 기록이 영구 삭제됩니다. 이 작업은 되돌릴 수 없습니다.`}
        confirmLabel="삭제"
      />
      {qrLink && <QrModal open url={qrLink.short_url} code={qrLink.short_code} onClose={() => setQrLink(null)} />}
    </div>
  )
}

function LinkRow({ link, pending, onToggle, onEdit, onDelete, onQr }: {
  link: Link
  pending: boolean
  onToggle: () => void
  onEdit: () => void
  onDelete: () => void
  onQr: () => void
}) {
  const expired = link.status === 'expired'
  return (
    <li className="flex flex-col gap-3 p-4 transition-colors hover:bg-zinc-50/60 lg:flex-row lg:items-center" data-testid={`link-${link.short_code}`}>
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <div className="grid size-9 shrink-0 place-items-center rounded-lg border border-zinc-200 bg-zinc-50">
          <Link2 className="size-4 text-zinc-500" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <RouterLink to={`/links/${link.id}`} className="font-mono text-sm font-semibold text-zinc-900 hover:text-brand-600">
              /{link.short_code}
            </RouterLink>
            <StatusBadge status={link.status} />
            {link.title && <span className="truncate text-sm text-zinc-600">{link.title}</span>}
          </div>
          <p className="mt-0.5 truncate text-xs text-zinc-500" title={link.original_url}>→ {link.original_url}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-zinc-400">
            <span title={formatDateTime(link.created_at)}>{timeAgo(link.created_at)} 생성</span>
            {link.expires_at && (
              <span className="inline-flex items-center gap-1"><CalendarClock className="size-3" />{formatDateTime(link.expires_at)} 만료</span>
            )}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1 sm:gap-2 sm:pl-12 lg:pl-0">
        <RouterLink to={`/links/${link.id}`} className="mr-1 inline-flex items-center gap-1 rounded-md bg-zinc-100 px-2 py-1 text-xs font-medium tabular-nums text-zinc-700 hover:bg-zinc-200">
          <BarChart3 className="size-3.5" /> {formatNumber(link.click_count)} 클릭
        </RouterLink>
        <CopyButton text={link.short_url} />
        <Button variant="ghost" size="icon" onClick={onQr} aria-label="QR 코드" title="QR 코드"><QrCode className="size-4" /></Button>
        <Button variant="ghost" size="icon" onClick={() => window.open(link.short_url, '_blank', 'noopener')} aria-label="새 탭에서 리다이렉트 테스트" title="새 탭에서 리다이렉트 테스트">
          <ExternalLink className="size-4" />
        </Button>
        <Button variant="ghost" size="icon" onClick={onEdit} aria-label="수정" title="수정"><Pencil className="size-4" /></Button>
        <Button variant="ghost" size="icon" onClick={onDelete} aria-label="삭제" title="삭제" className="hover:text-red-600"><Trash2 className="size-4" /></Button>
        <Switch checked={link.is_active} onChange={onToggle} disabled={pending || expired} label={`/${link.short_code} 활성화`} />
      </div>
    </li>
  )
}

function Switch({ checked, onChange, disabled, label }: { checked: boolean; onChange: () => void; disabled?: boolean; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={onChange}
      className={cn(
        'relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 disabled:cursor-not-allowed disabled:opacity-50',
        checked ? 'bg-emerald-500' : 'bg-zinc-300',
      )}
    >
      <span className={cn('inline-block size-4 rounded-full bg-white shadow transition-transform', checked ? 'translate-x-4.5' : 'translate-x-0.5')} />
    </button>
  )
}
