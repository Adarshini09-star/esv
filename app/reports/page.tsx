import { ReportsListView } from '@/components/platform/reports-view'

export const metadata = { title: 'Reports · TerraSense' }

/** The signed-in user's saved research reports. Signed-out visitors see how to sign in; the rest of the platform is public. */
export default function ReportsPage() {
  return <ReportsListView />
}
