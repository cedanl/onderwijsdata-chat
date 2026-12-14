### Gesprekken: zoeken per woord, zonder hoofdletters en accenten (#1634)
- Zoeken in je gesprekken (de zijbalk en Ctrl+K) zoekt nu per woord, zoals de zoekfilter van Rapporten: elk woord moet
  in de titel of de tekst van hetzelfde gesprek voorkomen, in elke volgorde. "verpleegkunde hva" vindt dus "Hoeveel
  eerstejaars had de bachelor Verpleegkunde van de HvA". Hoofdletters en accenten tellen niet: "economie" vindt
  "Economië". Een exacte zin vindt het gesprek nog steeds.
- Een zoekterm is hooguit 200 tekens en 32 verschillende woorden; het zoekveld houdt bij 200 tekens op. Een woord dat
  binnen een ander zoekwoord valt, zoals "de" in "verpleegkunde", telt niet mee, dus een geplakte vraag past erin.
- `GET /api/conversations?q=` werkt zo, en geeft boven die grens een 422; zie `docs/api.md`.
