### Chat: de LCSK-melding herkent meer vormen van rang, top-lijst en gemiddelde (#1564)
- `run_analysis` op een tabel van de Studiekeuzedatabase zet de melding van #1486 nu ook bij een rang via een som
  over een vergelijking (`(allv > h).sum() + 1`), `median`, `np.average`, `describe`, een som gedeeld door een aantal,
  `agg({'k': ['mean']})`, `sort_values` met `tail` of `iloc[...]`, `sorted(...)` en `idxmax`/`idxmin`. Alleen filteren
  of één rij kiezen geeft geen melding. De melding blokkeert niet.
