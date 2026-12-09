import { NextResponse } from 'next/server'
import { and, desc, eq } from 'drizzle-orm'
import { db } from '@/lib/db'
import { alertAcknowledgements } from '@/lib/db/schema'
import { requireUserId } from '@/lib/session'

/**
 * Alert acknowledgements for the signed-in user.
 * Acknowledging records that this user has seen the alert. It does not notify anyone or dispatch anything.
 * An alert can only be acknowledged if the backend currently reports it, so arbitrary ids are refused.
 */
const FASTAPI_URL = process.env.FASTAPI_URL || 'http://127.0.0.1:8000'
const MODES = ['demo', 'operational'] as const
const ALERT_ID = /^[a-z0-9-]{1,64}:[A-Z0-9-]{1,64}$/

function asMode(v: unknown): (typeof MODES)[number] | null {
  return typeof v === 'string' && (MODES as readonly string[]).includes(v) ? (v as (typeof MODES)[number]) : null
}

// GET /api/acknowledgements?mode=demo — the caller's own acknowledgements, newest first.
export async function GET(request: Request) {
  const who = await requireUserId()
  if ('response' in who) return who.response
  const mode = asMode(new URL(request.url).searchParams.get('mode'))
  if (!mode) return NextResponse.json({ error: "mode must be 'demo' or 'operational'." }, { status: 400 })
  try {
    const rows = await db.select().from(alertAcknowledgements)
      .where(and(eq(alertAcknowledgements.userId, who.userId), eq(alertAcknowledgements.dataMode, mode)))
      .orderBy(desc(alertAcknowledgements.createdAt))
    return NextResponse.json({ acknowledgements: rows })
  } catch (error) {
    console.error('Failed to load acknowledgements:', error)
    return NextResponse.json({ error: 'Acknowledgements could not be loaded.' }, { status: 500 })
  }
}

// POST /api/acknowledgements { alertId, dataMode, note? }
export async function POST(request: Request) {
  const who = await requireUserId()
  if ('response' in who) return who.response

  let body: Record<string, unknown>
  try { body = await request.json() } catch { return NextResponse.json({ error: 'Body must be JSON.' }, { status: 400 }) }

  const mode = asMode(body.dataMode)
  const alertId = typeof body.alertId === 'string' ? body.alertId : ''
  const note = typeof body.note === 'string' ? body.note.trim().slice(0, 1000) || null : null
  if (!mode) return NextResponse.json({ error: "dataMode must be 'demo' or 'operational'." }, { status: 400 })
  if (!ALERT_ID.test(alertId)) return NextResponse.json({ error: 'Invalid alert id.' }, { status: 400 })

  // Confirm the alert exists right now, and take station and rule from the backend, not from the client.
  let alert: { id: string; station_id: string; rule_id: string } | undefined
  try {
    const res = await fetch(`${FASTAPI_URL}/alerts?mode=${mode}`, { cache: 'no-store', signal: AbortSignal.timeout(10_000) })
    if (!res.ok) {
      return NextResponse.json({ error: mode === 'operational' ? 'No operational alerts are available.' : 'Alerts could not be checked.' }, { status: res.status === 503 ? 409 : 502 })
    }
    alert = ((await res.json()).alerts as Array<{ id: string; station_id: string; rule_id: string }>).find(a => a.id === alertId)
  } catch {
    return NextResponse.json({ error: 'The analysis backend could not be reached, so the alert could not be checked.' }, { status: 503 })
  }
  if (!alert) return NextResponse.json({ error: 'This alert is not active.' }, { status: 404 })

  try {
    const inserted = await db.insert(alertAcknowledgements)
      .values({ userId: who.userId, alertId: alert.id, stationId: alert.station_id, ruleId: alert.rule_id, dataMode: mode, note })
      .onConflictDoNothing()
      .returning()
    if (inserted.length) return NextResponse.json({ acknowledgement: inserted[0], created: true }, { status: 201 })
    const [existing] = await db.select().from(alertAcknowledgements).where(and(
      eq(alertAcknowledgements.userId, who.userId), eq(alertAcknowledgements.alertId, alert.id), eq(alertAcknowledgements.dataMode, mode)))
    return NextResponse.json({ acknowledgement: existing, created: false }, { status: 200 })
  } catch (error) {
    console.error('Failed to save acknowledgement:', error)
    return NextResponse.json({ error: 'Acknowledgement could not be saved.' }, { status: 500 })
  }
}
