// Which turns with data go into the report (#908), and which figures from the conversation (#993). The server lists
// them (report_checklist); the user switches off what does not belong. Everything starts on and nothing is switched on
// or off on a guess. The choice holds what the user switched off (`beurtenUit`, `figurenUit`), so a list that arrives
// late is on by default. The report shows exactly the figures that are on, at most MAX_FIGUREN; the server checks the
// same limit and recreates each figure from its own record.
//
// A figure can rest on the data of more than one turn (a script that read an earlier table): the server sends those
// turns with each figure (`beurten`, #1045) and pulls them into the report when the figure is chosen. So a figure is
// only on while all of its turns are on, switching it on switches them on, and switching one of them off switches the
// figure off: the report never rests on a turn that the checklist shows as off.
//
// The form of the report (#997, rapportvorm.js) sets which figures are on to begin with: all of them for Uitgebreid,
// the first KORT_FIGUREN for Kort. What the user switched by hand stays as it is when the form changes: a figure the
// user switched on (`figurenAan`) or off (`figurenUit`) keeps that choice; the others follow the form.
//
// The tables of each turn's answer (#1535) work like its figures: on to begin with for Uitgebreid, off for Kort; a table
// the user switched by hand (`tabellenAan`, `tabellenUit`) keeps that choice when the form changes. A table rests on its
// own turn: switching it on switches the turn on, switching the turn off switches its tables off. At most MAX_TABELLEN.

import { KORT as VORM_KORT, KORT_FIGUREN, UITGEBREID } from './rapportvorm.js'

export const MAX_FIGUREN = 4
export const MAX_TABELLEN = 4

export const GEEN_KEUZE = Object.freeze({
  beurtenUit: new Set(), figurenUit: new Set(), figurenAan: new Set(), tabellenUit: new Set(), tabellenAan: new Set(),
})
const LEEG = new Set()

// The figures of a turn as the server sent them; anything without an id or a title is left out.
export const figurenVan = item =>
  (Array.isArray(item?.figuren) ? item.figuren : []).filter(f => typeof f?.id === 'string' && typeof f.titel === 'string')

// The tables of a turn as the server sent them (#1535); anything without an id or a header is left out.
export const tabellenVan = item =>
  (Array.isArray(item?.tabellen) ? item.tabellen : []).filter(t => typeof t?.id === 'string' && typeof t.kop === 'string')

// A checklist is only worth showing with a choice to make: two turns with data, or at least one figure or table.
export const metKeuze = checklist =>
  checklist?.status === 'klaar' &&
  (checklist.items.length >= 2 || checklist.items.some(i => figurenVan(i).length > 0 || tabellenVan(i).length > 0))

export const aanBeurten = (items, keuze) => items.map(i => i.beurt).filter(b => !keuze.beurtenUit.has(b))

// The turns a figure rests on: its own turn and those the server sent along. An older payload without them falls back
// to the figure's own turn.
export function beurtenVanFiguur(item, figuur) {
  const beurten = Array.isArray(figuur?.beurten) ? figuur.beurten.filter(Number.isInteger) : []
  return beurten.includes(item.beurt) ? beurten : [item.beurt, ...beurten]
}

// Every figure of the checklist with its turn and the turns it rests on, in the order of the checklist.
const alleFiguren = items =>
  items.flatMap(item => figurenVan(item).map(figuur => ({ item, figuur, beurten: beurtenVanFiguur(item, figuur) })))

// The figures that the form switches off to begin with: none for Uitgebreid, all but the first KORT_FIGUREN for Kort.
export const standaardUitFiguren = (items, vorm = UITGEBREID) =>
  new Set(vorm === VORM_KORT ? alleFiguren(items).slice(KORT_FIGUREN).map(({ figuur }) => figuur.id) : [])

// The ids of the figures that are on, in the order of the checklist: a figure with one of its turns off is off; a
// figure the user did not switch follows the form.
export function aanFiguren(items, keuze, vorm = UITGEBREID) {
  const standaardUit = standaardUitFiguren(items, vorm)
  const handAan = keuze.figurenAan ?? LEEG
  return alleFiguren(items)
    .filter(({ figuur, beurten }) => !keuze.figurenUit.has(figuur.id) &&
      (handAan.has(figuur.id) || !standaardUit.has(figuur.id)) && beurten.every(b => !keuze.beurtenUit.has(b)))
    .map(({ figuur }) => figuur.id)
}

// The ids of the tables that are on, in the order of the checklist (#1535): a table of a turn that is off is off; a
// table the user did not switch follows the form (on for Uitgebreid, off for Kort).
export function aanTabellen(items, keuze, vorm = UITGEBREID) {
  const handAan = keuze.tabellenAan ?? LEEG
  const handUit = keuze.tabellenUit ?? LEEG
  return items.flatMap(item => (keuze.beurtenUit.has(item.beurt) ? [] : tabellenVan(item)))
    .filter(t => !handUit.has(t.id) && (handAan.has(t.id) || vorm !== VORM_KORT))
    .map(t => t.id)
}

// A table on switches its turn on; off is the user's own choice and stays when the form changes.
export function wisselTabel(keuze, item, id, aan) {
  const beurtenUit = new Set(keuze.beurtenUit)
  const tabellenUit = new Set(keuze.tabellenUit ?? LEEG)
  const tabellenAan = new Set(keuze.tabellenAan ?? LEEG)
  if (aan) {
    tabellenUit.delete(id)
    tabellenAan.add(id)
    beurtenUit.delete(item.beurt)
  } else {
    tabellenUit.add(id)
    tabellenAan.delete(id)
  }
  return { ...keuze, beurtenUit, tabellenUit, tabellenAan }
}

// A turn off switches off every figure that rests on it, its own and those of other turns, and its own tables. A turn
// on switches its own figures on again, as far as their other turns are on, and its tables back to the form's default;
// a figure of another turn stays as it is.
export function wisselBeurt(keuze, item, aan, items = [item]) {
  const beurtenUit = new Set(keuze.beurtenUit)
  const figurenUit = new Set(keuze.figurenUit)
  const figurenAan = new Set(keuze.figurenAan ?? LEEG)
  const tabellenUit = new Set(keuze.tabellenUit ?? LEEG)
  const tabellenAan = new Set(keuze.tabellenAan ?? LEEG)
  // Its tables: off with the turn (as if switched off by hand, so a table switched on later comes alone), and back to the
  // form's default with the turn.
  for (const tabel of tabellenVan(item)) {
    tabellenAan.delete(tabel.id)
    if (aan) tabellenUit.delete(tabel.id)
    else tabellenUit.add(tabel.id)
  }
  if (aan) {
    beurtenUit.delete(item.beurt)
    for (const figuur of figurenVan(item)) {
      if (beurtenVanFiguur(item, figuur).every(b => !beurtenUit.has(b))) figurenUit.delete(figuur.id)
    }
  } else {
    beurtenUit.add(item.beurt)
    for (const { figuur, beurten } of alleFiguren(items.includes(item) ? items : [...items, item])) {
      if (beurten.includes(item.beurt)) {
        figurenUit.add(figuur.id)
        figurenAan.delete(figuur.id)
      }
    }
  }
  return { ...keuze, beurtenUit, figurenUit, figurenAan, tabellenUit, tabellenAan }
}

// A figure on switches all of its turns on (the figure rests on that data); other figures stay as they were.
export function wisselFiguur(keuze, item, id, aan) {
  const beurtenUit = new Set(keuze.beurtenUit)
  const figurenUit = new Set(keuze.figurenUit)
  const figurenAan = new Set(keuze.figurenAan ?? LEEG)
  if (aan) {
    figurenUit.delete(id)
    figurenAan.add(id)
    const figuur = figurenVan(item).find(f => f.id === id)
    for (const b of beurtenVanFiguur(item, figuur)) beurtenUit.delete(b)
  } else {
    figurenUit.add(id)
    figurenAan.delete(id)
  }
  return { ...keuze, beurtenUit, figurenUit, figurenAan }
}

// The label of each figure (by id): its title, and a sequence number when another figure has the same title, so two
// figures called "Instroom" are told apart in the list and in the note below.
export function figuurLabels(items) {
  const figuren = items.flatMap(figurenVan)
  const aantal = new Map()
  for (const { titel } of figuren) aantal.set(titel, (aantal.get(titel) ?? 0) + 1)
  const gezien = new Map()
  const labels = new Map()
  for (const { id, titel } of figuren) {
    const n = (gezien.get(titel) ?? 0) + 1
    gezien.set(titel, n)
    labels.set(id, aantal.get(titel) > 1 ? `${titel} (${n})` : titel)
  }
  return labels
}

// "Nodig voor figuur “…”": a turn that a figure of another turn rests on, while that figure is on. Its own figures need
// no note: they sit right below it.
export function nodigVoor(item, items, figurenAan) {
  const labels = figuurLabels(items)
  const nodig = alleFiguren(items)
    .filter(f => f.item.beurt !== item.beurt && f.beurten.includes(item.beurt) && figurenAan.includes(f.figuur.id))
    .map(f => `figuur “${labels.get(f.figuur.id)}”`)
  return nodig.length ? `Nodig voor ${nodig.join(', ')}.` : null
}

const KORT = 60
const kort = tekst => (tekst.length <= KORT ? tekst : `${tekst.slice(0, KORT - 1).trimEnd()}…`)

// "Bouwt voort op “…”": a turn that rests on the data of an earlier one. The source of that data stays in the report
// when the earlier turn is switched off (the data of the later turn comes from it), so the user knows before choosing.
export function voortbouwNotitie(item, items) {
  const vragen = (item.bouwt_voort_op ?? []).map(n => items.find(i => i.beurt === n)?.vraag).filter(Boolean)
  return vragen.length ? `Bouwt voort op “${vragen.map(kort).join('”, “')}”. Die bron blijft vermeld.` : null
}

// A turn whose last answer stopped before the server's check (stop button, time limit, dropped connection, #1618): its
// data is there, but its answer was never checked. The server says so (`niet_gecontroleerd`); the line under the
// question repeats it, so the user knows before choosing.
export const NIET_GECONTROLEERD = 'Antwoord gestopt, niet gecontroleerd'
export const controleNotitie = item => (item?.niet_gecontroleerd === true ? NIET_GECONTROLEERD : null)

// The chart type of each figure (#996). The server sends the types that fit its data (`opties`, each with its Dutch
// label), the type the chat drew (`soort`, the default) and the recommended type with its reason (`aanbevolen`). The
// rules live on the server alone: this file only shows what it sent and sends back what differs from the chat.

// The options as the server sent them; anything without a type or a label is left out.
export const soortOpties = figuur =>
  (Array.isArray(figuur?.opties) ? figuur.opties : []).filter(o => typeof o?.soort === 'string' && typeof o.label === 'string')

// A choice needs two options, and the chat's own type among them (it is the default).
export function heeftSoortkeuze(figuur) {
  const opties = soortOpties(figuur)
  return opties.length >= 2 && opties.some(o => o.soort === figuur.soort)
}

// The type in the select: what the user picked, otherwise the type the chat drew.
export const gekozenSoort = (figuur, soorten) => soorten.get(figuur.id) ?? figuur.soort

// "Aanbevolen: Lijngrafiek, omdat de as schooljaren/jaren is." The reason is the server's "omdat …" clause.
export function aanbevolenRegel(figuur) {
  const aanbevolen = figuur?.aanbevolen
  const optie = soortOpties(figuur).find(o => o.soort === aanbevolen?.soort)
  return optie && typeof aanbevolen.reden === 'string' && aanbevolen.reden ? `Aanbevolen: ${optie.label}, ${aanbevolen.reden}.` : null
}

// What goes to the server: per figure that is on, a type from its options that differs from the chat's. A figure the
// user switched off, or set back to its own type, sends nothing, so the report is the same as without a choice.
export function teVersturenSoorten(items, figurenAan, soorten) {
  const anders = items.flatMap(figurenVan).filter(figuur => {
    const soort = soorten.get(figuur.id)
    return figurenAan.includes(figuur.id) && heeftSoortkeuze(figuur) && soort !== figuur.soort &&
      soortOpties(figuur).some(o => o.soort === soort)
  })
  return Object.fromEntries(anders.map(figuur => [figuur.id, soorten.get(figuur.id)]))
}

// The choice with one figure set to a type (a new Map: state is never changed in place).
export const metSoort = (soorten, id, soort) => new Map(soorten).set(id, soort)
