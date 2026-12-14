### CBS DataDerden: 26 AZW-tabellen over opleidingen en vacatures in zorg en welzijn (#1675)
- De chat kan nu de AZW-tabellen (Arbeidsmarkt Zorg en Welzijn) uit de CBS-catalogus voor derden opvragen
  (`dataderden.cbs.nl`): instroom, deelnemers, gediplomeerden, studie-, sector- en brancherendement, studie- en
  sectoruitval van mbo-, hbo- en wo-opleidingen in zorg en welzijn, per opleiding en bij de meeste per woonregio, en de
  ontstane vacatures in zorg en welzijn naar gevraagd onderwijsniveau (`24147NED`). Zo is "welk deel van de instromers
  in mbo-verpleegkunde valt na een jaar uit, per regio" te beantwoorden uit `24142NED`. De chat kan nu 171 CBS-tabellen
  opvragen (was 145). Licentie CC BY 4.0, per tabel vastgelegd.
- Elke bronregel van zo'n tabel zegt "CBS DataDerden (AZW): alleen zorg en welzijn; AZW-regio's (RegioPlus) zijn geen
  arbeidsmarktregio's van UWV", met het tabel-ID en het laatste studiejaar; `get_cbs_data` geeft de beperking, de
  onderdrukkingsregel en de licentie mee. Zonder een woord over zorg en welzijn in de vraag zijn de tabellen reserve in
  de zoekfunctie, zodat ze niet boven de tabellen over het hele mbo, hbo of wo staan.
- De CBS-client van `onderwijsbronnen` kiest de basis-URL per tabel (StatLine of DataDerden), of per aanroep met
  `basis="dataderden"`; de standaard blijft `opendata.cbs.nl`.
- `cbs:discovery` leest ook catalogus AZW van DataDerden; de vijftien stopgezette AZW-tabellen naar studierichting staan
  met hun opvolger in `BEOORDEELDE_TABEL_IDS`. `cbs:laatste-update` vraagt de AZW-tabellen bij DataDerden.
