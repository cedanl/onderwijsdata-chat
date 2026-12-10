// De inhoudsopgave van een dashboard (#1507, #1539): één regel sprongkoppelingen naar de hoofdsecties (h2), onder de
// samenvatting en boven de eerste sectie. Elk dashboard geeft zijn secties mee als [{ id, titel, toon }]; een sectie
// met `toon: false` rendert niet of heeft geen data (geen Toelating zonder numerus fixus, geen ROA als ROA niet laadde)
// en krijgt geen link. Pas vanaf MIN_SECTIES secties staat er een inhoudsopgave: bij minder is scrollen korter dan
// zoeken in een lijst.
//
// Het dashboard scrolt in `.wb-viewer-content`, niet in het venster: een gewone #anker-link scrolt daar niet goed en
// zet een hash achter de gedeelde link (#1071). Een klik brengt de kop zelf in beeld (scrollIntoView scrolt elke
// scrollende voorouder) en zet de focus erop (`tabIndex={-1}` via SectionHeader); de `?id=` blijft in de URL. Op papier
// staat de inhoudsopgave niet (styles.css).

export const MIN_SECTIES = 3

// De vaste ids van de hoofdsecties. Een id hoort bij één kop op de pagina; daarom geeft elk dashboard het mee aan zijn
// SectionHeader, en krijgt een kop die ook elders staat (de miniatuur in de galerij) er geen.
export const SECTIE = {
  kerncijfers: 'sectie-kerncijfers',
  instroom: 'sectie-instroom',
  diplomering: 'sectie-diplomering',
  sectoren: 'sectie-sectoren',
  gender: 'sectie-gender',
  financien: 'sectie-financien',
  personeel: 'sectie-personeel',
  positie: 'sectie-positie',
  marktaandeel: 'sectie-marktaandeel',
  trend: 'sectie-trend',
  ranking: 'sectie-ranking',
  aansluiting: 'sectie-aansluiting',
  aanbod: 'sectie-aanbod',
  arbeidsmarktpositie: 'sectie-arbeidsmarktpositie',
  roa: 'sectie-roa',
  prognose: 'sectie-prognose',
  vacatures: 'sectie-vacatures',
  overzicht: 'sectie-overzicht',
  opleidingen: 'sectie-opleidingen',
  arbeidsmarkt: 'sectie-arbeidsmarkt',
  toelating: 'sectie-toelating',
}

// De secties die een link krijgen: met id en titel, en niet uitgezet.
export function zichtbareSecties(secties) {
  return (secties || []).filter(s => s && s.id && s.titel && s.toon !== false)
}

// Breng de kop met dit id in beeld en zet de focus erop. Zonder kop (nog niet geladen) false: dan doet de link wat een
// gewone link doet.
export function springNaar(id, doc = globalThis.document) {
  const kop = doc?.getElementById(id)
  if (!kop) return false
  kop.scrollIntoView?.({ block: 'start' })
  kop.focus({ preventScroll: true })
  return true
}

export function Inhoudsopgave({ secties }) {
  const zichtbaar = zichtbareSecties(secties)
  if (zichtbaar.length < MIN_SECTIES) return null
  const spring = id => e => {
    if (springNaar(id)) e.preventDefault()
  }
  return (
    <nav className="db-inhoud" aria-label="Inhoudsopgave">
      <ul className="db-inhoud-lijst">
        {zichtbaar.map(s => (
          <li key={s.id}>
            <a href={`#${s.id}`} onClick={spring(s.id)}>{s.titel}</a>
          </li>
        ))}
      </ul>
    </nav>
  )
}
