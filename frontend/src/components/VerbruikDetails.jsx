import { vernieuwing, vragen } from '../verbruik'

// Wat er achter de meter zit (#1463): per periode het percentage, ongeveer hoeveel vragen er nog in passen, de vragen
// van dit gesprek tegen het maximum en wanneer het budget vernieuwt. In de popover op desktop en in het ⋯-menu op een
// telefoon. vragenInGesprek, maxVragen: de vragen van dit gesprek en de grens per gesprek (maxChatTurns).
export default function VerbruikDetails({ verbruik, vragenInGesprek = 0, maxVragen = 0 }) {
  return (
    <>
      <dl className="verbruik-details">
        {verbruik.dag !== null && (
          <div><dt>Vandaag</dt><dd>{verbruik.dag}% van het dagbudget</dd></div>
        )}
        {verbruik.maand !== null && (
          <div><dt>Deze maand</dt><dd>{verbruik.maand}% van het maandbudget</dd></div>
        )}
        <div><dt>Nog ongeveer</dt><dd>{vragen(verbruik.vragenOver)}</dd></div>
        {maxVragen > 0 && (
          <div><dt>Vragen in dit gesprek</dt><dd>{vragenInGesprek}/{maxVragen}</dd></div>
        )}
        <div><dt>Vernieuwt</dt><dd>{vernieuwing(verbruik)}</dd></div>
      </dl>
      <p className="verbruik-noot">Een schatting: zware vragen en rapporten kosten meer.</p>
    </>
  )
}
