'use client'

/**
 * Illustrative river cross-section. The waterline is the selected recorded reading and nothing else: it jumps from one
 * reading to the next (no animated in-between levels), it is dashed for a suspect reading, and there is no water at all
 * when there is no reading. Only the ripples below the surface move, and they carry no information.
 */
export interface SceneFrame { level: number | null; quality: string; label: string }

const TOP = 60                                                  // pixel range that the level scale covers
const BOTTOM = 330

/** Round level marks, shared by the gauge staff and the chart axis. */
export function levelTicks(lo: number, hi: number) {
  const step = [0.1, 0.2, 0.5, 1, 2, 5, 10].find(s => (hi - lo) / s <= 8) ?? (hi - lo) / 4
  const ticks: number[] = []
  for (let k = Math.ceil(lo / step); k * step <= hi; k++) ticks.push(Number((k * step).toFixed(3)))
  return { step, ticks }
}

export function RiverScene({ frame, lo, hi, warning, danger }: { frame: SceneFrame; lo: number; hi: number; warning: number | null; danger: number | null }) {
  const y = (v: number) => BOTTOM - ((v - lo) / Math.max(hi - lo, 0.01)) * (BOTTOM - TOP)
  const wl = frame.level === null ? null : y(frame.level)
  const suspect = frame.quality !== 'good'
  const { step, ticks } = levelTicks(lo, hi)
  const marks = [{ v: danger, t: 'Danger level' }, { v: warning, t: 'Warning level' }].filter((m): m is { v: number; t: string } => m.v !== null && m.v >= lo && m.v <= hi)
  const label = frame.level === null ? `${frame.label}: no reading` : `${frame.label}: river level ${frame.level.toFixed(2)} metres${suspect ? ', suspect reading' : ''}`
  return (
    <svg viewBox="0 0 800 400" className="w-full rounded-xl border border-line" role="img" aria-label={label}
      data-testid="river-scene" data-level={frame.level ?? ''} data-quality={frame.quality}>
      <defs>
        <linearGradient id="rs-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#dfe8e2" /><stop offset="100%" stopColor="#f3efe0" /></linearGradient>
        <linearGradient id="rs-water" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6f9c95" /><stop offset="100%" stopColor="#2f5a56" /></linearGradient>
        <linearGradient id="rs-bank" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#8fa27a" /><stop offset="25%" stopColor="#a58f6c" /><stop offset="100%" stopColor="#7c6a4e" /></linearGradient>
      </defs>
      <rect width="800" height="400" fill="url(#rs-sky)" />
      <path d="M0 150 Q120 70 260 130 T520 110 T800 140 V400 H0Z" fill="#b9c7a8" />
      <path d="M0 180 Q160 120 330 165 T640 150 T800 175 V400 H0Z" fill="#9db08c" />
      {wl !== null && (
        <g data-testid="river-water">
          <rect x="0" y={wl} width="800" height={400 - wl} fill="url(#rs-water)" opacity={suspect ? 0.45 : 0.95} />
          <g className="rs-ripples" stroke="#d6e4cf" strokeWidth="1.5" opacity={suspect ? 0.15 : 0.35} fill="none">
            {[22, 48, 76, 108].filter(o => wl + o < 385).map(o => <path key={o} d={`M290 ${wl + o} q20 -5 40 0 t40 0 M430 ${wl + o + 8} q20 -5 40 0 t40 0`} />)}
          </g>
          <line x1="0" x2="800" y1={wl} y2={wl} stroke="#1d3f3b" strokeWidth="2.5" strokeDasharray={suspect ? '8 6' : undefined} />
        </g>
      )}
      <path d="M0 50 H130 C185 60 200 180 235 290 S290 385 330 400 H0Z" fill="url(#rs-bank)" />
      <path d="M800 50 H670 C615 60 600 180 565 290 S510 385 470 400 H800Z" fill="url(#rs-bank)" />
      <g fill="#526b54">
        {[[40, 50], [82, 50], [716, 50], [760, 50]].map(([x, b]) => <g key={x}><rect x={x - 3} y={b - 12} width="6" height="14" fill="#6b5a41" /><path d={`M${x} ${b - 46} l17 36 h-34Z`} /></g>)}
      </g>
      <g>
        <rect x="391" y={TOP - 12} width="18" height={BOTTOM - TOP + 34} fill="#f6f3ea" stroke="#34483b" />
        {ticks.map(v => (
          <g key={v}><line x1="391" x2="401" y1={y(v)} y2={y(v)} stroke="#34483b" />
            <text x="386" y={y(v) + 4} fontSize="12" textAnchor="end" fill="#26332b" stroke="#f6f3ea" strokeWidth="3" paintOrder="stroke">{v.toFixed(step < 1 ? 1 : 0)}</text></g>
        ))}
        {marks.map(m => (
          <g key={m.t}><line x1="413" x2="575" y1={y(m.v)} y2={y(m.v)} stroke="#26332b" strokeWidth="1.5" strokeDasharray={m.t.startsWith('Danger') ? '2 3' : '7 4'} />
            <text x="420" y={y(m.v) - 5} fontSize="13" fontWeight="600" fill="#26332b" stroke="#f6f3ea" strokeWidth="3" paintOrder="stroke">{m.t} {m.v.toFixed(2)} m</text></g>
        ))}
      </g>
      {wl === null && <text x="400" y="30" textAnchor="middle" fontSize="18" fontWeight="600" fill="#26332b">No reading at this time</text>}
      {wl !== null && suspect && <text x="400" y="30" textAnchor="middle" fontSize="18" fontWeight="600" fill="#26332b">Suspect reading, not confirmed</text>}
    </svg>
  )
}
