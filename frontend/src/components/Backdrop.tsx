import { useEffect, useRef } from 'react'

/**
 * Page background: soft colour glows under a doodle wallpaper of microphones, bills, phones, stamps and script letters
 * (public/bg/doodles.svg, used as a mask so it takes the theme's ink colour).
 * It drifts slowly with scroll and leans a little toward the pointer. Static under reduced motion.
 */
export function Backdrop() {
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = root.current
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    let lean = { x: 0, y: 0 }
    const paint = () => {
      frame = 0
      el.style.setProperty('--dx', `${lean.x}px`)
      el.style.setProperty('--dy', `${lean.y - window.scrollY * 0.12}px`)
      el.style.setProperty('--gy', `${Math.max(-120, -window.scrollY * 0.05)}px`)
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(paint)
    }
    const onMove = (e: PointerEvent) => {
      lean = { x: (e.clientX / window.innerWidth - 0.5) * -16, y: (e.clientY / window.innerHeight - 0.5) * -16 }
      schedule()
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('scroll', schedule, { passive: true })
    return () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('scroll', schedule)
      cancelAnimationFrame(frame)
    }
  }, [])

  return (
    <div ref={root} aria-hidden className="pointer-events-none fixed inset-0 -z-10">
      <div className="glow absolute inset-x-0 -top-0 -bottom-32" />
      <div className="doodles absolute inset-0" />
    </div>
  )
}
