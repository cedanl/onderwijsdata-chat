// #1065: de hele chat met het nepmodel (MODEL=mock/default), zonder providersleutel: vraag, toolstappen, antwoord,
// rapport. Anders dan de andere specs hier is de socket niet nagebootst: de echte server, toolloop, catalogus en
// controles draaien; alleen het model is nep (agent/nepmodel.py). Het scenario laadt één kleine CBS-tabel, dus de
// test heeft internet naar CBS nodig, maar geen secrets.
// Draaien: `cd frontend && npm run build`, dan `npx playwright test --config=playwright.mock.config.js`.
// Draait niet meer in CI (de job e2e:nepmodel is weggehaald); lokaal te draaien zoals hierboven.
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded, zetGeavanceerdAan } from './helpers.js'

// Volledig afgebakend (onderwijs, leerweg, jaar en plek): anders komt er eerst het formulier van het telvraagprofiel (#1308)
// in plaats van het model. tests/test_telprofiel_studenten.py houdt dat vast.
const VRAAG = 'Hoeveel mbo-studenten waren er in 2023/24 landelijk in de bol?'
// De eerste zin van elk antwoord van het nepmodel (agent/nepmodel.py, KOP).
const KOP = 'Nepmodel (lokaal testen, geen echt taalmodel).'

test('vraag, antwoord en rapport met het nepmodel', async ({ page }) => {
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await expect(page.locator('.chat-welcome')).toBeVisible()

  // De modelkiezer hoort bij "Geavanceerd" (#1269), standaard uit; zonder login houdt deze browser de instelling.
  await expect(page.getByRole('combobox', { name: 'Model' })).toHaveCount(0)
  await zetGeavanceerdAan(page)

  // De modelkiezer biedt de nepscenario's aan (core/config.py, get_available_models).
  await expect(page.getByRole('combobox', { name: 'Model' }).first()).toContainText('Nepmodel')

  const veld = page.locator('textarea.chat-input')
  await veld.fill(VRAAG)
  await page.getByRole('button', { name: 'Verstuur bericht' }).click()

  const antwoord = page.locator('.message-bubble').filter({ hasText: KOP }).last()
  await expect(antwoord).toBeVisible({ timeout: 60_000 })
  await expect(antwoord).toContainText('In de catalogus vond ik als eerste')
  await expect(antwoord).toContainText('mbo-studenten')
  // #1528: wie spreekt staat in een kop per beurt; de avatar leest geen "?" voor.
  await expect(page.locator('.chat-messages h2.sr-only')).toHaveText(['Jouw vraag', 'Antwoord'])
  expect(await page.locator('.chat-messages').ariaSnapshot()).not.toMatch(/text: "\?"/)

  await page.locator('.make-rapport-btn').click()
  const dialoog = page.getByRole('dialog')
  await expect(dialoog).toBeVisible()
  // Met het toetsenbord (#1526): na Enter op Maak staat de focus op Annuleer van de voortgang, niet op <body>.
  await dialoog.getByRole('button', { name: 'Maak', exact: true }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Annuleer', exact: true })).toBeFocused()

  // Het rapport wordt bewaard en opent in de viewer (ChatPage: saveWorkbookWithSync, dan openRapport).
  const frame = page.locator('iframe.wb-iframe')
  await expect(frame).toBeVisible({ timeout: 60_000 })
  // #1527: de focus op de kop van de viewer, en een statusregio zegt dat het rapport klaar is.
  await expect(page.locator('h1.wb-viewer-heading')).toBeFocused()
  await expect(page.locator('.rapport-klaar[role="status"]')).toHaveText(/^Rapport klaar: .+/)
  await expect(frame.contentFrame().locator('body')).toContainText('Het nepmodel schreef dit rapport', { timeout: 20_000 })

  // En het staat bij de rapporten.
  await page.goto('/rapporten')
  await expect(page.getByText('Mbo-studenten', { exact: false }).first()).toBeVisible()
})

// #1532: "Probeer de chat →" verdwijnt met de homepagina; de focus gaat naar het invoerveld, niet naar <body>.
test('Enter op "Probeer de chat →" zet de focus in het invoerveld (#1532)', async ({ page }) => {
  await page.goto('/')
  await handleLoginIfNeeded(page)
  await page.getByRole('button', { name: 'Probeer de chat →' }).focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/chat$/)
  await expect(page.getByRole('textbox', { name: 'Chatbericht' })).toBeFocused()
})

// #1254: een getal dat de controle intrekt, staat op geen enkel moment in beeld. Scenario verzonnen (agent/nepmodel.py)
// noemt eerst een getal dat in geen data staat, in twee stukken ("27." en "135"); de getalcontrole trekt het antwoord
// in en de correctieronde noemt het niet. Zonder netwerk naar CBS: het scenario roept geen tools aan. De test leest de
// DOM na elke text_delta (twee frames later, als de delta getekend is) en bij elke mutatie.
test('een ingetrokken getal is bij geen enkele delta zichtbaar (#1254)', async ({ page }) => {
  await page.addInitScript(() => {
    const GEZOCHT = '27135'
    const meting = { deltas: 0, annuleringen: 0, zichtbaar: [], inDom: [], einde: false }
    window.__getal = meting
    const cijfers = t => t.replace(/[.\s\u00a0\u202f]/g, '')
    function kijk(moment) {
      if (!document.body) return
      const loper = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
      for (let n = loper.nextNode(); n; n = loper.nextNode()) {
        if (!cijfers(n.textContent).includes(GEZOCHT)) continue
        if (!meting.einde) meting.inDom.push(moment)
        const el = n.parentElement
        if (el?.checkVisibility({ contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true })) {
          meting.zichtbaar.push(moment)
        }
      }
    }
    new MutationObserver(() => kijk('mutatie')).observe(document, { subtree: true, childList: true, characterData: true })
    const Echt = window.WebSocket
    window.WebSocket = class extends Echt {
      constructor(...args) {
        super(...args)
        this.addEventListener('message', e => {
          let ev
          try { ev = JSON.parse(e.data) } catch { return }
          if (ev.type === 'text_delta') {
            meting.deltas += 1
            const n = meting.deltas
            requestAnimationFrame(() => requestAnimationFrame(() => kijk(`delta ${n}`)))
          }
          if (ev.type === 'message_cancel') meting.annuleringen += 1
          if (ev.type === 'message_end') meting.einde = true
        })
      }
    }
  })

  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await expect(page.locator('.chat-welcome')).toBeVisible()
  // Het scenario kiezen kan alleen met "Geavanceerd" aan: de modelkiezer staat erachter (#1269).
  await zetGeavanceerdAan(page)
  await page.getByRole('combobox', { name: 'Model' }).first().selectOption('mock/verzonnen')

  // Een vraag zonder open slot: anders komt er eerst een verduidelijkingskaart in plaats van het model.
  await page.locator('textarea.chat-input').fill(VRAAG)
  await page.getByRole('button', { name: 'Verstuur bericht' }).click()

  const antwoord = page.locator('.message.assistant .message-bubble').filter({ hasText: KOP }).last()
  await expect(antwoord).toContainText('noemt daarom geen aantal', { timeout: 60_000 })
  // De eerste versie is ingetrokken: dat staat er, dichtgeklapt.
  await expect(page.locator('details.message-ingetrokken summary')).toBeVisible()

  const meting = await page.evaluate(() => window.__getal)
  expect(meting.deltas).toBeGreaterThanOrEqual(4)
  expect(meting.annuleringen).toBe(1)
  expect(meting.zichtbaar).toEqual([])
  expect(meting.inDom).toEqual([])
})

// #1618: een antwoord dat de stopknop afbreekt, krijgt geen antwoordcontrole (agent/run.py). Scenario traag
// (agent/nepmodel.py) noemt vooraan 27.135 en 70,6% en schrijft dan langzaam door: de test drukt op Stop zodra beide
// getallen als "…" wachten. Daarna blijven ze "…", heten ze "getal niet gecontroleerd" zonder aria-busy, en zegt de
// regel onder het antwoord waarom, met een knop om de vraag opnieuw te stellen. Zonder netwerk naar CBS.
test('na Stop tijdens het streamen blijven de getallen "…", niet gecontroleerd (#1618)', async ({ page }) => {
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await expect(page.locator('.chat-welcome')).toBeVisible()
  await zetGeavanceerdAan(page)
  await page.getByRole('combobox', { name: 'Model' }).first().selectOption('mock/traag')

  await page.locator('textarea.chat-input').fill(VRAAG)
  await page.getByRole('button', { name: 'Verstuur bericht' }).click()

  const antwoord = page.locator('.message.assistant .message-bubble').filter({ hasText: KOP }).last()
  const plekken = antwoord.locator('.getal-wacht')
  // Beide getallen wachten op de controle: dan Stop.
  await expect(antwoord.locator('.getal-wacht[aria-busy="true"]')).toHaveCount(2, { timeout: 60_000 })
  await page.getByRole('button', { name: 'Stop genereren' }).click()

  const regel = page.locator('.message-stopped')
  await expect(regel).toContainText('Genereren gestopt', { timeout: 20_000 })
  await expect(regel).toContainText('Getallen niet getoond: dit antwoord is niet gecontroleerd.')
  await expect(regel.getByRole('button', { name: 'Probeer opnieuw' })).toBeVisible()

  await expect(plekken).toHaveCount(2)
  for (const plek of await plekken.all()) {
    await expect(plek).toHaveText('…')
    await expect(plek).toHaveAttribute('aria-label', 'getal niet gecontroleerd')
    await expect(plek).not.toHaveAttribute('aria-busy', /.*/)
  }
  const tekst = (await antwoord.textContent()).replace(/[.\s\u00a0\u202f]/g, '')
  expect(tekst).not.toContain('27135')
  expect(tekst).not.toContain('70,6')
})

// #1268: de plankaart met Geavanceerd aan. Een koppelvraag laat het nepmodel na de zoekactie een plan over twee bronnen
// voorleggen (agent/nepmodel.py, PLAN): de kaart komt vóór het laden, krijgt de focus, is met het toetsenbord te bedienen
// en axe vindt er niets op. "Pas aan" zet de vraag met het plan in het invoerveld; er wordt niets geladen, dus deze test
// heeft geen netwerk naar CBS of DUO nodig. axe-core komt uit frontend/node_modules (de job bouwt de frontend eerst).
test('de plankaart: focus, toetsenbord, axe en Pas aan (#1268)', async ({ page }) => {
  const KOPPELVRAAG = 'Koppel de mbo-studenten en de ingeschrevenen in het ho per schooljaar'
  await page.goto('/chat')
  await handleLoginIfNeeded(page)
  await expect(page.locator('.chat-welcome')).toBeVisible()
  await zetGeavanceerdAan(page)

  await page.locator('textarea.chat-input').fill(KOPPELVRAAG)
  await page.getByRole('button', { name: 'Verstuur bericht' }).click()

  const kaart = page.getByRole('region', { name: 'Eerst het plan: klopt dit?' })
  await expect(kaart).toBeVisible({ timeout: 60_000 })
  await expect(kaart).toBeFocused()
  await expect(kaart).toContainText('85354NED')
  await expect(kaart).toContainText('p01hoinges')
  await expect(kaart).toContainText('Koppelen op schooljaar.')

  await page.addScriptTag({ path: 'frontend/node_modules/axe-core/axe.min.js' })
  const bevindingen = await page.evaluate(async () => {
    const { violations } = await window.axe.run(document.querySelector('.plan-kaart'))
    return violations.map(v => `${v.id}: ${v.nodes.map(n => n.target.join(' ')).join(', ')}`)
  })
  expect(bevindingen).toEqual([])

  await page.keyboard.press('Tab')
  await expect(kaart.getByRole('button', { name: 'Klopt, ga door' })).toBeFocused()
  await page.keyboard.press('Tab')
  const aanpassen = kaart.getByRole('button', { name: 'Pas aan: zet je vraag en het plan in het invoerveld' })
  await expect(aanpassen).toBeFocused()
  await page.keyboard.press('Enter')

  const veld = page.locator('textarea.chat-input')
  await expect(veld).toHaveValue(new RegExp(`^${KOPPELVRAAG}`))
  await expect(veld).toHaveValue(/Koppelen op: schooljaar\./)
  await expect(kaart.getByRole('status')).toContainText('Pas aan')
  await expect(kaart.getByRole('button', { name: 'Klopt, ga door' })).toHaveCount(0)
})

// #1692: een gesprek dat op een ander apparaat verderging, opende na herladen uit de verouderde lokale kopie; een nieuwe
// vraag gaf dan een 409 en een "(afsplitsing)". Twee browsercontexten (twee apparaten) met hetzelfde account: zonder
// login is dat de vaste lokale gebruiker. Scenario verzonnen roept geen tools aan: zonder netwerk naar CBS.
test('een gesprek dat op een ander apparaat verderging, toont na herladen de nieuwste versie (#1692)', async ({ browser }) => {
  const VRAAG_B = 'Hoeveel mbo-studenten waren er in 2022/23 landelijk in de bol?'
  const VRAAG_A = 'Hoeveel mbo-studenten waren er in 2021/22 landelijk in de bol?'
  const opgeslagen = page => page.waitForResponse(r =>
    r.request().method() === 'PUT' && /\/api\/conversations\/[^/]+$/.test(new URL(r.url()).pathname))
  const vraag = async (page, tekst) => {
    await page.getByRole('combobox', { name: 'Model' }).first().selectOption('mock/verzonnen')
    const opslag = opgeslagen(page)
    await page.locator('textarea.chat-input').fill(tekst)
    await page.getByRole('button', { name: 'Verstuur bericht' }).click()
    await expect(page.locator('.message.assistant .message-bubble').filter({ hasText: KOP }).last())
      .toContainText('noemt daarom geen aantal', { timeout: 60_000 })
    return opslag
  }
  const apparaatA = await browser.newContext()
  const apparaatB = await browser.newContext()
  try {
    const a = await apparaatA.newPage()
    await a.goto('/chat')
    await handleLoginIfNeeded(a)
    await zetGeavanceerdAan(a)
    const eerste = await vraag(a, VRAAG)
    expect(eerste.status()).toBe(200)
    const id = decodeURIComponent(new URL(eerste.url()).pathname.split('/').at(-1))

    // Apparaat B opent hetzelfde gesprek uit de lijst en stelt een vervolgvraag.
    const b = await apparaatB.newPage()
    await b.goto('/chat')
    await handleLoginIfNeeded(b)
    await zetGeavanceerdAan(b)
    await b.locator(`.history-btn[data-conv-id="${id}"]`).click()
    await expect(b.locator('.chat-messages')).toContainText(VRAAG)
    expect((await vraag(b, VRAAG_B)).status()).toBe(200)

    // Apparaat A herlaadt: beide vragen, met een korte melding waarom het gesprek veranderde.
    await a.reload()
    const gesprekA = a.locator('.chat-messages')
    await expect(gesprekA).toContainText(VRAAG_B)
    await expect(gesprekA).toContainText(VRAAG)
    await expect(a.locator('.restored-banner[role="status"]')).toHaveText('Bijgewerkt met de nieuwste versie van de server.')

    // Een nieuwe vraag op A volgt de serverversie: geen 409 en geen afsplitsing in de lijst.
    expect((await vraag(a, VRAAG_A)).status()).toBe(200)
    await expect(a.locator(`.history-btn[data-conv-id="${id}"]`)).toHaveCount(1)
    await expect(a.getByText(/afsplitsing/)).toHaveCount(0)
  } finally {
    await apparaatA.close()
    await apparaatB.close()
  }
})
