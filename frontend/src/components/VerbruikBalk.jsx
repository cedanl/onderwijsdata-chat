import { ariaTekst, niveau } from '../verbruik'

// De meter van het tokenbudget (#1463): een balk met role="progressbar", gevuld tot het percentage van de periode die
// het eerst op is. De schermlezer hoort de zin uit ariaTekst, niet alleen het getal.
export default function VerbruikBalk({ verbruik }) {
  return (
    <span
      className={`verbruik-balk verbruik-balk--${niveau(verbruik)}`}
      role="progressbar"
      aria-label="Verbruik"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={verbruik.percentage}
      aria-valuetext={ariaTekst(verbruik)}
    >
      <span className="verbruik-vulling" style={{ width: `${verbruik.percentage}%` }} />
    </span>
  )
}
