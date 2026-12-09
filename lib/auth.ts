import { randomBytes } from 'crypto'
import { betterAuth } from 'better-auth'
import { drizzleAdapter } from 'better-auth/adapters/drizzle'
import { db } from '@/lib/db'
import * as schema from '@/lib/db/schema'

const isProduction = process.env.NODE_ENV === 'production'
const isBuildStep = process.env.NEXT_PHASE === 'phase-production-build'
const defaultBaseUrl = process.env.BETTER_AUTH_URL || (isProduction ? (process.env.VERCEL_PROJECT_PRODUCTION_URL ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}` : process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : undefined) : 'http://localhost:3000')

/**
 * The session-signing secret must come from the environment. The previous hardcoded fallback was public
 * in the repository, so anyone could have forged sessions with it.
 * - Production server: refuse to start without BETTER_AUTH_SECRET.
 * - Development: use a random per-process secret (sessions end when the server restarts) and warn.
 * - `next build`: modules are evaluated without serving requests, so a throwaway value is acceptable.
 */
function resolveSecret(): string {
  const fromEnv = process.env.BETTER_AUTH_SECRET
  if (fromEnv && fromEnv.length >= 32 && fromEnv !== 'your-32-byte-hex-secret') return fromEnv
  if (isBuildStep) return randomBytes(32).toString('hex')
  if (isProduction) {
    throw new Error('BETTER_AUTH_SECRET is missing or too short (min 32 characters). Generate one with `openssl rand -hex 32`.')
  }
  console.warn('[auth] BETTER_AUTH_SECRET not set: using a random development secret. Sessions will not survive a restart.')
  return randomBytes(32).toString('hex')
}

export const auth = betterAuth({
  database: drizzleAdapter(db, {
    provider: 'pg',
    schema: {
      user: schema.user,
      session: schema.session,
      account: schema.account,
      verification: schema.verification,
    },
  }),
  secret: resolveSecret(),
  baseURL: defaultBaseUrl,
  emailAndPassword: { enabled: true, autoSignIn: true },
  trustedOrigins: [
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    ...(process.env.BETTER_AUTH_URL ? [process.env.BETTER_AUTH_URL] : []),
    ...(isProduction ? [
      ...(process.env.VERCEL_URL ? [`https://${process.env.VERCEL_URL}`] : []),
      ...(process.env.VERCEL_PROJECT_PRODUCTION_URL ? [`https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`] : [])
    ] : []),
  ],
  session: { expiresIn: 60 * 60 * 24 * 7, updateAge: 60 * 60 * 24 },
  advanced: {
    defaultCookieAttributes: {
      sameSite: 'lax',
      secure: isProduction,
      httpOnly: true,
    },
  },
})
