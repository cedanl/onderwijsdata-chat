# Changelog

Alle wijzigingen die voor gebruikers of beheerders van belang zijn. Formaat naar
[Keep a Changelog](https://keepachangelog.com/nl/1.1.0/). Versienummers volgen de git-tags;
de laatste tag is 3.0.0. Tot en met 1.8.6 staat elke versie hieronder apart. De releases 2.0.1–2.8.0 beschrijven de
GitHub-releases; 2.5.1 (een tag zonder release) en 2.5.2 (een herstelrelease) staan niet apart: wat erin zat, staat
onder 2.5.3.

## Niet uitgebracht

Nieuwe items komen niet hier, maar als fragment in `changelog.d/`: één bestand per MR (`CONTRIBUTING.md`). Bij een
release zet `scripts/changelog.py` ze onder een eigen versiekop, samen met de items die hier nog staan.

## 3.0.0 — 2026-12-06

### Rapport: de checklist toont de vraag van de gebruiker, niet het formulierantwoord (#1470)
- Na een verduidelijkingsformulier stond bij de data in de rapportchecklist de tekst van het formulierantwoord
  ("Telling: Personen Opleidingsvorm: ..."), niet de vraag waarop het formulier volgde. Een formulierantwoord is nu geen
  eigen beurt: de checklist toont de oorspronkelijke vraag, ook in een heropend gesprek en in gesprekken van voor deze
  wijziging.
- Een nieuwe vraag die de gebruiker typt terwijl een formulier openstaat, blijft een eigen beurt en kan los uit.
- Zet de gebruiker die beurt uit, dan gaan de vraag, het formulier en het antwoord samen uit het rapport, met hun
  bronnen en dataversie. De nummering van de beurten in het gesprek zelf verandert niet.

### Chat: een weigering om een onderdrukte cel terug te rekenen blijft een eigen antwoord (#1469)
- Weigert het model zonder tools om een onderdrukte cel uit het totaal en de zichtbare delen terug te rekenen, dan ziet de
  gebruiker nu dat een onderdrukte cel niet wordt teruggerekend. Eerder verving de code die weigering door "valt buiten
  wat ik kan beantwoorden", terwijl de vraag wel over open onderwijsdata ging.
- De tekst komt uit code: geen bronnen en geen "Antwoord van <model>" eronder. Een weigering van een vraag buiten het
  domein, zoals over het weer, houdt de vaste weigering.

### RIO: `get_rio_instelling` geeft per vestiging ook de plaats (#1468)
- Per instelling staat naast `vestigingscodes` nu `vestigingen_met_plaats`: per vestiging de code en de plaats, gesorteerd
  op code. Bij Aeres Hogeschool (30TX): 30TX00 Ede, 30TX01 Dronten, 30TX02 Almere, 30TX03 Wageningen, 30TX04 Nijmegen. Het
  model kan zo de vraag "in welke plaatsen heeft zij vestigingen?" beantwoorden, zonder naar `get_rio_data` uit te wijken.
- De plaats is het deel achter de laatste puntkomma in de naam van de vestiging in RIO ("Aeres Hogeschool; Ede"), uit
  dezelfde erkenningen op de peildatum: geen extra RIO-aanroep. Heeft de naam geen puntkomma, dan staat er geen plaats
  (niet de hele naam). `vestigingscodes`, `vestigingen` en `aantallen` zijn ongewijzigd.

### Chat: Engelse kop "Research question:" in een Engels antwoord (#1466)
- Een Engels antwoord, ook na een verduidelijkingsformulier, noemt de onderzoeksvraag onder de kop "**Research
  question:**" in plaats van "**Onderzoeksvraag:**" (systeemprompt; eval-case `engels-antwoord-na-formulier`).
- Het veld bij "Genereer rapport" neemt de vraag ook uit een regel "Research question:".

### Chat: "diploma's na 3 jaar per eerstejaars" is het diplomaprofiel, niet instroom (#1465)
- Een vraag die de mbo-maat zelf noemt ("Hoeveel diploma's na 3 jaar per eerstejaars heeft Albeda?", "rendement per
  eerstejaars") krijgt het diplomaprofiel met die maat vastgelegd, geen instroomformulier en geen vraag naar de
  definitie; zonder sectorwoord of profiel ligt het onderwijs op mbo. "Hoeveel eerstejaars had Albeda?" blijft instroom.
- De Uitgangspunt-regel "per instelling, geen cohortrendement" komt ook als de vraag de maat in een andere vorm of
  hoofdletter noemt (na een stap van `get_rendement_mbo`).

### Ruimer budget en langere wachttijden op playground, en uitleg over de limieten (#1464, #1458, #1460, #1461)
- Op playground is het budget per gebruiker twee keer de standaard: 3 mln per dag en 30 mln per maand, ongeveer
  75 vragen per dag en 750 per maand. Geen account is er vrijgesteld (#1458).
- Op playground wacht een vraag tot 120 seconden op een plaats en een analyse tot 45 seconden op een vrij proces,
  voordat de melding "druk" of "bezet" komt. Die meldingen zeggen nu "Probeer het over een paar minuten opnieuw."
  in plaats van "over een minuut", zodat ze bij elke wachttijd kloppen (#1460).
- Problemen oplossen legt in gewone taal uit hoeveel vragen je per dag, per maand, per 10 minuten en per gesprek kunt
  stellen, wanneer het budget vernieuwt en dat je gesprekken en rapporten blijven staan (#1461).

### Playground-pod krijgt 3 GiB geheugen, gelijk aan test (#1459)
- `manifests/playground/values.yaml`: geheugenlimiet van 2Gi naar 3Gi (de OOMKills van test op 2 GiB, #546). Bewust zonder voorafgaande meting.

### Negen oudere CBS-tabellen over hbo/wo en mbo-instroom in de catalogus (#1457, #1456, #1056, #1193)
- De CBS-catalogus heeft negen gearchiveerde tabellen erbij (triage van #1056): ingeschrevenen en eerstejaars in hbo
  en wo vóór 2011/'12, waar de lopende tabellen beginnen (`70943ned`, `70961ned`, `71037ned`, `71055ned`, `83539NED`,
  `83540NED`), en de mbo-instroom vanuit het vo 2004/'05-2010/'11 naar persoons-, huishoud- en regiokenmerken
  (`71892ned`, `71893ned`, `71894ned`). De chat kan nu 141 CBS-tabellen opvragen (was 132); als archief toont de
  zoekfunctie ze pas als geen lopende tabel past.
- `cbs:discovery` meldt de 47 tabellen die de triage afwees niet meer elke week: ze staan met hun reden in
  `BEOORDEELDE_TABEL_IDS`. De 12 tabellen die nog op een besluit wachten, blijven gemeld.
- `rio:broncontrole` meldt de DUO-dataset `mbo-erkende-opleidingscodes` niet meer als nieuw (#1193): afgewezen, want
  het is een codelijst van erkende mbo-opleidingen zonder meetwaarden en de opleidingen staan al in
  `mbo_opleidingsaanbod`. Afgewezen DUO-datasets staan voortaan met reden in `BEOORDEELDE_DUO_IDS`.

### Rendement per mbo-instelling als keuze, een kortere koppelroute en een meting van de wachttijd (#1336, #1452, #1453)
- Een rendementsvraag aan het mbo ("Wat is het rendement van onze instelling?" met een mbo-profiel) krijgt in het
  formulier nu drie keuzes: het aantal diploma's, het diplomaresultaat van verlaters en "Diploma's na 3 jaar per
  eerstejaars", de maat van het dashboard Mijn instelling. Die laatste is aanbevolen; de chat laadt dan
  `get_rendement_mbo`, en het Uitgangspunt zegt dat het cijfer per instelling is en geen cohortrendement (#1336).
- Bij een vraag over twee bronnen met een gedeelde sleutel koppelt de assistent direct met `koppel_data`, zonder eerst
  `relatie` te vragen: dat scheelt een modelronde per koppelvraag. `relatie` blijft de volgende stap als de koppeling
  mislukt (geen sleutelkolom, geen enkele rij die matcht, veel-op-veel); de melding van `koppel_data` noemt hem dan.
  Elke rij blijft staan, met `koppelstatus`, zonder 0 en zonder inner join (#1452).
- Per chatbeurt staan de tijd tot de eerste antwoordtekst en het aantal modelrondes in het log (`BEURT`) en in de
  metrics (`edudata_beurt_eerste_tekst_seconden`, `edudata_beurt_modelrondes`), zonder vraagtekst of gebruiker (#1453).

### Sectorale ontwikkelpaden heeft weer eigen voorbeeldvragen (#1454)
- De DUO-dataset `sectorale_ontwikkelpaden` toonde drie voorbeeldvragen over de functiemix (LB/LC/LD-functies,
  landelijke norm per bestuur), die bij de dataset `functiemix` horen. Ze stonden er met de hand in sinds de eerste
  DUO-catalogus; geen generator zette ze er. Nu vraagt de dataset naar ontwikkelpaden per branche, de opleidingen bij
  een ontwikkelpad en de SLIM-subsidie. Alleen dit record verandert, in `duo_resources.json`, de verrijking en de
  catalogussite.
- Een nieuwe catalogustest faalt als een voorbeeldvraag een andere dataset bij naam noemt, of als een vraag of een hele
  vragenlijst in meer datasets staat dan de bekende algemene sjabloonvragen.

### Chat: eerstejaars ho noemt de graden, en "lerenden" en "ingestroomd" krijgen hun vaste formulier (#1448, #1450)
- De teldefinitie van `eerstejaars_ho` (DUO p02ho1ejrs) noemt nu wat er telt: in het wo alleen bachelor, in het hbo
  bachelor en associate degree, geen hbo-masters. De optie in het instroomformulier heet "Eerstejaars ho" en belooft
  niet langer "alleen bachelor"; de beschrijving noemt de associate degree (#1448).
- "Hoeveel lerenden?" krijgt hetzelfde formulier als "Hoeveel studenten?", en een vraag met "ingestroomd" ("Hoeveel
  studenten zijn er ingestroomd?") krijgt het instroomformulier in plaats van dat van studenten (#1450).

### Chat: `run_analysis` met een script dat vijf jaarbestanden leest blijft binnen 10 seconden (#1446)
- Een script dat alle vijf DUO-jaarbestanden met hun totaal- en selectiebestanden las (±450.000 rijen) kostte zo'n
  18 seconden, vooral in de afhankelijkheidstoets: die zette elke invoertabel om naar JSON en zocht daar de getallen in.
  Ze leest de getallen nu per unieke waarde per kolom, een tabel die als `df` en via `store_get` meegaat één keer, en
  draait tegelijk met de terugrekencontrole: de hele aanroep duurt een seconde of negen, met dezelfde uitkomst.

### Vacatures: het antwoord zegt niet meer dat CBS afrondt op duizendtallen (#1443)
- `get_vacatures` vertelde het model dat CBS de openstaande vacatures "in duizendtallen" publiceert, waarna het
  antwoord soms zei dat CBS afrondt op duizendtallen. CBS 83599NED geeft duizendtallen met één decimaal (op
  honderdtallen: 0,2 is 200); de tooltekst en `docs/tools.md` noemen die precisie nu.

### Chat: Uitgangspunt noemt de periode van de getallen in het antwoord (#1442)
- De regel "Uitgangspunt:" noemt als periode de schooljaren waarop de getallen in het antwoord rusten, niet alle
  jaren van de geladen data. Na "Laatste beschikbare jaar" staat er dus één schooljaar, geen "2021/22 t/m 2025/26".
- Dragen meer stappen hetzelfde getal, dan staat er één periode. Noemt het antwoord getallen uit meer jaren, dan
  blijft het bereik; is het jaar van een getal niet aan te wijzen, dan blijft de periode van de selectie.

### Geen dubbele landelijke vergelijking als vervolgvraag (#1441)
- Op een waarom-vraag over één instelling stelt de app niet langer "Hoe ontwikkelde … zich landelijk …, vergeleken met
  <instelling>?" voor als het antwoord de instelling al naast landelijk zette (een kolom "Landelijk" in de tabel of
  "naast het landelijke beeld"); de gewone vervolgvragen komen dan vooraan.

### Docs: de docs-site bouwt weer met `--strict`
- `product/over.md` linkte naar de niet-gepubliceerde ontwikkelaarspagina `databronnen.md`; de link gaat nu naar
  de gebruikerspagina "Databronnen begrijpen".
- Nieuwe test `tests/test_docs_site_links.py`: een gepubliceerde pagina linkt niet naar een pagina uit
  `exclude_docs` of naar een bestand dat niet bestaat.

### "ten minste" en "≥" bij een ondergrens in het antwoord zelf (#1438)
- Een totaal met een onderdrukte cel (DUO -1, CBS '.') krijgt het voorbehoud nu bij het getal in de antwoordtekst:
  "ten minste 152.510" in een zin, "≥ 152.510" in een tabelcel. Wie de kernzin of tabel kopieert, houdt het voorbehoud.
  Een exact groepstotaal, een losse broncel en een getal dat al "ten minste", "minstens", "ruim" of "≥" heeft, krijgen
  geen teken. Engelse antwoorden blijven ongewijzigd. De Ondergrens-regel onder het antwoord blijft zoals hij was.

### Wat "een opleiding" is in het mbo-opleidingsaanbod (#1437)
- Na `get_duo_data("mbo_opleidingsaanbod")` staat in het Telling-blok een vaste regel: een opleiding is één
  `ERKENDEOPLEIDINGSCODE` (crebo) met `OPLEIDINGSEENHEID_TYPE` = `MBOKWALIFICATIE`, het niveau komt uit `MBONIVEAU`, en
  een rij is één aangeboden opleiding per locatie en leerweg. `dataset_details` geeft dezelfde regel als `telregels`.
- De regel staat in `data/domeinregels.toml` als nieuwe regelsoort `[[telregel]]`, niet in het CKAN-record dat bij elke
  verversing wordt overschreven. `tests/test_domeinregels.py` toetst hem tegen de catalogus.

### Eval: een modelvergelijking meet alleen het model dat de server gebruikte (#1436)
- `real-questions`, `deep-comparison` en `model-comparison` stoppen vóór de eerste vraag als een model uit `TEST_MODELS`
  niet in het aanbod van de server staat (`/api/settings/config`); de server zou het stil vervangen door zijn
  standaardmodel. De standaard `TEST_MODELS` is nu `azure_ai/claude-sonnet-5-5`.
- Elke beurt vergelijkt het gevraagde model met `manifest.model` uit `message_end`: wijkt het af, dan faalt de beurt
  ("model X niet beschikbaar, Y gebruikt"). Het slagingsverslag noemt per model de gebruikte modellen (`gebruikt`).
- `scripts/betrouwbaarheid.py` weigert een verslag met een afwijkend gebruikt model, en ook een oud verslag zonder
  `gebruikt` (bewuste breuk: draai die eval opnieuw).

### Details van een DUO-dataset worden niet meer afgekapt na het laden van bestanden (#1433)
- `dataset_details` van een DUO-dataset zoals p01hoinges, p02ho1ejrs of p03hoinschr bleef groeien met elk geladen
  bestand (het `kolomprofiel`, ongeveer 1.500 tekens per bestand) en kwam vanaf vier of vijf geladen bestanden
  afgekapt terug, in de chat en via `/mcp`. Past het niet meer, dan valt het kolomprofiel nu weg vóór de
  voorbeeldwaarden en kolomtypes, en `kolomdetail_weggelaten` zegt dat en verwijst naar `get_duo_data` met de index
  van het bestand. Het detailbudget laat ook ruimte voor de MCP-envelop.

### Bronlinks van dashboards en MCP openen de dataset (#1432)
- Het bronblok van een dashboard en `bewijs.verwijzing` in de MCP-server (`dataset_details`, `aantallen_per_jaar`,
  `vergelijk_instellingen`) gaven de ruwe link uit de catalogus: bij DUO het datasetsoverzicht, bij CBS de OData-JSON.
  Ze geven nu dezelfde link als de bronregel in de chat en het rapport: de DUO-datasetpagina
  (`onderwijsdata.duo.nl/datasets/<id>`) en de StatLine-tabelpagina van CBS.

### De pagina Actualiteit van de bronnen volgt de omgeving en spreekt Nederlands (#1431, #1429)
- `/bronnen`, `GET /api/bronactualiteit` en de MCP-resource `onderwijscatalogus://bronactualiteit` tonen de
  Studiekeuzedatabase alleen waar haar sleutel staat, dezelfde regel als de chat en `/api/config` (#1431).
- Die bron heet er nu "Studiekeuzedatabase (LCSK)", zoals in het databronnenvenster, met de volledige titel eronder; de
  afkorting "SKDB" staat niet meer op de pagina (#1431).
- De UWV-teksten uit de catalogus zeggen "momentopname(n)" in plaats van "snapshot(s)", ook de frequentie op de pagina:
  "Historisch — 181 wekelijkse momentopnamen, gestopt mei 2023" (#1429).

### Chat: geen onjuiste instroomdefinitie meer in prompt en DUO-glossary (#1427)
- Het **Definities**-voorbeeld in de systeemprompt noemde instroom "eerstejaars inschrijvingen: studenten die voor het
  eerst staan ingeschreven in een opleiding of instelling". Dat spreekt DUO en CBS tegen: eerstejaars zijn personen
  die voor het eerst in het hoger onderwijs staan ingeschreven. Het voorbeeld houdt alleen de regel over
  gediplomeerden; het model neemt de `definitie` uit het schema over.
- `DUO_COLUMN_GLOSSARY` heeft geen `INSTROOM` meer: geen DUO-bestand heeft die kolom.
- De bronnenpagina noemt bij de categorie Instroom "Eerstejaars (voor het eerst in het hoger onderwijs)".

### Kortere zinnen in vaste teksten (#1426)
- De vaste teksten die elke gebruiker ziet, hebben geen zin meer boven 25 woorden (B1, #1139). Het gaat om de regel
  "Niet gecontroleerd" onder een gecontroleerd antwoord, de voorbehouden en de variantmelding bij de financiën, de
  noten bij de aansluiting op de arbeidsmarkt, de ondertitel van "Gediplomeerden en vacatures per sector" en de uitleg
  in "Mijn gegevens verwijderen". De betekenis is gelijk gebleven.
- De herkomst van de koppeltabel staat nu in de bedrijvende vorm: "Het team stelde de koppeltabel met de hand op,
  zonder taalmodel."
- Een pytest en een vitest tellen de woorden per zin van deze teksten.

### Dashboardteksten in één spelling (#1425, #1428, #1430)
- Sectornamen en koppen gebruiken "en" in plaats van "&" en geen hoofdletter midden in een naam: "Gedrag en
  maatschappij", "Taal en cultuur", "Instroom en demografie", "Gender en diversiteit". De bronregel onder een
  dashboard zegt "DUO, CBS en ROA" (#1430).
- De vergelijking met andere instellingen heet overal hetzelfde: de tabel heet "Instellingen in de vergelijking" en
  de kaartlegenda "Vergelijkingsgroep", in plaats van "concurrenten" (#1428).
- Plaatsnamen op de kaart en in de tabel staan in de gewone spelling: 's-Gravenhage in plaats van 'S-Gravenhage, en
  Velp en Hengelo zonder provinciecode ("Velp Gld"). De inspectieoordelen van het vo spellen 's-Gravenhage ook zo
  (#1425).

### Docs: `MAX_TOOL_ITERATIONS` telt modelrondes, geen tool-aanroepen (#1424)
- README, de configuratiepagina en de toolpagina beschrijven `MAX_TOOL_ITERATIONS` (25) nu gelijk: het maximum aantal
  modelrondes met tools per vraag, herkansing inbegrepen. Eén ronde kan meer tools tegelijk aanroepen.

### Chat: de terugrekencontrole is snel en houdt de chat niet meer stil (#1423)
- De controle die weigert een onderdrukte cel terug te rekenen (totaal min de zichtbare delen) was kwadratisch: vijf
  DUO-jaarbestanden kostten zo'n drie minuten, synchroon in de chat, zodat de liveness-probe de pod herstartte en alle
  open gesprekken wegvielen. Ze rekent nu per tabel en per unieke waarde één keer: vijf jaarbestanden met hun totaal- en
  selectiebestanden (±450.000 rijen) duren een paar seconden, met exact dezelfde uitkomst.
- De antwoordcontrole en het schrappen van zinnen met een ongedekt getal draaien in een thread: pings en `/health`
  blijven antwoorden. Stopt de vraag of haalt ze haar tijdsgrens tijdens de controle, dan eindigt de beurt gewoon en zegt
  het antwoord dat het niet gecontroleerd is.
- Een tweede `run_analysis` of `compute_kpi` op dezelfde tabellen rekent niet opnieuw, ook niet met andere getypte
  getallen in het script; twee controles tegelijk op dezelfde tabellen rekenen één keer.

### CI: geen genegeerde CVE's meer, helm:package op de SDP-component, CI-tools gepind (#1417, #1418, #1419)
- `audit:python` negeert geen filelock-CVE's meer: filelock staat sinds 09-11 op 4.x en `pip-audit` vindt zonder
  uitzonderingen niets. SECURITY.md S12 zegt dat, met datum en commit van de controle (#1417).
- `helm:package` komt uit de SDP-component `helm-package@0.9.16`, net als `helm:lint` en `helm:publish`: dezelfde
  chart-testing-image via de SURF-proxy, gevolgd door Renovate. De verouderde lokale kopie
  `.gitlab/helm-package.yaml` (chart-testing v3.11.0 rechtstreeks van quay.io) is weg (#1418).
- uv, PyYAML en coverage in CI staan op een vaste versie (`UV_VERSIE`, `PYYAML_VERSIE`, `COVERAGE_VERSIE`) die Renovate
  volgt via een customManager in `renovate.json`; uv in CI is dezelfde als in de Dockerfile en gaat in één Renovate-MR
  mee omhoog. `tests/test_ci_pins.py` bewaakt dit (#1419).

### Export en Citeer: grafiek bij naam, md5 per eigen bestand (#1414, #1415)
- De gespreksexport (Markdown en de markdowncel van het notebook) noemt een grafiek bij haar titel met daaronder de
  beschrijving uit de chat, niet meer "Grafiek aangemaakt"; zonder titel alleen de beschrijving (#1414).
- Het manifest legt per DUO-md5 het bestand vast (`bronbestanden`: md5, resource, bestand; `bronhash` blijft). De knop
  Citeer noemt per bronregel alleen de md5 van haar eigen bestand; een ouder manifest met meer md5's zonder bestand
  noemt ze alleen in laag 2 (#1415).

### Rapport: Nederlandse getalnotatie overal, en de datum in Nederlandse tijd (#1413, #1416)
- De toelichting bij een grafiek en de lijsten "beantwoordt" en "beantwoordt niet" krijgen dezelfde getalnotatie als de
  conclusie (11.337, niet 11337); een Engelse tekst houdt de notatie van het model, jaartallen blijven staan (#1413).
- De rapportdatum, `gemaakt_op` in het manifest en de RIO-peildatum ("stand van", "opgehaald op") volgen de kalender
  van Europe/Amsterdam in plaats van UTC: tussen middernacht en 01:00/02:00 stond er de datum van gisteren (#1416).

### Rapport: grafiek en logo in het Word-rapport hebben een alternatieve tekst (#1410)
- In "Download als Word" krijgt elke grafiek de titel van haar visualisatie als alternatieve tekst, zodat een
  schermlezer en de toegankelijkheidscontrole van Word haar kunnen noemen (WCAG 1.1.1).
- Het Npuls-logo in de kop is als decoratief gemarkeerd en heeft de korte beschrijving "Npuls-logo".

### Rapport: grafieken hebben een tekstalternatief en de tekst haalt genoeg contrast (#1409, #1411)
- Een grafiek in het HTML-rapport is voor een schermlezer nu één afbeelding met een beschrijving in gewone taal (soort,
  titel, assen, eerste en laatste waarde per reeks), dezelfde als in de chat. Ook een afgedrukte PDF met tags geeft de
  grafiek die beschrijving, in plaats van losse naamloze figuren.
- In het donkere thema zijn het label "Rapport" in de kop en de koppen "Wat dit rapport wel/niet beantwoordt" lichter,
  en in het lichte thema zijn de verantwoording en de voettekst donkerder: allemaal halen ze nu minstens 4,5:1. De
  afdrukstijl blijft gelijk.

### Configuratiedocs: wachtwoordsessie met SRAM (#1408)
- `docs/configuratie/index.md` zei dat wachtwoordlogin nooit ververst. Dat hangt af van `OIDC_PROVIDER`: met SRAM
  wordt ook een wachtwoordsessie verlengd tot `SESSION_MAX_HOURS`. Alleen zonder `OIDC_PROVIDER` moet een
  wachtwoordgebruiker na `SESSION_TTL_HOURS` opnieuw inloggen.

### Chat: de verwijzing voor ho-uitval bereikt de gebruiker weer (#1406)
- Op een uitvalvraag over hbo of wo ("Wat is de uitval?" met een wo-profiel) verving de chat de verwijzing naar de
  Factsheet Studiesucces van de Vereniging Hogescholen door de algemene weigertekst, zodra het antwoord een jaartal
  noemde ("laatste cohort 2022", "na jaar 1"). Die verwijzing blijft nu staan. Noemt het model er een eigen
  uitvalpercentage of een weigerzin bij, dan komt een vast antwoord uit code met dezelfde verwijzing.

### Chat: de knop "Wijkt af van je eigen cijfer?" verklaart preciezer (#1402, #1403, #1404, #1407)
- Bij eerstejaars in het hoger onderwijs (DUO p02ho1ejrs) en diploma's (p04hogdipl) noemt de knop nu ook wat DUO niet
  meetelt, met dezelfde tekst als de regel "Niet meegeteld": een telling van nieuw in het wo of nieuw bij de instelling
  komt hoger uit (#1402).
- De knop kent de groottes van extranei, personen of inschrijvingen en opleidingsvorm nu ook als het antwoord naast de
  vaste maat een andere datastap had. Code rekent ze dan stil uit: de regel "Andere definities" blijft weg (#1403).
- Een reden die ongeveer meer dan twee keer het hele verschil scheelt, "verklaart" niets meer: "scheelt ongeveer
  1.753; dat is veel meer dan het verschil", en ze telt niet mee in de slotzin. Een bovengrens zoals "ten hoogste 4" bij een
  verschil van 2 blijft verklaren (#1404).
- De regel "Niet meegeteld" noemt de DUO-dataset nu ook als de beurt naast DUO een andere bron heeft, zoals CBS
  (#1407).

### Licenties kloppen en staan erbij (#1399, #1400, #1401)
- Het pakket `onderwijsbronnen` heeft in zijn metadata nu EUPL-1.2, zoals de meegeleverde LICENSE en `CITATION.cff`,
  in plaats van MIT; het wiel levert de licentietekst mee (#1399).
- De build maakt een overzicht van de meegeleverde npm-pakketten met hun licentie en licentietekst. De app toont het op
  `/licenties.md` en de voet van de homepage linkt ernaar (#1400).
- Databronnen noemt per bron de licentie, of zegt dat die onbekend is: ROA (CC BY 4.0), CBS, RIO, het wettelijk
  collegegeld en UNL kregen een regel (#1401).

### Privacy: de contacttekst noemt alleen nog de instelling (#1398)
- De privacytekst in de app, `docs/privacy.md` en `docs/product/privacy.md` zeiden dat het projectteam van CEDA er
  alleen is voor vragen over de demo zelf. Die zin is weg. Met een privacyvraag ga je naar de privacycontactpersoon
  of de functionaris gegevensbescherming (FG) van de instelling.

### Privacy: de instellingen-dialoog en de open punten kloppen weer (#1396, #1397)
- De dialoog Instellingen zegt niet meer dat je instelling alleen in deze browser staat. Ze komt ook op de server bij
  je feedback en in een opgeslagen rapport of dashboard; uitloggen wist alleen de kopie in de browser.
- De privacy-informatie noemt dat de gekozen instelling bij een rapport of dashboard wordt bewaard.
- Onder "Open punten" staat nu ook dat het doel en de grondslag per verwerking en de rechten van de betrokkene nog
  vastgesteld moeten worden door de deelnemende instelling.

### Chat: eigen uitleg voor een tabel over alle onderwijsniveaus (#1394)
- Weigert de chat een tabel over alle onderwijsniveaus zonder sectorselectie (CBS of DUO labelt hem 'Allen', zoals
  85525NED), dan zegt de vaste uitleg nu dat de tabel alle niveaus samen bevat en de chat hem daarom niet laadt, met
  een verwijzing naar een mbo-, hbo- of wo-variant. Eerder kwam de tekst over primair, speciaal en voortgezet
  onderwijs, die voor zo'n tabel niet klopt.
- Het toolresultaat draagt daarvoor `reden: "alle_niveaus"` en een eigen melding voor het model.

### Numerus fixus: `keren_meedoen` uitgelegd (#1392)
- Het voorbehoud van de weergave `numerus_fixus` van `get_studiekeuze` zegt nu wat `keren_meedoen` is: het maximale
  aantal keren dat een kandidaat over de jaren aan de selectie voor een opleiding mag meedoen (landelijk hoogstens 3, de
  instelling kan minder kiezen; bron: Studiekeuze123). Ook `voertaal` en `aanmelden_uiterlijk` staan erin. Een test
  faalt als de rij een nieuw veld krijgt zonder uitleg, en een eval-case toetst de vraag over de Hanzehogeschool.

### Studiekeuzedatabase één keer als bron, met sha256 (#1393)
- Een lege zoekslag in de Studiekeuzedatabase (0 rijen, geen tabel geladen) gaf een tweede bronregel zonder sha256 naast
  die van het gevulde resultaat. Zo'n lege stap geeft nu geen bronregel meer: de Studiekeuzedatabase staat één keer onder
  het antwoord, altijd met de sha256 van de geladen export.

### De Regio-regel onder een ROA-antwoord per laag, en de ROA-docs volgen editie 2026 (#1391, #1395)
- Vraag je naar een hbo/wo-onderdeel in een regio (bijv. gedrag en maatschappij in Groningen), dan zegt de regel
  "**Regio:**" onder het antwoord nu per laag wat landelijk is en wat voor de regio: de schoolverlaters landelijk, de
  prognose per opleidingstype landelijk, de prognose per niveau en subsector voor de regio. Eerder stonden er twee
  zinnen die elkaar tegenspraken over de prognose (#1391).
- De documentatie van `get_roa_benchmark` noemt het SIS-jaar van het geladen bestand (nu SIS 2025) en de parameter
  `onderdeel`; Databronnen noemt editie 2026 en de prognose per regio en per ho-subsector (#1395).

### Chat: vacatures voor heel Nederland (#1390)
- Een vraag naar de openstaande vacatures "in Nederland" of "landelijk" geeft nu het landelijke cijfer van CBS
  (83599NED), per bedrijfstak, met het laatste kwartaal en het gemiddelde van vier kwartalen, in één stap.
- "Nederland" wordt niet meer gelezen als de woonplaats Nederland in Overijssel; de assistent zegt niet meer dat CBS
  geen landelijk totaal heeft.

### Chat: Engelse antwoorden houden hun taal, ook met de Telling en na een formulier (#1389, #1449, #1451)
- Een Engels antwoord met het Nederlandse Telling-blok eronder (de teldefinitie van DUO) krijgt nu "**Starting
  point:**" en "assumption:" in plaats van "**Uitgangspunt:**" en "aanname:". De taal van de regel komt van de tekst
  van het model, zonder de Nederlandse blokken die de app erboven en eronder zet (#1389).
- Na een verduidelijkingsformulier beslist de oorspronkelijke vraag met de gekozen opties de taal van het antwoord,
  voor de taalinstructie aan het model en voor de taalcontrole. "What is the dropout rate?" met de keuzes "Sector:
  mbo" en "Definitie: National vsv (CBS)" kreeg eerder een Nederlands antwoord (#1449).
- De regel "Uitgangspunt:" noemt een sector die de maat kort noemt niet nog een keer voluit als CBS-label: "hbo · wo",
  niet ook "Hoger beroepsonderwijs · Wetenschappelijk onderwijs". Een ander vast CBS-label, zoals een opleidingsfase,
  blijft staan (#1451).

### Chat: weergave van het gesprek (#1381, #1382, #1385)
- De knoppen Kopieer en Citeer staan op desktop in een goot rechts van de antwoordtekst en dekken bij hover of focus
  geen tekst meer af; op touch blijft de bredere goot van 44 px (#1381).
- Een lijngrafiek op een smal scherm (tot 480 px) houdt bij één lijn alleen de waardelabels van het eerste en het
  laatste punt, bij meer lijnen geen: de labels overlapten. De waarden blijven in de tik en in "Toon de waarden";
  CSV-export en rapport zijn ongewijzigd (#1382).
- De getallen van een afgebroken antwoord heten "getal niet gecontroleerd" (niet meer "wordt gecontroleerd", geen
  `aria-busy`), en de melding eronder zegt "Getallen niet getoond: dit antwoord is niet gecontroleerd." vóór
  **Probeer opnieuw** (#1385).

### Toegankelijker gesprek: lade, namen van regio's en statusregels (#1383, #1384, #1386)
- Escape sluit de gesprekkenlade op een telefoon en zet de focus terug op de knop "Gesprekken en suggesties", als die
  in de lade of op de knop stond. De knop wijst met `aria-controls` naar de lade.
- Een verduidelijkingsformulier heet nu "Verduidelijking bij: <vraag>", en een tabel in een antwoord "Tabel: <eerste
  kolomkop>" (een dubbele naam in één antwoord krijgt een volgnummer). Twee formulieren of tabellen in een gesprek
  hebben zo elk een eigen naam in de lijst met regio's van een schermlezer.
- "Genereren gestopt", een afgebroken en een leeg antwoord zijn een statusregel, en de schermlezer leest ze voor: na
  een stop klinkt niet meer alleen de halve tekst alsof het antwoord klaar is.

### Rapport: een landelijk rapport krijgt de instelling niet in de titel (#1380)
- Een rapport over een landelijke vraag ("landelijk", "Nederland", "alle instellingen") kreeg de ingestelde instelling
  achter de titel ("… – Albeda"), alsof het over die instelling ging. Die titel noemt de instelling nu niet meer.
- Hetzelfde geldt als de scope van het rapport ("Wat dit rapport niet beantwoordt") de instelling noemt. Een vraag die
  de instelling niet noemt en niet landelijk is, houdt de instelling achter de titel.

### Het verduidelijkingsformulier biedt alleen opties die de data en het profiel waarmaken (#1352, #1355, #1356)
- De maatvraag bij een kort thema laat datasets over een andere sector dan die van je profiel weg: met een
  universiteit in je profiel geen "MBO Opleidingsaanbod", met een mbo-instelling geen ho-tabellen, tenzij je vraag die
  sector zelf noemt. Een dataset die alleen een landelijk cijfer geeft, zegt dat erbij: "Landelijk, niet per
  instelling." (#1352).
- Een periode-optie noemt niet meer jaren dan de bron heeft: een formulier van het model met "Laatste 10 schooljaren"
  bij data van vijf schooljaren wordt afgekeurd, en "Laatste 5 jaar als trend" in de vaste formulieren wordt bewaakt
  tegen de bronnen (#1352).
- Bij instroom kies je eerst wat er geteld wordt, "Eerstejaars ho (bachelor)" of "Ook masters", en apart of je het
  landelijk of per instelling wilt. Elke optie zegt vooraf of ze per instelling kan; na "Ook masters" komt er geen
  vraag "Alleen master" meer. Met een mbo-instelling in je profiel is "Alle nieuwe mbo-studenten, per instelling
  (DUO)" aanbevolen. "Instroom hbo 2024" krijgt nu dezelfde vraag, of je profiel nu een universiteit of een
  mbo-instelling is (#1355).
- "Hoeveel medewerkers?" bij een universiteit vraagt of het personeel met of zonder het HOOP-gebied Gezondheid telt
  ("Met Gezondheid" is aanbevolen, zoals het kopcijfer van UNL). Bovenaan het antwoord staat welke variant het is, en
  bij een totaal zonder Gezondheid ook hoeveel de variant met Gezondheid scheelt (#1356).

### Geen maatkaart meer naast de vragen van een telprofiel (#1378)
- "Studiesucces" gaf in het formulier een maatkaart met catalogusrecords (zoals een CBS-tabel zonder rendement) naast
  de vragen van het profiel diploma's en rendement, die elkaar tegenspraken. Herkent een telprofiel de vraag, dan
  staan nu alleen de plaatsvraag en de vragen van dat profiel in het formulier. Een kort thema zonder profiel, zoals
  "studentenwelzijn", houdt de maatkaart.

### Harbor-onderhoud faalt niet meer op een onleesbaar quotum (#1377)
- `python scripts/harbor_onderhoud.py status` stopte met `KeyError: 'quota'` als de robot het projectquotum niet mag
  lezen, waardoor de CI-job `harbor:onderhoud` rood werd na een goede dry-run. Nu meldt `status` "quotum niet leesbaar
  voor deze robot" en drukt het de omgevingen, het plan en de immutability-controle gewoon af; een onleesbaar quotum
  alleen geeft exit 0. `opruimen --uitvoeren` meldt het na het verwijderen in plaats van te crashen.

### Harbor-onderhoud: juiste SHA-256 voor harbor-cli (#1375)
- Job `harbor:onderhoud` faalde bij `sha256sum -c`: `HARBOR_CLI_SHA256` hoorde niet bij
  `harbor-cli_0.0.27_linux_amd64.tar.gz`. De pin is nu de waarde uit `checksums.txt` van release v0.0.27, met een
  bronregel erboven. Een test controleert dat die bronregel het archief van `HARBOR_CLI_VERSIE` noemt, en Agents.md
  beschrijft hoe je de pin controleert en dat versie en pin samen veranderen.

### Snippets van eigen berekeningen en CBS-tabellen draaien buiten de app (#1372, #1373, #1374)
- De code bij een eigen berekening die een tweede tabel leest (`store_get`), of die geen `data_key` heeft, faalde buiten
  de app met een `NameError`. De snippet laadt nu elke tabel die het script leest, met zijn eigen laadstap; een tabel
  zonder bekende laadstap stopt het script met een melding die de key noemt. Dat geldt ook voor een KPI, grafiek of
  selectie op de uitkomst van zo'n berekening (#1372).
- CBS-snippets voegen `<dimensie>_label` en `Periodestatus` toe, zoals de app: een filter of berekening op
  `Geslacht_label` of `Periodestatus` draait nu ook buiten de app. App en snippet gebruiken dezelfde nieuwe functie
  `onderwijsbronnen.cbs.met_labels` (#1373).
- De code bij een eigen berekening print zijn uitkomst (`print(result)`), zoals de code van een selectie of KPI (#1374).

### `/.well-known/…` geeft een JSON-404 in plaats van de app (#1371)
- `/.well-known` (en alles eronder, zoals `/.well-known/oauth-protected-resource` en
  `/.well-known/openid-configuration`) gaf met een gebouwde frontend `index.html` met 200. Een MCP-client die daar
  OAuth-metadata zoekt, kreeg HTML en een parse-fout. Het pad staat nu in `GERESERVEERDE_PADEN` en geeft 404
  `{"detail": "Niet gevonden"}`, voor elke methode. De app heeft geen OAuth-metadata; een echte route op zo'n pad wint.

### Privacytekst: het model staat onder het antwoord, niet onder het invoerveld (#1370)
- De privacy-informatie, `docs/privacy.md` en de productdocs zeiden dat onder het invoerveld staat welke dienst en
  welk model je gebruikt. Dat klopt alleen met "Geavanceerd" aan. De tekst noemt nu de regel "Antwoord van ..."
  onder elk antwoord van het model, en dat de dienst op de omgevingen van SURF Microsoft Azure AI Foundry is.

### Chat: Uitgangspunt noemt de juiste populatie, uitval wint van instroom, Engelse antwoorden krijgen de regel (#1368, #1369, #1376)
- Het ho-rendement in de Uitgangspunt-regel noemt niet meer "bachelorstarters", maar de populatie van de CBS-cohorttabel
  die het antwoord laadde: 83286NED starters in het hbo (ook associate degree), 83285NED starters in het wo, 83282NED
  hbo en wo samen. Laadde de beurt geen cohorttabel (alleen DUO of de Studiekeuzedatabase), dan zegt de regel niets
  over een ho-rendement. De rendementsopties in het formulier volgen de sector in de vraag (#1368).
- "Hoeveel studenten studeerden af" krijgt het formulier van diploma's, niet dat van studenten. "Valt uit", "vallen
  uit" en "stopt" kiezen het profiel uitval, ook met "eerstejaars" of "studiesucces" in de vraag; uitval staat nu voor
  instroom (#1369).
- Een Engels antwoord opent met de vaste regel "**Starting point:**", en een aanname van het model ("**Assumption:**")
  staat daarin als "assumption:", zoals "**Aanname:**" in een Nederlands antwoord. De historie naar het model en de
  exports herkennen de Engelse kop ook (#1376).

### Een leeg recent cohort heet nog niet gepubliceerd, niet onderdrukt (#1367)
- In de cohorttabellen van CBS (zoals de hbo- en wo-cohorten 83282NED, 83285NED en 83286NED) is een recent startjaar
  op een later peilmoment leeg, omdat startjaar plus peilmoment na de laatste publicatie valt. De app noemde die cellen
  "onderdrukt" ("Samen 18 onderdrukte cellen") en maakte een totaal erover een ondergrens. Nu zegt de selectie
  "Startjaar 2020, 2022: nog niet gepubliceerd door CBS", ook bij een lege groep in een som, en is er geen ondergrens.
- Een lege cel midden in de reeks, of een reeks zonder één cijfer, blijft onderdrukt: bij twijfel blijft de ondergrens.

### "Andere definities" alleen onder het get_maat-totaal (#1366)
- De regel "**Andere definities:** … telt dit antwoord N" staat alleen nog onder een antwoord dat op de vaste maat rust,
  onder dezelfde voorwaarde als het label "Vaste maat". Zet het model naast `get_maat` een andere datastap, zoals
  `query_data` met alleen de masters, dan valt de regel weg: N was dan het totaal van bachelor en master, niet het
  getal van het antwoord. De regel "Ter controle" en de zin bij een vergelijkingsgroep blijven zoals ze waren.

### Geen berichtlimiet voor `demo` op test
- Het gedeelde account `demo` heeft op de testomgeving geen berichtlimiet op de chat meer (30 vragen per tien minuten),
  omdat live audits daar meer vragen stellen en zo werden tegengehouden. Elk ander account houdt de limiet; het
  gebruik van `demo` telt nog wel mee en de login-limiet blijft. Een nieuwe instelling `CHAT_RATE_LIMIT_VRIJGESTELD`
  noemt de vrijgestelde accounts; playground en productie zetten haar niet (#1365).

### Dashboards: astitel op twee regels en een eigen naam per waardentabel (#1362, #1363)
- De astitel "% verandering ten opzichte van het startjaar" van de drie indexgrafieken op Mijn instelling staat op
  twee regels en wordt niet meer aan beide kanten afgekapt. De tabel en de beschrijving lezen hem als één zin.
- Elke waardentabel onder een grafiek (dashboards, kaart, chat) heet voor een schermlezer "Waarden: <titel van de
  grafiek>", zonder titel "Waarden", in plaats van "Tabel": met alle tabellen open zijn de regio's nu uniek. Een
  tabel in een antwoord heet nog steeds "Tabel".

### Focus terug op de menuknop na een dialoog uit het menu (#1361)
- Op een telefoon openen "Instellingen" en "Gebaseerd op open onderwijsdata" een dialoog vanuit het menu. Na het
  sluiten (Escape, Sluiten of Opslaan) stond de focus op de pagina zelf, zodat een toetsenbord- of
  schermlezergebruiker opnieuw bovenaan moest beginnen. Nu keert de focus terug naar de knop "Menu" (WCAG 2.4.3).

### Instellingen: de instellingskiezer werkt met toetsenbord en schermlezer (#1358, #1359, #1360)
- Het zoekveld voor je onderwijsinstelling is een combobox: een schermlezer hoort of de lijst open is en welke
  instelling met de pijltjestoetsen gemarkeerd staat. Een instelling kiezen kan ook met alleen een klik, zoals
  schermlezers en spraakbediening die sturen.
- Escape sluit eerst alleen de open lijst; je getypte tekst en de focus in het veld blijven staan. Een tweede Escape
  sluit Instellingen.
- Een exacte treffer op naam of afkorting staat bovenaan de lijst, daarna namen die met je zoekterm beginnen. "HAN"
  geeft eerst de Hogeschool van Arnhem en Nijmegen, "Universiteit Utrecht" eerst de Universiteit Utrecht.
- Het label "mbo" in de lijst heeft nu genoeg contrast (5,3:1).

### Harbor-onderhoud kan als dry-run draaien (#1357)
- Job `harbor:onderhoud` kent `HARBOR_DRYRUN=1` (schema- of pipelinevariabele): dan draait alleen `opruimen` zonder
  `--uitvoeren` en daarna `status`, en wordt er niets verwijderd. `scripts/harbor_onderhoud.py` dwingt de dry-run
  zelf ook af, ook met `--uitvoeren`. De eerste run na het aanzetten van het nachtelijke schema hoort een dry-run te zijn.
- Agents.md noemde twee robots die niet bestaan. De tekst verwijst nu naar
  `HARBOR_ROBOT_USER`/`HARBOR_ROBOT_PASSWORD` (de robot `+server`) en heeft een tabel met de benodigde Harbor-rechten.

### Chat: een leeg afgebroken antwoord blijft staan, met "Probeer opnieuw" (#1354)
- Viel de verbinding weg voordat een antwoord iets liet zien, bijvoorbeeld bij een herhaalde vraag om een
  visualisatie, dan stond er live wel "Verbinding verbroken — antwoord onvolledig", maar na herladen of heropenen was
  het antwoord weg, met de knop "Probeer opnieuw". Nu komt zo'n leeg afgebroken antwoord terug met de regel en de knop,
  die de vraag ervoor opnieuw stuurt. Ook een afgerond antwoord zonder tekst blijft staan, met "Geen antwoord
  ontvangen — stuur je vraag opnieuw".
- Aan de serverkant sluit een beurt zonder tekst, grafiek of formulier altijd af met een Nederlandse melding, ook bij
  een tweede gelijke grafiekvraag waarop het model leeg of zonder grafiek antwoordt; de regel eronder zegt dan dat de
  grafiek ontbreekt. Een beurt die de gebruiker zelf stopte, houdt haar eigen regel.

### Vervolgvragen en vervolgformulieren houden de afbakening van het antwoord (#1351, #1353)
- De vervolgknoppen onder een antwoord met data blijven binnen de afbakening ervan: geen vraag over ander onderwijs
  (een wo-master onder een hbo-antwoord), een andere termijn ("binnen 4 jaar" onder "Rendement na 5 jaar", behalve als
  vergelijking) of een andere fase. Een herkomst als "vanuit het mbo" telt als vooropleiding. Bij een antwoord over één
  instelling geen knop "per instelling" of naar de provincie van haar vestigingen.
- Op een waarom-vraag is een van de knoppen een verklarende stap uit code: bij één instelling het landelijke verloop in
  haar onderwijs, landelijk een uitsplitsing naar vooropleiding of per studierichting.
- Een vervolgvraag in hetzelfde gesprek vraagt het onderwijs, de instelling, de schooljaren en de keuzes van het vorige
  antwoord niet opnieuw; noemt de vraag zelf iets anders, dan geldt dat. Een nieuw gesprek begint zonder.
- De mbo-instroom kent naast de twee tellingen uit het vmbo de hele instroom: alle nieuwe mbo-studenten met elke
  vooropleiding (DUO per instelling, landelijk op te tellen).
- Vraagt iemand naar vestigingen en telt het antwoord per instelling, dan zegt de Uitgangspunt-regel "per instelling,
  niet per vestiging", met "(plaats van de hoofdvestiging)" als de telling de plaats van de instelling gebruikt.

### Vervolgvragen laten de instelling van het antwoord niet meer stil los (#1351)
- Bij een antwoord over één instelling noemt elke vervolgknop die instelling, of zegt hij zelf dat hij verbreedt
  ("landelijk", "alle instellingen", "in Nederland"). Een knop zonder een van beide krijgt de instelling erin ("Wat is
  de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?"); noemt hij een andere instelling, dan valt hij af.
- De LLM-eval kent een assertie op de vervolgknoppen (`expected.vervolgvragen`), met een case voor profiel Albeda.

### Na "verwijder al mijn gegevens" blijft een pseudoniem staan, geen kale hash (#1350)
- De rij in `revoked_users` die na het verwijderen alle sessies van het account intrekt, staat nu onder een pseudoniem
  van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`), net als in `tokengebruik`. Een kale
  SHA-256 van een e-mailadres was met één gok terug te rekenen.
- Een rij in de oude vorm blijft gelden tot hij verloopt (hoogstens een dag): sessies die al waren ingetrokken, blijven
  ingetrokken.
- De privacypagina, `docs/privacy.md`, `SECURITY.md`, het incidentdraaiboek en de uitleg bij `CHAT_SECRET` noemen het
  pseudoniem in plaats van een hash of controlecode.

### De logregel per chatverbinding noemt geen client-adres en geen query meer (#1349)
- Uvicorn schreef per WebSocket-verbinding een regel met het client-adres en het pad met de query
  (`198.51.100.41:0 - "WebSocket /api/chat?..." [accepted]`). Achter een vertrouwde proxy (`FORWARDED_ALLOW_IPS`)
  is dat het adres van de bezoeker. Een logfilter in `logging_config.py` maakt er `- - "WebSocket /api/chat"
  [accepted]` (of `403`) van; de regel zelf blijft, net als de start-, stop- en foutregels.

### Lokaal weigert de app een vreemde Host-header (#1348)
- Met `APP_ENV=local` (geen login) krijgt elk HTTP-verzoek en elke WebSocket-upgrade met een `Host` buiten
  `localhost`, IP-adressen en de hosts van `SERVER_URL` en `CORS_ORIGINS` een HTTP 400, voordat er code van de app
  draait. Zo kan een pagina via DNS-rebinding de lokale app niet meer lezen of de API-sleutel van de ontwikkelaar
  gebruiken, ook niet via `/mcp`.
- `make dev`, de Vite-devserver, `localhost`, `127.0.0.1`, `[::1]` en het IP van een devcontainer werken zoals eerder.
  Andere omgevingen veranderen niet.

### /mcp noemt bij drukte dezelfde wachttijd als Retry-After (#1346, #1347)
- De 503 van `/mcp` bij een volle gelijktijdigheidsgrens zegt nu "Probeer het over 5 seconden opnieuw.", gelijk aan de
  kop `Retry-After`; eerder stond er "een minuut". De chat en de dashboards houden hun eigen melding.
- De waarschuwing bij een lege `MCP_API_KEYS` met `APP_URL` verwijst naar `docs/configuratie/index.md` in plaats van een
  verwijderde pagina; een test bewaakt dat de docs-paden in de code bestaan.

### Geen diplomanoot meer bij tellingen van ingeschrevenen en eerstejaars (#1345)
- De noot "som van diploma's" en "(som van …)" in de grafiektitel horen alleen bij een som over de diplomasoort
  (`Diplomasoort` van CBS, `SOORT_DIPLOMA` van DUO). Een som over het type hoger onderwijs (bachelor, master,
  associate degree) van ingeschrevenen, eerstejaars of inschrijvingen telt personen en krijgt die noot niet meer.

### Dashboards: een vast dashboard volgt je gekozen instelling (#1344)
- Open je zonder gekozen instelling een vast dashboard uit de galerij, dan blijft de melding staan dat het een
  voorbeeld is, ook na herladen. De voorbeeldinstelling komt niet meer in de link.
- Kies je in Instellingen een andere instelling terwijl een dashboard open is, dan toont het dashboard die
  instelling. Een gedeelde link met een instelling blijft gelden zolang je je keuze niet wijzigt.

### Mijn instelling: het bronblok noemt de DUO-bestanden, de geslachtskaart de onbekenden (#1340, #1341)
- Het bronblok van Mijn instelling (ho) noemt onder p01hoinges, p02ho1ejrs en p04hogdipl de titel van elk DUO-bestand
  waaruit de getallen komen (`bestandskeuze`), elke titel één keer. Wisselt het bestand binnen een reeks, dan per jaar:
  "2021: <titel>; 2022–2025: <titel>". Mbo en de andere dashboards noemen, als voorheen, alleen de dataset.
- De kaart Geslachtsverhouding noemt het aantal studenten met geslacht onbekend en dat het percentage over vrouwen en
  mannen gaat (RUG 2025/26: 172). Tellen vrouw, man en onbekend samen anders dan de ingeschrevenen van dat jaar (RUG 9,
  Avans 2), dan zegt een noot dat de verdeling uit het geslacht-bestand van DUO komt en hoeveel het afwijkt. Zonder
  onbekenden en zonder verschil staat er niets extra.

### Mijn instelling: het totaal telt elke instelling, de legenda werkt met het toetsenbord (#1339, #1364)
- "Regiototaal" en "Landelijk totaal" tellen nu elke instelling van hetzelfde type in de regio of het land, ook de
  kleine instellingen onder de omvangsdrempel van de vergelijking. Het landelijk totaal van Mijn instelling is zo
  hetzelfde getal als op het Landelijk dashboard; eerder ontbraken daar de instellingen onder de drempel.
- De tegel noemt het aantal andere instellingen in dat totaal, niet het aantal in de vergelijking, en zegt "ten
  minste" als een van die instellingen een onderdrukte cel heeft.
- "Marktaandeel over tijd" deelt door dat totaal; het aandeel wordt daardoor iets kleiner. Gemiddelde, peers, ranking
  en het label van de vergelijkingsgroep blijven zoals ze waren.
- De legenda van elke dashboardgrafiek is een rij knoppen boven de grafiek: met Tab en Enter of spatie zet je een reeks
  aan of uit, en een schermlezer hoort of de reeks zichtbaar is. Eerder kon dat alleen met de muis, op de grafiek zelf.

### Arbeidsmarktmatch: beide aandelen over dezelfde sectoren (#1338)
- Het diploma-aandeel en het vacature-aandeel delen nu door dezelfde sectoren: die van de instelling met
  vacaturegegevens per bedrijfstak. Een sector zonder koppeling (Entree) of zonder CBS-cijfer telde eerder wel mee in
  de diploma-noemer en niet in de vacature-noemer; dat schoof elke andere sector richting schaarste. Bij gelijke
  verdelingen is de verhouding nu 1,00 en het label evenwicht. Een sector onder de minimumgrens telt in beide noemers
  mee. De noot onder de aansluiting zegt welke sectoren meetellen.

### Arbeidsmarktmatch: onderdrukte diplomacellen als ondergrens (#1342)
- DUO publiceert aantallen van 1 tot en met 4 niet; zo'n diplomacel telde stil als 0 in het aanbod per sector. De
  payload geeft nu per sector het aantal lege cellen in de diplomajaren (`onderdrukt.gediplomeerden_per_sector`), en
  de grafiek "Gediplomeerden en vacatures per sector" zegt bij die sectoren "ten minste" in de tooltip en de
  waardentabel, met een noot eronder.

### Arbeidsmarktmatch: geen label dat van onderdrukte diplomacellen afhangt (#1343)
- Het label per sector wordt ook berekend met elke onderdrukte diplomacel als 1 (voor alle sectoren tegelijk, ook in
  de noemer). Kantelt het label daardoor, dan krijgt de sector geen label en geen verhouding; `match_weggelaten` en
  het dashboard noemen de reden: "label hangt af van onderdrukte diplomacellen: DUO publiceert aantallen van 1 tot en
  met 4 niet". Een sector met in beide berekeningen hetzelfde label houdt label en verhouding. De uitleg onder de
  aansluiting noemt de toets.

### Instroom binnen het vo zonder voorzetsel opent de vo-context niet meer (#1337)
- "instroom vmbo per gemeente" en "instroom leerlingen vwo 2024" openden de vo-context (vo-tabellen met het label
  "vo-context voor vervolgonderwijs"), terwijl "instroom in het vmbo" dicht bleef. Instroom direct gevolgd door een
  vo-soort, eventueel met "leerling(en)" ertussen, telt nu ook als instroom binnen het vo en blijft dicht.
- Instroom uit het vo opent de vo-context zoals voorheen: "instroom vanuit het vwo", "instroom uit havo en vwo",
  "instroom havo-leerlingen", "Hoeveel instroom van havisten verwachten we de komende jaren?".

### Diploma's na 3 jaar per eerstejaars van een mbo-instelling in de chat (#1336)
- "Wat is het rendement van Curio?" krijgt nu per cohort de verhouding van het dashboard Mijn instelling: de diploma's
  van de instelling drie jaar later gedeeld door haar eerstejaars, naast het regiogemiddelde, met de definitie en wat
  niet meetelt. De nieuwe tool `get_rendement_mbo` vraagt dezelfde lader als het dashboard en rekent zelf niets.
- Het antwoord zegt dat het een ruwe verhouding is en geen cohortrendement, en dat teller en noemer ondergrenzen zijn
  (DUO laat cellen met 1 tot en met 4 studenten leeg). Het diplomaresultaat van de indicatoren per instelling blijft een
  aparte maat; de chat zet ze niet naast elkaar.
- Onder het antwoord staat de bron: DUO, instromende en gediplomeerde mbo-studenten, met de versie van elk bestand.
- Een hbo- of wo-instelling krijgt geen getal, alleen de reden; ligt DUO eruit, dan zegt de chat dat, zonder getal.

### Het e2e-harnas beantwoordt het verduidelijkingsformulier (#1335)
- `tests/e2e/gesprek.js` las nog het oude verduidelijkingsevent (`opties`, antwoord via `clarification_choice`), waardoor elke
  e2e-eval die door een formulier moest meteen eindigde. Bij een `clarification`-event met `vragen` stuurt het harnas nu
  één `clarification_form`-frame met per zichtbare vraag de aanbevolen optie (een vraag met `alleen_bij` die niet vervuld
  is, krijgt geen antwoord) en loopt de beurt door tot `message_end`.
- `vraag(tekst, timeoutMs, { formulier: { <sleutel>: <label> } })` (ook via `losseVraag`) overschrijft de aanbeveling voor
  die vraag; het resultaat heeft `formulieren: [{ id, vragen }]` met alle formulieren van de beurt.
- Een lege of ongeldige `vragen`-lijst eindigt de beurt met een regel in het log; het oude formaat blijft werken.

### Chat: een rendementsvraag vraagt de termijn, en "slagen" of "studiesucces" is rendement (#1333, #1334)
- Op "Wat is het rendement van onze instelling?" vraagt het formulier uit code nu de termijn: na 4, 5 of 7 jaar, met 5
  jaar aanbevolen. Het ho-rendement is landelijk, hbo en wo samen, voor bachelorstarters; dat staat bij elke optie.
  Eerder legde code sector, definitie en termijn stil vast en bleef alleen de periode over (#1333).
- Bij het mbo is het diplomaresultaat de aanbevolen optie; het is geen rendement van starters. Zonder sector in de
  vraag of het profiel vraagt het formulier eerst de sector (hbo en wo, of mbo) (#1333).
- "Na 5 jaar" in de vraag legt de termijn vast en telt niet meer als periode: het jaar wordt nog gevraagd (#1333).
- Na de keuze noemt de Uitgangspunt-regel wat het cijfer is: bij het ho "landelijk, bachelorstarters", bij het mbo dat
  het diplomaresultaat geen rendement van starters is (#1333).
- De regel in de systeemprompt over sector en definitie noemt alleen definities die de app kan laden, niet meer de
  doorstroom naar jaar 2, en geldt als vangnet voor een vraag zonder formulier van de app. "Niveau" heet daar nu
  "sector" (hbo, wo of mbo); het mbo-niveau (2, 3 of 4) houdt zijn naam (#1333).
- "Hoeveel studenten slagen bij ons?", "Wat is het studiesucces van onze instelling?" en "Hoeveel studenten halen hun
  diploma?" krijgen nu het formulier van diploma's en rendement. "Hoeveel diploma's werden uitgereikt?" blijft een
  aantal (#1334).

### Evaluatie: een beurt die op het formulier eindigt, telt mee (#1332)
- De live evaluatie telt een formulier (het `clarification`-event met vragen) nu als aanroep van `formulier_voorleggen`,
  zodat een eval met `must_call` op die tool het formulier van het model ziet. De zoeklimiet en het aantal tools
  veranderen er niet door.
- Verwacht een eval het formulier (`expected.formulier` of `must_call` op `formulier_voorleggen`), dan faalt een beurt
  die op het formulier eindigt niet meer op "geldig einde" en "tekst". Bij andere evals en bij een afgebroken einde
  blijven die poorten streng.
- Het harnas maakt het antwoord op een formulier in één functie (`antwoordFrame`), die zonder app wordt getoetst; het
  oude formaat blijft werken.

### Een eval voor een vage maatvraag: "Wat is het rendement van onze instelling?" (#1331)
- Nieuwe eval `scope-rendement-formulier`: bij een vraag naar rendement zonder onderwijsniveau, definitie, termijn of
  periode moet het formulier de termijn vragen en mag het bij geen vraag "Aantal" aanbevelen.
- Nieuw veld `expected.formulier` (`sleutels`, `niet_aanbevolen`) in `tests/e2e/evaluations.json`: het toetst de vragen
  van het formulier zelf, uit code of van het model. Een formulier uit code is geen toolaanroep, dus `must_call` met
  `formulier_voorleggen` zag het niet. Zonder formulier, of met een ongeldige assertie, faalt de case.
- Geen kritieke eval: de kritieke set blijft gelijk.

### Chat: aannames over niveau, maat of definitie staan in het Uitgangspunt (#1330)
- Kiest de assistent zelf een niveau, maat of definitie die je niet noemde, zoals "bachelor" of "rendement = diploma
  binnen nominaal+1", dan staat die aanname in de regel "Uitgangspunt:" bovenaan het antwoord, gemarkeerd als
  "aanname:", en niet meer alleen in tekst eronder.
- Filtert de selectie op één onderwijsniveau uit de DUO-data (bachelor, master, mbo-niveau), dan noemt de regel dat
  niveau, zoals sector en vorm. Noem je het niveau zelf in je vraag, dan staat het er niet als aanname bij.
- Een definitie of maat komt alleen in de regel als de assistent haar als aanname opschrijft; schrijft hij dat niet,
  dan noemt de regel alleen wat de data vastlegt.

### Chat: het formulier vraagt het onderwijsniveau en de definitie bij rendement en vergelijkbare maten (#1327, #1329)
- Bij een maat die over meerdere onderwijsniveaus loopt (rendement, uitval, instroom, doorstroom), zoals "wat is het
  rendement van onze instelling?", vraagt het model nu het onderwijsniveau in het formulier, in plaats van zelf
  bachelor te kiezen. Noemde de gebruiker het niveau al, of legt het profiel het vast, dan vraagt het niets (#1327).
- Heeft de maat meerdere gangbare definities (rendement: diplomarendement of doorstroom naar jaar 2; per instelling
  of per opleiding), dan vraagt het model de definitie in hetzelfde formulier als het niveau, nooit in een tweede
  formulier. Zijn er meer dan vier open punten, dan gaat het niveau voor de definitie en staat de rest als aanname
  onder het Uitgangspunt (#1329).

### Verwijzing naar de Prompt Library aan op test en playground (#1324, #1325)
- Test en playground zetten `PROMPT_LIBRARY_BASE_URL` (`https://prompt-library.test.sdp.surf.nl` en
  `https://prompt-library.playground.sdp.surf.nl`): daar staan de link naar de sjablonen in de lege chat en het blok
  "Meer van Npuls" in de voettekst nu aan. De andere omgevingen laten de instelling leeg, zoals het chart. Playground
  krijgt de instelling pas met de promotie van een release die haar kent.

### Verwijzing naar de Prompt Library in de lege chat en de voettekst (#1324, #1325)
- Nieuwe instelling `PROMPT_LIBRARY_BASE_URL` (standaard leeg): het adres van de Prompt Library, alleen
  `https://<host>`. Een andere waarde (`http://`, een pad, query, fragment of inloggegevens) laat de app niet starten,
  met een Nederlandse melding. `GET /api/config` geeft het adres door als `prompt_library_base_url`.
- Met een adres staat in de lege chat onder de startvragen "Weet je niet welke vraag je moet stellen? Bekijk de
  sjablonen in de Prompt Library." met een link naar de sjablonen van deze app (`?tag=tag%3AEDUdata`). Op desktop in de
  zijbalk, op een telefoon in het welkomstblok, nooit twee keer; zodra er berichten zijn, is de regel weg (#1324).
- Met een adres heeft de voettekst van de startpagina een blok "Meer van Npuls" met de link "Prompt Library: prompts
  voor het onderwijs" (#1325). Beide links openen in een nieuw tabblad en zeggen dat tegen de schermlezer; de app
  roept de library zelf nooit aan. Zonder adres verandert er niets.

### Docs en privacytekst: bekende afwijkingen, beurt-einde, privacystatus (#1323)
- Nieuwe pagina "Bekende afwijkingen" met zes bewuste keuzes en verklaarde verschillen, met een link vanaf Dashboards.
- `docs/tools.md` bevat alleen nog technische naslag; de uitleg per tool staat in "Wat de assistent opzoekt en uitrekent".
- De demovideo op de startpagina heeft een `title` en een tekstalternatief.
- `docs/api.md`: de beurt eindigt bij `plan` zonder `message_end`, met een tabel van de events die een beurt afsluiten.
- Privacy: de open belofte "volgt" is vervangen door een gedateerde statusregel (2 december 2026), in de docs en in de app.
- De pagina "Betrouwbaarheid per release" staat niet meer in links; wat nodig is om haar terug te zetten staat in Kwaliteit & veiligheid.

### Wat de chat belooft, werkt ook: CSV bij een controle, eigen cijfer na heropenen, grote tekst, formulier (#1321)
- CSV bij een controlestap (#1275): de tabel van een andere definitie onder het antwoord (zoals CBS 85354NED zonder
  extranei) gaf bij "Download data als CSV" meteen een 404. Code legt er nu een recept van jou voor vast, als controle
  gemarkeerd: de CSV werkt meteen, na heropenen en na een herstart, met dezelfde kop als elke CSV. Het is geen data van
  het gesprek (een rapport rust er niet op), en een ander account krijgt op dezelfde key nog steeds een 404.
- Eigen cijfer na heropenen (#1276): "Wijkt af van je eigen cijfer?" gaf na heropenen, herverbinden of een herstart na
  invoer een foutmelding. De server bewaart het hoofdgetal nu bij het bewijs van het antwoord en zet het bij heropenen
  terug, dus je krijgt dezelfde verschilverklaring als in het levende gesprek. Bij een antwoord van vóór deze versie
  staat de knop uit, met de reden en "Vraag opnieuw stellen". Je eigen getal komt niet in het log en niet in dat bewijs.
- Grote tekst op een telefoon (#1296): met de tekst op 200% op 390 px scrolde de chat horizontaal, omdat de naam in de
  balk de knoppen rechts uit beeld duwde. De naam krimpt of verdwijnt dan uit beeld (het logo blijft, de schermlezer
  noemt hem); het invoerveld en de verstuurknop groeien mee met de tekst. Bij gewone tekst verandert er niets.
- Verduidelijkingsformulier (#1312): onder het formulier staat geen "Anders formuleren" meer; per vraag is er al
  "Anders" met een tekstveld. De laatste tabstop is "Antwoorden bevestigen" (bij Wijzig "Annuleren"), ingeklapt
  "Wijzig". Onder de oude verduidelijkingskaart blijft "Anders formuleren" zoals het was.

### Voorbehouden in de eerste zin, uit code, en juistere herhaal- en ondergrensmeldingen (#1320)
- ROA (#1298): een antwoord op een hbo- of wo-vraag opent met "De ROA-cijfers gelden voor bacheloropleidingen, hbo en
  wo samen: ROA heeft geen afzonderlijk hbo-cijfer.", tenzij de eerste zin dat al zegt.
- UWV, actuele vraag (#1299): "UWV" alleen maakt een vacaturevraag geen archiefvraag meer; zo'n vraag krijgt het
  formulier met de actuele CBS-definities. Geeft het antwoord toch alleen het archief van mei 2023, dan opent het met
  een vaste zin: geen actuele UWV-stand, de CBS-stand als niet-gelijk alternatief, en de vraag welke je bedoelt.
- UWV, eigen weging (#1293): het sectorgetal heet in de eerste zin een berekening van de app, met de peildatum; de
  bronregel noemt de toeschrijving, en de antwoordcontrole markeert "volgens UWV" vóór dat getal.
- Correlatie en sommen (#1300): een correlatie op minder dan 30 punten opent met "In deze selectie is de lineaire
  samenhang zwak (r = …; n = …)" (of matig of sterk) en zegt niet meer "geen samenhang". Een grafiek die
  diplomasoorten optelt (bachelor, master, vervolg), zegt "som van …" in de titel.
- Herhaal deze analyse (#1290): een CBS-tabel uit `get_vacatures` of `get_ontstane_vacatures` wordt herhaald, met de
  stand van toen en nu; nooit meer "geen CBS-tabel" of "DUO en RIO volgen later" bij zo'n antwoord. Een andere bron
  (UWV, ROA) heet in de melding bij naam.
- Ondergrens (#1279): het antwoord van een vaste maat noemt een ondergrens alleen als er in de selectie een onderdrukte
  cel valt, niet op grond van het hele DUO-bestand. Zonder zo'n cel zeggen het antwoord (Telling), de CSV en de CSV bij
  een grafiek expliciet "geen ondergrens (0 onderdrukte cellen in de selectie)"; anders het aantal.

### De oude losse verduidelijkingsvraag van het model is weg; het model vraagt alleen nog met het formulier (#1319)
- Het model had naast het formulier (`formulier_voorleggen`) nog een oudere tool voor één losse keuzevraag. Die is weg:
  een verduidelijking van het model komt nu altijd als formulier, en de meldingen bij meer studies of instellingen en bij
  zwakke zoektreffers verwijzen het model ook naar het formulier.
- Een opgeslagen gesprek met een kaart van die oude vraag opent en toont zoals voorheen.

### Het model stelt zijn scopevragen nu in één formulier (#1318)
- Is je vraag niet duidelijk genoeg en stelt de app zelf geen vragen, dan legt het model je zijn vragen voor in één
  formulier met hoogstens vier keuzevragen, in plaats van één losse vraag per keer. Dat geldt ook voor de keuze tussen
  meer studies of instellingen, de bedoelde maat bij een vaag thema en de keuze tussen bronnen.
- Per vraag staat er één aanbevolen keuze en altijd een vrij antwoord bij "Anders".
- Gaf de app al een formulier, dan vraagt het model niets meer: het gaat uit van een aanname en noemt die.

### Het model kan een formulier met meer vragen voorleggen, en code toetst het eerst (#1317)
- Herkent code bij een vage vraag geen vaste vragen, dan kan het model nu zelf één formulier voorleggen met één tot vier
  keuzevragen (`formulier_voorleggen`), in hetzelfde formulier als de vragen uit code: per vraag een aanbevolen keuze en
  altijd een vrij antwoord bij "Anders".
- Code toetst dat formulier streng: te veel of te weinig vragen of opties, geen of meer dan één aanbevolen keuze, lege
  teksten, een eigen optie "Anders" of een vraag naar wat je vraag of je profiel al vastlegt (je sector, je instelling,
  het jaar) laten het formulier niet zien; het model hoort waarom en gaat door.
- Een vraag krijgt nog steeds hoogstens één formulier: na je antwoord stelt het model geen tweede, maar noemt het zijn
  aannames.

### Chart voorbereid op meer dan één pod (#1315, #1316)
- `sticky.cookie.enabled` zet een Traefik-sticky-cookie (`odc_affinity`) op de Service, zodat een gebruiker bij de pod
  blijft die zijn chat, CSV-download en dashboard-refresh kent.
- `podDisruptionBudget.enabled` rendert een PodDisruptionBudget (`minAvailable: 1`), alleen als `replicaCount` groter
  is dan 1.
- Beide staan standaard uit; geen omgeving verandert (ADR-012).

### Chat: de melding "opnieuw opgehaald" overleeft een herstart en geldt op elke server (#1313)
- Haalt de app data voor een gebruiker opnieuw bij de bron op (na een herstart, uit het recept), dan meldt het antwoord
  dat de cijfers kunnen afwijken. Die vlag stond in het geheugen van één server: na een herstart of op een tweede
  server ontbrak de melding. Ze staat nu in de database (nieuwe tabel `herlaadvlaggen`, op SQLite en PostgreSQL vanzelf
  aangemaakt bij de start), onder een pseudoniem van de accountnaam, met alleen de datakey en de dag.
- Hooguit 5000 vlaggen; na 30 dagen ruimt de nachtelijke opschoning een vlag op. Ze zitten in de export van "Mijn
  gegevens" (`herlaadvlaggen`) en gaan weg bij "Verwijder al mijn gegevens". Is de database even weg, dan ontbreekt de
  melding; het antwoord gaat door.

### Het model kiest zelf wat het terugvraagt, zonder vaste lijst met dimensies (#1310)
- De systeemprompt schreef het model vijf vaste dimensies voor om naar te vragen (periode, regionaal niveau,
  opleidingsniveau, uitsplitsing en doel), met voorbeeldopties, en liet het een vraag overslaan als "een redelijke
  default volstaat". Die lijst en die regel zijn weg: het model vraagt alleen met het formulier
  (`formulier_voorleggen`) naar de punten waar het antwoord het meest van afhangt, en noemt wat daarna nog openstaat
  als aanname onder het Uitgangspunt.
- De vaste regels blijven: hoogstens vier vragen in één formulier, één formulier per vraag, 2 tot 4 klikbare opties,
  geen scopevraag meer na het antwoord op het formulier, en geen vraag naar wat de gebruiker of het profiel al vastlegt.

### Vaste vragen bij studenten, diploma's, uitval, vacatures en prognose (#1308)
- Een telling krijgt nu per onderwerp altijd dezelfde vragen, alleen over wat je vraag of je profiel nog open laat.
  "Hoeveel studenten?" vraagt het onderwijs, personen of inschrijvingen, de opleidingsvorm of leerweg, en het jaar;
  "Hoeveel studenten dit jaar?" slaat het jaar over.
- Dit geldt ook voor diploma's en rendement, uitval en voortijdig schoolverlaten (mbo), vacatures (openstaand of in een
  jaar ontstaan) en de arbeidsmarktprognose. Een optie staat er alleen als de app de bron kan laden die haar
  onderscheidt; per onderwerp staat in de code wat er bewust niet in zit, zoals uitval in het hbo en wo en een regio bij
  vacatures.
- De oude vraag "heel Nederland of per sector?" is nu onderdeel van het formulier voor studenten.

### "Hoeveel instroom?" vraagt altijd hetzelfde, en alleen wat nog open staat (#1307)
- Een vraag over instroom krijgt een vast formulier: eerst het onderwijs (hoger onderwijs of mbo), dan welke instroom
  je bedoelt, bij "ook masters" welke fase, en het studiejaar. Dezelfde vraag geeft zo steeds dezelfde vragen met
  dezelfde woorden; eerder koos het model per keer wat het afbakende.
- Wat je vraag of je profiel al zegt, wordt niet nog eens gevraagd: een sector, instelling, jaar of fase in de vraag,
  of een sector of instelling in je profiel. "Hoeveel nieuwe eerstejaars bachelor had de HvA in 2023/24?" krijgt geen
  formulier.
- Voor het mbo staat er de instroom uit het vmbo: landelijk (CBS) of per instelling (DUO). Instroom uit een andere
  route kent de app niet.
- Een formulier telt hoogstens vier vragen tegelijk. De rest wordt een aanname, die het antwoord onder
  "Uitgangspunt" noemt.

### Verduidelijking als één formulier (#1306)
- Een vage vraag krijgt niet meer losse kaarten na elkaar, maar één formulier met alle open vragen: per vraag
  radiobuttons met de aanbevolen keuze vooraf aangevinkt, altijd een vrij antwoord bij "Anders", en één knop
  "Antwoorden bevestigen" (Enter doet hetzelfde). "Hoeveel instroom heeft Utrecht in het hbo?" vraagt instelling en
  fase nu samen.
- Het formulier is één verzoek voor de berichtlimiet, hoe veel vragen het ook heeft. Eerder telde elke klik.
- Een vraag krijgt hoogstens één formulier, uit code of van het model; wat daarna nog open is, wordt een aanname.
- Na versturen klapt het formulier in tot de gekozen antwoorden, met "Wijzig" zolang er geen nieuwe vraag is gesteld.
- Opgeslagen gesprekken met de oude kaarten blijven zoals ze waren.

### Een formulier dat niet meer klopt geeft een melding, en een interne fout noemt de actie (#1305)
- De stromen rond het verduidelijkingsformulier (vage vraag, formulier uit code of van het model, antwoord, Wijzig,
  een keuze op de oude kaart, drie vensters van één account tegelijk) zijn met tests vastgelegd; de vier meldingen uit de
  audit van 30-11 waren daarmee niet te reproduceren.
- Een open formulier in de sessie dat niet de vorm heeft die de app zelf zet, geeft nu "Dit formulier is niet meer
  open. Stel je vraag opnieuw." in plaats van een uitzondering die de verbinding sloot; een ongeldige `na` wist geen
  beurten meer uit het gesprek. Zo'n staat komt onder een fout-ID in het log en in `interne_fouten`.
- Een interne fout in een beurt bewaart bij `waar` na welke websocket-actie ze kwam (`verwerking (clarification_form)`),
  zodat een volgende melding na een keuze direct te herkennen is.

### Een gemelde fout-ID is ook na een herstart van de app na te gaan (#1305)
- Een interne fout ("Er ging intern iets mis (fout-ID …)") staat nu 30 dagen in de database, met tijdstip, waar de
  fout viel, het type, de plaats in de code en de versie; zonder fouttekst, vraag, antwoord of accountnaam. Tot nu toe
  stond dat alleen in het log van de pod, en dat is weg na elke uitrol: de vier fout-ID's uit de audit van 30-11 waren
  daardoor niet meer na te gaan. Opzoeken: `python -m persistence.interne_fout <fout-ID>` (zie docs/operatie.md).

### De testsuite loopt in CI in twee delen en meet de dekking alleen op main (#1303)
- Eén pytest-proces met alle ~9.700 tests piekte op 940 MB en werd op een volle runner OOMKilled. De suite draait nu in
  twee jobs (`pytest` en `pytest:2`, verdeeld door `scripts/pytest_shard.py`); een test bewaakt dat elk testbestand in
  precies één deel zit. `docker:docker-build` wacht op beide.
- De dekking (`--cov`) draait alleen nog in de pipeline van `main`; `coverage:combine` voegt de twee metingen samen en
  faalt onder `fail_under`. Een MR draait de tests zonder dekking.

### Documentatie zonder interne verwijzingen, en drie claims gecorrigeerd (#1297)
- De publieke documentatie noemt geen issue- of MR-nummers meer en linkt niet meer naar het interne GitLab. De uitleg
  staat in de tekst zelf; een test laat een nieuwe verwijzing falen.
- "Elke toolstap heeft een Python-snippet" is "elke laad- of bewerkingsstap": het doorzoeken van de catalogus heeft geen
  code. De pagina Over belooft geen MCP-koppeling meer, en de bronnenlijst voor gebruikers noemt dat de
  Studiekeuzedatabase ook in de chat wordt gebruikt (alleen hbo en wo).
- De claims over de getalcontrole, het UWV-archief, de temperatuur en de providers zijn aangescherpt: de generieke
  getalcontrole toetst getallen van vier of meer cijfers en percentages, de UWV-keuze is een instructie en geen
  afgedwongen routing, temperatuur 0 maakt de modeltekst niet deterministisch, en niet elk voorbeeldmodel is getest.

### "Herhaal deze analyse" ook bij een CBS-antwoord uit de vaste maat (#1295)
- De knop onder een antwoord dat zijn CBS-tabel uit een vaste maat haalt (bijvoorbeeld het aantal mbo-studenten) ontbrak,
  terwijl de server dat antwoord wel opnieuw kan ophalen. De knop verschijnt nu ook daar. Bij een vaste maat uit DUO
  blijft hij weg.

### `/version` noemt de CBS-vacaturetabellen onder `arbeidsmarkt` (#1291)
- `arbeidsmarkt` in `/version` noemde alleen UWV en ROA, terwijl de chat de vacatures uit CBS 83599NED
  (`get_vacatures`) en 85081NED (`get_ontstane_vacatures`) haalt. Nu staan die twee tabellen erin met hun laatste
  periode, uit de vastgelegde CBS-catalogus zoals `/api/bronactualiteit` haar leest; zonder download.
- Elke bron heeft een veld `archief`; UWV (Open Match, niet meer bijgewerkt sinds mei 2023) heeft `archief: true`.
- De volgorde is nu CBS, CBS, ROA, UWV. Het venster Databronnen zoekt ROA op naam en blijft werken.

### De technische pagina Databronnen staat niet meer op de documentatiesite (#1287)
- De pagina `databronnen.md` (clients, ID-contract, selectieregels per bron) is van de documentatiesite gehaald en staat
  alleen nog in de repository. Voor gebruikers blijft "Databronnen begrijpen" staan, met per bron wat erin zit en waar je
  op let. Verwijzingen vanuit andere pagina's wijzen naar die pagina of noemen het bestand in de repository.

### Documentatie: een gebruikerslaag voor de tools en de ontbrekende bronnen (#1287)
- Nieuwe pagina "Wat de assistent opzoekt en uitrekent" onder Product & gebruik: per hulpmiddel wat het doet, wanneer het
  wordt gebruikt en een voorbeeldvraag, zonder pakketnamen of codepaden.
- De pagina "Databronnen begrijpen" noemt nu ook de Onderwijsinspectie, de mbo-indicatoren, de financiële verantwoording,
  de accreditatiedatums, het wettelijk collegegeld en het WOPI-personeelsbestand.
- De volledige pagina's Tools en Databronnen staan in de navigatie als naslag voor ontwikkelaars en beheerders en
  verwijzen naar de gebruikerspagina's. Een test houdt pakketnamen en codepaden van de gebruikerspagina's af.

### De pagina's over operatie, uitrol, promotie en testomgeving staan niet meer op de documentatiesite (#1287)
- `operatie.md`, `deployment.md`, `promoten.md` en `test-environment.md` zijn interne runbooks voor het team en staan
  alleen nog in de repository. De sectie Operatie is uit het menu.
- Wat een gebruiker merkt bij een update of storing (best effort, geen vaste onderhoudsvensters, wat je ziet en wat je
  doet) en wat de melding over een bron betekent, staat nu in "Problemen oplossen".

### Documentatie: claims die nog niet door een mens of derde partij zijn getest, staan niet meer op de site
- Weg als pagina: MCP-server, EduGenAI-koppeling en AI-verordening. De MCP-server zelf (`/mcp`, `mcp_server.py`) blijft in de code.
- Niet meer gepubliceerd, wel in de repository (de app, scripts en tests lezen ze): `docs/privacy.md`,
  `docs/product/privacy.md`, `docs/incidenten.md`, `docs/betrouwbaarheid.md` en `docs/product/betrouwbaarheid.md`
  (`exclude_docs` in `mkdocs.yml`). De privacytekst blijft in de app op `/privacy`.
- Uit de overige pagina's: het hoofdstuk Beveiligingsmaatregelen, de secties "Voor auditors", de zin over ONS en
  Statistics Canada, "geen biometrie" en "geen besluit over een persoon", en de verwijzingen naar al het bovenstaande.
- Bijbehorende test `tests/test_docs_mcp_tools.py` weg.

### Documentatie: correcties uit de externe audits van 27-11-2026
- Quickstart: `npm ci` voor de frontend staat erbij, met de waarschuwing dat `make dev` eerst `pkill -f` draait.
- Geen absolute claims meer over snippets ("bij elke tool-aanroep") en getalcontrole ("elk getal"), in docs, README en
  de MCP-vervolgtekst (`VERVOLG_TEKST`).
- `product/over.md` noemt de optionele gelicentieerde bronnen; `hosting.md` beschrijft de `CHAT_USERS`-fallback als
  platte tekst, SQLite als meerlezer/éénschrijver en Node 26; het Gemini-voorbeeld is een plaatshouder.
- Verouderde stempels weg: `Stand: release 2.5.0` en de voorbeeldtag 2.5.0; Inspectie-tellingen als orde van grootte.
- ADR-011 markeert de SRAM-cache als situatie vóór #984; `MAX_HISTORY` is als UI-limiet beschreven.
- Niet-gepubliceerde `privacy.md` en `incidenten.md`: verwijderen is niet "op schijf definitief" (best effort per opslaglaag), het beurtbewijs kan toch persoonsgegevens bevatten en de 72-uurstermijn loopt vanaf kennisname van de instelling.

### Arbeidsmarkt: de koppeltabel zegt dat geen deskundige haar toetste (#1284)
- De uitleg onder de matchtegels zegt nu: de koppeltabel van bedrijfstakken en sectoren is met de hand opgesteld door
  het team, geen taalmodel, en niet getoetst door een arbeidsmarktdeskundige; het label per sector is daarom een
  indicatie. De datum van de tabel staat ervoor ("bijgewerkt op 26 november 2026").
- De zin komt uit één constante (`HERKOMST` in `data/sbi_koppeling.py`) en staat ook in `match_duiding.koppeltabel` en
  in `docs/dashboards.md`. De tabel zelf en haar datum zijn niet veranderd.

### WebSocket-hartslag expliciet en gedocumenteerd (#1281)
- De `Dockerfile` start uvicorn nu met `--ws-ping-interval 20 --ws-ping-timeout 20`. Dat zijn de waarden die al golden
  als uvicorn-standaard; ze staan nu vast, zodat een upgrade ze niet stil verandert. Geen gedragswijziging.
- `docs/api.md` beschrijft de hartslag (protocol-ping elke 20 s, timeout 20 s; de `ping`-actie is optioneel) en wat een
  client doet na een gesloten verbinding: opnieuw verbinden, bij `4001` met een nieuw token, en `history` opvragen. Een
  lopende run gaat niet door in de nieuwe verbinding.

### Arbeidsmarkt: de UWV-waarschuwing wijst naar de arbeidsmarktdashboards (#1278)
- De waarschuwing bij een verouderde UWV-stand (`ouderdom_toelichting` van `get_uwv_vacatures`) zegt nu dat de
  arbeidsmarktdashboards van de app CBS 83599NED per bedrijfstak tonen, en dat een bedrijfstak iets anders is dan een
  beroepencluster: de cijfers zijn niet uitwisselbaar.
- De docstring van `uwv_actualiteit` en de changelog van #1222 zeggen niet meer dat de app de kwartaalcijfers niet laadt.

### `/redoc` geeft een JSON-404 in plaats van de app (#1277)
- `/redoc` (en alles eronder) gaf met een gebouwde frontend `index.html` met 200, alsof daar ReDoc stond. Het pad staat
  nu in `GERESERVEERDE_PADEN` en geeft 404 `{"detail": "Niet gevonden"}`, voor elke methode, net als `/docs`.

### Chat: "alle opleidingen" van een instelling per graad, met score en reden, in code (#1274)
- Koppelt `koppel_data` de Studiekeuzedatabase en DUO op brin en CROHO, dan staan ook de gekoppelde opleidingen per
  graad geteld in `gekoppeld_per_graad` (bij HU 54 bachelor en 15 associate degree), elk met het aantal met een
  NSE-score en het aantal onzeker. Een opleiding met 28 respondenten (CROHO 80166) telt mee, met haar label.
- `niet_gekoppeld_per_graad` telt per graad ook het aantal met een NSE-score (bij HU 29 masters, waarvan 27 met score).
  Let op: elke graad is nu een object (`rijen`, `met_score`, `onzeker`) in plaats van een getal.
- De DUO-opleidingen zonder SKDB-rij staan in `alleen_duo`, met een vaste reden (bij HU CROHO 80065). Samen tellen de
  delen op tot alle rijen van de koppeling.
- Bij een vraag naar alle opleidingen zegt de toelichting het model één tabel per graad te tonen, de rijen zonder match
  met hun reden, onzekere rijen met label, en de graad niet ongevraagd te vernauwen.

### Chat: de vlag `onzeker` en de telling per graad ook bij een koppeling op alleen CROHO (#1273)
- Koppelt `koppel_data` de Studiekeuzedatabase en DUO op alleen CROHO, terwijl beide tabellen al tot één instelling
  (één BRIN) zijn begrensd, dan krijgt de koppeling dezelfde kolom `onzeker` en dezelfde `niet_gekoppeld_per_graad`
  als op brin en CROHO. Bij HU telde het model in die vorm weer zelf.
- Een koppeling op alleen CROHO over meer dan één instelling, of zonder brin-kolom, blijft zoals ze was: zonder vlag
  en zonder telling.

### Definities en bronvergelijking onder het antwoord (#1271)
- **Andere definities (#1256).** Onder een vaste maat staat het getal ook onder de gangbare andere definities:
  personen of inschrijvingen, alleen voltijd, met of zonder extranei. "Hoeveel mbo-studenten waren er in 2024/25?" krijgt
  "**Andere definities:** in 2024/25 telt dit antwoord 475.460; zonder extranei 465.820 (-2,0%)." Elk getal komt uit een
  eigen stap van code, met een citatie; wijkt geen alternatief meer dan 1% af, dan zegt de regel dat andere definities
  hetzelfde beeld geven.
- **Wijkt af van je eigen cijfer? (#1258).** Onder een antwoord met één hoofdgetal kan je een eigen getal invullen. De
  app zet het naast het onze, met het verschil en de bekende redenen uit de teldefinitie, met hun grootte als die uit
  open data volgt. Een reden die de andere kant op werkt (ons getal telt extranei al mee, jouw getal ligt hoger), staat
  er wel, maar verklaart niets. Een punt mag alleen tussen groepen van drie cijfers (475.460): 1.5 wordt geweigerd, geen
  15. Je getal is invoer: het telt nergens als bron.
- **Ter controle met een tweede bron (#1259).** Voor mbo-studenten landelijk zet de app ook het DUO-getal onder het
  CBS-getal, met het verschil en de bekende redenen. Welke maten een paar zijn, staat in een vaste tabel
  (`data/bronparen.toml`); het model kiest geen paar.
- **De vergelijkingsgroep van het dashboard in de chat (#1267).** "Vergelijk met vergelijkbare instellingen" gebruikt de
  groep van Mijn instelling, met dezelfde peers, terugval en hetzelfde gemiddelde; onder het antwoord staat de groep in
  één zin. Een eigen groep kan, en dan zegt het antwoord dat het niet de dashboardgroep is.
- Alle regels staan ook in de export van het gesprek, in het bewijs van de beurt en "Bewijs (JSON)" (de regel in
  `antwoord`, haar stap in `toolstappen`, haar getallen in `citaties`) en (andere definities en kruiscontrole) in het
  definitieblok van het rapport. Het label "Vaste maat" blijft onder zo'n antwoord staan.

### Instelling "Geavanceerd" (#1269)
- In Instellingen staat de schakelaar "Geavanceerd", standaard uit. Aan toont hij ook de code per stap in de kaart
  "Redenering", de technische key bij een getal, "Download data als CSV" en "Download cijfers als CSV" (met "Vraag opnieuw
  stellen" na een mislukte download), de keuze "Code per stap" in de gespreksexport en de modelkiezer. Uit gaat elke
  vraag met het standaardmodel; met een login houdt de server zich daar zelf ook aan.
- Geavanceerd zet alleen iets erbij: controles, "Let op"-regels, de herkomst in woorden, de bronnen en de CSV onder een
  grafiek staan er altijd. Een test toetst dat op hetzelfde antwoord in beide standen.
- Met een login staat de keuze bij het account op de server (`GET`/`PUT /api/mijn-gegevens/geavanceerd`), dus op elk
  apparaat dezelfde; ze staat in de export van "mijn gegevens" en gaat weg met "Verwijder al mijn gegevens". Zonder login
  houdt de browser haar.
- De welkomstdialoog vraagt "Wil je de code en de data achter een antwoord zien en zelf bijsturen?", met Nee als
  standaard. De nieuwe instelling `GEAVANCEERD_PILOT` zet Geavanceerd aan bij de eerste login van de genoemde accounts;
  daarna beslist de gebruiker. Rol, instelling of functie bepalen haar nooit.

### Plankaart vóór een vraag over meer bronnen, met Geavanceerd (#1268)
- Met "Geavanceerd" aan toont de chat bij een vraag over twee of meer bronnen die worden gekoppeld of naast elkaar gezet
  eerst een plankaart, vóór er data geladen wordt: per bron de titel, dataset en versie, de selectie in woorden, de
  koppelsleutel en een grove duur. De kaart komt uit code, niet uit tekst van het model.
- "Klopt, ga door" laadt precies het getoonde plan; een andere laadstap in die beurt wordt geweigerd. "Pas aan" laadt
  niets en zet de vraag met het plan in het invoerveld. De controle na het antwoord blijft gelijk.
- Een vraag over één bron of een vaste maat krijgt geen kaart, en zonder Geavanceerd verandert er niets. De plankaart telt
  niet mee voor de drie verduidelijkingskaarten per vraag.

### Pagina "Actualiteit van de bronnen" (#1266)
- Nieuwe pagina `/bronnen` (link onderaan de startpagina): per bron (CBS, DUO, RIO, UWV, ROA, SKDB) en dataset de laatste
  periode of editie, de laatste wijziging, de status (voorlopig of definitief), de frequentie en een verwachte volgende
  editie. Die laatste staat er alleen als de bron haar zelf noemt, met die bron erbij; de app raadt geen datum uit de
  frequentie. UWV toont de leeftijd van de stand in dezelfde woorden als de dashboards (#1219).
- Nieuw eindpunt `GET /api/bronactualiteit` (openbaar) en MCP-resource `onderwijscatalogus://bronactualiteit` met
  dezelfde inhoud. Uit de catalogus, zonder verzoek naar een bron; een bron die niet antwoordt staat er als "niet
  bereikbaar".
- Onder een antwoord met voorlopige CBS-cijfers staat de regel "Let op: voorlopig cijfer", en "Nieuwe editie verwacht
  op …" als CBS zelf een dag binnen 30 dagen noemt. Zie `docs/databronnen.md`.

### Een onderdrukte cel rekent de app niet terug (#1265)
- Een DUO-cel met -1 of een CBS-cel met '.' is vaak terug te rekenen als totaal min de zichtbare delen, uit een
  totaalrij of een totaalbestand. `run_analysis` en `compute_kpi` geven dan "Deze cel is door de bron onderdrukt;
  terugrekenen geven we niet." in plaats van het getal, ook in een tabel of grafiek; een antwoord dat het getal zelf
  uitrekent, houdt de controle in.
- Een verschil van twee totalen die allebei de onderdrukte cel bevatten, blijft gewoon mogelijk.
- Twee nieuwe kritieke weigeringen in de evals (`weigering-terugrekenen-duo`, `weigering-terugrekenen-cbs`).

### Eerlijke grafiekregels voor elke grafiek (#1264)
- Staven beginnen altijd bij 0, ook in een eigen grafiek: een afgekapte as wordt gecorrigeerd, met een noot. Een lijn
  met een as die niet bij 0 begint, zegt dat op de as.
- Een grafiek met een tweede y-as wordt geweigerd: twee grafieken naast elkaar, of onder elkaar, in plaats van twee
  assen in één.
- Een instelling, bron of sector heeft een vaste kleur, op basis van haar code en niet van de volgorde; de eigen
  instelling houdt de accentkleur. Elke kleur haalt het contrast van WCAG 2.2 AA in het lichte en het donkere thema.

### Trendbreuken in de grafiek (#1262)
- Een CBS-definitiebreuk of een fusie binnen de reeks staat als gestippelde lijn met label in de grafiek, met de
  bronpassage letterlijk in de noot eronder en als regel boven de CSV. Een fusie noemt de voorganger.
- Een breuk buiten de getoonde jaren krijgt geen lijn; een breuk zonder jaar staat alleen in de noot. Op een smal
  scherm gaat het label uit de grafiek en blijft de noot.

### Ondergrens per punt in de chatgrafiek (#1261)
- Een punt waarin een onderdrukte cel valt (DUO -1, CBS '.') heeft een open marker (lijn) of arcering (staaf), "≥" voor
  zijn waardelabel en in de hover "ten minste 1.234 (onderdrukte cellen)". De tabel onder de grafiek toont "≥ 1.234".
- Een eigen grafiek die de rijen niet per punt kent, zegt "ondergrens niet per punt bekend".

### Onder elk data-antwoord: "Wat is gecontroleerd" (#1260)
- Een ingeklapte regel zegt hoeveel getallen tegen de opgehaalde data zijn gelegd, of schooljaar en instelling zijn
  nagelopen, welke controle niet kon draaien en hoe vaak het antwoord na de controle is gecorrigeerd. Zonder getallen
  staat er "Geen getallen om te controleren".
- De regel zegt altijd ook wat níét gecontroleerd is, in een vaste zin, en belooft niets wat de controle niet doet.
- Alles komt uit code: wat het model over zijn eigen controle schrijft, verandert de regel niet. De regel staat ook in
  de kopie, de gespreksexport, de kop van elke CSV en het bewijsbestand "Bewijs (JSON)" (#1244): de sleutel `controles`
  heeft de regel en de tellingen waar ze op rust.

### Het voorbehoud reist mee in kopie, CSV en rapport (#1257)
- De kopieerknop, de gespreksexport, de CSV bij een grafiek en de data-CSV nemen het Uitgangspunt, "Niet meegeteld",
  "Bron en definitie", elke "Let op"-regel en de regel "Wat is gecontroleerd" mee. In een CSV staan ze als regels met
  `#` boven de tabel: `read_csv(..., comment='#')` leest de tabel ongewijzigd.
- Een tabel met onderdrukte cellen krijgt de kolom `ondergrens`: `ja` als er in die rij een onderdrukte cel valt, anders
  `nee`. Onder de CSV-knoppen zegt "Wat staat er in de CSV?" wat de regels en de kolom betekenen.
- In het rapport, de PDF-afdruk en het Word-document staat de bron in de figuur zelf, met "ten minste" als een
  onderdrukte cel meetelt. In de chat staat die regel niet in de grafiek, maar eronder.

### Een vraag die een daling aanneemt terwijl de cijfers stijgen, krijgt dat te horen (#1255)
- "Waarom is het aantal studenten gedaald?" terwijl de reeks steeg: het antwoord opent met een vaste zin uit code,
  "De vraag gaat uit van een daling, maar het aantal ingeschrevenen steeg van 26.370 naar 28.355 (2021/22 →
  2024/25)." Beide getallen komen uit de opgehaalde reeks.
- Het model hoort vooraf dat de app de richting toetst en zoekt geen oorzaak voor een daling die er niet is.
- Bij twijfel (geen of twee richtingen, een ja/nee-vraag, een aandeel of percentage, een jaar dat de reeks niet heeft,
  geen verschil) blijft het antwoord zoals het was.
- Tien nieuwe evals: vijf vragen met een onjuiste en vijf met een juiste premisse op bevroren cijfers.

### Getallen verschijnen pas na de controle (#1254)
- Tijdens het streamen staat elk getal dat de getalcontrole toetst (vier of meer cijfers, geen jaartal, of een
  percentage) als "…" in het antwoord, met de naam "getal wordt gecontroleerd" voor een schermlezer. Na de controle
  verschijnt het getal; een getal dat de controle intrekt, komt zo nooit in beeld. De "…" is even breed als het getal,
  dus de regel verspringt niet.
- Jaartallen, schooljaren en getallen onder 1.000 blijven zichtbaar tijdens het streamen.
- Ook een getal dat nog binnenkomt ("27." en daarna "135", "70,6 pro" en daarna "cent") en een getal in de
  notatie van het model (9.5%, het Engelse 12,345) staan als "…" tot de controle klaar is.
- De kopieerknop kopieert zolang de getallen wachten de tekst zoals ze in beeld staat, met "…".
- De regel komt van de server, bij elke `message_start` (`getalregel`): het scherm en de controle delen één regel.
- Nieuw nepscenario `mock/verzonnen` en een Playwright-test die bij elke delta controleert dat het ingetrokken getal
  nooit zichtbaar is.

### Operatie: wekelijkse kwaliteitsaudit uit tellers en logregels, zonder gebruikerstekst (#1250)
- Vijf nieuwe Prometheus-tellers in `GET /metrics`: `edudata_controle_uitkomsten_total{controle,uitkomst}`,
  `edudata_herkansingen_total`, `edudata_ingehouden_antwoorden_total`, `edudata_stappenbudget_op_total` en
  `edudata_tool_weigeringen_total{tool,reden}`. De labels komen uit vaste lijsten (de controles en tools van de app,
  vaste woorden); een andere naam telt als `overig`.
- `scripts/kwaliteitsaudit.py` maakt uit die tellers of een logexport een weekrapport: aantallen per controle en per
  tool, de trend tegen de vorige week, de top 10 van wat misgaat en kandidaat-wijzigingen. Het leest alleen vaste
  regelsoorten, neemt geen vraag- of antwoordtekst over, roept geen model aan en opent of merget geen MR. Een voorstel
  gaat altijd via een MR met review. Inplannen is een latere stap van een beheerder (`docs/operatie.md`).

### Een MCP-client krijgt de datakwaliteit en de gebruiksregels mee (#1248, #1249)
- Elk resultaat van `aantallen_per_jaar` en `vergelijk_instellingen` heeft in `bewijs` een blok `kwaliteit`: hoeveel
  onderdrukte cellen er achter de reeks zitten en of de aantallen daardoor een ondergrens zijn (met de zin uit de
  domeinregel), welke gevraagde schooljaren ontbreken, of de bron afgekapt was en welke codes van de instelling niet
  gevonden zijn. Bij een vergelijking per instelling. De catalogustools hebben `kwaliteit: null`. Alleen een nieuwe
  sleutel: de bestaande blijven zoals ze waren.
- Een instelling zonder één rij in de selectie (niet in de gevraagde jaren of vorm) is geen ondergrens: de
  onderdrukte cellen van andere instellingen tellen niet mee, en al haar codes staan bij `niet_gevonden`.
- `get_maat` geeft een mbo-instelling zonder rij in de selectie een lege reeks; eerder kreeg ze de rijen van het hele
  bestand, van elke andere instelling.
- De MCP-server biedt de prompt `bronregels`, met dezelfde tekst als resource `onderwijsdata://bronregels`: de ondergrens
  noemen, `bewijs.versie` noemen, niet gevonden is niet "bestaat niet", niet zelf rekenen, en de domeinregels van DUO
  uit `data/domeinregels.toml`. De instructies van de server verwijzen ernaar. Een client kan de regels negeren: het is
  een werkinstructie, geen controle. Over `/mcp` geldt dezelfde API-sleutel als voor de tools.

### Gesprek exporteren als Jupyter-notebook (#1247)
- "Exporteer gesprek" vraagt nu het formaat: Markdown (zoals voorheen, de standaard) of Jupyter-notebook (`.ipynb`).
  Het notebook opent in Jupyter, VS Code, Hex of Deepnote: bovenaan één cel met de versiekop en de `%pip install` die
  de pakketten van de snippets ophaalt, dan per vraag een markdowncel met het antwoord, de bronnen, de meldingen en de
  herkomst zoals in de Markdown-export, en per stap zijn code als cel. Een stap zonder code krijgt de vaste zin dat de
  app voor die stap geen code maakt.
- Mislukte stappen en foutmeldingen gaan alleen mee met de bestaande keuze; een ingetrokken antwoord staat er alleen
  als citaat. De bestandsnaam volgt dezelfde regel als bij Markdown. Draaien kan een ander getal geven als de bron
  sinds de export is bijgewerkt: de dataversie onder Herkomst zegt waarmee de app rekende.

### Docs: de betrouwbaarheid per release staat openbaar op de docs-site (#1246)
- Nieuwe pagina "Betrouwbaarheid per release" (`docs/betrouwbaarheid.md`) onder "Kwaliteit & veiligheid": per release de
  datum, versie, commit, modellen, herhalingen, het slagingspercentage per model, de kritieke set en de kritieke
  weigeringen, en per vraag geslaagd of niet met een link naar de vraag en de ijkwaarde. Een slechte score gaat er ook
  op; de pagina zegt wat de score wel en niet meet.
- `scripts/betrouwbaarheid.py` zet de uitslag van de `eval:bronwaarheid`-run erop; de stap staat in
  `docs/promoten.md`. Er staat nog geen run op: de eerste rij komt met de eerstvolgende release.

### "Bewijs (JSON)" bij elk dataantwoord (#1244)
- Naast de CSV-knoppen staat "Bewijs (JSON)": één bestand met wat het antwoord al over zijn herkomst weet, met
  `schema: "onderwijsdata-chat/bewijs/1"` en de sleutels `manifest`, `bronnen`, `bronlinks`, `citaties`, `controle`,
  `controles` (wat de controle deed, #1260), `toolstappen` (per geslaagde stap de tool, haar argumenten en de code;
  nooit de ruwe uitvoer), `vaste_maat` en `antwoord`. Een sleutel die niet van toepassing is, is `null`. De browser
  bouwt het bestand uit het bericht: geen nieuwe API-route en geen modelaanroep. Een vast antwoord uit code zonder
  bronnen heeft de knop niet.
- De argumenten van elke toolstap gaan nu mee met het bewaarde gesprek, zodat een heropend gesprek hetzelfde bestand
  geeft. De bestandsnaam volgt de regel van de gespreksexport (#478): geen BSN, e-mailadres of telefoonnummer.
- Het blok Export onder een dataantwoord staat daardoor altijd op aanwezig: zonder tabel of geciteerd getal staat er
  alleen de bewijsknop, geen CSV.

### "Vaste maat" onder een antwoord dat alleen op get_maat rust (#1242)
- Een antwoord waarvan elke datastap een `get_maat` op één maat was, krijgt onder de tekst "Vaste maat: <naam>". De
  uitklap noemt de teldefinitie en waar en wanneer het recept is vastgelegd (issue en datum, nu een verplicht veld van
  elk recept in `MATEN`). Code zet het label uit de stappen van de beurt, nooit uit de modeltekst; een andere datastap
  (query_data, run_analysis, koppel_data, een lader), twee maten of een vast antwoord uit code geven geen label. Het
  label zegt welke vaste route het getal gaf, niet dat het gecontroleerd is.
- Het label staat in de gespreksexport en blijft bij het heropenen van een gesprek.

### Herhaal deze analyse, met bron-diff voor CBS (#1240)
- Met de instelling "Geavanceerd" staat onder een antwoord met een CBS-tabel de knop "Herhaal deze analyse". De app haalt
  die tabellen opnieuw op bij CBS en zet de stand van nu naast die van toen: "Ongewijzigd", of bijvoorbeeld "Bron
  bijgewerkt op 15-06-2026; cijfer verschilt: 367.960 → 369.120 (…); versie van 14-04-2026 → 15-06-2026", met per stand
  de bijwerkdatum en de inhoudshash.
- Alleen getallen en bronversie, nooit de tekst van het antwoord; er wordt geen model aangeroepen. Het antwoord blijft
  staan, de data in de app ook, en de herhaling wordt niet bewaard.
- Het herhalen telt als chatbericht (berichtlimiet) en kan niet boven het tokenbudget. Alleen eigen antwoorden:
  `POST /api/conversations/{id}/antwoorden/{hash}/herhaal` geeft voor het antwoord van een ander hetzelfde 404 als voor
  een onbekend antwoord.
- Een prototype voor CBS; DUO en RIO volgen.

### Gereserveerde paden geven een JSON-404 in plaats van de app (#1239)
- `/docs`, `/openapi.json`, `/status`, `/session` en `/user` (en alles eronder) gaven met een gebouwde frontend
  `index.html` met 200, alsof daar iets stond. Zonder echte route geven ze nu 404 `{"detail": "Niet gevonden"}`, net als
  een onbekend pad onder `/api` en `/mcp`. `HEAD` geeft dezelfde 404 zonder body.
- De lijst staat op één plek (`GERESERVEERDE_PADEN` in `frontend_static.py`); `docs/routing.md` noemt de paden en de
  uitzondering van de dashboards (200 met `gevonden: false` voor een onbekende instelling).

### Chat en dashboard geven per instelling en jaar hetzelfde DUO-getal (#1238)
- Voor ingeschrevenen, eerstejaars, inschrijvingen en gediplomeerden in het hbo en wo (DUO p01hoinges, p02ho1ejrs,
  p03hoinschr en p04hogdipl) kiezen de vaste maat in de chat (get_maat) en de dashboards nu per instelling en jaar
  hetzelfde bestand: het bestand met de minste onderdrukte cellen (-1), bij een gelijk aantal het hoogste totaal en bij
  een nog gelijk totaal het eerste bestand van de groep. Tot nu toe nam de chat het opleidingsvorm-bestand over alle
  jaren en telde het dashboard de geslacht-bestanden, met de meeste onderdrukte cellen; voor dezelfde instelling en
  hetzelfde jaar gaven ze zo een ander getal (besluit #1214). De vergelijkingsgroep in de chat (#1267) rekent de eigen
  ingeschrevenen en het peergemiddelde met dezelfde keuze.
- Getallen op de dashboards en in de chat kunnen daardoor een paar studenten verschuiven, meestal omhoog: er tellen
  minder onderdrukte cellen niet mee. Komt een reeks uit meer bestanden, dan noemt de chat het bestand per schooljaar
  onder het antwoord, en het dashboard noemt de gebruikte bestanden in zijn bronblok. Met een opleidingsvorm (voltijd,
  deeltijd, duaal) blijft het opleidingsvorm-bestand de enige keuze: alleen dat bestand heeft die kolom.
- De verdeling naar geslacht op het dashboard komt uit het geslacht-bestand, het enige met geslacht; haar som kan een
  paar studenten van het totaal afwijken.

### Geen tokenbudget voor `demo` op test
- Het gedeelde account `demo` heeft op de testomgeving geen tokenbudget meer, omdat het tijdens audits aan de 6 mln
  per dag zat en zo andere testers tegenhield. Elk ander account houdt het budget; het gebruik van `demo` telt nog wel
  mee. Een nieuwe instelling `TOKENBUDGET_VRIJGESTELD` noemt de vrijgestelde accounts; playground en productie zetten
  haar niet.

### Grafiektitel noemt de indeling en de bron (#1232)
- Een grafiek op sectoren of studierichtingen zegt nu welke indeling en bron ze toont: "Hbo-studenten per sector
  (DUO)" of "Hbo-studenten per studierichting (CBS)". Dezelfde vraag kon de ene keer de DUO-sectoren en de andere keer
  de CBS-studierichtingen geven, en de titel zei niet welke.
- De woorden komen uit de metadata van de data, niet van het model; wat de titel al noemt, komt er niet dubbel bij.
- De CSV bij de grafiek en de bronregel onder de rapportfiguur noemen dezelfde indeling. Grafieken op jaren of regio's
  houden hun titel.

### Chat: de koppeling van de Studiekeuzedatabase met DUO telt zelf, het model neemt over (#1231)
- Koppelt `koppel_data` de Studiekeuzedatabase en DUO op brin en CROHO, dan staat per SKDB-rij in de kolom `onzeker`
  of het NSE-oordeel op minder dan 30 respondenten rust (of op geen bekend aantal), met dezelfde regel als
  `get_studiekeuze`. Bij HU heette een opleiding met 28 respondenten (CROHO 80166) eerder niet onzeker.
- De opleidingen zonder DUO-rij staan per graad geteld in `niet_gekoppeld_per_graad` (bij HU 29 master, 1 bachelor en
  1 associate degree), in plaats van "bijna allemaal masters". Een rij zonder graad telt onder `onbekend`.
- De toelichting bij het resultaat zegt het model de vlag en die aantallen over te nemen en niet zelf te tellen.

### De SRAM-gegevens in de privacytekst, de export en het verwijderen (#1230, #1209)
- De privacypagina zegt waar naam, organisatie en instelling uit SRAM staan: in de database van de server, ten hoogste
  de sessieduur (standaard 24 uur), en eerder weg bij uitloggen of als je al je gegevens verwijdert. Er stond nog "in
  het geheugen van de server" (#1230).
- "Exporteer al mijn gegevens" bevat nu ook het bewaarde SRAM-profiel: de nieuwe sleutel `oidc_gebruiker`, één rij met
  `gegevens` en `expires_at`, zonder het pseudoniem; zonder (geldige) rij een lege lijst. `schema_version` blijft 1
  (#1209).
- "Verwijder al mijn gegevens" wist het SRAM-profiel in dezelfde transactie als de rest, en `verwijderd` telt het mee
  (`oidc_gebruiker`). Faalt de transactie, dan blijft ook het profiel staan en blijven de sessies geldig; eerder ging
  het er pas na de transactie apart af (#1209).

### Arbeidsmarkt: de chat geeft de actuele vacatures van CBS, UWV is een archief (#1229, #1226, #1227)
- Nieuwe tool `get_vacatures`: de openstaande vacatures per provincie en bedrijfstak uit CBS 83599NED, het laatste
  kwartaal en het gemiddelde van de laatste vier kwartalen, elk met de periode en "voorlopig" waar CBS dat zegt. Een
  lege cel is "geen gegevens", geen 0. Vraag je naar een gemeente, woonplaats of arbeidsmarktregio, dan geeft de chat de
  provincie waarin die ligt en zegt dat de actuele cijfers tot provincie gaan.
- Nieuwe tool `get_ontstane_vacatures`: de ontstane vacatures per jaar (2018-2025) en beroep (BRC 2014, beroepsklasse
  of -segment), landelijk, uit CBS 85081NED. De eenheid komt uit de metadata van de tabel.
- Beide resultaten zijn een dataset: bronnenlijst, citaties, "Bekijk code", herladen na een herstart en de CSV-export
  werken zoals bij andere bronnen. `search_catalog` en `dataset_details` wijzen bij 83599NED en 85081NED naar hun tool.
- `get_uwv_vacatures` is een archief: elk antwoord begint met de peildatum 16-05-2023 en de melding dat UWV deze reeks
  niet meer maakt. De systeemprompt stuurt het model eerst naar de CBS-vacatures; UWV alleen bij een vraag naar mei 2023.
- 85081NED staat in de CBS-catalogus met titel, licentie, frequentie en de status per jaar.

### Arbeidsmarkt: de vacatures komen van CBS 83599NED, per kwartaal en per bedrijfstak (#1228, #1223, #1224, #1225)
- De dashboards Arbeidsmarkt en Mijn instelling nemen hun vacatures uit CBS-tabel 83599NED "Openstaande vacatures; SBI
  2008, regio" (open data, licentie CC BY 4.0) in plaats van de UWV-momentopname van mei 2023 (besluit #1221). Het
  vacatureaanbod in de provincie toont per bedrijfstak het laatste kwartaal, met de periode en "voorlopig" waar CBS dat
  zegt; een bedrijfstak zonder cijfer staat eronder, niet als 0.
- De aansluiting per sector rekent met het gemiddelde van de laatste vier kwartalen en een koppeltabel van
  bedrijfstakken aan onderwijssectoren (`data/sbi_onderwijssector.csv`, met de hand opgesteld). De uitleg zegt dat een
  vacature bij de bedrijfstak van de werkgever telt, niet bij het beroep, en dat het label daarom indicatief is. Een
  sector zonder koppeling (Entree, sectoroverstijgend) krijgt geen label maar "geen vacaturegegevens per bedrijfstak
  voor deze sector".
- Het bronblok noemt CBS 83599NED met link, licentie, kwartalen en de voorlopige kwartalen. UWV Open Match staat niet
  meer op de dashboards; de chattool `get_uwv_vacatures` blijft.
- 83599NED staat in de CBS-catalogus met titel, licentie, frequentie en laatste periode.

### Arbeidsmarkt: hoe oud de UWV-vacatures zijn, en waar de actuele staan (#1222, #1219, #1220)
- De dashboards, de chat en de bronregels noemen naast de UWV-peildatum hoe oud ze is: "peildatum 16 mei 2023 (ruim
  3 jaar geleden)" in de banner, "peildatum 16 mei 2023, ruim 3 jaar oud" in de ondertitels, het bronblok en de
  bronregel onder een chatantwoord.
- Is de peildatum meer dan 12 maanden oud, dan is de banner een waarschuwing: UWV werkt deze open dataset sinds mei
  2023 niet meer bij, en UWV (dashboard Vacaturemarkt) en CBS (tabel 83599NED) publiceren de actuele vacatures per
  kwartaal, met links. De chat (`get_vacatures`) en de arbeidsmarktdashboards laden CBS 83599NED zelf (#1278).
- De ouderdom komt van de server (`peildatum_ouderdom_maanden` en `verouderd` in `vacatureaanbod`, `match_duiding`, het
  bronblok en het resultaat van `get_uwv_vacatures`); het model noemt haar bij een verouderde stand ook in het antwoord.
- Zonder vacatures noemt het UWV-blok de peildatum of de periode van de UWV-catalogus, geen vaste maand.
- `docs/databronnen.md` beschrijft UWV Open Match zoals het is: via data.overheid.nl, CC BY 4.0, vacatures en
  werkzoekenden per beroep(encluster) en regio, wekelijkse momentopnamen tot 16-05-2023, met de reden van UWV en waar
  de actuele kwartaalcijfers staan.

### Mijn gegevens: een lege rij bewijs per antwoord zegt in de export waarom ze leeg is (#1217)
- Een antwoord zonder toolstap gaf in `GET /api/mijn-gegevens/export` een `beurtbewijs`-rij met lege `lineage`,
  `rekenbewijs`, `bronnen` en `figuren`, wat op ontbrekende data leek. Zo'n rij heeft nu de sleutel `reden_leeg` met
  "geen toolstap in deze beurt"; een rij met inhoud krijgt die sleutel niet. De rijen blijven allemaal in de export, en
  `schema_version` blijft 1: er komt alleen een sleutel bij.

### /mcp/ met slash is hetzelfde eindpunt als /mcp (#1215)
- Een MCP-client met `/mcp/` als URL kreeg de app-shell (index.html met 200), of zonder frontend een redirect naar
  `/mcp`. Nu antwoordt `/mcp/` net als `/mcp`, zonder redirect: zonder sleutels in `MCP_API_KEYS` een JSON-404, met
  sleutels 401 zonder geldige sleutel en het MCP-antwoord met een geldige. Een POST door een 307/308 breekt veel
  MCP-clients, daarom twee routes en geen redirect.

### Een CBS-combinatie die niet bestaat, maakt een totaal geen ondergrens meer (#1213)
- Een lege CBS-cel ('.') maakte elk totaal erover een ondergrens, ook als de cel een combinatie is die niet bestaat:
  85424NED kent geen hbo-associate degree binnen het wo, en die cel is in elk jaar leeg. Het Telling-blok zei dan
  "ondergrens" terwijl de som volledig was. Een combinatie van dimensiewaarden die in elk jaar van de geladen tabel leeg
  is, telt nu niet meer als onderdrukte cel: geen Ondergrens-regel, geen noot in de tool-output en geen ondergrens in de
  CSV-kop. Een cel die maar in sommige jaren leeg is, blijft een onderdrukt cijfer en dus een ondergrens.
- Bij een lading van één jaar, of zonder bekende dimensies, valt dat niet te zien: dan blijft elke lege cel onderdrukt.
  Omgekeerd leest een cel die in elk geladen jaar onderdrukt is (een heel kleine gemeente) als een combinatie zonder
  cijfer.

### Arbeidsmarktkaart noemt de echte reden van een weggelaten sector (#1212)
- De galerijkaart van het dashboard Arbeidsmarkt noemde bij een sector zonder label altijd "geen beroepenclusters in de
  sectorindeling", ook als de sector wegviel om te weinig gediplomeerden. De kaart noemt nu de reden uit de cijfers,
  zoals het dashboard zelf.

### Feedback op een vast dashboard wordt bewaard (#1210)
- Feedback op Mijn instelling, Arbeidsmarkt, Landelijk of Opleidingen gaf altijd "Rapport niet gevonden" en werd nooit
  bewaard. Nu wordt ze bewaard als feedback op een dashboard, en meldingen noemen het een dashboard. Feedback op een
  rapport of dashboard van iemand anders blijft geweigerd.

### Dashboards: kaart, voorbeeldinstelling, waardentabel en meldingen bij een onbekende instelling (#1079, #1098, #1101, #1102, #1166)
- De kaart "Locaties in de regio" heeft provinciegrenzen als ondergrond, dus ook een uitsnede binnen het land laat zien
  waar de punten liggen. Instellingen in dezelfde plaats zijn één grotere stip met het aantal ernaast; de tooltip en de
  tekst voor schermlezers noemen ze allemaal, en de ster noemt de andere instellingen in haar plaats. De legenda staat
  onder de kaart en de naam van de eigen instelling past op een telefoon binnen het beeld.
- Zonder gekozen instelling zeggen de dashboards (de galerij en elk vast dashboard) dat Hogeschool Utrecht een voorbeeld
  is, met een knop die Instellingen opent. Met een gekozen instelling, of een instelling in de link, verdwijnt de melding.
- "Toon de waarden" bij de tijdreeksen met procentuele verandering (ingeschrevenen, eerstejaars en gediplomeerden per jaar)
  zet de eenheid achter elke waardekolom ("% verandering ten opzichte van het startjaar"), zodat een gekopieerde tabel in
  een spreadsheet niet voor aantallen doorgaat. Een waarde die op nul afrondt staat in elke waardentabel als "0", niet
  als "-0".
- Een instelling die niet in het DUO-bestand van een dashboard staat (zoals Horizon College), krijgt de melding dat ze
  niet in dat bestand staat en dat de naam daarom niet fout hoeft te zijn. Suggesties komen alleen nog bij een tikfout,
  niet meer met namen die alleen het woord "college" delen.
- Een dashboardlading die langer duurt dan 5 seconden (`DASHBOARD_TRAAG_S`) staat met eindpunt en duur in het log. De
  eerste lading na een start duurt zo'n 10-16 s; een opwarmstap is nog niet gebouwd, de afweging staat in
  `docs/dashboards.md`.

### Cijfers die kloppen: het diploma-gemiddelde, de ROA-editie en de publicatieregel (#1202: #1073, #1091, #1092)
- De arbeidsmarktmatch middelt de gediplomeerden per sector nu over alle drie diplomajaren: een jaar zonder diploma's
  in een sector telt als 0. Eerder deelde het gemiddelde alleen door de jaren met diploma's, zodat de Hogeschool
  Utrecht voor Taal en cultuur op 64 per jaar kwam in plaats van 43 (52 en 76 in twee van de drie jaar). Sectoren die
  er niet elk jaar zijn, krijgen daardoor een lager aanbod en een hogere verhouding (#1073).
- `get_maat` en de MCP-tools `aantallen_per_jaar` en `vergelijk_instellingen` geven bij de publicatieregel nu ook door
  wat het geladen bestand ervan zegt, zoals `get_duo_data` dat al deed: `publicatieregel_status` (bijv. `conflict`
  bij een bestand zonder 4-cellen maar met -1-cellen), `publicatieregel_melding` en `publicatieregel_waargenomen`.
  Zo leest een client de regel '1-4 gepubliceerd als 4' niet meer als waar waar het bestand hem tegenspreekt (#1092).
- De dashboards Arbeidsmarkt en Mijn instelling, `get_roa_benchmark` en de ROA-snippet laden nu de editie van ROA AIS
  2030 die de catalogus de nieuwste noemt: editie 2026 in plaats van 2025. Het SIS-jaar ("SIS 2025") en het thema van
  de prognose komen uit het geladen bestand in plaats van vaste tekst; een editie zonder herkend thema geeft een
  melding in plaats van een lege tabel. Het bronblok van de dashboards, de bronregel in de chat en het venster
  Databronnen noemen dezelfde editie en hetzelfde SIS-jaar. Door editie 2026 verschuiven cijfers, zo is de prognose
  voor bachelors landelijk "redelijk" (was "matig"). In het resultaat van `get_roa_benchmark` heet
  `schoolverlaters_sis_2024` nu `schoolverlaters`, met `editie` en `sis` erbij (#1091).

### Scopegrens voor alledaagse vo-woorden, geen code bij een geweigerde stap, en geen plaatskaart bij een vergelijking (#1076, #1103, #1106)
- "middelbare school", "middelbare scholieren", "brugklas", "gymnasium", "lyceum", "kleuters" en samenstellingen als
  "basisschoolleerlingen" vallen nu buiten de scope, net als "havo" en "basisschool": de catalogus geeft geen mbo- of
  ho-treffers meer en de chat geeft de vaste scope-uitleg. Met het ho of een doorstroomwoord erbij ("van de middelbare
  school naar het hbo", "gymnasiasten na hun diploma") blijft de vraag open. Het Grafisch Lyceum (mbo) telt niet als
  vo-school (#1076).
- Een stap die de scopegrens weigerde (een vo-tabel als 80040NED, een RIO-register zonder sectorfilter) heeft geen
  code meer: geen "Bekijk code" bij die stap, en "geef de code" erna zegt dat die stap geen code heeft in plaats van de
  code van de geweigerde tabel te tonen (#1103).
- "Welke hogescholen in Utrecht hebben de meeste uitval?" en andere vragen over de hogescholen, universiteiten of roc's
  in een plaats krijgen geen kaart "Over welke Utrecht?" meer, die alleen één instelling of de woonplaats bood: de
  vraag gaat direct naar het model, dat de instellingen kan vergelijken. "Hoeveel studenten heeft Utrecht?" houdt de
  kaart (#1106).

### Uitgangspunt, Telling en bronregel één keer en volledig onder het antwoord (#1083, #1097, #1100)
- Een vervolgantwoord heeft nog maar één Uitgangspunt-regel en één Telling-blok, die uit code. Schreef het model zelf
  zo'n regel of blok, dan vervalt dat voor de versie uit code; de historie die naar het model gaat, ook na heropenen,
  heeft ze niet meer, en ze tellen daar ook niet mee voor de tekengrens (#1083).
- Bevat een CBS-tabel voorlopige jaren (Periodestatus "Voorlopig"), dan noemt de bronregel ze: "cijfers 2025/26
  voorlopig", voor "bijgewerkt door CBS". Een tabel met alleen definitieve jaren of zonder status houdt haar regel
  (#1097).
- Geeft ROA voor een regio geen cijfers voor een onderdeel en vallen die terug op landelijk, dan staat die zin als
  vaste regel "**Regio:** …" onder het antwoord, één keer, ook als het model hem al schreef. De zin noemt het onderdeel
  in woorden in plaats van de sleutel: "ROA heeft voor Midden-Utrecht geen cijfers voor schoolverlaters (SIS 2025);
  daar staan de landelijke cijfers." De ROA-bronregel noemt per onderdeel de regio van de cijfers: "schoolverlaters
  (SIS 2025): landelijk, prognose tot 2030: Midden-Utrecht" (#1100).

### Een gedeelde limiet telt een poging niet meer dubbel (#1194)
- Faalde het opruimen van verlopen pogingen nadat een poging al in de database telde (inloggen, berichten, feedback,
  Word-export, `/mcp`), dan telde die poging ook nog in het geheugen van de pod. Dat gebeurt niet meer.
- Een vergrendelde SQLite-database (alleen lokaal en in de tests) is geen storing meer: de poging gaat tot twee keer
  opnieuw, samen hooguit 0,3 s wachten, in plaats van meteen per pod te tellen.
- Is de database echt weg, dan telt elke limiet zoals voorheen tijdelijk per pod: liever een ruimere limiet dan geen
  inlog of bericht meer voor iedereen.

### Downloads: eigen bestandsnamen en een eerlijke fout (#1120, #1124, #1125, #1126)
- Twee tabellen uit één dataset onder één antwoord kregen dezelfde CSV-naam, waarna de browser er `(1)` achter zette. Een
  selectie heet nu na de dataset naar haar groepering ("per STUDIEJAAR", anders "selectie") en een korte code van haar
  selectie; de ruwe lading houdt haar naam (#1120).
- De naam van een rapportdownload (HTML, Markdown en Word) is hoogstens 120 tekens, ingekort op een woord. Een titel van
  270 tekens gaf een naam van 281 tekens, die het bestandssysteem bij het opslaan weigerde (#1124).
- Browser en server gebruiken één regel voor die naam: "Commerciële opleidingen" is overal `Commerciele_opleidingen`
  (voorheen `Commerci_le` in de browser), en een emoji geeft één underscore in plaats van twee. Een gedeeld testbestand
  (`tests/fixtures/bestandsnamen.json`) houdt de twee kanten gelijk (#1125).
- Een CSV van een dataset die niet meer in de catalogus staat (of buiten het profiel valt) geeft een 404 met "Deze dataset
  staat niet meer in de catalogus", niet langer een 502 met "DUO gaf de data niet opnieuw". Een echte storing bij de bron
  houdt de 502, en het herstellen van een gesprek stopt niet meer bij zo'n weggevallen dataset (#1126).

### De privacytekst is op B1 en klopt met de code (#1139, #1140, #1144, #1119, #1184)
- De privacypagina en de popup zijn herschreven in korte, duidelijke zinnen: geen zin boven de 25 woorden (eerst 15 van
  de 66, de langste 51 woorden) en gemiddeld 12,6 woorden per zin. Elk kopje begint met één korte zin, zoals "Na 90
  dagen zonder gebruik verwijderen we een gesprek, na 365 dagen een rapport." Vaktaal als hash, OIDC-state, PKCE en
  toolstappen is weg of uitgelegd, en alle datums staan als "19 oktober 2026".
- "na90 dagen" is weer "na 90 dagen" (#1144), en de tekst noemt je rapporten in plaats van "werkboeken" en een
  dashboardchat die er niet meer is (#1140). De meldingen zeggen nu "Rapport is nog niet geladen" en "Rapport niet
  gevonden", en bij een Word-download van iets dat geen rapport is: "Dit is geen rapport, dus er is geen Word-document
  van te maken."
- De tekst zegt wat "Verwijder al mijn gegevens" laat staan: de tellers van het tokenbudget en de limieten staan onder
  een pseudoniem, zonder accountnaam, en gaan na hoogstens 62 dagen weg. Ook staat erin dat de app geen toegangslog
  schrijft (#1114).
- `docs/privacy.md` noemt de omgevingen waar de nachtelijke opschoning aanstaat zoals de manifests ze zetten: test,
  playground, staging-otc en production-otc, niet meer "niet op productie" (#1119).

### Eén productnaam, de juiste licentie en een knop "Citeer" (#1183: #1094, #1122, #1132, #1245)
- Het product heet overal openEDUdata+ (besluit 26-11-2026). De kop van de rapport-PDF en van een afgedrukt dashboard
  zei "EDUdata"; nu staat daar dezelfde naam als in de metaregel en de voet, en in de Word- en Markdown-export (#1122).
  `/info`, de titel van de API-documentatie (OpenAPI), de titel van de MCP-server en `CITATION.cff` noemen ook
  openEDUdata+ (#1132). De MCP-server houdt zijn technische naam `onderwijscatalogus`, zodat clientconfiguraties
  blijven werken. Onder het icoon van een geïnstalleerde app blijft de korte naam EDUdata+, omdat een telefoon een
  langere naam afkapt.
- De voet van de homepage zegt dat de code onder de EUPL-1.2 valt en dat de getoonde data en teksten de licentie van
  hun bron volgen, bijvoorbeeld CC BY 4.0 bij CBS en UWV. Hij noemde een Creative Commons-licentie voor de hele app,
  wat `LICENSE` en `CITATION.cff` tegensprak. De referentie om de app te citeren heeft nu het jaar, de versie en het
  adres van de app (#1094).
- Naast de kopieerknop van een antwoord met bronnen staat de knop "Citeer". Die kopieert een bronvermelding: per bron
  één regel met dataset, versie en opgehaald op (bij DUO de bestandsversie en md5, bij CBS de inhoudshash en
  "voorlopig" bij voorlopige cijfers), en daaronder "Bewerkt met openEDUdata+ v… (commit …), CEDA/Npuls" met de datum
  (#1245).

### Duidelijkere teksten buiten de chat en de dashboards (#1182: #1109, #1138, #1142, #1148, #1149, #1150)
- De inlogpagina zegt in één alinea wat openEDUdata+ is, voor wie de demo is en wie hem maakt (CEDA, binnen Npuls).
  Wie geen account heeft, vindt er links naar CBS StatLine en DUO open onderwijsdata (#1109).
- Het menu zegt "Dashboards", net als de pagina. Het landelijk dashboard en de arbeidsmarktgrafieken zeggen
  "landelijk" in plaats van "nationaal". Een rapport heet overal "maken": "Maak rapport", "Rapport wordt gemaakt…" en
  de knop "Maak" in de dialoog (#1138).
- De categorieën van de voorbeeldvragen schrijven "en" in plaats van "&" en alleen de eerste letter als hoofdletter:
  "Rendement en diplomering", "Groei en instroom", "Regionale context", "Financiën en personeel" (#1142).
- Het vaste blok op de homepage heet "Wat je kunt" en gebruikt geen vakjargon meer (ETL, matching, ad-hoc,
  geharmoniseerd, black box) (#1148).
- Het venster Databronnen noemt dezelfde bronnen als de welkomsttekst, uit één lijst: nu ook de Onderwijsinspectie en
  wetten.nl (collegegeld). De Studiekeuzedatabase en WOPI staan er alleen als ze in deze omgeving aan staan (#1149).
  RIO telt "bestanden" in plaats van "resources", en elke link zegt wat hij doet, zoals "Bekijk de CBS-catalogus"
  (#1150).

### Teksten en begrippen op de dashboards: Nederlands, één woord per begrip (#1130, #1133, #1134, #1135, #1136, #1137, #1143, #1145, #1146)
- Een hogeschool of universiteit die met heel Nederland vergelijkt, ziet dat ook in de ondertitels: "in heel Nederland" en
  "het landelijke totaal" in plaats van "in de regio" en "benchmark-regio". De diploma's-kop en de grafiek eronder noemen
  dezelfde vergelijkingsgroep.
- Geen Engelse woorden of jargon meer in titels en ondertitels: "Instroom ratio" is "Aandeel eerstejaars", "Match score"
  is "Aansluiting op de arbeidsmarkt" (op de galerij, de pagina en de grafiek), "benchmark peers" is "per instelling",
  "pp" is "procentpunt", "vs." is "tegenover" en "t.o.v." is "ten opzichte van". De sectorgrafiek spreekt van sectoren,
  niet van faculteiten.
- De verhouding gediplomeerden/ingeschrevenen heet "Diploma's per 100 ingeschrevenen" (grafiek, reeks, as en tegel) en
  niet meer rendement; de berekening is dezelfde. Boven de uitleg bij hbo en wo staat "Diploma's per cohort".
- Noten noemen geen datasetcodes of afkortingen meer ("DUO p01hoinges", "85423NED", "TOTAAL MBO", "GEZO", "OBP",
  "XBRL"): de noot bij Landelijk legt in gewone woorden uit waarom het getal van de chat kan afwijken.
- Eén woord en één spelling: "Ingeschrevenen" voor de telling van personen, "beroepencluster", "Regiototaal".
- Elke datum in het bronnenblok staat als "16 mei 2023"; een technische versiecode staat in een tooltip bij de bronlink.
- De voetnoot over onderdrukte cellen is twee zinnen, met de boodschap eerst, en "ten minste" staat met een echte spatie
  voor het getal.

### Toegankelijker met toetsenbord en schermlezer: navigatie, dashboards en dialogen (#1171, #1172, #1173, #1175, #1177, #1178)
- Het hamburgermenu op een telefoon sluit als de focus het verlaat, zodat de focus niet meer onder het open menu valt.
  In de navigatiebalk op desktop weet een schermlezer nu welke pagina actief is.
- Een dashboard openen zet de focus op zijn kop, "Dashboards" terug zet hem op de kaart die open was, en het tabblad
  heet naar het geopende dashboard (bijvoorbeeld "Landelijk — openEDUdata+").
- De losse privacypagina vóór het inloggen heeft een hoofdgebied en een "Naar de inhoud"-link. De drie dialogen met een
  formulier (feedback bij een rapport, algemene feedback, onderzoeksvraag) hebben hun dialoogrol op een omhullend
  element, zoals ARIA vraagt.

### Zijbalk van de chat: koppen met de juiste woorden (#1141, #1176)
- "Suggestie vragen" heet nu "Voorbeeldvragen" en "Gesprek geschiedenis" heet "Eerdere gesprekken". Ze zijn echte koppen
  en de zijbalk heeft de naam "Gesprekken en suggesties", zodat een schermlezer er met koppen en landmarks heen kan
  springen.

### Contrast van invoervelden en dashboardkaarten (#1170, #1174)
- De rand van invoervelden (chatvak, zoeken in gesprekken, instelling kiezen, inloggen, onderzoeksvraag) is donkerder
  en haalt 3:1 in het lichte en het donkere thema.
- "Vast dashboard" en de instellingsnaam op de dashboardkaarten zijn zwarte tekst op Npuls-groen (7,45:1) in plaats van
  witte tekst op een ander groen (2,9:1).

### Rapport: "Afwijking van je vraag" toetst de periode ook zonder grafiek (#1179)
- Een rapport zonder grafiek meldde nooit dat de data later begint dan gevraagd ("vanaf 2010", terwijl de bron in 2011/12
  begint), omdat de periode alleen tegen de tijdas van de grafieken werd getoetst. Heeft het rapport geen grafiek met een
  tijdas, dan toetst code de gevraagde periode nu tegen de schooljaren van de data die het rapport las, en zegt de regel
  dat: "Gevraagd was vanaf 2010; de data loopt van 2011/12 t/m 2024/25." Met een grafiek blijft de regel zoals hij was
  ("de grafieken tonen …"). Kent de store de schooljaren niet, dan komt er geen regel.

### De chat verbindt vanzelf weer na een crash van de server (#1169)
- Viel de server weg zonder netjes af te sluiten (een crash, een node die verdween, een time-out van de ingress), dan gaf
  de chat na een halve minuut op met "Geen verbinding.", ook als de server kort daarna terug was. Nu blijft de app
  daarna elke 30 seconden controleren of de server terug is en verbindt hij zelf, zonder klik. De knop "Opnieuw
  verbinden" blijft voor wie niet wil wachten. Bij te veel open vensters of een geweigerd adres wacht hij nog steeds op jou.

### `GET /api/bronstatus` staat in de API-referentie (#1168)
- `docs/api.md` noemt nu `GET /api/bronstatus` (openbaar, antwoord `{"niet_live": [...]}` met per bron `bron`, `naam`,
  `tekst` en `laatst_live`) en de alias `/api/version` naast `/version`. Een test legt elk pad uit het OpenAPI-schema
  naast `docs/api.md`, zodat een nieuw eindpunt niet weer ontbreekt.

### Dashboards na een herstart meteen snel (#1166)
- Na een start laadt de app de bronnen van de dashboards op de achtergrond, zodat de eerste gebruiker van Mijn
  instelling niet meer 10-23 seconden wacht. De start zelf wacht er niet op. `DASHBOARD_WARMUP=false` zet het uit.

### De API-referentie zegt wat een client ziet bij een geweigerde chatverbinding (#1165)
- `docs/api.md` noemde `4001` ("bij het verbinden") en `4003` als sluitcodes, maar de server sluit in die gevallen vóór
  het accepteren: uvicorn maakt er een HTTP 403 op de handshake van, een Python-client ziet `InvalidStatus` en een
  browser een kale `1006`. De referentie zegt dat nu, en noemt `4001` alleen als sluitcode ná het verbinden, voor een
  actie die een run start. Het gedrag van de server is niet veranderd.

### Een ontbrekende CHAT_SECRET stopt de start met een melding, niet met een traceback (#1164)
- Met `CHAT_USERS` of `OIDC_PROVIDER` en zonder `CHAT_SECRET` weigerde `core/auth.py` bij de import, en de start
  eindigde in een Python-traceback van ± 55 regels platte tekst, ook op `APP_ENV=test` waar het log JSON hoort te zijn.
  `Config.validate()` vangt die weigering nu op en meldt haar zoals de andere configuratiefouten: één logregel
  `Configuration validation failed: CHAT_SECRET moet ingesteld zijn …` (JSON buiten `APP_ENV=local`, leesbaar tekst
  lokaal), exit 1, geen traceback. Hetzelfde geldt voor een ongeldige `SESSION_TTL_HOURS` of `SESSION_MAX_HOURS`.

### Een ongeldige LOG_LEVEL stopt de start met een melding, niet met een traceback (#1163)
- `Config.validate()` controleert nu ook `LOG_LEVEL`. Een waarde buiten `DEBUG`, `INFO`, `WARNING`, `ERROR` en
  `CRITICAL` stopt de start met één logregel (JSON buiten `APP_ENV=local`) die de geldige waarden noemt, in plaats van
  een Python-traceback van ± 50 regels. Kleine letters (`info`) blijven werken, en een lege waarde is `INFO`.
- Een configuratiefout staat daarbij één keer in het log: `validate()` logde elke fout zelf en `server.py` daarna de
  samengevoegde melding.

### API: een onleesbare body geeft de Nederlandse melding van #637 (#1162)
- Een body met ongeldige UTF-8 of JSON die te diep genest is gaf FastAPI's Engelse `400 {"detail": "There was an error
  parsing the body"}`, terwijl gewone ongeldige JSON al de Nederlandse 422 kreeg. Beide krijgen nu dezelfde 422
  "Ongeldige invoer. Controleer de gegevens en probeer opnieuw."

### Geen lege Swagger UI en ReDoc meer (#1161)
- Lokaal, op development en op test bleven `/api/docs` en `/redoc` leeg: ze laadden hun scripts van
  `cdn.jsdelivr.net`, die de CSP blokkeert. De pagina's zijn weg; het OpenAPI-schema blijft op `/api/openapi.json`
  in die omgevingen en is in elke viewer te openen. De CSP is niet versoepeld.

### De SPA-route staat niet meer in het OpenAPI-schema (#1160)
- De route die `index.html` voor elk ander pad geeft, stond als `GET /{full_path}` ("Serve Spa") in
  `/api/openapi.json` en in `/api/docs`. Het is geen API-eindpunt en staat er niet meer in; de app-shell blijft op elk
  onbekend GET-pad `index.html` geven.

### Bestandseindpunten staan in het OpenAPI-schema met hun echte mediatype (#1159)
- `GET /api/data/csv` staat in `/api/openapi.json` nu als `text/csv` en `POST /api/workbooks/{wb_id}/docx` als het
  Word-mediatype (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`), niet meer als
  `application/json`. `GET /api/mijn-gegevens/export` blijft `application/json`, want dat stuurt de route echt, maar
  staat nu als bijlage (binair, met de header `Content-Disposition`) en niet als JSON-object zonder schema. Een
  gegenereerde client probeert het antwoord daardoor niet meer als JSON te lezen.

### Het OpenAPI-schema beschrijft de 422 zoals de API hem geeft (#1158)
- Elke 422 staat in `/api/openapi.json` nu als `{"detail": "<tekst>"}` (schema `Foutmelding`, met de standaardtekst als
  voorbeeld), niet meer als FastAPI's `HTTPValidationError` met een lijst `{loc, msg, type}`. Een uit het schema
  gegenereerde client kon daardoor elke validatiefout niet lezen. `HTTPValidationError` en `ValidationError` staan niet
  meer in `components.schemas`.

### Het OpenAPI-schema noemt de echte versie (#1157)
- `info.version` in `/api/openapi.json` was de FastAPI-standaard `0.1.0`; het is nu de versie die `/version` geeft (de
  release uit het chart, anders `pyproject.toml`). Die versie komt uit één functie, `core.appversie.app_versie`, die ook
  het manifest en de MCP-server gebruiken in plaats van elk een eigen kopie van de leesregel.

### API: een POST, PUT, PATCH of DELETE op een onbekend pad geeft een 404 (#1156)
- Met een gebouwde frontend (productie) gaf elke niet-GET op een pad dat niet bestaat een `405` met `Allow: GET`,
  omdat de catch-alls GET-routes zijn. Een client dacht dan dat het eindpunt bestond, zoals het in #983 verwijderde
  `/api/answer-feedback`. Nu geeft elke methode op een onbekend pad de JSON-404 "Niet gevonden"; een pad dat wel
  bestaat (`POST /health`, `DELETE /api/config`) houdt zijn 405.
- `tests/test_antwoordfeedback_weg.py` bouwt de app nu expliciet zonder en met een gebouwde frontend, zodat de test
  niet meer afhangt van of `frontend/dist` er staat.

### Een mislukte databasestart noemt de oorzaak in het log (#1155)
- De ERROR-regel `Failed to initialize database` noemde alleen het type en een hash, dus een pod in CrashLoopBackOff
  vroeg om `LOG_LEVEL=DEBUG` (dat zet ook vraag- en antwoordtekst in het log). Nu staat er een vaste, veilige oorzaak:
  `psycopg2 ontbreekt: installeer het met uv sync --extra postgres`, verbinding geweigerd, time-out, hostnaam onbekend,
  authenticatie mislukt, database bestaat niet, ongeldige URI, TLS-verbinding mislukt, of bij SQLite het pad dat niet
  te openen of te beschrijven is. Host, poort, gebruiker, wachtwoord en databasenaam staan er nooit in; de fouttekst
  zelf blijft op DEBUG. Een fout zonder herkenbare categorie houdt type en kenmerk.

### API: een onverwachte fout geeft een Nederlandse JSON-500 met fout-ID en security-headers (#1154)
- Een uitzondering die een REST-route niet afving gaf een kale `text/plain` "Internal Server Error", zonder
  security-headers en zonder `Cache-Control: no-store`, met een traceback van ± 125 regels in het log. Het antwoord is nu
  een 500 in JSON met dezelfde vaste tekst en hetzelfde fout-ID als in de chat, en draagt de headers van elk ander
  `/api`-antwoord.
- Het log krijgt op ERROR één regel met fout-ID, het pad van de route, het type en een kenmerk van de uitzondering
  (geen tekst, die kan bij PostgreSQL host en databasenaam bevatten); de traceback staat onder hetzelfde ID op DEBUG.

### Tijdstempel in het JSON-log met tijdzone (#1153)
- De tijdstempel van elke JSON-logregel is nu het moment van de regel zelf, met zone (`2026-11-20T14:20:36.500852+00:00`).
  Voorheen stond er UTC zonder zone-aanduiding, die een logplatform als lokale tijd las; de regels leken zo een uur
  uit de pas met de tekstregels. `datetime.utcnow()` (verouderd sinds Python 3.12) is uit de code.

### Taalfouten in de toolbeschrijvingen hersteld (#1151)
- De beschrijvingen die een MCP-client (en het model) bij `tools/list` ziet, zeggen nu "één specifieke dataset" (was
  "specifiek dataset"), "Vergelijk 2 tot 8 instellingen" (was "twee tot 8") en noemen niet meer "deze chat" in een
  koppeling zonder chat: de telling zegt "hier te raadplegen" en de toelichting bij het resultaat idem. De foutmelding van
  `vergelijk_instellingen` gebruikt dezelfde schrijfwijze. Een test legt de teksten vast.

### Foutmeldingen in de chat: gewone woorden, een vervolgstap en geen "ander model" zonder keuze (#1147, #1167)
- De meldingen noemen niet meer "het model", "de API" en "de beheerder". "De assistent is nu niet beschikbaar" en
  "Het antwoord kon niet worden gemaakt" houden het fout-ID en sturen je naar Geef feedback: noem daar dit ID.
- "Of kies een ander model" staat er alleen nog als je er een kunt kiezen. Op test en playground, met één model en zonder
  keuzelijst, stelde de melding een keuze voor die er niet was.

### Een mislukt verzoek in een dialoog zegt wat er misging en wat je kunt doen (#1131)
- Feedback versturen, rapportfeedback, een titel opslaan, de Word-download en het opslaan van een rapport op de server
  toonden bij een fout de Engelse tekst van de browser of een statuscode ("Failed to fetch", "API 500", "Unauthorized").
  Nu staat er in het Nederlands wat er misging en wat je kunt doen: de verbinding controleren, opnieuw inloggen of het
  over een minuut opnieuw proberen. Een tekst die de server zelf voor je schreef, blijft staan.

### API: een tijdstempel buiten 64 bit geeft een 422 in plaats van een 500 (#1129)
- Een `timestamp` in `PUT /api/conversations/{id}` of een `before_ts` in `GET /api/conversations` buiten het bereik
  van een 64-bits geheel getal gaf een `OverflowError` bij de databasebinding en dus een kale 500. Beide hebben nu die
  grens (-2^63 tot en met 2^63 - 1) en krijgen daarbuiten de Nederlandse 422 van #637. Een gewone tijdstempel in
  milliseconden blijft werken.

### API: een object of lijst in een tekstveld van een werkboek geeft een 422 (#1128)
- `PUT /api/workbooks/{id}` met een object of lijst in `title`, `description`, `instelling`, `htmlContent` of
  `createdAt` (of een andere vorm dan een object in `dashboardSpec`) gaf een kale 500 bij de databasebinding. Die velden
  zijn nu getypt, zodat zo'n body de Nederlandse 422 van #637 krijgt en niets in het log zet.

### Een Word-rapport draagt de eigenschappen van het rapport, niet van het sjabloon (#1121)
- Aanmaak- en wijzigdatum van het gedownloade Word-document zijn het moment van renderen (UTC), en auteur en "laatst
  gewijzigd door" zijn de opsteller uit het rapport; zonder opsteller blijven ze leeg. Eerder stond er de datum van het
  sjabloon (18-11-2026) en de toolnaam, zodat een rapport in Verkenner of een documentbeheersysteem op de verkeerde datum
  stond. De opmaak van het Npuls-sjabloon verandert niet.

### De herkomst van een rapport noemt de commit, niet alleen de appversie (#1123)
- De verantwoordingsregel van een rapport (en van de gespreksexport) toont achter de appversie de korte commit van de
  build, bijvoorbeeld `app 2.8.0 (commit 7d3488aa)`, dezelfde als in `/version`. Test volgt main met een open range, dus
  twee builds met dezelfde versie waren in een rapport niet uit elkaar te houden. Word en Markdown nemen de regel
  ongewijzigd over. Zonder `GIT_COMMIT` (lokaal) blijft de regel zoals ze was, zonder "onbekend".

### Een afgedrukt dashboard heeft een kop met naam, instelling, datum en productnaam (#1127)
- "Afdrukken of als pdf bewaren" op een vast dashboard begint nu met dezelfde Npuls-printkop als de rapport-PDF: het
  logo met "openEDUdata+", de naam van het dashboard, de instelling en "Afgedrukt op" met de datum van het afdrukken (niet van
  het openen van de pagina). Een geprinte dashboard-PDF is zo te dateren en te herleiden. Op het scherm verandert niets.

### Limieten: de teller staat onder een HMAC en de privacytekst noemt hem (#1117)
- Met PostgreSQL telt de rate limiter in `rate_limit_hits` onder de kale SHA-256 van de sleutel: bij het inloggen
  `<gebruikersnaam>|<IP-adres>`, bij `/mcp` het IP-adres, bij chat en feedback de gebruikersnaam. Een e-mailadres is met
  één hash terug te rekenen, een IPv4-adres met hooguit 2^32 pogingen. De sleutel is nu een HMAC met een servergeheim
  (`core/pseudoniem.py`, hetzelfde als bij `tokengebruik`, met het domein `ratelimit`).
- Rijen onder de oude sleutel verlopen binnen het venster van de limiet (hoogstens tien minuten); eenmalig begint elke
  teller opnieuw.
- De privacytekst, in de app en in `docs/privacy.md`, noemt de tellers: wat erin staat, onder welke sleutel en hoe lang.

### SQLite: verwijderde gesprekstekst staat ook niet meer op schijf (#1116)
- Na het verwijderen van een gesprek, van al je gegevens of na de nachtelijke opschoning stond de volledige berichtenlijst
  nog leesbaar in het SQLite-bestand: SQLite maakt vrijgekomen pagina's niet leeg. Dat is alleen de lokale terugval (SDP
  draait op PostgreSQL), maar wie de app op een laptop draait en gegevens "definitief" verwijdert, hield ze op schijf.
- Elke SQLite-verbinding zet nu `PRAGMA secure_delete=ON`, en na elke wijziging leegt de app het `-wal`-bestand (zonder te
  wachten op een lezer die nog bezig is). Een test zoekt de tekst als bytes in het databasebestand en de `-wal`, ook met
  een tweede verbinding open.
- De privacytekst in `docs/privacy.md` zegt wat de app doet; de back-ups van de beheerder blijven erbuiten.

### Verwijder al mijn gegevens: ook de lijst van recent bekeken gesprekken in de browser gaat weg (#1115)
- De verwijderdialoog zegt "Ook de kopie in deze browser gaat weg", maar `openEDUdata_recent` (recent bekeken gesprekken
  en rapporten, favorieten; #603) bleef staan. Het zijn alleen ID's, maar ze verwijzen naar gesprekken die niet meer
  bestaan en verraden op een gedeeld apparaat dat er met dit account is gewerkt. Na een geslaagde verwijdering wist de
  app de lijst nu ook (`wisRecent`), en de open lijsten in de chat en op `/rapporten` lopen leeg.
- Uitloggen laat de lijst staan zoals in #603; de privacytekst noemt het verschil.

### Uvicorn-regels als JSON en geen toegangslog meer (#1152, #1114)
- Buiten `APP_ENV=local` zijn ook de start-, stop- en foutregels van uvicorn JSON, niet meer platte tekst tussen het
  JSON-log (een logaggregator kon die niet lezen). Een onafgevangen fout is één JSON-regel met de traceback in het
  veld `exception`. Lokaal blijft de leesbare tekstvorm.
- Het toegangslog van uvicorn is uit. Het schreef per verzoek het client-adres met poort en het volledige pad met
  gespreks- en werkboek-ID's, en koppelde zo een gesprek aan een bezoeker; de privacytekst ("Het logboek": alleen
  tijdstippen, toolnamen en het model naast lengte en hash) klopt nu weer.

### Opschonen: ook tokengebruik, intrekkingen en limietpogingen (#1113)
- `python -m persistence.opschonen` (de nachtelijke CronJob) ruimt nu ook `tokengebruik` ouder dan 62 dagen op, en
  verlopen rijen in `revoked_tokens`, `revoked_users` en `rate_limit_hits`. De samenvatting noemt hun aantallen en
  `--droog` telt ze met dezelfde voorwaarden zonder te verwijderen.
- Tot nu toe gebeurde dat alleen bij het starten van de app en bij uitloggen of intrekken: op een pod die weken niet
  herstart (playground pint een release) en waar niemand uitlogt, bleven rijen langer staan dan de 62 dagen uit de
  privacytekst (AVG art. 5 lid 1 sub e). De voorwaarden staan nu op één plek (`db.verlopen_staat`), voor de start en voor
  de nachtelijke taak.

### Tokengebruik: de sleutel is een HMAC met een servergeheim, geen kale hash (#1112)
- `tokengebruik` bewaarde het verbruik per account onder de kale SHA-256 van de accountnaam, met SRAM een e-mailadres:
  wie de database of een back-up had, bevestigde met één hash of iemand de app gebruikte. De sleutel is nu een HMAC met
  een servergeheim (`core/pseudoniem.py`, afgeleid van `CHAT_SECRET`, met het domein `tokengebruik` erbij).
- De rijen onder de oude sleutel gaan bij de eerste start weg (de kale hash is niet naar de nieuwe om te zetten zonder
  de accountnamen): de dag- en maandteller beginnen eenmalig opnieuw. Wie `CHAT_SECRET` roteert, zet de tellers ook op
  nul.
- Buiten `local` waarschuwt de start als `CHAT_SECRET` leeg is (alleen een openbare demo zonder login komt daar).

### Chat: onder een verduidelijkingskaart uit code staat geen modelnaam (#1111)
- De kaart die code stelt ("Over welke Utrecht gaat je vraag?", een maatvraag) noemde "Antwoord van <model>" onder een
  tekst die het model niet schreef. Het label staat er nu alleen onder een kaart die het model zelf maakte.

### Chat: geen ruwe markdown in een controlemelding en in de eerdere versie van een antwoord (#1110)
- Een "Let op"-reden die een zin uit het antwoord citeert, toont de opmaak van het model niet meer als sterretjes
  (`**92.600**` wordt 92.600). De melding is platte tekst; het model zelf krijgt de tekst zoals hij was.
- De eerdere versie onder "Eerste versie van dit antwoord is aangepast na controle" wordt als opgemaakte tekst getoond,
  zoals het antwoord zelf.

### Chat: de kopieerknop neemt de controlemelding mee (#1108)
- Haalde de controle een zin uit het antwoord, dan stond onder het antwoord "Let op: …", maar de kopie had alleen de
  tekst en de bronnen. De gekopieerde tekst bevat nu elke melding als "Let op: …", vóór de bronnen; bij een ingehouden
  antwoord dus ook de redenen.

### Chat: na het schrappen van ongedekte getallen blijft geen antwoord met alleen een bronregel over (#1107)
- Haalt de controle de zinnen met een getal weg dat niet in de opgehaalde data staat, en blijft er alleen een
  `Bron:`-regel, een Bronnen-sectie of een kopje over, dan houdt de app het antwoord in, met de redenen. Eerder bleef
  zo'n bronregel staan als enig antwoord, met een tabel als bron die de cijfers niet bevatte.
- Een `Bron:`-regel telt bij het tellen van wat wegvalt en wat blijft als één regel, ook als er een puntkomma in staat.

### Een lokale build meldt zich niet meer als de release (#1105)
- Zonder `APP_VERSION` (lokaal, `make dev`, de MCP-server via stdio) gaf `/version` de versie uit `pyproject.toml`, dus
  code die honderden commits na de laatste tag lag heette "2.8.0", net als playground. Het label is nu
  `<pyproject>+dev.<korte commit>` (`2.8.0+dev.5e29298b`; zonder git of repo `2.8.0+dev`). Met `APP_VERSION` verandert
  er niets: `version` blijft de chartversie = de tag, `commit` de gebouwde commit en `catalogus` de volledige commit.
- MCP `serverInfo.version` (HTTP en stdio) en het `app`-veld in het manifest van een rapport gebruiken hetzelfde label,
  via één functie (`core/appversie.py`) in plaats van drie kopieën van de pyproject-terugval.

### `from onderwijsbronnen.cbs import data` blijft de functie na een catalogusaanroep (#1104)
- De catalogusbestanden van CBS stonden in het subpakket `onderwijsbronnen.cbs.data`, dezelfde naam als de functie
  `data`. Zodra iets in het proces de catalogus laadde (`catalog()`, `catalog_manifest()`, `normaliseer_bron_id`,
  `onderwijsbronnen.catalogus()`), overschreef het geïmporteerde subpakket het attribuut `cbs.data`: een CBS-snippet
  na de README-controleregel gaf `TypeError: 'module' object is not callable`.
- De map heet nu `onderwijsbronnen/cbs/catalogusdata/`. Publieke namen veranderen niet; wie de bestanden rechtstreeks
  via het pad las, vindt ze onder de nieuwe mapnaam. Een test per aanroep en een mapnaamcontrole leggen het vast.

### De melding bij een weggelaten tabelrij noemt de rij (#1099)
- Valt een tabelrij weg omdat een getal erin niet in de opgehaalde data staat, dan zei de melding alleen "Zinnen met een
  getal … zijn weggelaten". Bij een jaartabel verdween zo stil het nieuwste jaar, met de juiste getallen van de andere
  kolommen. De melding zegt nu "Tabelrijen met een getal … zijn weggelaten (rij: 2025/26)", met de eerste cel van elke
  weggelaten rij (hoogstens vijf, daarna "en N andere"). Vallen zinnen én rijen weg, dan staat er "Zinnen en tabelrijen";
  vallen alleen zinnen weg, dan blijft de melding zoals ze was.

### Catalogus: de details van een vo-contexttabel dragen het etiket (#1096)
- `dataset_details` van een vo-contexttabel (85379NED, 85566NED en de andere acht) geeft nu hetzelfde veld `context`
  als de zoektreffer: "vo-context voor vervolgonderwijs: leerlingen in het voortgezet onderwijs (ook vavo en vsv), geen
  mbo- of ho-studenten". Eerder stond dat alleen bij een zoektreffer, terwijl een direct dataset-ID zonder zoekpoort
  laadt en een MCP-client vaak meteen de details vraagt.

### Catalogus: een zoekterm over po of vo is altijd out_of_scope, ook met treffers (#1093)
- `search_catalog` toetste de po/vo-scope alleen als de zoektocht niets vond. Een zoekterm als "basisonderwijs
  leerlingen", "leerlingen voortgezet onderwijs", "havo vwo eindexamen" of "vo examens" gaf daardoor mbo- en
  ho-tabellen zonder scope-melding, in de chat en aan een MCP-client. Nu geeft elke zoekterm die po, so of vo noemt
  zonder mbo, ho of doorstroom erbij `out_of_scope`, vóór er gezocht wordt.
- "doorstroom havo hbo" en "doorstroom vmbo mbo" blijven een gewone zoekvraag met de gelabelde vo-contexttabellen. Zoekt
  het model in een beurt op "havo" terwijl de vraag van de gebruiker over het hbo gaat, dan blijft het ook een zoekvraag.

### Een herkansing komt niet bovenop het stappenbudget (#1090)
- Een vraag die haar stappenbudget opmaakte en daarna een controle faalde, kreeg een herkansing met een volledig nieuw
  budget en alle tools: de kosten en de tijd van één vraag konden zo verdubbelen. Het budget geldt nu voor de hele vraag:
  de herkansing krijgt hooguit wat er van het budget over is, en na een afrondronde of een op budget geen tools meer.
  Een herkansing binnen het budget werkt zoals voorheen.

### Rapport: het definitieblok noemt de koepel van de sector, niet altijd de Vereniging Hogescholen (#1089)
- De slotzin van "Vergelijken met eigen cijfers" verwees bij elk rapport naar de Vereniging Hogescholen, ook bij een
  rapport over mbo-studenten. Nu noemt code de koepel van de sectoren waarover de data van het rapport gaat: de MBO Raad
  bij mbo, de Vereniging Hogescholen bij hbo, Universiteiten van Nederland bij wo. DUO's hoger onderwijs gaat over hbo en
  wo, dus noemt de zin beide; een rapport over meer sectoren noemt alle betrokken koepels. Kent de catalogus de sector
  niet, dan noemt de zin geen koepel en blijft de rest van de zin staan.

### "Stop genereren" werkt ook tijdens een lopende tool (#1087)
- Een stop tijdens een toolstap kwam pas bij de gebruiker aan als de tool klaar was: bij een analyse die tot de
  sandboxgrens rekende bleef de knop tot 10 seconden staan en rekende het script door. Nu eindigt de beurt direct als
  gestopt en wordt het rekenproces van de analyse beëindigd. Een stap die nog liep staat daarna als "Gestopt" in de
  redeneerkaart in plaats van te blijven pulseren.
- Tot de server de run beëindigt, heet de knop "Stoppen…". Een bronaanroep kan niet worden afgebroken: die loopt op de
  achtergrond af en zijn uitkomst gaat verloren.

### Een vervolgvraag in een heropend gesprek krijgt na een herstart zijn data terug (#1086)
- Na een herstart van de server stond een heropend gesprek met grafiek en bronnen wel in de zijbalk, maar een vervolgvraag
  die data van de vorige beurt nodig had, kreeg geen data: het antwoord kwam kaal, zonder Bronnen, Telling en citaties,
  en ook de bronregel in het bewijs van dat antwoord ontbrak. De chat haalt de data van het gesprek nu vóór de beurt terug
  uit het bewaarde recept, met de melding dat de bron intussen kan zijn gewijzigd. Lukt dat niet, dan meldt de chat dat
  de data niet meer beschikbaar is en gaat de beurt door.

### De melding "Dataset … bestaat niet" noemt het hele ID, ook met een streepje (#1085)
- De controle op dataset-ID's stopte bij een streepje: bij "Zie ook DUO-bestand p09mbo-fantasie" meldde ze "Dataset
  p09mbo bestaat niet", een ander ID dan in de tekst stond. Ze noemt nu het ID zoals het er staat. Een bestaand ID met
  een woord erachter ("p01hoinges-bestand") blijft het bestaande ID, en leestekens erachter ("p01hoinges,") geven nog
  steeds geen melding.

### Een verzonnen dataset-ID houdt het antwoord in; een ID dat de vraag of een tool noemde niet (#1084, #1088)
- Noemde het model een dataset-ID dat niet in de catalogus staat als bron ("Volgens CBS-tabel 85999NED …"), dan bleef
  dat na een mislukte herkansing in de lopende tekst staan, met alleen een "Let op". De controle is nu hard: blijft zo'n
  ID staan, dan houdt de app het antwoord in, net als bij een verzonnen getal.
- Een ID dat de gebruiker zelf noemde (de vraag of een eerder bericht) of dat een toolresultaat in deze beurt noemde,
  telt niet als verzonnen. Zegt het antwoord terecht dat "CBS-tabel 99999NED niet in de catalogus staat", dan krijgt het
  geen "Let op" en geen herkansing meer. Dezelfde regel geldt voor de controle op een rapport (de bronnen van de run).

### Vervolgvragen onder een antwoord kloppen met het antwoord (#1080, #1081, #1082)
- De periodestatus ("voorlopig", "definitief") staat niet meer als subgroep in de vervolgvraag: die hoorde bij het
  geciteerde jaar, niet bij het jaar of de reeks waar de vraag over gaat. Een echte subgroep ("vrouwen") blijft.
- Een jaar dat het antwoord al noemt komt niet terug als vervolgvraag, ook niet als het pas in een latere citatie van
  dezelfde maat staat.
- Een aantal uit een vaste maat (bijv. mbo-studenten landelijk) geeft "Hoeveel mbo-studenten waren er in …?" in
  plaats van "Hoe hoog was mbo-studenten in …?"; de citatie van zo'n getal noemt nu ook de eenheid.

### Rapport: cijfers uit `get_mbo_indicatoren` worden niet meer geweigerd (#1077)
- Een rapport over het diplomaresultaat of de vsv van een mbo-instelling werd altijd geweigerd ("Deze percentages staan
  niet in de opgehaalde data"), ook als de chat de getallen letterlijk uit `get_mbo_indicatoren` had. Die tool legt niets
  in de store, dus telde de rapportcontrole haar uitvoer niet als bewijs. Nu bewaart de sessie die uitvoer als bewijs (zoals
  het rekenbewijs van `compute_kpi`), met het nummer van de vraag waarbij ze ontstond. De controle telt de getallen erin,
  het rapportmodel ziet de uitvoer in zijn prompt, en een getal dat er niet in staat blijft geweigerd.
- De bronregel van de mbo-indicatoren ("DUO · Indicatoren per instelling (jaardocument mbo), editie …, peildatum …")
  staat onder Bronnen als het rapport een getal uit die uitvoer noemt.
- De checklist bij "Genereer rapport" toont een beurt met alleen die tool nu, met haar bron, en het bewijs gaat alleen mee
  als de gebruiker die beurt aanlaat. Bij heropenen volgt het nummer van de vraag de plaats van het antwoord.

### Tabellen en genummerde lijsten in de conclusie van een rapport (#1075)
- Een tabel in de conclusie (`| Sector | Instroom |` met een `|---|---:|`-regel eronder) staat in de viewer, de
  HTML-download en de PDF nu als echte tabel, met randen, een vette kop en de uitlijning uit de scheidingsregel; op een
  telefoon scrolt een brede tabel binnen de kaart, en in de PDF breekt geen rij over twee pagina's.
- Genummerde regels (`1.` of `1)`) worden een genummerde lijst, `-`/`*`-regels een opsomming; er staat geen los
  opsommingspunt meer buiten een lijst.
- De Markdown-download en "Download als Word" lezen de nieuwe HTML: de Markdown krijgt de pipetabel en de lijstregels
  terug, Word dezelfde tabel en punten als voorheen. Een ouder rapport leest zoals het las.

### Mijn gegevens: het tokengebruik gaat mee in de export en het verwijderen, en zonder login geen export (#1074, #1118)
- "Verwijder al mijn gegevens" wiste het tokengebruik per dag niet (`tokengebruik`, #678): het staat onder een
  pseudoniem van de accountnaam (#1112), niet onder `username`, en viel zo buiten het verwijderen en de export. Nu
  verwijdert het verwijderen die rijen in dezelfde transactie, met een aantal `tokengebruik` in `verwijderd`; de dag-
  en maandteller van het account beginnen daarna opnieuw.
- De export heeft een lijst `tokengebruik` met per dag `dag` en `eenheden`, op volgorde van de dag, zonder het
  pseudoniem. Alleen een sleutel erbij: `schema_version` blijft 1.
- Zonder login (iedereen is de gedeelde `gast`) antwoordt `GET /api/mijn-gegevens/export` nu 404, zoals het
  verwijderen al deed: de export van `gast` bevatte het werk van alle bezoekers. De instellingen tonen de knop
  "Exporteer al mijn gegevens" dan niet meer. Een demo met `ALLOW_ANONYMOUS=true` heeft zo geen export.
- De privacytekst in de app en `docs/privacy.md` noemen het tokengebruik bij wat de export bevat en wat het
  verwijderen wist.

### Een mislukte toolstap staat niet meer groen in de redeneerkaart (#1072)
- Een opvraag van een onbekende CBS- of DUO-tabel, een vaste maat voor een onbekende instelling, een KPI over een kolom
  die niet bestaat en een analyse die de tijdgrens haalde stonden als geslaagd ("CBS data opgehaald", "KPI berekend",
  "Analyse uitgevoerd"), met eronder een codefragment dat de mislukte aanroep herhaalde. Nu staan ze rood met een eigen
  melding ("CBS-opvraag mislukt", "KPI-berekening mislukt", "Analyse mislukt") en zonder codefragment. Ook een andere
  stap met een gecodeerde bronfout ("Stap mislukt") staat niet meer groen.

### Een gedeelde dashboardlink toont dezelfde instelling, en Mijn instelling begint met de kerncijfers (#1071, #1078)
- Een vast dashboard openen zet de instelling in de link (`/dashboards?id=…&instelling=ROC+Midden+Nederland`). Wie die
  link opent, ziet het dashboard van die instelling, ook zonder of met een ander profiel; het eigen profiel verandert
  daar niet door. Terug naar de galerij haalt de instelling weer uit de link (#1071).
- Mijn instelling toont de kerncijfers nu bovenaan, vóór de kaart "Locaties in de regio": de eerste tegel staat op
  het eerste scherm, op mobiel en desktop, en een afdruk begint ook met de kerncijfers (#1078).

### Catalogus: de periode van een CBS-tabel loopt niet meer achter op de tabel (#1070)
- Bij 47 actuele CBS-tabellen eindigde de periode in de catalogus een of meer jaren vóór de laatste periode van de
  tabel zelf: 85776NED stond op "2006/'07-2022/'23" terwijl de tabel tot 2023/'24 loopt. De periode staat in de
  zoektreffer, op de Databronnen-pagina en in antwoorden die haar noemen.
- De wekelijkse controle haalt nu naast de wijzigingsdatum ook de periodetekst bij CBS. Zegt CBS de tekst zelf niet
  bij (85566NED noemt 2024/'25 terwijl de tabel tot 2025/'26 loopt, 85379NED begint volgens de tekst in 2021/'22 maar
  in de tabel in 2011/'12), dan volgt de tekst de perioden van de tabel.
- `perioden_verouderd` in `/version` telt nu ook een actuele tabel waarvan de periodetekst achterloopt, en een test
  over de hele catalogus faalt bij een verschil.
- De periode van de vo-contexttabellen in `docs/databronnen.md` volgt de catalogus; een test bewaakt dat.

### Een mbo-instelling met meer instellingscodes telt in de chat en via MCP over alle codes (#1069)
- `get_maat` `mbo_studenten_instelling` en de MCP-tools `aantallen_per_jaar` en `vergelijk_instellingen` telden bij een
  instelling met twee DUO-codes alleen de eerste: Curio (21CY en 25LX) kreeg 901 studenten in 2025/26 in plaats van
  15.288. Nu tellen ze over alle codes, net als het dashboard Mijn instelling, en vraag je met de naam of met een van
  de codes, dan krijg je dezelfde reeks.
- Het recept en het bewijs noemen beide codes als filter (`INSTELLINGSCODE: ["21CY", "25LX"]`); de MCP-uitvoer noemt
  ze onder `instelling.instellingscodes`. Instellingen met één code houden dezelfde uitkomst.

### Een schooljaar gevolgd door een aantal houdt een juist antwoord niet meer in (#1068)
- De getalcontrole las in "was in 2025/'26 475.550" het getal "26 475.550" (het jaarsuffix plakte aan het aantal, sinds
  de spatie als duizendtalscheiding telt), zodat een juist antwoord de herkansing in ging en daarna werd ingehouden of
  een juiste zin wegviel. Het suffix van een schooljaar (`2025/26`, `2025/'26`) hoort nu niet meer bij het getal erna:
  de controle leest 475.550. "378 490" blijft één getal.

### Een verduidelijkingsvraag zonder vraag of opties geeft geen lege kaart meer (#1067)
- Riep het model `clarify_scope` aan met kapotte of onvolledige argumenten (ongeldige JSON, geen `vraag`, minder dan twee
  `opties`), dan eindigde de beurt toch en zag de gebruiker een lege bubbel. Nu krijgt het model dezelfde terugmelding
  als bij elke andere tool en gaat de beurt door; alleen een kaart met een vraag en minstens twee opties eindigt de beurt.

### Ruimer tokenbudget op test
- Op de testomgeving geldt per account 6 mln per dag en 60 mln per maand (was de standaard 1,5 en 15 mln), omdat het
  gedeelde account `demo` voor het team, demo's en live audits snel aan zijn dagbudget zat. Playground en productie
  houden de standaard.

### Lokaal testen zonder API-sleutel met het nepmodel (#1065)
- Met `MODEL=mock/default` (of `mock/tekst`) draait de chat lokaal zonder providersleutel: vraag, toolstappen, antwoord
  en rapport werken met de echte app en toollaag, alleen het model geeft vaste antwoorden. De model-picker toont de
  scenario's.
- Alleen voor `APP_ENV` `local` en `development`; op test, playground en productie start de app niet met een
  `mock/`-model, ook niet via `AVAILABLE_MODELS` of `USER_MODELS`.
- Een Playwright-test (`tests/e2e/mock-llm.spec.js`) loopt de hele chat met het nepmodel door, in CI zonder secrets.

### Ongeldige invoer bij opslaan en inloggen geeft 422 in plaats van een serverfout (#1064)
- Een gesprek opslaan zonder titel, tijdstip of berichten, of met een verkeerd type (een tijdstip als tekst, berichten
  die geen lijst van objecten zijn), geeft nu de Nederlandse melding "Ongeldige invoer" (422) in plaats van een 500.
- Hetzelfde geldt voor een werkboek waarvan de berichten of figuren geen lijst zijn, en voor inloggen of het token
  verversen met een gebruikersnaam, wachtwoord of token dat geen tekst is. Een leeg token blijft "Token ontbreekt".

### Herlaadmeldingen noemen de dataset, niet de interne key (#1063)
- Kwam data na een herstart niet terug (een eigen berekening, een selectie op een stap die niet is bewaard, een
  onbruikbaar recept), dan noemde de melding in het rapport en bij de CSV-download de interne key
  (`duo:p01hoinges:0:analyse:1`). Nu staat er de stap en de catalogustitel van de dataset: "Stap 'eigen berekening
  (run_analysis)' op de data van '<titel>' wordt niet automatisch opnieuw uitgevoerd." Zonder bekende titel staat er
  "de data". De key staat alleen nog in het log.

### Docker-build zonder recursieve chown (#1062)
- De runtime-stage geeft de bestanden bij het kopiëren aan `appuser` (`COPY --chown`) in plaats van met `chown -R /app`
  aan het eind. Die stap duurde op de CI-runner 650 s van een build van 13,5 min en zette elk bestand nog eens in een
  eigen laag. Eigenaar en rechten blijven gelijk.

### Rapport downloaden via één knop met de formaten (#1061)
- Een geopend rapport toont op desktop één knop **Downloaden** in plaats van vier knoppen naast elkaar. Het paneel
  eronder heeft HTML, Markdown, Word en "Opslaan als PDF"; feedback blijft een eigen knop. Escape of een klik ernaast
  sluit het paneel. Op een telefoon blijven de formaten in het ⋯-menu.

### Chat: een nieuwe opleiding in de Studiekeuzedatabase heet niet meer "geen DUO-rij" (#1060, #1015)
- De Studiekeuzedatabase toont het aanbod van het komende studiejaar, DUO telt het vorige. Koppelt `koppel_data` de
  twee op brin en CROHO, dan zoekt de app voor een opleiding zonder DUO-rij in RIO op of ze na de DUO-peildatum begint.
  Zo heet HBO-ICT bij Avans (30020) nu "nieuw per 1-9-2026, nog niet in DUO 2025", in plaats van een opleiding die in
  DUO ontbreekt.
- De voorganger staat erbij met zijn eigen aantal uit DUO (bij Avans Informatica, 34479: 928), en wordt nooit bij de
  nieuwe opleiding opgeteld. Een opleiding die doorloopt, zoals Technische Informatica (34475), is geen voorganger.
- De reden staat per rij in de nieuwe kolom `koppelreden` en in het toolresultaat (`opvolgers`); het model formuleert
  alleen. Geeft RIO geen antwoord, dan blijft het "geen DUO-rij" en zegt de koppeling dat het niet is nagegaan.
- `onderwijsbronnen.rio` heeft `onderwijslicenties` en `met_erkenning` (de licenties van een instelling op een
  peildatum, met hun CROHO-code en onderdeel), en `related` volgt nu de next-links van RIO.

### Discovery meldt al afgewezen CBS-tabellen niet meer elke week (#1059)
- `cbs:discovery` kent nu een lijst `BEOORDEELDE_TABEL_IDS` met per tabel de reden van afwijzing. Zo'n tabel staat in
  het rapport onder `uitgesloten`, niet meer onder `nieuw_voor_review`. Erin: `83861NED` (bevolking Caribisch
  Nederland) en de vijf SES-tabellen per wijk (`85163NED`, `85539NED`, `85900NED`, `86092NED`, `86296NED`), op 21-10 en
  in #1056 afgewezen. Op de sweep van 18-11 zakt het aantal actieve tabellen voor review van 6 naar 0.
- `docs/operatie.md`: wie een discovery-issue afhandelt, zet afgewezen tabellen in de lijst.

### Zware frontendtests met een eigen tijdsgrens in CI (#1058)
- Zes tests die op een volle CI-runner over de standaardgrens van 5 s liepen, krijgen een eigen tijdsgrens van 30 s:
  `basiskaart`, `rapportGrafieken` (grenzen van de server), `dashboardRatio` (ratio-KPI), `reportFrame` (de hele
  `it.each`), `verstuurControle` (volle chat) en `dashboardMiniatuur` (gedeelde lading). De globale grens blijft 5 s.

### Een bron die niet live is, staat bij het openen van de app (#1057)
- De app meet elke twee minuten vanuit de pod of CBS, DUO, RIO, UWV en de inspectie antwoorden. Antwoordt een bron niet
  (ook niet bij een directe tweede poging), dan staat er bij het openen van de app een melding boven de pagina, bijvoorbeeld
  "DUO is op dit moment niet bereikbaar. Antwoorden die DUO-data nodig hebben kunnen falen of ontbreken." Zijn alle bronnen
  live, dan staat er niets. De melding verdwijnt zelf zodra de bron weer antwoordt.
- Nieuw eindpunt `GET /api/bronstatus` en instelling `BRONSTATUS_INTERVAL_S` (0 zet de meting uit). Zie `docs/operatie.md`.

### Juiste periode en regio-indeling voor vier vo-contextbronnen (#1055; refs #1039, #554)
- `85380NED` en `85379NED` (vo-leerlingen) lopen in de catalogus nu vanaf 2011/'12 tot 2025/'26, zoals de bron, in
  plaats van vanaf 2021/'22 of 2020/'21.
- `85380NED` (vo-leerlingen) en `85382NED` (vo-gediplomeerden) hebben geen gemeenteniveau: de regio's zijn landsdeel, provincie, de
  vier grootste gemeenten (G4) en twee groepen gemeenten naar inwonertal (vanaf en onder 100 000). De catalogus belooft geen
  gemeente meer; zoeken met niveau gemeente geeft ze niet meer als dekking. De voorbeeldvragen vragen niet meer naar
  "mijn regio"; `85380NED` heeft de vraag naar havo 4/5- en vwo 4-6-leerlingen als voorspeller voor de ho-instroom.
- DUO `voprognoses` loopt van 2024 tot 2043 (was 2024-2030). De beschrijving was een kopie van de po-tekst; ze zegt nu
  dat het bestand per instelling, onderwijsniveau (vmbo, havo, vwo, pro, brj) en jaar is en geen leerjaar heeft. De
  voorbeeldvraag over mbo-instellingen is vervangen door een vo-vraag.

### Een bronfout noemt de dataset bij naam en de fout in woorden (#1053)
- Kon een rapport een dataset niet opnieuw ophalen, dan noemde de melding de interne key (`duo:p01hoinges:0`) en de
  Python-klassenaam van de fout (`ConnectError`). Nu staat er de catalogustitel van de dataset en een korte omschrijving:
  "DUO gaf de data van 'Ingeschrevenen hoger onderwijs in het domein hoger onderwijs' niet opnieuw: DUO is nu niet
  bereikbaar (verbinding mislukt)." Zonder bekende titel noemt de melding alleen de bron.
- Een bronfout noemt "verbinding mislukt", "time-out", "te veel verzoeken (HTTP 429)" of "onbekende fout" in plaats van
  een klassenaam; de klassenaam staat alleen nog in het log.

### Rapport: een bronstoring geeft snel een foutmelding (#1050)
- Moet een rapport data van een heropend gesprek opnieuw bij de bron ophalen en ligt die bron eruit (bijvoorbeeld DUO
  met HTTP 503), dan stopt het ophalen bij de eerste key die faalt. Eerder probeerde de server elke key van het gesprek
  apart, elk met herhalingen en de timeouts van de bron, en zag de gebruiker minutenlang niets. Nu volgt meteen de
  foutmelding, die de bron noemt; staan er meer bronnen in de storing, dan noemt ze alleen de eerste.
- Is een rapport na twee minuten nog niet klaar, dan zegt de voortgang "Dit duurt langer dan normaal. Je kunt blijven
  wachten of het rapport annuleren." in plaats van "Een rapport maken duurt meestal een paar minuten." Een schermlezer
  leest de nieuwe zin voor. Elk einde van het rapport (klaar, fout, geannuleerd of na tien minuten afgebroken) haalt
  hem weg.

### Chat: de kaart "heel Nederland of per sector?" alleen als ze de vraag afbakent (#1049, #1051)
- Een telling die al een studierichting noemt ("eerstejaars in de techniek", "studenten economie", "deelnemers zorg en
  welzijn", "ICT") krijgt de afbakeningskaart niet meer. De richtingen komen uit de sectorindeling van de
  arbeidsmarktmapping (hbo/wo-onderdelen en mbo-sectoren), aangevuld met korte vormen als techniek, zorg, ict en groen.
  Een opleiding als "informatica" houdt de kaart.
- Een waarom-vraag ("Waarom daalt het aantal studenten?", "Hoe komt het dat …", "Wat is de oorzaak …") krijgt de
  afbakeningskaart ook niet: landelijk of per sector verklaart niets. De andere kaarten (scope, maat, fase) blijven.
- Een antwoord uit een vo-bron (zoals CBS 85566NED of DUO voprognoses) noemde bij de bron al "vo-context voor
  vervolgonderwijs", uit code; tests leggen dat nu vast.

### Prompt Library: drie invulsjablonen in plaats van negen losse vragen (#1047)
- De verzameling 'Vragen aan onderwijsdata' bestaat uit drie sjablonen met invulvelden (`{{…}}`): aantallen bij een instelling, ontwikkeling van een maat en accreditatie van een opleiding. Elk sjabloon blijft verbonden aan een geteste vraag uit de evaluatieset; het exportscript weigert een sjabloon dat daar niet mee begint.

### Rapportchecklist: de lijst blijft open, en een meegetrokken vraag staat aangevinkt (#1045)
- Op een telefoon klapte de lijst dicht zodra je van vijf naar vier figuren ging, onder je vinger. De lijst opent nog
  steeds vanzelf bij te veel figuren, maar klapt nu alleen dicht als je dat zelf doet.
- Gebruikt een figuur ook data uit een andere vraag (bijvoorbeeld een analyse die een eerdere tabel las), dan nam de
  server die vraag mee in het rapport terwijl ze in de lijst uit stond. Nu stuurt de server per figuur alle vragen mee
  waar ze op rust (`beurten` in `report_checklist`): een figuur aanzetten vinkt ze allemaal aan, en zo'n vraag zegt
  "Nodig voor figuur “…”". Zet je die vraag uit, dan gaat de figuur ook uit.
- Twee figuren met dezelfde titel krijgen een volgnummer in hun label, bijvoorbeeld "Instroom (1)" en "Instroom (2)".

### Het bewijs per antwoord bewaart de kolommen van kaarten niet meer (#1044)
- Sinds de figuren uit het gesprek in het rapport komen (#993) las niets de kolom `kaarten` van `beurtbewijs` nog: een
  kaart uit het gesprek staat als figuurstap in `figuren`. De kolom gaat bij de start weg, op SQLite en PostgreSQL, met
  haar waarden; de rest van elke rij blijft. Ook de export van "Mijn gegevens" en de privacytekst noemen haar niet meer.
- Voor beheer: na deze versie kan een oudere versie niet meer naar `beurtbewijs` schrijven (die verwacht de kolom nog).
  Draai de uitrol dus niet terug tot vóór deze versie.

### SRAM-login: restpunten na PKCE en nonce (#1041, #1042)
- De login-cookies worden ook na een onverwachte fout in de callback verwijderd; de gebruiker krijgt dan een 500 met een
  fout-ID in plaats van cookies die nog 10 minuten blijven staan.
- Een discovery-document waarvan de `issuer` niet bij de discovery-URL hoort, start geen login (OIDC Discovery §4.3).
- Een id_token met een onbekende sleutel (`kid`) laat de app de sleutels van SRAM hooguit één keer per minuut opnieuw
  ophalen.
- De privacytekst in de app noemt de drie login-cookies (OIDC-state, nonce, PKCE-verifier), zoals `docs/privacy.md`.

### Vo-bovenbouw als voorspeller van de ho-instroom: de vo-context opent ook bij instroomvragen (#1039)
- Vraag uit het seminar: havo 4-5 en vwo 4-6 als voorspeller voor een meerjarenprognose van de ho-instroom. De
  gegevens stonden er al (CBS `85380NED` per leerjaar, `85382NED` examenkandidaten), maar de zoekpoort bleef dicht bij
  vragen als "Hoeveel potentiële eerstejaars zitten nu in havo 4?" en "Wat is de toekomstige instroom vanuit havo en
  vwo?". Naast een vo-niveau openen nu ook "instroom", "eerstejaars" en "aankomende/toekomstige/potentiële studenten"
  de vo-context, met het label "vo-context voor vervolgonderwijs".
- Instroom binnen het vo blijft dicht: "instroom in de havo", "Hoeveel eerstejaars zitten er op het vwo?",
  "eerstejaars havo", "Hoeveel instroom heeft het vmbo?". Een los instroomwoord zonder vo-niveau opent niets.

### Rapporten: download als bewerkbaar Word-document (#1038)
- Naast "Download als HTML", "Download als Markdown" en "Opslaan als PDF" staat bij een geopend rapport "Download als
  Word" (op een telefoon in het ⋯-menu). Het `.docx` volgt het rapport: titel, datum en instelling, afwijking van je
  vraag, onderzoeksvraag, reikwijdte, definities, per visualisatie de grafiek met noot, bronregel en toelichting, de
  conclusie met koppen, vet, opsommingen en tabellen als echte Word-tabel, de bronnen en de herkomst. Zo kun je de
  uitkomsten aanvullen met eigen bevindingen (vervolg op de Markdown-export van #746).
- Het document is in Npuls-huisstijl (`templates/rapport.docx`, gebouwd met `scripts/maak_rapportsjabloon.py` en in
  Word bij te werken): koppen in oranje, General Sans met terugval op Inter of Arial, het Npuls-beeldmerk en
  openEDUdata+ in de kop, paginanummers in de voet.
- De server maakt het document uit het bewaarde rapport (`POST /api/workbooks/{id}/docx`); de browser stuurt alleen
  de grafieken als PNG mee, en die worden niet bewaard. Lukt een grafiek niet, dan staat er "Grafiek niet beschikbaar"
  en komt het document toch.

### De PDF van een rapport in Npuls-huisstijl (#1037)
- "Opslaan als PDF" drukt het rapport af met het Npuls-logo en "openEDUdata+" in de kop, de titel in Npuls-oranje, links en
  nadruk in Npuls-blauw, zwarte tekst en roze vlakken voor de metaregel, de bronregel onder een grafiek en de
  verantwoording. De letter is General Sans als die op de computer staat, anders Inter of Arial; het rapport laadt geen
  lettertype of logo van buiten.
- Op roze staat zwarte tekst, geen blauwe: blauw op roze haalt voor kleine tekst geen 4,5:1. Oranje staat alleen op de
  grote titel. Het rapport op het scherm, de grafiekkleuren en de A4-indeling blijven zoals ze waren.

### Verklaringen alleen op verzoek, in een blok "Niet uit de data" (#1036)
- Een antwoord met data sluit niet meer af met een **Mogelijke verklaring**. De code beslist uit de vraag of de
  gebruiker om een verklaring vraagt ("Waarom daalt ...", "Hoe komt dat?", "Wat is de reden van ...", ook een korte
  vervolgvraag als "En voor wo?" na een waaromvraag). Zonder verzoek is een vermoeden ("een mogelijke verklaring is",
  "het is denkbaar dat") een controleprobleem, ook met voorbehoud: de herkansing haalt het weg.
- Vraagt de gebruiker wel om een verklaring, dan krijgt het antwoord een apart blok **Niet uit de data**: hooguit drie
  toetsbare vragen, elk met een dataset uit de catalogus of "hiervoor is geen bron in deze app". Een oorzaak als feit
  in dat blok, een vierde vraag of een vermoeden buiten het blok geeft een herkansing. Er komt geen extra modelstap bij.
- Een methodische toelichting uit de bron, zoals afronding bij CBS, blijft gewoon in het antwoord. Het rapport toetst
  oorzaken zoals voorheen en krijgt geen antwoordtekst uit de chat mee.

### Catalogus en sleutels volgen de data: adressen, crebo en arbeidsmarktregio (#1033, #1034, #1035)
- `get_duo_data("adressen_ho")` en `get_duo_data("adressen_mbo")` zonder bestandskeuze laden nu de adressen van de
  instellingen (bestand 1, met `INSTELLINGSCODE`), niet die van de besturen (bestand 0, zonder BRIN). Wie bestand 0
  noemt, krijgt nog steeds de besturen.
- `BEROEPSOPLEIDING CODE` van DUO (bijvoorbeeld `bc365`) geldt niet meer als crebo-sleutel: het is DUO's eigen code
  van de beroepsopleiding, geen crebo-code. `relatie` en `koppelbaar_via` boden daar een koppeling op crebo aan die
  nooit paste. De kolommen met echte crebo-codes (`ERKENDE OPLEIDING CODE`, `CREBO`, `ERKENDEOPLEIDINGSCODE`) blijven
  crebo.
- CBS 85353NED (mbo-studenten) en 85356NED (mbo-gediplomeerden) noemen in de catalogus nu wat `Regio` bevat: vooral
  arbeidsmarktregio's, naast provincies, landsdelen en enkele gemeenten. `koppelbaar_via` noemt de arbeidsmarktregio,
  net als `relatie` op de geladen kolom; de tag `corop` is weg bij 85353NED.

### Chat: koppel_data weigert veel-op-veel en kiest zelf tussen STUDIEJAAR en STUDIEJAAR_LABEL (#1031, #1032)
- Een koppeling waarin een sleutelwaarde aan beide kanten meer dan één rij heeft (veel-op-veel, n:m), gaat niet meer
  door, ook een kleine niet. Zo'n koppeling zette elke rij van de ene tabel naast elke rij van de andere; in meting
  #1009 gaf dat nooit een zinnige uitkomst. De melding noemt per tabel de kolommen die een rij eenduidig maken
  (`korrel_kolommen`) en zegt wat wel werkt: ook op een gedeelde sleutel koppelen (bijvoorbeeld gemeente naast brin),
  of eerst een tabel samenvatten met `query_data`, bij CBS de andere dimensies op hun totaal.
- Een geslaagde koppeling noemt nu haar `kardinaliteit`: `1:1`, `n:1` of `1:n`.
- Koppelen op schooljaar werkt op DUO-ho zonder extra opgave: `STUDIEJAAR` en `STUDIEJAAR_LABEL` dragen hetzelfde jaar,
  en de app kiest zelf `STUDIEJAAR`. Wijken ze in een rij af, dan vraagt de app nog steeds welke kolom bedoeld is.

### Grafieken voor het rapport sneller omgezet (#1030)
- Het omzetten van de grafieken naar PNG-bestanden voor de server gaat nu met een gewone lus in plaats van een functie
  per byte. Bij grafieken van megabytes is dat een veelvoud sneller (de test op de grenzen: van ~620 ms naar ~40 ms),
  en die test liep op een volle CI-runner niet meer over de grens van 5 s.

### Helm-jobs loggen alleen nog in bij Harbor (#1030)
- `helm:lint`, `helm:publish` en `helm:promote` (SDP-componenten) logden na Harbor ook in op het GitLab-registry
  `git.sdp.surf.nl:5050`. Dit project heeft dat registry niet en gebruikt het nergens, maar de login liep vanaf de
  runners vaak in een time-out en maakte de jobs rood. `.gitlab-ci.yml` overschrijft nu `.helm_login` met alleen de
  Harbor-login.

### /version noemt de catalogus-digest uit het manifest (#1029)
- `/version` heeft een nieuw veld `catalogus_digest`: de digest van de catalogus die het proces geladen heeft, met zijn
  bronvlaggen (SKDB, WOPI, financiën). Dat is dezelfde waarde als `catalogus` in het manifest van een antwoord en in de
  logregel `GEPUBLICEERD`, zodat het ID uit een manifest nu tegen de draaiende omgeving te controleren is. Laadt de
  catalogus niet, dan is het veld `null` en blijft `/version` werken.
- `catalogusrevisie` onder `catalogus` blijft wat het was: welk CBS-artefact is meegebouwd. `docs/api.md` legt het
  verschil uit.

### Chat: een toolnaam in de lopende tekst kost geen herschrijving meer (#1028)
- Noemde het antwoord een toolnaam in de lopende tekst ("Het totaal is 2.724, berekend met `query_data`."), dan
  schreef het model het antwoord opnieuw: een extra modelronde, en de gebruiker zag de eerste versie verdwijnen (audit
  L-09). Code haalt nu de vaste patronen weg, zoals in de Bronnen-sectie al gebeurde: een haakje met toolnamen
  ("(via `get_rio_instelling`)") en een staart met via/met vlak voor een leesteken ("opgehaald via `get_cbs_data`.").
- Een toolnaam die code niet weg kan halen zonder een kapotte zin achter te laten ("Met query_data heb ik gefilterd op
  2025.", "bevestigd door compute_kpi"), geeft zoals voorheen een herkansing. Tekst in een codeblok of tabel blijft
  ongemoeid.

### Inloggen met SRAM: PKCE, nonce en een gecontroleerd id_token (#1024)
- De SRAM-login stuurt nu een PKCE-challenge (S256) en een nonce mee. State, nonce en verifier staan elk kort in een
  eigen cookie (`HttpOnly`, `Secure`, `SameSite=Lax`, 10 minuten); de callback wist ze alle drie, ook als de login
  mislukt.
- De callback controleert het `id_token` van SRAM: de handtekening tegen de sleutels uit de discovery, de uitgever, de
  client, de vervaltijd en de nonce. Noemt `userinfo` een andere gebruiker (`sub`) dan het token, dan volgt geen
  login. Een ongeldige login geeft 400 zonder sessie; een fout van SRAM zelf stuurt zoals eerder terug naar
  `/?oidc_error=1`. De gebruikersnaam blijft het e-mailadres (S21).
- Nog te doen vóór de promotie naar playground: een SRAM-login op test, want geeft de SRAM-proxy geen `id_token` of
  een onverwacht algoritme, dan kan niemand via SRAM inloggen (SECURITY.md S28).

### Chat: een geweigerde vraag krijgt een weigeringstekst (#1022)
- Sluit de AI-dienst een beurt zonder tekst af als weigering (`finish_reason` `content_filter` of `refusal`), dan ziet
  de gebruiker nu dat de dienst de vraag weigerde, met als voorbeeld code die de server uitleest, en een verwijzing naar
  vragen over de open onderwijsdata. Eerder kwam er de tekst voor een leeg antwoord ("geen antwoord, ook geen
  weigering"), die als storing las.
- De tekst komt uit code: geen bronnen, geen vervolgvragen en geen "Antwoord van <model>" eronder. Een lege respons
  zonder zo'n reden houdt de oude tekst; een antwoord dat halverwege door het filter stopte, blijft staan.

### Chat: het profiel bevat alleen vaste waarden (#1020)
- Uit het profiel gaan alleen een functie uit de vaste lijst, een sector (mbo, hbo, wo) en een instelling uit het
  register naar de assistent. Een instelling geldt als je haar naam, afkorting of instellingscode kiest; de assistent
  gebruikt dan de naam uit het register.
- Een getypte instellingsnaam die niet in het register staat, telt niet meer als jouw instelling: kies haar uit de
  lijst. Het oude veld "aanvullende context" telt niet meer mee.

### Chat: query_data rekent een gewogen gemiddelde per groep (#1017)
- `query_data` kent de aggregatie `weighted_mean` met een nieuwe parameter `weights`: per groep som(waarde × gewicht) /
  som(gewicht), bijvoorbeeld het NSE-oordeel per instelling gewogen naar het aantal respondenten. Twee vestigingen met
  3,5 (100 respondenten) en 4,0 (300) geven 3,875, niet het ongewogen 3,75.
- Een rij met een lege, onleesbare of onderdrukte waarde of gewicht telt niet mee; de noot zegt hoeveel rijen. Een
  groep zonder bruikbare rij, of met gewichtssom 0, is leeg (null), nooit 0. Een ontbrekend, onbekend, niet-numeriek
  of negatief gewicht, of een gewicht in `group_by`, geeft een melding en geen nieuwe key; de app kiest nooit zelf een
  gewicht.
- Zo gaat de vraag uit de reaudit (N07) zonder eigen pandas: aggregeer elke bron eerst met `query_data` per
  instelling (`weighted_mean` voor scores, `sum` voor aantallen) en koppel daarna met `koppel_data`. De prompt, de
  waarschuwing van `koppel_data` bij korrel many en de melding bij een som over een percentage wijzen die route.
- De snippet rekent teller en noemer per groep zichtbaar uit en geeft hetzelfde getal als de app. Een selectie zonder
  `weights` houdt haar bestaande data_key.

### Chat: een koppeling van twee bronnen gaat altijd via koppel_data (#1014)
- `run_analysis` weigert vooraf een script dat tabellen van twee of meer keys samenvoegt met `merge`, `join` of
  `concat`, ook als de tabellen eerst onder een andere naam of na een `groupby` verder gaan. Het model koppelde zo de
  Studiekeuzedatabase en DUO per instelling in één script, en verloor instellingen zonder match (reaudit C02/N07); een
  regel in de prompt hield dat niet tegen.
- De melding noemt de keys, vraagt eerst `relatie` en wijst naar `koppel_data`: moet een bron eerst per instelling
  opgeteld of gemiddeld worden, dan gebeurt dat per bron in een eigen stap, en koppelt `koppel_data` daarna die
  uitkomsten. Een script op één tabel, of met een eigen tabel erbij, draait zoals voorheen.
- Dit is een patroonwacht: wie twee tabellen op een andere manier combineert (`map`, `isin`, een opzoeking), komt
  erlangs.

### Een telling of vergelijking in de tekst klopt met de tabel eronder (#1013)
- "10 van de 12 hogescholen is gedaald" bij een tabel met 9 dalers, of "meer bachelor- dan wo-masterdiploma's" terwijl
  de tabel in die jaren meer wo-masterdiploma's heeft, gaf geen melding: de getallen klopten, de zin niet. De
  antwoordcontrole telt zulke zinnen nu na tegen de tabel in het antwoord (een verschilkolom of twee jaarkolommen), of
  zonder tabel tegen de opgehaalde selectie. Het model krijgt één herkansing; blijft de fout, dan staat de melding onder
  het antwoord. Een telling die na de herkansing nog tegen de eigen tabel ingaat, houdt het antwoord in.
- De controle leest alleen "N van de M ... gedaald/gestegen" en "meer/minder A dan B" met een schooljaar. Bij twijfel
  (twee passende tabellen, een kolom die niet te vinden is, een M die bij geen rijtelling past) zwijgt ze.

### Mijn instelling: een peer telt vanaf 10% van de eigen omvang (#1008)
- De vergelijkingsgroep telt alleen instellingen met ten minste 10% van de eigen ingeschrevenen in het laatste jaar, in
  elke trede, ook landelijk. De Universiteit Utrecht (37.090) vergeleek in Midden-Utrecht met drie theologische
  universiteiten van 118 tot 445 studenten; zij vergelijkt nu landelijk.
- Vallen er in een trede te veel instellingen af op omvang, dan zegt het label dat: "te weinig universiteiten van
  vergelijkbare omvang in provincie Utrecht (0 van 3 andere; minder dan 10% van de eigen omvang)". Zonder zo'n
  instelling blijft de reden zoals hij was.
- De kaart, de reeksen, het aantal, het label, het rendement en de arbeidsmarktmatch volgen dezelfde groep. Een peer
  zonder bekende omvang telt niet mee; is de eigen omvang onbekend, of laadt het bestand niet, dan geldt de drempel
  niet. Een veel grotere peer telt wel.

### Minder onterecht herschreven antwoorden, en een rekensom wordt nagerekend (#998, #999, #1000, #1001)
- Een CBS-totaal zonder T00-code, zoals 'Opleidingsfase totaal' of 'Totaal mbo (incl extranei)', telt nu als totaal:
  "alle opleidingsfasen" of "alle leerwegen" bij zo'n selectie is geen fout meer, en het uitgangspunt noemt zo'n
  totaal niet meer. Een deeltotaal als 'Totaal (speciaal) basisonderwijs' of 'Totaal mbo (excl. extranei)' blijft een
  vastgelegde waarde (#998).
- Een antwoord dat zegt dat iets in de Studiekeuzedatabase niet staat, nadat die bron wel is opgehaald, gaat niet meer
  onterecht terug met "niet opgehaald": de controle vergelijkt het ID uit de vraag en dat van de lading nu op één
  manier (`bron:id`). Is een genoemde dataset echt niet opgehaald, dan noemt de opdracht aan het model de tool die hem
  ophaalt (get_studiekeuze, get_cbs_data, ...) in plaats van een vaste lijst van drie (#999).
- "Ik heb de oorzaak niet gecontroleerd", "de oorzaak is niet onderzocht" en "ik weet de oorzaak niet" gelden nu als
  voorbehoud en niet meer als een gegeven oorzaak; "De oorzaak is de coronapandemie." blijft een probleem (#1000).
- Een uitgeschreven rekensom in een chatantwoord wordt nagerekend: "3 × 3 × 3 × 4 × 15 = 540 combinaties" geeft een
  herkansing met "3 × 3 × 3 × 4 × 15 is 1.620, niet 540", en blijft de som fout, dan wordt het antwoord ingehouden.
  Afronden op de decimalen van de uitkomst mag ("571 / 8.060 × 100 = 7,1"); een schooljaar als 2024/25 is geen deling
  en een som met "ongeveer", "circa" of "≈" wordt niet nagerekend (#1001).

### Een rapport staat op zichzelf (#994)
- De rapportcontrole weigert tekst die naar "het gesprek" of "de chat" verwijst als plek waar iets te zien is, en tekst die
  een grafieksoort noemt (sankey-diagram, kaart, taartdiagram, spreidingsdiagram, lijngrafiek, staafdiagram, heatmap,
  treemap) die geen figuur van het rapport heeft. Het model krijgt eerst een herkansing; blijft de verwijzing, dan wordt
  het rapport geweigerd, zoals bij de andere harde controles. De soort van een figuur leest de code uit de figuur zelf.

### Sankey-diagram voor doorstroomvragen (#995)
- `create_plot` kent `chart_type: "sankey"`, met `source` (herkomst), `target` (bestemming), `value` (aantal) en
  optioneel `color`. Chat en rapport tekenen een doorstroom zo uit code, met de kleuren, letters, bronregel, CSV en
  afrondingsnoot van de andere grafieken, in plaats van met Plotly-code van het model. Knopen staan op grootte; een stroom
  met 0 of leeg valt weg en het toolbericht zegt hoeveel. Boven 40 knopen komt er geen figuur maar een vraag om te
  filteren of te groeperen. De hover toont het aantal en het aandeel van de herkomst.
- `x` en `y` zijn niet meer verplicht in het schema; een ander type zonder `x` of `y` krijgt een duidelijke melding. Het
  recept (snippet) tekent de sankey ook, en "maak een sankey" of "stroomdiagram" wordt op een sankey getoetst.

### De rapporttitel houdt haar periode, ook bij een lange vraag (#1003)
- Of de titel een jaar noemt, telt nu na het inkorten tot 80 tekens: kapt de grens het jaar uit de vraag weg, dan komt
  het schooljaar uit de data erachter, met ruimte ervoor. Een jaar dat blijft staan, komt er niet nog eens bij.
- Is de titel te lang, dan valt eerst een tussenzin tussen haakjes weg ("(ingeschreven personen, hoofdinschrijvingen)");
  een tussenzin met een getal, of in een korte titel, blijft. "In het meest recente studiejaar, 2025/2026," wordt
  "in 2025/26", zonder het jaar twee keer.

### Rapport: de figuren uit het gesprek komen in het rapport, en alleen die (#993)
- Een figuur uit de chat kwam nooit in het rapport: het rapport tekende alles opnieuw, met hoogstens twee eigen
  grafieken. Een sankey die het model in de chat met een eigen script maakte, werd in het rapport een staafgrafiek.
- De checklist bij "Genereer rapport" noemt nu per vraag ook de figuren die op haar data rusten, met hun titel en
  standaard aan. Een figuur die een latere vraag tekende zonder nieuwe data ("maak hem horizontaal") staat bij de vraag
  van haar data. Een vraag uitzetten zet haar figuren uit; een figuur aanzetten zet haar vraag aan. Meer dan vier
  figuren kan niet; de dialoog zegt dat, opent de lijst ook op een telefoon en houdt Genereer tegen. De dialoog zegt
  ook dat alleen de aangevinkte figuren in het rapport komen.
- Het rapport toont precies de gekozen figuren (besluit 18-11): het rapportmodel tekent zelf geen grafiek of kaart
  meer. Zonder gekozen figuren heeft het rapport alleen tekst. De server maakt elke gekozen figuur opnieuw uit de stap
  die haar in de chat maakte (de grafiek- of kaartaanroep, of het script van de analyse) op de herstelde data, met
  dezelfde sandbox en controles als in de chat. De figuur-JSON van het opgeslagen gesprek wordt nooit gelezen. Het model
  krijgt de figuren als vaste beschrijving en schrijft er titel, toelichting en conclusie bij; hun waarden tellen als
  bewijs voor de controles, hun titels niet. Een getal dat een script zelf typte, telt ook in zijn figuur niet als
  bewijs: de server meet dat door het script nog twee keer op verstoorde data te draaien. De bronregel onder elke
  figuur en de periode in de titel blijven uit code.
- Lukt een figuur niet meer (data niet te herstellen, een fout in het script, een lege figuur), dan valt ze weg met de
  regel "Deze figuur uit het gesprek kon niet opnieuw gemaakt worden." en gaat het rapport door.
- Een figuur wordt niet meer bijgesneden tot een periode in haar titel: ze blijft zoals de gebruiker haar zag.
- De stap achter elke figuur wordt bewaard in het bewijs per antwoord (`beurtbewijs`, nieuwe kolom `figuren`, op
  SQLite en PostgreSQL vanzelf toegevoegd bij de start), zodat een heropend gesprek dezelfde figuren noemt. Ze gaat mee
  in de export van "Mijn gegevens" en weg met het gesprek. Een gesprek van vóór deze wijziging noemt geen figuren.
- Gemeten (#785): een rapport met de sankey van 13 stromen is 10 kB (de figuur zelf 7 kB), een rapport met vier
  figuren (die sankey en drie grafieken) 42 kB, ruim onder de grens van 4 MiB. De grens blijft.

### Chat: een vervolgvraag over de werkwijze ziet de stappen van de vorige databeurt (#992)
- Na een koppeling (bijvoorbeeld de Studiekeuzedatabase en DUO op `brin` en `croho`) wist het model bij een vervolgvraag
  als "welke sleutels gebruikte je?" niet meer hoe het vorige antwoord tot stand kwam, en antwoordde het "dat kan ik
  niet bevestigen". Het krijgt nu bij elke vervolgbeurt een korte, vaste samenvatting van de laatste eerdere beurt die
  data maakte: de bronnen en datasets en de stappen (toolnaam met filters, kolommen, groepering, sleutels en korrel).
  Ook na heropenen van een opgeslagen gesprek.
- De samenvatting noemt geen waarden uit de data en geen code van een eigen analyse, is hooguit 1.500 tekens en telt
  niet als bron voor getallen: de getalcontrole leest haar niet.

### Chat: twee bronnen koppelen zonder rijen te verliezen, in code (#988)
- Nieuwe tool `koppel_data`: na `relatie` koppelt de app twee geladen tabellen zelf, op de sleutels die het model
  kiest (bijvoorbeeld brin en croho). Elke rij van beide tabellen blijft staan, ook een opleiding of instelling zonder
  match of zonder score; zo'n rij houdt lege cellen voor de andere bron, nooit 0. De kolom `koppelstatus` zegt per rij
  `beide`, `alleen SKDB` of `alleen DUO`, met een toelichting die het antwoord noemt (andere bron of andere afbakening).
- Eerder schreef het model de koppeling zelf in een script, en verdwenen er rijen (een draaitabel zonder
  `dropna=False`, een filter op een lege score vóór de koppeling, een left join vanuit de verkeerde kant). De
  systeemprompt, de koppelzin van de Studiekeuzedatabase en `relatie` verwijzen nu naar `koppel_data`.
- Geeft de sleutel aan één kant meer rijen per waarde, dan waarschuwt de uitkomst dat waarden van de andere kant per
  rij herhaald staan en niet zomaar opgeteld mogen worden. De download van een koppeling noemt beide bronnen, ook de
  verplichte zin van LCSK, en bevat de kolom `koppelstatus`.
- Een koppeling die te groot zou worden (meer dan 200.000 rijen, bijvoorbeeld twee tabellen op alleen een jaar),
  gaat niet door: de app telt eerst en vraagt dan om een extra sleutel of een kleinere selectie.

### Een vervolgantwoord houdt zijn bronregels ook na heropenen (#987)
- Na heropenen van een opgeslagen gesprek kreeg een vervolgantwoord zonder toolaanroep dat de data van de vorige
  databeurt noemde ("het DUO-bestand") geen bronregels meer zodra de server die data niet meer in het geheugen had (een
  herstart, de bovengrens of de actualiteitstermijn): geen DUO-regel, geen versie en verplichte zin van LCSK. De
  bronregels van de geladen tabellen worden nu bij het laden vastgelegd en bewaard in de rij van het antwoord
  (`beurtbewijs`, nieuwe kolom `bronnen`, op SQLite en PostgreSQL vanzelf toegevoegd bij de start). Na heropenen komen
  ze daaruit; een gesprek van vóór deze wijziging valt terug op wat de server nog weet.
- De export van "Mijn gegevens" en de privacytekst noemen de bronregels bij het bewijs per antwoord. Het zijn alleen
  bronlabels en de regels die al onder een antwoord staan: geen data, geen vraagtekst.

### Een vervolgantwoord over een koppeling houdt de bronregels van alle gekoppelde bronnen (#986)
- Na een koppeling van de Studiekeuzedatabase aan DUO-data krijgt een vervolgantwoord zonder eigen datastap ("Welke
  sleutels heb je gebruikt om die twee te koppelen?") de bronregels van beide bronnen, ook als het er maar een noemt.
  Zo blijft de regel met de versie, de verplichte zin en de link van LCSK staan als het antwoord alleen "NSE-oordeel",
  "BRIN" en "DUO" zegt.
- De regel blijft ook als de app de gekoppelde tabel intussen uit het geheugen heeft gehaald.
- Een antwoord herkent de Studiekeuzedatabase nu ook aan "NSE", "Nationale Studenten Enquête", "Studentenenquête",
  "numerus fixus" en "studiekeuze", als heel woord.

### De herkomst van een download blijft staan als de app een bron uit het geheugen haalt (#985)
- De CSV van een selectie, koppeling of berekening noemde haar bronnen alleen zolang die bronnen nog in het geheugen van
  de app stonden. Haalde de app een bron weg omdat het geheugen vol raakte, dan miste de kop die bron, met de hash, en
  bij een koppeling met de Studiekeuzedatabase de verplichte zin, versie en link van LCSK. De herkomst wordt nu
  vastgelegd op het moment dat de selectie of berekening ontstaat, en de kop blijft gelijk.
- Laadt de app een bron later opnieuw met een nieuwere stand, dan noemt de download van een eerdere berekening nog de
  stand waaruit die berekend is.

### De tijdslimieten tellen in Postgres, zodat meerdere pods één limiet delen (#984, stap 1)
- Login-, bericht-, feedback- en `/mcp`-limiet (`core/rate_limit.py`) tellen in de tabel `rate_limit_hits` in plaats van
  in het geheugen van de pod. Twee pods vormen zo samen één limiet, en een herstart zet niemand op nul. De sleutel (een
  gebruikersnaam of adres) staat er alleen als sha256 in; verlopen pogingen worden bij het opstarten en eens per venster
  opgeruimd.
- Is de database niet bereikbaar, dan telt de limiet tijdelijk per pod (met een waarschuwing in het log, hooguit eens per
  minuut per limiet) in plaats van dat niemand meer kan inloggen of chatten. Zonder Postgres (lokaal op SQLite) blijft
  alles in het geheugen.
- Nog per pod: de gelijktijdigheidstellers (`core/gelijktijdig.py`), de SRAM-gebruikerscache en de herlaadvlag; dat zijn
  de volgende stappen van #984. Opschalen naar twee pods kan pas als die ook gedeeld zijn.

### Twee pods die samen starten migreren om de beurt (#984, stap 1)
- `init_db` neemt op Postgres een advisory-lock (sessie-niveau) rond het aanmaken van het schema en de migraties. Een tweede
  pod die tegelijk start, wacht tot de eerste klaar is en vindt dan alles al op orde. Eerder konden `CREATE TABLE` en
  `ALTER TABLE` van twee pods door elkaar lopen en de start laten crashen.
- Duurt het wachten langer dan 120 s, dan faalt de start met een duidelijke melding. Mislukt het loslaten van het slot, dan
  gaat de verbinding dicht, zodat Postgres het slot zelf vrijgeeft. Op SQLite (één proces) verandert er niets.

### De meldingen van de controles staan niet meer in het bewijs per antwoord (#983)
- De kolom `controle` in `beurtbewijs` (#876) is weg. Alleen de feedbacktrace las haar, en die is verwijderd.
  `init_db` haalt de kolom bij de start weg: op PostgreSQL met `DROP COLUMN IF EXISTS`, op SQLite met `DROP COLUMN`
  als de kolom er nog is. Dat is idempotent.
- De chatroute geeft de meldingen van `message_end` niet meer door aan de rij, en de export van "Mijn gegevens" heeft
  bij `beurtbewijs` geen `controle` meer. De meldingen zelf blijven gewoon onder het antwoord staan.
- De rij met de tekst-hash blijft: na heropenen telt een eerder antwoord alleen als bewijs voor de getalcontrole als
  het zo'n rij heeft.
- De privacytekst (app en `docs/privacy.md`), `docs/api.md` en ADR-009 zijn bijgewerkt.

### De duimpjes onder een antwoord zijn weg (#983)
- Onder een chatantwoord staan geen 👍/👎 meer, en ook het veld "Wat klopt er niet?" na een 👎 is weg. De rij onder het
  antwoord eindigt bij "Antwoord van <model>", zonder lege ruimte. De feedbackvragen op rapporten en dashboards en de
  link Feedback blijven.
- Het eindpunt `/api/answer-feedback` (GET en POST), de trace per antwoord en het overzicht voor het team
  (`scripts/antwoordfeedback.py`) zijn verwijderd.
- Wat er al aan feedback per antwoord stond, blijft tot de nachtelijke opschoning; "Exporteer al mijn gegevens" en
  "Verwijder al mijn gegevens" nemen het mee, en een verwijderd gesprek koppelt het los zoals voorheen. De
  privacytekst zegt dat duimpjes geven niet meer kan. Het bewijs per antwoord (ADR-009) blijft ongewijzigd.

### De opgeslagen feedback per antwoord is weg (#983)
- De tabel `answer_feedback` met de oude oordelen (👍/👎, toelichting en de kopie van vraag, antwoord en stappen) gaat
  bij de start van de app weg (`DROP TABLE IF EXISTS`, op SQLite en PostgreSQL, bij elke start opnieuw en zonder fout
  als zij er al niet meer is).
- Exporteren, verwijderen en de nachtelijke opschoning slaan haar niet meer over of mee: de export heeft geen
  `answer_feedback` meer, "Verwijder al mijn gegevens" en het log noemen haar niet meer, en een verwijderd gesprek
  koppelt geen feedback meer los (#476).
- De privacytekst (app en `docs/privacy.md`), de verwijderdialoog en `SECURITY.md` zeggen dat een oordeel op een
  antwoord niet meer wordt bewaard. Het bewijs per antwoord (`beurtbewijs`) blijft.

### Een herziene tussentabel blijft niet in het antwoord staan (#982)
- Gaf het model eerst een tabel, zei het daarna zelf dat die een vergissing was en gaf het een tweede tabel, dan bleven
  beide in het antwoord staan (F3, diplomaresultaat ROC Midden Nederland). Nu gaan de foute tabel en de correctiezin
  naar de redeneerkaart en staat alleen de laatste tabel in het antwoord. Is er geen tabel die de foute vervangt, dan
  schrijft het model het antwoord opnieuw op.
- Een percentage in een tabelrij wordt nu getoetst aan het schooljaar van die rij, en aan de maat en de instelling of
  vergelijkingsgroep van de kolom. 70,6% bij 2022/23 was het diplomaresultaat van 2024/25 (en het jaarresultaat van
  2022/23); de controle keek alleen of het getal ergens in de bron stond. Zo'n rij geeft nu een herkansing en, als ze
  blijft, een melding onder het antwoord. Dit geldt voor de mbo-indicatoren en het collegegeld (bronnen die een
  schooljaar meegeven), en alleen in tabellen.
- Percentages uit de mbo-indicatoren krijgen een citatie met maat, instelling of vergelijkingsgroep en schooljaar.

### Studiekeuzedatabase: welke export de app las, in bronregel, CSV en snippet (#981)
- Bij elke lading van de Studiekeuzedatabase legt de app versie, exportdatum, laaddatum en de sha256 van het
  opgehaalde bestand vast. De bronregel onder het antwoord en op het dashboard Opleidingen noemt ze ("export van
  2026-11-06, opgehaald op 2026-11-09, sha256 …"); de CSV-kop en het manifest noemen de volle sha256, zoals de md5
  van een DUO-bestand.
- De snippet leest nog steeds de export van vandaag (LCSK levert geen oudere), maar zijn kop noemt nu de export die de
  app las, en hij waarschuwt als hij een andere leest: dan kunnen de cijfers afwijken.
- Nog open: of de snippet een export mag lezen die de gebruiker zelf bewaarde, zodat hij dezelfde cijfers geeft.

### Dashboard Opleidingen: een instelling buiten het DUO-register heet niet meer "niet gevonden" (#980)
- De Studiekeuzedatabase kent 109 instellingen, het register van de dashboards (DUO) alleen de bekostigde: 54 ervan.
  Voor de rest, zoals Nyenrode en de Open Universiteit, zei het dashboard "niet gevonden in DUO-data", alsof er geen
  studiekeuzedata bestond. Nu staat er dat de instelling niet in het DUO-register staat waarop het dashboard steunt,
  dat de Studiekeuzedatabase er wel gegevens over heeft en dat je ernaar kunt vragen in de chat; ook op de galerijkaart.
- Elf instellingen die de Studiekeuzedatabase anders noemt dan DUO, zoals "Maastricht University" en "HAN University of
  Applied Sciences", worden nu ook onder die naam gevonden.
- `scripts/meet_skdb_dekking.py` meet apart hoeveel instellingen van de Studiekeuzedatabase in het register staan en
  hoeveel daarvan op hun eigen naam te vinden zijn.

### Studiekeuzedatabase: landelijke NSE-thema's, en een toolbeperking heet een toolbeperking (#979)
- De weergave `studie` geeft nu ook de tien landelijke NSE-thema's per vorm (docenten, toetsing, begeleiding, …), met
  het aantal respondenten van het algemeen oordeel; per thema heeft de bron geen aantal. Een antwoord zei "De bron
  geeft de thema's alleen voor HU, niet landelijk", terwijl de bron ze wel heeft: de tool gaf ze niet door.
- Wat een weergave weglaat, zegt het toolresultaat in vaste woorden als beperking van de tool (`toolbeperkingen`):
  bij `opleidingen` de landelijke thema's (die staan bij `studie`), en de thema's als er te veel rijen zijn (die staan
  in de hele tabel).
- Een thema zonder bekend aantal respondenten (geen algemeen oordeel in die rij) heet nu onzeker, net als een oordeel
  op minder dan 30 respondenten.
- Het antwoord zegt niet meer dat het geen bestand kan geven: het toolresultaat en de prompt wijzen naar de knop
  "Download data als CSV" die de app onder een antwoord met een tabel zet.

### Het schema van de Studiekeuzedatabase is te vinden en op te vragen (#978)
- Op test en playground vindt `search_catalog` de Studiekeuzedatabase op een tabelnaam ("tracks", "studieadvies",
  "opendagen") en op "skdb". Een hit noemt de geraakte tabel en wat de chat ermee kan, en de weg naar het schema.
- `dataset_details("skdb:studiekeuzedatabase")` geeft naast de verwijzing naar `get_studiekeuze` het schema uit de export
  van vandaag: de editie (versie, exportdatum, NSE- en 1cijferHO-jaar), wat een leeg veld betekent, en per tabel de
  omschrijving, het aantal kolommen en wat de chat ermee kan. `dataset_details("skdb:studiekeuzedatabase/<tabel>")` geeft
  het schema van één tabel: kolommen met type, korrel, sleutels naar andere bronnen, relaties en jaarkolommen. Een vraag
  naar het schema hoeft dus niet meer "dat kan ik niet raadplegen" te krijgen.
- Per tabel staat wat er kan: een weergave van `get_studiekeuze`, alleen in het pakket leesbaar (`skdb.load`), of bewust
  niet in de chat omdat een andere bron leidend is (wettelijk collegegeld, loon uit CBS-microdata). Kolommen die de chat
  volgens de afspraken niet toont (aantallen studenten en eerstejaars, accreditatie, collegegeld) dragen de leidende bron.
  Zo is te zien of "niet beschikbaar" over de bron gaat of over de tool. De zes weergaven blijven zoals ze waren.
- Alleen de tabelnamen staan in de code; de omschrijvingen, kolommen en types zijn het woordenboek van LCSK en komen
  alleen uit de export, niet uit de repo of de catalogussite. Elk schema-antwoord draagt de bronregel van LCSK.
- Pakket `onderwijsbronnen`: nieuw `skdb.schema(export)`; het catalogusrecord heeft de tabelnamen en de tag `skdb`.
- `relatie` herkent de ruwe SKDB-kolom `opleidingCode` als CROHO-code.

### Een gecombineerde download noemt elke bron, ook LCSK (#977)
- De CSV van een eigen berekening die meer tabellen las, zoals de Studiekeuzedatabase naast DUO, noemt in de kop nu
  elke bron en niet alleen de eerste. Stond DUO vooraan en kwam de Studiekeuzedatabase via `store_get`, dan ontbraken de
  verplichte zin van LCSK, de versie en de link; nu staan ze er in beide volgorden, ook bij een selectie of grafiek op
  zo'n koppeling, na meer stappen en na heropenen van het gesprek. Elke bronregel staat er één keer, met per brontabel de
  inhoudshash of de md5 van het DUO-bestand.
- Zo'n berekening heet onvolledig als één van haar bronnen een afgekapte pagina is, niet alleen de eerste, en ze is zo
  oud als haar oudste bron.

### Vergelijking per hogeschool: geen tabel van één rij onder een conclusie over twaalf (#976)
- De instellingencontrole en `query_data` vielen om op een selectie uit de Studiekeuzedatabase (`KeyError: 'brin'`):
  de app kende alleen de DUO-paren van instellingscode en -naam. De gebruiker zag "een controle kon niet draaien", en
  een selectie op een paar hogescholen gaf "Filter mislukt". De SKDB-kolommen `brin` en `instelling` horen er nu bij.
- Een eigen berekening die op schooljaar filtert (som per instelling over 2021 en 2025) gold niet als bewijs: de
  afhankelijkheidsproef vermenigvuldigde ook de jaarkolom, het filter werd leeg en de proef faalde. Jaarkolommen
  blijven nu staan; wat alleen van het jaar afhangt, telt nog steeds niet.
- Verliest een tabel bij het weglaten van ongedekte getallen meer rijen dan ze houdt, dan houdt de app het antwoord in
  met de meldingen, in plaats van een restant te tonen dat de rest van het antwoord tegenspreekt.

### Een vervolgantwoord houdt de bronregel; na "niet in deze bron" alleen een aanbod (#975)
- Een antwoord zonder toolaanroep dat data uit een eerdere beurt noemt (bijvoorbeeld "Welke sleutels heb je gebruikt
  om die twee te koppelen?" na een analyse op de Studiekeuzedatabase en DUO), krijgt de bronregels van die data
  onder het antwoord, met link. Bij de Studiekeuzedatabase staan daarin de versie en de verplichte zin van LCSK. Het
  telt als het antwoord de bron noemt (DUO, CBS, LCSK, de dataset-ID of de titel) en die bron in de vorige beurt met
  data geladen is; een losse vervolgvraag zonder bron krijgt geen bronregel.
- Meldt een tool dat iets niet in haar bron zit (de Studiekeuzedatabase en een mbo-instelling, WOPI en een hogeschool,
  de mbo-indicatoren en een hogeschool), dan zegt de melding nu zelf: geen vervangende cijfers in dezelfde beurt, een
  andere maat hooguit aanbieden als vraag en pas ophalen als de gebruiker erop ingaat. In review 08 haalde de chat na
  "geen NSE voor mbo" ongevraagd DUO-indicatoren en aantallen op.

### Geplande pakketjobs werken weer op git.sdp.surf.nl (#974)
- De pakketbot (`catalogus:site`, `cbs:laatste-update`) kon zijn botbranch niet pushen: de runner zet zelf een
  credential helper met het job-token, git vroeg die eerst, en een job-token mag niet pushen. De push maakt de lijst
  met helpers nu eerst leeg, zodat alleen `PAKKETBOT_TOKEN` gebruikt wordt.
- `cbs:laatste-update` faalde op `tests/test_release.py`: de relatieve `UV_CACHE_DIR` van de geplande jobs kwam bij
  `uv build` in de pakketbron terecht en ging de sdist in. De cache staat nu absoluut onder `$CI_PROJECT_DIR`, net als
  bij `pytest`.

### Dashboards: afdrukken, telefoon en minder verzoeken (#973)
- **Afdrukken:** een brede tabel (Opleidingen, 11 kolommen) werd op papier afgekapt; nu past hij in de breedte, met een
  kleinere letter, de kolomkoppen op elke pagina en geen rij over twee pagina's. De NSE-thema's (Opleidingen) en de
  definities van de kengetallen (Financiën) gaan bij het afdrukken open en daarna weer dicht.
- **Telefoon:** op 390 px scrolde Mijn instelling een paar pixels zijwaarts (tot 26 px): de tekst in de smalle
  kerncijfertegels paste niet. De regel onder het getal breekt nu af, "ten minste" mag boven het getal staan, en in een
  smalle tegel valt het decoratieve icoon weg.
- **Personeel:** een hogeschool of mbo-instelling vraagt `/api/dashboard/personeel` niet meer op en krijgt geen laadvlak;
  alleen een universiteit, of een instelling die de lijst niet kent (dan beslist de server).

### Beheer: `audit:python` weer groen, LCSK-melding bij de promotie (#972)
- `audit:python` negeert de tien filelock-CVE's van 26-10 bewust, elk met reden in SECURITY.md S12 (herzien uiterlijk
  06-12-2026, weg zodra litellm `filelock<4.0` loslaat). De job is weer groen, zodat een nieuwe CVE opvalt; een test
  houdt de lijst in de job en in S12 gelijk.
- `scripts/promotie.py promote` meldt bij de eerste promotie die de Studiekeuzedatabase naar playground brengt (na
  2.8.0) dat LCSK binnen drie weken een link of pdf moet krijgen (info@lcsk.nl, art. 4.6 van de leveringsvoorwaarden);
  `docs/promoten.md` heeft er een checklistregel voor.

### Snippets, bronblok en licentie (#971)
- Snippets: de installatieregel in de kop installeert `onderwijsbronnen[analyse]` (pandas en openpyxl) en, bij een
  grafiek, plotly. Zonder die extras faalde een snippet bij `import pandas`, en de financiën van DUO bij het lezen van
  de Excel-bestanden.
- Studiekeuzedatabase: een instellingsnaam zoekt op het begin van een woord, zoals de opleidingsnaam (#960): "school"
  vindt niet meer elke hogeschool.
- Dashboards: het bronblok noemt titel en link ook bij SBB, RIO en de Inspectie; het leest het dataset-ID uit dezelfde
  lijst als de rest van de chat (#967).
- Licentie: voor elke DUO-bron geldt CC0 1.0, volgens de hergebruikverklaring van DUO; ook de accreditatiedatums
  noemen nu CC0 in plaats van CC-BY.
- Pakket `onderwijsbronnen` 0.11.2: de CREBO-cache staat in `~/.cache/onderwijsbronnen` (`ONDERWIJSBRONNEN_CACHE`);
  `RIODATA_CACHE` en `~/.cache/riodata` werken nog.

### Collegegeld geciteerd, financiën binnen de grens, geen stille uitval (#970)
- De bedragen van het wettelijk collegegeld (voltijd, minimum en maximum voor deeltijd en duaal) krijgen een citatie
  met studiejaar, vorm en de wettekst als bron, ook in een antwoord dat andere data gebruikt; ze staan nu ook in de
  CSV-export van de citaties.
- De financiën van bestuur 40833 (ROC van Amsterdam, ROC van Flevoland en ROC TOP) passen weer binnen de grens van een
  toolresultaat (12.587 → 11.817 tekens op de editie 2021-2025): de methode van het sectorcijfer staat er één keer in,
  een jaar zonder signalering en een groep zonder jaren staan er niet als lege lijst in. De noot ("tel of middel ze
  nooit"), de voorbehouden en de data_key staan vooraan, zodat ze ook bij een langer resultaat niet wegvallen.
- Een storing bij RIO of DUO is geen stilte meer: een regiovergelijking via onderwijslocaties en een fusieregel (in een
  DUO-reeks en bij de financiën van een bestuur) krijgen een vaste regel welk deel niet is nagegaan en waarom. Faalt
  RIO voor één instelling, dan doen de andere nog mee.
- Haalt het model na "Meer instellingen passen" zelf een instelling op die de gebruiker niet koos, dan vangt de controle
  dat nu ook op, zoals bij studies. Is na drie keuzevragen geen keuzekaart meer mogelijk, dan stelt het model de keuze
  als vraag in het antwoord.

### Chat: een codeverzoek toont de code van de juiste stap (#969)
- Heeft de laatste datastap geen code (collegegeld, een Inspectie-oordeel, mbo-indicatoren, accreditatie, een instelling
  uit RIO), dan zegt een vaste zin onder het antwoord dat er voor die stap geen code is. Eerder kwam daar de code van
  een eerdere stap, alsof die bij het antwoord hoorde. In een heropend gesprek zonder nieuwe datastap verwijst de zin
  naar "Bekijk code" bij het eerdere antwoord. Het codeblok noemt de stap waar de code bij hoort.
- Een vraag als "Wat is de CROHO code van …", "brin code", "de code van de Universiteit Utrecht", "ISCED code 0613" of
  "Python-cursussen" krijgt geen codeblok meer: alleen een verzoek om programmacode telt.
- Getallen in het codeblok krijgen geen citatie meer.
- Een UWV- of ROA-stap zonder selectie erna heeft nu ook code onder "Bekijk code".

### Scope: toelatingsvragen smaller, de afbakeningskaart opent de vo-context niet meer (#968)
- Een vo-vraag met een los toelatingswoord of een graad, zoals "Hoeveel leerlingen worden toegelaten tot het vwo?",
  "Hoeveel basisschoolleerlingen krijgen een vwo-advies na de toelatingstoets?" of "Hoeveel leraren in het vo hebben
  een master?", krijgt weer de vaste uitleg dat po en vo buiten het profiel vallen. Een toelatingsvraag over een
  ho-opleiding ("Welk profiel heb ik met havo nodig voor Verpleegkunde?", "Welke vakken moet ik met vwo hebben voor de
  bachelor Psychologie?") blijft gewoon beantwoord.
- Wie op de vraag "Hoeveel leerlingen?" de optie "Landelijk: mbo, hbo en wo samen" kiest, krijgt geen vo-tabellen meer
  bovenaan de zoekresultaten: een optie op een kaart van de app zelf telt niet als vraag naar vervolgonderwijs.

### Financiën van een bestuur: geen "alle jaren" en geen "financieel sterk" tegen de bron in (#964)
- `get_bestuursfinancien` geeft per eenheid `ten_opzichte_van_sector`: per kengetal de verslagjaren onder, gelijk aan en
  boven het sectorcijfer (uit het verschil van de afgeronde waarden; een jaar met een lege waarde apart), en
  `onder_signaleringswaarde`: per kengetal de jaren met een signalering. Het model hoeft geen conclusie over meerdere
  jaren meer zelf af te leiden; in review 08 noemde het ROC Midden Nederland "in alle jaren gelijk aan of beter dan de
  sector", terwijl 2021 eronder lag.
- Boven of onder het sectorcijfer, nooit beter of slechter: een hoge solvabiliteit of liquiditeit is niet vanzelf beter.
- De voorbehouden en de noot onderscheiden een berekend drempelsignaal van een oordeel van de Inspectie; geen
  signalering betekent alleen dat geen kengetal onder een signaleringswaarde valt, geen "financieel sterk". De
  dashboardkaart krijgt dezelfde voorbehouden.

### Citaties voor bronwaarden onder 1.000 (#963)
- Een getal onder 1.000 uit de financiën, WOPI of de Studiekeuzedatabase krijgt nu een citatie, zoals de
  numerus-fixuscapaciteit van 71, 170 of 312 plaatsen. Voorwaarde: het getal is exact de waarde uit de bron en de zin of
  tabelrij noemt waarover het gaat (opleiding, instelling, bestuur). Een jaartal, code of rangnummer krijgt er geen.
- De getalcontrole verandert niet: kleine getallen elders geven geen nieuwe meldingen.

### Vier toolfouten uit handmatige review 08 (#960, #965, #966, #967)
- Studiekeuzedatabase: een opleidingsnaam zoekt op het begin van een woord. "ICT" vond ook "Conflict Resolution and
  Governance" en "International Crimes, Conflict and Criminology"; op de export van 6 november geeft de voltijd
  ICT-vraag nu 31 rijen in plaats van 34, en de CSV-export bevat dezelfde selectie (#960). Een vraag naar aantallen
  studenten vindt de Studiekeuzedatabase niet meer als kandidaat (daarvoor is DUO leidend), een vraag naar
  studenttevredenheid wel.
- Personeel van de universiteiten (WOPI): een algemene vraag ("Hoeveel personeel werkt er bij de Universiteit
  Utrecht?") geeft wetenschappelijk personeel en OBP naast het totaal, in plaats van alleen het totaal (#965).
- Arbeidsmarktperspectief (ROA): een regionaam die bij meer ROA-regio's past, zoals "Utrecht" (provincie Utrecht of
  arbeidsmarktregio Midden-Utrecht) of "Limburg", krijgt een vaste aanname die de gekozen regio en de andere noemt. Het
  antwoord zegt dan niet meer dat ROA geen cijfers per arbeidsmarktregio heeft (#966).
- Zoeken in de catalogus: de kandidaten van ROA, SBB en de Inspectie hebben weer een dataset-ID in plaats van "?" (#967).

### Chat: de code van de app bij een codeverzoek, eerst kiezen bij meer studies, koppelen zonder rijen te verliezen (#959, #961, #962)
- Vraagt de gebruiker om de code of een script om een uitkomst zelf na te rekenen, dan zet de app de code van de laatste
  datastap van het gesprek onder het antwoord, onder de kop **Code**: dezelfde code als onder "Bekijk code" bij die
  stap, met de juiste invoer (bijvoorbeeld `skdb.lees(*skdb.haal_op())` met de sleutel uit de omgeving). De chat schrijft
  geen eigen script meer met een verzonnen invoerbestand of kolomnamen. Een vraag naar een CROHO-, BRIN- of
  opleidingscode is geen codeverzoek.
- Vindt de Studiekeuzedatabase meer studies of instellingen bij een naam, dan zegt de melding vast dat de chat de keuze
  stelt en wacht. Haalt het antwoord toch studies op die de gebruiker niet koos, dan vangt een controle dat op en vraagt
  de chat eerst welke studie bedoeld is.
- Koppelen van twee bronnen: `relatie` geeft bij koppelkandidaten een vaste koppelregel mee, en de koppelzin van de
  Studiekeuzedatabase en de systeemprompt zeggen hetzelfde: eerst `relatie`, dan een left join vanuit de tabel van de
  vraag. Een rij zonder match blijft zichtbaar met een leeg veld en uitleg, nooit met 0, en verdwijnt niet door een
  inner join of `dropna`.

### `koppelbaar_via` noemt alleen codes; een naam in `relatie` draagt een waarschuwing (#958)
- `search_catalog` en `dataset_details` noemen in `koppelbaar_via` alleen codesleutels (brin, croho, crebo, gemeente,
  provincie, schooljaar, …). `instellingsnaam` en `gemeentenaam` staan er niet meer in: op een naam plant het model
  geen koppeling tussen bronnen. Het catalogusrecord houdt ze wel in `_sleutels`.
- `relatie` mag nog op een naam koppelen, als zwakke sleutel. Elke sleutelkolom en koppelkandidaat op een naam heeft
  een `waarschuwing`: de spelling verschilt per bron en na een fusie of naamswijziging past een oude naam niet meer.
  Koppel liever op een code; koppel je toch op naam, controleer dan welke rijen geen match hebben.
- Pakket `onderwijsbronnen`: `Sleutel.op_naam` markeert de twee namen.

### Het model ziet vóór het laden via welke sleutel een dataset koppelt (#958)
- `search_catalog` en `dataset_details` noemen per dataset `koppelbaar_via`: de sleutels waarop hij met een andere bron
  koppelt (brin, croho, crebo, gemeente, provincie, schooljaar, …). Een zoekhit noemt ze kort, het detailrecord per
  sleutel met de kolom, of waarom een dataset geen sleutel heeft. Bij een vraag over twee bronnen (NSE uit de
  Studiekeuzedatabase naast instroom uit DUO) plant het model de koppeling zo vóór het laadt, in plaats van eerst te
  laden en dan te ontdekken of het past.
- Eén lijst: de sleutels staan in het pakket (`onderwijsbronnen.sleutels`), met de kolomnamen per bron en een pure
  vertaling van de waarden. `relatie`, het datasetcontract (`join_sleutels`) en het schema van de Studiekeuzedatabase
  gebruiken dezelfde lijst; de connectoren in de chat en de voorvoegsels in het contract zijn weg.
- `relatie` noemt de sleutels voortaan bij hun canonieke naam: `brin` in plaats van `instellingscode`, `croho` of `crebo`
  in plaats van `erkende_opleiding`. Nieuw herkend: `VESTIGINGSCODE` (vestiging), het bestuursnummer, de gemeente en
  provincie van een mbo-instelling en de woonprovincie, de SOI-rubriek en het ROA-opleidingstype. `DIPLOMAJAAR` telt niet
  meer als schooljaar (CH-41), en een opleidingscode met voorloopnul (04181) is dezelfde als 4181.
- Elk catalogusrecord heeft `_sleutels` of een reden waarom niet. Het veld scoort niet mee in `search_catalog`: de
  zoekhits zijn gelijk gebleven; de retrieval-baseline is alleen op de nieuwe catalogusdigest opnieuw vastgelegd.

### Nieuw dashboard Opleidingen voor hogescholen en universiteiten, op test en playground (#957)
- Per opleiding en vorm van de eigen instelling: het oordeel van studenten (NSE) met het aantal respondenten,
  doorstroom naar jaar 2, diplomarendement en numerus fixus, met het landelijke cijfer van LCSK ernaast. De tabel staat
  op naam en sorteert op naam, graad, vorm of plaats: het dashboard rangschikt geen opleidingen of instellingen en
  geeft geen oordeel boven of onder landelijk. Aantallen studenten en eerstejaars staan op Mijn instelling (DUO), niet
  hier (#878).
- De tien NSE-thema's per vorm achter een uitklap, met het aantal respondenten van het algemeen oordeel (het aantal per
  thema is onbekend); de numerus-fixuslijst met capaciteit, studiejaar en voertaal; en per opleiding de arbeidsmarkt
  van de opleidingsrichting (mediaan salaris, werkloosheid, baan op niveau) met het ROA-opleidingstype: landelijke
  cijfers per rubriek, niet over de eigen afgestudeerden, en niet voor een wo-bachelor.
- Een oordeel op minder dan 30 respondenten heet onzeker, zoals in de chat; een leeg vak is "geen cijfer", nooit 0.
- Het bronblok noemt versie, NSE-jaar en 1cijferHO-jaar van de export, de herkomst van studieverloop en arbeidsmarkt en
  de verplichte vermelding van LCSK met link naar lcsk.nl/over-ons/studiekeuzedata-raadplegen. De verantwoording staat
  in de documentatie (Dashboards).
- Alleen waar de sleutel van de Studiekeuzedatabase staat; elders staat het dashboard niet in de galerij. Een
  mbo-instelling krijgt een vaste melding: de bron heeft alleen hbo en wo. Chat en dashboard delen één lading van de
  export.
- Nieuw eindpunt `/api/dashboard/opleidingen`.

### Opleidingen in het hbo en wo uit de Studiekeuzedatabase van LCSK, op test en playground (#957)
- Nieuwe tool `get_studiekeuze`: per opleiding van een hogeschool of universiteit het oordeel van studenten (NSE) naast
  het landelijke oordeel over dezelfde studie, doorstroom naar jaar 2, diplomarendement en numerus fixus met
  capaciteit; per landelijke studie de arbeidsmarkt van de SOI-rubriek en het ROA-opleidingstype; de
  numerus-fixuslijst; en de doorstroom van mbo-4 naar hbo en van bachelor naar master. Selecteren, sorteren, afronden en
  het landelijke oordeel doet de code; sorteren kan alleen op naam, NSE-oordeel of doorstroom naar jaar 2, en zo'n
  sortering heet altijd een rangorde op één cijfer, nooit een kwaliteitsoordeel. De verantwoording daarvan staat in de
  documentatie (Databronnen).
- Weergave `toelating`: per opleiding de wettelijke vooropleidingseisen voor havo, vwo en mbo (uit de regeling RATHO,
  via LCSK), met de instellingen die dezelfde eisen noemen. Een vraag als "Welk profiel heb ik met havo nodig voor
  Verpleegkunde?" krijgt daarom niet meer de vaste uitleg dat po en vo buiten het profiel vallen.
- Volgens de afspraken over de leidende bron (#878) geeft de tool geen aantallen studenten en eerstejaars (daarvoor
  blijft DUO de bron), geen wettelijk collegegeld (`get_collegegeld`), geen accreditatie (`get_accreditatie`) en geen
  aansluiting studie-baan (ROA). Bij de NSE-thema's zegt het antwoord dat het aantal respondenten per thema onbekend is.
- Alleen hbo en wo: een vraag over een mbo-instelling krijgt een vaste melding. Een leeg veld blijft leeg (geen 0); bij
  minder dan 30 respondenten noemt het antwoord het oordeel onzeker.
- Elke uitkomst noemt onder het antwoord de verplichte bronvermelding van LCSK (leveringsvoorwaarden v25.1), met het
  versienummer van de export, het NSE-jaar, de oorspronkelijke bron van de cijfers (zoals 1cijferHO, CBS-microdata,
  RATHO of Studielink) en een link naar lcsk.nl/over-ons/studiekeuzedata-raadplegen.
- Alleen waar de sleutel `STUDIEKEUZEDATABASE_API_KEY` staat (test en playground); daar ook suggestievragen op het
  startscherm (categorie Studiekeuze) en een rij LCSK in het databronnenvenster. Development en productie zien de bron
  niet. De suggestievragen volgen het profiel, zoals de andere: een hogeschool of universiteit vraagt naar het oordeel
  van studenten naast landelijk, de numerus fixus en de toelating van haar eigen opleidingen; een mbo-instelling naar de
  doorstroom van een mbo-opleiding naar het hbo (de bron heeft geen mbo-instellingen); zonder profiel staan er algemene
  vragen zonder vaste instellingsnaam.
- Pakket `onderwijsbronnen`: nieuwe bron `skdb` (`skdb.load`, `skdb.lees`, `skdb.haal_op` en de overzichten, waaronder
  `skdb.toelating`) die de dagexport met de eigen sleutel van de gebruiker ophaalt; er staat geen data van LCSK in de
  repo of het pakket. Het ID `skdb:studiekeuzedatabase` staat in het ID-contract en, waar de sleutel staat, in de
  zoekcatalogus van de chat.

### `/mcp` op test: de sleutel staat in een eigen secret buiten Flux (#941)
- `MCP_API_KEYS` komt op test uit het secret `onderwijsdata-chat-mcp` in plaats van `onderwijsdata-chat-secrets`. Dat laatste
  beheert Flux uit git en zette een met kubectl toegevoegde sleutel binnen een minuut terug, waarna `/mcp` na elke uitrol
  weer 404 gaf. Het nieuwe secret staat niet in git; het aanmaken staat bij de env in `manifests/test/values.yaml`.
- Zonder dat secret blijft `/mcp` uit (`optional`), zoals voorheen. De chat en `/health` veranderen niet.

### `/mcp` op test: `APP_URL` en een runbook voor de sleutel (#941)
- `manifests/test/values.yaml` zet `APP_URL` op de testapp, zodat `vervolg` in een `/mcp`-resultaat naar test wijst in plaats
  van naar playground. `tests/test_manifests.py` toetst dat hij gelijk blijft aan de host van de ingress.
- `docs/mcp.md` beschrijft hoe de beheerder de sleutel op test zet (`sops set`, MR, rollout restart) en hoe de controle
  met de MCP Inspector gaat. De sleutel zelf zet de beheerder buiten een LLM-sessie; zonder sleutel geeft `/mcp` op test 404.

### Zichtbaar of MCP aan staat (#941, audit L-07)
- `/version` heeft een veld `mcp`: `true` als `/mcp` aan staat (`MCP_API_KEYS` gezet), anders `false`. Zo is na een
  deploy zonder sleutel te zien of de MCP-server er is; over de sleutels zelf zegt het niets.
- Staat `APP_URL` gezet (een omgeving die `/mcp` hoort aan te bieden, zoals test) maar ontbreekt `MCP_API_KEYS`, dan
  logt de start een WARNING in plaats van een INFO-regel.

### Limieten op /mcp, los van de chat (#940)
- Rate limit per sleutel (`MCP_RATE_LIMIT`, 60) en per IP (`MCP_RATE_LIMIT_IP`, 120, ook voor een foute sleutel) per
  `MCP_RATE_WINDOW_S` (60 s): daarboven HTTP 429 met `Retry-After`. Achter de ingress is het IP dat van de ingress zolang
  `FORWARDED_ALLOW_IPS` niet gezet is; dan werkt de grens per IP als totaalgrens voor `/mcp`.
- Hooguit `MCP_MAX_GELIJKTIJDIG` (4) verzoeken tegelijk; een volgend krijgt na `MCP_WACHT_S` (1 s) een 503 met
  `Retry-After`, geen lange wachtrij. Toolaanroepen draaien in eigen threads, los van die van de chat.
- Een toolaanroep stopt na `MCP_TOOL_TIMEOUT_S` (30 s) met een MCP-fout; een resultaat boven `TOOL_RESULT_MAX_CHARS`
  wordt afgekapt tot een geldige envelope met `melding`, `begin`, `bewijs` en `vervolg`.
- Voorzichtige standaarden; de definitieve waarden volgen uit de belastingsmeting (#942).

### /mcp alleen met een API-sleutel (#939)
- Elk verzoek op `/mcp` draagt `Authorization: Bearer <sleutel>` met een sleutel uit `MCP_API_KEYS`; anders 401. Meer
  sleutels tegelijk (kommagescheiden), zodat een sleutel kan roteren zonder onderbreking en elke consument een eigen
  sleutel heeft. Constant-time vergeleken; de sleutel komt nooit in een log of foutmelding, het log noemt per aanroep
  een sleutel-ID (`sleutel_len=… sleutel_hash=…`).
- `manifests/test/values.yaml` leest `MCP_API_KEYS` optioneel uit de secret, met een nieuw sjabloon
  `manifests/test/secret.yaml.example`. De waarde zetten is beheer (#941). Aanmaken, zetten en roteren:
  `docs/mcp.md`.

### Mijn instelling: de financiën van het bestuur en, op test, het personeel van de universiteit (#935, #936)
- Nieuwe kaart **Financiën van het bestuur** (mbo, hbo en wo): per verslagjaar solvabiliteit I en II, liquiditeit,
  rentabiliteit en rijksbijdragen van het bestuur van de instelling, naast het gewogen sectorcijfer van de Inspectie, met
  de signaleringswaarden als stippellijn en als signaal in woorden (geen oordeel) en de vaste voorbehouden: het cijfer
  geldt voor het hele bestuur en zegt niets over de kwaliteit van het onderwijs. Een sector die DUO anders toerekent en
  andere instellingen onder hetzelfde bestuur staan erbij. Geen ranking van besturen. Een instelling zonder bestuur in
  DUO's adressenbestand krijgt een nette melding; een lege waarde blijft leeg (geen 0).
- Nieuwe kaart **Personeel (wo)**, alleen waar `ENABLE_WO_PERSONEEL` aan staat (test): fte zonder GEZO per jaar uit WOPI,
  naar wetenschappelijk personeel en OBP en het aandeel tijdelijk, met de vaste zinnen (peildatum 31 december, fte is
  geen aantal personen, zonder GEZO). Een hogeschool of mbo-instelling krijgt geen kaart; een universiteit buiten WOPI de
  vaste melding.
- Nieuwe eindpunten `/api/dashboard/financien` en `/api/dashboard/personeel`. Ze geven 404 waar hun bron geen antwoord
  geeft, en de pagina vraagt ze dan niet op (`bronnen` uit `/api/config`). Een kaart die niet laadt, staat bovenaan als
  onderdeel dat niet laadde en breekt de rest van het dashboard niet. Het bronblok noemt de editie, de peildatum en bij de
  financiën de publicatiedatum.
- De kaarten rekenen met de functies van de chat-tools (`tools/financien.py`, `tools/wo_personeel.py`), zonder de
  aanwijzingen aan het model en zonder iets in de store te bewaren.

### De dagelijkse bron-ping bewaakt ook de Studiekeuzedatabase, zonder sleutel (#878)
- Nieuwe ping `skdb-openapi` in `bron:ping`: leest de openbare OpenAPI-spec van LCSK (`api.skdb.nl/v1/openapi.json`)
  en is rood zodra `/export/json` geen ZIP meer levert of een van de negen tabellen van `get_studiekeuze` niet meer in
  de API staat. De melding noemt het pad of de tabel die ontbreekt.
- De tabellen komen uit de code (de tabellen die de zes weergaven lezen), niet uit een vaste lijst: een weergave die
  een tabel gaat lezen, valt vanzelf onder de ping.
- De sleutel van LCSK is niet nodig en staat niet in CI (afspraak #878): de ping stuurt hem ook niet mee als hij in de
  omgeving staat. De inhoud van de export (velden, aantallen) ziet de ping daardoor niet.

### Na heropenen tellen alleen eigen antwoorden als bewijs, en feedback zegt of het antwoord van de server kwam (#876)
- Een getal uit een eerder antwoord telt als gedekt. Na heropenen of herverbinden komt dat antwoord uit de browser;
  het telt nu alleen als de server het zelf schreef, dus als de hash van de tekst een rij in `beurtbewijs` heeft
  (ADR-009). Een antwoord zonder rij telt niet, ook niet als eerder gesprek voor de weigering van een getal zonder
  data: een gesprek van vóór het bewijs per antwoord (#875), een herstart vóór het opslaan, een gestopt antwoord of een
  tekst die de browser veranderde. Zo'n vervolgvraag krijgt daardoor vaker een herschrijving of een weggelaten getal. Een levend
  gesprek verandert niet.
- De meldingen van de controles onder een antwoord staan nu ook in zijn rij (nieuwe kolom `controle`, op SQLite en
  PostgreSQL vanzelf toegevoegd bij de start; oudere rijen krijgen een lege lijst). De feedbacktrace leest de controle
  daar, niet uit het gesprek dat de browser opsloeg, en krijgt `tekst_hash` en `server_beurt`. Feedback op een antwoord
  zonder rij wordt aangenomen met `server_beurt: false`. Het overzicht voor het team (`scripts/antwoordfeedback.py`)
  toont het.
- De export van "Mijn gegevens" en de privacytekst noemen de meldingen van de controles bij het bewijs per antwoord.

### Cijfers via MCP: aantallen per jaar en instellingen vergelijken (#708)
- Twee sessieloze datatools in de MCP-server, via stdio en `/mcp`: `aantallen_per_jaar` geeft het aantal studenten,
  eerstejaars of inschrijvingen van één mbo-, hbo- of wo-instelling, of van één hbo/wo-opleiding daar, per studiejaar
  met het verloop; `vergelijk_instellingen` zet die reeks voor twee tot acht instellingen naast elkaar, met de
  volgorde in het laatste gedeelde jaar. Bron: DUO.
- Eén aanroep haalt op en rekent met dezelfde code als de chat: het recept van `get_maat`, per opleiding op het
  niveaubestand van de maat, en `compute_kpi` voor het verloop. Geen `data_key` naar buiten, geen toestand per
  gebruiker. Elk resultaat heeft `bewijs` (dataset, recept, teldefinitie, versie van het DUO-bestand) en `vervolg` met
  dezelfde vraag als link naar de volledige app.
- Fail-closed zoals de chat: alleen instellingen uit het register (mbo, hbo, wo); een vo-school, een onbekende naam of
  mbo naast hbo/wo is een fout met de reden. De sleutel, limieten, tijdslimiet en het afkappen van `/mcp` gelden ook
  hier. Landelijke cijfers, mbo per opleiding, rapporten, exports en arbeidsmarkt blijven in de volledige app.
- De chat zelf verandert niet.

### De catalogustools van de MCP-server ook over HTTP, op /mcp in de app (#706)
- `search_catalog`, `dataset_details` en `dataset_counts` zijn nu ook bereikbaar als streamable-http-endpoint op `/mcp`,
  in dezelfde app en pod als de chat, zodat SURF AI Chat (EduGenAI) ze als extensie kan aanroepen. Stateless, met
  JSON-antwoorden: geen sessie per client. Dezelfde definities, instructies en uitvoering als de stdio-server
  (`python mcp_server.py`, ongewijzigd), dus dezelfde envelope met `bewijs` en `vervolg`, scopegrens en statussen.
- Zonder sleutels in `MCP_API_KEYS` bestaat `/mcp` niet (404, ook voor GET); `/health`, `/version` en de chat werken
  zoals voorheen. Nog op geen omgeving: eerst test (#941).

### Test kwam niet meer op: `mcp_server.py` zat niet in het image (#706)
- De Dockerfile kopieerde `mcp_server.py` niet, dus de pod crashte bij het opstarten met "No module named 'mcp_server'" en test gaf "no available server". `tests/test_dockerfile_modules.py` toetst nu dat elke module in de root en elk pakket in de Dockerfile staat.

### Opslagquotum per gebruiker (#682, S24)
- Per gebruiker bewaart de server hoogstens 1000 gesprekken en 500 rapporten en dashboards, samen hoogstens 100 MB
  (`MAX_GESPREKKEN_PER_GEBRUIKER`, `MAX_WERKBOEKEN_PER_GEBRUIKER`, `MAX_OPSLAG_PER_GEBRUIKER_MB`; `0` zet een grens uit).
- Daarboven wordt een nieuw gesprek of rapport niet bewaard, en zegt de app dat de opslag vol is: verwijder oude
  gesprekken of rapporten en probeer het opnieuw. Wat er al staat, blijft; een bestaand gesprek bijwerken mag.

### Metrics voor de productiemonitoring, en de SRAM-gegevens in de database (#678, #984)
- `GET /metrics` geeft de metrics van de pod in het formaat van Prometheus: HTTP-verzoeken, duur en 5xx per route,
  open chatverbindingen en lopende runs, modelaanroepen (aantal, fouten, duur, tijd tot de eerste chunk, tokens),
  sandboxruns en time-outs, geweigerde verzoeken per limiet en het aantal keren dat een limiet zonder database telde.
  Het eindpunt bestaat alleen met `METRICS_TOKEN` in het secret en vraagt dan dat token als bearer; zonder token 404.
  Geen label noemt een gebruiker of een vraag. De SLO's en alertvoorstellen staan in "Kwaliteit & veiligheid" (#678).
- Naam, e-mail en organisatie uit SRAM staan tijdens de sessie in de database (`oidc_gebruikers`) in plaats van in het
  geheugen van de server: een herstart of een tweede server kent ze nog. Zelfde grenzen als eerder (24 uur, hooguit
  1000 accounts); uitloggen, "verwijder al mijn gegevens" en de nachtelijke opschoning halen ze weg (#984).
- De tellers van wat er tegelijk mag (verbindingen, runs, sandbox) blijven bewust per server; het besluit staat in
  ADR-011 en "Operatie" (#984).

### Tokenbudget per gebruiker (#678)
- Elke vraag, verduidelijking en elk rapport telt mee voor een dag- en een maandbudget per gebruiker, gewogen naar wat
  het model kost (nieuwe invoer x1, uit de cache gelezen x0,1, cache geschreven x1,25, uitvoer x5). Standaard rond de
  75 typische vragen per dag (`TOKENBUDGET_DAG=1500000`) en tien keer zoveel per maand (`TOKENBUDGET_MAAND`); `0` zet
  een grens uit.
- Boven het budget krijgt de gebruiker een melding wanneer het weer kan, en start er geen modelaanroep. Gesprekken en
  rapporten blijven gewoon te openen.
- De telling staat in de database (`tokengebruik`, per dag, onder een hash van de accountnaam, 62 dagen), gedeeld door
  alle pods. Faalt de database, dan gaat het chatten door.

### Productie draait bewust één pod; een uitrol zegt "De app wordt bijgewerkt" (#677)
- Besluit 09-11: de eerste productie draait één pod (ADR-011). De chart heeft geen HPA-knop meer
  (`autoscaling.enabled` liet zonder HPA-template alleen `replicas` weg); `tests/test_manifests.py` toetst per omgeving
  de gerenderde chart: één replica, geen HPA, geen PDB. Opschalen is de vervolgepic #984.
- Stoppen: de pod wacht eerst 5 s (`preStop`), zodat Traefik hem loslaat voordat uvicorn stopt met luisteren; daarna
  krijgen lopende HTTP-verzoeken 45 s, binnen de termijn van 60 s.
- Sluit de server een chat voor een uitrol of herstart (WebSocket-code 1012), dan zegt de voettekst "De app wordt
  bijgewerkt. De verbinding komt vanzelf terug." en blijft de app tot 12 minuten opnieuw verbinden. Eerder gaf hij na
  ± 15 s op met "Geen verbinding.", terwijl een uitrol op test minuten duurt.
- `docs/operatie.md`, `docs/deployment.md` en `manifests/README.md` zeggen wat één pod betekent (elke uitrol een
  onderbreking, limieten per proces); `docs/operatie.md` beschrijft de beschikbaarheid: best effort, geen vaste
  onderhoudsvensters, en wat gebruikers bij een uitrol of storing zien.

### Manifests voor staging-otc en production-otc (#674)
- De cluster `production` is op 2026-09-15 uitgezet; de SDP-productie is `production-otc`, met `staging-otc` ervoor.
  `manifests/staging-otc` en `manifests/production-otc` zijn voorbereid op basis van playground: vaste release-pin,
  `strategy: Recreate`, `APP_ENV=production`, opschoning na de bewaartermijn aan, host
  `onderwijsdata-chat.<staging|production>.sdp.surf.nl` (de conventie van andere OTC-tenants, zoals edugenai en han-ai-assist).
- Er rolt nog niets uit: de registratie in `kubernetes-clusters`, de tenant en `secret.yaml` ontbreken nog (zie #674).

### Dashboards: een afgedrukte grafiek houdt zijn hoogte (#1444)
- Bij afdrukken of bewaren als pdf werd een dashboardgrafiek niet alleen smaller maar ook lager (240 px werd ongeveer
  124 px), terwijl de letters even groot bleven. De y-astitel viel aan beide kanten weg, staaflabels liepen over elkaar
  en onder de grafiek bleef de halve kaart leeg. Nu gaat alleen de breedte naar de pagina; de hoogte blijft die van het
  scherm.

### Bronnen: catalogusstand met controledatum, en geen herstelhint bij uitval (#1420, #1421)
- De pagina **Actualiteit van de bronnen** (`/bronnen`) zegt dat de datums de stand van de catalogus zijn bij de
  laatste controle, niet live bij de bron opgevraagd. Per dataset staat de controledatum erbij ("Gecontroleerd op"), per
  bron de oudste; de uitleg van `/api/bronactualiteit` staat op de pagina (#1420).
- Is CBS, DUO of RIO niet bereikbaar (serverfout, time-out, geen verbinding), dan stuurt de toolmelding het model niet
  meer naar andere argumenten, bestanden of dimensies: ze zegt dat die nu niet helpen en dat het meldt dat de bron niet
  bereikbaar is. `get_cbs_dimension` zegt dan niet meer "niet gevonden", een tool op slot noemt geen alternatieve tool,
  en de systeemprompt heeft er een regel voor. Een weigering (HTTP 4xx, 429) houdt haar herstelhint (#1421).

### Dashboards: afgedrukte grafieken passen op de pagina (#1412)
- Een dashboard dat vanuit een breed venster werd afgedrukt of als pdf bewaard, kapte de grafieken rechts af: Chart.js
  hield de schermbreedte aan (1350 px tegen ~718 px op A4). Bij afdrukken worden de grafieken nu op paginabreedte
  geschaald, in hun eigen verhouding, en daarna weer op schermmaat gezet.

### Chat: landelijk vsv-cijfer is niet het OCW-cijfer, en geen eigen ho-uitvalcijfer (#1405, #1406)
- `get_cbs_data` geeft bij CBS 85368NED een vaste `definitienoot`: het is niet het cijfer nieuwe vsv'ers van OCW/DUO
  (andere definitie en populatie: bekostigd, DUO-registratie, leeftijdsgrens; dat ligt lager). De optie "Voortijdig
  schoolverlaten, landelijk (CBS)" op het uitvalformulier en de systeemprompt zeggen het ook (#1405).
- Uitval in het hbo of wo: de app heeft geen uitvalcijfer en het model rekent er geen uit CBS 83286NED/83282NED ("uit
  het hbo op peilmoment" telt de overstap naar het wo mee, alle hbo-starters, laatste cohort 2022). Het zegt dat en
  verwijst naar de Factsheet Studiesucces van de Vereniging Hogescholen (besluit b, #1406).

## 2.8.0 — 2026-11-06

### Citaties, telling en export voor de financiën en WOPI; suggesties en vindbaarheid per omgeving (#956)
- Een antwoord met de financiën van een bestuur (`get_bestuursfinancien`) of met WOPI-personeel (`get_wo_personeel`)
  heeft nu citaties: elk kengetal van bestuur en sector, het verschil, de rijksbijdragen, de signaleringswaarde (met de
  Inspectie als bron) en elk fte-, personen- en aandeelcijfer, met eenheid en selectie (bestuur of instelling,
  verslagjaar of peildatum, variant, met of zonder GEZO). Ook een getal met een decimale komma (solvabiliteit 0,69,
  6.184,36 fte) krijgt een citatie als het op een waarde van deze tools past.
- De tabel achter het resultaat staat in de store, met bron, dataset (`duo:financien`, `unl:wopi`), editie of
  peildatum en laadaanroep: de CSV-export met inhoudshash werkt, de data komt na een herstart uit haar recept terug, en
  een volgende stap (selectie, grafiek) heeft een snippet die bij de bron begint. Een export noemt nu bij elke
  momentopname of editie ook het peilmoment.
- Telling: bij de financiën over hoeveel eenheden het sectorcijfer gaat en een fusie in de reeks, bij WOPI wat fte en
  personen tellen en de GEZO-variant.
- Startscherm: vragen over de financiën (mbo, hbo, wo) en over WOPI (alleen wo), alleen waar die bron antwoord geeft.
- search_catalog vindt WOPI als `via_tool` waar de vlag aan staat; de financiën staan, als de licentie niet als
  bevestigd geldt, als `alleen_catalogus`. De tellingen op de startpagina en in het venster Databronnen tellen bronnen met een eigen tool
  (UWV, ROA, de financiën, WOPI) mee waar die antwoord geven.

### Een vacaturevraag over een provincie krijgt geen kaart met instellingen meer (#953)
- "Hoeveel vacatures in de zorg staan er in de provincie Utrecht volgens UWV?" kreeg de kaart "Over welke Utrecht
  gaat je vraag" met Universiteit Utrecht, Hogeschool Utrecht en studenten die in Utrecht wonen; geen optie paste. Nu
  gaat zo'n vraag direct naar de UWV-cijfers.
- De plaatskaart komt niet meer als de vraag de plaats al een gebied noemt ("provincie Utrecht", "gemeente
  Groningen") of over de arbeidsmarkt gaat (vacatures, UWV, arbeidsmarkt, beroepen). "Hoeveel studenten in Utrecht?"
  houdt de kaart.

### Vaste dashboards: regiototaal, kleine sectoren in de match en het oude instroom-pad (#951, #952, #954)
- "Regio totaal" telt de eigen instelling mee en zegt wie erin zit: "Curio en 6 andere mbo-instellingen in provincie
  Noord-Brabant" (72.104), in plaats van 56.816 zonder Curio naast "6 instellingen in regio". Het marktaandeel rekent
  met hetzelfde totaal. Het rendement noemt in zijn label de peers in het gemiddelde, niet de gevonden peers, en heeft
  een korte legenda; de definitie zegt dat teller en noemer ondergrenzen zijn.
- Curio staat op haar eigen kaart (Etten-Leur ontbrak, net als vijf andere plaatsen). Het mbo krijgt bij
  "Gediplomeerden per jaar" het regiogemiddelde dat de grafiek beloofde. De ROA-prognose toont de verwachte
  baanopeningen en instroom van schoolverlaters (stonden overal als "—"). Het UWV-blok heet "in de provincie".
- Elke liggende staafgrafiek noemt elke categorie (Chart.js sloeg er de helft over), lange woorden breken af op een
  telefoon, sectoren en leerwegen heten bij hun naam (geen GEDRAG_EN_MAATSCHAPPIJ of BOLVT), een aandeel vrouw staat
  op één decimaal en "ten minste" staat overal hetzelfde voor het getal.
- Arbeidsmarktmatch: een sector met minder dan 30 gediplomeerden per jaar krijgt geen label en geen verhouding maar
  "te weinig gediplomeerden"; een staaf is hoogstens 5 lang, met de echte waarde in tooltip, tabel en een noot
  (Tilburg University, Techniek: 52,15). De duiding zegt dat teller en noemer verschillende grootheden zijn.
- `GET /api/dashboard/instroom` geeft 410 met waar de cijfers nu staan, en elk ander pad onder `/api/dashboard/` of
  `/api/dashboards` 404 met de vier eindpunten, in plaats van een kale 404.

### De Python-snippet laadt precies wat de app laadde, voor elke tool (#945, #946)
- De laadstap in een snippet is nu de aanroep die de app deed, niet wat het model als argument gaf. Bij DUO laadt de
  snippet het bestand dat de app koos: ook bij een bestandsnaam, een resource-ID of geen resource (dan het leidende
  bestand, eerder index 0), en met de dataset-ID zoals de catalogus hem schrijft (`duo:p01hoinges` of `P01HOINGES`
  werd letterlijk overgenomen). Bij RIO staat de peildag (`datumGeldigOp`) nu ook in de snippet van `get_rio_data`
  zelf, niet alleen in die van een vervolgstap.
- Bij CBS vraagt de snippet dezelfde kolommen als de app: een selectie van onderwerpen (`$select`) kreeg in de app de
  dimensies erbij, in de snippet niet, waardoor bijvoorbeeld de snippet van een vaste maat zonder `Perioden` laadde.
  Een snippet op een data_key in een andere spelling (`DUO:P01HOINGES:1`) vindt nu ook zijn laadstap.
- Een nieuwe test zet per tool de app en de snippet naast elkaar op dezelfde invoer en vergelijkt de aanroepen van de
  bronladers; een nieuwe tool zonder zo'n geval maakt de test rood.
- Opgeslagen snippets van vóór 2.7.0 met een DUO-resource als tekst-getal (`duo.load("p01hoinges", "4")`, #944): 70
  op test en 132 op playground, alleen in gesprekken, niet in rapporten. Ze laden geen ander bestand maar stoppen met
  `ResourceNietGevonden`; vervang `"4"` door `4`, of stel de vraag opnieuw.

### Personeel van de universiteiten uit WOPI (UNL), alleen op test (#936)
- Nieuwe tool `get_wo_personeel`: personeel in dienst van een universiteit of van de 14 universiteiten samen, uit het
  WOPI-personeelsbestand van Universiteiten van Nederland, peildatum 31 december. Standaard in fte en zonder het
  HOOP-gebied Gezondheid; met GEZO alleen op uitdrukkelijk verzoek en nooit gemengd. Uitsplitsing naar
  wetenschappelijk personeel en OBP, functie, vast en tijdelijk, geslacht, en personen per leeftijdsklasse. Elk
  antwoord noemt de peildatum, de GEZO-variant en de vaste voorbehouden (fte is geen personen, wat niet meetelt);
  de bronregel is "WOPI {jaar}, Universiteiten van Nederland, peildatum 31-12-{jaar}, excl. sector Gezondheid".
- Een vraag naar personeel van een hogeschool of mbo-instelling krijgt een vaste melding dat er geen open bron is;
  de vier wo-instellingen die geen lid zijn van UNL krijgen er een zonder getal.
- Achter de vlag `ENABLE_WO_PERSONEEL`, die alleen op test aan staat: UNL moet nog schriftelijk bevestigen dat
  hergebruik mag. Playground en productie zien de tool niet.
- Pakket `onderwijsbronnen` 0.10.0: nieuwe bron `unl` (`unl.load`, `unl.lees`, `unl.haal_op`) die de records van de
  draaitabellen leest, niet de getoonde cellen; nieuwe dependency `defusedxml`. Het ID `unl:wopi` staat in het
  ID-contract, niet in `catalog(source="all")` en niet in de zoekcatalogus van de chat.

### Financiën per bestuur uit DUO's verantwoording uit XBRL (#935)
- Een nieuwe tool, `get_bestuursfinancien`, geeft de financiële positie van het bestuur van een mbo-, hbo- of
  wo-instelling: solvabiliteit I en II, liquiditeit, rentabiliteit en het totaal van de rijksbijdragen per verslagjaar,
  met de variant (standaard: geconsolideerd waar aangeleverd), het gewogen sectorcijfer van de Inspectie, de toets aan
  de signaleringswaarden van de Inspectie (2024) en vaste voorbehouden. De code rekent alles; het model niets.
- Bestuur 40833 blijft drie eenheden (ROC van Amsterdam, ROC van Flevoland, ROC TOP), nooit een som. Een wissel van
  variant, een bestuursfusie binnen de reeks (RIO) en een lege waarde (geen 0) krijgen een vaste melding. Besturen in
  po en vo staan er niet in.
- De bron staat in het pakket (`onderwijsbronnen` 0.10.0) als `onderwijsbronnen.duo.financien`, met de bestuurssleutel
  `onderwijsbronnen.Bestuurssleutel` en een catalogusrecord `duo:financien`. `bron:ping` bewaakt de nieuwste editie.
- Licentie: op de open onderwijsdata van DUO rust een CC0-verklaring, en dit bestand staat op diezelfde site. De tool
  geeft daarom ook op playground en productie cijfers (`LICENTIE_BEVESTIGD`).

### Het ID-contract bron:id is het enige pad; de oude pakketnamen zijn weg (#914)
- De vlag `BRON_ID_CONTRACT` en de oude herleiding van dataset-ID's zijn weg: de chat volgt altijd het ID-contract
  `bron:id`, zoals sinds 2.7.0 al op test en playground. Elke oude ID-vorm in opgeslagen recepten en gesprekken
  blijft werken; de logregel `BRON_ID_VERSCHIL` bestaat niet meer.
- Het pakket `onderwijsbronnen` (0.9.0) kent de overgangsnamen `riodata` en `onderwijsdata` niet meer. Een opgeslagen
  snippet met `from riodata import duo` of `from onderwijsdata import data` draait tegen de installatie die zijn kop
  noemt (de oude pakketrepo's of een oudere commit van deze repo); in nieuwe code wordt dat
  `from onderwijsbronnen import duo` en `from onderwijsbronnen.cbs import data`.
- Beheer: bij de eerste promotie van een release met deze wijziging gaat `BRON_ID_CONTRACT` ook uit
  `manifests/playground` (`docs/promoten.md`).

## 2.7.0 — 2026-11-05

### Dashboards: ruimere vergelijkingsgroep, de match als staafgrafiek en marktaandeel per type (#948, #949, #950)
- Mijn instelling vergelijkt pas in een regio als daar ten minste drie andere instellingen van hetzelfde type zitten
  (was twee); anders schuift de vergelijking een trede op, met de reden in de kop. De Haagse Hogeschool vergelijkt nu
  in provincie Zuid-Holland met 8 andere hogescholen in plaats van in Haaglanden met 2, Erasmus landelijk met 17
  andere universiteiten in plaats van in Zuid-Holland met 2.
- Arbeidsmarkt toont de match vanaf acht sectoren als liggende staafgrafiek "Match per sector" (vacature-aandeel
  gedeeld door diploma-aandeel) met de drempels als stippellijn, in plaats van een muur van tegels; onder de acht
  blijven het tegels.
- Landelijk rekent het marktaandeel over het eigen type: een universiteit heeft een aandeel in alle wo-studenten van
  een sector, een hogeschool in alle hbo-studenten, en titel en tooltip zeggen dat. Eerder was de noemer alle hbo- plus
  wo-studenten. Het mbo verandert niet.

### De fusieregel noemt geen voorganger uit po, vo of so (#937)
- Een meerjarige DUO-reeks van een instelling met een fusie binnen de reeks noemde alle voorgangers uit RIO, ook een
  vmbo-school: bij Landstede stond Morgen College (02EX) als voorganger, terwijl een mbo-reeks geen vmbo-leerlingen telt.
  De regel laat voorgangers met wet `WPO`, `WVO` of `WEC` nu weg; Landstede krijgt zo geen regel meer.
- riodata: `Stap` heeft een veld `wet`, uit dezelfde RIO-aanroep als de naam. Geen extra aanroep.
- De bron-ping `rio-fusies` bewaakt vijf instellingen met een regel en controleert dat Landstede 02EX niet noemt.

### Mijn instelling en Landelijk vergelijken een instelling met instellingen van hetzelfde type (#926, #928)
- Mijn instelling vergelijkt een hogeschool met hogescholen, een universiteit met universiteiten en een mbo-instelling
  met mbo-instellingen. De regio verbreedt van arbeidsmarktregio via provincie naar landelijk tot er ten minste twee
  andere van dat type in zitten. Eerder stonden universiteiten tussen de peers van 28 van de 36 hogescholen, vergeleek
  elke universiteit stil landelijk en kregen HZ en NHL Stenden geen vergelijking.
- De kop van de kerncijfers noemt de groep met regio, aantal en de reden van een terugval: "Provincie Noord-Brabant, 5
  andere hogescholen — te weinig hogescholen in arbeidsmarktregio West-Brabant (0 andere)". Ondertitels en legenda
  noemen het type ("gemiddelde hogescholen in provincie Noord-Brabant").
- Landelijk rangschikt alleen instellingen van het eigen type en zet de populatie bij elke positie: "4e van 9 wo". De
  ranking heet "alle 18 universiteiten (wo)" in plaats van "alle HO-instellingen (hbo + wo)".

### Eén ID-contract bron:id, eerst in schaduwmodus (#912)
- Elke dataset heeft één sleutel `bron:id` (`cbs:85423NED`, `duo:p01hoinges`, `rio:aangeboden-opleidingen`), met één
  normalisatie in onderwijsbronnen. Alle ID-vormen uit opgeslagen recepten en gesprekken blijven geldig; een kale ID die
  bij twee bronnen past, is een fout met de opties in plaats van een stille keuze.
- De vlag `BRON_ID_CONTRACT` (`uit`, `schaduw`, `aan`) bepaalt of de chat de oude of de nieuwe herleiding gebruikt. Op
  test staat hij op `schaduw`: de chat werkt zoals voorheen en logt elk verschil als `BRON_ID_VERSCHIL`.
- Wat het model ziet, blijft gelijk.

### Eén bronpakket: onderwijsbronnen, met een grens tussen de bronnen (#910, #911)
- De bronpakketten `onderwijsdata` (CBS) en `riodata` (RIO, DUO, ROA, UWV, Inspectie, SBB) zijn samengevoegd tot één
  pakket `onderwijsbronnen`, met per bron een subpakket (`cbs`, `duo`, `rio`, `roa`, `uwv`, `inspectie`, `sbb`) en de
  gedeelde code in `_kern`. De chat werkt hetzelfde: zelfde catalogus, zelfde bronkeuze, zelfde waarden die het model
  ziet. Het pakket heet in `/version` nu `onderwijsbronnen` (versie 0.8.0).
- Een nieuwe snippet importeert `from onderwijsbronnen import duo` (CBS: `from onderwijsbronnen.cbs import data`) en
  installeert `#subdirectory=packages/onderwijsbronnen`. Oude snippets blijven werken: ze installeren hun eigen commit,
  en `riodata`/`onderwijsdata` bestaan tijdens de overgang nog als shim met een waarschuwing.
- Een test bewaakt dat een bron nooit een andere bron importeert, alleen `_kern`, en dat elke bron dezelfde metadata
  levert (bron, ID, titel, peildatum of editie, voorlopig, laatste update), met een reden als een veld ontbreekt.

### De dashboards zijn af te drukken en zeggen waar regio en provincie vandaan komen (#904, besluiten)
- Elk dashboard heeft een knop "Afdrukken of als pdf bewaren". De afdruk toont alleen het dashboard, zonder knoppen,
  met de bronnen onderaan en hun links uitgeschreven. Een CSV-export komt er niet; daarvoor zijn chat en rapport.
- De regio- en provinciebadges hebben een sterretje met een noot eronder: ze volgen het adres van de hoofdvestiging
  bij DUO, en vestigingen in andere regio's tellen niet mee. Op Arbeidsmarkt staat erbij dat de vacatures (UWV) over
  deze provincie gaan.
- Heeft DUO geen adres met een provincie, dan zegt de noot dat de provincie komt uit de inschrijvingen (de provincie
  die daar het vaakst bij de instelling staat). Zonder provincie staat er geen badge "Provincie Onbekend" meer.

### De dashboards noemen hun bronnen uit de payload, met versie, peildatum en voorlopige jaren (#904, deel 1)
- Elk dashboard-eindpunt geeft een bronblok (`bronnen`): per gebruikte bron de dataset, de titel en link uit de
  catalogus, de versie of editie, de peildatum, of er voorlopige cijfers in zitten en wanneer de app de bron ophaalde.
  DUO met resource-ID en `last_modified` per bestand ("versie van 08-04-2026", zoals de bronregel in de chat), UWV met
  de peildatum van de momentopname, ROA met de editie en de versie uit het bestand.
- Het blok komt uit wat de lading echt laadde: een bron die niet laadde, staat er niet in (wel in `niet_beschikbaar`),
  en een mbo-dashboard noemt de ho-bestanden niet waarin de app eerst naar de naam zocht. Landelijk en Arbeidsmarkt
  laden van het ho alleen de bestanden die ze gebruiken.
- De footer, de bronbadge en de ROA-teksten bij de grafieken tonen dit blok in plaats van vaste lijsten per dashboard;
  de ROA-teksten noemen nu de editie uit de data.

### De dashboards schrijven schooljaren als 2025/26 en getallen in Nederlandse notatie (#904, deel 2)
- Ingeschrevenen, eerstejaars en cohorten staan als schooljaar ("Ingeschrevenen 2025/26", ook op de assen); de
  gediplomeerden als diplomajaar ("Gediplomeerden diplomajaar 2024"), want DUO legt niet vast of dat een kalender- of
  studiejaar is. Het soort jaar per reeks komt uit de payload (`perioden`). De ratio diploma/inschrijving noemt beide
  jaren.
- Elk getal op de dashboards staat met komma als decimaalteken en punt als duizendtal ("52,3% vrouw"), ook in tooltips,
  op de assen en in de ROA-tabel.
- De marktpositie en het overzicht van concurrenten tonen voor een peer zonder cijfers in het laatste jaar geen getal
  van een ander jaar meer; de grafiek noemt die peer onder "niet getoond".

### De arbeidsmarktmatch noemt bron, peildatum, drempel en definitie bij schaarste en overaanbod (#900)
- `/api/dashboard/arbeidsmarktmatch` geeft `match_duiding`: de drempel (1,2), de peildatum van de UWV-momentopname, de
  diplomajaren van het gemiddelde, de ROA-versie en de herkomst van de sectorindeling (LLM-classificatie, niet van UWV).
- De match-tegels, de grafiek "Gediplomeerden vs. vacatures" en het vacatureaanbod in de regio tonen een banner met de
  peildatum uit de data in plaats van de vaste tekst "mei 2023".
- Onder de tegels staat wat schaarste, overaanbod en evenwicht betekenen, met de drempel, en wat de score niet zegt:
  vacatures hebben geen opleidingsniveau en zijn een stand van één dag tegenover een meerjarig gemiddelde. Een sector
  zonder score staat in een noot in plaats van stil weg te vallen.

### Mijn instelling: diploma's na 3 jaar per eerstejaars bij mbo, geen rendement bij hbo en wo (#898)
- Het "rendement" was geen rendement: diploma's van een jaar gedeeld door eerstejaars van drie jaar eerder, zonder
  definitie. Bij mbo heet de tegel nu "Diploma's na 3 jaar per eerstejaars", met boven de cijfers de definitie, wat
  niet meetelt en wat wel, zoals het rapport. Voorbeeld Curio (fixtures): cohort 2021, 4.037 diploma's in 2024 /
  4.459 eerstejaars = 90,5 %.
- De instelling en het regiogemiddelde rekenen met dezelfde regel over dezelfde cohorten. Een cohort zonder verhouding
  (geen eerstejaars, geen diploma's, of meer diploma's dan eerstejaars) wordt met de reden genoemd, ook bij een peer;
  het regiogemiddelde kan niet meer boven 100 % komen, noemt per cohort zijn aantal peers en de legenda noemt de regio.
- Hbo en wo: de tegel, het rendement per sector en de ho-peerberekening zijn weg tot er een echte cohortbron is. Op
  hun plaats staat één noot waarom, en dat de chat en het rapport het landelijk uit de CBS-cohorttabellen halen.
- De uitleg staat er ook als er geen cohort overblijft (eerder verdween de sectie dan vóór de noten).

### Arbeidsmarkt per ho-opleiding: ROA-subsector per regio en opleidingstype landelijk (#745)
- `get_roa_benchmark` heeft een optioneel argument `onderdeel`: het DUO-onderdeel van een hbo- of wo-opleiding. De tool
  geeft dan naast Bachelor en "Master, doctor" de gekoppelde ROA-subsector (of sector) voor de regio en de
  opleidingstypen eronder, die ROA alleen landelijk heeft. Een vraag als "sluiten de opleidingen van de RUG aan op de
  arbeidsmarkt in de regio" krijgt zo voor Gedrag en maatschappij de prognose van de master-subsector in Groningen en
  de landelijke cijfers voor psychologie, sociale wetenschappen en communicatie, in plaats van alleen het niveau.
- De koppeling van DUO-onderdeel naar ROA-categorie is een vaste tabel (`data/roa_koppeling.py`), gemeten op de
  ISCED-rubrieken van de erkende opleidingen in DUO. Wat niet eenduidig is, blijft ongekoppeld: Natuur,
  Sectoroverstijgend en de bachelors van Gedrag en maatschappij. Per niveau zegt het resultaat hoeveel opleidingen in
  een andere ROA-categorie vallen.
- De tool meldt zelf wat de bronnen niet kunnen: opleidingstype alleen landelijk, geen hbo/wo-splitsing bij ROA, en
  geen opleidingsniveau bij UWV-vacatures.

### Een regiovergelijking van mbo-instellingen kiest de instellingen via hun onderwijslocaties (#744, deel 2)
- Vergelijkt de chat mbo-instellingen in een plaats, gemeente, provincie of arbeidsmarktregio (een filter op de regio
  van de instelling, met een resultaat per instelling), dan telt nu ook elke instelling mee met een onderwijslocatie in
  dat gebied.
  Zone.college (hoofdvestiging Lochem) staat zo in een vergelijking van de instellingen in Doetinchem, waar het 22
  opleidingen geeft. Het niveau volgt uit het filter, niet uit een vaste keuze.
- Een totaal over de instellingen heen blijft bij de hoofdvestiging, zoals voorheen: een instelling met één locatie in
  Gelderland telt daar niet met al haar studenten mee. De toolresponse zegt hoeveel instellingen zo buiten het totaal
  blijven.
- Een vaste regel onder het antwoord noemt wie alleen via een locatie meedoet, met de hoofdvestiging, en zegt dat hun
  studentaantallen per instelling gelden en niet per locatie. De regel komt uit code; de snippet herhaalt dezelfde
  selectie.
- De locaties komen uit het opleidingsaanbod per locatie (DUO's export van RIO), de koppeling aan de instelling uit RIO
  (nieuw in riodata: `onderwijsaanbieders`) en de gemeente en provincie van een plaats uit CBS. Een storing bij een van
  die bronnen breekt het antwoord niet: dan alleen de instellingen met hun hoofdvestiging in het gebied.
- De mbo-bestanden krijgen de kolom `ARBEIDSMARKTREGIO INSTELLING`: de arbeidsmarktregio van de hoofdvestiging, uit
  de gemeente van de instelling en de CBS-indeling die ROA ook kent. Een vergelijking per instelling in de Achterhoek
  noemt zo het Graafschap College en, via zijn locatie in Doetinchem, Zone.college.
- Nog niet: de peers van het dashboard "mijn instelling" (#904).

## 2.6.0 — 2026-11-05

### Opgelost

- De Python-snippet onder een DUO-antwoord laadt weer hetzelfde bestand als de app. Gaf het model de resource als tekst-getal (`"4"`), dan schreef de snippet `duo.load("p04hogdipl", "4")`, en `riodata` zocht dan een bestandsnaam met "4" erin (`ResourceNietGevonden`, of stil een ander bestand). De snippet zet nu `duo.load("p04hogdipl", 4)`, met dezelfde omzetting als de app (#944).

### Het databronnenvenster en de pakketbeschrijvingen verwijzen naar de actuele catalogussites (#943)
- In het venster "Databronnen" wijzen de catalogus-links voor CBS en RIO nu naar de catalogussites in de repo van de chat
  (`catalogus/cbs` en `catalogus/rio`) in plaats van naar de gearchiveerde pakketrepo's. De getallen in het venster
  (CBS 130, DUO 15, RIO 8) blijven uit de catalogus van de app komen en veranderen niet.
- De README's en de metadata van `onderwijsdata` en `riodata` noemen de installatie vanaf de chat-repo
  (`#subdirectory=packages/<pakket>`) in plaats van de oude repo's.

### MCP-SDK in het image, litellm naar 1.108 (#938)
- `mcp` is een gewone dependency en geen extra meer: het runtime-image heeft hem nu, als voorwaarde voor `/mcp` in de
  app (#706). `uv sync` installeert hem; `uv sync --extra mcp` bestaat niet meer. De Docker-build faalt als
  `import mcp.types` niet lukt.
- De cap `litellm<1.106` is weg; litellm gaat van 1.105.5 naar 1.108.0 (de update van Renovate-MR !801). De cap
  bestond omdat litellm sinds 1.106 `mcp` importeert bij elke aanroep met tools, en `mcp` niet in het image zat.
  Gemeten met de tools van de chat: de eerste aanroep met tools per proces duurt eenmalig ±0,65 s langer en het
  geheugen ligt daarna ±10 MB hoger; volgende aanroepen zijn even snel. Geen threads, bestanden, netwerk of
  omgevingsvariabelen erbij.
- `tests/test_litellm_mcp.py` vervangt `tests/test_litellm_zonder_mcp.py`: `mcp` blijft een gewone dependency, een
  aanroep met tools werkt in een vers proces, en de tools van de chat gaan niet via de MCP-gateway van litellm.
- filelock blijft 3.32.7: ook litellm 1.108.0 eist `filelock<4.0`, dus de tien filelock-CVE's van #767 blijven open.
  `mcp` en zijn afhankelijkheden brengen geen nieuwe CVE's mee.

### Ingeschrevenen per hoofdgroep uit het laatste jaar, met het schooljaar erbij (#934)
- De grafiek "Ingeschrevenen per hoofdgroep" in het mbo-dashboard toonde onder "laatste jaar" de cijfers van 2021: het
  DUO-bestand heeft geen jaarkolom en het dashboard laadde het eerste bestand van de lijst. Nu komen de cijfers uit het
  bestand van 2025, en de ondertitel noemt het schooljaar (2025/26); het payload geeft het jaar mee in
  `ingeschrevenen_per_hoofdgroep_jaar`.
- De bron-ping `duo-instroom-mbo` wordt ook rood zodra DUO een nieuwer hoofdgroep-bestand publiceert dan het dashboard
  laadt.

### De kaarten van de vaste dashboards tonen de echte bovenkant van het dashboard (#933)
- De galerijkaarten van Mijn instelling, Arbeidsmarkt en Landelijk tonen geen getekend plaatje met verzonnen balken meer,
  maar de bovenste sectie van het dashboard zelf, verkleind, met de cijfers van de gekozen instelling: de kerncijfers,
  de match score per sector en de positie per sector. Grafieken en de landkaart blijven op het dashboard.
- Alleen een kaart op of vlak bij het scherm haalt zijn cijfers op, zoals bij rapporten. Het dashboard gebruikt daarna
  dezelfde lading: openen na de kaart gaat direct, zonder tweede aanvraag.
- Laden, een onbekende instelling en een mislukte lading hebben elk een eigen staat in de kaart; een mislukte kaart laat
  de andere kaarten staan. De uitsnede is alleen om naar te kijken: de kaart blijft één link met één naam.

### De chat vraagt weer terug als een vraag niet helemaal duidelijk is (#932)
- Een telling zonder afbakening ("Hoeveel studenten?") krijgt nu eerst een kaart uit code: landelijk (mbo, hbo en wo
  samen) of per sector. Een instelling of regio noem je via "Anders formuleren". Een vraag met een instelling, sector,
  gebied of eigennaam, of een profiel dat de instelling of sector al bepaalt, krijgt geen kaart.
- Een vraag kan tot drie kaarten achter elkaar krijgen (was één): code leest de vraag samen met de gekozen opties, vraagt
  een slot nooit twee keer, en het model mag er zelf nog een stellen als er een dimensie openstaat waar het antwoord
  van afhangt. Daarna gaat het door met aannames die het noemt.

### De genderbalken per sector noemen hun noemer en de onbekenden (#931)
- Op Mijn instelling stond bij elke genderbalk "… % vrouw — 4.919 totaal", terwijl dat getal alleen vrouw en man telt.
  Tilburg University heeft in Gedrag en maatschappij 4.927 ingeschrevenen, van wie 8 met geslacht onbekend. Het label
  zegt nu "4.919 vrouw + man", met "(8 onbekend)" erachter als er onbekenden zijn. Het percentage was al juist.

### Het ongebruikte eindpunt `/api/dashboard/instroom` is weg (#930)
- Geen dashboard riep het aan, en wat het gaf (ingeschrevenen, sectoren, eerstejaars, gediplomeerden, geslacht) staat
  ook in `/api/dashboard/regio`, dat de pagina Mijn instelling gebruikt. Elke aanroep laadde wel DUO-bestanden. Ook de
  MCP-server en de rapporten gebruikten het niet.
- Weg zijn de route, de lader (`load_dashboard`, `load_dashboard_ho`, `load_dashboard_mbo`), de nepdata in
  `demo/record.mjs` en de regels in `docs/api.md` en `docs/dashboards.md`. De tests van die lader toetsen nu het
  regiodashboard.

### Een dashboard vindt een instelling ook op haar instellingscode (#929)
- `/api/dashboard/regio?instelling=21CY` gaf "niet gevonden" zonder suggesties, terwijl `/api/instellingen` die code
  zelf meelevert. De dashboards en het instellingsprofiel zoeken nu ook op de instellingscode (BRIN), hoofdletterongevoelig.
  Een instelling met meer codes in DUO (Curio: 21CY en 25LX) is onder elke code te vinden; het register noemt ze alle
  in `instellingscodes`.
- Lijkt een onbekende naam op geen enkele instelling, dan zegt het dashboard waarop je kunt zoeken (naam, afkorting of
  instellingscode) in plaats van alleen "niet gevonden".

### De ratio diploma/inschrijving deelt één jaar, en de pagina zegt waarom de diplomareeks eerder stopt (#927)
- Bij hbo en wo publiceert DUO de gediplomeerden een jaar later dan de ingeschrevenen. De vergelijking "Rendement
  vergelijking" deelde daardoor de gediplomeerden van 2024 door de ingeschrevenen van 2025 (BUas 21 %, Tilburg University
  37 %) zonder dat te zeggen. Nu delen de eigen instelling en elke peer hetzelfde jaar: het laatste jaar waarin de eigen
  instelling beide heeft. Het onderschrift noemt dat jaar; een peer zonder cijfers in dat jaar valt weg en wordt genoemd.
- De KPI "Ratio diploma/inschrijving" verscheen bij hbo en wo niet, omdat de jaren niet gelijk waren. Hij staat er nu,
  met het jaar in het label en in de toelichting.
- Loopt de diplomareeks achter op de ingeschrevenen, dan staat er bij de KPI Gediplomeerden en onder de grafiek
  "Gediplomeerden per jaar": "DUO publiceert de gediplomeerden tot en met 2024; de ingeschrevenen lopen door tot 2025."
  Het jaar komt uit de data.
- De staafkleur van de vergelijking schakelde bij 70 % naar groen, een drempel zonder onderbouwing die bij hbo en wo nooit
  gehaald werd. Die kleurcodering is weg: alleen de eigen instelling heeft een andere kleur.

### Mbo-eerstejaars over alle codes van een instelling, tot en met 2025, en geen nul-peer in het regiogemiddelde (#923, #924, #925)
- Een mbo-instelling met twee instellingscodes telt nu de eerstejaars van beide: Curio heeft in 2024 ten minste 4.940
  eerstejaars (21CY en 25LX), niet 244 (alleen 21CY). Dat geldt ook voor de peers in de regiovergelijking (ingeschrevenen,
  eerstejaars, gediplomeerden en rendement): een peer met twee codes is één peer met beide codes opgeteld.
- De mbo-eerstejaars lopen tot en met 2025, zoals de ingeschrevenen. De bron-ping (`duo-instroom-mbo`) wordt rood
  zodra DUO een jaar publiceert dat het dashboard nog niet laadt.
- Een peer met in elk jaar 0 of een lege cel telt niet mee in het regiogemiddelde en het aantal peers, voor
  ingeschrevenen, eerstejaars en gediplomeerden, ook bij hbo en wo. Hij staat in de concurrententabel met "geen
  gegevens". Het provinciegemiddelde van Curio is daardoor 9.469,3 in plaats van 8.116,6.

### De teksten in Mijn instelling volgen het niveau en zeggen waarom een jaar achterloopt (#918, #920)
- De kaart van Mijn instelling noemt gender alleen bij hbo en wo (het mbo-dashboard heeft die sectie niet), de ondertitel
  van Instroom ratio zegt alleen bij ho "(HO)", en bij een nationaal benchmark (wo) heet de totaal-KPI "Landelijk totaal"
  zonder "instellingen in regio".
- Loopt het laatste jaar van de Eerstejaars-KPI achter op dat van de ingeschrevenen (mbo: 2024/25 tegen 2025/26), dan staat
  er een noot met dat schooljaar en de bron; lopen ze gelijk (hbo, wo), dan staat er niets. De Eerstejaars-KPI schrijft het
  schooljaar nu als 2024/25, zoals chat en rapport.

### De bronvermelding van Arbeidsmarkt en Landelijk klopt met wat het dashboard gebruikt (#917, #919)
- Arbeidsmarkt noemt in de footer de DUO-gediplomeerden van het niveau van de instelling (`p04hogdipl` voor ho,
  `gediplomeerde-mbo-studenten` voor mbo), met link, naast UWV en ROA. De badge ("DUO, UWV & ROA") is afgeleid van
  dezelfde lijst, zodat die niet meer kan beloven wat de footer niet toont.
- ROA heet overal "AIS tot 2030, incl. SIS 2024", zoals de DOI-pagina, zonder vaste editie (die komt uit de data, #904); de teksten bij de ROA-grafieken
  gebruiken dezelfde aanduidingen in plaats van "AIS 2024" en "AIS2030" naast elkaar.
- Landelijk noemt in de ondertitels de populatie: "alle HO-instellingen (hbo + wo)" bij ho (de ranking is de gemengde
  top van hbo en wo) en "alle MBO-instellingen" bij mbo. De footer toont per niveau één bron, met dataset-ID in het
  label, ook voor mbo (`mbo-studenten-per-instelling`).

### De dashboardgalerij noemt de vaste dashboards geen "Voorbeeld" meer, en de titel en bronlinks zijn toegankelijker (#916, #921)
- De drie vaste dashboards dragen op hun kaart het label "Vast dashboard" in plaats van "Voorbeeld": de cijfers zijn live
  DUO-, UWV- en ROA-data, en "Voorbeeld" deed nep vermoeden.
- De titel van de galerij is een kop (`h1`) die de focus houdt, zodat een schermlezer er met de kopnavigatie naartoe springt.
- De bronlinks onder een dashboard hebben een pijltje als zichtbare cue en een toegankelijke naam die zegt dat ze in een
  nieuw tabblad openen.

### Tests gaan niet meer stil het netwerk op (#915)
- De CI-pytest haalde UWV Open Match live op in `test_dashboard_arbeidsmarktmatch` en faalde op runners zonder route
  naar data.overheid.nl. De dashboardtests in `tests/test_instellingen.py` draaien nu op de fixture
  `arbeidsmarkt_fixtures`: de bevroren ROA-snapshot van de gouden tests en een UWV-frame met elk beroepencluster in
  elke provincie.
- Uitgaand netwerk is dicht voor elke test zonder marker `live`, in de chattests en in de pakkettests: een DNS-vraag
  of verbinding naar buiten faalt met de host erbij en "markeer de test als live of gebruik een fixture", ook als de
  code de fout opving en terugviel. Localhost en Unix-sockets blijven open. `tests/test_netwerkblok.py` bewaakt het.
- Met het blok aan vielen 33 tests op die stil DUO, CBS, UWV, ROA of RIO ophaalden: alle op fixtures of mocks gezet,
  geen enkele als `live` gemarkeerd. Het instellingsregister staat in unittests standaard leeg en vers klaar
  (`geen_registerdownload`); welke test het eerder live downloadde, hing af van de volgorde.

### Nulmeting vóór de overgang naar onderwijsbronnen: opgeslagen ID-vormen als fixture, eval met de bron per vraag (#909)
- Nieuwe fixture `tests/fixtures/bron_id_vormen.json`: welke tool-namen, dataset-ID's, DUO-bestanden, store-keys en
  snippetregels in de opgeslagen recepten, gesprekken en rapporten van test en playground staan, met aantallen en alleen
  publieke ID's. `tests/test_bron_id_vormen.py` haalt elke vorm door de herleiding van nu (`bron_id`, `cbs_bron_id`,
  de scopegrens, de DUO-bestandskeuze, `bron_van` en het herladen van recepten op de bevroren bronnen van de gouden
  tests). Dat is het referentiepunt voor #910 en #912.
- `eval:bronwaarheid` legt per vraag de tools en de bron vast (`tools` en `bronnen` per run in
  `eval_results/runs.jsonl`): tool, `dataset_id`, `resource` of `maat` per aanroep. Zo is een latere run per vraag
  tegen de nulmeting te leggen, niet alleen op geslaagd of niet.
- De eval-runner wacht op de berichtlimiet (30 verzoeken per 10 minuten per account) en de inloglimiet (5 per minuut)
  van de app, in plaats van te falen. De run van 04-11 op test (pipeline 792771) faalde vanaf de tiende minuut op elke
  vraag, eerst met "Te veel verzoeken in korte tijd" en daarna, na een mislukte test, met een lege token.

### Kies bij Genereer rapport welke vragen met data in het rapport komen (#908)
- Bij "Genereer rapport" staat boven het veld met de onderzoeksvraag een checklist van de vragen met data uit het
  gesprek: per vraag de vraag zelf (ingekort) en de bron van de data. Alles staat standaard aan, dus de gewone weg blijft
  één klik. Zet een zijsprong of een verkeerde dataset uit en het rapport rust alleen op de rest.
- Wat je uitzet komt nergens terug: niet in de figuren en tabellen, de bronnen, de definities of de dataversie, en het
  telt ook niet mee als bewijs voor een getal of percentage in het rapport. Het veld met de onderzoeksvraag blijft van
  jou; de app past het niet aan op je keuze.
- Bouwt een vraag voort op de data van een vraag die je uitzet, dan staat dat erbij. De bron van die data blijft dan
  vermeld, want het rapport rust erop.
- Alles uitzetten kan niet: de melding zegt dat het rapport minstens één vraag met data nodig heeft.
- Gesprekken van vóór de opslag van het bewijs per antwoord (#875), en gesprekken met één vraag met data, tonen geen
  checklist: daar rust het rapport op het hele gesprek, zoals voorheen. Een heropend gesprek toont dezelfde lijst als een
  levend gesprek.
- Op een telefoon (390 px) begint de checklist ingeklapt, zodat het veld in beeld blijft. De keuze wordt nergens
  bewaard; ze gaat mee met het verzoek om het rapport.

### Dashboardcode opgeruimd: lazy geladen, één legenda, geen instellingsnaam op WARNING (#907)
- Een rapport openen laadt de dashboards en Chart.js niet meer mee: de rapportenroute ging van 106 kB naar 23 kB (gzip).
- Een klik op de legenda zet een reeks bij de eerste klik aan of uit, ook bij de peers in "Diplomarendement over tijd"
  die verborgen beginnen; die hadden er twee klikken voor nodig.
- Het log noemt de gevraagde instelling op WARNING alleen nog als lengte en hash; de naam staat op DEBUG.
- `docs/dashboards.md` beschrijft de drie dashboards, hun eindpunten, bronnen (DUO, UWV, ROA; geen CBS) en Chart.js.

### De kaart in het dashboard Mijn instelling tekent weer, ook op een telefoon (#906)
- De kaart met de instellingen in de regio bleef leeg op de legenda na: de basiskaart kwam van een externe server, en
  het beveiligingsbeleid van de app houdt die tegen. De basiskaart zit nu in de app zelf.
- Tekent de kaart toch niet, dan staan er een melding en een tabel met de instellingen. Ook bij een getekende kaart staan
  de instellingen in een ingeklapte tabel onder de kaart.
- Een instelling in een plaats waarvan de app de ligging niet kent, valt van de kaart; dat staat er nu onder, met de
  naam. De punten staan op benaderde plaatscoördinaten, en dat staat erbij.
- Op een telefoon kun je over de kaart en de grafieken heen scrollen, en de kaart wordt niet meer afgesneden.
- In de grafieken hoef je niet meer precies op een punt te tikken: het dichtstbijzijnde punt toont zijn waarde.

### De dashboards zijn toegankelijk zoals de chat (#905)
- Elke grafiek in de dashboards heeft een tekstalternatief: een zin met titel, assen en per reeks de eerste en laatste
  waarde, zoals de figuren in de chat. Onder elke grafiek staan de waarden als ingeklapte tabel ("Toon de waarden").
- Kleuren halen de normen in licht en donker: staven en lijnen 3:1 tegen de achtergrond, tekst 4,5:1. De dashboards
  hebben één palet, en een sector houdt in elke grafiek dezelfde kleur. De lichtgrijze staven van concurrenten, de
  lichtrode staven voor een daling en de groene trendpijlen waren te licht.
- Kleine tekst is minstens 12,5 px, ook in de grafieken (labels, legenda's, assen) en de badges.
- Tabellen zijn met het toetsenbord te verschuiven, hebben een onderschrift en kolomkoppen; de kopjes lopen van de titel
  naar de secties en de grafieken zonder sprong. De laadweergave meldt zich als status, en de grafieken animeren niet
  als je systeem minder beweging vraagt.
- De knop om een sectorgrafiek in procenten te tonen heet nu "Toon als %", zegt of hij aan staat en is groter.
- De inhoud van een dashboard heet voor een schermlezer "Dashboardinhoud", niet "Rapportinhoud".

### Landelijk zegt wat het telt, groei heeft één basis en het regiogemiddelde zijn aantal (#903)
- Het landelijke dashboard zegt nu dat "landelijk" de som van het DUO-bestand per instelling is, met onderdrukte cellen
  als ondergrens, en dat de chat het landelijke aantal uit een CBS-tabel geeft (85354NED voor het mbo, 85423NED voor het
  ho), dat ervan kan afwijken. Het dashboard rangschikt instellingen en rekent aandelen per sector, wat CBS niet kent;
  daarom blijft het de DUO-som. De API geeft dit in `landelijk`.
- Een test legt de verbinding met de vaste maten van de chat vast: voor een mbo-instelling geven dashboard en
  `get_maat` hetzelfde aantal; voor een ho-instelling wijken ze alleen af in jaren die het dashboard als ondergrens meldt
  (het dashboard en de chat lezen een ander DUO-bestand, dat andere cellen onderdrukt).
- Groei op Mijn instelling heeft één regel: vanaf hetzelfde startjaar voor alle instellingen tot het laatste jaar, in de
  lijngrafieken, de groeiranking en de tabel concurrenten. Het startjaar staat in de kop ("Groei ingeschrevenen
  2022–2025", "% verandering t.o.v. 2022"). Eerder nam elke lijn haar eigen eerste jaar en de ranking per instelling
  haar eerste tot laatste jaar, zodat één instelling op één pagina twee groeicijfers had.
- Het regiogemiddelde noemt het aantal instellingen waarover het in dat jaar gemiddeld is (`benchmark.n_per_jaar`);
  `n_instellingen` telt de peers met data in het laatste jaar, niet alle instellingen van de regio in het register.

### De dashboards houden een onderdrukte of ontbrekende cel gescheiden van 0 (#902)
- Een totaal, gemiddelde of regiototaal waarin een onderdrukte DUO-cel valt (DUO publiceert kleine aantallen niet),
  zegt nu "ten minste": in de kerncijfers van Mijn instelling, in de landelijke ranking en in een noot onder de
  kerncijfers per reeks, met de jaren. De API geeft per reeks het aantal lege cellen per jaar in `onderdrukt`, ook voor
  het regiogemiddelde (`benchmark.onderdrukt`).
- Een jaar of sector zonder waarde is een gat in de grafiek, geen val naar 0: in de sectortrend, de leerweggrafiek, de
  eigen sectoren op het landelijke dashboard en het aandeel vrouw. Een jaar met alleen onderdrukte cellen krijgt geen
  waarde meer in plaats van 0. Een pseudocohort zonder diplomajaar heeft `null`, geen 0.
- Een positie landelijk waarin een onderdrukte cel meetelt, heet "indicatief"; een sector zonder eigen ingeschrevenen
  krijgt geen positie en wordt genoemd (`positie_weggelaten`).
- Wat een grafiek of tabel weglaat, staat eronder: de sectoren zonder gediplomeerden in "Gediplomeerden vs. vacatures"
  (nu aflopend op gediplomeerden), de sectoren zonder waarde in "Marktaandeel per sector" en de pseudocohorten met meer
  gediplomeerden dan instroom of zonder diplomajaar.
- Het regio- en het instroomdashboard rekenen hun reeksen met dezelfde functies (`_ho_kern`, `_mbo_kern`), en het
  landelijke dashboard rekent ho en mbo met één functie (`_nationaal_cijfers`).

### Een dashboard zegt het als een bron niet laadde, biedt een nieuwe poging en toont geen verouderde data meer (#901)
- Ligt DUO eruit, dan meldt een dashboard dat de DUO-data nu niet beschikbaar is, met "Opnieuw proberen". Eerder las je
  "'X' niet gevonden in DUO-data … Pas de naam aan", alsof de instelling niet bestond. Een netwerk- of serverfout geeft
  ook een gewone zin met een nieuwe poging, niet meer "API 500" of "Failed to fetch".
- Een onderdeel dat niet laadde (de kaart, de sectorkamers, eerstejaars, gediplomeerden, de vacatures van UWV, de
  cijfers van ROA) staat bovenaan het dashboard met de reden, in plaats van stil weg te vallen.
- Op het arbeidsmarktdashboard en bij het diplomarendement van mijn instelling staat een laadvlak zolang die gegevens
  binnenkomen, en een melding met een nieuwe poging als ze niet kwamen. "Geen vacaturegegevens beschikbaar" staat er
  alleen nog als er echt geen vacatures zijn.
- Bij een onbekende naam noemt het dashboard de vijf namen die erop lijken, niet de eerste namen van het alfabet.
- De DUO-, UWV- en ROA-data van de dashboards en de adressen van de instellingen worden na 24 uur opnieuw opgehaald,
  zoals de rest van de app (#864, #873); eerder bleven ze tot een herstart van de server staan. Een mislukte of
  onvolledige lading wordt niet meer bewaard: de volgende poging haalt opnieuw op.
- Het laden van een dashboard heeft een tijdsgrens (90 s) en een limiet op wat er tegelijk laadt, zoals de chat
  (`DASHBOARD_TIMEOUT_S`, `MAX_DASHBOARD_LOADS`, `DASHBOARD_QUEUE_TIMEOUT_S`). Vragen meer dashboards tegelijk om
  dezelfde DUO-bestanden, dan worden die één keer opgehaald.

### De mbo-cijfers in de dashboards heten wat ze tellen (#899)
- "Studenten per SBB-sectorkamer" in Mijn instelling heet nu "Ingeschrevenen per hoofdgroep". Het getal is `TOTAAL MBO`
  uit DUO's instromende mbo-studenten: ingeschrevenen, nieuw of niet (domeinregel `mbo-instroom-totaal-mbo`). De
  ondertitel noemde het eerstejaars, en het zijn DUO-hoofdgroepen, geen SBB-sectorkamers. Het veld heet
  `ingeschrevenen_per_hoofdgroep` (was `sectorkamers`).
- De arbeidsmarktmatch van een mbo-instelling zet nu gediplomeerden per hoofdgroep tegenover de vacatures, gemiddeld
  over de laatste drie diplomajaren, zoals bij het ho. Tot nu toe stonden er ingeschrevenen in het veld
  `gediplomeerden_per_sector`, in de testdata drie tot vier keer zoveel als de gediplomeerden.
- De leerwegverdeling van het regiodashboard telt Extraneus mee, net als het instroomdashboard: de leerwegen tellen nu
  in beide op tot het totaal ingeschrevenen. De grafiek "Leerweg-verdeling over tijd" toont Extraneus als vierde laag.

### Volledige categorienamen en een waarde die niet meer scheef in een smalle staaf staat (#895)
- Het CBS kapt zelf de naam van veel categorieën af op circa 40 tekens ("04 Recht, administratie, handel en za…").
  De app zet nu de volledige naam terug uit de omschrijving die het CBS erbij geeft, in grafieken, tabellen en
  `get_cbs_dimension`. Een naam die niet bij de omschrijving past, blijft zoals het CBS hem geeft.
- In een staafgrafiek blijft een naam tot 60 tekens voluit; een langere naam wordt op een woordgrens afgekapt, met de
  volledige naam en de waarde in de hover. Twee namen die daardoor gelijk zouden worden, blijven voluit.
- Een korte staaf toont zijn waarde horizontaal, in de staaf als hij past en anders erachter, niet meer gedraaid.

### Een staafgrafiek van een ranglijst staat op waarde en tekent geen lege categorie (#894)
- Bij "welke sector is het grootst" staat de grootste staaf nu bovenaan (of links), niet meer in de volgorde van de
  CBS-codes. Een categorie met waarde 0 of zonder waarde krijgt geen lege rij; de uitkomst van de grafiektool noemt
  welke categorieën zijn weggelaten, en ze staan wel in de data en de CSV-export.
- Categorieën met een eigen volgorde houden die: een tijdas, schooljaren, leeftijdsgroepen en getallen. Gegroepeerde
  staven (meerdere reeksen) blijven zoals ze waren.

### De rapporttitel noemt het schooljaar en is geen afgebroken opdracht (#893)
- De titel van een rapport is nog steeds de vraag van de gebruiker, maar een opdracht als "Maak een grafiek van" valt
  eraf, "in het meest recente schooljaar" wordt het schooljaar uit de data ("… per sector in 2025/26"), en een vraag
  zonder jaar krijgt het schooljaar of de periode van de figuren erachter ("(2020/21–2024/25)"). Een lange vraag wordt
  nog steeds op een woordgrens afgekapt, maar de periode blijft staan. Bevat de vraag persoonsgegevens, dan blijft de
  vaste titel.

### CBS-tools: `sector` naast `selectie` en de dimensienaam uit dataset_details (#891, #892)
- `get_cbs_data` neemt een `sector` op het hoogste niveau over in de selectie, zoals het model hem soms meegeeft. Staat
  hij ook in `selectie`, dan wint die. Eerder gaf dat een TypeError, een kale foutmelding en na drie toolfouten een
  geblokkeerde tool, zonder getal.
- Een argument dat een tool niet kent, geeft nu een melding met de naam van het argument, waar het hoort (bijvoorbeeld
  `periode` hoort binnen `selectie`) en welke argumenten wel mogen, in plaats van "faalde (TypeError)". De waarde komt
  niet in de melding.
- `get_cbs_dimension` kent de dimensienaam zoals `dataset_details` hem toont ("Geboorteland (ouders)") en vertaalt hem
  naar de API-naam (`GeboortelandOuders`). Dat scheelt een toolstap en een model-beurt per vraag over zo'n tabel.

### Versie en installatieregel van de bronpakketten kloppen weer, zonder git-installatie (#888)
- Een snippet noemt in zijn kop de pakketversie, de appversie en de commit waaruit de app is gebouwd, en de
  installatieregel haalt de pakketten uit een subdirectory van de publieke GitHub-spiegel op die commit:
  `pip install "riodata @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/riodata"`.
  Sinds #885 viel de kop terug op `pip install "riodata==0.7.0"`, en dat is niet installeerbaar: de pakketten staan niet
  op PyPI. Kent de omgeving haar commit niet (lokaal), dan zegt de kop dat en installeert de regel de nieuwste versie.
  Snippets van vóór de verhuizing blijven installeren zolang de oude pakketrepo's bestaan.
- `/version` noemt bij `onderwijsdata` en `riodata` weer een `commit`: de volledige chat-commit waaruit het pakket komt
  (`null` zonder build-arg). `commit` bovenaan blijft de korte vorm. De docker-build geeft daarvoor de volledige
  `CI_COMMIT_SHA` mee als `GIT_COMMIT`; de image-tag in de chart (`CI_COMMIT_SHORT_SHA`) verandert niet.

### De geplande taken van de bronpakketten draaien in GitLab, en de catalogussites staan op de site van de chat (#887)
- De GitHub Actions van de oude pakketrepo's zijn GitLab-jobs met een eigen schema: `cbs:laatste-update` (wekelijks
  `_laatste_update` per CBS-tabel, met de hele keten tot en met de pakkettests), `catalogus:site` (dagelijks de
  catalogussites opnieuw uit de catalogus en de voorbeelden), `cbs:discovery` (nieuwe CBS-tabellen) en
  `rio:broncontrole` (DUO CKAN en de RIO-spec tegen de catalogus). Een geplande pipeline bouwt en rolt niets uit.
- Wat de Actions op `main` pushten, komt nu als MR van een `bot/`-branch met auto-merge (`scripts/pakketbot.py`): de
  wijziging doorloopt de volle pipeline en de goedkeuring. Een bevinding komt in één open issue per controle, dat
  alleen een notitie krijgt als de stand verandert, in plaats van elke week een nieuw issue.
- Het token staat in de protected, masked CI-variabele `PAKKETBOT_TOKEN`; zonder die variabele faalt de job meteen met
  een melding die zegt wat er moet gebeuren (`docs/operatie.md`, "Bronpakketten bijhouden").
- De catalogussites staan op <https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/> en
  `/catalogus/rio/`; de links in README en docs wijzen daarheen. De oude sites verwijzen door na #889.
- De oude workflows in `packages/*/.github/` (die GitHub in de monorepo nooit uitvoerde) zijn weg; hun tests staan nu
  in `tests/test_pakketjobs.py`. De RIO-site is opnieuw geëxporteerd: dezelfde gegevens, alleen een andere volgorde van
  de velden, zodat de eerste geplande run geen MR opent die alleen die volgorde wijzigt.

### De pakkettests draaien in CI en een test bewaakt de grens tussen pakket en chat (#886)
- De CI-job `pytest` draait nu ook de eigen tests van `onderwijsdata` en `riodata` (`packages/*/tests`), elk pakket in
  zijn eigen map en vóór de chattests. Tests met netwerk staan achter `RIODATA_LIVE=1`, zoals in de pakketrepo's, en
  slaan in CI over. Een rode pakkettest blokkeert de MR en de Docker-build net als een rode chattest.
- Nieuwe test `tests/test_importgrens.py`: niets onder `packages/` importeert de chat (`tools`, `agent`, `core`,
  `routes`, `persistence`, …), de twee pakketten importeren elkaar niet (nu ook niet), en de chat importeert alleen de
  publieke API van de pakketten (geen pad met underscore). Een opzettelijke overtreding maakt de job rood, met bestand
  en regel in de melding.
- Ruff en ty slaan `packages/` bewust over (248 ruff-bevindingen, 93 bestanden die anders zouden worden opgemaakt, 93
  ty-diagnostics); de reden en de route om dat per pakket op te ruimen staan in `CONTRIBUTING.md`. `Agents.md` noemt
  waar broncode hoort: bronlogica in `packages/`, beleid in `tools/`.

### Bronpakketten onderwijsdata en riodata staan in deze repo als uv-workspace (#885)
- De pakketten `onderwijsdata` (v0.2.2) en `riodata` (0.7.0) staan nu onder `packages/`, met hun git-geschiedenis, als
  leden van een uv-workspace. De chat installeert ze niet meer van GitHub maar uit dezelfde commit als de app; `uv.lock`
  en de Docker-build hebben geen git of netwerktoegang tot de pakketrepo's meer nodig. Er verandert niets aan de
  antwoorden: dezelfde pakketcode, dezelfde catalogus (CBS-catalogusrevisie `076d42ee7c5ec9b8`, 268 tabellen).
- De Docker-build kopieert `packages/` vóór `uv sync --no-editable`; de catalogusdata (±14 MB) zit in de `.venv` van het
  image; de venv is even groot (507 MB) en bevat dezelfde pakketbestanden. `git` verdwijnt uit de bouwstap.
- `/version` noemt bij `onderwijsdata` en `riodata` geen `commit` meer (de pakketten komen uit de app-commit; `commit`
  bovenaan blijft). `catalogusrevisie` en `aantal` blijven. Wat /version en de installatieregel in snippets daarna
  per pakket noemen, volgt in #888.
- Ruff, ty en de dekking van de chat slaan `packages/` over (de pakketten hadden als losse repo's geen lint of
  typecontrole); hun eigen tests (263 en 277) slagen in de workspace en komen in CI met #886. Na deze wijziging moet
  elke lokale `.venv` opnieuw `uv sync` draaien.

### Vo-doorstroomtabel vindbaar bij vmbo, havo en vwo (#882)
- Bij een doorstroomvraag met trefwoorden als "doorstroom vmbo mbo" of "havo doorstroom vervolgonderwijs" vindt de chat
  nu de CBS-tabel met de doorstroom uit het vo (`85566NED`): vmbo, havo en vwo tellen voor een vo-contextbron als het
  vo. Een tabel over vo en mbo samen en een vraag zonder doorstroom veranderen niet.

### Inspectieoordelen van vo-scholen als vo-context bij een doorstroomvraag (#881)
- Een nieuwe tool, `get_inspectieoordeel_vo`, geeft de oordelen van de Onderwijsinspectie per afdeling (vmbo, havo, vwo,
  pro) van de vo-scholen in één gemeente, uit het maandelijkse peilbestand per school (po/so/vo, CC0 1.0), met een
  telling per oordeel en de peildatum. Plaats en schoolnaam komen uit DUO's adressen van vo-vestigingen.
- Alleen bij een vraag over doorstroom naar vervolgonderwijs die zelf het vo noemt ("Hoe beoordeelt de inspectie de
  havo/vwo-afdelingen van de scholen waar onze eerstejaars hbo vandaan komen in Utrecht?"). Anders weigert de tool met
  een vaste tekst: bij een mbo-vraag, een hbo-vraag zonder vo-niveau, een losse vo-vraag en buiten de chat. Een vraag
  over één vo-school krijgt nog steeds het vaste vo-antwoord.
- Po- en (v)so-rijen staan wel in het bestand, maar nooit in het resultaat. Het etiket "vo-context voor
  vervolgonderwijs" staat in het resultaat, de bronregel en de Bronnen.
- Het oordeel geldt per afdeling op een vestiging, niet per school of bestuur. "Geen eindoordeel" (69% van de
  vo-afdelingen op 1 november 2026) is geen onvoldoende. Een grote gemeente wordt afgekapt op 25 vestigingen; de
  telling telt alle.
- `get_inspectieoordeel` (mbo) blijft zoals het was. `bron:ping` meet ook het po-so-vo-bestand.

### Een heropend gesprek geeft hetzelfde rapport als het levende gesprek (#875)
- Het rapport op een heropend of herverbonden gesprek kent weer waar de data van elk antwoord vandaan kwam, de
  berekeningen (KPI en eigen analyses) en de kaarten die in het gesprek stonden. Voorheen stond bij zo'n gesprek in de
  rapportprompt "onbekend (niet vastgelegd in dit gesprek)" en ontbraken de berekeningen en kaarten.
- De server bewaart daarvoor per afgerond antwoord een rij in de nieuwe tabel `beurtbewijs` (ADR-009): de herkomst van de
  data, het rekenbewijs en de kaartkolommen, onder een hash van de antwoordtekst. Niet de vraag, het antwoord of de
  rijen van een kaart. De rij wordt geschreven zodra de browser het gesprek opslaat; bij heropenen of herverbinden
  vóór die opslag staat ze nog in het geheugen van de server.
- Een antwoord waarvan de tekst onderweg veranderde, een gestopte beurt en een opslag die met 409 wordt geweigerd
  krijgen geen rij. Gesprekken van vóór deze wijziging heropenen zoals voorheen.
- De rijen gaan weg met het gesprek (verwijderen en opschonen; een rij zonder gesprek na 90 dagen) en met "Verwijder al
  mijn gegevens", en staan in de export (`beurtbewijs`). De privacytekst en `docs/privacy.md` noemen de nieuwe soort.
- Een rij met een kaart en een berekening is ongeveer 1 kB. De bovengrens volgt uit het rekenbewijs (hoogstens de
  laatste 30 uitkomsten, elk hoogstens 12.000 tekens).

### `MODELAANROEP` telt ook de aanroepen die de tijdsgrens afbrak (#800)
- Een modelaanroep die na de harde grens van de run (`RUN_TIMEOUT_S` plus de uitloop) of van het rapport
  (`GENEREER_TIMEOUT_S`) werd afgebroken, logde `uitkomst=ok`: de afbraak (`CancelledError`) viel buiten de foutafhandeling.
  Juist de vastzittende aanroepen ontbraken zo in de meting voor `LITELLM_REQUEST_TIMEOUT`.
- Zo'n aanroep logt nu `uitkomst=afgebroken_runlimiet`, met in `totaal` de duur tot de afbraak. Een annulering van buitenaf
  (gesloten WebSocket, reset, ander gesprek) logt `uitkomst=geannuleerd`. De annulering gaat daarna gewoon door, en elke
  aanroep houdt precies één regel.
- `LITELLM_REQUEST_TIMEOUT` blijft 1200 s; de waarde volgt na de hermeting.

### Een regiovergelijking van mbo-instellingen noemt de nevenlocaties (#744)
- Een regionaal roc dat alleen een nevenlocatie in de regio heeft, viel weg uit een regiovergelijking: adressen en
  studentaantallen bestaan bij DUO alleen per instelling, met de plaats van de hoofdvestiging. Zone.college (hoofdvestiging
  Lochem) biedt 22 opleidingen aan in Doetinchem en kwam daardoor niet voor in een vergelijking van instellingen in
  Doetinchem. Zone.college is geen vestiging van het Graafschap College.
- De definitie van `PROVINCIE INSTELLING`, het instellingsprofiel van een mbo-instelling en de systeemprompt zeggen nu dat het
  adres de hoofdvestiging is, dat `mbo_opleidingsaanbod` de plaats per onderwijslocatie kent (`PLAATSNAAM`), en dat het
  antwoord moet melden dat studentaantallen per instelling gelden en niet per locatie.
- Nog niet gebouwd: de instellingen met een locatie in de regio koppelen aan hun studentaantallen. Het aanbod kent geen
  BRIN; die koppeling hoort bij het BRIN-register (#728).

### Fusies van instellingen: "opgegaan in" bij een oude naam en een vaste regel bij een reeks (#728)
- Een oude naam of BRIN gaf "niet gevonden": "Friesland College" of `25LG` zegt nu "Regionaal Opleidingen Centrum
  Friesland College (25LG) is per 1 augustus 2023 opgegaan in Firda (08PG) (volledige overgang)". Helicon Opleidingen
  meldt de gedeeltelijke overgang naar Yuverta. "Regio College" gaf zonder melding het overzicht van Talland; nu staat
  erbij dat het roc (25RA) per 1 augustus 2024 in Talland College opging. De zin komt uit code en staat ook onder het
  antwoord. `get_rio_instelling` neemt ook een BRIN-code aan.
- DUO rekent een meerjarige reeks per instelling om naar de huidige code: Firda telt in 2021 en 2022 ook Friesland
  College mee. Valt een fusie binnen de reeks, dan krijgt het Telling-blok de regel "DUO telt de jaren vóór de fusie
  (datum) bij de huidige instelling (voorgangers: …)". In de reeksen 2021–2025 geldt dat voor Vonk, KW1C, Firda,
  Drenthe College Terra, Talland en Landstede. De voorgangers komen uit RIO met een dagcache; een storing geeft geen
  regel en breekt het antwoord niet. De bron-ping `rio-fusies` bewaakt de zes.
- Een peildatum in het verleden las de RIO-relaties van vandaag: "Friesland College" op 2022-10-01 vond een bestuur
  "zonder mbo-instelling". `get_rio_instelling` leest relaties en erkenningen nu op de peildatum.
- `riodata` heeft `opvolgers(brin, peildatum)` en `voorgangers(brin, sinds)` langs `OVERGANG_VOLLEDIG` en
  `OVERGANG_GEDEELTELIJK`. Het DUO-register "Basisgegevens instellingen" komt er niet bij: RIO heeft bij mbo, hbo en wo
  dezelfde fusiehistorie.
  Ze werken ook met een bestuursnummer: besturen fuseren langs dezelfde relaties (Stichting Regio College, 40864, in
  Stichting Talland College, 40877, per 1 januari 2024).

### De homepage toont een tekst die bij je functie past (#103)
- De homepage had één tekst. Nu zijn er twee: een voor IR-specialisten (koppelen, reproduceren, zelf analyseren) en een voor
  bestuurders en directeuren (snel antwoord, onderbouwd, één versie van de cijfers). De gekozen functie in Instellingen bepaalt welke.
- Nieuw in Instellingen: de functie **IR-specialist**. Die gaat, net als de andere functies, als gebruikersrol mee naar het model.
- Wie geen functie koos, of Beleidsmedewerker, Onderzoeker, Docent of Anders, ziet de IR-tekst.

### Nieuw welkomstscherm bij de eerste keer inloggen (#103)
- Het welkomstscherm heet nu "Welkom onderwijsprofessional". De uitleg vraagt waar je werkt en wat je doet, en zegt dat de
  voorbeeldvragen daarop worden afgestemd. Dat je het later via je gebruikersnaam kunt aanpassen, blijft staan.

## 2.5.3 — 2026-11-03

### Vo- en vavo-typen in RIO bij een doorstroomvraag (#880)
- Bij een doorstroomvraag die zelf het vo noemt ("Welke vavo-opleidingen bieden roc's in Utrecht aan?") haalt de chat
  ook de vo- en vavo-typen op uit `aangeboden-opleidingen`, `opleidingen`, `opleidingserkenningen` en
  `onderwijslicenties`, met de bronregel "…, vo-context voor vervolgonderwijs".
- Zonder zo'n vraag, en buiten de chat, blijven die typen dicht, net als de po- en (v)so-typen en de registers zonder
  typefilter.

### Vo-rijen van de gemengde CBS-tabellen bij een doorstroomvraag (#879)
- Een doorstroomvraag die zelf het vo noemt ("Hoeveel vo-leerlingen worden voortijdig schoolverlater en hoeveel
  daarvan in het mbo?") laadt nu ook de vo- en vavo-rijen van de VSV-tabellen (`85368NED`, `85367NED`) en de
  woonregiotabellen (`85701NED`, `85702NED`). De totalen over vo en mbo samen en de po- en (v)so-rijen blijven weg.
- Een mbo-vraag, een hbo-vraag zonder vo-niveau en een aanroep buiten de chat laden zoals voorheen alleen de
  mbo/hbo/wo-rijen.
- De bronregel zegt welk deel geladen is: "…, alleen mbo en vo (vo-context voor vervolgonderwijs)", ook in de Bronnen,
  onder een rapportgrafiek, in de kop van een CSV-export en in de snippet. Dat staat per lading vast: een eerdere
  bronregel verandert niet door een latere beurt, en herladen geeft dezelfde rijen terug.

### Vo-cijfers als context bij doorstroom naar vervolgonderwijs (#877)
- Besluit A van 03-11: een vraag over doorstroom uit het vo krijgt vo-bronnen als context, ook zonder het hoger
  onderwijs te noemen en ook naar het mbo ("Hoeveel vmbo-leerlingen stromen door naar het mbo?", "Waar gaan
  havo-leerlingen heen na hun diploma?", "Hoeveel voortijdig schoolverlaters keren terug in het onderwijs?"). Een
  losse vo-vraag ("Hoeveel leerlingen zitten er op het vwo in Utrecht?") krijgt nog steeds de vaste scope-uitleg, en
  een mbo-vraag zonder doorstroom krijgt geen vo-bron.
- Vijf CBS-tabellen komen erbij: vo-leerlingen per onderwijssoort in detail (`85379NED`), vo-cohorten met hun hoogst
  behaalde diploma (`85534NED`), vavo-gediplomeerden en -deelnemers (`85328NED`, `85329NED`) en de terugkeer van
  voortijdig schoolverlaters (`85948NED`). De CBS-telling gaat van 125 naar 130.
- Het label heet nu "vo-context voor vervolgonderwijs" (was "vo-context voor ho"), op elke zoektreffer, in de Bronnen,
  onder een rapportgrafiek en in de kop van een CSV-export. Vo-leerlingen, vavo-deelnemers en schoolverlaters tellen
  nooit als mbo- of ho-studenten.
- De scope-uitleg noemt de uitzondering voor doorstroom en geeft een doorstroomvraag als voorbeeld.
- Bewust nog niet: de vo-rijen van de gemengde VSV- en woonregiotabellen (#879), vo-typen in de RIO-registers (#880),
  inspectieoordelen voor vo-scholen (#881), `adressen_vo` (stond bij een adresvraag over een hogeschool op rang 3), de
  gearchiveerde CBS-reeksen en de DUO-vo-bestanden t/m 2019. `85566NED` blijft slecht vindbaar bij "doorstroom vmbo
  mbo" (#882).

### Dashboards staan weer aan op playground (#765)
- `ENABLE_DASHBOARDS` staat in `manifests/playground/values.yaml` op `true`, net als op test. Productie houdt de dashboards uit.

### `relatie` herkent de gemeente in een gemengde CBS-regiokolom (#63)
- Een CBS-regiotabel mengt Nederland, landsdelen, provincies, COROP-gebieden en gemeenten in één kolom. `relatie` las die
  alleen als sleutel als álle waarden een gemeentecode waren, en meldde dus bijna nooit een koppeling op gemeente tussen
  DUO en CBS. Nu telt de soort met de meeste codes, vanaf de helft van de waarden; de overige regio's tellen niet mee in
  `uniek`, `dekking` en `overlap`. Gemeten op CBS 85701NED tegen DUO `p01hoinges`: 446 gemeenten, 43 gedeeld.

### Inspectie-oordeel toont de standaarden van het onderzoekskader 2021 (#874)
- `get_inspectieoordeel` gaf bij de meeste mbo-besturen geen enkele standaard, ook als de Inspectie er drie had
  vastgesteld: de tool las alleen de kolommen van het kader 2017. Nu leest ze per onderzoekskader de juiste kolommen.
  Onder het kader 2021 zijn dat Visie, ambities en doelen; Uitvoering en kwaliteitscultuur; en Evaluatie,
  verantwoording en dialoog. Op 1 oktober 2026 kregen 138 van de 164 mbo-besturen geen standaarden, nu nog 26: 25
  besturen zonder kader (onderzoeken van voor 2021) en één zonder ingevulde standaarden.
- De uitkomst noemt het onderzoekskader, omdat standaarden uit verschillende kaders niet te vergelijken zijn. Bij het
  kader 2017 staan de oordelen per kwaliteitsgebied (financieel beheer, kwaliteitszorg en ambitie) apart van de
  standaarden.
- Een onbekend kader of een nieuwe kolom in het bestand van de Inspectie komt als `INSPECTIE_KADER_ONBEKEND` in het
  log, en de tool zegt dan dat ze de standaarden niet toont.

### Herkomst van de UWV-sectorindeling en een register dat bijblijft (#873)
- Het instellingsregister (uit de DUO-bestanden) wordt na 24 uur opnieuw opgebouwd, zodat een nieuwe, gefuseerde of
  hernoemde instelling niet pas na een herstart bekend is. Laadt een DUO-bestand dan niet, dan blijft het vorige
  register staan, met een regel in het log, en volgt een uur later een nieuwe poging.
- Het manifest van de UWV-sectorindeling zegt nu ook dat de prompt onbekend is en dat de validatie openstaat; het
  refresh-script legt bij een volgende indeling model, prompt en een open validatie vast. Een steekproef van 30
  clusters (`docs/sector-cluster-steekproef.csv`) wacht op handmatige beoordeling.
- De 25 beroepenclusters die het taalmodel bij geen enkele sector zette, staan in `_niet_toegewezen`; een test
  bewaakt dat elk cluster van de UWV-snapshot een plaats heeft.

### Een percentage in een rapport komt uit de data of uit compute_kpi (#872)
- De rapportrun kon een groeicijfer of verschil alleen uit de `query_data`-uitvoer overnemen; stond het daar niet,
  dan rekende het model het zelf uit, en de rapportcontrole liet een percentage als "+8 %" ongetoetst door. Nu heeft
  de rapportrun `compute_kpi`, en toetst de controle elk percentage dat het model schreef met dezelfde regel als in
  de chat: als waarde of als fractie in de data, afgerond zoals in de tekst. Een ongedekt percentage krijgt één
  herkansing en houdt daarna het rapport tegen, net als een ongedekt groot getal.
- De definities uit de bron vallen buiten die toets: daar rekent het model niets.

### Een lijn met aantallen begint op 0; een afgekapte as staat erbij (#871)
- Een lijngrafiek begon standaard bij het kleinste getal, zodat het model per grafiek bepaalde hoe dramatisch een
  trend oogde. Nu volgt de asbasis in code de eenheid van de getekende kolom: een telling (CBS 'aantal', 'absoluut',
  'x 1 000') of een kolom zonder eenheid begint op 0; een percentage, index of bedrag niet, en dan staat "as begint
  niet bij 0" onder de astitel. `y_vanaf_nul` blijft een keuze voor de gebruiker, in beide richtingen, en de
  Python-snippet tekent dezelfde as.
- Dezelfde regel in de vaste dashboards: de sector- en leerwegtrends beginnen op 0, de rendementslijn zegt het als
  haar as niet bij 0 begint.

### `bron:ping` controleert elke dataset, en de ijkwaarden hebben een eigen geplande job (#869)
- Naast de zes pings loopt `bron:ping` nu elke CBS-tabel, elk DUO-bestand en elk RIO-register langs die de chat kan
  opvragen: CBS-status en `Modified` tegen de catalogus, de kolommen van elk DUO-bestand tegen de schema-snapshot, en
  één record per RIO-register. Een afwijking staat als waarschuwing in de log en in het artefact
  `bronping-sweep.json`; de job wordt er niet rood van.
- Nieuwe CI-job `ijkwaarden:ververs` draait `scripts/ijkwaarden.py` in een eigen schema (variabele
  `IJKWAARDEN_VERVERS=1`) en zet bij een verschil een aanwijzing in de log. Het schema zelf maakt de beheerder aan
  (`docs/operatie.md`).

### DUO-bestanden in cp1252 laden en een gewijzigde kolom melden (#868)
- Een DUO-bestand in cp1252 faalde met een leesfout; de chat probeert het nu opnieuw in cp1252 (`DUO_ENCODING` in het
  log).
- Wijken de kolommen van een geladen DUO-bestand af van het schema dat de chat kent (een hernoemde, verdwenen of
  nieuwe kolom), dan staat dat als waarschuwing in het resultaat en als `DUO_SCHEMA_DRIFT` in het log. Een hernoemde
  codekolom kon zo ongemerkt als getal worden gelezen, zonder voorloopnullen.

### Een tijdelijke storing bij CBS, DUO of RIO wordt opnieuw geprobeerd (#867)
- Een HTTP 5xx, een 429 of een verbroken verbinding was meteen een bronfout in het antwoord, terwijl dezelfde aanroep
  een seconde later slaagde. De chat probeert zo'n ophaalactie nu hooguit twee keer opnieuw, met een korte, oplopende
  wachttijd, en alleen zolang dat binnen 30 seconden na de eerste poging past. Elke herhaling staat als `BRON_RETRY`
  in het log.
- Een fout van de aanvraag zelf (400, 404) wordt niet herhaald. Een fout die blijft, ook de HTTP 500 die CBS geeft op
  een filter met twee haakjesgroepen (#561), geeft dezelfde melding als voorheen.

### Geen som meer over percentages; een gemiddelde is geen ondergrens (#866)
- `query_data` en `compute_kpi` telden elke getallenkolom op, ook een percentage: een som over de %-kolom van een
  CBS-tabel of over een DUO-kolom met PERCENTAGE of AANDEEL in de naam gaf een getal zonder betekenis. Nu weigeren
  ze die som, en ook een som over een mutatie, saldo, verschil of groei, met uitleg hoe het wel kan: tellers en
  noemers apart optellen, of een gemiddelde met de kanttekening dat het ongewogen is. De eenheid komt uit CBS, anders
  uit de kolomnaam.
- Een gemiddelde (of minimum, maximum, telling) over onderdrukte cellen heette ten onrechte een ondergrens. Nu zegt
  de noot dat het gemiddelde zonder die cellen is berekend, en noemt het Telling-blok zo'n uitkomst geen ondergrens.

### Een gearchiveerde CBS-tabel zegt dat CBS hem niet meer bijwerkt (#865)
- Ongeveer twee derde van de CBS-tabellen in de chat is gearchiveerd. Zo'n tabel stond in de Bronnen, onder een
  rapportgrafiek en in de kop van een CSV-export precies zo als een lopende tabel. Nu staat er achter de titel
  "gearchiveerd, laatste periode …", met de laatste periode uit de catalogus.
- `get_cbs_data` zet `gearchiveerd` en `laatste_periode` in het resultaat, zodat het model het kan noemen, en een
  zoektreffer draagt hetzelfde etiket, zodat het model een lopende opvolger kan verkiezen. De volgorde in de zoekfunctie
  (lopende tabellen eerst) blijft.

### Een opgehaalde CBS-tabel geldt na 24 uur niet meer als actueel (#864)
- Een tabel in de datastore die langer dan 24 uur geleden bij de bron is opgehaald, gaat eruit; een gesprek dat hem
  nog gebruikt, haalt hem uit zijn recept opnieuw op, met wat de bron dan zegt. Ook de CBS-metadata (kolomdefinities,
  dimensies met hun periodestatus, tabelbeschrijving) komt na 24 uur opnieuw van CBS. Tot nu toe bleef een revisie of
  een nieuwe periode onzichtbaar tot de server herstartte.
- `laatste_update` in een CBS-antwoord is de dag waarop CBS de tabel volgens CBS zelf het laatst bijwerkte, niet meer
  de datum uit de catalogus van de package; antwoordt CBS niet, dan blijft het de catalogusdatum. Het antwoord noemt
  ook de dag van ophalen.
- De bronregel van een CBS-tabel onder een antwoord eindigt met "bijgewerkt door CBS op …, opgehaald op …".

### Een dashboard-KPI telt geen totaalrij meer op bij de delen (#863)
- `compute_kpi` rekende over elke data_key, ook over een CBS-selectie waarin een dimensie open stond: een som of
  gemiddelde telde dan "Totaal mannen en vrouwen" of "Nederland" mee met de delen, en het dashboard toonde dat getal.
  Nu doet de KPI dezelfde dimensiecontrole als `query_data`, met dezelfde foutmelding, zodat het model eerst filtert
  of groepeert. Een reeks met meer dan één rij per periode (bijvoorbeeld per instelling) krijgt geen eerste, laatste
  of verandering meer; een som of maximum over die rijen kan nog wel.

### Een lege CBS-cel telt als onderdrukt, net als DUO -1 (#862)
- CBS publiceert een onderdrukte of ontbrekende cel als `.`; die kwam als leeg binnen en viel stil weg, terwijl
  alleen DUO-cellen met -1 een melding kregen. Nu legt de app bij het laden van een CBS-tabel haar lege cellen vast
  en reizen ze mee met elke selectie: de tool-output telt ze per jaar, en het Telling-blok onder het antwoord en de
  kop van de CSV-export noemen een totaal over zo'n selectie een ondergrens, in de woorden van CBS. Kolommen met een
  teken (mutatie, saldo, groei) tellen niet mee, zoals bij DUO.

### Het voorbeeldscript in de README draait (#848)
- Het voorbeeld bij "Reproduceerbare analyses" filterde op kolommen die het DUO-bestand niet heeft. Het is nu het
  script dat de app voor die vraag maakt; een test houdt het gelijk aan `tools/snippet.py` en draait het tegen een
  bevroren kopie van het bestand.

### `promotie.py promote` weigert release 2.0.0 (#844)
- De tag `2.0.0` heeft geen chart; een pin erop laat Flux falen. `scripts/promotie.py promote --version 2.0.0` stopt
  nu met een melding in plaats van de pin te schrijven. `docs/promoten.md` gebruikt `X.Y.Z` als voorbeeld, niet meer
  `2.0.0`.

### Privacy- en feedbackteksten noemen de ingestelde termijnen (#835)
- De privacy-informatie en de feedbackdialogen noemden 90 en 365 dagen, 8 en 24 uur als vaste tekst, terwijl de
  backend die termijnen uit `BEWAARTERMIJN_GESPREKKEN_DAGEN`, `BEWAARTERMIJN_RAPPORTEN_DAGEN`, `SESSION_TTL_HOURS` en
  `SESSION_MAX_HOURS` leest. `/api/config` geeft ze nu mee en de teksten vullen ze in; met de standaardinstelling
  verandert er niets aan wat er staat.
- Weigert de opschoning een bewaartermijn (geen geheel getal of korter dan 7 dagen; dan verwijdert zij niets), dan
  geeft `/api/config` geen getal en blijft de standaardtekst staan.

### `scripts/db-init.sql` maakt alleen gebruiker en database, met het wachtwoord als variabele (#825)
- Het script maakte ook de tabellen `conversations` en `workbooks`, in een verouderde vorm (zonder `laatst_gebruikt`
  en zonder de feedback-, recept- en intrekkingstabellen), en had een vast wachtwoord `change_me_in_production`. Nu
  maakt het alleen de gebruiker `onderwijsdata_chat`, de database en de rechten; de tabellen maakt de app bij de
  start. Het wachtwoord komt mee als psql-variabele: `psql -U postgres -v wachtwoord='…' -f scripts/db-init.sql`.
  Zonder die variabele maakt het script niets aan. Een tweede keer draaien slaat bestaande gebruiker en database
  over.

### Log-hardening, laatste restpunten van #502: ook de data-, login- en zoekfouten zonder traceback op INFO+ (#819)
- De meldingen "… niet beschikbaar" van de arbeidsmarkt- en dashboarddata (`data/dashboard.py`), het
  instellingsregister en de adreslijst, een onleesbare sectormapping, een mislukte OIDC-uitwisseling bij het
  inloggen en een fout in `search_catalog` noemen op WARNING en ERROR alleen het type en een kenmerk
  (`fout_len=… fout_hash=…`). De traceback, die de request-URL of de zoekvraag kan citeren, staat op DEBUG.
- Een test houdt alle productiecode aan die regel: geen `exc_info` of `logger.exception` op INFO en hoger, en geen
  uitzondering zelf in een logregel. De bewuste uitzonderingen staan in de test, met de reden.

### GPT-OSS via Willma krijgt zijn echte contextgrootte (#818)
- De vaste contextgrootte voor GPT-OSS 120B stond onder een andere model-ID dan de app gebruikt
  (`openai/gpt-oss-120b` in plaats van `openai/openai/gpt-oss-120b`), met 4.096 tokens. Met Willma viel het model zo
  stil terug op 4.096 tokens per antwoord, met een WARNING. Nu geldt de context uit de modelkaart (131.072 tokens),
  dus `MAX_TOKENS` (standaard 40.960) wordt niet meer afgekapt. De omgevingen draaien nu op Azure AI; daar verandert
  niets.

### Het endpoint `/startup` is weg (#813)
- Niets riep `/startup` aan: de chart gebruikt `/health` voor de startup- en liveness-probe en `/ready` voor readiness
  (#675). Het pad gaf bovendien altijd 200, ook bij `startup_incomplete`. Een externe monitor die `/startup` aanroept,
  krijgt nu een 404; gebruik `/ready` (dezelfde twee checks, met een 503 als er één faalt) of `/health`.

### Besluit over Plotly in het rapport vastgelegd (#812)
- ADR-008 in `docs/architecture-decisions.md`: ongeveer 1,1 MB gzip Plotly in het rapportframe en 3,4 MB voor een
  download zijn de bewuste prijs voor een rapport dat offline werkt. Het budget van `npm run budget` voor
  `plotly-rapport` blijft de rem; bij klachten op mobiel gaat het besluit weer open. De bundel zelf is niet gewijzigd.

### Onder een tabel met "niet beschikbaar"-cellen staat wat die cellen zijn (#811)
- Toonde een antwoord alleen een tabel op een DUO-selectie met onderdrukte cellen, zonder totaal in de tekst, dan
  stond nergens waarom cellen "niet beschikbaar" waren: de Ondergrens-regel in het Telling-blok verschijnt alleen als
  een getal in de tekst op zo'n selectie rust. Nu zet de app direct onder elke tabel met een lege cel een vaste
  voetnoot uit code: "Niet beschikbaar: in het DUO-bestand staat hier -1 (onderdrukte cel: DUO publiceert kleine
  aantallen niet, geen telwaarde)." Bij een lege CBS-cel staan er de woorden van CBS. Zonder onderdrukte cel in de
  data van de beurt komt er geen noot.

### Na een verbindingsbreuk zegt de regel eerst dat het antwoord is afgebroken (#810)
- Kwam de verbinding terug na een breuk midden in een antwoord, dan stond er "Verbinding terug — probeer opnieuw".
  Dat las als goed nieuws, terwijl het antwoord onvolledig is. Nu staat er "Antwoord afgebroken — de verbinding is
  terug", met de knop "Probeer opnieuw". De regel is even lang als die zonder verbinding en verspringt op 390 px niet.

### De CSV bij een grafiek of kaart noemt de inhoudshash of de DUO-md5, net als de tabel-CSV (#809)
- De CSV-knop bij een grafiek zette bron, selecties en afronding boven de kop, maar niet de inhoudshash (CBS, RIO) of
  de md5 van het DUO-bestand die de tabel-CSV wel had (#715, #717). Ook afkap en onderdrukte cellen ontbraken. Eén
  functie (`tools/exportnoten.py`) geeft nu de herkomstregels voor de tabel-CSV, de grafiek en de kaart; de kaart had
  er nog geen.

### Een antwoord met grafiek schuift op een telefoon niet meer terwijl het stroomt (#808)
- Kwam de grafiek binnen terwijl de tekst nog moest komen, dan gold het antwoord al als klaar: de knop "Download data
  als CSV" stond in een bubbel zonder tekst. Die bubbel sprong omhoog toen de redenering bij de eerste regel inklapte,
  en daarna schoof de knop bij elke gestreamde regel omlaag. Op 390 px was dat een CLS van 0,073–0,105 per antwoord
  (staafgrafiek en kaart, licht en donker), nu 0,0007. Een grafiekbericht telt niet meer als volgende ronde
  (`roundSettled`), dus de knop en de blokken komen pas als het antwoord af is, in één keer onder de tekst. Dezelfde
  oorzaak als het etiket "Antwoord van …" in #661.

### Na 👍 staat erbij wat er bewaard wordt (#807)
- Ook een 👍 bewaart een kopie van vraag, antwoord en stappen voor het team, 90 dagen, ook na het verwijderen van het
  gesprek. Dat stond alleen in de 👎-dialoog. Nu zegt de bevestiging na 👍 "Bedankt voor je feedback!" met dezelfde
  bewaarzin, in de live region die er al was, zodat een schermlezer hem voorleest. Ze blijft 15 s staan (na 👎 4 s,
  daar stond de zin al in de dialoog) en scrolt zo ver als nodig in beeld. Zonder klik staat er niets extra onder een
  antwoord.

### Een `/chat#vraag=…`-link vult de invoer ook als de app al open staat (#806)
- Een link met een vraag (#709) werkte alleen als de app opnieuw laadde. Plakte je hem in een tabblad waarin de app al
  draaide, dan veranderde alleen het fragment: de invoer bleef leeg en de vraag stond nog in de adresbalk. Nu leest de
  app ook die wissel, langs hetzelfde pad als bij het opstarten (opschonen, uit de adresbalk, nieuw gesprek, vraag in
  de invoer, onverstuurd, met focus).
- Loopt er op dat moment een antwoord of rapport, dan breekt de link dat niet af: de vraag wacht tot de run klaar is.

### Het landelijke aantal mbo-studenten komt elke keer uit dezelfde tabel (#805)
- "Hoeveel mbo-studenten waren er in 2024/25?" gaf in één sessie 474.963 (DUO, het bestand per sectorkamer) en 475.460
  (CBS 85354NED, ook 85353NED): beide juist, met een andere definitie, maar de bron koos het model. Nu is het de vaste
  maat `mbo_studenten_landelijk`: CBS 85354NED, met de leerweg volgens de extranei-standaard (#653, #658) of bol/bbl.
  Onder het antwoord staat de regel "Bron en definitie" met DUO "Mbo-studenten per instelling" als alternatief.
- Een instelling bij een landelijke maat is nu een melding die naar de maat per instelling wijst. Bij
  `deelnemers_ho_landelijk` werd ze stil genegeerd: een aanroep met een hogeschool gaf het landelijke getal terug.

### Een verwijdering die bij het sluiten van de tab mislukt, gaat bij het volgende bezoek opnieuw (#801)
- Sloot je binnen de bedenktijd de tab en mislukte de DELETE die meeging, dan stond het gesprek bij het volgende bezoek
  zonder uitleg weer in de lijst. Nu staat het id van het gesprek (geen titel of inhoud) vanaf het verwijderen in een
  wachtrij in de browser, tot de server de verwijdering bevestigt (een 404 telt mee). Bij het laden van de chat gaan
  die verwijderingen eerst opnieuw en tonen de lijst ze niet; lukt het weer niet, dan komt het gesprek terug met de
  melding en "Opnieuw proberen" (#778).
- De wachtrij hoort bij het account (`SESSION_DATA_KEYS`): uitloggen stuurt haar eerst nog met het eigen token, en
  uitloggen, een nieuwe login en het einde van de sessie wissen haar. Ongedaan maken of een nieuwe vraag in het gesprek
  haalt het id eruit.

### Een logregel per modelaanroep, om de time-out per aanroep op meting te kiezen (#800)
- De time-out per modelaanroep (`LITELLM_REQUEST_TIMEOUT`, 1200 s) ligt boven elke grens per run, zodat een nieuwe
  poging na een time-out er nooit in past. Een lagere waarde kan alleen op meting. Elke modelaanroep logt nu één
  regel `MODELAANROEP` (INFO), zonder gebruikerstekst: model, uitkomst (`ok`, `gestopt` of het fouttype), de seconden
  tot de provider antwoordde, tot de eerste chunk en tot het einde, en de uitvoertokens. De waarschuwing bij een
  time-out noemt hoe lang de poging liep.
- `LITELLM_REQUEST_TIMEOUT` staat nu in `docs/configuratie`. De waarde verandert pas na een week meten.

### Een time-out van het model krijgt een nieuwe poging (#799)
- Een time-out van de provider (`litellm.Timeout`) ging meteen als fout naar de gebruiker, zonder de melding "Model
  antwoordt traag, nieuwe poging…" en zonder backoff: hij erft niet van de fouten die de herhaling ving. Nu krijgt hij
  dezelfde herhaling als een verbroken verbinding. Hoe lang één modelaanroep mag duren, staat in #800.

### Op 320 px scrolt geen pagina meer horizontaal (#798)
- Onder 356 px liep de navigatiebalk op `/chat` buiten beeld: Zoeken stond rechts van het scherm en de hele pagina
  schoof opzij (WCAG 1.4.10). Onder 360 px toont de balk nu alleen het logo; het woordmerk blijft voor de
  schermlezer. Op `/dashboards` (en `/rapporten` met rapporten) was een kaart minstens 280 px breed en liep zo 8 px
  buiten beeld; een kaart is nu nooit breder dan de galerij. Vanaf 390 px verandert er niets.

### Changelog-items als fragment per MR, zodat MR's niet meer op CHANGELOG.md botsen (#797)
- Een MR zet zijn changelog-item niet meer in `CHANGELOG.md`, maar in een eigen bestand
  `changelog.d/<issuenummer>-<onderwerp>.md`, met het kopje en de bullets zoals voorheen. Elke merge zette open MR's
  met een changelog-regel op conflict, en in de merge train viel de tweede MR met zo'n regel eruit.
- Bij een release zet `scripts/changelog.py X.Y.Z` de fragmenten onder `## X.Y.Z — <datum>` (hoogste issuenummer
  bovenaan), met daaronder de items die nog onder "Niet uitgebracht" staan, en verwijdert de fragmenten. `--droog`
  toont de versiesectie zonder iets te schrijven (`docs/promoten.md`, stap 0).
- Een test controleert in elke MR de naam en de vorm van de fragmenten (`tests/test_changelog.py`).

### Een heropend lang gesprek houdt zijn eerste vraag, en de contextlimieten komen van de server (#789)
- Een lang gesprek dat je heropent, verloor zijn eerste vraag: browser en server lieten bij het inkorten de oudste
  berichten vallen, terwijl het live gesprek de eerste vraag vasthield. Die vraag is het onderwerp van rapport en
  dashboard. Nu korten live, heropend en de browser op dezelfde manier in (`agent/history.py` `trim`, in de browser
  `contextLimits.js` `trimHistory`): de eerste vraag blijft, daarna de jongste berichten.
- `/api/config` publiceert `max_chat_turns` en `max_history`. De chat gebruikt die in plaats van eigen vaste getallen,
  zoals al bij `max_message_chars`; de constanten in de frontend zijn alleen nog de terugval. Het aantal vragen per
  gesprek is `MAX_HISTORY // 2` (een vraag en zijn antwoord), zodat een andere `MAX_HISTORY` ook de chat volgt.
- De melding bij een (bijna) volle chat zegt "20 vragen" in plaats van "20 berichten": ze telde al vragen.
- De tekstlimiet van algemene feedback staat in de frontend bij de andere limieten; een test houdt hem gelijk aan
  die van de server.

### Een open chatverbinding volgt het intrekken en verlopen van het token (#786)
- De server toetste het token alleen bij het verbinden; de hartslag hield de verbinding daarna onbeperkt open. Een
  tabblad dat open bleef, kon na uitloggen elders of na het verlopen van de sessie nog vragen, rapporten en dashboards
  laten draaien. Nu toetst de server het token vóór elke vraag, verduidelijking, dashboard, rapport en verversen
  opnieuw en sluit hij bij een ongeldig token de verbinding (code 4001), zonder run. Is het token intussen ververst,
  dan verbindt de app opnieuw in plaats van uit te loggen.
- "Verwijder al mijn gegevens" trekt nu alle tokens van het account in, ook die van een ander apparaat. Een open sessie
  daar kan zo geen gesprek meer terugzetten. De server bewaart daarvoor tot de laatste sessie verloopt alleen een hash
  van de accountnaam met het moment van verwijderen (`revoked_users`).

### Besluit over de bron van waarheid voor gesprekken vastgelegd (#784)
- ADR-009 in `docs/architecture-decisions.md`: de browser blijft het gesprek bewaren, en de server bewaart straks per
  beurt de herkomst van de data, het rekenbewijs, de kaarten en een hash van het gecontroleerde antwoord. Een rapport op
  een heropend gesprek krijgt dan dezelfde context als in het lopende gesprek. Nog niet gebouwd (#875, #876);
  de app werkt nog zoals voor dit besluit.

### Kleine a11y-restpunten in de gesprekslijst en de instellingen (#779)
- Het veld voor een nieuwe gespreksnaam stond binnen de gespreksknop: ongeldige HTML, waarin browsers focus en toetsen
  verschillend behandelen. Tijdens het hernoemen is de rij nu geen knop; het veld heeft een naam voor de schermlezer,
  is op een aanraakscherm 44 px hoog (was 24 px) en na Enter of Escape gaat de focus terug naar het gesprek.
- De themaknoppen (Systeem, Licht, Donker) zeggen met `aria-pressed` welke gekozen is, zoals de functieknoppen ernaast.
- Zoeken in gesprekken toont hoogstens 50 treffers, nieuwste eerst. Bij een volle pagina staat er nu dat oudere
  treffers kunnen ontbreken en dat een preciezere zoekterm helpt; eerder leek het alles.
- De melding "Ingeladen gesprek" is op een telefoon 12,5 px (was 11,7 px), zoals de andere kleine lagen (#613/#663).

### Een herkende SRAM-instelling is het standaardprofiel; de onboarding opent zonder profiel (#777)
- De kop toonde de instelling uit je SRAM-account alsof hij actief was, maar de chat, de dashboards en de rapporten
  gebruikten hem niet. Nu werken ze allemaal met hetzelfde profiel (`frontend/src/profiel.js`): de instelling die je
  zelf koos, en zolang je niets koos de instelling die je SRAM-account opgeeft, als de app die kent. Een eigen keuze
  wint altijd, ook een bewust leeggemaakte; vroeger won in de kop juist SRAM van je keuze.
- Het welkomstvenster opent als er nog geen profiel is (geen instelling, gekozen of via SRAM, en geen functie), na
  het wachtwoordformulier en na de terugkeer uit SRAM gelijk. Een SRAM-gebruiker met een herkende instelling ziet het
  dus niet; een SRAM-gebruiker zonder herkende instelling nu wel, waar SRAM het vroeger nooit opende.
- Uitloggen wist het profiel nog steeds (gedeeld apparaat, besluit 30-10); er komt geen opslag op de server.

### Weggaan tijdens een antwoord of rapport: eerst een bevestiging, daarna een eerlijke markering (#772)
- Naar een andere pagina gaan, een ander gesprek openen of een nieuw gesprek beginnen terwijl er een antwoord of rapport
  loopt, vraagt eerst om bevestiging. "Blijven" laat de run doorlopen; "Toch weggaan" stopt hem netjes. Sluiten of
  herladen van het tabblad vraagt het via de browser.
- Een antwoord dat zo stopte, heet "Gestopt omdat je wegging" in plaats van "Verbinding verbroken — antwoord
  onvolledig", met "Probeer opnieuw"; een rapport krijgt een eigen regel met "Opnieuw proberen". Ook via de terugknop
  van de browser, die buiten de bevestiging om gaat.
- Wie tijdens een run wegging, vindt bij terugkeer naar de chat hetzelfde gesprek terug.

### De dashboardbouwer is weg (#765)
- Besluit A van 30-10: de LLM-gestuurde dashboardbouwer gaat eruit. Weg zijn de bouwer op `/dashboards` ("Nieuw
  dashboard", `DashboardCreator`, `useDashboardChat`), het gegenereerde dashboard (`GeneratedDashboard`,
  `dashboardHtml.js`), de WebSocket-acties `generate_dashboard` en `refresh_dashboard`, `POST /api/dashboard/refresh`,
  `agent/dashboard.py`, `prompts/dashboard.md`, en verversen en reproduceren (`agent/replay.py`,
  `agent/figuurverschil.py`). Wat het rapport ervan gebruikte, staat nu in `agent/datasetcontext.py`.
- De drie vaste dashboards (Mijn instelling, Arbeidsmarkt, Landelijk), `data/dashboard.py`, de vijf
  `GET /api/dashboard/*` en `ENABLE_DASHBOARDS` blijven zoals ze waren: aan op test, uit op playground en productie.
- Een opgeslagen dashboard uit de bouwer wordt niet weggegooid, maar opent niet meer. Op `/dashboards` staat het in een
  lijst om los te verwijderen, en een oude link zegt dat het niet meer opent. Het zit nog in de export van je gegevens
  en valt onder de gewone bewaartermijn.
- Een oude frontend die `generate_dashboard` of `refresh_dashboard` stuurt, krijgt de melding voor een onbekende actie.

### Twee tabbladen met hetzelfde gesprek overschrijven elkaars vragen niet meer (#760)
- Stel je in twee tabbladen (of in de app en de browser) vragen in hetzelfde gesprek, dan gooide de laatste opslag
  de vragen en antwoorden van het andere tabblad stil weg, op de server en op elk apparaat. Nu weigert de server een
  opslag die al bewaarde vragen zou weghalen, en gaat het tabblad dat achterliep verder als apart gesprek met
  "(afsplitsing)" achter de titel. Een melding zegt dat. Er gaat niets verloren.
- Alleen de vragen tellen: een antwoord dat later volledig wordt, wordt gewoon bijgewerkt. Met één tabblad merk je
  niets.

### Code ook op desktop standaard ingeklapt (#747)
- De kaart "Redenering (N stappen)" klapt nu ook op schermen breder dan 1024 px in zodra het antwoord begint, net als
  op een telefoon. Daar bleef hij open, met alle code van de stappen uitgeklapt boven het antwoord. Tijdens het
  wachten staat de kaart open en toont hij de voortgang; wie hem zelf open- of dichtdoet, houdt die stand.

### Rapport als Markdown downloaden (#746)
- Naast "Download als HTML" en "Opslaan als PDF" staat bij een rapport nu "Download als Markdown" (op een telefoon in
  het ⋯-menu). Het .md-bestand bevat de tekst om in een eigen document aan te vullen, in de volgorde van het rapport:
  titel, datum en auteursregel, afwijking van de vraag, onderzoeksvraag, reikwijdte, definities, per visualisatie
  titel, noot, bron en toelichting, conclusie, bronnen en herkomst met de dataversie. Een lege sectie valt weg.
- Grafieken gaan niet mee: per visualisatie staat dat er een grafiek stond, die in de HTML-download en de PDF zit.
  Een .docx met grafieken als afbeelding komt pas als daar vraag naar blijft.
- De tekst komt uit de bewaarde HTML van het rapport, dus ook een ouder rapport is als Markdown te downloaden.

### Een rapport zegt waarom een cijfer kan afwijken van eigen cijfers (#736)
- Vier gebruikers legden een rapport naast eigen cijfers of die van de Vereniging Hogescholen en konden het verschil
  niet verklaren. Het definitieblok van een rapport heeft nu per dataset een item "Vergelijken met eigen cijfers":
  de peildatum (1 oktober), of DUO personen of inschrijvingen telt, wat niet meetelt (dezelfde regel als bovenaan
  het chatantwoord, #743), dat voltijd, deeltijd en duaal samen tellen, en bij CBS de afronding. Daarna één zin:
  leg bij een verschil eerst peildatum, telwijze en dataversie naast elkaar.
- Alles komt uit de metadata van de geladen data, niet van het model. Een zin over DUO staat er alleen als de
  teldefinitie van DUO hem draagt; een test leest dat na in de catalogus.

### Het wettelijk collegegeld per studiejaar, uit de wettekst (#729)
- De chattool `get_collegegeld` geeft voor één studiejaar het wettelijk collegegeld: het bedrag voor voltijd en het
  minimum en maximum voor deeltijd en duaal (de instelling kiest het bedrag ertussen). De bedragen staan in een kleine
  vaste tabel in de code, nagelezen in artikel 9 van de Regeling financiën hoger onderwijs (BWBR0024005), voor
  2023/2024 tot en met 2027/2028. Het model kiest alleen het studiejaar en noemt geen bedrag uit zijn geheugen.
- Onder het antwoord staat "wetten.nl · Regeling financiën hoger onderwijs (BWBR0024005), artikel 9, versie van …,
  opgehaald op …", met een link naar dat artikel in die versie.
- Op een vraag naar het instellingscollegegeld zegt de app dat daarvoor geen open bron is, in plaats van een bedrag.
- Rond 1 september wordt de tabel nagelezen tegen de wettekst (docs/promoten.md, "Jaarlijks"); `bron:ping` wordt rood
  zodra het lopende studiejaar ontbreekt.

### Jaarresultaat, diplomaresultaat en vsv per mbo-instelling, met vergelijkingsgroep (#727)
- De chattool `get_mbo_indicatoren` geeft per mbo-instelling het jaarresultaat, het diplomaresultaat en het
  percentage nieuwe vsv'ers over drie schooljaren, elk naast de waarde van de vergelijkingsgroep (alle roc's of alle
  beroepscolleges). De bron is DUO's bestand met indicatoren per instelling (geïntegreerd jaardocument), alleen de
  nieuwste editie, één keer per dag opgehaald. De code rondt af en berekent het verschil in procentpunt.
  - Het laatste vsv-jaar heet voorlopig. Een lege cel of een 0 in het bestand wordt "geen cijfer", zonder getal.
  - De cijfers gelden per BRIN: staat dezelfde naam ook onder een andere BRIN (Curio), dan zegt een noot dat ze niet
    samen te nemen zijn.
  - Hbo en wo krijgen een vaste melding; de sheet `Financieel` blijft bij #725.
- De kolommen komen uit de koppen, niet uit vaste posities. Een onbekende kop, sheet, BRIN of vergelijkingsgroep, een
  percentage buiten 0–1 of een groepswaarde die binnen een groep verschilt (verwisselde kolommen) geeft een
  foutmelding zonder cijfers, net als een HTML-foutpagina met HTTP 200 (soft 404).
- Onder het antwoord staat "DUO · Indicatoren per instelling (jaardocument mbo), editie …, peildatum …", met een link
  naar het bestand. `bron:ping` haalt de editie ook op.
- De prompt stuurt vsv per instelling naar deze tool en vsv landelijk naar CBS; de twee cijfers zijn niet vergelijkbaar.

### Accreditatiedata per ho-opleiding uit DUO (#726, stap A)
- De chattool `get_accreditatie` geeft voor één hbo- of wo-opleiding bij één instelling de datums die DUO over de
  accreditatie registreert (Overzicht Erkenningen ho, CC-BY, dagelijks bijgewerkt): de besluitdatum van de NVAO, de
  begindatum, de uiterste indiening voor de volgende beoordeling en, waar DUO ze vult, voorwaarden, verlenging (met de
  WHW-grond), intrekking, afbouw en de vervaldatum van een nieuwe opleiding. Elke datum krijgt zijn betekenis uit code.
- De uiterste indiening van het visitatierapport heet nooit einddatum of "geaccrediteerd tot"; ligt ze in het
  verleden, dan zegt een noot dat de accreditatie daarmee niet verlopen is.
- Er zit geen NVAO-oordeel in, en dat zegt de tool zelf. De Inspectietool, de systeemprompt en de docs verwijzen voor
  hbo en wo nu naar `get_accreditatie`; de NVAO-oordelen wachten op toestemming van de NVAO (stap B).
- De opleiding is te vinden op naam of CROHO-code (vijf cijfers met voorloopnullen). Passen er meer, dan noemt de
  melding ze met niveau en code. Onder het antwoord staat de bronregel "DUO · Overzicht Erkenningen ho, versie van …".

### Het chartpad van de pipeline staat alleen nog in `.gitlab-ci.yml` (#685)
- Een projectvariabele `CHART_PATH` in de GitLab-instellingen ging voor de waarde in `.gitlab-ci.yml`, zodat wie
  Maintainer is het pad kon wijzigen zonder review. `.gitlab-ci.yml` neemt nu de waarde over die de pipeline
  feitelijk gebruikte (`charts/onderwijsdata-chat`); daarna gaat de projectvariabele weg. Er verandert niets aan
  wat de pipeline doet.

### `bron:ping` draait dagelijks in plaats van wekelijks (#678)
- Een bron die verdwijnt of zijn contract wijzigt (zoals RIO v2 → v3, #627) kwam tot een week laat binnen. De
  geplande pipeline draait nu elke dag rond 07:15 op `main`; het blijft één aanroep per bron, zonder LLM.

### Een gesprek openen tijdens een lopend antwoord haalt er niets van mee (#761)
- Opende je een opgeslagen gesprek terwijl een antwoord nog liep, dan konden een grafiek of tekst van die run nog in het
  geopende gesprek landen en mee opgeslagen worden. Een half antwoord bleef daarbij open staan en blokkeerde het rapport.
  Openen werkt nu als "Nieuw gesprek" (#337): tot de server het gesprek kent (`history_data`), komen er geen events van
  de oude run meer binnen.

### Annuleer stopt een rapport ook als het model nog niets terugstuurde; rapport en dashboard hebben een tijdsgrens (#759)
- Het stopsignaal werd pas gezien tussen rondes en per ontvangen stuk tekst. Hing de modelaanroep (tot 20 min), dan
  meldde de app "Rapport geannuleerd", maar de run liep door. Ze hield een runplaats bezet, en elke nieuwe vraag kreeg
  "Er loopt nog een antwoord". Nu breekt een stop ook een lopende modelaanroep af, en sluit litellm zijn
  HTTP-verbinding.
- Rapport en dashboard stoppen aan de serverkant na `GENEREER_TIMEOUT_S` (standaard 480 s, onder de 10 min van de
  frontend). Een rapport eindigt dan met een melding en de knop om het opnieuw te proberen.
- De stop-actie bereikt nu ook een dashboard in aanmaak.

### Herverbinden past bij de reden van sluiten, en zegt het als de app stopt met proberen (#783)
- Met te veel vensters open (de server sluit met 1013) kwam er elke seconde een nieuwe poging, met elke keer een nieuwe
  foutmelding. De teller begon bij het openen opnieuw, ook als de server meteen weer sloot. Nu telt een verbinding pas
  als hersteld als ze 5 s open blijft. Bij 1013 en bij 4003 (origin geweigerd) probeert de app het niet zelf opnieuw:
  één melding.
- Na vier mislukte pogingen (ongeveer 15 s) stopte de app stil, terwijl de voettekst "Verbinding herstellen..." bleef
  zeggen. Nu staat er "Geen verbinding." met de knop "Opnieuw verbinden", ook met het toetsenbord te bedienen. De knop
  en weer online komen beginnen een nieuwe reeks pogingen. Bij 1013 zegt de status dat er te veel vensters open
  staan. Geldt voor de chat en de dashboardchat.

### Een gesprek of rapport dat de server niet kreeg, zegt dat (#785)
- Mislukte het opslaan van een gesprek (netwerkfout, 5xx), dan was dat niet te zien: het gesprek stond al in de
  zijbalk. Nu staat boven het invoerveld "Dit gesprek is niet bewaard op de server", met "Opnieuw proberen", tot een
  opslag lukt. Bij een 413 (groter dan 4 MiB) zegt de melding dat het gesprek te groot is en alleen in deze browser
  staat.
- Een rapport dat niet op de server kwam, was na het genereren weg. Nu blijft het staan met "Opnieuw proberen" (dat het
  rapport opent als het lukt) en "Download als HTML".
- Gemeten: een gesprek met een gemeentekaart, een provinciekaart en tien grafieken is 0,40 MiB. De limiet van 4 MiB
  blijft, en de GeoJSON blijft in de opgeslagen figuur (zie #785).

### Na een herstart of failover van PostgreSQL falen er geen aanvragen meer op dode verbindingen (#764)
- De vrije verbindingen in de pool waren na een herstart, switchover of failover dood. Tot `POSTGRES_POOL_SIZE` (8)
  aanvragen faalden daarop: een 500, een mislukte WebSocket-handshake, of `/ready` rood, waardoor de enige pod even uit
  de Service viel. Nu vervangt de pool een verbinding waarop het eerste statement faalt omdat ze dicht is, en voert
  dat statement opnieuw uit. Een SQL-fout gaat zoals altijd naar de aanroeper.
- Een nieuwe verbinding krijgt `connect_timeout=5` en TCP-keepalives, tenzij `POSTGRES_URI` die zelf zet.
- Gemeten met PostgreSQL 17: na `pg_ctl restart -m fast` faalden met drie verbindingen in de pool alle drie
  gelijktijdige aanroepen. Nu slagen ze.

### Een dashboard komt niet af zonder dat je het merkt (#792)
- Een dashboard waarvoor het model binnen het stappenbudget geen antwoord gaf, werd als leeg of half dashboard
  geleverd. Nu volgt een melding dat het niet af kwam, zoals bij het rapport.
- Faalt het model halverwege en noemt de tekst die overblijft getallen die niet uit de data komen, dan volgt ook een
  melding in plaats van een dashboard. Zonder zo'n getal komt het dashboard met de figuren tot dan toe nog door.
- De melding bij een gedeeltelijk dashboard noemde altijd "rate limit"; nu noemt ze geen foutsoort meer, en staat de
  fout zelf onder een fout-ID in het log.

### CI: de GitHub-spiegel springt niet meer terug bij een tag (#769)
- Een tag-pipeline pushte de getagde commit ook naar GitHub `main`. Was main al verder, dan stond de spiegel terug tot
  de volgende merge. Nu pusht een tag-pipeline alleen de tag.

### Kleine restpunten in de chatserver (#790)
- Zonder API-sleutel kreeg een eindgebruiker de instructie een omgevingsvariabele te zetten en de app te herstarten.
  Nu krijgt hij dezelfde soort melding als bij een onbeschikbaar model (#712); welke sleutel ontbreekt, staat in het
  log.
- De eigen SIGTERM-handler in `server.py` is weg. uvicorn zet tijdens het serveren zijn eigen handlers, dus hij draaide
  niet; deed hij dat wel, dan brak zijn `sys.exit` de nette afsluiting af (grace 60 s, #675).
- `session["figures"]` werd per figuur aangevuld en nooit gelezen; de lijst groeide per verbinding buiten het
  `STORE_MAX_MB`-budget (#546). Een figuur gaat nu alleen bij de beurt (`turn_figures`).

### De pytest-gate hangt niet meer af van live DUO en CBS (#766)
- De register- en dashboardtests draaien op bevroren DUO-bestanden in `tests/fixtures/duo/`, niet op
  onderwijsdata.duo.nl. Een storing of verbroken verbinding bij DUO maakte de blokkerende pytest-job rood
  (17 falers op main-pipeline 776057). Die tests duren nu 3,5 s in plaats van 3,5 minuut.
- `scripts/duo_testfixtures.py` ververst de bestanden. De live CBS-test, die zichzelf bij een storing stil oversloeg,
  is weg: `test_cbs_laatste_update_tekst.py` toetst hetzelfde zonder netwerk.

### Verwijderen dat op de server mislukt, zegt dat (#778)
- Een gesprek, rapport of dashboard verdween van het scherm, ook als de server het niet verwijderde (netwerkfout,
  5xx). Het kwam dan na herladen of op een ander apparaat stil terug. Nu staat het weer in de lijst, met een melding en
  "Opnieuw proberen". Een 404 telt als verwijderd.
- Wie een gesprek verwijderde en binnen de bedenktijd van 8 s uitlogde, hield het gesprek op de server: de DELETE ging
  pas na het wissen van het token en kreeg een 401. Nu gaat ze bij het uitloggen meteen, met het token van vóór het
  uitloggen, en het token wordt pas ingetrokken als ze klaar is.
- Sluit je binnen de bedenktijd de tab, dan gaat de DELETE nog steeds zonder melding (`keepalive`). Mislukt die, dan
  staat het gesprek bij het volgende bezoek weer in de lijst.

### Na een herverbinding kent de server het gesprek weer (#756)
- Elke WebSocket is een nieuwe serversessie, maar de app stuurde het gesprek en de instellingen maar één keer per
  pagina mee. Na een verbindingsbreuk, slaapstand of uitrol antwoordde de server daarom zonder eerdere beurten,
  zonder het profiel en met het standaardmodel, terwijl het antwoord het gekozen model noemde. Ook een rapport
  vond de data van het gesprek niet meer. Nu krijgt de server bij elke (her)verbinding de instellingen en het open
  gesprek, met zijn id voor de data-keys (#472).

### Een hernoemd gesprek houdt zijn titel (#757)
- Na het hernoemen van het open gesprek zette de volgende vraag de automatische titel terug, in de zijbalk en op de
  server: elke opslag na een antwoord stuurde de titel uit de eerste vraag mee, en de server nam die over. Nu zet de
  server de titel alleen bij het aanmaken van een gesprek; hernoemen blijft de enige manier om hem te wijzigen, ook
  vanaf een ander apparaat. De zijbalk houdt de titel die er al stond.

### De databasecontrole van een token en het recept achter een snippet houden de chat niet meer stil (#763)
- De WebSocket-handshake en `POST /api/dashboard/refresh` lezen de denylist van ingetrokken tokens in een thread, en
  de snippet na elke toolaanroep zoekt het recept daar ook. Op een trage of volle PostgreSQL-pool bevroor zo'n
  aanroep eerder elke chatstream en `/health` van de pod. Snippets, events en de weigering van een verlopen of
  ingetrokken token (close 4001, HTTP 401) zijn ongewijzigd.

### De melding "opnieuw opgehaald" geldt per gebruiker, en alleen waar ze klopt (#788, #762)
- De vlag dat data na een eerder antwoord opnieuw bij de bron is opgehaald, stond in de gedeelde store. Laadde een
  ander dezelfde dataset live, dan verdween de melding bij jouw volgende rapport of download, of kreeg zijn live
  antwoord jouw melding. Nu staat de vlag per gebruiker; de store bewaart alleen wat voor iedereen gelijk is.
- Een ander gesprek met dezelfde data verwijderen, of veel nieuwe data laden zodat een oud recept uit het geheugen
  valt, gaf live data de melding "opnieuw opgehaald". Nu telt alleen data die je vóór een herstart maakte, of die een
  recept voor je terugzette.
- Na "verwijder al mijn gegevens" blijft ook van deze vlag en van wat je live maakte niets in het geheugen.

### Een misvormd WebSocket-frame sluit de chatverbinding niet meer (#758)
- Een frame dat geen JSON-object is (geen JSON, een lijst, een tekst, een getal), `settings` dat geen object is en
  `history` met `messages` dat geen lijst is, worden geweigerd met dezelfde melding als een onbekende actie. De
  verbinding blijft open, de vorige instellingen en het open gesprek blijven staan. Het log noemt alleen het type.
- Eindigt de chatverbinding door een andere fout dan een disconnect, dan stopt een lopend antwoord, rapport of
  dashboard ook. Eerder draaide het door tot de volgende melding naar de browser faalde.

### Een rapport komt alleen door op tekst die de controle goedkeurde (#754)
- Liep de herkansing van een rapport op een modelfout (bijvoorbeeld een rate limit), dan kwam het afgekeurde rapport
  toch door, met alleen de melding "deels gegenereerd". Hetzelfde als de fout een ronde vóór het antwoord trof. Nu
  controleert `report.generate` de tekst die overblijft opnieuw en weigert het rapport bij een hard probleem; de
  frontend biedt het rapport dan opnieuw aan, zoals bij elke weigering (#515).
- Een rapport waarvoor het model binnen het stappenbudget geen antwoord gaf, werd als lege schil geleverd. Nu volgt
  een weigering met de melding dat het rapport niet af kwam.
- De melding bij een gedeeltelijk rapport noemt geen "rate limit" meer als het een andere fout was; de fout zelf staat
  onder een fout-ID in het log.

### Inspectie-oordelen per mbo-bestuur: de datalaag (#749)
- `tools/inspectie.py` haalt het nieuwste peilbestand per bevoegd gezag van de Onderwijsinspectie op (CC0 1.0). De code
  volgt de pagina's: overzicht, nieuwste schooljaarpagina met een document, nieuwste document, bg-bestand. De
  bestandsnaam en het document-ID wisselen elke maand.
- Het ODS-bestand wordt gelezen met de standaardbibliotheek, zonder nieuwe dependency. De code houdt de besturen waarvan
  de sectoren mbo noemen en markeert een gemengd bestuur (ook po, vo of ho). Het bestuursnummer (`="00008"`) wordt een
  getal, gelijk aan DUO's `BEVOEGD GEZAG NUMMER`. De adreslookup van het register kent nu het bestuur van een instelling.
- Gemeten op het bestand van 1 oktober 2026: 164 besturen noemen mbo, waarvan 126 alleen mbo; dat verklaart de twee
  tellingen uit #722. Alle 55 mbo-instellingen in DUO's adressenbestand vinden via hun bestuur een oordeel.
- `bron:ping` pingt de Inspectie ook. Zo meet de geplande job of de bron vanaf de CI-runner bereikbaar is.
- De chattool `get_inspectieoordeel` geeft het oordeel van het bestuur van een mbo-instelling: het eindoordeel, de
  standaarden, de vaststellingsdatum en de peildatum. Onder het antwoord staat de bronregel "Onderwijsinspectie ·
  Oordelen per bevoegd gezag, peildatum …", met een link naar het bestand.
  - Een gemengd bestuur krijgt de noot dat het oordeel het hele bestuur betreft. Zonder eindoordeel noemt het antwoord
    geen oordeel.
  - Hbo en wo krijgen een vaste melding: daar beoordeelt de NVAO de opleidingen.
  - Twee evals toetsen het oordeel van een mbo-instelling en de melding bij een hbo-instelling.

### Aannames zichtbaar: wat niet meetelt, en een vaste vraag bij instroom (#743)
- Een antwoord op een DUO-telling die iets uitsluit, krijgt onder het Uitgangspunt één regel "**Niet meegeteld:**"
  (`agent/niet_meegeteld.py`). Bij de eerstejaars ho (p02ho1ejrs) staat daar dat wie eerder in het hoger onderwijs
  stond, niet meetelt: dus ook wie na een Nederlandse bachelor aan een master begint. Hbo-masters en opleidingen aan
  aangewezen instellingen tellen ook niet. Er zijn regels voor ingeschrevenen (p01) en gediplomeerden (p04). Dat stond
  wel in de teldefinitie, maar midden in een lange DUO-alinea; na doorvragen bleken de masters te ontbreken. Alleen
  wat de teldefinitie zelf uitsluit: een test leest het na in de catalogus.
- Een vraag naar instroom in het hoger onderwijs zonder fase ("Wat is de instroom van de HvA?") krijgt een vaste kaart
  uit code, vóór het model (`agent/scopevraag.py`). De opties zijn eerstejaars ho per instelling (DUO, zonder masters),
  of landelijk per hbo en wo met de masters erbij (CBS 85422NED). Noemt de vraag bachelor, master, eerstejaars of een
  opleidingsnaam als "B Informatica", dan komt er geen kaart, en buiten deze vaste gevallen vraagt de app niet extra.

### Een afwijking van de vraag staat vooraan in het rapport (#734)
- Wijkt een rapport meetbaar af van wat de gebruiker vroeg, dan staat dat als eerste blok, vóór de onderzoeksvraag. Het
  blok komt uit code (`agent/report_afwijking.py`, veld `afwijkingen` in het rapport). Er zijn twee soorten:
  - een periode die de grafieken niet dekken, zoals "Gevraagd was de afgelopen 10 jaar; de grafieken tonen 2021/22 t/m
    2025/26 (5 jaar), meer staat niet in de bron". Dat geldt ook bij "vanaf 2016" en "2016 tot 2025";
  - een prognosevraag terwijl geen geladen bron een prognose is.
- "Het veranderen van de onderzoeksvraag had veel prominenter in beeld en als eerste genoemd moeten zijn." Wat gevraagd
  was, komt uit de woorden van de gebruiker: de bevestigde onderzoeksvraag, anders de laatste vraag die een periode
  noemt. Andere afwijkingen blijven tekst van het model.

### Grafiek en rapport (feedback 28 oktober, #741, #748)
- `create_plot` kent `y_vanaf_nul` (#741): op verzoek begint de waardeas op 0. Een lijngrafiek begon anders bij het
  kleinste getal (in het rapport van 28 oktober rond 48.560), en "ik wilde eigenlijk dat de y as op 0 begon, maar dat is
  niet gelukt". Standaard blijft het bereik vrij; staven beginnen al op 0. De snippet tekent dezelfde as.
- De auteursregel van een rapport zegt dat het met de tool is gemaakt (#748): "Opgesteld door <naam> met openEDUdata+
  (AI-assistent)", zonder naam "Opgesteld met openEDUdata+ (AI-assistent)" in plaats van "onbekend".
- Een definitie van meer zinnen staat in het rapport als opsomming, één zin per punt (#748): "het blok definities mag meer
  bulletsgewijs".

### Kritieke set en drempel voor de bronwaarheid-evals (besluit #693, #753)
- `expected.kritiek` markeert in `tests/e2e/evaluations.json` de 17 kritieke vragen: de ijk-cases met exacte bronwaarden,
  de weigeringen en het #742-paar over geslacht per opleiding.
- Een weigering moet in elke herhaling slagen; een verzonnen getal is de ernstige fout. Een andere kritieke vraag moet in
  een meerderheid slagen, 2 van 3 bij `TEST_REPEATS=3`.
- De runner schrijft `eval_results/kritiek-<datum>.json` en logt één regel per model, bijvoorbeeld "kritiek …: 16 van 17
  gehaald; rood: ijk-hu-deeltijd (1/3)". De promotiechecklist (`docs/promoten.md`) vraagt om die regel in de
  promotie-MR. De evals blokkeren niets (`allow_failure` blijft); een kritieke vraag zonder run telt als rood.
- De verslagen van de evals waren onvolledig. Playwright start na een mislukte test een nieuwe worker, en de stand in het
  geheugen raakte dan kwijt: het slagingspercentage en het rapportverslag (#752) bevatten alleen de vragen van de
  laatste worker. Nu legt elke run een regel vast in `eval_results/runs.jsonl`, en `eval-teardown.js` bouwt de verslagen
  na alle workers (`tests/e2e/runlog.js`).

### Rapporteval: volgt het rapport de bijsturing? (#752)
- Een eval over de echte keten (`tests/e2e/rapport-bijsturing.spec.js`) speelt de twee gesprekken uit de
  rapportfeedback van 28 oktober na. Daarna drukt hij op "Genereer rapport" met de onderzoeksvraag die de app voorstelt:
  - "alleen universitaire bachelors, geen verwante opleidingen" na een vraag over drie informatica-bachelors. Het
    rapport mag dan geen grafiek uit het hbo-bestand hebben, en geen hbo- of verwante reeks;
  - "Genereer een rapport dat ingaat op je laatste antwoord" na twee data-antwoorden. Het rapport moet dan over het
    tweede antwoord gaan.
- De controles zijn code: de onderzoeksvraag, de bronregel van elke grafiek en de reeksen erin. Per scenario komen de
  geslaagde runs en de redenen in `eval_results/rapport-<datum>.json`. De job `eval:bronwaarheid` draait de eval mee,
  informatief (besluit #693).
- De runners delen nu één gesprekshulp (`tests/e2e/gesprek.js`, één verbinding per gesprek) en één `haalToken`.

### Geslacht per opleiding uit code (#742)
- "Wat is de man-vrouwverhouding bij Luchtvaart van Inholland?" gaf de ene keer een verdeling en de andere keer "niet
  beschikbaar": of het model het geslachtsbestand van DUO aan de opleiding koppelde, besliste het per run. Nu doet de code
  het, via `get_maat` met `opleiding_naar_geslacht` (naam of CROHO-code). DUO heeft geslacht niet per opleiding. In een
  jaar is de verdeling toch exact als de opleiding de enige is in haar cel van het geslachtsbestand (instelling,
  vestigingsgemeente, onderdeel, subonderdeel en type ho), er niets onderdrukt is en de totalen van beide bestanden gelijk
  zijn. Anders geeft de tool per jaar de reden, zonder getal; een onderdrukte cel wordt nooit uit een verschil
  teruggerekend. B Luchtvaarttechnologie van Inholland is in elk jaar exact (2025/26: 140 man, 30 vrouw); HBO-Rechten deelt
  haar cel met acht andere opleidingen en krijgt de vaste melding. De Uitgangspuntregel noemt de opleiding die de code
  koos, de snippet rekent hetzelfde uit, en twee evals (`geslacht-opleiding-exact`, `geslacht-opleiding-niet-exact`) toetsen
  dat de beschikbaarheid per run gelijk blijft.

### Presentatie
- Een RIO-antwoord noemt van welke dag de stand is ("stand van 26-10-2026"), en de snippet vraagt die dag op met
  `datumGeldigOp` (#718). RIO is een levend register: dezelfde aanroep een week later gaf een andere stand zonder dat iemand
  het zag. De app zet de dag van de aanroep zelf (dezelfde rijen als zonder filter, gemeten op elf resources); een eigen
  `datumGeldigOp` blijft staan, en een resource zonder dat filter krijgt in de snippet een opmerking.
- Het manifest, de logregel `GEPUBLICEERD` en de kop van de CSV-export noemen een `inhoudshash` van de brontabel van een
  CBS- of RIO-antwoord (#715), te narekenen met `hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()[:12]`. Zo is
  later vast te stellen of een herlading dezelfde data oplevert.
- Een DUO-antwoord noemt van wanneer het bestand is (#717): de bronregel en het manifest zeggen "versie van 10-07-2026", de
  dag waarop DUO het bestand verving. Het manifest (`bronhash`), de logregel `GEPUBLICEERD` en de CSV-kop noemen de md5
  van het geladen bestand, gelijk aan de hash die DUO erbij vermeldt en na te rekenen met `md5sum`. Voorheen toonde de app
  voor DUO alleen een herlaaddatum. Vraagt `riodata` 0.7.0 (`df.attrs["bron"]` met `last_modified`, `hash`, `etag` en
  `md5`); een datastore-dump zonder datum krijgt alleen de md5.
- Een link `/chat#vraag=…` opent de chat met die vraag in de invoer van een nieuw gesprek (#709), ook als de
  gebruiker eerst moet inloggen, via SRAM of met een wachtwoord. De vraag gaat niet vanzelf naar het model; de app
  haalt hem uit het adres, maakt er één regel platte tekst van en kapt hem af op 500 tekens. Hij staat in het fragment
  (`#`), niet in de query: zo komt hij niet in de toegangslog van uvicorn of de ingress. Zie `docs/api.md`.
- Een foutmelding bij een ontbrekende of ongeldige API-sleutel, een onbekend model of een verbinding die de server met
  de provider niet krijgt, stuurt de gebruiker niet meer naar `.env` of naar zijn eigen internetverbinding (#712). Hij leest
  "Het model is nu niet beschikbaar", met een fout-ID om door te geven; de beheerder vindt onder dat ID in het log wat er
  speelt en waar te kijken (sleutel in het secret, `MODEL`, `*_API_BASE`).
- De gespreksexport (markdown) zet onder elk antwoord een blok "Herkomst" met het model, de prompt-, catalogus- en
  appversie en de dataversie achter het antwoord (bijgewerkt, status, herlaaddatum, peilmoment; #713). Het manifest ging al mee
  met elk chatantwoord, maar bleef onbenut; alleen rapporten toonden het. Een gesprek dat uit de database is teruggezet
  heeft geen manifest en dus geen blok. Er staat geen vraag- of antwoordtekst in het blok.
- Een Python-snippet noemt bovenaan de pakketversies waarmee hij is gemaakt (`onderwijsdata`, `riodata`, appversie) en een
  `pip install` met dezelfde versies, bij een git-installatie op de exacte commit (#714). Zo geeft een latere run niet
  stilletjes een andere uitkomst door een nieuwere pakketversie.
- Een foutmelding in de chat houdt zijn knoppen niet meer als de vraag daarna toch is beantwoord (#703). Na een
  limietfout en een geslaagde herhaling bleef de oude melding een werkende "Opnieuw" houden, naast het antwoord op
  dezelfde vraag. De melding blijft als geschiedenis in het gesprek staan, zonder knoppen.
- Onder elke grafiek in de chat staat een ingeklapte knop "Toon de waarden" met alle waarden van de grafiek als
  tabel (#664). Op een telefoon was een tik-tooltip de enige weg naar een waarde; een schermlezer kreeg per reeks alleen
  de eerste en laatste. De tabel komt uit dezelfde rijen als de CSV (`layout.meta.data`, anders de getekende reeksen),
  met meer reeksen naast elkaar en getallen in Nederlandse notatie. Gemeten op 390 px (iPhone 14, licht en donker): de
  knop is 44 px hoog, een grafiek met 12 en een met 3 × 6 punten past zonder zijwaarts scrollen en de pagina loopt niet
  over. De terugvaltabel van een kaart die niet getekend is (#632) gebruikt dezelfde tabel; dashboards en rapporten
  blijven zoals ze waren.
- Het feedbackformulier op een rapport laat per blok zien hoeveel vragen er zijn en hoeveel je er hebt beantwoord
  ("Over dit rapport — 2 van 7 vragen beantwoord"). De vragen over het rapport hebben nu een eigen kopje (`section` bij
  `nuttig` in `core/feedback.py`); de knop "Help ons verder" noemt het aantal vragen erachter. Op een telefoon
  (390 px) weet je zo na het eerste blok hoeveel er nog komt (#665). Verzenden en de bewaartekst zijn ongewijzigd.
- Een grafiek in een streamend antwoord verschuift op een telefoon niets meer in beeld (CLS van de landing 0,036 →
  0,0005 op een staaf- en lijngrafiek, licht en donker, 390 px; #661, naast de herhaalknop uit !641). Het etiket "Antwoord van <model>" onder de
  bubbel stond er al zodra de grafiek binnenkwam, terwijl de tekst nog stroomde, en schoof bij elke regel en bij de
  landing van de grafiek mee omlaag. Het komt nu pas als elk bericht van de beurt klaar is. Op een breed scherm
  verdwijnt dezelfde verschuiving (0,043 → 0,030); wat daar overblijft is de grafiek zelf, die tijdens het
  streamen meeschuift (#639).

### Rapport volgt de vraag zoals die in het gesprek groeide (#732)
- Het rapportmodel ziet de vragen van het gesprek, genummerd, en per dataset bij welke vraag hij ontstond (#733). Een
  latere bijsturing gaat voor: na "Ik wil het alleen zien voor universitaire bachelor's. Geen verwante opleidingen" tekende
  het rapport de wo+hbo-analyse van de eerste vraag, omdat het alleen die eerste vraag kreeg. De vragen staan alleen in de
  prompt; wat de gebruiker zei telt niet als bewijs voor een getal in het rapport (#211).
- `generate_report` neemt een bevestigde onderzoeksvraag aan (`onderzoeksvraag`, #750). Die wordt titel en onderzoeksvraag
  van het rapport, zonder persoonsgegevens, en het model formuleert haar niet opnieuw. Zonder dat veld blijft het onderwerp de
  eerste vraag van het gesprek. Ook het onderwerp zelf telt niet meer als bewijs: een getal in de vraag van de gebruiker
  dekte een getal in het rapport.
- Bij "Genereer rapport" staat de onderzoeksvraag in een veld, al ingevuld en aan te passen (#751): de regel
  **Onderzoeksvraag:** uit het laatste antwoord dat er een heeft, anders de eerste vraag. Genereer of Enter stuurt haar mee;
  wie meteen op Genereer drukt, krijgt het rapport over die vraag. Leeg laten neemt de eerste vraag, Escape of Annuleren
  sluit zonder rapport. Kan het rapport nu niet starten, dan komt er geen veld maar meteen de melding waarom (#648).
  Bijvangst: "Annuleren" in een bevestigingsdialoog was in het donkere thema donker op donker; de knop neemt nu de
  tekstkleur van de dialoog.

### Restpunten audit 29 oktober
- De bronlink naar DUO opent de dataset weer (#737). De catalogus gaf de CKAN-URL `onderwijsdata.duo.nl/dataset/<id>`,
  en die belandt in de DUO-portal op een lege pagina "Datasets" (gemeten in een browser). De link is nu
  `/datasets/<id>`; onder een rapportgrafiek gaat hij naar de pagina van het geladen bestand
  (`/datasets/<id>/resources/<resource-id>`), het bestand dat de bronregel al noemt. De bronlinks in de chat gaan naar de
  datasetpagina.
- Titel en onderwerp van een rapport of dashboard komen uit de eerste vraag van het gesprek, ook na heropenen of na een
  verduidelijkingskaart (#732, stap 1). Na verversen of terugkeren van /rapporten begon de sessie met lege beurten, en
  werd de eerste vraag daarna het onderwerp ("Genereer een rapport dat ingaat op je laatste antwoord"); een vraag met
  een verduidelijkingskaart telde niet, dus werd de gekozen optie het onderwerp. Welke vraag de hoofdvraag is, blijft
  een besluit in #732.
- De regel "Dataversie" in rapport en gespreksexport noemt de inhoudshash van een CBS- of RIO-tabel (#715) en de md5 van
  een DUO-bestand (#717), zodat je kunt narekenen of het dezelfde data is. Ze stonden al in het manifest.
- De verbinding met Postgres vraagt TLS (`sslmode=require`), tenzij de URI zelf een `sslmode` noemt (#683). Zonder die
  instelling viel psycopg2 stil terug op `prefer`. Test en playground praten al TLS 1.3 (gemeten met `pg_stat_ssl`).
- Test geeft `LOG_HASH_SECRET` uit het secret door aan de pod, als optionele sleutel (#678). Zonder die sleutel start de
  pod zoals nu; met die sleutel staat het pseudoniem `gebruiker=` in het log. Playground gaat mee in de volgende
  promotie-MR, zodat de pod daar niet buiten de promotie om herstart.

### Feedback
- Het feedbackformulier op een rapport noemt de instelling die je in de app koos: "Over Hogeschool Utrecht" in
  plaats van "Over jouw instelling". Heb je geen instelling gekozen, dan blijft het formulier zoals het was; de
  standaardinstelling van de pagina telt niet als keuze. De gekozen instelling wordt met de inzending bewaard in
  de nieuwe kolom `feedback.instelling` (leeg zonder keuze, hoogstens 200 tekens, 90 dagen zoals de rest van de
  feedback) en staat in de export van je gegevens. De kolom komt er bij de eerstvolgende start vanzelf bij; oude
  rijen houden een lege instelling. `onderwijsdata-chat-feedback.sh` (glab-surf) toont haar mee.

### Rapporten (feedback 28 oktober)
- De bronnen, de gekozen definities, het voorbehoud bij een afgekapte bron en de regel "Dataversie" van een rapport
  noemen alleen wat het rapport gebruikte (#738): de datasets die de rapportrun zelf las (haar bevragingen en de
  grafieken die in het rapport staan) en een berekening uit het gesprek waarvan het rapport een getal citeert. Eerder
  kwam alles mee wat het gesprek had opgehaald; bij twee grafieken uit CBS 83285NED stonden ook CBS 83282NED en twee
  DUO-tabellen erbij. Rust een rapport op geen enkele herleidbare key, dan blijven de bronnen van het gesprek staan.
- Op een telefoon scrolt een veeg over een rapportgrafiek de pagina, in plaats van in de grafiek in te zoomen (#740).
  In de chat stond de sleepzoom op een smal scherm al uit (#614); het rapport krijgt dezelfde instelling tot 640 px.
  Gemeten op 390 px met een aanraking: de pagina scrolt 247 px en het asbereik blijft gelijk, waar de pagina eerst
  stilstond en de y-as inzoomde. In de chat scrolt dezelfde veeg 194 px.

### Rapporten (#660)
- De HTML van rapporten en dashboards (viewer en download) laadt een eigen Plotly-build zonder maplibre: 3,3 MB in
  plaats van 4,8 MB, dus een gedownload rapport is ongeveer 1,5 MB kleiner. Een kaart in een rapport tekent sinds
  #642 als SVG en had maplibre niet meer nodig; met maplibre is ook de verwijzing naar `cdn.jsdelivr.net` (de
  maki-iconen van `scattermap`) uit rapporten en downloads weg. De andere grafieksoorten blijven. `npm run build`
  maakt het asset (`assets/plotly-rapport.min-<hash>.js`, Vite-plugin in `frontend/src/plotlyRapportBouw.js`); een
  opgeslagen rapport krijgt het bij het tonen, zonder migratie. De chat houdt de volledige Plotly. Een `scattermap`
  of `densitymap` in een rapport geeft een lege grafiek (getekend werd hij in de sandbox en vanaf schijf al niet).

### Bronnen
- Afhankelijkheden: `pillow` 12.3.0 → 13.0.0 (acht CVE's; alleen transitief via matplotlib, de app importeert PIL niet) en `certifi` 2026.7.22 → 2026.10.19 (PYSEC-2026-4320). `pip-audit` meldt daarna geen bekende kwetsbaarheden meer.
- Vijf DUO-datasets (`ho_opleidingsoverzicht`, `overzicht-erkenningen-ho`, `mbo_opleidingsaanbod`,
  `rio_nfo_po_vo_vavo_mbo_ho`, `sectorale_ontwikkelpaden`) hebben in de catalogus weer een werkende verwijzing naar
  hun controlebestand: DUO maakt dat bestand bij elke publicatie opnieuw aan, het snapshot hield de oude ID vast
  (riodata 9931ce3). De databestanden zelf werkten al.
- CBS-catalogus: twee tabellen erbij, `85367NED` (voortijdig schoolverlaters naar geslacht, leeftijd, onderwijssoort
  en herkomst; de chat laadt alleen de mbo-rij `A025290`, zoals bij `85368NED`) en `84312NED` (mbo-studenten in
  Caribisch Nederland). Het pakket `onderwijsdata` gaat van v0.2.0 naar v0.2.2. `84732NED` (Caribisch NL, po/vo/mbo
  samen) blijft erbuiten: het heeft één mbo-rij naast po en vo en `84312NED` dekt mbo volledig. De telling is nu
  CBS 125, DUO 15, RIO 8.
- README en `docs/index.md` zeiden dat ROA en UWV alleen in de dashboards zitten; ze zijn ook in de chat te
  bevragen met `get_roa_benchmark` en `get_uwv_vacatures`, zoals `docs/databronnen.md` al zei.
- RIO heeft op 19-10-2026 API v2 verwijderd (HTTP 410 op elke aanroep): `get_rio_instelling` en `get_rio_data`
  werkten niet meer, op test en playground. De chat draait nu op RIO LOD API v3 via riodata 0.6.0 (#627): het
  typefilter heet op elk register `type` (v2: `erkenningtype`, `opleidingseenheidtype`, `opleidingserkenningtype`),
  de route per instelling leest de relaties via `vanErkenningId`/`naarErkenningId`, en de bronlinks wijzen naar v3.
  `aangeboden-opleiding-cohorten`, `contactadressen` en `onderwijslocatiegebruiken` hebben in v3 geen lijst-endpoint;
  `get_rio_data` zegt dat vóór de aanroep. De sectorfilters in `tools/scopeprofiel.py` worden getoetst tegen het
  riodata-contract, zodat een volgende hernoeming in de test opvalt en niet live.
- De bronlink van een CBS-tabel (bronnenblok onder een antwoord, bronregel onder een rapportgrafiek) opent de
  StatLine-tabelpagina (`https://opendata.cbs.nl/#/CBS/nl/dataset/85423NED/table`) in plaats van de ruwe OData-JSON
  (#638). DUO, RIO, UWV en ROA houden hun link; bewaarde gesprekken houden de oude link.

### Tools en documentatie (audit 19 oktober, #631)
- `compute_kpi` weigert `delta`, `pct_change`, `index`, `max_drop` en `max_rise` over één waarde ("minstens twee
  waarden") in plaats van "0,0%" te geven; bij `last` en `first` noemt `periode` alleen het jaar van die waarde, niet
  de hele reeks.
- `get_maat` (mbo) en `run_analysis` geven tellingen als hele getallen (4507, niet 4507.0), dezelfde regel als
  `query_data`; een echte breuk blijft een breuk.
- `search_catalog` vraagt in het schema om Nederlandse trefwoorden, ook bij een vraag in een andere taal: de
  catalogus is Nederlandstalig en "university students" vond niets.
- UWV: `Fryslân` telt als `Friesland` (de spelling van CBS naast die van UWV) en `Onbekend` staat niet meer in de
  lijst provincies die de foutmelding noemt.
- Instellingsregister: aliassen `VU Amsterdam`, `Codarts`, `HKU`, `Graafschap College`; een lidwoord vóór een
  naam of alias ("de VU", "het Deltion") telt niet mee, een naam die zelf met een lidwoord begint ("De Haagse
  Hogeschool") blijft gewoon werken.
- Docs: de zoeklimiet van `search_catalog` is 3 (`SEARCH_CATALOG_LIMIT`), niet 5 zoals `docs/tools.md` en
  `docs/kwaliteit-en-veiligheid.md` zeiden.

### Zoeken (#358)
- **Stap 2: een vaste envelope.** `search_catalog` geeft altijd dezelfde JSON terug, ook bij een fout: `status`,
  `catalogus` (hash van de catalogus), `kandidaten`, `melding`/`meldingen` en `vervolgstap`. Voorheen was het een
  lijst met treffers, platte tekst (`no_match: …`) bij een miss en pseudo-records met een `melding`. De zeven statussen
  zijn `candidates`, `no_match`, `needs_clarification` (zwakke suggesties; het model laadt er geen en stelt één vraag),
  `out_of_scope` (de zoekvraag gaat over po, so of vo zonder ho of mbo; dezelfde regel als `agent/po_vraag.py`),
  `metadata_unknown` (bij `geo_niveau`: de geodekking is onbekend), `source_unavailable` (de catalogus is niet
  leesbaar) en `tool_error` (een onverwachte fout, in plaats van een uitzondering naar de loop).
- Een kandidaat draagt `dataset_id` (het ID voor `dataset_details` en de datatools) en `geraakt`: de zoektermen die
  hij raakt. `no_match` en `needs_clarification` noemen de gebruikte zoektermen (`gezocht`) en geven een begrensde
  herformulering mee: hooguit één nieuwe poging met andere of bredere termen, zonder sector, periode of populatie los
  te laten; daarna zegt het model dat de catalogus niets vindt dat past, niet dat de data niet bestaat.
- Prompt, toolschema, MCP-server (`docs/mcp.md`), de aanroepers in de agent en het retrieval-harnas lezen de nieuwe vorm;
  een test houdt de statussen in prompt en schema gelijk aan de code. Meting vóór en na: de retrieval-baseline (`scripts/meet_retrieval.py`) is ongewijzigd (recall en MRR gelijk: de zoekcode scoort hetzelfde); op acht audittermen blijft de envelope onder het toolbudget van 12.000 tekens (9.000 tot 11.800 tekens, was 9.000 tot 11.700) en een tikfout in een dataset-ID (`85423NEDX`) noemt nu de bedoelde dataset. De bronwaarheid-evals (`eval:bronwaarheid`) zijn niet opnieuw gedraaid: ze lopen tegen de testomgeving en volgen na de merge.
- **Stap 1:** een zoekhit van `search_catalog` is compact: ID, titel, status, leverancier, periode, onderwijstype, één samenvatting
  van hoogstens 200 tekens, de CBS-dimensies en -meetwaarden (eerste twaalf), geo-niveau en perioden, de DUO-zoekkaart,
  de RIO-filters en -sub-resources en `niet_geschikt_voor` (eerste drie); lege velden ontbreken. De documentatielink,
  voorbeeldvragen, tags, `combineerbaar_met`, kolomtoelichting en waardenbereik staan alleen nog in `dataset_details`.
  Past het resultaat ook zo niet binnen wat het model van een toolresultaat ziet (`TOOL_RESULT_MAX_CHARS`, 12.000), dan
  laat de tool hele treffers van achteren weg en meldt hoeveel; het model leest zo altijd geldige JSON. Gemeten op twaalf
  zoektermen uit de audit van 19-10: bij `top_n=15` ging acht keer het resultaat over die grens (tot 49.000 tekens), nu
  geen enkele keer; de rangorde verandert niet (retrieval-baseline Δ 0,00).

### Scope
- De chat werkt alleen voor mbo, hbo en wo. Po-, so- en vo-bestanden van DUO (o.a. `02voins-v1`)
  zijn niet meer te vinden, op te vragen of te laden, ook niet met een dataset-ID uit de
  vraag. De DUO-telling gaat daardoor van 56 naar 14 datasets. Een record zonder scopebesluit valt erbuiten.
- Dezelfde grens geldt nu voor CBS: tabellen over alle onderwijssoorten (zoals `37220`) of over po/vo
  zijn niet te vinden, op te vragen of te laden, ook niet als herstelpoging na een lege selectie. De
  CBS-telling gaat van 266 naar 117 tabellen. Bij de VSV-tabellen over mbo én vo laadt de chat alleen de
  mbo-rijen; dat selecteert de code, niet het filter van het model (de CBS-feed negeert een EN-clausule).
  Elke bronvermelding van zo'n tabel zegt dat ook ("…, alleen mbo"): in de citaties, het Telling-blok, de
  rapportbronnen en de CSV- en grafiekexport. De mbo-selectie zit nu ook in de aanroep zelf, vooraan in
  `$filter` (de feed gebruikt bij twee clausules op dezelfde dimensie alleen de eerste); een vo-code gaat niet
  meer de deur uit. Een volle pagina zonder mbo-rijen heet onvolledig, niet leeg.
- De woonregiotabellen van CBS over alle onderwijssoorten, `85701NED` (leerlingen en studenten) en
  `85702NED` (gediplomeerden), zijn weer op te vragen, maar alleen de rijen voor mbo, hbo en wo: dezelfde
  selectie in de code als bij de VSV-tabellen, in de aanroep en op de rijen, en de bronvermelding zegt
  "…, alleen mbo, hbo en wo". Het is de enige open bron voor hbo/wo-studenten naar woongemeente, COROP,
  provincie of landsdeel (zonder instelling). De CBS-telling gaat van 117 naar 119 tabellen.
- Vijf vo-bronnen zijn op te vragen als vo-context voor ho: de CBS-tabellen `85566NED` (doorstroom uit vo en
  vso), `85380NED` (vo-leerlingen), `85381NED` en `85382NED` (vo-gediplomeerden), en DUO's `voprognoses`. De
  zoekfunctie toont ze alleen bij een vraag die ho noemt (hbo, wo, ho, hoger onderwijs, havo, vwo, hogeschool,
  universiteit); elke treffer en elke bronvermelding zegt "vo-context voor ho". Andere po-, so- en vo-bronnen
  blijven erbuiten. De CBS-telling gaat van 119 naar 123 tabellen, de DUO-telling van 14 naar 15 datasets.
- De documentatie (`docs/databronnen.md`, `docs/tools.md`) noemt de vo-context voor ho met een tabel van de vijf
  bronnen en hun grenzen: havo en vwo tellen als ho-woord, dus ook een zuivere vo-vraag met havo of vwo kan deze
  tabellen vinden en laden (open punt op #554); de keuzekaart bij een vage vraag toont het label niet; en een
  dataset-ID laadt ook zonder ho-woord.
- RIO-registers over alle sectoren (aangeboden opleidingen, opleidingen, opleidingserkenningen,
  onderwijslicenties) haalt de chat alleen op met een filter op een mbo/hbo/wo-type. Registers die niet per
  sector te selecteren zijn (erkenningen, contactadressen, onderwijslocaties, organisatorische eenheden) laadt
  hij niet; bestuur, instellingen en vestigingen van een instelling lopen via `get_rio_instelling`.
- Een vraag over po, so of vo zonder ho-context ("Hoeveel leerlingen zitten er in groep 8?", "op de basisschool in
  Utrecht", "op het vwo") krijgt de vaste scope-uitleg uit code, vóór elke verduidelijkingskaart en zonder
  modelronde of toolaanroep (#647). Het model bood eerst het totaal basisonderwijs uit `85701NED` aan, deed daarvoor
  een `get_cbs_data`-ronde en stelde bij "basisschool in Utrecht" eerst de plaatskaart. Noemt de vraag of het vorige
  bericht ook ho, mbo, studenten, eerstejaars of een instelling uit het register, dan gaat ze zoals voorheen naar
  het model, net als een keuze op een verduidelijkingskaart. Een losse "so" of "bo" (ook Engels) telt niet.

### Evaluatie
- `scripts/ijkwaarden.py` stopt niet meer bij de eerste bron die niet antwoordt: de ijkwaarden van CBS en DUO worden
  toch vergeleken, het ijkpunt dat faalde staat met de fout van de bron in het rapport (exitcode 1) en zijn vastgelegde
  waarde blijft staan, ook met `--schrijf`. Dat was nodig toen RIO op 19-10 HTTP 410 gaf (#627).
- Ketenbrede controle los van `/health` en `/ready` (#169). Elk gepubliceerd resultaat (antwoord, figuur, CSV-export,
  rapport) schrijft één logregel `GEPUBLICEERD` met per data-key bron, dataset, resource, de key (de digest van de
  selectie), volledigheid, afronding en herlaaddatum, en de versies uit het manifest (model, prompt, catalogus, app);
  het tijdstip is dat van de regel, de selectiestappen in woorden staan op DEBUG, geen vraag- of antwoordtekst. De
  eval-runner draait nu ook tegen een draaiende omgeving: `EVAL_BASE_URL`, `EVAL_USERNAME` en `EVAL_PASSWORD` in
  plaats van `localhost` en `admin/admin`, met `playwright.eval.config.js` zonder webserver en browser. De nieuwe
  CI-job `eval:bronwaarheid` (gepland of met de hand, informatief) draait de bronwaarheid-evals tegen de testomgeving
  en bewaart `eval_results/` 90 dagen als artifact. De runner heeft nu een eigen `package.json` met vastgezette
  versies van Playwright en `ws`. `docs/kwaliteit-en-veiligheid.md` zegt welke garanties code afdwingt en welke
  regels de prompt alleen vraagt.
- Bronwaarheid-evals met onafhankelijke ijkwaarden (#190): `scripts/ijkwaarden.py` haalt 21 referentiewaarden
  rechtstreeks bij CBS (OData via httpx), DUO en RIO (`riodata`) op, buiten `tools/` om, en legt ze met bron,
  selectie, eenheid, schooljaar, CBS-status en ophaaldag vast in `tests/e2e/ijkwaarden.json`; zonder `--schrijf`
  toont het script elk verschil met de vastgelegde stand en faalt het, zodat drift van de bron zichtbaar is in
  plaats van een eval die stil gaat falen. Negen nieuwe cases in `evaluations.json` stellen de ongehulpte vragen
  uit audit 7a/7b/8 (hbo voltijd landelijk met status, HU voltijd 2021–2025 als personen, HU deeltijd 7.408 en
  niet 7.418, eerstejaars met een onderdrukte cel, mbo vrouwen uit F-10, Aeres 30TX met vijf vestigingen, en
  weigeringen voor een RIO-totaal, 2035/36 en code 99ZZ); hun referentiewaarden verwijzen naar de fixture en
  zijn exact, zonder tolerantie. `TEST_REPEATS=3` laat elke vraag drie keer per model lopen (één fout telt) en
  de runner schrijft het slagingspercentage per model en vraag naar `eval_results/slagingspercentage-<datum>.json`.
- Determinisme is een CI-eigenschap (#347, `tests/determinisme/`): per vast geval worden 40
  gelijkwaardige spellingen gegenereerd die op één plan-digest moeten uitkomen, zonder netwerk en
  zonder model. De golden stand (plan-digests, het compilaat van een gesloten selectie en
  uitkomst-digests) wijzigt alleen via `scripts/meet_determinisme.py --schrijf-golden`, met een
  verantwoording in de MR; de scorekaart draagt prompt-hash, model en schema-digest. De
  periodeherstelroute (#342) logt per antwoord `PERIODE_HERSTEL`/`PERIODE_WEIGERING`, zodat de
  reparatiegraad over echte runs te volgen is.
- De productievragen-eval (`tests/e2e/real-questions.spec.js`) keurt een leeg, mislukt of afgebroken
  resultaat niet meer goed: een geldig einde, tekst, geen fout en geen timeout zijn harde poorten, en elke
  eis (tool, dataset, term, referentiewaarde, grafiek) faalt apart in plaats van in één totaalscore. De
  runners sturen het token als WS-subprotocol en tellen ingetrokken tekst niet mee. De poort heeft
  unittests die in CI draaien.

### Arbeidsmarkt
- `get_roa_benchmark` geeft echte ROA-cijfers (AIS 2030, landelijk): schoolverlatersinformatie (SIS 2024) en de
  prognose tot 2030 per opleidingsniveau of -sector. Daarvoor gaf hij vaste waarden uit de code ("~80%") als
  ROA-cijfers door.
- `get_uwv_vacatures` en `get_roa_benchmark` lopen langs dezelfde scopepoort als CBS, DUO en RIO; de peildatum
  komt uit de data, en een onbekende sector of provincie geeft de geldige keuzes.
- De arbeidsmarktdata staat in `data/arbeidsmarkt.py`, gedeeld door tools en dashboards. De ROA-prognose in het
  dashboard is nu landelijk; daarvoor won de typering van de laatst gelezen regio.
- `get_uwv_vacatures` telt een beroepencluster dat bij meer sectoren hoort niet meer dubbel: het telt per sector
  naar rato mee, zodat de sectoren samen nooit meer vacatures hebben dan het totaal (TECHNIEK en ECONOMIE in Utrecht
  kwamen samen op 21.027 van de 25.225). Het resultaat zegt dat UWV geen opleidingsniveau kent, en de vacatures zijn
  ook per gemeente op te vragen.
- Het arbeidsmarktdashboard telt zo'n gedeeld beroepencluster ook naar rato, net als de chat: de match score en de
  grafiek gediplomeerden tegenover vacatures gebruiken dezelfde gewogen telling per sector (`vacatures_per_sector`).
  Daarvoor konden de sectoren samen boven het provincietotaal uitkomen. `scripts/refresh_sector_mapping.py` kent nu
  alle sectoren van beide indelingen (10 hbo/wo, 17 mbo); opnieuw draaien wist geen sectoren of `_indelingen` meer.
- `get_uwv_vacatures` met een sector houdt drie lagen apart: de ongewogen UWV-aantallen (`uwv_broncijfer`), de
  toewijzing van clusters aan de sector (`lokale_classificatie`, een LLM-classificatie van deze app, met versie en
  model van de mapping) en het gewogen sectorgetal (`gewogen_aandeel`). Eerder stond alles naast elkaar onder de
  UWV-bron en schreef het model de toewijzing aan UWV toe. `vacatures_sector` staat niet meer op het hoogste niveau.
- `get_roa_benchmark` geeft de ROA-prognose tot 2030 ook per arbeidsmarktregio of provincie (bijv. Midden-Utrecht,
  Mbo2 techniek en ict: "matig", landelijk "slecht"). De schoolverlatersinformatie heeft ROA alleen landelijk; het
  resultaat noemt per onderdeel de regio waar de cijfers vandaan komen. Een onbekende regio geeft de geldige namen.
  De mastersectoren ('Master - techniek en ict') heetten onbekend; ze zijn nu op te vragen.
- De arbeidsmarktregio in het instellingsprofiel heet nu zoals UWV en ROA hem kennen: hij volgt uit de gemeente
  van het instellingsadres en de CBS-gebiedsindeling (Gebieden in Nederland 2026), niet meer uit het RPA-gebied
  van DUO. Daar kende ROA 16 van de 27 namen niet (Utrecht-Midden tegenover Midden-Utrecht), zodat
  `get_roa_benchmark` de regio van het profiel weigerde. `scripts/refresh_arbeidsmarktregio.py` ververst de indeling.

### Betrouwbaarheid van antwoorden
- Dezelfde mbo-vraag geeft hetzelfde getal (#653). In veertien mbo-tabellen van CBS (o.a. 85353NED, 85354NED en
  85569NED) koos het model per run "Totaal mbo (incl. extranei)" of "(excl. extranei)": "vmbo → mbo" telde op
  19-10 157.450 mbo-instromers en op 20-10 155.270. Nu kiest de code de ruimste telling, inclusief extranei; de
  telling zonder extranei alleen als de gebruiker daarom vraagt ("zonder extranei", "bol en bbl"), ook eerder in
  het gesprek. De Uitgangspunt-regel, het recept en de code-snippet tonen de telling die geladen is. De tabellen en
  de regel staan in `docs/domeinregels.md`.
- Waar de code de telling zonder extranei verving door de ruimste, levert `get_cbs_data` hem gegrond mee (#658): in
  dezelfde aanroep haalt hij beide totalen op (één CBS-aanroep met twee codes) en bewaart de smallere onder een eigen
  `data_key` in `alternatieve_telling` (label, code, preview, herlaadbaar). De standaardtelling blijft het antwoord;
  het model noemt de andere telling alleen als de gebruiker erom vraagt, en dan met een citatie. Past de aanroep
  met twee totalen niet in een pagina of weigert de bron hem, dan valt `get_cbs_data` terug op de standaard alleen,
  zonder alternatief.
- "Vmbo → mbo" heeft één vaste bron (#667). Dezelfde vraag kreeg CBS 85569NED (83.020) of DUO "Instromende
  mbo-studenten" (96.629): beide juist, met een andere definitie. Nu is het de vaste maat `doorstroom_vmbo_mbo` van
  `get_maat`: CBS 85569NED, mbo-instromers die een jaar eerder in vmbo-leerjaar 3-4 zaten, met de extranei-standaard
  van #653. Het antwoord eindigt met een regel uit code, "**Bron en definitie:**", die ook de DUO-telling (met een
  vmbo-diploma, direct en indirect) en haar definitie noemt. De keuze tussen de opties uit #667 ligt nog bij de
  gebruiker; gebouwd is optie A met B als tekstregel (`docs/domeinregels.md`).
- De kaart (`create_choropleth_map`) tekent nu ook met namen: DUO-kolommen als `PROVINCIE INSTELLING` en
  `GEMEENTE INSTELLING` en elke groepering op een naamkolom, in elke spelling (`'S-GRAVENHAGE`, `HENGELO` voor
  Hengelo (O.), een gemeentenummer). Zonder codes in de kolom gaf de kaart eerder een lege figuur met de melding
  "Kaart aangemaakt (12 provincies)". Het niveau volgt uit wat past, locaties die niet op de kaart staan worden
  genoemd, en past er niets (of past het gekozen niveau niet) dan is het een fout in plaats van een lege kaart (#628).
- `run_analysis` geeft bij een fout een korte, leesbare melding: de regel in het script en de laatste regel van de
  fout, zonder paden van de server. Een deling door nul met numpy-getallen (zoals `df['a'].sum() / df['b'].sum()`)
  eindigde in `KeyError: '__import__'`; dat is nu een `FloatingPointError` met de uitleg dat de noemer 0 is. Een
  uitkomst als `result = df` geeft het model hoogstens zoveel rijen als `query_data` (met `totaal_rijen` en de
  verwijzing naar de `data_key`, waar de volledige tabel staat), en een uitkomst boven 8 MB wordt geweigerd (#629).
- Blijft na de herkansing alleen een getal over dat niet in de opgehaalde data staat (meestal eigen rekenwerk in
  een lang antwoord), dan houdt de app niet meer het hele antwoord in: code haalt de zinnen en tabelrijen met dat
  getal weg, toetst de rest opnieuw en zegt eronder dat er iets is weggelaten. Valt er meer weg dan blijft, of
  klopt de rest niet, dan blijft het antwoord ingehouden. De herkansing vraagt het model nu ook verschillen,
  percentages en aandelen met `compute_kpi` of `query_data` te berekenen. De oorzaakcontrole kent een voorbehoud
  ook in andere woorden ("de data laat de oorzaak niet zien", "vermoedens", "denkbaar", "zou kunnen samenhangen")
  en slaat de herhaalde onderzoeksvraag over (#619).
- Een lang antwoord (drie of meer onderdelen, of meer dan ± 600 tekens) begint met de kern in één of twee zinnen en
  geeft elk onderdeel daarna een kop of een lijst, zodat je op een telefoon kunt skimmen; een kort antwoord blijft
  één alinea. De regel "Onderzoeksvraag:" komt bij een lang antwoord direct na de kern, als gewone regel en niet
  meer als citaatblok (#618).
- Een UWV- of ROA-resultaat is een dataset zoals elke andere (#577): de tabel erachter staat in de store onder een
  `data_key`, met de laadaanroep en de peildatum of versie. Een rapport over een gesprek met vacaturecijfers ziet
  die cijfers nu (het rapport van 8 oktober schreef "geen vacaturegegevens geladen" terwijl de chat ze toonde),
  de bronnenlijst van rapport en dashboard noemt UWV Open Match met peildatum en ROA met versie, het recept haalt
  ze na een herstart terug, de citaties wijzen naar de tabel, en snippet en CSV-export werken erop. Het model kan
  de tabel met `query_data` filteren en met `create_plot` tekenen.
- Onder elke grafiek in een rapport staat een bronregel uit code (#569): bron en catalogustitel, dataset-ID,
  bij een DUO-dataset met meer bestanden het bestand, de periode en de CBS-periodestatus van de getekende
  rijen, en een link naar de open-databron (CBS OData, de DUO-datasetpagina, de RIO-API) die in een nieuw
  tabblad opent. Twee gebruikers vroegen bij een rapportgrafiek waar precies deze cijfers vandaan komen; de
  lijst Bronnen onderaan zei dat niet per grafiek en doorklikken kon niet. Een grafiek zonder herleidbare
  bron zegt "Bron niet vastgesteld". Bestaande rapporten veranderen niet.
- Een rapport of dashboard op een afgekapte bron zegt dat nu ook (#578). De chat meldde het al ("ik kan niet
  uitsluiten dat er in de rest van het bestand nog andere rijen staan"), het rapport op dezelfde data zweeg erover.
  Per afgekapte laadkey staat er één vaste regel uit code, met bron en catalogustitel en het aantal opgehaalde
  rijen: in een rapport vooraan in "Wat dit rapport niet beantwoordt", in een dashboard na de bronnen. De
  controles op het rapport zien alleen de modeltekst. Bestaande rapporten en dashboards veranderen niet.
- Het Bronnen-blok onder een antwoord noemt bij een DUO-dataset met meer dan één tabelbestand ook het bestand
  (#540): de drie hbo-bestanden van `p01hoinges` gaven voor dezelfde instelling en hetzelfde studiejaar 34.751,
  34.754 en 34.755, elk met andere onderdrukte cellen, terwijl de bron er hetzelfde uitzag. Een telvraag via
  `get_maat` gebruikt altijd het leidende bestand; dit maakt een verschil op een ander pad herleidbaar.
- Een zoekhit van `search_catalog` draagt bij DUO-datasets de zoekkaart uit riodata (`zoekkaart`: teleenheid,
  inschrijvingstype, peildatum, uitsluitingen en publicatieregels), zonder lege delen. Het model ziet zo vóór
  `dataset_details` of een bron personen of inschrijvingen telt en hoe kleine aantallen zijn afgerond (#358).
- Nieuwe tool `get_maat` (#188): vaste recepten voor de gewone telvragen. Het model kiest de maat
  (`ingeschreven_personen_ho`, `inschrijvingen_ho`, `eerstejaars_ho`, `deelnemers_ho_landelijk`,
  `mbo_studenten_instelling`) en de afbakening (instelling of sector, vorm, schooljaren); de code lost de
  instelling op in het register, kiest het DUO-bestand (het opleidingsvorm-bestand per sector) of de CBS-codes,
  vertaalt vorm en schooljaar naar de spelling van de bron en laadt en selecteert met dezelfde tools als anders.
  Eén rij per studiejaar, met teldefinitie en het recept erbij; een onbekende instelling, maat of vorm is een fout,
  geen gok. "Studenten" is standaard personen (p01); inschrijvingen (p03) alleen op expliciete vraag, met
  vermelding. De prompt zet `get_maat` vóór `search_catalog`; een key uit `get_maat` komt na een herstart terug
  door het recept opnieuw te draaien, en de snippet is het recept als script.
- Eén bron-ID voor alle drie de bronnen (#356, sluit aan op #370): `duo:p01hoinges`, `DUO/P01HOINGES` en
  `rio:erkenningen` wijzen in `dataset_details`, `get_duo_data`, `get_rio_data` en de scopegrens naar hetzelfde
  record als het kale ID, zoals `cbs:85423NED` dat al deed; eerder gaf zo'n ID "niet gevonden in de catalogus".
  Elke zoekhit en elk detailrecord draagt nu een `status`: `opvraagbaar`, `via_tool`, `alleen_documentatie` of
  `alleen_catalogus` (vindbaar en package-leesbaar, zonder chat-adapter), op één plek beslist. De interne
  bronfilter van het zoeken betekent wat hij zegt: `rio` geeft alleen RIO, `riodata` alles uit de package.
- Nieuwe tool `dataset_profiel(data_key)` (#59, #61): het profiel van een geladen tabel zonder model. Per kolom het
  type, waar hij op lijkt (identificatie, jaar, schooljaar, geocode, categorie, getal, datum, tekst), lege en
  unieke cellen, bereik en kwartielen of de vaakste waarden; voor de tabel het aandeel dubbele rijen en de
  korrel: de kleinste kolomcombinaties (tot drie kolommen) die elke rij apart aanwijzen. Pure pandas
  (`tools/profiel.py`), één keer per key berekend en onthouden zolang dezelfde data onder die key staat. De
  prompt zet het in vóór een som of telling over een tabel waarvan de korrel niet zeker is.
- Nieuwe tool `relatie(data_key, andere_key)` (#63, relatielaag stap 1): wat hangt aan wat tussen CBS, DUO en
  RIO, uit bestaande kennis en zonder model. Per sleutelkolom van een geladen tabel (instellingscode, naam,
  gemeente, provincie, schooljaar, opleidingscode) wat eraan hangt (instellingsregister, CBS-gebiedsindeling,
  RIO) en hoeveel waarden de naslag kent; met een tweede tabel de kolommen die dezelfde sleutel dragen, de
  vertaling van de waarden (`GM0344` ↔ `344`, `2021SJ00` ↔ `2021`), de kardinaliteit en de overlap. Elke
  uitkomst heeft `basis` en `confidence`. De tool koppelt niets; de prompt laat het model hem vragen vóór het
  twee bronnen combineert, en zonder gedeelde sleutel per bron apart antwoorden.
- Het antwoord is in de taal van de vraag en een Nederlands antwoord schrijft decimalen met een komma
  (#326). Een Engelse vraag kreeg soms een Nederlands antwoord (audit 12); nu zegt de code het model in welke
  taal het antwoordt, en een antwoord dat duidelijk in de andere taal is, krijgt één herkansing. Bij een
  korte of gemengde vraag beslist de code niets. In een Nederlands antwoord wordt 6.4 nu 6,4 en 1234.5 wordt
  1.234,5; drie cijfers na de punt blijven een duizendtal (3.303), en datums, versies, codes en verwijzingen
  als "artikel 7.13" houden hun punt. Een Engels antwoord houdt de notatie van het model; de getalcontrole
  leest 12,345 daar als twaalfduizend, zodat zo'n getal zonder bron ook opvalt. Een percentage met een
  decimale punt (9.5%) toetst de controle nu als percentage, zoals het getoond wordt (9,5%). Vaste teksten
  uit de app (weigering, ingehouden antwoord, verduidelijkingskaart, meldingen) blijven Nederlands.
- Het antwoord, het rapport en de meldingen spreken je aan met je, niet met u (#536, uitvoering van besluit
  #326). In één gesprek stond "het getal dat u noemt" naast "je" (testronde 13 oktober); alleen de
  verduidelijkingskaart werd omgezet. Nu zet de code ook het eindantwoord, de conclusie, reikwijdte en
  grafiektekst van een rapport en de meldingen onder een antwoord per zin om: "dat u noemt" wordt "dat je
  noemt", "U kunt" wordt "Je kunt", "jullie instelling" wordt "je instelling". Alleen werkwoorden uit een
  vaste lijst gaan om; een zin met een u-vorm die niet zeker om te zetten is, blijft zoals hij was (liever u
  dan kapot Nederlands). Code, links, HTML, de eigen bronnenlijst van het model en de onderzoeksvraag,
  titel, definities en bronnen van een rapport blijven ongemoeid. Blijft er na de omzetting een u-vorm over,
  dan krijgt het model één herkansing; blijft hij daarna, dan staat er "Let op" onder het antwoord, of krijgt
  het rapport een waarschuwing. Een Engels antwoord blijft ongemoeid. Het besluit en de aanpak staan in
  "Kwaliteit & veiligheid".
- Een vraag met een open slot krijgt haar verduidelijkingskaart nu uit code, vóór het model (#348). Een
  telling bij een plaats die in meer dan één instellingsnaam uit het register zit ("Hoeveel studenten
  heeft Utrecht?") vraagt instelling of woonplaats, met de instellingen uit het register als opties (de
  eigen sector uit het profiel voorop); een kort thema zonder maat ("arbeidsmarkt") vraagt de maat,
  met de catalogusrecords die `search_catalog` bovenaan zet, mits elke term raakt. Dezelfde vraag geeft zo
  altijd dezelfde eerste stap, waar het model de ene run negentien toolaanroepen deed en de andere een
  verduidelijking stelde (audit 12). Geen kaart als de vraag een instelling noemt, het profiel haar bepaalt,
  twee gebieden vergelijkt, of na een beantwoorde kaart. Een vraagvorm met "wanneer", "wie" of "waar"
  telt niet meer als vaag thema. De vaste plannen voor de aanbevolen startvragen wachten op #349.
- De melding bij een onbekende `data_key` noemt als beschikbare datasets alleen nog de keys van het eigen
  gesprek, niet alles wat de gedeelde store voor andere sessies vasthoudt; buiten een gesprek noemt ze geen keys.
  Elke tool van een verbinding, ook in een taak of thread, kent zo de keys van het eigen gesprek (#13).
- Een CBS-selectie op een korte code, zoals `Geslacht` = `4000` (Vrouwen) in de mbo-tabellen 85353NED en
  85354NED, geeft nu rijen. CBS vult de sleutels van een dimensie op tot één breedte (`4000   ` naast
  `T001038`) en toont ze gestript; de gecompileerde filter `Geslacht eq '4000'` matchte daardoor niets en de
  tool meldde "Geen rijen gevonden", waarna het antwoord vrouwen afleidde als totaal min mannen (248.940 in
  plaats van de gepubliceerde 248.930). De server compileert elke vergelijking nu als
  `trim(Dimensie) eq 'code'`, zoals het CBS-package in `prepare_query` ook doet; de sectorgrens van de
  VSV- en woonregiotabellen leest die vorm ook. Een eigen berekening (`run_analysis`) op afgeronde CBS-data
  draagt nu dezelfde afrondingsnoot als `compute_kpi` en `query_data`, en de reproduceer-snippet van een
  gesloten selectie toont de gecompileerde filter in plaats van een aanroep zonder filter (#531, F-10).
- Bij CBS-data noemt het antwoord de datum nu als "CBS heeft deze tabel voor het laatst bijgewerkt op 9 april 2026"
  in plaats van "Deze dataset is actueel tot 9 april 2026"; die zin vroeg de systeemprompt. De datum is de dag
  waarop CBS de tabel het laatst bijwerkte, uit de meegeleverde catalogus (`_laatste_update`), niet het einde van
  de cijfers: welke periode die beslaan, staat in de perioden van de data (#496, F-03).
- Bij een CBS-tabel die afrondt (bijvoorbeeld op 10-tallen) noemt het antwoord een verschil tussen het
  gepubliceerde totaal en de som van de delen nu bij dat totaal, bijvoorbeeld "Exclusief extranei" 465.820 naast
  bol 328.610 + bbl 137.220 in 85353NED/85354NED: het verschil komt van de afronding van CBS, geen rekenfout. De
  systeemprompt vraagt dit; de som zelf schrijft het antwoord niet uit. Zonder afrondingsnoot in de data schrijft
  het antwoord een verschil niet aan afronding toe (#496, F-02).
- Een vage vraag, een kort thema zonder maat zoals "studentenwelzijn", krijgt een zichtbare interpretatie (#514):
  komt er geen verduidelijkingskaart, dan opent het antwoord met "Ik ga uit van de lezing «…»" met de titels van
  de datasets waarop het rust, uit de catalogus, en de uitnodiging om de maat of bron te noemen als iets anders
  bedoeld was. De app zet die zin er in code voor als het model zijn lezing niet zelf benoemde; de systeemprompt
  vraagt het model eerst om een verduidelijkingsvraag of die zin.
- Een antwoord met data opent met een vaste regel "**Uitgangspunt:** …" als de selectie een afbakening vastlegt
  die de gebruiker niet noemde (#620, besluit: altijd tonen). De regel noemt de gekozen instelling met haar
  volledige naam en code ("Universiteit Utrecht (21PD)" in plaats van "Utrecht", naast Hogeschool Utrecht
  dubbelzinnig), de CBS-dimensies die op één waarde liggen (geen totaal), de periode, en bij `get_maat` zonder
  instelling de sector en de vorm. Bijvoorbeeld bij "Waarom zijn er meer studenten informatica?":
  "WO · Informatica · Nederland · 2015/16 t/m 2024/25". De regel komt helemaal uit de toolstappen, niet uit de
  modeltekst, en staat na de interpretatiezin van #514. Hij blijft weg als de vraag (met de gekozen
  verduidelijking) alles al noemt en het antwoord de instelling volledig noemt, bij meer dan drie instellingen
  (dan geen opsomming van instellingen), en bij een vast antwoord. De regel is ook bij een Engels antwoord
  Nederlands, en een periode in woorden ("laatste vijf jaar") telt niet als genoemd.
- `dataset_details` noemt voor een CBS-tabel nu ook de populatie, de sectoren in het profiel, de
  periodecodes met hun CBS-status ("2025/'26 (voorlopig)"), het bereik en de geografische dekking uit het
  contract van de CBS-package (#370), naast de teldefinitie en afronding van #383. Het model kiest zo een
  periode zonder dimensiecall en citeert de bron in plaats van zelf een populatie te raden.
- `cbs:85423NED`, `cbs_85423ned` en `85423NED` zijn in `dataset_details`, `get_cbs_data` en
  `get_cbs_dimension` dezelfde tabel: het contract-ID van de package en de spelling van een model of een
  bewaard recept komen op één plek terug op het bron-ID (#370).
- Server-side preflight op het CBS-contract (#370): na de selectiepoort vraagt `get_cbs_data` aan
  `validate_selection` van de CBS-package of de tabel de selectie kan leveren: bestaat elke code in haar
  dimensie, komt de periode in de tabel voor, en past de code bij de sector waarvoor het model de tabel
  bevraagt (nieuw, optioneel: `selectie.sector`, `mbo`/`hbo`/`wo`; `hbo` met de wo-code `A025297` is
  tegenstrijdig). Alleen een `unsupported`-oordeel houdt de datacall tegen, met per controle de reden en wat
  wél in de tabel staat (`2031/32` → de perioden die er zijn); bronuitval of een onbekende dimensie laat door.
  Een tijddimensie naast `periode` werd al vóór het contract geweigerd.
- Het model schrijft geen OData meer voor CBS (#343, ADR-006). `get_cbs_data` krijgt een gesloten
  `selectie` — per dimensie een code uit `get_cbs_dimension` of `"*"` om uit te splitsen, de periode
  als lijst of bereik (schooljaarspelling wordt in code vertaald), onderwerpen als kolomsleutels — en
  de server compileert daaruit de bronfilter. Een selectie waarin een dimensie noch gepind noch bewust
  uitgesplitst is, wordt geweigerd vóór de datacall, met de ontbrekende dimensie(s) erbij; de rijlimiet
  is een beleidsregel van de server, geen modelparameter. Bewaarde recepten en het herladen/verversen
  van oudere gesprekken blijven werken via het interne `filters`-pad; nieuwe recepten bewaren de
  gecompileerde filter en blijven letterlijk reproduceerbaar.
- Dezelfde selectie in een andere spelling is nu dezelfde selectie (#342). De identiteit van een
  toolaanroep en van een data_key is de digest van het canonieke plan, niet meer de letterlijke
  modeljson: sleutelvolgorde, `__in` met één waarde, hoofd- en kleine letters, `2024/'25` naast
  `2024SJ00` of `2024-2025`, en varianten als `cbs_85353NED` delen één uitvoering, één data_key en
  één snippet, in plaats van vier loads en vier keys voor dezelfde dataset in één gesprek. Een
  schooljaarspelling in een filter wordt vóór het filteren herschreven naar de spelling die de data
  gebruikt; een schooljaar dat niet in een volledige selectie staat, wordt geweigerd met de waarden
  die er wél staan. Keys uit eerdere gesprekken blijven bij verversen en herladen als alias werken.
- Eén DUO-bestand is leidend voor een totaal per instelling. De ho-datasets (p01–p04) hebben per sector drie
  bestanden met dezelfde telling en een andere uitsplitsing, en elk onderdrukt andere cellen: Hanze kwam uit op
  26.362, 26.373 of 26.379, afhankelijk van het bestand. Zonder bestandskeuze laadt `get_duo_data` nu het
  leidende bestand, het bestand dat het minst tekortkomt (gemeten met `scripts/meet_duo_bestandskeuze.py`),
  en niet meer index 0, het geslacht-bestand met de meeste onderdrukte cellen. `dataset_details` markeert
  het leidende bestand, en een ander bestand zegt bij het laden welk bestand leidend is. Bij mbo is dat het
  bestand per instelling en leerweg. Onder Telling staat bij een ondergrens uit welk bestand de totalen
  komen en dat de andere bestanden afwijken. Komen jaren uit de terugblik (Type 'Historie') van de
  mbo-studentprognose, dan zegt Telling dat ze licht afwijken van `mbo-studenten-per-instelling`.
- Een uitsplitsing per groep (bijv. per geslacht) zegt per groep of er cellen met -1 in vallen: alleen dat
  totaal is een ondergrens. Eerder meldde `query_data` dat "totalen" een ondergrens waren, en noemde het
  antwoord ook de groep zonder onderdrukte cel er een. Onder Telling staat de ondergrens nu alleen als een
  genoemd groepstotaal er een is. Bij cellen in meer kolommen noemt de tool cellen en rijen apart ("305
  onderdrukte cellen in 268 rijen"); die werden als rijen geteld.
- Een antwoord op data met DIPLOMAJAAR (ho-gediplomeerden) zegt onder Telling dat DUO niet vastlegt of dat
  een kalender- of studiejaar is: diplomajaar 2023 is niet aantoonbaar studiejaar 2023/24. De kolomuitleg
  zegt hetzelfde. De app zet een diplomajaar niet om naar een schooljaar.
- Staat hetzelfde getal in twee zinnen ("Instelling B had 10.000 … Instelling A had 10.000"), dan krijgt
  elke vermelding een eigen citatie en de ondergrens van haar eigen selectie. Eerder erfde de tweede de
  bron van de eerste.
- Getallen in een arbeidsmarktantwoord krijgen een citatie: UWV-vacatures met provincie, sector en
  beroepencluster en de peildatum, ROA-cijfers met opleiding, indicator, regio en versie. Een landelijke ROA-
  terugval heet in de citatie ook landelijk.
- Een getal dat zowel in een selectie als in een analyse op die selectie staat, krijgt de selectie als
  herkomst in plaats van "herkomst niet vastgesteld". Blijft de herkomst toch onzeker, dan zegt de uitleg
  waarom: het getal staat niet als meetwaarde in de data, of staat er meer dan eens in zonder dat de zin
  aanwijst welke plek het is.
- Een getal uit een eigen berekening (`run_analysis`) telt alleen als bron als de controle vaststelt dat het
  van de data afhangt. Loopt die controle vast, dan geldt elk getal dat niet in de invoer staat niet als bron
  (was: alles bewijs). Een conditionele constante (`987654 if … else 0`) telt niet meer, en een afgekeurd getal
  blijft afgekeurd in een volgende `query_data` of `run_analysis` op dezelfde data.
- Staat er een instelling in het profiel, dan krijgt de chat haar sector (mbo/hbo/wo), instellingscode,
  provincie en arbeidsmarktregio mee uit de DUO-instellingsadressen, in plaats van zelf een provincie te kiezen.
  Bij "mijn regio" gebruikt het antwoord die provincie of arbeidsmarktregio en noemt het welk niveau. Een
  instelling met vestigingen in meer provincies krijgt de regio van haar instellingsadres; een naam die niet in
  de instellingenlijst staat krijgt geen regio.
- Foute en lege DUO-kolombeschrijvingen zijn in de chat gecorrigeerd: `DIPLOMAJAAR` en `SOORT_DIPLOMA` in de
  ho-gediplomeerden gaan over het behaalde ho-diploma, niet de vooropleiding; provincie en gemeente in de
  hbo/wo-bestanden zijn de vestiging, niet de woonplaats van de student; `TOTAAL MBO`, `INSTROOM MBO` en
  `INSTROOM OPLEIDING` hebben een definitie (totaal is alle ingeschrevenen, geen instroom). Zoekt iemand naar
  woonplaats of herkomst in het hoger onderwijs, dan zegt de catalogus bij deze bestanden dat ze daar niet
  geschikt voor zijn.
- Het mbo-diplomabestand, de instroombestanden en de bestanden van mbo-studenten per instelling hebben een
  kolom `PROVINCIE INSTELLING` (adres van de instelling volgens DUO, niet de woonprovincie van de student).
  "Gediplomeerden van ROC Midden Nederland tegenover de andere instellingen in Utrecht" is zo één selectie na
  het laden: drie toolaanroepen in plaats van vijf, zonder tweede bestand of koppeling. Een instelling zonder
  adres krijgt geen provincie.
- De controlemelding over een KPI over de hele selectie noemt bron en periode in woorden
  ("DUO · Ingeschrevenen hbo, 2020/21 t/m 2024/25"), niet de interne sleutel.
- Een lege modelrespons (vaak een contentfilter van de provider) krijgt een vaste uitleg in plaats van
  "stuur je vraag opnieuw", wat dan niet helpt.
- Staat een getal in meer selecties (10.000 bij instelling A én B), dan wijst de zin de selectie aan, niet de
  volgorde van de toolstappen: de citatie wijst naar A, en de ondergrens van A geldt ook als B exact is. Niet te
  onderscheiden kandidaten geven "herkomst niet vastgesteld".
- `query_data` telt de onderdrukte cellen (-1) per jaar binnen de selectie, zodat het antwoord niet een
  bestandsbreed getal of een som over jaren aan één jaar hangt.
- `get_rio_instelling` toetst naast de relatie ook de erkenning zelf op type en bedrijfsstatus op de peildatum:
  een vestiging die uit bedrijf is, telt niet meer mee achter een nog geldige relatie. Een relatie zonder object
  in RIO staat als `niet_te_lezen` in het resultaat, en andere erkenningen onder het bestuur (zoals erkende
  onderwijsondersteuners) als `niet_meegeteld`.
- De DUO-publicatieregel ('1-4 gepubliceerd als 4') blijft zichtbaar; ernaast staan wat het bestand laat zien
  en een status (`volgt`, `conflict`, `niet_vast_te_stellen`) met een melding per oorzaak. De tool zegt niet meer
  dat "een 4 hier een echte 4" is.
- Trekt een controle een antwoord in, dan zegt de melding niet meer dat het "niet klopte met de opgehaalde data"
  (dat gold ook voor stijlcontroles). De ingetrokken versie noemt de reden in gewone taal, en het uitklapblok
  verschijnt alleen als die versie tekst had en anders was dan het eindantwoord. Het log noemt per herschrijving
  welke controle afging. Dat geldt nu ook voor de rapportcontroles op een leeg rapport, een getal zonder bron,
  "geen data" naast een gevulde grafiek en een verwijzing als "resource 3": daar stond `None`. Een controle die
  zelf niet kon draaien, staat in het log onder haar eigen naam als `niet gecontroleerd`, niet als `ok` met een
  los `None` ernaast.
- Minder valse intrekkingen. Het verschil van twee getallen die het antwoord zelf noemt en die uit de data komen
  ("van 478.660 naar 475.460, 3.200 minder") geldt niet meer als getal zonder bron. "Komt uit van … en komt uit
  op …", "begon … eindigde" en "verschil tussen" tellen als vergelijking, zodat het tweede getal niet aan het
  enige genoemde jaar wordt gehangen. Een toolnaam in de Bronnen-sectie haalt de app er zelf uit, zonder
  herschrijving. Het log noemt per antwoord elke controle met haar uitkomst (`CONTROLES`), ook als die `ok` was.
  Een KPI over de hele selectie naast een filter wordt alleen nog gemeld als dezelfde KPI over het filter een
  ander getal geeft; de code rekent dat na.
- Getallen, schooljaren en instellingen in een antwoord worden getoetst aan de data van het gesprek.
- Opleidingsvorm en dataset-ID in een antwoord worden getoetst aan de bron.
- De app zet zelf onder een DUO-antwoord wat de bestanden tellen (personen of inschrijvingen) en
  wanneer totalen een ondergrens zijn (-1-cellen in de selectie); de teleenheid-regex is vervallen.
- Citaties bij getallen wijzen een meetwaarde aan (maatkolom, KPI-uitkomst of analyseresultaat), nooit een
  code, rijtelling of stuk van een key. Elk gecontroleerd getal in een dataantwoord krijgt er een, zodat
  hetzelfde antwoord altijd evenveel citaties heeft; zonder binding staat er "Herkomst niet vastgesteld".
  De uitleg begint met bron en selectie in woorden, met maat, eenheid en stap.
- Grootste daling of stijging komt uit code (`compute_kpi`: `max_drop`, `max_rise`) en niet uit het model.
- DUO-studiejaren hebben een `STUDIEJAAR_LABEL` (2021 = 2021/2022), zodat jaren niet een jaar verschuiven.
- Hoogstens één scopevraag per vraag; daarna redelijke aannames, die het antwoord noemt.
- `run_analysis` weigert overgetypte data en scripts die geen data lezen.
- Een getal in een `run_analysis`-uitkomst dat niet van de data afhangt, telt niet als bron van een getal,
  percentage of citatie in het antwoord: ook niet via een variabele (`a = 987650; result = a + 4 + len(df) * 0`)
  of als df wel gelezen maar niet gebruikt wordt. De app draait het script daarvoor nog twee keer op
  verstoorde data (andere celwaarden, een rij erbij); wat dan gelijk blijft, komt niet uit de data.
- DUO-teldefinitie en publicatieregels (aantallen 1-4 gepubliceerd als 4) komen uit de riodata-catalogus,
  zonder CKAN-aanroep tijdens het gesprek. Kan de package een beschrijving niet lezen, dan meldt de tool dat.
- Kolomdefinities gelden per DUO-dataset: mbo-opleidingsaanbod krijgt geen hbo-codes VT/DT/DU meer.
- RIO-filters worden vóór het request getoetst aan het filtercontract van RIO, ook enum-waarden en datums;
  de melding noemt de geldige codes (bijv. status `G`, niet `OPEN`).
- Een oorzaak in chat of rapport staat er alleen met voorbehoud: telreeksen tonen een verschil of samenhang,
  niet de reden ervan. Een getal uit een tweede telbron geldt niet meer als bewijs van een oorzaak.
- Heeft een DUO-bestand een teldefinitie, dan schrijft het rapport niet ook een eigen afbakening
  ("buiten beschouwing", "exclusief") naast de brontekst.
- Een verschil tussen twee genoemde schooljaren, of een `compute_kpi`-waarde over die jaren, geldt niet meer
  als verkeerd gebonden omdat hetzelfde getal toevallig ook in een ander jaar staat; zo'n antwoord wordt niet
  meer ingehouden. Lijkt een getal in een vergelijking afgeleid, dan volgt een waarschuwing in plaats van intrekken.
- Een vraag naar bestuur, instellingen of vestigingen van één instelling volgt een vaste route in code
  (`get_rio_instelling`: naam → bevoegd gezag → instellingen → vestigingen), met de aantallen uit code.
  Dezelfde vraag geeft zo hetzelfde antwoord (#412).
- Zinnen waarin het model zichzelf herziet ("Mijn tussenzin ... was onjuist") staan niet meer in het
  antwoord, maar in de redeneerkaart (#412).

### Export en reproduceerbaarheid
- "Exporteer al mijn gegevens" in de instellingen (#645, AVG art. 15): één JSON-bestand met alles wat de server
  onder je account bewaart (gesprekken, rapporten en dashboards met hun HTML, feedback, feedback per antwoord en
  datarecepten), via `GET /api/mijn-gegevens/export`. De export wordt rij voor rij geschreven, zodat ook tachtig
  rapporten van een paar MB niet tegelijk in het geheugen staan. `/privacy` en `docs/privacy.md` noemen hem.
- "Verwijder al mijn gegevens" in de instellingen (#646, AVG art. 17): na het typen van "verwijder" verdwijnt in één
  transactie alles wat de server onder je account bewaart (gesprekken, rapporten en dashboards, alle feedback, ook de
  feedback per antwoord met zijn kopie van vraag en antwoord, en datarecepten), via `DELETE /api/mijn-gegevens`. Het
  token wordt ingetrokken, de browser wist zijn kopie en het profiel, en de loginpagina zegt "Al je gegevens zijn
  verwijderd. Je bent uitgelogd." De dialoog biedt eerst de export aan en waarschuwt dat een gedeeld account ook het
  werk van de anderen kwijtraakt. Alleen met een eigen login: zonder login (iedereen is `gast`) ontbreekt de knop en
  antwoordt de server 404. Blijven staan: serverlogs en back-ups van de beheerder, feedback die al van een verwijderd
  gesprek was losgekoppeld (#476) en de kopie op andere apparaten tot je daar uitlogt. `/privacy`, `docs/privacy.md`
  en `SECURITY.md` (S16) beschrijven het.
- Bewaartermijn en opschoning (#485, privacy M5): elke nacht verwijdert een CronJob (`python -m persistence.opschonen`,
  aan op test en playground, uit op productie) gesprekken 90 dagen na het laatste bericht, met hun datarecepten,
  en feedback 90 dagen na het geven (ook de `trace` van feedback per antwoord, maar niet zolang het gesprek bestaat);
  rapporten en dashboards 365 dagen nadat ze voor het laatst zijn opgeslagen of geopend. Instelbaar met
  `BEWAARTERMIJN_GESPREKKEN_DAGEN` en `BEWAARTERMIJN_RAPPORTEN_DAGEN`; een termijn onder de 7 dagen of een ongeldige
  waarde verwijdert niets, en alles gebeurt in één transactie. `--droog` telt alleen. `/privacy`, `docs/privacy.md`
  en de feedbackdialogen noemen de termijnen. Bestaande rapporten tellen vanaf de invoering.
- Het recept bij een kaart tekent dezelfde kaart als de app: het laadt de GeoJSON van het niveau, vertaalt codes en
  namen (ook DUO-spelling en gemeentenummers) naar de gebiedscode, noemt wat niet op de kaart staat en gebruikt
  dezelfde opmaak. Het gaf eerder `px.choropleth_map(df, locations=…)` zonder GeoJSON: een lege kaart (#630).
- De snippet van een grafiek, KPI, selectie of eigen berekening op een eerdere stap herhaalt de stappen van die
  stap in plaats van de rijen ervan in te bakken (#624): eerst de laadstap van de bron, dan de selectie
  (`query_data`), de vaste maat (`get_maat`) of het script van de eigen berekening (`run_analysis`), zodat `df` in
  dezelfde snippet ontstaat en de code opnieuw draait op actuele data. Het script van een eigen berekening komt
  uit het geheugen van de sessie; de database bewaart nog steeds geen script. Alleen zonder bekende keten (na een
  herstart) staat er een kopie van de rijen, met de opmerking dat die niet meegroeit met de bron.
- De knop "Download data als CSV" staat ook onder een antwoord dat via `get_maat` liep (#538): een telvraag
  als "Hoeveel studenten zaten er in 2022 in het mbo?" kreeg sinds `get_maat` geen knop meer, omdat de export
  alleen `query_data` en `run_analysis` als bron kende. De download heet `<titel>_<dataset-id>.csv`, zoals bij
  een selectie via `query_data`; het recept van de maat zorgt dat de export een herstart overleeft.
- De CSV-export (`/api/data/csv?key=`) geeft alleen een tabel uit een eigen gesprek: een key waar deze gebruiker
  een recept van heeft (in het geheugen of bij een opgeslagen gesprek). De datastore blijft gedeeld over alle
  sessies (openbare brondata, met een bovengrens), maar een ingelogde gebruiker kon tot nu toe elke tabel via
  haar key ophalen, ook die van een ander (audit 14 §5). Een vreemde key krijgt dezelfde melding als een
  verdwenen key, zodat de export niet bevestigt dat ze bestaat (#13).
- Elk antwoord en elk rapport draagt een manifest (#345): model (en de providerversie die de
  stream terugmeldde), of seed en temperature het model echt bereikten (een provider zonder
  seed-ondersteuning staat er als "niet toegepast" in), prompt- en catalogusversie, appversie en
  per dataset de dataversie (CBS-bijwerkdatum, Periodestatus van de geladen rijen, herlaaddatum).
  Het rapport en de export tonen het compact als "Verantwoording" onderaan; het manifest bevat
  alleen herkomst, geen vraag- of antwoordtekst.
- Is de data van een gesprek na een herstart van de server weg, dan zegt een mislukte CSV-download dat en biedt
  "Vraag opnieuw stellen" aan. Een rapport of dashboard op zo'n gesprek wordt niet meer op de overgebleven data
  gemaakt: de melding zegt dat de vraag opnieuw moet (was: "Rapport kon niet worden gemaakt").
- Data overleeft een herstart: bij het opslaan van een gesprek bewaart de server per tabel hoe die ontstond
  (de laadaanroep naar CBS, DUO of RIO en de selecties daarop, nooit een script). Een CSV-download onder een
  eerder antwoord haalt ontbrekende data dan opnieuw op bij de bron. Zulke data zegt dat bij elke download: in
  de header `X-Data-Herladen`, als eerste `#`-regel van de CSV en onder de downloadknop ("opnieuw opgehaald op
  <datum>; de bron kan intussen zijn gewijzigd"). Een heropend gesprek kent de tabellen met zo'n recept weer:
  de rapportknop staat dan direct aan, en het rapport haalt ontbrekende data eerst opnieuw op, met een melding.
  Een eigen berekening (`run_analysis`) komt nog niet terug; de foutmelding noemt dan die stap en de key.
  Nieuwe tabel `data_recipes`, aangemaakt bij de start.
- Een dashboard verversen meldt alleen "Data ververst" als elke dataset echt opnieuw is opgehaald. Laadt er
  één niet (bron onbereikbaar, geweigerde tool), dan zegt de melding hoeveel datasets niet laadden en blijft het
  bewaarde dashboard ongewijzigd; eerder ging dat stil door met de oude data. Reproduceren noemt per grafiek de
  waarden die afwijken van het bewaarde dashboard en bewaart de reproductie niet. De bijwerkdatum van een
  CBS-tabel (het anker) komt bij verversen en bij het maken van een dashboard rechtstreeks van CBS, niet meer uit
  de meegeleverde catalogus, en een bijwerking van CBS is zo zonder herstart zichtbaar (#524).
- Code-snippets draaien zelfstandig: ze beginnen met de laadstap van de bron, met bron-ID en filters.
- Code-snippets geven dezelfde uitkomst als de app: filters met dezelfde semantiek, DUO-cellen met -1
  uitgesloten, en ook een KPI-snippet laadt zijn eigen data.
- De CSV-export van een grafiek decodeert binaire Plotly-arrays en weigert kapotte figuren met een reden.
- Een herhaalde toolcall toont zijn grafiek niet twee keer.
- Het model gebruikt standaard temperature 0 en een vaste seed (`TEMPERATURE`, `SEED`).

### Gebruikersinterface
- Valt de verbinding weg tussen twee stappen van een antwoord, dan blijft de tekst die al geschreven was staan, ook
  na verversen (#652). Een antwoord begint vaak met een zin als "Ik zoek eerst de juiste dataset op" en roept dan een
  tool aan; bij de volgende stap schuift die zin naar de redenering, die op een telefoon dan al dicht is. Brak de
  verbinding vóór het eerste woord van die stap, dan toonde het antwoord alleen de vraag, "Redenering" en "Verbinding
  verbroken". Nu staat die laatste zin als deeltekst boven "Probeer opnieuw", ook in een gesprek dat al zo bewaard is.
- De uitleg bij een getal in een tabel (herkomst, #611) wordt niet meer afgeknipt (#657). Sinds tabellen in een
  antwoord zelf scrollen (#626) viel de open uitleg onderaan weg en kreeg de tabel een verticale scrollbalk; nu hangt
  hij buiten de tabel onder het getal en schuift hij mee als je de tabel opzij scrolt.
- Een tik op een provincie of gemeente op de kaart toont naam en waarde (#655), in de chat, de rapportviewer en de
  HTML-download (gemeten op 390 px met aanraking, licht en donker). De waarde staat er als Nederlands getal
  ("Mbo-studenten: 41.500" in plaats van "Mbo-studenten=41.5k"), ook op de kleurenbalk ("40.000" in plaats van
  "40k"); het recept van de kaart tekent hetzelfde. In de download verdween het label direct na de tik: de browser
  stuurt na de klik ook mouseout, en Plotly haalde het label dan weg. Het kaartscript zet het nu terug.
- Op een telefoon is de kleinste tekst nu overal minstens 12,5 px (#650, gemeten op 390 px, licht en donker): "Meer
  laden" in de gesprekkenlijst, de noot in het ⋯-menu, op de homepage het sectielabel, de footerlinks, de disclaimer en
  de licentieregel, en op /dashboards de tekst op de nieuw-kaart en het label "Voorbeeld" en de instellingsnaam op een
  voorbeeldkaart (tot 9,75 px). Alleen de beschrijving op een kaart in /rapporten en /dashboards blijft bewust klein
  (#613). De sneltoets-hint "Ctrl K" naast Zoeken staat niet meer op een aanraakscherm, ook niet op een tablet. De
  CSV-knop bij een grafiek en de footerlinks hadden op een telefoon al een tikvlak van minstens 44 px.
- De afrondingsnoot van CBS ("De aantallen zijn door CBS afgerond op 10-tallen: …") staat niet meer als kleine
  ondertitel in de grafiek, maar als gewone tekstregel onder de grafiek (#651): in de chat, in een rapport (viewer,
  HTML-download en PDF, vóór de bronregel) en in een gegenereerd dashboard (weergave en download). Hij is nu te
  selecteren en te kopiëren, op een telefoon 12,5 px in plaats van 11 px, en de grafiek houdt de 40 px bovenmarge
  die de noot kostte; liggende staven worden er niet meer hoger van. `create_plot` zet de noot in
  `layout.meta.afrondingsnoot`. Een bewaard gesprek of dashboard toont de noot ook als regel onder de grafiek; een
  rapport dat al als HTML is bewaard, houdt de oude ondertitel.
- Het zoekpalet (Ctrl/⌘K) zet de tijd naast de datum van elke treffer ("Vandaag 14:32", "12 okt 09:00"), bij
  gesprekken en rapporten (#654). Twee gesprekken met dezelfde titel, dezelfde vraag twee keer gesteld, waren
  anders niet uit elkaar te houden. "Vandaag" en "Gisteren" tellen nu in kalenderdagen, ook in de gesprekkenlijst:
  gisteravond 23:50 is 's ochtends "Gisteren", niet "Vandaag".
- De voorbeelden op `/rapporten` bevatten geen `<script>`-blokken meer (#654): het frame (`sandbox=""`) blokkeerde
  ze toch, met per script een regel "Blocked script execution" in de console. In een meting met twaalf rapporten
  van drie grafieken ging de pagina-HTML (`outerHTML`) van 406.093 naar 142.057 tekens; het voorbeeld zelf ziet er
  hetzelfde uit.
- Elke tik op "Genereer rapport" geeft een uitkomst (#648): voortgang, een rapport of een melding waarom het nu niet
  kan ("Wacht tot het antwoord klaar is", "Er wordt al een rapport gemaakt", "Even wachten: het nieuwe gesprek wordt
  gestart", "Geen verbinding: …"). Een tik vlak nadat de verbinding wegviel, ging eerder stil verloren: het verzoek
  ging een gesloten verbinding in en de herverbinding zette de knop zonder melding terug. Weigert de server het
  rapport (er loopt nog een antwoord, of de verzoeklimiet is bereikt), dan stopt het wachten meteen met die melding,
  in plaats van tien minuten "Rapport wordt gegenereerd…". Zonder verbinding of tijdens een nieuw gesprek is de knop
  gedimd maar tikbaar (`aria-disabled`). Het rapport van een kaartvraag bevat nu de kaart: de rapportrun kan
  `create_choropleth_map` gebruiken en kent de kaart uit het gesprek; in de viewer en de HTML-download tekent ze als
  SVG, zonder maplibre-worker (#642).
- Het feedbackformulier op een rapport heeft een blok "Over jouw instelling" voor de conferentie: of een PoC
  het komende jaar mogelijk is (1-5), welke dashboardtool en voor welke doelgroepen (meerdere antwoorden, met
  "Anders" en een toelichting), wat CEDA moet oppakken en optioneel contactgegevens voor vervolgvragen. Nieuw is
  het vraagtype `multi`: dat antwoord staat in `feedback.answers` als lijst, niet als tekst; de contactgegevens
  zijn vrije tekst bij het account (`docs/privacy.md`).
- De zoekknop in de balk houdt "Zoeken" en de sneltoets (Ctrl K) op één regel; op een smal venster (rond 1025 px)
  brak de sneltoets over twee regels (#602).
- Het zoekpalet (Ctrl/⌘K, #602) is rustiger vormgegeven: een lichte schaduw in plaats van het blauwe vlak van de
  dialogen, een zoekicoon voor het veld, een duidelijke markering van de gekozen treffer en op een computer de
  toetsen (Esc, ↑↓, ↵) onderaan. Op een telefoon zoomt Safari niet meer in zodra het zoekveld opent: het veld is 16 px
  (#590) en het palet past dus weer in het scherm.
- Elke regel in het Bronnen-blok onder een dataantwoord is een link naar de bronpagina van de dataset (#621): de
  CBS-tabel, de DUO-datasetpagina, het RIO-register, UWV Open Match en de ROA-dataset (AIS 2030). De link komt uit
  de catalogus, dezelfde als onder een rapportgrafiek (#569), en opent in een nieuw tabblad. Op een telefoon is de
  hele regel het tikdoel (minstens 44 px hoog) en past het blok op 390 px. Een regel heeft bewust geen link als de
  catalogus de dataset niet kent of er geen http(s)-adres voor heeft, en in een gesprek van vóór deze wijziging.
  De tekst van de regels, kopiëren en de gespreksexport zijn ongewijzigd.
- De chat krijgt op een telefoon ruim 80 % van het scherm (#596, gemeten op 390×664 zonder toetsenbord; was 43 %).
  Er is één bovenrij van 52 px met een menu (Home, Chat, Rapporten, Dashboard, instellingen, bronnen, privacy,
  uitloggen), de gesprekkenlijst en een ⋯-menu met "Exporteer gesprek". De tabbalk, de aparte gesprekkenbalk en
  de vaste actierij zijn weg. "Genereer rapport" staat onder het laatste antwoord. Het invoerkader is een pil met
  veld en verstuurknop; de modelkiezer staat in de gesprekkenlijst. De disclaimer staat alleen nog op de
  homepage en op desktop onder het invoerveld; op een telefoon staat "geen persoonsgegevens" in de placeholder,
  en de waarschuwing bij een ingetypt persoonsgegeven blijft. De voortgang tijdens een antwoord hangt als pil over
  de onderkant van de berichten, zodat het invoerveld niet verspringt. Desktop is ongewijzigd.
- Op een telefoon verspringt de chat niet meer rond de eerste vraag (#649; CLS 0,27 → 0,03 op 390×844 en 0,04 op
  390×664, nagebootste beurt): het invoerkader houdt een vaste plek van één regel en groeit bij een lange vraag omhoog
  over de berichten, de melding "Verbinding herstellen..." staat erboven in plaats van erin, en de gesprekkenknop in de
  navbar blijft staan als het ⋯-menu verschijnt.
- Op een telefoon schuift je eigen vraag niet meer opzij als een antwoord klaar is (#661). De herhaalknop naast een
  vraag bestond alleen als er geen antwoord liep, dus hij verscheen aan het eind van elk antwoord en maakte elke
  vraag in het gesprek 30 px breder; bij een korte vraag gaf dat CLS 0,38 (nagebootste beurt, 390×844). De knop staat er
  nu altijd en is tijdens een antwoord alleen verborgen. Het landen van een staafgrafiek kost nu 0,012 en van een kaart
  0,017–0,018 (was 0,064–0,072 bij een staafgrafiek met een vraag van 28 tekens).
- Een rapport is op een telefoon leesbaar zonder inzoomen (#571, gemeten op 390 en 375 px, licht en donker):
  een lang woord of een link in de tekst rekt de pagina niet meer op (die werd daardoor uitgezoomd tot 559 px),
  de instellingsbadge staat onder de titel in plaats van ernaast (de titel had nog de halve breedte), een
  grafiek krijgt de volle kaartbreedte en 420 in plaats van 360 px hoogte, en in de grafiek wordt een lange
  titel afgebroken en kleiner, staat de legendatitel boven de items (de legenda was breder dan de grafiek),
  zijn tick- en legendaletters 11 px en worden lange namen op de y-as van liggende staven afgebroken (het
  plotvlak was nog 64 px breed). De kleinste letters (sectiekoppen, verantwoording) zijn 12 px. Bestaande
  rapporten veranderen niet.
- Een rapport volgt de weergavekeuze van de app (Instellingen: systeem, licht, donker) in plaats van alleen de
  voorkeur van het besturingssysteem (#568). Wie in de app 'Licht' kiest op een donker systeem, kreeg een donker
  rapport, en omgekeerd. Bij 'Systeem' blijft de OS-voorkeur beslissen, net als voor de download; een rapport
  van vóór deze wijziging kent de keuze niet en blijft de OS-voorkeur volgen. Ook de voorbeeldkaarten in de
  rapportenlijst volgen de keuze.
- De inlogkaart staat op een telefoon in het midden van het zichtbare scherm (#499): de pagina volgt `100dvh`
  (zichtbare hoogte) met `100vh` als terugval, zodat de verborgen adresbalk de kaart niet naar de onderrand duwt.
- Privacy-informatie in de app (#477): de pagina `/privacy` zegt wat naar de externe AI-dienst gaat, wat de server
  en de browser bewaren, wat in het log staat en wat je zelf kunt verwijderen of exporteren. Zij is vóór het
  inloggen te lezen via een link op de loginpagina, en verder via de voettekst, de regel onder het invoerveld en
  de instellingen (die nu ook zeggen dat instelling en functie alleen in de browser staan en als context naar de
  AI-dienst gaan). Dezelfde tekst staat in `docs/privacy.md`. Verwerkingsverantwoordelijke, verwerkersovereenkomst,
  regio en bewaartermijn staan als open punten op de pagina, niet als feit.
- `/privacy` en `docs/privacy.md` noemen de deelnemende instelling als verwerkingsverantwoordelijke (#553): een
  privacyvraag gaat naar die instelling. Verwerkersovereenkomst, regio, bewaartermijn en DPIA blijven open punten.
- Onder de opties van een verduidelijkingskaart staat "Anders formuleren": een klik zet je oorspronkelijke vraag
  terug in het invoerveld, om aan te passen en opnieuw te stellen. Er gaat niets vanzelf weg en de gekozen optie
  blijft staan; wie meteen een optie kiest, merkt er niets van (#494).
- Wie een gesprek verwijdert, leest in de bevestiging dat een rapport van dat gesprek blijft bestaan en los te
  verwijderen is via Rapporten (#513). Een rapport is een eigen kopie met de vraag als titel; het verdwijnt
  bewust niet mee met het gesprek.
- De modelkiezer onder het invoerveld gebruikt gewone taal (#496, F10): "Sonnet 5.5 — voor de meeste vragen" in
  plaats van "Sonnet 5.5 (Foundry) — Azure AI Foundry — gebalanceerd". Wie het model draait, staat er als rustig
  bijschrift naast of onder, altijd zichtbaar: "Via Microsoft Azure AI Foundry". `GET /api/settings/config` geeft
  daarvoor per model een veld `provider`. Twee modellen die hetzelfde zouden heten (hetzelfde model via twee
  providers) krijgen hun provider tussen haakjes. Dezelfde kiezer staat in het dashboardvenster.
- Grafieken met veel of lange categorieën blijven leesbaar in chat, rapport en dashboard. Een staafgrafiek met meer
  dan acht categorieën of namen langer dan twaalf tekens (instellingen, sectoren) krijgt liggende staven: de naam staat
  als gewone tekst naast de staaf, het getal in de staaf als het past, en de grafiek groeit mee in hoogte in plaats van
  achttien namen 90° gedraaid onder een plotvlak van 60px te zetten. Eén staaf uitlichten kan zonder `color_by` en
  geeft geen legenda meer die de as herhaalt. De legenda staat horizontaal onder de grafiek in plaats van ernaast,
  waar hij een derde van de breedte kostte en op een telefoon bijna alles; ook opgeslagen gesprekken tonen hem daar.
  In een rapport op een telefoon staat de grafiek zonder dubbele kaartmarge.
- Na een verlopen of ongeldige sessie staat op het inlogscherm nu "Je sessie is verlopen. Log opnieuw in." (#499), en
  de invoervelden van het inlogscherm volgen het donkere thema in plaats van wit te blijven.
- Uitloggen of een verlopen sessie terwijl de app net het token vernieuwt, laat geen nieuw token meer achter in
  de browser en plant geen volgende vernieuwing meer in (#499).
- Met inloggen op wachtwoord (zonder SRAM) eindigt de sessie nu ook als alleen de chatverbinding het token
  weigert, in de chat en in het dashboardvenster (#499); eerder gebeurde dat pas bij de volgende actie. De app
  vraagt dat na bij het nieuwe `GET /api/auth/session` (204 of 401, zonder gebruikersgegevens), dat er met en
  zonder SRAM is.
- Instellingen zoeken met een typefout ("Hogescool Utrecht") zegt nu "Bedoel je Hogeschool Utrecht?" met tot drie
  dichtstbijzijnde namen om op te klikken, in plaats van alleen "Geen instellingen gevonden" (#496, F04).
- Een zoekterm van meer woorden vindt die suggesties nu ook per woord, met een typefout per woord en in elke
  volgorde (#533): "universiteit vam" geeft "Bedoel je Universiteit van Amsterdam, Vrije Universiteit Amsterdam?"
  in plaats van alleen "Geen instellingen gevonden". Elk woord moet in de naam terugkomen; een vulwoord als "van"
  mag ontbreken, en een half getypt woord telt als begin van een woord ("uni amst").
- Boven een antwoord dat na controle is aangepast staat nu "Eerste versie van dit antwoord is aangepast na
  controle — bekijk wat er veranderde" (bij meer versies "2 eerdere versies van dit antwoord zijn aangepast na
  controle — …"), in plaats van "Eerdere versie ingetrokken na controle", wat als interne ruis las. Het blok blijft
  standaard dicht; de reden en de eerdere tekst staan er ongewijzigd in (#496, F-01).
- Die kopregel belooft niet meer "bekijk wat er veranderde", want het blok markeert geen wijzigingen: hij zegt
  nu "— bekijk de eerdere versie en de reden" (bij meer versies "— bekijk ze en de reden") (#566).
- Een gesprek verwijderen is acht seconden ongedaan te maken (#493): na het bevestigen verdwijnt het gesprek
  meteen uit de lijst en toont een toast "Gesprek verwijderd" met "Ongedaan maken"; de verwijdering op de server
  gaat pas als die tijd om is, of direct bij het sluiten van de tab. Ongedaan maken zet het gesprek met zijn
  titel op zijn plaats terug. Verwijderen blijft echt verwijderen: de lijst zonder het gesprek staat al lokaal,
  en de lokale kopie van een open gesprek gaat weg zodra de tijd om is.
- Onder elk gewoon antwoord met data staan tot drie vervolgvragen als knoppen (#364). Een klik zet de vraag in het
  invoerveld, waar je haar aanpast of verstuurt; er gaat niets vanzelf weg. Of er vervolgvragen komen, hangt niet
  af van een keuze van het model (#539): de app biedt ze zelf aan, uit de voorbeeldvragen in de catalogus van de
  datasets die het antwoord laadde, en alleen vragen die de chat kan beantwoorden: binnen mbo/hbo/wo, zonder "mijn"
  of "onze", zonder ruwe veldnamen, codes of dataset-ID's, zonder verwijzing naar "dit" of "de data", zonder
  aantallen uit een RIO-register, en vindbaar met de catalogus. Geen vervolgvragen na een verduidelijkingsvraag, een
  weigering, een ingehouden, leeg, afgekapt of afgebroken antwoord of een deelantwoord, en alleen onder het laatste
  antwoord. De "Verken …"-voorbeeldvragen sturen hun vraag nog steeds meteen.
- Een gesprek verwijderen vanuit de zoekresultaten in de zijbalk werkt nu net zo (#529): de treffer verdwijnt
  meteen, de toast "Gesprek verwijderd." biedt "Ongedaan maken" en de server verwijdert pas na acht seconden.
  Dat geldt ook voor een gesprek dat niet in de geladen lijst staat; daar gebeurde eerst niets. Ongedaan maken
  zet de treffer op zijn plaats terug, een nieuwe zoekopdracht binnen de bedenktijd toont hem niet. Is het
  gesprek nergens meer te vinden, dan meldt de app "Gesprek verwijderen is mislukt. Probeer het opnieuw."
- Een verwijderd open gesprek komt na verversen niet meer terug (#530): het sluiten of verbergen van de tab en
  een antwoord dat daarna nog afrondt schreven het opnieuw in de lokale opslag. Het blijft op het scherm staan
  tot een nieuw gesprek; pas een nieuwe vraag daarin wordt weer bewaard. Ongedaan maken bewaart het meteen weer.
- Een antwoord dat na het verwijderen van het open gesprek nog afrondt, of het verlaten van de pagina, zet dat
  gesprek ook niet meer terug op de server of in de gesprekslijst (#535). Een nieuwe vraag binnen de bedenktijd
  blijft lokaal bewaard; voorheen wiste het verlopen van de bedenktijd die kopie toch.
- Een ververs van een dashboard zonder datarecept meldt niet meer "Data ververst" maar "Bij de bron is niets
  opgehaald: dit dashboard heeft geen datarecept; de grafieken zijn opnieuw getekend uit de data in het
  geheugen", als waarschuwing (#528, vervolg op #524). "Data ververst" staat er alleen als er bij de bron iets
  is opgehaald.
- Persoonsgegevens in de invoer (#478): onder het invoerveld staat dat een vraag naar een externe AI-dienst gaat
  en dat je geen persoonsgegevens invoert. Lijkt een concept een BSN (elfproef), e-mailadres of telefoonnummer te
  bevatten, dan zegt een waarschuwing dat voor het versturen; versturen blijft mogelijk. Zo'n vraag krijgt als
  gesprekstitel "Gesprek (persoonsgegevens weggelaten)", en dus ook die exportbestandsnaam; de terugvaltitel van
  een rapport doet hetzelfde. De systeemprompt heeft één regel over persoonsgegevens en kleine aantallen.
- Een tab sluiten of verbergen tijdens een lopend antwoord bewaart nu de tekst tot het laatst ontvangen fragment (#520):
  de bewaarstap leest ook de nog niet getoonde tekst mee, en sluiten op Safari/iOS (`pagehide`) bewaart ook als de
  tab nog als zichtbaar geldt.
- Een volle lokale opslag meldt zich nu ook bij de gesprekslijst (#521, vervolg op #511): één waarschuwing "De lokale
  opslag is vol: de gesprekslijst kan na verversen korter zijn.", los van die over het open gesprek. De lijst wordt
  niet ingekort; de server bewaart alle gesprekken. Een gesprek dat zonder grafieken is bewaard, zegt dat na
  verversen ("Dit gesprek is niet volledig bewaard: grafieken ontbreken na verversen."). Past ook dat niet, dan komt
  een oudere momentopname niet meer terug alsof hij actueel is. Meldingen tegelijk staan onder elkaar in plaats van
  over elkaar heen.
- Kleine restpunten uit testronde 9 oktober (#496): de CSV van een grafiek heet naar de titel van die grafiek in
  plaats van altijd `Grafiek_aangemaakt.csv`, en de hernoem- en verwijdericoontjes in de zijbalk staan in een smal
  venster altijd zichtbaar, ook met een muis.
- Elke CSV-export heet nu `<titel>_<dataset-id>.csv` (#533): de globale CSV-knop en "Tabel N als CSV" naar de
  catalogustitel van de dataset (`Mbo_studenten_naar_niveau_leerweg_herkomst_85354NED.csv` in plaats van
  `85354NED.csv`), de CSV van een grafiek naar de grafiektitel met het dataset-id erachter. Kent de catalogus de
  dataset niet, dan is het alleen het id; een grafiek zonder dataset houdt `<titel>.csv`.
- De rapportviewer is nooit meer een leeg vlak (#533): zolang een rapport rendert, staat de inhoud als bezig
  (`aria-busy`) naast de melding "Rapport wordt geladen…", en een rapport zonder inhoud zegt "Dit rapport heeft geen
  inhoud." in plaats van een wit kader.
- Blijft het kader van een rapport leeg, of geeft het na 15 seconden nog geen teken van leven, dan staat er tussen de
  titelbalk en het rapport "Zie je dit rapport niet? Download het als HTML." (#541), met een knop die hetzelfde
  bestand downloadt als "Download als HTML". Een rapport dat wel iets toont, krijgt de melding niet.
- De gesprekslijst in de zijbalk haalt alleen id, titel en tijdstip op, niet meer de volledige berichten met
  figuur-JSON van elk gesprek (#509); een gesprek haalt zijn berichten pas op bij het openen
  (`GET /api/conversations/{id}`), met "Openen…" in de lijst en een melding als dat mislukt. De lokale kopie
  van de lijst bevat geen berichten meer, zodat ze niet met het open gesprek om de localStorage-ruimte strijdt.
- Wifi uit en weer aan tijdens een vraag laat in de chat en de dashboardchat één verbinding over (#522): de
  melding "Verbinding herstellen..." verdwijnt zodra die open is, en het late sluiten van de oude verbinding
  breekt een nieuwe vraag niet meer af. Een stil weggevallen verbinding wordt na de hartslag meteen gemeld; een
  gezonde verbinding blijft staan als de server tot 5 s nodig heeft om een lopend antwoord te stoppen.
- Wie offline gaat, ziet in de chat en de dashboardmaker meteen "Je bent offline. Verbinding herstelt zodra je
  weer online bent.", ook als de verbinding dat zelf nog niet gemerkt heeft en ook midden in een vraag (#532).
  Die melding en "Verbinding herstellen..." staan in een live region die altijd klaarstaat, zodat een
  schermlezer ze aankondigt; in de dashboardmaker werden ze tot nu toe niet voorgelezen. Op een smal scherm
  loopt de tekst door op een tweede regel.
- Het invoergebied op een telefoon is flink lager (#527): "Exporteer gesprek" en "Genereer rapport"
  staan op één compacte rij in plaats van gestapeld, de paddings van invoerkader en footer zijn op
  mobiel terug, de tabbalk is iets lager (tap targets blijven ≥44px) en verdwijnt zolang het
  invoerveld focus heeft (toetsenbord open) — die hoogte gaat naar de berichten. Samen scheelt dat
  ruwweg 100px; met het toetsenbord open nog eens de hele tabbalk.
- Antwoorden staan niet meer in een bubbel (#525): de tekst van de assistent staat als lopende tekst op
  de paginagrond, alleen het bericht van de gebruiker houdt de blauwe bubbel. Op een telefoon verdwijnen
  ook de avatars en wordt de zijruimte kleiner, zodat een antwoord de volle schermbreedte krijgt; een
  foutmelding houdt haar eigen gekleurde kader.
- Houdt de controle een rapport tegen, dan staat er een vaste zin in gewone taal in plaats van de technische
  controlemelding met getallen (#515). Eronder staan twee knoppen: "Opnieuw proberen" maakt het rapport opnieuw,
  "Vraag opnieuw stellen" stelt de laatste vraag nog eens. Wat de controle vond, staat alleen in het log.
- Een vervolgvraag typen na het eerste antwoord liep traag, vooral met grafieken in het gesprek: elke toetsaanslag
  parseerde alle antwoorden opnieuw en tekende alle grafieken opnieuw. Het invoerveld bewaart nu zelf wat je typt,
  en een antwoord of grafiek wordt alleen opnieuw getekend als het zelf verandert. In een testgesprek met drie
  grafieken ging de scripttijd per toetsaanslag van 53 naar 2 ms (productiebouw, normale processorsnelheid).
- Zonder instelling in het profiel tonen de suggesties alleen algemene vragen over de open data, één of twee
  per categorie; een vraag over "onze instelling" eindigde daar in een scope-weigering. Met een profiel staat elke
  vraag er één keer, met de tekst voor de eigen sector. De uitvalvraag voor hbo en wo gaat over het
  diplomarendement uit de CBS-cohorten, de UWV-vraag staat er nog maar één keer, onder Arbeidsmarktmatch, en
  de herkomstvraag voor mbo noemt de woongemeente.
- De suggestievragen over de arbeidsmarkt beloven niet meer dat gediplomeerden "aansluiten" op vacatures:
  ze vragen naar de UWV-vacatures per provincie (momentopname mei 2023) en de landelijke ROA-prognose. De
  uitvalvraag gaat over landelijke uitval, want voor hbo en wo bestaat uitval niet per opleiding.
- De suggestievragen hangen af van de sector van de instelling in het profiel. De herkomstvraag staat alleen bij
  mbo, want alleen de mbo-bestanden kennen de woonplaats van studenten. Een universiteit wordt vergeleken met
  het wo als geheel in plaats van met haar provincie, waar ze meestal de enige is. Zonder bekende instelling
  staan alleen de vragen die voor elke sector te beantwoorden zijn.
- Onder elk dataantwoord staan vaste bouwstenen in een vaste volgorde: Citaties (hoeveel getallen, en hoeveel
  zonder vastgestelde herkomst), Telling, Export (de CSV-knoppen) en Bronnen, elk gevuld of met "n.v.t.". De
  bronnenlijst komt uit de stappen van het antwoord (titel, periode en dataset-ID per geladen dataset); de eigen
  Bronnen-sectie van het model vervalt. Kopiëren en de gespreksexport nemen de lijst mee.
- De titel van een rapport is de vraag van de gebruiker, met de instelling erachter; het model schrijft hem
  niet meer, dus vijf keer hetzelfde rapport heeft één titel.
- Eén redeneerkaart per antwoord in plaats van een kaart per stap.
- Een vraag tijdens een lopend antwoord krijgt een melding, de getypte tekst blijft staan.
- Een onbekend pad toont een 404-pagina; een uitgeschakelde dashboardroute meldt dat hij nog niet beschikbaar is.
- Hernoem- en verwijderknoppen hebben een `aria-label`.
- De technische key van een citatie (`data_key`) staat dichtgeklapt onder "Technische details", onderaan de uitleg.
- Stuit een antwoord na alle pogingen op de rate limit, dan blijven de al opgehaalde stappen in het
  gesprek; een nieuwe poging bouwt erop voort.

### MCP-server
- De catalogus is ook vanuit een MCP-client (Claude Desktop, Cursor, VS Code) te doorzoeken, zonder de
  chat-app: `mcp_server.py` biedt `search_catalog`, `dataset_details` en `dataset_counts` via stdio, met
  dezelfde schema's en dezelfde uitvoering als in de chat (scopegrens mbo/hbo/wo, bron-ID's, status per
  record). Optionele extra `mcp` (`uv sync --extra mcp`), niet in het image; geen sleutel nodig. De
  datatools blijven bij de chat (#41, stap 1). Zie `docs/mcp.md`.
- Elk resultaat van de MCP-server draagt een `bewijs`-blok (bron, dataset-ID, selectie, peildatum, catalogusversie,
  verwijzing; `maat` en `waarde` voor de datatools van #708) en een `vervolg` met een link naar de volledige app (#707).
  Bij een MCP-client schrijft het model van de client het antwoord en draaien de controles van de chat niet; zo blijft
  elk overgenomen gegeven herleidbaar. Tekst van de bronnen komt ontsmet mee (`[ ]` met een backslash, `< >` als
  entiteit), zodat een link of tag uit een beschrijving in de client niet actief wordt; een resultaat in gewone tekst
  staat als `melding` in hetzelfde JSON-object. Toolbeschrijvingen en instructies zeggen: "Noem geen getal dat niet in
  een toolresultaat staat." Nieuwe sleutels, geen breaking change; `APP_URL` kiest de omgeving (standaard playground).
- `docs/edugenai.md` beschrijft de geplande koppeling met EduGenAI (#710): wat hij wel en niet doet, waarom de
  betrouwbaarheid lager is dan in de eigen app (het model van EduGenAI schrijft het antwoord en onze controles draaien
  niet), welke claim we wel en niet doen, concepttekst voor label, beschrijving en persona (af te stemmen met Npuls,
  #711) en de gegevensstroom met bewaartermijnen voor de DPIA.

### Beheer
- Renovate stelt geen digest-pin meer voor het eigen image in `charts/onderwijsdata-chat/values.yaml` voor (#656): de
  lege `tag` is bewust, het chart-appVersion bepaalt de tag.
- `HEAD` op een pad van de app (`/`, `/login`, `/openapi.json`) antwoordt als `GET`: 200 met `text/html`, zonder
  body (#654). Het gaf een JSON-405, zodat de HEAD-respons `application/json` beloofde voor een pad dat HTML geeft.
  `HEAD` op `/health`, `/ready`, `/version` en alles onder `/api` blijft 405, zoals voorheen.
- Wekelijkse bron-ping in CI (#627): de geplande job `bron:ping` roept elke bron één keer aan door de toollaag van de
  chat (CBS, DUO, RIO en de GeoJSON van de kaart; `scripts/bronping.py`, zonder LLM en zonder testomgeving) en faalt
  zodra één bron niet antwoordt. RIO verwijderde API v2 op 19 oktober en dat viel pas op in een chatbeurt, omdat
  pytest de bronnen mockt en `/health` er geen toetst. Een geplande pipeline op `main` bouwt en rolt niets meer uit:
  elke regel op `main` sluit haar uit, ook die van de SBOM- en failure-jobs van de SDP-componenten.
- Afspraken voor de testomgeving (#488): een eigen account per tester en per auditspoor, geen persoonsgegevens in
  een vraag, en opruimen na een ronde (`docs/test-environment.md`). Een test toetst dat gesprekken, werkboeken,
  rapport- en antwoordfeedback en de CSV-export per account gescheiden zijn.
- De DUO-domeinregels staan in één bestand, `data/domeinregels.toml` (#363): de −1-sentinel, de correcties op
  kolombeschrijvingen, de ho-bestanden waarvan de plaats de vestiging is en de OPLEIDINGSVORM-codes. Elke regel
  heeft een id, een bron en een controledatum. Een databeheerder wijzigt een regel met een MR op dat bestand,
  zonder Python; de tests lopen vanzelf over elke regel en tonen dat de dataset en kolom in de gepinde catalogus
  staan en dat de regel in de tools zichtbaar is. Een nieuwe of gewijzigde kolomcorrectie of herkomstregel
  verandert de catalogus, dus hoort er een nieuwe meting van de retrieval-baseline in dezelfde MR. Een ongeldig
  bestand laadt niet, met een melding die de regel noemt, en de app start dan niet; zo weigert het laden ook een
  regeleinde of onzichtbaar teken in een tekst die de tools doorgeven (alleen de bron mag over meer regels
  lopen). Het gedrag van de chat verandert niet. Uitleg: `docs/domeinregels.md`.
- Feedback per antwoord (👍/👎) van een verwijderd gesprek hangt niet meer aan de gebruiker (#476, privacy M2):
  gesprek verwijderen zet in `answer_feedback` de gebruikersnaam op `verwijderd` en het gesprek-id op een willekeurige
  waarde (één per verwijderd gesprek). Oordeel, toelichting en trace blijven voor het team, ook in
  `scripts/antwoordfeedback.py`; het oordeel komt niet meer terug bij het oude gesprek-id. De 👎-vorm zegt wat er
  bewaard wordt. Feedback van gesprekken die al eerder zijn verwijderd, wordt bij de eerste start eenmalig op
  dezelfde manier ontkoppeld (`476_ontkoppel_feedback_zonder_gesprek`).
- De chat heeft een berichtlimiet (#444, SECURITY.md S5): `CHAT_RATE_LIMIT` verzoeken die het model kosten
  (vraag, verduidelijking, dashboard, rapport) per `CHAT_RATE_WINDOW_S` seconden, standaard 30 per 10 minuten,
  per gebruiker en zonder login per verbinding. Daarboven ziet de gebruiker "Te veel verzoeken in korte tijd.
  Probeer het over N seconden opnieuw." en start er geen modelaanroep; voorbeeldvragen tellen niet mee.
- De AST-controle van `run_analysis` weigert ook een stdlib-module die als attribuut van pandas of numpy te
  bereiken is (`pd.io.common.os`, `pd.compat.sys`, #443): `os.getpid()`, `os.getcwd()` en `os.environ` waren zo
  nog bereikbaar, al draait het script in een eigen proces zonder omgeving, netwerk of schrijfrechten. De
  beveiligingsdocumentatie beschrijft nu de twee lagen zoals ze zijn, inclusief wat de sandbox niet is (geen
  seccomp of container) en wat de pod-limieten moeten dragen. Dezelfde regel geldt nu ook in een string: pandas
  lost `@naam` in `df.query`/`df.eval` en elke naam in `pd.eval` op in de variabelen van het script, en
  `df.eval('@pd.io.common.os.getpid()')` gaf het pid, de werkmap en de (lege) omgeving van het kindproces terug.
  Zo'n expressie wordt op dezelfde tokens geweigerd; een `@variabele` of een kolomnaam in backticks blijft gewoon
  pandas. De testomgeving krijgt dezelfde pod-limieten als playground (2 GiB, 1 CPU): met de chartstandaard van
  1 GiB zou een script dat de 1 GiB van het kindproces benut de hele server laten stoppen.
- De SRAM-gebruikerscache (naam, e-mail, organisatie per ingelogde gebruiker, voor na een herlaad van de pagina)
  is begrensd (#487, privacy M4): een rij vervalt na `SESSION_MAX_HOURS` en boven duizend gebruikers gaat de
  langst niet gebruikte eruit. Eerder groeide ze tot een herstart. De keuze voor `sub` als sleutel en gehashte
  wachtwoorden blijft een besluit in #487.
- Rapporten en dashboards laden Plotly van de eigen server in plaats van `cdn.plot.ly` (#486, privacy M3/L1):
  een kijker stuurt geen IP, user-agent of referrer meer naar een Amerikaanse CDN. De gebundelde plotly.js
  wordt als asset uitgeleverd, nieuwe rapport-HTML verwijst daarnaar (één keer, in de head), al opgeslagen
  rapporten met de CDN-URL worden bij het tonen herschreven, en de download haalt diezelfde Plotly op en zet
  haar inline zoals al gebeurde. De CSP noemt geen CDN-hosts meer (`cdn.plot.ly`, `cdn.jsdelivr.net`); een
  test houdt dat zo.
- Log-hardening, vervolg op #475 (#502): foutregels van tools, het herladen, de sandboxcontrole, het dashboard
  en de provider-timeout noemen op WARNING en ERROR alleen het type en een kenmerk (`fout_len=… fout_hash=…`),
  de tekst staat op DEBUG; een dataset-ID dat het model opgeeft staat alleen letterlijk in het log als de
  catalogus het kent; elke logregel van een chatverbinding draagt een kort verbindings-ID (`verbinding=…`,
  in JSON als eigen veld), zodat de regels van één verbinding te koppelen zijn zonder gebruikersnaam of
  gespreks-ID; met `LOG_HASH_SECRET` is de hash in logregels een HMAC in plaats van een kale SHA-256.
- Log-hardening, restpunt van #502: de interne-foutregel (`log_interne_fout`) noemt op ERROR alleen het
  fout-ID, waar het misging, het type en een kenmerk (`fout_len=… fout_hash=…`); de traceback staat onder
  hetzelfde fout-ID op DEBUG. Het fout-ID dat de gebruiker ziet, blijft werken. De CBS-meldingen "… ophalen
  mislukt" (DataProperties, TableInfos, dimensies) noemen het type en een kenmerk in plaats van de fouttekst
  met de request-URL, en de sandbox-regel bij een script zonder uitkomst noemt de returncode en een kenmerk
  van stderr (`stderr_len=… stderr_hash=…`); de tekst zelf staat op DEBUG.
- Log-hardening, rapportregels van #502: een mislukt rapport logt op ERROR het fout-ID, het type en een kenmerk
  (`fout_len=… fout_hash=…`) in plaats van een traceback met de fouttekst, die modeluitvoer kan citeren; de
  traceback staat onder hetzelfde fout-ID op DEBUG. De melding "Sampling-ondersteuning … niet vast te stellen"
  noemt het type en een kenmerk in plaats van de providerfout. Tests houden elke INFO+-regel van het rapportpad
  vrij van vraag, antwoord, toolargumenten en fouttekst.
- Log-hardening, restpunt van #475/#502 (#580): een dataset-ID dat de catalogus niet kent, staat ook in de
  WARNING-regels van de scopegrens ("niet in de catalogus") en van `dataset_details` ("dataset_details miss")
  alleen als lengte en hash (`id_len=… id_hash=…`), niet letterlijk; een regeleinde in zo'n ID splitst de regel
  niet meer. Een bekend ID blijft letterlijk; de tekst richting het model is ongewijzigd.
- Restpunten van de robuustheidsronde van 16 oktober (#607). `GET /api/settings/config` (de modellijst) vraagt met
  inloggen aan een geldig token, zoals de andere `/api`-routes, en geeft anders 401; zonder inloggen blijft het
  voor `gast`. De loginpagina vraagt de lijst niet op. `POST /api/auth/refresh` antwoordt in het Nederlands ("Token
  ontbreekt", "Ongeldig of verlopen token" in plaats van Duitse meldingen), en een onbekend gesprek geeft "Gesprek
  niet gevonden". De CSV-export van een tabel en van een grafiek zet ook een `'` voor een cel, kolomnaam of
  reeksnaam die met een tab of een CR begint (OWASP, CSV-injectie), naast `= + - @` (#483); een cel met een CR
  staat tussen quotes, zodat ze geen rij splitst.
- Laatste Engelse foutmeldingen van de API (#637). Ongeldige invoer (een `limit` buiten 1–50, een lege titel,
  `POST /api/auth/refresh` zonder body) geeft 422 met één Nederlandse zin in `detail` in plaats van pydantic's lijst,
  die de verstuurde waarde herhaalde en "Field required" of "Input should …" zei. Een onbekende `/api`-route geeft 404
  "Niet gevonden" (was "Not Found"), een verkeerde methode 405 "Methode niet toegestaan" met de `Allow`-header. Geen
  melding noemt het pad of de invoer; wat een route zelf meldt ("Gesprek niet gevonden" en dergelijke) blijft gelijk.
  Een WebSocket-frame met een onbekende actie, zonder `action` of met een lijst als `action` krijgt direct een
  foutframe ("Onbekende actie. …") in plaats van stilte tot de time-out van de client; de verbinding blijft open.
- De datastore in het geheugen heeft een bovengrens (#13): `STORE_MAX_MB` (standaard 512). Daarboven gaan de
  langst niet gebruikte tabellen eruit, met hun metadata en onderdrukte-celtelling; het log noemt de key en de
  omvang. Een gesprek dat zo'n tabel nog nodig heeft, haalt haar uit zijn recept terug zoals na een herstart.
  Openbare brondata blijft gedeeld tussen sessies; lezen maakt een tabel weer de jongste.
- Databaseaanroepen van de REST-handlers (gesprekken, werkboeken, feedback, token verversen) en de
  readiness-check draaien in de threadpool in plaats van op de event loop (#508): een trage database
  zette tot nu toe elke lopende chat-stream van alle gebruikers stil. Postgres-verbindingen worden
  hergebruikt via een pool (`POSTGRES_POOL_SIZE`, standaard 8) in plaats van per aanroep geopend;
  SQLite houdt een verbinding per aanroep.
- `/version` noemt bij de package `onderwijsdata` onder `manifest` de meegebouwde CBS-catalogus (#370):
  `catalogusrevisie`, `consistent` (horen de geleverde bestanden bij dat manifest), `aantal`,
  `laatste_succesvolle_controle` en `versheid` (oudste controle, verouderde perioden en afleidingen).
- `/version` toont de release waarop de omgeving draait (de chartversie, dus de tag `X.Y.Z`) in plaats van de
  vaste waarde uit `pyproject.toml`. Het chart geeft die mee als `APP_VERSION`; op test is dat de prerelease van de
  main-build, lokaal valt het terug op `pyproject.toml`.
- Het log bevat op INFO en hoger geen vraag- of antwoordtekst meer: `RUN START`, `FINALE ANTWOORD`,
  `ANTWOORD INGEHOUDEN`, `ZELFCORRECTIE`, de controle-, zoek-, `CATALOGUS_GELADEN`/`CATALOGUS_AFWIJKING`-, rapport-,
  KPI- en `REPRODUCEER`-regels noemen model, lengte, een korte SHA-256-hash of de namen van de controles. De
  tekst zelf staat alleen op DEBUG. Het log valt buiten "gesprek verwijderen", dus wat de gebruiker typte bleef
  daar staan.
- `run_analysis` draait in een eigen proces zonder omgevingsvariabelen, netwerk, schrijfrechten of
  toegang tot bestanden buiten Python, met een harde time-out en geheugenlimiet. Een AST-controle
  (imports, dunders zoals `__globals__`, frame-attributen) vervangt de regex-lijst. `store_get` vraagt
  een letterlijke key.
- De `pytest`-job draait ook `ruff check`; de pipeline blokkeert op falende tests.
- Evaluatie-uitvoer staat niet meer in git.
- riodata is gepind op 0.3.1 (rio-onderwijsdata `c0b4bce`); `/version` noemt de meegebouwde catalogusrevisies.
- `/version` noemt onder `arbeidsmarkt` ook de dataversie van UWV (snapshots t/m 2023-05-16) en ROA (AIS 2030,
  editie 2025), uit de statische catalogus van riodata en zonder download.
- riodata is gepind op 0.5.0 (rio-onderwijsdata `f93defe`, de commit van tag `v0.5.0`): `duo.catalog()` en
  `duo.search()` pagineren over alle 56 DUO-datasets op CKAN (`search` gaf er hooguit 50), `duo.load` houdt de
  voorloopnul van codes als `GEMEENTENUMMER` (`0080`, niet 80), en de schema- en contractcorrecties uit de
  ketenaudit (A3-A6) zitten erin. ROA heet in `/version` nu "Edities 2025 en 2026 (2026 is de nieuwste;
  DataverseNL-release 2026-09-18). Prognoses tot 2030." in plaats van "Editie 2025". Een filter op zo'n code
  in `query_data` vraagt nu de tekst met voorloopnul (`"0363"`); `363` geeft 0 rijen en die suggestie. Omdat
  riodata nu elk bestand beschrijft, laat `dataset_details` bij zeven grote DUO-datasets (p01-p04,
  `instromende-mbo-studenten`, `studentprognoses-mbo-per-instelling` en `mbo-studenten-per-instelling`) de
  voorbeeldwaarden en zo nodig de kolomtypes weg, zodat het binnen het toolbudget van de chat blijft; de kolommen
  per bestand, de teldefinitie en de publicatieregels blijven staan.
- `CORS_ORIGINS` staat standaard dicht en weigert `*`; elke omgeving noemt alleen haar eigen host.
- `CORS_ORIGINS` weigert bij het opstarten ook een origin met een `*` erin, zoals `https://*.nl`: origins worden
  letterlijk vergeleken, dus zo'n patroon werkte nooit en faalde stil. De melding noemt de foute origin.
- De ongebruikte dependency `nh3` is verwijderd.
- Productie-manifest geauditeerd: de allowlist-middleware waar de ingress naar verwijst wordt meegeleverd,
  dashboards staan uit zoals op test, en productie draait één pod zolang data en limiters in het geheugen leven.
- `/ready` geeft bij een falende check (database of LLM-sleutels) HTTP 503 met een JSON-object, in plaats
  van 200 met een JSON-array. De readiness-probe van de chart gebruikt `/health` en merkt hier niets van.
- Een onbekend pad onder `/api` geeft een JSON-404 (`{"detail": "Not Found"}`) in plaats van de SPA met 200.
- Uitloggen trekt het token ook op de server in (`POST /api/auth/logout`, tabel `revoked_tokens`): REST, de
  chat-WebSocket, dashboard-refresh en verversen weigeren het daarna. Een token geldt nu 8 uur in plaats van
  24 (`SESSION_TTL_HOURS`) en verversen kan tot 24 uur na inloggen (`SESSION_MAX_HOURS`), niet meer onbeperkt.
  Wie met `CHAT_USERS` inlogt, moet na 8 uur opnieuw inloggen. Bestaande tokens blijven geldig tot hun vervaltijd.
- CSP `connect-src` staat alleen nog de eigen server toe (`'self'` plus de `wss://`-origin uit `SERVER_URL`) in plaats
  van WebSockets naar elke host (#506, SECURITY.md S13). Nieuwe CI-jobs `audit:python` (pip-audit op `uv.lock`) en
  `audit:npm` (npm audit, high) scannen de dependencies op `main` en in elke MR; informatief, ze blokkeren niets
  (SECURITY.md S12). De SDP-securitycomponent bleek alleen secret detection en SAST te draaien.
