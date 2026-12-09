import Link from 'next/link'
import {
  ArrowRight,
  Activity,
  Waves,
  MapPinned,
  ChartNoAxesCombined,
  BrainCircuit,
  Database,
  ShieldCheck,
  Droplets,
  Compass,
  MessageCircle,
  Play,
} from 'lucide-react'

const features = [
  {
    icon: Waves,
    number: '01',
    title: 'Historical Flood Explorer',
    description: 'Explore 4,548 recorded flood events across India: where they happened, when, and how often they reached the danger level.',
    href: '/overview',
  },
  {
    icon: MapPinned,
    number: '02',
    title: 'Stations & River Levels',
    description: 'Open any of 155 gauging stations to see its flood history, thresholds and years of recorded river-level readings.',
    href: '/stations',
  },
  {
    icon: ChartNoAxesCombined,
    number: '03',
    title: 'Rainfall & Analytics',
    description: 'Compare stations and study seasonal patterns, flood durations and the rainfall around recorded events.',
    href: '/analytics',
  },
  {
    icon: Play,
    number: '04',
    title: 'Flood Event Replay',
    description: 'Step through a recorded flood reading by reading, with rainfall, warning levels and an illustrated river.',
    href: '/replay',
  },
  {
    icon: BrainCircuit,
    number: '05',
    title: '24-Hour River-Level Prediction',
    description: 'Experimental: pick a past date and compare the model’s prediction for the next morning with the level actually recorded.',
    href: '/forecast',
  },
  {
    icon: MessageCircle,
    number: '06',
    title: 'AI Research Assistant',
    description: 'Ask about stations, readings, rainfall and past floods, answered from TerraSense data.',
    href: '/assistant',
  },
]

export default function LandingView() {
  return (
    <main className="ts-landing min-h-screen overflow-hidden bg-page text-ink">
      <header className="relative z-20 mx-auto flex max-w-7xl items-center justify-between px-6 py-5 lg:px-10">
        <Link href="/" className="flex items-center gap-3" aria-label="TerraSense home">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#34483b] text-[#e8e8d8]">
            <Waves size={25} />
          </span>
          <span>
            <span className="block font-display text-xl font-bold tracking-tight">TerraSense</span>
            <span className="block text-[10px] font-semibold uppercase tracking-[0.19em] text-ink-3">Flood intelligence</span>
          </span>
        </Link>

        <nav className="hidden items-center gap-8 text-sm font-medium text-ink-2 md:flex">
          <a href="#about" className="transition hover:text-ink">About</a>
          <a href="#features" className="transition hover:text-ink">Explore features</a>
          <a href="#method" className="transition hover:text-ink">How it works</a>
        </nav>

        <Link href="/overview" className="inline-flex items-center gap-2 rounded-full bg-[#34483b] px-5 py-3 text-sm font-semibold text-[#f6f3ea] transition hover:bg-[#526b54]">
          Explore platform <ArrowRight size={16} />
        </Link>
      </header>

      <section className="relative mx-auto grid min-h-[650px] max-w-7xl items-center gap-12 px-6 pb-20 pt-12 lg:grid-cols-[1.05fr_0.95fr] lg:px-10 lg:pb-28 lg:pt-16">
        <div className="relative z-10 max-w-2xl">
          <div className="ts-fade-up mb-7 inline-flex items-center gap-2 rounded-full border border-line bg-card px-4 py-2 text-xs font-semibold tracking-wide text-ink-2">
            <span className="h-2 w-2 rounded-full bg-[#78966d]" />
            HISTORICAL FLOOD INTELLIGENCE · INDIA
          </div>

          <h1 className="ts-fade-up ts-delay-1 font-display text-5xl font-semibold leading-[1.08] tracking-tight sm:text-6xl lg:text-[4.5rem]">
            Understand the past.
            <span className="mt-2 block text-[#607d61]">Navigate what comes next.</span>
          </h1>

          <p className="ts-fade-up ts-delay-2 mt-7 max-w-xl text-lg leading-8 text-ink-2">
            Explore India's historical flood records, uncover station-level patterns and turn research data into clearer insights with TerraSense.
          </p>

          <div className="ts-fade-up ts-delay-3 mt-9 flex flex-wrap gap-4">
            <Link href="/overview" className="inline-flex items-center gap-3 rounded-full bg-[#34483b] px-7 py-4 text-sm font-semibold text-[#f6f3ea] shadow-lg transition hover:-translate-y-1 hover:bg-[#526b54]">
              Explore TerraSense <ArrowRight size={18} />
            </Link>
            <a href="#about" className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-card px-7 py-4 text-sm font-semibold text-ink transition hover:-translate-y-1 hover:bg-card-2">
              Discover the platform <Compass size={17} />
            </a>
          </div>

          <div className="ts-fade-up ts-delay-3 mt-10 flex items-center gap-3 text-xs leading-5 text-ink-3">
            <ShieldCheck size={18} className="shrink-0 text-[#607d61]" />
            Research-led insights based on historical records, not live alerts.
          </div>
        </div>

        <div className="ts-hero-art relative mx-auto h-[430px] w-full max-w-[550px] lg:h-[500px]" aria-label="Abstract animated river and flood research visualization">
          <div className="ts-orbit ts-orbit-one" />
          <div className="ts-orbit ts-orbit-two" />
          <div className="ts-glow" />

          <div className="ts-data-card ts-card-top">
            <span className="flex items-center gap-2 text-xs font-semibold text-ink-2"><Activity size={15} /> RESEARCH DATA</span>
            <span className="mt-2 block font-display text-2xl font-semibold text-ink">1965–2020</span>
            <span className="text-xs text-ink-3">Historical observation period</span>
          </div>

          <div className="ts-river-scene">
            <svg viewBox="0 0 600 430" className="h-full w-full" role="img" aria-label="Stylised flowing river between green landscapes">
              <defs>
                <linearGradient id="tsWater" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#91ad91" />
                  <stop offset="50%" stopColor="#527f76" />
                  <stop offset="100%" stopColor="#294f4b" />
                </linearGradient>
                <linearGradient id="tsLand" x1="0" y1="0" x2="0.9" y2="1">
                  <stop offset="0%" stopColor="#9eaf87" />
                  <stop offset="100%" stopColor="#526b54" />
                </linearGradient>
                <clipPath id="tsRiverClip">
                  <path d="M-20 65 C120 10 170 190 290 150 S460 35 640 100 L640 340 C480 390 430 245 300 290 S90 410 -20 335Z" />
                </clipPath>
              </defs>
              <path d="M-20 65 C120 10 170 190 290 150 S460 35 640 100 L640 340 C480 390 430 245 300 290 S90 410 -20 335Z" fill="url(#tsLand)" opacity=".95" />
              <g fill="#d0d9b9" opacity=".35">
                <path d="M0 45 Q130 0 230 90 T450 60 L600 20 L600 0 L0 0Z" />
                <path d="M0 350 Q130 280 250 355 T600 320 L600 430 L0 430Z" />
              </g>
              <g clipPath="url(#tsRiverClip)">
                <path d="M-20 65 C120 10 170 190 290 150 S460 35 640 100 L640 340 C480 390 430 245 300 290 S90 410 -20 335Z" fill="url(#tsWater)" />
                <path className="ts-wave ts-wave-one" d="M-30 145 Q90 80 200 180 T430 155 T650 150" fill="none" stroke="#d6e4cf" strokeWidth="3" opacity=".65" />
                <path className="ts-wave ts-wave-two" d="M-30 205 Q100 130 220 225 T450 210 T650 195" fill="none" stroke="#e3ead8" strokeWidth="2" opacity=".45" />
                <path className="ts-wave ts-wave-three" d="M-30 270 Q100 200 230 290 T470 270 T650 250" fill="none" stroke="#d6e4cf" strokeWidth="3" opacity=".4" />
                <g fill="none" stroke="#e1eadb" opacity=".4">
                  <circle cx="175" cy="185" r="19" />
                  <circle cx="175" cy="185" r="35" />
                  <circle cx="420" cy="245" r="15" />
                  <circle cx="420" cy="245" r="29" />
                </g>
              </g>
              <g fill="#f0e7c9" stroke="#34483b" strokeWidth="4">
                <circle cx="175" cy="185" r="8" />
                <circle cx="420" cy="245" r="8" />
                <circle cx="475" cy="105" r="7" />
              </g>
              <g fill="#f6f3ea" fontSize="12" fontWeight="600">
                <text x="190" y="177">Station</text>
                <text x="435" y="238">Record</text>
              </g>
            </svg>
          </div>

          <div className="ts-data-card ts-card-bottom">
            <span className="flex items-center gap-2 text-xs font-semibold text-ink-2"><Droplets size={15} /> HISTORICAL INSIGHTS</span>
            <span className="mt-2 block text-sm font-semibold text-ink">Patterns across time</span>
            <span className="text-xs text-ink-3">Explore recorded events and stations</span>
          </div>
          <div className="ts-floating-dot ts-dot-one" />
          <div className="ts-floating-dot ts-dot-two" />
        </div>
      </section>

      <section className="border-y border-line bg-card">
        <div className="mx-auto grid max-w-7xl grid-cols-1 divide-y divide-line px-6 py-7 sm:grid-cols-3 sm:divide-x sm:divide-y-0 lg:px-10">
          <div className="py-3 text-center sm:px-5">
            <span className="font-display text-3xl font-semibold text-ink">1965–2020</span>
            <p className="mt-1 text-xs font-medium text-ink-3">Historical data coverage</p>
          </div>
          <div className="py-3 text-center sm:px-5">
            <span className="font-display text-3xl font-semibold text-ink">155</span>
            <p className="mt-1 text-xs font-medium text-ink-3">Monitoring stations in dataset</p>
          </div>
          <div className="py-3 text-center sm:px-5">
            <span className="font-display text-3xl font-semibold text-ink">4,548</span>
            <p className="mt-1 text-xs font-medium text-ink-3">Recorded flood events in dataset</p>
          </div>
        </div>
      </section>

      <section id="about" className="mx-auto grid max-w-7xl gap-10 px-6 py-24 lg:grid-cols-[0.8fr_1.2fr] lg:px-10">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#4f6b50] dark:text-[#9fbf9a]">A clearer view of history</p>
          <h2 className="mt-4 font-display text-4xl font-semibold leading-tight sm:text-5xl">Flood research, made easier to explore.</h2>
        </div>
        <div className="space-y-5 text-base leading-8 text-ink-2">
          <p>TerraSense is a historical flood intelligence and decision-support platform built to make recorded flood information easier to explore, analyse and understand.</p>
          <p>It brings historical event records, station-level information, rainfall characteristics and experimental model insights into one research-focused experience.</p>
          <p>Whether you are exploring a particular station or studying broader historical patterns, TerraSense helps you navigate the available evidence with context.</p>
        </div>
      </section>

      <section id="features" className="bg-[#34483b] px-6 py-24 text-[#f6f3ea] lg:px-10">
        <div className="mx-auto max-w-7xl">
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#b9c9aa]">Explore TerraSense</p>
            <h2 className="mt-4 font-display text-4xl font-semibold sm:text-5xl">Six ways to explore the evidence.</h2>
            <p className="mt-5 leading-7 text-[#d5ddcf]">Move from historical records to station-level analysis and research insights, all in one place.</p>
          </div>

          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
            {features.map((feature) => {
              const Icon = feature.icon
              return (
                <Link key={feature.number} href={feature.href} className={`ts-scroll-reveal group rounded-2xl border border-white/15 bg-white/[0.06] p-6 transition duration-300 hover:-translate-y-2 hover:border-[#b9c9aa]/60 hover:bg-white/[0.11] lg:col-span-2`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-[#b9c9aa]">{feature.number}</span>
                    <Icon size={25} className="text-[#c6d4b9] transition group-hover:scale-110" />
                  </div>
                  <h3 className="mt-9 font-display text-xl font-semibold">{feature.title}</h3>
                  <p className="mt-3 min-h-24 text-sm leading-6 text-[#d5ddcf]">{feature.description}</p>
                  <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-[#dce7d0]">Explore <ArrowRight size={15} className="transition group-hover:translate-x-1" /></span>
                </Link>
              )
            })}
          </div>
        </div>
      </section>

      <section id="method" className="mx-auto max-w-7xl px-6 py-24 lg:px-10">
        <div className="text-center">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#4f6b50] dark:text-[#9fbf9a]">How it works</p>
          <h2 className="mt-4 font-display text-4xl font-semibold">From records to understanding.</h2>
        </div>
        <div className="mt-14 grid gap-8 md:grid-cols-3">
          {[
            { icon: Database, title: 'Historical data', text: 'Start with recorded flood events and station observations from the research dataset.' },
            { icon: ChartNoAxesCombined, title: 'Research & analysis', text: 'Explore historical severity, rainfall characteristics and station-level patterns.' },
            { icon: Compass, title: 'Decision support', text: 'Use the available evidence and experimental insights to support research and understanding.' },
          ].map((item, index) => {
            const Icon = item.icon
            return (
              <div key={item.title} className="ts-scroll-reveal relative rounded-2xl border border-line bg-card p-7">
                <span className="text-xs font-bold tracking-widest text-[#4f6b50] dark:text-[#9fbf9a]">STEP 0{index + 1}</span>
                <div className="mt-5 flex h-12 w-12 items-center justify-center rounded-xl bg-[#e1e8d9] text-[#34483b]"><Icon size={24} /></div>
                <h3 className="mt-5 font-display text-xl font-semibold">{item.title}</h3>
                <p className="mt-3 text-sm leading-7 text-ink-2">{item.text}</p>
              </div>
            )
          })}
        </div>
      </section>

      <section className="px-6 pb-20 lg:px-10">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-8 rounded-3xl bg-[#e1e8d9] p-8 sm:p-12 md:flex-row md:items-center">
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#526b54]">Start exploring</p>
            <h2 className="mt-3 font-display text-3xl font-semibold text-[#25302a] sm:text-4xl">Discover what historical flood data can tell us.</h2>
            <p className="mt-4 leading-7 text-[#4f5b51]">Explore the TerraSense research platform and navigate the available historical evidence.</p>
          </div>
          <Link href="/overview" className="inline-flex shrink-0 items-center gap-3 rounded-full bg-[#34483b] px-7 py-4 text-sm font-semibold text-[#f6f3ea] transition hover:-translate-y-1 hover:bg-[#526b54]">
            Enter TerraSense <ArrowRight size={18} />
          </Link>
        </div>
      </section>

      <footer className="border-t border-line px-6 py-8 lg:px-10">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-4 text-xs text-ink-3 sm:flex-row">
          <span className="font-semibold text-ink">TerraSense · Historical Flood Intelligence</span>
          <span>Research and decision support based on historical records.</span>
          <span>Not a live flood monitoring or warning service.</span>
        </div>
      </footer>
    </main>
  )
}







