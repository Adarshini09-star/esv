import { Analytics } from '@vercel/analytics/next'
import type { Metadata, Viewport } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'TerraSense — Historical Flood Intelligence and Decision-Support Platform',
  description: 'An interactive platform for analysing historical flood events, station-level severity patterns and rainfall characteristics across India. Historical records and experimental estimates only; not a flood-warning service.',
  keywords: ['historical flood analysis', 'INDOFLOODS', 'decision support', 'TerraSense', 'India'],
}

export const viewport: Viewport = {
  themeColor: '#0d7a73',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `
              try {
                const storedTheme = localStorage.getItem('terrasense-theme');
                const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
                if (storedTheme === 'dark' || (!storedTheme && prefersDark)) {
                  document.documentElement.classList.add('dark');
                } else {
                  document.documentElement.classList.remove('dark');
                }
              } catch (_) {}
            `,
          }}
        />
      </head>
      <body className="antialiased min-h-screen">
        {children}
        {process.env.VERCEL && <Analytics />}
      </body>
    </html>
  )
}
