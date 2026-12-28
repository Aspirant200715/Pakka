// Builds the page background tile: small line icons and script letters scattered on a 360px square.
// Run with `node scripts/render-doodles.cjs`. Output is used as a CSS mask, so only shape matters.
const fs = require('node:fs')
const path = require('node:path')
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')
const icons = require('lucide-react')
// Letter outlines (Noto Sans, OFL) so the tile never depends on fonts installed on the device.
const LETTERS = require('./doodle-letters.json')

const SIZE = 360
// Icons and letters cycle across a 6 x 6 grid with fixed jitter, so the tile is dense but not mechanical.
const NAMES = ['Mic', 'ReceiptText', 'ಕ', 'IndianRupee', 'Smartphone', 'क', 'Stamp', 'AudioLines', 'ক', 'MessageCircle',
  'Wrench', 'క', 'Laptop', 'BadgeCheck', 'ક', 'Receipt', 'Headphones', 'A', 'FileText', 'Calculator', 'Languages']
const GRID = 6
const CELL = SIZE / GRID
// Deterministic pseudo-random numbers so every build produces the same tile.
let seed = 7
const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
const ITEMS = []
for (let row = 0; row < GRID; row++) {
  for (let col = 0; col < GRID; col++) {
    const size = 18 + Math.round(rand() * 8)
    const x = col * CELL + (row % 2 ? CELL / 2 : 0) + (rand() - 0.5) * 14
    const y = row * CELL + (rand() - 0.5) * 12 + 6
    ITEMS.push([NAMES[(row * GRID + col * 5) % NAMES.length], Math.round(((x % SIZE) + SIZE) % SIZE - 4), Math.round(y), Math.round((rand() - 0.5) * 40), size])
  }
}

const parts = ITEMS.map(([name, x, y, rot, size]) => {
  const t = `translate(${x} ${y}) rotate(${rot} ${size / 2} ${size / 2})`
  if (icons[name]) {
    const svg = renderToStaticMarkup(React.createElement(icons[name], { size, color: '#000', strokeWidth: 1.6 }))
    return `<g transform="${t}">${svg}</g>`
  }
  const letter = LETTERS[name]
  if (!letter) throw new Error(`No icon or letter outline for ${name}`)
  return `<g transform="${t}"><path transform="translate(0 ${size * 0.8}) scale(${size})" d="${letter.d}" fill="#000"/></g>`
})

const out = path.join(__dirname, '..', 'public', 'bg')
fs.mkdirSync(out, { recursive: true })
fs.writeFileSync(
  path.join(out, 'doodles.svg'),
  `<svg xmlns="http://www.w3.org/2000/svg" width="${SIZE}" height="${SIZE}" viewBox="0 0 ${SIZE} ${SIZE}">${parts.join('')}</svg>`,
)
console.log(`Wrote ${ITEMS.length} doodles to ${out}/doodles.svg`)
