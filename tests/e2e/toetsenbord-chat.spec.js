// #1533: op desktop begint <main> van de chat met de zijbalk. Met 20 gesprekken kostte het 87 Tab-stops van "Naar de
// inhoud" tot het invoerveld: elk gesprek telde 3 stops (gesprek, Hernoem, Verwijder). Nu is er een tweede sprong
// ("Naar het invoerveld", direct na de eerste) en is de gesprekkenlijst één stop (roving tabindex, pijltjes).
// Alleen het toetsenbord; de gesprekkenlijst is nagebootst, geen LLM nodig. Niet in CI. Draaien tegen de gebouwde app:
// `E2E_BASE_URL=http://127.0.0.1:<poort> npx playwright test toetsenbord-chat` (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const PAGINA = 16 // HISTORY_FETCH_LIMIT: 15 gesprekken plus één om te weten dat er meer is
const GESPREKKEN = Array.from({ length: 20 }, (_, i) => ({
  id: `g${i + 1}`,
  title: `Gesprek ${i + 1}`,
  timestamp: new Date(Date.UTC(2026, 11, 1, 20 - i)).toISOString(),
}))
const OPEN = GESPREKKEN[4]

async function nabootsen(page) {
  // De lijst in pagina's zoals de server hem geeft; na `before_id` de rest.
  await page.route(/\/api\/conversations(\?|$)/, route => {
    if (route.request().method() !== 'GET') return route.fulfill({ json: {} })
    const na = new URL(route.request().url()).searchParams.get('before_id')
    const vanaf = na ? GESPREKKEN.findIndex(c => c.id === na) + 1 : 0
    return route.fulfill({ json: GESPREKKEN.slice(vanaf, vanaf + PAGINA) })
  })
  await page.route(/\/api\/conversations\/g\d+$/, route => {
    if (route.request().method() !== 'GET') return route.fulfill({ json: {} })
    const id = new URL(route.request().url()).pathname.split('/').at(-1)
    const conv = GESPREKKEN.find(c => c.id === id)
    return route.fulfill({
      json: { ...conv, messages: [
        { role: 'user', content: `Vraag van ${conv.title}` },
        { role: 'assistant', content: `Antwoord in ${conv.title}.` },
      ] },
    })
  })
}

const actief = page => page.evaluate(() => {
  const el = document.activeElement
  return { tag: el?.tagName, id: el?.id || '', tekst: el?.textContent?.trim() || '', naam: el?.getAttribute('aria-label') || '' }
})

test.describe('desktop 1280x800: de chat met het toetsenbord (#1533)', () => {
  test.use({ viewport: { width: 1280, height: 800 } })

  test.beforeEach(async ({ page }) => {
    await nabootsen(page)
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    const lijst = page.locator('.history-btn[data-conv-id]')
    await expect(lijst).toHaveCount(15)
  })

  // Alle 20 in de lijst en één geopend, zoals in het issue.
  async function twintigEnEenOpen(page) {
    await page.getByRole('button', { name: 'Meer laden' }).click()
    await expect(page.locator('.history-btn[data-conv-id]')).toHaveCount(20)
    await page.locator(`.history-btn[data-conv-id="${OPEN.id}"]`).click()
    await expect(page.locator('.message.user')).toContainText(`Vraag van ${OPEN.title}`)
  }

  test('van "Naar de inhoud" naar het invoerveld in hooguit 3 Tab-stops', async ({ page }) => {
    await twintigEnEenOpen(page)
    const url = page.url()
    await page.getByRole('link', { name: 'Naar de inhoud' }).focus()

    let stops = 0
    for (; stops < 3; stops++) {
      if ((await actief(page)).id === 'chat-invoer') break
      await page.keyboard.press('Tab')
      if ((await actief(page)).tekst === 'Naar het invoerveld') {
        await expect(page.getByRole('link', { name: 'Naar het invoerveld' })).toBeInViewport()
        await page.keyboard.press('Enter')
      }
    }
    expect(await actief(page)).toMatchObject({ tag: 'TEXTAREA', id: 'chat-invoer', naam: 'Chatbericht' })
    expect(stops).toBeLessThanOrEqual(3)
    expect(page.url()).toBe(url)
  })

  test('de gesprekkenlijst is één Tab-stop, "Meer laden" de tweede, het zoekveld een eigen stop', async ({ page }) => {
    const zoek = page.getByRole('searchbox', { name: 'Zoek in gesprekken' })
    await zoek.focus()
    await page.keyboard.press('Tab')
    expect(await actief(page)).toMatchObject({ tag: 'BUTTON', tekst: expect.stringContaining('Gesprek 1') })
    await page.keyboard.press('Tab')
    expect(await actief(page)).toMatchObject({ tekst: 'Meer laden' })
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => !!document.activeElement.closest('.history-list'))).toBe(false)
    await page.keyboard.press('Shift+Tab')
    await page.keyboard.press('Shift+Tab')
    await page.keyboard.press('Shift+Tab')
    expect(await actief(page)).toMatchObject({ tag: 'INPUT', naam: 'Zoek in gesprekken' })
  })

  test('pijltjes kiezen het gesprek, pijl rechts bereikt Hernoem en Verwijder, de focus blijft na hernoemen', async ({ page }) => {
    await twintigEnEenOpen(page)
    // Het open gesprek is de stop van de lijst.
    await page.getByRole('searchbox', { name: 'Zoek in gesprekken' }).focus()
    await page.keyboard.press('Tab')
    await expect(page.locator(`.history-btn[data-conv-id="${OPEN.id}"]`)).toBeFocused()

    await page.keyboard.press('ArrowDown')
    await expect(page.locator('.history-btn[data-conv-id="g6"]')).toBeFocused()
    await page.keyboard.press('End')
    await expect(page.locator('.history-btn[data-conv-id="g20"]')).toBeFocused()
    await page.keyboard.press('Home')
    await expect(page.locator('.history-btn[data-conv-id="g1"]')).toBeFocused()
    await page.keyboard.press('ArrowDown')

    await page.keyboard.press('ArrowRight')
    const hernoem = page.getByRole('button', { name: 'Hernoem gesprek Gesprek 2', exact: true })
    await expect(hernoem).toBeFocused()
    await expect(hernoem).toBeVisible()
    await page.keyboard.press('ArrowRight')
    await expect(page.getByRole('button', { name: 'Verwijder gesprek Gesprek 2', exact: true })).toBeFocused()
    await page.keyboard.press('ArrowLeft')
    await page.keyboard.press('Enter')
    const veld = page.getByRole('textbox', { name: 'Nieuwe naam voor gesprek Gesprek 2' })
    await expect(veld).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(page.locator('.history-btn[data-conv-id="g2"]')).toBeFocused()
    expect(await page.locator('.history-list [tabindex="0"]').count()).toBe(1)
  })
})
