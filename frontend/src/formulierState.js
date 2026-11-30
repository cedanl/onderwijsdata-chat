// Het verduidelijkingsformulier (#1304, #1306): alle open vragen bij één vraag in één blok, met één bevestiging. De
// server stuurt het als `clarification`-event met `id` en `vragen` (agent/formulier.py); het oude formaat (`vraag` +
// `opties`) blijft een losse kaart (clarificationState.js). Wat er van het formulier werd, staat in het gesprek zelf:
// het antwoord is de volgende gebruikersbeurt, met `formulierAntwoord`. Zo toont een heropend gesprek hetzelfde.
// Dit module rekent alleen: wat zichtbaar is, wat er vooraf gekozen staat, wat er naar de server gaat en welke tekst
// het gesprek in gaat. Die tekst is precies die van de server, zodat geschiedenis en export gelijk lopen.

// Hoogstens zoveel tekens in een vrij antwoord bij "Anders" (MAX_ANDERS in agent/formulier.py).
export const MAX_ANDERS = 300

const tekst = v => (typeof v === 'string' ? v.trim() : '')
// Witruimte ingeklapt, zoals de server de anders-tekst opslaat.
export const ingeklapt = v => (typeof v === 'string' ? v.split(/\s+/).filter(Boolean).join(' ') : '')

function optieUit(optie) {
  if (typeof optie === 'string') return tekst(optie) ? { label: tekst(optie) } : null
  if (!optie || typeof optie !== 'object' || !tekst(optie.label)) return null
  return {
    label: tekst(optie.label),
    ...(tekst(optie.beschrijving) && { beschrijving: tekst(optie.beschrijving) }),
    ...(optie.aanbevolen === true && { aanbevolen: true }),
  }
}

function vraagUit(v) {
  if (!v || typeof v !== 'object' || !tekst(v.sleutel) || !tekst(v.vraag) || !Array.isArray(v.opties)) return null
  const opties = v.opties.map(optieUit).filter(Boolean)
  if (!opties.length) return null
  const bij = v.alleen_bij
  return {
    sleutel: tekst(v.sleutel),
    kop: tekst(v.kop) || tekst(v.sleutel),
    vraag: tekst(v.vraag),
    opties,
    meerdere: v.meerdere === true,
    alleen_bij: bij && tekst(bij.vraag) && tekst(bij.optie) ? { vraag: tekst(bij.vraag), optie: tekst(bij.optie) } : null,
  }
}

// Het formulier uit een `clarification`-event in het nieuwe formaat, alleen met wat het formulier toont; null als
// het event geen formulier is (het oude formaat, of niets bruikbaars).
export function formulierUit(ev) {
  if (!ev || typeof ev.id !== 'string' || !ev.id || !Array.isArray(ev.vragen)) return null
  const vragen = ev.vragen.map(vraagUit).filter(Boolean)
  const sleutels = new Set(vragen.map(v => v.sleutel))
  if (!vragen.length || sleutels.size !== vragen.length) return null
  return { id: ev.id, vragen }
}

// Het formulier als tekst voor het gesprek: de assistentbeurt die het model daarna als zijn vraag leest
// (als_tekst in agent/formulier.py).
export function formulierTekst(formulier) {
  return formulier.vragen
    .map(v => `${v.vraag} (${v.opties.map(o => o.label).join('; ')}; of anders)`)
    .join('\n')
}

// --- De invulstaat ---------------------------------------------------------------------------------------------------
// Per sleutel: { keuzes: [labels], anders: bool, tekst: '' }. Zonder `meerdere` is het óf één label óf anders.

const aanbevolen = v => (v.opties.find(o => o.aanbevolen) ?? v.opties[0]).label

// Vooraf gekozen: de aanbevolen optie (bij elke vraag precies één, anders de eerste).
export function beginStaat(formulier) {
  return Object.fromEntries(formulier.vragen.map(v => [v.sleutel, { keuzes: [aanbevolen(v)], anders: false, tekst: '' }]))
}

// De invulstaat terug uit een eerder antwoord, voor "Wijzig": wat toen gekozen was, de rest zoals vooraf.
export function staatUitAntwoord(formulier, antwoorden) {
  const staat = beginStaat(formulier)
  for (const v of formulier.vragen) {
    const a = antwoorden?.[v.sleutel]
    if (!a || typeof a !== 'object') continue
    const keuzes = (typeof a.keuze === 'string' ? [a.keuze] : Array.isArray(a.keuzes) ? a.keuzes : [])
      .filter(k => v.opties.some(o => o.label === k))
    const anders = typeof a.anders === 'string' && !!a.anders.trim()
    staat[v.sleutel] = { keuzes, anders, tekst: anders ? a.anders : '' }
  }
  return staat
}

// Een radioknop of vinkje omzetten. `label` null is "Anders".
export function kies(staat, vraag, label, aan = true) {
  const nu = staat[vraag.sleutel]
  if (!vraag.meerdere) {
    const volgende = label === null ? { ...nu, keuzes: [], anders: true } : { ...nu, keuzes: [label], anders: false }
    return { ...staat, [vraag.sleutel]: volgende }
  }
  if (label === null) return { ...staat, [vraag.sleutel]: { ...nu, anders: aan } }
  const gekozen = new Set(aan ? [...nu.keuzes, label] : nu.keuzes.filter(k => k !== label))
  // In de volgorde van de opties: zo staan ze ook in het antwoord en in de tekst.
  const keuzes = vraag.opties.map(o => o.label).filter(l => gekozen.has(l))
  return { ...staat, [vraag.sleutel]: { ...nu, keuzes } }
}

export const metTekst = (staat, vraag, waarde) => ({ ...staat, [vraag.sleutel]: { ...staat[vraag.sleutel], tekst: waarde } })

// De vragen die nu meedoen: een vraag met `alleen_bij` alleen als op die eerdere, zichtbare vraag die optie gekozen
// is ("Anders" telt daar niet voor), zoals de server het toetst. `keuzesVan(sleutel)` geeft de gekozen labels.
function zichtbaarMet(formulier, keuzesVan) {
  const gekozen = {}
  const zichtbaar = []
  for (const v of formulier.vragen) {
    const bij = v.alleen_bij
    if (bij && !(gekozen[bij.vraag] ?? []).includes(bij.optie)) continue
    gekozen[v.sleutel] = keuzesVan(v.sleutel)
    zichtbaar.push(v)
  }
  return zichtbaar
}

export const zichtbareVragen = (formulier, staat) => zichtbaarMet(formulier, s => staat[s]?.keuzes ?? [])

const antwoordKeuzes = a => (typeof a?.keuze === 'string' ? [a.keuze] : Array.isArray(a?.keuzes) ? a.keuzes : [])

// Wat er per zichtbare vraag mis is, als { sleutel: melding }; leeg als het formulier zo weg kan.
export function fouten(formulier, staat) {
  const uit = {}
  for (const v of zichtbareVragen(formulier, staat)) {
    const { keuzes, anders, tekst: vrij } = staat[v.sleutel]
    if (anders && !ingeklapt(vrij)) uit[v.sleutel] = 'Vul bij "Anders" in wat je bedoelt.'
    else if (anders && ingeklapt(vrij).length > MAX_ANDERS) uit[v.sleutel] = `Gebruik bij "Anders" hoogstens ${MAX_ANDERS} tekens.`
    else if (!keuzes.length && !anders) uit[v.sleutel] = 'Kies minstens één optie of vul "Anders" in.'
  }
  return uit
}

// De antwoorden zoals de server ze verwacht (`clarification_form`): per zichtbare vraag één object, verborgen vragen
// niet. Zonder `meerdere` `keuze` of `anders`; met `meerdere` `keuzes` en/of `anders`.
export function antwoordenUit(formulier, staat) {
  return Object.fromEntries(zichtbareVragen(formulier, staat).map(v => {
    const { keuzes, anders, tekst: vrij } = staat[v.sleutel]
    const andersTekst = anders ? ingeklapt(vrij) : ''
    if (!v.meerdere) return [v.sleutel, andersTekst ? { anders: andersTekst } : { keuze: keuzes[0] }]
    return [v.sleutel, { ...(keuzes.length && { keuzes }), ...(andersTekst && { anders: andersTekst }) }]
  }))
}

// Per zichtbare vraag van een antwoord: kop en waarden (de gekozen labels, dan de anders-tekst). Voor het ingeklapte
// overzicht en de tekst van de gebruikersbeurt.
export function antwoordRegels(formulier, antwoorden) {
  return zichtbaarMet(formulier, s => antwoordKeuzes(antwoorden?.[s]))
    .filter(v => antwoorden?.[v.sleutel])
    .map(v => {
      const a = antwoorden[v.sleutel]
      const anders = ingeklapt(a.anders)
      return { sleutel: v.sleutel, kop: v.kop, waarden: [...antwoordKeuzes(a), ...(anders ? [anders] : [])] }
    })
}

// De beurt van de gebruiker: per vraag "Kop: waarde1, waarde2", één regel per vraag (tekst in agent/formulier.py).
export function antwoordTekst(formulier, antwoorden) {
  return antwoordRegels(formulier, antwoorden).map(r => `${r.kop}: ${r.waarden.join(', ')}`).join('\n')
}

// --- Wat er van het formulier werd -----------------------------------------------------------------------------------
// - 'beantwoord': de volgende gebruikersbeurt is het antwoord (`formulierAntwoord`), met `antwoord`;
// - 'voorbij': er kwam een getypte vraag in plaats van een antwoord: dicht, zonder keuzes;
// - 'open': de server wacht op dit formulier (`openFormulierId`);
// - 'verlopen': de server kent het formulier niet meer (herladen, een nieuwe verbinding): niet meer in te vullen.
// `wijzigbaar`: beantwoord en nog open bij de server, dus "Wijzig" kan.
export function formulierStatus(messages, index, openFormulierId) {
  const kaart = messages[index]
  const id = kaart?.formulier?.id
  const open = !!id && id === openFormulierId
  const volgende = messages.slice(index + 1).find(m => m.role === 'user' && !m.isError)
  if (volgende?.formulierAntwoord && (!volgende.formulierId || volgende.formulierId === id)) {
    return { status: 'beantwoord', antwoord: volgende.formulierAntwoord, wijzigbaar: open }
  }
  if (volgende) return { status: 'voorbij', antwoord: null, wijzigbaar: false }
  return { status: open ? 'open' : 'verlopen', antwoord: null, wijzigbaar: false }
}
