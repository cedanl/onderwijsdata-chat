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

function vraagVanBeurt(messages, item) {
  const kort = eenRegel(String(item?.vraag ?? '')).replace(/…$/, '')
  if (!kort) return ''
  const bericht = messages.find(m => m.role === 'user' && !m.isError && typeof m.content === 'string'
    && eenRegel(m.content).startsWith(kort))
  return bericht ? eenRegel(bericht.content) : eenRegel(item.vraag)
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

// The ticked turns in the order of the checklist, when one of them is a separate question; otherwise none.
function losseBeurten(items, aan) {
  if (!Array.isArray(aan) || aan.length < 2 || !Array.isArray(items)) return []
  const gekozen = items.filter(i => aan.includes(i.beurt))
  if (gekozen.length < 2) return []
  const basis = voorouders(items, gekozen.at(-1).beurt)
  return gekozen.slice(0, -1).every(i => basis.has(i.beurt)) ? [] : gekozen
}

// `items` is the checklist of turns with data, `aan` the turns ticked in it (null: no choice shown).
export function onderzoeksvraagVoorstel(messages, items = [], aan = null) {
  const [losse] = losseBeurten(items, aan)
  const vraag = losse ? vraagVanBeurt(messages, losse) : ''
  if (vraag) return vraag
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]
    if (m.role !== 'assistant' || typeof m.content !== 'string' || afgebroken(m)) continue
    const vraag = regelUit(m.content)
    if (vraag) return vraag
  }
  const eerste = messages.find(m => m.role === 'user' && !m.isError && typeof m.content === 'string' && m.content.trim())
  return eerste ? eenRegel(eerste.content) : ''
}
