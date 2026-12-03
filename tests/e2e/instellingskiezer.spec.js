// #1358, #1359: de instellingskiezer in Instellingen is een ARIA-combobox, en Escape sluit eerst alleen de open lijst.
// De vitest-tests (frontend/src/__tests__/instellingPicker.test.js, settingsModal.test.js) dekken de attributen in jsdom;
// hier gaat het om wat de browser ervan maakt: de toegankelijkheidsboom van Chromium (CDP), axe met de lijst open, en
// Escape op een telefoon, waar Instellingen uit het menu komt.
//
// De lijst komt van /api/instellingen (DUO-registers): de app heeft netwerk naar DUO nodig. Niet in CI. Draaien:
// `npx playwright test instellingskiezer` (playwright.config.js), of tegen een app op een eigen poort met een config die
// `baseURL` daarop zet. axe-core komt uit frontend/node_modules.
import { test, expect } from 'playwright/test'
import { handleLoginIfNeeded } from './helpers.js'

const AXE_TAGS = ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']

// Binnen MBO "Albe" typen: de lijst gaat open met Albeda.
async function zoekAlbe(dialoog) {
  await dialoog.getByRole('button', { name: /^MBO \(\d+\)/ }).click()
  await dialoog.locator('#settings-instelling').fill('Albe')
  await expect(dialoog.getByRole('listbox', { name: 'Onderwijsinstellingen' })).toBeVisible()
}

// Rol en toestand van het veld zoals Chromium ze aan hulptechnologie geeft.
async function axKnoop(page, selector) {
  const cdp = await page.context().newCDPSession(page)
  try {
    const { root } = await cdp.send('DOM.getDocument')
    const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector })
    const { nodes } = await cdp.send('Accessibility.getPartialAXTree', { nodeId, fetchRelatives: false })
    const knoop = nodes[0]
    const eigenschap = naam => knoop.properties?.find(p => p.name === naam)?.value?.value
    return { rol: knoop.role?.value, expanded: eigenschap('expanded') }
  } finally {
    await cdp.detach()
  }
}

test.describe('instellingskiezer op 1366 px (#1358)', () => {
  test.use({ viewport: { width: 1366, height: 768 } })

  test('is een combobox die open staat, en axe vindt niets in het dialoog', async ({ page }) => {
    await page.goto('/')
    await handleLoginIfNeeded(page)
    await page.locator('button[title="Instellingen"]').click()
    const dialoog = page.getByRole('dialog', { name: 'Instellingen' })
    await expect(dialoog).toBeVisible()
    await zoekAlbe(dialoog)

    expect(await axKnoop(page, '#settings-instelling')).toEqual({ rol: 'combobox', expanded: true })

    await page.addScriptTag({ path: 'frontend/node_modules/axe-core/axe.min.js' })
    const bevindingen = await page.evaluate(async tags => {
      const { violations } = await window.axe.run(document.querySelector('[role="dialog"]'), { runOnly: { type: 'tag', values: tags } })
      return violations.map(v => `${v.id}: ${v.nodes.map(n => n.target.join(' ')).join(', ')}`)
    }, AXE_TAGS)
    expect(bevindingen).toEqual([])
  })
})

test.describe('Escape in de instellingskiezer op 390x844 (#1359)', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('sluit eerst alleen de lijst, een tweede Escape het dialoog', async ({ page }) => {
    await page.goto('/')
    await handleLoginIfNeeded(page)
    await page.getByRole('button', { name: 'Menu' }).click()
    await page.getByRole('button', { name: /^Instellingen/ }).click()
    const dialoog = page.getByRole('dialog', { name: 'Instellingen' })
    await expect(dialoog).toBeVisible()
    await zoekAlbe(dialoog)

    await page.keyboard.press('Escape')
    await expect(dialoog.getByRole('listbox')).toHaveCount(0)
    await expect(page.locator('[role=dialog]')).toHaveCount(1)
    await expect(dialoog.locator('#settings-instelling')).toHaveValue('Albe')
    await expect(dialoog.locator('#settings-instelling')).toBeFocused()

    await page.keyboard.press('Escape')
    await expect(page.locator('[role=dialog]')).toHaveCount(0)
  })
})
