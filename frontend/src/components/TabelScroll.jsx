import { useContext } from 'react'
import { VraagNummer, metVraagNummer } from '../tabelNaam'
// Een markdown-tabel in een antwoord scrolt zelf zijwaarts als hij breder is dan de tekstkolom (#626). Zonder
// deze verpakking duwde een brede tabel de hele berichtenlijst breder dan het scherm. Focusbaar, zodat ook wie
// met het toetsenbord werkt de tabel kan verschuiven. `label` noemt de regio (de dashboards, #905); in een antwoord
// komt de naam van de rehype-stap uit tabelNaam.js (#1384, "Tabel: <eerste kolomkop>"); anders "Tabel".
// node is react-markdown's AST node, not a DOM attribute. `vast` (#1525): de box krijgt een maximale hoogte en de
// kolomkoppen en de eerste kolom blijven staan bij het scrollen (styles.css, .tabel-scroll--vast); alleen waar gevraagd.
// In een chatantwoord komt het vraagnummer erachter ("Tabel: Jaar, bij vraag 2", #1534); een vaste `label` blijft zoals hij is.
export default function TabelScroll({ node, label, vast = false, children, ...props }) {
  const vraagNummer = useContext(VraagNummer)
  const naam = label || metVraagNummer(node?.data?.tabelNaam || 'Tabel', vraagNummer)
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must take focus (WCAG 2.1.1); not every browser focuses it by itself
    <div className={vast ? 'tabel-scroll tabel-scroll--vast' : 'tabel-scroll'} role="region" aria-label={naam} tabIndex={0} onScroll={geefScrollDoor}>
      <table {...props}>{children}</table>
    </div>
  )
}

// Een open herkomst van een getal in de tabel hangt buiten deze scrollbox, anders knipte die hem af (#657,
// styles.css); met de scrollpositie als CSS-variabele schuift hij met de tabel mee.
function geefScrollDoor(e) {
  const box = e.currentTarget
  box.style.setProperty('--tabel-scroll-x', `${box.scrollLeft}px`)
  box.style.setProperty('--tabel-scroll-y', `${box.scrollTop}px`)
}
