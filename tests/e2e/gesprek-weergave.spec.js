// Weergave van het gesprek: de kopieer- en citeerknop over de antwoordtekst op desktop (#1381), overlappende
// waardelabels van een lijngrafiek op een telefoon (#1382) en de getallen van een afgebroken antwoord na herladen
// (#1385). Gemeten in de gebouwde app; de chat-socket is nagebootst en geeft per vraag een vast antwoord, zoals het
// nepmodel, zonder LLM. Niet in CI. Draaien: `npx playwright test gesprek-weergave` (playwright.config.js).
import { test, expect, devices } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const TIK = 44

const VRAAG_DATA = 'Hoeveel studenten telde het mbo?'
const VRAAG_LIJN = 'Toon de vacatures per jaar in een lijngrafiek.'
const VRAAG_AFGEBROKEN = 'Hoeveel studenten zijn er in het hbo?'

// Een data-antwoord met een Uitgangspuntregel bovenaan: de eerste regel loopt tot de rechterrand van de kolom, waar
// de knoppen verschijnen.
const DATA_TEKST = [
  '**Uitgangspunt:** ingeschreven studenten in het mbo, alle leerwegen, schooljaar 2023/24, volgens CBS StatLine.',
  'Het mbo telde dat schooljaar 512.345 ingeschreven studenten, iets meer dan het jaar ervoor. De groei zat vooral ' +
    'in de bol-opleidingen, terwijl de bbl-opleidingen ongeveer gelijk bleven over de hele periode die de tabel toont.',
  'De regionale spreiding is vrijwel hetzelfde als in eerdere jaren, met de meeste studenten in de Randstad.',
].join('\n\n')

// Een lijn van vijf punten van 78.000 tot 85.000, zoals tools/plot.py hem tekent: labels boven elk punt.
const LIJN_Y = [78000, 80500, 82000, 83750, 85000]
const LIJN = {
  data: [{
    type: 'scatter', mode: 'lines+markers+text', x: ['2020', '2021', '2022', '2023', '2024'], y: LIJN_Y,
    text: LIJN_Y.map(y => y.toLocaleString('nl-NL')), textposition: 'top center', cliponaxis: false,
    line: { color: '#2563eb', width: 2 }, name: 'Vacatures',
  }],
  layout: { title: { text: 'Vacatures per jaar' }, xaxis: { type: 'category' } },
}

const BRONNEN = ['CBS StatLine 85423NED, Studenten; onderwijssoort']

function antwoord(content, { figuur = null } = {}) {
  const events = [{ type: 'message_start' }]
  if (figuur) events.push({ type: 'figure', label: 'Vacatures per jaar', figure_json: JSON.stringify(figuur) })
  events.push({ type: 'text_delta', content }, { type: 'message_end', content, bronnen: BRONNEN })
  return events
}

const ANTWOORDEN = {
  [VRAAG_DATA]: antwoord(DATA_TEKST),
  [VRAAG_LIJN]: antwoord('De vacatures stegen elk jaar, van 78.000 in 2020 tot 85.000 in 2024.', { figuur: LIJN }),
  // Geen message_end: de pagina wordt midden in de tekststroom ververst.
  [VRAAG_AFGEBROKEN]: [{ type: 'message_start' }, { type: 'text_delta', content: 'Het hbo telde 498.765 studenten, en ' }],
}

const nabootsSocket = page => page.routeWebSocket(/\/api\/chat/, ws => ws.onMessage(tekst => {
  const bericht = JSON.parse(tekst)
  if (bericht.action === 'ping') ws.send(JSON.stringify({ type: 'pong' }))
  if (bericht.action === 'message') for (const ev of ANTWOORDEN[bericht.content] ?? []) ws.send(JSON.stringify(ev))
}))

async function stuur(page, vraag, { klaar = true } = {}) {
  const vragen = page.locator('.message.user')
  const eerder = await vragen.count()
  const veld = page.locator('textarea.chat-input')
  await veld.fill(vraag)
  await veld.press('Enter')
  await expect(vragen).toHaveCount(eerder + 1)
  if (klaar) await expect(page.getByRole('button', { name: 'Verstuur bericht' })).toBeVisible()
}

const telefoon = naam => (({ defaultBrowserType: _, ...apparaat }) => apparaat)(devices[naam])

// De rechthoeken van de twee knoppen en van elke regel tekst in het antwoord (Range.getClientRects), knoppen uitgezonderd.
function meetKnoppen(bubbel) {
  const rect = el => el.getBoundingClientRect().toJSON()
  const knoppen = [...bubbel.querySelectorAll('.copy-btn-message, .copy-btn-citeer')].map(k => ({ klas: k.className, ...rect(k) }))
  const regels = []
  const loper = document.createTreeWalker(bubbel, NodeFilter.SHOW_TEXT, {
    acceptNode: n => (n.textContent.trim() && !n.parentElement.closest('button, .copy-btn, .sr-only')
      ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
  })
  for (let n = loper.nextNode(); n; n = loper.nextNode()) {
    const bereik = document.createRange()
    bereik.selectNodeContents(n)
    for (const r of bereik.getClientRects()) if (r.width > 0 && r.height > 0) regels.push({ tekst: n.textContent.slice(0, 30), ...r.toJSON() })
  }
  return { knoppen, regels }
}

const snijdt = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom

function geenOverlap({ knoppen, regels }) {
  expect(knoppen.map(k => k.klas.includes('copy-btn-citeer'))).toEqual([false, true])
  expect(regels.length).toBeGreaterThan(3)
  for (const knop of knoppen) {
    for (const regel of regels) expect(snijdt(knop, regel), `${knop.klas} over "${regel.tekst}"`).toBe(false)
  }
}

// #1381: op desktop verschenen Kopieer en Citeer bij hover en focus over het eind van de eerste regels.
for (const viewport of [{ width: 1280, height: 720 }, { width: 1440, height: 900 }]) {
  test.describe(`kopieer- en citeerknop, desktop ${viewport.width} px (#1381)`, () => {
    test.use({ viewport })

    test.beforeEach(async ({ page }) => {
      await nabootsSocket(page)
      await page.goto('/chat')
      await handleLoginIfNeeded(page)
      await stuur(page, VRAAG_DATA)
    })

    test('bij hover dekken de knoppen geen tekst af', async ({ page }) => {
      const bubbel = page.locator('.message-bubble-assistant').last()
      await bubbel.hover()
      await expect(bubbel.locator('.copy-btn-citeer')).toHaveCSS('opacity', '1')
      geenOverlap(await bubbel.evaluate(meetKnoppen))
    })

    test('bij focus-within dekken de knoppen geen tekst af', async ({ page }) => {
      const bubbel = page.locator('.message-bubble-assistant').last()
      await page.mouse.move(0, 0)
      await bubbel.getByRole('button', { name: 'Kopieer' }).focus()
      await expect(bubbel.getByRole('button', { name: 'Kopieer' })).toHaveCSS('opacity', '1')
      geenOverlap(await bubbel.evaluate(meetKnoppen))
    })
  })
}

test.describe('kopieer- en citeerknop, telefoon 390 px (#623, #1381)', () => {
  test.use(telefoon('iPhone 14'))

  test('de goot blijft: tikvlakken van 44 px, zonder overlap met elkaar of met de tekst', async ({ page }) => {
    await nabootsSocket(page)
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    await stuur(page, VRAAG_DATA)
    const bubbel = page.locator('.message-bubble-assistant').last()
    await bubbel.getByRole('button', { name: 'Kopieer' }).focus()
    const maat = await bubbel.evaluate(meetKnoppen)
    geenOverlap(maat)
    const [kopieer, citeer] = maat.knoppen
    for (const knop of maat.knoppen) {
      expect(knop.width).toBeGreaterThanOrEqual(TIK)
      expect(knop.height).toBeGreaterThanOrEqual(TIK)
    }
    expect(snijdt(kopieer, citeer)).toBe(false)
  })
})

// #1382: de vijf labels van 78.000 tot 85.000 liepen op een telefoon door elkaar.
async function lijnLabels(page) {
  const figuur = page.locator('.plotly-figure-wrap').last()
  await expect(figuur.locator('.scatterlayer .trace')).toHaveCount(1)
  await expect(figuur.locator('.scatterlayer .textpoint text').first()).toBeAttached()
  return figuur.evaluate(el => [...el.querySelectorAll('.scatterlayer .textpoint text')]
    .filter(t => t.textContent.trim())
    .map(t => ({ tekst: t.textContent, ...t.getBoundingClientRect().toJSON() })))
}

for (const [naam, apparaat] of [
  ['360 px', { viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true, deviceScaleFactor: 3 }],
  ['390 px', telefoon('iPhone 14')],
]) {
  test(`waardelabels van een lijngrafiek overlappen niet op ${naam} (#1382)`, async ({ browser }) => {
    const context = await browser.newContext(apparaat)
    const page = await context.newPage()
    await nabootsSocket(page)
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    await stuur(page, VRAAG_LIJN)
    const labels = await lijnLabels(page)
    expect(labels.length).toBeGreaterThan(0)
    for (let i = 0; i < labels.length; i++) {
      for (let j = i + 1; j < labels.length; j++) {
        expect(snijdt(labels[i], labels[j]), `${labels[i].tekst} over ${labels[j].tekst}`).toBe(false)
      }
    }
    // De waarden blijven te lezen: in "Toon de waarden".
    await page.getByText('Toon de waarden').last().click()
    for (const y of LIJN_Y) await expect(page.locator('.plotly-figure-wrap').last()).toContainText(y.toLocaleString('nl-NL'))
    await context.close()
  })
}

test.describe('waardelabels van een lijngrafiek op desktop (#1382)', () => {
  test.use({ viewport: { width: 1280, height: 720 } })

  test('op 1280 px blijven alle vijf labels staan', async ({ page }) => {
    await nabootsSocket(page)
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    await stuur(page, VRAAG_LIJN)
    const labels = await lijnLabels(page)
    expect(labels.map(l => l.tekst)).toEqual(LIJN_Y.map(y => y.toLocaleString('nl-NL')))
  })
})

// #1385: na verversen tijdens de tekststroom bleef het getal "getal wordt gecontroleerd" heten, zonder uitleg.
test.describe('afgebroken antwoord na herladen (#1385)', () => {
  test.use({ viewport: { width: 1280, height: 720 } })

  test('de getallen heten niet meer "wordt gecontroleerd" en de melding zegt waarom', async ({ page }) => {
    await nabootsSocket(page)
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    await stuur(page, VRAAG_AFGEBROKEN, { klaar: false })
    const plek = page.locator('.message-bubble-assistant .getal-wacht').last()
    await expect(plek).toHaveAttribute('aria-busy', 'true')
    await page.reload()
    await handleLoginIfNeeded(page)
    const melding = page.locator('.message-stopped').last()
    await expect(melding).toContainText('Getallen niet getoond: dit antwoord is niet gecontroleerd.')
    await expect(melding).toHaveAttribute('role', 'status')
    await expect(melding.getByRole('button', { name: 'Probeer opnieuw' })).toBeVisible()
    const na = page.locator('.message-bubble-assistant .getal-wacht').last()
    await expect(na).toHaveAttribute('aria-label', 'getal niet gecontroleerd')
    await expect(na).not.toHaveAttribute('aria-busy', /.*/)
    await expect(page.locator('.message-bubble-assistant').last()).not.toContainText('498.765')
  })
})
