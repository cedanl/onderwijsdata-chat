// Controle na `vite build`: dist/licenties.md (build.license in vite.config.js) bestaat en noemt de pakketten die
// zeker in de bundel zitten. De app serveert het bestand op /licenties.md (frontend_static.py); de voet van de
// homepage linkt ernaar. Zonder overzicht leveren we MIT-code zonder de verplichte licentietekst.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

export const VERPLICHTE_PAKKETTEN = ['react', 'plotly.js', 'chart.js']

// Vite schrijft per pakket een kop `## <naam> - <versie> (<licentie>)`.
export function ontbrekendePakketten(tekst, pakketten = VERPLICHTE_PAKKETTEN) {
  const namen = new Set([...tekst.matchAll(/^## (\S+) - \S+ \(/gm)].map(m => m[1]))
  return pakketten.filter(p => !namen.has(p))
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const pad = join(fileURLToPath(new URL('..', import.meta.url)), 'dist', 'licenties.md')
  if (!existsSync(pad)) {
    console.error(`${pad} ontbreekt: zet build.license in vite.config.js en draai eerst vite build`)
    process.exit(1)
  }
  const ontbrekend = ontbrekendePakketten(readFileSync(pad, 'utf8'))
  if (ontbrekend.length) {
    console.error(`licenties.md noemt ${ontbrekend.join(', ')} niet`)
    process.exit(1)
  }
  console.log('licenties.md: overzicht van de gebundelde pakketten aanwezig')
}
