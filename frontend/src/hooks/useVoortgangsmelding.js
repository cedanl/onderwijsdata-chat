import { useEffect, useState } from 'react'

// Wat de live-regio van de chat zegt terwijl een antwoord loopt (#1654). Een schermlezer hoorde na het versturen
// 12-30 s niets: de klok is een timer (zwijgt) en de stappen worden niet voorgelezen. Nu één korte zin bij het begin,
// daarna rustig een herhaling. Nooit een stapnaam, teller of tekst van het antwoord in wording.
export const VOORTGANG_START = 'Antwoord wordt gemaakt…'
// Dezelfde tekst nog eens in een live-regio wordt niet voorgelezen: de herhaling wisselt twee zinnen af.
export const VOORTGANG_HERHALINGEN = ['Nog bezig met het antwoord…', 'Het antwoord wordt nog gemaakt…']
// De beginmelding komt kort na het versturen, niet in dezelfde render: zo staat de regio er al leeg en hoort de
// schermlezer eerst het versturen zelf af. Ruim binnen 2 s.
export const START_MS = 500
// Hooguit eens per 10 s: in een run van 30 s zijn dat samen hooguit 4 meldingen.
export const HERHAAL_MS = 10_000

// De zin voor de live-regio zolang `busy` waar is; leeg daarbuiten. Begint vanaf `busy`, zodat elk verzendpad
// (Enter, verstuurknop, vervolgvraag, formulier, plan, startkaart) hem krijgt.
export function useVoortgangsmelding(busy) {
  const [melding, setMelding] = useState('')

  useEffect(() => {
    if (!busy) return undefined
    let keer = 0
    const start = setTimeout(() => setMelding(VOORTGANG_START), START_MS)
    const herhaal = setInterval(() => {
      setMelding(VOORTGANG_HERHALINGEN[keer % VOORTGANG_HERHALINGEN.length])
      keer += 1
    }, HERHAAL_MS)
    return () => { clearTimeout(start); clearInterval(herhaal); setMelding('') }
  }, [busy])

  // In de render waarin `busy` net onwaar werd, draait het opruimen pas daarna: dan al leeg.
  return busy ? melding : ''
}
