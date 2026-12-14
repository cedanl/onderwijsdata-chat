import { useBronStatus } from '../hooks/useBronStatus'

// Welke bronnen nu niet live zijn (#1057). Alleen dan staat er iets; zijn alle bronnen live, dan blijft de regio leeg en
// neemt ze geen ruimte in. De live-regio is altijd gemonteerd (zoals bij ConnectionStatus): een regio die samen met haar
// tekst verschijnt, wordt vaak niet voorgelezen. De tekst komt van de server, dus de melding noemt nooit meer dan de
// server prijsgeeft. Ze ligt vast onder de navigatie, over de pagina (#1620); op de chat (`opChat`) midden boven het
// gesprek, naast de gesprekkenbalk.
export default function BronStatusMelding({ opChat = false }) {
  const nietLive = useBronStatus()
  return (
    <div className={opChat ? 'bronstatus bronstatus--chat' : 'bronstatus'} role="status" aria-live="polite">
      {nietLive.map(bron => (
        <p key={bron.bron} className="bronstatus-melding">{bron.tekst}</p>
      ))}
    </div>
  )
}
