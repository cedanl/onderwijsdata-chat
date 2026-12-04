import { Markdown } from './MessageContent'
import WachtTekst from './WachtTekst'

// An answer the check took back (#398): out of the way, but still there to see.
// Only a version that differs from the final answer, with the check's reason (CH-01):
// an empty block, or one with the same text as the answer, says nothing.
// The heading is plain language: "ingetrokken" read as internal noise (#496, F-01).
// `wacht` (#1254): zolang het antwoord loopt, wachten ook hier de getallen die de controle toetst; de regel van de
// server, of null zonder regel. Weggelaten (het antwoord is klaar) staat de eerdere versie zoals ze was.
// `afgebroken` (#1385): het antwoord brak af voor de controle; de getallen komen niet meer.
export default function IngetrokkenVersies({ versies, eindtekst = '', wacht = undefined, afgebroken = false }) {
  const anders = (versies || []).filter(v => v.tekst?.trim() && v.tekst.trim() !== eindtekst.trim())
  if (!anders.length) return null
  return (
    <details className="message-ingetrokken">
      <summary>
        {anders.length === 1
          ? 'Eerste versie van dit antwoord is aangepast na controle — bekijk de eerdere versie en de reden'
          : `${anders.length} eerdere versies van dit antwoord zijn aangepast na controle — bekijk ze en de reden`}
      </summary>
      {anders.map((v, i) => (
        <div key={i}>
          {v.reden?.length > 0 && (
            <p className="message-ingetrokken-reden">
              Reden: {wacht === undefined ? v.reden.join(' ') : <WachtTekst tekst={v.reden.join(' ')} regel={wacht} afgebroken={afgebroken} />}
            </p>
          )}
          {/* Als markdown, zoals het antwoord zelf: de sterretjes van het model blijven niet letterlijk staan (#1110). */}
          <div className="message-ingetrokken-tekst"><Markdown text={v.tekst} wacht={wacht} afgebroken={afgebroken} /></div>
        </div>
      ))}
    </details>
  )
}
