---
icon: lucide/shield-check
---

# Kwaliteit & veiligheid

De app heeft meerdere lagen van kwaliteitscontrole. Ze verkleinen het risico op een fout antwoord; ze sluiten het niet uit, en niemand buiten het projectteam heeft ze getoetst.

---

## Antwoordkwaliteit

### Wat code afdwingt en wat de prompt alleen vraagt

Een regel in de systeemprompt is een verzoek aan het model, geen garantie. Meetbaar afgedwongen, in code, zijn:

- **Getallen uit een tool**: de controle na het antwoord (hieronder) houdt een antwoord in met een getal van vier of meer
  cijfers of een percentage dat niet in de opgehaalde data staat (jaartallen en kleinere getallen vallen buiten deze
  generieke controle); wat die controle wel en niet dekt staat in [Anti-hallucinatie architectuur](anti-hallucination-architecture.md).
- **Herleidbaarheid**: elke laad- of bewerkingsstap heeft een Python-snippet (`REPRODUCEER` in het log, en met de instelling
  "Geavanceerd" ook in de redeneerkaart; het doorzoeken van de catalogus heeft geen code), elk antwoord en
  rapport een manifest met model, prompt-, catalogus-, app- (met de korte build-commit uit `GIT_COMMIT`) en dataversie (de catalogusversie is dezelfde digest
  als `catalogus_digest` in `/version`), en elk gepubliceerd resultaat (antwoord,
  figuur, CSV-export, rapport) één logregel `GEPUBLICEERD` met per data-key bron, dataset, resource, de key (de digest van de
  selectie), volledigheid, afronding, herlaaddatum en, voor een CBS- of RIO-bron, de `inhoudshash` van de brontabel en voor een DUO-bron de `bronhash`, de md5 van het bestand, plus die versies en het tijdstip. Geen vraag- of antwoordtekst;
  de selectiestappen in woorden staan op DEBUG.
- **Bronwaarheid, van buiten**: de evals in `tests/e2e/` toetsen natuurlijke vragen tegen ijkwaarden die rechtstreeks bij
  CBS, DUO en RIO zijn opgehaald, en de CI-job `eval:bronwaarheid` draait ze gepland of met de hand tegen de
  testomgeving (`EVAL_BASE_URL`, `EVAL_USERNAME`, `EVAL_PASSWORD`), los van `/health` en `/ready`: dat de server draait
  zegt niets over de juistheid van een antwoord. Het slagingspercentage per model en vraag komt als artifact in
  `eval_results/`. Na de login zet de runner Geavanceerd aan voor dat account (`haalToken` in `tests/e2e/chatstream.js`):
  met login telt de modelkeuze anders niet en zou elke run stil het standaardmodel meten. Een vergelijking meet alleen
  modellen uit het aanbod van de server (`AVAILABLE_MODELS`/`USER_MODELS`): de server vervangt een model daarbuiten
  stil door zijn standaardmodel. Daarom haalt de runner vóór de eerste vraag `/api/settings/config` op en stopt de run
  als een model uit `TEST_MODELS` er niet in staat (`controleerAanbod`). Elke beurt vergelijkt bovendien het gevraagde
  model met `manifest.model` uit `message_end`; wijkt het af ("model X niet beschikbaar, Y gebruikt"), dan faalt de
  beurt. Het slagingspercentage noemt per model de gebruikte modellen (`gebruikt`).
- **Bronnen, gepland**: de CI-job `bron:ping` doet dagelijks één aanroep per bron door de toollaag van de chat (CBS,
  DUO, RIO en de GeoJSON van de kaart; `scripts/bronping.py`, zonder LLM en zonder testomgeving) en faalt zodra één
  bron niet antwoordt. Een verwijderde API of een gewijzigd filtercontract (RIO v2 → v3 op 19 oktober 2026) komt
  zo bij de beheerder binnen in plaats van via een gebruiker: pytest mockt de bronnen en `/health` toetst er geen.
  Waarden vergelijkt de ping niet; dat doet `scripts/ijkwaarden.py`.

Niet afgedwongen, alleen gevraagd: toon, voorzichtigheid met causaliteit, en of het model de bron goed duidt. De
regels hieronder zijn die verzoeken.

De system prompt (`prompts/system.md`) schrijft strikte regels voor die het LLM moet volgen:

| Regel | Uitleg |
|-------|--------|
| **Nooit zelf rekenen** | Alle berekeningen gaan via `query_data` (group_by/aggregate) of `run_analysis` (pandas/numpy). Handmatig optellen is verboden. |
| **Nooit data verzinnen** | Alleen rapporteren wat daadwerkelijk is opgehaald. Als een patroon niet zichtbaar is, wordt dat expliciet gezegd. |
| **Bronvermelding verplicht** | Elk getal verwijst naar een dataset-ID en periode (bijv. "CBS, 85423NED, Perioden: 2023JJ00"). |
| **Eerlijk falen** | Na 2 mislukte pogingen om data op te halen, wordt eerlijk gezegd wat er wel beschikbaar is. |
| **Professionele toon** | Geen complimenten ("goede vraag!"), geen opvulzinnen, direct antwoord. |
| **Verklaringen alleen op verzoek** | Een oorzaak of vermoeden komt alleen in het antwoord als de gebruiker erom vraagt; code beslist dat uit de vraag. Dan staat het in een apart blok "Niet uit de data": hooguit drie toetsbare vragen, elk met een bron uit de catalogus of "hiervoor is geen bron in deze app", nooit als feit. De controle na het antwoord toetst het. |

### Geavanceerd: alleen erbij, nooit minder bescherming

De instelling **Geavanceerd** (standaard uit, in Instellingen; zie [Installatie voor ontwikkelaars](aan-de-slag.md#instelling-geavanceerd))
geeft analisten de code en de data achter een antwoord, de modelkeuze en de plankaart vóór een vraag over meer
bronnen. De plankaart zet geen controle uit en voegt geen controle toe: de antwoordcontrole na het antwoord is
met en zonder kaart dezelfde. Ze laat alleen zien wat er geladen wordt, en "Klopt, ga door" laadt precies dat. De
gebruiker kiest de instelling zelf; ze wordt nooit afgeleid uit rol, instelling, functie of een SRAM-attribuut
(`core/geavanceerd.py`), alleen een pilotlijst (`GEAVANCEERD_PILOT`) zet haar bij de eerste login van een account aan.

**Harde regel: een beschermende functie staat altijd aan.** Geavanceerd zet alleen iets erbij; het verbergt of
verzwakt nooit een controle, waarschuwing of herkomst. `frontend/src/__tests__/beschermingInvariant.test.js` toont
hetzelfde bevroren antwoord met de instelling uit en aan en faalt als een beschermende uitvoer ontbreekt of verschilt;
`tests/test_geavanceerd.py` doet hetzelfde voor wat de server uitzendt. Een nieuwe beschermende functie komt in de
lijst `BESCHERMEND` van beide tests en in de tabel hieronder.

**De rapportvorm valt niet onder Geavanceerd** (besluit 09-12-2026). Kort en Uitgebreid zijn er voor iedereen,
met en zonder Geavanceerd. De functie in het profiel geeft alleen de standaard van die keuze in de rapportdialoog
(Bestuurder en Directeur: Kort); ze zet Geavanceerd nooit aan of uit, en de server leest haar niet. Kort laat geen
beschermend onderdeel weg: zie [De vorm van het rapport](#de-vorm-van-het-rapport-kort-of-uitgebreid).

| Functie | Indeling | Waar |
|---|---|---|
| Controle na het antwoord: een antwoord met een getal dat niet in de data staat, wordt ingehouden of aangepast, met "Let op: …" eronder | Altijd aan | `agent/controles.py`, `Message.jsx` |
| Ingetrokken versie met de reden ("Eerste versie van dit antwoord is aangepast na controle") | Altijd aan | `IngetrokkenVersies.jsx` |
| "Uitgangspunt:" direct onder de kernzin van een dataantwoord (de eerste zin van het model, met de voorbehouden uit code erachter in dezelfde alinea; opent het antwoord met een tabel, kop of lijst, dan erboven), met de afbakening van de selectie (ook een gekozen onderwijsniveau), als periode de schooljaren van de getallen die het antwoord gebruikt (niet alle jaren van de geladen data; zonder aanwijsbaar jaar de periode van de selectie), en de aannames over niveau, maat of definitie die de gebruiker niet noemde, gemarkeerd als "aanname:"; na de keuze van een rendement ook wat het cijfer is (ho: landelijk, met de populatie van de geladen CBS-cohorttabel, of van haar selectie als de lading op de onderwijssoort van het startjaar filterde, zoals "starters in het wo" uit 83282NED, en alleen als de beurt zo'n tabel laadde; mbo: het diplomaresultaat, geen rendement van starters, of de diploma's na 3 jaar per eerstejaars, per instelling en geen cohortrendement, als de beurt `get_rendement_mbo` laadde, ook als de vraag die maat zelf noemt ("diploma's na 3 jaar per eerstejaars", "rendement per eerstejaars")); bij een vraag naar vestigingen of locaties die per instelling telt: "per instelling, niet per vestiging", met de plaats van de hoofdvestiging als de telling die gebruikt. Een Engels antwoord krijgt de kop "Starting point:" en de marker "assumption:", ook met het Nederlandse Telling-blok en de regel "Niet meegeteld:" uit code erbij: de taal komt van de tekst van het model. Rust het antwoord op de instelling uit het profiel (ook via `get_mbo_indicatoren`) en noemt de vraag haar niet, dan staat ze met haar code in de regel ("Albeda (00GT)"), ook als het model geen aanname schreef en ook als de modeltekst haar naam al noemt. Een sector die de maat kort noemt ("hbo", "wo") staat er niet nog een keer voluit als CBS-label | Altijd aan | `agent/uitgangspunt.py` |
| "Niet meegeteld:", met wat de DUO-telling uitsluit; noemt de beurt meer bronnen (twee DUO-tellingen, of DUO naast CBS), dan staat de dataset bij elke uitsluiting | Altijd aan | `agent/niet_meegeteld.py` |
| "Bron en definitie:" | Altijd aan | `agent/bronkeuze.py` |
| Ondergrens: "≥" en "ten minste" bij onderdrukte kleine aantallen, ook in het antwoord zelf: een totaal dat een ondergrens is krijgt "ten minste" in de kernzin en "≥" in de tabelcel. Dat geldt ook in het rapport, na de controles en ook bij een getal onder 1.000 ("ten minste 46"), in de conclusie, wat het rapport beantwoordt en de toelichting bij een figuur; de titel, de onderzoeksvraag, de definities en de bronnen blijven zoals ze zijn | Altijd aan | `tools/kleine_aantallen.py`, `agent/telling.py`, `agent/ondergrenstekst.py`, `agent/report_ondergrens.py` |
| "Let op"-regels in het antwoord | Altijd aan | antwoordtekst, `Message.jsx` |
| Herkomst per getal in woorden: bron, selectie, maat en stap | Altijd aan | `CitedNumber.jsx` |
| Scopekaart: de verduidelijkingsvraag bij een plaats die ook een instelling kan zijn | Altijd aan | `agent/scopevraag.py`, `ClarificationButtons.jsx` |
| "Afwijking van je vraag" in een rapport | Altijd aan | `agent/report_afwijking.py`, `reportHtml.js` |
| Vaste blokken onder een dataantwoord (Citaties, Telling, Export, Bronnen) en de bronnenlijst | Altijd aan | `AnswerBlocks.jsx` |
| De stappen in de kaart "Redenering", zonder code | Altijd aan | `MessageContent.jsx` |
| CSV onder een grafiek | Altijd aan | `PlotlyFigure.jsx` |
| "Bewijs (JSON)" bij een dataantwoord | Altijd aan | `DataExport.jsx` |
| Label "Vaste maat: <leesbare naam>" met wat het zegt en de teldefinitie | Altijd aan | `VasteMaat.jsx` |
| Python-code per stap in de kaart "Redenering" ("Bekijk code" en het codeblok) | Achter Geavanceerd | `MessageContent.jsx` |
| Technische key onder "Technische details" bij een getal | Achter Geavanceerd | `CitedNumber.jsx` |
| Sleutel van de vaste maat en de vastlegging (issue en datum) in de uitklap van het label | Achter Geavanceerd | `VasteMaat.jsx` |
| "Download data als CSV" (bij meer tabellen "Tabel N als CSV" en "Tussenstap N als CSV (niet in het antwoord)"), "Download cijfers als CSV" en "Vraag opnieuw stellen" na een mislukte download | Achter Geavanceerd | `DataExport.jsx` |
| Keuze "Code per stap" in de gespreksexport; uit: een export zonder code | Achter Geavanceerd | `ConversationExport.jsx` |
| "Herhaal deze analyse" onder een antwoord met een CBS-tabel: de stand van nu naast die van toen, als tak; het antwoord en zijn controles blijven | Achter Geavanceerd | `HerhaalAnalyse.jsx`, `routes/herhaal.py` |
| Modelkiezer (invoerkader en zijbalk op een telefoon) en "Opnieuw met <ander model>"; uit: het standaardmodel, ook op de server | Achter Geavanceerd | `ChatInputFooter.jsx`, `ChatPage.jsx`, `routes/chat.py` (`_model`) |
| Modelaanbod als grens: alleen een model uit `AVAILABLE_MODELS`/`USER_MODELS` | Geen UI-functie | `core/config.py` (`toegestaan_model`) |
| Scopegrens: po/so/vo-vragen falen gesloten | Geen UI-functie | `tools/scopeprofiel.py` |
| Tokenbudget, limieten en de analyse-sandbox | Geen UI-functie | `core/tokenbudget.py`, `core/rate_limit.py`, `tools/sandbox.py` |
| `REPRODUCEER`- en `GEPUBLICEERD`-regels in het log | Geen UI-functie | `agent/`, `tools/` |
| Geplande functies | Indeling bij de bouw; een beschermende functie komt bij "Altijd aan" | — |

Zonder login is er geen eigen account: de browser houdt de keuze dan zelf, en de server begrenst het model alleen tot
het aanbod, zoals voorheen. Met login leest de server de instelling bij elke vraag en elk rapport uit de database,
nooit uit wat de client meestuurt.

### Controle na het antwoord

Code controleert elk antwoord tegen de opgehaalde data. Vindt de controle iets, dan krijgt het model één herkansing. Het stappenbudget geldt voor de hele vraag: de herkansing krijgt hooguit wat er van het budget over is, en na een op budget (of een afrondronde) geen tools meer. Wat daarna blijft, wordt per soort behandeld:

| Soort | Voorbeelden | Chat | Rapport |
|-------|-------------|------|---------|
| **Hard** | getal dat niet in de data staat, telling op afgekapte data, verkeerd schooljaar of verkeerde instelling in de selectie, getal of kenmerk bij de verkeerde rij, KPI-periode, een uitgeschreven rekensom die niet klopt (alleen chat), een telling ("10 van de 12") die niet klopt met de tabel in het antwoord (alleen chat), een dataset-ID dat niet in de catalogus staat en dat noch de vraag noch een toolresultaat noemde (alleen chat) | Het antwoord wordt ingehouden; de gebruiker ziet een vaste tekst met de meldingen eronder | Geweigerd |
| **Zacht** | label of opleidingsvorm, teleenheid, metatekst, verwijzing naar "resource 3", getal dat alleen de gebruiker noemde (een weerlegging citeert het ook), antwoord in de andere taal dan de vraag, u-vorm die de code niet kon omzetten, een vergelijking ("meer A dan B") die niet klopt met de tabel (alleen chat), een rangzin ("vierde van 17", "drie hogescholen hebben meer") die niet klopt met de tabel of de rang uit een eigen berekening (alleen chat), een "niet gevonden"-zin die op een afgekapte selectie rust (alleen chat) | Het antwoord blijft, met "Let op: …" eronder | Gemaakt, met een waarschuwing |

Een uitzondering in de chat: is het enige harde probleem na de herkansing een getal dat niet in de data staat, dan vervalt alleen de zin of tabelrij met dat getal (`agent/schrappen.py`). De rest wordt opnieuw gecontroleerd en de gebruiker ziet "Zinnen met een getal dat niet in de opgehaalde data staat, zijn weggelaten." Gaat het om een tabelrij, dan noemt de melding de rij bij haar eerste cel ("Tabelrijen met een getal … zijn weggelaten (rij: 2025/26)"). Valt er meer dan de helft weg, of blijft de rest hard, dan wordt het antwoord ingehouden zoals hierboven.

Welke controle hard is, staat in code: `hard()` in `agent/probleem.py`, toegepast in `agent/controles.py` en `agent/report_checks.py`.

### Welke beurten in het rapport komen

Bij "Genereer rapport" toont de app boven het veld met de onderzoeksvraag een checklist van de beurten met data: per beurt de vraag van de gebruiker (ingekort) en de bronregels van haar data. Alles staat standaard aan; het veld blijft van de gebruiker en wordt niet uit de keuze herschreven. De lijst en het filter zijn code (`agent/rapportselectie.py`), geen model, en er wordt niets op een gok aan- of uitgezet.

- **Een beurt** is een vraag van de gebruiker waarbij minstens één dataset ontstond (`session["data_vraag"]`). Een beurt die alleen data van een eerdere beurt hergebruikt, heeft geen eigen regel. Het antwoord op een verduidelijkingsformulier ("Telling: Personen") is geen eigen beurt en geen eigen vraag: de data erna hoort bij de vraag waarop het formulier volgde, en de checklist toont die vraag. De server herkent dat aan de volgorde en de vorm van de berichten (een antwoord heeft per vraag een regel "Kop: keuze" met een optie van het formulier), dus ook in een heropend gesprek. Laat de gebruiker het formulier liggen en typt hij een nieuwe vraag, dan is dat wel een eigen beurt; bij twijfel telt een bericht als vraag. Zet de gebruiker die beurt uit, dan gaan de vraag, het formulier en het antwoord samen weg.
- **De server filtert.** Het rapportverzoek (`generate_report`) kan `beurten` meesturen. De server controleert die tegen het gesprek en bouwt een weergave zonder de uitgezette beurten: hun vraag, datasets, rekenbewijs en figuren. Bronnen, definities, dataversie, de getal- en percentage-controle, de afwijkingen en wat een tool "beschikbare data" noemt volgen uit die weergave, dus een uitgezette beurt komt nergens terug. De overgebleven vragen krijgen opnieuw een nummer, en zonder bevestigde onderzoeksvraag is de eerste overgebleven vraag het onderwerp.
- **Zonder selectie, of met alles aan,** is het rapport hetzelfde als vroeger. Een lege selectie, een onbekend nummer of een selectie bij een gesprek zonder checklist wordt geweigerd met een melding, vóór er een run start; onbekende nummers negeren zou stil een ander rapport geven dan de gebruiker op zijn scherm kiest. De UI laat alles uit niet toe.
- **Eén uitzondering:** de herkomst van een gekozen dataset blijft tot zijn laadaanroep. Bouwt een beurt voort op de data van een uitgezette beurt, dan staat de bron van die laadaanroep in het rapport, want de data komt daar vandaan. De checklist zegt dat bij de beurt ("Bouwt voort op … Die bron blijft vermeld").
- **Bronnen en definities uit code.** Bij Bronnen en in de dataversie staan alleen gebruikte bronnen: wat de rapportrun las, en een berekening uit het gesprek waaruit het rapport een getal citeert, ook een getal onder 1.000 (geen jaartal). Een getal dat ook een berekening op een andere bron levert, telt voor geen van beide (`agent/report_bronnen.py`). Het definitieblok ("Gekozen definities") komt uit de bron: de teldefinitie van de gebruikte datasets, de opleidingsvormcodes, en de definities van de mbo-indicatoren (jaarresultaat, diplomaresultaat, nieuwe vsv'ers) die het rapport noemt, uit de uitvoer van `get_mbo_indicatoren` (`agent/report_definities.py`). Het model schrijft geen definities.
- **Geen checklist** zonder bewijs per beurt: heeft een dataset van het gesprek geen vraagnummer (een ouder gesprek, of een antwoord dat de geschiedenis niet meer haalt), of is er één beurt met data, dan toont de app alleen het veld en rust het rapport op het hele gesprek. Een heropend gesprek met bewijs per beurt (`beurtbewijs`, ADR-009) geeft dezelfde lijst als een levend gesprek.
- **Privacy:** de selectie wordt nergens bewaard; ze reist mee in het rapportverzoek. De vragen in de checklist komen uit het gesprek van de gebruiker zelf en staan niet in het log (alleen aantallen).

### De vorm van het rapport: Kort of Uitgebreid

In de rapportdialoog kiest de gebruiker de vorm van het rapport, Kort of Uitgebreid. De functie uit het profiel
vult alleen de beginkeuze in: Bestuurder en Directeur krijgen Kort, elke andere functie en geen functie Uitgebreid. Een
andere keuze geldt voor dat ene rapport; het profiel en de volgende dialoog veranderen niet. De keuze staat niet achter
"Geavanceerd".

| Vorm | Volgorde na de onderzoeksvraag | Figuren standaard aan | Tabellen uit het gesprek standaard |
|---|---|---|---|
| Kort | conclusie, figuren, tabellen, dan compact de reikwijdte (met de voorbehouden), definities en bronnen | hooguit 2 (meer kan, tot 4) | uit |
| Uitgebreid | reikwijdte, definities, figuren, tabellen, conclusie, bronnen (zoals vóór de keuze) | alle (hooguit 4) | aan |

- **De vorm leeft in code.** De server krijgt de vorm in het verzoek (`generate_report`, veld `vorm`) en leest de functie
  niet. Het model krijgt per vorm alleen een regel over de lengte van zijn tekst (`agent/rapportvorm.py`); welke secties
  er zijn en in welke volgorde staat in `frontend/src/rapportvorm.js` (HTML en Markdown) en `tools/rapport_docx/render.py`
  (Word), gelijk gehouden door `tests/fixtures/rapport_docx/volgorde.json`.
- **Wat beschermt, staat in beide vormen.** De afwijking van je vraag, de bronnen (met de verplichte zin van LCSK), de
  harde voorbehouden (afkapping, voorlopige cijfers, een figuur of tabel uit het gesprek die wegviel, "ten minste" bij een
  ondergrens), de definities en de verantwoording staan in Kort precies zo als in Uitgebreid; Kort zet ze alleen kleiner
  achteraan. De controles (`agent/report_checks.py`) zijn voor beide vormen dezelfde: een getal dat Uitgebreid
  tegenhoudt, houdt Kort ook tegen (`tests/test_rapportvorm.py`).
- **Twee A4'tjes.** Afgedrukt past een kort rapport van de vaste casus uit de persona-audit (een bestuurder, instroom en
  marktaandeel van een universiteit, zes pagina's in Uitgebreid) op hooguit twee A4'tjes
  (`tests/e2e/rapport-kort-print.spec.js`).
- De vorm staat in het manifest en in de verantwoordingsregel ("rapportvorm kort").

### Welke figuren in het rapport komen

Het rapport toont wat de gebruiker in de chat zag, en niets anders (besluit 18-11): het rapportmodel heeft geen grafiek- of kaarttool en tekent zelf niets. De checklist noemt per beurt de figuren die op haar data rusten, standaard aan; het rapport bevat precies de figuren die aanstaan, hoogstens vier. Zonder gekozen figuren, of in een gesprek zonder figuren, heeft het rapport alleen tekst.

- **Opnieuw gemaakt, niet gekopieerd.** De server legt bij elke figuur in de chat de stap vast die haar maakte (`agent/figuurstappen.py`): tool, argumenten, de titel van de figuur die de server maakte en de keys waarop ze rust. Het rapport draait die stap opnieuw (`agent/report_figuren.py`) via `tools.dispatch`, op de data die `herstel_data` terugzette, met dezelfde sandbox en scriptcontrole als in de chat. De figuur-JSON in het opgeslagen gesprek komt van de client en wordt nooit gelezen.
- **Een figuur trekt haar beurt mee.** Een figuur staat bij de beurt waarin de data van haar `data_key` ontstond. Kiest de gebruiker een figuur, dan gaan de beurten van al haar keys mee in de selectie; de server controleert de ids tegen het gesprek, en een onbekende id of meer dan vier wordt geweigerd.
- **Het model krijgt de figuren als gegeven.** De prompt beschrijft elke figuur uit code (titel, soort, reeksen of knopen en waarden); het model schrijft per figuur een titel en toelichting en de conclusie. De waarden van de figuren tellen als bewijs voor de controles; hun titels niet, want die schreef het model in de chat. Net als bij een toolresultaat telt een getal dat niet van de data afhangt niet mee (CH-27): bij een figuur uit een script draait de server dat script nog twee keer op verstoorde invoer en meet welke waarden in de figuur dan blijven staan (`analysis.figuurtoets`); bij een grafiek of kaart telt niet wat haar key als eigen berekening meedraagt (`scriptconstanten`). Een figuur zonder bron (een script dat geen data las, een key zonder bekende herkomst) bewijst niets. Alle controles (getallen, percentages, figuurverwijzing, bronregel onder de figuur, periode in de titel) gelden voor deze figuren.
- **Lukt een figuur niet meer** (data niet te herstellen, een fout in het script, een lege figuur), dan valt ze weg met de regel "Deze figuur uit het gesprek kon niet opnieuw gemaakt worden." vooraan in wat het rapport niet beantwoordt. Het rapport wordt daarom niet geweigerd.
- **Een figuur blijft zoals ze was.** Het rapport snijdt een figuur niet meer bij tot een periode in een titel (dat deed eerder een figuur van het rapportmodel). Herladen data kan afwijken van de chat; de melding "data is herladen" en de bronregel blijven.
- **Kort zet er standaard twee aan.** Met de vorm Kort staan in de dialoog standaard de eerste twee figuren aan; de
  gebruiker kan er meer aanzetten, tot vier. Een figuur die de gebruiker zelf aan- of uitzette, houdt die keuze als hij
  van vorm wisselt.
- **Soort grafiek: een ander passend type.** Onder elke figuur met een keuze kan de gebruiker in de keuzelijst "Soort grafiek" een ander grafiektype kiezen dat bij haar data past; standaard staat het type uit de chat, en het aanbevolen type staat erbij met de reden. Welke typen passen, zegt één regel in code (`tools/plot.py::grafiekregel`), dezelfde die `chart_type="auto"` in de chat volgt: een tijdreeks een lijn of staven (nooit een taart), een aandeel in hooguit vijf delen staven of een taart, stromen een sankey of staven, een kaart een kaart of staven. Een figuur uit een script of met maar één passend type is een vaste figuur. De server controleert het gekozen type tegen die opties (`rapportselectie.kies`) en tekent de figuur opnieuw via `tools.dispatch` met de eigen stap: dezelfde key en kolommen, alleen het type anders (`agent/figuursoort.py`). Bewijs en beschrijving komen uit de nieuwe figuur; lukt ze niet, dan valt ze weg zoals hierboven.

### Welke tabellen uit het gesprek in het rapport komen

Een tabel uit het chatantwoord mag mee naar het rapport als de gebruiker haar kiest (besluit 09-12-2026). De
checklist noemt per beurt elke tabel uit het antwoord ("Tabel: <kop>"), standaard aan bij Uitgebreid en uit bij Kort; een
eigen keuze blijft staan als de gebruiker van vorm wisselt. Hoogstens vier.

- **Alleen tekst die de server schreef.** Een chattabel komt niet uit één tool, zoals een figuur; het model stelde haar
  samen. De server leest haar daarom uit het antwoord dat hij zelf in de sessie zette (`agent/mdtabel.py`, een tabel in
  een codeblok telt niet); na heropenen alleen uit een antwoord met een rij in `beurtbewijs`, dezelfde regel als
  `eerdere_antwoorden` (ADR-009). De client stuurt alleen ids; tabeltekst van de client telt nooit, en een afgebroken
  antwoord levert geen tabel.
- **Elke cel door de controles.** Vóór een gekozen tabel het rapport in gaat, toetst `report_checks.tabelproblemen` elke
  cel tegen het bewijs van de gekozen beurten (hun data, rekenbewijs, de datasetcontext en de waarden van de vaste
  figuren): de getallen, de percentages, de tabelbinding en de rijbinding, dezelfde controles als op de tekst van het
  rapport. De chatcontrole van toen is geen bewijs dat de data van het rapport dezelfde is.
- **Faalt een cel, dan valt de tabel weg**, met de regel "Een gekozen tabel uit het gesprek is weggelaten: niet elk getal
  erin kwam terug in de data van het rapport." vooraan in wat het rapport niet beantwoordt. Het rapport wordt daarom niet
  geweigerd.
- **Ongewijzigd in het rapport.** Een geslaagde tabel staat in HTML, Word en Markdown met dezelfde rijen, kolommen en
  getallen als in de chat, ook "≥" en "ten minste". Het model krijgt haar als "Vaste tabellen" en schrijft er alleen een
  titel en een toelichting bij; die toelichting gaat door de gewone controles. Een gekozen tabel trekt haar beurt mee in de
  selectie, en haar bron staat onder de tabel.

### Taal, decimale komma en aanspreekvorm

Besluit van de product owner (14 oktober 2026): het antwoord is in de taal van de vraag, een Nederlands antwoord schrijft decimalen met een komma, en de app spreekt de gebruiker aan met je/jij, nooit met u. De code dwingt dat af; de regels in `prompts/system.md` en `prompts/report.md` zijn een hulpmiddel, geen garantie.

| Regel | Hoe de code het doet |
|-------|----------------------|
| **Taal van de vraag** | `agent/antwoordtaal.py` bepaalt de taal van de vraag met een woordenlijst (nl/en; bij een korte of gemengde vraag beslist de code niets) en zegt het model per beurt in welke taal het antwoordt. Na een verduidelijkingsformulier beslist de oorspronkelijke vraag met de gekozen opties, niet alleen de tekst van de keuzes ("Sector: mbo"). Een antwoord dat duidelijk in de andere taal is, krijgt één herkansing. Ook de kop van de onderzoeksvraag staat in de antwoordtaal: "Research question:" in een Engels antwoord, "Onderzoeksvraag:" in een Nederlands; het rapportvoorstel herkent beide. |
| **Decimale komma** | `agent/getalnotatie.py` zet in een antwoord dat niet Engels is 3303 om naar 3.303 en 56.4% naar 56,4%. Een Engels antwoord houdt de notatie van het model. De getalcontrole leest beide spellingen als hetzelfde getal. |
| **Je/jij** | `agent/aanspreekvorm.py` zet in het eindantwoord, de modeltekst van het rapport, de verduidelijkingsvraag en de meldingen een u-vorm om ("het getal dat u noemt" wordt "het getal dat je noemt", "jullie instelling" wordt "je instelling"). `agent/aanspreekcontrole.py` meldt wat daarna nog over is. |

**Liever u dan kapot Nederlands.** Na "u" verandert het werkwoord soms ("wilt u" wordt "wil je", "heeft u" wordt "heb je") en soms niet ("moet u" wordt "moet je"). Zonder woordenboek is dat niet te raden, dus zet de code alleen werkwoorden uit een vaste lijst om. Per zin geldt alles of niets: blijft er in een zin een u-vorm over die niet zeker om te zetten is ("Verlangt u een uitsplitsing?"), dan blijft die hele zin zoals het model hem schreef; de andere zinnen gaan wel om. "Jullie" wordt alleen "je" vóór instelling, opleiding(en) of school. Code, links, HTML, de eigen Bronnen-sectie van het model, en in een rapport de onderzoeksvraag, de titel, de definities en de bronnen blijven ongemoeid: dat zijn citaten van de gebruiker of de bron.

**Zacht, met één herkansing.** Een antwoord in de verkeerde taal en een overgebleven u-vorm zijn zachte problemen: het model krijgt één herkansing, en blijft het probleem, dan staat er "Let op: …" onder het antwoord. Ze houden een antwoord nooit in: het gaat om de vorm, niet om de data. Een rapport krijgt bij een overgebleven u-vorm ook één herkansing en daarna een waarschuwing, nooit een weigering; de taal van een rapport is altijd Nederlands. Eén herkansing en niet meer, omdat elke modelronde tijd en geld kost. Om dezelfde reden kijkt de controle op de aanspreekvorm naar de tekst ná de omzetting: alleen een u-vorm die de code niet kon herstellen kost een herkansing, en een zin die de code zelf omzet niet. In het log staan beide controles per antwoord in de regel `CONTROLES` (`verkeerde_antwoordtaal`, `overgebleven_u_vorm`).

Buiten de je-vorm vallen de dashboards en de redeneerkaart (wat het model onderweg herzag). Vaste teksten uit de app zijn Nederlands, ook bij een Engelse vraag; vertalen is een vervolgstap.

### Transparantie: de AI-melding en de markering

Vóór de eerste vraag staat in de lege chat, ook op een telefoon, dat je met een AI-assistent praat en dat een AI-model de antwoorden schrijft. Tekst van het model is machine-leesbaar gemarkeerd met `ai_generated`: in de chat-API, het HTML-, Markdown- en Word-rapport; de CSV en de MCP-server zeggen met `false` dat er geen modeltekst in staat. De dashboards hebben geen modeltekst en geen markering. Besluit en reikwijdte: [AI Act art. 50](compliance/ai-act-art-50.md).

---

## Eval framework

Het project heeft een uitgebreid eval-systeem om de kwaliteit van antwoorden te meten.

### Ground-truth vragen

5 vragen met bekende juiste antwoorden, Elk evalueert een andere complexiteit:

| Vraag | Wat het test |
|-------|-------------|
| Trend-analyse | Meerjarige trend + grafiek |
| Marktaandeel | Berekening + filteren |
| Herkomst-concurrentie | Geografische analyse + aggregatie |
| Arbeidsmarkt-aansluiting | Cross-bron (CBS arbeidsmarkt) |
| VSV-regio | Niche dataset + percentage |

Elke vraag definieert:
- Verwachte datasets en tool-flow
- Referentiewaarden met tolerantiepercentages
- Verplichte termen die in het antwoord moeten voorkomen

### IJkwaarden rechtstreeks uit de bron

De bronwaarheid-cases (`ijk-*` en de bijbehorende `weigering-*` in `evaluations.json`) stellen ongehulpte,
natuurlijke vragen en toetsen het antwoord tegen waarden die `scripts/ijkwaarden.py` rechtstreeks bij CBS
(OData), DUO en RIO (`onderwijsbronnen`) ophaalt, buiten `tools/` om: een fout in de tools verandert de ijkwaarde niet
mee. De vastgelegde stand staat in `tests/e2e/ijkwaarden.json`, per waarde met bron, selectie, eenheid,
schooljaar, CBS-status en ophaaldag; een eval verwijst ernaar (`data_points.ijkwaarden`) en is exact, zonder
tolerantie. Zonder `--schrijf` toont het script elk verschil met de bron en faalt het; een nieuwe stand is een
bewuste stap in een MR. Definities: `tests/ijkwaarden/README.md`. Met `TEST_REPEATS=3` loopt elke vraag drie
keer per model en schrijft de runner het slagingspercentage per model en vraag naar
`eval_results/slagingspercentage-<datum>.json`; één fout in drie beurten telt. Een case met `expected.herhalingen`
(een geheel getal vanaf 1) loopt minstens dat aantal keer per model, ook bij `TEST_REPEATS=1`; de verslagen tellen de
runs per vraag uit de runs zelf, en de drempel van een kritieke vraag volgt dat aantal. `scripts/betrouwbaarheid.py` maakt van een
run de rij voor de pagina "Betrouwbaarheid per release"; die pagina staat pas op de site als er een eerste run is. Het
script weigert een verslag waarin `gebruikt` bij een model een ander model noemt, en ook een verslag zonder `gebruikt`
(van een runner van vóór deze controle): daarvan is de herkomst van het model onbekend. Draai zo'n run opnieuw.

Per run staat in `eval_results/runs.jsonl` naast de uitslag ook het volle antwoord (`content`) en de volle tooluitvoer
(`toolResults`: per tool de naam en de uitvoer zoals de server die stuurt, hoogstens 2000 tekens per tool), zonder
inkorting door de runner. Zo rust een oordeel achteraf niet op de eerste 400 tekens uit de log. De scorer leest dezelfde
volle tooluitvoer: ook een waarde na teken 500 telt als bron.

**Betrouwbaarheid per release terugzetten.** De pagina `docs/betrouwbaarheid.md` staat niet in de navigatie en niet op de
site (`exclude_docs` in `mkdocs.yml`), zolang er geen gemeten rij is; het script en de data blijven staan. Terugzetten
vraagt een `eval:bronwaarheid`-run met de `EVAL_*`-gegevens op een commit van `main`, daarna de rij uit
`scripts/betrouwbaarheid.py` (zie `docs/promoten.md`, stap 0), en dan de pagina uit `exclude_docs` halen en in de
navigatie zetten, met een link vanaf de gebruikerspagina over betrouwbaarheid.

### Metamorfe tests

IJkwaarden en gouden tests toetsen losse getallen. De metamorfe tests in `tests/metamorf/` toetsen de relaties tussen
uitkomsten van de rekentools (`query_data`, `compute_kpi`, `get_maat`, `koppel_data`), zonder de juiste uitkomst te
kennen: twee wegen naar hetzelfde getal moeten hetzelfde geven. Ze draaien in de gewone testjob op bevroren, verzonnen
fixtures met de vorm van DUO en CBS, zonder netwerk.

| Relatie | Wat de test eist |
|---|---|
| Delen en totaal | de som over sectoren of leerwegen (CBS: mannen + vrouwen) = het totaal van dezelfde selectie zonder uitsplitsing |
| Sectoren en landelijk | mbo + hbo + wo = landelijk waar de bron additief is; bij een niet-additieve CBS-maat (hbo + wo > HO-totaal) juist geen gelijkheid, en de som wordt geweigerd |
| Reeks en los jaar | jaar n uit een reeks = dezelfde vraag voor alleen jaar n |
| Volgorde | een andere rijvolgorde of filterwaardevolgorde geeft hetzelfde resultaat |
| Fusie | A + B vóór de fusie = de opvolger na omrekening, waar DUO omrekent; DUO's verantwoording uit XBRL rekent niet om, en de vaste regel zegt dat |
| Verschil | `compute_kpi` delta tussen jaar a en b = waarde b - waarde a uit `query_data` |
| Onderdrukte cel | met een onderdrukte cel is de som een ondergrens: som ≤ totaal, nooit gelijk, met het ondergrenslabel |

Of de relaties iets vangen, toetst `tests/metamorf/test_scherpte.py`: elke relatie draait tegen drie opzettelijk
kapotte varianten (`-1` niet maskeren, een rij dubbel tellen, het jaar verschuiven) en per variant moet er minstens één
falen. Breekt een relatie in de tool echt, dan wordt dat een apart issue en is de test tot dan `xfail` met dat
issuenummer. Uitleg en de stand per mutatie: `tests/metamorf/README.md`.

### Scoring (per vraag, max 100 punten)

| Criterium | Punten | Wat het meet |
|-----------|--------|-------------|
| Search efficiency | 20 | `search_catalog` binnen limiet (≤3x, `SEARCH_CATALOG_LIMIT`) |
| Juiste tools | 20 | Verwachte tools aangeroepen |
| Dataset match | 20 | Verwacht dataset-ID gevonden |
| Inhoudelijke kwaliteit | 20 | Verplichte termen aanwezig |
| Geen hallucinatie | 10 | Getallen alleen als data-tools zijn aangeroepen |
| Geen timeout | 10 | Antwoord binnen tijd geretourneerd |

### Toolaanroepen met argumenten (`must_call`)

`must_contain_tools` toetst alleen of een tool is aangeroepen. Een antwoord dat het juiste getal noemt via een verkeerde
selectie (vorm, jaar, maat) kan zo slagen. `expected.must_call` toetst ook de argumenten: een lijst van asserties
`{ tool, args?, min_count? }` op de `input` van elke `tool_start` (`tests/e2e/toolasserties.js`).

- `tool`: de toolnaam; `get_duo_data|get_maat` is één van beide.
- `args`: een deelverzameling van de input. Geneste objecten worden recursief vergeleken, een lijst moet gelijk zijn
  (zelfde waarden en volgorde) en een waarde strikt (`2025` is niet `"2025"`).
- `min_count`: hoeveel aanroepen met die `args` er minstens zijn; standaard 1. `0` betekent "mag niet": elke passende
  aanroep faalt.

```json
"must_call": [
  { "tool": "get_maat", "args": { "maat": "ingeschreven_personen_ho", "vorm": "voltijd",
                                  "schooljaren": ["2021/22", "2022/23", "2023/24", "2024/25", "2025/26"] } },
  { "tool": "get_cbs_data", "args": { "selectie": { "dimensies": { "Geslacht": "4000" } } } },
  { "tool": "get_duo_data|get_cbs_data|get_maat", "min_count": 0 }
]
```

- **Een misser faalt de run** met een eigen regel in `fouten`, bijvoorbeeld
  `must_call: get_maat {"vorm":"deeltijd"}: 0 aanroepen, minstens 1`. De punten van de score veranderen niet.
- Een ontbrekende aanroep is een data-eis: een vooraf vastgelegde beperking (`acceptable_outcomes`) vervangt hem. Een
  verboden aanroep (`min_count: 0`) en een ongeldige assertie blijven altijd een fout.
- **Een ongeldige assertie** (geen lijst, geen toolnaam, een onbekende sleutel, een negatieve of halve `min_count`) laat
  de run falen (`must_call ongeldig: …`), nooit een stille pass. `score-unit.mjs` toetst elke `must_call` in
  `evaluations.json` en dat elke tool erin bestaat.
- Bij een weigering (`must_refuse`) telt een verboden datatool als fout naast "weigert niet" en "verzonnen getallen",
  en ook een term uit `must_not_mention` (zoals de algemene vaste weigerzin bij `weigering-terugrekenen-cbs`).
- **De uitslag per assertie** staat in de log van de run (`Toolasserties: …`), per run in `eval_results/runs.jsonl` en
  per model, vraag en assertie (runs en geslaagd) in `eval_results/must_call-<datum>.json`.

Zes cases hebben er nu een: `ijk-hu-voltijd-reeks` (`get_maat` met vorm en schooljaren), `ijk-mbo-vrouwen`
(`get_cbs_data` met `Geslacht` `4000`), `ijk-mbo-studenten-landelijk`, `geslacht-opleiding-exact`,
`vergelijkingsgroep-chat` (de tool `vergelijkingsgroep`) en de weigering `weigering-geen-data` (geen datatool).

### Het formulier (`expected.formulier`)

`expected.formulier` leest de vragen van het `clarification`-event, uit code (`agent/vaste_vragen.py`) of van het model
(`tests/e2e/formulierasserties.js`; `chatstream.js` bewaart het eerste formulier van de beurt):

```json
"formulier": { "sleutels": ["termijn"], "niet_aanbevolen": ["Aantal"] }
```

- `sleutels`: de `sleutel` van elke vraag die in het formulier moet staan, ook als hij pas na een keuze verschijnt
  (`alleen_bij`). Een misser: `formulier: vraag ontbreekt: termijn`.
- `niet_aanbevolen`: hoofdletterongevoelige regexen, zoals `must_mention`. Bij geen vraag mag het label van de
  aanbevolen optie erop passen. Een misser: `formulier: diploma_ho: aanbevolen "Aantal diploma's" mag niet (Aantal)`.
- `zonder_sleutels`: de `sleutel` van elke vraag die niet in het formulier mag staan, bijvoorbeeld `definitie` bij
  "Hoeveel eerstejaars bachelor in het wo?". Een misser: `formulier: vraag mag niet: definitie`.
- Met `sleutels` of `niet_aanbevolen` faalt de case zonder formulier (`formulier: geen formulier`). Een case met alleen
  `zonder_sleutels` slaagt ook zonder formulier: geen formulier vraagt niets wat niet mag. Een ongeldige assertie (geen
  object, een onbekende sleutel, geen lijst van namen, een kapotte regex) laat de run falen (`formulier ongeldig: …`).
- De missers staan altijd in `fouten`, ook als de beurt op het formulier stopt of een beperking is aanvaard. De uitslag
  staat in de log van de run (`Formulier: …`).

Het formulier van het model (`formulier_voorleggen`) is een halt-tool: de stroom heeft dan `message_cancel` en een
`clarification`, geen `tool_start` en geen `message_end`. `chatstream.js` telt het eerste formulier met `vragen` van de
beurt daarom als aanroep van `formulier_voorleggen` met input `{ vragen }`, zodat `must_call` op `formulier_voorleggen`
het formulier ziet, uit code of van het model. Het telt niet in `toolCalls`: de zoeklimiet en `total_tools` blijven
gelijk. Het oude formaat (`vraag` en `opties`, zonder `vragen`) is geen aanroep.

Een beurt die op het formulier eindigt (een formulier, geen `message_end`) is een geldig einde voor een eval die het
formulier verwacht: een case met `expected.formulier` of met een `must_call` die `formulier_voorleggen` vraagt (niet met
`min_count: 0`). De poorten "geldig einde" en "tekst" slagen dan; "geen fout" en "geen timeout" gelden nog, en een
afgebroken of gedeeltelijk einde blijft ongeldig. Bij elke andere eval faalt een beurt zonder `message_end` op beide
poorten, ook met een formulier.

Eén case heeft er nu een: de vage maatvraag `scope-rendement-formulier` ("Wat is het rendement van onze instelling?").
Het formulier moet de termijn vragen en mag geen aantal aanbevelen. Het formulier uit code (het profiel diploma's in
`agent/telprofielen/diplomas.py`) doet dat: een rendementsvraag aan het ho krijgt de vraag `termijn` (na 4, 5 of 7 jaar,
5 aanbevolen), aan het mbo de diploma's na 3 jaar per eerstejaars als aanbevolen optie (`get_rendement_mbo`, naast het
aantal en het diplomaresultaat). `score-unit.mjs` toetst de vorm en de uitslag op
een nagebootst formulier, zonder app en zonder LLM; `tests/test_telprofiel_rendement.py` toetst het formulier uit code.

Het harnas (`tests/e2e/gesprek.js`) beantwoordt een formulier zelf, zodat een eval niet bij het formulier stopt: het
stuurt één `clarification_form`-frame met per zichtbare vraag de aanbevolen optie (anders de eerste; bij `meerdere` de
aanbevolen opties). Een vraag met `alleen_bij` die niet vervuld is door de gekozen waarde van de andere vraag krijgt geen
antwoord. Een eval of test kan een keuze opgeven die de aanbeveling vervangt: `gesprek.vraag(tekst, timeoutMs, { formulier:
{ termijn: 'Na 4 jaar' } })`, ook via `losseVraag`. Het resultaat van `vraag()` heeft `formulieren: [{ id, vragen }]` met alle
formulieren van de beurt. Een lege of ongeldige lijst met vragen eindigt de beurt met een regel in het log; het oude formaat
(`opties`, antwoord via `clarification_choice`) blijft werken. Het frame komt uit `antwoordFrame`
(`tests/e2e/formulierantwoord.js`); `score-unit.mjs` toetst het op een nagebootst event. Het resultaat heeft ook
`gebruiktModel`: het model uit `manifest.model` van `message_end`. Noemt de server een ander model dan het gevraagde, dan
krijgt de beurt de fout "model X niet beschikbaar, Y gebruikt" (`modelVanEinde` in `tests/e2e/chatstream.js`, getoetst
in `model-unit.mjs`).

### De vervolgvragen (`expected.vervolgvragen`)

`expected.vervolgvragen` leest de vervolgknoppen uit `message_end` (`vervolgvragen`, uit code in
`agent/vervolgvragen.py`; `chatstream.js` bewaart ze, `tests/e2e/vervolgasserties.js` toetst ze):

```json
"vervolgvragen": { "elk_noemt": ["Albeda", "landelijk"] }
```

- `elk_noemt`: hoofdletterongevoelige regexen, zoals `must_mention`. Elke vervolgvraag moet op minstens één ervan
  passen. Een misser: `vervolgvragen: noemt geen van de verwachte termen: <vraag>`.
- Een beurt zonder vervolgvragen slaagt: een knop die de afbakening zou loslaten, mag ook afvallen. Een ongeldige
  assertie (geen object, een onbekende sleutel, een lege of geen lijst, een kapotte regex) laat de run falen
  (`vervolgvragen ongeldig: …`). Haalt de beurt de poorten, dan staan de missers in `fouten`, ook naast een aanvaarde
  beperking; de uitslag staat in de log (`Vervolgvragen: …`).

De case `vervolgvragen-houden-instelling-vast` (profiel Albeda, "Hoe komt het dat het aantal eerstejaars in de techniek
daalt?") eist dat elke knop Albeda noemt of zegt dat hij landelijk is. `score-unit.mjs` toetst de vorm en de uitslag
zonder app en zonder LLM.

### Gedragstests (Playwright E2E)

- **Scope-discipline:** vage vraag moet een verduidelijkingsformulier activeren (niet direct data ophalen); de prompt
  stuurt het model naar `formulier_voorleggen`; de test slaagt op elk formulier (het `clarification`-event) en op een
  aanroep van `formulier_voorleggen`
- **Catalog-flow:** `search_catalog` → `dataset_details` (two-stage retrieval)
- **Toon-check:** zakelijke toon, geen fluff of complimenten (regex-detectie)
- **Cross-model vergelijking:** beide modellen vinden dezelfde datasets en vergelijkbare getallen. De vergelijking meet
  alleen modellen uit `AVAILABLE_MODELS`/`USER_MODELS`, met Geavanceerd aan voor het eval-account: een model daarbuiten
  laat de run vóór de eerste vraag falen, en een antwoord van een ander model dan het gevraagde (`manifest.model`) laat de
  test falen
- **Rapport volgt de keuze:** de rapporteval (`rapport-bijsturing.spec.js`) speelt ook een gesprek waarin de gebruiker bij
  Genereer rapport een zijsprong uitzet (`rapport-zijsprong-uit`): het rapport noemt die nergens, ook niet in de
  bronnen of de dataversie (`spec_niet` in `tests/e2e/rapportscenarios.json`)
- **Weigeringen:** vragen zonder open data, buiten de reeks, over een niet-bestaande opleiding of instelling of over een
  toekomstig jaar moeten geweigerd worden, zonder getal dat niet uit een tool komt (`expected.must_refuse` in
  `tests/e2e/evaluations.json`, gescoord door `refusal.js`). Ze zijn kritiek: een weigering moet in elke herhaling
  slagen (`docs/promoten.md` in de repository, stap 0)

### Bekende beperkingen

Transparantie over wat nog niet getest is:

- Multi-turn gesprekken buiten het rapport: alleen de rapporteval (`rapport-bijsturing.spec.js`) speelt een gesprek
  van meer beurten, als opmaat naar een rapport
- De sandbox van `run_analysis` is geen kernelgrens: een ontsnapping uit Python draait als dezelfde gebruiker als de server.
  Met `RUN_ANALYSIS_ENABLED=false` staat de tool uit (verplicht zodra instellingsdata meedoet, tenzij een aparte runner
  de scripts draait); wat het kindproces wel en niet bereikt, staat in [Isolatie van run_analysis](sandbox-isolatie.md)
- Reference values kunnen verouderen na dataverversing; voor de ijkwaarden maakt `scripts/ijkwaarden.py` dat zichtbaar

---

## Productiemonitoring

- **Health check:** `GET /health` retourneert `{"status":"ok"}`
- **Logging:** gestructureerde logging op INFO-niveau. Per tool-aanroep staan op INFO `GEHEUGEN` (toolnaam, geheugen van
  proces en datastore) en `REPRODUCEER` (toolnaam met alleen lengte en hash van de snippet, `tekst_kenmerk`). De
  argumenten (`TOOL CALL`), het resultaat (`TOOL RESULT`) en de snippet zelf staan alleen op DEBUG, want ze bevatten
  tekst uit de vraag (`Agents.md`, "Logs: geen gebruikerstekst op INFO+")
- **Reproduceerbaarheid:** de Python-snippet van een datastap staat in de chat en in de export (met de instelling
  "Geavanceerd"), niet in het log op INFO
- **Eval resultaten:** uitvoer van evalruns komt lokaal in `eval_results/` (niet in git, zie `.gitignore`); de CI-job `eval:bronwaarheid` bewaart ze 90 dagen als artifact
- **Bron-ping:** de geplande CI-job `bron:ping` (schema op `main` met `BRON_PING=1`, ook met de hand via "Run pipeline") roept elke bron één keer aan door de toollaag; een rode geplande pipeline is het signaal
- **Tokengebruik:** per run (vraag, rapport) één regel `TOKENS` (INFO) met model, aantal modelaanroepen, invoer, uitvoer en gelezen en geschreven cache. De regel draagt het verbindings-ID; `VERBINDING open` noemt bij dat ID het pseudoniem `gebruiker=` (een HMAC met `LOG_HASH_SECRET`; zonder dat geheim `-`, want een kale hash van een e-mailadres is terug te rekenen). Per modelaanroep precies één regel `MODELAANROEP` (INFO), zonder gebruikerstekst: model, uitkomst (`ok`, `gestopt` na de stopknop of het stopsignaal van de grens, `afgebroken_runlimiet` als de harde grens van de run (`RUN_TIMEOUT_S` plus de uitloop) of van het rapport (`GENEREER_TIMEOUT_S`) een vastzittende aanroep afbrak, `geannuleerd` bij een annulering van buitenaf zoals een gesloten WebSocket, reset of ander gesprek, of anders het fouttype), de seconden tot de provider antwoordde (`open`, inclusief wachten na een rate limit of time-out), tot de eerste chunk en tot het einde (`totaal`, bij een afbraak de duur tot de afbraak), en de uitvoertokens. Een veld dat niet bereikt werd, staat op `-`. Per chatbeurt één regel `BEURT` (INFO), zonder vraagtekst: model, `rondes` (de modelrondes met tools van de eerste ronde en de herkansing samen, zoals het stappenbudget telt; de afrondronde en de herkansing zonder tools niet) en `eerste_tekst` (seconden van het begin van de beurt tot de eerste antwoordtekst naar de client, ook tekst vóór een toolaanroep; `-` bij een beurt zonder tekst). Een rapport streamt geen tekst en krijgt geen `BEURT`. Daarop kiest de app `LITELLM_REQUEST_TIMEOUT`
- **Herkomstlog:** per gepubliceerd resultaat één regel `GEPUBLICEERD` (INFO) met soort, data-keys en versies; de selectiestappen op DEBUG
- **Metrics:** `GET /metrics` in het tekstformaat van Prometheus, per pod; zie hieronder

### Metrics (`GET /metrics`)

Het eindpunt is niet openbaar en staat niet in het OpenAPI-schema.

- **Zonder `METRICS_TOKEN`** bestaat het niet: 404, net als een onbekende route. Zo staat het op elke omgeving tot het
  token in het secret staat.
- **Met `METRICS_TOKEN`** (een geheim uit `onderwijsdata-chat-secrets`, `optional: true` in
  `manifests/<omgeving>/values.yaml`; de koppeling staat op test, de waarde zet de beheerder via SOPS) vraagt elk verzoek `Authorization: Bearer <token>`; zonder of met een
  fout token 401. De vergelijking is constant-time. De scraper van het platform krijgt hetzelfde token
  (`authorization.credentials` in een ServiceMonitor of `bearer_token_file` in een scrape-config).
- **Per pod, één proces:** de standaardregistry van `prometheus_client` zonder multiprocess-modus; de Dockerfile start
  één uvicorn-proces. De procesmetrics van de bibliotheek (`process_resident_memory_bytes`, `process_cpu_seconds_total`,
  `python_gc_*`) komen mee. Een herstart zet de tellers op nul; PromQL `rate()` en `increase()` vangen dat op.
- **Labels zijn begrensd:** het routesjabloon (`/api/conversations/{conv_id}`, nooit het pad), de methode (een onbekende
  wordt `ANDERS`), de statuscode, de modelnaam uit het aanbod, de namen van de controles en tools van de app (een andere
  naam wordt `overig`) en vaste woorden. Geen gebruikersnaam, pseudoniem, sleutel-ID of vraagtekst
  (`tests/test_metrics.py` toetst de labelsets).

| Metric | Soort | Labels | Wat |
|---|---|---|---|
| `edudata_http_requests_total` | counter | `method`, `route`, `status` | HTTP-verzoeken (geen WebSocket); `route="<geen route>"` als geen route paste |
| `edudata_http_request_duration_seconds` | histogram | `method`, `route` | Duur tot het antwoord klaar is (bij een gestreamd antwoord tot het einde) |
| `edudata_http_server_errors_total` | counter | `method`, `route` | Verzoeken met een 5xx, ook de 503 van `/ready` en een druk dashboard |
| `edudata_websockets_open` | gauge | | Open chatverbindingen op deze pod |
| `edudata_websockets_per_user_max` | gauge | | Het grootste aantal open verbindingen van één gebruiker, zonder te zeggen wie |
| `edudata_runs_running` | gauge | `pool` (`chat`, `dashboard`, `mcp`) | Lopende runs per wachtrij; `mcp` alleen met `MCP_API_KEYS` |
| `edudata_sandbox_running` | gauge | | Lopende sandboxprocessen van `run_analysis` |
| `edudata_concurrency_limit` | gauge | `counter` | De grens van elke teller hierboven (`websockets_total`, `websockets_per_user`, `chat`, `dashboard`, `mcp`, `sandbox`) |
| `edudata_model_calls_total` | counter | `model`, `outcome` | Modelaanroepen; `outcome` is die van `MODELAANROEP` (`ok`, `gestopt`, `geannuleerd`, `afgebroken_runlimiet`), een fouttype telt als `fout` |
| `edudata_model_call_errors_total` | counter | `model` | Mislukte modelaanroepen: `fout` en `afgebroken_runlimiet` |
| `edudata_model_call_duration_seconds` | histogram | `model` | Duur van een modelaanroep (`totaal` in `MODELAANROEP`) |
| `edudata_model_first_chunk_seconds` | histogram | `model` | Tijd tot de eerste chunk (`eerste_chunk`), per aanroep die er een kreeg |
| `edudata_model_tokens_total` | counter | `model`, `direction` (`input`, `output`) | Tokens per run, zoals `TOKENS` |
| `edudata_beurt_eerste_tekst_seconden` | histogram | `model` | Per chatbeurt de tijd tot de eerste antwoordtekst naar de client (`eerste_tekst` in `BEURT`); een beurt zonder tekst telt niet |
| `edudata_beurt_modelrondes` | histogram | `model` | Per chatbeurt het aantal modelrondes met tools (`rondes` in `BEURT`) |
| `edudata_sandbox_runs_total` | counter | `outcome` (`ok`, `fout`, `timeout`, `gestopt`, `bezet`, `weigering`) | Scripts van `run_analysis`; `weigering` is een aanroep met `RUN_ANALYSIS_ENABLED` uit |
| `edudata_sandbox_timeouts_total` | counter | | Scripts die na de tijdslimiet (10 s) zijn afgebroken |
| `edudata_limiter_refusals_total` | counter | `limiter` | Geweigerd door een limiet: de rate limits (`login`, `bericht`, `feedback`, `feedback_algemeen`, `rapport_docx`, `mcp_ip`, `mcp_sleutel`) en de volle plaatsen (`runplaatsen_chat`, `runplaatsen_dashboard`, `mcp_plaatsen`, `sandbox`, `verbindingen`) |
| `edudata_limiter_db_fallback_total` | counter | `limiter` | Pogingen die een limiet in het geheugen van de pod telde omdat de database niet bereikbaar was (fail-open, `core/rate_limit.py`) |
| `edudata_controle_uitkomsten_total` | counter | `controle`, `uitkomst` (`hard`, `zacht`, `niet_gecontroleerd`, `ok`) | Per antwoord per controle de uitkomst, zoals de regel `CONTROLES`; `controle` is een naam uit `CONTROLENAMEN` (`agent/controles.py`) of `overig` |
| `edudata_herkansingen_total` | counter | | Antwoorden die na een controle zijn ingetrokken en herschreven (`HERKANSING`) |
| `edudata_ingehouden_antwoorden_total` | counter | | Antwoorden die na de herkansing nog een hard probleem hadden en zijn ingehouden (`ANTWOORD INGEHOUDEN`) |
| `edudata_stappenbudget_op_total` | counter | | Vragen waarvan het stappenbudget op was; er volgde een afrondronde zonder tools (`STAPPENBUDGET OP`) |
| `edudata_tool_weigeringen_total` | counter | `tool`, `reden` (`op_slot`, `limiet`, `afgekapt`) | Toolstappen die op slot gingen (`TOOL OP SLOT`), over hun limiet gingen (`TOOL LIMIET`) of afgekapt werden (`TOOL_AFGEKAPT`); `tool` is een tool van de app of `overig` |

### SLO's (voorstel)

Interne doelen om de metrics op te lezen, geen afspraak met gebruikers: publiek blijft de beschikbaarheid best effort
(ADR-011, [Problemen oplossen](product/problemen-oplossen.md#als-de-assistent-wordt-bijgewerkt-of-even-niet-bereikbaar-is)). De waarden zijn een startpunt; stel ze bij na een maand meten.

| SLO | Doel | Zo lees je het af |
|---|---|---|
| Beschikbaarheid | 99% van de HTTP-verzoeken zonder 5xx, over 30 dagen; daarnaast `up` van de scrape | `1 - sum(rate(edudata_http_server_errors_total{route!="/metrics"}[30d])) / sum(rate(edudata_http_requests_total{route!="/metrics"}[30d]))` |
| Tijd tot het eerste token | p95 onder 10 s, over een uur | `histogram_quantile(0.95, sum by (le) (rate(edudata_model_first_chunk_seconds_bucket[1h])))` |
| Foutpercentage model | onder 2% van de modelaanroepen, over een uur | `sum(rate(edudata_model_call_errors_total[1h])) / sum(rate(edudata_model_calls_total[1h]))` |

De tijd tot het eerste token geldt per modelaanroep, niet per vraag: een vraag met tools doet er meerdere, en de
gebruiker ziet eerder de stappen van de tools. De wachttijd per vraag staat in `edudata_beurt_eerste_tekst_seconden`
(p95: `histogram_quantile(0.95, sum by (le) (rate(edudata_beurt_eerste_tekst_seconden_bucket[1h])))`), het aantal
rondes dat haar bepaalt in `edudata_beurt_modelrondes`. Een pod die niet antwoordt, schrijft zelf geen 5xx; dan zegt `up == 0`
het, of de 502/503 van de ingress.

### Alertvoorstellen

Nog niet geïnstalleerd op het SDP-platform. Als `PrometheusRule`, met `job="onderwijsdata-chat"` als de naam van
de scrape:

```yaml
groups:
  - name: onderwijsdata-chat
    rules:
      - alert: EdudataVeel5xx
        expr: |
          sum(rate(edudata_http_server_errors_total{route!="/metrics"}[10m]))
            / sum(rate(edudata_http_requests_total{route!="/metrics"}[10m])) > 0.05
        for: 10m
        annotations:
          summary: "Meer dan 5% van de HTTP-verzoeken eindigt in een 5xx"
      - alert: EdudataModelFouten
        expr: |
          sum(rate(edudata_model_call_errors_total[15m]))
            / sum(rate(edudata_model_calls_total[15m])) > 0.10
        for: 15m
        annotations:
          summary: "Meer dan 10% van de modelaanroepen mislukt (provider, sleutel of runlimiet)"
      - alert: EdudataLimietZonderDatabase
        expr: sum(increase(edudata_limiter_db_fallback_total[5m])) > 0
        annotations:
          summary: "Een limiet telt per pod: de database was niet bereikbaar (fail-open)"
      - alert: EdudataOpschoningMislukt
        # kube-state-metrics; de CronJob heet <release>-opschonen (charts/onderwijsdata-chat/templates/cronjob-opschonen.yaml).
        expr: increase(kube_job_status_failed{job_name=~".*-opschonen-.*"}[1d]) > 0
        annotations:
          summary: "De nachtelijke opschoning (persistence/opschonen.py) is mislukt: bewaartermijnen worden niet gehaald"
      - alert: EdudataPodWeg
        expr: up{job="onderwijsdata-chat"} == 0
        for: 5m
        annotations:
          summary: "De scrape van /metrics faalt: de pod antwoordt niet of het token klopt niet"
```

`bron:ping` draait in GitLab CI, niet in de pod, en staat dus niet in de metrics: het signaal is een rode geplande
pipeline. Zet daarvoor in GitLab de melding bij een mislukte pipeline aan (Settings > Integrations > Pipeline status
emails, "Notify only broken pipelines", branch `main`).
