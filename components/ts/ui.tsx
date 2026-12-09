'use client'

/**
 * TerraSense UI primitives. Hierarchy is carried by surface and radius, not by repeating one card:
 *   hero panel (radius 22, card surface, stronger border)   - the river monitoring and forecast panels
 *   panel      (radius 16, card surface)                     - secondary content
 *   quiet      (radius 12, no border, card-2 surface)        - grouped facts inside panels
 *   scenario   (dashed border + hatch)                       - anything simulated
 */
import { forwardRef, useEffect, useId, useState } from 'react'
import {
  Check, ChevronsUp, TriangleAlert, OctagonAlert, CircleDashed, CircleAlert, Info,
  FlaskConical, Shuffle, Cpu, Eye, CloudOff, Satellite, Calculator, RefreshCw,
} from 'lucide-react'
import type { ApiError, Severity, StationStatus } from '@/lib/api'

export function cx(...parts: Array<string | false | null | undefined>) {
  return parts.filter(Boolean).join(' ')
}

// ---------------------------------------------------------------- surfaces

type Tone = 'hero' | 'panel' | 'quiet' | 'scenario'
const TONES: Record<Tone, string> = {
  hero: 'rounded-[22px] border border-line-strong/70 bg-card shadow-[0_1px_0_rgba(52,72,59,0.04),0_8px_24px_-16px_rgba(52,72,59,0.35)]',
  panel: 'rounded-2xl border border-line bg-card shadow-[0_1px_2px_rgba(52,72,59,0.05)]',
  quiet: 'rounded-xl bg-card-2',
  scenario: 'rounded-2xl border-2 border-dashed border-line-strong bg-card scenario-hatch',
}

export function Panel({ tone = 'panel', className, children, ...rest }: React.HTMLAttributes<HTMLElement> & { tone?: Tone }) {
  return <section className={cx(TONES[tone], className)} {...rest}>{children}</section>
}

export function PanelHead({ title, description, aside, as: H = 'h2', className }: {
  title: React.ReactNode; description?: React.ReactNode; aside?: React.ReactNode; as?: 'h2' | 'h3'; className?: string
}) {
  return (
    <header className={cx('flex flex-wrap items-start justify-between gap-x-4 gap-y-2', className)}>
      <div className="min-w-0">
        <H className={cx('font-display text-ink font-semibold', H === 'h2' ? 'text-[19px] leading-6' : 'text-[16px] leading-5')}>{title}</H>
        {description && <p className="mt-1 text-[13px] leading-5 text-ink-2 max-w-[70ch]">{description}</p>}
      </div>
      {aside && <div className="flex flex-wrap items-center gap-2">{aside}</div>}
    </header>
  )
}

// ---------------------------------------------------------------- controls

type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'quiet-danger'
const BTN: Record<BtnVariant, string> = {
  primary: 'bg-forest text-on-forest hover:bg-olive dark:hover:bg-sage border border-transparent',
  secondary: 'bg-card text-ink border border-line-strong hover:bg-card-2',
  ghost: 'bg-transparent text-ink-2 border border-transparent hover:bg-card-2 hover:text-ink',
  'quiet-danger': 'bg-transparent text-st-danger-ink border border-transparent hover:bg-st-danger-bg',
}

export const Button = forwardRef<HTMLButtonElement, React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: 'sm' | 'md' }>(
  function Button({ variant = 'secondary', size = 'md', className, ...rest }, ref) {
    return (
      <button
        ref={ref}
        className={cx(
          'inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-colors disabled:opacity-45 disabled:cursor-not-allowed',
          size === 'sm' ? 'h-8 px-3 text-[12.5px]' : 'h-10 px-4 text-[13.5px]',
          BTN[variant], className,
        )}
        {...rest}
      />
    )
  },
)

export function Segmented<T extends string | number>({ options, value, onChange, label, className }: {
  options: Array<{ value: T; label: React.ReactNode; hint?: string }>; value: T; onChange: (v: T) => void; label: string; className?: string
}) {
  return (
    <div role="radiogroup" aria-label={label} className={cx('inline-flex rounded-xl border border-line bg-card-2 p-0.5', className)}>
      {options.map(o => (
        <button
          key={String(o.value)}
          role="radio"
          aria-checked={o.value === value}
          title={o.hint}
          onClick={() => onChange(o.value)}
          className={cx(
            'h-8 rounded-[10px] px-3 text-[12.5px] font-semibold transition-colors',
            o.value === value ? 'bg-card text-ink shadow-[0_1px_2px_rgba(52,72,59,0.15)]' : 'text-ink-2 hover:text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export const inputCls = 'h-10 w-full rounded-xl border border-line-strong bg-card px-3 text-[13.5px] text-ink placeholder:text-ink-3 outline-none focus:border-forest'

export function NumberSlider({ label, unit, min, max, step, value, baseline, onChange, note }: {
  label: string; unit: string; min: number; max: number; step: number; value: number; baseline?: number
  onChange: (v: number) => void; note?: string
}) {
  const id = useId()
  const [text, setText] = useState(String(value))
  useEffect(() => setText(String(value)), [value])
  const commit = (raw: string) => {
    const n = Number(raw)
    if (raw.trim() === '' || !Number.isFinite(n)) { setText(String(value)); return }
    const clamped = Math.min(max, Math.max(min, Math.round(n / step) * step))
    const fixed = Number(clamped.toFixed(4))
    setText(String(fixed))
    if (fixed !== value) onChange(fixed)
  }
  const pct = (v: number) => ((v - min) / (max - min)) * 100
  return (
    <div>
      <div className="flex items-end justify-between gap-3">
        <label htmlFor={id} className="text-[13.5px] font-semibold text-ink">{label}</label>
        <div className="flex items-center gap-1.5">
          <input
            aria-label={`${label} (${unit})`}
            inputMode="decimal"
            value={text}
            onChange={e => setText(e.target.value)}
            onBlur={e => commit(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') commit((e.target as HTMLInputElement).value) }}
            className="h-8 w-20 rounded-lg border border-line-strong bg-card px-2 text-right text-[13.5px] font-semibold tabular-nums text-ink outline-none focus:border-forest"
          />
          <span className="w-9 text-[12.5px] text-ink-2">{unit}</span>
        </div>
      </div>
      <div className="relative mt-2">
        <input
          id={id} type="range" min={min} max={max} step={step} value={value}
          onChange={e => onChange(Number(e.target.value))}
          className="w-full accent-[var(--ts-forest)] cursor-pointer"
        />
        {baseline !== undefined && (
          <span
            aria-hidden
            title={`Baseline ${baseline} ${unit}`}
            className="pointer-events-none absolute -bottom-1 h-2 w-0.5 rounded bg-ink-3"
            style={{ left: `calc(${pct(baseline)}% - 1px)` }}
          />
        )}
      </div>
      <div className="mt-1 flex justify-between text-[11.5px] text-ink-3 tabular-nums">
        <span>{min} {unit}</span>
        {baseline !== undefined && <span>baseline {baseline} {unit}</span>}
        <span>{max} {unit}</span>
      </div>
      {note && <p className="mt-1 text-[12px] text-ink-3">{note}</p>}
    </div>
  )
}

// ---------------------------------------------------------------- status and severity (icon + label, never colour alone)

const STATUS: Record<StationStatus, { label: string; Icon: typeof Check; cls: string; dot: string }> = {
  normal: { label: 'Normal', Icon: Check, cls: 'bg-st-normal-bg text-st-normal-ink', dot: 'bg-st-normal' },
  approaching: { label: 'Approaching warning', Icon: ChevronsUp, cls: 'bg-st-approach-bg text-st-approach-ink', dot: 'bg-st-approach' },
  warning: { label: 'Warning level crossed', Icon: TriangleAlert, cls: 'bg-st-warning-bg text-st-warning-ink', dot: 'bg-st-warning' },
  danger: { label: 'Danger level crossed', Icon: OctagonAlert, cls: 'bg-st-danger-bg text-st-danger-ink', dot: 'bg-st-danger' },
  unknown: { label: 'No reading', Icon: CircleDashed, cls: 'bg-card-2 text-ink-2', dot: 'bg-line-strong' },
}

export function StatusPill({ status, short, className }: { status: StationStatus; short?: boolean; className?: string }) {
  const s = STATUS[status]
  return (
    <span data-status={status} className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-semibold whitespace-nowrap', s.cls, className)}>
      <s.Icon size={13} strokeWidth={2.4} aria-hidden />
      {short ? s.label.split(' ')[0] : s.label}
    </span>
  )
}

export const statusDot = (status: StationStatus) => STATUS[status].dot

const SEVERITY: Record<Severity, { Icon: typeof Check; cls: string; rail: string }> = {
  Critical: { Icon: OctagonAlert, cls: 'bg-st-danger-bg text-st-danger-ink', rail: 'bg-st-danger' },
  Warning: { Icon: TriangleAlert, cls: 'bg-st-warning-bg text-st-warning-ink', rail: 'bg-st-warning' },
  Advisory: { Icon: CircleAlert, cls: 'bg-st-approach-bg text-st-approach-ink', rail: 'bg-st-approach' },
  Informational: { Icon: Info, cls: 'bg-card-2 text-ink-2', rail: 'bg-line-strong' },
}

export function SeverityPill({ severity }: { severity: Severity }) {
  const s = SEVERITY[severity]
  return (
    <span data-severity={severity} className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-semibold', s.cls)}>
      <s.Icon size={13} strokeWidth={2.4} aria-hidden />{severity}
    </span>
  )
}
export const severityRail = (s: Severity) => SEVERITY[s].rail

// ---------------------------------------------------------------- provenance

export type ProvKind = 'demo' | 'observed' | 'forecast' | 'reanalysis' | 'derived' | 'scenario' | 'synthetic' | 'model-synthetic' | 'unavailable'
const PROV: Record<ProvKind, { label: string; title: string; Icon: typeof Check; cls: string }> = {
  demo: { label: 'Simulated demo value', title: 'Simulated, hardcoded demo value for a fictional site. Not an observation.', Icon: FlaskConical, cls: 'bg-demo-bg text-demo-ink' },
  observed: { label: 'Observed', title: 'Measured at a station.', Icon: Eye, cls: 'bg-st-normal-bg text-st-normal-ink' },
  forecast: { label: 'Forecast', title: 'Output of a forecast model.', Icon: Satellite, cls: 'bg-card-2 text-ink' },
  reanalysis: { label: 'Reanalysis', title: 'Model reconstruction of past conditions.', Icon: Satellite, cls: 'bg-card-2 text-ink' },
  derived: { label: 'Derived', title: 'Calculated from other values.', Icon: Calculator, cls: 'bg-card-2 text-ink-2' },
  scenario: { label: 'Simulated scenario', title: 'Result of changed inputs. Not an observation and not a forecast.', Icon: Shuffle, cls: 'bg-olive text-card' },
  synthetic: { label: 'Synthetic series', title: 'Curves generated around demo values. Not a historical record.', Icon: Shuffle, cls: 'bg-demo-bg text-demo-ink' },
  'model-synthetic': { label: 'Model trained on synthetic data', title: 'Not validated against real floods.', Icon: Cpu, cls: 'bg-demo-bg text-demo-ink' },
  unavailable: { label: 'Not available', title: 'No source provides this value yet.', Icon: CloudOff, cls: 'bg-card-2 text-ink-3' },
}

export function Prov({ kind, className, wrap }: { kind: ProvKind; className?: string; wrap?: boolean }) {
  const p = PROV[kind]
  return (
    <span data-source-tag={kind} title={p.title} className={cx('inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-semibold', wrap ? 'whitespace-normal text-left' : 'whitespace-nowrap', p.cls, className)}>
      <p.Icon size={11} aria-hidden />{p.label}
    </span>
  )
}

export const provFromSourceType = (t: string | undefined | null): ProvKind =>
  t === 'demo' ? 'demo' : t === 'observed' ? 'observed' : t === 'forecast' || t === 'model_forecast' ? 'forecast'
    : t === 'reanalysis' ? 'reanalysis' : t === 'derived' ? 'derived' : t === 'scenario' ? 'scenario' : 'unavailable'

// ---------------------------------------------------------------- states

export function Loading({ label = 'Loading', rows = 3, className }: { label?: string; rows?: number; className?: string }) {
  return (
    <div role="status" aria-label={label} className={cx('space-y-2.5 py-2', className)}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-3 animate-pulse rounded bg-card-2" style={{ width: `${88 - i * 17}%` }} />
      ))}
      <span className="sr-only">{label}…</span>
    </div>
  )
}

const ERROR_TITLES: Record<string, string> = {
  operational_data_unavailable: 'No operational data source connected',
  backend_unavailable: 'Analysis backend unavailable',
  not_found: 'Not found',
  model_unavailable: 'Flood model not loaded',
}

export function ErrorState({ error, onRetry, demoHref, compact }: { error: ApiError; onRetry?: () => void; demoHref?: string; compact?: boolean }) {
  return (
    <div role="alert" data-testid="data-unavailable" data-code={error.code} className={cx('rounded-xl border border-dashed border-line-strong bg-card-2/60 text-center', compact ? 'p-4' : 'p-8')}>
      <CloudOff size={compact ? 18 : 24} className="mx-auto text-ink-3" aria-hidden />
      <p className={cx('mt-2 font-display font-semibold text-ink', compact ? 'text-[14px]' : 'text-[16px]')}>{ERROR_TITLES[error.code] ?? 'Data could not be loaded'}</p>
      <p className="mx-auto mt-1 max-w-[56ch] text-[13px] text-ink-2">{error.message}</p>
      {!/no values/i.test(error.message) && <p className="mt-1 text-[12px] text-ink-3">No values are shown in place of missing data.</p>}
      {(onRetry || demoHref) && (
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {onRetry && <Button size="sm" onClick={onRetry}><RefreshCw size={13} />Try again</Button>}
          {demoHref && <a href={demoHref} className="inline-flex h-8 items-center rounded-xl bg-demo-bg px-3 text-[12.5px] font-semibold text-demo-ink">Open legacy Phase 0 demo (simulated)</a>}
        </div>
      )}
    </div>
  )
}

export function Empty({ title, body, action, icon: Icon = CircleDashed }: { title: string; body?: React.ReactNode; action?: React.ReactNode; icon?: typeof Check }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong p-8 text-center">
      <Icon size={22} className="mx-auto text-ink-3" aria-hidden />
      <p className="mt-2 font-display text-[15px] font-semibold text-ink">{title}</p>
      {body && <p className="mx-auto mt-1 max-w-[56ch] text-[13px] text-ink-2">{body}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

// ---------------------------------------------------------------- formatting

export const fmt = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined || !Number.isFinite(v) ? null : Number(v.toFixed(digits)).toLocaleString(undefined, { maximumFractionDigits: digits })

export function Val({ v, unit, digits = 1, className }: { v: number | null | undefined; unit?: string; digits?: number; className?: string }) {
  const s = fmt(v, digits)
  if (s === null) return <span className={cx('text-ink-3', className)}>Not available</span>
  return <span className={cx('tabular-nums', className)}>{s}{unit ? <span className="ml-0.5 text-[0.8em] font-normal text-ink-2">{unit}</span> : null}</span>
}

export const signed = (v: number, digits = 2) => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toFixed(digits)}`

export function timeLabel(iso: string | null | undefined) {
  if (!iso) return null
  const d = new Date(iso)
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
