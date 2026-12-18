import { type FormEvent, useState } from 'react'
import { ArrowRight, ChevronDown, ExternalLink, Link2, QrCode, Sparkles } from 'lucide-react'
import { ApiError, api } from '../lib/api'
import { localInputToIso } from '../lib/format'
import type { Link } from '../lib/types'
import { validateAlias, validateUrl } from '../lib/validators'
import { CopyButton } from './CopyButton'
import { QrModal } from './QrModal'
import { useToast } from './Toast'
import { Button, Card, Field, cn, inputCls } from './ui'

export function LinkComposer({ onCreated }: { onCreated?: (link: Link) => void }) {
  const toast = useToast()
  const [url, setUrl] = useState('')
  const [alias, setAlias] = useState('')
  const [title, setTitle] = useState('')
  const [expires, setExpires] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const [created, setCreated] = useState<Link | null>(null)
  const [qrOpen, setQrOpen] = useState(false)

  const urlError = validateUrl(url)
  const aliasError = validateAlias(alias)
  const canSubmit = url.trim() !== '' && !urlError && !aliasError && !submitting

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!canSubmit) return
    setSubmitting(true)
    setServerError(null)
    try {
      const link = await api.createLink({
        url: url.trim(),
        alias: alias.trim() || undefined,
        title: title.trim() || undefined,
        expires_at: localInputToIso(expires),
      })
      setCreated(link)
      setUrl('')
      setAlias('')
      setTitle('')
      setExpires('')
      toast('success', '단축 URL이 생성되었습니다', link.short_url)
      onCreated?.(link)
    } catch (err) {
      const message = err instanceof ApiError ? err.message : '단축 URL 생성에 실패했습니다'
      setServerError(message)
      toast('error', '생성 실패', message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card className="p-5">
      <form onSubmit={submit} noValidate className="space-y-3">
        <div className="flex items-center gap-2">
          <Sparkles className="size-4 text-brand-500" aria-hidden />
          <h2 className="text-sm font-semibold">새 단축 URL</h2>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Link2 className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
            <input
              aria-label="원본 URL"
              type="url"
              placeholder="https://example.com/very/long/url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              aria-invalid={!!urlError}
              aria-describedby={urlError ? 'composer-url-error' : undefined}
              className={cn(inputCls, 'h-10 pl-9')}
            />
          </div>
          <Button type="submit" disabled={!canSubmit} loading={submitting} className="h-10 sm:w-auto">
            단축하기 <ArrowRight className="size-4" />
          </Button>
        </div>
        {urlError && <p id="composer-url-error" className="text-xs text-red-600">{urlError}</p>}

        <button
          type="button"
          onClick={() => setAdvanced((v) => !v)}
          aria-expanded={advanced}
          className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-800"
        >
          <ChevronDown className={cn('size-3.5 transition-transform', advanced && 'rotate-180')} />
          고급 설정 (별칭 · 제목 · 만료일)
        </button>
        {advanced && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="커스텀 별칭" htmlFor="composer-alias" error={aliasError} hint="비워두면 7자리 Base62 코드 자동 생성">
              <input id="composer-alias" value={alias} onChange={(e) => setAlias(e.target.value)} placeholder="my-link" aria-invalid={!!aliasError} className={inputCls} />
            </Field>
            <Field label="제목" htmlFor="composer-title">
              <input id="composer-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="캠페인 이름 등" className={inputCls} />
            </Field>
            <Field label="만료일" htmlFor="composer-expires" hint="만료 후 접근 시 410 Gone">
              <input id="composer-expires" type="datetime-local" value={expires} onChange={(e) => setExpires(e.target.value)} className={inputCls} />
            </Field>
          </div>
        )}
        {serverError && <p role="alert" className="text-xs text-red-600">{serverError}</p>}
      </form>

      {created && (
        <div className="mt-4 flex flex-col gap-3 rounded-lg border border-brand-500/20 bg-brand-50 p-3 sm:flex-row sm:items-center">
          <div className="min-w-0 flex-1">
            <a href={created.short_url} target="_blank" rel="noreferrer" className="font-mono text-sm font-medium text-brand-600 hover:underline">
              {created.short_url.replace(/^https?:\/\//, '')}
            </a>
            <p className="truncate text-xs text-zinc-500">→ {created.original_url}</p>
          </div>
          <div className="flex gap-2">
            <CopyButton text={created.short_url} />
            <Button variant="secondary" size="sm" onClick={() => setQrOpen(true)}>
              <QrCode className="size-3.5" /> QR
            </Button>
            <Button variant="secondary" size="sm" onClick={() => window.open(created.short_url, '_blank', 'noopener')}>
              <ExternalLink className="size-3.5" /> 테스트
            </Button>
          </div>
          <QrModal url={created.short_url} code={created.short_code} open={qrOpen} onClose={() => setQrOpen(false)} />
        </div>
      )}
    </Card>
  )
}
