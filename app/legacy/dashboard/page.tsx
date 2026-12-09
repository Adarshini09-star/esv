import { headers } from 'next/headers'
import { redirect } from 'next/navigation'
import { auth } from '@/lib/auth'
import { IntelligenceDashboard } from '@/components/intelligence-dashboard'

interface PageProps {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}

export const metadata = { title: 'Archive: Phase 0 dashboard (no data source connected) · TerraSense', robots: { index: false } }

/**
 * ARCHIVE (Stage 8): the Phase 0 "operational" dashboard, moved from / to /legacy/dashboard unchanged in function.
 * Not linked from the platform navigation. Operational view. It only ever requests operational data (mode=operational). Until Phase 1 connects a
 * source, the backend answers 503 and the view says so; it never falls back to demo values.
 */
export default async function LegacyDashboard({ searchParams }: PageProps) {
  const params = await searchParams
  if (params?.guest === 'true') redirect('/legacy/demo') // old guest link

  let session: Awaited<ReturnType<typeof auth.api.getSession>> = null
  try {
    session = await auth.api.getSession({ headers: await headers() })
  } catch (error) {
    // Previously a failed check opened the dashboard as a guest. Now it is an error.
    console.error('Session check failed:', error)
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <div role="alert" className="max-w-md rounded-2xl border border-rose-300 bg-white dark:bg-slate-900 p-6 text-sm space-y-2">
          <h1 className="font-bold">Sign-in service unavailable</h1>
          <p className="text-slate-600 dark:text-slate-400">Your session could not be checked, so the operational view is not shown. Try again shortly.</p>
          <a href="/" className="block text-xs font-bold text-slate-900 dark:text-white underline">Open the TerraSense platform</a>
          <p className="text-[11px] text-slate-500">Archive: <a href="/legacy/demo" className="underline">Phase 0 interface study (fictional data)</a></p>
        </div>
      </main>
    )
  }

  if (!session?.user) redirect('/sign-in?next=%2Flegacy%2Fdashboard')
  const { id, name, email, image } = session.user
  return <IntelligenceDashboard user={{ id, name, email, image }} mode="operational" />
}
