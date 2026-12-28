import { Moon, Sun } from 'lucide-react'
import { useEffect, useState } from 'react'

type Theme = 'light' | 'dark'

function current(): Theme {
  const set = document.documentElement.dataset.theme
  if (set === 'light' || set === 'dark') return set
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

/** Light / dark switch. Starts from the device setting; an explicit choice is remembered per viewer. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(current)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    try {
      localStorage.setItem('pakka.theme', next)
    } catch {
      /* storage blocked: the choice lasts for this page view */
    }
  }

  const label = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  const Icon = theme === 'dark' ? Sun : Moon
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="grid size-10 place-items-center rounded-full bg-slip text-ink shadow-[inset_0_0_0_1.5px_var(--color-rule),0_2px_0_0_var(--color-rule)] transition hover:shadow-[inset_0_0_0_1.5px_var(--color-ink-faint),0_2px_0_0_var(--color-ink-faint)] active:translate-y-0.5 active:shadow-[inset_0_0_0_1.5px_var(--color-ink-faint)]"
    >
      <Icon aria-hidden className="size-5" />
    </button>
  )
}
