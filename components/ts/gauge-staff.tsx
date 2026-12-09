'use client'

/**
 * Gauge staff: the marked board fixed at a river bank, drawn to scale. Water fills to the current stage;
 * the station's warning and danger levels are marked across the board. In the simulator a dashed second
 * level shows the scenario stage. Values come only from props (the backend's gauge block).
 */
import { useId } from 'react'

interface Props {
  stage: number | null
  warning: number | null
  danger: number | null
  scenarioStage?: number | null
  height?: number
  title: string
}

export function GaugeStaff({ stage, warning, danger, scenarioStage, height = 300, title }: Props) {
  const clip = useId()
  const top = Math.ceil(Math.max(danger ?? 0, stage ?? 0, scenarioStage ?? 0) + 1)
  const bottom = Math.max(0, Math.floor(Math.min(stage ?? top, scenarioStage ?? top, warning ?? top) - 2.5))
  const padT = 14, padB = 18
  const H = height
  const boardX = 34, boardW = 46
  const y = (m: number) => padT + (H - padT - padB) * (1 - (m - bottom) / (top - bottom))

  const ticks: number[] = []
  for (let m = bottom; m <= top + 1e-9; m = Math.round((m + 0.1) * 10) / 10) ticks.push(m)

  const level = (value: number | null, label: string, cls: string, dashed = false) =>
    value === null ? null : (
      <g key={label}>
        <line x1={boardX - 6} x2={boardX + boardW + 8} y1={y(value)} y2={y(value)} className={cls} strokeWidth={dashed ? 2 : 2.5} strokeDasharray={dashed ? '5 4' : undefined} />
        <text x={boardX + boardW + 12} y={y(value) + 4} className="fill-ink text-[12px] font-semibold">{label}</text>
      </g>
    )

  const desc = stage === null
    ? `${title}: no current reading.`
    : `${title}: stage ${stage} m${warning !== null ? `, warning level ${warning} m` : ''}${danger !== null ? `, danger level ${danger} m` : ''}${scenarioStage != null ? `, scenario stage ${scenarioStage} m` : ''}.`

  return (
    <svg viewBox={`0 0 210 ${H}`} width="100%" height={H} role="img" aria-label={desc} className="max-w-[230px] overflow-visible">
      <defs>
        <clipPath id={clip}><rect x={boardX} y={padT} width={boardW} height={H - padT - padB} rx={3} /></clipPath>
      </defs>
      {/* post */}
      <rect x={boardX + boardW / 2 - 3} y={padT - 8} width={6} height={H - padT + 2} className="fill-line-strong" rx={2} />
      {/* board */}
      <rect x={boardX} y={padT} width={boardW} height={H - padT - padB} rx={3} className="fill-card stroke-line-strong" strokeWidth={1} />
      <g clipPath={`url(#${clip})`}>
        {/* E-pattern: a filled block every other 10 cm on alternating sides, as painted on real staff gauges */}
        {ticks.slice(0, -1).map((m, i) => {
          const whole = Math.floor(m + 1e-9)
          const tenth = Math.round((m - whole) * 10)
          if (tenth % 2 === 1) return null
          const left = whole % 2 === 0
          return <rect key={m} x={left ? boardX : boardX + boardW * 0.45} y={y(m + 0.1)} width={boardW * 0.55} height={y(m) - y(m + 0.1) - 0.6} className={whole % 2 === 0 ? 'fill-olive' : 'fill-terracotta'} opacity={0.85} />
        })}
        {/* water */}
        {stage !== null && (
          <rect className="staff-water fill-sage" opacity={0.55} x={boardX} y={y(stage)} width={boardW} height={Math.max(0, H - padB - y(stage))} />
        )}
      </g>
      {/* metre numbers */}
      {ticks.filter(m => Math.abs(m - Math.round(m)) < 1e-9).map(m => (
        <text key={m} x={boardX - 10} y={y(m) + 4} textAnchor="end" className="fill-ink-2 text-[11.5px] tabular-nums">{m}</text>
      ))}
      <text x={boardX + boardW / 2} y={H - 1} textAnchor="middle" className="fill-ink-3 text-[10.5px]">metres</text>

      {level(danger, `Danger ${danger} m`, 'stroke-st-danger')}
      {level(warning, `Warning ${warning} m`, 'stroke-st-warning')}

      {stage !== null && (
        <g>
          <path d={`M ${boardX - 2} ${y(stage)} q 6 -4 12 0 t 12 0 t 12 0 t 12 0`} className="stroke-water fill-none" strokeWidth={2} />
          <polygon points={`${boardX - 4},${y(stage)} ${boardX - 12},${y(stage) - 5} ${boardX - 12},${y(stage) + 5}`} className="fill-water" />
        </g>
      )}
      {scenarioStage != null && level(scenarioStage, `Scenario ${scenarioStage} m`, 'stroke-ink', true)}
    </svg>
  )
}
