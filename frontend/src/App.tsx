import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { Layout } from './components/Layout'
import { ToastProvider } from './components/Toast'
import { AuthProvider, useAuth } from './hooks/useAuth'
import { LoginPage } from './pages/LoginPage'

// Route-level code splitting: the login screen loads without Recharts.
const DashboardPage = lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })))
const LinksPage = lazy(() => import('./pages/LinksPage').then((m) => ({ default: m.LinksPage })))
const LinkDetailPage = lazy(() => import('./pages/LinkDetailPage').then((m) => ({ default: m.LinkDetailPage })))

function Spinner() {
  return (
    <div className="grid min-h-[50vh] place-items-center" aria-busy="true">
      <Loader2 className="size-6 animate-spin text-zinc-400" aria-label="불러오는 중" />
    </div>
  )
}

function AppRoutes() {
  const { user, restoring } = useAuth()
  if (restoring) return <Spinner />
  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<LoginPage />} />
      </Routes>
    )
  }
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Suspense fallback={<Spinner />}><DashboardPage /></Suspense>} />
        <Route path="links" element={<Suspense fallback={<Spinner />}><LinksPage /></Suspense>} />
        <Route path="links/:id" element={<Suspense fallback={<Spinner />}><LinkDetailPage /></Suspense>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

export function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}
