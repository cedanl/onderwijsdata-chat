### Gesprekken: zoeken per woord, zonder hoofdletters en accenten (#1634)
- Zoeken in je gesprekken (de zijbalk en Ctrl+K) zoekt nu per woord, zoals de zoekfilter van Rapporten: elk woord moet
  in de titel of de tekst van hetzelfde gesprek voorkomen, in elke volgorde. "verpleegkunde hva" vindt dus "Hoeveel
  eerstejaars had de bachelor Verpleegkunde van de HvA". Hoofdletters en accenten tellen niet: "economie" vindt
  "Economië". Een exacte zin vindt het gesprek nog steeds.
- `GET /api/conversations?q=` werkt zo; zie `docs/api.md`.
