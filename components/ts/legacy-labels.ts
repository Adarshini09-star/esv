/**
 * Stage 6 final review (Decision 3): wording for the legacy Phase 0 dashboard, so it can never read as an
 * operational flood-warning system. Functionality is unchanged; only labels, the disclaimer and navigation placement.
 */
export type LegacyMode = 'demo' | 'operational'

export const LEGACY = {
  brand: { demo: 'Legacy Phase 0 Demo', operational: 'Legacy Phase 0 dashboard' },
  alerts: { demo: 'Simulated Demo Alerts', operational: 'Alerts (no operational data connected)' },
  scenarios: { demo: 'Simulated Scenario Views', operational: 'Scenario views (no forecast model)' },
  disclaimerTitle: 'Legacy Phase 0 Demo: simulated, not real data.',
  disclaimer:
    'The sites, readings, thresholds, alerts and scenario views on these pages are fictional or simulated, and the model that once scored them was trained on synthetic data and is now quarantined: it no longer produces any score. ' +
    'This demo is not connected to the historical research data and is not a flood-warning system. Nothing here is an observation or a forecast.',
  researchCta: 'Back to the TerraSense platform',
  sectionTitle: 'Legacy Demo',
} as const

export const alertsLabel = (m: LegacyMode) => LEGACY.alerts[m]
export const scenariosLabel = (m: LegacyMode) => LEGACY.scenarios[m]
