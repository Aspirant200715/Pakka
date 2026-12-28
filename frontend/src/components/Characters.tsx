/**
 * Two illustrated people: a repair technician and a customer. Flat, warm, simple shapes.
 * Named parts (eyes, mouth, headphones) are animated by CSS classes and the scroll story.
 */

type Props = { className?: string; talking?: boolean; listening?: boolean; title?: string }

export function Technician({ className = '', talking = false, title = 'Repair technician' }: Props) {
  return (
    <svg viewBox="0 0 220 240" className={className} role="img" aria-label={title}>
      <defs>
        <clipPath id="tech-clip">
          <circle cx="110" cy="120" r="108" />
        </clipPath>
      </defs>
      <circle cx="110" cy="120" r="108" fill="var(--color-carbon)" />
      <g clipPath="url(#tech-clip)">
        {/* work shirt with pocket and a screwdriver */}
        <path d="M30 240c4-52 36-78 80-78s76 26 80 78Z" fill="#2c3a7a" />
        <path d="M92 168l18 22 18-22" fill="none" stroke="#1b2552" strokeWidth="5" strokeLinejoin="round" />
        <rect x="132" y="190" width="26" height="22" rx="3" fill="#24306a" />
        <rect x="138" y="176" width="5" height="22" rx="2" fill="#f0b65a" />
        <rect x="137" y="172" width="7" height="8" rx="2" fill="#c2234a" />
        {/* neck and head */}
        <path d="M96 140h28v28c0 8-28 8-28 0Z" fill="#8a5a3c" />
        <ellipse cx="110" cy="104" rx="42" ry="47" fill="#a06a46" />
        <ellipse cx="68" cy="108" rx="7" ry="11" fill="#93613f" />
        <ellipse cx="152" cy="108" rx="7" ry="11" fill="#93613f" />
        {/* cap */}
        <path d="M66 92c0-30 20-46 44-46s44 16 44 46c-28-8-60-8-88 0Z" fill="#1e2a63" />
        <path d="M118 88c18-3 38 0 52 8-12 4-32 4-52 0Z" fill="#162050" />
        <circle cx="110" cy="56" r="4" fill="#f0b65a" />
        {/* brows, eyes */}
        <path d="M86 98q9-6 18 0M116 98q9-6 18 0" stroke="#3a2416" strokeWidth="4" strokeLinecap="round" fill="none" />
        <g className="char-eyes" style={{ transformOrigin: '110px 110px' }}>
          <circle cx="95" cy="110" r="4.5" fill="#1f140c" />
          <circle cx="125" cy="110" r="4.5" fill="#1f140c" />
        </g>
        {/* moustache and mouth */}
        <path d="M96 128q14-9 28 0q-14 4-28 0Z" fill="#3a2416" />
        <g className={talking ? 'char-talk' : ''} style={{ transformOrigin: '110px 136px' }}>
          <path d="M100 134q10 9 20 0q-10 3-20 0Z" fill="#5a2a1e" />
        </g>
      </g>
    </svg>
  )
}

export function Customer({ className = '', listening = false, title = 'Customer' }: Props) {
  return (
    <svg viewBox="0 0 220 240" className={className} role="img" aria-label={title}>
      <defs>
        <clipPath id="cust-clip">
          <circle cx="110" cy="120" r="108" />
        </clipPath>
      </defs>
      <circle cx="110" cy="120" r="108" fill="var(--color-carbon)" />
      <g clipPath="url(#cust-clip)">
        {/* hair behind */}
        <ellipse cx="110" cy="104" rx="52" ry="58" fill="#20140f" />
        <circle cx="110" cy="44" r="18" fill="#20140f" />
        {/* kurta and dupatta */}
        <path d="M30 240c4-50 36-76 80-76s76 26 80 76Z" fill="#1f7a50" />
        <path d="M60 182c26 18 74 26 112 6l10 52H48Z" fill="#a86a12" opacity="0.9" />
        <path d="M100 166q10 14 20 0" fill="none" stroke="#155c3c" strokeWidth="4" />
        {/* neck and face */}
        <path d="M97 140h26v26c0 8-26 8-26 0Z" fill="#b07a55" />
        <ellipse cx="110" cy="106" rx="40" ry="45" fill="#c58c62" />
        <path d="M70 100c4-30 22-44 40-44s36 14 40 44c-12-16-26-24-40-24s-28 8-40 24Z" fill="#20140f" />
        {/* bindi, brows, eyes */}
        <circle cx="110" cy="92" r="3" fill="#c2234a" />
        <path d="M88 100q8-5 16 0M116 100q8-5 16 0" stroke="#20140f" strokeWidth="3.5" strokeLinecap="round" fill="none" />
        <g className="char-eyes" style={{ transformOrigin: '110px 112px' }}>
          <circle cx="96" cy="112" r="4.5" fill="#1f140c" />
          <circle cx="124" cy="112" r="4.5" fill="#1f140c" />
        </g>
        <path d="M100 132q10 8 20 0" stroke="#7a2e2a" strokeWidth="4" strokeLinecap="round" fill="none" />
        <circle cx="70" cy="122" r="4" fill="#f0b65a" />
        <circle cx="150" cy="122" r="4" fill="#f0b65a" />
        {/* headphones appear when she listens to the read-back */}
        <g className={`char-phones ${listening ? 'is-on' : ''}`}>
          <path d="M62 112c0-34 22-56 48-56s48 22 48 56" fill="none" stroke="var(--color-ink)" strokeWidth="7" strokeLinecap="round" />
          <rect x="54" y="104" width="18" height="30" rx="8" fill="var(--color-ink)" />
          <rect x="148" y="104" width="18" height="30" rx="8" fill="var(--color-ink)" />
        </g>
      </g>
    </svg>
  )
}

/** A small live-looking voice waveform. Pure CSS, paused under reduced motion. */
export function VoiceBars({ active = true, className = '' }: { active?: boolean; className?: string }) {
  return (
    <span aria-hidden className={`voice-bars ${active ? 'is-active' : ''} ${className}`}>
      {Array.from({ length: 9 }, (_, i) => (
        <span key={i} style={{ animationDelay: `${(i % 5) * 0.11}s` }} />
      ))}
    </span>
  )
}
