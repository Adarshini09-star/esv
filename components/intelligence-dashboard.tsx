'use client'

/**
 * TerraSense dashboard entry. Wraps the pages in the shared data provider and the app shell.
 * The current view lives in the URL (?view=...) so links, reloads and the browser's back button work.
 */
import { useCallback, useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import type { DataMode } from '@/lib/api'
import { DataProvider, useData, UserSession } from './ts/data'
import { Shell, VIEWS, ViewKey } from './ts/shell'
import { Button } from './ts/ui'
import { OverviewPage } from './ts/pages/overview'
import { MonitoringPage } from './ts/pages/monitoring'
import { ForecastsPage } from './ts/pages/forecasts'
import { StationsPage } from './ts/pages/stations'
import { ScenarioPage } from './ts/pages/scenario'
import { AlertsPage } from './ts/pages/alerts'
import { ReportsPage, SaveReportDialog } from './ts/pages/reports'
import { MethodologyPage } from './ts/pages/methodology'
import { SettingsPage } from './ts/pages/settings'

const isView = (v: string | null): v is ViewKey => !!v && VIEWS.some(x => x.key === v)

function readView(): ViewKey {
  if (typeof window === 'undefined') return 'overview'
  const v = new URLSearchParams(window.location.search).get('view')
  return isView(v) ? v : 'overview'
}

function Dashboard() {
  const { user, risk } = useData()
  const [view, setViewState] = useState<ViewKey>('overview')
  const [saveOpen, setSaveOpen] = useState(false)

  useEffect(() => {
    setViewState(readView())
    const onPop = () => setViewState(readView())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const setView = useCallback((v: ViewKey) => {
    setViewState(v)
    const url = new URL(window.location.href)
    if (v === 'overview') url.searchParams.delete('view'); else url.searchParams.set('view', v)
    window.history.pushState(null, '', url)
    window.scrollTo({ top: 0 })
  }, [])

  const canSave = Boolean(user) && risk.state === 'ok'
  const headerActions = (
    <Button size="sm" variant="primary" onClick={() => setSaveOpen(true)} disabled={!canSave}
      title={!user ? 'Sign in to save reports' : risk.state !== 'ok' ? 'No assessment to save' : 'Save a situation report'}
      data-testid="save-report">
      <Plus size={14} aria-hidden /><span className="hidden sm:inline">Save report</span>
    </Button>
  )

  return (
    <Shell view={view} setView={setView} headerActions={headerActions}>
      {view === 'overview' && <OverviewPage go={setView} />}
      {view === 'monitoring' && <MonitoringPage />}
      {view === 'forecasts' && <ForecastsPage />}
      {view === 'stations' && <StationsPage go={setView} />}
      {view === 'scenario' && <ScenarioPage />}
      {view === 'alerts' && <AlertsPage />}
      {view === 'reports' && <ReportsPage onNew={() => setSaveOpen(true)} />}
      {view === 'methodology' && <MethodologyPage />}
      {view === 'settings' && <SettingsPage />}
      <SaveReportDialog open={saveOpen && canSave} onClose={() => setSaveOpen(false)} />
    </Shell>
  )
}

export function IntelligenceDashboard({ user, mode }: { user: UserSession | null; mode: DataMode }) {
  return (
    <DataProvider mode={mode} user={user}>
      <Dashboard />
    </DataProvider>
  )
}
