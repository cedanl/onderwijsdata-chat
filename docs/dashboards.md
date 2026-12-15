---
icon: lucide/layout-dashboard
---

# Dashboards

De app heeft op de pagina `/dashboards` vaste dashboards per onderwijsinstelling: drie (Mijn instelling, Arbeidsmarkt
en Landelijk), en waar de Studiekeuzedatabase aan staat vier, met Opleidingen (test en playground). De LLM-gestuurde dashboardbouwer is verwijderd; een analyse delen gaat met een rapport.

Een dashboard openen voegt een regel aan de geschiedenis van de browser toe: de terugknop van de browser en
"← Dashboards" brengen je terug naar de galerij (zie [Routing](routing.md#rapporten-en-dashboards-openen)).

---

_Verschillen die bewust zijn, zoals twee vergelijkingskoppen met een ander aantal: [Bekende afwijkingen](bekende-afwijkingen.md)._

## Vaste dashboards

De frontend toont drie dashboards, en waar de Studiekeuzedatabase aan staat vier; ze halen hun cijfers uit de eindpunten hieronder. Beide zijn er zolang `ENABLE_DASHBOARDS`
op `true` staat (standaard uit in de code; op test en playground staat hij aan, op productie uit).

| Dashboard in de UI | Eindpunten | Inhoud |
|--------------------|------------|--------|
| **Mijn instelling** | `/api/dashboard/regio`, `/api/dashboard/rendement`, `/api/dashboard/financien`, `/api/dashboard/personeel` | Een samenvatting en een inhoudsopgave (zie hieronder); kerncijfers (de enige tegels voor ingeschrevenen, eerstejaars en gediplomeerden, elk met de verandering ten opzichte van vorig jaar; de secties eronder tonen alleen het regiototaal, het geslacht en de diploma's per 100 ingeschrevenen als tegel), ingeschrevenen, sectoren, eerstejaars, gediplomeerden, bij ho geslacht, de regionale vergelijking en de kaart; mbo: leerwegen en ingeschrevenen per hoofdgroep, en diploma's na 3 jaar per eerstejaars met in dezelfde tegelrij het jaarresultaat, diplomaresultaat en de nieuwe vsv'ers uit het jaardocument van DUO, vergeleken met de landelijke groep van DUO (alle roc's of alle beroepscolleges); hbo en wo: een noot waarom daar geen rendement staat, en met de Studiekeuzedatabase (`STUDIEKEUZEDATABASE_API_KEY`) een verwijzing naar het dashboard Opleidingen voor het diplomarendement per opleiding; de financiën van het bestuur; wo met `ENABLE_WO_PERSONEEL`: het personeel uit WOPI |
| **Arbeidsmarkt** | `/api/dashboard/arbeidsmarktmatch`, `/api/dashboard/regio` | Een samenvatting en een inhoudsopgave; bovenaan het oordeel van ROA per opleidingssector (de ITA-typering 2030) voor de arbeidsmarktregio van de instelling en landelijk; gediplomeerden tegen vacatures per sector, zonder eigen oordeel; ROA (schoolverlaters en prognoses per opleidingsniveau) en de vacatures in de provincie |
| **Landelijk** | `/api/dashboard/nationaal` | Een samenvatting en een inhoudsopgave; positie per sector, marktaandeel, trend van de eigen sectoren en de ranking van alle instellingen van hetzelfde type; bij het mbo heten de koppen naar de leerwegen ("Positie per leerweg", "Marktaandeel per leerweg", "Eigen leerwegen over tijd"), bij hbo en wo naar de sectoren |
| **Opleidingen** (alleen met de sleutel van LCSK) | `/api/dashboard/opleidingen` | Een samenvatting en een inhoudsopgave; hbo en wo: per opleiding en vorm het NSE-oordeel, doorstroom, diplomarendement en numerus fixus naast het landelijke cijfer van LCSK (ook de landelijke doorstroom), met een zoekveld en een vaste kop en eerste kolom, de NSE-thema's, de arbeidsmarkt van de opleidingsrichting met het ROA-opleidingstype en de numerus-fixuslijst; zie [Opleidingen](#opleidingen-studiekeuzedatabase) |

**Bronnen.** De dashboards rekenen met DUO (open onderwijsdata per instelling, en de financiële verantwoording per
bestuur), CBS-tabel 83599NED (openstaande vacatures per kwartaal, per provincie en bedrijfstak, licentie CC BY 4.0;
sinds de overstap; daarvoor de UWV-momentopname van mei 2023), ROA AIS tot 2030 (schoolverlaters en prognoses,
landelijk per opleidingsniveau, en de prognose per opleidingssector en -subsector voor de arbeidsmarktregio of de
provincie) en, alleen met `ENABLE_WO_PERSONEEL`, WOPI van Universiteiten van Nederland (personeel per
universiteit); Opleidingen met de Studiekeuzedatabase van LCSK. Andere CBS-data gebruiken ze niet; de indeling in
arbeidsmarktregio's (per gemeente) komt ook van CBS. Over de landelijke CBS-maat van de chat:
zie "Landelijk, groei en het regiogemiddelde" hieronder.

**Frontend.** De dashboards staan in `frontend/src/components/dashboards/` (een map per dashboard, gedeelde delen in
`shared/`) en tekenen met Chart.js (`react-chartjs-2`); alleen de kaart is een Plotly-figuur die de backend bouwt.
Die kaart (de sectie "Locaties" op Mijn instelling) laadt pas als de sectie bijna in beeld is (`useInBeeld`, 600 px
voor ze in beeld scrolt): dan starten de Plotly-chunk en de basiskaart tegelijk, en tekent Plotly zodra beide er zijn.
Tot dan houdt een lege plaats de hoogte van de kaart vast; de waardentabel en de regel "Niet op de kaart" staan er
meteen. Eenmaal getekend blijft de kaart staan, ook als ze weer uit beeld scrolt. Een browser zonder
`IntersectionObserver` laadt de kaart meteen.
`WorkbookViewer` laadt ze lazy, zodat de rapportenroute Chart.js niet meelaadt. De legenda tekent `Grafiek`
(`shared/grafiek.jsx`) zelf, als een rij knoppen boven het canvas: per reeks een knop met kleur en label en
`aria-pressed` (zichtbaar of niet), die de reeks aan- of uitzet. De legenda van Chart.js staat op het canvas en werkt
alleen met de muis; deze knoppen werken ook met Tab en Enter of spatie (WCAG 2.1.1). Een grafiek vraagt erom met
`plugins.legend.display: true`; Chart.js krijgt dan `display: false`, en `labels.filter` (alleen de eigen lijn tussen
de peers) bepaalt welke reeksen een knop krijgen. Een reeks die verborgen begint (`hidden: true`) begint met
`aria-pressed="false"`. Een liggende staaf noemt elke categorie op de as: `categorieTicks` in `shared/chart-opts.js`
zet `autoSkip` uit voor elke liggende staaf, `labelRegels` breekt een lang label af in regels (ook een woord dat
langer is dan de as, met een streepje) en `staafHoogte` geeft elke categorie de ruimte voor haar regels (eerder
sloeg Chart.js bij veel categorieën elk tweede label over, en viel op 390 px de voorkant van een lang woord weg). De tests staan in `frontend/src/__tests__/dashboard*.test.js` (bouwfuncties, legenda,
laden, lege en mislukte lading, cijfers, toegankelijkheid) en voor de backend in `tests/test_dashboard_*.py` en
`tests/test_instellingen.py`.

**Samenvatting.** Elk dashboard begint, onder de badges, met een blok "Samenvatting" van 2-3 zinnen
(`DashboardSamenvatting` in `shared/shell.jsx`, een `<section aria-label="Samenvatting">` met gewone alinea's). Code
maakt de zinnen, één pure functie per dashboard in `shared/samenvatting.js`, op dezelfde payload en met dezelfde
rekenregels als de tegels en grafieken; er komt geen taalmodel en geen verzoek aan te pas. Daarom hebben de dashboards geen
AI-markering ([AI Act art. 50](compliance/ai-act-art-50.md#dashboards)). Een zin noemt alleen
getallen die het dashboard ook toont, met "ten minste" waar de tegel dat zegt, en alleen het eerste en het laatste jaar
van een reeks. De richting staat er in woorden (meer, minder of gelijk), zonder oordeel en zonder oorzaak; percentages
hebben één decimaal en een komma. Ontbreekt een reeks, dan valt haar zin weg; zonder zinnen staat er geen blok. Mijn
instelling noemt de ingeschrevenen en hun verandering, die van het regiototaal of landelijke totaal, het aandeel daarin
en anders de eerstejaars; Landelijk de plaats in de ranking en het grootste eigen aandeel per sector of leerweg;
Arbeidsmarkt de sector met de meeste gediplomeerden en de openstaande vacatures in de provincie (geen label als
schaarste of overaanbod); Opleidingen de tellingen van het overzicht, zonder gemiddelde of rangorde.

**Inhoudsopgave.** Onder de samenvatting staat op elk dashboard dezelfde inhoudsopgave (`Inhoudsopgave` in
`shared/inhoudsopgave.jsx`): één regel links naar de hoofdsecties (h2), die op een telefoon afbreekt. Alleen een sectie
die rendert en data heeft, krijgt een link (geen ROA-link als ROA niet laadde, geen Toelating zonder numerus fixus), en
er staat pas een inhoudsopgave bij drie of meer secties. Een klik brengt de kop in beeld in `.wb-viewer-content` en zet
de focus erop (`SectionHeader` met `id`, `tabIndex={-1}`); de `?id=` van de dashboardlink blijft staan. Op papier staat
de inhoudsopgave niet.

Elk dashboard ontvangt een `instelling` query-parameter en retourneert JSON met figuren, data en bronvermeldingen
(`bronnen`, zie hieronder). De data komt uit het package `data/dashboards/`, per dashboard een module (zie
[De code](#de-code)).
`/api/dashboard/instroom` is weg: geen dashboard gebruikte het, en wat het gaf, staat ook in `regio`. Het pad
geeft 410 met die uitleg; elk ander pad onder `/api/dashboard/` of `/api/dashboards` geeft 404 met de eindpunten
erin, geen kale 404 (`routes/instellingen.py`). `tests/test_openbare_oppervlakte.py` houdt de eindpunten in de
API, in `docs/api.md`, in deze pagina en in de hooks van de frontend gelijk.

## Waarop `instelling` zoekt

De parameter is een van deze sleutels, exact en hoofdletterongevoelig (`resolve_alias` in `data/instellingen.py`):

- de naam uit het register (`/api/instellingen`), ook met "de" of "het" ervoor;
- een afkorting uit `ALIASSEN` of een SRAM-naam ("HU", "VU", "ROC MN");
- een instellingscode (BRIN) uit DUO, zoals `25DW` of `21cy`. Heeft een instelling er meer (Curio: 21CY en 25LX), dan
  staan ze alle in `instellingscodes` van het register en vindt elke code de instelling. Een naam of afkorting
  die zo heet als een code, gaat voor.

Het antwoord noemt in `instelling` de registernaam. Is de instelling onbekend, dan is `gevonden` `false`. Bij
`/api/dashboard/regio` staan dan in `beschikbare_instellingen` hooguit vijf namen die er sterk op lijken (een tikfout,
gelijkenis vanaf 0,85); lijkt er geen op, dan is die lijst leeg en zegt `geen_suggesties` waarop te zoeken). Het DUO-bestand heeft niet elke instelling (Horizon College en ROC Friese Poort ontbreken): de melding zegt dat
de instelling niet in het bestand staat, niet dat de naam fout is. Een bron die niet laadde, geeft 503, geen
`gevonden: false`.

## Bronvermeldingen: het bronblok

Een gevonden instelling krijgt in elke payload `bronnen`: per gebruikte bron één regel (`data/bronblok.py`).
De footer, de bronbadge en de ROA-teksten bij de grafieken tonen dit blok; de frontend heeft geen vaste bronlijst.
De `url` is dezelfde bronlink als onder een antwoord in de chat (`catalog.documentatie_url`): de StatLine-tabel voor CBS,
de datasetpagina in de DUO-portal voor DUO.

```json
{
  "bron": "DUO",
  "dataset": "gediplomeerde-mbo-studenten",
  "titel": "Gediplomeerde mbo-studenten",
  "url": "https://onderwijsdata.duo.nl/datasets/gediplomeerde-mbo-studenten",
  "bestanden": [{"resource": 0, "resource_id": "…", "last_modified": "2026-04-08T03:04:43"}],
  "editie": null,
  "last_modified": "2026-04-08T03:04:43",
  "peilmoment": "versie van 08-04-2026",
  "peildatum": "1 oktober van het studiejaar",
  "voorlopig": true,
  "voorlopig_jaren": ["2025"],
  "opgehaald_op": "2026-11-05T09:30:00+00:00"
}
```

- **Wat erin staat:** wat de lading echt laadde. Elke lader meldt een bestand dat hij met succes laadde
  (`core/brongebruik.py`); `actualiteit.Lading` meldt die bestanden ook bij een cachetreffer opnieuw. Een bron die niet
  laadde, staat er niet in, wel in `niet_beschikbaar`. De ho-poging van een mbo-instelling (de naam zoeken in
  `p01hoinges`) telt niet mee.
- **DUO:** per bestand het resource-ID en `last_modified` uit `onderwijsbronnen.duo`; `peilmoment` in de woorden van de
  bronregel in de chat en met dezelfde regel: is `metadata_modified` van het pakket later dan `last_modified`, dan is
  die dag de versie (`last_modified` zelf blijft wat CKAN per bestand geeft). `gediplomeerde-mbo-studenten` toont als
  `peilmoment` de peildatum van het nieuwste geladen diplomajaar ("peildatum 1 oktober 2025", domeinregel
  `mbo-diplomakolom-jaar`) in plaats van de bestandsversie, net als de bronregel in de chat; zonder `DIP…`-kolom de
  versie. `peildatum` en `voorlopig_jaren`
  komen uit de DUO-beschrijving in de catalogus. Het bronblok
  van Mijn instelling (ho) noemt onder `p01hoinges`, `p02ho1ejrs` en `p04hogdipl` de titels van de bestanden uit
  `bestandskeuze` (ingeschrevenen, eerstejaars, gediplomeerden), elke titel één keer; wisselt het bestand binnen een
  reeks, dan per jaar ("2021: <titel>", "2022–2025: <titel>"). Een ander dashboard noemt alleen de dataset.
- **CBS 83599NED** (de vacatures): titel, link (de tabel in StatLine) en `licentie` ("CC BY 4.0") uit de
  melding van `data/vacatures_cbs.py`; `peilmoment` noemt het laatste kwartaal en het gemiddelde ("2026 3e kwartaal;
  gemiddelde 2025 4e kwartaal t/m 2026 3e kwartaal"), `voorlopig_jaren` de kwartalen daarvan die CBS voorlopig noemt.
  Geen `peildatum`: het kwartaal staat in het peilmoment.
- **ROA:** `editie` uit het schema van `onderwijsbronnen.roa`, `versie` uit de kolom `versie` van het bestand.
- **DUO-financiën en WOPI**: één editie per lading, geen versie per bestand. De lader meldt `editie`
  ("verslagjaren 2021-2025", "2025"), `peildatum` en bij de financiën de publicatiedatum als versie; WOPI noemt titel en
  link zelf, want de catalogus kent het niet. Dataset-ID `financien` (de CKAN-naam, zoals de andere DUO-regels) en
  `unl:wopi`, bron `DUO` en `UNL`.
- **DUO-indicatoren mbo** (het jaardocument op Mijn instelling): ook één editie, met `editie` (2026), `peildatum`
  ("1 oktober 2025"), titel en link naar het xlsx-bestand uit de melding; dataset-ID `duo:mbo_indicatoren`, bron `DUO`.
- **LCSK** (Opleidingen): `editie` is het versienummer van de export (26.6), `peilmoment` versie, exportdatum, NSE-jaar
  en 1cijferHO-jaar ("versie 26.6, export van 2026-11-06, NSE 2026, 1cijferHO 2025/26"), en `vermelding` de bronregel
  van de chat (die van de weergave `studie`: NSE-jaar, studieverloop uit 1cijferHO en arbeidsmarkt uit CBS-microdata
  en de NAE/HBO-monitor), met de laaddatum en de eerste twaalf tekens van de sha256 van de geladen export, en
  met de zin die LCSK verplicht stelt. De footer toont die zin letterlijk, met de link naar
  lcsk.nl/over-ons/studiekeuzedata-raadplegen.
- `/api/dashboard/regio` dient Mijn instelling (de DUO-regels) en Arbeidsmarkt (CBS en ROA): elk dashboard neemt er zijn
  eigen deel uit, zoals bij `niet_beschikbaar`.

## Vacatures: CBS 83599NED

Inmiddels komen de vacatures van de dashboards uit CBS-tabel 83599NED "Openstaande vacatures; SBI
2008, regio" (zie [Databronnen begrijpen](product/databronnen.md)), niet meer uit UWV Open Match (een
momentopname van 16 mei 2023, die UWV niet meer bijwerkt). `data/vacatures_cbs.py` laadt de 12 provincies en alle
kwartalen sinds 2011 in één lading (met de TTL van `actualiteit`):

- **Vacatureaanbod** (`vacatureaanbod` in `/api/dashboard/regio`, op Arbeidsmarkt "Vacatureaanbod in de provincie"): per
  bedrijfstak (SBI-sectie, "C Industrie") het aantal openstaande vacatures in het laatste kwartaal, aflopend, met
  `periode` ("2026 3e kwartaal"), `voorlopig` (wat CBS in de Perioden-dimensie zegt) en `totaal` (alle bedrijfstakken,
  A-U). CBS geeft duizendtallen; de payload aantallen (34,4 → 34.400). Een lege cel is `geen_gegevens` (de sectie staat
  er onder de grafiek bij), nooit 0; een totaal zonder cijfer is een streepje.
- **Vacatures per sector**: het gemiddelde van de laatste vier kwartalen per bedrijfstak, via de koppeltabel naar
  onderwijssectoren (zie "Gediplomeerden en vacatures per sector" hieronder). Het team stelde die koppeltabel met de
  hand op; een arbeidsmarktdeskundige heeft haar niet getoetst, dus de vacatures per sector zijn een indicatie.
- **Ouderdom**: `peildatum_ouderdom_maanden` en `verouderd` gelden voor het laatste kwartaal (zijn laatste dag), met de
  grens van vóór de overstap naar CBS bij UWV (`VACATURES_VEROUDERD_MAANDEN` in `data/arbeidsmarkt.py`: meer dan 12 maanden is
  verouderd). Een kwartaalcijfer is jong; stopt CBS met de tabel, dan wordt de bronregel een amberen waarschuwing. De
  backend rekent, de frontend schrijft de ouderdom alleen in woorden ("minder dan een maand", "11 maanden", "ruim 1
  jaar").
- **Bronregel**: boven de grafiek "Gediplomeerden en vacatures per sector" en het vacatureaanbod staat een
  neutrale regel met de tabel (link), de licentie, het kwartaal of het gemiddelde, en "CBS noemt deze cijfers voorlopig"
  waar dat zo is (`VacatureBron` in `shared/vacatures.jsx`). Zonder vacatures zegt het blok "Geen vacaturegegevens
  beschikbaar voor <provincie> in CBS-tabel 83599NED".
- Laadt CBS niet, dan staat het gat in `niet_beschikbaar` ("Vacatures (CBS)", bron `CBS`) en heeft geen sector
  vacatures; er staat nergens een 0.

De chat gebruikt dezelfde CBS-tabel met `get_vacatures` ([Tools](tools.md#get_vacatures)); de chattool
`get_uwv_vacatures` geeft UWV Open Match nog als archief, met de peildatum, de archiefmelding en de ouderdom van de
UWV-peildatum ([Tools](tools.md#get_uwv_vacatures)).

## Jaren en getalnotatie

De reeksen hebben jaartallen als sleutel (`{2025: n}`); een gevonden instelling krijgt in elke payload `perioden` erbij:
welk soort jaar elke reeks heeft (`PERIODEN` in `data/dashboards/lading.py`).

```json
{"ingeschrevenen": "schooljaar", "eerstejaars": "schooljaar", "cohorten": "schooljaar", "gediplomeerden": "diplomajaar"}
```

- **Schooljaar:** ingeschrevenen en eerstejaars (ho `STUDIEJAAR`, mbo `JAAR`, peildatum 1 oktober) en de cohorten van
  het rendement (het jaar van de eerstejaars). De frontend schrijft ze als "2025/26", zoals chat en rapport.
  Geslacht, sectoren, leerwegen, hoofdgroepen en Landelijk volgen de ingeschrevenen.
- **Diplomajaar:** de gediplomeerden (ho `DIPLOMAJAAR`, mbo de `DIP…`-kolommen). DUO legt niet vast of dat een kalender-
  of studiejaar is, dus het blijft een jaartal: "diplomajaar 2024" (CH-41, domeinregel `p04-diplomajaar`,
  `tools/periode.GEEN_SCHOOLJAAR`). Mbo-kolom j is diplomajaar j met peildatum 1 oktober j (domeinregel
  `mbo-diplomakolom-jaar`); ook die wordt geen studiejaar. De tegel en de grafiek "Diploma's per 100 ingeschrevenen" delen een diplomajaar door
  een schooljaar met hetzelfde jaartal en noemen beide.

Alle getallen gaan door één formatter, `fmt` in `frontend/src/components/dashboards/shared/getal.js`: komma als
decimaalteken, punt als duizendtal, in tegels, tabellen, tooltips en de callbacks van de assen. Een aandeel vrouw staat
met `fmtProcent` altijd op één decimaal ("32,0%" naast "67,2%"). Een sector heet bij zijn naam uit
`SECTOR_LABELS` ("Gedrag en maatschappij"), ook in de genderbalken en de ondergrensnoot; de leerwegen op
Landelijk heten zoals op Mijn instelling ("BOL voltijd", "Extraneus"), niet naar hun DUO-kolom (`_mbo_per_leerweg`). Chart.js zelf staat op
`nl-NL` voor de ticks zonder eigen callback.

## Wat de getallen tellen

- **Mbo per leerweg** (`sectoren`, `leerwegen`): BBL, BOL voltijd, BOL deeltijd en Extraneus uit
  `mbo-studenten-per-instelling`. Samen zijn ze het totaal ingeschrevenen.
- **Mbo per hoofdgroep** (`ingeschrevenen_per_hoofdgroep`): `TOTAAL MBO` uit het hoofdgroep-bestand van het laatste
  jaar van `instromende-mbo-studenten`, met dat jaar in `ingeschrevenen_per_hoofdgroep_jaar` (het bestand heeft geen
  `JAAR`-kolom; eerder was het stil het bestand van 2021). Dat zijn ingeschrevenen, nieuw of niet, geen eerstejaars
  (domeinregel `mbo-instroom-totaal-mbo` in `data/domeinregels.toml`). Het is een ander DUO-bestand dan dat van het
  totaal, dus de som wijkt daarvan af.
- **Geslacht** (`geslacht`, ho): vrouw, man en onbekend komen uit het geslacht-bestand van `p01hoinges`, het enige
  DUO-bestand met `GESLACHT`, in het laatste jaar van de ingeschrevenen. Het percentage op de kaart
  Geslachtsverhouding gaat over vrouw + man; zijn er studenten met geslacht onbekend, dan noemt de kaart hun aantal.
  Het totaal ingeschrevenen komt uit de bestandskeuze, een ander bestand dat andere cellen onderdrukt: wijkt vrouw +
  man + onbekend daarvan af, dan noemt de kaart de afwijking van de ingeschrevenen en dat de verdeling uit het
  geslacht-bestand van DUO komt.
- **Aanbod op het dashboard Arbeidsmarkt** (`gediplomeerden_per_sector`): gediplomeerden per sector, gemiddeld over de
  laatste drie diplomajaren: per ho-onderdeel uit `p04hogdipl`, per mbo-hoofdgroep uit `gediplomeerde-mbo-studenten`.
  Eerder stond voor het mbo `TOTAAL MBO` (ingeschrevenen) in dit veld. Een onderdrukte diplomacel (DUO publiceert
  aantallen van 1 tot en met 4 niet) telt niet mee: `onderdrukt.gediplomeerden_per_sector` geeft per sector het aantal
  lege cellen in de diplomajaren van het gemiddelde, alleen voor sectoren met minstens één. Het aanbod van zo'n sector
  is dan een ondergrens: de grafiek "Gediplomeerden en vacatures per sector" zet "ten minste" in de tooltip en de
  waardentabel en noemt die sectoren in een noot eronder.
- **Gediplomeerden en vacatures per sector** (`vacatures_per_sector`): de vacatures zijn het gemiddelde van de laatste
  vier kwartalen van CBS 83599NED per SBI-sectie (`vacatures_per_bedrijfstak`), verdeeld over de sectoren met de
  koppeltabel `data/sbi_onderwijssector.csv` (kolom mbo, of hbo of wo naar het type van de instelling;
  `sector_sbi_mapping` geeft per sector zijn secties). Een sectie bij meer sectoren telt voor elk naar rato mee, zodat
  de som het totaal blijft; `gedeelde_bedrijfstakken` geeft per sector de gedeelde secties (`bedrijfstak`,
  `aantal_sectoren`, `gedeeld_met`), en de waardentabel van de grafiek noemt het deel ("G Handel: de helft, gedeeld met
  Mobiliteit en voertuigen"). Een sector zonder koppeling (Entree, sectoroverstijgend) of zonder CBS-cijfer heeft geen
  vacatures, geen 0. De grafiek zet de twee aantallen naast elkaar, als feiten: het dashboard leidt er geen oordeel per
  sector uit af. `aanbod_vraag_duiding` zegt waar de grafiek op rust: `vacatures` (bron, tabel, link, licentie,
  `periode` en `perioden` van het gemiddelde, `kwartalen` en `voorlopig`) met `peildatum_ouderdom_maanden` en
  `verouderd` van het laatste kwartaal, `diplomajaren` (de jaren van het gemiddelde) en `koppeltabel` (`herkomst`:
  "Het team stelde de koppeltabel met de hand op, zonder taalmodel. Een arbeidsmarktdeskundige heeft haar niet getoetst: de vacatures per sector zijn daarom een indicatie.",
  uit `HERKOMST` in `data/sbi_koppeling.py`, en de datum `bijgewerkt`). Een noot onder de grafiek zegt dat een vacature
  bij de bedrijfstak van de werkgever telt, niet bij het beroep, en noemt de koppeltabel met die herkomst.
- **Oordeel van ROA per sector** (`roa_per_sector`, bovenaan het dashboard en op de galerijkaart, "Arbeidsmarktperspectief
  tot 2030 per sector (ROA)"): de ITA-typering 2030 van ROA ("goed", "matig") voor elke opleidingssector en -subsector
  op de niveaus van de instelling: mbo Mbo2, Mbo3 en Mbo4, hbo en wo bachelor en master. ROA geeft die typering per
  arbeidsmarktregio, per provincie en landelijk. De tabel toont de arbeidsmarktregio van de instelling naast Nederland;
  heeft ROA daar geen typering per sector, dan de provincie, en anders alleen Nederland. `terugval` zegt welke
  (`"provincie"`, `"landelijk"`, of `null`), `regio` en `regiotype` welke regio de tabel toont, en het dashboard zegt
  in een regel waarom. Elke rij heeft `niveau`, `laag` (sector of subsector), `naam` (zoals ROA hem spelt, "Mbo4 -
  techniek, bouw en procesindustrie"), `sector` (bij een subsector) en `typering_regio` en `typering_nederland`. Een
  rij zonder typering in de regio staat er niet: zo vallen de niveaus weg waarvoor ROA geen cijfers per sector en regio
  geeft. In editie 2026 heeft ROA voor elk van de vijf niveaus in elke regio sectorcijfers, maar niet voor elke sector
  (in Twente bijvoorbeeld 6 van de 8 Mbo2-rijen). De hiërarchie komt uit de ONR2019-codes van de bron
  (`roa_sectorindeling` in `data/arbeidsmarkt.py`). Het dashboard koppelt de DUO-sectoren niet aan de ROA-sectoren: de
  tabel staat in de woorden van ROA. De typering staat er als woord, in de kleur van haar oordeel (`oordeelKleur`, 4,5:1
  als tekst), met de bronregel (ROA AIS tot 2030, editie, regio) en de noot dat het een oordeel van ROA per
  opleidingssector is, niet per instelling. Laadt ROA niet, dan is `roa_per_sector` `null` en staat het gat in
  `niet_beschikbaar` ("Arbeidsmarktperspectief per sector (ROA)").
- **ROA-prognose** (`arbeidsmarkt_prognose`): per niveau, landelijk, de typering van het arbeidsmarktperspectief en de
  aantallen verwachte baanopeningen en instroom van schoolverlaters tot 2030. Per sector, voor de regio met terugval,
  staat die typering in `roa_per_sector` (hierboven). ROA geeft die twee als aantal, zonder typering; eerder
  las het dashboard alleen typeringen en stonden ze overal als "—".

## Diploma's na 3 jaar per eerstejaars (mbo) en geen rendement bij hbo en wo

`/api/dashboard/rendement` heette een "rendement", maar DUO volgt geen studenten. Besluit 05-11: mbo houdt de
tegel onder de naam van wat hij telt, hbo en wo krijgen geen tegel tot er een echte cohortbron is.

- **Mbo** (`type: "mbo"`): per cohort (het jaar van de eerstejaars) de mbo-diploma's van de instelling in diplomajaar
  cohort + 3 (`_RENDEMENT_TERMIJN`), gedeeld door haar eerstejaars van dat cohort (`INSTROOM MBO = J` in
  `instromende-mbo-studenten`), beide over al haar codes. Het is een ruwe verhouding, geen cohortrendement: de
  diploma's zijn niet die van dit cohort. De payload draagt de naam, de termijn, de definitie, wat niet meetelt en wat
  wel (`definitie`, `_RENDEMENT_MBO`); het dashboard toont dat boven de cijfers, zoals het definitieblok en
  "Niet meegeteld" in het rapport. Wat niet meetelt, staat in de teldefinities van DUO en de domeinregel
  `mbo-instroom-mbo`; `tests/test_dashboard_rendement.py` leest het na. De tabel "Eerstejaars en diploma's per cohort"
  zet per cohort alle diploma's van de instelling in het jaar 3, 4 en 5 jaar later, niet die van het cohort; onder elk
  getal staat het diplomajaar. Een later jaar kan dus lager zijn, en hetzelfde diplomajaar staat bij meer cohorten.
- **Eén regel** (`_rendement`): de instelling en elke peer gaan door dezelfde functie, over dezelfde cohorten (alle jaren
  van de eerstejaars waarvan DUO het diplomajaar + 3 al publiceert). Elk cohort krijgt een verhouding of een reden in
  `weggelaten` (de instelling) of `peers_weggelaten` (per peer): geen eerstejaars, geen diploma's bekend, of meer
  diploma's dan eerstejaars (geen cohortmaat, voor instelling en peers gelijk). Niets valt stil weg; het dashboard noemt
  ze per reden, ook als er geen cohort overblijft. Eerder gold de bovengrens alleen voor de instelling, en kwam het
  regiogemiddelde daardoor boven 100 %.
- **Regiogemiddelde**: `benchmark_rendement` per cohort over de peers met een verhouding, met hun aantal in
  `benchmark_n_per_jaar`. `benchmark_label` (de ondertitel) telt de peers in dat gemiddelde, niet de gevonden peers
  (Curio kreeg "7 andere" naast een legenda met 6; BBO de Schalm heeft geen eerstejaars).
  `benchmark_populatie` is de groep zonder aantal en terugval, voor de legenda ("Gemiddelde mbo-instellingen in
  provincie Noord-Brabant").
- **Ondergrenzen**: teller en noemer missen de cellen met 1 tot en met 4 studenten die DUO leeg laat. De diploma's
  staan ook per geslacht, in kleinere cellen, dus daar valt meestal meer weg (in de fixtures Curio ~19 % tegen ~15 %,
  Albeda ~10 % tegen ~5 %, geschat op 2,5 per lege cel) en is de verhouding eerder te laag dan te hoog. De definitie
  zegt dat.
- **Hbo en wo** (`type: "ho"`): alleen `geen_rendement`, een noot waarom er geen rendement staat en dat de chat en het
  rapport het landelijk uit de CBS-cohorttabellen halen. De diploma's van `p04hogdipl` tellen ook masters, associate
  degrees en eerdere cohorten, de eerstejaars van `p02ho1ejrs` geen hbo-masters en niemand die eerder in het ho stond;
  live kwam de verhouding tot 2,45 en viel elk cohort af. Of de naam in het ho staat, zegt `p01hoinges`; dat bestand
  draagt geen getal en staat niet in het bronblok (`bronnen` is leeg). Het rendement per sector en de ho-peerberekening
  zijn weg. Staat de Studiekeuzedatabase aan (`bronnen.studiekeuze` van `/api/config`), dan wijst het blok naar het
  dashboard Opleidingen met de instelling (`/dashboards?id=__builtin_opleidingen__&instelling=…`): daar staat het
  diplomarendement per opleiding uit LCSK, een andere maat dan een rendement per instelling.
- **Jaardocument (mbo)**: `/api/dashboard/rendement` geeft bij het mbo ook `jaardocument`: jaarresultaat,
  diplomaresultaat en nieuwe vsv'ers per schooljaar uit DUO's indicatoren per instelling, uit dezelfde functie als de
  chattool `get_mbo_indicatoren` (`tools.mbo_indicatoren.indicatoren_van`), dus met dezelfde getallen, definities,
  vergelijkingsgroep en bron, zonder de aanwijzingen aan het model. Het dashboard zet het laatste schooljaar als drie
  tegels naast de tegel "Cohort", met de waarde van de vergelijkingsgroep, het verschil in procentpunt, "voorlopig" bij
  het laatste vsv-jaar en de definitie en bron ingeklapt in de tegel. Dat is een andere maat dan de diploma's per
  eerstejaars: het diplomaresultaat telt de verlaters van één jaar, niet een cohort. De vergelijkingsgroep is ook een
  andere: de landelijke groep van DUO (alle roc's of alle beroepscolleges, gewogen naar deelnemers), niet de regionale
  groep van het dashboard; de ondertitel zegt dat. Staat de instelling niet in het bestand, dan is er geen veld; laadt
  het bestand niet, dan staat het onderdeel in `niet_beschikbaar` en blijft de rest. Het bronblok noemt de indicatoren
  met editie en peildatum. Hbo en wo hebben geen `jaardocument`.
- **In de chat**: de tool `get_rendement_mbo` vraagt dezelfde lader zonder het jaardocument (`load_cohortrendement`)
  en geeft dezelfde verhoudingen, definitie, het regiogemiddelde en het bronblok, zonder de peers zelf (zie
  [Tools](tools.md#get_rendement_mbo)).

## Financiën van het bestuur en personeel (Mijn instelling)

Twee kaarten op Mijn instelling, elk met een eigen lading (`DeelLading`): een bron die uitvalt, staat in
`niet_beschikbaar` en breekt de rest van het dashboard niet. Ze rekenen met de functies van de chat-tools, niet opnieuw,
en geven hun vaste zinnen zonder de aanwijzingen aan het model ("Zeg dat", "Noem geen getal"); een dashboard bewaart
niets in de store. De LLM komt er niet aan te pas.

- **Financiën van het bestuur** (`/api/dashboard/financien`, `data/dashboards/financien.py`): voor mbo, hbo en wo,
  overal waar `beschikbaarheid.financien()` (CC0, geen vlag). De instelling gaat via het register naar haar bestuur in
  DUO's adressenbestand, of naar haar eigen eenheid als het bestuur er een per BRIN heeft (40833);
  `tools.financien.voor_instelling` geeft per verslagjaar solvabiliteit I en II, liquiditeit, rentabiliteit en
  rijksbijdragen, naast het gewogen sectorcijfer van de Inspectie (geen mediaan), met de signaleringen, de
  signaleringswaarden en de vaste voorbehouden (het cijfer geldt voor het hele bestuur, zegt niets over de kwaliteit van
  het onderwijs, is niet door een accountant gecontroleerd, één variant per jaar). Een signaal is geen oordeel. In
  `meldingen` staat als feit dat DUO het bestuur aan een andere sector toerekent (Aeres Hogeschool) en welke andere
  instellingen uit het register onder hetzelfde bestuur vallen. Geen ranking van besturen en geen gemiddelde over
  besturen. Zonder bestuur in het adressenbestand (transnationale Universiteit Limburg) geeft de payload `melding` en
  `financien: null`. Een waarde die in de bron ontbreekt, is `null` en staat er als "—", nooit als 0. Fusies binnen de
  reeks (RIO) noemt alleen de chat.
- **Personeel** (`/api/dashboard/personeel`, `data/dashboards/personeel.py`): alleen voor wo en alleen met
  `ENABLE_WO_PERSONEEL` (nu aan op test en playground). Zonder vlag geeft het eindpunt 404 en vraagt de frontend het niet op
  (`bronnen.wo_personeel` uit `/api/config`). `tools.wo_personeel.reeks_van` geeft per jaar de fte zonder GEZO, naar
  wetenschappelijk personeel en OBP (`reken` met `wp_obp`) en naar vast en tijdelijk (vanaf 2003; daarvoor `null`), met
  het aandeel tijdelijk over vast plus tijdelijk, de definitie van WP en de vaste zinnen: peildatum 31 december, fte is
  geen aantal personen, wat niet meetelt, zonder GEZO, en dat een jaarverslag vaak een ander getal noemt. Een hbo- of
  mbo-instelling laadt WOPI niet en krijgt geen kaart; een universiteit die niet in WOPI staat (de vier niet-leden van
  UNL, tUL), krijgt de vaste melding uit `wo_personeel`.

## Onderdrukte en ontbrekende cellen

DUO zet kleine aantallen op -1; de dashboards laden DUO via `_duo_load`, dat zo'n cel leeg maakt (`core/sentinels.py`).
Een som telt een lege cel niet mee en is dan een ondergrens. Elke reeks meldt in `onderdrukt` per jaar (of per sector)
hoeveel lege cellen erin vallen, en het frontend zegt dan "ten minste". De dashboards houden die "ten minste"
per reeks; de grafiek in de chat toont de ondergrens nu per punt: een open marker of arcering, "ten minste" in de hover
en "≥" in de tabel, en een trendbreuk (CBS-definitiebreuk of fusie) als gestippelde lijn met noot (zie
`create_plot` in [tools.md](tools.md#create_plot)). Een jaar of sector met alleen lege
cellen krijgt geen waarde: een gat, geen 0. Een positie landelijk waarin een lege cel meetelt, staat in
`onderdrukt.eigen_positie` en heet in de UI indicatief; een sector zonder eigen waarde staat in `positie_weggelaten`.

## Landelijk, groei en het regiogemiddelde

- **Landelijk** (`/api/dashboard/nationaal`) is de som van het DUO-bestand per instelling (`p01hoinges`,
  `mbo-studenten-per-instelling`). De chat geeft een landelijk aantal uit een vaste CBS-maat (`tools/maten.py`:
  85423NED en 85354NED), een andere telling. Het dashboard blijft bij de DUO-som, omdat het per instelling rangschikt
  en aandelen per DUO-sector rekent, en zegt dat in het veld `landelijk` en op de pagina. Per mbo-instelling
  geven dashboard en `get_maat` hetzelfde aantal; per ho-instelling leest de chat het bestand met opleidingsvorm, dat
  andere cellen onderdrukt, dus daar kan het een paar studenten schelen in een jaar met onderdrukte cellen
  (`tests/test_dashboard_cijfers.py`).
- **Ranking en positie per sector** op Landelijk lopen over de instellingen van het eigen type: een
  universiteit staat naast de universiteiten, een hogeschool naast de hogescholen, een mbo-instelling naast de
  mbo-instellingen. Het type komt uit het register, zoals bij de vergelijkingsgroep hieronder; een hogeschool met een
  paar wo-studenten (HvA, Hanze, BUas staan ook in de wo-resource van `p01hoinges`) blijft een hogeschool en telt
  met al haar studenten. `populatie` noemt type en aantal in de ranking (`{"soort": "wo", "n": 18}`),
  `positie_populatie` per sector het aantal instellingen van dat type met ingeschrevenen in die sector; de pagina
  toont "4e van 9 wo".
- **Marktaandeel** op Landelijk is per type: de landelijke sectortotalen (`sectoren_landelijk`, de noemer) lopen
  over de instellingen van het eigen type, met het type uit het register zoals bij de ranking. Een universiteit heeft
  zo een aandeel in alle wo-studenten van een sector, een hogeschool in alle hbo-studenten (een hogeschool met een paar
  wo-studenten telt met al haar studenten bij de hogescholen). Titel, ondertitel, reeksnaam en tooltip noemen die
  populatie ("aandeel van alle wo-studenten in Recht"), net als `landelijk.definitie` ("de som van DUO p01hoinges over
  alle universiteiten"). Het mbo was al type-zuiver: het bestand kent alleen mbo-instellingen. Eerder was de noemer
  alle hbo- plus wo-studenten.
- **Groei** op Mijn instelling loopt voor elke instelling vanaf hetzelfde startjaar (het laatste van de eerste jaren
  met data, over eigen instelling en peers) tot het laatste jaar, in grafiek, ranking en tabel; het startjaar staat in
  de kop.
- **Regiogemiddelde**: per jaar het gemiddelde over de peers met data in dat jaar; `benchmark.n_per_jaar` geeft hoeveel
  dat er zijn, `n_instellingen` het aantal in het laatste jaar. Ingeschrevenen, eerstejaars en gediplomeerden hebben elk
  een gemiddelde, ook bij het mbo (eerder had het mbo bij de gediplomeerden alleen de peers, terwijl de grafiek een
  vergelijking beloofde; een grafiek zonder gemiddelde zegt dat nu). Een peer met in elk jaar 0 of een lege cel telt
  niet mee in gemiddelde, aantal (`n_per_jaar`, `n_instellingen`) en de `onderdrukt` van die reeks; hij staat per reeks
  in `benchmark.geen_gegevens` en in de tabel van de vergelijkingsgroep met "geen gegevens". Een peer met één echt nuljaar telt wel
  mee. Het regiototaal kent die uitzondering niet: daar telt elke instelling van de trede mee, en haar lege cellen staan
  onder `onderdrukt.totaal_regio` ("ten minste").
- **Te weinig peers met cijfers**: de drempel van de vergelijkingsgroep (`_MIN_PEERS`) geldt ook per reeks.
  Hebben in het laatste jaar van een reeks minder dan drie peers een waarde (`n_per_jaar` van dat jaar, niet de
  grootte van de groep), dan staat de reden onder `benchmark.te_weinig_peers` ("te weinig vergelijkbare instellingen
  met cijfers") en toont die kerncijfertegel de reden in plaats van een gemiddelde. De Universiteit Utrecht heeft drie
  andere universiteiten in Midden-Utrecht, maar maar één met eerstejaarscijfers: dat "gemiddelde" was die ene
  instelling. De reeks zelf blijft in de payload; de grafieken in de andere secties veranderen niet.
- **Regiototaal** (`benchmark.totaal_regio`): per jaar de ingeschrevenen van de eigen instelling plus die van elke andere
  instelling van hetzelfde type in de trede (arbeidsmarktregio, provincie of landelijk), alleen voor jaren met beide.
  Het telt ook de instellingen onder de omvangsdrempel en die zonder gegevens: de drempel geldt voor de vergelijking,
  niet voor het totaal. Bij een landelijke vergelijking is het zo het totaal van het Landelijk dashboard (de som van
  `alle_instellingen`). `benchmark.n_totaal_regio` geeft per jaar hoeveel andere instellingen een waarde in dat totaal
  hebben, `benchmark.onderdrukt.totaal_regio` per jaar de lege cellen van elke instelling in het totaal, de eigen
  inbegrepen (alleen jaren met een lege cel). Het is de tegel "Regiototaal" (of "Landelijk totaal" bij een landelijke
  vergelijking) met "Curio en 7 andere mbo-instellingen in provincie Noord-Brabant" (het aantal uit `n_totaal_regio`),
  "ten minste" bij een lege cel in het totaal of in de eigen reeks, en de noemer van het marktaandeel. Eerder was het
  veld `totaal_ingeschrevenen`, de som van de peers zonder de eigen instelling, onder "Regio totaal" en "6 instellingen
  in regio" (Curio: 56.816, terwijl de vergelijkingstabel 72.104 gaf, met Curio). Daarna telde het totaal alleen de peers
  na de omvangsdrempel, en week het "Landelijk totaal" van Mijn instelling af van het Landelijk dashboard (bij de
  Hogeschool Utrecht ontbrak Codarts).

## De vergelijkingsgroep van Mijn instelling

De peers zijn de andere instellingen van hetzelfde type: een hogeschool vergelijkt met hogescholen, een
universiteit met universiteiten, een mbo-instelling met mbo-instellingen. Het type komt uit het register
(`data/instellingen.py`), de regio van instelling en peers uit hetzelfde DUO-adres (`get_adres_lookup`).

Een peer telt alleen als hij ten minste 10% zo groot is als de instelling zelf (`_MIN_PEER_OMVANG`), in elke
trede, ook landelijk; precies 10% telt. De omvang is het aantal ingeschrevenen in het laatste jaar van het bestand: bij
het ho `AANTAL_INGESCHREVENEN` van p01hoinges per `INSTELLINGSCODE_ACTUEEL` (hbo en wo samen), bij het mbo de
leerwegen van mbo-studenten-per-instelling opgeteld per instellingsnaam, over al haar codes. Een lege cel telt niet
mee; een peer zonder omvang telt niet. Is de eigen omvang onbekend of 0, of laadt het bestand niet, dan geldt de drempel
niet en blijft de groep zoals zonder omvang. Het is alleen een ondergrens: een veel grotere peer telt wel. De drempel
geldt voor de vergelijking: het gemiddelde, de peers en de ranking. Het regiototaal en het marktaandeel tellen elke
instelling van het type in de trede, ook een kleinere (zie "Regiototaal" hierboven).

De regio verbreedt in vaste treden tot er ten minste drie andere instellingen van het type en van vergelijkbare
omvang in zitten (`_MIN_PEERS`; een gemiddelde over één andere instelling is die instelling, over twee nog erg smal;
eerder was de drempel twee):

1. de arbeidsmarktregio van de instelling;
2. haar provincie;
3. landelijk: alle andere instellingen van het type, ook die zonder adres. Ook een instelling zonder adres bij DUO
   vergelijkt landelijk.

`benchmark` noemt de uitkomst: `soort`, `regio_type` (`arbeidsmarktregio`, `provincie` of `nationaal`), `regio_naam`,
`terugval` (waarom niet een smallere trede, of `null`), `populatie` (de groep in een zin, voor ondertitels en
legenda: "hogescholen in provincie Noord-Brabant") en `label`, de kop van de kerncijfers met regio, aantal en
terugval:

- "Arbeidsmarktregio Rijnmond, 5 andere mbo-instellingen"
- "Provincie Noord-Brabant, 5 andere hogescholen — te weinig hogescholen in arbeidsmarktregio West-Brabant (0 andere)"
- "Landelijk, 17 andere universiteiten — te weinig universiteiten in provincie Noord-Brabant (1 andere)"

Vielen er in de trede instellingen af op omvang, dan noemt de reden hoeveel er van vergelijkbare omvang waren van
hoeveel andere: "te weinig universiteiten van vergelijkbare omvang in provincie Utrecht (0 van 3 andere; minder dan 10%
van de eigen omvang)". Viel er geen af, dan blijft de reden zoals hierboven. Het aantal in het label is
`n_instellingen`, het aantal peers achter het gemiddelde in het laatste jaar. Eerder stonden hogescholen en
universiteiten samen in één regio (Breda: vijf hogescholen en twee universiteiten in Noord-Brabant) en vergeleek elke
universiteit stil landelijk; een hogeschool zonder andere ho-instelling in haar provincie (HZ, NHL Stenden) kreeg geen
vergelijking. Eerder telde de drempel het aantal instellingen, niet hun omvang: de Universiteit Utrecht (37.090
ingeschrevenen) vergeleek in Midden-Utrecht met PThU, TUU en de Universiteit voor Humanistiek (118 tot 445). Die drie
halen geen 10% van haar omvang, dus vergelijkt zij landelijk, met de universiteiten van vergelijkbare omvang. De kaart,
de reeksen, het aantal en het label volgen dezelfde groep, net als het rendement en de arbeidsmarktmatch. Een instelling
dicht bij de grens kan per jaar in of uit de groep vallen.

Gemeten op live DUO (05-11), per type arbeidsmarktregio / provincie / landelijk: hbo 20 / 12 / 4 bij drempel
twee, 8 / 21 / 7 bij drie; wo 4 / 6 / 8 → 4 / 0 / 14; mbo 25 / 24 / 5 → 16 / 33 / 5.

**Dezelfde groep in de chat.** Vraagt iemand in de chat naar "vergelijkbare instellingen", "peers" of "de
vergelijkingsgroep", dan roept het model de tool `vergelijkingsgroep` aan (`tools/vergelijkingsgroep.py`, zie
[Tools](tools.md#vergelijkingsgroep)). Die vraagt `vergelijkingsgroep` uit `data/dashboards/vergelijkingsgroep.py`, met
dezelfde context (`benchmark.build_regio_context`) en dezelfde peerreeks (`benchmark.ho_regio_benchmark`,
`benchmark.mbo_regio_benchmark`) als dit dashboard: dezelfde
peers, regio-trede, terugval en hetzelfde peergemiddelde van de ingeschrevenen per jaar. De chat kopieert de regels
niet en voegt er geen toe. Per peer noemt de tool naam, code, omvang en waarom hij erin zit. Onder het antwoord zet code
één vaste zin met het aantal, de regio-trede en de terugval ("**Vergelijkingsgroep:** Vergeleken met de dashboardgroep van
Mijn instelling: 3 hogescholen landelijk, …"). Hebben in het laatste jaar minder dan drie peers cijfers, dan geeft de
chat net als het kerncijfer geen gemiddelde en zegt dat. Noemt de gebruiker zelf instellingen, dan rekent dezelfde
reeksfunctie over die groep, en zegt de zin dat het niet de dashboardgroep is. `tests/test_vergelijkingsgroep.py` legt
voor een hogeschool, een universiteit en een mbo-instelling op de bevroren bestanden vast dat chat en dashboard dezelfde
peers en hetzelfde peergemiddelde geven.

## Regio, provincie en afdrukken

- **Kaart**: de punten staan op benaderde coördinaten van de plaats van de hoofdvestiging (`_CITY_COORDS` in
  `data/dashboards/kaart.py`, gespeld zoals de DUO-adressen: "HENGELO OV", "VELP GLD"). Elke plaats uit `adressen_ho` en
  `adressen_mbo` staat erin; `tests/test_dashboard_kaart.py` legt dat vast tegen de bevroren bestanden. Eerder
  ontbrak Etten-Leur, en daarmee stond Curio niet op haar eigen kaart. Een instelling zonder bekende plaats noemt de
  kaart onder `zonder_locatie`. Onder de punten liggen de provinciegrenzen (`data/provincies.geojson`, CBS en
  Kadaster via cartomap, vereenvoudigd; in de figuur zelf, dus zonder verzoek naar buiten). Instellingen in dezelfde
  plaats delen één punt met hun aantal; de tooltip en de tekst voor schermlezers noemen ze.
  De plaatsnamen in de tabel en de tooltips staan in de gewone spelling: 's-Gravenhage, zonder de provinciecode die
  DUO er soms achter zet ("Velp", niet "VELP GLD"; `core/plaatsnaam.py`).

- **Regio en provincie** komen uit één adres per instelling: de hoofdvestiging in het DUO-adressenbestand
  (`adressen_ho`, `adressen_mbo`; `get_adres_lookup` in `data/instellingen.py`). Vestigingen elders tellen niet mee
. Staat er geen adres met een provincie, dan is de provincie die welke in het DUO-bestand het vaakst bij de
  instelling staat; die kan per lading anders uitvallen. `provincie_herkomst` in `regio` en `arbeidsmarktmatch` zegt
  welke van de twee het is: `"adres"`, `"inschrijvingen"`, of `null` als er geen provincie is (`provincie_en_herkomst` in
  `data/dashboards/benchmark.py`).
- **Het voorbehoud**: de regio- en provinciebadge krijgen een sterretje en één noot eronder
  (`RegioBadges`, `regioNoot` in `shared/shell.jsx`). Zonder adres zegt de noot dat de provincie uit de inschrijvingen
  komt; zonder herkomst staat er geen provinciebadge. Op Arbeidsmarkt zegt de noot ook dat de vacatures (CBS) over deze
  provincie gaan.
- **Afdrukken**: elk dashboard heeft twee knoppen, "Afdrukken (kort)" en "Volledig afdrukken" (`AfdrukKnop` in de
  `DashboardShell`). Kort is de standaard, ook met Ctrl+P, omdat de volledige afdruk van een instelling al gauw tien
  pagina's A4 of meer telt: de korte zet de kerncijfers en trends op 1-2 pagina's A4, met onder de printkop de regel
  "Korte afdruk: kerncijfers en trends. Alle onderdelen: kies Volledig afdrukken op het dashboard." Per dashboard
  staat in de korte afdruk:

  | Dashboard | Korte afdruk |
  | --- | --- |
  | Mijn instelling | badges met de regionoot, de samenvatting, de kerncijfertegels en de vier trendgrafieken (Ingeschrevenen per jaar, Eerstejaars instroom per jaar, Marktaandeel over tijd, Gediplomeerden per jaar) twee aan twee onder de kop "Trends", met hun ondergrensnoten; bij het mbo ook de tegel diploma's na drie jaar per eerstejaars met haar definitie en de drie tegels van het jaardocument |
  | Landelijk | badges, de samenvatting, de definitie van landelijk, Positie per sector (of leerweg) en Marktaandeel per sector (of leerweg) |
  | Arbeidsmarkt | badges met de regionoot, de samenvatting, Gediplomeerden en vacatures per sector |
  | Opleidingen | badges, de samenvatting, de tegels van het Overzicht; de tabellen per opleiding alleen in de volledige afdruk |

  De inhoudsopgave staat in geen van beide afdrukken, en de ingeklapte definitie in een jaardocumenttegel ook niet. Een
  ROA-oordeel per sector staat nog op geen enkel dashboard, dus ook niet in de korte afdruk.

  Een blok in de korte afdruk heet in de code `Kort` (`shared/shell.jsx`, attribuut `data-afdruk-kort`); de print-CSS
  verbergt de rest, tenzij het dashboard `data-afdruk="volledig"` heeft. Dat attribuut zet de knop "Volledig
  afdrukken" (`drukAf` in `afdrukUitklap.js`) en haalt het bij `afterprint` weer weg. Het bronblok staat in beide
  afdrukken onderaan, in twee kolommen, met de links uitgeschreven.
  Geen knoppen en geen "Toon de waarden" op papier: de waardentabel onder een grafiek blijft dicht.
  Een grafiekkaart breekt niet tussen kop en grafiek; een kaart met een zichtbare datatabel mag breken.

  Grafieken worden bij afdrukken op paginabreedte geschaald: `afdrukUitklap.js` verkleint elke Chart.js-grafiek bij
  `beforeprint` naar de breedte die zijn kaart op papier heeft (in de korte afdruk van Mijn instelling de halve
  paginabreedte, in een dashboard op 90%). Een grafiek houdt daarbij zijn schermhoogte, zodat astitels en labels even
  goed passen als op het scherm, behalve een grafiek die hoger is dan wat onder een kop op een pagina past. Die is op
  papier hoogstens 780 px hoog (`PRINT_MAX_GRAFIEK`), en in de korte afdruk hoogstens 440 px
  (`PRINT_KORT_MAX_GRAFIEK`), zodat hij bij zijn kop blijft en de korte afdruk op 2 pagina's past (Arbeidsmarkt van een
  roc, met 16 sectoren). Een liggende staaf met namen op de as tekent Chart.js daarvoor opnieuw: op papier is de as
  breder, dus een lange naam staat op minder regels (op een hele pagina breed tot 44 tekens op één regel) en de
  letters houden hun grootte. Past hij dan nog niet, of is het een andere grafiek, dan krimpt hij als geheel. Bij
  `afterprint` zet `afdrukUitklap.js` elke grafiek terug op zijn schermmaat; de print-CSS houdt een canvas als vangnet
  binnen zijn kaart. Zo wordt een grafiek uit een breed venster op papier niet meer rechts afgekapt.

  Bovenaan staat dezelfde Npuls-printkop als in de rapport-PDF (`DashboardPrintkop`; logo, productnaam en kleuren uit
  `npulsHuisstijl.js`): de naam van het dashboard, de instelling en de datum van afdrukken. Op het scherm staat die
  kop uit. Er is geen CSV-export: wie verder wil rekenen, gebruikt chat of rapport.

## Opleidingen: Studiekeuzedatabase

Het dashboard Opleidingen toont per opleiding van een hogeschool of universiteit de cijfers uit de
Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (LCSK). Een opleiding is één CROHO-code op één vestiging; de
tabel heeft een rij per opleiding en vorm (voltijd, deeltijd, duaal). Bron, licentie, de koppeling op BRIN en CROHO en
de verantwoording van de chat staan in `docs/databronnen.md` in de repository;
hieronder wat voor het dashboard geldt.

- **Waar:** alleen waar `STUDIEKEUZEDATABASE_API_KEY` staat (`tools/beschikbaarheid.studiekeuze`, test en playground).
  Zonder sleutel staat het dashboard niet in de galerij (`bronnen.studiekeuze` van `/api/config`) en geeft
  `/api/dashboard/opleidingen` 404, zoals `financien` en `personeel` waar hun bron uit staat. Een export die niet laadt, geeft 503 ("De Studiekeuzedatabase van LCSK
  is nu niet beschikbaar"), geen "niet gevonden".
- **Instelling:** dezelfde `?instelling=` als Mijn instelling: het register geeft naam, type en BRIN-code
  (`instellingsprofiel`). Een mbo-instelling krijgt een vaste melding (de bron heeft alleen hbo en wo) en de export
  wordt niet geladen; een hogeschool of universiteit die niet in de export staat, krijgt de melding met haar BRIN-code.
- **Registergrens (besluit B):** de export kent 109 instellingen, het DUO-register van de dashboards alleen de
  bekostigde: 54 ervan op BRIN-code (export 26.6). Een naam die het register niet kent maar de export wel (BRIN-code
  of woordbegin, hetzelfde zoekpad als de chat), zoals Nyenrode of de Open Universiteit, krijgt een vaste melding
  (`BUITEN_REGISTER`): de instelling staat niet in het DUO-register waarop dit dashboard steunt, de Studiekeuzedatabase
  heeft er wel gegevens over, vraag ernaar in de chat. Geen tabellen, wel het bronblok van LCSK. Een naam uit de export
  voor een instelling die wel in het register staat, geeft "niet gevonden" met de registernaam als eerste suggestie;
  laadt de export niet, dan blijft het "niet gevonden". De namen die de export anders schrijft dan DUO ("Maastricht
  University", "HAN University of Applied Sciences", elf in totaal) staan als alias in `data/instellingen.ALIASSEN`.
  `scripts/meet_skdb_dekking.py` meet registerdekking en naamdekking apart (exitcode 1 bij een naam zonder alias); de
  numerieke juistheid meten de tests hieronder.
- **Eén lading:** de export (ongeveer 18 MB) is die van de chat, `tools.studiekeuze._export` met de TTL van
  `core/actualiteit.py`: chat en dashboard halen haar samen één keer per 24 uur. Rekenen gebeurt in
  `onderwijsbronnen.skdb` (`opleidingen`, `studie`, `numerus_fixus`, `jaren`), dezelfde functies als de chat en de
  snippet. Gemeten op de export van 06-11-2026 (HU, Leiden, Fontys, UU, met de ZIP van schijf): een koude lading (ZIP
  openen, tabellen lezen en bouwen) kost 1,4 tot 1,5 seconde, een warme 0,8 seconde; de payload is 140 tot 220 kB. Het
  ophalen van de 18 MB bij LCSK is niet gemeten. De tijdsgrens van een dashboardlading is 90 seconden; een lading die
  erover gaat, loopt door en vult de cache voor de volgende.

**Wat het toont:**

- **Opleidingen** (tabel): naam, CROHO, graad, vorm, plaats, het NSE-oordeel met het aantal
  respondenten, het landelijke NSE-oordeel, doorstroom naar jaar 2, de landelijke doorstroom
  (`doorstroom_jaar2_pct_landelijk`), diplomarendement, het landelijke rendement en numerus fixus (capaciteit van het
  nieuwste studiejaar). Onder de naam staat de vorm, zodat de vaste eerste kolom de vormen van één opleiding uit elkaar
  houdt. Landelijk is het cijfer dat LCSK berekent voor dezelfde
  landelijke studie in dezelfde vorm over alle instellingen (`studievormen`), geen gemiddelde van de rijen; is de
  instelling de enige aanbieder (`aanbieders_landelijk` 1), dan staat dat erbij. Aantallen studenten en eerstejaars
  staan er niet in: daarvoor is DUO leidend, en die staan op Mijn instelling; de uitleg `aantallen`
  zegt dat. Een zoekveld boven de tabel zoekt op een deel van de naam of de CROHO-code (hoofdletters maken niet uit);
  het laat rijen weg maar verandert de volgorde niet, en de telling boven de tabel noemt hoeveel er overblijven. Het
  zoekveld werkt alleen op deze tabel, niet op de arbeidsmarkt of de numerus-fixuslijst. De tabel scrolt in een box
  van hoogstens 70% van het venster, met de kolomkoppen en de eerste kolom (opleiding en vorm) vast; op papier plakt
  niets en loopt de tabel over meer pagina's.
- **NSE-thema's** per vorm, achter een uitklap: de tien thema's van `skdb.NSE_THEMAS`, met het aantal respondenten van
  het algemeen oordeel. Het aantal per thema is onbekend; de uitleg `themas` zegt dat.
- **Arbeidsmarkt van de opleidingsrichting**: per opleiding (CROHO-code) de SOI-rubriek, het mediane bruto
  maandsalaris, het percentage werklozen, het percentage met een baan op niveau en het ROA-opleidingstype: de sleutel
  naar de ROA-cijfers. De aansluiting studie-baan zelf staat er niet in, want die komt uit ROA-AIS. Het
  zijn landelijke cijfers per rubriek van voltijdafgestudeerden (LCSK geeft ze alleen voor voltijd), niet over de eigen
  afgestudeerden van de instelling; de tabel zegt dat erbij. Een wo-bachelor heeft ze niet (ze staan bij de master) en
  krijgt die uitleg in de rij.
- **Numerus fixus en decentrale selectie**: per opleiding, vorm, voertaal en studiejaar de capaciteit en de uiterste
  aanmelddatum. Zonder numerus fixus zegt het blok dat.
- **Kop**: het aantal opleidingen (CROHO-codes per plaats), vormen, vormen met een NSE-oordeel en opleidingen met
  numerus fixus. Tellingen, geen rangorde. De galerijkaart toont deze kop.

**Verantwoording (art. 5 van de leveringsvoorwaarden van LCSK):**

- **Geen rangorde:** de opleidingen staan op naam (dan plaats en vorm). In de tabel kan de gebruiker sorteren op naam,
  graad, vorm en plaats, niet op een cijfer, en met het zoekveld rijen weglaten zonder de volgorde te veranderen. Het dashboard rangschikt geen opleidingen of instellingen, maakt geen
  samengestelde score en geeft geen label "boven" of "onder landelijk" en geen kleur als oordeel: het eigen en het
  landelijke cijfer staan naast elkaar.
- **Selectie:** alle opleidingen van de instelling in de export, ook zonder cijfers. Er wordt niets weggelaten om de
  cijfers, niets geschat of aangevuld.
- **Onzeker:** een NSE-oordeel op minder dan 30 respondenten heet "onzeker", met het aantal erbij; dezelfde regel als
  de chat (`studiekeuze.MIN_RESPONDENTEN`, `met_onzekerheid`). Een verschil van een paar honderdsten is geen verschil.
- **Leeg blijft leeg:** een leeg veld in de bron is "geen cijfer" (een streepje, voor een schermlezer de woorden),
  nooit 0.
- **Afronding:** zoals het pakket: oordelen op twee decimalen, percentages op één, aantallen en bedragen zoals LCSK ze
  levert.
- **Definities:** doorstroom jaar 2 is het aandeel eerstejaars dat een jaar later nog aan dezelfde opleiding staat
  ingeschreven; diplomarendement het aandeel eerstejaars dat het diploma haalt binnen de nominale duur plus 1 jaar
  (voltijd en duaal) of plus 2 jaar (deeltijd). Het cohortjaar en de omvang van het cohort staan niet in de bron, dus
  er is geen gemiddelde over de instelling. LCSK berekent beide uit 1cijferHO (niet openbaar). De payload draagt deze
  teksten (`uitleg`), dezelfde definities als de chat.
- **Bronvermelding:** het bronblok noemt versie, exportdatum, NSE-jaar en 1cijferHO-jaar en de herkomst van
  studieverloop en arbeidsmarkt, de link naar lcsk.nl/over-ons/studiekeuzedata-raadplegen en de zin "Er is gebruik
  gemaakt van de data van Landelijk Centrum Studiekeuze." (art. 4.1 en 4.2 van de leveringsvoorwaarden v25.1); ook op
  een afdruk.

**Payload** (`/api/dashboard/opleidingen`): `instelling`, `gevonden`, `type` (hbo, wo of mbo), `brin`, `melding` (mbo,
niet in de export, of buiten het DUO-register), `jaren` (`nse`, `1cijferho`), `min_respondenten`, `themas` (veld en naam), `uitleg`,
`opleidingen` (de velden van `KOLOMMEN` in `data/dashboards/opleidingen.py`, de thema's, `nse_onzeker`,
`diploma_opleiding_pct_landelijk`, `doorstroom_jaar2_pct_landelijk`, `aanbieders_landelijk`), `arbeidsmarkt`, `numerus_fixus`, `aantallen` en `bronnen`.
Een onbekende naam geeft `gevonden: false` met `beschikbare_instellingen`, zoals Mijn instelling. De tests staan in
`tests/test_dashboard_opleidingen.py` (op de synthetische `onderwijsbronnen.skdb.proefbestand`, nooit echte data of een
sleutel) en `frontend/src/__tests__/dashboardOpleidingen.test.js`, met een fixture die de backendtest gelijk houdt.

## Een mbo-instelling met meer instellingscodes

`mbo-studenten-per-instelling` kent een instelling onder meer codes (Curio: 21CY en 25LX); de instroom- en
diplomabestanden tellen per code. Elke mbo-telling per instelling loopt daarom over de naam die
`mbo-studenten-per-instelling` bij de code geeft: eigen eerstejaars, de peers (ingeschrevenen, eerstejaars,
gediplomeerden) en het rendement. Een peer met twee codes is één peer. De chat (`get_maat`
`mbo_studenten_instelling`) en de MCP-tools `aantallen_per_jaar` en `vergelijk_instellingen` tellen ook over alle codes
uit `instellingscodes` van het register, met beide codes als filter in het recept en het bewijs: Curio heeft
in 2025/26 15.288 studenten, niet de 901 van 21CY alleen.

De mbo-eerstejaars komen uit de bestanden "met soorten instroom" van `instromende-mbo-studenten`, één per jaar, in de
vaste lijst `_INSTROMENDE_MBO_HISTORISCH` (`data/dashboards/duo_bronnen.py`). De ingeschrevenen per hoofdgroep komen uit het
hoofdgroep-bestand van het laatste jaar, `_INSTROMENDE_MBO_HOOFDGROEP` met het jaar uit de resourcenaam in
`_INSTROMENDE_MBO_HOOFDGROEP_JAAR`. DUO publiceert per jaar beide bestanden. Komt er een jaar bij of verschuift de
volgorde, dan wordt de ping `duo-instroom-mbo` van `bron:ping` rood en noemt hij de bestanden. Dan:

1. voeg de index van het nieuwe bestand "met soorten instroom" toe aan `_INSTROMENDE_MBO_HISTORISCH`;
2. zet `_INSTROMENDE_MBO_HOOFDGROEP` en `_INSTROMENDE_MBO_HOOFDGROEP_JAAR` op het nieuwe hoofdgroep-bestand en zijn
   jaar, na een blik op de kopregel: dezelfde kolommen, en `TOTAAL MBO` nog de ingeschrevenen (domeinregel
   `mbo-instroom-totaal-mbo`);
3. zet dezelfde indexen in `scripts/duo_testfixtures.py` (het oude hoofdgroep-bestand eruit), ververs de fixtures en
   werk de verwachte jaren en getallen in `tests/test_dashboard_mbo_reeksen.py` en `tests/test_dashboard_cijfers.py`
   bij.

## Laadtijd van de eerste lading

Een dashboard-eindpunt laadt zijn bronnen bij de eerste aanvraag na een start: gemeten op 23-11-2026 (één proces, DUO
live) duurt `regio` voor Hogeschool Utrecht 15,6 s koud en 0,7 s warm, ook voor een andere instelling; `financien` 12,5 s
koud en daarna 0,0 s; `rendement` deelt de bestanden van `regio`. Elke lading die langer duurt dan `DASHBOARD_TRAAG_S`
(5 s) schrijft één INFO-regel `DASHBOARD traag: eindpunt=… duur=… s`, met alleen het eindpunt: zo ziet een beheerder
welk eindpunt traag is.

**Opwarmen na een start.** Met `ENABLE_DASHBOARDS=true` warmt de app de dashboards na de start op de achtergrond op
(`core/dashboard_opwarmen.py`): ze roept elke lader uit de lijst van de dashboards (`data/dashboards/register.py`,
dezelfde lijst als de routes) één keer aan voor één instelling per soort (hbo, wo, mbo; de eerste
van het register met een bekende provincie), eerst `regio`, `rendement` en `financien`, daarna de andere eindpunten.
De caches zijn per bron, niet per instelling, dus daarna is ook elke andere instelling van die soort warm. Een
eindpunt waarvan de bron hier uit staat (`financien`, `personeel`, `opleidingen`, zie `tools/beschikbaarheid.py`) wordt
niet geladen. De opwarming:

- houdt de start niet op: `/health` en `/ready` antwoorden meteen, de laders lopen in de executor;
- laadt na elkaar, elke lading in een plaats onder `MAX_DASHBOARD_LOADS`, en bezet dus hooguit één plaats naast de
  gebruikers;
- stopt niet bij een fout of een volle wachtrij: per eindpunt één WARNING `DASHBOARD opwarmen mislukt: eindpunt=…`
  met alleen het foutkenmerk, en de volgende lading gaat door;
- schrijft aan het eind één INFO-regel `DASHBOARD opgewarmd: eindpunten=… mislukt=… instellingen=… duur=… s`, zonder
  namen van instellingen;
- wordt bij het afsluiten geannuleerd. Een lading die dan in haar thread loopt, maakt die af.

`DASHBOARD_WARMUP=false` (of `0`) zet de opwarming uit; standaard staat ze aan. Ze dekt de eerste 24 uur na een start:
daarna verlopen de caches (`core/actualiteit.py`) en betaalt de eerste gebruiker weer 10-23 s. Opnieuw opwarmen
voordat de TTL verloopt, is een eigen ontwerp (moment, geheugen van zes DUO-bestanden naast de chat, gedrag bij een
bronstoring).

## De code

De dashboards staan in het package `data/dashboards/`, per dashboard een module (tot december 2026 stond alles in één
bestand van 2256 regels). Geen module is langer dan 600 regels.

| Module | Wat |
| --- | --- |
| `regio` | Mijn instelling (`/api/dashboard/regio`), met `kaart` en `benchmark` (regiocontext, peers, regiototaal) |
| `vergelijkingsgroep` | de vergelijkingsgroep van Mijn instelling, ook voor de chattool `vergelijkingsgroep` |
| `nationaal` | Landelijk (`/api/dashboard/nationaal`) |
| `rendement` | Rendement (`/api/dashboard/rendement`); `load_cohortrendement` voor de chattool `get_rendement_mbo` |
| `arbeidsmarktmatch` | Arbeidsmarkt (`/api/dashboard/arbeidsmarktmatch`), met `roa` en `vacatures` |
| `financien`, `personeel`, `opleidingen` | de dashboards op een eigen bron |
| `lading` | wat elke lader deelt: bronblok, perioden, wat er niet laadde, suggesties bij een onbekende naam |
| `duo_bronnen` | de DUO-bestanden met hun caches (`CACHES`) |
| `aggregatie`, `sectoren` | sommen met onderdrukte cellen en de kerncijfers per sector |
| `register` | de ene lijst van dashboards: naam van het eindpunt, lader en de regel van de bron |

- **Eén lijst.** `routes/instellingen.py` zoekt per aanvraag de lader en de regel van de bron op in
  `register.DASHBOARDS`, en `core/dashboard_opwarmen.py` warmt dezelfde lijst op. `tests/test_dashboard_register.py`
  toetst dat elk dashboard in de lijst een eindpunt heeft en wordt opgewarmd.
- **Eén binding per naam.** Een module roept een andere als module aan (`lading.niet_beschikbaar(...)`), en het
  register van instellingen heeft één binding in `lading`. Een test vervangt een naam dus op één plek; een patch op
  een naam die er niet is, faalt (`tests/test_dashboard_register.py` leest elk patchdoel).
- **Geen importcyclus.** De dashboards importeren hulpmodules van `tools` direct (`import tools.periode as periode`),
  nooit het pakket `tools` zelf, dat elke chattool registreert. De twee tools die de dashboards gebruiken
  (`get_rendement_mbo`, `vergelijkingsgroep`) laden ze pas bij aanroep. `tests/test_importcyclus.py` bewaakt beide.
- **Payloads vast.** `tests/test_dashboard_snapshots.py` legt de payload van elke lader vast op de bevroren fixtures
  (`tests/fixtures/dashboard_snapshots/`). Een bedoelde wijziging schrijft ze opnieuw met `SNAPSHOTS_BIJWERKEN=1`.

---

## Opgeslagen dashboards uit de dashboardbouwer

Een dashboard dat iemand met de verwijderde dashboardbouwer opsloeg, blijft op de server staan: de app gooit geen
gegevens weg omdat een functie verdwijnt. Het opent niet meer. Op `/dashboards` staat het onder de vaste dashboards in
een lijst met titel en datum, om het los te verwijderen; een oude link (`/dashboards?id=…`) zegt dat het niet meer opent.
Het zit in de export van "mijn gegevens", gaat mee met "al mijn gegevens verwijderen" en valt onder de gewone
bewaartermijn van werkboeken (365 dagen). Met `ENABLE_DASHBOARDS=false` (productie)
is de pagina er niet en zie je ze dus ook niet.
