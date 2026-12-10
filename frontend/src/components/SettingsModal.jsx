import { useState } from 'react'
import InstellingPicker from './InstellingPicker'
import PrivacyLink from './PrivacyLink'
import FeedbackLink from './FeedbackLink'
import MijnGegevensExport from './MijnGegevensExport'
import MijnGegevensVerwijderen from './MijnGegevensVerwijderen'
import { useDialog } from '../hooks/useDialog'
import { MAIN_ID } from './SkipLink'
import { FUNCTIES, isFunctie } from '../functies'
import { effectieveInstelling } from '../profiel'

// De onboardingvraag bij "Geavanceerd" (#1269): over het werk, niet over een rol; "Nee" staat voor.
export const GEAVANCEERD_VRAAG = 'Wil je de code en de data achter een antwoord zien en zelf bijsturen?'
const GEAVANCEERD_KEUZES = [
  { aan: false, label: 'Nee' },
  { aan: true, label: 'Ja' },
]

const MODES = [
  { id: 'system', label: 'Systeem' },
  { id: 'light',  label: 'Licht' },
  { id: 'dark',   label: 'Donker' },
]

function ModeIcon({ id }) {
  if (id === 'light') return (
    <>
      <circle cx="12" cy="12" r="5"/>
      <line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/>
      <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/>
      <line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/>
      <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>
    </>
  )
  if (id === 'dark') return <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>
  return (
    <>
      <circle cx="12" cy="12" r="4"/>
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>
    </>
  )
}

// geavanceerd: de bewaarde stand van "Geavanceerd" (#1269, standaard uit); Opslaan geeft de nieuwe stand mee als
// `geavanceerd`, en App.jsx bewaart die los van het profiel.
export default function SettingsModal({ settings, onSave, onClose, onLogout, onGegevensVerwijderd = null, isOnboarding, feedbackEnabled = false, sramName, sramInstelling, sramIdentity, instellingen = [], geavanceerd = false }) {
  // A saved instelling that is exactly the raw SRAM org/institution string is
  // leftover pollution from an earlier build that forced SRAM values into the
  // profile — reset it so the picker starts clean and the user can choose.
  const pollutedSaved = (sramIdentity || []).includes(settings.instelling)
  // The picker starts on the instelling the app works with (#777): a cleared choice stays cleared.
  const [instelling, setInstelling] = useState(pollutedSaved ? '' : effectieveInstelling(settings, sramInstelling))
  // A stored role that is not in the list (an older value) shows as no choice, and is saved as none (#591).
  const [functie, setFunctie] = useState(isFunctie(settings.functie) ? settings.functie : '')
  const [mode, setMode] = useState(settings.mode || 'system')
  // Tot de gebruiker zelf kiest, volgt de dialoog de bewaarde stand: die komt van de server en kan pas na het openen
  // binnenkomen (een ander apparaat, de pilotlijst). Zo zet Opslaan zonder keuze niets terug.
  const [geavanceerdKeuze, setGeavanceerdKeuze] = useState(null)
  const geavanceerdAan = geavanceerdKeuze ?? geavanceerd === true
  const setGeavanceerdAan = aan => setGeavanceerdKeuze(aan)
  // De welkomstdialoog opent vanzelf, dus zonder knop die de focus terugkrijgt: na sluiten naar de kop of de inhoud
  // van de pagina, niet naar <body> (#1531).
  const dialogRef = useDialog(onClose, { fallbackFocus: [`#${MAIN_ID} h1`, `#${MAIN_ID}`] })

  const handleSave = () => {
    onSave({ instelling, functie, mode, geavanceerd: geavanceerdAan })
    onClose()
  }

  return (
    // Backdrop click; the keyboard equivalent is Escape, handled by useDialog.
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events
    <div
      ref={dialogRef}
      className="settings-modal"
      style={{
        position: 'fixed', inset: 0, zIndex: 2000,
        background: 'linear-gradient(160deg, rgba(13,35,64,.92) 0%, rgba(30,74,122,.88) 60%, rgba(13,148,136,.82) 100%)',
        backdropFilter: 'blur(6px)',
        display: 'flex', overflowY: 'auto', padding: 24,
      }}
      onClick={isOnboarding ? undefined : onClose}
      role="dialog"
      aria-modal="true"
      aria-label={isOnboarding ? 'Welkom onderwijsprofessional' : 'Instellingen'}
      tabIndex={-1}
    >
      {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions */}
      <div
        style={{
          background: 'var(--white)', borderRadius: 'var(--radius-xl)',
          padding: '44px 40px', width: '100%', maxWidth: 440, margin: 'auto',
          boxShadow: 'var(--shadow-lg)', position: 'relative',
        }}
        onClick={e => e.stopPropagation()}
      >
        <button type="button" className="modal-close" onClick={onClose} aria-label={isOnboarding ? 'Overslaan' : 'Sluiten'}
          style={{ position: 'absolute', top: 16, right: 16 }}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ width: 18, height: 18 }}>
            <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 28 }}>
          <div className="navbar-logo">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2L2 7l10 5 10-5-10-5z" /><path d="M2 17l10 5 10-5" /><path d="M2 12l10 5 10-5" />
            </svg>
          </div>
          <span className="navbar-name">openEDU<span>data+</span></span>
        </div>

        <h2 style={{ fontSize: '1.35rem', fontWeight: 800, marginBottom: 6 }}>
          {isOnboarding ? 'Welkom onderwijsprofessional' : 'Instellingen'}
        </h2>
        <p style={{ fontSize: '.88rem', color: 'var(--gray-500)', marginBottom: 8 }}>
          {isOnboarding
            ? 'Vertel ons waar je werkt en wat je doet, dan stemmen we de voorbeeldvragen af op jouw onderwijspraktijk. Je kunt dit later altijd aanpassen via je gebruikersnaam.'
            : 'Pas je profiel en weergave aan.'}
        </p>
        <p style={{ fontSize: '.78rem', color: 'var(--gray-500)', marginBottom: 32, lineHeight: 1.5 }}>
          Je instelling en functie staan in deze browser en gaan als context met je vragen mee naar de externe
          AI-dienst. Je instelling komt ook op de server: bij je feedback en in een opgeslagen rapport of dashboard.
          Uitloggen wist alleen de kopie in deze browser.{' '}
          <PrivacyLink />
        </p>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          <div>
            <label htmlFor="settings-instelling" style={{ fontSize: 'var(--font-label)', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 8 }}>
              Onderwijsinstelling
            </label>
            <InstellingPicker inputId="settings-instelling" value={instelling} onChange={setInstelling} instellingen={instellingen} />
            {sramInstelling && (
              <div style={{ fontSize: 'var(--font-klein)', color: 'var(--gray-500)', marginTop: 6 }}>
                {sramInstelling} gevonden via je SRAM-account{sramName ? ` (${sramName})` : ''} — je kunt dit hieronder aanpassen.
              </div>
            )}
          </div>

          <div>
            <div id="settings-functie-label" style={{ fontSize: 'var(--font-label)', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 8 }}>
              Functie
            </div>
            <div role="group" aria-labelledby="settings-functie-label" style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {FUNCTIES.map(f => (
                <button type="button"
                  key={f}
                  aria-pressed={functie === f}
                  onClick={() => setFunctie(functie === f ? '' : f)}
                  style={{
                    padding: '7px 14px', borderRadius: 'var(--radius-sm)', fontSize: '.82rem', fontWeight: 600,
                    border: `1.5px solid ${functie === f ? 'var(--blue-500)' : 'var(--gray-200)'}`,
                    background: functie === f ? 'var(--blue-50)' : 'var(--white)',
                    color: functie === f ? 'var(--blue-700)' : 'var(--gray-600)',
                    transition: 'all .15s',
                  }}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div id="settings-weergave-label" style={{ fontSize: 'var(--font-label)', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 8 }}>
              Weergave
            </div>
            <div role="group" aria-labelledby="settings-weergave-label" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
              {MODES.map(m => (
                <button type="button"
                  key={m.id}
                  aria-pressed={mode === m.id}
                  onClick={() => setMode(m.id)}
                  style={{
                    padding: '10px 8px', borderRadius: 'var(--radius-sm)',
                    border: `1.5px solid ${mode === m.id ? 'var(--blue-500)' : 'var(--gray-200)'}`,
                    background: mode === m.id ? 'var(--blue-50)' : 'var(--white)',
                    color: mode === m.id ? 'var(--blue-700)' : 'var(--gray-600)',
                    display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8,
                    fontSize: '.8rem', fontWeight: 600, transition: 'all .15s',
                  }}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 18, height: 18 }}>
                    <ModeIcon id={m.id} />
                  </svg>
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {isOnboarding ? (
            <div>
              <div id="settings-geavanceerd-vraag" style={{ fontSize: 'var(--font-label)', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 8 }}>
                {GEAVANCEERD_VRAAG}
              </div>
              <div role="group" aria-labelledby="settings-geavanceerd-vraag" aria-describedby="settings-geavanceerd-uitleg" style={{ display: 'flex', gap: 8 }}>
                {GEAVANCEERD_KEUZES.map(k => (
                  <button type="button"
                    key={k.label}
                    aria-pressed={geavanceerdAan === k.aan}
                    onClick={() => setGeavanceerdAan(k.aan)}
                    style={{
                      padding: '7px 18px', borderRadius: 'var(--radius-sm)', fontSize: '.82rem', fontWeight: 600,
                      border: `1.5px solid ${geavanceerdAan === k.aan ? 'var(--blue-500)' : 'var(--gray-200)'}`,
                      background: geavanceerdAan === k.aan ? 'var(--blue-50)' : 'var(--white)',
                      color: geavanceerdAan === k.aan ? 'var(--blue-700)' : 'var(--gray-600)',
                      transition: 'all .15s',
                    }}
                  >
                    {k.label}
                  </button>
                ))}
              </div>
              <p id="settings-geavanceerd-uitleg" className="settings-geavanceerd-uitleg">
                Ja zet <strong>Geavanceerd</strong> aan: de code per stap, de CSV-downloads en de modelkeuze. Je kunt het
                later altijd wijzigen in Instellingen.
              </p>
            </div>
          ) : (
            <div>
              <button type="button"
                role="switch"
                aria-checked={geavanceerdAan}
                aria-describedby="settings-geavanceerd-uitleg"
                className="settings-switch"
                onClick={() => setGeavanceerdAan(!geavanceerdAan)}
              >
                <span className="settings-switch-label">Geavanceerd</span>
                <span className="settings-switch-baan" aria-hidden="true"><span className="settings-switch-knop" /></span>
              </button>
              <p id="settings-geavanceerd-uitleg" className="settings-geavanceerd-uitleg">
                Toont ook de code en de data achter een antwoord: de Python per stap, de technische key van een getal,
                de CSV-downloads en de modelkeuze. De controles, waarschuwingen en bronnen bij een antwoord staan er
                altijd, ook zonder Geavanceerd.
                {onGegevensVerwijderd && ' Je keuze staat bij je account en geldt op elk apparaat waarop je inlogt.'}
              </p>
            </div>
          )}
        </div>

        <div style={{ display: 'flex', gap: 10, marginTop: 32 }}>
          <button type="button"
            onClick={handleSave}
            style={{
              flex: 1, padding: '12px', borderRadius: 'var(--radius)',
              background: 'var(--blue-600)', color: 'var(--on-color)',
              fontWeight: 700, fontSize: '.95rem', transition: 'background .15s',
            }}
            onMouseEnter={e => e.target.style.background = 'var(--blue-700)'}
            onMouseLeave={e => e.target.style.background = 'var(--blue-600)'}
          >
            Opslaan
          </button>
          {isOnboarding && (
            <button type="button"
              onClick={onClose}
              style={{
                padding: '12px 18px', borderRadius: 'var(--radius)',
                border: '1.5px solid var(--gray-200)', background: 'var(--white)',
                color: 'var(--gray-600)', fontWeight: 600, fontSize: '.9rem',
              }}
            >
              Overslaan
            </button>
          )}
        </div>
        {/* Reachable from every route through the name in the header, also from /rapporten (#600). */}
        {feedbackEnabled && !isOnboarding && (
          <p className="settings-feedback">
            Iets kwijt over openEDUdata+? <FeedbackLink>Geef feedback</FeedbackLink>
          </p>
        )}
        {/* Export (#645) and erase (#646) everything under this account: only with a login of one's own (the callback
            comes only then); without one every visitor is the shared guest, and the server refuses both (#1118). Not
            during onboarding, like Uitloggen. */}
        {onGegevensVerwijderd && !isOnboarding && <MijnGegevensExport />}
        {onGegevensVerwijderd && !isOnboarding && <MijnGegevensVerwijderen onVerwijderd={onGegevensVerwijderd} />}
        {/* The navbar hides its logout button up to 1024px; this dialog opens from the name in the header. */}
        {onLogout && !isOnboarding && (
          <button type="button"
            onClick={onLogout}
            style={{
              width: '100%', marginTop: 12, padding: '10px', borderRadius: 'var(--radius)',
              background: 'none', color: 'var(--gray-600)', fontWeight: 600, fontSize: '.9rem',
            }}
          >
            Uitloggen
          </button>
        )}
      </div>
    </div>
  )
}
