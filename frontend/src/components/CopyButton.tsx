import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { Button } from './ui'

export function CopyButton({ text, label = '복사' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      window.prompt('복사할 URL', text) // clipboard API blocked (e.g. non-secure origin)
    }
  }
  return (
    <Button variant="secondary" size="sm" onClick={copy} aria-label={`${text} 복사`}>
      {copied ? <Check className="size-3.5 text-emerald-600" /> : <Copy className="size-3.5" />}
      <span className="hidden sm:inline">{copied ? '복사됨' : label}</span>
    </Button>
  )
}
