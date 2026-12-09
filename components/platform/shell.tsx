'use client'

/**
 * Platform shell for every judge-facing page: brand, primary navigation, account control, theme switch, skip link and a
 * footer that keeps the scientific qualification visible. The archived Phase 0 interface is NOT linked here; it is
 * reachable only from the About page's labelled archive section.
 */
import { useEffect, useState } from 'react'
import { Landmark, LogIn, LogOut, Moon, Sun } from 'lucide-react'
import { authClient } from '@/lib/auth-client'
import { PRODUCT_NAME, PRODUCT_TAGLINE } from '@/lib/brand'

export type NavKey = 'overview' | 'stations' | 'analytics' | 'model' | 'predict' | 'forecast' | 'replay' | 'reports' | 'about' | 'assistant' | 'auth'

export const NAV: Array<{ key: Exclude<NavKey, 'auth'>; href: string; label: string }> = [
  { key: 'overview', href: '/overview', label: 'Overview' },
  { key: 'stations', href: '/stations', label: 'Stations' },
  { key: 'analytics', href: '/analytics', label: 'Analytics' },
  { key: 'replay', href: '/replay', label: 'Flood replay' },
  { key: 'model', href: '/model', label: 'Model insights' },
  { key: 'predict', href: '/predict', label: 'Historical event estimator (V2)' },
  { key: 'forecast', href: '/forecast', label: 'Flood forecasting research' },
  { key: 'reports', href: '/reports', label: 'Reports' },
  { key: 'about', href: '/about', label: 'About & sources' },
  { key: 'assistant', href: '/assistant', label: 'AI Assistant' },
]

export { PRODUCT_NAME, PRODUCT_TAGLINE } from '@/lib/brand'

export const focusRing = 'focus-visible:rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink'

function ThemeSwitch() {
  const [dark, setDark] = useState<boolean | null>(null)
  useEffect(() => { setDark(document.documentElement.classList.contains('dark')) }, [])
  if (dark === null) return <span className="h-8 w-8" aria-hidden />
  const toggle = () => {
    const next = !dark
    document.documentElement.classList.toggle('dark', next)
    try { localStorage.setItem('terrasense-theme', next ? 'dark' : 'light') } catch { /* storage unavailable */ }
    setDark(next)
  }
  return (
    <button type="button" onClick={toggle} aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'} data-testid="theme-switch"
      className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line-strong text-ink-2 hover:text-ink ${focusRing}`}>
      {dark ? <Sun size={15} aria-hidden /> : <Moon size={15} aria-hidden />}
    </button>
  )
}

function Account() {
  const { data, isPending } = authClient.useSession()
  const [here, setHere] = useState('/')
  useEffect(() => { setHere(window.location.pathname + window.location.search) }, [])
  if (isPending) return <span className="h-8 w-20" aria-hidden />
  if (!data?.user) {
    return (
      <a href={`/sign-in?next=${encodeURIComponent(here)}`} data-testid="account-sign-in"
        className={`inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[13px] font-semibold text-ink hover:bg-card-2 ${focusRing}`}>
        <LogIn size={14} aria-hidden />Sign in
      </a>
    )
  }
  return (
    <span className="inline-flex items-center gap-2" data-testid="account-signed-in">
      <span className="hidden max-w-[12rem] truncate text-[13px] text-ink-2 sm:inline" title={data.user.email}>{data.user.name || data.user.email}</span>
      <button type="button" data-testid="account-sign-out"
        onClick={async () => { await authClient.signOut(); window.location.assign('/') }}
        className={`inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[13px] font-semibold text-ink hover:bg-card-2 ${focusRing}`}>
        <LogOut size={14} aria-hidden />Sign out
      </button>
    </span>
  )
}

export function PlatformShell({ current, children, wide = true }: { current: NavKey; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className="flex min-h-screen flex-col bg-page">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-card focus:px-3 focus:py-2 focus:text-ink focus:shadow">
        Skip to content
      </a>
      <header className="border-b border-line bg-card print:hidden" data-testid="platform-header">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-6 gap-y-2 px-5 pt-3">
          <a href="/" className={`flex items-center gap-3 ${focusRing}`} data-testid="brand">
            <Landmark size={22} className="text-ink" aria-hidden />
            <span>
              <span className="block font-display text-[18px] font-bold leading-tight text-ink">{PRODUCT_NAME}</span>
              <span className="block text-[12px] leading-tight text-ink-2">{PRODUCT_TAGLINE}</span>
            </span>
          </a>
          <div className="ml-auto flex items-center gap-2">
            <ThemeSwitch />
            <Account />
          </div>
        </div>
        <nav aria-label="Primary" className="mx-auto max-w-[1400px] overflow-x-auto px-3">
          <ul className="flex min-w-max gap-1 pb-0 pt-2">
            {NAV.map(n => (
              <li key={n.key}>
                <a href={n.href} data-nav={n.key} aria-current={current === n.key ? 'page' : undefined}
                  className={`inline-block border-b-2 px-2.5 pb-2 pt-1 text-[13.5px] font-semibold ${current === n.key ? 'border-ink text-ink' : 'border-transparent text-ink-2 hover:text-ink'} ${focusRing}`}>
                  {n.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex={-1} className={`mx-auto w-full flex-1 space-y-5 px-5 py-5 outline-none ${wide ? 'max-w-[1400px]' : 'max-w-[960px]'}`}>
        {children}
      </main>
      <footer className="border-t border-line bg-card print:hidden" data-testid="platform-footer">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-baseline justify-between gap-2 px-5 py-4 text-[12.5px] text-ink-2">
          <p>{PRODUCT_NAME}: historical INDOFLOODS records (1965–2020) and experimental estimates for past events. Not an operational flood-warning system: no live flood monitoring, alerts or operational forecasts. Station weather is shown from Open-Meteo.</p>
          <a href="/about" className={`underline underline-offset-2 hover:text-ink ${focusRing}`}>Sources, data versions and limitations</a>
        </div>
      </footer>
    </div>
  )
}


