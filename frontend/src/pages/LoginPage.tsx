import { type FormEvent, useState } from 'react'
import { Activity, Gauge, Radio, ShieldCheck, Zap } from 'lucide-react'
import { Logo } from '../components/Layout'
import { useToast } from '../components/Toast'
import { Button, Field, Segmented, inputCls } from '../components/ui'
import { DEMO_CREDENTIALS, useAuth } from '../hooks/useAuth'
import { ApiError } from '../lib/api'

type Mode = 'login' | 'register'
const FEATURES = [
  { icon: Zap, title: 'LRU 캐시 리다이렉트', text: 'TTL 기반 Thread-safe 캐시로 DB 조회 없이 즉시 302' },
  { icon: Radio, title: 'SSE 실시간 분석', text: '클릭 순간 대시보드 KPI·차트가 새로고침 없이 갱신' },
  { icon: ShieldCheck, title: '보안 기본기', text: 'SSRF 차단 · Sliding Window Rate Limit · IP 해시 저장' },
  { icon: Gauge, title: '비동기 로그 수집', text: 'BackgroundTasks로 응답 후 기록해 리다이렉트 지연 최소화' },
]

export function LoginPage() {
  const { login, register } = useAuth()
  const toast = useToast()
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState<'form' | 'demo' | null>(null)

  const run = async (kind: 'form' | 'demo', action: () => Promise<void>) => {
    setPending(kind)
    setError(null)
    try {
      await action()
      toast('success', kind === 'demo' ? '데모 계정으로 로그인했습니다' : '환영합니다!')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '요청에 실패했습니다')
      setPending(null)
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run('form', () => (mode === 'login' ? login(email, password) : register(email, password, name)))
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="relative hidden overflow-hidden bg-zinc-950 p-12 text-white lg:flex lg:flex-col">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(91,91,214,0.35),transparent_45%),radial-gradient(circle_at_80%_80%,rgba(37,125,224,0.25),transparent_40%)]" aria-hidden />
        <div className="relative [&_img]:invert"><Logo /></div>
        <div className="relative mt-auto max-w-md">
          <p className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-2.5 py-1 text-xs text-zinc-300">
            <Activity className="size-3.5" /> 단축 URL & 실시간 트래픽 분석
          </p>
          <h1 className="mt-4 text-4xl font-semibold leading-tight tracking-tight">짧게 줄이고,<br />흐름을 실시간으로.</h1>
          <ul className="mt-10 grid gap-5">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/5"><Icon className="size-4" /></span>
                <div>
                  <p className="text-sm font-medium">{title}</p>
                  <p className="text-sm text-zinc-400">{text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Logo /></div>
          <h2 className="text-2xl font-semibold tracking-tight">{mode === 'login' ? '다시 오신 것을 환영합니다' : '계정 만들기'}</h2>
          <p className="mt-1 text-sm text-zinc-500">포트폴리오 심사 중이라면 데모 계정으로 바로 둘러보세요.</p>

          <Button
            variant="brand"
            className="mt-6 h-11 w-full"
            loading={pending === 'demo'}
            disabled={pending !== null}
            onClick={() => void run('demo', () => login(DEMO_CREDENTIALS.email, DEMO_CREDENTIALS.password))}
          >
            <Zap className="size-4" /> 데모 계정으로 1초 체험
          </Button>

          <div className="my-6 flex items-center gap-3 text-xs text-zinc-400">
            <span className="h-px flex-1 bg-zinc-200" /> 또는 <span className="h-px flex-1 bg-zinc-200" />
          </div>

          <Segmented
            label="인증 방식"
            value={mode}
            onChange={(m) => { setMode(m); setError(null) }}
            options={[{ value: 'login', label: '로그인' }, { value: 'register', label: '회원가입' }]}
          />
          <form onSubmit={submit} className="mt-4 space-y-3">
            {mode === 'register' && (
              <Field label="이름" htmlFor="name">
                <input id="name" required value={name} onChange={(e) => setName(e.target.value)} className={inputCls} autoComplete="name" />
              </Field>
            )}
            <Field label="이메일" htmlFor="email">
              <input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} autoComplete="email" />
            </Field>
            <Field label="비밀번호" htmlFor="password" hint={mode === 'register' ? '8자 이상' : undefined}>
              <input
                id="password"
                type="password"
                required
                minLength={mode === 'register' ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={inputCls}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              />
            </Field>
            {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
            <Button type="submit" variant="secondary" className="w-full" loading={pending === 'form'} disabled={pending !== null}>
              {mode === 'login' ? '로그인' : '가입하고 시작하기'}
            </Button>
          </form>
        </div>
      </section>
    </div>
  )
}
