// #1492: de regel Dataversie noemt bij een DUO-dataset per md5 het bestand en zijn versie (`bronbestanden` in het
// manifest), zoals de Citeer-regel (#1415). Een ouder manifest zonder `bronbestanden` houdt de lijst `bronhash`.
import { describe, it, expect } from 'vitest'
import { manifestRegels } from '../manifestRegels'

const A = 'a'.repeat(32)
const B = 'b'.repeat(32)
const C = 'c'.repeat(32)
const manifest = data_as_of => ({ model: 'azure_ai/claude-sonnet-5-5', data_as_of })

describe('manifestRegels: dataversie per DUO-bestand (#1492)', () => {
  it('drie bestanden: per md5 de bestandsnaam en de versie', () => {
    const { dataversie } = manifestRegels(manifest([{
      bron: 'duo', dataset: 'p01hoinges', peilmoment: 'versie van 10-07-2026', bronhash: [A, B, C],
      bronbestanden: [
        { md5: A, resource: 1, bestand: 'Ingeschrevenen hbo', versie: 'versie van 08-04-2026' },
        { md5: B, resource: 3, bestand: 'Ingeschrevenen hbo inclusief opleidingsvorm', versie: 'versie van 08-04-2026' },
        { md5: C, resource: 5, bestand: 'Ingeschrevenen wo', versie: 'versie van 10-07-2026' },
      ],
    }]))

    expect(dataversie).toBe(
      `DUO p01hoinges (bestand Ingeschrevenen hbo: versie van 08-04-2026, md5 ${A}; `
      + `bestand Ingeschrevenen hbo inclusief opleidingsvorm: versie van 08-04-2026, md5 ${B}; `
      + `bestand Ingeschrevenen wo: versie van 10-07-2026, md5 ${C})`,
    )
    expect(dataversie).not.toContain(`${A}/`)
  })

  it('één bestand blijft één vermelding', () => {
    const { dataversie } = manifestRegels(manifest([{
      bron: 'duo', dataset: 'p02ho1ejrs', peilmoment: 'versie van 10-07-2026', bronhash: [A],
      bronbestanden: [{ md5: A, resource: 1, bestand: 'Eerstejaars hbo', versie: 'versie van 10-07-2026' }],
    }]))

    expect(dataversie).toBe(`DUO p02ho1ejrs (bestand Eerstejaars hbo: versie van 10-07-2026, md5 ${A})`)
    expect(dataversie.match(/md5/g)).toHaveLength(1)
  })

  it('een bestand zonder naam of versie noemt de resource, en de versie van de dataset als die er een heeft', () => {
    const { dataversie } = manifestRegels(manifest([{
      bron: 'duo', dataset: 'x', peilmoment: 'versie van 01-01-2026', bronhash: [A],
      bronbestanden: [{ md5: A, resource: 2 }],
    }]))

    expect(dataversie).toBe(`DUO x (versie van 01-01-2026, resource 2: md5 ${A})`)
  })

  it('zonder bronbestanden (ouder manifest) de lijst bronhash', () => {
    const { dataversie } = manifestRegels(manifest([{
      bron: 'duo', dataset: 'p01hoinges', peilmoment: 'versie van 08-04-2026', bronhash: [A, B],
    }]))

    expect(dataversie).toBe(`DUO p01hoinges (versie van 08-04-2026, md5 ${A}/${B})`)
  })
})
