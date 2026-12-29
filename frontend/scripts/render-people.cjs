// Renders the Open Peeps figures (CC0, via react-peeps) to static SVGs in public/people.
// Run with `node scripts/render-people.cjs` after changing the cast. The app ships only the SVGs.
const fs = require('node:fs')
const path = require('node:path')
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')
const Peep = require('react-peeps').default

const CAST = {
  ravi: { body: 'Explaining', face: 'Explaining', hair: 'ShortScratch', facialHair: 'MoustacheThin' },
  meera: { body: 'Device', face: 'Smile', hair: 'Long' },
  harpreet: { body: 'ButtonShirt', face: 'SmileBig', hair: 'Turban', facialHair: 'FullMajestic' },
  lakshmi: { body: 'Paper', face: 'Smile', hair: 'GrayBun', accessory: 'GlassRound' },
  imran: { body: 'PocketShirt', face: 'Calm', hair: 'Short', facialHair: 'Goatee' },
}

const out = path.join(__dirname, '..', 'public', 'people')
fs.mkdirSync(out, { recursive: true })
for (const [name, props] of Object.entries(CAST)) {
  const svg = renderToStaticMarkup(
    React.createElement(Peep, { style: { width: 600, height: 600 }, strokeColor: '#18181b', backgroundColor: '#ffffff', ...props }),
  )
    .replace('style="width:600px;height:600px" ', 'xmlns="http://www.w3.org/2000/svg" ')
    .replace(/(\d+\.\d{2})\d+/g, '$1')
  fs.writeFileSync(path.join(out, `${name}.svg`), svg)
}
console.log(`Rendered ${Object.keys(CAST).length} figures to ${out}`)
