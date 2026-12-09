/** @type {import('next').NextConfig} */
const nextConfig = {
  // Type errors now fail the build (previously ignored).
  images: {
    unoptimized: true,
  },
  // The /api/py/* rewrite was removed: it overrode app/api/py/[...slug]/route.ts, so the route handler
  // is now the single path to FastAPI and controls the "backend unavailable" response.

  // Stage 8: earlier addresses keep working. Query strings are passed through (/research?station=739 -> /stations?station=739).
  async redirects() {
    return [
      { source: '/research', destination: '/stations', permanent: true },
      { source: '/research/limitations', destination: '/model#limitations', permanent: true },
      { source: '/demo', destination: '/legacy/demo', permanent: true },
    ]
  },
}

export default nextConfig
