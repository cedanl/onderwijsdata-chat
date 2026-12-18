---
icon: lucide/wrench
---

# Tools

*Naslag voor ontwikkelaars: parameters, resultaatvelden en routes per tool. Wat een tool voor een gebruiker doet, staat in [Wat de assistent opzoekt en uitrekent](product/tools.md).*

Het model roept de volgende tools zelf aan; de gebruiker kiest er geen.

Welke van deze tools ook via MCP te gebruiken zijn, en hoe dat gemeten is, staat in
[Generieke chat via MCP](generieke-chat-mcp.md).

Voor de laad- en bewerkingsstappen maakt de app een reproduceerbaar Python-snippet, zodat je de analyse lokaal kunt herhalen;
met de instelling "Geavanceerd" staat het in de chat bij de stap. Niet elke stap heeft een snippet, bijvoorbeeld
het doorzoeken van de catalogus; de export zegt dat dan.

## Hoe tool calling werkt

De assistent volgt een **agentic loop**:

1. **Je stelt een vraag** → Vraag wordt naar het LLM gestuurd met beschikbare tool-schema's
2. **LLM beslist** → Kiest welke tools nodig zijn met parameters
3. **Tools worden uitgevoerd** → Synchroon, in parallel wanneer mogelijk
4. **Resultaten teruggevoerd** → LLM ziet output en beslist of meer tools nodig zijn
5. **Loop** → Stappen 2-4 herhalen totdat LLM alleen tekst antwoordt (geen tool calls meer)

**Beperkingen per turn:**
- Maximaal 25 modelrondes met tools per vraag (`MAX_TOOL_ITERATIONS`, stap 2-4), herkansing inbegrepen; één ronde kan meer tools tegelijk aanroepen
- `search_catalog` max 3x per vraag (`SEARCH_CATALOG_LIMIT` in `core/config.py`; de prompt noemt hetzelfde getal)
- Tool-resultaten begrensd op 12.000 karakters (standaard; `TOOL_RESULT_MAX_CHARS`)

**Caching:** Als dezelfde tool met identieke parameters tweemaal wordt aangeroepen, geeft het systeem het eerder gecachde resultaat terug (geen dubbele query).

### Flowchart

```mermaid
flowchart TD
    Start["👤 Jij: Stel een vraag"] --> LLM["🤖 LLM: Analyseer vraag<br/>+ beschikbare tools"]
    LLM --> Decision1{Tool calls<br/>nodig?}
    
    Decision1 -->|Nee| FinalAnswer["✓ Geef textantwoord"]
    FinalAnswer --> End["😊 Jij krijgt antwoord + snippet"]
    
    Decision1 -->|Ja| Iterate["Iteratie 1-25"]
    Iterate --> CheckLimit["⚙️ Check tool limits<br/>search_catalog ≤3x"]
    CheckLimit --> CheckCache["💾 Cache: al uitgevoerd?"]
    
    CheckCache -->|Cache hit| ReturnCached["📦 Gebruik cached result"]
    CheckCache -->|Cache miss| Execute["▶️ Voer tool uit"]
    
    ReturnCached --> AddToHistory["📝 Voeg result toe aan history"]
    Execute --> GenerateSnippet["📄 Genereer Python snippet"]
    GenerateSnippet --> AddToHistory
    
    AddToHistory --> NextIter{Meer tools<br/>nodig?}
    NextIter -->|Ja + rondes < 25| LLM
    NextIter -->|Ja + rondes ≥ 25| ErrorMax["❌ Max stappen bereikt"]
    ErrorMax --> End
    NextIter -->|Nee| FinalAnswer
```

---

## Volgorde van de tools

De volgorde staat in de systeemprompt (`prompts/system.md`, "Werkwijze — volg dit altijd"). Daaruit volgen drie
routes; het model slaat een stap over die niet nodig is.

### Vóór de route: verduidelijking

Open slots herkent de app zelf, vóór het model de vraag ziet (`agent/vaste_vragen.py`):
- een telling bij een plaats die in meer dan één instellingsnaam uit het register zit ("Hoeveel studenten heeft
  Utrecht?"): een vraag met de instellingen uit het register en de woonplaats als opties. Gaat de vraag over
  opleidingen in die plaats (numerus fixus, toelating, tevredenheid; geen telling van studenten), dan is de eerste
  optie "Opleidingen met een vestiging in <plaats> (alle instellingen)", het plaatsfilter van `get_studiekeuze`, naast
  de instellingen, zonder de woonplaats;
- een kort thema zonder maat ("arbeidsmarkt"): een vraag met de catalogusrecords die `search_catalog` bovenaan zet,
  mits elke term raakt. Herkent een telvraagprofiel het thema ("studiesucces"), dan vervalt deze maatvraag: het
  profiel vraagt de maat zelf, en een catalogusrecord ernaast zou zijn vragen tegenspreken. Heeft het profiel van de
  gebruiker een sector (een instelling of domein), dan valt een record over een andere sector weg (`catalog.sectoren`):
  een wo-profiel krijgt geen mbo-maat en een mbo-profiel geen ho-maat, tenzij de vraag die andere sector zelf noemt;
  blijft er minder dan twee over, dan is er geen maatvraag. Een record dat alleen landelijk antwoordt (een CBS-tabel
  zonder regio, `catalog.alleen_landelijk`), zegt dat in zijn beschrijving: "Landelijk, niet per instelling.";
- een **telvraag** met een vast profiel (`agent/telprofielen/`): per maat een lijst dimensies (wat er geteld wordt, wie,
  wanneer, waar). De app laat weg wat de vraag of het profiel van de gebruiker al vastlegt (een sector, instelling,
  jaar, fase of gebied in de vraag, een sector of instelling in het profiel) en vraagt de rest, altijd in dezelfde
  volgorde en met dezelfde woorden. Een dimensie die van een eerdere keuze afhangt (de ho-definitie bij "hoger
  onderwijs", de mbo-instroom bij "mbo"), staat er alleen bij die keuze. Hoogstens vier vragen staan tegelijk in beeld; wat niet
  past, is een aanname van het model onder "Uitgangspunt". Een optie staat er alleen als de app de bron kan laden die
  haar onderscheidt; per profiel zegt de moduledocstring waar de opties vandaan komen en wat is weggelaten.
  Profielen: **instroom** (herkent instroom, instromers, instromen, ingestroomd, nieuwe studenten of deelnemers en
  eerstejaars; ho en mbo: onderwijs, definitie, periode en regio; de definitie kiest alleen wat er
  geteld wordt, "Eerstejaars ho" (DUO, per instelling en landelijk op te tellen; in het wo alleen bachelor, in het hbo
  bachelor en associate degree, geen hbo-masters) of "Ook masters" (CBS,
  bachelor en master naast elkaar, alleen landelijk), en landelijk of per instelling is de regiovraag, of volgt uit
  de instelling in het profiel of de vraag; de beschrijving van elke definitie zegt vóór de keuze of ze per instelling
  kan, en een fasevraag na "Ook masters" is er niet; een fase in de vraag (bachelor, master, propedeuse, Ad) legt
  de definitie vast, "eerstejaars" alleen niet: "Hoeveel eerstejaars in het wo?" krijgt de definitievraag, want beide
  opties tellen eerstejaars, de ene zonder en de andere met masters; in het mbo de instroom uit het vmbo, CBS alleen
  landelijk of DUO
  per instelling, of altijd ook de hele instroom: alle nieuwe mbo-studenten met elke vooropleiding, DUO per
  instelling en landelijk op te tellen, aanbevolen als het profiel of de vraag een mbo-instelling noemt; wat de vraag
  zelf noemt, gaat voor het profiel: "Instroom hbo 2024" is hoger onderwijs, ook bij een mbo-profiel), **studenten** (herkent hoeveel of aantal met studenten, lerenden, leerlingen, deelnemers, ingeschrevenen of
  inschrijvingen; een vraag met ingestroomd of eerstejaars is instroom; onderwijs, personen of inschrijvingen, opleidingsvorm,
  leerweg, periode, regio), **diploma's en rendement** (ho of mbo, aantal of rendement, soort diploma of mbo-niveau;
  een rendementsvraag aan het ho vraagt de termijn, na 4, 5 of 7 jaar: het rendement landelijk uit een CBS-cohorttabel
  die bij de sector in de vraag past (hbo, wo, of hbo en wo samen; noemt de vraag geen hbo of wo, dan de sector van
  het profiel); de beurt na de keuze laadt die tabel (zie "De beurt
  na het formulier volgt de keuze" hieronder), en de Uitgangspunt-regel noemt de populatie van de selectie die geladen
  is, alleen als er een geladen is; aan het mbo zijn de diploma's na 3 jaar per eerstejaars
  aanbevolen als de vraag of het profiel een mbo-instelling noemt, de maat van het dashboard Mijn instelling per
  instelling (`get_rendement_mbo`, een ruwe verhouding, geen cohortrendement), met het diplomaresultaat van verlaters
  (`get_mbo_indicatoren`, geen rendement van starters) als andere optie; zonder mbo-instelling is het diplomaresultaat
  aanbevolen en geeft de beurt na een maat per instelling een landelijk getal (zie hieronder); "na 5 jaar" in de vraag
  legt de termijn vast, niet het jaar; slagen, studiesucces,
  "halen hun diploma" en "studeerden af" tellen mee; een vraag per opleiding uit de Studiekeuzedatabase (NSE-oordeel,
  doorstroom naar jaar 2, één opleiding bij alle aanbieders, of het rendement van "de bachelor Psychologie") krijgt
  geen formulier van dit profiel, dus geen CBS-termijn),
  **uitval en vsv** (mbo: CBS landelijk of DUO per instelling, welk deel van het mbo; "uitval", "valt uit" en "stopt"
  kiezen dit profiel, ook met "eerstejaars" of "studiesucces" in de vraag; de CBS-optie zegt dat OCW/DUO een andere
  definitie en populatie telt; een uitvalvraag over hbo of wo krijgt geen formulier, ook niet zonder sectorwoord over
  een opleiding die alleen het ho kent ("Geneeskunde in Utrecht", "de bachelor Psychologie") of als vervolg op een
  antwoord over het ho, terwijl een mbo-woord, een mbo-niveau of een leerweg in de vraag het formulier houdt
  ("Verpleegkunde niveau 4"; Verpleegkunde en Bouwkunde heten in het mbo ook zo en maken een vraag dus niet tot een
  ho-vraag): de systeemprompt laat het model zeggen dat de app geen uitvalcijfer voor hbo/wo heeft, geen eigen
  percentage uit de CBS-cohorten rekenen ("uit het hbo op peilmoment" telt de overstap naar het wo mee) en verwijzen
  naar de Factsheet Studiesucces van de Vereniging Hogescholen; die verwijzing komt ook bij een vage vraag ("Wat is
  de uitval?") met een hbo- of wo-profiel, en een jaartal ernaast maakt haar geen weigering; noemt het model er een
  eigen percentage of een weigerzin bij, dan komt een vast antwoord uit code met dezelfde verwijzing), **vacatures**
  (openstaand of ontstaan, met elk een eigen uitsplitsing), **prognose** (ROA: prognose of wat schoolverlaters doen,
  per niveau of sector, regio; een vraag met ROA, ITA, baanopeningen of "instroom van schoolverlaters", of naar
  werkloosheid, een vast contract of werk buiten de vakrichting van gediplomeerden of schoolverlaters, krijgt dit
  profiel en niet dat van instroom of diploma's; een regio met koppelteken als Groot-Amsterdam legt de regio vast) en
  **personeel** (medewerkers, personeel, fte of hoogleraren van een universiteit, alleen
  met `ENABLE_WO_PERSONEEL`: met of zonder het HOOP-gebied Gezondheid, "Met Gezondheid (zoals het kopcijfer van UNL)"
  aanbevolen; de keuze stuurt `gezo` van `get_wo_personeel`, waarvan de standaard voor een directe aanroep `excl`
  blijft; vervalt als de vraag Gezondheid, de umc's of "zonder geneeskunde" noemt). Een periode-optie noemt niet meer
  jaren dan de bronnen van het profiel geven: "Laatste 5 jaar als trend" staat er alleen omdat elke bron van studenten,
  instroom en diploma's minstens vijf schooljaren heeft (een test bewaakt dat; het diplomaresultaat van het mbo heeft er
  drie, en dat zegt de optie). Een vraag die geen profiel herkent, krijgt geen vraag uit code. Een waarom-vraag, een
  vraag die een dataset noemt en een vraag die al alles vastlegt, ook niet.
  Een vervolgvraag in hetzelfde gesprek houdt vast wat het vorige antwoord met data vastlegde
  (`agent/gespreksafbakening.py`): het onderwijs, de instelling, de schooljaren en de keuzes op het vorige formulier.
  Het formulier vraagt die niet opnieuw, tenzij de vraag zelf iets anders noemt ("Hoeveel instroom in het mbo?" na een
  antwoord over het hbo): de woorden van de vraag gaan voor. Een nieuw of heropend gesprek begint zonder.

Alle open slots komen samen in **één formulier** (`agent/formulier.py`): per slot een vraag met radiobuttons, de
aanbevolen optie vooraf gekozen, altijd een vrij antwoord bij "Anders", en één knop "Antwoorden bevestigen". Een vraag
krijgt hoogstens één formulier, met hoogstens vier vragen. Komt er geen uit code, dan kan het model er zelf één stellen
met de halt-tool `formulier_voorleggen` (één tot vier vragen, zie [formulier_voorleggen](#formulier_voorleggen)): de
systeemprompt en de toolmeldingen in code sturen scopevragen daarheen. Na het antwoord is de tool weg en gaat het
model door met aannames die het noemt. Het antwoord op het formulier is één verzoek voor de berichtlimiet; "Wijzig"
vervangt het zolang er geen nieuwe vraag is.

**De beurt na het formulier volgt de keuze** (`agent/formulierroute.py`). Legt een keuze een bron vast, dan stuurt
code het model daarheen, niet alleen de prompt: zonder die sturing koos het model per run zelf een tabel, ook een die
de keuze uitsloot. Een beurtinstructie noemt de bron en de tool, een `get_cbs_data` naar een andere tabel loopt niet
(het model krijgt de reden als toolresultaat), en tools die niet bij de keuze horen, staan niet in de toolset van die
beurt. De route leest de keuze uit de sessie, als data: per vraag van het formulier de gekozen labels
(`agent/verduidelijkstaat.py`). Alleen als de sessie die keuzes niet heeft, zoals bij een heropend gesprek, zoekt ze het
label als heel woord in de tekst van de vraag met haar keuzes ("Eerstejaars ho" telt dan niet in "Eerstejaars hoger").
De Uitgangspunt-regel van het rendement leest de keuzes op dezelfde manier.

| Keuze | Bron van het hoofdgetal | Geweigerd in die beurt |
|---|---|---|
| "Eerstejaars ho", per instelling (gekozen, of de ho-instelling in de vraag of het profiel) | DUO p02ho1ejrs, `get_maat` eerstejaars_ho met de instelling | CBS 85422NED en 85421NED (die tellen ook wie aan een master begint) |
| "Eerstejaars ho", landelijk of per provincie | DUO p02ho1ejrs, `get_duo_data` per sector en `query_data` opgeteld per STUDIEJAAR (`get_maat` eerstejaars_ho telt alleen per instelling); noemt de vraag één sector ("instroom in het hbo"), dan alleen het bestand van die sector en is het hoofdgetal die sector, anders hbo en wo samen | CBS 85422NED en 85421NED |
| "Ook masters" | CBS 85422NED, bachelor en master naast elkaar | niets |
| Een termijn bij het ho-rendement ("Rendement na 5 jaar") | de CBS-cohorttabel van het formulier (`cohorttabel`): 83286NED bij hbo, 83285NED bij wo, 83282NED bij hbo en wo samen; de sector in de vraag gaat voor die van het profiel | de andere twee cohorttabellen; `get_rendement_mbo` en `get_mbo_indicatoren` staan niet in de toolset |
| Een mbo-maat per instelling ("Diplomaresultaat", "Diploma's na 3 jaar per eerstejaars") zonder mbo-instelling in de vraag of het profiel | het landelijke aantal mbo-diploma's, CBS 85356NED; het antwoord zegt in één zin dat de maat er alleen per instelling is en vraagt niet welke instelling | niets; `get_rendement_mbo` en `get_mbo_indicatoren` staan niet in de toolset |

Bij het ho-rendement met een instelling in de vraag of het profiel zegt de instructie: geef het landelijke cijfer uit
die tabel, zeg in één zin dat er geen rendement per instelling is, en vraag niet of het cijfer opgehaald moet worden
(een vraag krijgt één formulier, ook van het model niet een tweede ronde). De Uitgangspunt-regel noemt de populatie van
de selectie: filterde een lading van 83282NED, of daarna `query_data`, op de onderwijssoort van het startjaar
(wo-starters), dan "starters in het wo (CBS 83282NED)", niet "hbo en wo samen".

**De plankaart, alleen met Geavanceerd.** Gaat de vraag over twee of meer bronnen die het model koppelt of naast
elkaar zet (route 3), dan legt het na het zoeken en controleren, vóór het eerste laden, het plan voor met de halt-tool
`plan_voorleggen`: per bron de laadaanroep (tool en argumenten) en de koppelsleutel. De beurt stopt dan, zoals na
`formulier_voorleggen`, en de app toont de kaart uit code (`agent/plankaart.py`): per bron titel, dataset en versie uit de
catalogus, de selectie in woorden (jaren, sector, instelling, vorm en wat de aanroep verder vastlegt, met de titels van de
CBS-codes uit `get_cbs_dimension`), de sleutel als bekende sleutelnaam en een grove duur ("ongeveer een minuut"). Tekst
die het model schreef, komt er niet op. **Klopt, ga door** laat code precies die laadaanroepen uitvoeren, vóór de eerste
modelronde; een andere laadaanroep in die beurt weigert code met een melding aan het model, en de kaart komt in die beurt
niet nog eens. **Pas aan** laadt niets en zet de vraag met de plankeuzes in het invoerveld. Een plan met één bron of
alleen vaste maten (`get_maat`) wordt geen kaart, net als een plan na een laadstap in dezelfde beurt: het model hoort
waarom en gaat door. De plankaart telt niet als verduidelijkingskaart: de limiet van drie blijft gelden. Zonder
Geavanceerd is de tool er niet en is de toolset dezelfde als zonder plankaart. Het model kan het plan overslaan; dan
laadt het zoals zonder Geavanceerd, en het log telt dat (`PLANKAART overgeslagen`).

### Route 1: een vaste maat

**Gebruik:** een telling van studenten, inschrijvingen of eerstejaars per hbo/wo-instelling, mbo-studenten per
instelling of landelijk, ingeschrevenen hbo/wo landelijk, doorstroom vmbo → mbo, of het geslacht van één opleiding.

1. `get_maat` — het model kiest maat, instelling of sector, vorm en schooljaren; de code kiest dataset, bestand en
   codes en geeft één rij per studiejaar.
2. `compute_kpi` — alleen voor een verschil, een procentuele verandering of de grootste daling of stijging.
3. `create_plot` — bij een verloop over meer jaren, met `chart_type="auto"`.

**Aanroepen:**
- `get_maat` → `maat="ingeschreven_personen_ho"`, `instelling="Hogeschool Utrecht"`
- `create_plot` → de tijd-as maakt er een lijn van

Past geen maat, of weigert `get_maat` (bijvoorbeeld een onbekende instelling), dan volgt route 2.

### Route 2: zoeken, controleren, laden

1. `search_catalog` — hooguit `SEARCH_CATALOG_LIMIT` (3) keer per vraag; bij een regionale vraag met `geo_niveau`.
2. `dataset_details` — verplicht vóór het laden, voor de 1-3 beste kandidaten.
3. `get_cbs_dimension` — bij CBS voor elke dimensie die in de selectie komt.
4. `get_cbs_data` (met `selectie`), `get_duo_data` (met `resource` als de dataset meer bestanden heeft) of
   `get_rio_data` — geeft een schema, een preview en een `data_key`, geen rijen.
5. `dataset_profiel` — als de korrel van de tabel niet zeker is, vóór een som of telling.
6. `query_data` — filteren en aggregeren (`group_by`, `aggregate`); `compute_kpi` voor een verschil of percentage,
   `run_analysis` alleen voor wat daar niet mee kan.
7. `create_plot` (`chart_type="auto"`) of `create_choropleth_map` voor een kaart per provincie, gemeente of COROP.

**Aanroepen voor een kaart per provincie:**
- `search_catalog` → met `geo_niveau="provincie"`
- `dataset_details` → de beste kandidaten
- `get_cbs_dimension` → per dimensie de codes
- `get_cbs_data` → `selectie` met de regio op `"*"` en de andere dimensies op hun totaalcode
- `create_choropleth_map` → `level="provincie"`

### Route 3: twee bronnen naast elkaar

1. Laad elke bron via route 1 of 2. Met Geavanceerd eerst de plankaart (zie "Vóór de route").
2. Alleen met een gedeelde sleutel (`koppelbaar_via` van beide datasets): `koppel_data(data_key, andere_key,
   sleutels)` koppelt direct in code, zonder `relatie`-ronde ervoor: die ronde kost een modelaanroep en voegt bij een
   bekende sleutel niets toe. Zonder gedeelde sleutel koppelt het model
   niet en antwoordt het per bron apart. Een eigen `merge`, `join` of `concat` van twee keys
   in `run_analysis` wordt vooraf geweigerd: die verloor rijen zonder match. Moet een bron eerst per instelling
   opgeteld worden, dan doet elke bron dat in een eigen `run_analysis`-stap (één key, een eigen `analysis:`-key) en
   koppelt `koppel_data` daarna die keys.
3. Alleen als de koppeling mislukt: `relatie(data_key, andere_key)` — welke kolommen dezelfde sleutel dragen, hoe de
   waarden vertalen (GM0344 ↔ 344, 2021SJ00 ↔ 2021) en hoe groot de overlap is. Dat is het herstel als `koppel_data`
   geen sleutelkolom vindt (de melding noemt `relatie`), als geen enkele rij `beide` is (de `waarschuwing` noemt
   `relatie`) of als de melding over veel-op-veel erom vraagt; daarna koppelt het model opnieuw.
4. `create_plot` op de `data_key` van het resultaat; één y-as, `color_by` voor groepen.

Arbeidsmarkt-context (`get_vacatures`, `get_ontstane_vacatures`, `get_roa_benchmark`; `get_uwv_vacatures` alleen als
archief van mei 2023) komt als tekst bij een onderwijsantwoord, niet als eigen grafiek, en gaat nooit over één
instelling.

---

## Keuzes die het LLM maakt

Bij elke vraag bepaalt het LLM automatisch:

| Beslissing | Criterium |
|-----------|-----------|
| **search_catalog nodig?** | Vraag noemt geen specifieke dataset |
| **dataset_details nodig?** | Onzeker over beschikbare filters/dimensies |
| **query_data nodig?** | Data moet gefilterd, gegroepeerd of geclusterd |
| **run_analysis nodig?** | Complexe berekeningen en transformaties; koppelen van twee tabellen is `koppel_data` |
| **Visualisatie nodig?** | Vraag vraagt om grafiek/kaart, OF data is complex |
| **formulier_voorleggen nodig?** | Vraag heeft meerdere geldige interpretaties en de app gaf nog geen formulier |

Het LLM springt stappen over als ze niet nodig zijn. Dit heet **"lazy evaluation"** — efficiënter en sneller.

**Richting in de vraag.** Neemt de vraag een richting aan ("Waarom is het aantal gedaald?", "Wat verklaart
de groei?"), dan hoort het model vooraf in een beurtinstructie dat de app die richting toetst. Na de tools toetst code
(`agent/premisse.py`) de richting tegen de ene reeks van de beurt: een `get_maat`-resultaat, of een tabel van
`query_data` of `run_analysis` met één rij per periode en één meetkolom. Zonder jaartal vergelijkt de toets het eerste
met het laatste jaar van de reeks, met twee jaartallen die jaren, met "sinds 2019" dat jaar met het laatste. Spreekt de
reeks de richting tegen, dan opent het antwoord met een vaste zin uit code: "De vraag gaat uit van een daling, maar
het aantal ingeschrevenen steeg van 26.370 naar 28.355 (2021/22 → 2024/25)." Beide getallen komen uit de reeks. Bij
twijfel blijft het antwoord zoals het was: een vraag zonder of met beide richtingen, een ja/nee-vraag, een ontkenning,
een periode die de reeks niet heeft, een verschil 0, of twee reeksen die elkaar tegenspreken. Wat de toets niet toetst:
een relatieve daling (een aandeel, percentage of verhouding: de vraag krijgt geen zin), en een subgroep die de vraag
noemt maar de reeks niet (de toets kent alleen de reeks die de tools ophaalden).

## get_maat

Vaste maat uit een vast recept: het model kiest de maat en de afbakening, de code kiest dataset, bestand,
kolommen en codes (`tools/maten.py`). Elke fout uit de audits die in de keten zoeken → details → bestand → codes
zat (verkeerde instellingscode, T001228 als voltijd, het bestand zonder OPLEIDINGSVORM, personen of inschrijvingen
per sessie anders, verkeerd schooljaar) is zo een beslissing van code.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `maat` | string | `ingeschreven_personen_ho` (p01hoinges), `inschrijvingen_ho` (p03hoinschr), `eerstejaars_ho` (p02ho1ejrs; wo alleen bachelor, hbo bachelor en associate degree, geen hbo-masters), `deelnemers_ho_landelijk` (CBS 85423NED), `mbo_studenten_instelling` (mbo-studenten-per-instelling), `mbo_studenten_landelijk` (CBS 85354NED), `doorstroom_vmbo_mbo` (CBS 85569NED, landelijk) |
| `instelling` | string | Officiële naam of alias; het register (`data/instellingen.py`) geeft code en sector. Onbekend is een fout, geen gok; bij een landelijke maat ook een fout |
| `sector` | string | Alleen bij `deelnemers_ho_landelijk`: `hbo` of `wo` |
| `vorm` | string | `alle` (standaard), `voltijd`, `deeltijd`, `duaal` (ho) of `bol`, `bbl` (mbo) |
| `schooljaren` | array | `2024/25` of `2024`; weglaten voor alle beschikbare |
| `opleiding_naar_geslacht` | string | Geslacht van één opleiding (naam of CROHO-code) bij een hbo/wo-instelling, met `ingeschreven_personen_ho`, `eerstejaars_ho` of `inschrijvingen_ho` en zonder vorm |

Per maat ligt vast: het DUO-bestand (het opleidingsvorm-bestand per sector), de telkolom, de codes van de
vorm (`VT`/`DT`/`DU`, bij CBS `A028666`…), de vaste CBS-totaalcodes (fase, geslacht) en de teldefinitie. De tool
laadt en selecteert met `get_duo_data`/`get_cbs_data` en `query_data`, dus scopegrens, sentinelmaskering, afronding
en KeyMeta gelden gewoon. Het resultaat: `data_key` met één rij per studiejaar, `teldefinitie`, `recept` (wat de
code koos), `periodekolom`/`waardekolom`, en `ontbrekende_schooljaren` als de bron een gevraagd jaar niet heeft.
Bij mbo is `AANTAL` de som van de leerwegkolommen van de vorm, als eigen key. `doorstroom_vmbo_mbo` is de
som van twee vmbo-posities een jaar eerder (`A041923` + `A041922`) in CBS 85569NED, ook als eigen key; het resultaat
heeft `alternatieve_bron` (DUO "Instromende mbo-studenten") en het antwoord eindigt met een regel uit code over de
bron, de definitie en dat alternatief (zie `docs/domeinregels.md`). `mbo_studenten_landelijk` is het
landelijke totaal uit CBS 85354NED: `Leerweg` volgt bij vorm `alle` de extranei-standaard, `bol`/`bbl` pinnen
`A041868`/`A025293`; het alternatief is DUO "Mbo-studenten per instelling", met dezelfde regel onder het antwoord. Een key uit `get_maat` komt na een
herstart terug door het recept opnieuw te draaien (`tools/herlaad.py`); de snippet is het recept als script.

**Standaard:** "studenten" = personen (p01); inschrijvingen (p03) alleen op expliciete vraag, met vermelding.

**Vastlegging per recept**. Elk recept in `MATEN` heeft de verplichte velden `vastgelegd_in` (het issue,
bijvoorbeeld `#188`) en `vastgelegd_op` (de datum, ISO, bijvoorbeeld `2026-10-14`); een recept zonder kan niet worden
gemaakt, en `tests/test_vaste_maat_label.py` toetst de vorm. Nu: de vijf maten op 2026-10-14,
`doorstroom_vmbo_mbo` op 2026-10-22 en `mbo_studenten_landelijk` op 2026-10-29. Elk recept heeft ook een verplichte
`titel`: een korte, leesbare naam zonder periode, afronding of bronnummer (bijvoorbeeld "ingeschrevenen hbo of wo
landelijk" voor `deelnemers_ho_landelijk`). Rust een antwoord alleen op `get_maat`, dan noemt het label "Vaste maat"
onder het antwoord die titel; de sleutel en de vastlegging staan er alleen met Geavanceerd aan bij, en altijd in de
gespreksexport en "Bewijs (JSON)" (`agent/vaste_maat.py`, zie `docs/anti-hallucination-architecture.md`). Een nieuw recept krijgt het issue en de datum waarop het erbij kwam; een
recept dat inhoudelijk verandert (ander bestand, andere codes of teldefinitie), het issue en de datum van die wijziging.

**Andere definities onder het antwoord** (`tools/andere_definities.py`, `agent/controlestappen.py`). Per maat
ligt in code een korte lijst andere definities vast (personen ↔ inschrijvingen, alle vormen ↔ alleen voltijd, met ↔
zonder extranei), elk met een uitleg van één regel en een recept: de get_maat-argumenten die anders zijn. Na het
antwoord roept code `get_maat` zelf aan met elk recept, op dezelfde afbakening en voor het schooljaar van het
hoofdgetal; die stappen staan in de redeneerkaart als "Andere definitie berekend". Onder het antwoord komt één regel
"**Andere definities:** in 2024/25 telt dit antwoord 475.460; zonder extranei 465.820 (-2,0%)." Wijkt geen alternatief
meer dan 1% af, dan de vaste zin "andere definities geven hetzelfde beeld", zonder getallen. Met en zonder extranei zijn
de interne vormen `met_extranei` en `zonder_extranei`: alleen code kiest ze (`maten.codestap`), het schema noemt ze
niet en het model krijgt een melding, want de standaard van de tabel en het gesprek beslissen de telling. De regel
staat er alleen onder een antwoord dat het get_maat-totaal is, onder dezelfde voorwaarde als het label "Vaste maat":
zet het model naast `get_maat` een andere datastap (bv. `query_data` met alleen de masters), dan valt de regel weg,
want "telt dit antwoord" zou dan het totaal noemen en niet het getal van het antwoord.

**Kruiscontrole met de andere bron** (`data/bronparen.toml`, `tools/bronparen.py`). Staat de maat met haar
niveau in de koppeltabel (nu alleen `mbo_studenten_landelijk`, landelijk), dan haalt code ook de DUO-kant op (stap
"Kruiscontrole met de andere bron") en zet de regel "**Ter controle:** …" onder het antwoord: het DUO-getal, het verschil
met het CBS-getal (absoluut en in %) en de bekende redenen uit de tabel. Geen toolargument kiest een paar; zie
`docs/domeinregels.md`, "Bronparen". De stappen van code onder het antwoord tellen niet mee voor het label "Vaste
maat": dat leest alleen de stappen van het model, want de route van het hoofdgetal blijft dezelfde.

**Geslacht per opleiding** (`tools/geslacht_opleiding.py`). DUO heeft geslacht niet per opleiding: het
geslachtsbestand telt per instelling, vestigingsgemeente, onderdeel, subonderdeel en type ho, het niveaubestand in
dezelfde cellen per opleiding. Met `opleiding_naar_geslacht` legt de code ze naast elkaar. In een jaar is de verdeling
exact als de opleiding de enige is in haar cel, er geen -1 in die cel staat en de totalen van beide bestanden gelijk
zijn; dan krijgt dat jaar rijen per geslacht (aantal en `AANDEEL_PROCENT`). Een ander jaar staat onder
`niet_af_te_leiden` met de reden, zonder getal. Zonder enig exact jaar geeft de tool een vaste melding in plaats van een
`data_key`. De opleiding wordt bij de instelling gezocht op code, dan op de hele naam, dan op een deel ervan; passen er
meer, dan noemt de melding ze met hun code. Het resultaat noemt de gekozen `opleiding` en een vaste `afleiding`.

---

## vergelijkingsgroep

De vergelijkingsgroep van het dashboard Mijn instelling, ook in de chat (`tools/vergelijkingsgroep.py`). De
tool vraagt dezelfde functie als het dashboard (`data.dashboards.vergelijkingsgroep.vergelijkingsgroep`:
`benchmark.build_regio_context` en `benchmark.ho_regio_benchmark`/`benchmark.mbo_regio_benchmark`), dus dezelfde peers, regio-trede, terugval en hetzelfde peergemiddelde.
Het model roept haar aan bij "vergelijkbare instellingen", "peers" of "de vergelijkingsgroep"; het kiest de peers niet
zelf.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam of alias, meestal de profielinstelling |
| `eigen_groep` | array | Alleen als de gebruiker zelf instellingen noemt: namen of codes, hoogstens 25 van hoogstens 120 tekens (`MAX_EIGEN_GROEP`, `MAX_NAAM_TEKENS` in `tools/schemas.py`; de code kapt zelf af en zet het aantal weggelaten namen in `ingekort` en in de zin). Onbekende namen en instellingen van een ander onderwijstype tellen niet mee en staan in `onbekend` en `ander_type` |

Het resultaat: `peers` (naam, code, omvang en waarom elke peer erin zit), `regio_trede`, `regio`, `terugval`, de `regel`
in woorden, `rijen` per schooljaar (de eigen ingeschrevenen, het peergemiddelde en het aantal peers met cijfers) en
`zin`, de vaste zin over de groep. De app zet die zin zelf onder het antwoord: "**Vergelijkingsgroep:** Vergeleken met de
dashboardgroep van Mijn instelling: 3 hogescholen landelijk, …". Hebben in het laatste jaar minder dan drie peers
cijfers, dan geen gemiddelde, zoals het dashboard, en de zin zegt dat. Een eigen groep heet in de zin "niet de
dashboardgroep van Mijn instelling".

---

## search_catalog

Doorzoekt de gecombineerde catalogus van CBS, RIO en DUO.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `query` | string | Zoekterm, bijv. `"mbo studenten prognose"` |
| `top_n` | integer | Maximaal aantal resultaten (standaard: 15) |
| `geo_niveau` | string | Filter op geografisch niveau (optioneel) |

Een hit met koppelsleutels heeft `koppelbaar_via`: de codesleutels van de dataset, kort (`"brin, croho, gemeente,
provincie, schooljaar"`), zodat het model een koppeling tussen bronnen plant vóór het laadt. Namen
(`instellingsnaam`, `gemeentenaam`) staan er niet in: op een naam plant het model geen koppeling. De kolommen per
sleutel staan in `dataset_details`, ook daar alleen codes. Het veld scoort niet mee in de zoekscore.

### De envelope

Het antwoord is altijd dezelfde JSON-envelope (stap 2), ook bij een fout. Voorheen was het een lijst met treffers,
platte tekst bij een miss en pseudo-records met een `melding`; het model las drie vormen.

```json
{"status":"candidates","catalogus":"9eab4249d9b8","kandidaten":[{"dataset_id":"85423NED","bron":"…","geraakt":["ingeschrevenen","hbo"],…}],
 "meldingen":["…"],"vervolgstap":"Kies de kandidaat die de vraag dekt en bekijk hem met dataset_details voordat je data laadt."}
```

| Veld | Betekenis |
|------|-----------|
| `status` | Wat er gebeurde, zie hieronder |
| `catalogus` | Korte hash van de geladen catalogus: een verschoven top is zo terug te voeren op een andere catalogus |
| `gezocht` | Bij `no_match` en `needs_clarification`: de zoektermen na het schrappen van stopwoorden, zodat een tweede poging ze niet loslaat |
| `melding` | Wat het model moet weten bij een uitkomst zonder kandidaten |
| `meldingen` | Teksten bij kandidaten: een volzin als zoekterm, onbekende geodekking, weggelaten treffers |
| `kandidaten` | Zie hieronder; bij `needs_clarification` alleen `{dataset_id, bron}` |
| `vervolgstap` | Wat het model daarna doet; de begrensde herformulering staat hier |

| `status` | Wanneer | Wat het model doet |
|----------|---------|--------------------|
| `candidates` | Minstens één treffer | Kiest er één tot drie, controleert ze met `dataset_details`, laadt daarna data |
| `no_match` | Niets raakt de vraag (of het geo-niveau) | Zoekt hooguit één keer opnieuw met andere of bredere termen, zonder sector, periode of populatie los te laten; vindt ook dat niets, dan zegt het dat de catalogus geen dataset vindt, niet dat de data niet bestaat |
| `needs_clarification` | Alleen zwakke suggesties (onder de drempel) | Laadt er geen, stelt met `formulier_voorleggen` één vraag met deze datasets als opties |
| `out_of_scope` | De zoekterm gaat over po, so of vo en noemt geen ho of mbo, ook als er treffers zouden zijn; bij een beurt waarvan de vraag over vervolgonderwijs gaat blijft het een zoekvraag (dezelfde regel als `agent/po_vraag.py`, behalve de toelatingsvraag over een ho-opleiding, die alleen `po_vraag` doorlaat) | Legt uit dat de assistent alleen mbo, hbo en wo behandelt |
| `metadata_unknown` | Met `geo_niveau`: geen dataset heeft het niveau zeker, wel van enkele is de dekking onbekend | Controleert de dekking met `dataset_details` |
| `source_unavailable` | De catalogus (package `onderwijsbronnen`) is niet leesbaar | Zegt dat zoeken nu niet werkt |
| `tool_error` | Een onverwachte fout in de zoekfunctie | Probeert hooguit één keer opnieuw |

Een kandidaat is de compacte hit, plus `dataset_id` (het ID om in `dataset_details` en de datatools te gebruiken) en
`geraakt`: de zoektermen die hij raakt. Raakt een kandidaat maar één van meer termen, dan weegt het model of hij de
rest van de vraag dekt.

Een zoekhit is compact: het dataset-ID, `bron` (de titel), `status`, `leverancier`, `periode`, `onderwijstype`, één
`samenvatting` van hoogstens 200 tekens (anders de beschrijving of het doel), bij CBS `_dimensies`, `_meetwaarden` (de eerste
twaalf), `_geo_niveau`, `_perioden_formaat` en `_periode_waarden`, bij DUO de `zoekkaart`, bij RIO `filters` en `sub_resources`,
en `niet_geschikt_voor` (de eerste drie). Lege velden staan er niet in. De documentatielink, voorbeeldvragen, tags,
`combineerbaar_met`, kolomtoelichting en waardenbereik staan in `dataset_details` (en op de catalogussite), niet in de hit:
met alles erbij woog een RIO-hit 4.800 tekens en ging acht van twaalf zoektermen bij `top_n=15` over de grens van 12.000
tekens die het model van een toolresultaat ziet (`TOOL_RESULT_MAX_CHARS`), zodat het de afkapmelding las en de rest van de
treffers nooit zag. Past het resultaat ook zo niet, dan laat de tool hele kandidaten van achteren weg en zegt hoeveel in `meldingen`, zodat
het model geldige JSON leest; minstens één kandidaat blijft staan.

**Let op:** Deze tool is beperkt tot **3 aanroepen per vraag** (`SEARCH_CATALOG_LIMIT`) om oneindige zoeklussen te voorkomen; de systeemprompt noemt hetzelfde getal.

Elke hit draagt een `status`: `opvraagbaar` (een datatool laadt hem), `via_tool` (alleen met de genoemde eigen
tool, zoals `get_uwv_vacatures`), `alleen_documentatie` (de bron heeft alleen een PDF of changelog) of
`alleen_catalogus` (vindbaar en voor de package leesbaar, maar zonder chat-adapter). Zoekbaar, package-leesbaar en
chat-opvraagbaar zijn zo drie verschillende dingen; `_niet_opvraagbaar` in `tools/catalog.py` is de enige plek die
beslist, de package meldt alleen wat ze kan lezen. De interne bronfilter `source` betekent wat hij zegt: `cbs`,
`rio` (alleen RIO), `duo` (alleen DUO), `riodata` (RIO, DUO, ROA en UWV: wat eerder het pakket `riodata` was) of `both`.
Een CBS-tabel met een eigen tool (de vacatures 83599NED en 85081NED) blijft `opvraagbaar` (get_cbs_data
laadt de ruwe tabel), maar haar treffer en `dataset_details` noemen `via_tool` (`get_vacatures`,
`get_ontstane_vacatures`) met een `melding` waarom die tool de juiste is.

De tien vo-bronnen in `VO_CONTEXT` (`tools/scopeprofiel.py`) zitten achter een zoekpoort in code
(`_zoekbaar` in `tools/catalog.py`): ze komen alleen in de resultaten als `ho_markers.vo_context_poort` waar is.
Die kijkt naar de vraag van de gebruiker, niet naar de zoekterm die het model meestuurt: `run()` zet de vraag
per beurt (`ho_markers.beurtvraag`), bij een keuze op een verduidelijkingsvraag samen met de vraag die ze afbakent.
Buiten de chat (MCP) beslist de zoekterm. De poort gaat open als de vraag het ho noemt (hbo, wo, ho, hoger onderwijs,
hogeschool, universiteit; havo en vwo niet, want dat is vo), of een vo-niveau samen met het mbo of een
doorstroomwoord ("Hoeveel vmbo-leerlingen stromen door naar het mbo?", "Waar gaan havisten heen na hun diploma?") of
een instroomwoord ("Hoeveel potentiële eerstejaars zitten nu in havo 4?"; niet "instroom in de havo"), of
voortijdig schoolverlaters die terugkeren in het onderwijs (`ho_markers.opent_vo_context`). Po, (v)so en
doorstroom binnen het vo openen niets. Zo'n hit draagt het veld `context` met de waarde
`vo-context voor vervolgonderwijs: leerlingen in het voortgezet onderwijs (ook vavo en vsv), geen mbo- of ho-studenten`;
de bronregel en de maatkaart zeggen "…, vo-context voor vervolgonderwijs". Met een dataset-ID laadt de chat de data
ook zonder zo'n vraag. Zie [Waarom je soms vo-cijfers ziet](product/databronnen.md#waarom-je-soms-vo-cijfers-ziet).

---

## dataset_details

Haalt metagegevens van een specifieke dataset op (kolommen, dimensies, beschrijving).

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `dataset_id` | string | Dataset-ID, bijv. `"85423NED"` (CBS) of `"studentprognoses-mbo-v1"` (DUO); met of zonder bron-voorvoegsel (`cbs:`, `duo:`, `rio:`), hoofdletterongevoelig |

Voor een CBS-tabel komen de velden uit het contract van de CBS-package (`tools/cbs_meta.py`):
`populatie` (bronpassages), `sectoren` (mbo/hbo/wo in het profiel), `teldefinitie`, `methodiek` (afronding,
additiviteit, definitiebreuken, publicatiestatus), `perioden` (frequentie, eerste en laatste periode, en per
periodecode de titel met de CBS-status zolang die niet definitief is) en `geografie` (niveaus, dekking). Wat het
contract niet vastlegt, staat er niet in. Het contract-ID `cbs:85423NED`, `cbs_85423ned` en `85423NED` wijzen in
`dataset_details`, `get_cbs_data` en `get_cbs_dimension` naar dezelfde tabel (`tools/bron_ids.py::cbs_tabel_id`, het ID-contract van ADR-010: zonder voorvoegsel, in de spelling van de catalogus).
Hetzelfde geldt voor DUO en RIO: `duo:p01hoinges`, `DUO/P01HOINGES` en `rio:erkenningen` wijzen in `dataset_details`,
`get_duo_data`, `get_rio_data` en de scopegrens naar hetzelfde record (`tools/bron_ids.py::bron_id`); de evals en de packages
spellen `<bron>:<id>`. Het detailrecord draagt dezelfde `status` als een zoekhit.

Elk detailrecord heeft `koppelbaar_via`: per sleutel de kolommen (`"brin (INSTELLINGSCODE_ACTUEEL), croho
(OPLEIDINGSCODE_ACTUEEL), …"`, bij CBS `"gemeente (Regiokenmerken), provincie (Regiokenmerken), schooljaar (Perioden)"`)
met de regel dat twee datasets alleen op een gedeelde sleutel koppelen, of `"geen sleutel naar een andere bron: <reden>"`.
De sleutels komen uit het catalogusrecord (`_sleutels`, `onderwijsbronnen.sleutels`): bij DUO uit de kolommen van de
schemasnapshot, bij CBS uit de regiodimensie (de niveaus uit `_geo_niveau`) en Perioden (alleen schooljaarcodes `SJ`),
bij RIO uit de kolommen van het register, en vast bij de Studiekeuzedatabase, WOPI en de financiën.

Een DUO-dataset noemt bij `_resources` de kolommen van elk bestand, met voorbeeldwaarden (`_kolommen`), kolomtypes
(`_kolomtypes`) en, voor elk bestand dat in het gesprek al geladen is, het `kolomprofiel` (per kolom het bereik en de
unieke waarden). Het resultaat blijft binnen een vast detailbudget, met ruimte voor de MCP-envelop, zodat de chat en
`/mcp` het nooit afkappen. Past het niet, dan worden eerst de voorbeeldwaarden korter (tot drie per kolom), valt daarna
het `kolomprofiel` van de geladen bestanden weg, dan de voorbeeldwaarden en als laatste de kolomtypes. Wat wegvalt,
noemt `kolomdetail_weggelaten`, met de verwijzing naar `get_duo_data` met de index van een bestand: dat geeft het
profiel van dat bestand. De kolommen per bestand en de toelichting blijven altijd staan.

De Studiekeuzedatabase (alleen waar haar sleutel staat): `skdb:studiekeuzedatabase` geeft naast `via_tool` het
schema uit de export van vandaag (`schema`: editie, betekenis van een leeg veld, en per tabel de omschrijving, het aantal
kolommen en wat de chat ermee kan); `skdb:studiekeuzedatabase/<tabel>` het schema van één tabel (kolommen met type,
korrel, sleutels naar andere bronnen, relaties, jaarkolommen), binnen hetzelfde detailbudget: past het niet, dan worden
de kolomomschrijvingen korter en zegt `kolomdetail_weggelaten` dat. Elk antwoord draagt de bronregel van LCSK. Is de
export er niet, dan staan de tabelnamen er met wat er kan en een `melding`. Een zoekhit op de bron heeft `schema` (de
weg naar dit detail) en, als een zoekterm een tabelnaam raakt, `tabellen` met die tabel en wat de chat ermee kan.
Zie `docs/databronnen.md` in de repository.

---

## dataset_counts

Geeft het aantal datasets per bron (CBS, DUO, RIO) dat de chat kan opvragen, plus het aantal gearchiveerde CBS-tabellen. Geen parameters. Dezelfde telling voedt de startpagina.

Het model roept dit aan bij een vraag naar hoeveel datasets er zijn. Een telling van zoekresultaten is geen catalogustotaal.

De chat telt alleen RIO/DUO-records binnen het profiel mbo/hbo/wo (`tools/scopeprofiel.py`). Een record valt erbinnen als `onderwijstype` alleen MBO, HBO, WO of HO noemt, of als het ID met een reden in `TOEGELATEN` staat. De enige vo-uitzondering zijn de tien bronnen in `VO_CONTEXT`: ze vallen binnen het profiel en tellen mee, maar zoeken toont ze alleen bij een vraag over het ho of over doorstroom uit het vo (zie [`search_catalog`](#search_catalog)). Al het andere valt erbuiten: po/so/vo, gemengde bestanden, records zonder besluit, en wat `onderwijsbronnen` als `buiten_scope` markeert. Zoeken telt ze niet mee; `dataset_details`, `get_duo_data` en `get_rio_data` geven voor zo'n ID `opvraagbaar: false` en `buiten_scope: true` in plaats van data, ook als het ID rechtstreeks uit de vraag komt.

---

## get_cbs_data

Haalt rijen op uit een CBS-dataset via de OData API. Het model stuurt een gesloten
`selectie`; de server compileert daaruit de OData-parameters (ADR-006). Een selectie
waarin een dimensie noch gepind noch bewust uitgesplitst is, wordt geweigerd vóór de
datacall, met de ontbrekende dimensie(s) erbij.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `dataset_id` | string | CBS dataset-ID, bijv. `"85423NED"` |
| `selectie` | object | `dimensies`: per dimensie een code uit `get_cbs_dimension`, een lijst codes of `"*"` (uitsplitsen); `periode`: lijst van schooljaren/periodecodes, `{"van", "tot"}` of `"*"`; `onderwerpen`: optioneel, kolomsleutels; `sector`: optioneel, `mbo`, `hbo` of `wo`, de sector waarvoor het model de tabel bevraagt |

Voorbeeld: `{"dimensies": {"Geslacht": "T001038", "Opleidingsfase": "*"}, "periode": ["2024/25"]}`.
Schooljaarspelling (`2024/25`) wordt in code vertaald naar de CBS-periodecode (`2024SJ00`).
Elke vergelijking in `$filter` gaat als `trim(Dimensie) eq 'code'`, omdat CBS de sleutels van een
dimensie opvult tot één breedte (`4000   ` naast `T001038`) en gestript toont.
De rijlimiet is een beleidsregel van de server, geen modelparameter.

Na de selectiepoort vraagt `tools/cbs_preflight.py` het contract van de CBS-package (`validate_selection`,
live en gecachet) of de tabel de selectie kan leveren: bestaat elke code in haar dimensie, komt de
periode in de tabel voor, en past de code bij de opgegeven `sector` (`hbo` met `Onderwijssoort=A025297`, wo,
is tegenstrijdig). Alleen `unsupported` houdt de datacall tegen; de weigering noemt per controle de reden en
wat wél in de tabel staat. `unknown` (bronuitval, een dimensie die het contract niet kent) laat door.

Een tabel over meer onderwijssoorten (`scopeprofiel.CBS_SECTORFILTER`: de VSV-tabellen `85368NED`/`85367NED`, de
woonregiotabellen `85701NED`/`85702NED`, de gearchiveerde VSV-tabellen `71291ned`-`71294ned`) laadt alleen haar
mbo/hbo/wo-rijen, ook als het model iets anders vraagt.
Haar vo- en vavo-rijen komen alleen mee als `ho_markers.vo_deel_poort` waar is: de vraag van de gebruiker
opent de vo-context én noemt zelf een vo-niveau of voortijdig schoolverlaters, zonder po of (v)so. Een hbo-vraag
zonder vo-niveau opent de zoekpoort wel, maar laadt geen vo-rijen. Buiten de chat (MCP) blijven ze dicht. De
gearchiveerde VSV-tabellen hebben geen vo-codes: daar blijven de vo- en vavo-rijen en het totaal over alle
onderwijssoorten altijd dicht, ook bij een doorstroomvraag. Code
beslist dat, niet het model: `get_cbs_data` kent geen argument ervoor, de lading houdt het vast (`KeyMeta.vo_context`,
een eigen `data_key` en `vo_context` in het herlaadrecept), en het resultaat draagt dan `context` met het etiket van
de vo-context. De bronregel, de Bronnen, de bronregel onder een rapportgrafiek, de kop van een CSV-export en de
snippet zeggen "…, alleen mbo en vo (vo-context voor vervolgonderwijs)"; een lading zonder vo-rijen houdt "…, alleen
mbo", ook als een latere beurt dezelfde tabel met vo-rijen laadt.

Een tabel waarvan het cijfer vaak voor een ander gepubliceerd cijfer wordt gehouden, draagt een vaste `definitienoot`
(`tools/cbs.py::DEFINITIENOTEN`). Nu alleen `85368NED`: "Niet het cijfer nieuwe vsv'ers van OCW/DUO: andere definitie
en populatie (bekostigd, DUO-registratie, leeftijdsgrens); dat ligt lager." De systeemprompt laat het model die noot
noemen als de gebruiker het OCW-cijfer bedoelt.

Een AZW-tabel van CBS DataDerden (zorg en welzijn, zie `docs/databronnen.md`, "CBS DataDerden (AZW)")
laadt van `dataderden.cbs.nl` en draagt een blok `dataderden`: `bron` ("CBS DataDerden (AZW), tabel 24142NED"),
`laatste_periode` (het laatste studiejaar van de lading), `beperking` (alleen zorg en welzijn, AZW-regio's zijn geen
arbeidsmarktregio's, een andere indeling dan DUO en StatLine), `onderdrukking`, `licentie` en een `noot` met wat het
antwoord daarvan noemt. De zoektreffer en de bronregel zetten het korte etiket achter de titel.

De parameter `filters` (ruwe OData, `{"$filter": …}`) bestaat nog voor bewaarde recepten
en het herladen/verversen van oudere gesprekken, maar zit niet meer in de modelinterface.

---

## get_cbs_dimension

Haalt de mogelijke waarden op van een dimensie in een CBS-dataset: code → titel en omschrijving. Handig om te zien welke
filterwaarden beschikbaar zijn. Een code zonder CBS-omschrijving, of met een omschrijving die alleen de titel herhaalt,
blijft een korte titel (`{"3000": "Mannen"}`); met een omschrijving wordt het `{titel, omschrijving}`, zoals
`{"T001038": {"titel": "Totaal mannen en vrouwen", "omschrijving": "… (inclusief geslacht onbekend)."}}`. Bij
de tijddimensie (Perioden) is het `{titel, status}` met de officiële CBS-status, plus `omschrijving` als die er is.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `dataset_id` | string | CBS dataset-ID |
| `dimension_name` | string | Naam van de dimensie, bijv. `"Geslacht"` |

---

## get_rio_data

Haalt records op uit het RIO-register.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `resource` | string | Resource naam, bijv. `"onderwijslocaties"` |
| `filters` | object | Filterparameters, bijv. `{"type": "AANGEBODENMBOOPLEIDING"}`; `organisatorischeEenheidcode` is de RIO-code van een aanbieder (zoals `114A897`), niet de BRIN-code |

Een register over alle sectoren (`scopeprofiel.SECTORFILTER`) haalt de chat alleen op met `type` op een mbo/ho-waarde.
Een vo- of vavo-type (`SECTORFILTER_VO_CONTEXT`, zoals `AANGEBODENVAVOOPLEIDING`) mag alleen als
`ho_markers.vo_deel_poort` waar is, dezelfde poort als bij de gemengde CBS-tabellen: "Welke vavo-opleidingen
bieden roc's in Utrecht aan?" wel, een mbo-vraag of een aanroep buiten de chat niet. Zo'n pagina draagt `context` en de
bronregel "…, vo-context voor vervolgonderwijs"; het herlaadrecept onthoudt dat (`vo_context`). Po- en (v)so-typen en
de registers zonder typefilter blijven dicht.

Zie [Databronnen begrijpen](product/databronnen.md) voor de beschikbare bronnen.

---

## get_rio_instelling

Overzicht van één onderwijsinstelling uit RIO, in een vaste route in code: zoek het
bevoegd gezag op naam (of via de instelling met die naam), volg de hiërarchische
instellingsrelaties naar de erkende instellingen en van daar naar de vestigingen, geldig op de
peildatum. Het resultaat noemt het bevoegd gezag, per instelling de vestigingscodes (`vestigingscodes`) en per
vestiging code én plaats (`vestigingen_met_plaats`, gesorteerd op code; de plaats is het deel achter de
laatste puntkomma in de naam van de vestiging in RIO ("Aeres Hogeschool; Ede"), anders de `plaatsnaam` van het
formele instellingsadres (`formeelInstellingsadres`) in dezelfde erkenning (mbo-vestigingen als "Stichting Albeda", "VLAARDINGEN" wordt
"Vlaardingen"; geen extra RIO-aanroep), en ontbreekt alleen als RIO geen van beide geeft), en
`aantallen` (erkenningen = bestuur + instellingen + vestigingen). Lijsten zijn gesorteerd: dezelfde
registertoestand geeft hetzelfde resultaat. Past de naam op meer besturen, dan komen er
`kandidaten` in plaats van aantallen. Een bestuur zonder mbo- of ho-instelling (WEB/WHW) valt
buiten het profiel; po/vo/so-instellingen onder een mbo-bestuur tellen niet mee.

Een BRIN-code (`"25LG"`) zoekt de instelling zelf in plaats van op naam. Is de instelling met die naam of code
opgeheven en ging ze op in een andere (RIO-overgang), dan geeft de tool `opgegaan` (de stappen) en
`fusiemelding`: "… (25LG) is per 1 augustus 2023 opgegaan in Firda (08PG) (volledige overgang)". Zonder actieve
instelling is de status `opgegaan` in plaats van `niet_gevonden`. De zin komt uit code en staat ook in het
Telling-blok onder het antwoord. Relaties en erkenningen worden gelezen met `datumGeldigOp` op de peildatum. Zie
de sectie Fusies in `docs/databronnen.md` in de repository.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `naam` | string | Naam van de instelling of het bestuur, bijv. `"ROC Mondriaan"`, of de BRIN-code, bijv. `"25LG"` |

---

## get_inspectieoordeel

Het oordeel van de Onderwijsinspectie over het bestuur (bevoegd gezag) van een mbo-instelling (
`tools/inspectie.py`).
- **Route:** de code zoekt de instelling in het register en haar bestuur in DUO's adressenbestand (`BEVOEGD GEZAG
  NUMMER`). Daarna leest ze het nieuwste peilbestand per bestuur van de Inspectie. Dat vindt ze via de
  schooljaarpagina, omdat de bestandsnaam elke maand wisselt, en ze haalt het één keer per dag op.
- **Resultaat:** het eindoordeel, het onderzoekskader (`kader`), de standaarden met hun naam, de vaststellingsdatum, de
  peildatum, de sectoren van het bestuur en de bron (CC0 1.0).
  - Welke kolommen de standaarden zijn, hangt af van het kader: bij het onderzoekskader 2021 (`BST2021`,
    `BST21_V25`) BKA1-3, bij het kader 2017 (`BST2017`) KA1-3 en FB1-3, met daarnaast het oordeel per kwaliteitsgebied
    (`kwaliteitsgebieden`). Standaarden uit verschillende kaders zijn niet te vergelijken; dat staat in de uitkomst.
  - Een onbekend kader of een nieuwe kolom in het bestand komt als `INSPECTIE_KADER_ONBEKEND` in het log, en een
    bestuur met een onbekend kader krijgt een `noot` in plaats van standaarden.
  - Een `noot` volgt bij een gemengd bestuur, dat ook po, vo of ho heeft. Het oordeel geldt dan voor het hele bestuur.
  - Een `noot` volgt ook als er geen eindoordeel is.
- **Geen oordeel:** voor hbo en wo komt er een vaste melding: daar accrediteert de NVAO de opleidingen. De
  accreditatiedatums per opleiding staan in `get_accreditatie`; de NVAO-oordelen zitten (nog) niet in de app. Een
  vaste melding komt er ook voor een onbekende instelling en voor een bestuur dat niet in het peilbestand staat.
- **Bronregel:** de app zet "Onderwijsinspectie · Oordelen per bevoegd gezag, peildatum …" onder het antwoord, met een
  link naar het bestand.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam of alias van de mbo-instelling, bijv. `"ROC Midden Nederland"` |

---

## get_inspectieoordeel_vo

De oordelen van de Onderwijsinspectie over de afdelingen van de vo-scholen in één gemeente, als vo-context voor
vervolgonderwijs (`tools/inspectie_vo.py`). Los van `get_inspectieoordeel`, dat alleen over mbo-besturen gaat.
- **Poort:** de tool geeft alleen data als de vraag van de gebruiker de vo-context opent én zelf een vo-niveau noemt,
  zonder po of (v)so (`ho_markers.vo_deel_poort`, dezelfde poort als het vo-deel van CBS en RIO). Code
  beslist dat, niet het model: zijn argumenten openen niets. Anders komt er een vaste weigering (`POORT_DICHT`) en
  laadt de tool geen bestand. Buiten de chat (MCP, evals) is er geen vraag en blijft de poort dicht.
  - Open: "Hoe beoordeelt de inspectie de havo/vwo-afdelingen van de scholen waar onze eerstejaars hbo vandaan komen
    in Utrecht?", "Hoe beoordeelt de inspectie de vmbo-scholen waarvan de leerlingen doorstromen naar het mbo in
    Utrecht?".
  - Dicht: "Wat is het inspectieoordeel van ROC Midden Nederland?" (mbo), "Hoe beoordeelt de inspectie de opleidingen
    van de Hogeschool Utrecht?" (ho zonder vo-niveau; de zoekpoort is daar wel open), "Hoe beoordeelt de inspectie de
    havo-afdelingen in Utrecht?" (een losse vo-vraag), een vraag die po of (v)so noemt.
  - Een vraag over één vo-school ("het Utrechts Stedelijk Gymnasium") krijgt vóór het model het vaste vo-antwoord
    (`agent/vo_school.py`), en de tool weigert ook dan.
- **Altijd in de toolset:** de tool staat er altijd in en weigert zelf, zoals `get_cbs_data` en `get_rio_data` de poort
  zelf lezen. Zo zit de poort op één plek, voor elke ingang (chat, dispatch), en blijft de toollijst gelijk tussen beurten.
- **Route:** de code leest het nieuwste po-so-vo-bestand uit hetzelfde document als het bg-bestand (dezelfde paginaweg,
  `inspectie.haal_ods`), één keer per dag. Het bestand noemt geen plaats of schoolnaam: die komen uit DUO's adressen
  van vestigingen in het vo (`adressen_vo`, vestigingscode = BRIN + vestigingsnummer), ook één keer per dag.
- **Alleen vo:** alleen rijen met `Sector` VO en `Elementtype` ODS (een onderwijssoort), nooit een speciale school
  (`TypeOVT` SPEC). Po- en so-rijen vallen weg, ook als hun vestigingscode bij DUO in de gemeente staat. Een onbekende
  onderwijssoort komt als `INSPECTIE_VO_ONBEKEND` in het log.
- **Resultaat:** per vestiging de naam, de plaats en per afdeling het oordeel met de vaststellingsdatum ("Voldoende
  (09-06-2026)"), een telling per onderwijssoort en oordeel over alle vestigingen, de peildatum, `context` (het etiket
  "vo-context voor vervolgonderwijs") en de bron (CC0 1.0). Geen standaarden: hun kolommen verschillen per
  onderzoekskader.
  - Meer dan 25 vestigingen (Amsterdam heeft er 84 met een vo-afdeling): de eerste 25 op naam, de telling telt alle, en
    een `noot` zegt dat het afgekapt is.
  - Een `noot` volgt bij het vo-onderdeel van een roc of aoc: het oordeel gaat over dat vo-deel, niet over het mbo.
  - Een `noot` zegt altijd dat de bron niet zegt waar studenten vandaan komen.
- **Bronregel:** "Onderwijsinspectie · Oordelen per school (po/so/vo), vo-context voor vervolgonderwijs, peildatum …",
  met een link naar het bestand.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `gemeente` | string | Naam van de gemeente, bijv. `"Utrecht"` of `"Den Haag"`; spelling als `'s-Gravenhage` telt niet |
| `onderwijssoorten` | array | Optioneel: `vmbo-b`, `vmbo-k`, `vmbo-gt`, `havo`, `vwo`, `pro`; weglaten geeft alle |

---

## get_mbo_indicatoren

Jaarresultaat, diplomaresultaat en nieuwe vsv'ers van een mbo-instelling, elk met de waarde van de vergelijkingsgroep,
uit DUO's indicatoren per instelling (`tools/mbo_indicatoren.py`).
- **Route:** de code zoekt de instelling in het register en haar instellingscode (BRIN) in de nieuwste editie. Die
  vindt ze via `indicatoren.jsp`, en ze haalt het bestand één keer per dag op. Alleen de sheets `JR en DR` en `VSV`.
- **Resultaat:** per indicator (`jaarresultaat`, `diplomaresultaat`, `nieuwe_vsv`) per schooljaar de instelling en de
  vergelijkingsgroep in procenten op één decimaal, en `verschil_procentpunt`. Verder de vergelijkingsgroep (ROC of
  BER), de definities en de bron (DUO, editie, peildatum, URL).
  - Het laatste vsv-jaar heeft `voorlopig: true`.
  - Een lege cel of een 0 in het bestand wordt `null` met `uitleg: "geen cijfer"`, zonder verschil.
  - Een `noot` zegt wat voorlopig is, wat null betekent, en of het bestand dezelfde naam ook onder een andere BRIN
    heeft (niet optellen).
- **Geen cijfers:** voor hbo en wo komt er een vaste melding; ook voor een onbekende instelling en voor een instelling
  die niet in het bestand staat. Wijkt het bestand af van de bekende opbouw, dan volgt een foutmelding zonder cijfers.
- **Bronregel:** de app zet "DUO · Indicatoren per instelling (jaardocument mbo), editie …, peildatum …" onder het
  antwoord, met een link naar het bestand.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam of alias van de mbo-instelling, bijv. `"ROC Midden Nederland"` |

---

## get_rendement_mbo

Diploma's na 3 jaar per eerstejaars van een mbo-instelling, zoals op het dashboard Mijn instelling
(`tools/rendement_mbo.py`).
- **Route:** de tool vraagt dezelfde lader als het dashboard, zonder het jaardocument van DUO
  (`data.dashboards.rendement.load_cohortrendement`), en rekent zelf niets. Het model roept haar aan bij een vraag naar het rendement of de diploma's na 3 jaar per eerstejaars van een
  mbo-instelling; koos de gebruiker het diplomaresultaat, dan is het `get_mbo_indicatoren`.
- **Resultaat:** per cohort (het schooljaar van de eerstejaars) de verhouding in `rendement_per_jaar`, en in
  `weggelaten` elk cohort zonder verhouding met zijn reden. Verder `definitie` (naam, termijn, definitie,
  `niet_meegeteld`, `wel_meegeteld`), `laatste_jaar`, het regiogemiddelde (`benchmark_label`,
  `benchmark_populatie`, `benchmark_rendement`, `benchmark_n_per_jaar`), het bronblok van het dashboard (`bronnen`)
  en `perioden`.
  - De peers zelf staan er niet in, alleen het gemiddelde: zo blijft het resultaat klein.
  - Een `noot` zegt dat het een ruwe verhouding is en geen cohortrendement, dat teller en noemer ondergrenzen zijn
    (DUO laat cellen met 1 tot en met 4 studenten leeg) en dat het niet het diplomaresultaat is.
  - Laadde een onderdeel niet (de eerstejaars), dan staat het in `niet_beschikbaar` en zegt de noot dat.
- **Geen cijfers:** een hbo- of wo-instelling krijgt alleen de reden van de lader (`geen_rendement`); een onbekende
  instelling `gevonden: false` met een melding. Ligt DUO eruit, dan volgt een foutmelding (`bron_onbereikbaar`)
  zonder getal.
- **Bronregel:** de app zet "DUO · Instromende mbo-studenten, versie van …; Gediplomeerde mbo-studenten, peildatum
  1 oktober …; …: diploma's na 3 jaar per eerstejaars, zoals op het dashboard Mijn instelling" onder het antwoord. De
  regel komt uit de tool (`bron.regel`), met het peilmoment van elk bestand uit het bronblok: de versie, of bij de
  gediplomeerden de peildatum van het nieuwste diplomajaar.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam of alias van de mbo-instelling, bijv. `"Curio"` |

---

## get_kwaliteitsafspraken_mbo

De indicatoren van de kwaliteitsafspraken mbo 2024-2027 van één mbo-instelling, uit het bestand van DUO
(`tools/kwaliteitsafspraken.py`, de bron in `onderwijsbronnen.duo.kwaliteitsafspraken`).
- **Route:** de code zoekt de instelling in het register en haar instellingscode (BRIN) in de nieuwste levering. Die
  vindt ze via de indexpagina en de leveringspagina van DUO; het bestand staat een dag in de cache en wordt daarna met
  If-Modified-Since opnieuw gevraagd. Zes tabbladen, elk met een eigen parser; de JOB-monitor niet.
- **Resultaat:** per indicator (`vsv`, `hbo_studiesucces`, `werk_verwant`, `arbeidsmarktrendement`,
  `startersresultaat`, `practoraten`) de definitie met `teller`, `noemer`, `cohort` en `peiljaar`, de `herkomst`, de
  `maten` met hun eenheid, de titel van het tabblad, de voorlopige jaren (`voorlopig`) en de `rijen`. Elke rij heeft
  `soort` (`instelling`, `deeltotaal` of `detail`), `indeling` (leerweg, niveau, hoofdgroep, opleiding) en per maat de
  waarde per jaar.
  - Een percentage staat in procenten op één decimaal; een aantal als geheel getal.
  - Een cel zonder getal is een markering (`<5`, `verborgen`, `.`, `NA`, `leeg`, `op 0 gezet`), met haar reden in
    `markeringen`; de regel staat in `onderdrukking`.
  - `verschil_procentpunt` is het verschil tussen de laatste twee jaren van een percentage, uit code; het ontbreekt
    zodra een van beide jaren een markering is.
  - De vsv heeft een `kanttekening`: de definitie van DUO wijkt af van het vsv-cijfer van CBS (85368NED), van de
    vsv-tabellen van CBS en van `get_mbo_indicatoren`.
  - Zonder `indicator` staat per indicator alleen de totaalrij van de instelling; met `indicator` ook de uitsplitsing,
    hooguit 25 rijen (opleidingsrijen vallen eerst weg, `weggelaten_rijen`). Een te lang resultaat verliest rijen van
    achteren, nooit de noot of de bron.
  - Een `noot` zegt dat het model bron, levering, peildatum en definitie noemt, niets zelf rekent, een markering nooit
    0 noemt en bij onderdrukte cellen zegt dat ze onderdrukt zijn.
- **Geen cijfers:** een hbo- of wo-instelling, een onbekende instelling en een onbekende indicator krijgen een
  weigering (`bron_weigert`); een mbo-instelling die niet in de levering staat een melding. Wijkt het bestand af van
  de bekende opbouw, dan volgt een foutmelding (`bron_fout`) met het tabblad, de rij en de kolom; ligt DUO eruit, dan
  `bron_onbereikbaar`. Zonder bevestigde licentie (`tools/beschikbaarheid.py`) alleen een melding op playground en
  productie.
- **Bronregel:** de app zet "DUO · Kwaliteitsafspraken mbo 2024-2027, editie levering …, peildatum …, versie van …"
  onder het antwoord, met een link naar het bestand. Elk getal uit de tool krijgt een citatie.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam, alias of instellingscode van de mbo-instelling, bijv. `"ROC Midden Nederland"` |
| `indicator` | string, optioneel | `vsv`, `hbo_studiesucces`, `werk_verwant`, `arbeidsmarktrendement`, `startersresultaat` of `practoraten`: die indicator met haar uitsplitsing |
| `opleiding` | string, optioneel | Met `indicator`: alleen de rijen van deze opleiding, hoofdgroep of dit domein (naam of code, een deel mag) |

---

## get_mbo_studenten_locatie

Hoofdinschrijvingen mbo per onderwijslocatie, per jaar met peildatum 1 oktober, uit de CSV's van DUO "Mbo-studenten
per onderwijslocatie en onderwijsaanbieder" (`tools/mbo_locaties.py`, de bron in `onderwijsbronnen.duo.mbo_locaties`).
Anders dan de andere mbo-bestanden telt deze bron per locatie: een instelling met haar hoofdvestiging elders (Zone.college
in Doetinchem) telt mee met de studenten op haar locatie in het gebied.
- **Route:** de code leest de indexpagina van DUO en per jaar het locatie- en het aanbiedersbestand (nu 2021-2025); de
  soort komt uit de kop, want in 2021 en 2022 staat de inhoud onder de verwisselde bestandsnaam. De bestanden staan een
  dag in de cache en worden daarna met If-Modified-Since opnieuw gevraagd.
- **Gebied:** `plaats` is de plaats van de locatie in de bron. `gemeente` volgt uit die plaats en de CBS-indeling van
  woonplaatsen; een plaatsnaam in meer gemeenten (Velp, Hoorn, Beek, Valkenburg) krijgt geen gemeente. De
  `arbeidsmarktregio` komt uit de bron (de locatiebestanden van 2024 en 2025, ook voor dezelfde locatiecode in eerdere
  jaren), anders uit de gemeente en de CBS-indeling 86247NED; dan staat `regio_uit` bij de locatie.
- **Resultaat:** `telling` (hoofdinschrijvingen, per instelling per student één, geen unieke personen, zonder
  uitsplitsing naar opleiding), `uitsplitsing_naar_opleiding: false`, `verschil_met_instellingstotalen`, de `selectie`,
  de `bron` (pagina, bestanden met peil- en publicatiedatum, het voorlopige laatste jaar, licentie), `onderdrukking`,
  `totaal_per_jaar`, en bij meer instellingen of gemeenten `per_instelling` en `per_gemeente`. Daarna de `locaties`:
  instelling, locatiecode, plaats, gemeente, arbeidsmarktregio, adres en per jaar het aantal.
  - De sommen komen uit code; een som met een onderdrukte cel heeft `ondergrens: true` en `onderdrukte_cellen`.
  - Een onderdrukt aantal (1 tot en met 4) staat als `<5`, met de reden in `markeringen`; nooit 0.
  - Hooguit 40 locaties; de sommen gaan over alle (`weggelaten_locaties`). Een te lang resultaat verliest locaties van
    achteren, nooit de noot, de telling of de sommen.
  - Met `niveau: aanbieder` de rijen per onderwijsaanbieder op een locatie, uit het aanbiedersbestand, dat apart is
    onderdrukt.
- **Telling-blok:** onder het antwoord zet de app dat het hoofdinschrijvingen op peildatum 1 oktober zijn, zonder
  uitsplitsing naar opleiding, dat een locatietelling niet bij een instellingstotaal mag worden opgeteld, en bij een
  onderdrukte cel dat een som een ondergrens is.
- **Geen cijfers:** zonder gebied of instelling, een onbekende gemeente, regio, instelling, jaar of niveau, en een hbo-
  of wo-instelling krijgen een weigering (`bron_weigert`); een gebied zonder locatie een melding. Een bestand met een
  onbekende kolom of een onbekende tekst in een aantal geeft `bron_fout`; ligt DUO eruit, dan `bron_onbereikbaar`.
- **Bronregel:** "DUO · Mbo-studenten per onderwijslocatie en onderwijsaanbieder, editie …, peildatum …, versie van …",
  met een link naar de pagina van DUO. Elk getal uit de tool krijgt een citatie.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `plaats` | string, optioneel | Plaats van de onderwijslocatie, bijv. `"Doetinchem"` |
| `gemeente` | string, optioneel | Gemeente van de onderwijslocatie (CBS-naam) |
| `arbeidsmarktregio` | string, optioneel | Een van de 35 arbeidsmarktregio's, bijv. `"Achterhoek"` |
| `instelling` | string, optioneel | Officiële naam, alias of instellingscode van de mbo-instelling |
| `jaar` | integer, optioneel | Eén jaar (peildatum 1 oktober van dat jaar); weglaten geeft alle jaren |
| `niveau` | string, optioneel | `locatie` (standaard) of `aanbieder` |

Minstens één van `plaats`, `gemeente`, `arbeidsmarktregio` en `instelling` is nodig.

---

## get_studenten_herkomst

Herkomst van de eerstejaars van een mbo-, hbo- of wo-opleiding, uit de herkomstbestanden van DUO op de pagina
"Leerlingen- en studentenstromen" (`tools/herkomst_studenten.py`, de bron in `onderwijsbronnen.duo.herkomst`): waar de
eerstejaars een jaar eerder stonden of hun diploma haalden, als onderwijssoort en, waar DUO dat toelaat, als mbo- of
ho-instelling met gemeente.
- **Route:** de code leest de indexpagina van DUO en één bestand: `bestemming` (mbo, of ho, hbo en wo voor het
  ho-bestand) of anders de sector van de instelling uit het register kiest het; `jaar` kiest het jaar, standaard het
  nieuwste (voorlopig). Het bestand staat een dag in de cache.
- **Selectie:** `instelling` is de bestemming (naam, alias of BRIN); `opleiding` een RIO-opleidingscode of een naam
  (elk woord als begin van een woord in de naam, zonder woorden als "hbo" of "bachelor": `Verpleegkunde` vindt
  `B Opleiding tot Verpleegkundige`). `herkomst` (mbo, ho, vo of overig) beperkt de lijsten per onderwijssoort en per
  instelling; het totaal en de sommen per herkomstgroep gaan over alle herkomst.
- **Resultaat:** `telling` (eerstejaars, personen, eerste hoofdinschrijving in de sector), de `selectie`, de `bron`
  (pagina, bestand met peil- en publicatiedatum, `voorlopig`, licentie), `beperkingen`, `onderdrukking`, en dan:
  - `totaal` over alle herkomst, met `ondergrens: true` en `niet_onderscheiden_bestemmingen` als DUO bij dezelfde
    opleiding ook bestemmingen niet onderscheidt;
  - `per_herkomstgroep` (mbo, hbo of wo, vo zonder school, overig of onbekend) en `per_herkomstsoort` (de soort zoals
    DUO hem schrijft, met `zonder_school` bij het vo);
  - `opleidingen` (code, naam, soort of niveau, gemeenten, eerstejaars), hooguit 15;
  - `herkomstinstellingen`: per instelling van herkomst het aantal, de onderwijssoorten en de gemeenten, op aantal;
    daarna per herkomstgroep één regel "niet onderscheiden" met `markering`. Een instelling in een groep met zo'n
    regel heeft `ondergrens: true`. Hooguit 40; een te lang resultaat verliest instellingen van achteren, nooit de
    noot of de sommen (`weggelaten_instellingen`).
  - Bij herkomst uit het vo: `vo_scholen_weggelaten` met het aantal rijen van DUO en de regel. Geen vo-school bij naam.
- **Telling-blok:** onder het antwoord zet de app dat het eerstejaars zijn, of het jaar voorlopig is, of er
  niet-onderscheiden instellingen of bestemmingen in zitten (ondergrens) en dat het vo alleen per onderwijssoort telt.
- **Geen cijfers:** zonder instelling en opleiding, zonder bestemming bij alleen een opleiding, een onbekende
  instelling, bestemming, herkomst of jaar, en een instelling buiten mbo, hbo en wo krijgen een weigering
  (`bron_weigert`). Een selectie zonder eerstejaars krijgt een melding, met de opleidingen van de instelling. Een
  bestand met een onbekende kolom of herkomstsoort geeft `bron_fout`; ligt DUO eruit, dan `bron_onbereikbaar`.
- **Bronregel:** "DUO · Herkomst mbo- en ho-studenten (leerlingen- en studentenstromen), editie 2025 (voorlopig),
  peildatum 1 oktober 2025, versie van 26 maart 2026", met een link naar de pagina van DUO. Elk getal uit de tool
  krijgt een citatie.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string, optioneel | De bestemming: officiële naam, alias of instellingscode van de mbo-, hbo- of wo-instelling |
| `opleiding` | string, optioneel | RIO-opleidingscode (vijf cijfers) of naam, bijv. `"Verpleegkunde"` |
| `bestemming` | string, optioneel | `mbo`, `ho`, `hbo` of `wo`; nodig zonder instelling |
| `jaar` | integer, optioneel | Het jaar van instroom (peildatum 1 oktober); weglaten geeft het nieuwste |
| `herkomst` | string, optioneel | `mbo`, `ho`, `vo` of `overig`: alleen die herkomstgroep in de lijsten |

Minstens één van `instelling` en `opleiding` is nodig.

---

## get_bestuursfinancien

De financiële positie van het bestuur (bevoegd gezag) van een mbo-, hbo- of wo-instelling, uit DUO's financiële
verantwoording uit XBRL (`tools/financien.py`, bron en rekenen in
`onderwijsbronnen.duo.financien`).
- **Route:** de code zoekt de instelling in het register, het bestuur via DUO's adressenbestand (`bestuur_van`) en de
  verslagjaren in de nieuwste editie. Een bestuursnummer (`40597`) of de bestuursnaam uit de verantwoording werkt ook.
  De editie staat een dag in de cache; daarna vraagt de app de bestanden opnieuw met If-Modified-Since
  (`core.actualiteit.Voorwaardelijk`).
- **Resultaat:** per eenheid en verslagjaar de variant (`geconsolideerd` of `enkelvoudig`), solvabiliteit I en II,
  liquiditeit en rentabiliteit (in procent), elk als `bestuur`, `sector` en `verschil`, het totaal van de
  rijksbijdragen in euro en in miljoenen, bij een universiteit met umc de werkplaatsfunctie apart, de
  liquiditeitsgrens die bij de baten hoort en de `signaleringen`. Verder het sectorcijfer (methode, sector, eenheden per
  jaar), de definities, de signaleringswaarden met bron en jaar, vaste `voorbehouden` en de bron.
  - **Sectorcijfer:** gewogen zoals de Inspectie: de som van de teller gedeeld door de som van de noemer over alle
    eenheden die DUO aan de sector toerekent. Geen mediaan.
  - **Signaleringswaarden** (Inspectie, technisch rapport financiële kwaliteit 2024): solvabiliteit II onder 0,30;
    liquiditeit onder 1,50 / 1,00 / 0,75 / 0,50 naar totale baten (onder € 3 mln, tot en met € 12 mln, tot en met
    € 25 mln, daarboven). Rentabiliteit heeft er geen.
  - **Bestuur 40833** heeft drie eenheden (`40833-25LR`, `-25PZ`, `-30RM`): ROC van Amsterdam krijgt alleen 25PZ, het
    bestuur alle drie, nooit een som.
  - **Over meerdere jaren**: per eenheid `ten_opzichte_van_sector`, per kengetal de verslagjaren `onder`,
    `gelijk` en `boven` het sectorcijfer (uit het `verschil`; `zonder_vergelijking` bij een lege waarde), en
    `onder_signaleringswaarde`, per kengetal de jaren met een signalering. Boven of onder, geen beter of slechter. De
    noot staat een uitspraak als "in alle jaren" alleen toe als dit veld dat zegt; een signalering is een berekend
    signaal tegen de drempel van de Inspectie, geen oordeel van de Inspectie, en geen signalering is geen
    "financieel sterk".
  - Een `melding` per eenheid bij een wissel van variant of een reeks die later begint of eerder stopt; een `noot` bij
    `null` (leeg in de bron, geen 0), bij een bestuur dat DUO aan een andere sector toerekent (Aeres Hogeschool: mbo),
    en bij een bestuursfusie binnen de reeks (RIO-overgangen, `fusies.bestuur_in_reeks`).
- **Geen cijfers:** een bestuur dat DUO niet aan mbo, hbo of wo toerekent (po, vo), een onbekende instelling, een
  instelling zonder bestuur in het adressenbestand (27YA). Op playground en productie geeft de tool alleen een melding als
  `LICENTIE_BEVESTIGD` in `tools/beschikbaarheid.py` op False staat (nu True: CC0 van DUO).
- **Bronregel:** "DUO · Financiële verantwoording uit XBRL (variant standaard), editie verslagjaren …, peildatum …,
  versie van …", met een link naar de pagina van DUO.
- **Snippet:** `financien.overzicht(financien.laad(), "<bestuur>")`, dezelfde pakketfunctie als de tool, onafgerond.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling_of_bestuur` | string | Naam, alias of instellingscode uit het register, of het bestuursnummer, bijv. `"ROC Midden Nederland"` of `"40597"` |

---

## get_accreditatie

De accreditatiedatums van één hbo- of wo-opleiding bij één instelling, uit DUO's Overzicht Erkenningen ho (
`tools/accreditatie.py`).
- **Route:** de code zoekt de instelling in het register en laadt het erkenningenbestand via `get_duo_data`
  (`overzicht-erkenningen-ho`, bestand 0; CC0 zoals elke DUO-bron, dagelijks bijgewerkt). De opleiding zoekt ze op CROHO-code (vijf
  cijfers met voorloopnullen: `4181` is `04181`) of op naam, met dezelfde resolutie als geslacht per opleiding
  (`tools/geslacht_opleiding.py`). Passen er meer opleidingen, dan noemt de melding ze met niveau en code.
- **Resultaat:** per datum die DUO registreert de datum en zijn betekenis, uit code:
  - `besluitdatum`: het besluit of de melding van de NVAO; `begindatum`: begin van de geldigheid.
  - `uiterste_indiening_volgende_beoordeling` (`ACCREDITATIE_INLEVERDATUM`): de uiterste indiening van het
    visitatierapport. Nooit een einddatum; ligt hij in het verleden, dan zegt een `noot` dat de accreditatie daarmee
    niet verlopen is.
  - `uiterste_indiening_voorwaarden`, `verlengd_tot` (met de WHW-grond), `intrekking` en `afbouw`, als DUO ze vult.
  - `vervaldatum_nieuwe_opleiding`: alleen met de uitleg dat hij bij de termijn van een nieuwe opleiding hoort.
  - Een datum die een termijn afsluit (`verlengd_tot`, `intrekking`, `afbouw`, `vervaldatum_nieuwe_opleiding`) krijgt
    `verstreken`: ligt hij vóór de dag van het peilmoment (zonder peilmoment: vandaag). Een verstreken `verlengd_tot`
    krijgt in de `noot` een vaste zin: de verlenging liep tot die datum, het overzicht toont geen nieuwer besluit en de
    status daarna staat niet in de bron. De uiterste indieningen krijgen geen `verstreken`.
  - Verder: niveau en vormen, of de erkenning actueel of toekomstig is, `geen_oordeel` (er zit geen NVAO-oordeel in)
    en de bron met peilmoment.
- **Geen datums:** een vaste melding voor een onbekende instelling, een mbo-instelling, een onbekende opleiding, een
  opleiding die alleen nog historisch geregistreerd staat, verschillende datums per vestiging of vorm, en een bestand
  waarin een verplichte kolom ontbreekt.
- **Bronregel:** "DUO · Overzicht Erkenningen ho, versie van …" onder het antwoord, met een link naar de datasetpagina,
  zoals bij elke DUO-dataset.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string | Officiële naam of alias van de hbo- of wo-instelling, bijv. `"Hogeschool Utrecht"` |
| `opleiding` | string | Naam of CROHO-code van de opleiding, bijv. `"34035"` |

---

## get_collegegeld

Het wettelijk collegegeld van één studiejaar, uit artikel 9 van de Regeling financiën hoger onderwijs (BWBR0024005;
`tools/collegegeld.py`).
- **Route:** geen bronaanroep. De bedragen staan in een vaste tabel in de code, per studiejaar met de versie van de
  regeling waarin ze zijn nagelezen en de dag van dat nalezen (zie `docs/databronnen.md` in de repository). Het model kiest
  alleen het studiejaar; zonder studiejaar is het het lopende (vanaf 1 september het nieuwe).
- **Resultaat:** precies één bedragenpaar: `voltijd.bedrag_euro` (volledig wettelijk collegegeld) en
  `deeltijd_en_duaal` met `minimum_euro` en `maximum_euro` (gedeeltelijk wettelijk collegegeld; de instelling kiest
  het bedrag ertussen), elk met zijn betekenis en wetsartikel. Verder `geen_open_bron` en de bron.
  - Een `noot` volgt bij een vastgestelde wijziging die nog niet geldt, en bij 2023/2024 (verlaagd collegegeld voor
    eerstejaars, niet in de tabel).
- **Geen bedrag:** voor een studiejaar dat niet in de tabel staat, en voor iets wat geen studiejaar is. Het
  instellingscollegegeld is geen open data: de tool zegt dat in elk antwoord, ook als de vraag erover gaat.
- **Bronregel:** "wetten.nl · Regeling financiën hoger onderwijs (BWBR0024005), artikel 9, versie van …, opgehaald
  op …" onder het antwoord, met een link naar dat artikel in die versie.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `studiejaar` | integer, optioneel | Startjaar van het studiejaar, bijv. `2026` voor 2026/2027 |

---

## get_wo_personeel

Personeel in dienst van een universiteit of van de 14 universiteiten samen, uit het WOPI-bestand van UNL (
`tools/wo_personeel.py`). Alleen met de vlag `ENABLE_WO_PERSONEEL` (aan op test en playground); zonder vlag staat de tool niet in
de toolset en geeft de dispatch "Onbekende tool".
- **Route:** `onderwijsbronnen.unl` haalt de nieuwste editie op en leest de records van de draaitabellen; één lading
  per 24 uur (`core/actualiteit.py`). De instelling wordt een BRIN-code via het register; een BRIN of de naam uit WOPI
  werkt ook zonder register.
- **Resultaat:** `cijfers` per jaar met `peildatum` en `totaal`, en per uitsplitsing de groepen (`wetenschappelijk_personeel`
  en `obp`; de functiecodes; `vast`, `tijdelijk` en `aandeel_tijdelijk_procent`; `vrouwen` en
  `aandeel_vrouwen_procent`; de leeftijdsklassen). Elk getal is een som over de records, uitgerekend in code. Verder
  `voorbehouden` (peildatum, fte is geen personen, wat niet meetelt, de GEZO-variant, jaarverslagen), `noot` bij een
  breuk in de reeks en `bron` met de vaste bronregel. Bij `gezo='excl'` ook `met_gezo`: het totaal met GEZO van
  hetzelfde jaar (het laatste van de keuze), dezelfde eenheid en instelling, met het `verschil` uitgerekend in code; of
  `met_gezo: null` met `met_gezo_reden` als de bron die variant voor dat jaar niet heeft (vóór 2006). Het antwoord noemt
  in de eerste alinea dat het totaal zonder GEZO is en hoeveel de variant met GEZO scheelt, en de Uitgangspunt-regel
  bovenaan zegt "totaal zonder (of met) het HOOP-gebied Gezondheid (GEZO)".
- **Geen cijfer:** voor een hogeschool of mbo-instelling (vaste melding: geen open bron), voor de vier wo-instellingen
  buiten UNL, voor een onbekende instelling, voor GEZO vóór 2006, voor vast/tijdelijk vóór 2003, en voor een
  combinatie die het bestand niet heeft (personen per functie, fte per leeftijd, HOOP-gebied, salarisgroep).
- **Snippet:** `unl.load(...)` met de keuze van de app (BRIN, jaren) en dezelfde rekenstappen;
  `tests/test_wo_personeel.py` voert hem uit en vergelijkt de uitkomst met de tool.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `instelling` | string, optioneel | Naam, afkorting of BRIN-code, of `landelijk` (standaard) |
| `jaar` | integer, optioneel | Peiljaar (31 december); standaard het nieuwste |
| `reeks` | boolean, optioneel | Alle beschikbare jaren |
| `uitsplitsing` | enum, optioneel | `wp_obp` (standaard bij fte: WP en OBP naast het totaal), `geen` (alleen het totaal; standaard bij personen), `functie`, `vast_tijdelijk`, `geslacht`, `leeftijd` (alleen personen) |
| `eenheid` | enum, optioneel | `fte` (standaard) of `personen` |
| `gezo` | enum, optioneel | `excl` (standaard) of `incl`, nooit gemengd; `incl` ook als het formulier "Met Gezondheid" koos |

---

## get_studiekeuze

Opleidingen van hogescholen en universiteiten uit de Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (
`tools/studiekeuze.py`, rekenen in `onderwijsbronnen.skdb`). Alleen waar `STUDIEKEUZEDATABASE_API_KEY` staat (test en
playground); zonder sleutel staat de tool niet in de toolset en geeft de dispatch "Onbekende tool".
- **Route:** `onderwijsbronnen.skdb` haalt de dagexport op (één ZIP met alle tabellen); één lading per 24 uur
  (`core/actualiteit.py`). De instelling wordt een BRIN-code via de export of het register; een opleiding een
  CROHO-code, een studiecode of een naamfilter. In elke weergave wordt een naam de studiecode van de
  landelijke studie waar hij bij hoort (`skdb.studies_bij_naam`): de naam past op woordbegin bij de naam van een
  opleiding in de selectie of bij de naam van de studie, en de studie heeft een opleiding in de selectie; de weergaven
  per studie (`studie`, doorstroom) vinden daarnaast een studie zonder opleiding op haar eigen naam. Exact (gelijk aan
  de naam van de studie of van een opleiding van die studie) gaat voor, maar alleen als het één studie is. Zo doen alle
  aanbieders mee, ook als een instelling de opleiding anders noemt ("Verpleegkunde" en "Opleiding tot
  Verpleegkundige", studiecode 34560); `opleiding_opgelost` in het resultaat noemt de studie en hoeveel rijen op de naam
  alleen pasten van het totaal. Past de naam bij meer studies, dan volgt dezelfde keuzemelding als bij `studie`; hoort
  hij bij geen studie (een opleiding zonder studiecode), dan blijft het naamfilter. Passen er meer instellingen of
  studies, dan noemt de melding ze en kiest de gebruiker. Geeft een naam 0 rijen terwijl hij bij landelijke studies
  hoort, dan noemt het resultaat die in `studies_bij_naam`, met de zin dat de opleiding bestaat en alleen deze selectie
  niets gaf.
- **Weergaven:**
  - `opleidingen`: per opleiding van een instelling en per vorm het NSE-oordeel met `nse_respondenten` en
    `nse_oordeel_landelijk` (dezelfde studie en vorm over alle instellingen, van LCSK), `doorstroom_jaar2_pct`,
    `diploma_opleiding_pct` en numerus fixus met capaciteit; de NSE-thema's alleen bij hooguit drie rijen, met het
    aantal respondenten van het algemeen oordeel (het aantal per thema is onbekend, dat zegt een vaste zin). De
    landelijke thema's geeft deze weergave niet; die staan bij `studie`.
  - `studie`: één landelijke studie per vorm, met het NSE-oordeel en de tien landelijke NSE-thema's (met het aantal
    respondenten van het algemeen oordeel), het aantal aanbieders, `roa_opleidingstype` (de sleutel naar de
    ROA-cijfers van `get_roa_benchmark`) en de arbeidsmarkt van de SOI-rubriek.
  - `toelating`: per opleiding de wettelijke vooropleidingseisen (`havo`, `vwo`, `mbo`, `aanvullend_havo`,
    `aanvullend_vwo`, uit RATHO via LCSK), één rij per gelijke set eisen met `instellingen` en `aantal_instellingen`.
    Vraagt een opleiding of een instelling.
  - `numerus_fixus`: opleidingen met loting of decentrale selectie, capaciteit per taaltraject en studiejaar, met
    `aanmelden_uiterlijk` en `keren_meedoen`: het maximale aantal keren dat een kandidaat over de jaren aan de selectie
    voor deze opleiding mag meedoen (landelijk hoogstens 3, de instelling kan minder kiezen; bron: Studiekeuze123,
    <https://www.studiekeuze123.nl/numerus-fixus/selectiepogingen>). Het voorbehoud van de weergave zegt dat ook, zodat
    het model het veld niet als aantal deelnames leest.
  - `doorstroom_mbo_hbo` en `doorstroom_bachelor_master`: aantal, aandeel en rang (van LCSK) per vervolgstudie.
  - `vergelijking`: alle aanbieders van één landelijke studie (een opleiding als naam, CROHO-code of
    studiecode; met een instelling eerst haar opleiding), per opleiding en vorm de eigen waarde naast de landelijke
    waarde van LCSK (`nse_oordeel` en `nse_oordeel_landelijk`, `doorstroom_jaar2_pct` en
    `doorstroom_jaar2_landelijk_pct`, `diploma_opleiding_pct` en `diploma_opleiding_landelijk_pct`) en
    `aantal_aanbieders` in die vorm. Op naam, zonder rang, top-n of gemiddelde; een instelling filtert niet maar staat
    onder `instelling` in het resultaat. `vergelijking` in het resultaat noemt de studie en de studiecode en telt per
    vorm de aanbieders en hoeveel daarvan elk cijfer hebben, zodat het antwoord zegt hoeveel er ontbreken.
- **Resultaat:** `rijen` (hooguit 15; `afgekapt` zegt hoeveel er zijn, de hele tabel staat onder `data_key`),
  `selectie` met de opgeloste aanroep, vaste `voorbehouden` per weergave (NSE-jaar en schaal, onzekerheid onder 30
  respondenten, dat `nse_respondenten` alleen bij het NSE-oordeel hoort en niets zegt over de omvang van het cohort of de
  zekerheid van doorstroom en rendement, 1cijferHO-jaar, wat de percentages betekenen, de SOI-rubriek, bij een sortering
  op een cijfer dat het een rangorde op één cijfer is en geen kwaliteitsoordeel, en alleen bij een sortering op het
  NSE-oordeel dat het aantal respondenten erbij hoort), `toolbeperkingen` (wat deze weergave weglaat in
  vaste woorden, als keuze van de tool en niet als gat in de bron: de landelijke thema's bij `opleidingen`, de thema's
  bij meer dan drie rijen), `bestand` (de app zet de tabel als CSV onder het antwoord, met de knop "Download data als
  CSV", die er met de instelling "Geavanceerd" staat; het model zegt dus niet dat het geen bestand kan geven), `koppelen` (BRIN en CROHO naar DUO en RIO) en `bron`
  met de verplichte bronregel van LCSK en het versienummer van de export. Afronden, sorteren en het landelijke oordeel
  doet de code; zie de verantwoording in `docs/databronnen.md` in de repository.
- **Niet uit deze tool:** aantallen studenten en eerstejaars (DUO: `get_maat`, `get_duo_data`), het
  wettelijk collegegeld (`get_collegegeld`), de accreditatie (`get_accreditatie`) en de aansluiting studie-baan (ROA).
  Een vaste zin in de voorbehouden van `opleidingen` en `studie` verwijst ernaar.
- **Geen cijfer:** voor een mbo-instelling of `soort_ho="mbo"` (vaste melding: alleen hbo en wo), voor een instelling
  die niet in de export staat, voor een onbekende studie, voor `opleidingen` zonder instelling, opleiding, plaats of
  numerus fixus, en voor een leeg veld in de bron (geen 0). Zonder sleutel, of als de export een andere vorm heeft, een
  bronfout.
- **Bronregel:** "Studiekeuzedatabase {versie} ({herkomst}), Landelijk Centrum Studiekeuze, export van {datum},
  opgehaald op {laaddatum}. Er is gebruik gemaakt van de data van Landelijk Centrum Studiekeuze.", met een link naar
  lcsk.nl/over-ons/studiekeuzedata-raadplegen (art. 4.1 en 4.2 van de leveringsvoorwaarden v25.1). De herkomst per
  weergave (`_HERKOMST`): `opleidingen` "NSE {jaar}; studieverloop uit 1cijferHO {jaar}, bewerkt door LCSK"; `studie`
  daarbij "arbeidsmarkt uit CBS-microdata en de NAE/HBO-monitor"; `toelating` "vooropleidingseisen uit de regeling
  (RATHO)"; `numerus_fixus` "capaciteit uit Studielink"; `doorstroom_mbo_hbo` "doorstroombestand mbo-hbo, bewerkt door
  LCSK"; `doorstroom_bachelor_master` zonder toevoeging. Onder het antwoord en op het dashboard zet de app de sha256
  van de geladen export erbij (", sha256 {12 tekens}" vóór de verplichte zin, `studiekeuze.met_hash`, uit de store);
  het toolresultaat zelf heeft geen hash. Een lege zoekslag (0 rijen, geen `data_key`) las niets en geeft geen
  bronregel, zodat de Studiekeuzedatabase één keer per beurt onder het antwoord staat, altijd met sha256.
- **Herkomst in de store:** `peilmoment` "versie {versie}, export van {datum}, opgehaald op {laaddatum}" plus de
  verplichte zin, en `bronhash` de sha256 van het ZIP-bestand: in het manifest, de logregel en de CSV-kop.
- **Snippet:** dezelfde functie van `onderwijsbronnen.skdb` met de opgeloste argumenten (`pakketaanroep`), op een
  export die de snippet zelf ophaalt met de eigen sleutel van de gebruiker. De kop noemt de export die de app las
  (versie, exportdatum, laaddatum en sha256), en de snippet print een waarschuwing als de export die hij leest een
  andere hash heeft.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `weergave` | enum, optioneel | `opleidingen` (standaard), `studie`, `toelating`, `numerus_fixus`, `doorstroom_mbo_hbo`, `doorstroom_bachelor_master`, `vergelijking` |
| `instelling` | string, optioneel | Naam, afkorting of BRIN-code van een hogeschool of universiteit |
| `opleiding` | string, optioneel | Naam, CROHO-code of studiecode; een naam zoekt op woordbegin (`ict` vindt `HBO-ICT`, niet `Conflict`) en wordt in elke weergave de landelijke studie waar hij bij hoort |
| `soort_ho` | enum, optioneel | `hbo` of `wo` |
| `graad` | enum, optioneel | `bachelor`, `master` of `associate degree` |
| `vorm` | enum, optioneel | `voltijd`, `deeltijd` of `duaal`; weglaten geeft elke vorm een eigen rij |
| `plaats` | string, optioneel | Bij `opleidingen`: plaats van het bezoekadres, alle instellingen met een vestiging daar; de keuze "Opleidingen met een vestiging in <plaats> (alle instellingen)" van de plaatskaart wordt dit filter |
| `mbo_opleiding` | string, optioneel | Bij `doorstroom_mbo_hbo`: naam (op woordbegin) of beroep_id van de mbo-4-opleiding |
| `alleen_numerus_fixus` | boolean, optioneel | Bij `opleidingen`: alleen opleidingen met een numerus fixus |
| `sorteer` | enum, optioneel | Bij `opleidingen`: `naam` (standaard) of aflopend op `oordeel` of `doorstroom_jaar2` |

---

## get_vacatures

De actuele openstaande vacatures landelijk of per provincie, en per bedrijfstak, uit CBS 83599NED (`tools/vacatures.py`; de lader `data/vacatures_cbs.py` is die van de dashboards). De eerste keus bij elke vacaturevraag.
Een stand: wat op de laatste dag van het kwartaal openstond, bij de bedrijfstak van de werkgever. Niet per gemeente of
arbeidsmarktregio, niet per beroep (daarvoor [get_ontstane_vacatures](#get_ontstane_vacatures)), niet per instelling
en zonder opleidingsniveau.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `provincie` | string | Provincienaam, bijv. `"Gelderland"`; ook `"Friesland"` voor Fryslân. `"Nederland"`, `"landelijk"` of `"NL"`, of weglaten: het landelijke cijfer |
| `sectie` | string | Optioneel: één SBI-sectie als letter of naam, bijv. `"Q"` of `"Gezondheids- en welzijnszorg"`. Zonder sectie: alle secties A t/m S |
| `gemeente` | string | Optioneel: een gemeente of woonplaats; de tool geeft de provincie waarin die ligt |
| `regio` | string | Optioneel: een arbeidsmarktregio, bijv. `"Rijk van Nijmegen"`; de tool geeft de provincie |

- **Resultaat:** `laatste_kwartaal` en `gemiddelde` (van de laatste 4 kwartalen) van de gekozen sectie of het totaal,
  elk met `periode` ("2026 3e kwartaal", "2025 4e kwartaal t/m 2026 3e kwartaal"), `vacatures` (een aantal; CBS
  publiceert duizendtallen met één decimaal (op honderdtallen)), `voorlopig` en `status` (`voorlopig`, `definitief` of `geen gegevens`). `bron` noemt CBS,
  de titel, de link naar de tabel in StatLine en de licentie (CC BY 4.0).
- **`rijen` en `data_key`:** het totaal plus de gekozen sectie of alle secties, per sectie het laatste kwartaal en het
  gemiddelde (`PROVINCIE`, `SECTIE`, `MAAT`, `Perioden`, `Periodestatus`, `VACATURES`); dezelfde tabel staat in de
  store, voor `query_data`, `create_plot`, de citaties, de snippet, herlaad en de CSV-export.
- **Geen gegevens:** een lege cel is `null`, nooit 0; een gemiddelde over een kwartaal zonder cijfer ook.
- **Landelijk:** zonder `provincie`, `gemeente` en `regio`, of met `provincie` `"Nederland"`, `"landelijk"` of
  `"NL"` (hoofdletters maken niet uit), geeft de tool de CBS-rij Nederland (NL01) in één aanroep, met dezelfde velden
  als een provincie; `provincie` is dan `"Nederland"` en de `data_key` bijv. `cbs:83599NED:vacatures:nederland:q`.
  "Nederland" is daarbij altijd het land, nooit de woonplaats Nederland (gemeente Steenwijkerland, Overijssel). Een
  `gemeente` of `regio` ernaast gaat voor: dan geldt de provincie daarvan.
- **Alleen provincie** (afspraak bij de bouw): met `gemeente` of `regio`, of een plaatsnaam als `provincie`
  (`"Arnhem"`), geeft de tool de provincie waarin die ligt en zegt in `plaatsniveau` dat de actuele bron tot provincie
  gaat. De ligging komt uit de CBS-indelingen van de app (`data/woonplaatsen.py`, `data/arbeidsmarktregio.py`): een
  regio over meer provincies krijgt die met de meeste van haar gemeenten (de andere staan erbij), een plaats die even
  vaak in twee provincies ligt (Velp) de vraag welke. Een onbekende plaats geeft een melding met de 12 provincies en
  de keuze landelijk.
- **Bronregel:** "CBS · Openstaande vacatures; SBI 2008, regio, laatste kwartaal 2026 3e kwartaal (83599NED), cijfers
  … voorlopig, opgehaald op …".

---

## get_ontstane_vacatures

De ontstane vacatures per jaar en beroep uit CBS 85081NED (`tools/vacatures.py`, lader
`data/vacatures_ontstaan.py`), landelijk. Een stroom: alle vacatures die in het jaar ontstonden, niet wat er openstaat.
Voor een vraag per beroep; voor een provincie of bedrijfstak [get_vacatures](#get_vacatures).

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `beroep` | string | Optioneel: een beroepsklasse of -segment van de BRC 2014 als code of naam, bijv. `"08"`, `"ICT beroepen"` of `"011"` |
| `niveau` | string | Optioneel, zonder `beroep`: `"segment"` (standaard) of `"klasse"`; met een klasse als `beroep` geeft `"klasse"` alleen die klasse |

- **Resultaat:** `jaren` (elk jaar met `status`: voorlopig of definitief) en `reeksen`: het totaal, dan het gekozen
  beroep (een klasse met haar segmenten) of alle beroepen op het niveau, elk met `per_jaar` (een aantal, `null` is geen
  gegevens). `telling` noemt de eenheid zoals de metadata van de tabel haar geeft ("x 1 000"); `landelijk` zegt dat er
  geen regio is. `bron` zoals bij `get_vacatures`.
- **`data_key`:** de tabel per beroep en jaar (`BEROEP`, `NIVEAU`, `KLASSE`, `Perioden`, `Periodestatus`,
  `ONTSTANE_VACATURES`); citaties per beroep en jaar, snippet, herlaad en CSV-export lopen mee.
- Een onbekend of dubbelzinnig beroep (een naamdeel dat bij meer beroepen past) geeft een melding met de klassen.

---

## get_uwv_vacatures

Archief: vacatures van UWV (Open Match) per provincie of gemeente en beroepencluster op de laatste peildatum,
16-05-2023 (`tools/arbeidsmarkt.py`). UWV maakt deze reeks niet meer; de actuele vacatures geven
[get_vacatures](#get_vacatures) en [get_ontstane_vacatures](#get_ontstane_vacatures). De tooltoelichting en de
systeemprompt sturen het model eerst daarheen; deze tool alleen bij een vraag naar mei 2023 of de oude momentopname. De
peildatum komt uit de data, niet uit tekst. Geen reeks, niet per instelling en zonder opleidingsniveau: UWV legt dat bij
vacatures niet vast.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `provincie` | string | Provincienaam, bijv. `"Utrecht"` |
| `gemeente` | string | Optioneel: een gemeente in die provincie, bijv. `"Amersfoort"` |
| `sector` | string | Optioneel: een onderwijssector uit `SECTOR_CLUSTER_MAP` (`data/arbeidsmarkt.py`); de beroepenclusters van die sector tellen mee |

- **Archiefmelding:** elk resultaat begint met `archief`: `peildatum` ("16-05-2023") en `melding` (UWV maakt deze reeks
  niet meer, met de verwijzing naar `get_vacatures` en `get_ontstane_vacatures`), uit code (`data/arbeidsmarkt.py`,
  `uwv_archief`). Een melding zonder cijfers (onbekende provincie, gemeente of sector) begint met dezelfde zin:
  "Archief (UWV Open Match, peildatum 16-05-2023): …".
- **Resultaat:** `peildatum`, `totaal_vacatures` en de 15 grootste beroepenclusters (`clusters_getoond` zegt het als
  er meer zijn).
- **Ouderdom**: `peildatum_ouderdom_maanden` (hele maanden van de peildatum tot nu) en `verouderd` (meer dan
  12 maanden, `VACATURES_VEROUDERD_MAANDEN`). Bij `verouderd` ook `ouderdom_toelichting`: hoe oud de peildatum is in
  woorden ("ruim 3 jaar"), dat UWV de dataset niet meer bijwerkt en dat de actuele kwartaalcijfers bij CBS (83599NED,
  `get_vacatures`) en UWV (Vacaturemarkt) staan. De systeemprompt laat het model die ouderdom dan noemen; de bronregel
  onder het antwoord noemt haar altijd ("peildatum 16 mei 2023, ruim 3 jaar oud").
- **Met `sector`** staan drie lagen apart: `uwv_broncijfer` (de ongewogen aantallen van UWV),
  `lokale_classificatie` (welke clusters bij de sector horen: een indeling van deze app, gemaakt met een taalmodel) en
  `gewogen_aandeel` (het sectorgetal; een cluster dat de sector met andere deelt, telt naar rato mee).
- **`toeschrijving`** (direct na `archief`): wie het getal maakte, in vaste woorden, want UWV deelt vacatures niet
  in sectoren in: het sectorgetal is een berekening van de app, geen UWV-cijfer. Met `sector` "eigen weging van
  de app op UWV Open Match, peildatum 16-05-2023", zonder een optelling van de app van de UWV-beroepenclusters. De
  bronregel en de antwoordcontrole (`toegeschreven_weging`) lezen het veld; een antwoord met het gewogen getal noemt in
  de eerste zin, of uit code direct erachter in dezelfde alinea, dat het een berekening van de app is
  (`agent/kernzinnen.py`).
- **`data_key`:** de tabel met alle beroepenclusters (`BEROEPENCLUSTER`, `VACATURES`), voor `query_data` en
  `create_plot`.
- Een onbekende provincie, gemeente of sector geeft een melding met de keuzes die wel bestaan.

---

## get_roa_benchmark

Cijfers van ROA (AIS 2030) als arbeidsmarkt-context (`tools/arbeidsmarkt.py`): de schoolverlatersinformatie (het
SIS-jaar van het geladen bestand, nu SIS 2025: werkloosheid, vast dienstverband, werk buiten de vakrichting; alleen
landelijk) en de prognose tot 2030 (landelijk, of per arbeidsmarktregio of provincie). Per opleidingsniveau (mbo 2-4,
bachelor, master), voor één ROA-categorie (voor het mbo ook een subsector of opleidingstype) of voor één
hbo/wo-onderdeel van DUO; niet per instelling.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `sector` | string | Optioneel: een ROA-categorie zoals de bron haar spelt. Voor Mbo2-4 een sector (`"Mbo4 - techniek en ict"`), subsector (`"Mbo4 - handel, ondernemerschap, transport en logistiek"`, ook per regio) of opleidingstype (`"Mbo4 - verpleegkunde en medische ondersteuning"`, alleen landelijk); voor bachelor en master een sector (`"Master - techniek en ict"`). Zonder sector alle mbo/hbo/wo-niveaus |
| `regio` | string | Optioneel: een arbeidsmarktregio (bijv. `"Midden-Utrecht"`) of provincie; zonder regio landelijk |
| `onderdeel` | string | Optioneel: een hbo/wo-onderdeel van DUO, bijv. `"GEDRAG_EN_MAATSCHAPPIJ"` (niet samen met `sector`). Geeft de ho-niveaus (bachelor, master) en `ho_opleiding`: de gekoppelde subsector of sector per niveau voor de regio, de opleidingstypen eronder (alleen landelijk) en meldingen over de koppeling |

- **Resultaat:** `editie`, `sis` (het SIS-jaar van het geladen bestand, bijv. `SIS 2025`), `versie`, `eenheden`,
  `regio`, `schoolverlaters` en `prognose_tot_2030` (tot dan heette `schoolverlaters` `schoolverlaters_sis_2024`).
- **De prognose** heeft per categorie de ITA-typering, de baanopeningen, de uitbreidingsvraag, de vervangingsvraag en
  de instroom van schoolverlaters tot 2030. Naast `aantal` en `typering` staan daar de percentages van de bron:
  `perc_werkgelegenheid_tot_2030` (kolom `totaal6jrperc`) en `perc_werkgelegenheid_per_jaar` (kolom
  `gemjaarlijksperc`); `eenheden` noemt hun eenheid ("% van de werkgelegenheid tot 2030", "… per jaar"). Per regio
  heeft ROA voor deze onderwerpen alleen die percentages en de typering, geen aantallen: voor `Mbo4 - handel, ondernemerschap, transport
  en logistiek` in Rijnmond een uitbreidingsvraag van 1%, een vervangingsvraag van 14% en een instroom van 34% van de
  werkgelegenheid tot 2030.
- **Met een regio** ook `regiotype` en per onderdeel `herkomst`. Heeft ROA voor die regio geen cijfers voor een
  onderdeel (de schoolverlaters zijn er alleen landelijk), dan staan daar de landelijke cijfers en zegt `terugval` dat,
  met het onderdeel in woorden: "ROA heeft voor Midden-Utrecht geen cijfers voor schoolverlaters (SIS 2025); daar staan
  de landelijke cijfers." De app zet die zin als vaste regel "**Regio:** …" onder het antwoord.
- **Met een `onderdeel` en een regio** heeft elk blok (niveau, gekoppelde subsector of sector, opleidingstype) zijn
  eigen `herkomst` en `terugval`. De regel onder het antwoord voegt ze samen en noemt per onderdeel de lagen waarin het
  landelijk is, en wat wel voor de regio is: "ROA heeft voor Groningen geen cijfers voor schoolverlaters (SIS 2025) per
  niveau, subsector en opleidingstype, en voor prognose tot 2030 per opleidingstype; daar staan de landelijke cijfers.
  ROA publiceert opleidingstypen niet per regio. Wel voor Groningen: prognose tot 2030 per niveau en subsector." Een
  losse blokzin die het model overschreef, valt uit het antwoord. Zo ook bij twee of meer mbo-resultaten in dezelfde
  regio met elk een andere `terugval`, zoals een opleidingstype (alleen landelijk) naast een subsector: één zin per
  laag in plaats van de zinnen naast elkaar.
- **Een naam voor meer regio's**: een provincie op haar eigen naam wordt de provincie (`Utrecht` →
  `provincie Utrecht`), een naam die ook een arbeidsmarktregio is wordt die regio (`Groningen`). Draagt een andere
  ROA-regio dezelfde naam als heel woord (`Midden-Utrecht`, `provincie Groningen`, `Noord-/Midden-/Zuid-Limburg`), dan
  noemt `aanname` de gekozen regio en de andere, met het argument om die op te vragen. Een volledige naam
  (`Midden-Utrecht`, `provincie Utrecht`) is eenduidig.
- **`data_key`:** de tabel met elk cijfer als rij (`ONDERDEEL`, `REGIO`, `OPLEIDING`, `INDICATOR`, `PERCENTAGE`,
  `AANTAL`, `TYPERING`, `PERC_WERKGELEGENHEID_TOT_2030`, `PERC_WERKGELEGENHEID_PER_JAAR`), voor `query_data` en
  `create_plot`.
- **Een mbo-subsector of -type**: een naam in meer lagen (`Mbo2 - techniek en ict` is sector, subsector en
  type; `Mbo4 - economie en administratie` subsector en type) leest de tool in de fijnste laag, met een regio in de
  fijnste die ROA per regio heeft. Een opleidingstype met een regio geeft de landelijke cijfers (`herkomst` Nederland
  voor beide onderdelen), `meldingen` met "Opleidingstype alleen landelijk: … niet voor Rijnmond." en een `terugval`
  die eindigt op "ROA publiceert opleidingstypen niet per regio."
- Een onbekende sector of regio geeft een melding met de keuzes die wel bestaan; bij een sector per mbo-niveau de
  sectoren, subsectoren en opleidingstypen, en de sectoren van bachelor en master.

---

## get_duo_data

Laadt een DUO open dataset. Retourneert kolomschema, voorbeeldwaarden en een `data_key` voor vervolgquery's.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `dataset_id` | string | CKAN package-naam, bijv. `"studentprognoses-mbo-v1"` |
| `resource` | integer \| string | Index of naam-substring van het bestand binnen de dataset (standaard: 0) |

!!! note
    De geladen data wordt gecached in de sessie. Roep `get_duo_data` eenmalig aan per dataset en gebruik daarna `query_data` voor gefilterde analyses.

**Studentenprognoses ho (`studentenprognoses-ho`).** Dit DUO-bestand staat niet in CKAN: `get_duo_data` laadt het
met de lader van `onderwijsbronnen.duo.studentenprognoses_ho` (de pagina "Aantallen en prognoses ho" en het nieuwste
`studentenprognoses-<jaar>.xlsx`, tabblad `i`). Er is één bestand (resource 0; een andere resource geeft een
foutmelding). De tabel heeft per hbo- en wo-instelling en jaar `TELLING_OF_PROGNOSE` (`Telling` 2018-2025, `Prognose`
2026-2039) naast de aantallen. Het resultaat heeft een blok `prognose`: bron, `peilmoment` (peildatum 1 oktober 2025,
gepubliceerd 29-04-2026), `teljaren`, `prognosejaren`, `referentieraming` (RR2026), `prognoseversie`, `beperking`,
`noot` (een prognose is geen telling), `onderdrukking`, `licentie` en wat het antwoord noemt (`antwoord`). `query_data`
rondt prognoses af op hele personen en zet de noot in `databewerking`; de CSV-export en de bronregel dragen haar ook.
Zie `docs/databronnen.md` in de repository, "DUO — studentenprognoses hbo en wo per instelling".

---

## query_data

Filtert, groepeert en aggregeert rijen uit gecachede data. Werkt voor alle databronnen na het ophalen (CBS, RIO, DUO) en voor resultaten van `run_analysis`.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | Sleutel uit een eerdere tool-aanroep, bijv. `duo:123:0`, `cbs:85423NED` |
| `filters` | object | Kolomfilters met operators: `{"Jaar": {"gte": "2020"}}`, of exact: `{"Leerweg": "Voltijd"}` |
| `columns` | array | Alleen deze kolommen teruggeven |
| `max_rows` | integer | Maximaal aantal rijen (standaard: 500) |
| `group_by` | array | Groeperen op deze kolommen |
| `aggregate` | object | Aggregatiefuncties per kolom, bijv. `{"Aantal": "sum"}`: `sum`, `mean`, `weighted_mean`, `count`, `nunique`, `size`, `min`, `max` |
| `weights` | object | Alleen bij `weighted_mean`: per kolom de gewichtskolom, bijv. `{"nse_algemeen": "nse_respondenten"}` |

`weighted_mean` rekent per groep som(waarde × gewicht) / som(gewicht), over de rijen met een waarde én een gewicht
. Een rij met een lege, onleesbare of onderdrukte waarde of gewicht telt in teller en noemer niet mee; de
`databewerking` noemt per kolom hoeveel rijen. Een groep zonder zo'n rij, of met gewichtssom 0, krijgt null, nooit 0.
Een gewicht moet een bestaande, numerieke kolom zonder negatieve waarden zijn en niet in `group_by` staan; zonder
gewicht weigert de tool, en de app kiest nooit zelf een gewicht. Zo aggregeer je een bron eerst per instelling
(`group_by` op de sleutel, `weighted_mean` voor scores en percentages, `sum` voor aantallen) en koppel je die uitkomst
daarna met `koppel_data`.

---

## dataset_profiel

Het profiel van een geladen tabel: per kolom het type, waar hij op lijkt (`identificatie`, `jaar`,
`schooljaar`, `geocode`, `categorie`, `getal`, `datum`, `tekst`), lege en unieke cellen, bereik en kwartielen
(meetkolommen) of de vaakste waarden, plus `dubbele_rijen_pct` en `kandidaat_sleutels`: de kleinste
kolomcombinaties (tot drie kolommen) die elke rij apart aanwijzen. `korrel` zegt het in woorden.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | Key uit een laad- of filterstap |

Pure pandas (`tools/profiel.py`), één keer per key berekend en onthouden zolang dezelfde data onder die key
staat; op een afgekapte pagina (`volledig: false`) is het een profiel van de pagina, met waarschuwing.

Het model roept dit aan vóór een som of telling over een tabel waarvan het model de korrel niet zeker weet. Een som over
een kolom buiten de korrel telt dubbel (totaalrijen naast onderdelen, meerdere resources in één bestand).

---

## relatie

Relatielaag: wat hangt aan wat tussen CBS, DUO, RIO en de Studiekeuzedatabase, uit bestaande kennis en
zonder model (`tools/relaties.py`). De sleutels die bronnen delen staan in het pakket, `onderwijsbronnen.sleutels`
(`_kern/sleutels.py`): `brin`, `vestiging` (BRIN plus twee cijfers), `bestuur`, `croho`, `crebo`, `opleidingseenheid`,
`aangeboden_opleiding`, `gemeente`, `provincie`, `arbeidsmarktregio`, `schooljaar`, `soi`, `roa_opleidingstype` en de
namen `instellingsnaam` en `gemeentenaam`, elk met de kolomnamen waaronder hij voorkomt en een pure vertaling van de
waarden (`GM0344` ↔ `344`, `PV26` ↔ `Utrecht`, `2021SJ00` ↔ `2021` ↔ `2021/2022`, `30020.0` ↔ `30020`,
`="00008"` ↔ `00008`). Dezelfde lijst geeft de catalogus per dataset (`koppelbaar_via` in `search_catalog` en
`dataset_details`, alleen de codes) en het datasetcontract (`join_sleutels`); `relatie` heeft geen eigen lijst meer.
Een naam is een zwakke sleutel (`op_naam`): `relatie` noemt hem wel, maar elke sleutelkolom en koppelkandidaat op
een naam draagt `waarschuwing` (spelling verschilt per bron, een fusie of naamswijziging breekt de naam; koppel liever
op een code en controleer anders de rijen zonder match). De kolom
`ERKENDEOPLEIDINGSCODE` (RIO, DUO) draagt in het ho de CROHO-code en in het mbo de crebo-code: `relatie` noemt hem als
beide, de catalogus versmalt hem naar de sector van de dataset. `DIPLOMAJAAR` is geen schooljaar (CH-41). Een CBS-regiokolom (`RegioS`, `Regiokenmerken`) wordt aan de waarden herkend: de kolom mengt Nederland, landsdelen,
provincies, COROP-gebieden en gemeenten, en geldt als gemeente- of provinciesleutel zodra minstens de helft van de
waarden een `GM`- of `PV`-code is. De overige regio's tellen niet mee in `uniek`, `dekking` en `overlap`.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | De tabel |
| `andere_key` | string | Optioneel: de tabel om mee te koppelen |

Met één key: per sleutelkolom `koppelt_aan` (register, gebiedsindeling, RIO), `basis` (`handmatig`),
`confidence` (1.0 voor codes met vaste vertaling, 0.8 voor namen) en `dekking` (hoeveel waarden het
instellingsregister, de arbeidsmarktregio-indeling of de provinciecodes kennen). Met twee keys ook
`koppelingen`: de kolomparen met dezelfde sleutel, `type` (one_to_one … many_to_many) en `overlap` van de
genormaliseerde waarden, en bij minstens één kandidaat de vaste `koppelregel`: koppel met `koppel_data`,
niet met een eigen `merge` of `how="left"` in `run_analysis`; een rij zonder match houdt een leeg veld met uitleg,
nooit 0, en geen `dropna` of inner join. De tool koppelt niets; de kandidaten staan in het log
(`RELATIE kandidaten=…`, zonder waarden) en de koppeling zelf is de volgende stap, `koppel_data`. Het model vraagt
`relatie` niet vóór elke koppeling: met een gedeelde sleutel uit `koppelbaar_via` koppelt het direct, en `relatie` is
het herstel na een mislukte koppeling of om te zien hoe sleutelwaarden vertalen. Zo kost een koppeling met bekende
sleutels geen extra modelronde.

---

## koppel_data

Koppelt twee geladen tabellen in code (`tools/koppel.py`): het model kiest de twee keys en de sleutels, de code
koppelt. Een koppeling die het model zelf in `run_analysis` schreef, verloor rijen (een draaitabel met `dropna=True`,
een filter op een lege score vóór de koppeling, `how="left"` vanuit de verkeerde kant; reaudit A02/A03).

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | De eerste tabel |
| `andere_key` | string | De tweede tabel |
| `sleutels` | array | Sleutelnamen die beide tabellen dragen (`koppelbaar_via` of `relatie`), bijv. `["brin", "croho"]` |
| `kolommen_links` | object | Optioneel: sleutel → kolom, als een sleutel in de eerste tabel in meer kolommen staat |
| `kolommen_rechts` | object | Optioneel: hetzelfde voor de tweede tabel |

De kolommen per sleutel komen uit dezelfde herkenning als bij `relatie` (`relaties.sleutelkolommen`). Heeft een tabel
de sleutel niet, of staat hij in meer kolommen zonder opgave, dan is de uitkomst een `melding` met de `kandidaten` en
komt er niets in de store; ontbreekt de sleutel, dan noemt de melding `relatie(data_key, andere_key)` als volgende
stap. Eén uitzondering: staat de sleutel in een bronkolom en haar labelkolom
(`STUDIEJAAR` en `STUDIEJAAR_LABEL` bij DUO-ho) en geven ze na normalisatie in elke rij dezelfde waarde (leeg is gelijk
aan leeg, 2021 = 2021/2022), dan kiest de code zelf de bronkolom. Twee bronkolommen (`INSTELLINGSCODE` en
`INSTELLINGSCODE_ACTUEEL`) blijven een keuze, ook als hun waarden nu gelijk zijn. De koppeling is een outer join over de vereniging van de genormaliseerde sleutelwaarden
(`30020.0` = `30020`, `2021SJ00` = `2021`): elke rij van beide tabellen blijft, ook een rij met een lege of onleesbare
sleutel (die kan niet matchen en telt in `zonder_sleutel`). Een rij zonder match houdt lege cellen voor de andere kant,
nooit 0. Vooraan staan de sleutels in hun genormaliseerde vorm en `koppelstatus`: `beide`, `alleen <bron A>` of
`alleen <bron B>` (het label is de bron in hoofdletters, bij twee tabellen van dezelfde bron de key). Een kolomnaam die
botst (met een sleutel, met `koppelstatus` of met een kolom van de andere tabel) krijgt het label ervoor, bijv.
`SKDB_brin` (zo vaak als nodig om uniek te zijn). Ketenen kan: het resultaat is een gewone key, en daarin kiest
`koppel_data` voor een sleutel vanzelf de genormaliseerde kolom vooraan.

De koppeling draait in het serverproces, niet in de sandbox van `run_analysis`. Daarom telt de code eerst, per kant
het aantal rijen per sleutelwaarde, en koppelt pas daarna.

Veel-op-veel (n:m) gaat nooit door: heeft minstens één gedeelde sleutelwaarde aan beide kanten meer dan één
rij, dan is de uitkomst een `melding` ("Er is niets gekoppeld") en komt er niets in de store, ook bij een kleine
koppeling en vóór de grenzen hieronder. Een meting gaf geen enkele zinnige n:m-koppeling: elke rij van de ene kant
komt dan naast elke rij van de andere. Rijen met een lege sleutel tellen niet mee. De melding geeft
`verwachte_rijen`, `nm_waarden` (zoveel gedeelde waarden zijn n:m) en per kant `korrel_kolommen`: de kolommen die
samen met de sleutels elke rij van die kant uniek maken. De zoeker neemt eerst kolommen met een sleutel die beide
tabellen dragen, dan de andere kolommen; een getal zonder sleutel (een aantal, een meetwaarde) pas als laatste. Hij is
exact voor één en twee kolommen en daarna gulzig (hooguit 8 kolommen, achteraf gesnoeid), deterministisch en lineair
in de rijen. Draagt een korrelkolom aan beide kanten dezelfde nog niet gebruikte sleutel, dan zegt de melding "Koppel
ook op {sleutel}" (met de sleutels en de vraag met `relatie` te controleren dat de kolommen hetzelfde betekenen) en
telt na of dat de n:m oplost. Anders, of als rijen volledig gelijk zijn, raadt ze aan eerst een kant naar de sleutel
te aggregeren met `query_data` (`group_by`, som), en bij een CBS-tabel de andere dimensies op hun totaalcode te zetten.

Boven `MAX_RIJEN` (200.000; per gedeelde sleutelwaarde links × rechts, plus de rijen zonder match of zonder sleutel)
gaat een koppeling ook niet door: de uitkomst is een `melding` met `verwachte_rijen` en `korrel`, met het advies op
meer sleutels te koppelen of een tabel eerst met `query_data` kleiner te maken, en er komt niets in de store. Ook een
brede koppeling onder die grens kan te groot zijn, dus telt de code ook de cellen (rijen × kolommen van het resultaat:
beide tabellen, de sleutels één keer, plus `koppelstatus` en bij SKDB naast DUO `onzeker`). Boven `MAX_CELLEN` (5.000.000, zo'n 335 MB aan tekstcellen,
onder de storegrens van 512 MB) volgt dezelfde `melding`, met ook `verwachte_cellen` en het advies alleen de nodige
kolommen te houden (`columns` in `query_data`). Zijn beide grenzen overschreden, dan noemt de melding de rijgrens.

Het resultaat is een nieuwe key (`koppel:<hash>`, deterministisch: de hash gaat over beide tabellen en de gekozen
kolommen) met `rijen` (begrensd zoals bij `run_analysis`),
`telling` per status, `uniek` (unieke sleutelwaarden per kant en samen), `kolommen` (de gebruikte kolom per kant),
`toelichting` per status (wat een rij zonder match betekent: andere bron of andere afbakening), `kardinaliteit`
(`1:1`, `n:1` of `1:n`, links eerst, op de gedeelde sleutelwaarden: een per-instellingtabel tegen het register is
`n:1`) en `korrel`: per kant `one` of `many` over alle rijen en de koppeling (`one_to_many` …). Is geen enkele rij
`beide` (lege overlap), dan noemt de `waarschuwing` `relatie(data_key, andere_key)` als volgende stap; de rijen blijven
staan. Bij `many` staat er een `waarschuwing`: een
waarde van de andere kant staat dan per rij herhaald en telt niet zonder meer op (zie `dataset_profiel`). Een
naamsleutel draagt de naamwaarschuwing van `relatie`.

**Een SKDB-rij zonder DUO-rij (`tools/opvolger.py`).** De Studiekeuzedatabase toont het komende studiejaar,
DUO het vorige; een nieuwe opleiding staat eerst alleen in de SKDB. Koppelt `koppel_data` een SKDB-tabel en een
DUO-tabel op precies `brin` en `croho` (geen van beide zelf een koppeling), dan bepaalt de code per SKDB-rij zonder
DUO-rij de reden uit de onderwijslicenties van RIO (`onderwijsbronnen.rio.licenties`), op de DUO-peildatum (1 oktober
van het laatste studiejaar in de DUO-tabel) en vandaag:

1. Begint de licentie van die brin + CROHO die vandaag geldt ná de peildatum (en heeft de CROHO daar geen oudere
   licentie), dan is de reden "nieuw per <begindatum>, nog niet in DUO <jaar>".
2. Voorgangers zijn licenties van dezelfde brin die op de peildatum golden en vandaag niet meer, in hetzelfde
   `onderdeel` (TECHNIEK, …), met als einddatum de begindatum van de nieuwe. Ze staan erbij met hun CROHO, de naam en
   het aantal uit de DUO-tabel (alleen bij precies één DUO-rij in het laatste jaar met één `AANTAL…`-kolom; anders het
   aantal rijen). Ze worden genoemd, nooit opgeteld: bij Avans is Informatica (34479) de voorganger van HBO-ICT
   (30020), Technische Informatica (34475) loopt door en staat apart in de SKDB.
3. Anders blijft het "geen DUO-rij", zoals voorheen.

Geeft RIO minstens één opvolger, dan krijgt de koppeling de kolom `koppelreden` na `koppelstatus` ("nieuw per …" of
"geen DUO-rij" bij `alleen SKDB`, leeg bij de andere rijen), het resultaat `opvolgers` (per rij `brin`, `croho`,
`reden`, `voorgangers` en een vaste `tekst`) en de `toelichting` van `alleen SKDB` een zin dat zo'n rij nieuw is, niet
ontbrekend, en dat de voorgangers niet bij de nieuwe opleiding opgeteld worden. De `telling` verandert niet. Zonder
opvolger blijft de koppeling zoals ze was. Een storing bij RIO breekt de koppeling niet: de rijen houden "geen
DUO-rij" en de `waarschuwing` zegt voor welke instellingen het niet is nagegaan. Kosten: per instelling twee
licentielijsten en één aanroep per licentie die tussen de twee dagen wisselt (bij Avans zes), een dag in de cache;
boven 10 instellingen met een SKDB-rij zonder DUO-rij vraagt de koppeling RIO niets, zoals bij de fusieregels.

**Onzeker en per graad, in code (`tools/koppel_skdb.py`).** Bij dezelfde koppeling (SKDB naast DUO op `brin` en `croho`)
telt de code ook wat het model eerder zelf telde. Heeft de SKDB-kant een NSE-cijfer (`nse_oordeel` of een thema), dan krijgt de
koppeling de kolom `onzeker` (na `koppelstatus` en een eventuele `koppelreden`): `true` bij een SKDB-rij met minder dan
30 NSE-respondenten of zonder bekend aantal terwijl er een cijfer is, `false` bij een andere SKDB-rij, leeg bij een rij
`alleen DUO`. Het is dezelfde regel als `nse_onzeker` bij `get_studiekeuze` (`studiekeuze.is_onzeker`,
`MIN_RESPONDENTEN`); een aantal als 28.0 telt als 28. Het resultaat heeft `niet_gekoppeld_per_graad`: de rijen
`alleen SKDB` per `graad` (`bachelor`, `master`, `associate degree`, een andere waarde in kleine letters, zonder graad
`onbekend`), samen precies de `telling` van `alleen SKDB`. De `toelichting` van `beide` en `alleen SKDB` zegt de vlag en
die aantallen over te nemen en niet zelf te tellen. Heeft de SKDB-tabel zelf al een kolom `onzeker`, dan blijft die
staan. Dat geldt ook bij een koppeling op alleen `croho`, mits beide kanten uit één BRIN bestaan: elke kolom met de
sleutel brin (de SKDB-kolom `brin`, bij DUO `INSTELLINGSCODE_ACTUEEL`) heeft in elke rij dezelfde BRIN, aan beide kanten
dezelfde. Twee tabellen die al tot één instelling zijn begrensd, krijgen zo dezelfde waarborgen als op `brin` en
`croho`. Over meer dan één BRIN, met een lege brin-cel of zonder brin-kolom krijgt een koppeling op alleen `croho` geen
van beide, en de opvolgers uit RIO (`koppelreden`) blijven bij `brin` en `croho`. Andere koppelingen krijgen geen van
beide.

**Alle opleidingen: per graad, met score, en alleen DUO met reden.** Dezelfde koppeling telt ook de rijen
`beide` per graad in `gekoppeld_per_graad`. Elke graad in `gekoppeld_per_graad` en `niet_gekoppeld_per_graad` is een
object met `rijen`, `met_score` (rijen met een NSE-cijfer: `nse_oordeel` of een thema) en `onzeker` (dezelfde regel als
de kolom `onzeker`, ook als de SKDB-tabel een eigen kolom met die naam heeft), bijv. bij HU `"master": {"rijen": 29,
"met_score": 27, "onzeker": 0}`; zonder NSE-cijfer in de SKDB-tabel alleen `rijen`. Een rij met `onzeker: true` telt
gewoon mee. De rijen `alleen DUO` staan in `alleen_duo`: `rijen` (het aantal) en `opleidingen` (per `brin` en `croho`
één keer, met een vaste `reden`: "alleen in DUO: de Studiekeuzedatabase heeft geen opleiding met deze brin en croho"),
hooguit 50 opleidingen, de rest geteld in `niet_getoond`. Samen tellen `gekoppeld_per_graad`,
`niet_gekoppeld_per_graad` en `alleen_duo` op tot alle rijen van de koppeling. De `toelichting` van `beide` (en de
tooltekst) zegt bij een vraag naar alle opleidingen één tabel per graad te tonen (een graad zonder DUO-rij met score,
zoals master, ook), daarna de rijen zonder match met hun reden, onzekere rijen met label en niet weggelaten, en de
graad niet te vernauwen zonder dat de gebruiker erom vroeg. Koppelen op alleen `croho` krijgt deze velden nog niet
. De velden zijn alleen in het toolresultaat; de koppeling krijgt geen nieuwe kolommen.

De key is afgeleid van de eerste tabel en rust op beide (`gelezen`): de herkomst en de CSV-kop noemen beide bronnen,
bij de Studiekeuzedatabase met de verplichte zin van LCSK, en de CSV-knop staat eronder zoals bij
`run_analysis`. `query_data`, `run_analysis` en `create_plot` werken op de key als op elke afgeleide key. Na een
herstart komt een koppeling niet vanzelf terug (haar recept is niet herlaadbaar) en een snippet op haar key toont de
rijen als kopie: `koppel_data` heeft nog geen eigen snippet.

---

## compute_kpi

Berekent één KPI-waarde deterministisch in code over data die al in de store staat, zodat het model zelf geen verschillen of percentages hoeft uit te rekenen. Het model neemt de teruggegeven `value` en `trend` letterlijk over.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | Sleutel van een `query_data`-resultaat |
| `value_column` | string | Kolom met de numerieke waarden |
| `metric` | string | `last`, `first`, `sum`, `mean`, `min`, `max`, `delta` (laatste − eerste), `pct_change` (procentuele verandering eerste → laatste) of `index` (laatste waarde met eerste = 100), `max_drop` of `max_rise` (grootste daling of stijging tussen twee opeenvolgende rijen; het antwoord noemt in `tussen` welke twee). Op een percentagekolom (naam eindigt op `_pct`, `%` in de naam, of CBS-eenheid `%`) is de uitkomst van `delta`, `max_drop` en `max_rise` een verschil tussen percentages: `value` noemt de eenheid (`"+10 procentpunt"`), `raw` blijft het getal, en `let_op` verwijst voor een procentuele stijging naar `pct_change` of `max_rise` op de telkolom |
| `sort_column` | string | Optioneel: kolom om op te sorteren voor `last`/`first`/`delta`/`pct_change`/`index`/`max_drop`/`max_rise`, bijv. `STUDIEJAAR`. Zonder deze kolom telt de rijvolgorde. |
| `label` | string | Label van de KPI, bijv. "Voltijd 2025/26" |
| `van` | integer | Optioneel: eerste startjaar (inclusief), bijv. `2015`; werkt op `sort_column`. Een schooljaar in de notatie van de bron (`2015SJ00`, `STUDIEJAAR` 2015) of een eigen kolom met gehele jaartallen, ook bij CBS-data; een CBS-kalenderjaar (`2015JJ00`) is geen schooljaar en valt af |
| `tot` | integer | Optioneel: laatste startjaar (inclusief), bijv. `2024`; zie `van` |

---

## run_analysis

Voert pandas/numpy-code uit op eerder opgehaalde data, in een apart, afgeschermd proces.

**Uit te zetten.** Met `RUN_ANALYSIS_ENABLED=false` staat de tool niet in de toolset en noemt de systeemprompt haar niet;
een aanroep (ook een rapportfiguur die uit een script kwam) krijgt een vaste weigering, zonder kindproces. Zet haar uit
zodra instellingsdata meedoet, of laat de scripts in een aparte runner draaien: zie
[Isolatie van run_analysis](sandbox-isolatie.md).

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `code` | string | Python-code (pandas, numpy, plotly express beschikbaar) |
| `data_key` | string | Optionele data_key — het bijbehorende DataFrame is beschikbaar als `df` |

**Grafiekregels voor een eigen figuur.** Een figuur in `figure` krijgt dezelfde regels als `create_plot`, na de
leesbare titels (`tools/grafiekregels.py`): een staafgrafiek met een waardeas zonder nul (`yaxis.range=[100, 200]`)
wordt naar een range met nul gezet; een lijn met een as die niet bij 0 begint, krijgt "(as begint niet bij 0)" in de
astitel; `barmode="overlay"` met dekkende staven wordt `group`. Een tweede y-as op hetzelfde plotvlak (`yaxis2`,
`overlaying`) weigert de tool: dan komt er geen figuur, en het toolresultaat zegt onder `grafiek` "Maak twee grafieken
naast elkaar: twee figuren, of één figuur met subplots onder elkaar". Subplots onder of naast elkaar mogen. Wat de
regels veranderden, staat onder `grafiek` in het toolresultaat en als noot onder de figuur (`layout.meta.figuurnoten`).
Een eigen figuur weet niet per punt welke waarde een onderdrukte cel bevat: rust ze op data met onderdrukte cellen, dan
zegt de noot "ondergrens niet per punt bekend".

Een AST-controle weigert vooraf onder meer imports, namen met `__`, privé-attributen (`_naam`), functies die een
module laden (`import_optional_dependency`), functies die een attribuut op naam ophalen (`attrgetter`), objecten uit
bytes (`pd.read_pickle`, `np.load`), `as_strided`, `exec`, `eval` en `open`, en een `merge`, `join`
of `concat` die tabellen van twee of meer keys samenvoegt (`df` plus `store_get`, of twee keer `store_get`, ook via
tussenliggende namen). Die melding noemt de keys, `relatie` en `koppel_data`. Het is een patroonwacht: `map`,
`isin` of een opzoeking in een dict over twee keys ziet ze niet. Het script draait daarna in een eigen proces zonder geheimen, netwerk of schrijfrechten, met limieten op CPU-tijd en geheugen en een time-out van 10 seconden; daar is alleen een vaste lijst te importeren (pandas, numpy, plotly, hun afhankelijkheden en een paar rekenmodules uit de stdlib); andere bibliotheken, ook uit de stdlib (zoals lxml, cffi en Tcl via `tkinter`), C-code uit een ander bestand dan dat op de plek van de modulenaam in pandas of numpy, subinterpreters, functies die een ander proces aanwijzen, ontpickelen en tracers zijn er niet te gebruiken. Beschikbare namen: `pd`, `np`, `math`, `px`, `go`, `df` en `store_get`, en een handvol builtins (zonder `type`). De afscherming is geen beveiligingsgrens: het model kan willekeurige Python laten uitvoeren binnen de sandbox.

Leest het script een tabel van de Studiekeuzedatabase (een `skdb:`-key of een selectie daarop) en maakt het een
rangorde, top-lijst of gemiddelde (`rank`, `mean`, `median`, `np.average`, `describe`, `nlargest`, `nsmallest`,
`idxmax`, `idxmin`, `sorted(...)`, ook als tekst in `agg`; `sort_values` met `head`, `tail` of `iloc[...]`; een rang
via `(allv > h).sum() + 1`; een som gedeeld door een aantal; de volledige lijst staat in `docs/databronnen.md`), dan
komt het resultaat met een vaste melding onder `lcsk`: geen eigen rangorde, top-lijst of gemiddelde op LCSK-cijfers
(art. 5 van de leveringsvoorwaarden), en de verwijzing naar `get_studiekeuze` met weergave `vergelijking`. De melding
blokkeert niet: een script met `mean` of `head` kan ook iets anders doen. Alleen filteren of één rij kiezen geeft geen
melding.

De 10 seconden gelden per script, niet voor de hele aanroep. Na het script volgen de afhankelijkheidstoets (het script
nog twee keer, op verstoorde invoer, elk met dezelfde time-out) en de terugrekencontrole. De hele aanroep heeft geen
eigen time-out: de terugrekencontrole stopt pas bij een stop van de gebruiker of bij de tijdsgrens van de run
(`RUN_TIMEOUT_S`, standaard 300 seconden). Een test bewaakt dat `run_analysis` en `compute_kpi` op vijf DUO-jaarbestanden met hun
totaalbestanden, terugrekencontrole inbegrepen, binnen 10 seconden klaar zijn. Dat geldt ook voor de hele aanroep van
`run_analysis` met een script dat alle vijf jaarbestanden, hun totaalbestanden en selecties leest (15 tabellen,
±450.000 rijen), afhankelijkheidstoets en terugrekencontrole inbegrepen; ook dat bewaakt een test. Daarvoor leest de
afhankelijkheidstoets de getallen van een invoertabel per unieke waarde per kolom, niet uit de hele tabel, en een
tabel die als `df` en via `store_get` meegaat één keer; de toets en de terugrekencontrole lopen tegelijk.

---

## create_plot

Maakt een interactieve Plotly-grafiek.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `chart_type` | string | `"auto"`, `"bar"`, `"line"`, `"scatter"`, `"pie"`, `"histogram"` of `"sankey"` |
| `x` | string | Veldnaam voor de x-as (of labels bij pie); verplicht, behalve bij sankey |
| `y` | string | Veldnaam voor de y-as (of waarden bij pie); verplicht, behalve bij sankey |
| `source`, `target`, `value` | string | Alleen bij sankey: de kolommen van herkomst, bestemming en aantal per stroom |
| `color` | string | Alleen bij sankey, optioneel: de kolom waarnaar de stromen gekleurd worden |
| `title` | string | Titel van de grafiek |
| `data_key` | string | Data_key van eerder opgehaalde data (optioneel, alternatief voor `data`) |
| `data` | array | Lijst van datarijen als objecten (optioneel, alternatief voor `data_key`) |
| `color_by` | string | Veldnaam voor groepering (optioneel) |

**Sankey.** Voor stromen van een herkomst naar een bestemming (doorstroom mbo → hbo, bachelor → master). De
knopen zijn de unieke herkomsten en bestemmingen, elk van groot naar klein; een rij met aantal 0 of leeg tekent geen
stroom, en het toolbericht zegt hoeveel rijen dat waren. Boven 40 knopen komt er geen figuur, maar een melding om te
filteren of te groeperen. De hover toont het aantal, en bij een herkomst met meer stromen het aandeel van die stroom.

**Volgorde van staven.** Een staafgrafiek over één meetwaarde staat aflopend op waarde; een categorie met 0 of zonder
waarde staat dan niet in de grafiek maar in het toolbericht. Categorieën met een eigen volgorde (jaren,
leeftijdsgroepen) en gegroepeerde staven blijven zoals ze zijn. Een tabel van de Studiekeuzedatabase, of een selectie
daarop, is geen ranglijst (art. 5 van de voorwaarden van LCSK): de staven houden de volgorde van de rijen, een rij
zonder waarde is een lege staaf, en het toolbericht noemt haar en zegt dat de grafiek niet op waarde staat.

**Eerlijke grafiekregels.** Elke figuur gaat na het tekenen door `tools/grafiekregels.py`: staven hebben nul op
de waardeas, er is geen tweede y-as op één plotvlak, een lijn met een as die niet bij 0 begint draagt dat in de
astitel, en staven staan alleen over elkaar (`overlay`) als ze doorschijnend zijn. Een eigen figuur uit `run_analysis`
krijgt dezelfde controle (zie daar).

**Vaste kleuren.** Met `color_by` krijgt elke reeks een kleur op basis van haar code (BRIN, bron, sector), niet
van haar plek in de volgorde (`reekskleuren` in `tools/plot.py`): dezelfde instelling heeft in elk antwoord dezelfde
kleur, ook als de reeksen anders staan. Twee codes met dezelfde voorkeur krijgen verschillende kleuren, in de volgorde
van de codes zelf. De accentkleur (Npuls-blauw `#3D68EC`) blijft voor een grafiek met één reeks en voor de eigen
instelling die `highlight` uitlicht; de andere reeksen zijn dan grijs (`#808080`). Het palet is `#D55E00`, `#009E73`,
`#A855F7`, `#B8860B`, `#1F8FA6` en `#D14B8F`: elke kleur haalt 3:1 contrast (WCAG 2.2 AA, 1.4.11) op het lichte
(`#FFFFFF`, `#F9FAFB`) en het donkere thema (`#1E293B`, `#111827`); `tests/test_grafiekregels.py` meet het.

**Ondergrens per punt.** Kent de bron van de `data_key` per rij haar onderdrukte cellen (DUO -1, CBS '.'; ook
een groepstotaal van `query_data`), dan krijgt elk punt waarvan de waarde in `y` zo'n cel bevat een open, grotere
marker (lijn) of arcering (staaf), "≥" voor zijn waardelabel en in de hover "ten minste 1.234 (onderdrukte cellen)".
Vorm en tekst, niet alleen kleur. De exportrijen in `layout.meta.data` krijgen de kolom `ondergrens` (`ja`/`nee`, per
rij: valt er een onderdrukte cel in), `layout.meta.ondergrens_rijen` noemt de rijen van de punten, en de tabel onder de
grafiek toont zo'n waarde als "≥ 1.234". In afdruk en rapport staat de bronregel met "ten minste" ín de figuur
(`layout.meta.bronregel`); op het scherm in de chat niet.

**Trendbreuken.** Op een tijdas krijgt elke breuk binnen de getekende jaren een gestippelde verticale lijn met
een label (`tools/trendbreuken.py`): een CBS-definitiebreuk uit de tabeltoelichting (`cbs_meta.metadata`,
methodiek.definitiebreuken; het jaar uit de passage, "vanaf 2016/'17") en een fusie binnen een DUO-reeks uit de vaste
fusieregel van de selectie (`KeyMeta.fusies`), met de voorganger in het label en de lijn bij het eerste jaar dat
DUO na de fusie telde. Een breuk telt als ze na het eerste en uiterlijk op het laatste getekende jaar valt; een breuk
daarbuiten krijgt geen lijn. Elke lijn staat met bron en letterlijke passage in `layout.meta.trendbreuken`, als noot
onder de figuur en als `#`-regel boven de CSV. Een passage zonder jaar gaat alleen in de noot, een passage over
voorlopige of definitieve cijfers is geen breuk. Op een smal scherm (tot 480 px in de chat, tot 640 px in het rapport)
gaat het label uit de figuur; de noot eronder blijft.

**Indeling in de titel.** Staan op de categorie-as de groepen van een indeling, dan noemt de titel die
indeling en de bron, uit de metadata van de `data_key` en niet uit het model: "per sector (DUO)" bij de DUO-kolommen
`ONDERDEEL` (ho) en `HOOFDGROEP NAAM` (mbo), "per studierichting (CBS)" bij een CBS-dimensie op studie- of
opleidingsrichting of sector (de titel uit `kolomtitels`). Wat de titel van het model al noemt, komt er niet nog eens
bij. Dezelfde woorden staan in `layout.meta.indeling`, als regel `indeling: …` boven de CSV en in de bronregel onder de
rapportfiguur (`tools/indeling.py`). Een grafiek zonder `data_key`, of op jaren, regio's of een andere kolom, houdt
haar titel.

**Som van diplomasoorten in de titel.** Telt de figuur twee of meer diplomasoorten op (bachelor, master,
vervolg; de kolom `Diplomasoort` of `SOORT_DIPLOMA`), dan krijgt de titel "(som van bachelor, wo-master en
vervolgopleidingen)" erachter, tenzij hij al "som van" zegt: een som van diploma's is geen vastgesteld aantal personen.
`query_data` legt zo'n som vast (`KeyMeta.som_over`, met een noot in `databewerking`); bij een eigen berekening stelt
`create_plot` op de brontabel vast of de waarden per x de som van die soorten zijn (`tools/diplomasom.py`).

De grafiek wordt direct in de chat weergegeven. In een rapport staat onder elke grafiek een bronregel uit code
(`agent/figuurbron.py`): bron en catalogustitel, dataset-ID, bij meer bestanden het bestand, de periode en de
CBS-periodestatus van de getekende rijen, en als link de StatLine-pagina (CBS) of de documentatie-URL uit de
catalogus (andere bronnen). De regel komt uit de
`data_key` van de aanroep; een grafiek uit losse `data` heeft geen herleidbare bron en zegt dat. Rust een rapport
op een afgekapte bron (één pagina, niet de hele bron), dan zet de code per laadkey één vaste regel met bron,
catalogustitel en het aantal opgehaalde rijen vooraan in "Wat dit rapport niet beantwoordt" (`agent/afkapping.py`).

---

## create_choropleth_map

Maakt een choropleth-kaart van Nederland op provincie-, gemeente- of COROP-niveau.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `data_key` | string | Data_key van eerder opgehaalde data; de kaart leest de rijen zelf uit de store |
| `location_col` | string | Kolomnaam met de locaties: CBS-codes (`PV26`, `GM0344`, `CR17`) of namen |
| `value_col` | string | Kolomnaam met waarden |
| `title` | string | Titel van de kaart |
| `level` | string | `"auto"`, `"provincie"`, `"gemeente"` of `"corop"` (standaard: auto) |

**Locaties.** De kaart tekent tegen CBS-codes. Namen gaan naar dezelfde code (`tools/kaartlocaties.py`),
dus een DUO-kolom als `PROVINCIE INSTELLING` of `GEMEENTE INSTELLING` en elke `query_data`-groepering op een
naamkolom werken: hoofdletters, een voorloopapostrof (`'S-GRAVENHAGE`), het punt in `Hengelo (O.)` en het
gemeentenummer van DUO (`344`) maken niet uit, en `HENGELO` past bij `Hengelo (O.)` zolang er één gebied zo heet
(`BERGEN` is Bergen (L.) of Bergen (NH.) en wordt niet gegokt). Bij `level="auto"` beslist het voorvoegsel van een
code, anders het niveau waar de meeste namen op passen; bij gelijke dekking wint het grootste gebied (de lijst
Utrecht, Groningen is een lijst provincies). Locaties die niet op de kaart staan worden in het antwoord genoemd en
blijven weg uit de figuur. Past geen enkele locatie, of past het gekozen `level` niet, dan is het antwoord een fout
en komt er geen figuur.

---

## formulier_voorleggen

Legt de gebruiker een verduidelijkingsformulier van het model voor: één tot vier gesloten vragen in hetzelfde formulier
als de vragen uit code (`agent/modelformulier.py`). Een halt-tool, zoals `plan_voorleggen`: na een goedgekeurde
aanroep stopt de beurt en toont de app het formulier. Het is de enige tool waarmee het model een verduidelijkingsvraag
stelt; een opgeslagen gesprek met een kaart van de vroegere losse verduidelijkingstool opent nog zoals voorheen.

| Parameter | Type | Beschrijving |
|-----------|------|-------------|
| `vragen` | array | 1-4 vragen, elk met `vraag` (string), `opties` (2-4 keuzes met `label`, optioneel `beschrijving`, en `aanbevolen`), optioneel `kop` (korte naam), `meerdere` (vinkjes) en `alleen_bij` (`{vraag, optie}`: het nummer van een eerdere vraag en het label van een van haar opties; de vraag staat pas in beeld na die keuze) |

**Wanneer.** Alleen zolang de vraag nog geen formulier had, uit code of van het model: na een formulier uit code of na
het antwoord op een modelformulier staat de tool niet in de toolset, en keurt code een aanroep af. Een vraag krijgt zo
hoogstens één formulier.

**Toolbeschrijving en prompt.** De beschrijving zegt het model: gebruik de tool alleen als de vraag zonder de keuzes niet
goed te beantwoorden is en de app nog geen formulier gaf (geen formulier van de app, geen eerder formulier van het
model); alle open keuzes in dit ene formulier, hoogstens vier vragen; per vraag precies één aanbevolen optie; geen optie
"Anders"; niet vragen wat de vraag of het profiel al vastlegt; direct aanroepen zonder tekst vooraf; na de aanroep is de
beurt klaar. De systeemprompt (`prompts/system.md`, Stap 1) stuurt alle scopevragen hierheen: de scopevraag, de keuze
bij meer studies of instellingen, de maat bij een vaag thema, de bronkeuze en `needs_clarification`. Loopt de maat over
meerdere sectoren of heeft ze meerdere definities die de app kan laden (rendement, uitval, instroom, doorstroom), dan
vraagt het model sector en definitie in hetzelfde formulier, tenzij de vraag of het profiel ze al vastlegt; bij meer
dan vier open punten gaat de sector voor de definitie en wordt de rest een aanname. Die regel is een vangnet voor een
vraag zonder formulier van de app. Nooit als platte
tekst, en na het antwoord geen tweede formulier maar aannames. Had de vraag al een formulier van de app, dan vraagt het
model niets meer en noemt het zijn aanname.

**Toetsing in code.** Code keurt het formulier af bij kapotte of ontbrekende argumenten, minder dan één of meer dan
vier vragen, een vraag met minder dan twee of meer dan vier opties, een vraag zonder precies één aanbevolen optie, een
lege vraagtekst of een leeg, dubbel of te lang optielabel. Ook een vraag naar wat de vraag of het profiel van de
gebruiker al vastlegt, keurt code af: de sector (de vraag noemt mbo, hbo of wo, een instelling uit het register, of het
profiel heeft een onderwijsdomein), de instelling (de vraag noemt er een, of het profiel heeft er een) en het schooljaar
(de vraag noemt een jaar, of dit, vorig of afgelopen jaar). Die toets is bewust smal: alleen een vraag die duidelijk
naar zo'n dimensie vraagt (in haar tekst, zoals "Welk schooljaar?", of met minstens twee opties die zelf een sector, een
instelling of een schooljaar zijn) telt; "Per instelling of landelijk?" vraagt naar een indeling en mag. Een
periode-optie die meer jaren noemt dan de bron geeft ("Laatste 10 schooljaren", "Afgelopen tien jaar", "Alle 12
jaren" bij data met vijf schooljaren), keurt code af met het maximum in de melding; ook als die optie de aanbevolen is.
Het maximum is het grootste aantal schooljaren van de data die bij deze vraag geladen is (de jaren achter
`beschikbare_schooljaren`); zonder geladen data toetst code de periode niet. De systeemprompt zegt het model hetzelfde:
geen langere periode dan `beschikbare_schooljaren`.

**Een vraag voor één sector staat alleen in beeld na die keuze.** Zegt een vraag in haar tekst, kop of opties
dat ze maar bij één sector hoort ("Welke definitie bedoel je (alleen mbo)?", "(bij mbo)", "alleen voor het hbo"), en
staat er in hetzelfde formulier een sectorvraag, dan moet ze `alleen_bij` hebben op die sectorvraag met de optie van die
sector; anders keurt code het formulier af, met in de melding welke vraag en welke optie. Staat er geen sectorvraag in
het formulier, dan mag zo'n vraag alleen als de vraag of het profiel de sector vastlegt ("Wat is de uitval in het
mbo?"); bij "Wat is de uitval?" met een leeg profiel keurt code af en vraagt de melding om een sectorvraag ervoor, of
om de vraag weg te laten. `alleen_bij` noemt een eerdere vraag (haar nummer) die zelf geen `alleen_bij` heeft, en een
van haar opties; een ander nummer of een onbekende optie keurt code af. "Per mbo-instelling" of "bij
mbo-instellingen" zegt niet dat de vraag alleen bij het mbo hoort, en een vraag die twee sectoren noemt ("alleen hbo en
wo", "bij hbo/wo") ook niet: `alleen_bij` noemt één optie.

**"Anders" komt van code.** Het model levert geen optie "Anders" (ook niet "Iets anders" of "Anders, namelijk"): zo'n
optie keurt code af. Het formulier zet bij elke vraag zelf een optie "Anders" met een tekstveld, net als bij de vragen
uit code; alleen daar kan de gebruiker vrij typen. Een optie die vrije invoer vraagt ("noem de naam in het vrije
antwoord", "typ de studie bij je antwoord", "vul de regio zelf in", "je noemt daarna de instelling", "noem de
instelling in 'Anders'") keurt code daarom ook af: elke optie van het model geeft zonder extra invoer een antwoord, en
wie een naam wil noemen, kiest "Anders". Om dezelfde reden keurt code een optie voor één instelling af ("Vsv van één
instelling (DUO)", "Een specifieke instelling") als de vraag en het profiel geen instelling vastleggen en geen vraag
van het formulier naar de instelling vraagt: zo'n keuze zou eindigen met een wedervraag welke instelling. De melding
zegt de gebruiker de instelling via "Anders" te laten noemen. "Per instelling" of "Alle mbo-instellingen naast elkaar"
telt een lijst, vraagt niets en mag.

**Afgekeurd** betekent: geen formulier in beeld, geen `clarification`-event; het model krijgt de reden als
toolresultaat en de beurt gaat door, met een nieuwe aanroep of zonder formulier. **Goedgekeurd** eindigt de beurt als
een formulier uit code: de vragen en opties in de je-vorm, sleutels `v1` tot `v4` uit code, het formulier als tekst in
het gesprek, en het antwoord gaat door dezelfde controle als bij een formulier uit code. Onder het formulier staat het
model als maker (geen `vast`). Tekst die het model vóór de aanroep schreef, komt niet in beeld.

---

## Vervolgvragen

Onder elk gewoon antwoord met data zet de app tot drie klikbare vervolgvragen. Dat is geen tool: het model beslist er
niets over en schrijft zelf geen vervolgvragen. De eerste twee komen uit het antwoord zelf (`agent/vervolgvragen.py`):
dezelfde maat en selectie als het geciteerde getal, voor het nieuwste schooljaar dat het antwoord niet noemt en als
ontwikkeling over de jaren. Een totaal in die selectie ("Totaal", "Totaal mannen en vrouwen") valt daarbij weg; een
deelcategorie als "Totaal niet in onderwijs" blijft, zodat de knop over dezelfde groep gaat. Voor de rest neemt de app
voorbeeldvragen uit de catalogus van de datasets die de beurt laadde, om en om per dataset. Een voorbeeldvraag komt
alleen in aanmerking als de chat haar kan beantwoorden:

- de dataset valt binnen het profiel (mbo, hbo, wo) en de chat kan hem ophalen met `get_*_data`;
- de vraag staat niet in de eerste persoon ("mijn regio", "onze instelling");
- ze noemt geen ruwe veldnaam, codewaarde of technische term (`AANGEBODENBOOPLEIDING`, `eindeAanmeldperiode`,
  code `C0001`, "sub-resource") en geen dataset bij zijn ID (`aangeboden-opleidingen`, `85423NED`);
- ze staat op zichzelf: een sjabloonvraag als "Hoe verhoudt dit zich tot andere jaren?" of "… in de data?" valt af;
- ze vraagt niet naar significantie ("Verschilt uitstroom significant naar herkomst?"): de chat doet geen
  statistische toets;
- ze gaat niet over po, so of vo ("BO-opleidingen", vmbo, havo); bij een vo-bron uit `VO_CONTEXT` blijft een vraag
  over vervolgonderwijs (`opent_vo_context`, dezelfde regel als de zoekpoort: het ho, of doorstroom uit het vo);
- ze vraagt geen aantal uit een RIO-register: `get_rio_data` levert één pagina en geen totaal;
- `search_catalog` vindt met de vraag haar eigen dataset terug.

De vraag die de gebruiker net stelde en wat het gesprek al eerder aanbood, komen niet terug. Een klik zet de vraag in
het invoerveld; de gebruiker past haar aan of verstuurt haar zelf.

De vervolgvragen blijven binnen de afbakening van het antwoord: het onderwijs, de instelling(en), de termijn van een
rendement en de fase waarop het rustte (`agent/gespreksafbakening.py`, uit de vraag met haar keuzes en de toolstappen).
Een kandidaat valt af als ze

- ander onderwijs noemt (hbo, wo, mbo; "ho" is hbo en wo samen). Een herkomst als "uit het mbo" of "vanuit het vo" is de
  vooropleiding en telt niet als onderwijs;
- een andere termijn noemt ("binnen 4 jaar" onder "Rendement na 5 jaar"), behalve als ze vergelijkt ("vergeleken met",
  "ten opzichte van", "versus");
- een andere fase noemt (bachelor tegenover master);
- bij een antwoord over één instelling over de instellingen heen vraagt ("per instelling", "welke instellingen",
  "alle instellingen"), of naar de provincie, gemeente, regio of plaats van haar vestigingen.

Bij een antwoord over één instelling noemt elke vervolgvraag die instelling, of zegt ze zelf dat ze verbreedt
("landelijk", "alle instellingen", "in Nederland"). Een kandidaat zonder een van beide laat de instelling niet stil los:
de app zet haar erin ("Wat is de meest voorkomende vooropleiding bij mbo-instromers bij Albeda?"), of laat de vraag
afvallen als ze een andere instelling noemt. De naam telt ook zonder lidwoord of rechtsvorm en bij een bekende afkorting
("TU Delft"). De verklarende stap hieronder noemt de instelling al en blijft zoals ze is.

Heeft het profiel een instelling en rust het antwoord op landelijke data (geen instelling in de afbakening), dan noemt
elke vervolgvraag de profielinstelling of zegt ze dat ze landelijk is. Een kandidaat zonder een van beide krijgt
", landelijk" voor het vraagteken ("Wat is de meest voorkomende vooropleiding bij mbo-instromers, landelijk?"), ook de
verklarende stap; noemt ze een andere instelling, dan valt ze af.

Een vervolgvraag die zelf een jaar of een reeks noemt ("… in 2024/25", "… van 2019/20 tot en met 2024/25"), blijft.
Op een waarom-vraag zet de app vooraan een verklarende stap, in code uit de afbakening: bij één instelling het
landelijke verloop in haar onderwijs over dezelfde jaren, landelijk een uitsplitsing naar vooropleiding (als het
antwoord al één studierichting is) of per studierichting. Zette het antwoord de instelling al naast landelijk (een
tabelkolom "Landelijk", of "naast het landelijke beeld"), dan vervalt die stap bij één instelling en komen de gewone
vervolgvragen vooraan. De afbakening geldt ook voor het formulier van de volgende vraag (zie de
verduidelijking hierboven).

Geen vervolgvragen na een verduidelijkingsvraag, een weigering, een ingehouden, leeg, afgekapt of afgebroken
antwoord, een deelantwoord (het stappenbudget was op), of een beurt zonder geladen dataset (zoals alleen UWV of ROA).
Een rapport toont geen vervolgvragen.

Elk gewoon antwoord geeft in het log de regel `VERVOLGVRAGEN  aangeboden=N  datasets=M`, ook als N nul is: zo is te
tellen hoe vaak er knoppen komen, en hoe vaak een antwoord met data (M > 0) er geen kreeg. De vragen zelf staan niet
in het log.
