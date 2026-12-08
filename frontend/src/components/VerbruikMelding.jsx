import { useEffect, useRef, useState } from 'react'
import { VERBRUIK_MELDING_ID, niveau, opMelding, rang, waarschuwing } from '../verbruik'

// De melding over het tokenbudget op de plek van de banners boven het invoerveld (#1463), op desktop en telefoon:
// vanaf 80% amber met de waarschuwing, op 100% rood met de melding van de server. De verstuurknop wijst er dan naar
// (aria-describedby). Een schermlezer hoort het één keer per drempel (80, 95, 100), niet bij elke nieuwe stand: de
// zichtbare banner is geen live region, de aankondiging staat in een eigen, altijd aanwezige live region.
export default function VerbruikMelding({ verbruik }) {
  const stand = niveau(verbruik)
  const [aankondiging, setAankondiging] = useState('')
  const gemeld = useRef(rang('ok'))

  useEffect(() => {
    const r = rang(stand)
    if (r > gemeld.current) setAankondiging(stand === 'op' ? opMelding(verbruik) : waarschuwing(verbruik))
    else if (r < gemeld.current) setAankondiging('')
    gemeld.current = r
  }, [stand, verbruik])

  return (
    <>
      <div className="sr-only" aria-live="polite">{aankondiging}</div>
      {(stand === 'bijna' || stand === 'krap') && (
        <div className="context-limit-banner context-limit-banner--warn verbruik-melding" id={VERBRUIK_MELDING_ID}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /><line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          <span>{waarschuwing(verbruik)}</span>
        </div>
      )}
      {stand === 'op' && (
        <div className="context-limit-banner context-limit-banner--full verbruik-melding" id={VERBRUIK_MELDING_ID}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="9" /><line x1="5.6" y1="5.6" x2="18.4" y2="18.4" />
          </svg>
          <span>{opMelding(verbruik)}</span>
        </div>
      )}
    </>
  )
}
