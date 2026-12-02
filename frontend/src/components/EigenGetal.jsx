import { useId, useState } from 'react'
import { EIGEN_GETAL_WEG, eigenGetalFout } from '../eigenGetal'

// "Wijkt af van je eigen cijfer?" onder een antwoord met precies één hoofdgetal (#1258). De server zet `hoofdgetal`
// alleen bij zo'n antwoord; de knop opent een veld voor één getal, de server legt het naast het onze en noemt de
// bekende redenen voor een verschil, met hun grootte uit code. Geen vrije tekst: wat geen getal is, gaat niet weg.
// status (eigenGetalStatus in eigenGetal.js, #1276): 'open' werkt; 'wacht' staat even uit tot de server na een
// (her)verbinding zegt welke getallen hij kent; 'weg' staat uit met de reden en, met onOpnieuw, een knop die de vraag
// opnieuw stelt: zo loopt invoer nooit uit op een fout.
export default function EigenGetal({ hoofdgetal, onVerstuur, busy = false, status = 'open', onOpnieuw = null }) {
  const [open, setOpen] = useState(false)
  const [waarde, setWaarde] = useState('')
  const [fout, setFout] = useState(null)
  const veldId = useId()
  const uitlegId = useId()
  const foutId = useId()
  const redenId = useId()
  if (!hoofdgetal?.id || !onVerstuur) return null

  if (status === 'weg') {
    return (
      <div className="eigen-getal eigen-getal-weg">
        <button type="button" className="message-continue" disabled aria-describedby={redenId}>
          Wijkt af van je eigen cijfer?
        </button>
        <p id={redenId} className="eigen-getal-uitleg">{EIGEN_GETAL_WEG}</p>
        {onOpnieuw && (
          <button type="button" className="message-continue" onClick={onOpnieuw} disabled={busy}>Vraag opnieuw stellen</button>
        )}
      </div>
    )
  }

  if (!open || status !== 'open') {
    return (
      <div className="eigen-getal">
        <button type="button" className="message-continue" onClick={() => setOpen(true)} disabled={busy || status !== 'open'}>
          Wijkt af van je eigen cijfer?
        </button>
      </div>
    )
  }

  const verstuur = (e) => {
    e.preventDefault()
    const melding = eigenGetalFout(waarde)
    setFout(melding)
    if (melding) return
    if (onVerstuur(hoofdgetal.id, waarde.trim())) {
      setOpen(false)
      setWaarde('')
    }
  }

  return (
    <form className="eigen-getal eigen-getal-open" onSubmit={verstuur} noValidate>
      <label htmlFor={veldId} className="eigen-getal-label">Je eigen cijfer</label>
      <div className="eigen-getal-rij">
        <input
          id={veldId}
          className="eigen-getal-veld"
          type="text"
          inputMode="numeric"
          autoComplete="off"
          value={waarde}
          onChange={e => { setWaarde(e.target.value); setFout(null) }}
          aria-describedby={fout ? `${uitlegId} ${foutId}` : uitlegId}
          aria-invalid={fout ? 'true' : undefined}
          maxLength={20}
        />
        <button type="submit" className="eigen-getal-knop" disabled={busy}>Vergelijk</button>
        <button type="button" className="message-continue" onClick={() => { setOpen(false); setFout(null) }}>Annuleer</button>
      </div>
      {fout && <div id={foutId} className="eigen-getal-fout" role="alert">{fout}</div>}
      <p id={uitlegId} className="eigen-getal-uitleg">
        Alleen een getal, bijvoorbeeld uit je eigen administratie of een jaarverslag. De app zet het naast het getal
        hierboven en noemt de bekende redenen voor een verschil, met hun grootte als die uit open data volgt. Je getal
        is jouw invoer: het staat in het gesprek, maar telt nergens als bron.
      </p>
    </form>
  )
}
