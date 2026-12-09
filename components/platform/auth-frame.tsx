import { Landmark } from 'lucide-react'
import { PRODUCT_NAME, PRODUCT_TAGLINE } from '@/lib/brand'

/** Shared frame for the sign-in and sign-up pages, in the platform's own tokens (light and dark). */
export function AuthFrame({ title, lead, children }: { title: string; lead: string; children: React.ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-page p-6">
      <div className="w-full max-w-md space-y-6">
        <a href="/" className="flex items-center justify-center gap-3 rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink" data-testid="auth-brand">
          <Landmark size={24} className="text-ink" aria-hidden />
          <span>
            <span className="block font-display text-[20px] font-bold leading-tight text-ink">{PRODUCT_NAME}</span>
            <span className="block text-[12px] leading-tight text-ink-2">{PRODUCT_TAGLINE}</span>
          </span>
        </a>
        <section className="space-y-5 rounded-2xl border border-line bg-card p-7">
          <div>
            <h1 className="font-display text-[22px] font-semibold text-ink">{title}</h1>
            <p className="mt-1 text-[13.5px] leading-6 text-ink-2">{lead}</p>
          </div>
          {children}
        </section>
        <p className="text-center text-[13px] text-ink-2"><a href="/" className="underline underline-offset-2 hover:text-ink">Continue without an account</a></p>
      </div>
    </main>
  )
}
