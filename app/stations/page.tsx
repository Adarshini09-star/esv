import { ResearchView } from '@/components/research/research-view'

export const metadata = { title: 'Station explorer · TerraSense' }

/** Station explorer (public). ?station=<gauge>&event=<event id> select a station and event; /research redirects here. */
export default function StationsPage() {
  return <ResearchView />
}
