import { describe, expect, it } from 'vitest'
import { ontbrekendePakketten } from '../../scripts/licentieOverzicht.js'
import viteConfig from '../../vite.config.js'

describe('licentieoverzicht van de bundel', () => {
  it('de build schrijft het overzicht naar dist/licenties.md', () => {
    expect(viteConfig.build.license).toEqual({ fileName: 'licenties.md' })
  })

  it('een volledig overzicht mist niets', () => {
    const tekst = '# Licenses\n\n## chart.js - 4.6.2 (MIT)\n\n## plotly.js - 4.3.1 (MIT)\n\n## react - 19.3.1 (MIT)\n'
    expect(ontbrekendePakketten(tekst)).toEqual([])
  })

  it('react-dom telt niet als react', () => {
    const tekst = '## chart.js - 4.6.2 (MIT)\n## plotly.js - 4.3.1 (MIT)\n## react-dom - 19.3.1 (MIT)\n'
    expect(ontbrekendePakketten(tekst)).toEqual(['react'])
  })
})
