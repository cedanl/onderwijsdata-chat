import { useEffect, useId, useRef, useState } from 'react'
import { login } from '../auth'
import PrivacyLink from '../components/PrivacyLink'
import { GEGEVENS_VERWIJDERD } from '../components/MijnGegevensVerwijderen'
import { useDocumentTitle, pageTitle } from '../hooks/useDocumentTitle'

// Voor wie geen account heeft (#1109): de open bronnen zelf.
const OPEN_BRONNEN = Object.freeze({
  cbs: 'https://opendata.cbs.nl/statline/',
  duo: 'https://onderwijsdata.duo.nl',
})

export default function LoginPage({ onLogin, oidcEnabled, sessionExpired = false, gegevensVerwijderd = false }) {
  useDocumentTitle(pageTitle('Inloggen'))
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(() =>
    new URLSearchParams(window.location.search).get('oidc_error')
      ? 'Inloggen met SRAM is mislukt. Probeer het opnieuw.'
      : ''
  )
  const [busy, setBusy] = useState(false)
  // #1656: een fout van het formulier zelf (lege velden, afgewezen login) markeert de velden; een
  // SRAM-fout uit de URL niet. Na een afgewezen login gaat de focus naar het wachtwoordveld, pas als
  // busy weer uit is: de knop was disabled en had de focus al verloren.
  const [veldFout, setVeldFout] = useState(false)
  const wachtwoordRef = useRef(null)
  const focusNaFout = useRef(false)
  const meldingId = useId()

  useEffect(() => {
    if (!busy && focusNaFout.current) {
      focusNaFout.current = false
      wachtwoordRef.current?.focus()
    }
  }, [busy, error])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('Vul je gebruikersnaam en wachtwoord in.')
      setVeldFout(true)
      return
    }
    setBusy(true)
    setError('')
    setVeldFout(false)
    try {
      const data = await login(username, password)
      onLogin(data.user)
    } catch (err) {
      setError(err.message)
      setVeldFout(true)
      focusNaFout.current = true
    } finally {
      setBusy(false)
    }
  }

  const foutAttrs = error && veldFout ? { 'aria-invalid': true, 'aria-describedby': meldingId } : {}

  return (
    <main className="login-page" style={{
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: 'linear-gradient(160deg, var(--blue-900) 0%, var(--blue-700) 60%, var(--teal-600) 100%)',
    }}>
      <div style={{
        background: 'var(--white)', borderRadius: 'var(--radius-xl)',
        padding: '48px 40px', width: '100%', maxWidth: 400,
        boxShadow: 'var(--shadow-lg)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 32 }}>
          <div className="navbar-logo">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2L2 7l10 5 10-5-10-5z" /><path d="M2 17l10 5 10-5" /><path d="M2 12l10 5 10-5" />
            </svg>
          </div>
          <span className="navbar-name">openEDU<span>data+</span></span>
        </div>

        <h1 style={{ fontSize: '1.4rem', fontWeight: 800, marginBottom: 6 }}>Inloggen</h1>
        <p className="login-uitleg" style={{ fontSize: '.9rem', color: 'var(--gray-600)', lineHeight: 1.5, marginBottom: 12 }}>
          openEDUdata+ beantwoordt je vragen over het mbo, hbo en wo met open onderwijsdata. Het is een demo voor
          onderwijsinstellingen: je logt in met je instellingsaccount via SURF SRAM. CEDA maakt de app, binnen Npuls.
        </p>
        <p className="login-open-bronnen" style={{ fontSize: '.85rem', color: 'var(--gray-600)', lineHeight: 1.5, marginBottom: 28 }}>
          Geen account? Bekijk de open data zelf bij{' '}
          <a href={OPEN_BRONNEN.cbs} target="_blank" rel="noreferrer">CBS StatLine</a> en{' '}
          <a href={OPEN_BRONNEN.duo} target="_blank" rel="noreferrer">DUO open onderwijsdata</a>.
        </p>

        {(sessionExpired || gegevensVerwijderd) && (
          <div role="status" className="login-melding" style={{
            background: 'var(--blue-50)', borderRadius: 'var(--radius-sm)',
            padding: '10px 14px', fontSize: '.85rem', fontWeight: 500, marginBottom: 20,
          }}>
            {gegevensVerwijderd ? GEGEVENS_VERWIJDERD : 'Je sessie is verlopen. Log opnieuw in.'}
          </div>
        )}

        {oidcEnabled && (
          <>
            <a
              href="/api/auth/oidc/login"
              style={{
                display: 'block', textAlign: 'center', padding: '12px',
                borderRadius: 'var(--radius)', background: 'var(--blue-600)',
                color: 'var(--on-color)', fontWeight: 700, fontSize: '.95rem',
                textDecoration: 'none', marginBottom: 20,
              }}
            >
              Inloggen met SURF SRAM
            </a>
            <div style={{
              display: 'flex', alignItems: 'center', gap: 12,
              color: 'var(--gray-500)', fontSize: '.8rem', marginBottom: 20,
            }}>
              <div style={{ flex: 1, height: 1, background: 'var(--gray-200)' }} />
              of
              <div style={{ flex: 1, height: 1, background: 'var(--gray-200)' }} />
            </div>
          </>
        )}

        {/* noValidate: show our own message in the page instead of a browser bubble */}
        <form onSubmit={handleSubmit} noValidate style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div>
            <label htmlFor="login-username" style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 6 }}>
              Gebruikersnaam
            </label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={e => setUsername(e.target.value)}
              required
              // Only jump into the form when it is the sole way in; otherwise focus
              // would skip the SRAM button above it in the tab order.
              autoFocus={!oidcEnabled} // eslint-disable-line jsx-a11y/no-autofocus -- login page
              className="login-input"
              {...foutAttrs}
            />
          </div>
          <div>
            <label htmlFor="login-password" style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--gray-700)', display: 'block', marginBottom: 6 }}>
              Wachtwoord
            </label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              ref={wachtwoordRef}
              className="login-input"
              {...foutAttrs}
            />
          </div>

          {error && (
            <div role="alert" id={meldingId} style={{
              background: '#FEE2E2', color: '#991B1B', borderRadius: 'var(--radius-sm)',
              padding: '10px 14px', fontSize: '.85rem', fontWeight: 500,
            }}>
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            style={{
              padding: '12px', borderRadius: 'var(--radius)',
              background: busy ? 'var(--gray-300)' : 'var(--blue-600)',
              color: 'var(--on-color)', fontWeight: 700, fontSize: '.95rem',
              transition: 'background .15s', marginTop: 4,
            }}
          >
            {busy ? 'Bezig…' : 'Inloggen'}
          </button>
        </form>

        <p style={{ fontSize: '.78rem', color: 'var(--gray-500)', marginTop: 24, marginBottom: 0, lineHeight: 1.5 }}>
          Je vragen gaan naar een externe AI-dienst en worden bewaard.{' '}
          <PrivacyLink />
        </p>
      </div>
    </main>
  )
}
