---
icon: lucide/wrench
---

# Wat de assistent voor je opzoekt en uitrekent

Bij elke vraag kiest de assistent een of meer hulpmiddelen (tools) om data op te halen, te selecteren of uit te rekenen. Met **Geavanceerd** aan (Instellingen) zie je per stap welk hulpmiddel is gebruikt en met welke code. Het model kiest het hulpmiddel en formuleert het antwoord; de getallen komen uit de bron en worden in code uitgerekend, niet door het model.

Deze pagina zegt per hulpmiddel wat het doet, wanneer het wordt gebruikt en wat je kunt vragen. De technische kant (parameters, resultaatvelden, routes) staat in de [naslag voor ontwikkelaars](../tools.md).

## Een vast cijfer opvragen

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `get_maat` | Geeft een vaste maat: het aantal ingeschreven personen, inschrijvingen of eerstejaars in het hoger onderwijs per instelling, het aantal deelnemers in hbo of wo landelijk, het aantal mbo-studenten per instelling of landelijk, en de doorstroom van vmbo naar mbo. Het model kiest de maat, de instelling en het jaar; de code kiest het bestand, de kolommen en de codes, zodat dezelfde vraag hetzelfde getal geeft. Onder het antwoord staan ook de andere gangbare definities (bijvoorbeeld met of zonder extranei, alleen voltijd). | "Hoeveel eerstejaars had Hogeschool Utrecht in 2024/25?" |
| `vergelijkingsgroep` | Geeft de instellingen waarmee een instelling wordt vergeleken, dezelfde groep als op het dashboard Mijn instelling. Je kiest de peers niet zelf; de assistent bepaalt ze. | "Met welke instellingen wordt ROC Mondriaan vergeleken?" |

## Zoeken en verkennen

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `search_catalog` | Zoekt in de catalogus van CBS, DUO en RIO naar datasets die bij je vraag passen. Het is het startpunt bij een open vraag. | "Welke data is er over uitval in het mbo?" |
| `dataset_details` | Laat de kolommen, de indeling en de definitie van één dataset zien, voordat er data wordt opgehaald. | "Wat staat er in de tabel over diploma's in het wo?" |
| `dataset_counts` | Telt hoeveel datasets de chat per bron kan opvragen. | "Hoeveel datasets heb je van DUO?" |

## Data ophalen

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `get_cbs_data`, `get_cbs_dimension` | Haalt cijfers op uit een CBS-tabel. De selectie is gesloten: een dimensie die niet is vastgezet of bewust uitgesplitst, wordt geweigerd. `get_cbs_dimension` laat de waarden van een dimensie zien: code → titel en omschrijving. | "Hoeveel gediplomeerden had het wo per jaar?" |
| `get_duo_data` | Laadt een open dataset van DUO, waarna de assistent erin selecteert en rekent. | "Hoeveel diploma's gaf het hbo in 2023 per sector?" |
| `get_rio_data` | Haalt records uit het register van instellingen en opleidingen (RIO). | "Welke mbo-opleidingen biedt een roc aan?" |
| `get_rio_instelling` | Geeft een overzicht van één instelling: het bestuur, de erkende instellingen en de vestigingen (met plaats) op een peildatum. | "Welke vestigingen heeft Hogeschool Rotterdam?" |

## Over een instelling

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `get_inspectieoordeel` | Geeft het oordeel van de Onderwijsinspectie over het bestuur van een mbo-instelling. Het oordeel geldt voor het bestuur, niet voor een vestiging of opleiding. Voor het hoger onderwijs bestaat zo'n oordeel niet. | "Wat is het inspectieoordeel over ROC van Amsterdam?" |
| `get_inspectieoordeel_vo` | Geeft de oordelen over vo-afdelingen in één gemeente, alleen als context bij een vraag over vervolgonderwijs. | "Hoe beoordeelt de Inspectie de havo-afdelingen in Utrecht, voor wie daarna naar het hbo gaat?" |
| `get_mbo_indicatoren` | Geeft jaarresultaat, diplomaresultaat en nieuwe voortijdig schoolverlaters van een mbo-instelling, naast de vergelijkingsgroep. | "Hoe scoort Mondriaan op diplomaresultaat?" |
| `get_rendement_mbo` | Geeft de diploma's na 3 jaar per eerstejaars van een mbo-instelling per cohort, naast het regiogemiddelde, zoals op het dashboard Mijn instelling. Het is een ruwe verhouding, geen cohortrendement. Voor het hoger onderwijs geeft het geen getal, alleen de reden. | "Wat is het rendement van Curio?" |
| `get_kwaliteitsafspraken_mbo` | Geeft de indicatoren van de kwaliteitsafspraken mbo 2024-2027 van een mbo-instelling: voortijdig schoolverlaten per leerweg en niveau, succes in het eerste hbo-jaar van haar mbo-4-gediplomeerden, werk verwant aan de opleiding, arbeidsmarktrendement, startersresultaat en practoraten, elk met definitie en peildatum. Kleine aantallen zijn door DUO onderdrukt en blijven dat. Het vsv-cijfer volgt de definitie van DUO en is niet te vergelijken met dat van CBS. | "Hoeveel mbo-4-gediplomeerden van ROC Midden Nederland hebben succes in hun eerste hbo-jaar?" |
| `get_mbo_studenten_locatie` | Geeft hoeveel mbo-studenten (hoofdinschrijvingen op 1 oktober) er per onderwijslocatie staan, in een plaats, gemeente of arbeidsmarktregio of van één mbo-instelling, per jaar sinds 2021. Ook instellingen met hun hoofdvestiging elders tellen mee met hun locatie. Er is geen uitsplitsing naar opleiding, en een aantal per locatie is een andere telling dan het aantal per instelling. Kleine aantallen zijn door DUO onderdrukt en blijven dat. | "Hoeveel mbo-studenten zitten er op de locaties in Doetinchem?" |
| `get_studenten_herkomst` | Geeft waar de eerstejaars van een mbo-, hbo- of wo-opleiding een jaar eerder stonden of hun diploma haalden: per onderwijssoort en, waar DUO dat toelaat, per mbo- of ho-instelling met gemeente, voor één jaar sinds 2021. Alleen eerstejaars. Een instelling die DUO beveiligt, heet "niet onderscheiden". Vo-scholen staan er niet bij naam in. Het nieuwste jaar is voorlopig. | "Van welke mbo-instellingen komen de eerstejaars van de hbo-bachelor Verpleegkunde van Windesheim?" |
| `get_bestuursfinancien` | Geeft de financiële positie van het bestuur van een mbo-, hbo- of wo-instelling: solvabiliteit, liquiditeit, rentabiliteit en rijksbijdragen, per jaar. | "Hoe is de solvabiliteit van de Hogeschool van Amsterdam?" |
| `get_accreditatie` | Geeft de accreditatiedatums van één hbo- of wo-opleiding bij één instelling. Het geeft geen oordeel van de NVAO. | "Wanneer loopt de accreditatie van Informatica aan de UvA af?" |
| `get_collegegeld` | Geeft het wettelijk collegegeld van één studiejaar (voltijd, en het minimum en maximum voor deeltijd en duaal). Het werkelijke bedrag voor deeltijd of duaal bepaalt de instelling. | "Wat is het wettelijk collegegeld in 2025/26?" |
| `get_studiekeuze` | Geeft per opleiding uit de Studiekeuzedatabase onder meer het NSE-oordeel, doorstroom, diplomapercentage, numerus fixus en toelatingseisen, voor hbo en wo. Alleen beschikbaar waar de omgeving de sleutel heeft. | "Wat vinden studenten van ICT aan de HU?" |
| `get_wo_personeel` | Geeft het personeel in dienst van een universiteit of van alle universiteiten samen. Alleen wo, en alleen op de testomgeving. | "Hoeveel personeel heeft de TU Delft?" |

## Arbeidsmarkt

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `get_vacatures` | Geeft de openstaande vacatures per provincie en bedrijfstak, uit CBS. Het is de eerste keuze bij een vacaturevraag. Het is een stand aan het einde van een kwartaal, niet per gemeente en niet per instelling. | "Hoeveel vacatures zijn er in de zorg in Limburg?" |
| `get_ontstane_vacatures` | Geeft de vacatures die in een jaar ontstonden, per beroep, landelijk. Een stroom, geen stand. | "Hoeveel vacatures ontstonden er voor ICT'ers?" |
| `get_uwv_vacatures` | Geeft het UWV-archief van mei 2023 per provincie of gemeente en beroepencluster. UWV maakt de reeks niet meer; het resultaat noemt altijd de peildatum. | "Hoeveel vacatures waren er in mei 2023 in Utrecht?" |
| `get_roa_benchmark` | Geeft arbeidsmarktcijfers van ROA: wat schoolverlaters na hun opleiding doen en de prognose tot 2030, per opleidingsniveau of opleidingssector. ROA splitst niet naar hbo en wo. | "Wat is het arbeidsmarktperspectief voor zorgopleidingen?" |

## Selecteren, rekenen en koppelen

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `query_data` | Filtert, groepeert en telt op in data die al is opgehaald. | "Splits dat uit per geslacht." |
| `dataset_profiel` | Beschrijft een opgehaalde tabel: type per kolom, lege cellen, bereik en welke kolommen een rij uniek maken. | "Wat zit er in deze tabel?" |
| `relatie` | Laat zien welke sleutels bronnen delen (bijvoorbeeld instellingscode of opleidingscode), zodat een koppeling kan worden gepland. | "Kan ik CBS en DUO aan elkaar koppelen?" |
| `koppel_data` | Koppelt twee opgehaalde tabellen op een gedeelde sleutel, in code. Rijen die niet matchen, worden gemeld in plaats van stil weggelaten. | "Zet de NSE-oordelen naast de groei van de inschrijvingen." |
| `compute_kpi` | Rekent één verschil of percentage uit, zodat het model dat niet zelf doet. | "Hoeveel procent is dat gegroeid?" |
| `run_analysis` | Voert een eigen berekening uit op opgehaalde data, in een afgeschermd proces, voor wat de andere hulpmiddelen niet kunnen. De uitkomst is een berekening van de assistent en geen gepubliceerd cijfer. | "Bereken het gemiddelde over de laatste vijf jaar." |

## Grafieken, kaarten en verduidelijking

| Hulpmiddel | Wat het doet | Een voorbeeldvraag |
|---|---|---|
| `create_plot` | Maakt een interactieve grafiek (lijn, staaf, stroomdiagram en meer), met een as die bij nul begint waar dat eerlijk is. | "Toon het aantal gediplomeerden per jaar als grafiek." |
| `create_choropleth_map` | Maakt een kaart van Nederland op provincie-, gemeente- of COROP-niveau. | "Toon de instroom per provincie op een kaart." |
| `formulier_voorleggen` | Legt je een formulier voor met één tot vier keuzevragen als je vraag meer dan één uitleg heeft, bijvoorbeeld welke definitie of welk jaar je bedoelt, met per vraag een aanbevolen keuze en altijd een vrij antwoord bij "Anders". Alleen bij "Anders" typ je zelf iets: elke andere keuze geeft zonder extra invoer een antwoord. De app controleert het formulier eerst en vraagt niet naar wat je vraag of je profiel al vastlegt. Een vraag die alleen bij één onderwijssector hoort, zie je pas als je die sector kiest. Noem je een opleiding van het hoger onderwijs ("Geneeskunde in Utrecht") of vraag je door op een antwoord over het hbo of wo, dan krijg je geen vragen over het mbo. | Bij "studentenwelzijn" vraagt de assistent welk aspect je bedoelt en of je één meting of een trend wilt. |

Onder elk antwoord met data zet de assistent tot drie **vervolgvragen** die je kunt aanklikken. Een klik verstuurt niets: de vraag komt in het invoerveld, waar je haar aanpast of met Enter verstuurt. Die zijn geen hulpmiddel van het model: ze komen uit de voorbeeldvragen van de datasets die in het antwoord zijn gebruikt, en alleen vragen die de chat kan beantwoorden. Een voorbeeldvraag naar een maat die de dataset niet heeft, valt af: onder een antwoord over gediplomeerden krijg je geen knop naar een diplomarendement, want die bestanden tellen alleen diploma's. Ze houden de afbakening van het antwoord: hetzelfde onderwijs (hbo, wo of mbo), dezelfde instelling, termijn en fase. Vroeg je waarom iets gebeurt, dan is een van de knoppen een stap die het verklaart, zoals een vergelijking met het landelijke verloop. Stel je daarna een vervolgvraag, dan vraagt de assistent niet opnieuw naar wat het vorige antwoord al vastlegde.

## Waar je op let

- Een hulpmiddel geeft alleen wat de bron bevat. Staat iets niet in de bron, dan zegt de assistent dat in plaats van te gokken.
- De chat werkt voor mbo, hbo en wo. Primair, speciaal en voortgezet onderwijs vallen buiten bereik, behalve als context bij een vraag over vervolgonderwijs: zie [Databronnen begrijpen](databronnen.md#waarom-je-soms-vo-cijfers-ziet).
- Wat een getal precies telt, staat onder het antwoord bij **Telling** en **Bronnen**. Lees dat voor je een getal overneemt.
