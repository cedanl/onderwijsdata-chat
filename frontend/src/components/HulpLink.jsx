import { FAQ_URL, NIEUW_TABBLAD } from '../hulp'

// Het pijltje achter een link die op een andere site opent, zoals bij de Prompt Library (#1324, #1325).
function ExternIcoon() {
  return (
    <svg className="extern-icoon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" /><polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
    </svg>
  )
}

// "Hulp" in de voet en de menu's (#1697): de veelgestelde vragen op de docs-site, in een nieuw tabblad. De className
// neemt de stijl van de plek over (disclaimer-link, sources-link, navbar-menu-item), zoals bij PrivacyLink. De naam
// voor de schermlezer begint met de zichtbare tekst en zegt waar de link heen gaat.
// onClick: een menu sluit zich bij de keuze; de link opent toch, in een nieuw tabblad.
export default function HulpLink({ className = 'disclaimer-link', tekst = 'Hulp', onClick }) {
  return (
    <a
      className={className} href={FAQ_URL} target="_blank" rel="noopener noreferrer" onClick={onClick}
      aria-label={`${tekst}: veelgestelde vragen ${NIEUW_TABBLAD}`}
    >
      {/* Het pijltje breekt niet los van het woord af naar een eigen regel. */}
      <span className="extern-woord">{tekst}<ExternIcoon /></span>
    </a>
  )
}

// In de lege chat, naast de verwijzing naar de Prompt Library (#1697): ook zonder library-adres. Zelfde opmaak als die
// regel; de extra klasse hulp-tip onderscheidt hem.
export function HulpTip() {
  return (
    <p className="prompt-library-tip hulp-tip">
      Hoe werkt het?{' '}
      <a className="prompt-library-link" href={FAQ_URL} target="_blank" rel="noopener noreferrer" aria-label={`Veelgestelde vragen ${NIEUW_TABBLAD}`}>
        Veelgestelde <span className="extern-woord">vragen<ExternIcoon /></span>
      </a>
    </p>
  )
}
