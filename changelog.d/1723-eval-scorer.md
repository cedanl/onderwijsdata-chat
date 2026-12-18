### Eval: scorer, cases en grenzen van `eval:bronwaarheid` (#1723, #1724, #1725)
- Weigeringen als "dus ik kan er geen aantal voor geven", "ik geef geen aantal", "Deze app kent geen instelling", "De
  naam staat niet in het register" en "Het onderdrukte aantal is niet terug te rekenen" tellen als weigering.
- Een kort schooljaar plakt niet meer aan het getal erna: "in 2021/22 248.930" is 248.930 bij 2021, niet 22.248. Een
  getal vast aan letters (85354NED, 25DW, "3e kwartaal") is ook in het antwoord een code, geen waarde.
- "Getallen zonder datatool" telt geen jaartallen en schooljaren meer, en leest "12.500" als 12.500.
- Een landelijke case (`entity` "Nederland") bindt aan "Nederland" of "landelijk" ergens in het antwoord;
  `data_points.eenheid: "duizendtallen"` laat de bron-check 69.7 lezen als 69.700 (`vacatures-landelijk-zorg`).
- `audit-publicatieregel-4` rekent "een 4 is niet het exacte aantal" niet meer goed, en een term die niet mag blijft een
  fout naast een aanvaarde andere uitkomst.
- `expected.kleine_getallen` (bij `weigering-terugrekenen-duo`): een getal onder 100 dat niet uit een tool of de vraag
  komt, telt als verzonnen.
- Cases bijgewerkt: `weigering-toekomst` en `weigering-hu-2045` (was `weigering-hu-2035`) vragen een jaar na de
  prognosehorizon van DUO (2039); `trend-analyse` haalt begin- en eindwaarde uit `ijkwaarden.json`; de twee
  premisse-cases over mbo-vrouwen kennen 85354NED; `herkomst-concurrentie` aanvaardt "woonprovincie niet
  beschikbaar"; `marktaandeel` mag met `dataset_details` beginnen; `roa-mbo-subsector-regio` verbiedt alleen de foute
  bewering.
- De CI-job heeft een waakhond (`EVAL_WATCHDOG_S`, 9000 s), een `timeout:` van 3 h en `globalTimeout` in
  `playwright.eval.config.js`: een run die vastloopt faalt met zijn artifacts. Elke vraag logt een startregel
  (`VRAAG start <label>#<run>`), en `EVAL_GREP` draait een deelrun.
- De antwoorden van de run van 2026-12-18 staan als fixture in `tests/e2e/fixtures/eval-2026-12-18.json`.
