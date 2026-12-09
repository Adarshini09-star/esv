import { headers } from 'next/headers'
import { auth } from '@/lib/auth'
import { IntelligenceDashboard } from '@/components/intelligence-dashboard'

export const metadata = { title: 'Archive: Phase 0 interface study (fictional data) · TerraSense', robots: { index: false } }

/**
 * ARCHIVE (Stage 8): the Phase 0 demo, moved from /demo to /legacy/demo unchanged in function. Not linked from the
 * platform navigation; reachable from the labelled archive section on /about and /legacy.
 * Demo mode: fictional sites with hardcoded, labelled values. Open to everyone. Signed-in users can save
 * reports, which are stored with dataMode "demo".
 */
export default async function DemoPage() {
  let user = null
  try {
    const session = await auth.api.getSession({ headers: await headers() })
    if (session?.user) {
      const { id, name, email, image } = session.user
      user = { id, name, email, image }
    }
  } catch {
    // Demo works without a session; saving reports needs one.
  }
  return <IntelligenceDashboard user={user} mode="demo" />
}
