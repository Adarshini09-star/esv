import { NextResponse } from 'next/server'
import { and, eq } from 'drizzle-orm'
import { db } from '@/lib/db'
import { researchReports } from '@/lib/db/schema'
import { parseReportId, requireUserId } from '@/lib/session'
import { sameOrigin } from '@/lib/research-server'

// A report that exists but belongs to someone else gets the same 404 as a missing one (ids cannot be probed).

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const who = await requireUserId()
  if ('response' in who) return who.response
  const id = parseReportId((await params).id)
  if (id === null) return NextResponse.json({ error: 'Invalid report ID.' }, { status: 400 })
  try {
    const [row] = await db.select().from(researchReports).where(and(eq(researchReports.id, id), eq(researchReports.userId, who.userId)))
    if (!row) return NextResponse.json({ error: 'Report not found.' }, { status: 404 })
    const { userId: _owner, snapshotJson, dataVersionsJson, ...rest } = row
    return NextResponse.json({ report: { ...rest, snapshot: JSON.parse(snapshotJson), dataVersions: JSON.parse(dataVersionsJson) } })
  } catch (error) {
    console.error('Failed to get research report:', error)
    return NextResponse.json({ error: 'Failed to retrieve report.' }, { status: 500 })
  }
}

export async function DELETE(request: Request, { params }: { params: Promise<{ id: string }> }) {
  if (!sameOrigin(request)) return NextResponse.json({ error: 'Cross-site request refused.' }, { status: 403 })
  const who = await requireUserId()
  if ('response' in who) return who.response
  const id = parseReportId((await params).id)
  if (id === null) return NextResponse.json({ error: 'Invalid report ID.' }, { status: 400 })
  try {
    const [deleted] = await db.delete(researchReports)
      .where(and(eq(researchReports.id, id), eq(researchReports.userId, who.userId)))
      .returning({ id: researchReports.id })
    if (!deleted) return NextResponse.json({ error: 'Report not found.' }, { status: 404 })
    return NextResponse.json({ success: true, deletedId: deleted.id })
  } catch (error) {
    console.error('Failed to delete research report:', error)
    return NextResponse.json({ error: 'Failed to delete report.' }, { status: 500 })
  }
}
