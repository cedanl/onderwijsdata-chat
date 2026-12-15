import { Link } from 'react-router-dom'
import { useDocumentTitle, pageTitle } from '../hooks/useDocumentTitle'

// An unknown path says so (404); a page that exists but is switched off says that
// instead, so a followed link is never mistaken for a typo (#223).
// Naast de startpagina biedt hij de chat en, als die aan staan, de dashboards aan (#1697): een gebroken link loopt zo
// niet dood. De variant `unavailable` is de uitgezette dashboardpagina zelf; daar staat geen dashboardlink.
// Elke link blijft heel op een telefoon: de regel breekt tussen de links, niet midden in "Naar de dashboards".
const HEEL = { whiteSpace: 'nowrap' }

export default function NotFoundPage({ unavailable = false, dashboardsEnabled = false }) {
  useDocumentTitle(pageTitle(unavailable ? 'Dashboards' : 'Pagina niet gevonden'))
  return (
    <div className="notfound" role="alert">
      <h1>{unavailable ? 'Nog niet beschikbaar' : 'Deze pagina bestaat niet (meer)'}</h1>
      <p>
        {unavailable
          ? 'Deze functie staat op dit moment uit. De link is wel goed: probeer het later opnieuw.'
          : 'Controleer de link, of ga terug naar de startpagina.'}
      </p>
      <p>
        <Link to="/" className="notfound-link" style={HEEL}>Terug naar de startpagina</Link>
        {' · '}
        <Link to="/chat" className="notfound-link" style={HEEL}>Naar de chat</Link>
        {dashboardsEnabled && !unavailable && <>{' · '}<Link to="/dashboards" className="notfound-link" style={HEEL}>Naar de dashboards</Link></>}
      </p>
    </div>
  )
}
