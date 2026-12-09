/**
 * Client for the AI Research Assistant (FastAPI POST /ai/chat through the /api/py proxy). The Groq key stays on the
 * backend; the browser only sends the question and an optional gauge id. Same request and messages as before.
 */
export async function askAssistant(message: string, gaugeId: string | null): Promise<string> {
  const response = await fetch('/api/py/ai/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, gauge_id: gaugeId }),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || data.message || 'The assistant could not answer. Please try again.')
  return data.answer
}
