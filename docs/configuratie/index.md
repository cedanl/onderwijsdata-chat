---
icon: lucide/settings
---

# Configuratie

De app leest zijn instellingen uit omgevingsvariabelen. Lokaal kan een `.env` ze leveren (kopieer `.env.example` naar `.env` en pas de waarden aan); in containers en op Kubernetes komen ze uit het platform en de secrets. `.env.example` bevat alle variabelen die de app leest, met hun standaardwaarde en een korte uitleg; een test (`tests/test_env_example.py`) houdt dat gelijk met de code. Met `docker compose up` (zie [Docker Compose](../hosting.md#docker-compose)) gaat `.env` ook naar de container.

## Verplichte instellingen

| Variabele | Beschrijving |
|-----------|--------------|
| `MODEL` | Model in LiteLLM-formaat: `provider/model-naam` — zie [Providers & modellen](providers.md). Er is een standaardwaarde; stel hem expliciet in voor een reproduceerbare uitrol |
| API key | Afhankelijk van de provider: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, etc. Alleen vereist voor providers die authenticatie vragen |

Minimale configuratie voor Anthropic:

```dotenv
MODEL=anthropic/claude-sonnet-4-6
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Optionele instellingen

| Variabele | Standaard | Beschrijving |
|-----------|-----------|--------------|
| `AVAILABLE_MODELS` | *(niet ingesteld)* | Kommagescheiden lijst van modellen in de model-picker — zie [Model-picker](#model-picker) |
| `USER_MODELS` | *(niet ingesteld)* | Per-gebruiker model-picker — zie [Per-gebruiker model-picker](#per-gebruiker-model-picker) |
| `MAX_TOKENS` | `40960` | Maximum tokens per LLM-aanroep |
| `TEMPERATURE` | `0` | Sampling-temperatuur van het model; 0 geeft de minst wisselende uitkomsten, maar maakt de modeltekst niet deterministisch (de berekeningen in code zijn dat wel) |
| `SEED` | `42` | Vaste seed voor providers die dat ondersteunen; de rest negeert hem |
| `MAX_TOOL_ITERATIONS` | `25` | Maximum aantal modelrondes met tools per vraag, herkansing inbegrepen; één ronde kan meer tools tegelijk aanroepen |
| `MAX_HISTORY` | `40` | Maximum aantal berichten in gespreksgeschiedenis die het model ziet. Daarboven vallen de oudste berichten af, maar de eerste vraag blijft staan: live, bij een heropend gesprek en in de browser op dezelfde manier. Bepaalt ook het aantal vragen per gesprek: `MAX_HISTORY // 2` (een vraag en zijn antwoord), minimaal 1; daarna neemt de meegeleverde frontend geen nieuwe vraag meer aan. De server dwingt dat aantal beurten niet zelf af; voor kosten en belasting gelden de rate limits en tokenbudgetten. De frontend krijgt beide via `/api/config` en volgt dus een gewijzigde instelling |
| `CHAT_RATE_LIMIT` | `30` | Verzoeken die het model kosten (vraag, verduidelijking, dashboard, rapport) per gebruiker per venster; zonder login per verbinding. Daarboven een melding met de wachttijd |
| `CHAT_RATE_WINDOW_S` | `600` | Het venster van `CHAT_RATE_LIMIT` in seconden |
| `MAX_GESPREKKEN_PER_GEBRUIKER` | `1000` | Bewaarde gesprekken per gebruiker; een nieuw gesprek daarboven krijgt een 507 met de vraag oude gesprekken of rapporten te verwijderen, een bestaand gesprek bijwerken mag. `0` zet het uit |
| `MAX_WERKBOEKEN_PER_GEBRUIKER` | `500` | Hetzelfde voor rapporten en dashboards |
| `MAX_OPSLAG_PER_GEBRUIKER_MB` | `100` | De samen bewaarde grootte van gesprekken en werkboeken per gebruiker; bijwerken telt alleen het verschil. `0` zet het uit |
| `TOKENBUDGET_DAG` | `1500000` | Tokenbudget per gebruiker per dag (UTC), in invoertoken-equivalenten: nieuwe invoer x1, uit de cache gelezen x0,1, cache geschreven x1,25, uitvoer x5 (`core/tokenbudget.py`). Een typische vraag kost rond de 20.000, dus de standaard is zo'n 75 vragen per dag (dezelfde schatting als de meter). Daarboven een melding en geen modelaanroep; `0` zet het uit. Zonder login geen budget. De chat toont de stand in een verbruiksmeter (event `usage` en `GET /api/usage`, [API](../api.md)): de vragen die er nog in passen, schat hij als de ruimte gedeeld door 20.000. Op test `6000000`, op playground `3000000` (twee keer de standaard, voor zware vragen en rapporten: zo'n 150 vragen per dag) |
| `TOKENBUDGET_MAAND` | `15000000` | Hetzelfde per kalendermaand; `0` zet het uit. Op test `60000000`, op playground `30000000` |
| `TOKENBUDGET_VRIJGESTELD` | leeg | Accounts zonder tokenbudget, gescheiden door komma's; de naam moet precies kloppen. Hun gebruik telt wel mee in de database. Op test `demo` |
| `CHAT_RATE_LIMIT_VRIJGESTELD` | leeg | Accounts zonder berichtlimiet op de chat (`CHAT_RATE_LIMIT`), gescheiden door komma's; de naam moet precies kloppen en een gast valt er nooit onder. Hun verzoeken tellen wel mee. Op test `demo` |
| `GEAVANCEERD_PILOT` | leeg | Pilotaccounts voor de instelling "Geavanceerd", gescheiden door komma's: accountnamen (met SRAM het e-mailadres, anders `sub`), de naam moet precies kloppen. Bij de eerste login van zo'n account, als er nog geen keuze bewaard is, staat Geavanceerd aan; daarna beslist de gebruiker, en uit blijft uit. Nooit een rol, instelling of functie. Zie [Kwaliteit en veiligheid](../kwaliteit-en-veiligheid.md#geavanceerd-alleen-erbij-nooit-minder-bescherming) |
| `MAX_WS_PER_USER` | `10` | Open chatverbindingen per ingelogde gebruiker (elk venster met chat of dashboard is er een). Daarboven sluit de server de nieuwe verbinding met code 1013 en een melding. Ruim, omdat een gedeeld demo-account in een zaal veel vensters opent; zonder login telt alleen het totaal |
| `MAX_WS_TOTAL` | `100` | Open chatverbindingen op de pod samen |
| `MAX_CONCURRENT_RUNS` | `8` | Runs die tegelijk het model aanroepen (vraag, verduidelijking, rapport). Een volgende wacht op een plaats |
| `RUN_QUEUE_TIMEOUT_S` | `60` | Seconden dat een run op een plaats wacht; daarna de melding dat het druk is, en geen run. Op playground `120` |
| `MAX_SANDBOX_RUNS` | `2` | Gelijktijdige kindprocessen van `run_analysis`; elk laadt pandas en de data, dus het geheugen van de pod bepaalt dit |
| `SANDBOX_QUEUE_TIMEOUT_S` | `20` | Seconden dat een analyse op een vrij proces wacht; daarna krijgt het model de melding dat de analyseomgeving bezet is. Op playground `45` |
| `RUN_ANALYSIS_ENABLED` | `true` | Of `run_analysis` (Python van het model, in een kindproces van de pod) beschikbaar is. `false` (ook `0`, `no`, `off`) haalt de tool uit de toolset en de systeemprompt; een aanroep krijgt dan een weigering zonder kindproces. Wie instellingsdata aanzet, zet dit op `false` of laat de scripts in een aparte runner draaien: het kindproces is geen beveiligingsgrens. Zie [Isolatie van run_analysis](../sandbox-isolatie.md) |
| `MAX_MESSAGE_CHARS` | `4000` | Maximum aantal tekens per nieuw chatbericht (na het weghalen van witruimte aan begin en eind). Langere berichten weigert de server met een foutmelding; de invoerbalk telt mee vanaf 80%. De invoerbalk krijgt deze waarde via `/api/config` en volgt dus een gewijzigde instelling |
| `HISTORY_MAX_CHARS` | `MAX_HISTORY × MAX_MESSAGE_CHARS` (160000) | Maximum aantal tekens van de hele aangeleverde gespreksgeschiedenis samen. Daarboven vallen de oudste beurten af, zodat lange gesprekken blijven openen; de historie begint daarna altijd met een gebruikersbeurt. Minimaal 1: een lagere waarde wordt 1 |
| `RUN_SLOW_S` | `20` | Seconden tot de chat onder de voortgang zegt dat het even kan duren |
| `RUN_TIMEOUT_S` | `300` | Seconden tot een vraag wordt gestopt |
| `GENEREER_TIMEOUT_S` | `480` | Seconden tot een rapport aan de serverkant wordt gestopt (onder de 10 min van de frontend) |
| `BRONSTATUS_INTERVAL_S` | `120` | Seconden tussen twee metingen of CBS, DUO, RIO, UWV en de inspectie antwoorden; een bron die niet antwoordt staat dan bij het openen van de app als niet live. `0` zet de meting uit |
| `LITELLM_REQUEST_TIMEOUT` | `1200` | Seconden per leesoperatie van een modelaanroep: de wachttijd tot de headers en daarna de langste stilte in de stream, geen totale duur; een lang, doorlopend antwoord raakt hem niet. Ligt boven `RUN_TIMEOUT_S`, dus een nieuwe poging na een time-out past nu niet in een run. Alleen een time-out vóór de headers wordt opnieuw geprobeerd. De waarde volgt uit de hermeting (logregel `MODELAANROEP`; 04-11: langste stilte 19,7 s) |
| `CBS_ROW_LIMIT` | `5000` | Maximum rijen uit CBS-datasets |
| `RIO_PAGE_SIZE` | `50` | Maximum records per RIO-aanroep |
| `DUO_ROW_LIMIT` | `500` | Maximum rijen uit DUO-datasets |
| `CORS_ORIGINS` | *(leeg)* | Komma-gescheiden lijst van origins die de API cross-origin mogen aanroepen. Leeg is genoeg zolang de frontend via dezelfde origin draait. Origins worden exact vergeleken, zonder patronen: een origin met ergens een `*`, ook `https://*.nl`, wordt bij het opstarten geweigerd |
| `STORE_MAX_MB` | `512` | Bovengrens van de datastore in het geheugen: daarboven gaan de langst niet gebruikte tabellen eruit; een gesprek haalt ze uit zijn recept terug. Een tabel die langer dan 24 uur geleden is opgehaald, gaat er ook uit (`core/actualiteit.py`). Houd dit onder het geheugen van de pod |
| `DATABASE_PATH` | `onderwijsdata.db` | Pad voor het SQLite-databasebestand (alleen gebruikt zonder `POSTGRES_URI`) |
| `POSTGRES_URI` | *(niet ingesteld)* | PostgreSQL-URI (`postgresql://…`). Indien ingesteld slaat de app gesprekken en rapporten op in PostgreSQL in plaats van SQLite — zie [Professioneel hosten](../hosting.md#1-database-postgresql) |
| `ENABLE_DASHBOARDS` | `false` | Zet op `true` om de vaste dashboards (pagina `/dashboards` en `GET /api/dashboard/*`, zie [Dashboards](../dashboards.md)) aan te zetten. Standaard uit; de dashboardbouwer is verwijderd. `manifests/test/values.yaml` en `manifests/playground/values.yaml` zetten hem aan, productie houdt hem uit |
| `ENABLE_WO_PERSONEEL` | `false` | Zet op `true` om `get_wo_personeel` (personeel van de universiteiten uit het WOPI-bestand van UNL) in de toolset te zetten. `manifests/test/values.yaml` en `manifests/playground/values.yaml` zetten hem aan (sinds 6 december 2026, op besluit van de gebruiker; UNL heeft hergebruik niet schriftelijk bevestigd); productie houdt hem uit |
| `STUDIEKEUZEDATABASE_API_KEY` | *(niet ingesteld)* | Bearer-sleutel van de Studiekeuzedatabase van het Landelijk Centrum Studiekeuze. Met sleutel staat `get_studiekeuze` in de toolset en in de tools van de MCP-server (`mcp_server.py`, ook op `/mcp`), staat het record in de zoekcatalogus en tonen het startscherm en het databronnenvenster de bron (`/api/config` `bronnen.studiekeuze`); zonder sleutel niets daarvan. Een geheim: via SOPS/Flux, nooit in de repo. Test en playground hebben hem (`manifests/<omgeving>/values.yaml`, optioneel uit de secret), development en productie niet. De sleutel hoort bij de leveringsvoorwaarden van LCSK: zie `docs/databronnen.md` in de repository |
| `MAX_DASHBOARD_LOADS` | `4` | Gelijktijdige dashboardladingen op de pod; een koude lading haalt tot zes DUO-bestanden in het geheugen |
| `DASHBOARD_QUEUE_TIMEOUT_S` | `30` | Seconden dat een dashboardlading op een plaats wacht; daarna HTTP 503 met de melding dat het druk is |
| `DASHBOARD_TIMEOUT_S` | `90` | Seconden tot de gebruiker een melding met een nieuwe poging krijgt (HTTP 504); de lading loopt door en vult de cache |
| `DASHBOARD_TRAAG_S` | `5` | Seconden waarboven een dashboardlading één INFO-regel in het log schrijft (`DASHBOARD traag: eindpunt=… duur=… s`). Een koude lading haalt de bronnen bij de eerste aanvraag na een start en duurt 10–23 s; een warme tienden van seconden |
| `DASHBOARD_WARMUP` | `true` | Met `ENABLE_DASHBOARDS=true` warmt de app na de start de dashboards op de achtergrond op: één lading per eindpunt voor één instelling per soort (hbo, wo, mbo), na elkaar en onder `MAX_DASHBOARD_LOADS`, zodat de eerste gebruiker niet 10–23 s wacht. De start wacht er niet op. `false` of `0` zet het uit. Zie [Dashboards](../dashboards.md#laadtijd-van-de-eerste-lading) |
| `PROMPT_LIBRARY_BASE_URL` | leeg | Adres van de Prompt Library, alleen `https://<host>` (een poort mag; een `/` aan het eind valt weg). Met een adres staat in de lege chat onder de startvragen "Weet je niet welke vraag je moet stellen? Bekijk de sjablonen in de Prompt Library." met een link naar de sjablonen van deze app (`<adres>/?tag=tag%3AEDUdata`), en in de voettekst van de startpagina het blok "Meer van Npuls" met een link naar `<adres>/`. Beide openen in een nieuw tabblad; de app roept de library zelf nooit aan. Leeg: geen van beide. Een andere waarde (`http://`, een pad, query, fragment of inloggegevens) laat de app niet starten. De frontend krijgt het adres via `/api/config`. Het chart zet het standaard leeg; `manifests/test/values.yaml` zet `https://prompt-library.test.sdp.surf.nl` en `manifests/playground/values.yaml` zet `https://prompt-library.playground.sdp.surf.nl`, de andere omgevingen laten het leeg |
| `ENABLE_FEEDBACK` | `true` | Zet op `false` om de feedbackknop op rapporten en dashboards en de link Feedback (en `/api/feedback*`) uit te schakelen. De vragen staan in `core/feedback.py`; antwoorden komen in de tabel `feedback`. De 👍/👎 per chatantwoord zijn sinds 09-11 weg, en hun tabel `answer_feedback` ook. Ook de link Feedback (`/api/feedback/algemeen`) hangt eraan: berichten komen in `algemene_feedback`, `python -m scripts.algemene_feedback` zet ze op een rij |
| `APP_ENV` | `local` | De omgeving: `local`, `development`, `test`, `playground` of `production`; `manifests/<omgeving>/values.yaml` zet hem. Buiten `local` schrijft de app JSON-logs; alleen `local`, `development` en `test` geven het OpenAPI-schema (`/api/openapi.json`), op `playground` en `production` is het er niet; Swagger UI en ReDoc zijn er nergens. Met `local` (geen login) krijgt een verzoek met een `Host` buiten `localhost`, IP-adressen en de hosts van `SERVER_URL` en `CORS_ORIGINS` HTTP 400 (DNS-rebinding). Een andere waarde laat de app niet starten |
| `ALLOW_ANONYMOUS` | *(niet ingesteld)* | Alleen `true` telt. Buiten `APP_ENV=local` start de app niet zonder login (`CHAT_USERS` of `OIDC_PROVIDER`); deze vlag staat een bewust openbare demo toe en geeft bij het opstarten een WARNING. Zonder login heet elke bezoeker `gast` en delen ze alle gesprekken en rapporten |
| `LOG_LEVEL` | `INFO` | Loggingniveau: `DEBUG`, `INFO`, `WARNING`, `ERROR` of `CRITICAL` (hoofdletters maken niet uit, leeg is `INFO`); een andere waarde laat de app niet starten, met één regel in het log. **Let op:** op `DEBUG` komt de letterlijke vraag- en antwoordtekst — en dus eventuele persoonsgegevens — in het log en de logaggregatie terecht (op `INFO` alleen lengte en hash). Ook fouttekst en de traceback van een interne fout staan alleen op `DEBUG` in het log; op `INFO` alleen het fout-ID, het type en een kenmerk. Niet gebruiken op test of productie met echte gebruikers, en houd rekening met de bewaartermijn van de logaggregatie |
| `MCP_API_KEYS` | *(niet ingesteld)* | Kommagescheiden API-sleutels voor `/mcp`, de MCP-server over HTTP. Zonder sleutels bestaat `/mcp` niet (404); met sleutels vraagt elk verzoek `Authorization: Bearer <sleutel>`. Meer sleutels tegelijk om te roteren en per consument. Een geheim: via SOPS/Flux, nooit in de repo; test en playground lezen hem optioneel uit het eigen secret `onderwijsdata-chat-mcp`. |
| `MCP_RATE_LIMIT` | `60` | Verzoeken op `/mcp` per sleutel per venster; daarboven HTTP 429 met `Retry-After`. Een sessie van een MCP-client kost een paar verzoeken plus één per toolaanroep. Geldt voor elke tool, ook `get_studiekeuze` |
| `MCP_RATE_LIMIT_IP` | `120` | Verzoeken op `/mcp` per IP-adres per venster, ook met een foute sleutel. Achter de ingress is dat het adres van de ingress zolang uvicorn `X-Forwarded-For` niet vertrouwt (`FORWARDED_ALLOW_IPS`, SECURITY.md S5): dan een totaalgrens voor `/mcp` |
| `MCP_RATE_WINDOW_S` | `60` | Het venster van beide rate limits van `/mcp` in seconden |
| `MCP_MAX_GELIJKTIJDIG` | `4` | Verzoeken die tegelijk op `/mcp` lopen, en threads voor hun toolaanroepen, ook die van `get_studiekeuze`; los van `MAX_CONCURRENT_RUNS` van de chat |
| `MCP_WACHT_S` | `1` | Seconden dat een verzoek op `/mcp` op een plaats wacht; daarna HTTP 503 met `Retry-After`, geen lange wachtrij |
| `MCP_TOOL_TIMEOUT_S` | `30` | Seconden per toolaanroep op `/mcp`; daarna een MCP-fout (`isError`). De eerste zoekactie laadt het DUO-instellingenregister (enkele seconden). De grootte van een resultaat volgt `TOOL_RESULT_MAX_CHARS`, zoals in de chat |
| `METRICS_TOKEN` | *(niet ingesteld)* | Bearer-token voor `GET /metrics`, de Prometheus-metrics van de pod. Zonder token bestaat `/metrics` niet (404); met token vraagt elk verzoek `Authorization: Bearer <token>`, anders 401. Een geheim: via SOPS/Flux, nooit in de repo; test leest hem optioneel uit de secret. Zie [Productiemonitoring](../kwaliteit-en-veiligheid.md#metrics-get-metrics) |
| `LOG_HASH_SECRET` | *(niet ingesteld)* | Geheim voor de hash in logregels (`len=… hash=…`): met geheim een HMAC, zodat wie het log heeft geen geraden vraag tegen de hash kan controleren. Via SOPS/Flux, nooit in de repo; zonder geheim een kale SHA-256 |
| `GLITCHTIP_DSN` | *(niet ingesteld)* | Het adres (DSN) van het GlitchTip-project voor foutmeldingen (`core/foutmelding.py`). Niet ingesteld of leeg = uit; met `APP_ENV=local` ook uit. Gaat mee: type van de fout en de keten van typen, plaatsen in de code, niveau, versie, commit en omgeving, het route-sjabloon, de methode en status, de naam van de tool, de plek in de app, Python, OS, bibliotheekversies, installatiewijze, en CPU, geheugen, duur en tokens in klassen; de volledige lijst staat in `docs/privacy.md` ("Het logboek"). Nooit fouttekst, vraag- of gesprekstekst, toolargumenten, variabelen, verzoek of gebruiker. Een geheim: via SOPS/Flux, nooit in de repo; test leest hem optioneel uit de secret, playground optioneel uit het eigen secret `onderwijsdata-chat-glitchtip` (buiten git, niet van Flux). Aanzetten: zie `docs/operatie.md` ("Foutmeldingen naar GlitchTip") in de repository; een installatie buiten SDP: [Foutmeldingen buiten SDP](../foutmeldingen-buiten-sdp.md) |
| `GLITCHTIP_TRACES_SAMPLE_RATE` | `0` | Tracing naar GlitchTip (het tabblad Performance): het deel van de API-verzoeken en chatbeurten met een transactie, van 0 tot en met 1 met een punt (`0.1`). 0, leeg of een ongeldige waarde = uit; werkt alleen met `GLITCHTIP_DSN` en buiten `APP_ENV=local`. Geen geheim: test en playground zetten `0.1` in `values.yaml`. Gaat mee: het route-sjabloon, de methode en status, de naam van de tool, het model, de tokens in klassen en de duur; nooit URL met waarden, query, SQL, vraag, prompt of gebruiker. De volledige lijst staat in `docs/privacy.md` ("Het logboek"); zie ook `docs/operatie.md` ("Tracing (Performance)") in de repository |

---

## Nepmodel voor lokaal testen

Zonder API-sleutel draait de chat met het nepmodel: `MODEL=mock/<scenario>`. De app, de toollaag (catalogus,
CBS, DUO, RIO), de controles en de UI werken echt; alleen het model is nep en antwoordt vast en herhaalbaar
(`agent/nepmodel.py`). Er is geen aparte vlag: het prefix `mock/` is de schakelaar.

```dotenv
MODEL=mock/default
APP_ENV=local
```

| Scenario | Wat het doet |
|----------|--------------|
| `mock/default` | Zoekt in de catalogus met de vraag, laadt één vaste CBS-tabel (mbo-studenten landelijk) en antwoordt met wat de tools gaven. Het laden haalt CBS op, dus internet is nodig. |
| `mock/tekst` | Antwoordt met een vaste tekst, zonder tools en zonder netwerk. |
| `mock/verzonnen` | Noemt eerst een getal dat in geen data staat (27.135, over twee tekststukken), zonder tools en zonder netwerk; de getalcontrole trekt dat antwoord in en de correctieronde noemt het niet. Voor de test dat een ingetrokken getal nooit in beeld komt. |
| `mock/traag` | Noemt vooraan twee getallen die de getalcontrole toetst (27.135 en 70,6%) en schrijft dan langzaam door, ruim twintig seconden, zonder tools en zonder netwerk. Voor de test dat die getallen na **Stop** "…" blijven, niet gecontroleerd. Wie niet stopt, ziet de controle het antwoord intrekken. |

Een rapport geeft in elk scenario een kort vast rapport, als er data in het gesprek geladen is. Zonder
`AVAILABLE_MODELS` toont de model-picker de scenario's. Alleen voor `APP_ENV` `local` en `development`: elders start
de app niet zodra `MODEL`, `AVAILABLE_MODELS` of `USER_MODELS` een `mock/`-model noemt. De modelnaam `mock/…` komt
wel in de manifesten, logs en het tokengebruik van wat je lokaal maakt.

---

## Model-picker

De model-picker verschijnt alleen als `AVAILABLE_MODELS` is ingesteld en de gebruiker de instelling "Geavanceerd" aan heeft. Zonder `AVAILABLE_MODELS` gebruikt de app altijd het `MODEL` uit `.env` — geen picker, geen keuze. Zonder Geavanceerd ook: met een login gebruikt de server dan `MODEL`, welk model de client ook meestuurt; zonder login bewaart de browser de instelling en begrenst de server alleen tot het aanbod. Het aanbod is ook een grens aan de serverkant: stuurt een client een model dat niet in het aanbod van die gebruiker staat (`USER_MODELS` of anders `AVAILABLE_MODELS`), dan gebruikt de server `MODEL`.

```dotenv
AVAILABLE_MODELS=azure_ai/claude-sonnet-4-6,azure_ai/claude-haiku-4-5,azure_ai/gpt-4o
MODEL=azure_ai/claude-sonnet-4-6
```

`MODEL` bepaalt welk model standaard geselecteerd is in de picker. Zet dit op één van de modellen in `AVAILABLE_MODELS`.

Modellen van verschillende providers kunnen gecombineerd worden — LiteLLM leest per provider automatisch de juiste API keys:

```dotenv
AVAILABLE_MODELS=anthropic/claude-sonnet-4-6,openai/gpt-4o,ollama_chat/llama3.1:8b,deepseek/deepseek-chat
```

!!! warning "Zet altijd alle benodigde API keys"
    Elk model in `AVAILABLE_MODELS` moet via de bijbehorende omgevingsvariabele bereikbaar zijn. Een model in de picker zonder werkende API key geeft een foutmelding bij gebruik.

---

## Per-gebruiker model-picker

Met `USER_MODELS` kun je per gebruiker een apart modelaanbod configureren. Gebruikers die niet in de lijst staan, krijgen de globale `AVAILABLE_MODELS`.

```dotenv
USER_MODELS=alice:anthropic/claude-sonnet-4-6,anthropic/claude-haiku-4-5;bob:openai/gpt-4o
```

Formaat: `gebruiker:model1,model2;gebruiker2:model3`. Vereist dat `CHAT_USERS` is ingesteld voor authenticatie.

---

## Chatgeschiedenis & authenticatie

| Variabele | Standaard | Beschrijving |
|-----------|-----------|--------------|
| `CHAT_SECRET` | *(niet ingesteld)* | HMAC-secret voor de tokens, en de basis van de pseudoniemen van accountnamen en adressen in `tokengebruik`, `rate_limit_hits`, `revoked_users`, `oidc_gebruikers`, `geavanceerd` en `herlaadvlaggen` (`core/pseudoniem.py`); roteren verloopt de sessies en zet de tellers in `tokengebruik` en `rate_limit_hits` op nul. Het pseudoniem in `revoked_users` verandert dan ook; dat laat geen gat, want de tokens die het introk gelden dan ook niet meer. Verplicht zodra `CHAT_USERS` of `OIDC_PROVIDER` is ingesteld: zonder start de app dan niet, met één melding in het log (`Config.validate()`). Zonder login gebruikt de app een vaste ontwikkelsleutel; buiten `local` waarschuwt de start daarvoor |
| `CHAT_USERS` | *(niet ingesteld)* | Wachtwoord-authenticatie: `user:pass,user2:pass2`. Vereist dat `CHAT_SECRET` is ingesteld. |
| `SESSION_TTL_HOURS` | `8` | Geldigheid van een token in uren (decimaal mag, bv. `0.5`). Of een token wordt ververst, hangt af van `OIDC_PROVIDER` (SRAM), niet van de manier van inloggen. Alleen zonder `OIDC_PROVIDER` moet een wachtwoordgebruiker na deze tijd opnieuw inloggen. De browser ververst het token ca. 5 minuten voor het verlopen, na elke manier van inloggen (ook het wachtwoordformulier zonder herladen); een mislukte verversing (netwerk, serverfout) wordt elke minuut opnieuw geprobeerd tot het token verloopt. |
| `SESSION_MAX_HOURS` | `24` | Maximale sessieduur in uren vanaf het inloggen: verversen (SRAM) geeft nooit een token dat later verloopt. Met `OIDC_PROVIDER` wordt elke sessie bij gebruik verlengd tot dit maximum, ook die van een wachtwoordaccount (`CHAT_USERS`). |

Een ongeldige of niet-positieve waarde voor `SESSION_TTL_HOURS` of `SESSION_MAX_HOURS` laat de app niet starten. Uitloggen trekt het token ook server-side in (tabel `revoked_tokens`).

### Bewaartermijn en opschoning

| Variabele | Standaard | Beschrijving |
|-----------|-----------|--------------|
| `BEWAARTERMIJN_GESPREKKEN_DAGEN` | `90` | Dagen na de laatste activiteit waarna een gesprek (met zijn datarecepten en bewijsrijen) en feedback (`feedback`, `algemene_feedback`) worden verwijderd. |
| `BEWAARTERMIJN_RAPPORTEN_DAGEN` | `365` | Dagen nadat een rapport of dashboard voor het laatst is opgeslagen of geopend waarna het wordt verwijderd. |

De opschoning draait als `python -m persistence.opschonen` (met `--droog`: alleen tellen), op SDP als CronJob uit de Helm-chart (`opschonen.enabled`, aan op test en playground). Een termijn die geen geheel getal is of korter dan 7 dagen verwijdert niets (exitcode 2); een databasefout rolt alles terug (exitcode 1). De app zelf start altijd, ook met een ongeldige termijn. Zie `docs/privacy.md` in de repository.

### SURF SRAM-login (OIDC)

SRAM-login is actief als `OIDC_PROVIDER` is ingesteld én de discovery-URL, client-gegevens en `SERVER_URL` aanwezig zijn (`auth/oidc.py`). Ook hiervoor moet `CHAT_SECRET` ingesteld zijn.

| Variabele | Standaard | Beschrijving |
|-----------|-----------|--------------|
| `OIDC_PROVIDER` | *(niet ingesteld)* | Naam van de provider (bijv. `sram`); zet OIDC-login aan |
| `OIDC_DISCOVERY_URL` | *(niet ingesteld)* | OpenID-discovery-URL van de provider (`…/.well-known/openid-configuration`) |
| `OIDC_CLIENT_ID` | *(niet ingesteld)* | Client-ID van de geregistreerde applicatie |
| `OIDC_CLIENT_SECRET` | *(niet ingesteld)* | Client-secret; hoort in een (SOPS-versleutelde) secret, nooit in de repo |
| `SERVER_URL` | *(niet ingesteld)* | Publieke basis-URL van de app, bijv. `https://onderwijsdata-chat.test.sdp.surf.nl` |
| `SERVER_REDIRECT` | `/api/auth/oidc/callback` | Callback-pad dat bij de provider als redirect-URI is geregistreerd |

Endpoints: zie [API Referentie → Authenticatie](../api.md).

!!! info "Authenticatie is optioneel"
    Zonder `CHAT_USERS` en zonder OIDC werkt de app zonder login. Gesprekken worden dan wel bewaard, maar allemaal onder één gedeelde gebruiker (`gast`).

---

## SURF Willma AI-Hub

Willma is de AI-Hub van SURF voor het Nederlandse onderwijs. Om via Willma te draaien:

```dotenv
MODEL=openai/<model-naam>
WILLMA_API_KEY=<jouw-willma-key>
WILLMA_BASE_URL=https://willma.surf.nl/api/v0
```

De beschikbare modelnamen haal je op bij Willma zelf:

```bash
curl -H "X-API-KEY: $WILLMA_API_KEY" "$WILLMA_BASE_URL/models"
```

!!! note "Hoe werkt dit in de code?"
    Wanneer `WILLMA_API_KEY` is ingesteld, worden `api_base`, `api_key` en een `X-API-KEY` header automatisch meegegeven aan elke LiteLLM-aanroep (zie `agent/models.py`). Voor alle andere providers regelt LiteLLM de authenticatie op basis van standaard omgevingsvariabelen.

---

Zie [Providers & modellen](providers.md) voor een overzicht van alle ondersteunde providers met voorbeeldconfiguraties.
