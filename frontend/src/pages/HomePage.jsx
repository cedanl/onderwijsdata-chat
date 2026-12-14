import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import DataSourcesModal from '../components/DataSourcesModal'
import PrivacyLink from '../components/PrivacyLink'
import FeedbackLink from '../components/FeedbackLink'
import { PERSOONSGEGEVENS_WAARSCHUWING } from '../persoonsgegevens'
import { fetchCatalogCounts } from '../api'
import { heroStats } from '../catalogStats'
import { useDocumentTitle, APP_NAME } from '../hooks/useDocumentTitle'
import { PRODUCTNAAM } from '../constants'
import { HOME_TEKST, doelgroepVan } from '../homeTekst'
import { aantalBronnen, heeftGelicentieerd, onderwijsdata, useBronnenLijst } from '../bronnenLijst'
import { useAppVersie } from '../hooks/useAppVersie'
import { citeerReferentie } from '../citeerregel'
import { NIEUW_TABBLAD, promptLibraryStart } from '../promptLibrary'
import HulpLink from '../components/HulpLink'
import { zetFocusNaWissel } from '../focusNa'

const EUPL_URL = 'https://eupl.eu/1.2/nl/'
const CC_BY_URL = 'https://creativecommons.org/licenses/by/4.0/deed.nl'
// Het overzicht dat vite build schrijft (build.license) en frontend_static.py als tekst serveert.
const LICENTIES_URL = '/licenties.md'
const LICENTIE_LINK = { color: 'var(--muted-text)', textDecoration: 'underline' }

const VOORDEEL_ICONEN = {
  tijd: <><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></>,
  schild: <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />,
  tabel: <><rect x="3" y="3" width="18" height="18" rx="2" ry="2" /><line x1="3" y1="9" x2="21" y2="9" /><line x1="9" y1="21" x2="9" y2="9" /></>,
  regelaar: <><line x1="4" y1="21" x2="4" y2="14" /><line x1="4" y1="10" x2="4" y2="3" /><line x1="12" y1="21" x2="12" y2="12" /><line x1="12" y1="8" x2="12" y2="3" /><line x1="20" y1="21" x2="20" y2="16" /><line x1="20" y1="12" x2="20" y2="3" /><line x1="1" y1="14" x2="7" y2="14" /><line x1="9" y1="8" x2="15" y2="8" /><line x1="17" y1="16" x2="23" y2="16" /></>,
}

export default function HomePage({ dashboardsEnabled = false, feedbackEnabled = false, functie = '', promptLibraryBaseUrl = '' }) {
  useDocumentTitle(APP_NAME)
  const navigate = useNavigate()
  // De knop verdwijnt met deze pagina: de chat zet de focus in het invoerveld, of anders op zijn kop (#1532).
  const naarChat = () => {
    zetFocusNaWissel('.chat-input', '.chat-main h1')
    navigate('/chat')
  }
  const [showSources, setShowSources] = useState(false)
  const [counts, setCounts] = useState({})
  useEffect(() => {
    fetchCatalogCounts().then(setCounts).catch(() => {})
  }, [])
  const { datasets } = heroStats(counts)
  const tekst = HOME_TEKST[doelgroepVan(functie)]
  const bronnenLijst = useBronnenLijst()
  // Met een gelicentieerde bron in de lijst is niet alles open data (#1010).
  const gelicentieerd = heeftGelicentieerd(bronnenLijst)
  const [kopBegin, kopNadruk] = tekst.kop(bronnenLijst)
  const versie = useAppVersie()
  return (
    <div>
      {/* Hero */}
      <section className="hero">
        <div className="container">
          <div className="hero-content">
            <h1>{kopBegin}<em>{kopNadruk}</em></h1>
            <p>{tekst.intro(bronnenLijst)}</p>
            <div className="hero-actions">
              <button type="button" className="btn-primary" onClick={naarChat}>Probeer de chat →</button>
              {dashboardsEnabled && (
                <>
                  <span className="hero-of">of</span>
                  <button type="button" className="btn-ghost" onClick={() => navigate('/dashboards')}>Bekijk de dashboards</button>
                </>
              )}
            </div>
            <div className="hero-stats">
              <div><div className="hero-stat-value">{aantalBronnen(bronnenLijst)}</div><div className="hero-stat-label">{gelicentieerd ? 'Bronnen gekoppeld' : 'Open bronnen gekoppeld'}</div></div>
              <div><div className="hero-stat-value">{datasets}</div><div className="hero-stat-label">Datasets doorzoekbaar</div></div>
              <div><div className="hero-stat-value">100%</div><div className="hero-stat-label">{gelicentieerd ? 'Met bronvermelding' : 'Open onderwijsdata'}</div></div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="section">
        <div className="container">
          <div style={{ textAlign: 'center', marginBottom: 48 }}>
            <div className="section-label">Wat je kunt</div>
            <h2 className="section-title">Geen databewerking, wel controle</h2>
            <p className="section-sub" style={{ margin: '0 auto' }}>Eén plek voor je vragen over onderwijs. De bronnen zijn al gekoppeld, en elk cijfer is terug te vinden in de brondata.</p>
          </div>
          <div className="grid grid-2 gap-6">
            <div className="feature-card">
              <div className="feature-icon blue">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>
              </div>
              <h3>De bronnen zijn al gekoppeld</h3>
              <p>Je hoeft zelf geen bestanden op te halen of samen te voegen: de data staat klaar. Gebruiken twee bronnen een andere definitie? Dan noemt het antwoord welke dataset en definitie het gebruikt.</p>
            </div>
            <div className="feature-card">
              <div className="feature-icon teal">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
              </div>
              <h3>Elke vraag, zonder wachtrij</h3>
              <p>Stel je vraag in gewone taal en krijg een onderbouwd antwoord. Geen wachtrij voor een dashboard dat eerst gebouwd moet worden.</p>
            </div>
            <div className="feature-card">
              <div className="feature-icon purple">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
              </div>
              <h3>Je ziet hoe een antwoord tot stand komt</h3>
              <p>Elk antwoord toont welke bronnen zijn gebruikt en hoe de berekening ging. Zo kun je het uitleggen aan bestuur of accountant, en het zelf nog eens doen.</p>
            </div>
            <div className="feature-card">
              <div className="feature-icon blue">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              </div>
              <h3>De data zelf, voor je eigen analyse</h3>
              <p>Je ziet de data achter elk antwoord. Download wat je nodig hebt en maak er je eigen analyse mee. Niets blijft verborgen.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Benefits */}
      <section className="section" style={{ background: 'var(--gray-50)' }}>
        <div className="container">
          <div style={{ textAlign: 'center', marginBottom: 48 }}>
            <div className="section-label">Voordelen</div>
            <h2 className="section-title">{tekst.voordelenTitel}</h2>
          </div>
          <div className="grid grid-2 gap-4">
            {tekst.voordelen(bronnenLijst).map(({ icon, title, desc }) => (
              <div key={title} className="benefit-card">
                <div className="benefit-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{VOORDEEL_ICONEN[icon]}</svg>
                </div>
                <div><h3>{title}</h3><p>{desc}</p></div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="cta-section">
        <div className="container">
          <h2>Klaar om te beginnen?</h2>
          <p>{tekst.cta(bronnenLijst)}</p>
          <button type="button" className="btn-primary" onClick={naarChat}>Start de chat →</button>
        </div>
      </section>

      <footer style={{ background: 'var(--white)', borderTop: '1px solid var(--gray-200)', padding: '32px 0' }}>
        <div className="container" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Op een telefoon past logo plus links niet naast elkaar: de links gaan dan naar een eigen regel (#639). */}
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <div className="navbar-brand">
              <div className="navbar-logo" style={{ width: 28, height: 28 }}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" style={{ width: 16, height: 16 }}>
                  <path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>
                </svg>
              </div>
              <span className="navbar-name" style={{ fontSize: '1rem' }}>openEDU<span>data+</span></span>
            </div>
            <span style={{ display: 'flex', flexWrap: 'wrap', columnGap: 16 }}>
              <button type="button" className="sources-link" onClick={() => setShowSources(true)}>
                {`Gebaseerd op ${onderwijsdata(bronnenLijst)}`}
              </button>
              <Link to="/bronnen" className="sources-link">Actualiteit van de bronnen</Link>
              <PrivacyLink className="sources-link">Privacy</PrivacyLink>
              <HulpLink className="sources-link" />
              {feedbackEnabled && <FeedbackLink className="sources-link" />}
            </span>
          </div>
          <MeerVanNpuls promptLibraryBaseUrl={promptLibraryBaseUrl} />
          {/* De disclaimer staat hier en op desktop onder het invoerveld; op een telefoon kost hij de chat te veel ruimte (#596). */}
          <p className="home-disclaimer">
            Controleer altijd de bronnen bij beleidsbeslissingen. {PERSOONSGEGEVENS_WAARSCHUWING}
          </p>
          {/* Besluit #1183 (26-11-2026): EUPL-1.2 voor de code, zoals LICENSE en CITATION.cff; de data en teksten volgen
              de licentie van hun bron. Geen CC BY-SA voor de hele app meer (#1094). */}
          <p className="home-licentie">
            De code van {PRODUCTNAAM} valt onder de{' '}
            <a href={EUPL_URL} target="_blank" rel="noopener noreferrer" style={LICENTIE_LINK}>EUPL-1.2</a>.
            {' '}De getoonde data en teksten volgen de licentie van hun bron, bijvoorbeeld{' '}
            <a href={CC_BY_URL} target="_blank" rel="noopener noreferrer" style={LICENTIE_LINK}>CC BY 4.0</a>
            {' '}bij CBS en UWV. De meegeleverde softwarepakketten van derden staan met hun licentie in het{' '}
            <a href={LICENTIES_URL} target="_blank" rel="noopener noreferrer" style={LICENTIE_LINK}>licentieoverzicht</a>.<br />Maak bij gebruik van dit werk vermelding van de volgende referentie:{' '}
            <em data-onderdeel="referentie">{citeerReferentie({ versie, url: window.location.origin })}</em>
          </p>
        </div>
      </footer>

      {showSources && <DataSourcesModal onClose={() => setShowSources(false)} />}
    </div>
  )
}

// Andere apps van Npuls in de voettekst (#1325). Een lijst, zodat latere partner-apps erbij passen; zonder adres
// (PROMPT_LIBRARY_BASE_URL leeg) geen blok.
function MeerVanNpuls({ promptLibraryBaseUrl }) {
  const apps = [
    { href: promptLibraryStart(promptLibraryBaseUrl), naam: 'Prompt Library: prompts voor het onderwijs' },
  ].filter(app => app.href)
  if (apps.length === 0) return null
  return (
    <nav className="home-meer-npuls" aria-labelledby="home-meer-npuls-kop">
      <h2 id="home-meer-npuls-kop" className="home-meer-npuls-kop">Meer van Npuls</h2>
      <ul className="home-meer-npuls-lijst">
        {apps.map(app => (
          <li key={app.href}>
            <a className="sources-link" href={app.href} target="_blank" rel="noopener noreferrer" aria-label={`${app.naam} ${NIEUW_TABBLAD}`}>
              {app.naam}
              <svg className="extern-icoon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
                <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" /><polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
              </svg>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}
