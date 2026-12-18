import { type DependencyList, useCallback, useEffect, useRef, useState } from 'react'

export interface QueryState<T> {
  data: T | undefined
  error: string | null
  /** True only until the first result: refetches keep showing the previous data (no skeleton flash). */
  loading: boolean
  refetch: () => void
  setData: React.Dispatch<React.SetStateAction<T | undefined>>
}

/** Minimal fetch-on-deps hook; drops responses from superseded requests to avoid race conditions. */
export function useQuery<T>(fetcher: () => Promise<T>, deps: DependencyList): QueryState<T> {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [nonce, setNonce] = useState(0)
  const latest = useRef(0)

  useEffect(() => {
    const id = ++latest.current
    fetcher()
      .then((d) => {
        if (id !== latest.current) return
        setData(d)
        setError(null)
      })
      .catch((e: unknown) => {
        if (id === latest.current) setError(e instanceof Error ? e.message : String(e))
      })
      .finally(() => {
        if (id === latest.current) setLoading(false)
      })
  }, [...deps, nonce])

  const refetch = useCallback(() => setNonce((n) => n + 1), [])
  return { data, error, loading, refetch, setData }
}
