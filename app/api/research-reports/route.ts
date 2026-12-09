import { NextResponse } from 'next/server'
import { desc, eq } from 'drizzle-orm'
import { db } from '@/lib/db'
import { researchReports } from '@/lib/db/schema'
import { requireUserId } from '@/lib/session'
import { dataVersions, EVENT_RE, fetchResearch, GAUGE_RE, sameOrigin } from '@/lib/research-server'

const MAX_SNAPSHOT = 500_000

function asText(v: unknown, max: number): string | null {
  if (typeof v !== 'string') return null
  const t = v.trim()
  return t.length > 0 && t.length <= max ? t : null
}

// GET /api/research-reports: the caller's own research reports (list view without the snapshot body). 401 without a session.
export async function GET() {
  const who = await requireUserId()
  if ('response' in who) return who.response
  try {
    const rows = await db
      .select({ id: researchReports.id, kind: researchReports.kind, targetId: researchReports.targetId, title: researchReports.title,
                note: researchReports.note, dataVersionsJson: researchReports.dataVersionsJson, createdAt: researchReports.createdAt })
      .from(researchReports).where(eq(researchReports.userId, who.userId)).orderBy(desc(researchReports.createdAt))
    return NextResponse.json({ reports: rows })
  } catch (error) {
    console.error('Failed to list research reports:', error)
    return NextResponse.json({ error: 'Failed to load reports.' }, { status: 500 })
  }
}

// POST /api/research-reports { kind: 'station' | 'event', targetId, title?, note? }
// The owner comes from the session; the snapshot is fetched by the server from the research API (never from the body).
export async function POST(request: Request) {
  if (!sameOrigin(request)) return NextResponse.json({ error: 'Cross-site request refused.' }, { status: 403 })
  const who = await requireUserId()
  if ('response' in who) return who.response

  let body: Record<string, unknown>
  try { body = await request.json() } catch { return NextResponse.json({ error: 'Body must be JSON.' }, { status: 400 }) }
  if (!body || typeof body !== 'object' || Array.isArray(body)) return NextResponse.json({ error: 'Body must be a JSON object.' }, { status: 400 })

  const kind = body.kind
  const targetId = typeof body.targetId === 'string' ? body.targetId.trim() : ''
  if (kind !== 'station' && kind !== 'event') return NextResponse.json({ error: "kind must be 'station' or 'event'." }, { status: 400 })
  if (!(kind === 'station' ? GAUGE_RE : EVENT_RE).test(targetId)) {
    return NextResponse.json({ error: kind === 'station' ? 'targetId must be a numeric gauge id.' : "targetId must be an event id like '739-75'." }, { status: 400 })
  }
  if (body.title !== undefined && body.title !== null && body.title !== '' && asText(body.title, 300) === null) return NextResponse.json({ error: 'title must be at most 300 characters.' }, { status: 400 })
  if (body.note !== undefined && body.note !== null && body.note !== '' && asText(body.note, 2000) === null) return NextResponse.json({ error: 'note must be at most 2000 characters.' }, { status: 400 })

  const [snap, meta] = await Promise.all([fetchResearch(`${kind === 'station' ? 'stations' : 'events'}/${targetId}`), fetchResearch('meta')])
  if (!snap.ok) return NextResponse.json({ error: snap.message }, { status: snap.status })
  if (!meta.ok) return NextResponse.json({ error: meta.message }, { status: meta.status })
  const snapshotJson = JSON.stringify(snap.data)
  if (snapshotJson.length > MAX_SNAPSHOT) return NextResponse.json({ error: 'Snapshot too large.' }, { status: 413 })

  const name = kind === 'station' ? `${snap.data.station?.station_name ?? 'Station'} (gauge ${targetId})` : `event ${targetId} at ${snap.data.station_name ?? 'station'}`
  const title = asText(body.title, 300) ?? (kind === 'station' ? `Station report: ${name}` : `Event report: ${name}`)
  try {
    const [row] = await db.insert(researchReports).values({
      userId: who.userId, kind, targetId, title, note: asText(body.note, 2000),
      snapshotJson, dataVersionsJson: JSON.stringify(dataVersions(meta.data)),
    }).returning({ id: researchReports.id, kind: researchReports.kind, targetId: researchReports.targetId, title: researchReports.title, createdAt: researchReports.createdAt })
    return NextResponse.json({ report: row }, { status: 201 })
  } catch (error) {
    console.error('Failed to save research report:', error)
    return NextResponse.json({ error: 'Failed to save report.' }, { status: 500 })
  }
}
