import { stukken, wachtAttributen, WACHT_TEKEN } from '../getalWacht'

// Platte tekst waarin elk getal dat nog op de controle wacht een "…" is (#1254), zoals rehypeGetalWacht in markdown.
// `afgebroken`: het antwoord brak af voor de controle; de "…" wacht dan niet meer en heet "getal niet gecontroleerd".
export default function WachtTekst({ tekst, regel, afgebroken = false }) {
  const { label, busy } = wachtAttributen(afgebroken)
  return stukken(tekst || '', regel).map((stuk, i) => (stuk.wacht
    ? <span key={i} className="getal-wacht" role="img" aria-label={label} aria-busy={busy} style={{ width: `${stuk.wacht}ch` }}>{WACHT_TEKEN}</span>
    : stuk.tekst))
}
