// Mirrors the backend rules for instant feedback; the backend remains the source of truth.
export const RESERVED_ALIASES = new Set(['api', 'docs', 'redoc', 'health', 'r', 'auth', 'openapi.json', 'static', 'admin'])
const ALIAS_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{2,31}$/
const PRIVATE_V4 = /^(10\.|127\.|0\.|169\.254\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/

/** Returns an error message, or null when valid. Empty input is "not yet valid" without a message. */
export function validateUrl(raw: string): string | null {
  const value = raw.trim()
  if (!value) return null
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return 'http:// 또는 https://로 시작하는 올바른 URL을 입력해 주세요'
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return 'http, https URL만 허용됩니다'
  if (url.username || url.password) return '인증 정보가 포함된 URL은 허용되지 않습니다'
  const host = url.hostname.toLowerCase()
  if (host === 'localhost' || host.endsWith('.localhost') || host.endsWith('.local') || host.endsWith('.internal'))
    return '로컬/내부 호스트는 허용되지 않습니다'
  if (host.startsWith('[') || PRIVATE_V4.test(host)) return '사설·루프백 IP 주소는 허용되지 않습니다'
  if (!host.includes('.')) return '도메인 형식이 올바르지 않습니다'
  return null
}

export function validateAlias(raw: string): string | null {
  const alias = raw.trim()
  if (!alias) return null
  if (RESERVED_ALIASES.has(alias.toLowerCase())) return `'${alias}'은(는) 예약어라 사용할 수 없습니다`
  if (!ALIAS_RE.test(alias)) return '영문·숫자·-·_ 3~32자, 첫 글자는 영문/숫자'
  return null
}
