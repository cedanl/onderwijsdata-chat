// `aanbod_vraag_duiding` zoals data/dashboards/arbeidsmarktmatch.py (_aanbod_vraag_duiding) het geeft sinds #1541 (tot dan `match_duiding`):
// de vacatures van CBS 83599NED, gemiddeld over de laatste vier kwartalen (uit het opgenomen CBS-antwoord van
// tests/fixtures/cbs/, 26-11-2026), de diplomajaren en de koppeltabel van data/sbi_onderwijssector.csv. Geen drempel en
// geen uitleg van labels: het dashboard toont het oordeel van ROA per sector. Tests die een ander getal willen, spreiden
// dit object.
export const AANBOD_VRAAG_DUIDING = {
  vacatures: {
    bron: 'CBS',
    dataset: '83599NED',
    titel: 'Openstaande vacatures; SBI 2008, regio',
    url: 'https://opendata.cbs.nl/#/CBS/nl/dataset/83599NED/table',
    licentie: 'CC BY 4.0',
    periode: '2025 4e kwartaal t/m 2026 3e kwartaal',
    perioden: ['2025 4e kwartaal', '2026 1e kwartaal', '2026 2e kwartaal', '2026 3e kwartaal'],
    kwartalen: 4,
    voorlopig: true,
  },
  peildatum_ouderdom_maanden: 1,
  verouderd: false,
  diplomajaren: [2023, 2024, 2025],
  koppeltabel: {
    herkomst: 'Het team stelde de koppeltabel met de hand op, zonder taalmodel. Een arbeidsmarktdeskundige heeft haar niet getoetst: de vacatures per sector zijn daarom een indicatie.',
    bijgewerkt: '2026-11-26',
  },
}
