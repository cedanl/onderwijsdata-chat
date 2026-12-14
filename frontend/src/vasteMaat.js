// Het label "Vaste maat" onder een antwoord (#1242). De server zet het veld alleen als elke datastap van de beurt een
// get_maat was (agent/vaste_maat.py): code, niet het model, bepaalt het. Het zegt welke vaste route het getal gaf,
// niet dat het gecontroleerd of juist is. Een bericht uit localStorage of de gespreksopslag kan iets anders in het veld
// hebben: dan geen label, geen crash.
// `maat` is de technische sleutel van het recept, `titel` de leesbare naam (#1693). Een bericht van vóór #1693 heeft
// geen titel: die is daarom optioneel, de andere vier blijven verplicht.
const VELDEN = ['maat', 'teldefinitie', 'vastgelegd_in', 'vastgelegd_op']

const tekst = v => typeof v === 'string' && v.trim() !== ''

// Het veld zoals de server het stuurde, of null als het er niet is of niet klopt.
export function vasteMaat(waarde) {
  if (!waarde || typeof waarde !== 'object' || Array.isArray(waarde)) return null
  if (!VELDEN.every(v => tekst(waarde[v]))) return null
  const vm = Object.fromEntries(VELDEN.map(v => [v, waarde[v]]))
  return tekst(waarde.titel) ? { ...vm, titel: waarde.titel } : vm
}

const DATUM = new Intl.DateTimeFormat('nl-NL', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })

// 2026-10-14 → 14 oktober 2026; een andere spelling blijft zoals hij is.
export function vastgelegdOp(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso))
  return m ? DATUM.format(new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]))) : String(iso)
}

// Het label. Onder het antwoord (volledig uit) de leesbare naam, zonder sleutel: het besluit in #1269 zet de sleutel
// en de vastlegging achter Geavanceerd. Een oud bericht zonder titel heeft dan alleen "Vaste maat". De gespreksexport
// (volledig aan) noemt de sleutel er altijd bij, zodat het bewijs compleet blijft.
export function vasteMaatLabel(vm, volledig = false) {
  if (!vm.titel) return volledig ? `Vaste maat: ${vm.maat}` : 'Vaste maat'
  return volledig ? `Vaste maat: ${vm.titel} (${vm.maat})` : `Vaste maat: ${vm.titel}`
}

export const sleutelTekst = vm => `Sleutel: ${vm.maat}`

// Wat het label wel en niet zegt, in één zin: onder het antwoord en in de gespreksexport.
export const VASTE_MAAT_UITLEG =
  'De app haalde dit getal op langs een vaste route: de code koos bron, bestand en codes, niet het model. ' +
  'Dat zegt welke route het getal gaf, niet dat het gecontroleerd is.'

export const vastgelegdTekst = vm => `Vastgelegd in ${vm.vastgelegd_in} op ${vastgelegdOp(vm.vastgelegd_op)}.`
