import { boolean, integer, pgTable, serial, text, timestamp, unique } from 'drizzle-orm/pg-core'

export const user = pgTable('user', {
  id: text('id').primaryKey(),
  name: text('name').notNull(),
  email: text('email').notNull().unique(),
  emailVerified: boolean('emailVerified').notNull().default(false),
  image: text('image'),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
  updatedAt: timestamp('updatedAt').notNull().defaultNow(),
})

export const session = pgTable('session', {
  id: text('id').primaryKey(),
  expiresAt: timestamp('expiresAt').notNull(),
  token: text('token').notNull().unique(),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
  updatedAt: timestamp('updatedAt').notNull().defaultNow(),
  ipAddress: text('ipAddress'),
  userAgent: text('userAgent'),
  userId: text('userId').notNull().references(() => user.id, { onDelete: 'cascade' }),
})

export const account = pgTable('account', {
  id: text('id').primaryKey(),
  accountId: text('accountId').notNull(),
  providerId: text('providerId').notNull(),
  userId: text('userId').notNull().references(() => user.id, { onDelete: 'cascade' }),
  accessToken: text('accessToken'),
  refreshToken: text('refreshToken'),
  idToken: text('idToken'),
  accessTokenExpiresAt: timestamp('accessTokenExpiresAt'),
  refreshTokenExpiresAt: timestamp('refreshTokenExpiresAt'),
  scope: text('scope'),
  password: text('password'),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
  updatedAt: timestamp('updatedAt').notNull().defaultNow(),
})

export const verification = pgTable('verification', {
  id: text('id').primaryKey(),
  identifier: text('identifier').notNull(),
  value: text('value').notNull(),
  expiresAt: timestamp('expiresAt').notNull(),
  createdAt: timestamp('createdAt').defaultNow(),
  updatedAt: timestamp('updatedAt').defaultNow(),
})

export const savedReports = pgTable('saved_reports', {
  id: serial('id').primaryKey(),
  userId: text('userId').notNull().references(() => user.id, { onDelete: 'cascade' }),
  title: text('title').notNull(),
  location: text('location').notNull(),
  summary: text('summary').notNull(),
  category: text('category').notNull().default('Multi-Hazard'),
  riskLevel: text('riskLevel').notNull().default('Moderate'),
  riskScore: integer('riskScore').notNull().default(50),
  decision: text('decision').notNull().default('Monitor conditions'),
  recommendation: text('recommendation').notNull().default(''),
  metricsJson: text('metricsJson'),
  parametersJson: text('parametersJson'),
  // Phase 0: which data mode the report came from ('demo' | 'operational'; 'unknown' = saved before Phase 0),
  // the inputs that produced it, and the model version.
  dataMode: text('dataMode').notNull().default('unknown'),
  inputsJson: text('inputsJson'),
  modelVersion: text('modelVersion'),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
  updatedAt: timestamp('updatedAt').notNull().defaultNow(),
})

export const schema = { user, session, account, verification, savedReports }
export type SavedReport = typeof savedReports.$inferSelect
export type NewSavedReport = typeof savedReports.$inferInsert

/**
 * A signed-in user's record that they have seen an alert. Kept, never edited. Acknowledging notifies no one.
 * alertId is the backend's deterministic id ("<station>:<rule>").
 */
export const alertAcknowledgements = pgTable('alert_acknowledgements', {
  id: serial('id').primaryKey(),
  userId: text('userId').notNull().references(() => user.id, { onDelete: 'cascade' }),
  alertId: text('alertId').notNull(),
  stationId: text('stationId').notNull(),
  ruleId: text('ruleId').notNull(),
  dataMode: text('dataMode').notNull(),
  note: text('note'),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
}, (t) => [unique('alert_acknowledgements_userId_alertId_dataMode_key').on(t.userId, t.alertId, t.dataMode)])

/**
 * Stage 8: a signed-in user's saved snapshot of a research station or event page, exactly as the research API returned it,
 * with the data versions (file hashes, classification, config) it came from. No score/level columns and no inventing
 * defaults: missing values stay null inside the snapshot. Additive table (scripts/migrations/2026-11-29_stage8_research_reports.sql).
 */
export const researchReports = pgTable('research_reports', {
  id: serial('id').primaryKey(),
  userId: text('userId').notNull().references(() => user.id, { onDelete: 'cascade' }),
  kind: text('kind').notNull(),                 // 'station' | 'event' (CHECK constraint in SQL)
  targetId: text('targetId').notNull(),
  title: text('title').notNull(),
  note: text('note'),
  snapshotJson: text('snapshotJson').notNull(),
  dataVersionsJson: text('dataVersionsJson').notNull(),
  createdAt: timestamp('createdAt').notNull().defaultNow(),
})
export type ResearchReport = typeof researchReports.$inferSelect
