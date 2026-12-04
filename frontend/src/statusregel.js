// De statusregel onder een antwoord dat niet gewoon klaar is (#1386): gestopt met de stopknop, afgebroken op de
// maximale lengte, of leeg. Message.jsx toont hem; de live-regio van ChatPage leest hem voor. Een stop door de
// tijdsgrens of door weggaan heeft een eigen regel met eigen tekst (Message.jsx), en valt hier dus buiten.
export const GESTOPT = 'Genereren gestopt'
export const AFGEBROKEN = 'Antwoord afgebroken: de maximale lengte is bereikt.'
export const LEEG = 'Geen antwoord ontvangen — stuur je vraag opnieuw'

export function statusregel(msg) {
  if (msg.stopped && !msg.timeout && !msg.weggegaan) return GESTOPT
  if (msg.truncated) return AFGEBROKEN
  if (msg.empty) return LEEG
  return ''
}
