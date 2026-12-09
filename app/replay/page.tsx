import { ReplayView } from '@/components/platform/replay-view'

export const metadata = { title: 'Flood event replay · TerraSense' }

/** One recorded flood, replayed reading by reading. Recorded values only: nothing is interpolated or simulated. */
export default function ReplayPage() {
  return <ReplayView />
}
