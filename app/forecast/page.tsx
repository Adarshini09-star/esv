import { ForecastView } from '@/components/platform/forecast-view'

export const metadata = { title: 'Flood Forecasting Research · TerraSense' }

/** Readiness interface for the future occurrence and river-level models. No model is trained; no prediction is shown. */
export default function ForecastPage() {
  return <ForecastView />
}
