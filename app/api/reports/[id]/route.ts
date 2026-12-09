import { NextResponse } from 'next/server'
import { db } from '@/lib/db'
import { savedReports } from '@/lib/db/schema'
import { parseReportId, requireUserId } from '@/lib/session'
import { and, eq } from 'drizzle-orm'

// A report that exists but belongs to someone else gets the same 404 as a missing one, so ids of other
// users' reports cannot be probed.

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const who = await requireUserId()
  if ('response' in who) return who.response

  const reportId = parseReportId((await params).id)
  if (reportId === null) return NextResponse.json({ error: 'Invalid report ID.' }, { status: 400 })

  try {
    const [report] = await db
      .select()
      .from(savedReports)
      .where(and(eq(savedReports.id, reportId), eq(savedReports.userId, who.userId)))
    if (!report) return NextResponse.json({ error: 'Report not found.' }, { status: 404 })
    return NextResponse.json({ report })
  } catch (error) {
    console.error('Failed to get report:', error)
    return NextResponse.json({ error: 'Failed to retrieve report.' }, { status: 500 })
  }
}

export async function DELETE(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const who = await requireUserId()
  if ('response' in who) return who.response

  const reportId = parseReportId((await params).id)
  if (reportId === null) return NextResponse.json({ error: 'Invalid report ID.' }, { status: 400 })

  try {
    const [deleted] = await db
      .delete(savedReports)
      .where(and(eq(savedReports.id, reportId), eq(savedReports.userId, who.userId)))
      .returning({ id: savedReports.id })
    if (!deleted) return NextResponse.json({ error: 'Report not found.' }, { status: 404 })
    return NextResponse.json({ success: true, deletedId: deleted.id })
  } catch (error) {
    console.error('Failed to delete report:', error)
    return NextResponse.json({ error: 'Failed to delete report.' }, { status: 500 })
  }
}
