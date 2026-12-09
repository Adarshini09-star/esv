// Flood Risk Assessment logic (lib/flood-assessment.ts). Run: node --test tests/frontend/flood-assessment.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { assess, DISCLAIMER, LABEL } from '../../lib/flood-assessment.ts'

// Anandapur (gauge 739): warning 37.44 m, danger 38.36 m
const W = 37.44, D = 38.36

test('Anandapur example: predicted 37.91 m is a potential flood condition', () => {
  const a = assess(37.91, W, D, 'predicted')
  assert.equal(a.status, 'assessed')
  assert.equal(a.category, 'above_warning')
  assert.equal(a.statement, 'Potential flood condition — the predicted river level is 0.47 m above the warning threshold and 0.45 m below the danger threshold.')
  assert.equal(a.level_m, 37.91)            // values are passed through unchanged
  assert.equal(a.warning_m, W)
  assert.equal(a.danger_m, D)
})

test('Anandapur example: observed 38.80 m at issue time is reported separately, above danger', () => {
  const o = assess(38.80, W, D, 'observed')
  assert.equal(o.category, 'above_danger')
  assert.equal(o.statement, 'Observed at or above the danger threshold — the river level observed at issue time was 0.44 m above the danger threshold (1.36 m above the warning threshold).')
})

test('below the warning level', () => {
  const a = assess(36.50, W, D, 'predicted')
  assert.equal(a.category, 'below_warning')
  assert.equal(a.statement, 'No warning-level exceedance indicated by this prediction. The predicted river level is 0.94 m below the warning threshold and 1.86 m below the danger threshold.')
})

test('at or above the danger level', () => {
  const a = assess(38.60, W, D, 'predicted')
  assert.equal(a.category, 'above_danger')
  assert.equal(a.statement, 'Potential severe flood condition — the predicted river level is 0.24 m above the danger threshold (1.16 m above the warning threshold).')
})

test('boundaries: exactly at a threshold counts as at or above it', () => {
  assert.equal(assess(W, W, D, 'predicted').category, 'above_warning')
  assert.equal(assess(D, W, D, 'predicted').category, 'above_danger')
  assert.match(assess(D, W, D, 'predicted').statement, /exactly at the danger threshold/)
  assert.equal(assess(W - 0.001, W, D, 'predicted').category, 'below_warning')
  assert.match(assess(W - 0.001, W, D, 'predicted').statement, /less than 0\.01 m below the warning threshold/)
})

test('missing prediction gives no assessment', () => {
  for (const v of [null, undefined, NaN]) assert.equal(assess(v, W, D, 'predicted').status, 'unavailable')
})

test('missing warning level gives no assessment, whatever the level', () => {
  for (const lvl of [30, 38, 40]) assert.equal(assess(lvl, null, D, 'predicted').status, 'unavailable')
  assert.equal(assess(38, null, null, 'predicted').status, 'unavailable')
})

test('missing danger level: below warning is still assessed; at or above warning is not given a category', () => {
  const below = assess(36.5, W, null, 'predicted')
  assert.equal(below.category, 'below_warning')
  assert.equal(below.vs_danger_m, null)
  assert.equal(below.statement, 'No warning-level exceedance indicated by this prediction. The predicted river level is 0.94 m below the warning threshold.')
  const above = assess(38, W, null, 'predicted')
  assert.equal(above.status, 'unavailable')
  assert.match(above.reason, /0\.56 m above the warning threshold, but no danger level/)
})

test('inconsistent thresholds (danger below warning) give no assessment', () => {
  assert.equal(assess(38, 38.5, 37.0, 'predicted').status, 'unavailable')
})

test('no probability or percentage is ever stated', () => {
  const texts = [DISCLAIMER, ...Object.values(LABEL)]
  for (const lvl of [30, W, 37.91, D, 40]) for (const s of ['predicted', 'observed']) {
    const a = assess(lvl, W, D, s); texts.push(a.status === 'assessed' ? a.statement : a.reason)
  }
  for (const t of texts) assert.doesNotMatch(t, /%|percent|probab|likel|chance/i)
})
