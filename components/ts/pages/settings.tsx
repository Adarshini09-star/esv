'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { authClient } from '@/lib/auth-client'
import { useData, DEFAULT_STATION_STORAGE_KEY } from '../data'
import { Panel, PanelHead, Segmented, Button, cx, inputCls } from '../ui'
import { PageHeader } from '../shell'

const THEME_KEY = 'terrasense-theme'

export function SettingsPage() {
  const router = useRouter()
  const { user, stations, mode, health } = useData()
  const [theme, setTheme] = useState<'light' | 'dark'>('light')
  const [defaultStation, setDefaultStation] = useState('')
  const [saved, setSaved] = useState('')

  useEffect(() => {
    setTheme(document.documentElement.classList.contains('dark') ? 'dark' : 'light')
    try { setDefaultStation(localStorage.getItem(DEFAULT_STATION_STORAGE_KEY) ?? '') } catch { /* ignore */ }
  }, [])

  const applyTheme = (t: 'light' | 'dark') => {
    setTheme(t)
    document.documentElement.classList.toggle('dark', t === 'dark')
    try { localStorage.setItem(THEME_KEY, t) } catch { /* ignore */ }
  }
  const saveDefault = (id: string) => {
    setDefaultStation(id)
    try {
      if (id) localStorage.setItem(DEFAULT_STATION_STORAGE_KEY, id); else localStorage.removeItem(DEFAULT_STATION_STORAGE_KEY)
      setSaved('Saved on this browser.')
    } catch { setSaved('This browser does not allow saving settings.') }
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Settings" description="Preferences are stored in this browser only." />
      <Panel className="p-5 sm:p-6">
        <PanelHead as="h3" title="Appearance" />
        <Segmented<'light' | 'dark'> className="mt-3" label="Theme" value={theme} onChange={applyTheme} options={[{ value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }]} />
      </Panel>
      <Panel className="p-5 sm:p-6">
        <PanelHead as="h3" title="Default station" description="The station selected when you open TerraSense." />
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <select value={defaultStation} onChange={e => saveDefault(e.target.value)} className={cx(inputCls, 'w-auto pr-8')} data-testid="default-station" disabled={stations.state !== 'ok'}>
            <option value="">First station in the list</option>
            {stations.state === 'ok' && stations.data.items.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          {saved && <span className="text-[12.5px] text-ink-2" role="status">{saved}</span>}
        </div>
      </Panel>
      <Panel className="p-5 sm:p-6">
        <PanelHead as="h3" title="Data mode" />
        <p className="mt-2 text-[13.5px] text-ink-2">
          You are in {mode === 'demo' ? 'demo mode: fictional sites with hardcoded values.' : 'the operational view: only operational sources are shown.'}
          {' '}Operational data source: {health.state === 'ok' ? (health.data.data_modes.operational === 'available' ? 'connected' : 'not connected') : 'unknown'}.
        </p>
        <a href={mode === 'demo' ? '/legacy/dashboard' : '/legacy/demo'} className="mt-3 inline-flex h-9 items-center rounded-xl border border-line-strong px-3 text-[13px] font-semibold text-ink hover:bg-card-2">
          {mode === 'demo' ? 'Go to the legacy Phase 0 dashboard' : 'Open legacy Phase 0 demo (simulated)'}
        </a>
      </Panel>
      <Panel className="p-5 sm:p-6">
        <PanelHead as="h3" title="Account" />
        {user ? (
          <div className="mt-2 flex flex-wrap items-center justify-between gap-3 text-[13.5px]">
            <p className="text-ink">{user.name} <span className="text-ink-2">({user.email})</span></p>
            <Button size="sm" onClick={async () => { await authClient.signOut(); router.push('/sign-in'); router.refresh() }}>Sign out</Button>
          </div>
        ) : <p className="mt-2 text-[13.5px] text-ink-2">Not signed in. <a href="/sign-in" className="font-semibold text-forest underline">Sign in</a> to save reports and acknowledge alerts.</p>}
      </Panel>
    </div>
  )
}
