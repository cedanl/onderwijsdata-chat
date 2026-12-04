// Unittest voor de modelcontrole van de eval-runners, zonder app en zonder LLM: de server valt stil terug op het
// standaardmodel als het gevraagde niet in het aanbod staat (core.config.toegestaan_model). Een run moet het model meten
// dat hij noemt, of falen.
// Bewust geen *.test.js: Playwright (testDir tests/e2e) zou hem dan als e2e-test oppakken.
// Run: node --test tests/e2e/model-unit.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { buitenAanbod, modelVanEinde } from './chatstream.js'
import { verslagen } from './runlog.js'

const einde = (model, extra = {}) => ({
  type: 'message_end', content: 'antwoord', bronnen: [], ...(model && { manifest: { model, model_naam: 'x' } }), ...extra,
})

test('een message_end met het gevraagde model slaagt en noemt het gebruikte model', () => {
  assert.deepEqual(modelVanEinde('azure_ai/claude-sonnet-5-5', einde('azure_ai/claude-sonnet-5-5')), {
    gebruiktModel: 'azure_ai/claude-sonnet-5-5', fout: null,
  })
})

test('een ander model in manifest.model geeft de melding met gevraagd en gebruikt model', () => {
  const { gebruiktModel, fout } = modelVanEinde('azure_ai/claude-haiku-4-5', einde('azure_ai/claude-sonnet-5-5'))
  assert.equal(gebruiktModel, 'azure_ai/claude-sonnet-5-5')
  assert.equal(fout, 'model azure_ai/claude-haiku-4-5 niet beschikbaar, azure_ai/claude-sonnet-5-5 gebruikt')
})

test('een gewoon antwoord zonder manifest.model is een duidelijke fout, geen stille pass', () => {
  const { gebruiktModel, fout } = modelVanEinde('a/x', einde(null))
  assert.equal(gebruiktModel, null)
  assert.match(fout, /model a\/x: message_end zonder manifest\.model/)
  assert.match(modelVanEinde('a/x', einde(null, { manifest: {} })).fout, /zonder manifest\.model/)
})

test('een einde zonder model (afgebroken, gedeeltelijk, tekst uit code) en geen gevraagd model zijn geen modelfout', () => {
  for (const extra of [{ aborted: true }, { partial: true }, { vast: true }]) {
    assert.deepEqual(modelVanEinde('a/x', einde(null, extra)), { gebruiktModel: null, fout: null }, JSON.stringify(extra))
  }
  // Een gedeeltelijk antwoord met een manifest wordt wel vergeleken.
  assert.match(modelVanEinde('a/x', einde('b/y', { partial: true })).fout, /niet beschikbaar, b\/y gebruikt/)
  assert.deepEqual(modelVanEinde(null, einde('b/y')), { gebruiktModel: 'b/y', fout: null })
})

test('buitenAanbod noemt de modellen die niet in models[].id van /api/settings/config staan', () => {
  const config = { models: [{ id: 'azure_ai/claude-sonnet-5-5' }, { id: 'azure_ai/claude-opus-5-5' }], default_model: 'azure_ai/claude-sonnet-5-5' }
  assert.deepEqual(buitenAanbod(['azure_ai/claude-sonnet-5-5', 'azure_ai/claude-opus-5-5'], config), [])
  assert.deepEqual(buitenAanbod(['azure_ai/claude-haiku-4-5', 'azure_ai/claude-sonnet-5-5'], config), ['azure_ai/claude-haiku-4-5'])
  // Zonder aanbod (geen picker) staat geen enkel gekozen model erin.
  assert.deepEqual(buitenAanbod(['a/x'], { models: [], default_model: 'a/x' }), ['a/x'])
  assert.deepEqual(buitenAanbod(['a/x'], {}), ['a/x'])
})

test('het slagingsverslag noemt per model de gebruikte modellen', () => {
  const runs = [
    { soort: 'vraag', model: 'a/x', gebruikt: 'a/x', label: 'v1', fouten: [] },
    { soort: 'vraag', model: 'a/x', gebruikt: 'a/x', label: 'v2', fouten: [] },
    { soort: 'vraag', model: 'b/y', gebruikt: 'a/x', label: 'v1', fouten: ['poort: geen_fout'] },
    // Zonder message_end (een fout) is er geen gebruikt model.
    { soort: 'vraag', model: 'c/z', gebruikt: null, label: 'v1', fouten: ['poort: geen_fout'] },
  ]
  const { modellen } = verslagen(runs, [], { gemeten_op: '2026-12-04' }).slagingspercentage
  assert.deepEqual(modellen['a/x'].gebruikt, ['a/x'])
  assert.deepEqual(modellen['b/y'].gebruikt, ['a/x'])
  assert.deepEqual(modellen['c/z'].gebruikt, [])
})
