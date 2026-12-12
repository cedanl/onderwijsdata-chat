### Vier vsv-archieftabellen van CBS in de catalogus, acht andere bewust afgewezen (#1474)
- De CBS-catalogus heeft vier gearchiveerde tabellen over voortijdig schoolverlaters 2004/'05-2017/'18 erbij, voor
  historische trends in het mbo: naar migratieachtergrond (`71291ned`), onderwijssoort (`71292ned`, met mbo-niveau,
  bol, bbl en extranei), leeftijd (`71293ned`) en woonregio (`71294ned`). De chat kan nu 145 CBS-tabellen opvragen
  (was 141); als archief toont de zoekfunctie ze pas als geen lopende tabel past.
- Hun dimensie Onderwijssoort mengt vo, mbo en vavo: de chat laadt alleen de mbo-rijen, ook bij een doorstroomvraag.
  Een vraag naar de vo- of vavo-rijen of het totaal over alle onderwijssoorten geeft een melding in plaats van data.
- Een domeinregel zegt dat de reeks in 2017/'18 eindigt en dat deze tabellen een andere populatie tellen dan
  `85368NED`; `dataset_details` geeft hem als `telregels` en het Telling-blok onder het antwoord toont hem. Een
  telregel kan daarvoor nu ook bij een CBS-tabel staan.
- `cbs:discovery` meldt acht tabellen niet meer elke week: arbeidsmarktpositie, werk en loon van afgestudeerden uit
  het ho (`70784ned`, `80450ned`-`80452ned`, `80459ned`-`80461ned`) en bijbanen van ho-studenten (`70790ned`). Ze staan
  met hun reden in `BEOORDEELDE_TABEL_IDS`: arbeidsmarkt, te oud en buiten de gewenste scope.
