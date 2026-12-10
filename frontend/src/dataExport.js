// The tables behind an answer: what query_data, run_analysis and get_maat left in the store (#269).
// The server only names a table for a step that delivered rows; the status check
// keeps a step that was later marked empty or failed out of the export.
import { citatieRijen } from './citatieCsv'
import { isFiguurBericht } from './figuurGroep'

export function exportKeys(tools) {
  const keys = (tools || []).filter(t => t.exportKey && !t.status).map(t => t.exportKey)
  return [...new Set(keys)]
}

// De tabellen in de volgorde voor de knoppen (#1543), elk met `onderAntwoord`: een getal in de tekst citeert die tabel
// (`citaties[].data_key`, agent/citaties.py). Eerst de geciteerde tabellen, in de volgorde van hun eerste citatie in
// de tekst (de server geeft de citaties in tekstvolgorde), daarna de andere in stapvolgorde: de tussenstappen. Een
// eigen berekening (run_analysis) die het antwoord citeert, heeft haar eigen key; de selectie die het script las, wordt
// dan zelf niet geciteerd en is een tussenstap. Citeert geen getal één van deze tabellen (geen citaties, of alleen
// citaties zonder of met een andere key), dan valt er niets af te leiden: alles blijft onder het antwoord, zoals vroeger.
export function exportTabellen(tools, citaties) {
  const keys = exportKeys(tools)
  const geciteerd = []
  for (const c of Array.isArray(citaties) ? citaties : []) {
    const key = c && typeof c.data_key === 'string' ? c.data_key : null
    if (key && keys.includes(key) && !geciteerd.includes(key)) geciteerd.push(key)
  }
  if (!geciteerd.length) return keys.map(key => ({ key, onderAntwoord: true }))
  return [
    ...geciteerd.map(key => ({ key, onderAntwoord: true })),
    ...keys.filter(key => !geciteerd.includes(key)).map(key => ({ key, onderAntwoord: false })),
  ]
}

// De eerste '#'-regel van de CSV van een tussenstap (#1543): het voorbehoud eronder hoort bij het antwoord, niet bij
// deze tabel.
export const TUSSENSTAP_REGEL = 'Tussenstap: de getallen in deze tabel staan niet in het antwoord. '
  + 'Het Uitgangspunt hieronder hoort bij het antwoord.'

// De knopnaam per tabel: één tabel heet zoals altijd, anders "Tabel N" voor het antwoord en "Tussenstap N" ernaast,
// elk met een eigen telling.
export function exportLabels(tabellen) {
  if (tabellen.length === 1) return ['Download data als CSV']
  let tabel = 0
  let tussenstap = 0
  return tabellen.map(t => (t.onderAntwoord
    ? `Tabel ${++tabel} als CSV`
    : `Tussenstap ${++tussenstap} als CSV (niet in het antwoord)`))
}

// Whether a data answer has something to download (#544): the tables of its steps when the
// server named one, else the numbers it cites. The cited numbers exist for every answer that
// read data, so the button no longer depends on which tool the model chose (#191).
export function hasExport(msg) {
  return exportKeys(msg?.tools).length > 0 || citatieRijen(msg?.citaties).length > 0
}

// Whether the model round behind messages[i] is over. The server ends only the last
// round with message_end, so an earlier round that wrote text and ran the data steps
// keeps done=false (#399). It is over once a later message exists or nothing runs.
// A chart is no later message: it arrives as its own message while its answer still
// streams, and belongs to that answer (#610). Counted as one, it made the running answer
// settled, and its CSV button stood under the streaming text, moved down with every line
// (CLS 0.073-0.105 on a phone, #808).
export function roundSettled(messages, i, busy) {
  return !!messages[i].done || !busy || messages.slice(i + 1).some(m => !isFiguurBericht(m))
}
