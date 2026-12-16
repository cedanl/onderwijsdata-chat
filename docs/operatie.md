---
icon: lucide/activity
---

# Operatie

Hoe de app op SDP draait en wat je doet bij een storing. Dit is de bron voor de werkelijke deploy; de releasestappen
staan in [Promoten naar playground](promoten.md), de tenant-aanvraag en de secrets in [Uitrol naar SDP](deployment.md).
De stand per release staat in `CHANGELOG.md`.

## Ladder

| Omgeving | Wat er draait | Hoe het beweegt |
|---|---|---|
| **test** | de laatste groene `main` | Flux volgt de open chartrange `>=0.0.1-0.0`; elke merge naar `main` rolt uit, `kubernetes:verify-up` controleert het |
| **playground** | een gepinde release (`manifests/playground/helmrelease.yaml`) | alleen via een MR `chore/promote-playground` (`docs/promoten.md`); de CI-poort `env:promotion-ladder` bewaakt de pin |
| **development** | de laatste `main`-build, zoals test | Flux volgt dezelfde open range `>=0.0.1-0.0`; geen sport van de ladder: geen bereikbare URL, niemand promoveert ernaartoe |
| **production** | — | **niet uitrolbaar**: geen secret, open chartrange, geen tenant en geen CI-pad |

Flux volgt **chartversies** in Harbor, geen image-tags. Een tag `X.Y.Z` (zonder `v`) publiceert alleen de chart en de
GitHub-spiegel; hij deployt niets.

## Per omgeving

Waarden uit `manifests/<omgeving>/values.yaml`, met de chart (`charts/onderwijsdata-chat/values.yaml`) als standaard.

| | test | playground | development | production |
|---|---|---|---|---|
| Replica's | 1 | 1 | 1 | 1 |
| Autoscaling (HPA) | uit | uit | uit | uit |
| Strategie | `Recreate` | `Recreate` | RollingUpdate | RollingUpdate |
| CPU limit / request | 900m / 500m | 900m / 500m | 500m / 200m | 2000m / 1000m |
| Geheugen limit / request | 3Gi / 512Mi | 3Gi / 512Mi | 1Gi / 256Mi | 4Gi / 1Gi |
| Ingress | `traefik-external` | `traefik-external` | `traefik-external` | `traefik-external` |
| Toegang | allowlist `0.0.0.0/0` (publiek) | publiek, geen middleware | allowlist `0.0.0.0/0` | allowlist `0.0.0.0/0` |
| Opschonen (CronJob) | aan | aan | uit | uit |
| `APP_ENV` | `test` | `playground` | `development` | `production` |

**Eén pod, bewust** (ADR-011). De datastore (`tools/store.py`) leeft in het procesgeheugen; een
tweede pod kent die niet. De gelijktijdigheidstellers (verbindingen, runs, sandbox) tellen bewust per pod (zie Pod). De
tijdslimieten en de SRAM-gebruikersinfo staan in Postgres. De chart heeft daarom geen HPA en geen PDB, en `tests/test_manifests.py`
bewaakt per omgeving één replica. Wat dat betekent:

- **Elke uitrol of herstart is een onderbreking.** Bij `Recreate` (test, playground) is de app weg tot de nieuwe pod
  gestart is en de startupProbe haalt; op test duurde dat op 29-10 8 minuten (harde 503). Bij RollingUpdate
  (productie, als het quotum een tweede pod toelaat) blijft de app bereikbaar, maar open chats verliezen hun lopende
  antwoord en verbinden opnieuw.
- **De tellers van de gelijktijdigheid tellen per proces** (open verbindingen, lopende runs, sandboxplaatsen). Na een
  herstart beginnen ze op nul. De tijdslimieten (login, berichten, feedback, `/mcp`) staan in Postgres
  (`rate_limit_hits`) en overleven een herstart; is de database even weg, dan tellen ze tijdelijk per pod.
- **Een node-drain of OOM is een storing voor iedereen**, tot Kubernetes de pod elders opnieuw heeft gestart.

Opschalen naar twee pods is vervolgwerk.

**Quotum.** Test en playground hebben `limits.cpu 1`, `requests.cpu 1`, `requests.memory 1Gi`, `limits.memory 4Gi` en
`limits.ephemeral-storage 5Gi`. Daarom `Recreate` (een tweede pod tijdens een rolling update past niet) en 900m
voor de app, zodat de opschoonpod (100m) er nog bij past.

## Pod

- **Probes**: `startupProbe` op `/health` (tot 150 s), `livenessProbe` op `/health` (5 s time-out, drie
  missers), `readinessProbe` op `/ready`: die toetst de database en of er een modelsleutel is, en geeft anders 503.
- **Stoppen**: eerst `preStop` (5 s `sleep`, zodat Traefik de pod loslaat voordat uvicorn stopt met
  luisteren), dan SIGTERM; uvicorn geeft lopende HTTP-verzoeken 45 s, binnen `terminationGracePeriodSeconds: 60`. Een
  chat-WebSocket sluit uvicorn direct met code 1012; een lopend antwoord gaat verloren en krijgt "Verbinding verbroken
  — antwoord onvolledig" met "Probeer opnieuw". Op 1012 zegt de voettekst "De app wordt bijgewerkt. De verbinding
  komt vanzelf terug." en blijft de frontend tot 12 minuten herverbinden (`HERSTART_MS` in
  `frontend/src/socketHealth.js`); daarna "Geen verbinding." met een knop.
- **Bestandssysteem**: read-only, behalve een `emptyDir` op `/tmp` (werkmappen van `run_analysis`).
- **`run_analysis` uit**: `RUN_ANALYSIS_ENABLED=false` in `env` van `manifests/<omgeving>/values.yaml` haalt de tool uit
  toolset en prompt; verplicht zodra instellingsdata meedoet, tenzij een aparte runner de scripts draait
  (`docs/sandbox-isolatie.md`).
- **Gelijktijdigheid per pod**: wat er tegelijk mag, telt elke pod zelf, in het
  geheugen (`core/gelijktijdig.py`). Dat blijft zo met twee pods, want de grenzen beschermen de pod (geheugen, CPU), niet
  het account:

    | Teller | Grens | Per pod, omdat |
    |---|---|---|
    | Open chatverbindingen per gebruiker | `MAX_WS_PER_USER` (10) | een WebSocket leeft op één pod en kost daar geheugen; met twee pods mag een gebruiker tot twee keer zoveel vensters open hebben |
    | Open chatverbindingen in totaal | `MAX_WS_TOTAL` (100) | idem, de grens van wat één pod aankan |
    | Runplaatsen (chat, dashboards, `/mcp`) | `MAX_CONCURRENT_RUNS` (8), `MAX_DASHBOARD_LOADS` (4), `MCP_MAX_GELIJKTIJDIG` (4) | een run gebruikt CPU, geheugen en de event loop van zijn eigen pod |
    | Sandboxplaatsen (`run_analysis`) | `MAX_SANDBOX_RUNS` (2) | een kindproces laadt pandas en de data in het geheugen van de pod |

  Een gedeelde telling kost per open, sluit en run een rondje naar de database, en een pod die wegvalt laat zijn plaatsen
  daar bezet achter. De tijdslimieten (login, berichten, feedback, rapport-docx, `/mcp`) en het tokenbudget staan wel in
  Postgres, voor alle pods samen. Hoe vol de tellers zijn, staat per pod in `GET /metrics` (`edudata_websockets_open`,
  `edudata_runs_running`, `edudata_sandbox_running`; [Productiemonitoring](kwaliteit-en-veiligheid.md#productiemonitoring)).
- **SRAM-gebruikersinfo** (naam, e-mail, organisatie en instelling): in Postgres (`oidc_gebruikers`), niet meer
  in het geheugen van de pod. Een rij vervalt na `SESSION_MAX_HOURS`, er staan er hooguit 1000, en uitloggen, "verwijder
  al mijn gegevens" (in dezelfde transactie als de rest) en de nachtelijke opschoning halen haar weg. De export
  van "mijn gegevens" toont haar (`oidc_gebruiker`).
- **Herlaadvlag** (welke data voor een gebruiker na een herstart of op een andere pod opnieuw bij de bron is opgehaald):
  in de database (`herlaadvlaggen`), niet meer in het geheugen van de pod, onder een pseudoniem van de accountnaam. Er
  staan er hooguit 5000; na 30 dagen haalt de nachtelijke opschoning een vlag weg, en "verwijder al mijn gegevens" in
  dezelfde transactie als de rest. Is de database even weg, dan valt de vlag weg en mist een antwoord de melding dat de
  cijfers kunnen afwijken; het antwoord zelf gaat door.
- **Wachtende recepten** (hoe een tabel is opgehaald, tot het gesprek is opgeslagen en het recept bij dat gesprek komt):
  in de database (`wachtende_recepten`), niet meer in het geheugen van de pod, onder een pseudoniem van de accountnaam.
  Zo vindt het opslaan van een gesprek het recept ook op een andere pod of na een herstart. Er staan er hooguit 10000,
  en per account hooguit 2000; daarboven gaan de oudste weg, eerst die van het account zelf. Het opslaan leest de
  wachtende recepten van het account met één query en kijkt naar hooguit de laatste 2000 datakeys in de berichten,
  hoeveel de client er ook stuurt. Na 30 dagen haalt de nachtelijke opschoning een recept weg, en "verwijder al mijn
  gegevens" in dezelfde transactie als de rest. Is de database even weg, dan heeft die tabel geen recept: een export
  ervan na een herstart lukt dan niet, het antwoord zelf gaat door.
- **Meer dan één pod** (ADR-012): de chart heeft twee knoppen klaarstaan, allebei standaard uit en in geen omgeving
  aan. `sticky.cookie.enabled` zet een Traefik-cookie (`odc_affinity`, `Secure`, `HttpOnly`, `SameSite=Lax`) op de
  Service, zodat een browser bij dezelfde pod blijft. Dat is nodig voor wat in het geheugen van één pod leeft: de
  chat-WebSocket, `/api/data/csv` (de tabel achter een CSV-download staat in de datastore van de pod die hem ophaalde)
  en de dashboard-refresh. Het opslaan van een gesprek (`PUT /api/conversations/{id}`) hangt er niet van af: de
  wachtende recepten staan in de database. `podDisruptionBudget.enabled` rendert een PodDisruptionBudget
  (`minAvailable: 1`), maar alleen als `replicaCount` groter is dan 1: met één pod blokkeert hij elke node-drain.
- **Metrics**: `GET /metrics` met `Authorization: Bearer <METRICS_TOKEN>`; zonder `METRICS_TOKEN` in het secret
  404. Zie [Productiemonitoring](kwaliteit-en-veiligheid.md#metrics-get-metrics).
- **Image**: non-root `appuser`, base-images op digest, geen compiler of git in het runtime-image.
- **Login**: buiten `APP_ENV=local` start de app niet zonder login. Is `CHAT_USERS` in het secret leeg of ontbreekt `OIDC_PROVIDER`, dan stopt de pod bij het opstarten met een melding in het log (`start niet zonder login`) in plaats van stil als `gast` te draaien. Voor een bewust openbare demo zet je `ALLOW_ANONYMOUS=true`; het startlog geeft dan een WARNING. Een lege waarde komt voor na een rotatie van het secret: controleer `CHAT_USERS` vóór je uitrolt.
- **Logs**: JSON op elke SDP-omgeving (`APP_ENV`); vraag- en antwoordtekst alleen als lengte en hash
  (`Agents.md`, "Logs"). Ook de start-, stop- en foutregels van uvicorn zijn JSON, met de traceback in het veld
  `exception`, en de tijdstempel heeft een zone (`+00:00`). Er is geen toegangslog: dat schreef per verzoek het
  client-adres en het pad met gespreks- en rapport-ID's. De regel van uvicorn per chatverbinding (`WebSocket
  /api/chat` met `[accepted]` of `403`) blijft, zonder client-adres en query. Start de pod niet op de database, dan noemt de ERROR-regel `Failed to
  initialize database` de oorzaak (driver, verbinding, authenticatie, pad), zonder host of gebruiker.

## Beschikbaarheid

Vastgesteld 09-11-2026 (ADR-011). De gebruikersversie van deze tekst staat publiek in Problemen oplossen (`docs/product/problemen-oplossen.md`)
en is de input voor de afspraken met Npuls. Hij staat niet in de app.

openEDUdata+ draait als één serverproces. Dat houdt de dienst eenvoudig, maar je kunt het als gebruiker merken.

- **Beschikbaarheid: best effort.** We streven ernaar dat openEDUdata+ bereikbaar is, maar er is geen afgesproken
  percentage en geen garantie. openEDUdata+ is in de demofase.
- **Updates komen wanneer ze nodig zijn.** Er zijn geen vaste onderhoudsvensters. Tijdens een update is openEDUdata+ even
  niet bereikbaar. Wat je dan ziet:
    - Een antwoord dat op dat moment wordt geschreven, breekt af met "Verbinding verbroken — antwoord onvolledig".
      Je gesprek en je rapporten blijven bewaard.
    - Onder het invoerveld staat "De app wordt bijgewerkt. De verbinding komt vanzelf terug." De app verbindt zelf
      opnieuw zodra de nieuwe versie draait; je hoeft de pagina niet te verversen.
    - Is de verbinding terug, dan stel je de afgebroken vraag opnieuw met "Probeer opnieuw".
    - Duurt het langer dan 12 minuten, dan staat er "Geen verbinding." met de knop "Opnieuw verbinden".
- **Bij een storing van de server** start het platform de server vanzelf opnieuw. Tot die weer draait, is openEDUdata+
  niet bereikbaar. Sluit de server netjes af, dan zie je dezelfde meldingen als bij een update. Valt hij weg zonder
  netjes af te sluiten (een crash, een node die verdwijnt, een time-out van de ingress), dan staat er na een halve
  minuut "Geen verbinding." met de knop "Opnieuw verbinden". Je hoeft er niet op te klikken: de app vraagt daarna
  elke 30 seconden of de server terug is en verbindt dan zelf. Alleen als er te veel vensters openstaan, of de server
  het adres van de app weigert, wacht hij op jou. Een antwoord dat op dat moment werd geschreven, breekt af zoals bij
  een update.
- **Hoe we reageren.** Een storing die we zelf merken of die aan ons wordt gemeld, pakken we zo snel als het kan op.
  Er is geen afgesproken reactie- of hersteltijd en geen bereikbaarheidsdienst buiten werktijd.

*Wat er gemeten is (de basis voor deze tekst):*

| | Gemeten |
|---|---|
| Duur van een uitrol met `Recreate` (test, 29-10) | 8 minuten harde 503 ("no available server"), daarna tot ± 18:25 wisselend de oude en de nieuwe frontend (vermoedelijk de oude shell uit de service worker) |
| Uitrol met RollingUpdate (productie, als het quotum het toelaat) | niet gemeten; verwacht: geen 503, wel het verlies van lopende antwoorden |
| Hoe vaak test uitrolt | bij elke merge naar `main` |
| Hoe vaak playground uitrolt | alleen bij een promotie-MR (`docs/promoten.md`) |

Korter onderbreken kan met een snellere start of een kleinere pod. Zonder onderbreking kan het pas met twee pods
.

### Bronstatus in de app

De app meet vanuit de pod of de bronnen waarvoor de chat live aanroept nu antwoorden: CBS, DUO, RIO, UWV, ROA (de
API van DataverseNL), de Studiekeuzedatabase en de inspectie (`core/bronstatus.py`, elke `BRONSTATUS_INTERVAL_S`
seconden, standaard 120). De Studiekeuzedatabase alleen als `STUDIEKEUZEDATABASE_API_KEY` staat (test en playground):
de probe stuurt die sleutel als bearer-kop mee, nooit in een URL, log of melding; zonder sleutel wordt ze niet geprobeerd
en staat ze op `/bronnen` niet. Antwoordt een bron niet, dan staat er bij het openen van de app (en bij herverbinden)
een melding direct onder de navigatie, over de bovenkant van de pagina (ze schuift de pagina niet op); antwoorden alle
bronnen, dan staat er niets.

- **Wat telt als live:** een antwoord onder de 400 binnen de time-out van de tool van die bron: 30 seconden voor CBS,
  DUO en RIO, 15 voor UWV, en 30 als bovengrens voor ROA, de Studiekeuzedatabase en de inspectie (hun tools wachten
  langer, maar op een download van megabytes, niet op een kleine aanroep). Een trage bron die binnen die grens antwoordt,
  is dus live en krijgt geen melding: de tool haalt haar data dan ook binnen (tot 12-2026 gold 5 seconden voor
  elke bron, en wisselde UWV bij antwoorden van 5-9 s tussen live en "niet bereikbaar"). Een mislukte probe wordt direct
  één keer herhaald; pas als ook die mislukt, staat de bron als niet live. Een 404 of 410 telt dus niet als live (RIO v2
  gaf op 19-10 HTTP 410). Twee pogingen van 30 s passen in het interval; een ronde wacht op de traagste bron.
- **Eindpunt:** `GET /api/bronstatus` (openbaar) geeft `{"niet_live": [...]}`, per bron `bron`, `naam`, `tekst` en
  `laatst_live`. Nooit een URL of foutklasse.
- **Per pod en per omgeving:** elke pod meet zelf wat hij ziet, dus een omgeving kan een andere uitkomst geven dan
  een andere. Blokkeert het netwerk van een omgeving bijvoorbeeld de host van UWV (`data.overheid.nl`), dan staat UWV
  daar terecht als niet live. Op 04-12-2026 mat test UWV als live.
- **Niet hetzelfde als `bron:ping`:** de ping toetst ijkwaarden en draait in CI; deze meting kijkt alleen of een bron
  antwoordt, op het moment dat een gebruiker de app opent. Een bron die niet live is blokkeert geen run: de melding
  informeert alleen.

## Secrets

SOPS-versleuteld in `manifests/<omgeving>/secret.yaml`; Flux ontsleutelt met de age-key van de tenant. Bewerken en
uitrollen: `Agents.md` (Secrets & Security) en de skill `sdp-secrets-management`. De platte versie
(`secret_orig.yaml`) staat in `.gitignore` en komt nooit in een commit of een LLM-sessie.

**MCP-extensie in SURF AI Chat.** De koppeling van SURF AI Chat met `/mcp` wordt beheerd in SURF AI Chat zelf
(aichat.surf.nl/extensions, met SURF-VPN en de SURF-login). De sleutel staat op playground in het eigen secret
`onderwijsdata-chat-mcp` (sleutel `MCP_API_KEYS`), niet in git en niet van Flux. De beheerder maakt of wijzigt de
extensie en het secret buiten een LLM-sessie; de waarde van de sleutel staat nergens in de repo.

## Foutmeldingen naar GlitchTip

De app kan fouten melden aan GlitchTip, de foutenverzamelaar van CEDA (`core/foutmelding.py`). Op **playground** staat
het aan zodra de beheerder het secret hieronder heeft aangemaakt: `manifests/playground/values.yaml` leest `GLITCHTIP_DSN` uit het eigen secret
`onderwijsdata-chat-glitchtip`, als `optional`. Test leest de sleutel optioneel uit `onderwijsdata-chat-secrets`
(`manifests/test/values.yaml`). Zonder sleutel of secret staat het uit en start de pod zoals altijd. Wat er meegaat
en wat niet: zie [Privacy](privacy.md#het-logboek).

Een melding is zonder gegevens te vinden en na te spelen: de tags noemen het route-sjabloon, de methode en status,
de tool, de plek in de app (`waar`), het model, de keten van uitzonderingstypen, een korte foutcode, de commit, de
installatiewijze en een run-id per proces; de contexts `omgeving`, `bibliotheken`, `verloop`, `runtime` en `os`
geven de rest (CPU, geheugen, duur en tokens in klassen). Meldingen met hetzelfde type op dezelfde codeplaats (module,
functie) staan onder één issue, ook als de fouttekst of de padwaarde verschilt. De `foutcode`-tag is per codeplaats
vast, dus ook over releases heen te zoeken.

**Playground: eigen secret.** `onderwijsdata-chat-secrets` beheert Flux uit git: een sleutel die je er met `kubectl`
bij zet, zet Flux binnen een minuut terug. Daarom staat de DSN in een eigen secret dat niet in git staat en dus niet
van Flux is, zoals `onderwijsdata-chat-mcp`. De beheerder maakt het aan, buiten een LLM-sessie:

```bash
kubectl --context <playground> -n services-onderwijsdata-chat create secret generic onderwijsdata-chat-glitchtip \
  --from-literal=GLITCHTIP_DSN=...
kubectl --context <playground> -n services-onderwijsdata-chat rollout restart deploy/fn-onderwijsdata-chat
```

Egress naar GlitchTip staat op playground al open: de NetworkPolicy `onderwijsdata-chat-allow-sram-egress` laat
verkeer op poort 443 naar buiten toe. De herstart is nodig omdat de app de DSN alleen bij de start leest. Uitzetten:
verwijder het secret (`kubectl … delete secret onderwijsdata-chat-glitchtip`) en herstart de pod.

Aanzetten op een andere omgeving (via SOPS):

1. Maak in GlitchTip een project voor de app en neem de DSN over.
2. Zet `GLITCHTIP_DSN` in `manifests/<omgeving>/secret.yaml` (SOPS, buiten een LLM-sessie; zie [Secrets](#secrets)).
   Een omgeving zonder de verwijzing in `values.yaml` krijgt die er eerst bij, zoals op test.
3. Sta egress naar de GlitchTip-host toe in de NetworkPolicy van de omgeving. De egress-regels staan live op het
   cluster en nog niet in git (`manifests/base/network-policy.yaml` regelt alleen ingress). Zonder egress gaan de
   meldingen verloren, de app merkt er niets van (een melding wacht bij het stoppen hooguit 1 s).
4. Laat Flux uitrollen en herstart de pod (`kubectl rollout restart deploy/fn-onderwijsdata-chat -n
   services-onderwijsdata-chat`, zie "Herstarten" in het [Runbook](#runbook)): de app leest de DSN alleen bij de start.

Uitzetten: haal de sleutel uit het secret (of maak hem leeg) en herstart de pod.

Een installatie buiten SDP die naar dezelfde GlitchTip meldt (netwerk, DSN, tags per installatie, wat meegaat):
zie [Foutmeldingen buiten SDP](foutmeldingen-buiten-sdp.md).

### Tracing (Performance)

Met `GLITCHTIP_TRACES_SAMPLE_RATE` meet de app ook hoe lang verzoeken duren: het tabblad Performance in GlitchTip. Het
werkt alleen als het melden aanstaat (een `GLITCHTIP_DSN`, niet lokaal). De waarde is het deel van de verzoeken met een
transactie, een getal van 0 tot en met 1 met een punt (`0.1`); de standaard is 0, uit. Een ongeldige waarde (`0,1`,
`abc`, `2`) zet tracing ook uit, met een waarschuwing in het log. Test en playground zetten 0.1 als gewone variabele in
`manifests/<omgeving>/values.yaml`, geen geheim; de andere omgevingen zetten niets.

Een transactie krijgen: elk verzoek onder `/api/` en aan `/mcp`, met het route-sjabloon als naam, en elke chatbeurt,
met de naam `/api/chat`. Daaronder staat een span per data-tool (de naam van de tool) en per modelaanroep (het model en
de tokens in klassen). Geen transactie: `/health`, `/ready`, `/metrics`, `/version`, `/info` en de frontend (statische
bestanden en de app-shell). De MCP-server via stdio (`mcp_server.py`) maakt geen transacties. Wat een transactie
meeneemt en wat nooit: zie [Privacy](privacy.md#het-logboek).

Aanzetten op een omgeving met een DSN: zet `GLITCHTIP_TRACES_SAMPLE_RATE` in `values.yaml`, laat Flux uitrollen en
herstart de pod; de app leest de waarde alleen bij de start. Uitzetten: zet hem op 0 (of haal hem weg) en herstart de
pod.

## Back-ups

De database is de Postgres van het platform (secret `onderwijsdata-chat-app`, key `uri`). Back-ups regelt SDP; met de
kubeconfig van het team zijn ze **niet te zien** (`backups` en `scheduledbackups` geven *Forbidden*). Schema, retentie,
hersteltest en RPO/RTO zijn nog niet vastgelegd. Een eigen dump maken of terugzetten: zie
[Backup PostgreSQL](deployment.md#backup-postgresql).

## Incidenten

Voor een storing, onjuiste antwoorden op schaal, een beveiligingsincident of een datalek (rollen, meldplicht van 72
uur, indammen en de route van feedback naar een beheerder): zie `docs/incidenten.md` in de repository.

## Runbook

**Status bekijken**

```bash
curl https://onderwijsdata-chat.test.sdp.surf.nl/ready      # {"status":"ready",...} of 503
curl https://onderwijsdata-chat.test.sdp.surf.nl/version    # release en commit
kubectl --context testing get pods,helmrelease -n services-onderwijsdata-chat
kubectl --context testing describe pod -n services-onderwijsdata-chat -l app.kubernetes.io/name=onderwijsdata-chat
```

Voor playground `--context playground` en de playground-URL.

**Logs lezen**

```bash
kubectl --context testing logs -n services-onderwijsdata-chat deploy/fn-onderwijsdata-chat --tail=200
kubectl --context testing logs -n services-onderwijsdata-chat deploy/fn-onderwijsdata-chat --previous   # na een herstart
```

Een fout in de chat toont een fout-ID; zoek dat ID in het log voor type en kenmerk. Is het log weg (na een uitrol of
herstart van de pod), dan staat een interne fout nog 30 dagen in de database, met tijdstip, waar, type en kenmerk, de
plaats in de code (bestand, regel, functie) en de versie, zonder fouttekst of accountnaam:

```bash
kubectl --context testing -n services-onderwijsdata-chat exec deploy/fn-onderwijsdata-chat -- \
  /app/.venv/bin/python -m persistence.interne_fout <fout-ID>
```

**Foutmeldingen: wat ziet de gebruiker, wat de beheerder**

De meldingen met fout-ID sturen de gebruiker naar Geef feedback met dat ID: hij kent geen beheerder. "Of kies een
ander model" staat er alleen als hij er een kan kiezen, dus bij twee of meer modellen in zijn aanbod, en met een
login alleen met de instelling "Geavanceerd" aan. De knop "Opnieuw met een ander model" hieronder staat er alleen
met Geavanceerd.

| Categorie | De gebruiker ziet | Knoppen | De beheerder ziet |
|---|---|---|---|
| Limiet van de AI-dienst | Tijdens het wachten de toast "De AI-dienst is even druk, nieuwe poging over n s…"; na de laatste poging "De AI-dienst is even druk. Wacht even en probeer het opnieuw." Los daarvan de berichtlimiet van de app zelf: "Te veel verzoeken in korte tijd. Probeer het over … opnieuw." | Opnieuw, en Opnieuw met een ander model | `Rate limit (poging n/4): provider=… status=…` van `agent.ratelimit`; kijk naar de status van de provider |
| API-sleutel ontbreekt of ongeldig, model onbekend, API onbereikbaar | "De assistent is nu niet beschikbaar" met fout-ID en de weg naar Geef feedback; geen verwijzing naar `.env` | Opnieuw, en Opnieuw met een ander model | `Interne fout <ID> in model/API (<wat te controleren>): <type en kenmerk>` op ERROR: sleutel in het secret, `MODEL`/`AVAILABLE_MODELS` of `*_API_BASE` |
| Overige fout van model of API, time-out | "Het antwoord kon niet worden gemaakt" met fout-ID en de weg naar Geef feedback | Opnieuw, en Opnieuw met een ander model | `Interne fout <ID> in model/API: <type en kenmerk>` op ERROR, de traceback op DEBUG |
| Fout in onze eigen code | "Er ging intern iets mis" met fout-ID en de weg naar Geef feedback | alleen Opnieuw (een ander model helpt niet) | `Interne fout <ID> in verwerking (<actie>): <type en kenmerk>` op ERROR, de traceback op DEBUG; `<actie>` is de websocket-actie die de beurt startte (`message`, `clarification_choice`, `clarification_form` of `plan_bevestigen`), ook in `interne_fouten` |
| Geen data om een rapport van te maken | de tekst van de `Gebruikersfout`, letterlijk | Opnieuw | niets: de gebruiker lost dit zelf op met een vraag |
| Verbinding weg tijdens een antwoord | "De verbinding viel weg voordat er een antwoord kwam. Stel je vraag opnieuw." | de vraag staat klaar om opnieuw te stellen | `VERBINDING`-regels met het verbindings-ID |

De gebruiker ziet nooit een uitzonderingstekst, bestandspad of traceback: alleen een `Gebruikersfout` (tekst voor de
gebruiker geschreven) komt letterlijk door, de rest krijgt een vaste melding. Is een vraag na een fout alsnog
beantwoord, dan blijft de melding als geschiedenis in het gesprek staan, maar zonder knoppen. De teksten staan in
`tests/e2e/fixtures/foutmeldingen.json`; `tests/test_foutmeldingen_vervolgstap.py` houdt dat bestand gelijk aan
`core/errors.py` en `tests/e2e/foutmeldingen.spec.js` toetst ze in de browser.

Tokengebruik: elke run logt `TOKENS  model=…  aanroepen=…  invoer=…  uitvoer=…  cache_gelezen=…  cache_geschreven=…`
. Per gebruiker optellen gaat via het verbindings-ID: `VERBINDING open verbinding=<id> gebruiker=<pseudoniem>`.
Het pseudoniem staat er alleen met `LOG_HASH_SECRET`. De wachttijd per chatbeurt staat in
`BEURT  model=…  rondes=…  eerste_tekst=…` (seconden tot de eerste antwoordtekst, `-` zonder tekst) en in de
metrics `edudata_beurt_eerste_tekst_seconden` en `edudata_beurt_modelrondes`.

```bash
kubectl --context testing logs -n services-onderwijsdata-chat deploy/fn-onderwijsdata-chat --since=24h | grep TOKENS
```

**Herstarten**

```bash
kubectl --context testing rollout restart deploy/fn-onderwijsdata-chat -n services-onderwijsdata-chat
```

Nodig na een gewijzigd secret: Flux past het secret aan, maar de pod leest de variabelen alleen bij de start.

**Terugdraaien**

- *Playground*: zet in `manifests/playground/helmrelease.yaml` de vorige release terug, via dezelfde promotie-MR
  (`scripts/promotie.py promote --version <vorige>`). Nooit terug naar een range, nooit `2.0.0` (geen chart).
- *Test*: revert de commit op `main`; test volgt vanzelf.
- Een release met een schemawijziging (`persistence/db.py` migreert bij de start) heeft geen automatische terugweg.

**Pod start niet**

- `CreateContainerConfigError`: een key ontbreekt in het secret (`kubectl describe pod`).
- `Pending` met een quotumfout: een tweede pod past niet; controleer `strategy: Recreate` en de resources.
- `OOMKilled`: het geheugen van de pod is op; `STORE_MAX_MB` moet onder de limiet blijven.
- Flux reconcilet niet: zie de skill `surf-kubectl-troubleshoot`; een stille stilstand diagnosticeer je met een
  server-side dry-run.

**Bron weg of gewijzigd**

Twee geplande jobs op `main` bewaken de bronnen, zonder LLM en zonder testomgeving. Een geplande pipeline bouwt en
rolt niets uit; welke job draait, bepaalt de variabele van het schema (CI/CD → Schedules).

| Job | Schema | Variabelen van het schema | Bewaakt | Signaal |
|---|---|---|---|---|
| `bron:ping` | dagelijks, rond 07:15 | `BRON_PING=1`, `SAST_DISABLED=1`, `SECRET_DETECTION_DISABLED=1` | bereikbaarheid en vorm van elke bron, plus de sweep | rood als een ping faalt; de sweep alleen als waarschuwing |
| `ijkwaarden:ververs` | maandelijks, bijv. de 1e om 07:45 | `IJKWAARDEN_VERVERS=1`, `SAST_DISABLED=1`, `SECRET_DETECTION_DISABLED=1` | de 23 ijkwaarden van de bronwaarheid-evals | geel bij een verschil (`allow_failure`) |

Zet in zo'n schema geen `EVAL_BASE_URL`: dan draait ook `eval:bronwaarheid`, met een modelaanroep per beurt. Beide
jobs zijn ook met de hand te starten via "Run pipeline" op `main` met dezelfde variabele.

*`bron:ping`* (`scripts/bronping.py --sweep`) doet eerst één echte aanroep per bron door de toollaag van de chat
(CBS, DUO, RIO, Inspectie, de DUO-indicatoren, de Studiekeuzedatabase en de kaart-GeoJSON), en vraagt het lopende
studiejaar op in de tabel met het wettelijk collegegeld (die ping leest geen bron, ze controleert dat de tabel
bij is). De ping
`duo-instroom-mbo` legt de vaste bestanden van de mbo-eerstejaars en de ingeschrevenen per hoofdgroep in de dashboards
naast de lijst bij DUO en is rood zodra DUO een jaar publiceerde dat er niet in staat (zie
[Dashboards](dashboards.md)). De ping `skdb-openapi` leest de openbare OpenAPI-spec van de Studiekeuzedatabase
(`https://api.skdb.nl/v1/openapi.json`), zonder sleutel: de sleutel van LCSK staat alleen als secret op test en
playground, niet in CI (afgesproken). Hij is rood zodra `/export/json` geen ZIP meer levert of een van de negen
tabellen van `get_studiekeuze` niet meer in de API staat, als eigen pad of als lijst in het antwoord van een ander pad
(`onderwijsbronnen.skdb.spec`), en noemt dan dat pad of die tabel. De export zelf leest hij niet: daar is de sleutel
voor nodig, dus een veld dat binnen een tabel verdwijnt of een lege export ziet deze ping niet. Faalt er één, dan is de
job rood en komt de melding van de mislukte pipeline binnen. Daarna volgt de sweep over elke dataset die de chat kan opvragen
(`scripts/bronsweep.py`), parallel en binnen een halve minuut (gemeten 02-11-2026: 13 s voor 226 controles):

- *CBS*: per tabel één `TableInfos`. `Modified … catalogus …: CBS werkte de tabel bij` betekent dat de cijfers na de
  catalogusbuild zijn herzien of aangevuld; de chat meldt die datum al per aanroep, maar de catalogus (en
  `_laatste_update` in zoekresultaten) loopt achter tot `cbs:laatste-update` de CBS-catalogus in `onderwijsbronnen` bijwerkt. Een HTTP-status
  betekent dat de tabel weg of verhuisd is.
- *DUO*: per dataset de bestandenlijst en per CSV alleen de kopregel, naast de schema-snapshot van `onderwijsbronnen.duo`.
  `kolomdrift` noemt de ontbrekende en nieuwe kolommen; `nieuw bestand` en `staat niet meer bij DUO` betekenen dat DUO
  een bestand verving. Dan leest `onderwijsbronnen.duo` de codekolommen van dat bestand niet meer als tekst: een nieuwe snapshot in
  `onderwijsbronnen.duo` is nodig.
- *RIO*: per register één record.

Een afwijking in de sweep is informatie, geen fout van de code: de job blijft groen, de afwijkingen staan met `!` in
de log en alle bevindingen in het artefact `bronping-sweep.json` (90 dagen). Handmatig:
`python scripts/bronping.py` (alleen de pings) of `python scripts/bronping.py --sweep`.

*`ijkwaarden:ververs`* (`scripts/ijkwaarden.py`) haalt de ijkwaarden opnieuw uit de bronnen en toont elk verschil met
`tests/e2e/ijkwaarden.json`. Het schrijft niets terug. Bij een verschil staat er een aanwijzing in de log: open een
issue, en is het een herziening of nieuwe levering van de bron, leg de nieuwe stand dan vast met
`scripts/ijkwaarden.py --schrijf` in een MR (`tests/ijkwaarden/README.md`).

In het log van de app wijzen deze regels op een bron die hapert of verandert:

- `BRON_RETRY bron=… poging=… reden=…`: een tijdelijke fout (5xx, 429, verbinding) die de chat opnieuw probeerde
. Af en toe is normaal; veel achter elkaar betekent een storing bij de bron. Een blijvende fout gaat na twee
  herhalingen als bronfout naar de gebruiker.
- `DUO_ENCODING`: een DUO-bestand was geen UTF-8 en is als cp1252 gelezen.
- `DUO_SCHEMA_DRIFT`: de kolommen van een geladen DUO-bestand wijken af van de snapshot; het model krijgt een
  waarschuwing bij het resultaat.

**Bronpakketten bijhouden**

De geplande taken van het bronpakket `onderwijsbronnen` (`packages/`; eerder `onderwijsdata` en `riodata`) waren GitHub Actions in de oude
pakketrepo's. Het zijn GitLab-jobs op `main`, elk met een eigen schema (CI/CD → Schedules, branch `main`,
plus `SAST_DISABLED=1` en `SECRET_DETECTION_DISABLED=1`, zoals bij `bron:ping`). Tijden in UTC, zoals de oude Actions.

| Job | Schema | Variabele | Wat | Uitkomst |
|---|---|---|---|---|
| `cbs:laatste-update` | wekelijks, zondag 06:00 (`0 6 * * 0`) | `LAATSTE_UPDATE=1` | `_laatste_update` en `periode` per CBS-tabel uit TableInfos (van StatLine, of van CBS DataDerden voor de AZW-tabellen), dan afleiding, TableInfos/perioden, `bouw_artefact.py` en de pakkettests | MR `bot/cbs-laatste-update` met auto-merge; geen MR zonder wijziging |
| `catalogus:site` | dagelijks, 05:30 (`30 5 * * *`) | `CATALOGUS_SITE=1` | de catalogussites in `packages/onderwijsbronnen/docs/{cbs,rio}` opnieuw uit de catalogus en de voorbeelden (`scripts/catalogussite.py`) | MR `bot/catalogus-site` met auto-merge |
| `cbs:discovery` en `rio:broncontrole` | wekelijks, maandag 05:17 (`17 5 * * 1`) | `BRONCONTROLE=1` | nieuwe CBS-tabellen uit twee catalogi: StatLine onder onderwijsthema's, en CBS DataDerden (catalogus AZW, tabellen met een onderwijstitel); DUO CKAN en de RIO-spec tegen de catalogus | één open issue per controle; rood als een bron niet antwoordt |

*Bot-MR's.* De Actions pushten zelf op `main`. Hier maakt `scripts/pakketbot.py mr` een commit op een vaste
botbranch (elke run opnieuw vanaf de commit van de pipeline, met force), opent of hergebruikt de MR naar `main` en zet
auto-merge zodra de MR-pipeline loopt. De MR doorloopt dus de volle pipeline en heeft net als elke MR één goedkeuring
nodig (de approval rule uit gitlab-config). Blijft een bot-MR liggen, dan schrijft de volgende run hem opnieuw.

*Push als bot.* De runner zet het job-token zelf in de git-config van de checkout, lokaal, globaal of via een include:
als herschrijving `url.<URL met job-token>.insteadOf <project-URL>`, als `http.extraheader` met een
Authorization-kop of als credential helper. Een job-token mag niet pushen, dus GitLab weigert de push dan met een 403
("You are not allowed to push code"). De bot zet voor zijn ene `git push` alle drie buiten spel met
`-c`-opties, die voor elke configbron gaan (`push_config` in `scripts/pakketbot.py`): een lege `credential.helper` plus
de bothelper, die het token uit de omgeving leest; een `url.<push-URL>.pushInsteadOf` naar zichzelf, die bij een push
van elke `insteadOf` wint; en een lege `http.extraheader`, algemeen en voor de push-URL. Het token staat nooit in een
URL of op de opdrachtregel. De globale config (`safe.directory`) blijft gelden.

*Een 403 bij de push*, controleer in deze volgorde:

1. Wat zet de runner in de git-config? "Run pipeline" op `main` met de variabele van de job (`CATALOGUS_SITE=1` of
   `LAATSTE_UPDATE=1`) plus `PAKKETBOT_DIAGNOSE=1`. De stap `scripts/pakketbot.py diagnose` toont dan van elke
   `url.*`-, `credential.*`-, `http.*`- en include-instelling de herkomst en sleutel, de URL na herschrijving en één
   `git ls-remote` met `GIT_CURL_VERBOSE=1`. Inlog in URL's, Authorization- en Cookie-regels en waarden met een token
   staan er als `<verborgen>` of `[regel weggelaten]`. Een mechanisme dat hier staat maar niet in `push_config`, hoort
   daar bij. Zonder `PAKKETBOT_DIAGNOSE` draait de stap niet.
2. Scope: het token heeft `write_repository` (zonder `api` faalt al `controleer`).
3. Rol: het token heeft een rol die mag pushen (Developer of hoger).
4. Branch: `bot/*` is voor die rol pushbaar (Settings → Repository → Protected branches).

Punten 2 tot en met 4 zijn instellingen van een Maintainer; de bot meldt bij een 403 alleen dat die nagelopen moeten
worden ("PAKKETBOT_TOKEN mag niet pushen").

*Issues.* `cbs:discovery` en `rio:broncontrole` houden elk één open issue bij ("Discovery: nieuwe CBS-tabellen ter
review" en "Broncontrole: review nodig (DUO CKAN en RIO)", label `data`). Bestaat het al, dan blijft het ongemoeid
zolang de stand gelijk is; bij een andere stand wordt de beschrijving vervangen en komt de nieuwe stand als notitie.
Sluit het issue na de beoordeling; een volgende bevinding opent een nieuw. Zet bij `cbs:discovery` de afgewezen tabellen met reden in `BEOORDEELDE_TABEL_IDS` (`catalogus/cbs/discovery_diff.py`), anders meldt de volgende run ze opnieuw; dat geldt ook voor een tabel uit CBS DataDerden (in het issue met thema "CBS DataDerden, catalogus AZW"). Welke DataDerden-catalogi de sweep leest, staat in `DATADERDEN_CATALOGI`; de andere (Jeugdmonitor, MVstat, InterReg, …) leest hij niet. Zet bij `rio:broncontrole` een afgewezen nieuwe DUO-dataset met reden in `BEOORDEELDE_DUO_IDS` (`catalogus/rio/broncontrole.py`); die meldt hij dan niet meer als nieuw. De broncontrole vergelijkt met het
manifest van de vorige geslaagde controle, dat in de GitLab-cache staat (sleutel `rio-bronmanifest`). Is die cache leeg
(eerste run, of een runner zonder gedeelde cache), dan legt de run de basis: de vergelijking met de catalogus werkt,
"gewijzigd sinds vorige keer" pas vanaf de volgende run. De log zegt het als dat zo is.

*Catalogussites.* De Pages-workflow van de GitHub-mirror (`.github/workflows/docs.yml`) kopieert na de Zensical-build
`packages/onderwijsbronnen/docs/cbs` naar <https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/> en
`packages/onderwijsbronnen/docs/rio` naar <https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/>. De oude sites
(cedanl.github.io/cbs-onderwijsdata en /rio-onderwijsdata) worden niet meer onderhouden: die repo's zijn
sinds 2026-11-05 gearchiveerd en hun README verwijst naar de nieuwe plek. De sites zelf hebben geen banner en geen
doorverwijzing.

*Eenmalig instellen* (Maintainer; nooit in de repo, nooit in een sessie):

1. Projecttoken: Settings → Access tokens → naam `pakketbot`, rol **Developer**, scopes **api** en
   **write_repository**, vervaldatum zo ver als mag (noteer die: het token verloopt en moet dan vernieuwd).
2. Settings → CI/CD → Variables: `PAKKETBOT_TOKEN` met het token, **Masked** (of Masked and hidden) en **Protected**.
   Zonder deze variabele faalt elke pakketjob in de eerste stap (`scripts/pakketbot.py controleer`) met een melding
   die dit noemt; een token zonder de juiste rol of scopes geeft daar "GitLab weigert het token".
3. CI/CD → Schedules: de drie schema's uit de tabel, elk op `main` met de eigen variabele plus `SAST_DISABLED=1` en
   `SECRET_DETECTION_DISABLED=1`. Zet er geen `EVAL_BASE_URL` in.
4. Eén keer met de hand: "Play" (▶) bij elk schema. Vergelijk met de laatste GitHub-run: `cbs:laatste-update` geeft een
   MR met de `_laatste_update`-wijzigingen sinds de catalogusrevisie in `packages/` (de oude repo had daarna nog twee
   zulke commits, 25-10 en 01-11); `cbs:discovery` dezelfde tabellen als de oude repo; `rio:broncontrole`
   dezelfde meldingen als het laatste issue in rio-onderwijsdata, op de gewijzigd-meldingen na (lege cache).
5. Daarna pas de Actions in de oude repo's uitzetten.

## Onderhoud

- Een jaarlijkse review van deze pagina staat in [Promoten naar playground](promoten.md).
- Dependency-updates komen via Renovate (Dependency Dashboard).

### Wekelijkse kwaliteitsaudit

Sinds de duimpjes weg zijn is het log het enige signaal uit echt gebruik. Eens per week leest een beheerder
(de ontwikkelaar van dienst) het met `scripts/kwaliteitsaudit.py`. Het script maakt een weekrapport in Markdown:
aantallen per controle en per tool, de trend tegen de vorige week, de top 10 van wat het vaakst misgaat en, bij een
duidelijk patroon, een kandidaat-wijziging (domeinregel, catalogusvermelding, voorbeeldvraag).

- **Bron: de tellers** (`edudata_controle_uitkomsten_total`, `edudata_herkansingen_total`,
  `edudata_ingehouden_antwoorden_total`, `edudata_stappenbudget_op_total`, `edudata_tool_weigeringen_total`;
  [Metrics](kwaliteit-en-veiligheid.md#metrics-get-metrics)). Sla per teller het antwoord van de Prometheus-API op
  in één JSON-object `{"<teller>": <antwoord>}`, voor deze week en met `offset 7d` voor de vorige:

  ```text
  sum by (controle, uitkomst) (increase(edudata_controle_uitkomsten_total[7d]))
  sum(increase(edudata_herkansingen_total[7d]))
  sum(increase(edudata_ingehouden_antwoorden_total[7d]))
  sum(increase(edudata_stappenbudget_op_total[7d]))
  sum by (tool, reden) (increase(edudata_tool_weigeringen_total[7d]))
  ```

  ```bash
  uv run python scripts/kwaliteitsaudit.py --prometheus deze-week.json --prometheus-vorige vorige-week.json \
    --uit kwaliteitsaudit-<datum>.md
  ```
- **Of de logexport:** het JSON-log van de pods over twee weken, één object per regel
  (`kubectl logs … --since=336h`; een herstarte pod is zijn log kwijt, de tellers in Prometheus niet):

  ```bash
  uv run python scripts/kwaliteitsaudit.py --log export.jsonl --tot <JJJJ-MM-DD> --uit kwaliteitsaudit-<datum>.md
  ```

  Het script leest alleen de regelsoorten `CONTROLES`, `HERKANSING`, `ANTWOORD INGEHOUDEN`, `STAPPENBUDGET OP`,
  `TOOL OP SLOT`, `TOOL LIMIET` en `TOOL_AFGEKAPT` op INFO en hoger, en daaruit alleen controlenamen en toolnamen uit
  de vaste lijsten (een andere naam telt als `overig`). `TOOL CALL`, `TOOL RESULT` en alles op DEBUG slaat het over.
- **Geen gebruikerstekst:** het rapport bevat geen vraag- of antwoordtekst, gebruikersnaam of pseudoniem. Het script
  roept geen model aan en gebruikt geen netwerk.
- **Geen automatische merge.** Het script opent, pusht of merget niets. Een kandidaat-wijziging wordt een MR door een
  beheerder of een factory-job, altijd met review, en wordt nooit automatisch gemerged.
- **Inplannen is een latere stap van een beheerder.** Er is nog geen CronJob of CI-schema voor de audit (het patroon
  zou `charts/onderwijsdata-chat/templates/cronjob-opschonen.yaml` zijn), en het script heeft geen toegang tot
  Prometheus: dat vraagt een besluit over toegang en credentials. Tot die tijd draait een beheerder het met de hand.
