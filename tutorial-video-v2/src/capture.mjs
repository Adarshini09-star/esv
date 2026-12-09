// Capture the real, running TerraSense app for the tutorial (no Playwright: Chrome's DevTools protocol, Node 22 WebSocket).
//
//   node src/capture.mjs [base-url] [chrome.exe]
//
// Writes assets/screens/<name>.jpg (full pages, 1440-px CSS width at device scale 1.25 = 1800 px wide, light theme) and
// assets/screens/<seq>/NNN.jpg frame sequences recorded by stepping the replay slider one reading at a time, plus
// build/capture.json (what was captured, from which URL, and element positions used by the storyboard).
import { spawn } from 'node:child_process'
import { mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { tmpdir } from 'node:os'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const BASE = process.argv[2] || 'http://localhost:3000'
const CHROME = process.argv[3] || 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const PORT = 9337, W = 1440, H = 900, DSF = 1.25
const SCREENS = join(ROOT, 'assets/screens')
mkdirSync(SCREENS, { recursive: true }); mkdirSync(join(ROOT, 'build'), { recursive: true })
const sleep = ms => new Promise(r => setTimeout(r, ms))

const profile = join(tmpdir(), `ts-capture-${Date.now()}`)
const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, '--no-first-run',
  '--hide-scrollbars', '--force-color-profile=srgb', '--disable-extensions', 'about:blank'], { stdio: 'ignore' })

async function json(path, method = 'GET') {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method }); if (r.ok) return r.json() } catch {}
    await sleep(200)
  }
  throw new Error('Chrome did not start')
}

let ws, nextId = 0
const pending = new Map()
function send(method, params = {}) {
  const id = ++nextId
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((res, rej) => pending.set(id, { res, rej, method }))
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (r.exceptionDetails) throw new Error(`${expression.slice(0, 80)}: ${r.exceptionDetails.exception?.description ?? r.exceptionDetails.text}`)
  return r.result.value
}
async function waitFor(expression, timeout = 60000) {
  const t0 = Date.now()
  while (Date.now() - t0 < timeout) { if (await evaluate(`!!(${expression})`)) return; await sleep(250) }
  throw new Error(`timed out waiting for ${expression}`)
}
async function go(path, ready) {
  await send('Page.navigate', { url: BASE + path })
  await sleep(800)
  await waitFor(`document.readyState === 'complete'`)
  if (ready) await waitFor(ready, 90000)
  await sleep(900)                                         // let charts finish drawing
}
// set a React-controlled input/select value
const setValue = (testid, value, ev) => evaluate(`(() => { const e = document.querySelector('[data-testid="${testid}"]');
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, ${JSON.stringify(String(value))});
  e.dispatchEvent(new Event('${ev}', { bubbles: true })); return true })()`)
const click = testid => evaluate(`(document.querySelector('[data-testid="${testid}"]').click(), true)`)
const rect = sel => evaluate(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null;
  const r = e.getBoundingClientRect(); return [r.left + scrollX, r.top + scrollY, r.width, r.height].map(v => Math.round(v * ${DSF})) })()`)

// The window is made as tall as the page before a screenshot, so the capture never resizes it: a resize makes charts
// (ResponsiveContainer) redraw, and a screenshot taken during that redraw shows an empty chart.
let viewH = H
async function setHeight(h) {
  h = Math.ceil(h)
  if (h === viewH) return
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: h, deviceScaleFactor: DSF, mobile: false })
  viewH = h; await sleep(1200)
}
async function shoot(file, clip) {
  if (!clip) {
    await setHeight(await evaluate('document.documentElement.scrollHeight'))
    clip = { x: 0, y: 0, width: W, height: await evaluate('document.documentElement.scrollHeight') }
  }
  const r = await send('Page.captureScreenshot', { format: 'jpeg', quality: 90, captureBeyondViewport: false, clip: { ...clip, scale: 1 } })
  writeFileSync(file, Buffer.from(r.data, 'base64'))
}

const record = { base: BASE, viewport: [W, H], device_scale: DSF, captured_at: new Date().toISOString(), screens: {}, sequences: {} }

const ONLY = (process.env.ONLY || '').split(',').filter(Boolean)       // e.g. ONLY=overview re-captures one page
const wanted = name => !ONLY.length || ONLY.includes(name)
async function page(name, path, ready, prepare, boxes = {}) {
  if (!wanted(name)) return
  await setHeight(H)                                       // load at the normal window size, then grow to the page
  await go(path, ready)
  if (prepare) await prepare()
  await setHeight(await evaluate('document.documentElement.scrollHeight'))
  const b = {}
  for (const [k, sel] of Object.entries(boxes)) b[k] = await rect(sel)
  await shoot(join(SCREENS, `${name}.jpg`))
  record.screens[name] = { path, height_px: Math.round((await evaluate('document.documentElement.scrollHeight')) * DSF), boxes: b }
  console.log('captured', name, JSON.stringify(b))
}

async function replaySequence(name, eventId, step, maxFrames, aroundGap = false) {
  if (!wanted(name)) return
  await setHeight(H)
  await go(`/replay?event=${eventId}`, `document.querySelector('[data-testid="replay-slider"]') && document.querySelector('[data-testid="river-scene"]') && document.querySelector('[data-testid="replay-level-chart"] .recharts-line-curve')`)
  await setHeight(await evaluate('document.documentElement.scrollHeight'))
  await waitFor(`document.querySelector('[data-testid="replay-level-chart"] .recharts-line-curve')`)
  const top = await evaluate(`document.querySelector('[data-testid="replay-player"]').getBoundingClientRect().top + scrollY - 8`)
  const bottom = await evaluate(`(() => { const r = document.querySelector('[data-testid="replay-level-chart"]').getBoundingClientRect(); return r.bottom + scrollY + 8 })()`)
  const max = await evaluate(`+document.querySelector('[data-testid="replay-slider"]').max`)
  const dir = join(SCREENS, name); rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true })
  const frames = []
  let first = 0
  if (aroundGap) {                                         // find the first reading slot with no reading, then record around it
    for (let i = 0; i <= max; i++) {
      await setValue('replay-slider', i, 'input')
      if (await evaluate(`document.querySelector('[data-testid="river-scene"]').dataset.quality === 'missing'`)) { first = Math.max(0, i - 56); break }
    }
  }
  for (let i = first, n = 0; i <= max && n < maxFrames; i += step, n++) {
    await setValue('replay-slider', i, 'input')
    await sleep(60)
    await waitFor(`document.querySelector('[data-testid="replay-level-chart"] .recharts-line-curve')`)
    const st = await evaluate(`(() => { const s = document.querySelector('[data-testid="river-scene"]');
      return { level: s.dataset.level, quality: s.dataset.quality, time: document.querySelector('[data-testid="replay-current"] p').textContent } })()`)
    await shoot(join(dir, `${String(n).padStart(3, '0')}.jpg`), { x: 0, y: top, width: W, height: bottom - top })
    frames.push({ index: i, ...st })
  }
  record.sequences[name] = { path: `/replay?event=${eventId}`, frames, height_px: Math.round((bottom - top) * DSF) }
  console.log('sequence', name, frames.length, 'frames')
}

try {
  const target = await json('/json/new?about:blank', 'PUT')
  ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })
  ws.onmessage = m => {
    const d = JSON.parse(m.data)
    if (d.id && pending.has(d.id)) { const p = pending.get(d.id); pending.delete(d.id); d.error ? p.rej(new Error(`${p.method}: ${d.error.message}`)) : p.res(d.result) }
  }
  await send('Page.enable'); await send('Runtime.enable')
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: DSF, mobile: false })
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }, { name: 'prefers-reduced-motion', value: 'no-preference' }] })
  await go('/', null)
  await evaluate(`(localStorage.setItem('terrasense-theme', 'light'), true)`)

  await page('landing', '/', `document.querySelector('#features')`, null, { features: '#features', explore: 'header a[href="/overview"]' })
  await page('overview', '/overview', `document.querySelector('[data-testid="reading-coverage"] h3') && document.querySelector('[data-testid="overview-figures"]') && document.querySelector('[data-testid="overview-map"] svg, [data-testid="overview-map"] canvas') && document.querySelector('[data-testid="overview-seasonality"] .recharts-surface')`, null,
    { figures: '[data-testid="overview-figures"]', map: '[data-testid="overview-map"]', seasonality: '[data-testid="overview-seasonality"]', coverage: '[data-testid="reading-coverage"]' })
  await page('stations_search', '/stations', `document.querySelector('[data-testid="station-search"]')`, async () => {
    await setValue('station-search', 'Anandapur', 'input'); await sleep(700)
  }, { search: '[data-testid="station-picker"]' })
  await page('station739', '/stations?station=739', `document.querySelector('[data-testid="station-levels"] .recharts-surface') && document.querySelector('[data-testid="events-table"]')`, null,
    { name: '[data-testid="station-name"]', rate: '[data-testid="historical-rate"]', classification: '[data-testid="station-classification"]',
      levels: '[data-testid="station-levels"]', events: '[data-testid="events-table"]' })
  await page('analytics', '/analytics', `document.querySelector('[data-testid="station-levels"] .recharts-surface')`, null,
    { duration: '[data-testid="an-duration"]', peak: '[data-testid="an-peak"]', rainfall: '[data-testid="an-rainfall"]', compare: '[data-testid="compare"]',
      levels: '[data-testid="station-levels"]' })
  await page('replay', '/replay?event=739-75', `document.querySelector('[data-testid="river-scene"]')`, null,
    { controls: '[data-testid="replay-controls"]', summary: '[data-testid="replay-summary"]', player: '[data-testid="replay-player"]', chart: '[data-testid="replay-level-chart"]' })
  await replaySequence('replay_739', '739-75', 2, 200)
  await replaySequence('replay_kerala', '438-19', 1, 400)
  await page('replay_kerala', '/replay?event=438-19', `document.querySelector('[data-testid="river-scene"]')`, null,
    { summary: '[data-testid="replay-summary"]', player: '[data-testid="replay-player"]', chart: '[data-testid="replay-level-chart"]' })
  await page('model', '/model', `document.querySelector('[data-testid="level-summary"]') && document.querySelector('[data-testid="model-figures"]')`, null,
    { summary: '[data-testid="level-summary"]', figures: '[data-testid="model-figures"]' })
  await page('predict', '/predict', `document.querySelector('[data-testid="v2-gauge"] option[value="739"]')`, async () => {
    await setValue('v2-gauge', '739', 'change'); await waitFor(`document.querySelector('[data-testid="v2-event"] option[value="739-75"]')`)
    await setValue('v2-event', '739-75', 'change'); await sleep(300); await click('v2-run')
    await waitFor(`document.querySelector('[data-testid="v2-estimate-value"]')`, 60000); await sleep(600)
  }, { result: '[data-testid="v2-result"]', card: '[data-testid="v2-model-card"]' })
  await page('forecast', '/forecast', `document.querySelector('[data-testid="forecast-gauge"] option[value="739"]')`, async () => {
    await setValue('forecast-gauge', '739', 'change'); await sleep(800)
    await setValue('forecast-date', '2019-08-06', 'input')
    await waitFor(`document.querySelector('[data-testid="forecast-level-result"]') && document.querySelector('[data-testid="forecast-issue-time"]')`, 120000); await sleep(800)
  }, { controls: '[data-testid="forecast-controls"]', result: '[data-testid="forecast-level"]', summary: '[data-testid="level-summary"]' })
  await page('about', '/about', `document.querySelector('[data-testid="about-scope"]')`, null, {})

  if (ONLY.length) {                                       // keep the other pages' records from the previous run
    const prev = JSON.parse(readFileSync(join(ROOT, 'build/capture.json'), 'utf-8'))
    record.screens = { ...prev.screens, ...record.screens }; record.sequences = { ...prev.sequences, ...record.sequences }
  }
  writeFileSync(join(ROOT, 'build/capture.json'), JSON.stringify(record, null, 1))
  console.log('done')
} finally {
  try { ws?.close() } catch {}
  chrome.kill()
  await sleep(500)
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 })
}
