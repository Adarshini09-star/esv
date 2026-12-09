'use client'

/**
 * Station locations plotted by latitude and longitude (equirectangular, no basemap). A political basemap is deliberately
 * not drawn: published boundary datasets do not all follow the official Survey of India depiction, and the stations' own
 * coordinates are all this view needs. Markers encode station TYPE by shape and tone (never severity or probability).
 * The station list beside or below the map is the keyboard- and screen-reader-accessible equivalent.
 */
import { useMemo, useState } from 'react'

export type MapStation = { gauge_id: string; station_name: string; state: string | null; river?: string | null; station_type: string; latitude: number | null; longitude: number | null }

const TYPE_LABEL: Record<string, string> = { river: 'River', reservoir: 'Reservoir', barrage: 'Barrage / weir', unknown: 'Unconfirmed type' }
const LAT: [number, number] = [7, 29]
const LON: [number, number] = [68, 95]
const W = 620
const H = Math.round(W * ((LAT[1] - LAT[0]) / ((LON[1] - LON[0]) * Math.cos((21 * Math.PI) / 180))))

const px = (lon: number) => ((lon - LON[0]) / (LON[1] - LON[0])) * W
const py = (lat: number) => ((LAT[1] - lat) / (LAT[1] - LAT[0])) * H

function Marker({ type, x, y, active }: { type: string; x: number; y: number; active: boolean }) {
  const r = active ? 7 : 4.5
  const common = { stroke: 'var(--ts-card)', strokeWidth: 1.5 }
  if (type === 'reservoir') return <rect x={x - r} y={y - r} width={r * 2} height={r * 2} fill="var(--ts-olive)" {...common} />
  if (type === 'barrage') return <path d={`M ${x} ${y - r - 1} L ${x + r + 1} ${y} L ${x} ${y + r + 1} L ${x - r - 1} ${y} Z`} fill="var(--ts-ink)" {...common} />
  if (type === 'unknown') return <circle cx={x} cy={y} r={r} fill="var(--ts-card)" stroke="var(--ts-ink-2)" strokeWidth={1.6} />
  return <circle cx={x} cy={y} r={r} fill="var(--ts-forest)" {...common} />
}

export function MapLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[12.5px] text-ink-2" aria-label="Map legend">
      {(['river', 'reservoir', 'barrage', 'unknown'] as const).map(t => (
        <li key={t} className="flex items-center gap-1.5">
          <svg width="14" height="14" aria-hidden><Marker type={t} x={7} y={7} active={false} /></svg>{TYPE_LABEL[t]}
        </li>
      ))}
    </ul>
  )
}

export function StationMap({ stations, selected, onSelect, height }: { stations: MapStation[]; selected?: string | null; onSelect?: (gauge: string) => void; height?: number }) {
  const [hover, setHover] = useState<MapStation | null>(null)
  const pts = useMemo(() => stations.filter(s => s.latitude !== null && s.longitude !== null), [stations])
  const missing = stations.length - pts.length
  const ordered = useMemo(() => [...pts].sort((a, b) => (a.gauge_id === selected ? 1 : 0) - (b.gauge_id === selected ? 1 : 0)), [pts, selected])
  return (
    <figure className="w-full" data-testid="station-map">
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={height ? { height } : undefined} role="img"
          aria-label={`Map of ${pts.length} gauging stations by latitude and longitude. Use the station list for the same stations.`}>
          <rect x={0} y={0} width={W} height={H} fill="var(--ts-card-2)" rx={12} />
          {[10, 15, 20, 25].map(l => (
            <g key={`lat${l}`}>
              <line x1={0} x2={W} y1={py(l)} y2={py(l)} stroke="var(--ts-line)" strokeDasharray="2 5" />
              <text x={6} y={py(l) - 3} fontSize={10.5} fill="var(--ts-ink-2)">{l}°N</text>
            </g>
          ))}
          {[70, 75, 80, 85, 90].map(l => (
            <g key={`lon${l}`}>
              <line y1={0} y2={H} x1={px(l)} x2={px(l)} stroke="var(--ts-line)" strokeDasharray="2 5" />
              <text x={px(l) + 3} y={H - 6} fontSize={10.5} fill="var(--ts-ink-2)">{l}°E</text>
            </g>
          ))}
          {ordered.map(s => (
            <g key={s.gauge_id} data-map-station={s.gauge_id}
              onMouseEnter={() => setHover(s)} onMouseLeave={() => setHover(h => (h?.gauge_id === s.gauge_id ? null : h))}
              onClick={onSelect ? () => onSelect(s.gauge_id) : undefined} style={onSelect ? { cursor: 'pointer' } : undefined}>
              <circle cx={px(s.longitude!)} cy={py(s.latitude!)} r={6.5} fill="transparent" />
              <Marker type={s.station_type} x={px(s.longitude!)} y={py(s.latitude!)} active={s.gauge_id === selected} />
              <title>{`${s.station_name} (gauge ${s.gauge_id}) · ${s.state ?? ''} · ${TYPE_LABEL[s.station_type] ?? s.station_type}`}</title>
            </g>
          ))}
        </svg>
        {hover && (
          <div className="pointer-events-none absolute left-3 top-3 max-w-[18rem] rounded-xl border border-line-strong bg-card px-3 py-2 text-[12.5px] text-ink shadow" aria-hidden>
            <p className="font-semibold">{hover.station_name}</p>
            <p className="text-ink-2">{hover.river ? `${hover.river} · ` : ''}{hover.state} · gauge {hover.gauge_id}</p>
            <p className="text-ink-2">{TYPE_LABEL[hover.station_type]}</p>
          </div>
        )}
      </div>
      <figcaption className="mt-2 space-y-1">
        <MapLegend />
        <p className="text-[12px] text-ink-2">Plotted from each gauge&apos;s latitude and longitude (INDOFLOODS metadata); no basemap or boundaries are drawn.{missing > 0 ? ` ${missing} station(s) without coordinates are not plotted.` : ''}</p>
      </figcaption>
    </figure>
  )
}
