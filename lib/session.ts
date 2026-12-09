import { headers } from 'next/headers'
import { NextResponse } from 'next/server'
import { auth } from '@/lib/auth'

/**
 * Returns the signed-in user's id, or a 401 response. There is no guest fallback: any request without a
 * valid session is rejected. A failure to check the session (e.g. database down) returns 503, not access.
 */
export async function requireUserId(): Promise<{ userId: string } | { response: NextResponse }> {
  try {
    const session = await auth.api.getSession({ headers: await headers() })
    const userId = session?.user?.id
    if (!userId) {
      return { response: NextResponse.json({ error: 'Sign in required.' }, { status: 401 }) }
    }
    return { userId }
  } catch (error) {
    console.error('Session check failed:', error)
    return { response: NextResponse.json({ error: 'Could not verify session.' }, { status: 503 }) }
  }
}

export function parseReportId(raw: string): number | null {
  if (!/^\d{1,10}$/.test(raw)) return null
  const id = Number(raw)
  return Number.isSafeInteger(id) && id > 0 ? id : null
}
