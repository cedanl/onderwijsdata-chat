import TabelScroll from './TabelScroll'
import { waardenNaam } from '../figuurTabel'

// signDisplay 'negative': een waarde die op nul afrondt (-0, -0,0004) toont als "0", nooit als "-0" (#1101).
const GETAL = new Intl.NumberFormat('nl-NL', { signDisplay: 'negative' })

// Een waarde als getal in Nederlandse notatie; een label (x, reeks) blijft zoals het staat: 2020 is geen 2.020. Een
// waarde waarin een onderdrukte cel valt, is een ondergrens: "≥ 1.234" (#1261), zoals de hover "ten minste" zegt. Een
// tabel met `ondergrensTekst` zet die tekst ervoor ("ten minste ", de tabellen van de dashboards).
function cel(waarde, isLabel, ondergrens, ondergrensTekst = '≥ ') {
  if (typeof waarde !== 'number' || isLabel) return String(waarde ?? '')
  return ondergrens ? `${ondergrensTekst}${GETAL.format(waarde)}` : GETAL.format(waarde)
}

// De tabel uit figuurTabel.js (#664), ook die van een kaart die niet getekend is (#632). `titel` wordt het
// bijschrift; `label` de naam van de regio, anders afgeleid van de titel.
// Een kolom in `tabel.tekstkolommen` (metToelichting) is tekst, geen waarde: zoals een label, links uitgelijnd.
export default function FiguurTabel({ tabel, titel, label = waardenNaam(titel) }) {
  const isTekst = i => i < tabel.labels || Boolean(tabel.tekstkolommen?.has(i))
  return (
    <TabelScroll className="figuur-tabel" label={label}>
      {titel && <caption>{titel}</caption>}
      <thead>
        <tr>{tabel.kolommen.map((k, i) => <th key={i} scope="col" className={isTekst(i) ? undefined : 'getal'}>{k}</th>)}</tr>
      </thead>
      <tbody>
        {tabel.rijen.map((rij, r) => (
          <tr key={r}>
            {rij.map((waarde, i) => (
              <td key={i} className={isTekst(i) ? undefined : 'getal'}>
                {cel(waarde, isTekst(i), tabel.ondergrens?.has(`${r}:${i}`), tabel.ondergrensTekst)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </TabelScroll>
  )
}
