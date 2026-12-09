import Link from 'next/link'
import { redirect } from 'next/navigation'
import { headers } from 'next/headers'
import { auth } from '@/lib/auth'
import { AuthForm } from '@/components/auth-form'
import { AuthFrame } from '@/components/platform/auth-frame'
import { safeNext } from '@/lib/brand'

export const metadata = { title: 'Create an account · TerraSense' }

export default async function SignUpPage({ searchParams }: { searchParams: Promise<{ next?: string | string[] }> }) {
  const raw = (await searchParams)?.next
  const next = safeNext(Array.isArray(raw) ? raw[0] : raw, '/reports')
  try {
    const session = await auth.api.getSession({ headers: await headers() })
    if (session?.user) redirect(next)
  } catch (e) {
    if ((e as any)?.digest?.startsWith?.('NEXT_REDIRECT')) throw e
    // If the session check fails, stay on the sign-up page without crashing
  }
  return (
    <AuthFrame title="Create an account" lead="An account lets you save station and event reports. Everything else works without one.">
      <AuthForm mode="sign-up" next={next} />
      <p className="border-t border-line pt-4 text-center text-[13px] text-ink-2">
        Already have an account? <Link className="font-semibold text-ink underline underline-offset-2" href={`/sign-in?next=${encodeURIComponent(next)}`}>Sign in</Link>
      </p>
    </AuthFrame>
  )
}
