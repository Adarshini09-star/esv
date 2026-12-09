'use client'

import { FormEvent, useState } from 'react'
import { useRouter } from 'next/navigation'
import { authClient } from '@/lib/auth-client'
import { Lock, Mail, User, ArrowRight, Loader2, AlertCircle } from 'lucide-react'
import { safeNext } from '@/lib/brand'

export function AuthForm({ mode, next = '/reports' }: { mode: 'sign-in' | 'sign-up'; next?: string }) {
  const router = useRouter()
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setPending(true)

    try {
      const result = mode === 'sign-up'
        ? await authClient.signUp.email({ name: name.trim(), email: email.trim(), password })
        : await authClient.signIn.email({ email: email.trim(), password })

      setPending(false)
      if (result.error) {
        setError(result.error.message || 'Authentication failed. Please check your credentials and try again.')
        return
      }

      router.push(safeNext(next, '/reports'))   // in-app path only (validated again here)
      router.refresh()
    } catch (err: any) {
      setPending(false)
      setError(err?.message || 'A network error occurred. Please try again.')
    }
  }


  return (
    <form onSubmit={submit} className="space-y-4">
      {mode === 'sign-up' && (
        <div>
          <label htmlFor="auth-name" className="mb-1.5 block text-[13px] font-semibold text-ink">
            Full name
          </label>
          <div className="relative">
            <User size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-2" aria-hidden />
            <input
              id="auth-name"
              name="name"
              autoComplete="name"
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="Your name"
              required
              className="w-full rounded-xl border border-line-strong bg-card pl-10 pr-4 py-2.5 text-sm text-ink placeholder:text-ink-2 outline-none transition focus:border-ink focus:ring-2 focus:ring-ink/20"
            />
          </div>
        </div>
      )}

      <div>
        <label htmlFor="auth-email" className="mb-1.5 block text-[13px] font-semibold text-ink">
          Email address
        </label>
        <div className="relative">
          <Mail size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-2" aria-hidden />
          <input
            id="auth-email"
            name="email"
            autoComplete="email"
            type="email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            placeholder="you@example.org"
            required
            className="w-full rounded-xl border border-line-strong bg-card pl-10 pr-4 py-2.5 text-sm text-ink placeholder:text-ink-2 outline-none transition focus:border-ink focus:ring-2 focus:ring-ink/20"
          />
        </div>
      </div>

      <div>
        <label htmlFor="auth-password" className="mb-1.5 block text-[13px] font-semibold text-ink">
          Password
        </label>
        <div className="relative">
          <Lock size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink-2" aria-hidden />
          <input
            id="auth-password"
            name="password"
            autoComplete={mode === 'sign-up' ? 'new-password' : 'current-password'}
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            minLength={8}
            required
            className="w-full rounded-xl border border-line-strong bg-card pl-10 pr-4 py-2.5 text-sm text-ink placeholder:text-ink-2 outline-none transition focus:border-ink focus:ring-2 focus:ring-ink/20"
          />
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2.5 rounded-xl border border-ink/50 bg-card-2 p-3 text-[13px] font-medium text-ink">
          <AlertCircle size={16} className="shrink-0 mt-0.5" aria-hidden />
          <span>{error}</span>
        </div>
      )}

      <button
        type="submit"
        disabled={pending}
        className="w-full flex items-center justify-center gap-2 rounded-xl bg-ink px-4 py-2.5 text-sm font-semibold text-card transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
      >
        {pending ? (
          <>
            <Loader2 size={16} className="animate-spin" aria-hidden />
            <span>{mode === 'sign-up' ? 'Creating account…' : 'Signing in…'}</span>
          </>
        ) : (
          <>
            <span>{mode === 'sign-up' ? 'Create account' : 'Sign in'}</span>
            <ArrowRight size={16} aria-hidden />
          </>
        )}
      </button>
    </form>
  )
}
