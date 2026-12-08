import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchVerbruik } from '../api'
import { niveau, totNieuweDag, verbruikUit } from '../verbruik'

// De stand van het tokenbudget (#1463). De chatverbinding stuurt hem bij het openen en na elke run (event `usage`,
// via `uitEvent`); daarnaast haalt de client hem met GET /api/usage na een herverbinding en als het tabblad weer
// zichtbaar wordt (een vraag in een ander tabblad telt ook mee). Bij het laden niet: dan stuurt de verbinding hem al,
// en een eigen verzoek vóór het openen zou alleen dubbel zijn. Is het budget op, dan nog eens net na
// middernacht UTC, als het weer kan. Een antwoord dat binnenkomt na een nieuwere stand (een event of een latere
// ophaalactie) telt niet: zo zet een trage fetch geen oude stand terug.
// Geeft [verbruik, uitEvent]; verbruik is null zolang er niets te tonen is (gast, vrijgesteld, geen budget).
export function useVerbruik(connected, ophalen = fetchVerbruik) {
  const [verbruik, setVerbruik] = useState(null)
  const versie = useRef(0)
  const actief = useRef(true)
  // 'nooit' tot de eerste verbinding, dan 'open' of 'weg'.
  const verbinding = useRef('nooit')

  const haal = useCallback(async () => {
    const deze = ++versie.current
    try {
      const data = await ophalen()
      if (actief.current && versie.current === deze) setVerbruik(verbruikUit(data))
    } catch {
      // Geen stand (netwerk, server): de vorige blijft staan. Een 401 beëindigt de sessie al in api.js.
    }
  }, [ophalen])

  const uitEvent = useCallback((event) => {
    versie.current++
    setVerbruik(verbruikUit(event))
  }, [])

  useEffect(() => {
    actief.current = true
    return () => { actief.current = false }
  }, [])

  useEffect(() => {
    if (connected) {
      if (verbinding.current === 'weg') haal()
      verbinding.current = 'open'
    } else if (verbinding.current === 'open') {
      verbinding.current = 'weg'
    }
  }, [connected, haal])

  useEffect(() => {
    const zichtbaar = () => { if (document.visibilityState === 'visible') haal() }
    document.addEventListener('visibilitychange', zichtbaar)
    return () => document.removeEventListener('visibilitychange', zichtbaar)
  }, [haal])

  const op = niveau(verbruik) === 'op'
  useEffect(() => {
    if (!op) return undefined
    const wekker = setTimeout(haal, totNieuweDag())
    return () => clearTimeout(wekker)
  }, [op, verbruik, haal])

  return [verbruik, uitEvent]
}
