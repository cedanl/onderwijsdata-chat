// One step in the reasoning card. Green only when the step delivered; an empty filter or a
// failed step says so, with the values that do exist when the server sent them (#386).
// A failed step that a later attempt made good is dimmed and says so (#426).
// Een mislukte stap waarvan de nieuwe poging nog loopt (`retrying`, #1694), staat neutraal: geen rode fout, geen
// "mislukt" voor een schermlezer, maar dat de app het opnieuw probeert. Lukt ook die poging niet, dan wordt hij rood.
// children: what belongs under this step, such as its code on a phone (#595).
const UITLEG = {
  recovered: 'Een volgende poging lukte; het antwoord gebruikt die.',
  error: 'Het filter kon niet op de data worden uitgevoerd.',
}
export const OPNIEUW_GEPROBEERD = 'Lukte niet; wordt opnieuw geprobeerd'

function statusKlasse(tool) {
  if (!tool.status || !tool.done) return ''
  if (tool.retrying && !tool.recovered) return ' retrying'
  return ` ${tool.status}${tool.recovered ? ' recovered' : ''}`
}

export default function ReasoningStep({ tool, children = null }) {
  const status = statusKlasse(tool)
  const wacht = status === ' retrying'
  const suggesties = tool.recovered || wacht ? [] : Object.entries(tool.suggesties || {})
  const uitleg = tool.done && !wacht && (tool.recovered ? UITLEG.recovered : UITLEG[tool.status])
  const tekst = wacht ? OPNIEUW_GEPROBEERD : (tool.done && tool.statusLabel) || tool.label
  return (
    <div className={`reasoning-step${status}`}>
      <div className={`reasoning-step-dot${tool.done ? ' done' : ''}${status}`} />
      <div className="reasoning-step-body">
        <span>{tekst}</span>
        {uitleg && <p className="reasoning-step-uitleg">{uitleg}</p>}
        {suggesties.length > 0 && (
          <ul className="reasoning-step-hints">
            {suggesties.map(([kolom, waarden]) => (
              <li key={kolom}>{kolom}: {Array.isArray(waarden) ? waarden.join(', ') : waarden}</li>
            ))}
          </ul>
        )}
        {children}
      </div>
    </div>
  )
}
