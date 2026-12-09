/**
 * Header illustration: hills, a forest edge, a river and a rain cloud, with a small gauge post on the bank.
 * Decorative only (aria-hidden); it never stands in for data.
 */
export function Landscape({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 420 150" className={className} aria-hidden focusable="false">
      {/* far hills */}
      <path d="M0 96 C 50 62, 92 70, 140 84 S 238 52, 300 70 S 392 66, 420 78 L420 150 L0 150 Z" fill="var(--ts-sage)" opacity="0.55" />
      {/* near hill */}
      <path d="M0 116 C 64 92, 128 100, 186 110 S 300 92, 420 104 L420 150 L0 150 Z" fill="var(--ts-forest)" opacity="0.9" />
      {/* river */}
      <path d="M150 150 C 176 134, 214 128, 236 120 S 300 110, 342 112 S 400 118, 420 116 L420 124 C 396 126, 360 120, 330 122 S 262 132, 240 138 S 206 150, 196 150 Z" fill="var(--ts-card)" opacity="0.92" />
      <path d="M232 133 q 8 -3 16 0 M268 124 q 8 -3 16 0 M318 118 q 7 -2 14 0" stroke="var(--ts-sage)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      {/* forest edge */}
      {[18, 34, 52, 70, 92, 110].map((x, i) => (
        <g key={x} transform={`translate(${x} ${98 - (i % 3) * 5})`}>
          <path d={`M0 22 L9 0 L18 22 Z`} fill="var(--ts-olive)" />
          <rect x="8" y="22" width="2" height="6" fill="var(--ts-olive)" />
        </g>
      ))}
      {/* gauge post on the bank */}
      <g transform="translate(206 96)">
        <rect x="0" y="0" width="6" height="30" rx="1" fill="var(--ts-card)" stroke="var(--ts-olive)" strokeWidth="1" />
        {[3, 11, 19].map(yy => <rect key={yy} x="0.5" y={yy} width="3.5" height="3" fill="var(--ts-terracotta)" />)}
      </g>
      {/* rain cloud */}
      <g transform="translate(300 18)">
        <path d="M14 30 a12 12 0 0 1 4 -23 a16 16 0 0 1 30 -2 a11 11 0 0 1 6 25 Z" fill="var(--ts-card)" stroke="var(--ts-line-strong)" strokeWidth="1" />
        {[16, 28, 40].map((x, i) => (
          <path key={x} d={`M${x} ${38 + (i % 2) * 6} l-3 8`} stroke="var(--ts-forest)" strokeWidth="1.8" strokeLinecap="round" opacity="0.7" />
        ))}
      </g>
    </svg>
  )
}
