import { useEffect, useRef } from 'react'

const LINES = 7

/**
 * Page background: thin sound-wave lines along the lower part of the screen.
 * They flow as the page scrolls and swell near the pointer, like a voice being heard there.
 * Colours come from the theme tokens and update when the theme changes.
 * Drawn once, without motion, under reduced motion. Only redraws while something changes.
 */
export function Backdrop() {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const el = canvas.current
    const ctx = el?.getContext('2d')
    if (!el || !ctx) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = 0
    let h = 0
    let ink = '#18181b'
    let accent = '#c2234a'
    let px = 0.5 // pointer x, 0..1
    let swell = 0 // current pointer swell, eased toward target
    let target = 0
    let frame = 0

    const readColours = () => {
      const css = getComputedStyle(document.documentElement)
      ink = css.getPropertyValue('--color-ink').trim() || ink
      accent = css.getPropertyValue('--color-stamp').trim() || accent
    }
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      w = window.innerWidth
      h = window.innerHeight
      el.width = w * dpr
      el.height = h * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const draw = () => {
      frame = 0
      swell += (target - swell) * 0.08
      const phase = window.scrollY * 0.004
      ctx.clearRect(0, 0, w, h)
      const base = h * 0.78
      const gap = Math.max(10, h * 0.022)
      for (let i = 0; i < LINES; i++) {
        const y0 = base + (i - LINES / 2) * gap
        const isAccent = i === Math.floor(LINES / 2)
        ctx.beginPath()
        for (let x = 0; x <= w; x += 6) {
          const t = x / w
          // Envelope: quiet at the edges, louder in the middle, extra loud near the pointer.
          const env = Math.sin(Math.PI * t) ** 1.5
          const near = Math.exp(-(((t - px) * 6) ** 2)) * swell
          const amp = gap * (0.9 + 2.6 * near) * env
          const y =
            y0 +
            amp * Math.sin(t * 9 + phase * 1.3 + i * 0.6) * 0.6 +
            amp * Math.sin(t * 23 - phase * 2 + i) * 0.25 * (1 + near)
          if (x === 0) ctx.moveTo(x, y)
          else ctx.lineTo(x, y)
        }
        ctx.strokeStyle = isAccent ? accent : ink
        ctx.globalAlpha = isAccent ? 0.22 : 0.07 + 0.015 * (LINES / 2 - Math.abs(i - LINES / 2))
        ctx.lineWidth = isAccent ? 1.5 : 1
        ctx.stroke()
      }
      ctx.globalAlpha = 1
      if (!still && Math.abs(target - swell) > 0.002) schedule()
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(draw)
    }

    readColours()
    resize()
    draw()

    const onResize = () => {
      resize()
      schedule()
    }
    const onTheme = () => {
      readColours()
      schedule()
    }
    const onMove = (e: PointerEvent) => {
      px = e.clientX / w
      // Louder the closer the pointer is to the wave band.
      target = Math.max(0, 1 - Math.abs(e.clientY - h * 0.78) / (h * 0.6))
      schedule()
    }
    const onLeave = () => {
      target = 0
      schedule()
    }

    const themeWatch = new MutationObserver(onTheme)
    themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    const scheme = window.matchMedia('(prefers-color-scheme: dark)')
    scheme.addEventListener('change', onTheme)
    window.addEventListener('resize', onResize)
    if (!still) {
      window.addEventListener('scroll', schedule, { passive: true })
      window.addEventListener('pointermove', onMove, { passive: true })
      document.addEventListener('pointerleave', onLeave)
    }
    return () => {
      themeWatch.disconnect()
      scheme.removeEventListener('change', onTheme)
      window.removeEventListener('resize', onResize)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('pointermove', onMove)
      document.removeEventListener('pointerleave', onLeave)
      cancelAnimationFrame(frame)
    }
  }, [])

  return <canvas ref={canvas} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-full w-full" />
}
