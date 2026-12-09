'use client'

/** "Save to my reports" for a station or event page. Signed-out visitors get a sign-in link that returns them here. */
import { useEffect, useState } from 'react'
import { BookmarkPlus, Check } from 'lucide-react'
import { authClient } from '@/lib/auth-client'
import { reportsApi, ReportKind } from '@/lib/research-reports'
import { focusRing } from './shell'

export function SaveReport({ kind, targetId }: { kind: ReportKind; targetId: string }) {
  const { data, isPending } = authClient.useSession()
  const [state, setState] = useState<{ s: 'idle' | 'saving' | 'saved' | 'error'; msg?: string; id?: number }>({ s: 'idle' })
  const [here, setHere] = useState('/stations')
  useEffect(() => { setHere(window.location.pathname + window.location.search); setState({ s: 'idle' }) }, [kind, targetId])
  const btn = `inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-2.5 text-[12.5px] font-semibold text-ink hover:bg-card-2 disabled:opacity-60 ${focusRing}`
  if (isPending) return null
  if (!data?.user) {
    return <a href={`/sign-in?next=${encodeURIComponent(here)}`} className={btn} data-testid={`save-${kind}-signin`}><BookmarkPlus size={14} aria-hidden />Sign in to save</a>
  }
  if (state.s === 'saved') {
    return (
      <span className="inline-flex items-center gap-2 text-[12.5px] text-ink" role="status" data-testid={`save-${kind}-done`}>
        <Check size={14} aria-hidden />Saved. <a href={`/reports/${state.id}`} className={`underline underline-offset-2 ${focusRing}`}>Open report</a>
      </span>
    )
  }
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <button type="button" className={btn} disabled={state.s === 'saving'} data-testid={`save-${kind}`}
        onClick={async () => {
          setState({ s: 'saving' })
          const r = await reportsApi.create(kind, targetId)
          setState(r.ok ? { s: 'saved', id: r.data.report.id } : { s: 'error', msg: r.message })
        }}>
        <BookmarkPlus size={14} aria-hidden />{state.s === 'saving' ? 'Saving…' : kind === 'station' ? 'Save station report' : 'Save event report'}
      </button>
      {state.s === 'error' && <span role="alert" className="text-[12.5px] text-ink">{state.msg}</span>}
    </span>
  )
}
