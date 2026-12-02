import { useEffect, useState } from 'react'
import { fetchVersion } from '../api'

// De appversie uit /version, één keer per sessie opgehaald (#1183, #1245): de citeerregel in de voet van de homepage
// en laag 2 van "Citeer" noemen haar. Zonder antwoord (offline, fout, een server zonder /version) is ze null: de
// tekst valt dan terug op een regel zonder versie, nooit op een fout.
let belofte = null

export function appVersie() {
  if (!belofte) {
    belofte = (async () => {
      try {
        const v = await fetchVersion()
        return typeof v?.version === 'string' && v.version.trim() ? v.version.trim() : null
      } catch {
        // Een volgende vraag mag het opnieuw proberen.
        belofte = null
        return null
      }
    })()
  }
  return belofte
}

// Alleen voor tests: vergeet de opgehaalde versie.
export function vergeetAppVersie() {
  belofte = null
}

// `nodig`: false laat de vraag weg, bijvoorbeeld als het manifest van een antwoord de versie al noemt.
export function useAppVersie(nodig = true) {
  const [versie, setVersie] = useState(null)
  useEffect(() => {
    if (!nodig) return undefined
    let actief = true
    appVersie().then(v => { if (actief) setVersie(v) })
    return () => { actief = false }
  }, [nodig])
  return versie
}
