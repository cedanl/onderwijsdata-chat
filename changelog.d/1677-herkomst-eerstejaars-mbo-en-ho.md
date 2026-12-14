### Chat: herkomst van eerstejaars mbo en ho van DUO (#1677)
- Nieuwe tool `get_studenten_herkomst`: waar de eerstejaars van een mbo-, hbo- of wo-opleiding een jaar eerder stonden
  of hun diploma haalden, uit de herkomstbestanden van DUO (leerlingen- en studentenstromen), per jaar 2021-2025
  (peildatum 1 oktober; 2025 voorlopig, gepubliceerd 26 maart 2026). Per onderwijssoort en, waar DUO dat toelaat, per
  mbo- of ho-instelling met gemeente: "van welke mbo-instellingen komen de eerstejaars van de hbo-bachelor
  Verpleegkunde van Windesheim?". De sommen komen uit code.
- De bestemming (mbo of ho) volgt uit de vraag of uit de sector van de instelling. Een instelling die DUO beveiligt
  (`XXXX`, "Niet onderscheiden") blijft "niet onderscheiden"; een aantal per instelling ernaast heet een ondergrens.
  Het voorlopige jaar staat zo in het antwoord en het Telling-blok.
- Vo-scholen staan er niet bij naam in: een herkomst uit het vo telt alleen per onderwijssoort. De bestanden
  "Bestemming vo-gediplomeerden" leest de app niet. De bron-ping `duo-herkomst` meldt een nieuw jaar of een nieuwe
  levering.
