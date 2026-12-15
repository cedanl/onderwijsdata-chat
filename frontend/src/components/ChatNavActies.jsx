import { useRef, useState } from 'react'
import ConversationExport from './ConversationExport'
import FeedbackLink from './FeedbackLink'
import PrivacyLink from './PrivacyLink'
import HulpLink from './HulpLink'
import { NavSlot } from '../navSlot'
import { useEscape } from '../hooks/useEscape'
import VerbruikBalk from './VerbruikBalk'
import VerbruikDetails from './VerbruikDetails'

// De knoppen van de chat in de navbar op een telefoon (#596): de gesprekkenlijst en suggesties (de drawer),
// en een ⋯-menu voor wat niet bij elk bericht hoort, zoals het exporteren van het gesprek. Zo is er geen
// tweede balk onder de kop en geen vaste actierij boven het invoerveld.
// Sinds de disclaimer op een telefoon weg is (#596), staan de melding dat een vraag naar een externe AI-dienst
// gaat, de privacy-informatie en de feedbacklink hier ook (#608): één plek, twee tikken, zonder schermruimte.
// Het ⋯-menu staat er altijd, ook vóór de eerste vraag (#990): de melding hoort bij het stellen van een vraag, en
// zo verspringt de gesprekkenknop niet bij het eerste bericht (#649). Alleen het exporteren wacht op een gesprek.
// exportMessages: de berichten om te exporteren; null zolang er geen gesprek is (dan geen exportknop).
// feedback: of het algemene feedbackformulier (#600) aanstaat.
// aanbieder: de aanbieder van het gekozen model ("Via …", zoals de modelkiezer op desktop); leeg zolang onbekend.
// verbruik: de stand van het tokenbudget (#1463), null zonder budget; dan geen menu-item "Verbruik". Op een telefoon
// staat de meter niet in de voet van het invoerveld, maar hier, met vragenInGesprek en maxVragen van dit gesprek.
// De gesprekkenknop bestuurt de lade met deze id (aria-controls, #1383); ChatPage geeft hem bij Escape de focus terug.
export const GESPREKKENLADE_ID = 'chat-gesprekkenlade'
export const GESPREKKENKNOP_ID = 'chat-gesprekkenknop'
export const EXTERNE_AI_MELDING = 'Je vraag gaat naar een externe AI-dienst en wordt bewaard. Voer geen persoonsgegevens in.'

export default function ChatNavActies({
  sidebarOpen, onToggleSidebar, exportMessages, feedback = false, aanbieder = '', verbruik = null, vragenInGesprek = 0, maxVragen = 0,
}) {
  const [open, setOpen] = useState(false)
  const [verbruikOpen, setVerbruikOpen] = useState(false)
  const knopRef = useRef(null)
  useEscape(open, () => { setOpen(false); knopRef.current?.focus() })

  return (
    <NavSlot>
      <button
        type="button" id={GESPREKKENKNOP_ID} className="navbar-icon-btn"
        aria-label="Gesprekken en suggesties" aria-expanded={sidebarOpen} aria-controls={GESPREKKENLADE_ID}
        onClick={onToggleSidebar}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15.5 14" />
        </svg>
      </button>
      <div className="navbar-meer">
        <button
          type="button" ref={knopRef} className="navbar-icon-btn"
          aria-label="Meer acties" aria-expanded={open} aria-controls="navbar-meer-menu"
          onClick={() => setOpen(o => !o)}
        >
          <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <circle cx="5" cy="12" r="2" /><circle cx="12" cy="12" r="2" /><circle cx="19" cy="12" r="2" />
          </svg>
        </button>
        {open && (
          <>
            <div className="navbar-menu-overlay" onClick={() => setOpen(false)} aria-hidden="true" />
            <div className="navbar-meer-menu" id="navbar-meer-menu">
              {exportMessages && (
                <>
                  <ConversationExport messages={exportMessages} onClose={() => setOpen(false)} />
                  <div className="navbar-menu-scheiding" role="separator" />
                </>
              )}
              {verbruik && (
                <>
                  <button
                    type="button" className="navbar-menu-item" aria-expanded={verbruikOpen} aria-controls="navbar-verbruik"
                    onClick={() => setVerbruikOpen(o => !o)}
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M4 18a8 8 0 1 1 16 0" /><line x1="12" y1="18" x2="16" y2="12" />
                    </svg>
                    Verbruik
                    <span className="navbar-menu-sub">{verbruik.percentage}% van het {verbruik.periode === 'maand' ? 'maandbudget' : 'dagbudget'}</span>
                  </button>
                  {verbruikOpen && (
                    <div className="navbar-meer-verbruik" id="navbar-verbruik">
                      <VerbruikBalk verbruik={verbruik} />
                      <VerbruikDetails verbruik={verbruik} vragenInGesprek={vragenInGesprek} maxVragen={maxVragen} />
                    </div>
                  )}
                  <div className="navbar-menu-scheiding" role="separator" />
                </>
              )}
              <p className="navbar-meer-noot">{EXTERNE_AI_MELDING}</p>
              {aanbieder && <p className="navbar-meer-noot">{`Via ${aanbieder}`}</p>}
              <PrivacyLink className="navbar-menu-item">Privacy-informatie</PrivacyLink>
              <HulpLink className="navbar-menu-item" onClick={() => setOpen(false)} />
              {feedback && <FeedbackLink className="navbar-menu-item">Geef feedback</FeedbackLink>}
            </div>
          </>
        )}
      </div>
    </NavSlot>
  )
}
