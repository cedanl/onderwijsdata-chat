---
icon: lucide/lock
---

# Privacy-informatie

Hoe openEDUdata+ met je gegevens omgaat. Dit is de demoversie en er is nog geen formele privacyverklaring. Laatste beoordeling: 2 december 2026. De open punten staan onderaan.
De app toont dezelfde statusregel op `/privacy`, bereikbaar vóór het inloggen (link op de loginpagina, in de voettekst, onder het invoerveld en in
de instellingen). Op die plekken toont de app de tekst als popup; `/privacy` blijft de volledige pagina, met een eigen
component (`frontend/src/components/PrivacyInhoud.jsx`).
`frontend/src/__tests__/privacyPage.test.js` bewaakt dat de kopjes hier en in de app gelijk
blijven.

## Wat naar de AI-dienst gaat

- Je vraag, de eerdere berichten van het gesprek, je instelling en functie uit je profiel en de opgehaalde data
  gaan naar een externe AI-dienst die het antwoord formuleert. Koos je zelf geen instelling, dan is dat de
  instelling die je SRAM-account opgeeft, als de app die kent; de kop toont welke het is. Onder elk antwoord van
  het model staat welk model het schreef ("Antwoord van ..."); op de omgevingen van SURF is de dienst Microsoft Azure
  AI Foundry met een Claude-model (`MODEL` in `manifests/<omgeving>/values.yaml`).
- De cijfers zelf komen van CBS, DUO, RIO, UWV, ROA en de Onderwijsinspectie, en waar die bron aan staat ook van
  de Studiekeuzedatabase (LCSK), alleen waar de sleutel `STUDIEKEUZEDATABASE_API_KEY` staat, en UNL (WOPI), alleen
  met de vlag `ENABLE_WO_PERSONEEL`. Daarheen, of naar de site waar een bron haar bestanden publiceert (zoals
  data.overheid.nl of DataverseNL), gaat alleen de opvraag (welke tabel, welke selectie), niets over de gebruiker.
  De Studiekeuzedatabase is gelicentieerde data van LCSK, geen open data; de app vraagt haar op met een eigen
  sleutel. Het wettelijk collegegeld staat als vaste tabel in de app, overgenomen van wetten.nl; daarheen gaat geen
  opvraag. De app noemt de bronnen die in die omgeving aan staan (`/api/config` `bronnen`,
  `tools/beschikbaarheid.py`, `frontend/src/bronnenLijst.js`).
- Voer geen persoonsgegevens in. De app herkent een BSN (elfproef), een e-mailadres en een Nederlands
  telefoonnummer en waarschuwt dan, maar blokkeert niet en maskeert niet; een naam herkent zij niet
  (`frontend/src/persoonsgegevens.js`, `core/persoonsgegevens.py`). Verstuur je de vraag toch, dan gaat de
  tekst met die gegevens naar de AI-dienst en blijft hij staan in het gesprek op de server, in de kopie in je
  browser en in een export van het gesprek, tot je het gesprek verwijdert; alleen de titel van het gesprek wordt
  gemaskeerd (besluit 19-10).
- Kleine aantallen blijven onderdrukt. DUO publiceert een aantal van 1 tot en met 4 als -1 en CBS een geheim cijfer
  als '.', om personen in een kleine groep niet herkenbaar te maken. De app rekent zo'n cel niet terug als totaal min
  de zichtbare delen (differencing), ook niet als het totaal in een ander bestand staat: de rekentools geven dan de
  vaste melding "Deze cel is door de bron onderdrukt; terugrekenen doe ik niet." en een antwoord dat het getal zelf
  uitrekent, houdt de controle in (`tools/terugrekenen.py`).
- Gegevens over één persoon zoekt de app niet op: de bronnen zijn geaggregeerd en bevatten geen gegevens per student.
  Weigert het model zo'n vraag, dan krijg je een vast antwoord dat dit zegt en geaggregeerde cijfers als context
  aanbiedt, niet de algemene weigering voor een vraag buiten het onderwerp van de app (`agent/vaste_antwoorden.py`).

## Wat de server bewaart

Per account, in `persistence/db.py` (SQLite lokaal, PostgreSQL op SDP):

| Gegevens | Tabel | Tot wanneer |
|---|---|---|
| Gesprekken: vraag, antwoord, toolstappen (met hun argumenten, voor het bewijsbestand), titel | `conversations` | 90 dagen na het laatste bericht in het gesprek; eerder als de gebruiker het gesprek of al zijn gegevens verwijdert |
| Rapporten en dashboards, met de instelling die de gebruiker in de app koos (in de titel en tekst van het rapport en in een eigen kolom `instelling`) | `workbooks` | 365 dagen nadat het rapport of dashboard voor het laatst is opgeslagen of geopend; eerder als de gebruiker het onder Rapporten of al zijn gegevens verwijdert. Het verwijderen van een gesprek laat ze staan |
| Feedback op rapporten en dashboards, inclusief de antwoorden over de eigen instelling, de instelling uit het profiel in de app (naam, kolom `instelling`: de gekozen instelling of anders die van het SRAM-account; leeg als er geen is) en eventueel achtergelaten contactgegevens (vrije tekst). De vragen over de eigen instelling worden alleen na een eigen keuze van de gebruiker gesteld (knop Help ons verder); de rapportvragen zijn zonder die vragen te versturen | `feedback` | 90 dagen na het geven; eerder als de gebruiker al zijn gegevens verwijdert |
| Algemene feedback via de link Feedback: tekst, soort en pagina | `algemene_feedback` | 90 dagen na het versturen; eerder als de gebruiker al zijn gegevens verwijdert |
| Datarecepten: hoe een tabel is opgehaald | `data_recipes` | gaan weg met het gesprek (ook bij de opschoning) of met al zijn gegevens; een recept zonder gesprek na 90 dagen |
| Bewijs per antwoord: welke bron en selectie de data van een antwoord had, de uitkomsten van berekeningen, de bronregels van de geladen tabellen (bronlabel, dataset-ID en de regel zoals onder het antwoord, met versie en "opgehaald op") de stappen achter de figuren (tool, argumenten, het script van een analyse en de titel van de figuur) en, waar het antwoord er een had, het hoofdgetal achter "Wijkt af van je eigen cijfer?" (ons getal met zijn teldefinitie, nooit het getal van de gebruiker), onder de hash van de antwoordtekst (ADR-009); geen apart veld met de vraag of het antwoord zelf. Toolargumenten, resultaten van berekeningen, het script van een analyse en figuurtitels kunnen, afhankelijk van wat er is ingevoerd, toch persoonsgegevens bevatten, dus voer er geen in | `beurtbewijs` | gaat weg met het gesprek (ook bij de opschoning) of met al zijn gegevens; een rij zonder gesprek na 90 dagen |
| Ingetrokken sessies, als hash | `revoked_tokens` | tot de sessie verloopt |
| Gegevens uit je SRAM-account voor de kop van de app: naam, voor- en achternaam, e-mailadres, organisatie en instelling, onder een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`). Alleen met SRAM-login; staat in de database | `oidc_gebruikers` | tot `SESSION_MAX_HOURS` (standaard 24 uur) na het inloggen, en hooguit 1000 accounts tegelijk; eerder bij uitloggen of als de gebruiker al zijn gegevens verwijdert, en in de export; verlopen rijen ruimt de nachtelijke taak op en elke start van de app |
| Tokengebruik per dag: hoeveel de vragen van een account het model kostten, als één getal per dag, onder een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`, geen kale hash); geen vraag, antwoord of tijdstip | `tokengebruik` | 62 dagen (deze en de vorige maand, voor het dag- en maandbudget); de nachtelijke taak ruimt ze op; eerder als de gebruiker al zijn gegevens verwijdert, en in de export |
| Tellers van de limieten (inloggen, berichten, feedback, Word-export, `/mcp`): één rij per meegetelde poging, onder een pseudoniem van de accountnaam, bij het inloggen samen met het IP-adres, of van het IP-adres (een HMAC met een geheim van de server, geen kale hash); geen inhoud. Alleen met PostgreSQL: lokaal telt het geheugen | `rate_limit_hits` | tot de poging uit het venster van de limiet valt (1 tot 10 minuten); verlopen rijen ruimt de nachtelijke taak op en elke start van de app |
| De instelling "Geavanceerd": aan of uit, en wanneer je haar laatst wijzigde, onder een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`). Alleen met een eigen login, en pas als je een keuze maakt of als je account op de pilotlijst `GEAVANCEERD_PILOT` staat (dan bij je eerste login "aan"); geen rol, instelling of functie | `geavanceerd` | geen termijn: de rij blijft staan tot de gebruiker al zijn gegevens verwijdert, ook als het account daarna nooit meer inlogt. Een keuze, ook "uit", moet blijven staan, anders zet de pilotlijst haar bij de volgende login terug. De nachtelijke opschoning slaat haar over; de rij heeft alleen aan/uit en een tijdstip onder een pseudoniem, en staat in de export |
| Herlaadvlag: welke data na een herstart van de app of op een andere server opnieuw bij de bron is opgehaald voor een antwoord van de gebruiker, zodat dat antwoord en de download melden dat de cijfers kunnen afwijken. Per vlag de datakey (bron en dataset, zoals `duo:p01hoinges:0`), de dag van het ophalen en het tijdstip waarop de vlag is gezet, onder een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`); geen vraag, antwoord of cijfers. Zonder eigen login staat de vlag onder het gedeelde account `gast` | `herlaadvlaggen` | 30 dagen nadat de vlag voor het laatst is gezet; de nachtelijke taak ruimt ze op en elke start van de app. Hooguit 5000 vlaggen tegelijk: daarboven gaan de oudste weg. Eerder als de gebruiker al zijn gegevens verwijdert, en in de export |
| Wachtende recepten: hoe een tabel is opgehaald die een beurt net maakte, tot het gesprek is opgeslagen en het recept bij dat gesprek in `data_recipes` komt. Per recept de datakey, het tijdstip waarop het voor het laatst is onthouden en het recept zelf: de toolnaam en de toolargumenten van de beurt (zoals dataset, selectie of instelling), dus wat je opvroeg; nooit een script, data, vraagtekst of antwoordtekst, en geen gesprek-id. Onder een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`). Zonder eigen login staat het recept onder het gedeelde account `gast` | `wachtende_recepten` | 30 dagen nadat het recept voor het laatst is onthouden; de nachtelijke taak ruimt ze op en elke start van de app. Hooguit 10000 tegelijk en 2000 per account: daarboven gaan de oudste weg, eerst die van het account zelf. Een verwijderd gesprek neemt de recepten van zijn data mee. Eerder als de gebruiker al zijn gegevens verwijdert, en in de export |
| Interne fouten: het fout-ID uit de melding, het tijdstip, waar in de verwerking, het type van de fout met de lengte en een hash van de fouttekst, de plaats in de code (bestand, regel en functie) en de versie van de app; geen accountnaam, vraag, antwoord of fouttekst | `interne_fouten` | 30 dagen; de nachtelijke taak ruimt ze op en elke start van de app. Niet aan een account gekoppeld, dus niet in de export en niet bij "verwijder al mijn gegevens" |
| Na "verwijder al mijn gegevens": een pseudoniem van de accountnaam (een HMAC met een geheim van de server, `core/pseudoniem.py`, geen kale hash), zodat geen enkele sessie van vóór dat moment nog geldt | `revoked_users` | tot elke sessie van vóór het verwijderen verlopen is (standaard 24 uur) |

Een oordeel op een antwoord (👍/👎 met toelichting en een kopie van vraag, antwoord en stappen) bewaart de server sinds
9 november 2026 niet meer: de knoppen zijn weg en wat er stond, is bij de volgende start van de app verwijderd.

Inloggen: met `CHAT_USERS` (gebruikersnaam en wachtwoord) bewaart de server alleen de gebruikersnaam bij de
gegevens. Met SURF SRAM is het e-mailadres de accountnaam, ook als auteur van een rapport; naam,
organisatie en instelling uit SRAM staan in de database (`oidc_gebruikers`, begrensd, ten hoogste
`SESSION_MAX_HOURS`), zodat ook een tweede server ze kent. Ze gaan eerder weg bij uitloggen en als de gebruiker
al zijn gegevens verwijdert, en ze staan in de export.

De pilotlijst `GEAVANCEERD_PILOT` is configuratie van de beheerder: een lijst accountnamen (met SRAM het
e-mailadres) in de omgeving van de app, niet in de database. Staat je account erop en heb je nog geen keuze, dan zet
je eerste login "Geavanceerd" aan en bewaart de server dat als hierboven. Zonder login bewaart de server de instelling
niet; deze browser houdt haar dan zelf (`openEDUdata_geavanceerd`, hieronder).

Bewaartermijn (besluit 21-10-2026): elke nacht verwijdert een geplande taak wat over zijn termijn is
(`python -m persistence.opschonen`, een CronJob in de Helm-chart). Ze staat aan in de manifests van `test`,
`playground`, `staging-otc` en `production-otc` (`opschonen.enabled` in `manifests/<omgeving>/values.yaml`; de
OTC-omgevingen zijn nog niet uitgerold). Op `development` en in de vervallen map `production` is ze uit. De
termijnen staan in de tabel hierboven: gesprekken en feedback 90 dagen, rapporten en dashboards 365 dagen, langer
omdat een rapport het resultaat is dat je bewaart en terugkijkt. Ze zijn in te stellen met
`BEWAARTERMIJN_GESPREKKEN_DAGEN` en `BEWAARTERMIJN_RAPPORTEN_DAGEN`; een ongeldige waarde of een termijn onder de 7
dagen verwijdert niets. Dezelfde taak ruimt ook de korte staat op: tokengebruik na 62 dagen, ingetrokken sessies en accounts als hun sessie is verlopen, pogingen in `rate_limit_hits` als ze uit het venster van de limiet zijn gevallen, interne fouten na 30 dagen, herlaadvlaggen (`herlaadvlaggen`) 30 dagen nadat ze voor het laatst zijn gezet en wachtende recepten (`wachtende_recepten`) 30 dagen nadat ze voor het laatst zijn onthouden; dat gebeurt dus ook op een pod die weken niet herstart. De instelling "Geavanceerd" (`geavanceerd`) heeft geen termijn en blijft dus staan tot "verwijder al mijn gegevens" (zie de tabel). De serverlogs en de back-ups van de beheerder vallen buiten deze opschoning.

Verwijderen maakt gegevens niet langer beschikbaar via de app; onmiddellijke, onherstelbare vernietiging op schijf wordt niet
gegarandeerd. Op de lokale SQLite-terugval maakt de app verwijderde en overschreven tekst leeg in het databasebestand
(`PRAGMA secure_delete`) en probeert zij het `-wal`-bestand na elke wijziging te legen; dat is best effort en een
actieve lezer kan het uitstellen. Op PostgreSQL verwijdert de database rijen logisch en ruimt zij oude rijversies later op.
Voor replica's, snapshots, logs en back-ups gelden de bewaartermijnen van de beheerder, zoals hierboven.

## Wat in je browser staat

- `localStorage`: een kopie van de gesprekken en het lopende gesprek, de rapporten, het profiel
  (instelling, functie, weergave) en het sessietoken. Uitloggen wist dit alles (`SESSION_DATA_KEYS` en het profiel,
  `frontend/src/App.jsx`), en "Verwijder al mijn gegevens" ook.
- `openEDUdata_recent`: de ID's van de gesprekken en rapporten die deze browser het laatst opende, en van de
  favoriete rapporten; geen titels of inhoud. Blijft na uitloggen staan (`NOT_SESSION_DATA_KEYS`): de chat en
  `/rapporten` tonen een ID alleen als het bij een gesprek of rapport van het ingelogde account hoort. "Verwijder al
  mijn gegevens" wist de lijst wel (`wisRecent`): de ID's verwijzen dan naar gesprekken die niet meer bestaan.
- `openEDUdata_concepten`: per gesprek de vraag die je typte maar nog niet verstuurde (het concept), zodat die na
  herladen of een andere pagina terug in het invoerveld staat. Het concept blijft lokaal bewaard in deze browser en
  gaat niet naar de server. Versturen of het veld leegmaken haalt het weg, en het concept van een verwijderd gesprek
  ook. Hoort bij het account (`SESSION_DATA_KEYS`): uitloggen, een nieuwe login en het einde van de sessie wissen het
  concept, en "Verwijder al mijn gegevens" ook.
- `openEDUdata_te_verwijderen`: de ID's van verwijderde gesprekken waarvan de server de verwijdering nog niet
  bevestigde; geen titels of inhoud. Hoort bij het account (`SESSION_DATA_KEYS`): uitloggen stuurt die verwijderingen
  eerst nog met het eigen token, en uitloggen, een nieuwe login en het einde van de sessie wissen de lijst.
- `openEDUdata_geavanceerd`: alleen zonder login, als je "Geavanceerd" aanzet; alleen "1", geen inhoud. Met
  een login staat de keuze op de server (zie hierboven) en niet in de browser. Uitloggen wist de waarde met het profiel.
- Een sessie duurt `SESSION_TTL_HOURS` (8 uur) en wordt bij gebruik verlengd tot `SESSION_MAX_HOURS` (24 uur) na het
  inloggen. Tijdens het inloggen met SRAM staan er kort drie cookies met eenmalige waarden van die login (OIDC-state,
  nonce en PKCE-verifier, hoogstens 10 minuten); daarna worden ze verwijderd, ook als het inloggen misgaat. Verder
  gebruikt de app geen cookies en geen analytics.

## Het logboek

Op INFO en hoger staan van een vraag, een antwoord, toolargumenten en fouttekst alleen de lengte en een hash in het
log (`core.logging_util.tekst_kenmerk`), naast tijdstippen, toolnamen en het model. Alleen op DEBUG,
dat niet standaard aanstaat, staat tekst in het log (SECURITY.md S19). De app schrijft geen toegangslog van uvicorn
(`logging_config.py`): dat zette per verzoek het client-adres en het volledige pad, met gespreks- en rapport-ID's,
in het log. De regel die uvicorn per chatverbinding schrijft (`WebSocket /api/chat` met `[accepted]` of `403`) blijft,
zonder client-adres en zonder query: een logfilter haalt beide eruit. Per chatverbinding kan het log een vast pseudoniem van de accountnaam dragen: `routes/chat.py` schrijft bij het openen
van de verbinding `VERBINDING open verbinding=<id> gebruiker=<pseudoniem>`, en de andere regels van die verbinding
dragen het verbindings-ID. Het pseudoniem is een controlecode met een geheim van de server (een HMAC,
`core.logging_util.gebruiker_kenmerk`), niet terug te rekenen naar de accountnaam. Het staat er alleen met
`LOG_HASH_SECRET`; zonder dat geheim staat er `gebruiker=-`. Zo kan de beheerder het verbruik per account zien en bij een
storing of misbruik de regels van één gebruiker volgen. "Verwijder al mijn gegevens" verwijdert het logboek niet: het
log valt onder de bewaartermijn van het logplatform. De bewaartermijn van het logplatform van SDP is een open punt.

Een interne fout ("Er ging intern iets mis" met een fout-ID) staat daarnaast 30 dagen in de database (`interne_fouten`,
zie de tabel hierboven), zodat een gemeld fout-ID ook na een herstart van de app na te gaan is: tijdstip, type, de
plaats in de code en de versie, zonder fouttekst en niet gekoppeld aan een account.

De app kan fouten ook melden aan GlitchTip, de foutenverzamelaar van CEDA (`core/foutmelding.py`, met
`GLITCHTIP_DSN`). Dat staat alleen op playground aan, met de DSN uit een eigen secret dat de beheerder aanmaakt; op de andere omgevingen niet. Staat het aan, dan bouwt de app elke melding opnieuw op
uit een vaste lijst van toegestane velden (allowlist), met waarden van een vaste vorm. Dit is de volledige lijst:

| Soort | Wat meegaat |
| --- | --- |
| De fout | het type van de uitzondering en de keten van typen (gevolg en oorzaak), de plaatsen in de code (module, functie, regelnummer, een pad vanaf de map van de app), het niveau, een korte foutcode en een `fingerprint` op type plus codeplaats (module, functie), en van een logregel het vaste sjabloon zonder ingevulde waarden |
| Waar | het route-sjabloon (`/api/conversations/{conversation_id}`, nooit het pad met de waarden), de HTTP-methode (een vaste lijst, anders `overig`) en -status, de naam van de data-tool, en het label van de plek in de app uit een vaste lijst (`citaties`, `verwerking`, `route`, anders `overig`) |
| Omgeving | Python- en OS-versie, architectuur, de versies van een vaste lijst bibliotheken, de installatiewijze (Kubernetes, Docker, Podman of geen container), het aantal CPU's en het geheugen in klassen (`2-4`, `8-16` GiB), de versie (`release`), de commit (`GIT_COMMIT`) en de omgeving (`test`) |
| Verloop | het model (uit de configuratie), en in klassen van een macht van tien (`10^3-10^4`): de duur van de beurt of de tool, de latentie en het aantal tokens van de laatste modelaanroep |
| Run | een toevallig run-id per proces, niet afgeleid van een sessie, account of IP-adres |

Nooit: de fouttekst, vraag- of antwoordtekst, een gesprek, toolargumenten, lokale variabelen, broncode, het verzoek
(URL met waarden, body, query, cookies, headers), de accountnaam of andere gegevens van de gebruiker, een IP-adres,
omgevingsvariabelen, de servernaam, een volledig pad, breadcrumbs, en tags, contexts of extra's die niet uit deze lijst
komen. Groottes, duur, tokens, CPU en geheugen staan er nooit exact in, alleen als klasse. Tests met kanaries
(bestandsnaam, pad met gebruikersnaam, e-mail, celwaarde, vraagtekst, IP-adres, omgevingsvariabele, lokale variabele)
bewaken dat (`tests/test_foutmelding.py`).

Daarnaast kan de app meten hoe lang verzoeken duren (tracing, het tabblad Performance in GlitchTip), met
`GLITCHTIP_TRACES_SAMPLE_RATE`. Dat werkt alleen als het melden van fouten aanstaat, en de standaard is 0: uit. Test en
playground zetten een steekproef van 0,1 (een op de tien). Op test staat geen `GLITCHTIP_DSN`, dus daar gaat niets weg;
op playground wel, net als de foutmeldingen.
Staat het aan, dan krijgt een steekproef van de verzoeken aan de API (`/api/...`, `/mcp`) en van de chatbeurten
een transactie, met daaronder een span per data-tool en per modelaanroep. `/health`, `/ready`, `/metrics`, `/version`,
`/info` en de frontend (statische bestanden en de app-shell) krijgen nooit een transactie. Ook hier bouwt de app elke
span opnieuw op uit een vaste lijst:

| Soort | Wat meegaat |
| --- | --- |
| Transactie | de naam is het route-sjabloon (`/api/conversations/{conv_id}`, voor een chatbeurt `/api/chat`), nooit het pad met de waarden; de HTTP-methode (een vaste lijst) en -status, en het model van de beurt |
| Span | de soort (`http.server`, `chat.beurt`, `tool`, `model`), de naam van de data-tool of van het model (uit de configuratie), en het aantal tokens van een modelaanroep in klassen van een macht van tien (`10^3-10^4`) |
| Tijd | begin en einde van elke transactie en span, dus de duur |
| Vast | de versie, de omgeving, de SDK en de Python-versie, de status (`ok` of `error`) en toevallige ids van de trace en de span |

Nooit in een transactie of span: de URL met waarden of query, de body, cookies of headers, SQL, de vraag, de prompt of
het antwoord, toolargumenten of -resultaten, de accountnaam of andere gegevens van de gebruiker, een IP-adres, de
opdrachtregel, de naam van een thread, en attributen die niet uit deze lijst komen. Gaat er in de filter iets mis, dan
gaat de span zonder attributen en met de naam `onbekend`. Tests met kanaries (vraagtekst, prompt, gebruikersnaam,
e-mail, queryparameter, SQL-waarde, bestandsnaam, IP-adres) bewaken dat (`tests/test_foutmelding.py`). Uitzetten: zet
`GLITCHTIP_TRACES_SAMPLE_RATE` op 0 (of haal hem weg) en herstart de app; zonder `GLITCHTIP_DSN` staat ook tracing uit.

## Wat je zelf kunt doen

- Een gesprek verwijderen in de gesprekslijst; een rapport verwijderen onder Rapporten, een dashboard uit de
  verwijderde dashboardbouwer onder Dashboards (waar de omgeving die pagina aanzet). Een gesprek heeft
  8 s bedenktijd ("Ongedaan maken"); pas daarna gaat de verwijdering naar de server. Log je binnen die tijd uit,
  dan gaat ze meteen, nog met je login, en wordt de login pas daarna ingetrokken. Lukt de verwijdering op de
  server niet, dan staat het gesprek, rapport of dashboard weer in de lijst, met een melding en "Opnieuw proberen".
  Sluit je binnen de bedenktijd de tab, dan gaat de verwijdering zonder melding mee met het sluiten. Tot de server een
  verwijderd gesprek bevestigt, onthoudt deze browser het ID ervan. Mislukte de verwijdering, dan gaat ze bij je
  volgende bezoek aan de chat opnieuw, en tot dat gelukt is staat het gesprek niet in de lijst; lukt het dan weer niet,
  dan volgt dezelfde melding. Stel je na het verwijderen nog een vraag in het gesprek, dan blijft het bewaard. Log je
  uit, dan gaan ook deze verwijderingen eerst nog met je login. Is je sessie bij je volgende bezoek verlopen, dan is het
  ID gewist en staat het gesprek na het inloggen weer in de lijst; verwijder het dan opnieuw.
- Een gesprek exporteren als Markdown en, met de instelling "Geavanceerd", ook als Jupyter-notebook (je
  browser maakt het bestand, zonder account- of sessiegegevens) en de tabel achter een antwoord downloaden als CSV
  (`/api/data/csv`).
- Het bewijs van een dataantwoord downloaden met "Bewijs (JSON)". Je browser maakt dat bestand uit het
  antwoord dat al op je scherm staat: er gaat niets naar de server of de AI-dienst. **Wel erin:** de antwoordtekst, de
  bronnen met hun links, de citaties, de controlemeldingen, wat de controle deed (de regel "Wat is gecontroleerd" en
  haar tellingen), het manifest (model, versies, dataversie, datum), het label
  "Vaste maat" en per geslaagde toolstap de tool, haar argumenten en de code die haar herhaalt. Die argumenten en de
  code kunnen tekst uit je vraag bevatten, net als de code onder "Bekijk code": een instelling, of bij het doorzoeken
  van de catalogus de hele vraag als zoekterm. Staat er een persoonsgegeven in je vraag, dan kan het dus ook in het
  bestand staan. **Niet erin:** je vraag als eigen veld, je accountnaam of SRAM-gegevens, je profiel, de ruwe uitvoer
  van een tool en de tekst die het model onderweg herzag. De bestandsnaam komt uit je vraag met dezelfde regel als de gespreksexport: staat
  er een BSN, e-mailadres of telefoonnummer in, dan heet het bestand `bewijs_Gesprek_persoonsgegevens_weggelaten.json`.
- Een rapport downloaden als HTML, Markdown of Word, of opslaan als PDF. Het Word-document
  (`POST /api/workbooks/{id}/docx`) bevat niets meer dan het rapport: de server maakt het uit het bewaarde
  rapport. Je browser stuurt alleen de grafieken als afbeelding mee; de server zet ze in het document en bewaart ze
  niet.
- Al je gegevens in één keer exporteren: in de instellingen met "Exporteer al mijn gegevens"
  (`/api/mijn-gegevens/export`). Je krijgt één JSON-bestand met je gesprekken, rapporten en dashboards, feedback,
  datarecepten, het bewijs per antwoord en je tokengebruik (`tokengebruik`: per dag `dag` en `eenheden`, zonder het
  pseudoniem; een sleutel erbij, `schema_version` blijft 1). Log je in met SRAM, dan staan ook je naam,
  organisatie en instelling uit SRAM erin (`oidc_gebruiker`: één rij met het bewaarde profiel in `gegevens` en
  `expires_at`, zonder het pseudoniem; geen rij of een verlopen rij geeft `[]`; `schema_version` blijft 1).
  Je keuze voor "Geavanceerd" staat er ook in (`geavanceerd`: één rij met `aan` en `gewijzigd`, zonder het pseudoniem;
  `[]` als je nog niets koos), en welke data voor jou opnieuw bij de bron is opgehaald (`herlaadvlaggen`: per vlag
  `key`, `dag` en `gewijzigd`, zonder het pseudoniem; `[]` als er geen is), en de recepten die nog op een opgeslagen
  gesprek wachten (`wachtende_recepten`: per recept `data_key`, `recipe` en `gewijzigd`, zonder het pseudoniem; `[]`
  als er geen is).
  Een antwoord zonder toolstap staat er ook in, met lege `lineage`, `rekenbewijs`, `bronnen` en `figuren`; zo'n rij
  heeft de extra sleutel `reden_leeg` ("geen toolstap in deze beurt"), zodat ze niet als ontbrekende data leest (`schema_version` blijft 1). Niet erin: wat alleen
  in je browser staat. Zonder eigen login (iedereen is dan `gast`) kan het niet: de knop ontbreekt en de server
  antwoordt 404.
- Al je gegevens in één keer verwijderen: in de instellingen met "Verwijder al mijn gegevens"
  (`DELETE /api/mijn-gegevens`), nadat je het woord "verwijder" hebt getypt. Dat kan niet ongedaan worden
  gemaakt; exporteer eerst. Dan verdwijnen in één transactie alle rijen met je accountnaam
  (`conversations`, `workbooks`, `feedback`, `algemene_feedback`, `data_recipes` en `beurtbewijs`: gesprekken, rapporten
  en dashboards, al je feedback, datarecepten en het bewijs per antwoord) en je tokengebruik, dat onder het
  pseudoniem van je accountnaam staat (de dag- en maandteller beginnen dan opnieuw), en je naam, organisatie
  en instelling uit SRAM in `oidc_gebruikers`, ook onder een pseudoniem (in dezelfde transactie:
  lukt die niet, dan blijft ook dit staan en blijven je sessies geldig), je keuze voor "Geavanceerd" (`geavanceerd`) en
  je herlaadvlaggen (`herlaadvlaggen`) en je wachtende recepten (`wachtende_recepten`), ook die van een gesprek dat nooit
  is opgeslagen. Daarna gaat ook de kopie in deze browser weg;
  je wordt uitgelogd en al je sessies worden ingetrokken, ook die op een ander apparaat
: een open chat daar sluit bij de volgende vraag. De tellers in `rate_limit_hits` gaan niet direct weg: ze
  staan onder een pseudoniem en hebben geen accountnaam om op te verwijderen (hoogstens tien minuten). Wat blijft
  verder: de serverlogs (zonder gesprekstekst) en de back-ups van de beheerder, een pseudoniem van je accountnaam (een
  HMAC met een geheim van de server, `core/pseudoniem.py`, geen kale hash) in `revoked_users` tot je laatste sessie
  verlopen is, de hash van een sessie waarmee je uitlogde in `revoked_tokens` tot
  zij verloopt, en de kopie in de browser van een ander apparaat tot je daar uitlogt. Gebruik je een gedeeld account (zoals `demo` of een
  teamaccount in `CHAT_USERS`), dan verdwijnt ook het werk van de anderen. Zonder eigen login (iedereen is dan
  `gast`) kan het niet: de knop ontbreekt en de server antwoordt 404.

## Verantwoordelijke en contact

openEDUdata+ is een project van CEDA (Npuls). De verwerkingsverantwoordelijke is de deelnemende instelling
(besluit 19-10-2026). Met een privacyvraag kan een gebruiker terecht bij die instelling: bij de
privacycontactpersoon of de functionaris gegevensbescherming (FG) van de instelling.

## Open punten

Te beantwoorden door het team of de functionaris gegevensbescherming vóór de tekst definitief is. Over de
verwerkingsverantwoordelijke is besloten (zie hierboven). Open blijven:

- Verwerkersovereenkomst met de AI-aanbieder, de regio van het eindpunt en de afspraak dat invoer niet wordt
  bewaard of gebruikt voor training.
- De bewaartermijn van het logplatform en van de back-ups van SDP; die van de gegevens in de app staat hierboven
.
- Of er een DPIA nodig is.
- De doeleinden en de grondslag per verwerking, en de rechten van de betrokkene (inzage, rectificatie,
  verwijdering, bezwaar en een klacht bij de Autoriteit Persoonsgegevens). De deelnemende instelling stelt
  ze vast.
