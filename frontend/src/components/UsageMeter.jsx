import { useEffect, useRef, useState } from 'react'
import VerbruikBalk from './VerbruikBalk'
import VerbruikDetails from './VerbruikDetails'
import { useEscape } from '../hooks/useEscape'

export const VERBRUIK_POPOVER_ID = 'verbruik-popover'

// De verbruiksmeter in de voet van het invoerveld, op desktop (#1463): de balk en het percentage, links van de
// tekenteller. Het percentage is een knop die de details openklapt; Escape of een klik ernaast sluit ze. Op een
// telefoon staat hij niet in de voet (geen extra regel), maar in het ⋯-menu (ChatNavActies).
export default function UsageMeter({ verbruik, vragenInGesprek, maxVragen }) {
  const [open, setOpen] = useState(false)
  const meterRef = useRef(null)
  const knopRef = useRef(null)
  useEscape(open, () => { setOpen(false); knopRef.current?.focus() })

  useEffect(() => {
    if (!open) return undefined
    const ernaast = e => { if (!meterRef.current?.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', ernaast)
    return () => document.removeEventListener('pointerdown', ernaast)
  }, [open])

  return (
    <div className="usage-meter" ref={meterRef}>
      <VerbruikBalk verbruik={verbruik} />
      <button
        type="button" ref={knopRef} className="usage-meter-knop"
        aria-expanded={open} aria-controls={VERBRUIK_POPOVER_ID} onClick={() => setOpen(o => !o)}
      >
        {verbruik.percentage}%<span className="sr-only"> verbruikt, details</span>
      </button>
      {open && (
        <div className="usage-meter-popover" id={VERBRUIK_POPOVER_ID} role="group" aria-label="Verbruik">
          <p className="usage-meter-kop">Verbruik</p>
          <VerbruikDetails verbruik={verbruik} vragenInGesprek={vragenInGesprek} maxVragen={maxVragen} />
        </div>
      )}
    </div>
  )
}
