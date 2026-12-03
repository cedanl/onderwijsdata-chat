import FiguurTabel from './FiguurTabel'
import { waardenNaam } from '../figuurTabel'

// De waarden onder een grafiek, standaard ingeklapt (#664): op een telefoon is een tooltip de enige weg naar een
// waarde, en een schermlezer kreeg per reeks alleen de eerste en laatste (#588). `titel` is de titel van de grafiek:
// de regio van de tabel heet ernaar (#1363), want met alle tabellen open waren het anders allemaal regio's "Tabel".
export default function WaardenTabel({ tabel, titel }) {
  return (
    <details className="waarden-details">
      <summary>Toon de waarden</summary>
      <FiguurTabel tabel={tabel} label={waardenNaam(titel)} />
    </details>
  )
}
