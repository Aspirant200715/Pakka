import { useId, useMemo, useState } from 'react'
import { suggest } from '../features/catalog'

/**
 * Text input with an accessible suggestion list (ARIA 1.2 combobox). Suggestions appear after
 * the first letter; arrow keys move, Enter or Tab accepts, Escape closes.
 */
export function SuggestInput({
  value,
  onChange,
  label,
  className = '',
}: {
  value: string
  onChange: (v: string) => void
  label: string
  className?: string
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const options = useMemo(() => (open ? suggest(value) : []), [open, value])
  const show = open && options.length > 0

  function choose(i: number) {
    onChange(options[i].label)
    setOpen(false)
  }

  return (
    <div className={`relative ${className}`}>
      <input
        role="combobox"
        aria-label={label}
        aria-expanded={show}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={show ? `${id}-opt-${active}` : undefined}
        autoComplete="off"
        value={value}
        maxLength={120}
        onChange={(e) => {
          onChange(e.target.value)
          setOpen(true)
          setActive(0)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (!show) return
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setActive((a) => (a + 1) % options.length)
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => (a - 1 + options.length) % options.length)
          } else if (e.key === 'Enter' || (e.key === 'Tab' && value.trim().length > 0)) {
            e.preventDefault()
            choose(active)
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
        className="min-h-11 w-full rounded-lg bg-paper px-3 font-medium ring-1 ring-inset ring-rule focus:ring-2 focus:ring-ink focus:outline-none"
      />
      {show && (
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          className="absolute inset-x-0 top-full z-20 mt-1 max-h-64 overflow-auto rounded-xl bg-slip py-1 shadow-[0_18px_40px_-16px_rgb(30_42_99/0.45)] ring-1 ring-rule"
        >
          {options.map((o, i) => (
            <li
              key={o.label}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(i)
              }}
              onMouseEnter={() => setActive(i)}
              className={`cursor-pointer px-3 py-2.5 ${i === active ? 'bg-carbon' : ''}`}
            >
              <Highlight text={o.label} query={value} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Highlight({ text, query }: { text: string; query: string }) {
  const i = text.toLowerCase().indexOf(query.trim().toLowerCase())
  if (!query.trim() || i < 0) return <span>{text}</span>
  return (
    <span>
      {text.slice(0, i)}
      <strong className="font-bold text-ink">{text.slice(i, i + query.trim().length)}</strong>
      {text.slice(i + query.trim().length)}
    </span>
  )
}
