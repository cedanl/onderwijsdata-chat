# Security bevindingen

Overzicht van bekende en mogelijke beveiligingsproblemen. Gebaseerd op de quickscan van Alan Berg (30-06-2026) en aanvullende code-review. Op 09-10-2026 nagelopen tegen de code op `main` (#484).

## Een kwetsbaarheid melden

Meld een kwetsbaarheid **niet** in een openbaar issue, een MR of de GitHub-spiegel (die is publiek).

- **Met een account op git.sdp.surf.nl:** maak een *confidential* issue in `surf-internal/npuls/ceda/onderwijsdata-chat`
  met wat je zag, hoe je het naspeelt en wat het raakt.
- **Zonder account:** open op GitHub (`cedanl/onderwijsdata-chat`) een issue met alleen de vraag om contact, zonder
  details; het team neemt dan contact met je op.

Het team bevestigt een melding binnen vijf werkdagen en spreekt dan af wanneer en hoe de fix en de bekendmaking komen.
Een bevestigde bevinding komt daarna in dit log.

---

## Status overzicht

| # | Bevinding | Ernst | Status |
|---|---|---|---|
| S1 | HTML-injectie in geëxporteerde rapporten | Hoog | ✅ Opgelost (escaping in de frontend) |
| S2 | Lodash kwetsbare versie op loginpagina | Hoog | ✅ Opgelost (Chainlit verwijderd) |
| S3 | Ontbrekende HTTP security headers | Gemiddeld | ✅ Opgelost (middleware); `'unsafe-inline'` blijft een restpunt in S13 |
| S4 | Foutmeldingen lekken interne exceptie-tekst | Gemiddeld | ✅ Opgelost (#404, #503) |
| S5 | Geen rate limiting op login of chat | Gemiddeld | ⚠️ Gedeeltelijk — login beperkt per gebruikersnaam + adres (#504, restrisico hieronder); chat per gebruiker of verbinding (#444) |
| S6 | JWT-token in query parameter (WebSocket) | Laag–Gemiddeld | ✅ Opgelost (`bearer`-subprotocol, #103) |
| S7 | Geen maximale inputlengte op chatberichten | Laag | ✅ Opgelost (`MAX_MESSAGE_CHARS` voor nieuwe invoer; `HISTORY_MAX_CHARS` voor de historie, zie S15; het profiel alleen vaste waarden, #1020) |
| S8 | CORS staat op `*` als env var ontbreekt | Gemiddeld | ✅ Opgelost (standaard dicht, #421; elke origin met een `*`, ook een patroon als `https://*.nl`, geweigerd bij het opstarten, #506) |
| S9 | JWT opgeslagen in localStorage | Laag | ℹ️ Geaccepteerd — zie S9; CSP-voorbehoud in S13 (#486) |
| S10 | Sessieduur 24 uur, niet instelbaar | Laag | ✅ Opgelost (8 u per token via `SESSION_TTL_HOURS`, max. 24 u na inloggen via `SESSION_MAX_HOURS`, #479) |
| S11 | Tool-enumeratie via LLM; `run_analysis` voert modelcode uit | Laag | ℹ️ Geaccepteerd voor open data — het model kan via `run_analysis` willekeurige Python laten uitvoeren; de sandbox beperkt de schade maar is geen beveiligingsgrens (#443). Uit te zetten met `RUN_ANALYSIS_ENABLED`; met instellingsdata vlag uit of een aparte runner (`docs/sandbox-isolatie.md`) |
| S12 | Dependency-kwetsbaarheden | Variabel | ✅ Gescand in CI, informatief (`audit:python`, `audit:npm`, #506) |
| S13 | CSP staat `'unsafe-inline'` toe | Laag–Gemiddeld | ⚠️ Deels opgelost (CDN-hosts weg, #486; `connect-src` alleen de eigen server, #506) |
| S14 | Token blijft na uitloggen geldig | Gemiddeld | ✅ Opgelost (denylist bij uitloggen, #479); restrisico — zie S14 |
| S15 | `history`-actie omzeilt de invoerlimiet | Laag | ✅ Opgelost (#500) — tekencap op de hele historie |
| S16 | Geen privacy-informatie bij opslag van gesprekken | Gemiddeld | ⚠️ Deels opgelost (#477, #507); open punten in #553 |
| S17 | Dashboard-refresh voert tool-aanroepen van de client uit | Gemiddeld | ✅ Opgelost (#505) — allowlist van load-tools; sinds #765 is het pad weg |
| S18 | `/info` gaf zonder inloggen databasetype en omgeving prijs | Laag | ✅ Opgelost (#518) |
| S19 | `LOG_LEVEL=DEBUG` zet gesprekstekst in het log | Laag | ℹ️ Gedocumenteerd (#516) — waarschuwing bij opstarten en in de docs |
| S20 | `/version` zonder inloggen geeft versie en commit prijs | Laag | ℹ️ Geaccepteerd (#552) — blijft open voor de deploycontrole; restrisico hieronder |
| S21 | SRAM-e-mailadres als sleutel van de gebruikersdata; `CHAT_USERS`-wachtwoorden in platte tekst | Laag–Gemiddeld | ℹ️ Bekend, bewust uitgesteld (#487, 19-10-2026) — de SRAM-gebruikerscache is al begrensd; voorwaarde voor productie hieronder |
| S22 | Opgeslagen rapport-HTML draaide met dialogen en pop-ups in de viewer en ongesandboxt in de download | Gemiddeld | ⚠️ Deels opgelost (#634) — viewer alleen `allow-scripts`, policy in frame en download; de server controleert de HTML niet (restpunt, voorwaarde voor productie hieronder) |
| S23 | Openbare oppervlakte: API-documentatie en dashboard-data zonder inloggen, geen `Permissions-Policy` | Laag | ⚠️ Deels opgelost (#636) — dashboard-eindpunten achter login en vlag, `Permissions-Policy` gezet; API-documentatie uit op playground en productie via `APP_ENV` (#676) |
| S24 | Geen grens op verzoekgrootte, geen Origin-controle op de WebSocket, API-antwoorden cachebaar | Gemiddeld | ⚠️ Deels opgelost (#682, #678) — grens in de app, Origin-controle, `no-store`, `base-uri`/`form-action`, tokenbudget per gebruiker per dag en maand (#678), opslagquotum per gebruiker (#682); rand (Traefik) open |
| S25 | De server begrensde de modelkeuze uit de chat niet tot het aanbod (`AVAILABLE_MODELS`/`USER_MODELS`) | Gemiddeld | ✅ Opgelost (#755) — `toegestaan_model` valt terug op `MODEL` bij elke naam buiten het aanbod |
| S26 | Een omgeving buiten lokaal kon stil zonder login starten (`CHAT_USERS` leeg, geen `OIDC_PROVIDER`): elke bezoeker was `gast` en zag alle gesprekken | Gemiddeld | ✅ Opgelost (#787) — `Config.validate` weigert de start buiten `APP_ENV=local`, tenzij `ALLOW_ANONYMOUS=true` |
| S27 | Nieuw eindpunt `/mcp` (MCP over HTTP voor SURF AI Chat) | Gemiddeld | ✅ Afgedekt bij de bouw (#706, #939, #940) — alleen met sleutels, Bearer constant-time, eigen limieten; per-IP-grens ziet achter de ingress het adres van de ingress (zoals S5) |
| S28 | SRAM-login zonder PKCE en nonce; het `id_token` werd niet gecontroleerd en `userinfo` blind vertrouwd | Gemiddeld | ✅ Opgelost (#1024, audit F-05) — PKCE (S256), nonce, `id_token` tegen de JWKS van de discovery (`iss`, `aud`, `exp`, `nonce`), `sub` van `userinfo` gelijk aan dat van het token; handmatige login op test nog te doen |

---

## Details

### S1 — HTML-injectie in rapporten ✅ Opgelost

**Aangetroffen in:** quickscan A1  
**Was:** `md.markdown(llm_output)` injecteerde raw `<script>` tags in geëxporteerde HTML-bestanden.  
**Nu:** de server-side export (`export/`) bestaat niet meer. Rapporten worden in de frontend opgebouwd door `buildReportHtml` (`frontend/src/reportHtml.js`). Tekst uit het model gaat door `escapeHtml`; de figure-JSON in het inline script gaat door `scriptSafe` (#474). Test: `frontend/src/__tests__/reportHtml.test.js`. `buildDashboardHtml` is weg met de dashboardbouwer (#765).  
**Opgeruimd (#506):** de ongebruikte dependency `nh3`, een overblijfsel van de server-side export, staat niet meer in `pyproject.toml` en `uv.lock`.

---

### S2 — Kwetsbare lodash ✅ Opgelost

**Aangetroffen in:** quickscan A2  
**Was:** lodash 4.17.21 op de Chainlit loginpagina (CVE-2026-2950, CVE-2025-13465, CVE-2026-4800).  
**Fix:** Chainlit verwijderd; eigen React-frontend gebruikt lodash niet.

---

### S3 — Ontbrekende HTTP security headers ✅ Opgelost

**Aangetroffen in:** ZAP-scan (16 alerts waaronder CSP, X-Frame-Options, HSTS, X-Content-Type-Options)  
**Fix:** middleware in `server.py` zet:
- `Content-Security-Policy` — beperkt script-, style-, img-, worker- en font-bronnen; `connect-src` staat alleen de eigen server toe (`'self'` plus de `wss://`-origin uit `SERVER_URL`, #506); `worker-src 'self' blob:` omdat de kaart (maplibre) zijn worker vanaf een `blob:`-URL start (#632); `base-uri 'self'` en `form-action 'self'` (#682). Restpunt `'unsafe-inline'`: zie S13
- `Cache-Control: no-store` op elk antwoord onder `/api/`, tenzij de route zelf een `Cache-Control` zet (#682, S24)
- `X-Frame-Options: DENY` en CSP `frame-ancestors 'none'` — voorkomt clickjacking
- `Strict-Transport-Security` — dwingt HTTPS af
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()` — de app gebruikt die browserfuncties niet, dus ook geen ingesloten frame of geïnjecteerd script mag ze vragen (#636)
- `Cross-Origin-Opener-Policy: same-origin` en `Cross-Origin-Resource-Policy: same-origin` — geen window-referentie van of naar een andere origin, en geen ander mag een antwoord van de app insluiten (#690). Uitzondering: `/assets/` krijgt `cross-origin`, want een rapportframe met alleen `allow-scripts` heeft een opake origin en laadt Plotly daarvandaan; die bestanden zijn de openbare build. Geen `Cross-Origin-Embedder-Policy`: de app gebruikt geen `SharedArrayBuffer` of andere functie die cross-origin isolatie vraagt, en `require-corp` zou elk ingesloten rapportframe en elke subresource aan dezelfde eis binden zonder dat het iets afschermt wat CSP en CORP nu niet al doen
- Geen `Server`-header — uvicorn start met `--no-server-header` (`Dockerfile`), dus antwoorden noemen de serversoftware niet. De middleware zet zelf geen lege `Server`-header meer: die kwam naast `Server: uvicorn` te staan in plaats van die te vervangen (#534)

---

### S4 — Foutmeldingen lekken interne tekst ✅ Opgelost

**Locatie:** `core/errors.py` (`friendly_error()`, `Gebruikersfout`), `routes/chat.py`  
**Fix (#404, #503):** alleen een `Gebruikersfout` — een fout waarvan de tekst voor de gebruiker is geschreven, zoals "Geen datasets geladen" — bereikt de browser letterlijk. Elke andere fout krijgt een vaste melding met een kort fout-ID; `log_interne_fout()` logt onder dat ID het type en een kenmerk van de exceptie (`fout_len=… fout_hash=…`) op ERROR, de traceback staat alleen op DEBUG in het log (#502). Dat geldt voor alle paden: het chat-antwoord, het rapport (`_generate_report()` vangt `Gebruikersfout` apart, al het andere gaat generiek) en model-/API-fouten zonder vaste tekst in `_FRIENDLY_ERRORS` (vaste melding met fout-ID, `modelafhankelijk` blijft gelden).

---

### S5 — Rate limiting op login en chat ⚠️ Gedeeltelijk

**Login (beperkt):** `POST /api/auth/login` in `routes/auth.py` gebruikt `_login_limiter = RateLimiter(max_attempts=5, window_seconds=60)`: maximaal 5 pogingen per minuut per gebruikersnaam + `request.client.host` (#504). Daarboven volgt `429` met een `Retry-After`-header, ook voor een poging met het juiste wachtwoord — de limiter verraadt niet welke poging goed was. `RateLimiter` (`core/rate_limit.py`) houdt de pogingen in het geheugen bij, per proces.  
**Feedback:** `routes/feedback.py` heeft een eigen limiter (3 per 600 seconden).  
**Chat (beperkt, #444):** de WebSocket `/api/chat` telt elk verzoek dat het model kost (vraag, verduidelijking, rapport) met `RateLimiter(CHAT_RATE_LIMIT, CHAT_RATE_WINDOW_S)` (standaard 30 per 600 s) per gebruikersnaam, en zonder login per verbinding (een vast ID per WebSocket dat een reset overleeft). Daarboven krijgt de client een foutmelding met de wachttijd en start er geen taak; voorbeeldvragen tellen niet mee. Per proces, in het geheugen, net als de login-limiter. Alleen op test slaan de accounts in `CHAT_RATE_LIMIT_VRIJGESTELD` (daar `demo`, voor live audits) de melding over; hun verzoeken tellen nog mee, en de login-limiet, de gelijktijdigheidsgrenzen, de MCP-limieten en het tokenbudget blijven gelden. De maximale berichtlengte staat los daarvan, zie S7.  
**Blokkade voor iedereen opgelost (#504):** uvicorn draait zonder `--forwarded-allow-ips` en de manifests zetten `FORWARDED_ALLOW_IPS` niet, dus achter de ingress ziet de limiter waarschijnlijk voor iedereen hetzelfde adres. Met alleen het IP als sleutel deelden alle wachtwoordgebruikers dan één budget van 5 pogingen per pod, en kon iemand zonder inloggegevens wachtwoord-login voor iedereen blokkeren. De sleutel is nu gebruikersnaam + adres: een vol budget raakt alleen die ene combinatie.  
**Restrisico:** de limiter ziet waarschijnlijk alleen het adres van de ingress. Daardoor kan iedereen die een gebruikersnaam kent die account blijvend buitensluiten door elke minuut 5 pogingen te doen, en kan één client met 5 pogingen per minuut per gebruikersnaam één wachtwoord over veel gebruikersnamen spuiten. Per echte client tellen vergt dat uvicorn `X-Forwarded-For` van de ingress vertrouwt (`FORWARDED_ALLOW_IPS` op het ingress-subnet; uvicorn leest die env var zelf). Dan ziet uvicorn het echte client-adres; het logfilter in `logging_config.py` houdt dat adres (en de query) uit de regel die uvicorn per WebSocket-verbinding schrijft. Het subnet is nog niet vastgesteld en welk adres de limiter in het cluster ziet is nog niet nagegaan.

---

### S6 — JWT-token zichtbaar in query parameter ✅ Opgelost

**Was:** de WebSocket kreeg het token als query-parameter in de URL mee, en die belandt in proxy- en serverlogs.  
**Fix (#103, commit `2e7dbb0`):** de browser geeft het token mee als subprotocol (`["bearer", token]`). `routes/chat.py` leest de header `Sec-WebSocket-Protocol` met `token_uit_protocol()` uit `core/auth.py` en bevestigt het subprotocol `WS_SUBPROTOCOL` (`bearer`). De server neemt geen token uit de query-string meer aan. Test: `tests/test_token_niet_in_url.py`.

---

### S7 — Geen maximale inputlengte op chatberichten ✅ Opgelost

**Locatie:** `routes/chat.py` — de WebSocket-acties `message`, `clarification_choice` en `clarification_form`  
**Probleem:** Een gebruiker kon een bericht van willekeurige lengte sturen. Een extreem lang bericht (bijv. 500k tokens) leidt tot hoge LLM-kosten en trage respons.  
**Fix (#481):** `MAX_MESSAGE_CHARS` (env, standaard 4000 tekens, geteld na `strip()`). De server weigert een langer bericht of een langere verduidelijkingskeuze met een foutmelding die het maximum en de verstuurde lengte noemt, zonder de inhoud te herhalen; er start geen LLM-aanroep. Bij het verduidelijkingsformulier (#1306) is elk vrij antwoord hoogstens 300 tekens en elke keuze een label uit het formulier zelf (`agent/formulier.py`, `toets`); de samengestelde tekst valt onder dezelfde grens. De invoerbalk krijgt het maximum via `/api/config` (#501), toont vanaf 80% een teller en verstuurt niets boven de grens; `maxLength` (twee keer het maximum) vangt alleen absurd grote plakacties af. Opgeslagen gesprekken (`history`) vallen buiten de grens, zodat een oud gesprek altijd te heropenen is. De historie zelf is sinds #500 begrensd op `HISTORY_MAX_CHARS` tekens in totaal (zie S15).
**Profiel (#1020):** het profiel uit de actie `settings` gaat de systeemprompt in en was vrije tekst zonder grens, met een `context`-veld dat de frontend niet meer kent. Een getal daarin was voor de getalcontrole "hard" (niet door de gebruiker in een bericht genoemd, audit L-03), en een instructie erin ging zo naar het model. `core/profiel.py` (`normaliseer_profiel`, in `_handle_settings` en `build_persona_block`) laat nu alleen door: een functie uit de vaste lijst (gelijk aan `frontend/src/functies.js`, een test houdt ze gelijk), een sector `mbo`/`hbo`/`wo` en een instelling uit het register (naam, alias of instellingscode, opgeslagen als de registernaam; boven 200 tekens zonder opzoeking weg). `model` gaat ongewijzigd door naar `_model` (#755). De rest, ook `context`, valt weg; zonder geladen register valt de instelling ook weg. De instellingskiezer in de frontend (`InstellingPicker`) geeft ook getypte tekst door die niet in het register staat; de server laat die nu vallen, het profiel heeft dan geen instelling.

---

### S8 — CORS staat standaard op `*` ✅ Opgelost

**Was:** de CORS-origins vielen terug op `*` als `CORS_ORIGINS` niet was ingesteld.  
**Fix (#421):**
- `config.py`: `CORS_ORIGINS` heeft als standaard `""`, dus zonder instelling staat geen enkele cross-origin toe.
- `Config.validate()` gooit een `ConfigError` als een origin in `CORS_ORIGINS` ergens een `*` bevat, dus ook bij `*` zelf en bij een patroon als `https://*.nl` of `*.example.nl`; de melding noemt die origins en de server start niet (#506). Een patroon zou nooit werken: de `CORSMiddleware` krijgt alleen `allow_origins` en vergelijkt een origin letterlijk, dus zo'n instelling faalde eerder stil. Wildcard-matching ondersteunen we bewust niet, omdat `allow_credentials` aan staat.
- `server.py` geeft `Config.get_parsed_cors_origins()` aan de `CORSMiddleware`.
- `manifests/{development,test,playground,production,staging-otc,production-otc}/values.yaml` noemen elk één expliciete `https://`-origin voor de eigen omgeving.

Test: `tests/test_config_cors.py`.

---

### S9 — JWT in localStorage ℹ️ Geaccepteerd

**Locatie:** `frontend/src/auth.js`  
**Probleem:** localStorage is toegankelijk via JavaScript (XSS-vector). Alternatieven zoals `httpOnly` cookies zijn robuuster.  
**Waarom geaccepteerd:** Een `httpOnly` cookie-oplossing vereist significante refactor en introduceert CSRF-risico's. Acceptabel risico voor de huidige doelgroep (interne gebruikers).  
**Voorbehoud:** de CSP beperkt XSS maar ten dele: `script-src` staat `'unsafe-inline'` toe (zie S13).  
**Heroverwegen bij:** publieke toegang of gevoeliger data.

---

### S10 — Sessieduur 24 uur ✅ Opgelost

**Locatie:** `core/auth.py` (`SESSION_TTL`, `SESSION_MAX`, `make_token`), `routes/auth.py` (`POST /api/auth/refresh`)  
**Probleem:** de geldigheid van een token stond vast op 24 uur (`_TOKEN_TTL`) en was niet via een environment variable in te stellen. Met OIDC gaf `POST /api/auth/refresh` voor een geldig token een nieuw token van 24 uur, zonder grens aan de totale sessieduur.  
**Fix (#479):** een token geldt `SESSION_TTL_HOURS` (standaard 8). Het token bevat het inlogmoment; verversen houdt dat vast en geeft nooit een token voorbij `SESSION_MAX_HOURS` (standaard 24) na inloggen. Daarna geeft `/api/auth/refresh` 401 en moet de gebruiker opnieuw inloggen. Een ongeldige of niet-positieve waarde laat de server niet starten.

**Instellen via env var:**
```
SESSION_TTL_HOURS=8
SESSION_MAX_HOURS=24
```
Test: `tests/test_auth.py`, `tests/test_token_intrekking.py`. Intrekking bij uitloggen: zie S14.

---

### S11 — Tool-enumeratie en modelcode in `run_analysis` ℹ️ Geaccepteerd

**Aangetroffen in:** quickscan A3  
**Bevinding:** Het LLM beantwoordt vragen als "welke tools heb je?" met een accurate lijst van beschikbare functies.  
**Beoordeling:** De toolnamen en beschrijvingen zijn niet geheim; ze staan ook in de open source repository. Geaccepteerd.  
**Modelcode:** het LLM roept alleen de aangeboden tools aan, maar één daarvan, `run_analysis`, voert door het model geschreven Python uit (#410, #62). Het model kan dus willekeurige Python laten uitvoeren; wat die code doet, bepaalt het model, en daarmee ook wie het model via een vraag of via opgehaalde data stuurt. De afscherming beperkt wat die code kan:
- een AST-controle vooraf (`tools/scriptcontrole.py`) die onder meer imports, namen en attributen met `__`, privé-attributen (`_naam`), frame-attributen, functies als `exec`, `eval`, `open` en `getattr`, functies van een bibliotheek die een module laden of een attribuut op naam ophalen (`operator.attrgetter`, `methodcaller`), wat objecten uit bytes opbouwt (`pd.read_pickle`, `np.load`, `allow_pickle=`), `as_strided`, een string die een module buiten de lijst van de sandbox noemt en een stdlib-module achter een bibliotheekobject (`pd.io.common.os`) weigert, ook in een pandas-expressie als `df.eval('@pd.io.common.os.getpid()')` (#443); een patroonwacht op namen, geen grens;
- een apart proces (`tools/sandbox.py` start `tools/sandbox_kind.py` met `python -I`) met een eigen lege werkmap, een omgeving zonder geheimen (alleen `HOME`, `LANG` en thread-instellingen) en een time-out van 10 seconden waarna het proces wordt gestopt;
- in dat proces resourcelimieten (CPU-tijd, geheugen, geen bestanden schrijven, geen nieuwe processen), alleen een handvol builtins (zonder `type`), en een audit hook die onder meer netwerk, subprocessen, schrijven en lezen buiten de Python-installatie weigert (nooit door `/proc`, nooit een relatief pad), ontpickelen, tracers, nieuwe draden en het vervangen van de code van een functie, en ook elke import die niet op een vaste lijst staat (pandas, numpy, plotly, hun afhankelijkheden en een paar rekenmodules uit de stdlib), met C-code alleen uit het bestand op de plek van de modulenaam in een pakket van de lijst (de C-code van de stdlib op de lijst laadt vooraf, daarna niets uit `lib-dynload`); de hook rekent met de tekens die C opent, niet met wat een object over zichzelf zegt; hij leest geen globale naam (alles ligt bij de start vast als standaardwaarde), en geen code van het script draait terwijl hij draait (de cyclische gc en signaalhandlers staan uit); wat al geladen is en buiten de hook om gaat, is er uitgeschakeld: elke functie die een ander proces aanwijst (een parameter `pid`, `pidfd`, procesgroep of `who`), `fork_exec`, `unshare`, `setns`, `os.mknod`, `os.mkfifo`, subinterpreters en nieuwe C-code die in de interpreter is ingebouwd.

**Vlag:** `RUN_ANALYSIS_ENABLED` (standaard `true`). Met `false` staat `run_analysis` niet in de toolset, noemt de systeemprompt de tool niet, en weigert een aanroep (ook een rapportfiguur uit een script) zonder kindproces; metric `edudata_sandbox_runs_total{outcome="weigering"}`. `core.config.run_analysis_toegestaan()` is de ene plek voor die beslissing, en de plek voor een toekomstige vlag voor instellingsdata.  
**Onderzoek (`docs/sandbox-isolatie.md`):** `tests/test_sandbox_geheimen.py` zet verzonnen waarden in `POSTGRES_URI`, `CHAT_SECRET` en de modelsleutels van een eigen serverproces en laat het kindproces, zonder AST-controle, lezen via `os.environ`, `/proc/self/environ` en `/proc/<ppid>/{environ,cmdline,fd,cwd}`: langs die wegen kwam geen geheim terug. Wegen om de audit hook heen wel, en elke reviewronde vond nieuwe: `pd.read_html` met lxml gaf een tabel uit een bestand in de werkmap van de server terug, `tokenizers` las een JSON-bestand, libc via cffi, Tcl (via `tkinter`, uit de stdlib) en een subinterpreter (die heeft de hook niet) gaven de hele omgeving van de server, en `sys.remote_exec` liet de server een script uit een pipe van het kindproces draaien dat `CHAT_SECRET` teruggaf. `tests/test_sandbox_uitgaand.py` probeert netwerk (TCP, UDP, DNS, urllib, http.client, asyncio, cffi, Tcl, een subinterpreter), processen, een ander proces en schrijven: een lokale TCP-socket ontving bytes via cffi, Tcl en een subinterpreter; `os.pidfd_open` met `signal.pidfd_send_signal` stopte een proces van dezelfde gebruiker (dus ook de server), en `resource.prlimit`, `os.setpriority` en `os.sched_setaffinity` verzwakten het; `_posixshmem`, `os.mknod`, `os.mkfifo` en `_dbm` maakten een bestand buiten de werkmap. Ook door de hele tool, met de AST-controle ervoor, kwam `CHAT_SECRET` terug: `pd.compat._optional.import_optional_dependency` gaf `importlib`, en daarmee laadde de C-code van cffi als `numpy._cffi_backend` (de hook keek alleen naar de naam) en las libc de omgeving van de server, ook een socket ontving bytes; een str-subklasse uit `type` liet de hook een ander pad zien dan C opende; en `np.core._ufunc_reconstruct` gaf `setattr` en de module van het kindproces, waarmee de regels van de hook uit gingen. Daarna nog twee: `pd.read_pickle` op een StringIO gaf via een pickle `setattr` en `sys.modules`, en daarmee ging de regel voor paden in de hook uit; `operator.attrgetter` haalde interne delen en importhulpen op met een string, en laadde Tcl als `statistics._tkinter` (de regel voor C-code keek naar map en naam, niet naar het bestand). Zonder de AST-controle zetten ook het vervangen van de regels in `__main__` en van de code van een functie van de hook de hook uit. Alle gevonden gaten zijn gedicht, per soort in plaats van per naam. In `tools/sandbox_kind.py`: een vaste lijst voor elke nieuwe import, C-code alleen uit het bestand op de plek van haar naam in een pakket van de lijst, geen nieuwe C-code uit `lib-dynload` of de interpreter, de tekens die C opent als toets (zonder `posixpath`, niet door `/proc`), een hook zonder globale namen die het vervangen van de code van een functie, ontpickelen, tracers, draden en gc-introspectie weigert, de cyclische gc en signaalhandlers uit, een regel die elke functie uitschakelt die een ander proces aanwijst, een paar losse functies zonder audit event uit, het event `sys.remote_exec` geweigerd en geen `type`. In `tools/scriptcontrole.py`: geen privé-attributen, geen functies die een module laden of een attribuut op naam ophalen, niets dat objecten uit bytes opbouwt, geen `as_strided` en geen string die een module buiten de lijst noemt. Daarna ontving de socket niets, kwam geen geheim terug en bleef het andere proces ongemoeid, langs elke gemeten weg.  
**Ontwerp en gVisor:** `docs/sandbox-isolatie.md` beschrijft een aparte runner-container (geen netwerk, geen geheimen, alleen-lezen, geen capabilities, `no-new-privileges`, grenzen voor geheugen, CPU en processen, een Unix-socket als enige verbinding; schets in `docs/schetsen/runner/`, niet in gebruik) en beoordeelt gVisor op papier: het beschermt de kernel van de host als meerdere instellingen één node delen, maar scheidt script en server niet als ze in dezelfde sandbox draaien. Aanbeveling: de runner als aparte pod, met gVisor als het platform het biedt en meerdere instellingen een cluster delen.

**Restrisico:** die lagen beperken de schade, maar zijn geen beveiligingsgrens. De AST-controle en de audit hook draaien in Python zelf; de pod draait als niet-root met `seccompProfile: RuntimeDefault` en zonder capabilities, maar die grens omsluit server en kindproces samen: tussen die twee staat geen eigen container, seccomp-profiel of aparte gebruiker (#443). Een ontsnapping, bijvoorbeeld via een fout in de interpreter of in pandas of numpy, draait als dezelfde gebruiker als de server. Verder, uit het onderzoek: `readlink` en `stat` hebben geen audit event, dus paden en metadata van bestanden (geen inhoud) zijn zichtbaar; `fork_exec` weigert nu, en daaronder ligt `RLIMIT_NPROC=0`, wat root niet bindt (de image draait als `appuser`, de pod met `runAsNonRoot`); en het kindproces deelt de `.venv` van de server: binnen pandas, numpy en plotly laadt een nieuw deel vrij (C-code alleen het bestand op de plek van de modulenaam, ook de testmodules van numpy), en wat al geladen is (ook de kern van Pillow) blijft bruikbaar; een pure-Python-module buiten de lijst laadt via `importlib.import_module` als haar eigen imports al geladen zijn. Belangrijker: de audit hook draait in hetzelfde proces als het script. Hij leest geen globale naam meer, weigert het vervangen van de code van zijn functies en laat geen code van het script draaien terwijl hij draait; in het onderzoek herschreef zo geen script zijn regels meer, ook niet zonder de AST-controle. Maar numpy maakt een array op elk geheugenadres dat een object via `__array_interface__` opgeeft: door de hele tool las een script zo het geheugen van het kindproces (met een klasse uit `type`, nu weg). Ook `as_strided` (een view buiten de array) en bytecode uit `marshal.loads` met `exec` (CPython controleert bytecode niet; niet gemeten) bereiken dat geheugen. Wie het schrijft, zet elke regel in dat proces uit, ook de vaste regels van de hook. Dat is in het proces niet dicht te zetten. De audit hook sluit dus de bekende wegen en hun soort, maar houdt geen vastberaden aanvaller tegen; die moet eerst langs de AST-controle, en die is een patroonwacht: vijf wegen kwamen erdoor, en een volgende publieke weg is niet uitgesloten. In het kindproces staat de cyclische gc uit; een script met veel kringverwijzingen gebruikt meer geheugen, binnen dezelfde grens. `PYTHON_DISABLE_REMOTE_DEBUG=1` in de omgeving van de server zou `sys.remote_exec` ook aan de kant van de server weigeren; de image en de manifests zetten die variabele nog niet. De geheugenlimiet van het kindproces (1 GiB) past in de pod-limieten (`manifests/<omgeving>/values.yaml`), zodat een zwaar script het kindproces stopt en niet de server.  
**Waarom geaccepteerd, ernst Laag:** met open data is de data zelf openbaar en vraagt misbruik eerst een omweg om de AST-controle (de audit achter #443 vond er geen; het onderzoek van de sandbox vond er vijf: importfuncties van pandas en numpy, `type`, `pd.read_pickle` en `operator.attrgetter`, die door de hele tool bij de geheimen van de server kwamen en nu dicht zijn in de AST-controle; cffi onder een naam van numpy, Tcl onder een naam van de stdlib, ontpickelen en de str-subklasse weigert ook de hook). Achter die controle vond het onderzoek wegen naar de geheimen, en elke ronde nieuwe; de bekende zijn dicht, maar de sandbox is geen grens: het geheugen van het kindproces is voor een script dat langs de AST-controle komt te lezen en te schrijven, en daarmee elke regel van de hook, en niets garandeert dat de laatste weg gevonden is. Dat geldt niet voor instellingsdata: zodra die meedoet, staat `RUN_ANALYSIS_ENABLED` uit of draait `run_analysis` in een aparte runner, de echte oplossing. De acceptatie wordt gevolgd in #443 (sterkere isolatie zodra onvertrouwde gebruikers toegang krijgen). Dashboard-refresh kon `run_analysis` sinds #505 niet meer aanroepen en is sinds #765 weg (S17).

---

### S12 — Dependency-kwetsbaarheden ✅ Gescand in CI (informatief)

**Was beschreven als:** een GitHub Actions-workflow met `pip-audit` en `npm audit` (beide met `|| true`). Die workflow verdween met de Azure-infrastructuur (`19f1af6`) en had geen opvolger in GitLab.  
**Nagegaan (#506):** de CI-component `surf-internal/sdp/components/base/security@0.10.10` neemt alleen GitLab's Secret-Detection- en SAST-templates op (semgrep, kubesec), geen dependency-scan. Die jobs draaien op branchpipelines, niet in MR-pipelines, en blokkeren niets.  
**Nu:** twee eigen jobs in `.gitlab-ci.yml`, op `main` en in elke MR:
- `audit:python` — `pip-audit` op de gelockte versies uit `uv.lock` (`uv export`), zonder installatie. Het workspace-lid `onderwijsbronnen` (`packages/`, #885, #910) staat niet in de PyPI-advisorydatabase en valt erbuiten (`--no-emit-workspace`); zijn afhankelijkheden worden wel gecontroleerd.
- `audit:npm` — `npm audit --audit-level=high` op `frontend/package-lock.json`.

Beide staan op `allow_failure: true`: een nieuwe CVE kleurt de job geel maar blokkeert geen MR die er niets mee te maken heeft. Renovate (`renovate.json`) stelt de update voor. Bij het invoeren (13-10-2026) vonden beide niets.

**Bewust genegeerd:** niets. `audit:python` draait zonder `--ignore-vuln`. Gecontroleerd op 04-12-2026 op commit
`64295a2c234c0c76de409af7f2dff04a16e59753`: `pip-audit` op de export van `uv.lock` meldt "No known vulnerabilities
found" (filelock 4.3.2). Negeert de job ooit weer een CVE, dan staat die hier met reden;
`tests/test_audit_negeerlijst.py` houdt de lijst in `.gitlab-ci.yml` en deze sectie gelijk.

Historie: van 27-10 tot 04-12-2026 negeerde de job dertien filelock-CVE's, elk met reden beoordeeld, tot een
litellm-release filelock 4 toeliet; sinds de lockfile-verversing van 09-11-2026 staat filelock op een versie zonder die
CVE's.

---

### S13 — CSP staat `'unsafe-inline'` toe ⚠️ Deels opgelost

**Locatie:** `server.py` — middleware `security_headers`  
**Probleem:** `script-src 'self' 'unsafe-inline'`.
- De CDN-hosts zijn weg (#486): Plotly voor de HTML van rapporten en dashboards komt van de eigen server (`frontend/src/plotlyBron.js`, als asset onder `/assets`), oude opgeslagen HTML met `cdn.plot.ly` wordt bij het tonen herschreven, en de download krijgt Plotly inline. `cdn.jsdelivr.net` werd door de app niet gebruikt. Sinds #660 noemt de HTML van rapporten en dashboards die host ook niet meer: ze laadt een eigen Plotly-build zonder maplibre (`frontend/src/plotlyRapportBouw.js`), en de volledige Plotly had in maplibre een verwijzing naar de maki-iconen op `cdn.jsdelivr.net` (voor `scattermap`). De chat houdt de volledige Plotly; de CSP van de app (`img-src 'self' data: blob:`) houdt zo'n icoon daar tegen. Een test (`tests/test_security_headers.py`) houdt `script-src` zonder derde partij.
- `connect-src` stond `wss:` en `ws:` toe, dus WebSocket-verbindingen naar elke host; een script dat toch draaide, kon zo gegevens uit de browser (zoals het token in localStorage, S9) naar buiten sturen. Nu alleen de eigen server (#506): `'self'` plus de `wss://`-origin uit `SERVER_URL` (`server.connect_src`). Die origin staat er expliciet bij omdat oudere Safari-versies `'self'` niet op `wss:` laten slaan; zonder `SERVER_URL` (lokaal) alleen `'self'`. De chat opent zijn WebSocket naar `location.host` (`frontend/src/auth.js`).
- `'unsafe-inline'` laat inline scripts toe, waardoor de CSP XSS maar ten dele afvangt.
- `worker-src 'self' blob:` (#632): maplibre, waarmee Plotly de kaart van `create_choropleth_map` tekent, start zijn web-worker vanaf een `blob:`-URL. Zonder `worker-src` viel dat terug op `script-src`, werd de worker geblokkeerd en bleef de kaart leeg. `blob:` staat alleen in `worker-src`, niet in `script-src`: een script dat al draait kan zo een worker uit een blob starten, maar geen blob als script laden. Dat is smaller dan wat `'unsafe-inline'` al toestaat. Een test houdt `worker-src` op precies `'self' blob:` en `script-src` zonder `blob:`.

**Vervolg:** `'unsafe-inline'` apart beoordelen (nonce of hash; het rapport-iframe is `sandbox="allow-scripts"` met een eigen policy, S22).

---

### S14 — Token blijft na uitloggen geldig ✅ Opgelost

**Locatie:** `core/auth.py` (`verify_token`, `revoke_token`), `routes/auth.py` (`POST /api/auth/logout`), tabel `revoked_tokens` (`persistence/db.py`)  
**Probleem:** het token is een ondertekende tekst met gebruikersnaam en verloopmoment. De backend kende geen intrekking: na uitloggen bleef een token geldig tot het verliep, en met OIDC was het via `POST /api/auth/refresh` zonder grens te verlengen (S10), ook een buitgemaakt token.  
**Fix (#479):**
- Uitloggen (`handleLogout` in `frontend/src/App.jsx` roept `POST /api/auth/logout` aan) zet `sha256(token)` tot de vervaltijd van het token op een denylist in de database. Die denylist is gedeeld door alle replica's. Verlopen rijen worden bij elke intrekking en bij het opstarten opgeruimd.
- REST-routes, de WebSocket-connect (`/api/chat`) en `POST /api/auth/refresh` weigeren een ingetrokken token.
- De database bewaart alleen de hash, nooit het token. De logs bevatten geen van beide.
- Een databasestoring bij de controle geeft 500, geen 401, zodat een storing niet als "sessie voorbij" geldt.
- Een open WebSocket volgt het intrekken en verlopen (#786, besluit A): vóór elke actie die een run start (`message`, `clarification_choice`, `clarification_form`, `generate_report`, `RUN_ACTIES` in `routes/chat.py`) toetst de server het token van de handshake opnieuw met `verify_token`, één DB-lookup in een thread, gedeeld door alle replica's. Geldt het niet meer, dan sluit hij met 4001 en start er geen run; de frontend beëindigt dan de sessie, of verbindt opnieuw als het token intussen ververst is (`useChat.js`). Na een geslaagde verversing zet de frontend de socket ook zelf stil over op het nieuwe token, zodra er geen run, rapport of reset loopt (`onTokenRefreshed` in `auth.js`, #1667): de eerste vraag na het verlopen van het oude token loopt dan niet meer op een 4001. Een databasestoring bij die controle geeft een `error`-event zonder run, en de verbinding blijft.
- "Verwijder al mijn gegevens" (`DELETE /api/mijn-gegevens`) trekt alle tokens van het account in, niet alleen het meegestuurde (#786). De server houdt geen lijst van uitgegeven tokens bij; daarom zet `revoke_all_tokens` in de tabel `revoked_users` een pseudoniem van de gebruikersnaam (`core/pseudoniem.py`) met het moment van intrekken. Een rij in de oude vorm (een kale SHA-256 van de gebruikersnaam) geldt tijdelijk nog: `verify_token` kijkt daar alleen naar als het pseudoniem niets vindt, tot die rijen verlopen zijn (`core/auth.py`, `_oude_gebruiker_hash`). Elk token met een sessiestart op of vóór dat moment geldt niet meer, ook een ververst token (verversen houdt de sessiestart); een login daarna wel. De rij blijft tot elk van die tokens toch verlopen is (`SESSION_MAX_HOURS`, minstens 24 uur voor tokens van vóór #479). `verify_token` leest beide tabellen in één query (plus één voor de oude vorm zolang het pseudoniem niets vindt).

**Restrisico:**
- Een al open WebSocket die geen run start (hartslag, `stop`, `reset`, `settings`, `history`) blijft na uitloggen of verlopen open tot de browser hem sluit; de controle draait pas bij de volgende run. Zo'n verbinding kost geen model en geen tools. Het intrekken zelf onderbreekt geen run die al loopt; pas de volgende run-actie sluit de verbinding en stopt hem dan.
- Een login in dezelfde seconde als "verwijder al mijn gegevens" geldt ook niet: de sessiestart telt in seconden. Opnieuw inloggen helpt. Op een gedeeld account logt het verwijderen iedereen uit.
- Uitloggen trekt alleen het meegestuurde token in. Andere tokens uit dezelfde sessie, zoals eerdere resultaten van `/api/auth/refresh`, blijven geldig en zijn te verversen tot `SESSION_MAX_HOURS` na inloggen. Wie zo'n token heeft buitgemaakt, houdt dus tot dat moment toegang.
- De frontend wacht niet op het antwoord van `POST /api/auth/logout`. Komt het verzoek niet aan, dan blijft het token geldig tot het verloopt.

Test: `tests/test_token_intrekking.py`.

---

### S15 — `history`-actie omzeilt de invoerlimiet ✅ Opgelost

**Locatie:** `routes/chat.py` (`_parse_history`), `core/config.py` (`HISTORY_MAX_CHARS`)  
**Probleem:** zie S7. De actie nam tot `MAX_HISTORY` (40) door de client aangeleverde beurten van willekeurige lengte aan; die gingen bij de volgende vraag naar het model. Een handgemaakte client kon zo de kostenaanval uitvoeren die S7 moest sluiten.  
**Fix (#500):** de hele aangeleverde historie is begrensd op `HISTORY_MAX_CHARS` tekens (standaard `MAX_HISTORY × MAX_MESSAGE_CHARS` = 160.000). Boven de cap vallen de oudste beurten af (het aantal kort sinds #789 in zoals het live gesprek, met behoud van de eerste vraag; de tekencap laat daarna de oudste vallen) en een enkele beurt groter dan de cap wordt afgekapt in plaats van geweigerd, zodat bestaande gesprekken blijven openen.

---

### S16 — Geen privacy-informatie bij opslag van gesprekken ⚠️ Deels opgelost

**Wat wordt opgeslagen:**
- Server-side, per gebruikersnaam (`persistence/db.py`): gesprekken (`conversations`), rapporten en dashboards (`workbooks`), feedback (`feedback`, `algemene_feedback`) en data-recepten (`data_recipes`).
- In de browser: gesprekken en het lopende gesprek in localStorage (`frontend/src/conversationStore.js`), en per gesprek een niet-verstuurde vraag (`openEDUdata_concepten`, `frontend/src/conceptOpslag.js`), die met `SESSION_DATA_KEYS` bij uitloggen en sessie-einde wordt gewist.
- Gesprek verwijderen wist `conversations` en `data_recipes`. Feedback per antwoord (👍/👎 met een kopie van vraag, antwoord en stappen, #248) bestaat sinds 09-11 niet meer (#983): de app bewaart geen oordeel per antwoord meer, en de tabel `answer_feedback` met de oude oordelen gaat bij de start van de app weg (`DROP TABLE IF EXISTS`). Daarmee is ook het loskoppelen bij het verwijderen van een gesprek (#476) vervallen.

**Probleem:** de app (`frontend/src`), `README.md` en `docs/` bevatten geen privacy-informatie: privacy, AVG of persoonsgegevens worden nergens genoemd. De gebruiker leest dus niet wat er wordt bewaard.  
**Na uitloggen:** `handleLogout` in `frontend/src/App.jsx` wist het token en via `clearLocalSessionData()` de gesprekken (incl. het lopende gesprek), de werkboeken en de dashboard-chat (berichten en figuren: `STORAGE_DC_MESSAGES`, `STORAGE_DC_FIGURES`) uit localStorage; de lijst staat in `SESSION_DATA_KEYS` (`frontend/src/constants.js`). Het effect in `frontend/src/pages/ChatPage.jsx` dat het lopende gesprek bewaart (`persistCurrentChat`), controleerde niet of de sessie intussen was beëindigd, en lopende fetches konden ook nog terugschrijven; zo konden gegevens van de vorige gebruiker na het wissen terugkomen. Sinds #507 (!409) controleren die opslag en de fetches met `sessionEndedSince` (`frontend/src/auth.js`) of de sessie sinds het openen is beëindigd, en schrijven ze dan niets terug.  
**Stand (14-10-2026, #477):** de app heeft een pagina `/privacy` (`frontend/src/pages/PrivacyPage.jsx`), ook zonder sessie bereikbaar, met links op de loginpagina, in de voettekst van de startpagina, onder het invoerveld en in de instellingen; dezelfde tekst staat in `docs/privacy.md`. Zij beschrijft wat naar de AI-dienst gaat, wat server en browser bewaren, het log en wat de gebruiker zelf kan doen. Nog open, en zo benoemd op de pagina: verwerkersovereenkomst en regio van de AI-aanbieder, bewaartermijn (#485) en DPIA. De verwerkingsverantwoordelijke is besloten (19-10-2026, #553): de deelnemende instelling, en daar gaat ook een privacyvraag heen. Sinds #645 exporteert de gebruiker in de instellingen al zijn gegevens ("Exporteer al mijn gegevens", `GET /api/mijn-gegevens/export`, `persistence/export.py`): één JSON-bestand met de rijen van het eigen account uit `conversations`, `workbooks`, `feedback`, `algemene_feedback` en `data_recipes` (sinds ADR-009 ook `beurtbewijs`), het tokengebruik per dag (#1074) en het bewaarde SRAM-profiel uit `oidc_gebruikers` (`oidc_gebruiker`, zonder het pseudoniem, #1209), zonder `revoked_tokens`; met `Cache-Control: no-store`, en het log bevat alleen aantallen. Sinds #646 verwijdert de gebruiker er ook alles in één keer ("Verwijder al mijn gegevens", `DELETE /api/mijn-gegevens`, `persistence/verwijderen.py`): alleen met de body `{"bevestig": "verwijder"}` (anders 422), in één transactie alle rijen van het eigen account uit dezelfde tabellen, ook het SRAM-profiel in `oidc_gebruikers` (#1209: faalt de transactie, dan blijft ook dat staan en blijven de tokens geldig); daarna vergeet het geheugen de gebruiker (wachtende datarecepten en bewijsrijen), worden alle tokens van het account ingetrokken, ook op andere apparaten (#786, S14), en wist de browser zijn kopie en het profiel. Zonder login is iedereen `gast`: dan antwoordt het eindpunt 404 en ontbreekt de knop. Antwoord en log noemen alleen aantallen (#475). Wat blijft: serverlogs (zonder gesprekstekst) en back-ups van de beheerder, een pseudoniem van de accountnaam in `revoked_users` tot de laatste sessie van vóór het verwijderen verloopt, en browserkopieën op andere apparaten tot daar wordt uitgelogd; een opslag van een ander apparaat zet na het verwijderen geen rij meer terug, want ook dat token geldt niet meer (#786). Op een gedeeld account wist het ook het werk van de anderen. Sinds #485 schoont een CronJob elke nacht op wat over zijn bewaartermijn is (`persistence/opschonen.py`, aan op test en playground): gesprekken met hun datarecepten en alle feedback 90 dagen na de laatste activiteit, rapporten en dashboards 365 dagen nadat ze voor het laatst zijn opgeslagen of geopend; in één transactie, en niets bij een ongeldige termijn of een termijn onder de 7 dagen.  
**Vervolg:** #553 (open punten); de bewaartermijn van logs en back-ups van SDP.

---

### S17 — Dashboard-refresh voert tool-aanroepen van de client uit ✅ Opgelost

**Sinds #765:** het pad bestaat niet meer. `POST /api/dashboard/refresh`, de WebSocket-actie `refresh_dashboard` en `agent/replay.py` zijn weg met de dashboardbouwer; geen eindpunt voert nog een recept van de client uit. Hieronder de oorspronkelijke bevinding.  
**Locatie (was):** `routes/chat.py` (`POST /api/dashboard/refresh` en de WebSocket-actie `refresh_dashboard`), `agent/replay.py` (`replay_data_calls()`)  
**Probleem:** de client stuurt het recept van het dashboard mee: toolnamen en argumenten. `replay_data_calls()` gaf elke naam en elk argument direct aan `tools.dispatch()`. Een client die de API mag gebruiken, kon zo elke tool aanroepen, ook `run_analysis` met eigen code, zonder dat het model eraan te pas komt.  
**Fix (#505):** `replay_data_calls()` herhaalt alleen tools uit `REPLAYABLE_TOOLS` — de drie load-tools (`get_duo_data`, `get_cbs_data`, `get_rio_data`) waaruit de server zelf recepten bouwt (`_build_recipe`). Elke andere toolnaam wordt geweigerd en gelogd; `run_analysis` is via refresh niet aan te roepen. De scopecontrole (#355) zit in de tools zelf en geldt daarmee ook voor dit pad.

---

### S18 — `/info` gaf zonder inloggen databasetype en omgeving prijs ✅ Opgelost

**Locatie:** `server.py` (`GET /info`)  
**Probleem:** het eindpunt is zonder token bereikbaar en gaf naast de naam en of OIDC aan staat ook het databasetype (`PostgreSQL`/`SQLite`) en een omgevingslabel terug. Geen secret, maar details die een aanvaller helpen. De frontend gebruikt het eindpunt niet.  
**Fix (#518):** `/info` geeft alleen nog de naam en of OIDC aan staat. `/version` blijft bewust commit en catalogusrevisies publiceren (transparantie en controle van de deployment).

---

### S19 — `LOG_LEVEL=DEBUG` zet gesprekstekst in het log ℹ️ Gedocumenteerd

**Locatie:** `agent/run.py` (DEBUG-logregels), `server.py` (opstartcontrole), `docs/configuratie/index.md`  
**Situatie:** sinds #475 staan vraag en antwoord op INFO alleen als lengte en hash; de letterlijke tekst staat op DEBUG. Wie `LOG_LEVEL=DEBUG` zet, krijgt gesprekstekst — en dus eventuele persoonsgegevens — in de logaggregatie, met de bewaartermijn daarvan.  
**Maatregel (#516):** de server logt bij het opstarten een WARNING als het niveau DEBUG is, en de configuratiedocumentatie waarschuwt het niveau niet te gebruiken op test of productie met echte gebruikers. Vervolg van de logging-restpunten in #502.

---

### S20 — `/version` zonder inloggen geeft versie en commit prijs ℹ️ Geaccepteerd

**Locatie:** `server.py` (`GET /version`, ook als `GET /api/version`)  
**Situatie:** het eindpunt is zonder token bereikbaar. Het geeft de release, de commit waaruit het image is gebouwd, de meegebouwde versie en commit van de catalogus-packages (met de CBS-catalogusrevisie) en de dataversie van de arbeidsmarktbronnen (CBS-vacatures, ROA, UWV als archief). Geen persoonsgegevens en geen secrets.  
**Besluit (#552):** open laten. Na elke deploy en promotie wordt met `curl …/version` gecontroleerd welke release en commit draaien (`CLAUDE.md`, `Agents.md`, `docs/promoten.md`), met een kale `curl` zonder token. Achter een token zetten vraagt dat al die controles er een meesturen.  
**Restrisico:** fingerprinting: met de exacte versie en commit kan een aanvaller gericht zoeken naar bekende kwetsbaarheden in die versie. Beperkt doordat `/info` niets meer over database of omgeving zegt (S18) en de dependency-scan in CI nieuwe CVE's meldt (S12). Opnieuw bekijken als de app buiten de demofase breder bereikbaar wordt.

---

### S21 — SRAM-e-mailadres als sleutel; `CHAT_USERS`-wachtwoorden in platte tekst ℹ️ Bekend, bewust uitgesteld

**Aangetroffen in:** privacy-review, bevindingen M4 en L4 (testronde 9 okt 2026; uit code-review, niet live gereproduceerd)  
**Locatie:** `routes/auth.py` (`oidc_callback`, `_store_oidc_user`), `core/auth.py` (`parse_users`, `check_credentials`), `persistence/db.py`  
**Situatie:**
- **E-mailadres als sleutel:** na inloggen met SURF SRAM is de gebruikersnaam `userinfo.get("email") or userinfo.get("sub")` (`oidc_callback`): het e-mailadres, en alleen zonder e-mail het pseudonieme `sub`. Die gebruikersnaam is de sleutel van `conversations`, `workbooks`, `feedback`, `algemene_feedback` en `data_recipes` (`persistence/db.py`). Ook de auteur van een rapport komt uit het account: de chatpagina stuurt de naam uit SRAM mee, of zonder naam die gebruikersnaam; zonder auteur valt `routes/chat.py` terug op de gebruikersnaam, en `frontend/src/reportHtml.js` zet de auteur in het rapport. Elke rij en elk rapport van een SRAM-gebruiker is zo direct identificerend. `/privacy` en `docs/privacy.md` ("Wat de server bewaart") noemen het e-mailadres als accountnaam (S16).
- **Wachtwoorden in platte tekst:** `CHAT_USERS` (`gebruiker:wachtwoord,…`) staat ongehasht in de omgeving. `parse_users` leest de waarde in, `check_credentials` vergelijkt met `hmac.compare_digest` (timing-safe), en login is beperkt tot 5 pogingen per minuut per gebruikersnaam + adres (S5). `manifests/{test,playground,production}/values.yaml` laden `CHAT_USERS` uit de secret; test en playground zetten daarnaast `OIDC_PROVIDER=SRAM`, productie niet.
- **Al opgelost: de SRAM-gebruikerscache.** De SRAM-gebruikersinfo in `routes/auth.py` (naam, e-mail, organisatie en instelling per gebruiker) is begrensd (#487, `ac07d2e`): een rij vervalt na `SESSION_MAX` (`SESSION_MAX_HOURS`, standaard 24 uur), en boven `_OIDC_CACHE_MAX` (1000) gebruikers gaat de langst niet gebruikte eruit. Sinds #984 staat ze in de database (`oidc_gebruikers`, onder een pseudoniem van de accountnaam) in plaats van in het geheugen van het proces; uitloggen, "verwijder al mijn gegevens" (in de transactie daarvan, #1209) en de opschoning halen een rij weg, en de export van "mijn gegevens" toont haar (#1209). Test: `tests/test_oidc_cache.py`, `tests/test_mijn_gegevens_export.py`, `tests/test_mijn_gegevens_verwijderen.py`.

**Besluit (#487, 19-10-2026):** in de demofase wordt niets gebouwd. De sleutel en de wachtwoorden blijven zoals ze zijn; beide zijn bekend en bewust uitgesteld.  
**Restrisico:** wie de database kan lezen, ziet bij elke rij van een SRAM-gebruiker het e-mailadres, en een rapport noemt de naam of het e-mailadres als auteur. Wie de omgevingsvariabelen van de pod of de ontsleutelde secret kan lezen, kent de wachtwoorden van alle `CHAT_USERS`-accounts.  
**Voorwaarde voor productie:**
- De sleutel wordt het pseudonieme `sub`, met het e-mailadres alleen als weergavenaam, en een migratie van de bestaande rijen in de tabellen hierboven.
- Productie alleen via SRAM of met gehashte wachtwoorden; niet met `CHAT_USERS` in platte tekst, zoals `manifests/production/values.yaml` nu.

---

### S22 — Opgeslagen rapport-HTML ⚠️ Deels opgelost

**Aangetroffen in:** robuustheidsronde 19-10-2026 (M-1, live bevestigd op build `60e0526`)  
**Locatie:** `routes/persistence.py` (`PUT /api/workbooks/{id}`), `frontend/src/components/WorkbookViewer.jsx`, `frontend/src/components/WorkbookDownload.jsx`, `frontend/src/rapportSandbox.js`  
**Was:** de server bewaart `html_content` byte voor byte, dus ook `<script>` en `onerror`. De viewer toonde het rapport met `sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals"`: een opgeslagen rapport kon `alert`, `confirm` en een geloofwaardige `prompt("Log opnieuw in…")` tonen en een tab naar elke host openen. "Download als HTML" leverde hetzelfde bestand zonder sandbox. Het frame had wel een opaque origin: het bereikte het token, de app en haar opslag niet. Op het gedeelde demo-account opent elke tester rapporten van anderen (#488).  
**Nu (#634):**
- Het viewerframe heeft alleen `allow-scripts`: geen dialogen, geen pop-ups. Een link in het rapport gaat als bericht naar de app, die alleen een `http(s)`-adres opent, met `noopener,noreferrer`, en alleen direct na een klik van de gebruiker (`navigator.userActivation`).
- "Opslaan als PDF" (#622) heeft `allow-modals` nodig voor `print()`. Dat krijgt alleen een eigen, onzichtbaar printframe dat de knop maakt, zonder `allow-popups`, en daarin bestaan `alert`, `confirm` en `prompt` niet (niet te overschrijven; een kindframe om ze terug te halen houdt `frame-src 'none'` tegen). Het printbericht telt alleen als het van de app komt (`event.source === parent`).
- Een `Content-Security-Policy`-meta vooraan in het frame én in de download: scripts alleen inline en (in het frame) van de eigen server, geen `connect-src`, `form-action`, `frame-src` of `base-uri`, beelden en fonts alleen als `data:`. Een gedownload rapport dat van schijf draait, kan zo niets versturen.
- De voorbeeldtegels hadden al `sandbox=""` (#427).

Tests: `frontend/src/__tests__/rapportSandbox.test.js`, `rapportPdf.test.js`, `workbookViewerFallback.test.js`, `workbookDownload.test.js`; live gemeten in de MR van #634.  
**Restpunt (bewust):** de server controleert of bouwt `html_content` niet. Rapport-HTML wordt in de browser gemaakt (`buildReportHtml`), en de spec waaruit het komt wordt niet bewaard, dus de server kan een rapport niet opnieuw opbouwen; een HTML-filter op de server zou de grafiekscripts van elk echt rapport ook moeten toelaten. Een opgeslagen rapport kan dus nog willekeurige scripts draaien, binnen de grenzen hierboven.  
**Voorwaarde voor productie:** een eigen account per gebruiker (niet het gedeelde demo-account van #488), zodat een kwaadaardig rapport alleen zijn eigen maker raakt; of de server bewaart de spec en bouwt de HTML zelf.

---

### S23 — Openbare oppervlakte ⚠️ Deels opgelost

**Aangetroffen in:** robuustheidsronde 19-10-2026 (#636)  
**Locatie:** `server.py` (`FastAPI(...)`, `security_headers`), `routes/instellingen.py` (`GET /api/dashboard/*`), `frontend/src/api.js` (`fetchDashboardData`), `frontend/src/components/dashboards/shared/hooks.js`  
**Was:**
- `/api/docs` (Swagger UI), `/redoc` en `/api/openapi.json` waren zonder token bereikbaar: het schema somt elke route op, en Swagger UI en ReDoc laden hun scripts van `cdn.jsdelivr.net`.
- `GET /api/dashboard/{instroom,regio,nationaal,rendement,arbeidsmarktmatch}` laadden en rekenden DUO-, UWV- en ROA-data voor iedereen, ook met login aan en ook met `ENABLE_DASHBOARDS=false`. De frontend haalde ze op zonder token.
- Geen `Permissions-Policy`-header.

**Nu (#636):**
- De API-documentatie bestaat alleen waar ontwikkeld wordt: `Config.api_docs()` is waar voor `APP_ENV` `local`, `development` en `test` (#676; eerst hing het aan `POSTGRES_URI` én een `SESSION_SECRET` die geen omgeving zette). Op playground, productie en de OTC-omgevingen geeft `/api/openapi.json` 404.
- Swagger UI (`/api/docs`) en ReDoc (`/redoc`) bestaan in geen enkele omgeving meer, ook niet lokaal: hun pagina's laadden scripts van `cdn.jsdelivr.net`, die de CSP blokkeert, en bleven leeg (#1161). Lokaal, op development en op test is alleen het OpenAPI-schema er. `/api/docs` geeft 404; `/redoc` bestaat niet en is gereserveerd: met de gebouwde frontend geeft het een JSON-404, niet `index.html` van de SPA (#1277). Er wordt geen documentatiepagina en geen Swagger- of ReDoc-script geserveerd; de CSP bleef ongewijzigd.
- De dashboard-eindpunten (`DASHBOARD_EINDPUNTEN` in `routes/instellingen.py`; `/instroom` is weg sinds #930) vragen met login aan een geldig token (anders 401), en geven met `ENABLE_DASHBOARDS=false` een 403 (`{"error": "Dashboards zijn niet beschikbaar"}`), zonder data te laden. Zonder login (lokaal) werken ze zoals voorheen voor `gast`. De frontend stuurt het token mee en beëindigt de sessie bij een 401, zoals bij de andere API-aanroepen. Het oude pad `/api/dashboard/instroom` geeft 410 en elk ander pad onder `/api/dashboard/` of `/api/dashboards` 404, beide met de bestaande eindpunten in `error`; ze laden niets en vragen geen token (#954).
- `Permissions-Policy` op elk antwoord, zie S3.
- Al gedekt, geen wijziging: het printbericht van een rapport telt alleen als het van de app komt (`event.source === parent`, `PRINT_JS` in `frontend/src/reportHtml.js`; #634, zie S22).

Tests: `tests/test_openbare_oppervlakte.py`, `tests/test_security_headers.py`, `frontend/src/__tests__/dashboardFetch.test.js`.  
**Restpunt (docs), opgelost in #676:** elke omgeving in `manifests/` zet `APP_ENV` op haar eigen naam; `tests/test_app_env.py` bewaakt dat, en een onbekende waarde laat de app niet starten.  
**Bewust open:** `/api/instellingen`, `/api/catalog/counts` en `/api/feedback/questions` blijven zonder token bereikbaar. De app en de loginpagina vragen `/api/instellingen` op vóór het inloggen; over de andere twee wordt later besloten (#636).

---

### S24 — Grootte van verzoeken, Origin van de WebSocket, cache ⚠️ Deels opgelost

**Aangetroffen in:** productie-readiness audit 22-10-2026 (#682)  
**Probleem:** `PUT /api/conversations/{id}` en `PUT /api/workbooks/{id}` namen elk JSON-lichaam aan (`body: dict`, geen schema, geen grootte) en uvicorn liet WebSocket-berichten tot 16 MiB toe: één ingelogde gebruiker kon het geheugen van de pod en de database vullen. CORS geldt niet voor een WebSocket, en de server controleerde de `Origin` niet; zonder login (lokaal, demo) kon zo elke site die de gebruiker open had een chatverbinding openen. API-antwoorden met gesprekken en werkboeken hadden geen `Cache-Control`.  
**Fix:**
- `core/verzoeklimiet.py`: elk HTTP-verzoek boven `MAX_REQUEST_BYTES` (4 MiB, `core/config.py`) krijgt 413, op zijn `Content-Length` of, zonder lengte, zodra er meer binnenkomt. uvicorn start met `--ws-max-size 4194304` (`Dockerfile`), dus een WebSocket-bericht heeft dezelfde grens. De hartslag staat er ook expliciet: `--ws-ping-interval 20 --ws-ping-timeout 20` (#1281); een verbinding zonder antwoord op de protocol-ping gaat na hoogstens 40 s dicht. Gemeten op 23-10: het grootste gesprek 163 kB, het grootste werkboek 85 kB.
- `core/herkomst.py`: de chat-WebSocket neemt alleen een verbinding aan zonder `Origin` (geen browser), van de eigen origin (die van `Host`), van een origin uit `CORS_ORIGINS`, of met `APP_ENV=local` van een devserver op `localhost`; anders close-code 4003, vóór het token. `null` (een frame met opake origin, zoals het rapportframe) valt erbuiten.
- `core/herkomst.py`, alleen met `APP_ENV=local` (geen login, elke bezoeker is `gast`): elk HTTP-verzoek en elke WebSocket-upgrade met een `Host` buiten `localhost`, een IP-adres (IPv4 of IPv6, zoals `[::1]`) en de hosts van `SERVER_URL` en `CORS_ORIGINS` krijgt HTTP 400, met elke poort, voordat er code van de app draait; ook een verzoek zonder `Host`. Reden: DNS-rebinding. Een pagina die haar naam naar `127.0.0.1` laat wijzen, stuurt die naam als `Host`; de browser ziet de lokale app dan als dezelfde origin, en de `Origin`-controle hierboven vertrouwt die `Host`. Zo kon zo'n pagina de lokale app lezen en de API-sleutel van de ontwikkelaar gebruiken, ook via `/mcp`. Andere omgevingen hebben een login en controleren de `Host` niet.
- `Cache-Control: no-store` op `/api/` en `base-uri 'self'`, `form-action 'self'` in de CSP (S3).

Tests: `tests/test_verzoeklimiet.py`, `tests/test_websocket_herkomst.py`, `tests/test_host_controle.py`, `tests/test_security_headers.py`.  
- `core/opslagquotum.py`: per gebruiker een maximum aantal gesprekken (1000) en werkboeken (500) en een samen bewaarde grootte (100 MB), getoetst in `PUT /api/conversations/{id}` en `PUT /api/workbooks/{id}`; daarboven HTTP 507 en er wordt niets bewaard (#682). Tests: `tests/test_opslagquotum.py`.

**Open (voorwaarde voor productie, #682):** aan de rand een Traefik-`rateLimit` voor ongeauthenticeerde paden en `buffering.maxRequestBodyBytes`, zodat een te groot verzoek de pod niet eens bereikt.

---

### S25 — Modelkeuze uit de chat ✅ Opgelost

**Aangetroffen in:** codebase-audit 29-10-2026 (#755)  
**Probleem:** de model-picker in de frontend toont alleen het aanbod van de gebruiker (`USER_MODELS` of anders `AVAILABLE_MODELS`), maar de server controleerde de gekozen modelnaam niet. Een eigen WebSocket-client kon in een `settings`-frame elke naam meesturen; die ging via `chat_settings` naar `litellm.acompletion`, met de sleutels van de app. Zo kon een ingelogde gebruiker of gast een duurder model laten aanroepen dan was bedoeld.  
**Fix:**
- `core.config.toegestaan_model(username, gevraagd)` geeft het gevraagde model alleen terug als het in `get_available_models_for_user(username)` staat; anders, bij een lege of niet-tekstwaarde en zonder aanbod, `MODEL`.
- `routes/chat.py` leest de modelkeuze op één plek (`_model(session)`) voor bericht, verduidelijking, dashboard, rapport en dashboard-refresh. Een geweigerde naam valt stil terug op `MODEL`; het log (WARNING) noemt alleen een kenmerk, niet de naam (#580).

Tests: `tests/test_modelkeuze.py`.  
**Open:** geen.

---

### S26 — Start zonder login buiten lokaal ✅ Opgelost

**Aangetroffen in:** product-, ontwerp- en samenhangaudit 29-10-2026 (#787)  
**Probleem:** `AUTH_ENABLED = bool(USERS) or OIDC_ENABLED` (`core/auth.py`), en `Config.validate` eiste geen login. Was `CHAT_USERS` in het secret leeg (bijvoorbeeld na een rotatie) en ontbrak `OIDC_PROVIDER`, dan startte de pod, was `/health` groen en heette elke bezoeker `gast`. Alle gesprekken en rapporten stonden dan onder die ene naam, zichtbaar voor iedereen via `/api/conversations`. Een ontbrekende sleutel in het secret was al veilig (de `secretKeyRef` is niet `optional`, dus de pod start niet); het gat was een lege of misvormde waarde.  
**Fix:**
- `Config.validate` (`_login_ontbreekt`) faalt buiten `APP_ENV=local` als `core.auth.AUTH_ENABLED` onwaar is, met een melding die geen waarden noemt.
- `ALLOW_ANONYMOUS=true` staat een bewust openbare demo toe en geeft bij het opstarten een WARNING.
- Lokaal blijft de login optioneel.

Tests: `tests/test_login_verplicht.py` (de combinaties lokaal/niet-lokaal × login aan/uit, de uitzondering, en een bewaking dat elk manifest een login zet).  
**Open:** geen. Controleer vóór een uitrol van development of production dat hun secret een gevulde `CHAT_USERS` heeft (#674).

### S27 — `/mcp`: MCP over HTTP ✅ Afgedekt bij de bouw

**Aangetroffen in:** de bouw van `/mcp` (#706, #939, #940), voor SURF AI Chat (#704)  
**Probleem:** een eindpunt dat een externe dienst zonder gebruikerslogin aanroept, in dezelfde pod als de chat. Open zou
elke instelling er onbegrensd bij kunnen en kon één consument de chat voor iedereen traag maken.  
**Maatregelen** (`routes/mcp_http.py`):
- Fail-closed: zonder `MCP_API_KEYS` bestaat `/mcp` niet (404). Met sleutels vraagt elk verzoek `Authorization: Bearer`,
  constant-time vergeleken tegen alle sleutels; de sleutel staat nooit in een log of foutmelding, het log noemt een
  sleutel-ID.
- Limieten los van de chat: rate limit per sleutel en per IP (429 met `Retry-After`; per IP telt ook een foute
  sleutel), een bovengrens op gelijktijdige verzoeken (503), een tijdslimiet per toolaanroep en een begrensd resultaat.
  Toolaanroepen draaien in eigen threads, zodat een hangende aanroep de threads van de rest van de app niet opmaakt.
- Alleen POST, stateless: geen GET-stroom die open blijft, geen sessies in het geheugen.
- Alleen de catalogustools en twee sessieloze datatools (#708): openbare metadata en open DUO-aantallen, geen
  modelaanroep, geen `run_analysis`, geen `data_key` naar buiten. Een datatool laadt open brondata in de gedeelde,
  begrensde cache van de app (`STORE_MAX_MB`), dezelfde als de chat; een vergelijking is begrensd op acht instellingen,
  geweigerd vóór het laden. Toolargumenten alleen als kenmerk in het log.

Tests: `tests/test_mcp_http.py`, `tests/test_mcp_datatools.py`.  
**Open:** de per-IP-grens ziet achter de ingress het adres van de ingress zolang `FORWARDED_ALLOW_IPS` niet gezet is
(zie S5) en werkt dan als totaalgrens voor `/mcp`. De definitieve waarden van de limieten volgen uit de
belastingsmeting (#942).

### S28 — SRAM-login zonder PKCE en nonce, `id_token` niet gecontroleerd ✅ Opgelost

**Aangetroffen in:** audit F-05 (#1024)  
**Locatie:** `auth/oidc.py`, `routes/auth.py` (`oidc_login`, `oidc_callback`)  
**Probleem:** de SRAM-login was een authorization-code-flow met alleen een `state`. Zonder PKCE kon een onderschepte
code bij de provider worden ingewisseld, en zonder nonce was een teruggespeeld antwoord niet aan deze login te koppelen.
De callback gebruikte `userinfo` zonder het `id_token` te controleren. OAuth 2.0 Security BCP (RFC 9700) raadt PKCE en
de controle van het `id_token` aan.  
**Fix:**
- `oidc_login` maakt per login drie willekeurige waarden (`secrets.token_urlsafe`): state, nonce en een code verifier
  van 86 tekens. De URL naar SRAM bevat `code_challenge` (S256, BASE64URL(SHA256(verifier))), `code_challenge_method=S256`
  en `nonce`. De drie waarden staan elk in een eigen cookie (`oidc_state`, `oidc_nonce`, `oidc_verifier`): `HttpOnly`,
  `Secure`, `SameSite=Lax`, 600 seconden. De callback wist ze alle drie, bij succes en bij elke fout.
- De callback stuurt de verifier mee naar het token-eindpunt en controleert het `id_token` (`joserfc`): handtekening
  tegen de JWKS uit de discovery, alleen asymmetrische algoritmen (RS/PS/ES, nooit `none` of HMAC met het
  clientgeheim), `iss` gelijk aan de `issuer` van de discovery, `aud` bevat `OIDC_CLIENT_ID`, `exp` niet verstreken
  (60 seconden speling), `sub` aanwezig, `nonce` gelijk aan de cookie (constant-time) en `azp`, als die er is, gelijk
  aan de client. De JWKS wordt bewaard zoals de discovery (een uur) en bij een onbekende `kid` één keer opnieuw
  opgehaald (sleutelrotatie).
- `sub` uit het `id_token` is de identiteit: noemt `userinfo` een ander `sub`, dan volgt geen login (OIDC Core 5.3.2).
  Naam, e-mail en entitlements komen nog uit `userinfo`; de gebruikersnaam blijft `email`, anders `sub` (S21).
- Ontbreekt een cookie, het `id_token` of klopt een controle niet, dan antwoordt de callback 400 zonder sessietoken,
  zonder rij in de SRAM-cache en zonder `#token=`-redirect. Een fout van de provider zelf (verkeerde code of
  verifier) houdt de redirect naar `/?oidc_error=1`. Een discovery zonder `issuer` of `jwks_uri` start geen login.
- Het log noemt bij een afwijzing alleen een eigen reden (foutcode en claimnaam), nooit een token, claimwaarde of
  sleutel.

Tests: `tests/test_oidc_flow.py` (URL en cookies, verifier naar de provider, elk afwijzingsgeval, `sub` van
`userinfo`, providerfout, discovery zonder `issuer` of `jwks_uri`, JWKS-cache en sleutelrotatie),
`tests/test_log_hardening.py`.  
**Niet gecontroleerd:** de discovery van de SRAM-proxy is bij de bouw niet opgevraagd. Of die `S256` in
`code_challenge_methods_supported` noemt en met welk algoritme het `id_token` ondertekend is, is dus niet bekeken. De
app stuurt S256 altijd mee en geeft één keer een WARNING als de discovery andere methoden noemt zonder S256.  
**Restrisico:**
- Geeft de SRAM-proxy geen `id_token` of ondertekent hij met een algoritme buiten RS/PS/ES, dan kan niemand meer via
  SRAM inloggen op test en playground. Daarom eerst een handmatige SRAM-login op test, vóór de promotie naar
  playground.
- Blokkeert de browser de cookies of start de gebruiker in een tweede tabblad opnieuw een login, dan geeft de callback
  400 en begint de gebruiker opnieuw.
- De gebruikersnaam blijft het e-mailadres; de overstap naar `sub` als sleutel staat in S21 (#487).

---

## Aanbevelingen voor volgende stap

1. **S5** — het ingress-subnet vaststellen en `FORWARDED_ALLOW_IPS` zetten, zodat de login-limiter het echte client-adres ziet (restrisico #504; het logfilter houdt dat adres uit de WebSocket-regels van uvicorn); de berichtlimiet voor de chat (#444) is gedaan
2. **S13** — `'unsafe-inline'` vervangen door nonces of hashes; CDN-hosts (#486) en `connect-src` (#506) zijn gedaan
3. **S16** — de open punten van #553 (verwerkersovereenkomst en regio van de AI-aanbieder, DPIA); privacy-informatie in app en docs (#477) en geen browseropslag na uitloggen (#507) zijn gedaan
4. **S12** — de gele `audit:*`-jobs volgen; een dependency-scan in CI (#506), `nh3` opruimen (S1) en de CORS-validatie (S8) zijn gedaan
5. **S21** — vóór productie: sleutel naar `sub` met e-mail alleen als weergavenaam en een migratie van de bestaande rijen; productie alleen via SRAM of gehashte wachtwoorden (#487). In de demofase bewust niet gebouwd; de SRAM-cache is al begrensd
6. **S22** — vóór productie: eigen account per gebruiker, of de server bewaart de rapportspec en bouwt de HTML zelf (#634)
7. **S23** — besluiten of `/api/instellingen`, `/api/catalog/counts` en `/api/feedback/questions` open blijven (#636)
8. **S24** — `rateLimit` en `maxRequestBodyBytes` in Traefik (#682); het opslagquotum per gebruiker is er
9. **S28** — vóór de promotie naar playground een SRAM-login op test, en vastleggen wat de discovery van de SRAM-proxy over PKCE en het ondertekeningsalgoritme zegt (#1024)
10. **Grondiger pentest** (aanbeveling Alan Berg punt 6) — met focus op: WebSocket aanvalsoppervlak, prompt-injection via datapayloads, uitgebreidere ZAP-scan van geauthenticeerde sessie
