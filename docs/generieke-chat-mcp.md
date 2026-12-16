# Generieke chat met data via MCP: verkenning

*Naslag voor ontwikkelaars. Een verkenning met een meting, geen koppelinstructie: hoe je een MCP-client aansluit staat
in de README van de repo.*

## Vraagstelling

Kan de chat generiek worden: een willekeurig taalmodel dat de data van deze app ophaalt via MCP en tool calls, met de
tools als losse, toetsbare modules? En als dat kan, voor welk deel?

Twee dingen bestaan al. De chat geeft het model geen vrije filtertaal maar een gesloten selectieschema
([ADR-006](architecture-decisions.md)): het model kiest codes, de server bouwt de filter. En de MCP-server
(`mcp_server.py`, in de app op `/mcp`) biedt drie catalogustools met de schema's van de chat en twee sessieloze
datatools die in één aanroep ophalen en rekenen; waar de sleutel van de Studiekeuzedatabase staat, ook `get_studiekeuze`
(zie [Welke tools van de chat via MCP](#welke-tools-van-de-chat-via-mcp)). De tools zelf staan in [Tools](tools.md).

Deze verkenning meet of die MCP-route dezelfde uitkomst geeft als de directe route, en wat er ontbreekt voor een
generieke chat.

## Methode

Een vaste vragenset, `tests/toolevaluatie/vragen.json`, met per vraag:

| Veld | Inhoud |
|---|---|
| `tool`, `argumenten` | de tool die de vraag hoort te beantwoorden, met de argumenten |
| `dimensies` | per pad in het resultaat de sleutels die elk element heeft, zoals `schooljaar` en `aantal` in `reeks` |
| `verwacht.soort` | `waarde`, `no_match`, `buiten_scope`, `niet_gevonden` of `fout` |
| `verwacht.foutklasse` | bij een fout: `schema`, `onbekende_instelling` of `onbekende_tool` |
| `verwacht.bron`, `per_jaar`, `waarden` | `bewijs.bron`, de aantallen per schooljaar en waarden op een pad in de JSON |
| `chat` | dezelfde vraag via het toolpad van de chat, zoals `get_maat` |

De set telt achttien vragen: zoeken in de catalogus (met treffer, zonder treffer en een po-vraag), dataset-details
(een DUO-dataset, een vo-tabel en een onbekend ID), het tellen van de catalogus, aantallen per jaar voor een
wo-instelling, een mbo-instelling en een opleiding, een reeks met een onderdrukte cel, een schooljaar dat niet in de
bron staat, een vergelijking van drie mbo-instellingen, een onbekende instelling, een vo-school, een onbekende en een
ontbrekende parameter, en een chattool die MCP niet biedt.

Elke vraag gaat langs drie routes, zonder taalmodel:

1. **Direct**: `mcp_server.voer_uit`, wat de stdio-server ook doet.
2. **MCP**: een client die JSON-RPC (`initialize`, `tools/list`, `tools/call`) naar `/mcp` van de app stuurt, in
   hetzelfde proces over ASGI, met een dummysleutel in `MCP_API_KEYS`. Dit is het pad van een externe client,
   inclusief sleutelcontrole, tijdslimiet en begrenzing van het resultaat.
3. **Chat** (waar de vraag een `chat`-route heeft): `tools.dispatch`, zoals de agent van de chat een tool aanroept.

De vergelijking is gestructureerd: de JSON-envelope (`bewijs` met `bron`, `selectie`, `peildatum` en de rest,
`reeks`, `verloop`), niet losse tekst. Daarnaast vergelijkt de meting `tools/list` met de toolschema's van de chat
(`TOOL_SCHEMAS` en `kernvragen.SCHEMAS`).

De bronnen zijn de bevroren bestanden van de gouden tests, met een klein niveaubestand per opleiding ernaast. Het
netwerk is dicht. Daarom draait de meting als pytest-test (`tests/test_toolevaluatie.py`): de fixture `gouden` en het
netwerkblok zetten de bronnen klaar, en die opzet buiten pytest nabouwen zou een tweede kopie zijn.
`scripts/meet_toolevaluatie.py` draait die test, print per vraag pass of fail en een totaal, en eindigt met exit 1 bij
een afwijking.

```bash
uv run --frozen --no-sync python scripts/meet_toolevaluatie.py
```

Dat de meting kan falen, bewijzen aparte tests: een bewust foute waarde, soort, bron, foutklasse, foutmelding of
dimensie geeft een fail, en een set met één foute verwachting geeft "1 van 2 geslaagd" en exit 1.

## Resultaten

Gemeten op 15-12-2026: **18 van 18 vragen geslaagd**, langs de directe route en via MCP.

| Vraag | Tool | Verwacht | Direct vs MCP | Chatroute |
|---|---|---|---|---|
| zoek-ingeschrevenen-hbo | `search_catalog` | waarde | gelijk | - |
| zoek-zonder-treffer | `search_catalog` | `no_match` | gelijk | - |
| zoek-buiten-scope-po | `search_catalog` | buiten scope | gelijk | - |
| details-p01hoinges | `dataset_details` | waarde | gelijk | - |
| details-buiten-scope-vo | `dataset_details` | buiten scope | gelijk | - |
| details-onbekende-dataset | `dataset_details` | niet gevonden | gelijk | - |
| catalogus-tellen | `dataset_counts` | waarde | gelijk | - |
| maat-instelling-wo | `aantallen_per_jaar` | waarde | gelijk | zelfde getallen, andere envelope |
| maat-instelling-mbo | `aantallen_per_jaar` | waarde | gelijk | zelfde getallen, andere envelope |
| maat-opleiding | `aantallen_per_jaar` | waarde | gelijk | - |
| onderdrukte-cel | `aantallen_per_jaar` | waarde, ondergrens | gelijk | zelfde getallen, andere envelope |
| ontbrekend-schooljaar | `aantallen_per_jaar` | waarde | gelijk | - |
| vergelijk-mbo | `vergelijk_instellingen` | waarde | gelijk | - |
| onbekende-instelling | `aantallen_per_jaar` | fout: onbekende instelling | gelijk | - |
| buiten-scope-vo-instelling | `aantallen_per_jaar` | fout: onbekende instelling | gelijk | - |
| schema-onbekende-parameter | `aantallen_per_jaar` | fout: schema | gelijk | - |
| schema-ontbrekende-parameter | `aantallen_per_jaar` | fout: schema | gelijk | - |
| chattool-niet-via-mcp | `get_maat` | fout: onbekende tool | gelijk | - |

### Direct tegen MCP

Elke uitkomst was gelijk: dezelfde JSON met `bewijs` en `vervolg`, en bij een fout dezelfde tekst met `isError`. Dat
is geen toeval: beide routes lopen door dezelfde `voer_uit`. De HTTP-route voegt alleen drie dingen toe, en de meting
benoemt ze als verschil wanneer ze optreden:

| Verschil | Wanneer | Vorm |
|---|---|---|
| afkapping | een resultaat boven de grens van de chat | een geldige envelope met `melding`, `begin`, `bewijs` en `vervolg` |
| tijdslimiet | een toolaanroep die langer duurt dan `MCP_TOOL_TIMEOUT_S` | een fouttekst met `isError` |
| weigering | geen of een onbekende sleutel, te veel verzoeken | een HTTP-status (401, 429, 503), geen toolresultaat |

Geen vraag uit deze set raakte een van de drie.

### MCP tegen de chat

Voor de drie vragen met een chatroute (`get_maat` voor de UU voltijd, ROC Mondriaan bol en de UU deeltijd met een
onderdrukte cel) zijn de aantallen per schooljaar gelijk. De envelope verschilt: de chat geeft een `data_key` en rijen
per `STUDIEJAAR` die in de sessie blijven staan, zodat `compute_kpi`, `query_data` of een grafiek erop verder kan. MCP
geeft een `reeks` per schooljaar, het `verloop` al uitgerekend, en geen `data_key`. Een opleiding beantwoordt de chat
in vier stappen (`get_duo_data`, `query_data`, `compute_kpi`); die vergelijking staat al in
`tests/test_mcp_datatools.py` en is hier niet herhaald.

### tools/list tegen de chat

| Onderdeel | Uitkomst |
|---|---|
| invoerschema | gelijk voor alle MCP-tools van die meting (zonder sleutel van de Studiekeuzedatabase): `search_catalog`, `dataset_details` en `dataset_counts` tegen `TOOL_SCHEMAS`, `aantallen_per_jaar` en `vergelijk_instellingen` tegen `kernvragen.SCHEMAS` |
| beschrijving | bij elke tool de beschrijving van de chat met `REGEL_GETALLEN` erachter ("Noem geen getal dat niet in een toolresultaat staat.") |
| alleen via MCP | `aantallen_per_jaar`, `vergelijk_instellingen` |
| alleen in de chat | 29 tools, waaronder `get_maat`, `get_cbs_data`, `get_duo_data`, `get_rio_data`, `query_data`, `compute_kpi`, `koppel_data`, `relatie`, `run_analysis`, `create_plot` en `vergelijkingsgroep` |

Het grootste deel van de tools die alleen in de chat staan, werkt met de sessie. Een laadtool (zoals `get_maat`,
`get_cbs_data` of `get_duo_data`) zet de data in de store van het gesprek en geeft een `data_key` terug; een
bewerkingstool (`query_data`, `compute_kpi`, `koppel_data`, `relatie`, `dataset_profiel`, `run_analysis`,
`create_plot`) heeft die `data_key` nodig. Een tool zonder `data_key`, zoals `get_cbs_dimension`, is kandidaat voor MCP
op de voorwaarden hieronder. Rapporten, grafieken en de getalcontrole
van het antwoord draaien in de app, na de tools. Over MCP is er geen sessie: `/mcp` is stateless, elk verzoek staat los.

### Bevinding: een vo-school heet onbekend

`aantallen_per_jaar` met een vo-school ("Amadeus Lyceum voor Vwo Havo Mavo") geeft dezelfde fout als een instelling
die niet bestaat: "Onbekende instelling ... deze tools kennen alleen mbo-, hbo- en wo-instellingen". Dat is
fail-closed, er komt geen getal. Maar de client ziet niet dat de vraag buiten scope valt, terwijl `search_catalog` en
`dataset_details` dat wel als `out_of_scope` of `buiten_scope` melden. De set legt het huidige gedrag vast; een eigen
melding voor buiten scope is een kleine vervolgstap.

## Welke tools van de chat via MCP

Besluit van 16-12-2026. Een tool van de chat komt alleen in de MCP-server als ze alleen leest, alles in één
aanroep doet (geen `data_key` naar buiten) en dezelfde grenzen krijgt als de andere tools: het schema van de chat
vooraf getoetst (`_controleer`), een `bewijs` met de vaste sleutels en een `versie`, `vervolg`, ontsmette tekst, en
op `/mcp` dezelfde sleutel, rate limit (`MCP_RATE_LIMIT`, `MCP_RATE_LIMIT_IP`), plaatsen (`MCP_MAX_GELIJKTIJDIG`),
tijdslimiet en begrenzing van het resultaat. Die limieten staan per verzoek vóór de tool (`routes/mcp_http.py`), dus
een nieuwe tool kan er niet langs.

| Tool | Via MCP | Reden |
|---|---|---|
| `get_studiekeuze` | ja, alleen met `STUDIEKEUZEDATABASE_API_KEY` | Per hbo- of wo-opleiding het NSE-oordeel, de numerus fixus, de toelating en de doorstroom: vragen die `aantallen_per_jaar` niet dekt. Eén aanroep, alleen lezen. De MCP-server haalt `data_key`, de koppeltip en de CSV-knop uit het resultaat en vervangt zinnen die een tool van de chat noemen; `bewijs.versie` noemt versie en exportdatum van de export, `bron.regel` de verplichte vermelding van LCSK. Zonder sleutel staat de tool niet in de lijst en is een aanroep een onbekende tool. |
| `get_maat`, `get_cbs_data`, `get_duo_data`, `get_rio_data` | nee | Laadtools: ze zetten de data in de store van het gesprek en geven een `data_key` voor een volgende tool. Voor de telvraag zijn er `aantallen_per_jaar` en `vergelijk_instellingen`. |
| `get_cbs_dimension`, `get_rio_instelling` | nog niet | Kandidaten: ze lezen alleen. Elk vraagt een eigen tak in `bewijs` (bron, versie) en vragen in de set van deze meting; dat gebeurt pas als gebruikers erom vragen. |
| `get_mbo_indicatoren`, `get_rendement_mbo`, `get_kwaliteitsafspraken_mbo`, `get_mbo_studenten_locatie`, `get_studenten_herkomst`, `get_collegegeld`, `get_accreditatie` | nog niet | DUO-bronnen (CC0) en het wettelijk collegegeld (een vaste tabel uit de regeling), elk met een eigen vorm en eigen voorbehouden. Dezelfde voorwaarden als de vorige rij: een eigen `bewijs`-tak, vragen in de set en een tweede-modelrun. |
| `get_bestuursfinancien` | nog niet | Als de vorige rij, en de tool geeft alleen antwoord zolang `LICENTIE_BEVESTIGD` aan staat (`tools/beschikbaarheid.py`). |
| `get_roa_benchmark`, `get_vacatures`, `get_ontstane_vacatures`, `get_uwv_vacatures` | nog niet | Arbeidsmarkt (ROA, CBS, UWV). De UWV-data is een archief van mei 2023: een extern model zonder de controles van de chat presenteert die makkelijk als actueel. Eerst een eigen voorbehoud in het resultaat en vragen in de set. |
| `get_inspectieoordeel`, `get_inspectieoordeel_vo` | nog niet | Oordelen van de Inspectie met eigen voorbehouden; de vo-tool valt buiten de scope mbo/hbo/wo die de MCP-server aanhoudt. |
| `get_wo_personeel` | nee | WOPI van UNL staat alleen aan met `ENABLE_WO_PERSONEEL`, en UNL heeft hergebruik niet schriftelijk bevestigd: niet naar een externe client. |
| `query_data`, `compute_kpi`, `koppel_data`, `relatie`, `dataset_profiel`, `create_plot`, `create_choropleth_map`, `vergelijkingsgroep` | nee | Ze werken op een `data_key` uit de sessie; `/mcp` is stateless. |
| `run_analysis` | nee | Zie hieronder. |

**`run_analysis` niet via MCP zonder aparte runner.** De tool voert Python uit die het model schrijft, in een
kindproces van de server in dezelfde pod. Dat is geen beveiligingsgrens: het isolatie-onderzoek vond steeds nieuwe
wegen om de audit hook heen, tot geheimen van de server toe ([Isolatie van `run_analysis`](sandbox-isolatie.md),
`SECURITY.md` S11). Via MCP schrijft een extern model de code, met alleen een API-sleutel ervoor. Daarom biedt de
MCP-server `run_analysis` niet aan, ook niet met `RUN_ANALYSIS_ENABLED` aan, tot de scripts in een aparte runner
draaien zoals [de schets](sandbox-isolatie.md) beschrijft.

**De Studiekeuzedatabase en de leveringsvoorwaarden van LCSK.** De voorwaarden (v25.1, beschreven in
`docs/databronnen.md` in de repository) vragen de bronvermelding met versie bij elke uiting (art. 4.1 en 4.2), en
verbieden doorlevering. Het resultaat van `get_studiekeuze` draagt de bronregel en de versie, en geeft per aanroep
hooguit 15 rijen, geen export. Of hergebruik via een externe MCP-client (zoals SURF AI Chat) onder de voorwaarden
valt, heeft LCSK niet schriftelijk bevestigd. Daarom staat de tool alleen aan waar de sleutel staat (test en
playground, niet productie), en hoort de koppeling bij de melding aan LCSK bij publicatie (art. 4.6).

## Wat een echte tweede-modelrun nog nodig heeft

Deze meting draait zonder model. Ze toont dat de tools via MCP hetzelfde geven, niet dat een ander model de goede tool
kiest. Voor die tweede stap is nodig:

| Nodig | Invulling |
|---|---|
| modelsleutel en endpoint | een sleutel voor een extern model (bijvoorbeeld via SURF AI Chat of een provider in litellm), buiten de repo en buiten CI-logs |
| MCP-URL met sleutel | `/mcp` op playground met een eigen sleutel in `MCP_API_KEYS` voor de evaluatie, zodat het log de runs scheidt |
| dezelfde set | het veld `vraag` van elke vraag als gebruikersvraag, tegen het externe model met alleen de MCP-tools |
| scoringsregels | toolkeuze gelijk aan `tool`; argumenten na normalisatie gelijk (instellingsnaam, schooljaarspelling); elk getal in het antwoord staat in een toolresultaat; bij `no_match`, buiten scope of een fout zegt het antwoord dat, zonder getal |
| herhaling | elke vraag meer keren, want een model kiest niet elke keer hetzelfde |
| kosten | per vraag één tot drie toolaanroepen plus het antwoord; reken met de tokenprijs van het gekozen model en zet een budget vooraf |

De scoringsregel "geen getal dat niet in een toolresultaat staat" bestaat al in de evaluaties van de chat; die
scorer is te hergebruiken.

## Advies

**Gedeeltelijk.** Maak de chat niet als geheel generiek via MCP; bied via MCP de vragen aan die sessieloos te
beantwoorden zijn, één toetsbare module per kernvraag.

Waarom gedeeltelijk:

- **Wat werkt.** De catalogustools en de twee datatools zijn al losse modules: hetzelfde schema als de chat, dezelfde
  uitkomst als de chat, en via MCP gelijk aan de directe route. Ze zijn te toetsen zonder model, zoals deze set laat
  zien.
- **Wat niet meegaat.** De kracht van de chat zit in het sessiepad: laden in de store, filteren, koppelen, rekenen en
  tekenen op een `data_key`, met de getalcontrole en het rapport erna. Dat pad via MCP aanbieden vraagt een sessie per
  client (een store per sleutel, een stateful transport) en verliest de controles die nu in de app op het antwoord
  draaien: het model van de client schrijft het antwoord. Dat botst met het stateless ontwerp van `/mcp` op één pod.
- **Wat het kost.** Elke nieuwe vraag via MCP is een eigen sessieloze tool, zoals `aantallen_per_jaar`: ophalen en
  rekenen in één aanroep, met `bewijs`, kwaliteit en een vergelijking met de chat. Dat is per vraag werk, geen
  algemene schakelaar.

Voorwaarden voor een volgende tool via MCP:

1. De tool is sessieloos: geen `data_key` naar buiten, alles in één aanroep.
2. Het invoerschema is dat van de chat, of een eigen schema dat ook in de chat getoetst wordt.
3. De tool krijgt vragen in deze set, met de vergelijking direct, via MCP en via de chatroute.
4. Pas na een tweede-modelrun met een vooraf vastgelegde score heet de MCP-route generiek bruikbaar voor die vraag.

Vervolgstap: draai deze set met een extern model tegen de MCP-URL van playground (sleutel en budget nodig), en geef
een vo-school in de datatools een eigen melding voor buiten scope. Kies daarna de volgende kernvraag op basis van de
vragen die gebruikers het vaakst stellen.
