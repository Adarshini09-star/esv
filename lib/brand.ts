/** Product identity and small helpers shared by server and client components (plain module, no 'use client'). */
export const PRODUCT_NAME = 'TerraSense'
export const PRODUCT_TAGLINE = 'Historical Flood Intelligence and Decision-Support Platform'

/** Relative in-app path only (blocks open redirects such as //evil.example, https://..., /\\evil or javascript:). */
export function safeNext(raw: string | null | undefined, fallback = '/'): string {
  if (!raw || typeof raw !== 'string') return fallback
  return raw.startsWith('/') && !raw.startsWith('//') && !raw.includes('\\') && !/^\/[a-z]+:/i.test(raw) ? raw : fallback
}
