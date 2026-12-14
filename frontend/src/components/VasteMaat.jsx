import { VASTE_MAAT_UITLEG, sleutelTekst, vasteMaat, vasteMaatLabel, vastgelegdTekst } from '../vasteMaat'

// "Vaste maat: <naam>" onder een antwoord dat alleen op get_maat rust (#1242), met de teldefinitie in een uitklap. De
// server zet het veld uit de stappen, nooit uit de modeltekst; zonder geldig veld staat er niets. Het label noemt de
// leesbare naam; de technische sleutel en de vastlegging (issue en datum) staan er alleen met Geavanceerd aan (#1693,
// besluit #1269).
export default function VasteMaat({ waarde, geavanceerd = false }) {
  const vm = vasteMaat(waarde)
  if (!vm) return null
  return (
    <details className="vaste-maat">
      <summary>{vasteMaatLabel(vm)}</summary>
      <div className="vaste-maat-uitleg">
        <p>{VASTE_MAAT_UITLEG}</p>
        <p>Teldefinitie: {vm.teldefinitie}</p>
        {geavanceerd && <p>{sleutelTekst(vm)}</p>}
        {geavanceerd && <p>{vastgelegdTekst(vm)}</p>}
      </div>
    </details>
  )
}
