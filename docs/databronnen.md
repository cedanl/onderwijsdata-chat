---
icon: lucide/database
---

# Databronnen

*Naslag voor ontwikkelaars en beheerders: clients, ID-contract, selectieregels en uitzonderingen per bron. Deze pagina staat niet op de documentatiesite, alleen in de repository. Wat een gebruiker per bron moet weten, staat in [Databronnen begrijpen](product/databronnen.md).*

De assistent haalt data op uit drie open bronnen: **CBS, DUO en RIO**. De juiste bron wordt automatisch gekozen op basis van je vraag.

**Vacatures** en **ROA** geeft de assistent als arbeidsmarkt-context bij een onderwijsvraag, met een eigen tool: landelijk of per provincie, niet per instelling. De actuele vacatures komen van CBS: [83599NED](#cbs-83599ned-openstaande-vacatures) landelijk of per provincie, en per bedrijfstak (`get_vacatures`) en [85081NED](#cbs-85081ned-ontstane-vacatures-per-beroep) per beroep (`get_ontstane_vacatures`); [UWV](#uwv-uitvoeringsinstituut-werknemersverzekeringen) (`get_uwv_vacatures`) is een archief van mei 2023. ROA voedt ook de [dashboards](dashboards.md); hun vacatures komen uit CBS 83599NED, niet meer van UWV.

---

## CBS — Centraal Bureau voor de Statistiek

**171 datasets** met statistische onderwijsdata over mbo, hbo en wo, waarvan twee met vacatures als arbeidsmarkt-context ([83599NED](#cbs-83599ned-openstaande-vacatures) en [85081NED](#cbs-85081ned-ontstane-vacatures-per-beroep)): aantallen studenten, diploma's, voortijdig schoolverlaters en meer, uitgesplitst naar diverse dimensies. Tabellen over po/vo, en tabellen over alle onderwijssoorten zonder sectorselectie, laadt de chat niet. Bij de VSV-tabellen over mbo én vo (waaronder `85368NED` en `85367NED`, naar leeftijd) laadt hij alleen de mbo-rijen; bij de woonregiotabellen over alle onderwijssoorten (`85701NED` studenten, `85702NED` gediplomeerden) alleen de rijen voor mbo, hbo en wo. Bij een doorstroomvraag die zelf het vo noemt, komen hun vo- en vavo-rijen erbij, als [vo-context voor vervolgonderwijs](#vo-context-voor-vervolgonderwijs). Die regio is waar de student woont, niet waar de instelling staat. Vier gearchiveerde vsv-tabellen geven historische trends in het mbo over 2004/'05-2017/'18: `71291ned` (migratieachtergrond), `71292ned` (onderwijssoort, met mbo-niveau, bol, bbl en extranei), `71293ned` (leeftijd) en `71294ned` (woonregio). Ook daarvan laadt de chat alleen de mbo-rijen, zonder vo-deel, ook bij een doorstroomvraag. De reeks eindigt in 2017/'18 (voorlopige cijfers) en CBS vult haar niet meer aan; 2012/'13 staat erin volgens de oude en de nieuwe methode. Ze tellen de voortijdig schoolverlaters in hun eigen onderzoekspopulatie, een andere populatie dan `85368NED` (in 2016/'17 in het mbo 487.310 tegen 395.090 leerlingen): plak de twee reeksen dus niet aan elkaar. Een domeinregel zegt dat aan het model (`dataset_details`) en in het Telling-blok onder het antwoord. `84312NED` geeft de mbo-studenten van Caribisch Nederland (Bonaire, Sint Eustatius en Saba); de tabel over po, vo en mbo samen (`84732NED`) laadt de chat niet. Negen tabellen over het vo (doorstroom, vo-leerlingen en -gediplomeerden, vo-cohorten, vavo en de terugkeer van voortijdig schoolverlaters) zijn [vo-context voor vervolgonderwijs](#vo-context-voor-vervolgonderwijs): de zoekfunctie toont ze alleen bij een vraag over het ho of over doorstroom uit het vo, en elke bronvermelding zegt "…, vo-context voor vervolgonderwijs". Ongeveer twee derde van de tabellen is gearchiveerd: CBS werkt ze niet meer bij. De zoekfunctie toont ze pas als er geen lopende tabel past, en de zoektreffer, het resultaat van `get_cbs_data` (`gearchiveerd`, `laatste_periode`), de Bronnen, de bronregel onder een rapportgrafiek en de kop van een CSV-export zeggen "…, gearchiveerd, laatste periode 2016/'17".

| Eigenschap | Details |
|------------|---------|
| Toegang | CBS Open Data OData API |
| Licentie | CC BY 4.0, voor alle CBS-tabellen ([copyright van CBS](https://www.cbs.nl/nl-nl/over-ons/website/copyright)); de catalogus noemt de licentie per tabel |
| Catalogus | [catalogus/cbs](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/) |
| Pakket | `onderwijsbronnen.cbs` (eerder het pakket `onderwijsdata`), in deze repo onder `packages/onderwijsbronnen`; de versie staat in `/version` onder `catalogus`, met de commit waaruit hij komt |
| Granulariteit | Nationaal, regionaal, per onderwijstype |
| Tijdreeksen | Beschikbaar voor de meeste datasets |
| Periode in de catalogus | Volgt de tabel zelf: `85776NED` (uitstromers ho; arbeidsmarktpositie na verlaten onderwijs) loopt 2006/'07-2023/'24 |

**Voorbeeldvragen:**
- *"Hoeveel studenten zaten er in 2022 in het mbo?"*
- *"Toon het aantal gediplomeerden in het mbo per jaar als grafiek."*
- *"Wat zijn de beschikbare dimensies in CBS dataset 85423NED?"*

---

## RIO — Register Instellingen en Opleidingen

**8 resources** uit het officiële register van erkende Nederlandse onderwijsinstellingen en hun aangeboden opleidingen. Registers over alle sectoren haalt de chat alleen op met een filter op mbo/hbo/wo; bestuur, instellingen en vestigingen van één instelling lopen via een vaste route.

| Eigenschap | Details |
|------------|---------|
| Toegang | RIO LOD (Linked Open Data) API v3 (`https://lod.onderwijsregistratie.nl/api/rio/v3`; v2 is op 19-10-2026 verwijderd) |
| Licentie | Onbekend: de LOD-API van DUO (`https://lod.onderwijsregistratie.nl/api/rio/v3`) heeft geen licentieverklaring die we hebben kunnen bevestigen; de CC0-verklaring van DUO geldt voor de open onderwijsdata op [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl/) |
| Catalogus | [catalogus/rio](https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/) |
| Pakket | `onderwijsbronnen.duo` en `onderwijsbronnen.rio` (eerder het pakket `riodata`), in deze repo onder `packages/onderwijsbronnen`; de versie staat in `/version` onder `catalogus`, met de commit waaruit hij komt |
| Inhoud | Instellingen, locaties, opleidingen, besturen |

**Beschikbare resources** (de namen van de RIO-API):

| Resource | Beschrijving | In de chat |
|----------|-------------|------------|
| `aangeboden-opleidingen` | Opleidingsaanbod per instelling en locatie | met `type` op een mbo/ho-waarde |
| `opleidingen`, `opleidingsfasen`, `opleidingsgroepen`, `opleidingsonderdelen` | De opleidingsstructuur | met `type` op een mbo/ho-waarde |
| `opleidingserkenningen`, `onderwijslicenties` | Erkenningen en licenties per opleiding | met `type` op een mbo/ho-waarde |
| `examenlicenties` | Examenlicenties (alleen mbo) | ja |
| `erkenningen` | Besturen, instellingen en vestigingen met hun erkenning | alleen via `get_rio_instelling` |
| `organisatorische-eenheden`, `onderwijslocaties` | Aanbieders en fysieke locaties | niet per sector te selecteren: niet |

Bij een doorstroomvraag die zelf het vo noemt, laten `aangeboden-opleidingen`, `opleidingen`, `opleidingserkenningen` en `onderwijslicenties` ook hun vo- en vavo-typen toe (`AANGEBODENVAVOOPLEIDING`, `VOOPLEIDING`, …), als [vo-context voor vervolgonderwijs](#vo-context-voor-vervolgonderwijs). Po- en (v)so-typen blijven dicht.

Sinds v3 heet het typefilter op elk register `type` (v2: `erkenningtype`, `opleidingseenheidtype`, …), en bestaan `aangeboden-opleiding-cohorten`, `contactadressen` en `onderwijslocatiegebruiken` alleen nog als sub-resource van een ander record, niet als lijst. De chat laadt ze daarom niet; de catalogus noemt ze wel.

### Fusies (RIO-overgangen)

RIO legt elke fusie en overdracht vast als instellingsrelatie `OVERGANG_VOLLEDIG` of `OVERGANG_GEDEELTELIJK`, van de oude
erkenning naar de nieuwe, met de dag van de overgang. Het DUO-register "Basisgegevens instellingen" voegt daar bij mbo,
hbo en wo niets aan toe (onderzoek 04-11-2026, no-go): de chat gebruikt alleen RIO.

- **Pakket:** `onderwijsbronnen.rio.opvolgers(brin, peildatum)` en `onderwijsbronnen.rio.voorgangers(brin, sinds)` volgen de overgangen, ook door
  een keten en veilig bij een cyclus, en geven altijd `datumGeldigOp` mee. Per stap: code, naam, volledig/gedeeltelijk en
  datum.
- **Oude naam of BRIN:** `get_rio_instelling("Friesland College")` of `get_rio_instelling("25LG")` geeft `status:
  opgegaan` met de vaste zin "Regionaal Opleidingen Centrum Friesland College (25LG) is per 1 augustus 2023 opgegaan in
  Firda (08PG) (volledige overgang)." Vindt de naam ook een actieve instelling (Regio College → Talland), dan komt de
  zin naast het overzicht. De zin staat ook onder het antwoord, in het Telling-blok. Een opgeheven po/vo-instelling
  krijgt geen zin.
- **Meerjarige DUO-reeks per instelling:** DUO rekent elke reeks om naar de huidige code. Firda telt in 2021 en 2022 dus
  ook Friesland College mee. Valt een fusie na de telling (1 oktober) van het eerste jaar en uiterlijk op die van het
  laatste, dan krijgt het Telling-blok de regel "Fusie bij Firda (08PG): DUO telt de jaren vóór de fusie (1 augustus
  2023) bij de huidige instelling (voorgangers: …)". In de reeksen 2021–2025 geldt dat voor vijf instellingen: Vonk, KW1C,
  Firda, Drenthe College Terra en Talland. Yuverta (fusie 1-8-2021) valt vóór de eerste telling.
  - Een voorganger uit po, vo of so (wet `WPO`, `WVO` of `WEC` in RIO, op de dag vóór de overgang) staat niet in de
    regel: een mbo- of ho-reeks van DUO telt die leerlingen niet. Landstede nam per 1-8-2025 Morgen College
    (02EX, vmbo) op en krijgt daarom geen regel. Een voorganger waarvan RIO de wet niet kent, blijft staan.
  - De selectie legt de regel vast bij het afleiden (`dekking.van`, `KeyMeta.fusies`), alleen bij DUO, minstens twee
    jaren en hooguit tien instellingen: een ranglijst van alle instellingen vraagt RIO niets.
  - De voorgangers per code staan een dag in de cache (`core/actualiteit.py`). Een fout komt niet in de cache; bij een
    storing komt er geen regel en een WARNING `FUSIES_ONBEKEND`, en het antwoord gaat gewoon door.
  - De bron-ping `rio-fusies` (`scripts/bronping.py`) bewaakt dat de vijf hun regel houden en dat Landstede haar
    vmbo-voorganger niet noemt.
- **Peildatum in het verleden:** `get_rio_instelling` leest de relaties en erkenningen met `datumGeldigOp`. "Friesland
  College" op 2022-10-01 vindt zo bestuur 40295 met 25LG, in plaats van "geen mbo-, hbo- of wo-instelling".

**Voorbeeldvragen:**
- *"Welke hbo-opleidingen biedt de Hogeschool Rotterdam aan?"*
- *"Hoeveel vestigingen heeft ROC Mondriaan?"*
- *"Hoeveel vestigingen had Friesland College?"* (opgegaan in Firda)

---

## DUO — Dienst Uitvoering Onderwijs

**16 open datasets** gepubliceerd door DUO over mbo, hbo en wo, inclusief prognoses, diplomering, instroom en adressen; één daarvan, de [studentenprognoses ho](#duo-studentenprognoses-hbo-en-wo-per-instelling), staat niet in CKAN maar als xlsx op duo.nl. DUO publiceert ook po-, so- en vo-bestanden; die vallen buiten het profiel van de chat, behalve `voprognoses`: [vo-context voor vervolgonderwijs](#vo-context-voor-vervolgonderwijs), net als de negen vo-tabellen van CBS.

| Eigenschap | Details |
|------------|---------|
| Toegang | CKAN-gebaseerde open data portal |
| Catalogus | [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl) |
| Formaten | Excel/CSV via CKAN |
| Dekking | MBO, HBO, WO |
| Licentie | CC0 1.0 (hieronder) |

**Licentie, voor elke DUO-bron:** CC0 1.0. DUO verklaart op
[Hergebruik open onderwijsdata](https://duo.nl/open_onderwijsdata/veelgestelde-vragen/hergebruik.jsp) dat op de open
onderwijsdata die DUO beschikbaar stelt een CC0-verklaring van toepassing is, met de Engelse Legal Code als leidend
(nagelezen 06-11-2026). Dat geldt voor de CKAN-portal onderwijsdata.duo.nl en voor de bestanden op
duo.nl/open_onderwijsdata (de indicatoren mbo, de financiën uit XBRL, de mbo-studenten per onderwijslocatie, de herkomst van eerstejaars, de studentenprognoses ho), ook als een bestand of pagina zelf geen licentie
noemt. Het CKAN-veld `license_id` zegt bij 51 van de 57 datasets `cc-by` en bij 6 niets; de app volgt de verklaring van
DUO zelf. Omdat de app bij elk antwoord DUO en de URL noemt, voldoet ze ook aan CC-BY. Een DUO-bestand als testfixture
in de repo (en dus op de publieke spiegel) valt onder dezelfde regel, met de URL in `tests/fixtures/gouden/bronnen.json`.

**Categorieën:**

| Categorie | Voorbeelden |
|-----------|------------|
| Prognoses | Studentprognoses mbo per instelling (`studentprognoses-mbo-per-instelling`); studentenprognoses hbo en wo per instelling (`studentenprognoses-ho`, xlsx buiten CKAN, [hieronder](#duo-studentenprognoses-hbo-en-wo-per-instelling)) |
| Diplomering | Geslaagden per opleiding, sector |
| Instroom | Eerstejaars (voor het eerst in het hoger onderwijs) |
| Adressen | Vestigingsadressen instellingen: `adressen_ho` en `adressen_mbo` hebben de besturen in bestand 0 en de instellingen (met BRIN) in bestand 1, de standaard zonder bestandskeuze |

**Bestandskeuze per instelling en jaar (ho):** de ho-datasets `p01hoinges`, `p02ho1ejrs`, `p03hoinschr` en
`p04hogdipl` hebben per sector (hbo, wo) drie bestanden met dezelfde telling en een andere uitsplitsing: inclusief
geslacht, inclusief opleidingsvorm en niveau opleiding. Elk bestand onderdrukt andere kleine aantallen als -1, dus een
totaal per instelling verschilt per bestand. De vaste maat in de chat (`get_maat`) en de dashboards
(`_load_ho_dataset` in `data/dashboards/duo_bronnen.py`) kiezen daarom per dataset, sector, instelling en jaar hetzelfde bestand, met
dezelfde functie (`tools/duo_bestandskeuze.kies_rijen`). De tiebreak:

1. het bestand met de minste onderdrukte cellen (-1) in de telkolom voor die instelling en dat jaar;
2. bij een gelijk aantal onderdrukte cellen het hoogste totaal (zonder de -1);
3. bij een nog gelijk totaal het bestand dat in de groep het eerst staat (`_GROEPEN`), zodat de keuze vastligt.

**Ondergrens van de selectie, niet van het bestand:** of het getal van `get_maat` een ondergrens is, volgt uit
de onderdrukte cellen in de selectie (instelling, jaar, vorm), niet uit die van het hele DUO-bestand. De melding van
`get_duo_data` telt de hele resource en gaat niet meer mee naar het antwoord. Valt er geen -1 in de selectie, dan zeggen
het resultaat (`databewerking`), het Telling-blok en de CSV "geen ondergrens (0 onderdrukte cellen in de selectie)";
anders noemen ze het aantal cellen en dat het totaal een ondergrens is. Eén regel voor alle drie:
`tools/ondergrens.selectieregels`. Ook de publicatieregel-telling gaat niet als selectiegetal door: het waargenomen
profiel (`publicatieregel_waargenomen`) telt het hele bestand, alle instellingen en jaren. In `get_maat` en de
MCP-tools heet het aantal -1-cellen daarom `cellen_min_een_hele_bestand`, met een `reikwijdte` die zegt dat het niet
over de selectie gaat; `get_duo_data` houdt `cellen_min_een`. De status en de melding van de publicatieregel blijven
gelijk.

Zonder instelling (landelijk) telt de keuze de onderdrukte cellen per jaar over alle instellingen samen. Het landelijke
totaal van het dashboard is de som per instelling, dus daar telt de keuze per instelling. Een bestand zonder rijen voor
die instelling en dat jaar doet niet mee; laadt een bestand niet, dan kiest `get_maat` uit de andere en noemt het onder
`bestandskeuze.niet_geladen`. Binnen één reeks kan het bestand per jaar wisselen: `get_maat` noemt dan het bestand per
schooljaar (`bestandskeuze.per_schooljaar`, en een regel in het Telling-blok alleen bij een getal uit de vaste maat:
noemt het antwoord alleen getallen uit een andere stap, zoals `query_data` op één bestand, dan staat de regel er
niet), het regiodashboard van een ho-instelling per reeks en jaar (`bestandskeuze`), en het bronblok van Mijn instelling (ho) elk bestand uit
`bestandskeuze`, per jaar als het bestand binnen een reeks wisselt; de andere dashboards noemen alleen de dataset. Een vorm (voltijd,
deeltijd, duaal) filtert op OPLEIDINGSVORM, die alleen het opleidingsvorm-bestand heeft: dan is dat het bestand. De
verdeling naar geslacht op het dashboard komt uit het geslacht-bestand, het enige met GESLACHT; haar som kan een paar
studenten van het totaal afwijken. Mbo (één bestand per instelling en leerweg) en de prognosebestanden vallen buiten
deze keuze. Eerder nam de chat het opleidingsvorm-bestand over alle jaren en telde het dashboard de twee
geslacht-bestanden: voor dezelfde instelling en hetzelfde jaar gaven ze een ander getal. Het eerste bestand van een
groep heet nog leidend: over alle jaren zijn daarin de minste cellen onderdrukt, en `get_duo_data` zonder resource
laadt het.

**Regio en nevenlocaties (mbo):** in de mbo-bestanden van DUO in CKAN (zoals mbo-studenten-per-instelling) bestaan
adressen en studentaantallen alleen per instelling (BRIN), met de plaats van de hoofdvestiging. Eén bron telt wel per
locatie: de [mbo-studenten per onderwijslocatie en onderwijsaanbieder](#duo-mbo-studenten-per-onderwijslocatie-en-onderwijsaanbieder)
(`get_mbo_studenten_locatie`), met hoofdinschrijvingen per locatie, zonder uitsplitsing naar opleiding. Zone.college (31JC) heeft zijn hoofdvestiging in Lochem en geeft 22 opleidingen in
Doetinchem, waar het Graafschap College (24ZZ) staat; het is geen vestiging van het Graafschap College. Filtert
`query_data` een mbo-bestand op de plaats, de gemeente, de provincie of de arbeidsmarktregio van de instelling
(`PLAATSNAAM INSTELLING`, `GEMEENTE INSTELLING`/`GEMEENTENUMMER INSTELLING`, `PROVINCIE INSTELLING`,
`ARBEIDSMARKTREGIO INSTELLING`) en blijft het resultaat per instelling (geen
aggregatie, of een groepering op `INSTELLINGSCODE` of `INSTELLINGSNAAM`), dan neemt de code ook de instellingen mee met
een onderwijslocatie in dat gebied (`tools/regiolocaties.py`). Het niveau volgt uit de kolom van het filter, niet uit
een vaste keuze. Een vaste regel in het Telling-blok noemt wie alleen zo meedoet, met de hoofdvestiging, en zegt dat
hun studentaantallen per instelling gelden en niet per locatie; de snippet herhaalt dezelfde selectie.

**`ARBEIDSMARKTREGIO INSTELLING`:** geen DUO-bestand heeft de arbeidsmarktregio van de instelling. De chat zet haar
erbij in dezelfde mbo-bestanden als `PROVINCIE INSTELLING` (`tools/instellingsprovincie.py`): de gemeente van de
hoofdvestiging (`GEMEENTENUMMER INSTELLING` als het bestand die heeft, anders het adres uit `adressen_mbo`) en de
CBS-indeling van `data/arbeidsmarktregio.py`, dezelfde als in het instellingsprofiel en voor ROA. Een gemeente zonder
regio blijft leeg. Op 05-11-2026 kregen alle 55 instellingen van mbo-studenten-per-instelling een regio (28 regio's).
De snippet zet de kolom op dezelfde manier, met de CBS-tabel via `onderwijsbronnen.cbs.data`.

**Totalen blijven bij de hoofdvestiging** in deze mbo-bestanden per instelling. Een som over de instellingen heen
(bijvoorbeeld per jaar) telt alleen de instellingen met hun hoofdvestiging in het gebied, zoals eerder: anders telde een instelling met één locatie in het
gebied met al haar studenten mee (Gelderland 2025: 53.761 werd 104.040, met KW1C, Landstede en Yuverta). Een lezing in
de toolresponse zegt hoeveel instellingen met alleen een onderwijslocatie in het gebied niet in het totaal zitten; die
telling gebruikt dezelfde dagcache als de vergelijking per instelling. Deze grens geldt niet voor
`get_mbo_studenten_locatie`: die telt de hoofdinschrijvingen op de locaties in het gebied zelf, ook van een instelling
met haar hoofdvestiging elders. Die twee tellingen mengt de app niet: een locatietelling is geen instellingstotaal.

- **Locaties:** `mbo_opleidingsaanbod`, DUO's dagelijkse export van het RIO-aanbod per onderwijslocatie (plaats en
  aanbieder, `ONDERWIJSAANBIEDERID`). RIO zelf filtert locaties niet op plaats: de lijst telt 13.655 locaties in pagina's
  van 100. De plaatsnamen zijn die van RIO (nagegaan voor alle 570 mbo-locaties). Een opleiding in dit bestand is één
  `ERKENDEOPLEIDINGSCODE` (crebo) met `OPLEIDINGSEENHEID_TYPE` = `MBOKWALIFICATIE`; het niveau komt uit `MBONIVEAU`, en
  een rij is één aangeboden opleiding per locatie en leerweg (`AANGEBODEN_OPLEIDINGCODE`). Unieke namen of eigen namen
  tellen geeft een ander getal. Die telregel staat in `data/domeinregels.toml`, want de DUO-metadata noemt geen
  teleenheid; hij staat onder het antwoord in het Telling-blok en in `dataset_details`.
- **Aanbieder → BRIN:** RIO, `/erkenningen/{brin}/organisatorische-eenheden` (`onderwijsbronnen.rio.onderwijsaanbieders`), voor
  alle instellingen in het bestand in één lading. De andere routes in RIO zijn niet bruikbaar (05-11-2026): de
  locatiegebruiken dragen bij 459 van de 570 mbo-locaties geen erkenning, `/organisatorische-eenheden/{aanbieder}/erkenningen`
  gaf HTTP 500 voor 23 van de 407 aanbieders (Summa College, Koning Willem I College) en
  `/erkenningen/{vestiging}/onderwijslocatiegebruiken` mist de locatie van Zone.college in Doetinchem.
- **Gemeente en provincie** van een woonplaats: CBS "Woonplaatsen in Nederland 2026" (86312NED,
  `data/woonplaatsen.json`, ververs met `scripts/refresh_woonplaatsen.py`). Een woonplaatsnaam in meer gemeenten (Velp:
  Rheden en Land van Cuijk; ook Hoorn en Beek) krijgt geen gemeente: zo'n locatie telt alleen als het filter op de
  plaats staat.
- **Arbeidsmarktregio** van een locatie: de gemeente uit de woonplaats, dan de CBS-indeling gemeente → arbeidsmarktregio
  van `data/arbeidsmarktregio.py` (86247NED, "Gebieden in Nederland 2026", de 35 regio's van UWV en ROA).
- Beide bronnen staan een dag in de cache. Een storing geeft geen extra instellingen, geen regel en een WARNING
  (`REGIOLOCATIES_ONBEKEND`).

Bekende grenzen: de locaties zijn die van het huidige aanbod, ook bij een reeks over eerdere jaren. Op 05-11-2026 koppelden
486 van de 570 mbo-locaties aan een van de 55 instellingen in mbo-studenten-per-instelling; de rest zijn vooral
niet-bekostigde aanbieders, en aanbieders die RIO nog onder een opgeheven instelling of een eigen bestuur voert (de
Zaanse locaties van het Regio College, nu Talland; de Kop van Noord-Holland, nu Vonk). Een selectie die het model met
`run_analysis` zelf op regio maakt, gaat er buiten om. Het dashboard "mijn instelling" kiest zijn peers nog op het
adres van de hoofdvestiging.

**Twee-stap patroon:**
DUO-data wordt in twee stappen geladen: eerst `get_duo_data` (schema + preview), dan `query_data` (gefilterde rijen). Eenmaal geladen data wordt hergebruikt binnen een gesprek via de sessiecache.

**Diploma's na 3 jaar per eerstejaars (mbo):** de verhouding van het dashboard Mijn instelling, uit `instromende-mbo-studenten` en `gediplomeerde-mbo-studenten`, haalt de chat zonder deze twee stappen met `get_rendement_mbo`: dezelfde lader, cijfers en definitie als het dashboard (zie [Tools](tools.md#get_rendement_mbo) en [Dashboards](dashboards.md#diplomas-na-3-jaar-per-eerstejaars-mbo-en-geen-rendement-bij-hbo-en-wo)).

**Voorbeeldvragen:**
- *"Laad de dataset over studentprognoses MBO en maak een trendgrafiek."*
- *"Hoeveel studenten verwacht DUO in 2030 bij de Universiteit Utrecht?"*
- *"Vergelijk de diplomering in de sector techniek voor 2020-2023."*

### DUO — studentenprognoses hbo en wo per instelling

DUO publiceert op de pagina
[Aantallen en prognoses ho](https://duo.nl/open_onderwijsdata/hoger-onderwijs/aantal-studenten/prognose-studenten-ho.jsp)
één bestand per editie: [`studentenprognoses-2026.xlsx`](https://duo.nl/open_onderwijsdata/images/studentenprognoses-2026.xlsx)
(9 MB). Geen CKAN-dataset; in de catalogus als `duo:studentenprognoses-ho`, in het pakket
`onderwijsbronnen.duo.studentenprognoses_ho`. In de chat laadt `get_duo_data("studentenprognoses-ho")` het als elke
DUO-dataset (één bestand, resource 0), en lopen `query_data`, grafiek, CSV en snippet mee.

- **Wat:** per hbo- en wo-instelling en jaar het aantal studenten (`INGESCHREVENEN_HO`), de instroom (`INSTROOM_HO`,
  `INSTROOM_RR`, `INSTROOM_THO_NW`), tweedejaars en hogerejaars. De lader leest alleen het tabblad `i` (per instelling):
  DUO raadt het grootste aggregatieniveau aan, omdat kleine aantallen op de fijnere tabbladen (vestiging, herkomst,
  soort en type ho, opleidingsvorm) vaker gemaskeerd zijn.
- **Telling of prognose:** de kolom `TELLING_OF_PROGNOSE` zegt per rij `Telling` (2018-2025, uit het 1-cijferbestand ho)
  of `Prognose` (2026-2039), zoals de bron het aangeeft (kolom `status`: realisatie of prognose). Een prognose is de
  instellingsprognose van DUO: een verdeling van de Referentieramingen van OCW (RR2026) over de instellingen, met de
  bevolkingsprognose Primos, beleidsarm. Een prognose is geen telling. Het resultaat van `get_duo_data` (blok
  `prognose`), elke selectie van `query_data` (`databewerking`), de CSV-export en elke bronregel zeggen dat; de bronregel
  met het etiket "tellingen en prognoses; een prognose is een raming op basis van de Referentieramingen van OCW, geen
  telling". Prognosecijfers hebben decimalen; de app rondt ze af op hele personen (`duo.PROGNOSE_NOOT`), `compute_kpi`
  rekent met de onafgeronde waarden.
- **Definities** (tabblad "Gebruik van dit bestand"): ingeschrevenen zijn hoofdinschrijvingen in het domein ho, ieder
  natuurlijk persoon één keer; `INSTROOM_HO` is voor het eerst ingeschreven in het ho; `INSTROOM_RR` is de instroom
  volgens de Referentieraming (wisselen van onderwijscategorie, niet de gewone eerstejaars); de `_THO_NW`-kolommen
  tellen binnen de combinatie van type ho (ad, ba, ma) en soort ho (hbo, wo). `JAAR` is het jaar van de peildatum 1
  oktober (2025 = studiejaar 2025/2026). Elke kolom heeft haar definitie in de catalogus (`_kolomdefinities`).
- **Scope:** alleen hbo en wo. Een zoekvraag die alleen het mbo noemt, krijgt dit bestand niet (de mbo-prognoses staan
  in `studentprognoses-mbo-per-instelling`).
- **Actualiteit:** editie 2026, peildatum 1 oktober 2025 (de laatste telling), gepubliceerd 29 april 2026,
  prognoseversie 2026.1. DUO ververst het bestand elk jaar; een nieuwe editie krijgt een nieuw jaartal in de naam.
  Prognoses uit eerdere jaren geeft DUO alleen op aanvraag.
- **Beveiliging:** een telling van 1 tot en met 4 staat er als `<5` (de toelichting in het bestand noemt 1 tot en met
  5); de lader maakt er -1 van, zoals de CKAN-bestanden van DUO, en de app sluit die cel uit (een som erover is een
  ondergrens). Op het tabblad per instelling zijn het 7 cellen, alle bij kleine instellingen. Prognoses zijn niet
  gemaskeerd.
- **Bekende beperkingen:** alleen per instelling, niet per opleiding. Instellingen staan met hun actuele BRIN (bij een
  fusie omgerekend) en hun naam in RIO; koppel op de code, een naam kan afwijken van andere bronnen. Een onbekende kop,
  status of tekst in een getalcel geeft een foutmelding zonder cijfers.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); de pagina
  noemt zelf geen licentie. De testfixture `tests/fixtures/gouden/duo-studentenprognoses-ho-2026.xlsx` is een fragment
  van het bestand (drie instellingen), met de URL in `tests/fixtures/gouden/bronnen.json`.
- **Nieuwe editie:** `bron:ping` (`duo-studentenprognoses-ho`) leest dagelijks de pagina en het nieuwste bestand door
  dezelfde parser. Ze wordt rood bij een nieuwe bestandsnaam, publicatiedatum of prognoseversie, een andere peildatum,
  andere tel- of prognosejaren, een nieuw tabblad of te weinig rijen. De broncontrole van CKAN (`rio:broncontrole`)
  ziet dit bestand niet.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Studenten hbo en wo per instelling en jaar: tellingen 2018-2025, prognoses 2026-2039 |
| Formaat | xlsx, één bestand per editie; de chat leest tabblad `i` |
| Koppeling | `INSTELLINGSCODE` (BRIN), `JAAR` (peildatum 1 oktober) |

---

## Vo-context voor vervolgonderwijs

De chat werkt voor mbo, hbo en wo; po, so en vo vallen buiten het profiel. Daarop is één uitzondering: negen CBS-tabellen en één DUO-dataset over het vo geven context bij een vraag over vervolgonderwijs, zoals wie er vanuit het vo naar het mbo, hbo of wo doorstroomt of kan doorstromen.

| Dataset | Wat | Periode |
|---------|-----|---------|
| `85566NED` (CBS) | Doorstroom en uitstroom uit vo en vso | 2010/'11 naar 2011/'12 t/m 2024/'25 naar 2025/'26 |
| `85380NED` (CBS) | Vo-leerlingen per onderwijssoort, leerjaar en woonregio (landsdeel, provincie en de vier grootste gemeenten, geen gemeenteniveau) | 2011/'12-2025/'26 |
| `85379NED` (CBS) | Vo-leerlingen per onderwijssoort in detail (vmbo-leerweg), leerjaar en herkomst | 2011/'12-2025/'26 |
| `85381NED` (CBS) | Vo-gediplomeerden naar onderwijssoort en herkomst | 2011/'12-2024/'25 |
| `85382NED` (CBS) | Vo-gediplomeerden naar woonregio (landsdeel, provincie en de vier grootste gemeenten, geen gemeenteniveau) | 2011/'12-2024/'25 |
| `85534NED` (CBS) | Vo-cohorten: hoogst behaald diploma en onderwijspositie op een later peilmoment | 2008, 2010, 2012, 2014, 2016, 2018, 2020 |
| `85328NED` (CBS) | Vavo-gediplomeerden naar onderwijssoort | 2006/'07 - 2024/'25 |
| `85329NED` (CBS) | Vavo-deelnemers naar onderwijssoort | 2006/'07 - 2025/'26 |
| `85948NED` (CBS) | Terugkeer in het onderwijs van voortijdig schoolverlaters uit vo en mbo | 2007/'08-2022/'23 |
| `voprognoses` (DUO) | Leerlingenprognose vo per instelling, onderwijsniveau en jaar (geen leerjaar) | 2024-2043 |

- **Alleen bij een vraag over vervolgonderwijs.** De zoekfunctie toont deze tien alleen als de vraag van de gebruiker het hoger onderwijs noemt (hbo, wo, ho, hoger onderwijs, hogeschool, universiteit), of een vo-niveau (vmbo, havo, vwo, vo, vavo, voortgezet onderwijs, middelbare school, havisten) samen met het mbo, een doorstroomwoord (doorstroom, stromen door, uitstroom, vervolgonderwijs, vervolgopleiding, na het examen, na hun diploma) of een instroomwoord (instroom, eerstejaars, aankomende, toekomstige of potentiële studenten: de bovenbouw als voorspeller van de ho-instroom; instroom binnen het vo zoals "instroom in de havo", "instroom vmbo" of "eerstejaars op het vwo" telt niet), of voortijdig schoolverlaters die terugkeren in het onderwijs. Code beslist dat (`ho_markers.opent_vo_context`), op de vraag van de gebruiker (bij een keuze op een verduidelijkingsvraag samen met de vraag die ze afbakent), niet op de zoekterm die het model meegeeft. Een keuze op een kaart uit code telt niet mee: "Landelijk: mbo, hbo en wo samen" op de afbakeningskaart is tekst van code en opent de poort niet. Buiten de chat (MCP) is er geen gebruikersvraag en beslist de zoekterm. Zie [`search_catalog`](tools.md#search_catalog).
- **Voorbeelden.** Wel: "Hoeveel vmbo-leerlingen stromen door naar het mbo?", "Waar gaan havo-leerlingen heen na hun diploma?", "Hoeveel voortijdig schoolverlaters keren terug in het onderwijs?". Niet: "Hoeveel leerlingen zitten er op het vwo in Utrecht?" (een losse vo-vraag krijgt de vaste scope-uitleg) en "Hoeveel mbo-studenten per instelling?" (het mbo zonder vo-niveau).
- **Toelating tot een ho-opleiding.** Een vraag naar de toelatingseisen van een ho-opleiding met havo of vwo als vooropleiding ("Welk profiel heb ik met havo nodig voor Verpleegkunde?", "Kan ik met een havo-diploma naar Geneeskunde?") krijgt niet de vaste scope-uitleg (`ho_markers.TOELATING_HO` in `agent/po_vraag.py`): het vo-niveau is dan de vooropleiding, geen vo-data, en de eisen komen uit de Studiekeuzedatabase (weergave `toelating`). Die vraag opent de vo-context niet. Een los toelatingswoord of een losse graad telt niet: "Hoeveel leerlingen worden toegelaten tot het vwo?", "…een vwo-advies na de toelatingstoets?" en "Hoeveel leraren in het vo hebben een master?" krijgen de scope-uitleg. Het telt alleen als havo of vwo de vooropleiding is met een doel ("met havo … nodig/naar/toegelaten/studeren"), als een opleiding of studie het doel is ("voor de bachelor Psychologie"), bij een toelatingseis voor iets anders dan een vo-niveau, of bij numerus fixus en associate degree; een vo-doel ("naar/tot het vwo") sluit uit.
- **Altijd met label.** Elke zoektreffer en elke bronvermelding (de Bronnen, de bronregel onder een rapportgrafiek, de kop van een CSV-export) noemt ze "vo-context voor vervolgonderwijs": het gaat om leerlingen in het voortgezet onderwijs, vavo-deelnemers of schoolverlaters, niet om mbo- of ho-studenten.
- **Het vo-deel van gemengde bronnen.** De VSV-tabellen `85368NED`/`85367NED` en de woonregiotabellen `85701NED`/`85702NED` laden hun vo- en vavo-rijen erbij, en de RIO-registers met een typefilter laten hun vo- en vavo-typen toe, maar alleen als de vraag de vo-context opent én zelf een vo-niveau of voortijdig schoolverlaters noemt, zonder po of (v)so (`ho_markers.vo_deel_poort`). Wel: "Hoeveel vo-leerlingen worden voortijdig schoolverlater en hoeveel daarvan in het mbo?", "Hoeveel havisten en vwo'ers in Utrecht stromen door naar het hbo?", "Welke vavo-opleidingen bieden roc's in Utrecht aan?". Niet: "Hoeveel mbo-studenten verlaten voortijdig de school?", en ook niet "Hoeveel hbo-studenten wonen er in Utrecht?": die opent de zoekpoort, maar zonder vo-niveau zouden vo-leerlingen tussen de studenten komen. De totalen over vo en mbo samen ("Totaal onderwijs") en de po- en (v)so-rijen blijven weg. De bronregel noemt het deel per lading: "…, alleen mbo en vo (vo-context voor vervolgonderwijs)" bij CBS, "…, vo-context voor vervolgonderwijs" bij een RIO-pagina met een vo-type; een eerdere lading houdt haar bronregel, ook als een latere beurt dezelfde tabel anders laadt.
- **Inspectieoordelen van vo-scholen.** Achter dezelfde poort (`vo_deel_poort`) geeft `get_inspectieoordeel_vo` de oordelen van de Inspectie per afdeling (vmbo, havo, vwo, pro) van de vo-scholen in één gemeente, met het etiket "vo-context voor vervolgonderwijs" in het resultaat, de bronregel en de Bronnen. Wel: "Hoe beoordeelt de inspectie de havo/vwo-afdelingen van de scholen waar onze eerstejaars hbo vandaan komen in Utrecht?". Niet: "Wat is het inspectieoordeel van ROC Midden Nederland?" (daarvoor is `get_inspectieoordeel`), "Hoe beoordeelt de inspectie de havo-afdelingen in Utrecht?" en een vraag over één vo-school, die het vaste vo-antwoord krijgt. Zie [Onderwijsinspectie — oordelen per vo-school](#onderwijsinspectie-oordelen-per-vo-school-vo-context).
- **Verder geen po, so of vo.** Alle andere po-, so- en vo-bronnen blijven buiten het profiel, ook met een dataset-ID uit de vraag: de gearchiveerde CBS-reeksen (zoals `80040ned`-`80043ned`), de DUO-bestanden t/m 2019 (`01/02voins-v1`, `03/04_voex-v1`), `06_vomtgo`, `adressen_vo` en alles over po en (v)so. Ze komen pas mee als een echte vraag erom vraagt.

**Grenzen.** De uitzondering is minder streng dan ze klinkt:

- **Een vervolgvraag zonder eigen woord blijft dicht.** "En voor het vwo?" na een doorstroomvraag noemt zelf geen ho en geen doorstroom; de poort kijkt alleen naar de vraag van deze beurt.
- **Een ho-vraag opent alles.** Wie het ho noemt, krijgt de hele vo-context, ook als de vraag niet over doorstroom gaat. Daarom staat `adressen_vo` er niet in: bij "Wat is het adres van de Hogeschool Utrecht?" kwam hij op rang 3.
- **Doorstroom binnen het vo telt niet**, als de vraag het doel noemt ("van het vmbo naar de havo"). Zonder doel ("Hoeveel vo-leerlingen stromen door?") gaat de poort wel open.
- **Een vo-school blijft dicht.** Een vraag over één vo-school ("het Erasmus Gymnasium") krijgt het vaste vo-antwoord, ook met een doorstroomwoord: er is geen doorstroom per school in deze set.
- **`85566NED` vindt trefwoorden, geen volzin.** De catalogus noemt zijn onderwijstype "VO", niet vmbo, havo of vwo; een een vo-schoolsoort het onderwijstype van een vo-contextrecord, zodat hij bij "doorstroom vmbo mbo" en "doorstroom vwo wo" op rang 4 staat en bij "havo doorstroom vervolgonderwijs" op rang 2. Met de volzin ("Hoeveel vmbo-leerlingen stromen door naar het mbo?") staat hij nog buiten de top 15: "vmbo-leerlingen" en "stromen door" raken hem niet. Een tabel over vo en mbo samen krijgt die schoolsoorten niet.
- **Een dataset-ID laadt zonder poort.** De poort zit alleen in het zoeken: met een van deze tien ID's (`dataset_details`, `get_cbs_data`, `get_duo_data`) laadt de chat de data ook zonder doorstroomvraag.
- **Alle vo-rijen in de vo-tabellen.** De vo-tabellen krijgen geen sectorselectie: ze laden al hun rijen (bij `85566NED` ook vso, bij `85948NED` ook de mbo-kolommen).
- **Het vo-deel van een gemengde bron alleen in de chat.** Buiten de chat (MCP, evals) is er geen gebruikersvraag; daar laden de gemengde CBS-tabellen alleen hun mbo/hbo/wo-rijen en weigeren de RIO-registers een vo-type, ook met een dataset-ID. Een herlaadrecept onthoudt wel of een lading het vo-deel had.
- **Een vervolgvraag zonder vo-niveau laadt geen vo-rijen.** "En per gemeente?" na een doorstroomvraag noemt zelf geen vo: de poort kijkt naar de vraag van deze beurt, net als de zoekpoort.
- **RIO geeft geen aantallen.** Het vavo-aanbod van een roc komt uit één pagina van het register, zonder totaal; vavo-deelnemers tellen doet `85329NED`. De retrieval-baseline vindt `aangeboden-opleidingen` bij "vavo opleidingsaanbod" op rang 4, met de vraag zelf niet in de top 15 (mbo-32).

---

## ROA — Landelijk referentiekader arbeidsmarkt

**ROA-data** biedt landelijke referentiewaarden voor de aansluiting tussen onderwijs en arbeidsmarkt. In de chat via `get_roa_benchmark`: schoolverlatersinformatie (SIS, alleen landelijk) en de prognose tot 2030 (ITA-typering, baanopeningen, uitbreidings- en vervangingsvraag en instroom van schoolverlaters, met aantallen en percentages van de werkgelegenheid waar ROA ze geeft) per opleidingsniveau (mbo2-4, bachelor, master) of opleidingssector, landelijk of per arbeidsmarktregio of provincie. Het resultaat noemt per onderdeel de regio waar de cijfers vandaan komen. Ook gebruikt in het regiodashboard.

**Mbo-opleidingen.** Voor Mbo2-4 heeft de bron naast de 12 sectoren ook 18 subsectoren en 45 opleidingstypen (AIS 2030, editie 2026), en `sector` van `get_roa_benchmark` neemt elk van die namen zoals ROA ze spelt; hoofdletters, koppeltekens en dubbele spaties doen er niet toe (`Mbo4 - ICT- en mediabeheer` is `Mbo4 - ict- en mediabeheer`), net als bij `regio` (`Groot-Amsterdam` is `Groot Amsterdam`). Passen er zo twee namen die alleen in koppeltekens verschillen, dan wint de exacte en raadt de tool anders niet. Voorbeelden: `Mbo4 - handel, ondernemerschap, transport en logistiek` (subsector) of `Mbo4 - verpleegkunde en medische ondersteuning` (type). De subsector heeft de prognose ook per arbeidsmarktregio en provincie: per regio geeft de tool de ITA-typering, en de uitbreidingsvraag, de vervangingsvraag en de instroom van schoolverlaters als percentage van de werkgelegenheid tot 2030 en per jaar (de bronkolommen `totaal6jrperc` en `gemjaarlijksperc`; aantallen heeft ROA voor deze onderwerpen alleen landelijk). Voor `Mbo4 - handel, ondernemerschap, transport en logistiek` in Rijnmond is dat ITA "slecht", een uitbreidingsvraag van 1%, een vervangingsvraag van 14% en een instroom van 34% van de werkgelegenheid tot 2030. Het opleidingstype is alleen landelijk: met een regio geeft de tool dan de landelijke cijfers, met `herkomst` Nederland en de melding "Opleidingstype alleen landelijk". Een naam die in meer lagen staat (zo zijn de vier Mbo2-sectoren ook subsector en type, met dezelfde cijfers) leest de tool in de fijnste laag; met een regio in de fijnste laag die ROA per regio heeft. Een onbekende naam geeft de sectoren, subsectoren en typen per mbo-niveau. Mbo-opleidingen (crebo) koppelt de app niet aan een ROA-categorie: de bron heeft die koppeling niet.

**Welke editie.** Dashboards (Arbeidsmarkt, Mijn instelling), `get_roa_benchmark` en de snippet laden het arbeidsmarktbestand dat de catalogus van `onderwijsbronnen` (`roa_resources.json`) als `meest_recente_editie` markeert: nu `arbeidsmarkt_editie2026`, editie 2026 (`roa_bestand` in `data/arbeidsmarkt.py`). Eerder laadden ze `arbeidsmarkt`, editie 2025, terwijl de catalogus 2026 als nieuwste noemde. Er is geen pin: een bewuste pin op een oudere editie staat in `ROA_PIN` met de reden in `ROA_PIN_REDEN`, en hoort dan hier met die reden; `tests/test_roa_editie.py` faalt als de app een oudere editie laadt dan de nieuwste zonder zo'n pin. De thema's komen uit het geladen bestand, niet uit vaste tekst: editie 2025 heeft "Schoolverlatersinformatie (SIS 2024)" en "Risicoindicatoren en arbeidsmarktprognoses tot 2030", editie 2026 "(SIS 2025)" en "…tot 2030, actualisering". Een bestand zonder herkend SIS- of prognosethema is een fout (`RoaThemaOnbekend`), geen lege tabel: het dashboard noemt het onderdeel dan als niet beschikbaar. Het bronblok van de dashboards, de bronregel in de chat ("editie 2026, SIS 2025, versie v20260901") en het venster Databronnen (via `/api/version`) noemen dezelfde editie en hetzelfde SIS-jaar. Editie 2026 verschuift cijfers: zo is de prognose voor bachelors landelijk "redelijk" (editie 2025: "matig").

**Hbo- en wo-opleidingen.** ROA deelt de opleidingen in naar ONR2019: niveau (Bachelor, "Master, doctor"), sector, subsector en opleidingstype. In AIS 2030 (editie 2026) staan voor het ho 8 bachelor- en 7 master-subsectoren, ook per arbeidsmarktregio en provincie (de prognose, als typering en als percentage van de werkgelegenheid), en 26 bachelor- en 21 master-opleidingstypen, alleen landelijk. De code in de kolom `waarde` geeft de hiërarchie: subsector 32120, haar typen 32121-32123. Met het argument `onderdeel` (het DUO-onderdeel, zoals `GEDRAG_EN_MAATSCHAPPIJ`) geeft de tool naast de ho-niveaus de gekoppelde subsector (of sector) voor de regio en de opleidingstypen eronder, landelijk.

- **De koppeling is een tabel van de app**, geen indeling van DUO of ROA: `data/roa_koppeling.py`. Ze is gemeten op de ISCED-rubrieken van de erkende opleidingen in DUO (`overzicht-erkenningen-ho`, 05-11-2026): een onderdeel hoort bij een subsector als ten hoogste 20% van zijn opleidingen aantoonbaar elders valt, anders bij de sector erboven, anders nergens. Op beide niveaus gekoppeld: Gezondheidszorg, Landbouw en natuurlijke omgeving, Onderwijs, Recht (ook op type: recht), Taal en cultuur en Techniek. Economie koppelt bij de master aan een subsector, bij de bachelor alleen aan de sector (logistiek, horeca en toerisme vallen bij ROA onder dienstverlening). Gedrag en maatschappij koppelt alleen bij de master. Natuur (informatica en kunstmatige intelligentie vallen bij ROA onder techniek en ict) en Sectoroverstijgend koppelen niet. Per niveau staat in het resultaat hoeveel opleidingen elders vallen.
- **Wat de bron niet kan, zegt de tool zelf:** het opleidingstype is alleen landelijk ("opleidingstype alleen landelijk"), ROA splitst niet naar hbo en wo, een ongekoppeld onderdeel houdt alleen de cijfers per niveau, en UWV-vacatures hebben geen opleidingsniveau.
- **Hbo en wo samen staat direct na de kernzin, uit code**: een ROA-antwoord dat ho-cijfers van ROA geeft, krijgt direct na zijn eerste zin, in dezelfde alinea, "De ROA-cijfers gelden voor bacheloropleidingen, hbo en wo samen: ROA heeft geen afzonderlijk hbo-cijfer." (`agent/kernzinnen.py`), tenzij de eerste zin van het model het al zegt. Ho-cijfers geeft het antwoord als het een bachelor of master noemt, of een getal dat alleen in een bachelor- of masterrij van het ROA-resultaat staat; het cijfer van een mbo-niveau ("mbo-4", "niveau 2 t/m 4") is geen getal uit de data. Een antwoord over mbo 4 dat het hbo alleen noemt, krijgt de zin niet, ook als ROA zonder sector alle niveaus gaf. Een voorbehoud alleen verderop in het antwoord verdween voor wie de kernzin citeerde.
- **Opleidingsnamen koppelen we niet:** er is geen bron die een CROHO-opleiding aan een ROA-opleidingstype hangt.

| Eigenschap | Details |
|------------|---------|
| Toegang | Via DataverseNL (`onderwijsbronnen.roa`, AIS 2030) |
| Licentie | CC BY 4.0 (DataverseNL, doi:10.34894/DVQTOG) |
| Inhoud | Schoolverlatersinformatie en arbeidsmarktprognoses per opleidingsniveau, -sector, -subsector en -type (ONR2019) |
| Formaat | Landelijke referentiewaarden; de prognose per niveau, sector en subsector ook per arbeidsmarktregio (35) en provincie (12); het opleidingstype alleen landelijk. In de chat: mbo op niveau, sector, subsector of type, hbo/wo op niveau of sector en via `onderdeel` op subsector en type |

---

## CBS 83599NED — openstaande vacatures

**Openstaande vacatures; SBI 2008, regio** ([83599NED](https://opendata.cbs.nl/#/CBS/nl/dataset/83599NED/table)) is
de vacaturebron van de [dashboards](dashboards.md#vacatures-cbs-83599ned) Arbeidsmarkt en Mijn instelling (de
payload van `/api/dashboard/regio`), en van de chat (`get_vacatures`, zie
[Tools](tools.md#get_vacatures)). Tot dan was dat UWV Open Match, een momentopname van 16 mei 2023 die UWV niet meer
bijwerkt (zie [UWV](#uwv-uitvoeringsinstituut-werknemersverzekeringen)). De tabel staat in de CBS-catalogus
(`cbs_datasets*.json`) met titel, licentie, frequentie en laatste periode; `search_catalog` en `dataset_details` wijzen
naar `get_vacatures`.

| Eigenschap | Details |
|------------|---------|
| Toegang | CBS Open Data OData API, `https://opendata.cbs.nl/ODataApi/odata/83599NED` (`onderwijsbronnen.cbs.client`) |
| Licentie | CC BY 4.0 |
| Inhoud | Openstaande vacatures (x 1000) per SBI-sectie (A t/m S en totalen) en regio (Nederland, landsdelen, 12 provincies) |
| Frequentie | Per kwartaal, vanaf het 1e kwartaal van 2011; nieuwe cijfers ongeveer een maand na het kwartaal |
| Voorlopig | CBS noemt per kwartaal in de Perioden-dimensie of het cijfer voorlopig is (nu: elk kwartaal vanaf 2022) |
| Lader | `data/vacatures_cbs.py`: één lading voor de 12 provincies, Nederland (NL01, alleen voor de chat) en alle kwartalen, 24 uur geldig (`actualiteit.TTL`) |
| Koppeltabel | `data/sbi_onderwijssector.csv` met `data/onderwijssector_geen_sbi.csv`, gelezen door `data/sbi_koppeling.py` |

- **Wat de lader geeft:** per provincie en SBI-sectie het laatste kwartaal met cijfers en het gemiddelde van de laatste
  vier kwartalen, elk met de perioden en of CBS ze voorlopig noemt. CBS geeft duizendtallen met één decimaal; de app
  toont aantallen (34,4 → 34.400), dus een sectie onder de 50 vacatures staat er als 0. Een lege of ontbrekende cel is
  "geen gegevens", nooit 0; een gemiddelde over een kwartaal zonder cijfer ook.
- **Voorlopig in het bronblok:** de regel van 83599NED onder een dashboard noemt het kwartaal, het gemiddelde, de
  licentie en de kwartalen die CBS voorlopig noemt (`data/bronblok.py`).
- **In de chat** (`get_vacatures`): dezelfde lader, voor één provincie of landelijk (de rij Nederland, NL01: zonder
  provincie of met "Nederland"), alle secties of één sectie, met het totaal erbij. Elke waarde heeft haar periode en status (voorlopig, definitief of geen gegevens); de tabel staat in de
  store, zodat bronregel ("laatste kwartaal 2026 3e kwartaal", met de voorlopige kwartalen), citaties, snippet,
  herlaad en CSV-export meelopen. De tabel gaat tot provincie: een gemeente, woonplaats of arbeidsmarktregio krijgt de
  provincie waarin ze ligt (uit `data/woonplaatsen.py` en `data/arbeidsmarktregio.py`), met die melding erbij; een
  regio over meer provincies die waar de meeste van haar gemeenten liggen, en een plaats die even vaak in twee
  provincies ligt de keuze aan de gebruiker.
- **De koppeltabel** zet elke SBI-sectie (19 rijen, A t/m S) bij de onderwijssectoren die er vooral werken: per niveau
  (mbo: de hoofdgroep van DUO, hbo en wo: het onderdeel) één of meer sectoren, of "geen koppeling", met een korte reden.
  Het team stelde haar met de hand op, geen taalmodel; een arbeidsmarktdeskundige heeft haar niet getoetst, dus het
  label per sector is een indicatie. Zo staat C Industrie bij Techniek en procesindustrie (mbo) en Techniek
  (hbo en wo), Q Gezondheids- en welzijnszorg bij Zorg en welzijn (mbo) en Gezondheidszorg en Gedrag en maatschappij
  (hbo en wo), en hebben N (uitzendbureaus, schoonmaak, beveiliging) en S (kappers, verenigingen) voor hbo en wo geen
  koppeling. Entree (mbo) en sectoroverstijgend (hbo en wo) horen bewust bij geen enkele sectie. Een sectie bij meer
  sectoren telt voor elk van hen naar rato mee, zodat de sectoren samen nooit meer vacatures hebben dan hun secties.
  Een test bewaakt dat elke sectie van 83599NED precies één rij heeft en dat elke sector van de dashboards gekoppeld is
  of bewust niet.

!!! note "Bedrijfstak, geen beroep"
    Een vacature telt bij de bedrijfstak van de werkgever, niet bij het beroep: een verpleegkundige in de industrie
    telt bij C Industrie, een programmeur bij een bank bij K Financiële dienstverlening. De koppeltabel zegt dus welke
    bedrijfstakken vooral de gediplomeerden van een sector aannemen, niet hoeveel vacatures er voor hun beroep zijn, en
    CBS legt bij vacatures geen opleidingsniveau vast, behalve voor zorg en welzijn: daar telt
    [24147NED](#cbs-dataderden-azw-zorg-en-welzijn) (CBS DataDerden) de ontstane vacatures naar
    `GevraagdOnderwijsniveau` (vo, mbo, hbo, wo, onbekend). Voor de andere sectoren, en in 83599NED en 85081NED, is er
    geen opleidingsniveau. De vacatures per sector op het dashboard zijn daarom een
    indicatie; dat staat er ook bij. Het dashboard leidt er geen oordeel per sector uit af: het oordeel per sector is dat
    van ROA. Een sector zonder koppeling heeft geen vacatures, geen 0.

---

## CBS 85081NED — ontstane vacatures per beroep

**Ontstane vacatures; beroepenindeling ROA-CBS 2014 (BRC 2014), SBI 2008**
([85081NED](https://opendata.cbs.nl/#/CBS/nl/dataset/85081NED/table)) geeft de vacatures per beroep. In de chat via
`get_ontstane_vacatures` (zie [Tools](tools.md#get_ontstane_vacatures)); de dashboards gebruiken haar niet. De
tabel staat in de CBS-catalogus (`cbs_datasets*.json`, `cbs_tableinfo.json`) met titel, licentie, frequentie en de
status per jaar; `search_catalog` en `dataset_details` wijzen naar `get_ontstane_vacatures`.

| Eigenschap | Details |
|------------|---------|
| Toegang | CBS Open Data OData API, `https://opendata.cbs.nl/ODataApi/odata/85081NED` (`onderwijsbronnen.cbs.client`) |
| Licentie | CC BY 4.0 |
| Inhoud | Ontstane vacatures (eenheid uit de metadata: x 1 000) per beroepsklasse en beroepssegment van de BRC 2014 en per bedrijfstak (SBI 2008); alleen landelijk |
| Frequentie | Per jaar, vanaf 2018 |
| Voorlopig | CBS noemt per jaar in de Perioden-dimensie of het cijfer voorlopig is (nu: elk jaar 2018-2025) |
| Lader | `data/vacatures_ontstaan.py`: één lading voor alle beroepen en jaren, alle economische activiteiten (A-U), 24 uur geldig (`actualiteit.TTL`) |

- **Wanneer welke tabel:** 85081NED is landelijk, per beroep en per jaar: een stroom, alle vacatures die in het jaar
  ontstonden (de som van vier kwartalen). 83599NED is per provincie, per bedrijfstak en per kwartaal: een voorraad, wat
  op de laatste dag van het kwartaal openstond. De twee getallen zijn niet op te tellen of tegen elkaar af te zetten
  alsof het dezelfde maat is.
- **Wat de lader geeft:** per beroep (het totaal, een klasse met twee cijfers zoals "07 Technische beroepen", of een
  segment met drie cijfers zoals "072 Vakspecialisten natuur en techniek") het aantal per jaar. De eenheid komt uit
  DataProperties: "x 1 000" wordt een aantal (64,3 → 64.300); een andere eenheid is een fout, geen gok. CBS kort lange
  beroepsnamen af met "..."; zo staan ze ook in het resultaat. Een lege cel is "geen gegevens" (null), nooit 0: CBS
  publiceert een deel van de segmenten en de klasse 02 Creatieve en taalkundige beroepen niet.
- **In de chat:** standaard alle segmenten, met `niveau="klasse"` de klassen; met `beroep` (code of naam) één klasse
  met haar segmenten of één segment. Het totaal staat er altijd bij. Het resultaat is een dataset zoals 83599NED:
  bronregel ("jaren 2018 t/m 2025", met de voorlopige jaren), citaties per beroep en jaar, snippet, herlaad en
  CSV-export.

---

## CBS DataDerden (AZW) — zorg en welzijn

**CBS DataDerden** is de catalogus waarin CBS tabellen publiceert die het in opdracht van derden maakt
(`dataderden.cbs.nl`). De chat leest daaruit 26 tabellen van het onderzoeksprogramma **Arbeidsmarkt Zorg en Welzijn
(AZW)**: mbo-, hbo- en wo-opleidingen in zorg en welzijn, per leerweg of opleidingsvorm, opleiding (de AZW-indeling) en
bij de meeste per woonregio. Ze staan in de CBS-catalogus (`cbs_datasets*.json`, `cbs_tableinfo.json`) met sector "zorg
en welzijn", en `search_catalog`, `dataset_details` en `get_cbs_data` werken ermee zoals met een StatLine-tabel.

| Eigenschap | Details |
|------------|---------|
| Toegang | Dezelfde OData v3 als StatLine, op een andere basis-URL: `https://dataderden.cbs.nl/ODataApi/OData/<ID>` en `/ODataFeed/OData/<ID>` (`onderwijsbronnen.cbs.client`; de basis per tabel staat in `onderwijsbronnen.cbs.dataderden`). Tabelpagina: AZW StatLine (`azwstatline.cbs.nl`) |
| Licentie | CC BY 4.0, per tabel in de catalogus (`licentie`, met de bron in `_licentie_bron`): de copyrightpagina van CBS (nagelezen op 14-12-2026) geldt tenzij anders vermeld, en de tabelinformatie van de AZW-tabellen vermeldt niets anders |
| Inhoud | Mbo (`24102NED`-`24106NED`), hbo (`24107NED`-`24111NED`) en wo (`24112NED`-`24116NED`): instroom, deelnemers, gediplomeerden, studierendement en sectorrendement; studieuitval na één jaar (`24142NED` mbo, `24143NED` hbo, `24144NED` wo); brancherendement naar AZW-branche (`24168NED`-`24170NED`); sectoruitval van werknemers na de opleiding (`24171NED` mbo bol, `24172NED` hbo voltijd, `24173NED` mbo bbl, `24174NED` hbo deeltijd); ontstane vacatures in zorg en welzijn naar gevraagd onderwijsniveau en AZW-branche, landelijk (`24147NED`) |
| Scope | Alleen opleidingen en werk in zorg en welzijn. De studententabellen zijn mbo, hbo of wo (`onderwijstype`); `24147NED` is arbeidsmarktcontext, zoals de andere vacaturetabellen |
| Actualiteit | Per studiejaar, `2010/'11` tot `2025/'26` (instroom, deelnemers) of `2024/'25` (de rest); de sectoruitval tot `2022/'23` of `2023/'24`. Het laatste jaar is meestal voorlopig, bij de studieuitval hbo en wo alle jaren. CBS vult de tabellen eens per jaar aan (tweede of derde kwartaal); `24147NED` per kwartaal, nu tot het 3e kwartaal van 2026, voorlopig |
| Regio | Woonregio van de student: landsdelen, provincies en de 28 RegioPlus-regio's van zorg en welzijn (code `RA`, geo-niveau `azw-regio`). Een studiejaar- of rendementstabel naar opleiding (`24110NED`, `24115NED`) en de brancherendementen zijn alleen landelijk |
| Onderdrukking | Een cel met `.` is onbekend, onvoldoende betrouwbaar of geheim. CBS maakt een percentage geheim als de noemer kleiner is dan 10 (studieuitval) of 20 (studierendement); bij `24147NED` zijn cellen met minder dan 1000 waarnemingen onderdrukt. Per tabel staat de regel in `_onderdrukking` |
| Indicatoren | De definitie van elke meetwaarde uit `DataProperties` staat in `_meetwaarden_details`; de uitgebreidere definities uit de tabelinformatie in `cbs_tableinfo.json` |

- **Beperkingen in elk antwoord:** de bronregel onder een antwoord, een grafiek of een CSV-export zet achter de titel
  "CBS DataDerden (AZW): alleen zorg en welzijn; AZW-regio's (RegioPlus) zijn geen arbeidsmarktregio's van UWV", met
  het tabel-ID, het laatste studiejaar en de voorlopige jaren. De zoektreffer heeft hetzelfde etiket (`beperking`), en
  `get_cbs_data` geeft een blok `dataderden` met de bron, de laatste periode, de beperking, de onderdrukkingsregel en
  de licentie.
- **Geen arbeidsmarktregio's:** de RegioPlus-regio's zijn een indeling van de werkgeversorganisaties in zorg en
  welzijn, niet de 35 arbeidsmarktregio's van UWV. Vergelijk ze niet met cijfers per arbeidsmarktregio.
- **Andere indeling dan DUO en StatLine:** de opleiding is een dossier van SBB (mbo) of een AZW-selectie van
  opleidingen (hbo, wo) in zorg en welzijn. De aantallen wijken daardoor af van DUO en van de onderwijstabellen in
  StatLine; zet ze niet zonder die kanttekening naast elkaar.
- **Zoeken:** zonder een woord over zorg en welzijn in de vraag of de zoekterm (zorg, welzijn, verpleegkunde,
  kinderopvang, AZW, …) zijn de AZW-tabellen reserve, na het archief. Zo staat een deeltelling over zorg en welzijn
  niet boven de tabel over het hele mbo, hbo of wo. Een direct tabel-ID laadt altijd.
- **Discovery:** de wekelijkse `cbs:discovery` leest ook catalogus AZW van DataDerden (zie [Operatie](operatie.md)).

---

## UWV — Uitvoeringsinstituut Werknemersverzekeringen

**UWV-vacaturedata** is in de chat een archief: `get_uwv_vacatures` geeft de vacatures per provincie of gemeente en beroepencluster op de laatste peildatum, 16-05-2023. Elk resultaat begint met het veld `archief` (de peildatum en de melding dat UWV deze reeks niet meer maakt, met de verwijzing naar `get_vacatures` en `get_ontstane_vacatures`); ook een melding zonder cijfers (een onbekende plaats of sector) begint ermee. De instructie aan het model is de tool alleen te gebruiken bij een vraag naar mei 2023, de oude momentopname, Open Match of UWV-beroepenclusters. Code dwingt dat deels af: het woord "UWV" alleen maakt een vraag geen archiefvraag (`_ARCHIEF` in `agent/telprofielen/vacatures.py` kent alleen mei 2023, momentopname, Open Match, een beroepencluster of UWV met 2023), dus "Hoeveel vacatures staan er volgens UWV in de zorg?" krijgt het formulier met de actuele CBS-definities. Kiest het model daarna toch het archief en noemt het antwoord CBS niet, dan volgt direct na zijn eerste zin, in dezelfde alinea, een vaste zin uit code (`agent/kernzinnen.py`): er is geen actuele UWV-stand, de actuele stand staat bij CBS en is niet gelijk aan het UWV-cijfer, en de vraag of de gebruiker die of het archief bedoelt. Het resultaat noemt altijd de peildatum. In de chat via `get_uwv_vacatures` per provincie of gemeente en onderwijssector. De dashboards gebruiken UWV niet meer: hun vacatures komen uit [CBS 83599NED](#cbs-83599ned-openstaande-vacatures). Welke beroepenclusters bij een sector horen, is een indeling van deze app, gemaakt met een taalmodel (`data/sector_cluster_mapping.json`); UWV deelt vacatures niet in onderwijssectoren in. Welk model en welke prompt de huidige indeling maakten, is niet vastgelegd, en de indeling is nog niet gevalideerd: een steekproef van 30 clusters (`docs/sector-cluster-steekproef.csv`, `scripts/steekproef_sector_mapping.py`) wacht op handmatige beoordeling. Een cluster dat het model bij geen sector zette, staat in `_niet_toegewezen`; een test bewaakt dat elk cluster uit de snapshot een plaats heeft. Het resultaat houdt de UWV-aantallen, die indeling (met versie en model) en het gewogen sectorgetal apart. Het vaste veld `toeschrijving` zegt wie het getal maakte: met een sector "eigen weging van de app op UWV Open Match, peildatum 16-05-2023", zonder sector een optelling van de app van de UWV-beroepenclusters: UWV deelt vacatures niet in onderwijssectoren in, dus het sectorgetal is een berekening van de app en geen UWV-cijfer. Een antwoord met het gewogen sectorgetal noemt in de eerste zin, of uit code direct erachter in dezelfde alinea, dat het een berekening van de app is, met de peildatum, en de bronregel noemt de toeschrijving; "volgens UWV" vóór dat getal zonder "berekend" of "indicatief" in dezelfde zin markeert de antwoordcontrole (`toegeschreven_weging`), waarna het model herschrijft. Een beroepencluster dat bij meer sectoren hoort, telt per sector naar rato mee, zodat de sectoren samen nooit meer vacatures hebben dan het totaal. UWV legt bij vacatures geen opleidingsniveau vast.

Een UWV- of ROA-resultaat is in de chat een dataset zoals elke andere: de tabel erachter (UWV: alle beroepenclusters van de plaats met het aantal vacatures; ROA: elk cijfer als rij met onderdeel, regio, opleiding en indicator) staat in de store onder een `data_key`, met de laadaanroep en de peildatum of versie. Daardoor lopen rapport en dashboard, het recept na een herstart, de bronnenlijst, de citaties, de snippet en de CSV-export mee; tot dan bestonden UWV en ROA voor het rapport niet en schreef het model dat er geen vacaturegegevens waren.

| Eigenschap | Details |
|------------|---------|
| Toegang | Via [data.overheid.nl](https://data.overheid.nl/dataset/uwv-open-match-data) (CKAN, dataset `uwv-open-match-data`; `onderwijsbronnen.uwv`) |
| Licentie | CC BY 4.0 |
| Inhoud | Vacatures en werkzoekenden per beroep(encluster) en regio (postcode, gemeente, provincie) |
| Formaat | Wekelijkse momentopnamen, laatste 16-05-2023 |

!!! warning "Bevroren data"
    De UWV-vacaturedata is een bevroren momentopname: de laatste peildatum is 16-05-2023. UWV maakt geen nieuwe
    bestanden. Volgens de documentatie van UWV bij de dataset op
    [data.overheid.nl](https://data.overheid.nl/dataset/uwv-open-match-data) ontbreken ze door een technische storing
    tijdens de productie: "De databestanden vanaf 31-05-2023 zijn niet aanwezig en zullen niet alsnog gemaakt worden".

    Actuele vacatures per kwartaal publiceren UWV, in het
    [dashboard Vacaturemarkt](https://www.uwv.nl/nl/arbeidsmarktinformatie/dashboards/dashboard-vacaturemarkt) en de
    [Spanningsindicator](https://www.uwv.nl/nl/arbeidsmarktinformatie/dashboards/dashboard-spanningsindicator) (per
    arbeidsmarktregio en beroepsgroep), en CBS, in tabel
    [83599NED](https://opendata.cbs.nl/#/CBS/nl/dataset/83599NED/table) (openstaande vacatures per provincie en
    bedrijfstak, SBI 2008). De dashboards laden die CBS-tabel
    ([CBS 83599NED](#cbs-83599ned-openstaande-vacatures)), de chat met `get_vacatures`.

    Daarom noemen de chat en haar bronregels de ouderdom van de peildatum ("peildatum 16 mei 2023, ruim 3 jaar oud");
    boven de 12 maanden (`VACATURES_VEROUDERD_MAANDEN` in `data/arbeidsmarkt.py`) staat er een waarschuwing met deze
    verwijzingen.

---

## Onderwijsinspectie — oordelen per bestuur

De Inspectie publiceert elke maand een peilbestand met het oordeel per bevoegd gezag (`…-oordeel-en-standaard-bg.ods`,
CC0 1.0). In de chat via `get_inspectieoordeel`, alleen voor mbo-instellingen.
- **Per bestuur:** het oordeel geldt per bestuur, niet per instelling, vestiging of opleiding.
- **Gemengd bestuur:** heeft het bestuur ook po, vo of ho, dan zegt het antwoord dat het oordeel over het hele bestuur
  gaat. Eind 2026 noemden ruim 160 besturen mbo; ongeveer 125 daarvan hebben alleen mbo (peil 1 november 2026; het bestand ververst maandelijks).
- **Hoger onderwijs:** het hoger onderwijs heeft geen oordeel per bestuur. Daar accrediteert de NVAO de opleidingen.
  De accreditatiedatums per opleiding staan in `get_accreditatie` (zie hieronder); de NVAO-oordelen zitten (nog) niet
  in de app.
- **Onderzoekskader:** de standaarden staan per kader in andere kolommen. Onder het kader 2021 (`Kader` =
  `BST2021` of `BST21_V25`) zijn dat BKA1-3, onder het kader 2017 (`BST2017`) KA1-3 en FB1-3 met daarnaast een oordeel
  per kwaliteitsgebied. De namen komen uit de [toelichting open data oordelen en standaarden
  2025/2026](https://www.onderwijsinspectie.nl/documenten/2025/09/02/toelichting-open-data-oordelen-en-standaarden-2025-2026).
  Eind 2026 hadden ongeveer 25 van de ruim 160 mbo-besturen geen kader: oudere onderzoeken, van voor 2021.
- **Bereikbaarheid:** `bron:ping` meet dagelijks of de bron bereikbaar is.

| Eigenschap | Details |
|------------|---------|
| Toegang | onderwijsinspectie.nl, open data (CC0 1.0) |
| Inhoud | Eindoordeel en standaarden per bevoegd gezag |
| Formaat | ODS, maandelijks peilbestand |
| Koppeling | Bestuursnummer = DUO `BEVOEGD GEZAG NUMMER` (adressen_mbo) |

---

## Onderwijsinspectie — oordelen per vo-school (vo-context)

In hetzelfde maandelijkse document staat het peilbestand per school en onderwijssoort voor po, so en vo
(`…-oordeel-en-standaard-po-so-vo.ods`, CC0 1.0 volgens de documentpagina). In de chat via `get_inspectieoordeel_vo`,
alleen als vo-context voor vervolgonderwijs: bij een vraag die de vo-context opent en zelf het vo noemt (zie
[Vo-context voor vervolgonderwijs](#vo-context-voor-vervolgonderwijs)).
- **Per afdeling:** bij vo is het object van toezicht de onderwijssoort op één vestiging (`Elementtype` ODS): het oordeel
  geldt voor bijvoorbeeld de havo-afdeling van die vestiging, niet voor de school als geheel en niet voor het bestuur.
- **Alleen vo:** de tool neemt alleen `Sector` VO met een onderwijssoort, en nooit een speciale school (`TypeOVT` SPEC).
  Po- en so-rijen staan wel in het bestand, maar nooit in het resultaat.
- **Vo-onderdeel van een roc:** 89 vo-afdelingen horen bij een roc (`TypeOVT` ROCV). Het antwoord zegt dan dat het
  oordeel over het vo-deel gaat, niet over het mbo.
- **Plaats en naam uit DUO:** het bestand noemt geen plaats en geen schoolnaam. De koppeling is BRIN + vestigingsnummer
  = DUO `VESTIGINGSCODE` in de adressen van vestigingen in het vo (`adressen_vo`, 1632 vestigingen in 288 gemeenten).
- **Aantallen op 1 november 2026:** 11.093 rijen, waarvan 6615 po, 669 so en 3809 vo. Daarvan zijn 3634
  vo-afdelingen op 1438 vestigingen (978 vmbo-gt, 696 havo, 646 vwo, 570 vmbo-k, 556 vmbo-b, 188 pro).
  - Oordelen: 2512 geen eindoordeel, 850 voldoende, 192 onvoldoende, 47 zeer zwak, 24 goed, 9 basistoezicht.
  - 3620 afdelingen op 1433 vestigingen vinden hun vestiging bij DUO.

**Bekende grenzen:**
- **Geen eindoordeel is de regel.** Bij 69% van de afdelingen staat "Geen eindoordeel": nog niet onderzocht, gefuseerd,
  of het laatste oordeel Voldoende of Goed is ouder dan vier jaar (toelichting, p. 5). Het antwoord noemt dat geen
  onvoldoende.
- **Niet waar studenten vandaan komen.** De bron kent de vo-scholen in een gemeente, niet de scholen waar de studenten
  van een instelling vandaan komen. Het resultaat zegt dat.
- **Geen standaarden.** De standaarden staan per onderzoekskader in andere kolommen (OP0-OP8, SK, VS, OR, SKA, ...), met
  per kader een andere naam. De tool toont alleen het eindoordeel per afdeling.
- **Per gemeente, ten hoogste 25 vestigingen.** Een grote gemeente (Amsterdam: 84 vestigingen met een vo-afdeling) wordt
  afgekapt. De telling per oordeel telt wel alle vestigingen.
- **Niet gekoppeld:** 14 afdelingen van een `TypeOVT` EDUV staan niet in DUO's vestigingen en hebben dus geen gemeente.
  Eén afdeling heet "Overig EOA": die onderwijssoort kent de tool niet. Die komt in het log (`INSPECTIE_VO_ONBEKEND`).
- **Alleen in de chat.** Buiten een beurt (MCP, evals) weigert de tool, want er is geen vraag van een gebruiker.
- **Bereikbaarheid:** `bron:ping` meet het po-so-vo-bestand dagelijks (`inspectie-po-so-vo`, minstens 3000
  vo-afdelingen).

| Eigenschap | Details |
|------------|---------|
| Toegang | onderwijsinspectie.nl, open data (CC0 1.0) |
| Inhoud | (Eind)oordeel per school en onderwijssoort, po, so en vo; de tool leest alleen vo |
| Formaat | ODS, maandelijks peilbestand, in hetzelfde document als het bg-bestand |
| Koppeling | BRIN + Vestiging = DUO `VESTIGINGSCODE` (adressen_vo, vestigingen) |

---

## DUO — indicatoren per mbo-instelling

DUO publiceert elk voorjaar de indicatoren van het geïntegreerd jaardocument mbo
(`…/images/{editie}-indicatoren-per-instelling.xlsx`, vindbaar via
[indicatoren.jsp](https://duo.nl/open_onderwijsdata/middelbaar-beroepsonderwijs/indicatoren/indicatoren.jsp)). In de
chat via `get_mbo_indicatoren`, alleen voor mbo-instellingen; op het dashboard Mijn instelling als drie tegels uit
dezelfde functie (`jaardocument` van `/api/dashboard/rendement`, zie [Dashboards](dashboards.md#diplomas-na-3-jaar-per-eerstejaars-mbo-en-geen-rendement-bij-hbo-en-wo)).
- **Inhoud:** jaarresultaat, diplomaresultaat en het percentage nieuwe vsv'ers, drie schooljaren, elk naast de waarde
  van de vergelijkingsgroep: alle roc's (ROC) of alle beroepscolleges (BER), een gewogen gemiddelde op
  deelnemersaantallen. De code rondt af op één decimaal en berekent het verschil in procentpunt.
- **Alleen de nieuwste editie:** edities mengen geeft andere cijfers voor hetzelfde schooljaar. DUO herberekent na een
  fusie, en het laatste vsv-jaar is voorlopig (zo gelabeld in het resultaat). Oudere edities (2021 en 2022 als `.xls`,
  met andere vergelijkingsgroepen) leest de app niet.
- **Geen financiën:** de sheet `Financieel` (per bestuur, afgeleid van XBRL) leest de app niet: de financiën per bestuur
  komen uit de verantwoording uit XBRL zelf (hieronder).
- **Geen cijfer:** een lege cel en een exacte 0 zijn "geen cijfer", tot DUO uitsluitsel geeft. In de editie 2026 staat
  0 bij de vsv van Talland College en Drenthe College Terra over 2023/24 en 2024/25.
- **Per instelling:** de cijfers gelden per BRIN, niet per opleiding, vestiging of bestuur. Eén organisatie kan twee
  BRIN's met verschillende vergelijkingsgroepen hebben (Curio: 21CY BER, 25LX ROC); de app telt of middelt nooit over
  BRIN's. De naam komt uit het register, want de namen in het bestand zijn afgekapt.
- **Niet vergelijkbaar met CBS:** het landelijke vsv-cijfer van CBS (85368NED) heeft een andere definitie en populatie.
- **Weigeren in plaats van gokken:** de kolommen komen uit de koppen. Een onbekende kop, sheet, BRIN of
  vergelijkingsgroep, een percentage buiten 0–1, of een groepswaarde die binnen een groep verschilt (verwisselde
  kolommen) geeft een foutmelding zonder cijfers. Een HTML-foutpagina met HTTP 200 (soft 404) ook.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); het
  bestand en indicatoren.jsp noemen zelf geen licentie. De bronvermelding noemt DUO en de URL.
- **Bereikbaarheid:** `bron:ping` meet dagelijks of de bron bereikbaar is.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Jaarresultaat, diplomaresultaat en nieuwe vsv'ers per mbo-instelling, met vergelijkingsgroep |
| Formaat | xlsx, één editie per jaar, één keer per dag opgehaald |
| Koppeling | Instellingscode (BRIN) uit het register |

---

## DUO — financiële verantwoording per bestuur (XBRL)

DUO publiceert elk jaar (september/oktober) de jaarrekeningen die de besturen in XBRL aanleveren, per onderdeel als
xlsx op [financiele-verantwoording-uit-xbrl.jsp](https://duo.nl/open_onderwijsdata/onderwijs-algemeen/financiele-overzichten/financiele-verantwoording-uit-xbrl.jsp).
In de chat via `get_bestuursfinancien`; in het pakket `onderwijsbronnen.duo.financien`, in de catalogus als
`duo:financien` (geen CKAN-dataset; `get_duo_data` verwijst naar de tool). 
- **Inhoud:** solvabiliteit I en II, liquiditeit (current ratio), rentabiliteit en het totaal van de verantwoorde
  rijksbijdragen, per bestuur en verslagjaar (de laatste vijf; editie 2021-2025, gepubliceerd 15 september 2026).
  Weerstandsvermogen, kapitalisatiefactor en netto werkkapitaal zijn voor mbo, hbo en wo leeg en blijven weg.
- **Alleen mbo, hbo en wo:** besturen die DUO aan po of vo toerekent, laadt de app niet (fail closed). DUO rekent
  een bestuur met meer sectoren toe aan één leidende sector: Aeres Hogeschool hoort bij een bestuur onder mbo.
- **Editie uit de bestandsnaam:** de jaren staan in de naam, dus de app leest de pagina en neemt per onderdeel de
  nieuwste. Een vervallen bestand geeft HTTP 200 met een HTML-pagina (soft 404): dat telt niet als bestand. De
  bestanden staan een dag in de cache en worden daarna met If-Modified-Since opnieuw gevraagd.
- **Variant `standaard`:** geconsolideerd waar het bestuur dat aanleverde, anders enkelvoudig. 13 van de 111 reeksen
  wisselen binnen 2021-2025; het antwoord meldt dat. Varianten worden nooit gemengd of opgeteld.
- **Bestuur 40833** heeft geen eigen rij maar drie verantwoordingen, één per BRIN (`40833-25LR` ROC van Flevoland,
  `40833-25PZ` ROC van Amsterdam, `40833-30RM` ROC TOP). Ze blijven aparte eenheden (`Bestuurssleutel`), ook in het
  sectorcijfer.
- **Sectorcijfer volgens de Inspectie:** gewogen, de som van de teller over alle eenheden van de sector gedeeld door de
  som van de noemer (technisch rapport financiële kwaliteit, Staat van het Onderwijs 2024). Daarvoor leest de app ook
  de balans en de staat van baten en lasten; die posten zelf geeft ze niet. Nagerekend: mbo 2021 liquiditeit 1,58,
  solvabiliteit II 0,64, rentabiliteit 4,05 %, zoals in het rapport. De mediaan uit de verkenning (0,573 voor
  solvabiliteit I in 2025) gebruikt de app niet.
- **Signaleringswaarden van de Inspectie** (zelfde rapport, §3.2.1, vast in de code): solvabiliteit II onder 0,30;
  liquiditeit onder 1,50 (baten onder € 3 mln), 1,00 (tot en met € 12 mln), 0,75 (tot en met € 25 mln) of 0,50
  (daarboven). Geen voor rentabiliteit, en geen voor bovenmatig eigen vermogen (daarvoor ontbreken gegevens).
- **Leeg is geen nul:** een lege cel blijft `null`. Bij de wo-besturen met umc staat de rijksbijdrage voor de
  werkplaatsfunctie apart; het totaal is zonder dat bedrag (nagerekend op alle 90 wo-rijen).
- **Fusies:** XBRL rekent niet om naar het huidige bestuur, de DUO-studentbestanden wel. Een voorganger houdt eigen
  rijen tot zijn laatste verslagjaar; het antwoord meldt een bestuursfusie binnen de reeks uit de RIO-overgangen,
  alleen met voorgangers die zelf als mbo-, hbo- of wo-bestuur in de verantwoording staan.
- **Vaste voorbehouden:** het hele bestuur (ook vo), geen uitspraak over kwaliteit, verslagjaar = boekjaar en niet door
  een accountant gecontroleerd, één variant, een signaal is geen oordeel.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); de
  pagina van het bestand noemt zelf geen licentie. Een schriftelijke bevestiging per bestand is er niet. `LICENTIE_BEVESTIGD` in `tools/beschikbaarheid.py` staat daarom op True; op False geeft de tool op playground en
  productie weer alleen een melding, en bepaalt dezelfde regel de status in search_catalog (dan `alleen_catalogus`), de
  suggestievragen op het startscherm en de tellingen.
- **Citaties, telling en export:** elk getal uit de tool krijgt een citatie (ook met decimale komma); de tabel
  achter het resultaat (`financien.overzicht`, onafgerond) staat in de store als `financien:<sleutel>` met dataset
  `duo:financien` en de editie als peilmoment, en is als CSV met inhoudshash te exporteren. De Telling noemt over hoeveel
  eenheden het sectorcijfer gaat en een fusie in de reeks.
- **Bereikbaarheid:** `bron:ping` (`duo-financien`) leest dagelijks de nieuwste editie en telt de eenheden per sector.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Financiële kengetallen en rijksbijdragen per bestuur, met gewogen sectorcijfer en signaleringswaarden |
| Formaat | xlsx, één editie per jaar (vier onderdelen, variant standaard) |
| Koppeling | `Bevoegd Gezag` = DUO `BEVOEGD GEZAG NUMMER` (adressenbestanden) = RIO-bestuurscode (vijf tekens) |

---

## DUO — kwaliteitsafspraken mbo 2024-2027

DUO publiceert de indicatoren voor de kwaliteitsafspraken mbo 2024-2027 per levering als één xlsx, vindbaar via
[kwaliteitsafspraken](https://duo.nl/open_onderwijsdata/middelbaar-beroepsonderwijs/kwaliteitsafspraken/index.jsp). In
de chat via `get_kwaliteitsafspraken_mbo`, alleen voor mbo-instellingen; in het pakket
`onderwijsbronnen.duo.kwaliteitsafspraken`, in de catalogus als `duo:kwaliteitsafspraken` (geen CKAN-dataset;
`get_duo_data` verwijst naar de tool).

- **Wat:** per mbo-instelling (BRIN) zes indicatoren, elk met definitie (teller, noemer, cohort, peiljaar) in de code:
  voortijdig schoolverlaten per leerweg en niveau, studiesucces in het hbo van mbo-4-doorstromers (succes na het eerste
  hbo-jaar), werk verwant aan de opleiding (12 uur of meer, met betrouwbaarheidsinterval), arbeidsmarktrendement
  (werknemer 12 uur of meer een jaar na uitstroom), startersresultaat en practoraten (lopend en in oprichting).
- **Scope:** alleen mbo. Een hbo- of wo-instelling krijgt een weigering; het hbo-studiesucces gaat over mbo-doorstromers
  en is geen hbo-bron.
- **Actualiteit:** de nieuwste levering op de pagina; nu levering 2026, peildatum 1 oktober 2025, gepubliceerd 4 juni
  2026. Vijf studiejaren per DUO-indicator (het laatste voorlopig, zo gelabeld in het resultaat), werk verwant meetjaar
  2021-2024, practoraten februari 2026. Het bestand (5,3 MB) staat een dag in de cache en wordt daarna met
  If-Modified-Since opnieuw gevraagd.
- **Herkomst per indicator:** vsv, hbo-studiesucces en startersresultaat komen van DUO; werk verwant (schoolverlatersonderzoek)
  en arbeidsmarktrendement van CBS met bewerking door OCW; de practoraten van de Stichting Practoraten met bewerking
  door OCW. Het resultaat noemt de herkomst bij elke indicator.
- **Onderdrukking:** aantallen onder 5 staan als `<5`, een subtotaal waaruit zo'n cel terug te rekenen is als
  `verborgen`. In het hbo-studiesucces staat `.` als het afgeronde aantal met succes 0 is en `NA` als er geen cijfer
  is; aantallen zijn daar en in het arbeidsmarktrendement afgerond op tientallen. In het arbeidsmarktrendement zet
  CBS/OCW een percentage op 0 als het op minder dan 10 personen rust: de app leest zo'n 0 als onderdrukt, niet als 0.
  Elke cel zonder getal blijft in het resultaat een markering met haar reden; de app telt, middelt of verschilt er
  niets mee en rekent een onderdrukte cel niet terug. Het enige afgeleide getal is het verschil tussen de laatste twee
  jaren van een percentage, en dat ontbreekt zodra een van beide jaren een markering is.
- **Afwijkende vsv-definitie:** vsv'ers zijn hier jongeren van 12 tot 23 jaar zonder startkwalificatie, als aandeel
  van de mbo-studenten die aan het begin van het studiejaar ingeschreven staan, met fusies met terugwerkende kracht
  verwerkt. Dat wijkt af van het vsv-cijfer van CBS (85368NED), van de vsv-tabellen van CBS (71291ned tot en met
  71294ned) en van de nieuwe vsv'ers uit het jaardocument (`get_mbo_indicatoren`). Het resultaat, de toolbeschrijving
  en de systeemprompt dragen die kanttekening; de app vergelijkt niet zonder haar.
- **Gelezen tabbladen:** Tabel 5 vsv, Tabel 6 studiesucces in het hbo, Tabel 7 werk verwant opleiding, Tabel 8
  arbeidsmarktrendement, Tabel 9 startersresultaat en Tabel 11 practoraten. Elk tabblad heeft een eigen parser die zijn
  kopregels letterlijk eist; een afwijkende kop, een onbekende tekst in een cijfercel of een tabblad zonder instellingen
  geeft een foutmelding zonder cijfers, geen stille lege uitkomst.
- **Niet gelezen:** tabel 1 en 2 (aantallen gediplomeerden, instromers en switchers; die staan al in de DUO-datasets
  van de chat), tabel 3a tot en met 3d (examenniveau rekenen en Nederlands), tabel 4a en 4b (personeel in L-schalen,
  mbo-instructeurs), en de JOB-monitor (tabel 10 en 10a).
- **JOB-monitor weggelaten:** dat zijn enquêtecijfers van JOB, bewerkt door OCW, met eigen voorwaarden. Noch het
  bestand, noch de pagina van DUO, noch de CC0-verklaring van DUO bevestigt dat ze vrij te hergebruiken zijn, dus de
  app leest ze niet en geeft ze niet.
- **Bekende beperkingen:** de titel van tabel 8 noemt entree en niveau 2, maar het tabblad heeft ook niveau 3 en 4; de
  app geeft wat erin staat. Een instelling kan onder twee namen staan (Ter AA in tabel 7 voor en na een
  naamswijziging): de rijen blijven apart. Organisaties zonder instellingscode (`nvt` bij de practoraten) staan er niet
  in.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); de
  pagina noemt zelf geen licentie. Dezelfde regel als de financiën (`LICENTIE_BEVESTIGD` in `tools/beschikbaarheid.py`):
  op False geeft de tool op playground en productie alleen een melding.
- **Bereikbaarheid en nieuwe leveringen:** `bron:ping` (`duo-kwaliteitsafspraken`) leest dagelijks de nieuwste
  levering door dezelfde parsers. Ze wordt rood bij een levering of bestandsnaam die nog niet is nagekeken, een nieuw
  tabblad of te weinig instellingen. De wekelijkse broncontrole van CKAN ziet dit bestand niet: het staat niet in CKAN.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Zes indicatoren van de kwaliteitsafspraken mbo per instelling, met definitie, peildatum en onderdrukking |
| Formaat | xlsx, één levering per jaar (levering 2026: peildatum 1 oktober 2025, gepubliceerd 4 juni 2026) |
| Koppeling | `instellingscode` (BRIN) uit het register |

---

## DUO — mbo-studenten per onderwijslocatie en onderwijsaanbieder

DUO publiceert per jaar twee CSV's met hoofdinschrijvingen uit het Register Onderwijsdeelnemers (ROD), op de pagina
[Mbo-studenten per onderwijslocatie en onderwijsaanbieder](https://duo.nl/open_onderwijsdata/middelbaar-beroepsonderwijs/aantal-studenten/studenten-mbo-rio.jsp).
In de chat via `get_mbo_studenten_locatie`; in het pakket `onderwijsbronnen.duo.mbo_locaties`, in de catalogus als
`duo:mbo-studenten-locatie` (geen CKAN-dataset; `get_duo_data` verwijst naar de tool).

- **Wat:** per instelling (BRIN) en onderwijslocatie het aantal hoofdinschrijvingen, met plaats en adres van de
  locatie (`02.-onderwijslocaties-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-<jaar>.csv`), en per
  instelling, onderwijsaanbieder en locatie
  (`03.-onderwijsaanbieders-locatie-mbo-met-inschrijvingen-en-geografische-gegevens-per-1-oktober-<jaar>.csv`).
- **Definities:** een hoofdinschrijving is per instelling per student één inschrijving op peildatum 1 oktober: bol en
  bbl bekostigd, bol en bbl niet-bekostigd en examendeelnemers (niet-bekostigd). Het zijn geen unieke personen: een
  student bij twee instellingen telt bij beide. Een rij in het locatiebestand is één locatie (RIO-code zoals 100X927)
  van één instelling; een gebouw dat meer instellingen gebruiken, staat per instelling op een eigen rij. Een rij in
  het aanbiedersbestand is één onderwijsaanbieder (RIO-code zoals 100A352) op één locatie. Er is geen uitsplitsing
  naar opleiding, niveau, leerweg of sector.
- **Scope:** alleen mbo. Een hbo- of wo-instelling krijgt een weigering.
- **Actualiteit:** alle jaren op de pagina, nu 2021-2025, elk met peildatum 1 oktober en een eigen publicatiedatum
  (2025: 21 januari 2026; 2021: 31 mei 2022). Het laatste jaar is voorlopig, zo gelabeld in het resultaat. De tien
  bestanden (samen ongeveer 1 MB) staan een dag in de cache en worden daarna met If-Modified-Since opnieuw gevraagd.
- **Gebied:** de bron noemt de plaats van de locatie, geen gemeente. De gemeente volgt uit de plaats en de CBS-indeling
  van woonplaatsen (86312NED); een plaatsnaam in meer gemeenten (Velp, Hoorn, Beek, Valkenburg) krijgt geen gemeente.
  De arbeidsmarktregio staat alleen in de locatiebestanden van 2024 en 2025; de tool neemt haar ook voor dezelfde
  locatiecode in eerdere jaren, en anders de regio van de gemeente uit de CBS-indeling 86247NED (dan staat `regio_uit`
  bij de locatie). Op 13-12-2026 gaven de bron en de CBS-indeling voor elke locatie met één gemeente dezelfde regio.
- **Onderdrukking:** aantallen van 1 tot en met 4 staan als `<5` (2021 en 2023), `minder dan 5` (2022) of `< 5` (2024
  en 2025), volgens de [statistische beveiliging](https://duo.nl/open_onderwijsdata/statistische-beveiliging.jsp) van
  DUO; het kleinste getal in de bestanden is 5. Het locatie- en het aanbiedersbestand zijn elk apart beveiligd. De app
  leest elke schrijfwijze als de markering `<5`: nooit 0, nooit teruggerekend uit het andere bestand, en een som met
  zo'n cel heet in het resultaat een ondergrens.
- **Verschil met de aantallen per instelling:** de som over de locaties van een instelling is een andere telling dan
  haar aantal in mbo-studenten-per-instelling. ROC Graafschap College 2024: 8.485 over haar locaties tegenover 8.483
  (BBL, BOL en examendeelnemers) in het instellingsbestand; 2025: beide 8.304. Het resultaat, het Telling-blok en de
  systeemprompt zeggen dat een locatietelling niet bij een instellingstotaal mag worden opgeteld of ermee gemengd.
- **Bestanden en kop:** in 2021 en 2022 staat de inhoud van het aanbiedersbestand onder de naam `02.-onderwijslocaties-…`
  en andersom; de app herkent de soort aan de kop. De koppen, de codering (cp1252, of utf-8 met BOM in 2022) en de
  schrijfwijze van aantallen (voorloopnullen in 2023) verschillen per jaar; elke kolom staat in een vaste lijst, en een
  onbekende kolom of een onbekende tekst in een aantal geeft een foutmelding zonder cijfers. De GPS-coördinaten worden
  niet gelezen (in 2021 en 2022 zonder decimaalteken), net als het bestand `01.-onderwijsaanbieders-…` zonder locatie.
- **Bekende beperkingen:** een locatie heet in 2025 bij één instelling `onbekend` (Firda, `<5`): ze staat alleen bij
  een filter op de instelling. De locaties volgen uit de inschrijvingen, niet uit het aanbod in RIO.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); de
  pagina noemt zelf geen licentie. Dezelfde regel als de financiën (`LICENTIE_BEVESTIGD` in `tools/beschikbaarheid.py`).
- **Bereikbaarheid en nieuwe jaren:** `bron:ping` (`duo-mbo-locaties`) leest dagelijks alle bestanden door dezelfde
  parser. Ze wordt rood bij een nieuw jaar, een nieuwe publicatiedatum of bestandsnaam, een andere peildatum dan 1
  oktober, een verwisseling in een ander jaar of te weinig locaties. De wekelijkse broncontrole van CKAN ziet deze
  bestanden niet: ze staan niet in CKAN.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Hoofdinschrijvingen mbo per onderwijslocatie en per onderwijsaanbieder op een locatie |
| Formaat | CSV (en xlsx), twee bestanden per jaar, peildatum 1 oktober (2021-2025; 2025 gepubliceerd 21 januari 2026) |
| Koppeling | `instellingscode` (BRIN) uit het register, onderwijslocatiecode uit RIO |

---

## DUO — herkomst van eerstejaars mbo en ho (leerlingen- en studentenstromen)

DUO publiceert per jaar twee herkomstbestanden op de pagina
[Leerlingen- en studentenstromen](https://duo.nl/open_onderwijsdata/onderwijs-algemeen/leerlingen-en-studentenstromen/leerlingen-en-studentenstromen.jsp):
`herkomst-middelbaar-beroepsonderwijs-<jaar>.csv` en `herkomst-hoger-onderwijs-<jaar>.csv`. In de chat via
`get_studenten_herkomst`; in het pakket `onderwijsbronnen.duo.herkomst`, in de catalogus als `duo:herkomst-studenten`
(geen CKAN-dataset; `get_duo_data` verwijst naar de tool).

- **Wat:** per bestemming (instelling, gemeente van de onderwijslocatie, opleiding met RIO-code; in het mbo ook niveau
  en leerweg, in het ho de soort hbo of wo) de herkomst van de eerstejaars: de onderwijssoort waar ze een jaar eerder
  stonden of hun diploma haalden (zoals `mbo-d regulier (direct)`, `havo-d (indirect)`, `vmbo-gt-d`, `hbo`) en, waar
  DUO dat toelaat, de instelling van herkomst met de gemeente van haar locatie, met het aantal.
- **Definities** (toelichting op de pagina en de bestandsbeschrijvingen `herkomst-mbo.pdf` en `herkomst-ho.pdf`):
  - het cohort mbo is iedereen met op 1 oktober van het jaar voor het eerst een hoofdinschrijving in het mbo
    (onderwijsbreed);
  - het cohort ho is iedereen met op 1 oktober voor het eerst een hoofdinschrijving in het ho, ingestroomd in een
    bachelor of associate degree;
  - de herkomst is het onderwijs op 1 oktober van het jaar ervoor en/of het diploma van het schooljaar ervoor;
  - het jaar is het stroomjaar: van schooljaar JJJJ-1/JJJJ naar JJJJ/JJJJ+1, gemeenten volgens de indeling van 1
    januari JJJJ+1;
  - een aantal telt personen, geen inschrijvingen.
- **Scope:** de bestemming is mbo, hbo of wo. De herkomstkant noemt bij een herkomst uit het vo (vmbo, havo, vwo, pro,
  vso, vavo, brugjaar) de vo-school; die vallen buiten de scope. Het pakket leest van zo'n rij alleen de onderwijssoort
  en het aantal en voegt de rijen per bestemming en onderwijssoort samen tot één rij zonder school. Er is dus geen
  vo-poort: in de app bestaat geen vo-schoolnaam uit deze bron, ook niet met een vo-vraag. In het mbo is daarmee bijna
  elke herkomstinstelling weg: de andere herkomstsoorten (hbo, wo, vavo, indirect of onbekend) hebben geen instelling.
  De bestanden "Bestemming vo-gediplomeerden" op dezelfde pagina (een vo-cohort) worden niet gelezen.
- **Actualiteit:** 2021-2025, elk jaar met peildatum 1 oktober. 2024 en 2025 zijn gepubliceerd op 26 maart 2026,
  2021-2023 op 27 juni 2025; DUO noemt 2025 "voorlopig" en de app zegt dat in de bron, de noot en het Telling-blok. De
  tool leest één jaar van één bestemming per aanroep (7 tot 9 MB) en houdt het een dag in de cache.
- **Beveiliging:** volgens de stromenregel van DUO ([statistische
  beveiliging](https://duo.nl/open_onderwijsdata/statistische-beveiliging.jsp)): een aantal onder 5 staat er als getal
  wanneer de herkomstgroep en de bestemmingsgroep elk 5 of meer personen tellen. Is een groep te klein, dan noemt DUO de
  instelling niet: `XXXX` met de naam "Niet onderscheiden" en zonder gemeente, aan de herkomst- of de bestemmingskant.
  Gemeten op de tien bestanden (14-12-2026): elk aantal is een getal (het kleinste is 1); ho 2025 heeft 118
  herkomstrijen en 121 bestemmingsrijen "Niet onderscheiden" van 47.863, mbo 2025 3.642 en 6.417 van 71.584. De app
  houdt zo'n instelling als "niet onderscheiden", nooit als gok of code. Een aantal per herkomstinstelling naast zulke
  rijen in dezelfde herkomstgroep heet een ondergrens, en het totaal van een bestemmingsinstelling ook, wanneer DUO bij
  dezelfde opleiding bestemmingen niet onderscheidt.
- **Kop en soorten:** de kop is in alle jaren gelijk (cp1252, puntkomma). Elke kolom en elke herkomstsoort staat in
  een vaste lijst; een onbekende kolom, soort, instellingscode of een aantal dat geen getal is, geeft een foutmelding
  zonder cijfers.
- **Bekende beperkingen:** alleen eerstejaars, niet alle studenten van een opleiding. Een herkomst als "mbo-d
  (indirect)" of "internationaal" heeft geen instelling. Een opleiding zoekt de tool op code of op naam (elk woord als
  begin van een woord in de naam); meer opleidingen die passen, telt ze samen en noemt ze.
- **Licentie:** CC0 1.0, zoals alle open onderwijsdata van DUO ([de regel](#duo-dienst-uitvoering-onderwijs)); de
  stromenpagina noemt zelf geen licentie (nagelezen 14-12-2026, ook de verklaring op Hergebruik open onderwijsdata).
  Dezelfde regel als de financiën (`LICENTIE_BEVESTIGD` in `tools/beschikbaarheid.py`). De testfixtures zijn
  fragmenten van de bestanden van DUO, met de URL in `tests/fixtures/gouden/bronnen.json`.
- **Bereikbaarheid en nieuwe jaren:** `bron:ping` (`duo-herkomst`) leest dagelijks de indexpagina en per bestemming het
  nieuwste bestand door dezelfde parser. Ze wordt rood bij een nieuw jaar, een nieuwe publicatiedatum of bestandsnaam,
  een andere peildatum dan 1 oktober, een ander voorlopig jaar of te weinig rijen. De wekelijkse broncontrole van CKAN
  ziet deze bestanden niet: ze staan niet in CKAN.

| Eigenschap | Details |
|------------|---------|
| Toegang | duo.nl, open onderwijsdata (CC0) |
| Inhoud | Eerstejaars mbo en ho per bestemming naar herkomst (onderwijssoort, instelling, gemeente) |
| Formaat | CSV, één bestand per jaar en bestemming, peildatum 1 oktober (2021-2025; 2025 voorlopig, gepubliceerd 26 maart 2026) |
| Koppeling | `instellingscode` (BRIN) uit het register, opleidingscode uit RIO |

---

## Accreditatie per ho-opleiding — DUO, Overzicht Erkenningen ho

DUO publiceert dagelijks de erkende ho-opleidingen per instelling (`overzicht-erkenningen-ho`, CC0 zoals elke
[DUO-bron](#duo-dienst-uitvoering-onderwijs); CKAN meldt `cc-by`), met de datums
die de NVAO of de minister over de accreditatie vastlegt (toelichting v1.8). In de chat via `get_accreditatie`, per
hbo- of wo-opleiding (stap A).
- **Geen oordeel:** het overzicht bevat geen NVAO-oordeel (voldoende, goed, excellent), geen besluittekst en geen
  rapport. De NVAO publiceert die zelf; of de app ze mag ophalen, wacht op toestemming van de NVAO (stap B).
- **Inleverdatum:** `ACCREDITATIE_INLEVERDATUM` is de uiterste indiening van het visitatierapport voor de volgende
  beoordeling, geen einddatum. De tool noemt hem zo en zegt het erbij.
- **Vervaldatum:** `ACCREDITATIE_VERVALDATUM` geldt alleen voor de termijn van een nieuwe opleiding.
- **Per opleiding:** de datums zeggen niets over kwaliteit; de tool geeft één opleiding per aanroep, geen ranglijst.

| Eigenschap | Details |
|------------|---------|
| Toegang | onderwijsdata.duo.nl, open data (CC0), via het gewone DUO-laadpad |
| Inhoud | Erkenning en accreditatiedatums per instelling en opleiding (CROHO) |
| Formaat | CSV, dagelijks bijgewerkt |
| Koppeling | `INSTELLINGSCODE` = instellingscode uit het register; `ERKENDEOPLEIDINGSCODE` = CROHO, vijf cijfers |

---

## Wettelijk collegegeld — Regeling financiën hoger onderwijs

Het wettelijk collegegeld staat in artikel 9 van de Regeling financiën hoger onderwijs
([BWBR0024005](https://wetten.overheid.nl/BWBR0024005)). De app haalt de wettekst (ruim 700 KB HTML) niet bij elke
vraag op: de bedragen staan in een kleine vaste tabel in `tools/collegegeld.py`, per studiejaar met de wetsversie en
de dag waarop ze zijn nagelezen. In de chat via `get_collegegeld`, één studiejaar per aanroep.
- **Voltijd en deeltijd:** per studiejaar het volledig wettelijk collegegeld (voltijd, artikel 7.45a, derde lid, WHW)
  en het minimum- en maximumbedrag van het gedeeltelijk wettelijk collegegeld (deeltijd en duaal, vierde lid). Het
  bedrag voor deeltijd of duaal kiest de instelling tussen die twee (artikel 7.45, tweede lid); dat bedrag staat niet
  in de wettekst.
- **Nagelezen op 03-11-2026:**

  | Studiejaar | Voltijd | Deeltijd en duaal (min–max) | Versie van de regeling |
  |---|---:|---:|---|
  | 2023/2024 | € 2.314 | € 1.377 – € 2.314 | geldend van 01-09-2024 |
  | 2024/2025 | € 2.530 | € 1.506 – € 2.530 | geldend van 01-09-2025 |
  | 2025/2026 | € 2.601 | € 1.548 – € 2.601 | geldend van 18-09-2026 |
  | 2026/2027 | € 2.694 | € 1.604 – € 2.694 | geldend van 18-09-2026 |
  | 2027/2028 | € 2.771 | € 1.650 – € 2.771 | vastgestelde wijziging, geldend van 01-09-2027 |

- **Verlaagd collegegeld:** tot en met 2023/2024 kon een eerstejaars verlaagd collegegeld betalen (vervallen per
  01-09-2024). Dat bedrag staat niet in de tabel; bij 2023/2024 zegt een noot het.
- **Geen open bron:** het instellingscollegegeld en andere bedragen die een instelling zelf vaststelt, zijn geen open
  data. De tool zegt dat bij elk antwoord, en het model noemt er geen bedrag voor.
- **Bijhouden:** jaarlijks rond 1 september (zie [Promoten naar playground](promoten.md#jaarlijks)). `bron:ping` wordt
  rood zodra het lopende studiejaar niet in de tabel staat.

| Eigenschap | Details |
|------------|---------|
| Toegang | wetten.overheid.nl, de wettekst; geen API, de tabel staat in de repo |
| Licentie | Geen: op wetten en besluiten van de overheid rust geen auteursrecht ([artikel 11 Auteurswet](https://wetten.overheid.nl/BWBR0001886)); de bron is [BWBR0024005](https://wetten.overheid.nl/BWBR0024005) |
| Inhoud | Wettelijk collegegeld per studiejaar: voltijd, en minimum en maximum voor deeltijd en duaal |
| Formaat | Vaste tabel in `tools/collegegeld.py`, met BWBR-ID, versiedatum en ophaaldatum |
| Koppeling | Studiejaar (startjaar) |

---

## Personeel van de universiteiten — UNL, WOPI (achter een vlag, test en playground)

Universiteiten van Nederland (UNL) publiceert jaarlijks het WOPI-personeelsbestand als xlsx met draaitabellen
([downloadpagina](https://www.universiteitenvannederland.nl/downloadbare-gegevens-personeel)). Het pakket leest het in
`onderwijsbronnen.unl`, de chat via `get_wo_personeel`. Alleen wo: voor hbo en mbo
bestaat geen open personeelsbestand per instelling, en de tool zegt dat bij zo'n vraag.
- **Achter een vlag:** `ENABLE_WO_PERSONEEL` staat sinds 6 december 2026 aan in `manifests/test` en
  `manifests/playground`, op besluit van de gebruiker; production houdt hem uit. UNL zegt niets over hergebruik
  ("De universiteiten zijn eigenaar van deze gegevens") en heeft hergebruik niet schriftelijk bevestigd. Er staat geen
  data van UNL in de repo: de tests gebruiken een synthetisch bestand met dezelfde XML-vorm
  (`onderwijsbronnen.unl.proefbestand`).
- **Records, geen cellen:** de lader leest de link naar de nieuwste editie van de pagina (de bestandsnaam verschilt per
  editie, `…WOPI_draaitabellen_tm_{jaar}.xlsx`) en daarna de caches van de draaitabellen (`xl/pivotCache`), gekozen op
  de naam van de brontabel, niet op hun nummer. De getoonde cellen tellen de rij "Totaal" bij een kolomsom dubbel
  (116.924 in plaats van 58.462 fte). Elk totaal is een som over de records.
- **Controles:** de velden van elke cache, 14 BRIN-codes in het jongste jaar en het jongste jaar gelijk aan de editie;
  wijkt er iets af, dan geeft de tool een bronfout en geen cijfer. Het bestand gaat door `defusedxml`.
- **GEZO:** de tool telt standaard zonder het HOOP-gebied Gezondheid (`gezo="excl"`), zodat de reeks vergelijkbaar
  blijft; met GEZO alleen op verzoek, één variant per antwoord, en de variant staat in de bronregel. Een keuze in het
  formulier telt als verzoek: bij een personeelsvraag over een universiteit vraagt het formulier met of zonder
  Gezondheid, met "Met Gezondheid" (het kopcijfer van UNL) aanbevolen. Zonder GEZO geeft de tool het totaal met GEZO
  van hetzelfde jaar ernaast (`met_gezo`, met het verschil uit code), en de Uitgangspunt-regel noemt de variant. Met
  GEZO is vóór 2006 niet vergelijkbaar (het medische personeel ging over naar de umc's): de tool weigert die jaren.
- **Eenheid:** standaard fte; personen per instelling bestaan alleen per leeftijdsklasse (vanaf 2005). Docent en
  onderzoeker bestaan vanaf 2005, vast en tijdelijk vanaf 2003. "Mannen" leidt de app niet af (totaal min vrouwen).
- **Wat er niet in staat:** inhuur, uitzendkrachten, studentassistenten, gastmedewerkers en umc-personeel; promovendi
  alleen als ze in dienst zijn. Vier wo-instellingen zijn geen lid van UNL (Theologische Universiteit Apeldoorn,
  Protestantse Theologische Universiteit, Universiteit voor Humanistiek, Theologische Universiteit Kampen): voor hen
  een vaste melding, geen 0. HOOP-gebied, salarisgroep en fte per leeftijd zijn (nog) niet ontsloten.
- **Controlewaarden (editie 2025, peildatum 31-12-2025):** Universiteit Utrecht 6.184,36 fte zonder GEZO, waarvan
  3.584,05 wetenschappelijk personeel; landelijk 58.462,07 fte zonder en 61.371,30 met GEZO. Het synthetische
  proefbestand reproduceert ze.

| Eigenschap | Details |
|------------|---------|
| Toegang | universiteitenvannederland.nl, downloadpagina; hergebruik nog niet bevestigd door UNL |
| Licentie | Onbekend: de [downloadpagina](https://www.universiteitenvannederland.nl/downloadbare-gegevens-personeel) noemt geen licentie ("De universiteiten zijn eigenaar van deze gegevens"); UNL heeft hergebruik niet schriftelijk bevestigd; sinds 6 december 2026 aan op test en playground op besluit van de gebruiker, production uit |
| Inhoud | fte per functiecategorie en vast/tijdelijk (Tabel 1), personen per leeftijdsklasse (Tabel 9), per universiteit |
| Formaat | xlsx met draaitabellen, één editie per jaar (mei tot november); runtime-cache van 24 uur, geen opslag |
| Koppeling | BRIN-code (`brincode` in de caches), via het register van de chat |
| ID | `unl:wopi` in het ID-contract; niet in `catalog(source="all")`. In de zoekcatalogus van de chat alleen met de vlag `ENABLE_WO_PERSONEEL`, als `via_tool` naar `get_wo_personeel` |
| Citaties en export | elk getal (fte, personen, aandeel) met citatie; de tabel staat in de store als `wopi:<brin>:…` met dataset `unl:wopi`, als CSV met inhoudshash te exporteren; de Telling zegt wat fte en personen tellen |

---

## Studiekeuzedatabase — Landelijk Centrum Studiekeuze (LCSK; alleen test en playground)

De Studiekeuzedatabase (SKDB) van het Landelijk Centrum Studiekeuze is de data achter Studiekeuze123
([studiekeuzedata raadplegen](https://lcsk.nl/over-ons/studiekeuzedata-raadplegen/)). Het pakket leest haar in `onderwijsbronnen.skdb`,
de chat via `get_studiekeuze`. Alleen hbo en wo: 109 hogescholen en universiteiten (ook niet-bekostigde) en
3.312 opleidingen, waarbij een opleiding één CROHO-code bij één BRIN op één vestiging is; per vorm (voltijd, deeltijd,
duaal) zijn het er ruim 4.400.
- **Alleen met een sleutel:** de API (`https://api.skdb.nl/v1`) vraagt een eigen Bearer-sleutel van LCSK,
  `STUDIEKEUZEDATABASE_API_KEY`. Die staat als secret op test en playground; development en productie hebben hem niet.
  Zonder sleutel staat `get_studiekeuze` niet in de toolset, staat het record niet in de zoekcatalogus, toont het
  startscherm geen studiekeuzevragen en het databronnenvenster geen rij LCSK (`tools/beschikbaarheid.py`, bron
  `studiekeuze`).
- **Dagexport:** de lader haalt in één request `/export/json` op, een ZIP van ongeveer 18 MB met één JSON-bestand per
  tabel (`instellingen`, `opleidingen`, `opleidingvormen`, `studies`, `studievormen`, `standaardonderwijsindelingvorm`,
  `doorstroombachelormaster`, `doorstroommbohbo`, `lotingopleidingendecentraleselecties`). Ontbreekt er
  een tabel, dan is de vorm veranderd en geeft de tool een bronfout, geen cijfer. De bestandsnaam geeft het
  versienummer van de data (`export-skdb-26.6-…`) en de exportdatum; de app laadt de export één keer per 24 uur
  (`core/actualiteit.py`, in het geheugen) en bewaart haar niet op schijf.
- **Bereikbaarheid:** `bron:ping` (`skdb-openapi`) leest dagelijks de openbare OpenAPI-spec, zonder sleutel
  (die staat niet in CI), en is rood zodra `/export/json` of een van de negen tabellen hierboven niet meer in de API
  staat. De inhoud van de export (velden, aantallen) ziet de ping niet: daar is de sleutel voor nodig.
- **Welke lading:** bij elke lading legt de app de versie, de exportdatum, de sha256 van het opgehaalde
  ZIP-bestand en de laaddatum vast (`skdb.Herkomst`). Versie, exportdatum en laaddatum staan in de bronregel en als
  peilmoment in de store (CSV-kop, selecties); de sha256 staat, zoals de md5 van een DUO-bestand, als `bronhash` in
  het manifest, de logregel en de CSV-kop, en met twaalf tekens in de bronregel onder het antwoord en op het
  dashboard, niet in het toolresultaat voor het model. LCSK levert alleen de export van vandaag: de snippet leest live,
  noemt in zijn kop de export die de app las en waarschuwt als hij een andere leest (een andere hash). Een export van
  een eerdere dag opnieuw lezen kan de snippet niet; of hij een door de gebruiker bewaard bestand mag lezen, is een
  open besluit.
- **Jaren uit de export:** het NSE-jaar (`enqueteJaar`) en het 1cijferHO-jaar (`eenCijferHoMeestRecenteJaar`, begin van
  het collegejaar) zijn de hoogste waarde in `opleidingvormen`. De tool noemt ze in de voorbehouden en de bronregel bij
  opleidingen en studies; ze staan niet vast in de code of de catalogus.
- **Inhoud:** per opleiding en vorm het NSE-oordeel (algemeen en tien thema's, schaal 1-5) met het aantal
  respondenten van het algemeen oordeel, doorstroom naar jaar 2 en diplomarendement (door LCSK berekend uit 1cijferHO,
  dat niet openbaar is), numerus fixus met capaciteit (Studielink); per opleiding de wettelijke vooropleidingseisen
  voor havo, vwo en mbo (RATHO); per landelijke studie het ROA-opleidingstype en de arbeidsmarkt van afgestudeerden per
  SOI-rubriek (mediaan salaris, werkloosheid, baan op niveau; CBS-microdata en NAE/HBO-monitor); de doorstroom van
  mbo-4-kwalificaties naar hbo-studies en van bachelors naar masters.
- **Andere bron leidend:** wat SKDB overneemt van een bron die de chat al heeft, toont de chat uit
  die bron, niet uit SKDB. Aantallen studenten en eerstejaars komen uit DUO (SKDB telt een andere populatie), het
  wettelijk collegegeld uit `get_collegegeld`, de accreditatie uit `get_accreditatie` en de aansluiting studie-baan uit
  ROA-AIS (de chat heeft een nieuwere editie). Van AIS neemt de tool alleen de koppeling studie → ROA-opleidingstype
  over (`roa_opleidingstype`), de sleutel naar de ROA-cijfers.
- **Wat er niet in staat:** mbo-opleidingen (van het mbo alleen waar mbo-4-gediplomeerden in het hbo naartoe gaan);
  een vraag over een mbo-instelling krijgt een vaste melding. Reeksen: de export is de stand van nu, één NSE-jaar en
  één 1cijferHO-jaar. Een vraag naar de tevredenheid (NSE) of de doorstroom naar jaar 2 per opleiding krijgt daarom
  geen vast formulier van studenten, instroom of diploma's met een trendoptie. Het aantal respondenten per NSE-thema: alleen het algemeen oordeel heeft een aantal; bij een
  thema noemt de chat dat aantal, met de zin dat het aantal per thema onbekend is. De landelijke thema's staan wel in
  de bron (`studievormen`) en in de weergave `studie`; de weergave `opleidingen` geeft alleen het landelijke
  algemeen oordeel, en zegt dat als beperking van de weergave, niet van de bron. Arbeidsmarktcijfers bestaan alleen
  voor voltijd hbo-bachelor, associate degree en wo-master, gaan over een SOI-rubriek, niet over één studie, en vormen
  geen reeks met CBS StatLine.
- **Koppelen:** `brin` is de instellingscode van RIO en DUO, `croho` de opleidingscode van RIO en DUO; daarmee vind je
  dezelfde opleiding in de DUO-bestanden en in RIO. `studiecode` is de landelijke studie van LCSK: meestal gelijk aan
  de CROHO-code, maar niet altijd (samengevoegde studies; bij 20 hbo-opleidingen wijkt ze af, niet bij ICT).
  Koppel daarom op `croho`, niet op `studiecode`. `brin` en `croho` zijn canonieke sleutels van
  `onderwijsbronnen.sleutels`: het catalogusrecord noemt ze als `koppelbaar_via`, en `relatie` noemt een
  SKDB-tabel en een DUO-tabel zo als koppelkandidaten.
- **Komend studiejaar tegenover het vorige:** de SKDB toont het aanbod van het komende studiejaar, DUO
  telt het vorige (peildatum 1 oktober). Een opleiding die na die peildatum begint, staat dus eerst alleen in de SKDB.
  Bij Avans (07GR) begint HBO-ICT (30020) op 1-9-2026 als opvolger van Informatica (34479, laatste instroom
  1-9-2025); de SKDB zette de oude Informatica-records al om naar 30020, DUO 2025 telt 34479 (928) en Technische
  Informatica (34475, 206), en geen 30020. Zuyd heeft hetzelfde patroon bij Technische Informatica (34475) in
  Maastricht. `koppel_data` geeft zo'n rij daarom niet als "geen DUO-rij": de reden komt uit de onderwijslicenties van
  RIO ("nieuw per 1-9-2026, nog niet in DUO 2025"), met de voorgangers en hun eigen DUO-aantal erbij, nooit opgeteld
  (zie `koppel_data` in `docs/tools.md`). De koppeling blijft brin + CROHO, zonder naamkoppeling of handmatige mapping:
  die veroudert met DUO 2026 en telt dan dubbel.
- **Schema en wat de chat ermee kan:** de export beschrijft zichzelf in `exporttabellen` (45 tabellen) en
  `exportkolommen` (639 kolommen). `onderwijsbronnen.skdb.schema` bouwt daaruit per tabel de omschrijving, de kolommen
  met type, de korrel (de parameters van het endpoint, zoals instelling × vestiging × product bij `tracks`), de
  relaties (tabellen waarvan de korrel in deze tabel staat), de jaarkolommen, de editie (versie, exportdatum, NSE- en
  1cijferHO-jaar) en wat een leeg veld betekent (niet gevuld, nooit 0). Per tabel staat erbij wat de chat ermee kan:
  een weergave van `get_studiekeuze` (de negen tabellen van de zeven weergaven), alleen in het pakket leesbaar
  (`skdb.load`, zoals `tracks`, `studieadvies` en `opendagen`), of bewust niet in de chat omdat een andere bron
  leidend is (`collegegelden`: de wettekst; `cijfersopleidingniveauland`: CBS StatLine). Kolommen die de chat volgens
  de afspraken hierboven niet toont (aantallen studenten en eerstejaars, accreditatiedatums, wettelijk collegegeld,
  aansluiting studie-baan, loon uit CBS-microdata) staan in het schema met de leidende bron in plaats van hun
  omschrijving. `search_catalog` vindt de bron op een tabelnaam ("tracks", "studieadvies") en op "skdb", en noemt de
  geraakte tabel met wat er kan; `dataset_details("skdb:studiekeuzedatabase")` geeft het overzicht van de tabellen,
  `dataset_details("skdb:studiekeuzedatabase/<tabel>")` het schema van één tabel, met de sleutels naar andere bronnen
  uit de connectoren van `relatie` (`instellingCode` = BRIN, `opleidingCode` = CROHO, `gemeenteCode`).
  *Licentie:* de omschrijvingen zijn het gegevenswoordenboek van LCSK (art. 11.1, databankrechten) en de repo wordt
  publiek gespiegeld. Daarom staan alleen de tabelnamen in de code (zoals de veldnamen in de proefexport, het voorstel
  in de afspraak "ja voor alleen veldnamen", waarop LCSK nog moet antwoorden); omschrijvingen, kolommen en types komen alleen
  uit de export van vandaag, in het geheugen, en gaan niet naar de catalogussite. Zoeken downloadt daarom niets; pas
  `dataset_details` haalt de export op (dezelfde lading als `get_studiekeuze`). Zoeken op een kolomnaam of een woord uit
  een omschrijving kan zo niet.
- **Licentie:** de [Algemene Leveringsvoorwaarden Data van LCSK, versie 25.1](https://lcsk.nl/over-ons/leveringsvoorwaarden/).
  - *Bronvermelding (art. 4.1 en 4.2):* bij elke uiting die op de data steunt de zin "Er is gebruik gemaakt van de data
    van Landelijk Centrum Studiekeuze.", met een link naar
    [lcsk.nl/over-ons/studiekeuzedata-raadplegen](https://lcsk.nl/over-ons/studiekeuzedata-raadplegen/), het
    versienummer van de data en bij NSE-cijfers "NSE {jaar}". De bronregel onder elk antwoord met de tool bevat dat
    alles, plus de oorspronkelijke bron van de weergave (zie [Bronnen onder een antwoord](#bronnen-onder-een-antwoord)).
  - *Melding bij publicatie (art. 4.6):* binnen drie weken na publicatie een link of pdf naar info@lcsk.nl; een actie
    bij livegang op playground.
  - *Geen indruk van samenwerking (art. 4.5):* de app wekt niet de indruk dat LCSK haar steunt of eraan meewerkt.
  - *Geen doorlevering:* er staat geen data van LCSK in de repo en het pakket levert er geen mee. De tests gebruiken
    een synthetische export met dezelfde vorm (`onderwijsbronnen.skdb.proefbestand`, verzonnen getallen). Een snippet
    haalt de export zelf op, met de eigen sleutel van wie hem draait.
  - *Publieke verantwoording bij selectie en ranking (art. 5):* zie hieronder.

### Verantwoording: hoe de app selecteert, sorteert en afrondt

Artikel 5 van de leveringsvoorwaarden vraagt dat wie uit de data een selectie of rangorde maakt, publiek uitlegt hoe.
Dit is die uitleg voor `get_studiekeuze` (`tools/studiekeuze.py`, rekenen in `onderwijsbronnen.skdb.overzicht`). Het
taalmodel kiest alleen de weergave en de filters uit de vraag; selecteren, sorteren, afronden en het landelijke oordeel
doet de code, en het model neemt de getallen letterlijk over.

- **Selectie:** een opleiding komt in de uitkomst als ze aan alle opgegeven filters voldoet: instelling (BRIN-code;
  een naam wordt een BRIN via de export of het register van de chat), opleiding (CROHO-code of studiecode), hbo of wo,
  graad, vorm, plaats van het bezoekadres en "alleen met numerus fixus". Een naam van een opleiding wordt de studiecode
  van de landelijke studie waar hij bij hoort: de naam past op woordbegin bij de naam van een opleiding in de selectie
  of bij de naam van de studie. Zo komen alle aanbieders van die studie in de uitkomst, ook als een instelling haar
  opleiding anders noemt ("Verpleegkunde" en "Opleiding tot Verpleegkundige" zijn beide studiecode 34560), en zegt de
  uitkomst hoeveel rijen op de naam alleen pasten van het totaal. Die regel geldt in elke weergave: `opleidingen`,
  `vergelijking`, `numerus_fixus`, `toelating`, `studie` en de twee doorstroomweergaven. In `numerus_fixus` komen zo
  de rijen van elke opleiding van de studie, ook als de instelling haar opleiding met loting anders noemt of er een
  eigen CROHO-code voor heeft. De weergaven per studie (`studie` en doorstroom) vinden daarnaast een studie zonder
  opleiding in de export op haar eigen naam. Een naam is exact als hij gelijk is aan de naam van de studie of van een
  opleiding van die studie: past hij zo bij één studie, dan is het die; "Fysiotherapie" is de naam van een hbo-master
  en van de hbo-bachelors van "Opleiding tot Fysiotherapeut", en geeft dus de keuze. Een opleiding zonder studiecode
  blijft vindbaar op haar eigen naam. Passen er meer instellingen of landelijke studies bij een naam, dan kiest de
  gebruiker; de app gokt niet. Geeft een weergave op een naam 0 rijen terwijl die naam bij landelijke studies hoort,
  dan noemt de uitkomst die studies (`studies_bij_naam`) en zegt ze dat de opleiding bestaat: alleen deze weergave
  met deze selectie geeft niets. Zonder instelling,
  opleiding, plaats of numerus fixus geeft de weergave `opleidingen` geen lijst (te veel om zinnig te tonen). Er wordt
  geen opleiding weggelaten om haar cijfers, en er wordt niets geschat of aangevuld.
- **Plaats:** het filter `plaats` van de weergave `opleidingen` kiest de opleidingen met een vestiging (bezoekadres)
  in die plaats, van alle instellingen; met "alleen met numerus fixus" zijn dat de opleidingen met een numerus fixus
  in de plaats. De plaatskaart van de chat komt, net als bij een telling, alleen bij een vraag naar een aantal
  (hoeveel, aantal, studenten en dergelijke) bij een plaats die ook in instellingsnamen staat. Gaat zo'n vraag over
  opleidingen in die plaats ("Welke hbo-opleidingen in Rotterdam hebben een numerus fixus en hoeveel plaatsen hebben
  ze?"), dan is de eerste optie "Opleidingen met een vestiging in Rotterdam (alle instellingen)", naast de
  instellingen met de plaats in hun naam. Die keuze gaat als plaatsfilter naar de tool. Zonder zo'n woord ("Welke
  hbo-opleidingen in Rotterdam hebben een numerus fixus?") komt er geen plaatskaart. Een telling van studenten in een
  plaats houdt de kaart met instelling of woonplaats.
- **Volgorde:** standaard alfabetisch op instelling, opleiding, plaats en vorm: geen rangorde. Alleen als de vraag
  erom vraagt, sorteert de tool aflopend op één cijfer: het NSE-oordeel of de doorstroom naar jaar 2. Opleidingen
  zonder dat cijfer komen achteraan, gelijke waarden op naam. Elke rangorde krijgt het vaste voorbehoud dat het een
  rangorde op één cijfer is en geen oordeel over de kwaliteit van een opleiding. Alleen bij een rangorde op het
  NSE-oordeel hoort het aantal respondenten erbij; bij doorstroom en rendement niet, want `nse_respondenten` is het
  aantal antwoorden op de enquête en zegt niets over de omvang van het cohort of de zekerheid van die cijfers. De app
  maakt geen samengestelde score en geen top-lijst over meer cijfers. Een staafgrafiek (`create_plot`) van een tabel
  van de Studiekeuzedatabase, of van een selectie daarop, houdt de volgorde van de rijen: op naam, of de rangorde waar
  de vraag om vroeg. De grafiek sorteert niet zelf op waarde en laat geen rij weg; een rij zonder waarde is een lege
  staaf, en de uitkomst noemt haar. Bij andere bronnen staat een staafgrafiek over één cijfer wel aflopend.
- **Vergelijking:** de weergave `vergelijking` zet alle aanbieders van één landelijke studie onder elkaar, op naam:
  per opleiding en vorm de eigen waarde (NSE-oordeel, doorstroom naar jaar 2, diplomarendement) naast de landelijke
  waarde van LCSK en het aantal aanbieders in die vorm. Geen rang, geen top-lijst en geen gemiddelde van de rijen; de

  uitkomst noemt de studiecode en telt per vorm hoeveel aanbieders elk cijfer hebben. Het diplomarendement per
  opleiding komt hier uit de SKDB (binnen de nominale duur plus een jaar), niet uit een CBS-cohorttabel: een
  vergelijking per opleiding ("de bachelor Psychologie aan alle universiteiten: NSE-oordeel, doorstroom naar jaar 2 en
  diplomarendement") krijgt daarom geen formulier met een CBS-termijn (na 4, 5 of 7 jaar). Een staafgrafiek ervan staat
  ook op naam, zoals de tabel.
- **Geen eigen rangorde van het taalmodel:** de systeemprompt verbiedt een eigen rangorde, top-lijst of gemiddelde op
  deze cijfers. Rekent het model toch in `run_analysis` op een tabel van de Studiekeuzedatabase een rangorde, top-lijst
  of gemiddelde uit, dan zet de app een vaste melding bij het resultaat dat het geen rangorde mag presenteren en de
  vergelijking moet gebruiken. De app herkent: `rank`, `mean`, `median`, `average` (`np.average`), `describe`,
  `nlargest`, `nsmallest`, `idxmax`, `idxmin` en `sorted(...)`, ook als tekst in `agg`, `aggregate` of `transform`
  (`agg({'k': ['mean']})`); `sort_values` met `head`, `tail`, `iloc[...]` of `nth`; een rang via een som over een
  vergelijking (`(allv > h).sum() + 1`, `sum(v > h for v in allv)`); en een som gedeeld door een aantal
  (`v.sum() / len(v)`, `/ v.count()` of `/ v.size`). Alleen filteren of één rij kiezen geeft geen melding. Die
  melding blokkeert niet, want zulke aanroepen kunnen ook iets anders doen; een rangorde die toch in een antwoord
  staat, rust dan niet op deze verantwoording.
- **Toelating:** de weergave `toelating` geeft per opleiding (CROHO-code) de wettelijke vooropleidingseisen zoals LCSK
  ze uit de regeling (RATHO) overneemt, één rij per gelijke set eisen met de instellingen die haar noemen: meestal één
  rij per opleiding, twee als één instelling andere eisen noemt. Ze vraagt een opleiding of een instelling. Op naam
  van de opleiding, zonder rangorde. Een
  instelling kan meer vragen (selectie, numerus fixus, deficiënties); de tool zegt dat erbij.
- **Doorstroom:** de rang (1 is de grootste stroom) is die van LCSK; de app rekent hem niet opnieuw uit. Het aandeel
  is van alle gediplomeerden van de mbo-opleiding of bachelor, niet van wie doorstroomt.
- **Afronding:** NSE-oordelen op twee decimalen, percentages op één decimaal, aantallen en bedragen zoals LCSK ze
  levert. Een leeg veld blijft leeg: de app noemt dan geen getal, ook geen 0. Numerus fixus is de capaciteit van het
  nieuwste studiejaar, opgeteld over de taaltrajecten van dezelfde opleiding en vorm.
- **Landelijk oordeel:** naast het NSE-oordeel van een opleiding staat `nse_oordeel_landelijk`, het oordeel over
  dezelfde landelijke studie in dezelfde vorm over alle instellingen samen, zoals LCSK het berekent (tabel
  `studievormen`). Het is geen gemiddelde van de getoonde rijen.
- **Onzekerheid:** het antwoord noemt bij een NSE-oordeel het aantal respondenten. Een oordeel of thema op minder dan 30 respondenten, of
  een thema zonder bekend aantal (geen algemeen oordeel in die rij), markeert de code zelf als onzeker (`nse_onzeker`), en een verschil van een paar honderdsten heet geen verschil.
- **Omvang:** het toolresultaat toont hooguit 15 rijen (de thema's van de NSE alleen bij hooguit 3) en zegt hoeveel er
  zijn; de hele selectie staat in de store (`skdb:<weergave>:…`, dataset `skdb:studiekeuzedatabase`).
- **Dashboard Opleidingen:** dezelfde rijen per opleiding van één instelling, op naam en zonder rangorde; wat het toont
  en zijn eigen verantwoording staan in [Dashboards](dashboards.md#opleidingen-studiekeuzedatabase).

| Eigenschap | Details |
|------------|---------|
| Toegang | api.skdb.nl, Bearer-sleutel van LCSK (`STUDIEKEUZEDATABASE_API_KEY`); alleen test en playground |
| Inhoud | NSE, doorstroom, rendement, numerus fixus per hbo- en wo-opleiding en vorm; vooropleidingseisen (RATHO) per opleiding; ROA-opleidingstype en arbeidsmarkt per SOI-rubriek; doorstroom mbo-hbo en bachelor-master. Niet: aantallen studenten en eerstejaars (DUO), collegegeld, accreditatie, aansluiting studie-baan (ROA) |
| Formaat | dagelijkse JSON-export als ZIP (`/export/json`, ongeveer 18 MB); runtime-cache van 24 uur, geen opslag |
| Koppeling | `brin` = BRIN-code van RIO en DUO, `croho` = CROHO-code; `studiecode` is van LCSK en niet altijd een CROHO-code |
| Licentie | Algemene Leveringsvoorwaarden Data van LCSK (v25.1): verplichte bronvermelding met link, versie en NSE-jaar, melding binnen drie weken na publicatie, geen doorlevering, publieke verantwoording bij selectie en ranking (hierboven) |
| ID | `skdb:studiekeuzedatabase`; in de zoekcatalogus van de chat alleen waar de sleutel staat, als `via_tool` naar `get_studiekeuze`. Het schema van één tabel: `skdb:studiekeuzedatabase/<tabel>` in `dataset_details` |

---

## ID's: één contract `bron:id`

Elke dataset heeft één getypeerde sleutel `bron:id`, bijvoorbeeld `cbs:85423NED`, `duo:p01hoinges`,
`rio:aangeboden-opleidingen` of `roa:ais2030` ([ADR-010](architecture-decisions.md)). Het pakket
`onderwijsbronnen` normaliseert elke vorm naar die sleutel (`parse_bron_id`, `normaliseer_bron_id`): met of zonder
voorvoegsel (`cbs:`, `cbs_`, `rio/`, `duo:`), in elke hoofdletterspelling, en in de spelling van de catalogus (CBS
schrijft `85423NED` naast `80040ned`). Een kale ID die bij twee bronnen past, is een fout met de opties, nooit een
stille keuze; een test bewaakt dat geen ID in twee bronnen voorkomt. Alle vormen die in opgeslagen recepten en
gesprekken staan (de nulmeting, `tests/fixtures/bron_id_vormen.json`), blijven geldig.

De chat gebruikt alleen dit contract, via `tools/bron_ids.py`; de vlag `BRON_ID_CONTRACT` en de oude herleiding
zijn weg. Het model ziet de ID's zoals voorheen: zonder voorvoegsel, en `search_catalog` kent nog
`source="riodata"` (een waarde die het model kiest; wijzigen vraagt eerst een eval).

## Bronnen onder een antwoord

Onder een antwoord met data staat het blok **Bronnen**: elke dataset die de beurt las, één keer, met titel, periode en dataset-ID. De lijst komt uit de stappen van de beurt, niet uit de tekst van het model.

Een CBS-regel eindigt met de dag waarop CBS de tabel het laatst bijwerkte en de dag waarop de app hem ophaalde: "…, bijgewerkt door CBS op 20-10-2026, opgehaald op 02-11-2026". De eerste datum vraagt de app bij het laden live aan CBS (`TableInfos.Modified`), met de catalogus als terugval. Een opgehaalde tabel en de CBS-metadata gelden 24 uur; daarna haalt een gesprek dat ze nog gebruikt ze opnieuw op.

Elke regel is een link naar de bronpagina van die dataset, die in een nieuw tabblad opent. Het is dezelfde link als onder een grafiek in een rapport: voor CBS de StatLine-tabelpagina, voor de andere bronnen de documentatie-URL uit de catalogus. Op een telefoon is de hele regel aan te tikken.

Het bronblok van een dashboard (`url`) en `bewijs.verwijzing` in de MCP-server geven dezelfde link, zonder het bestand:
bij DUO de datasetpagina, niet het datasetsoverzicht (`…/dataset/<id>`), en bij CBS de StatLine-tabelpagina, niet de
OData-JSON. Kent de catalogus de dataset of de link niet, dan is er geen link.

| Bron | Link naar |
|------|-----------|
| CBS | de tabelpagina op StatLine, bijv. `https://opendata.cbs.nl/#/CBS/nl/dataset/85423NED/table` (niet de OData-JSON; het ID in de spelling van de catalogus) |
| DUO | de datasetpagina in de DUO-portal, bijv. `https://onderwijsdata.duo.nl/datasets/p01hoinges`; onder een rapportgrafiek de pagina van het geladen bestand (`…/datasets/p01hoinges/resources/<resource-id>`) |
| RIO | het register in de RIO-API, ook bij een opzoeking per instelling (`erkenningen`) |
| UWV | UWV Open Match op data.overheid.nl |
| ROA | de dataset AIS 2030 (DOI) |
| Onderwijsinspectie (bg en po-so-vo), DUO-indicatoren mbo, DUO-kwaliteitsafspraken mbo | het gelezen bestand zelf |
| Wettelijk collegegeld | artikel 9 in de versie van de regeling op wetten.overheid.nl |
| UNL, WOPI | de downloadpagina van UNL; de regel is vast: "WOPI {jaar}, Universiteiten van Nederland, peildatum 31-12-{jaar}, excl. sector Gezondheid" (of incl.) |
| LCSK, Studiekeuzedatabase | de pagina [studiekeuzedata raadplegen](https://lcsk.nl/over-ons/studiekeuzedata-raadplegen/) van LCSK; de regel is vast: "Studiekeuzedatabase {versie} ({herkomst}), Landelijk Centrum Studiekeuze, export van {datum}, opgehaald op {laaddatum}, sha256 {eerste 12 tekens}. Er is gebruik gemaakt van de data van Landelijk Centrum Studiekeuze.", met als herkomst per weergave het NSE-jaar en de oorspronkelijke bron, bijv. "NSE 2026; studieverloop uit 1cijferHO 2025, bewerkt door LCSK" (verplicht volgens de leveringsvoorwaarden) |

Een regel heeft bewust geen link:

- **De catalogus kent de dataset niet, of heeft er geen http(s)-adres voor.** De app gokt geen link; de regel blijft tekst. Alleen een `http://`- of `https://`-adres wordt een link, op de server en nog eens in de browser.
- **Het antwoord is van vóór deze wijziging.** Een eerder bewaard gesprek toont zijn bronnen als tekst; de links worden niet achteraf toegevoegd.

Kopiëren en de gespreksexport geven de bronnen als tekst, zoals voorheen.

**Een tweede bron bij een vaste maat.** Staat de maat van een antwoord in de gecureerde koppeltabel
`data/bronparen.toml`, dan haalt code ook de andere bron op hetzelfde niveau en staat die bron ook in de Bronnen. Nu is
dat één paar: mbo-studenten landelijk, CBS 85354NED tegenover DUO "Mbo-studenten per instelling" opgeteld over alle
instellingen, met dezelfde leerwegen als het hoofdgetal (bij "bol en bbl" zonder examendeelnemers, zoals CBS Totaal
mbo (excl. extranei)). De regel "**Ter controle:**" onder het antwoord noemt het getal van de tweede bron, de gekozen
afbakening, het verschil en de bekende redenen uit de tabel. Welke bronnen een paar zijn, hoe een paar erbij komt en wat de kruiscontrole niet zegt:
[Domeinregels, "Bronparen"](domeinregels.md#bronparen).

---

## Actualiteit van de bronnen

De pagina **Actualiteit van de bronnen** (`/bronnen`, link onderaan de startpagina) toont per bron en per
dataset hoe actueel de data is: de laatste periode of editie, de laatste wijziging, de status (voorlopig of
definitief), de frequentie en een verwachte volgende editie. Dezelfde inhoud geeft
[`GET /api/bronactualiteit`](api.md#infrastructuur) en de MCP-resource
`onderwijscatalogus://bronactualiteit`. Code:
`core/bronactualiteit_overzicht.py`. Een bron die in deze omgeving uit staat, staat er niet: de Studiekeuzedatabase
alleen waar haar sleutel staat, met dezelfde regel als de chat (`tools/beschikbaarheid.py`). Gearchiveerde CBS-tabellen
en datasets die de chat alleen via een eigen tool opvraagt staan niet in de lijst; per bron staat hoeveel, zodat de
lijst sluit met `/api/catalog/counts` (`aantal_getoond`, `aantal_gearchiveerd`, `aantal_via_eigen_tool`,
`aantal_totaal`, #1635).

Drie regels gelden voor elke bron:

- **Uit de catalogus, niet live.** Alles komt uit de metadata die de app al heeft: de catalogus van `onderwijsbronnen`
  (het broncontract, en bij CBS de vastgelegde TableInfos). Voor de pagina gaat geen verzoek naar een bron, dus een
  trage bron houdt haar niet op. Of een bron nu antwoordt, komt uit de [bronstatus](operatie.md#bronstatus-in-de-app):
  een bron die niet antwoordt staat er als "niet bereikbaar", met de laatst bekende stand uit de catalogus.
- **Een verwachte editie alleen uit de bron.** De app rekent geen volgende datum uit de frequentie. Noemt de bron zelf
  niets, dan is de verwachte editie "onbekend" en staat er "frequentie: …, laatste update …".
- **Een datum zoals de bron hem geeft.** Datums staan er letterlijk (`2026-04-14`), niet omgerekend. Een veld dat de
  bron niet levert, is "onbekend".

| Bron | Welke datasets | Laatste periode of editie | Laatste wijziging | Status | Verwachte volgende editie |
|------|----------------|---------------------------|-------------------|--------|---------------------------|
| CBS | de tabellen die de chat kan laden, zonder de gearchiveerde | de laatste periode in de TableInfos (`perioden.codes`) | `TableInfos.Modified` uit de catalogus (`_laatste_update`) | de status van die laatste periode (Voorlopig, Nader voorlopig, Definitief) | de zin van CBS onder "Wanneer komen er nieuwe cijfers?" in de TableInfos van die tabel, letterlijk, met de tabel als bron; zonder zo'n zin "onbekend" |
| DUO | de datasets die de chat kan laden | de periode uit de catalogus | `metadata_modified` van het CKAN-pakket toen de catalogus het vastlegde | voorlopig of definitief uit de gecontroleerde beschrijving (`_tijd`), anders "onbekend" | onbekend: DUO noemt geen datum |
| RIO | de registers die de chat kan laden | "actueel": een live register | onbekend (geen wijzigingsdatum per register) | onbekend (een register kent geen voorlopige cijfers) | onbekend |
| UWV | Open Match | de laatste peildatum (`2023-05-16`), met de leeftijd van de stand in dezelfde woorden als op de dashboards (`ouderdom_tekst`) | onbekend (bevroren reeks) | onbekend | onbekend |
| ROA | AIS tot 2030 en tot 2028 | de nieuwste editie in de catalogus | de DataverseNL-release van die editie | onbekend (ROA markeert niets als voorlopig) | onbekend |
| Studiekeuzedatabase (LCSK), alleen met haar sleutel | de Studiekeuzedatabase | onbekend (de exportdatum staat pas in een lading) | onbekend | definitief | onbekend |

**Onder een antwoord.** Las een data-antwoord voorlopige CBS-cijfers, dan staat er één regel onder: "Let op: voorlopig
cijfer: 2025/26 in 85423NED. CBS kan het nog herzien." Noemt CBS in de TableInfos van een gelezen tabel een dag voor de
volgende cijfers die binnen 30 dagen valt, dan staat er ook "Nieuwe editie verwacht op <dag> (bron: CBS,
tabelinformatie <tabel> …)". Een kwartaal of maand is geen dag: dan geen regel. Beide regels gaan mee in de kopie, de
gespreksexport en de CSV-kop (`message_end`, veld `actualiteit`; `agent/bronvermelding.py`).

---

## Catalogus doorzoeken

De assistent kan de catalogus van CBS, RIO, DUO, ROA en UWV doorzoeken met `search_catalog`; UWV- en ROA-treffers (AIS 2030) noemen de tool waarmee ze op te vragen zijn; oudere ROA-edities zijn gemarkeerd als niet via de chat op te vragen. Gebruik dit als je niet zeker weet welke dataset je nodig hebt:

> *"Welke datasets zijn beschikbaar over zij-instroom?"*

> *"Zoek naar datasets over onderwijspersoneel."*
