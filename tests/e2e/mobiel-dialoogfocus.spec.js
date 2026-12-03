// #1361: op een telefoon openen "Instellingen" en "Gebaseerd op open onderwijsdata" een dialoog uit het hamburgermenu.
// Na het sluiten stond de focus op <body> (WCAG 2.4.3): het gekozen menu-item was met het menu uit de DOM verdwenen.
// Nu keert de focus terug naar de knop "Menu". Alleen het toetsenbord; geen LLM nodig. Niet in CI. Draaien tegen de
// gebouwde app: `npx playwright test mobiel-dialoogfocus` (playwright.config.js).
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const actief = page => page.evaluate(() => ({
  tag: document.activeElement?.tagName,
  naam: document.activeElement?.getAttribute('aria-label') || document.activeElement?.className || '',
}))

// Tab tot de focus op het menu-item `tekst` staat; begrensd, zodat een ontbrekend item faalt in plaats van te hangen.
async function tabNaar(page, tekst) {
  for (let i = 0; i < 20; i++) {
    await page.keyboard.press('Tab')
    const gevonden = await page.evaluate(t => document.activeElement?.textContent?.trim().startsWith(t), tekst)
    if (gevonden) return
  }
  throw new Error(`menu-item "${tekst}" niet bereikt met Tab`)
}

test.describe('telefoon 390x844: focus na een dialoog uit het menu (#1361)', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test.beforeEach(async ({ page }) => {
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
  })

  // Opent het menu en daarin `item` met Enter.
  async function openUitMenu(page, item) {
    const menuknop = page.getByRole('button', { name: 'Menu', exact: true })
    await menuknop.focus()
    await page.keyboard.press('Enter')
    await expect(page.locator('#navbar-menu')).toBeVisible()
    await tabNaar(page, item)
    await page.keyboard.press('Enter')
    await expect(page.locator('#navbar-menu')).toHaveCount(0)
  }

  const sluitWijzen = {
    Escape: page => page.keyboard.press('Escape'),
    Sluiten: async page => {
      await page.getByRole('dialog', { name: 'Instellingen' }).getByRole('button', { name: 'Sluiten' }).focus()
      await page.keyboard.press('Enter')
    },
    Opslaan: async page => {
      await page.getByRole('dialog', { name: 'Instellingen' }).getByRole('button', { name: 'Opslaan' }).focus()
      await page.keyboard.press('Enter')
    },
  }

  for (const [wijze, sluit] of Object.entries(sluitWijzen)) {
    test(`Instellingen, gesloten met ${wijze}: focus op Menu`, async ({ page }) => {
      await openUitMenu(page, 'Instellingen')
      await expect(page.getByRole('dialog', { name: 'Instellingen' })).toBeVisible()
      await sluit(page)
      await expect(page.getByRole('dialog', { name: 'Instellingen' })).toHaveCount(0)
      await expect.poll(() => actief(page)).toEqual({ tag: 'BUTTON', naam: 'Menu' })
    })
  }

  test('Gebaseerd op open onderwijsdata, gesloten met Escape: focus op Menu', async ({ page }) => {
    await openUitMenu(page, 'Gebaseerd op')
    await expect(page.getByRole('dialog', { name: 'Databronnen' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog', { name: 'Databronnen' })).toHaveCount(0)
    await expect.poll(() => actief(page)).toEqual({ tag: 'BUTTON', naam: 'Menu' })
  })
})

test.describe('desktop 1366x768: focus na de instellingen (tegenproef)', () => {
  test.use({ viewport: { width: 1366, height: 768 } })

  test('Instellingen via de profielknop, gesloten met Escape: focus terug op de profielknop', async ({ page }) => {
    await page.goto('/chat')
    await handleLoginIfNeeded(page)
    await page.locator('.navbar-profile-btn').focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('dialog', { name: 'Instellingen' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog', { name: 'Instellingen' })).toHaveCount(0)
    await expect.poll(() => actief(page)).toEqual({ tag: 'BUTTON', naam: 'navbar-profile-btn' })
  })
})
