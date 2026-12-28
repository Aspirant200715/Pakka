import { useEffect, useRef } from 'react'

/** Live microphone level as moving bars, drawn from an AnalyserNode on the recording stream. */
export function LiveWave({ stream, className = '' }: { stream: MediaStream | null; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (!stream || !canvas.current) return
    const ctx = new AudioContext()
    const analyser = ctx.createAnalyser()
    analyser.fftSize = 512
    ctx.createMediaStreamSource(stream).connect(analyser)
    const data = new Uint8Array(analyser.fftSize)
    const history: number[] = []
    let raf = 0
    const draw = () => {
      const c = canvas.current
      if (!c) return
      analyser.getByteTimeDomainData(data)
      let peak = 0
      for (const v of data) peak = Math.max(peak, Math.abs(v - 128) / 128)
      history.push(peak)
      const bars = 48
      while (history.length > bars) history.shift()
      const g = c.getContext('2d')!
      const { width, height } = c
      g.clearRect(0, 0, width, height)
      g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--color-stamp').trim() || '#c2234a'
      const w = width / bars
      history.forEach((v, i) => {
        const h = Math.max(3, Math.min(1, v * 2.2) * height)
        g.fillRect(i * w + 1, (height - h) / 2, w - 2, h)
      })
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => {
      cancelAnimationFrame(raf)
      ctx.close()
    }
  }, [stream])
  return <canvas ref={canvas} width={384} height={64} aria-hidden className={`h-16 w-full max-w-sm ${className}`} />
}
