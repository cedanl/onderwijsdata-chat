import { Component, Suspense, lazy, useState, useEffect, useCallback, useMemo } from 'react'
import { BrowserRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import BronStatusMelding from './components/BronStatusMelding'
import Nav from './components/Nav'
import HomePage from './pages/HomePage'
import NotFoundPage from './pages/NotFoundPage'
import LoginPage from './pages/LoginPage'
import PrivacyPage from './pages/PrivacyPage'
import SettingsModal from './components/SettingsModal'
import ZoekPalet from './components/ZoekPalet'
import { useZoekSneltoets } from './hooks/useZoekSneltoets'
import { rondAfVoorUitloggen, wachtOpOpslag } from './gesprekOpslag'
import { verstuurWachtrij } from './verwijderWachtrij'
import { fetchAuthStatus, getToken, clearToken, onSessionEnded, consumeTokenFromUrl, getStoredUserInfo, fetchUserInfo, vraagUserInfo, bewaardeSessieNaam, startTokenRefresh, stopTokenRefresh, logout } from './auth'
import { zetTermijnen } from './termijnen'
import { zetBronnenLijst } from './bronnenLijst'
import { matchKnownInstelling, instellingType } from './instellingenMatch'
import { effectiefProfiel, zonderProfiel } from './profiel'
import { STORAGE_SETTINGS, STORAGE_ONBOARDED, STORAGE_GEAVANCEERD, MAX_MESSAGE_CHARS, MAX_CHAT_TURNS, MAX_HISTORY } from './constants'
import { GeavanceerdContext, laadLokaal, bewaarLokaal } from './geavanceerd'
import { fetchGeavanceerd, putGeavanceerd } from './api'
import { clearLocalSessionData } from './sessionData'
import { resolveMaxMessageChars } from './messageLength'
import { resolveMaxChatTurns, resolveMaxHistory } from './contextLimits'
import { applyMode, stopSysteemLuisteraar } from './theme'
import { wisPwaCaches } from './pwaCaches'
import { wisRecent } from './recentBekeken'
import { NavSlotContext } from './navSlot'
import { BronnenAan } from './bronnenAan'
import SkipLink, { CHAT_INVOER_ID, GESPREK_ID, MAIN_ID } from './components/SkipLink'
import { useVraagUitLink, wachtVoorgevuldeVraag } from './voorgevuldeVraag'
import { RunBewaking, useBewaak } from './runBewaking'

// Plotly and syntax highlighting are most of the bundle; the login and home routes do not need them (#110).
const laadChatPage = () => import('./pages/ChatPage')
const laadDashboardPage = () => import('./pages/DashboardPage')
const laadRapportenPage = () => import('./pages/RapportenPage')
const laadBronActualiteitPage = () => import('./pages/BronActualiteitPage')
const ChatPage = lazy(laadChatPage)
const DashboardPage = lazy(laadDashboardPage)
const RapportenPage = lazy(laadRapportenPage)
const BronActualiteitPage = lazy(laadBronActualiteitPage)

// De chunk van de route waarop de pagina opent, haalt de browser meteen (#1662), niet pas na de auth-check: een koude
// lading van /chat wachtte eerst op /api/auth/status en /api/auth/user en begon dan pas aan de grootste chunk. Alleen
// het pad van deze lading, dus de andere routes blijven buiten de eerste lading (#110). lazy() vraagt dezelfde import
// later nog eens; de browser haalt een module maar één keer. Een mislukte preload meldt lazy() zelf, bij het tonen.
export const ROUTE_CHUNKS = {
  '/chat': laadChatPage,
  '/dashboards': laadDashboardPage,
  '/rapporten': laadRapportenPage,
  '/bronnen': laadBronActualiteitPage,
}
export function preloadRouteChunk(pad) {
  ROUTE_CHUNKS[pad]?.().catch(() => {})
}
if (typeof window !== 'undefined') preloadRouteChunk(window.location.pathname)

function loadSettings() {
  try { return JSON.parse(localStorage.getItem(STORAGE_SETTINGS) || '{}') } catch { return {} }
}

export default function App() {
  return (
    <BrowserRouter>
      {/* Weggaan tijdens een antwoord of rapport vraagt eerst om bevestiging (#772). */}
      <RunBewaking>
        <AppShell />
      </RunBewaking>
    </BrowserRouter>
  )
}

function AppShell() {
  const navigate = useNavigate()
  const location = useLocation()

  const [authRequired, setAuthRequired] = useState(false)
  const [oidcEnabled, setOidcEnabled] = useState(false)
  const [user, setUser] = useState(null)
  const [userInfo, setUserInfo] = useState(null)
  const [instellingen, setInstellingen] = useState([])
  const [authLoading, setAuthLoading] = useState(true)
  const [settings, setSettings] = useState(loadSettings)
  // "Geavanceerd" (#1269), standaard uit; los van het profiel in localStorage: met login van de server, per account.
  const [geavanceerd, setGeavanceerd] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  // De plek in de navbar waar een pagina op een telefoon zijn knoppen neerzet (#596).
  const [navSlot, setNavSlot] = useState(null)
  const [isOnboarding, setIsOnboarding] = useState(false)
  // Dashboards staan standaard uit (ENABLE_DASHBOARDS, #765): de frontend toont ze pas als de server dat zegt (#793).
  const [dashboardsEnabled, setDashboardsEnabled] = useState(false)
  // Welke bron met een omgevingsregel hier antwoord geeft (/api/config, #956); zonder antwoord geen.
  const [bronnen, setBronnen] = useState({})
  const [feedbackEnabled, setFeedbackEnabled] = useState(false)
  const [maxMessageChars, setMaxMessageChars] = useState(MAX_MESSAGE_CHARS)
  // Adres van de Prompt Library (/api/config, #1324, #1325); leeg, ook als de config niet laadt: dan geen verwijzing.
  const [promptLibraryBaseUrl, setPromptLibraryBaseUrl] = useState('')
  // The context limits of the server (#789): questions per conversation and messages the model sees.
  const [maxChatTurns, setMaxChatTurns] = useState(MAX_CHAT_TURNS)
  const [maxHistory, setMaxHistory] = useState(MAX_HISTORY)
  // The server ended the session (#499): the login screen says why. Logout needs no notice.
  const [sessionExpired, setSessionExpired] = useState(false)
  // The user erased all their data (#646): the login screen confirms it.
  const [gegevensVerwijderd, setGegevensVerwijderd] = useState(false)
  const [zoekOpen, setZoekOpen] = useState(false)
  const [teOpenenGesprek, setTeOpenenGesprek] = useState(null)

  // Bij unmount gaat de luisteraar voor een OS-wissel weg (#1639); een nieuwe modus vervangt hem in applyMode zelf.
  useEffect(() => { applyMode(settings.mode || 'system'); return stopSysteemLuisteraar }, [settings.mode])

  // Logout and a session the server ended (#480) leave the same state behind.
  const resetSession = useCallback(() => {
    stopTokenRefresh()
    clearLocalSessionData()
    wisPwaCaches()
    // The profile belongs to whoever logged out; on a shared device the next person starts fresh.
    localStorage.removeItem(STORAGE_SETTINGS)
    localStorage.removeItem(STORAGE_ONBOARDED)
    localStorage.removeItem(STORAGE_GEAVANCEERD)
    setSettings({})
    setGeavanceerd(false)
    setUser(null)
    setUserInfo(null)
    setShowSettings(false)
  }, [])

  useEffect(() => onSessionEnded(() => {
    resetSession()
    setSessionExpired(true)
  }), [resetSession])

  useEffect(() => {
    // A token in the URL means we just landed here via the SRAM callback
    // redirect — a fresh login, same as the password form's handleLogin.
    if (consumeTokenFromUrl()) clearLocalSessionData()

    // Met een bewaard token gaat /api/auth/user meteen mee, naast de statuscheck (#1662): die twee na elkaar kostten
    // een koude lading een extra rondgang. Wat het antwoord betekent (ook een 401), volgt pas na de status.
    const tokenBijLaden = getToken()
    const userVerzoek = tokenBijLaden ? vraagUserInfo(tokenBijLaden) : null
    userVerzoek?.catch(() => {})  // gelezen na de statuscheck, of niet als er geen login nodig is

    Promise.all([
      fetchAuthStatus().then(async ({ required, oidc_enabled }) => {
        setAuthRequired(required)
        setOidcEnabled(!!oidc_enabled)

        if (!required) {
          setUser('gast')
          return
        }

        const token = getToken()
        if (!token) {
          return  // Not authenticated
        }

        // Fetch user info from server (bestaat alleen met OIDC ingesteld)
        // Zonder OIDC (alleen wachtwoordlogin of geen login) geeft het endpoint 404 en valt dit terug op localStorage.
        // De verversing start voor elk bewaard token, ook als de gebruikersinfo even faalde (#1666): met OIDC aan
        // vernieuwt /api/auth/refresh ook een token uit de wachtwoordlogin, zonder OIDC stopt ze stil op de 404.
        try {
          const userInfo = await fetchUserInfo(token, token === tokenBijLaden ? userVerzoek : undefined)
          if (!getToken()) return  // The server refused the token: the session has ended
          startTokenRefresh(token)
          if (userInfo) {
            setUserInfo(userInfo)
            setUser(userInfo.name || userInfo.username)
          } else {
            // Geen OIDC ingesteld (het endpoint bestaat niet) of de server faalde
            // Fallback to localStorage if available
            const stored = getStoredUserInfo()
            if (stored) {
              setUserInfo(stored)
              setUser(stored.name || stored.username)
            } else {
              // Niets bewaard: toon een algemene gebruikersnaam
              setUser(token ? 'user' : null)
            }
          }
        } catch (err) {
          console.warn('Failed to fetch user info:', err)
          // Terugval: localStorage, net als zonder OIDC
          const stored = getStoredUserInfo()
          if (stored) {
            setUserInfo(stored)
            setUser(stored.name || stored.username)
          } else {
            setUser(null)
          }
        }
      }).catch(() => {
        // Zonder antwoord op de statuscheck (offline, server weg) bleef de app op "wordt geladen" staan: Promise.all
        // viel om en authLoading ging nooit uit. Nu toont de app de bewaarde sessie, of het loginscherm (#670).
        setAuthRequired(true)
        setUser(bewaardeSessieNaam())
      }),
      fetch('/api/config').then(r => r.json()).then(config => {
        setDashboardsEnabled(config.dashboards_enabled === true)
        const aan = config.bronnen && typeof config.bronnen === 'object' ? config.bronnen : {}
        setBronnen(aan)
        // De bronnen die de welkomst-, home- en privacytekst noemen (#1006), ook op /privacy vóór het inloggen.
        zetBronnenLijst(aan)
        setFeedbackEnabled(config.feedback_enabled === true)
        setMaxMessageChars(resolveMaxMessageChars(config.max_message_chars))
        setPromptLibraryBaseUrl(typeof config.prompt_library_base_url === 'string' ? config.prompt_library_base_url : '')
        setMaxChatTurns(resolveMaxChatTurns(config.max_chat_turns))
        setMaxHistory(resolveMaxHistory(config.max_history))
        zetTermijnen(config)
      }).catch(() => {
        setDashboardsEnabled(false)
      }),
      // Eén keer per paginalading; ook de keuzelijst in de instellingen gebruikt deze lijst (#836). Zonder lijst
      // blijft de keuzelijst leeg.
      fetch('/api/instellingen').then(r => {
        if (!r.ok) throw new Error(`instellingen: ${r.status}`)
        return r.json()
      }).then(setInstellingen).catch(() => {})
    ]).then(() => {
      setAuthLoading(false)
    })
  }, [])

  // "Geavanceerd" na het inloggen van de server (#1269), dus op elk apparaat dezelfde; zonder login uit deze browser.
  // Lukt het ophalen niet, dan blijft ze uit: de extra's zijn er pas als de server ze bevestigt.
  useEffect(() => {
    if (authLoading) return undefined
    if (!authRequired) {
      setGeavanceerd(laadLokaal())
      return undefined
    }
    if (!user || !getToken()) {
      setGeavanceerd(false)
      return undefined
    }
    let actueel = true
    fetchGeavanceerd().then(aan => { if (actueel) setGeavanceerd(aan) }).catch(() => { if (actueel) setGeavanceerd(false) })
    return () => { actueel = false }
  }, [authLoading, authRequired, user])

  // Only use the SRAM identity as instelling when it matches a known
  // instelling in the list we provide; otherwise ignore it so the user
  // picks (or keeps) their own value.
  const sramInstelling = userInfo ? matchKnownInstelling([userInfo.org, userInfo.institution, userInfo.email_domein, userInfo.email], instellingen) : null
  // What the kop shows is what the chat uses (#777): a recognised SRAM instelling until the user chooses one.
  const profiel = useMemo(() => effectiefProfiel(settings, sramInstelling), [settings, sramInstelling])

  // The onboarding opens while there is no profile yet (#777), after the password form and after SRAM alike.
  // Closing it counts as seen until logout.
  const geenProfiel = zonderProfiel(profiel)
  useEffect(() => {
    if (authLoading || !authRequired || !user || !geenProfiel || localStorage.getItem(STORAGE_ONBOARDED)) return
    setIsOnboarding(true)
    setShowSettings(true)
  }, [authLoading, authRequired, user, geenProfiel])

  const handleLogin = (u) => {
    clearLocalSessionData()
    setSessionExpired(false)
    setGegevensVerwijderd(false)
    setUser(u)
    // Ook na het wachtwoordformulier, zonder herladen (#1666); zonder OIDC geeft de verversing een 404 en stopt ze stil.
    startTokenRefresh(getToken())
  }

  // De instellingen komen samen uit de dialoog; "Geavanceerd" gaat apart naar de server (met login) of deze browser,
  // nooit in het profiel dat met de vragen meegaat (#1269).
  const handleSaveSettings = ({ geavanceerd: nieuw, ...newSettings }) => {
    setSettings(newSettings)
    localStorage.setItem(STORAGE_SETTINGS, JSON.stringify(newSettings))
    applyMode(newSettings.mode || 'system')
    if (typeof nieuw !== 'boolean' || nieuw === geavanceerd) return
    if (!authRequired) {
      bewaarLokaal(nieuw)
      setGeavanceerd(nieuw)
      return
    }
    // Pas na het antwoord van de server: zo toont de app geen modelkeuze die de server nog niet laat gelden.
    putGeavanceerd(nieuw).then(setGeavanceerd).catch(err => console.warn('Geavanceerd niet bewaard:', err))
  }

  const handleCloseSettings = () => {
    localStorage.setItem(STORAGE_ONBOARDED, '1')
    setIsOnboarding(false)
    setShowSettings(false)
  }

  const openRapport = (workbook) => {
    navigate('/rapporten', workbook ? { state: { pendingWorkbook: workbook } } : undefined)
  }

  // The search palette (#602): Ctrl/⌘K or the search button, on every route once logged in. A conversation
  // picked there opens in the chat (ChatPage reads `teOpenenGesprek`), a report on /rapporten by its id.
  const openZoeken = useCallback(() => setZoekOpen(true), [])
  useZoekSneltoets(!authLoading && (!authRequired || user) ? openZoeken : null)
  const openGesprekUitZoeken = (id) => {
    setZoekOpen(false)
    setTeOpenenGesprek(id)
    navigate('/chat')
  }
  const bewaak = useBewaak()
  const openRapportUitZoeken = (id) => {
    setZoekOpen(false)
    bewaak(() => navigate(`/rapporten?id=${encodeURIComponent(id)}`))
  }
  const gesprekGeopend = useCallback(() => setTeOpenenGesprek(null), [])

  // A question from a link (#709) waits through the login; once in, the chat takes it. SRAM lands back on /.
  const vraagUitLink = useVraagUitLink()
  useEffect(() => {
    if (authLoading || (authRequired && !user)) return
    if (location.pathname !== '/chat' && wachtVoorgevuldeVraag()) navigate('/chat', { replace: true })
  }, [authLoading, authRequired, user, location.pathname, navigate, vraagUitLink])

  if (authLoading) return <div className="app-loading" role="status">openEDUdata+ wordt geladen…</div>

  if (authRequired && !user) {
    // De privacy-informatie moet vóór het inloggen te lezen zijn (#477): de loginpagina linkt ernaar.
    // Buiten de shell, dus met een eigen <main> en skiplink (#1177).
    if (location.pathname === '/privacy') {
      return (
        <>
          <SkipLink />
          <main id={MAIN_ID} tabIndex={-1}><PrivacyPage standalone /></main>
        </>
      )
    }
    return <LoginPage onLogin={handleLogin} oidcEnabled={oidcEnabled} sessionExpired={sessionExpired} gegevensVerwijderd={gegevensVerwijderd} />
  }

  // Logging out is immediate here, but the token is revoked on the server only once a save of the open
  // conversation that is still under way has landed (#635): it carries that token. A delete still in its undo
  // period goes first, while the token is there, and is waited for like a save (#778); so do the deletes in the queue
  // that the server has not confirmed yet (#801), before the wipe below empties it.
  const handleLogout = () => {
    rondAfVoorUitloggen()
    verstuurWachtrij()
    const token = getToken()
    clearToken()
    resetSession()
    wachtOpOpslag().then(() => logout(token))
  }

  // "Verwijder al mijn gegevens" (#646): the server erased the account and revoked this token, so no logout call.
  // The browser copy and the profile go as on logout; the dialog already waited for saves under way.
  const handleGegevensVerwijderd = () => {
    clearToken()
    resetSession()
    wisRecent() // not part of a logout (#603), but the IDs it holds point to conversations that are gone now (#1115)
    setGegevensVerwijderd(true)
  }

  const openInstellingen = () => { setIsOnboarding(false); setShowSettings(true) }

  return (
    <GeavanceerdContext.Provider value={geavanceerd}>
      <SkipLink />
      {/* Alleen op de chat, direct na de eerste: daar ligt het invoerveld achter de hele zijbalk (#1533). */}
      {location.pathname === '/chat' && <SkipLink doelen={[CHAT_INVOER_ID, GESPREK_ID]}>Naar het invoerveld</SkipLink>}
      <Nav
        user={user}
        onLogout={authRequired ? handleLogout : null}
        onOpenSettings={openInstellingen}
        instelling={profiel.instelling}
        dashboardsEnabled={dashboardsEnabled}
        slotRef={setNavSlot}
        onZoek={openZoeken}
      />
      <BronStatusMelding opChat={location.pathname === '/chat'} />
      <main className="page-wrap" id={MAIN_ID} tabIndex={-1}>
        <NavSlotContext.Provider value={navSlot}>
          <ErrorBoundary key={location.pathname}>
            <Suspense fallback={<div className="app-loading" role="status">Pagina wordt geladen…</div>}>
              <Routes>
                <Route path="/" element={<HomePage dashboardsEnabled={dashboardsEnabled} feedbackEnabled={feedbackEnabled} functie={profiel.functie} promptLibraryBaseUrl={promptLibraryBaseUrl} />} />
                <Route path="/chat" element={<ChatPage openRapport={openRapport} settings={profiel} sector={instellingType(profiel.instelling, instellingen)} bronnen={bronnen} user={user} feedbackEnabled={feedbackEnabled} maxMessageChars={maxMessageChars} maxChatTurns={maxChatTurns} maxHistory={maxHistory} teOpenenGesprek={teOpenenGesprek} onGesprekGeopend={gesprekGeopend} promptLibraryBaseUrl={promptLibraryBaseUrl} />} />
                <Route path="/dashboards" element={dashboardsEnabled ? <BronnenAan.Provider value={bronnen}><DashboardPage settings={profiel} instellingen={instellingen} bronnen={bronnen} feedbackEnabled={feedbackEnabled} onOpenSettings={openInstellingen} /></BronnenAan.Provider> : <NotFoundPage unavailable dashboardsEnabled={dashboardsEnabled} />} />
                <Route path="/rapporten" element={<RapportenPage settings={profiel} feedbackEnabled={feedbackEnabled} />} />
                <Route path="/privacy" element={<PrivacyPage />} />
                <Route path="/bronnen" element={<BronActualiteitPage />} />
                <Route path="*" element={<NotFoundPage dashboardsEnabled={dashboardsEnabled} />} />
              </Routes>
            </Suspense>
          </ErrorBoundary>
        </NavSlotContext.Provider>
      </main>
      {zoekOpen && (
        <ZoekPalet onClose={() => setZoekOpen(false)} onOpenGesprek={openGesprekUitZoeken} onOpenRapport={openRapportUitZoeken} />
      )}
      {showSettings && (
        <SettingsModal
          settings={settings}
          onSave={handleSaveSettings}
          onClose={handleCloseSettings}
          onLogout={authRequired ? handleLogout : null}
          onGegevensVerwijderd={authRequired ? handleGegevensVerwijderd : null}
          isOnboarding={isOnboarding}
          feedbackEnabled={feedbackEnabled}
          sramName={userInfo?.name || null}
          sramInstelling={sramInstelling || null}
          sramIdentity={userInfo ? [userInfo.org, userInfo.institution, userInfo.email_domein].filter(Boolean) : []}
          instellingen={instellingen}
          geavanceerd={geavanceerd}
        />
      )}
    </GeavanceerdContext.Provider>
  )
}

class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false }
  }
  static getDerivedStateFromError() { return { hasError: true } }
  componentDidCatch(error, info) {
    console.error('[ErrorBoundary]', error, info?.componentStack)
  }
  render() {
    if (this.state.hasError) return (
      <div style={{ padding: 32, textAlign: 'center' }}>
        <p style={{ color: '#DC2626', marginBottom: 16 }}>Er is een onverwachte fout opgetreden.</p>
        <button type="button" style={{ marginRight: 8 }} onClick={() => this.setState({ hasError: false })}>Probeer opnieuw</button>
        <button type="button" onClick={() => window.location.reload()}>Pagina vernieuwen</button>
      </div>
    )
    return this.props.children
  }
}
