import { useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { Download } from 'lucide-react'
import { Modal } from './Modal'
import { Button, Skeleton } from './ui'

export function QrModal({ url, code, open, onClose }: { url: string; code: string; open: boolean; onClose: () => void }) {
  const [dataUrl, setDataUrl] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    QRCode.toDataURL(url, { width: 512, margin: 2, errorCorrectionLevel: 'M', color: { dark: '#18181b', light: '#ffffff' } })
      .then((d) => !cancelled && setDataUrl(d))
      .catch(() => !cancelled && setDataUrl(null))
    return () => {
      cancelled = true
    }
  }, [url, open])

  const download = () => {
    if (!dataUrl) return
    const a = document.createElement('a')
    a.href = dataUrl
    a.download = `shortpulse-${code}.png`
    a.click()
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="QR 코드"
      description={url}
      footer={
        <Button disabled={!dataUrl} onClick={download}>
          <Download className="size-4" /> PNG 다운로드
        </Button>
      }
    >
      <div className="mx-auto aspect-square w-60 overflow-hidden rounded-xl border border-zinc-200 bg-white p-2">
        {dataUrl ? <img src={dataUrl} alt={`${url} QR 코드`} className="size-full" /> : <Skeleton className="size-full" />}
      </div>
    </Modal>
  )
}
