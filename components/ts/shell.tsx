'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import {
  LayoutDashboard, Waves, CloudRain, MapPin, SlidersHorizontal, BellRing, FileText, BookOpen, Settings,
  PanelLeftClose, PanelLeftOpen, Menu, X, LogOut, LogIn, FlaskConical, RefreshCw, ShieldCheck,
} from 'lucide-react'
import { authClient } from '@/lib/auth-client'
import { useData } from './data'
import { cx } from './ui'
import { LEGACY, alertsLabel, scenariosLabel, type LegacyMode } from './legacy-labels'

export const VIEWS = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'monitoring', label: 'Situation monitoring', icon: Waves },
  { key: 'forecasts', label: 'Scenario views', icon: CloudRain },
  { key: 'stations', label: 'Monitoring stations', icon: MapPin },
  { key: 'scenario', label: 'Scenario simulator', icon: SlidersHorizontal },
  { key: 'alerts', label: 'Alerts', icon: BellRing },
  { key: 'reports', label: 'Reports', icon: FileText },
  { key: 'methodology', label: 'Data sources and methodology', icon: BookOpen },
  { key: 'settings', label: 'Settings', icon: Settings },
] as const
export type ViewKey = (typeof VIEWS)[number]['key']

/** Mode-aware label: the legacy dashboard's alerts and forecast views are relabelled as simulated (Stage 6 Decision 3). */
export function viewLabel(key: ViewKey, mode: LegacyMode): string {
  if (key === 'alerts') return alertsLabel(mode)
  if (key === 'forecasts') return scenariosLabel(mode)
  return VIEWS.find(v => v.key === key)?.label ?? key
}

const COLLAPSE_KEY = 'terrasense-sidebar-collapsed'

function Brand({ collapsed, mode }: { collapsed: boolean; mode: LegacyMode }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="h-9 w-9 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="9" fill="var(--ts-sage)" />
        <path d="M4 22 C 9 15, 13 16, 16 19 S 23 21, 28 14 L28 28 L4 28 Z" fill="var(--ts-forest)" />
        <path d="M4 24.5 C 10 22, 14 25.5, 19 24 S 25 22, 28 23" stroke="var(--ts-card)" strokeWidth="1.8" fill="none" strokeLinecap="round" />
        <rect x="21.5" y="6" width="3" height="12" rx="0.8" fill="var(--ts-card)" />
        <rect x="21.5" y="8" width="1.8" height="1.6" fill="var(--ts-terracotta)" /><rect x="21.5" y="11.5" width="1.8" height="1.6" fill="var(--ts-terracotta)" />
      </svg>
      {!collapsed && (
        <div className="leading-tight">
          <p className="font-display text-[17px] font-bold tracking-tight text-nav-ink">TerraSense</p>
          <p className="text-[11.5px] text-nav-ink/80" data-testid="legacy-brand">{LEGACY.brand[mode]}</p>
        </div>
      )}
    </div>
  )
}

function Connectivity({ collapsed }: { collapsed: boolean }) {
  const { health, mode } = useData()
  const backendOk = health.state === 'ok'
  const rows = [
    { label: 'Analysis backend', ok: backendOk, text: health.state === 'loading' ? 'Checking' : backendOk ? 'Reachable' : 'Unreachable' },
    { label: 'Operational data', ok: backendOk && health.data?.data_modes.operational === 'available', text: backendOk ? (health.data?.data_modes.operational === 'available' ? 'Connected' : 'Not connected') : 'Unknown' },
    ...(mode === 'demo' ? [{ label: 'Demo data', ok: backendOk, text: backendOk ? 'In use' : 'Unavailable' }] : []),
  ]
  if (collapsed) {
    return <span title={rows.map(r => `${r.label}: ${r.text}`).join('\n')} className={cx('mx-auto block h-2.5 w-2.5 rounded-full', backendOk ? 'bg-sage' : 'bg-st-warning')} data-testid="connectivity" />
  }
  return (
    <div className="rounded-xl bg-white/5 p-3 text-[12px]" data-testid="connectivity">
      <p className="mb-1.5 font-semibold text-nav-ink">Data connectivity</p>
      {rows.map(r => (
        <p key={r.label} className="flex items-center justify-between gap-2 py-0.5 text-nav-ink">
          <span className="flex items-center gap-1.5">
            <span className={cx('h-1.5 w-1.5 rounded-full', r.ok ? 'bg-sage' : 'bg-st-warning')} aria-hidden />{r.label}
          </span>
          <span className="text-nav-ink/75">{r.text}</span>
        </p>
      ))}
    </div>
  )
}

export function Shell({ view, setView, children, headerActions }: {
  view: ViewKey; setView: (v: ViewKey) => void; children: React.ReactNode; headerActions?: React.ReactNode
}) {
  const router = useRouter()
  const { user, mode, refresh, alerts } = useData()
  const [collapsed, setCollapsed] = useState(false)
  const [drawer, setDrawer] = useState(false)

  useEffect(() => {
    try { setCollapsed(localStorage.getItem(COLLAPSE_KEY) === '1') } catch { /* ignore */ }
  }, [])
  const toggle = () => setCollapsed(c => {
    try { localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1') } catch { /* ignore */ }
    return !c
  })

  async function signOut() {
    await authClient.signOut()
    router.push('/sign-in')
    router.refresh()
  }

  const alertCount = alerts.state === 'ok' ? alerts.data.alerts.filter(a => a.severity === 'Critical' || a.severity === 'Warning').length : 0

  const nav = (isDrawer: boolean) => (
    <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
      {(isDrawer || !collapsed) && <p className="px-3 pb-1 text-[10.5px] font-semibold uppercase tracking-wide text-nav-ink/60">TerraSense platform</p>}
      <a href="/" title="Return to the TerraSense platform (historical INDOFLOODS records)" data-testid="research-link" data-nav-primary="research"
        className={cx('mb-2 flex w-full items-center gap-3 rounded-xl bg-white/10 px-3 py-2.5 text-left text-[13.5px] font-semibold text-nav-ink hover:bg-white/15', !(isDrawer || !collapsed) && 'justify-center px-0')}>
        <BookOpen size={18} aria-hidden className="shrink-0" />{(isDrawer || !collapsed) && <span className="flex-1 truncate">Back to the TerraSense platform</span>}
      </a>
      {(isDrawer || !collapsed) && <p className="px-3 pb-1 pt-2 text-[10.5px] font-semibold uppercase tracking-wide text-nav-ink/60" data-testid="legacy-nav-heading">{LEGACY.brand[mode]}</p>}
      {VIEWS.map(v => {
        const active = v.key === view
        const showLabel = isDrawer || !collapsed
        return (
          <button
            key={v.key}
            onClick={() => { setView(v.key); setDrawer(false) }}
            aria-current={active ? 'page' : undefined}
            title={showLabel ? undefined : viewLabel(v.key, mode)}
            data-nav={v.key}
            className={cx(
              'group flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[13.5px] font-semibold transition-colors',
              active ? 'bg-nav-active text-olive dark:text-card' : 'text-nav-ink hover:bg-white/8 hover:text-nav-ink',
              !showLabel && 'justify-center px-0',
            )}
          >
            <v.icon size={18} strokeWidth={active ? 2.3 : 1.9} aria-hidden className="shrink-0" />
            {showLabel && <span className="flex-1 truncate">{viewLabel(v.key, mode)}</span>}
            {showLabel && v.key === 'alerts' && alertCount > 0 && (
              <span className={cx('rounded-full px-1.5 text-[11px] tabular-nums', active ? 'bg-olive/15' : 'bg-terracotta/30 text-nav-ink')} aria-label={`${alertCount} simulated warning or critical alerts`}>{alertCount}</span>
            )}
          </button>
        )
      })}
    </nav>
  )

  const account = (isDrawer: boolean) => {
    const showLabel = isDrawer || !collapsed
    return (
      <div className="space-y-2 border-t border-white/10 p-2.5">
        <Connectivity collapsed={!showLabel} />
        {showLabel && <p className="px-3 pt-1 text-[10.5px] font-semibold uppercase tracking-wide text-nav-ink/60" data-testid="legacy-demo-section">{LEGACY.sectionTitle}</p>}
        {mode === 'operational' ? (
          <a href="/legacy/demo" title="Open the archived Phase 0 demo (simulated data)" className={cx('flex items-center gap-2 rounded-xl px-3 py-2 text-[12.5px] font-semibold text-demo-bg hover:bg-white/8', !showLabel && 'justify-center px-0')}>
            <FlaskConical size={16} aria-hidden />{showLabel && 'Open legacy Phase 0 demo (simulated)'}
          </a>
        ) : user ? (
          <a href="/legacy/dashboard" title="Leave demo mode" className={cx('flex items-center gap-2 rounded-xl px-3 py-2 text-[12.5px] font-semibold text-nav-ink hover:bg-white/8', !showLabel && 'justify-center px-0')}>
            <ShieldCheck size={16} aria-hidden />{showLabel && 'Leave legacy demo'}
          </a>
        ) : null}
        {user ? (
          <div className={cx('flex items-center gap-2 rounded-xl px-2 py-1.5', !showLabel && 'justify-center')}>
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sage font-bold text-olive">{user.name?.[0]?.toUpperCase() ?? 'U'}</span>
            {showLabel && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12.5px] font-semibold text-nav-ink">{user.name}</p>
                <p className="truncate text-[11px] text-nav-ink/75">{user.email}</p>
              </div>
            )}
            {showLabel && <button onClick={signOut} title="Sign out" aria-label="Sign out" className="rounded-lg p-1.5 text-nav-ink hover:bg-white/10"><LogOut size={15} /></button>}
          </div>
        ) : (
          <a href="/sign-in" title="Sign in" className={cx('flex items-center justify-center gap-2 rounded-xl bg-sage px-3 py-2 text-[12.5px] font-semibold text-olive', !showLabel && 'px-0')}>
            <LogIn size={15} aria-hidden />{showLabel && 'Sign in to save reports'}
          </a>
        )}
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-page text-ink">
      {/* Desktop sidebar */}
      <aside className={cx('fixed inset-y-0 left-0 z-30 hidden flex-col bg-nav lg:flex transition-[width] duration-200', collapsed ? 'w-[76px]' : 'w-[268px]')} aria-label="Sidebar">
        <div className={cx('flex h-[72px] items-center border-b border-white/10', collapsed ? 'justify-center' : 'justify-between px-4')}>
          <Brand collapsed={collapsed} mode={mode} />
          {!collapsed && (
            <button onClick={toggle} aria-label="Collapse sidebar" title="Collapse sidebar" className="rounded-lg p-1.5 text-nav-ink hover:bg-white/10"><PanelLeftClose size={18} /></button>
          )}
        </div>
        {collapsed && (
          <button onClick={toggle} aria-label="Expand sidebar" title="Expand sidebar" className="mx-auto mt-2 rounded-lg p-1.5 text-nav-ink hover:bg-white/10"><PanelLeftOpen size={18} /></button>
        )}
        {nav(false)}
        {account(false)}
      </aside>

      {/* Mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button className="absolute inset-0 bg-olive/40" aria-label="Close navigation" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-[280px] flex-col bg-nav">
            <div className="flex h-[64px] items-center justify-between border-b border-white/10 px-4">
              <Brand collapsed={false} mode={mode} />
              <button onClick={() => setDrawer(false)} aria-label="Close navigation" className="rounded-lg p-1.5 text-nav-ink hover:bg-white/10"><X size={18} /></button>
            </div>
            {nav(true)}
            {account(true)}
          </aside>
        </div>
      )}

      <div className={cx('flex min-h-screen flex-col transition-[padding] duration-200', collapsed ? 'lg:pl-[76px]' : 'lg:pl-[268px]')}>
        {/* Top bar (mobile brand + actions) */}
        <div className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-line bg-page/95 px-4 backdrop-blur lg:px-8">
          <div className="flex items-center gap-2">
            <button onClick={() => setDrawer(true)} aria-label="Open navigation" className="rounded-lg border border-line p-1.5 text-ink-2 lg:hidden"><Menu size={18} /></button>
            <span className="font-display text-[15px] font-semibold text-ink">{viewLabel(view, mode)}</span>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={refresh} aria-label="Reload data" title="Reload data" className="rounded-lg border border-line p-1.5 text-ink-2 hover:bg-card"><RefreshCw size={16} /></button>
            {headerActions}
          </div>
        </div>
        {mode === 'demo' && (
          <div role="note" data-testid="demo-banner" className="flex flex-wrap items-start gap-3 border-b-2 border-demo-ink/40 bg-demo-bg px-4 py-3.5 text-[13.5px] leading-6 text-demo-ink lg:px-8">
            <FlaskConical size={18} className="mt-1 shrink-0" aria-hidden />
            <p className="min-w-0 flex-1" data-testid="legacy-disclaimer"><strong className="text-[14.5px]">{LEGACY.disclaimerTitle}</strong> {LEGACY.disclaimer}</p>
            <a href="/" className="shrink-0 rounded-xl border border-demo-ink/50 px-3 py-1.5 text-[12.5px] font-semibold hover:bg-white/30">{LEGACY.researchCta}</a>
          </div>
        )}
        <main className="mx-auto w-full max-w-[1320px] flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  )
}

export function PageHeader({ title, description, aside }: { title: string; description?: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="font-display text-[28px] font-semibold leading-8 text-ink">{title}</h1>
        {description && <p className="mt-1.5 max-w-[72ch] text-[14px] leading-6 text-ink-2">{description}</p>}
      </div>
      {aside && <div className="flex flex-wrap items-center gap-2">{aside}</div>}
    </div>
  )
}
