import { ReportDetailView } from '@/components/platform/reports-view'

export const metadata = { title: 'Report · TerraSense' }

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  return <ReportDetailView id={id} />
}
