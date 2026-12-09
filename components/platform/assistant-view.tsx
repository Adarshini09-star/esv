'use client'

import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { PlatformShell } from './shell'
import { askAssistant } from '@/lib/assistant-api'

type Message = { role: 'user' | 'assistant'; text: string }

export function AssistantView() {
  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')
  const [gaugeId, setGaugeId] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function sendQuestion(e: React.FormEvent) {
    e.preventDefault()
    const message = question.trim()
    if (!message || loading) return

    setMessages(prev => [...prev, { role: 'user', text: message }])
    setQuestion('')
    setError('')
    setLoading(true)

    try {
      const answer = await askAssistant(message, gaugeId.trim() || null)
      setMessages(prev => [...prev, { role: 'assistant', text: answer }])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach the assistant.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <PlatformShell current="assistant" wide={false}>
      <section className="space-y-2">
        <p className="text-sm font-semibold text-ink-2">TerraSense AI Research Assistant</p>
        <h1 className="font-display text-3xl font-semibold text-ink">Explore the historical flood record</h1>
        <p className="text-sm leading-6 text-ink-2">
          Ask questions about historical INDOFLOODS records, station histories and the experimental research model.
        </p>
      </section>

      <div className="rounded-xl border border-line bg-card p-4 text-sm leading-6 text-ink-2">
        This assistant interprets historical research data only. It does not monitor live conditions, issue alerts or predict future floods.
      </div>

      <section className="space-y-4 rounded-2xl border border-line bg-card p-4 sm:p-5" aria-label="Chat with the research assistant">
        {messages.length === 0 ? (
          <div className="py-8 text-center">
            <h2 className="font-display text-xl font-semibold text-ink">What would you like to understand?</h2>
            <p className="mt-2 text-sm text-ink-2">For example: “Explain how the historical severe-flood rate is calculated.”</p>
          </div>
        ) : (
          <div className="max-h-[55vh] space-y-4 overflow-y-auto" aria-live="polite">
            {messages.map((item, index) => (
              <div key={index} className={`rounded-xl p-3 text-sm leading-6 ${item.role === 'user' ? 'ml-6 bg-card-2 text-ink' : 'mr-3 border border-line bg-page text-ink'}`}>
                <p className="mb-1 text-xs font-semibold text-ink-2">{item.role === 'user' ? 'You' : 'TerraSense Assistant'}</p>
                {item.role === 'assistant' ? (
  <div className="space-y-3 break-words">
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        h1: ({ ...props }) => <h1 className="text-xl font-semibold mt-4 mb-2" {...props} />,
        h2: ({ ...props }) => <h2 className="text-lg font-semibold mt-4 mb-2" {...props} />,
        h3: ({ ...props }) => <h3 className="text-base font-semibold mt-3 mb-1" {...props} />,
        p: ({ ...props }) => <p className="my-2 leading-7" {...props} />,
        ul: ({ ...props }) => <ul className="list-disc pl-6 space-y-1 my-2" {...props} />,
        ol: ({ ...props }) => <ol className="list-decimal pl-6 space-y-1 my-2" {...props} />,
        li: ({ ...props }) => <li className="pl-1" {...props} />,
        strong: ({ ...props }) => <strong className="font-semibold" {...props} />,
        table: ({ ...props }) => (
          <div className="my-3 overflow-x-auto">
            <table className="w-full border-collapse text-sm" {...props} />
          </div>
        ),
        th: ({ ...props }) => <th className="border border-line px-3 py-2 text-left font-semibold" {...props} />,
        td: ({ ...props }) => <td className="border border-line px-3 py-2 align-top" {...props} />,
        blockquote: ({ ...props }) => <blockquote className="border-l-2 border-line-strong pl-3 italic my-3" {...props} />,
        code: ({ ...props }) => <code className="rounded bg-card-2 px-1 py-0.5 text-sm" {...props} />,
        hr: () => <hr className="border-line my-4" />,
      }}
    >
      {item.text.replace(/\\([*#|.])/g, '$1')}
    </ReactMarkdown>
  </div>
) : (
  <p className="whitespace-pre-wrap">{item.text}</p>
)}
              </div>
            ))}
          </div>
        )}

        <form onSubmit={sendQuestion} className="space-y-3 border-t border-line pt-4">
          <label className="block text-sm font-medium text-ink" htmlFor="gauge-id">Optional station gauge ID</label>
          <input id="gauge-id" value={gaugeId} onChange={e => setGaugeId(e.target.value)}
            maxLength={5} inputMode="numeric" placeholder="e.g. 32"
            className="w-full rounded-lg border border-line-strong bg-page px-3 py-2 text-sm text-ink" />
          <label className="block text-sm font-medium text-ink" htmlFor="assistant-question">Your question</label>
          <textarea id="assistant-question" value={question} onChange={e => setQuestion(e.target.value)}
            rows={3} maxLength={1500} required placeholder="Ask about historical flood events, stations or model limitations..."
            className="w-full rounded-lg border border-line-strong bg-page px-3 py-2 text-sm text-ink" />
          {error && <p role="alert" className="text-sm text-ink">{error}</p>}
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-ink-2">Answers are generated from the available research context.</p>
            <button type="submit" disabled={loading || !question.trim()}
              className="rounded-lg bg-ink px-5 py-2.5 text-sm font-semibold text-page disabled:cursor-not-allowed disabled:opacity-50">
              {loading ? 'Thinking...' : 'Send question'}
            </button>
          </div>
        </form>
      </section>
    </PlatformShell>
  )
}
