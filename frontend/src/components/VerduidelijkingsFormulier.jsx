import { useEffect, useId, useRef, useState } from 'react'
import {
  MAX_ANDERS, antwoordRegels, antwoordenUit, beginStaat, fouten, kies, metTekst, staatUitAntwoord, zichtbareVragen,
} from '../formulierState'

// Het verduidelijkingsformulier (#1304, #1306): alle open vragen bij één vraag in één blok. Per vraag een fieldset met
// de vraag als legend, radioknoppen (vinkjes bij `meerdere`) en altijd "Anders" met een tekstveld. De aanbevolen optie
// staat vooraf gekozen, dus één klik op "Antwoorden bevestigen" (of Enter) bevestigt alles. Een vraag met `alleen_bij`
// verschijnt pas als die optie op de eerdere vraag gekozen is.
// Na verzenden klapt het formulier in tot een overzicht (per vraag "kop: waarde"); "Wijzig" opent het weer, zolang de
// server het formulier nog open heeft (`wijzigbaar`). Wat er van het formulier werd, komt uit het gesprek
// (formulierStatus in formulierState.js), zodat een heropend gesprek hetzelfde toont.
// onVerstuur: (antwoorden) => verstuurd?. Onder het formulier staat geen knop die de vraag terug in het invoerveld zet
// (#1312): het formulier heeft al "Anders" met een tekstveld per vraag, en de vraag opnieuw stellen kan altijd daar.
const STATUSREGEL = {
  voorbij: 'Je stelde een nieuwe vraag; dit formulier is niet ingevuld.',
  verlopen: 'Dit formulier is niet meer open. Stel je vraag opnieuw.',
}

// De gekozen optie, anders de eerste: waar Tab in een radiogroep ook landt.
const eersteKeuze = el => el?.querySelector('input:checked') ?? el?.querySelector('input')

// De naam van het blok (#1384): met twee formulieren in een gesprek heetten ze allebei "Wat bedoel je precies?"
// (axe: landmark-unique). Nu de vraag waar het bij hoort: die van de gebruiker, anders de eerste vraag van het
// formulier; zonder beide de kop. De zichtbare kop blijft gelijk.
const KOP = 'Wat bedoel je precies?'
export function formulierNaam(formulier, vraag) {
  const bij = (vraag || formulier?.vragen?.[0]?.vraag || '').replace(/\s+/g, ' ').trim()
  return bij ? `Verduidelijking bij: ${bij}` : KOP
}

// vraag: de vraag van de gebruiker waar dit formulier bij hoort, of null.
export default function VerduidelijkingsFormulier({
  formulier, status = 'verlopen', antwoord = null, wijzigbaar = false, onVerstuur = null,
  busy = false, vraag = null,
}) {
  const naamId = useId()
  const ref = useRef(null)
  const [bewerken, setBewerken] = useState(false)
  const [staat, setStaat] = useState(() => (formulier ? beginStaat(formulier) : {}))
  // Na een mislukte poging tot bevestigen staan de meldingen bij de vragen, en ze lopen mee met wat je invult.
  const [poging, setPoging] = useState(false)
  // Waar de focus heen moet na een eigen actie: het formulier verdwijnt of verschijnt onder de knop die hem had.
  const focusNaRef = useRef(null)

  const invullen = !!onVerstuur && (status === 'open' || (status === 'beantwoord' && bewerken && wijzigbaar))

  // Een formulier dat net binnenkwam, krijgt de focus (zoals de plankaart): een schermlezer leest het voor en het
  // toetsenbord is er meteen.
  useEffect(() => {
    if (status === 'open') ref.current?.focus()
    // Alleen bij het binnenkomen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const doel = focusNaRef.current
    focusNaRef.current = null
    if (doel === 'blok') ref.current?.focus()
    if (doel === 'eerste') eersteKeuze(ref.current)?.focus()
  }, [invullen])

  if (!formulier) return null

  const meldingen = poging ? fouten(formulier, staat) : {}
  const vragen = zichtbareVragen(formulier, staat)

  const veldVan = sleutel => {
    const set = [...(ref.current?.querySelectorAll('fieldset') ?? [])].find(f => f.dataset.sleutel === sleutel)
    return set?.querySelector('input[type="text"]') ?? eersteKeuze(set)
  }

  const bevestig = e => {
    e.preventDefault()
    if (busy || !invullen) return
    const mis = fouten(formulier, staat)
    const eerste = Object.keys(mis)[0]
    if (eerste) {
      setPoging(true)
      veldVan(eerste)?.focus()
      return
    }
    if (!onVerstuur(antwoordenUit(formulier, staat))) return
    setPoging(false)
    setBewerken(false)
    focusNaRef.current = 'blok'
  }

  const wijzig = () => {
    setStaat(staatUitAntwoord(formulier, antwoord))
    setPoging(false)
    setBewerken(true)
    focusNaRef.current = 'eerste'
  }

  const annuleer = () => {
    setBewerken(false)
    setPoging(false)
    focusNaRef.current = 'blok'
  }

  const kop = <h2 className="formulier-kop">{KOP}</h2>
  const blokNaam = formulierNaam(formulier, vraag)

  if (!invullen) {
    const regels = status === 'beantwoord' ? antwoordRegels(formulier, antwoord) : []
    return (
      <section ref={ref} className="formulier formulier-dicht" aria-label={blokNaam} tabIndex={-1}>
        {kop}
        {status === 'beantwoord' ? (
          <ul className="formulier-overzicht" aria-label="Je antwoorden">
            {regels.map(r => (
              <li key={r.sleutel}><span className="formulier-overzicht-kop">{r.kop}:</span> {r.waarden.join(', ')}</li>
            ))}
          </ul>
        ) : (
          <ul className="formulier-vragenlijst">
            {formulier.vragen.filter(v => !v.alleen_bij).map(v => <li key={v.sleutel}>{v.vraag}</li>)}
          </ul>
        )}
        {status === 'beantwoord' && wijzigbaar && onVerstuur && (
          <button type="button" className="formulier-knop formulier-wijzig" onClick={wijzig} disabled={busy}>Wijzig</button>
        )}
        {STATUSREGEL[status] && <p className="formulier-status" role="status">{STATUSREGEL[status]}</p>}
      </section>
    )
  }

  return (
    <section ref={ref} className="formulier" aria-label={blokNaam} tabIndex={-1}>
      {kop}
      {/* Een echte form: Enter in een veld of op een optie bevestigt ook. Zonder eigen naam, het blok draagt de kop. */}
      <form className="formulier-form" onSubmit={bevestig} noValidate>
        {vragen.map(v => {
          const s = staat[v.sleutel]
          const naam = `${naamId}-${v.sleutel}`
          const type = v.meerdere ? 'checkbox' : 'radio'
          const melding = meldingen[v.sleutel]
          const meldingId = `${naam}-melding`
          return (
            <fieldset key={v.sleutel} className="formulier-vraag" data-sleutel={v.sleutel}
              aria-describedby={melding ? meldingId : undefined}>
              <legend className="formulier-legend">
                {v.vraag}{v.meerdere && <span className="formulier-meerdere"> (meer keuzes mogelijk)</span>}
              </legend>
              {v.opties.map(o => (
                <label key={o.label} className="formulier-optie">
                  <input type={type} name={naam} value={o.label} checked={s.keuzes.includes(o.label)}
                    onChange={e => setStaat(st => kies(st, v, o.label, e.target.checked))} />
                  <span>{o.label}{o.beschrijving ? ` — ${o.beschrijving}` : ''}</span>
                </label>
              ))}
              <label className="formulier-optie">
                <input type={type} name={naam} value="" checked={s.anders}
                  onChange={e => setStaat(st => kies(st, v, null, e.target.checked))} />
                <span>Anders</span>
              </label>
              {s.anders && (
                <input type="text" className="formulier-anders" aria-label={`Anders: ${v.vraag}`} value={s.tekst}
                  maxLength={MAX_ANDERS} onChange={e => setStaat(st => metTekst(st, v, e.target.value))}
                  aria-invalid={melding ? true : undefined} aria-describedby={melding ? meldingId : undefined} />
              )}
              {melding && <p id={meldingId} className="formulier-melding">{melding}</p>}
            </fieldset>
          )
        })}
        <div className="formulier-knoppen">
          <button type="submit" className="formulier-knop formulier-bevestig" disabled={busy}>Antwoorden bevestigen</button>
          {bewerken && <button type="button" className="formulier-knop formulier-annuleer" onClick={annuleer}>Annuleren</button>}
        </div>
      </form>
    </section>
  )
}
