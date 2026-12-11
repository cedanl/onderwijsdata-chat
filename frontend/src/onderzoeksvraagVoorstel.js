// The research question a report starts from (#751), filled in for the user to confirm or change (#732). The chat
// writes a line "**Onderzoeksvraag:** …" with every answer with data (prompts/system.md), "**Research question:** …"
// in an English answer (#1466), with the scope the conversation gave it so far: the one in the latest answer wins. Without such a line, the first question of the
// conversation, which is also what the server takes when the field stays empty.
//
// With two or more turns with data ticked in the report dialog's checklist (#908), and one of them a separate
// question (the last ticked turn does not build on it, `bouwt_voort_op`), the line of the latest answer covers only the
// last sub-question, and the report would leave the other ticked turns out (#1522). The proposal is then the question
// of the first ticked turn. When the last ticked turn builds on all the others (a narrowing, #733), its line is the
// question as the conversation grew, and stays. The checklist sends a question on one line, cut at 200 characters; the
// full text comes from the user's message it starts.
//
// With a choice in the checklist, the proposal comes from the ticked turns alone (#1628): a later answer outside the
// checklist (a follow-up without data of its own) no longer sets it. One ticked turn, or a narrowing: the line from the
// answer of the last ticked turn that has one, else the question of the first ticked turn. A ticked turn whose question
// is not in the messages is skipped; with none left, the proposal is the one without a choice. A turn is its question
// (the server counts every user message with text, 1-based) with the messages up to the next question; an answer to a
// clarification form is no new question, it belongs to the turn before it, as on the server.

// The label (Dutch or English) at the start of a line, in or after a quote or list item, with the bold before or
// after the colon.
const REGEL = /^[\s>-]*(?:\*\*|__)?\s*(?:onderzoeksvraag|research question)\s*(?:\*\*|__)?\s*:\s*(?:\*\*|__)?(.*)$/gim
// Emphasis around the question itself ("*Hoe …?*"); the text stays one line.
const NADRUK = /^[*_\s]+|[*_\s]+$/g

const schoon = tekst => tekst.replace(/\*\*|__/g, '').replace(NADRUK, '').replace(/\s+/g, ' ').trim()

// Stopped, cut off by a dropped connection, or an error: the line in it may be half a sentence.
const afgebroken = m => !!(m.interrupted || m.stopped || m.afgebroken || m.isError)

function regelUit(content) {
  const vragen = [...content.matchAll(REGEL)].map(([, tekst]) => schoon(tekst)).filter(Boolean)
  return vragen.at(-1) ?? null
}

const eenRegel = tekst => tekst.replace(/\s+/g, ' ').trim()

const isVraag = m => m.role === 'user' && !m.isError && typeof m.content === 'string' && !!m.content.trim()

// The index of each user message that starts a turn: every question, but not the answer to a clarification form.
function beurtBegins(messages) {
  return messages.flatMap((m, i) => (isVraag(m) && !m.formulierAntwoord ? [i] : []))
}

// The index in `messages` of the question of a checklist item, or -1. The server numbers every user message with text;
// the checklist's (shortened) question confirms it. Without a match by number, the first question it starts.
function vraagIndex(messages, item) {
  const kort = eenRegel(String(item?.vraag ?? '')).replace(/…$/, '')
  const past = i => !kort || eenRegel(messages[i].content).startsWith(kort)
  const vragen = messages.flatMap((m, i) => (isVraag(m) ? [i] : []))
  const opNummer = Number.isInteger(item?.beurt) ? vragen[item.beurt - 1] : undefined
  if (opNummer !== undefined && past(opNummer)) return opNummer
  return kort ? vragen.find(past) ?? -1 : -1
}

function vraagVanBeurt(messages, item) {
  const i = vraagIndex(messages, item)
  if (i >= 0) return eenRegel(messages[i].content)
  return eenRegel(String(item?.vraag ?? ''))
}

// The research question line of a turn's own answer: the latest one between her question and the next turn.
function regelVanBeurt(messages, item) {
  const begin = vraagIndex(messages, item)
  if (begin < 0) return null
  const eind = beurtBegins(messages).find(i => i > begin) ?? messages.length
  for (let i = eind - 1; i > begin; i--) {
    const m = messages[i]
    if (m.role !== 'assistant' || typeof m.content !== 'string' || afgebroken(m)) continue
    const vraag = regelUit(m.content)
    if (vraag) return vraag
  }
  return null
}

// The turns a turn builds on, also through the turns in between.
function voorouders(items, beurt) {
  const perBeurt = new Map(items.map(i => [i.beurt, Array.isArray(i.bouwt_voort_op) ? i.bouwt_voort_op : []]))
  const gezien = new Set()
  const open = [...(perBeurt.get(beurt) ?? [])]
  while (open.length) {
    const b = open.pop()
    if (gezien.has(b)) continue
    gezien.add(b)
    open.push(...(perBeurt.get(b) ?? []))
  }
  return gezien
}

// The ticked turns, in the order of the checklist.
function aangevinkt(items, aan) {
  if (!Array.isArray(aan) || !Array.isArray(items)) return []
  return items.filter(i => i && aan.includes(i.beurt))
}

// Is one of the ticked turns a separate question: does the last one not build on all the others?
function losseVraag(items, gekozen) {
  if (gekozen.length < 2) return false
  const basis = voorouders(items, gekozen.at(-1).beurt)
  return !gekozen.slice(0, -1).every(i => basis.has(i.beurt))
}

// Without a choice: the line of the latest answer that has one, else the first question of the conversation.
function voorstelZonderKeuze(messages) {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]
    if (m.role !== 'assistant' || typeof m.content !== 'string' || afgebroken(m)) continue
    const vraag = regelUit(m.content)
    if (vraag) return vraag
  }
  const eerste = messages.find(isVraag)
  return eerste ? eenRegel(eerste.content) : ''
}

// `items` is the checklist of turns with data, `aan` the turns ticked in it (null: no choice shown).
export function onderzoeksvraagVoorstel(messages, items = [], aan = null) {
  const gekozen = aangevinkt(items, aan)
  if (!gekozen.length) return voorstelZonderKeuze(messages)
  if (losseVraag(items, gekozen)) return vraagVanBeurt(messages, gekozen[0]) || voorstelZonderKeuze(messages)
  // A ticked turn whose question is not in these messages cannot be read; none at all, and it stays as without a choice.
  const gevonden = gekozen.filter(item => vraagIndex(messages, item) >= 0)
  if (!gevonden.length) return voorstelZonderKeuze(messages)
  for (const item of [...gevonden].reverse()) {
    const regel = regelVanBeurt(messages, item)
    if (regel) return regel
  }
  return vraagVanBeurt(messages, gevonden[0])
}
