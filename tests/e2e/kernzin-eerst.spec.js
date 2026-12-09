// #1536: een data-antwoord opent met de kernzin van het model, met het antwoord en zijn getal; de voorbehouden uit
// code staan direct erachter in dezelfde alinea, het Uitgangspunt eronder. Eerder stonden het voorbehoud, de lezing,
// het Uitgangspunt en "Niet meegeteld" allemaal boven het antwoord, en viel het eerste getal op een telefoon buiten
// het eerste scherm (persona-audit, p5 T1).
//
// Draait zonder LLM: de chat-socket is nagebootst. De tekst is `content` uit fixtures/kernzin-eerst.json, en
// tests/test_kernzin_eerst.py houdt die gelijk aan wat de server (agent/run.py, _met_kopregels) van die ROA-beurt
// maakt. Niet in CI. Draaien: `npx playwright test kernzin-eerst` (playwright.config.js), tegen de gebouwde app.
import { readFileSync } from 'node:fs'
import { test, expect, devices } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const FIXTURE = JSON.parse(readFileSync(new URL('./fixtures/kernzin-eerst.json', import.meta.url), 'utf8'))
const TELEFOON = (({ defaultBrowserType: _, ...apparaat }) => apparaat)(devices['iPhone 14'])

// De eerste zin met een getal: de kernzin van het model.
const KERNZIN = FIXTURE.content.split('\n\n')[0].match(/^.*?\d.*?[.!?](?=\s|$)/)[0]

const beurt = () => [
  [0, { type: 'message_start' }],
  [100, { type: 'tool_start', name: 'get_roa_benchmark', label: 'ROA-arbeidsmarktcijfers ophalen' }],
  [400, { type: 'tool_end', name: 'get_roa_benchmark', snippet: '' }],
  ...FIXTURE.content.split('\n\n').map((alinea, i, alle) => [
    500 + i * 100, { type: 'text_delta', content: i < alle.length - 1 ? `${alinea}\n\n` : alinea },
  ]),
  [1200, {
    type: 'message_end', content: FIXTURE.content, citaties: [], bronnen: ['ROA, AIS tot 2030'],
    vervolgvragen: ['Hoe is het beeld per arbeidsmarktregio?'],
  }],
]

const nabootsSocket = page => page.routeWebSocket(/\/api\/chat/, ws => ws.onMessage(tekst => {
  const bericht = JSON.parse(tekst)
  if (bericht.action === 'ping') ws.send(JSON.stringify({ type: 'pong' }))
  if (bericht.action !== 'message') return
  for (const [ms, ev] of beurt()) {
    setTimeout(() => {
      try { ws.send(JSON.stringify(ev)) } catch { /* de test is al klaar */ }
    }, ms)
  }
}))

async function stelDeVraag(page) {
  await nabootsSocket(page)
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await expect(page.locator('.chat-welcome')).toBeVisible()
  await page.locator('textarea.chat-input').fill(FIXTURE.vraag)
  await page.getByRole('button', { name: 'Verstuur bericht' }).click()
  const antwoord = page.locator('.message.assistant .message-bubble-assistant').last()
  // Het etiket onder de bubbel komt pas als de beurt klaar is (#661): dan staat de eindtekst er.
  await expect(page.locator('.message-model')).toHaveCount(1, { timeout: 15_000 })
  return antwoord
}

// Waar de kernzin en het Uitgangspunt staan, als alinea's van het antwoord.
const alineas = antwoord => ({
  kernzin: antwoord.locator('p').filter({ hasText: KERNZIN }).first(),
  uitgangspunt: antwoord.locator('p').filter({ hasText: 'Uitgangspunt:' }).first(),
})

test.describe('kernzin eerst, 390x844', () => {
  test.use(TELEFOON)

  test('de eerste zin met een getal staat in het eerste scherm na de vraag', async ({ page }) => {
    const antwoord = await stelDeVraag(page)
    const { kernzin } = alineas(antwoord)
    await expect(kernzin).toBeVisible()
    // De eerste alinea van het antwoord is de kernzin, met het voorbehoud erachter.
    await expect(antwoord.locator('p').first()).toContainText(KERNZIN)
    await expect(antwoord.locator('p').first()).toContainText('hbo en wo samen')

    // Het eerste scherm na de vraag: staat de vraag bovenaan in de gesprekslijst, dan staat de hele alinea van de
    // kernzin nog boven het invoerveld. Gemeten als afstand tot de vraag, los van waar de lijst nu gescrold staat.
    const vraag = await page.locator('.message.user .message-bubble').last().boundingBox()
    const zin = await kernzin.boundingBox()
    const lijst = await page.locator('.chat-messages').boundingBox()
    const invoer = await page.locator('.chat-input-area').boundingBox()
    const scherm = Math.min(lijst.y + lijst.height, invoer.y) - lijst.y
    const onderkant = zin.y + zin.height - vraag.y
    expect(onderkant, `kernzin tot ${onderkant}px onder de vraag, scherm ${scherm}px`).toBeLessThanOrEqual(scherm)
  })
})

test.describe('kernzin eerst, 1400x900', () => {
  test.use({ viewport: { width: 1400, height: 900 } })

  test('de kernzin staat boven de Uitgangspunt-regel', async ({ page }) => {
    const antwoord = await stelDeVraag(page)
    const { kernzin, uitgangspunt } = alineas(antwoord)
    await expect(kernzin).toBeVisible()
    await expect(uitgangspunt).toBeVisible()
    const zin = await kernzin.boundingBox()
    const regel = await uitgangspunt.boundingBox()
    expect(zin.y + zin.height).toBeLessThanOrEqual(regel.y)
  })
})
