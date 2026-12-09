import { PredictView } from '@/components/platform/predict-view'

export const metadata = { title: 'Historical event estimator (V2, experimental) · TerraSense' }

/** V2 regression: estimated exceedance above the warning level (m) for recorded events or manual scenarios. Not live data. */
export default function PredictPage() {
  return <PredictView />
}
