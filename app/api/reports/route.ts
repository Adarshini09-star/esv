import { NextResponse } from 'next/server'
import { db } from '@/lib/db'
import { savedReports } from '@/lib/db/schema'
import { requireUserId } from '@/lib/session'
import { eq, desc, and, ilike } from 'drizzle-orm'

const DATA_MODES = ['demo', 'operational'] as const
const MAX_TEXT = 5000
const MAX_JSON = 100_000

function asText(v: unknown, max = MAX_TEXT): string | null {
  if (typeof v !== 'string') return null
  const t = v.trim()
  return t.length > 0 && t.length <= max ? t : null
}

function asJsonText(v: unknown): string | null {
  if (v === undefined || v === null) return null
  const s = typeof v === 'string' ? v : JSON.stringify(v)
  if (s.length > MAX_JSON) return null
  try { JSON.parse(s) } catch { return null }
  return s
}

// GET /api/reports — the caller's own reports only. 401 without a session.
export async function GET(request: Request) {
  const who = await requireUserId()
  if ('response' in who) return who.response

  try {
    const { searchParams } = new URL(request.url)
    const locationParam = searchParams.get('location')?.trim()
    const conditions = [eq(savedReports.userId, who.userId)]
    if (locationParam && locationParam.toLowerCase() !== 'all') {
      // Escape LIKE wildcards so the filter is a plain substring match.
      conditions.push(ilike(savedReports.location, `%${locationParam.replace(/[\\%_]/g, '\\$&')}%`))
    }
    const reports = await db.select().from(savedReports).where(and(...conditions)).orderBy(desc(savedReports.createdAt))
    return NextResponse.json({ reports })
  } catch (error) {
    console.error('Failed to fetch reports:', error)
    return NextResponse.json({ error: 'Failed to load reports.' }, { status: 500 })
  }
}

// POST /api/reports — creates a report owned by the caller. The owner always comes from the session,
// never from the request body.
export async function POST(request: Request) {
  const who = await requireUserId()
  if ('response' in who) return who.response

  let body: Record<string, unknown>
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ error: 'Body must be JSON.' }, { status: 400 })
  }

  const title = asText(body.title, 300)
  const location = asText(body.location, 300)
  const summary = asText(body.summary)
  const dataMode = body.dataMode
  if (!title || !location || !summary) {
    return NextResponse.json({ error: 'Missing or invalid required fields (title, location, summary).' }, { status: 400 })
  }
  if (typeof dataMode !== 'string' || !(DATA_MODES as readonly string[]).includes(dataMode)) {
    return NextResponse.json({ error: "dataMode must be 'demo' or 'operational'." }, { status: 400 })
  }
  const riskScore = Number(body.riskScore)

  try {
    const [newReport] = await db
      .insert(savedReports)
      .values({
        userId: who.userId,
        title,
        location,
        summary,
        category: asText(body.category, 100) ?? 'Multi-Hazard',
        riskLevel: asText(body.riskLevel, 50) ?? 'Unknown',
        riskScore: Number.isFinite(riskScore) ? Math.max(0, Math.min(100, Math.round(riskScore))) : 0,
        decision: asText(body.decision, 1000) ?? '',
        recommendation: asText(body.recommendation, 1000) ?? '',
        metricsJson: asJsonText(body.metricsJson),
        parametersJson: asJsonText(body.parametersJson),
        inputsJson: asJsonText(body.inputsJson),
        modelVersion: asText(body.modelVersion, 200),
        dataMode,
      })
      .returning()
    return NextResponse.json({ report: newReport }, { status: 201 })
  } catch (error) {
    console.error('Failed to create report:', error)
    return NextResponse.json({ error: 'Failed to save report.' }, { status: 500 })
  }
}
