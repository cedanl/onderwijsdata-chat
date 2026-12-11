// #751: het veld bij "Genereer rapport" staat al ingevuld met de onderzoeksvraag zoals die in het gesprek groeide
// (#732): de regel "Onderzoeksvraag:" uit het laatste antwoord dat er een heeft, anders de eerste vraag.
import { describe, it, expect } from 'vitest'
import { onderzoeksvraagVoorstel } from '../onderzoeksvraagVoorstel'

const EERSTE = 'Hoe is de trend van instroom in B Computing Science, B Informatica en B Computer Science?'
const BREED = 'Hoe ontwikkelt de instroom in drie informatica-bachelors zich?'
const WO = 'Hoe ontwikkelt de instroom in de wo-bachelors B Computing Science, B Informatica en B Computer Science zich?'

const vraag = content => ({ role: 'user', content })
const antwoord = (content, extra = {}) => ({ role: 'assistant', content, done: true, ...extra })

describe('onderzoeksvraagVoorstel (#751)', () => {
  it('neemt de regel uit het laatste antwoord dat er een heeft', () => {
    const berichten = [
      vraag(EERSTE),
      antwoord(`**Onderzoeksvraag:** ${BREED}\n\nDe instroom daalt.`),
      vraag("Ik wil het alleen zien voor universitaire bachelor's."),
      antwoord(`**Onderzoeksvraag:** ${WO}\n\nOok in het wo daalt de instroom.`),
      vraag('Kun je de kleuren aanpassen?'),
      antwoord('Dat doe ik, zie de grafiek.'),
    ]
    expect(onderzoeksvraagVoorstel(berichten)).toBe(WO)
  })

  it.each([
    ['dubbele punt binnen het vet', `**Onderzoeksvraag:** ${WO}`],
    ['dubbele punt buiten het vet', `**Onderzoeksvraag**: ${WO}`],
    ['zonder vet', `Onderzoeksvraag: ${WO}`],
    ['in een citaat', `> **Onderzoeksvraag:** ${WO}`],
    ['met de vraag cursief', `**Onderzoeksvraag:** *${WO}*`],
    ['na de kern van een lang antwoord', `De instroom daalt sinds 2021.\n\n**Onderzoeksvraag:** ${WO}\n\nToelichting.`],
  ])('%s', (_naam, content) => {
    expect(onderzoeksvraagVoorstel([vraag(EERSTE), antwoord(content)])).toBe(WO)
  })

  it('binnen één antwoord wint de laatste regel', () => {
    const content = `**Onderzoeksvraag:** ${BREED}\n\nNa de afbakening:\n\n**Onderzoeksvraag:** ${WO}`
    expect(onderzoeksvraagVoorstel([vraag(EERSTE), antwoord(content)])).toBe(WO)
  })

  it('zonder regel de eerste vraag van de gebruiker, op één regel', () => {
    const berichten = [
      antwoord('Welkom'),
      vraag(`  ${EERSTE.replace(' in ', '\n in ')}  `),
      antwoord('De instroom daalt.'),
      vraag('En in het wo?'),
    ]
    expect(onderzoeksvraagVoorstel(berichten)).toBe(EERSTE)
  })

  it.each([
    ['gestopt', { stopped: true }],
    ['afgebroken door de verbinding', { interrupted: true }],
    ['afgebroken in een heropend gesprek', { afgebroken: true }],
    ['een foutmelding', { isError: true }],
  ])('een antwoord dat %s is telt niet', (_naam, vlag) => {
    const berichten = [
      vraag(EERSTE),
      antwoord(`**Onderzoeksvraag:** ${BREED}`),
      vraag('Alleen het wo.'),
      antwoord('**Onderzoeksvraag:** Hoe ontwikkelt de instroom in de wo-', vlag),
    ]
    expect(onderzoeksvraagVoorstel(berichten)).toBe(BREED)
  })

  it('een vermelding midden in een zin is geen regel', () => {
    const berichten = [vraag(EERSTE), antwoord('De onderzoeksvraag: die stel je straks bij het rapport.')]
    expect(onderzoeksvraagVoorstel(berichten)).toBe(EERSTE)
  })

  it('een lege regel telt niet', () => {
    const berichten = [vraag(EERSTE), antwoord(`**Onderzoeksvraag:** ${BREED}`), antwoord('**Onderzoeksvraag:**  ')]
    expect(onderzoeksvraagVoorstel(berichten)).toBe(BREED)
  })

  // #1466: een Engels antwoord schrijft de kop in het Engels.
  it.each([
    ['Engelse kop', `**Research question:** ${WO}`],
    ['Engelse kop in hoofdletters, buiten het vet', `**Research Question**: ${WO}`],
    ['Engelse kop na de kern', `Intake is falling.\n\n**Research question:** ${WO}\n\nNotes.`],
  ])('%s', (_naam, content) => {
    expect(onderzoeksvraagVoorstel([vraag(EERSTE), antwoord(content)])).toBe(WO)
  })

  it('zonder vraag en zonder regel: leeg', () => {
    expect(onderzoeksvraagVoorstel([])).toBe('')
    expect(onderzoeksvraagVoorstel([antwoord('Welkom'), { role: 'assistant', figures: [{}] }])).toBe('')
  })
})

// #1522: met twee of meer aangevinkte beurten met data, waarvan een losse vraag, dekt de regel uit het laatste antwoord
// alleen de laatste deelvraag; het voorstel is dan de vraag van de eerste aangevinkte beurt. Een vernauwing die op de
// eerdere beurten voortbouwt (#733) houdt de regel.
describe('onderzoeksvraagVoorstel met de checklist (#1522)', () => {
  const HOOFD = 'Hoe ontwikkelt de instroom bij ROC van Twente zich in logistiek en techniek?'
  const VACATURES = 'Hoeveel vacatures ontstonden er per jaar, landelijk?'
  const berichten = [
    vraag(HOOFD),
    antwoord(`**Onderzoeksvraag:** ${HOOFD}\n\nDe instroom stijgt.`),
    vraag(VACATURES),
    antwoord(`**Onderzoeksvraag:** ${VACATURES}\n\nRuim een miljoen.`),
  ]
  const items = [{ beurt: 1, vraag: HOOFD }, { beurt: 2, vraag: VACATURES }]

  it('met twee aangevinkte beurten niet de regel van de laatste, maar de eerste vraag', () => {
    const voorstel = onderzoeksvraagVoorstel(berichten, items, [1, 2])
    expect(voorstel).not.toBe(VACATURES)
    expect(voorstel).toBe(HOOFD)
  })

  it('met één aangevinkte beurt, of zonder keuze, blijft het #751', () => {
    expect(onderzoeksvraagVoorstel(berichten, items, [2])).toBe(VACATURES)
    expect(onderzoeksvraagVoorstel(berichten, items, null)).toBe(VACATURES)
    expect(onderzoeksvraagVoorstel(berichten)).toBe(VACATURES)
  })

  it('de eerste aangevinkte beurt in de volgorde van de checklist', () => {
    const drie = [...items, { beurt: 3, vraag: 'En de CBS-cijfers?' }]
    const meer = [...berichten, vraag('En de CBS-cijfers?'), antwoord('**Onderzoeksvraag:** Iets anders')]
    expect(onderzoeksvraagVoorstel(meer, drie, [3, 2])).toBe(VACATURES)
  })

  it('bouwt de laatste aangevinkte beurt voort op alle andere, dan blijft de regel van het laatste antwoord (#733)', () => {
    const keten = [{ beurt: 1, vraag: HOOFD }, { beurt: 2, vraag: VACATURES, bouwt_voort_op: [1] }]
    expect(onderzoeksvraagVoorstel(berichten, keten, [1, 2])).toBe(VACATURES)
    // Ook via een beurt ertussen.
    const drie = [...keten, { beurt: 3, vraag: 'Alleen 2024', bouwt_voort_op: [2] }]
    const meer = [...berichten, vraag('Alleen 2024'), antwoord('**Onderzoeksvraag:** Vacatures in 2024')]
    expect(onderzoeksvraagVoorstel(meer, drie, [1, 2, 3])).toBe('Vacatures in 2024')
    // Een losse beurt ertussen maakt het weer de eerste vraag.
    const los = [{ beurt: 1, vraag: HOOFD }, { beurt: 2, vraag: VACATURES }, { beurt: 3, vraag: 'Alleen 2024', bouwt_voort_op: [2] }]
    expect(onderzoeksvraagVoorstel(meer, los, [1, 2, 3])).toBe(HOOFD)
  })

  it('een ingekorte vraag uit de checklist wordt de volledige vraag uit het gesprek', () => {
    const lang = `${HOOFD} ${'En verder nog veel meer tekst. '.repeat(10)}`.trim()
    const kort = `${lang.slice(0, 199)}…`
    const gesprek = [vraag(lang), antwoord(`**Onderzoeksvraag:** ${HOOFD}`), vraag(VACATURES), antwoord('Ruim een miljoen.')]
    expect(onderzoeksvraagVoorstel(gesprek, [{ beurt: 1, vraag: kort }, { beurt: 2, vraag: VACATURES }], [1, 2])).toBe(lang)
  })
})

// #1628: met één aangevinkte beurt kwam het voorstel uit het laatste antwoord van het hele gesprek, ook als dat bij een
// beurt hoorde die niet in de checklist stond (een vervolgvraag zonder eigen data). Nu komt het uit de aangevinkte
// beurt zelf: de regel "Onderzoeksvraag:" uit haar eigen antwoord, anders haar vraag.
describe('onderzoeksvraagVoorstel volgt de aangevinkte beurten (#1628)', () => {
  const V1 = 'Hoeveel mbo-studenten volgen techniek bij ROC van Twente?'
  const R1 = 'Hoeveel mbo-studenten volgen een technische opleiding bij ROC van Twente, per jaar?'
  const V2 = 'En hoeveel daarvan zijn vrouw?'
  const R2 = 'Hoeveel vrouwelijke mbo-studenten volgen techniek bij ROC van Twente?'
  const gesprek = [
    vraag(V1),
    antwoord(`**Onderzoeksvraag:** ${R1}\n\nHet zijn er ruim 4.000.`),
    vraag(V2),
    antwoord(`**Onderzoeksvraag:** ${R2}\n\nOngeveer een op de tien.`),
  ]

  it('één aangevinkte beurt: de regel uit haar eigen antwoord, niet uit een later antwoord buiten de checklist', () => {
    expect(onderzoeksvraagVoorstel(gesprek, [{ beurt: 1 }], [1])).toBe(R1)
    expect(onderzoeksvraagVoorstel(gesprek, [{ beurt: 1, vraag: V1 }], [1])).toBe(R1)
  })

  it('zonder regel in haar antwoord haar vraag', () => {
    const zonder = [vraag(V1), antwoord('Het zijn er ruim 4.000.'), vraag(V2), antwoord(`**Onderzoeksvraag:** ${R2}`)]
    expect(onderzoeksvraagVoorstel(zonder, [{ beurt: 1, vraag: V1 }], [1])).toBe(V1)
    expect(onderzoeksvraagVoorstel(zonder, [{ beurt: 1 }], [1])).toBe(V1)
  })

  it('een gestopt antwoord van die beurt telt niet: dan haar vraag', () => {
    const gestopt = [vraag(V1), antwoord(`**Onderzoeksvraag:** ${R1}`, { stopped: true }), vraag(V2), antwoord(`**Onderzoeksvraag:** ${R2}`)]
    expect(onderzoeksvraagVoorstel(gestopt, [{ beurt: 1, vraag: V1 }], [1])).toBe(V1)
  })

  it('een formulierantwoord hoort bij de beurt van de vraag ervoor', () => {
    const metFormulier = [
      vraag(V1),
      { role: 'assistant', content: 'Welke telling?', done: true, formulier: { id: 'f1' } },
      { role: 'user', content: 'Telling: Personen', done: true, formulierAntwoord: { telling: 'Personen' }, formulierId: 'f1' },
      antwoord(`**Onderzoeksvraag:** ${R1}`),
      vraag(V2),
      antwoord(`**Onderzoeksvraag:** ${R2}`),
    ]
    expect(onderzoeksvraagVoorstel(metFormulier, [{ beurt: 1, vraag: V1 }], [1])).toBe(R1)
  })

  it('met aan = null blijft het #751: de regel uit het laatste antwoord', () => {
    expect(onderzoeksvraagVoorstel(gesprek, [{ beurt: 1, vraag: V1 }], null)).toBe(R2)
    expect(onderzoeksvraagVoorstel(gesprek)).toBe(R2)
  })

  it('volgt het aan- en uitvinken (#1522)', () => {
    const items = [{ beurt: 1, vraag: V1 }, { beurt: 2, vraag: V2 }]
    expect(onderzoeksvraagVoorstel(gesprek, items, [1, 2])).toBe(V1)
    expect(onderzoeksvraagVoorstel(gesprek, items, [1])).toBe(R1)
    expect(onderzoeksvraagVoorstel(gesprek, items, [2])).toBe(R2)
    expect(onderzoeksvraagVoorstel(gesprek, items, [1, 2])).toBe(V1)
    // Bouwt de tweede beurt voort op de eerste, dan haar regel: de vraag zoals het gesprek hem verfijnde (#733).
    const keten = [items[0], { ...items[1], bouwt_voort_op: [1] }]
    expect(onderzoeksvraagVoorstel(gesprek, keten, [1, 2])).toBe(R2)
    expect(onderzoeksvraagVoorstel(gesprek, keten, [1])).toBe(R1)
  })

  it('een vernauwing die niet verder komt dan de aangevinkte beurten: de regel van de laatste aangevinkte', () => {
    const drie = [...gesprek, vraag('Kun je de kleuren aanpassen?'), antwoord('**Onderzoeksvraag:** Iets heel anders')]
    const keten = [{ beurt: 1, vraag: V1 }, { beurt: 2, vraag: V2, bouwt_voort_op: [1] }]
    expect(onderzoeksvraagVoorstel(drie, keten, [1, 2])).toBe(R2)
  })
})
