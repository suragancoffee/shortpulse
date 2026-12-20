import { type FormEvent, useEffect, useState } from 'react'
import { ApiError, api } from '../lib/api'
import { isoToLocalInput, localInputToIso } from '../lib/format'
import type { Link } from '../lib/types'
import { validateUrl } from '../lib/validators'
import { Modal } from './Modal'
import { useToast } from './Toast'
import { Button, Field, inputCls } from './ui'

export function LinkEditModal({ link, onClose, onSaved }: { link: Link | null; onClose: () => void; onSaved: (link: Link) => void }) {
  const toast = useToast()
  const [url, setUrl] = useState('')
  const [title, setTitle] = useState('')
  const [expires, setExpires] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!link) return
    setUrl(link.original_url)
    setTitle(link.title ?? '')
    setExpires(isoToLocalInput(link.expires_at))
  }, [link])

  const urlError = url.trim() ? validateUrl(url) : 'URL을 입력해 주세요'

  const save = async (e: FormEvent) => {
    e.preventDefault()
    if (!link || urlError) return
    setSaving(true)
    try {
      const updated = await api.updateLink(link.id, {
        url: url.trim(),
        title: title.trim() || null,
        // Only send an expiry the user actually changed: re-sending an already-past one is rejected (422),
        // which made expired links impossible to edit.
        ...(expires !== isoToLocalInput(link.expires_at) && { expires_at: localInputToIso(expires) ?? null }),
      })
      onSaved(updated)
      toast('success', '링크를 수정했습니다', '리다이렉트 캐시도 즉시 무효화되었습니다')
      onClose()
    } catch (err) {
      toast('error', '수정 실패', err instanceof ApiError ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={link !== null}
      onClose={onClose}
      title="링크 수정"
      description={link ? `/${link.short_code}` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>취소</Button>
          <Button type="submit" form="edit-link-form" loading={saving} disabled={!!urlError}>저장</Button>
        </>
      }
    >
      <form id="edit-link-form" onSubmit={save} className="space-y-3" noValidate>
        <Field label="원본 URL" htmlFor="edit-url" error={urlError}>
          <input id="edit-url" value={url} onChange={(e) => setUrl(e.target.value)} aria-invalid={!!urlError} className={inputCls} />
        </Field>
        <Field label="제목" htmlFor="edit-title">
          <input id="edit-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className={inputCls} />
        </Field>
        <Field label="만료일" htmlFor="edit-expires" hint="비워두면 만료 없음">
          <input id="edit-expires" type="datetime-local" value={expires} onChange={(e) => setExpires(e.target.value)} className={inputCls} />
        </Field>
      </form>
    </Modal>
  )
}
