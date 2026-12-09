import { NextRequest, NextResponse } from 'next/server'

/**
 * Pure proxy to the FastAPI backend. It forwards the request and returns FastAPI's status and body.
 * It has no data of its own: if FastAPI cannot be reached, it returns 503 and the dashboard shows that
 * the backend is unavailable. (Before Phase 0 this file served hardcoded values and a hand-tuned
 * imitation of the model when the backend did not answer.)
 */
const FASTAPI_URL = process.env.FASTAPI_URL || 'http://127.0.0.1:8000'
const TIMEOUT_MS = 10_000
const ALLOWED_PATH = /^[a-z0-9/_-]+$/i

async function proxy(request: NextRequest, slug: string[]): Promise<NextResponse> {
  const path = slug.join('/')
  if (!ALLOWED_PATH.test(path)) {
    return NextResponse.json({ error: 'invalid_path' }, { status: 400 })
  }

  const init: RequestInit = {
    method: request.method,
    headers: { 'Content-Type': request.headers.get('Content-Type') || 'application/json' },
    signal: AbortSignal.timeout(TIMEOUT_MS),
    cache: 'no-store',
  }
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    init.body = await request.text()
  }

  let upstream: Response
  try {
    upstream = await fetch(`${FASTAPI_URL}/${path}${request.nextUrl.search}`, init)
  } catch {
    return NextResponse.json(
      { error: 'backend_unavailable', message: 'The analysis backend could not be reached. No values are shown.' },
      { status: 503 },
    )
  }

  const text = await upstream.text()
  return new NextResponse(text, {
    status: upstream.status,
    headers: { 'Content-Type': upstream.headers.get('Content-Type') || 'application/json', 'Cache-Control': 'no-store' },
  })
}

type Ctx = { params: Promise<{ slug: string[] }> }

export async function GET(request: NextRequest, { params }: Ctx) {
  return proxy(request, (await params).slug)
}

export async function POST(request: NextRequest, { params }: Ctx) {
  return proxy(request, (await params).slug)
}
