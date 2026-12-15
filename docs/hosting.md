---
icon: lucide/hard-drive
---

# Professioneel hosten

Deze pagina beschrijft hoe je `onderwijsdata-chat` productierijp maakt. De lokale standaardinstelling (SQLite, wachtwoordlogin) is bedoeld voor ontwikkeling en demo's.

---

## Overzicht

| Component | Lokaal (standaard) | Productie |
|-----------|-------------------|-----------|
| Database | SQLite (`onderwijsdata.db`) | PostgreSQL (beheerde cloud-service) |
| Authenticatie | Gebruikersnaam/wachtwoord in `.env` | SURF SRAM-login via OIDC (wachtwoordlogin blijft mogelijk als fallback) |

---

## 1. Database — PostgreSQL

SQLite ondersteunt meerdere gelijktijdige lezers en één schrijver tegelijk. Voor de multi-user-uitrol van deze app kiezen we PostgreSQL vanwege schrijfconcurrentie, beheer en het deploymentprofiel; dat is een keuze voor de app, geen algemene beperking van SQLite.

### Kies een aanbieder

| Aanbieder | Geschikt voor |
|-----------|---------------|
| **Azure Database for PostgreSQL** | Azure-omgevingen, SURF Research Cloud |
| **Supabase** | Snel opzetten, gratis tier beschikbaar |
| **AWS RDS** | AWS-omgevingen |
| **Self-hosted** | On-premise of eigen server |

### Instellen

De app leest de `POSTGRES_URI` omgevingsvariabele (een gewone libpq-URI; de app gebruikt `psycopg2`):

```dotenv
POSTGRES_URI=postgresql://gebruiker:wachtwoord@host:5432/onderwijsdata_chat
```

Zonder `POSTGRES_URI` valt de app terug op SQLite (`DATABASE_PATH`, standaard `onderwijsdata.db`).

Postgres-verbindingen worden hergebruikt: het proces houdt er hoogstens `POSTGRES_POOL_SIZE` (standaard 8) tegelijk open en een aanroep daarboven wacht op een vrije. Houd dat onder `max_connections` van de server, maal het aantal pods. Na een herstart of failover van PostgreSQL liggen er dode verbindingen in de pool. Faalt het eerste statement van een aanroep daarop, dan vervangt de app die verbinding en gaat dat statement opnieuw, zonder fout voor de aanvraag (in het log: "Dode verbinding uit de pool vervangen"). Een nieuwe verbinding krijgt `connect_timeout=5` en TCP-keepalives (30 s rust, daarna 3 keer elke 10 s), tenzij `POSTGRES_URI` die zelf zet.

De app maakt de tabellen automatisch aan bij de start (`CREATE TABLE IF NOT EXISTS` in `persistence/db.py`). Alleen de database en de databasegebruiker moeten al bestaan; op een eigen Postgres-server kun je die aanmaken met `scripts/db-init.sql` (als superuser, met het wachtwoord als variabele: `psql -U postgres -v wachtwoord='…' -f scripts/db-init.sql`). Op SURF SDP levert het platform de database en de URI al — zie `docs/deployment.md` in de repository.

!!! warning "Nooit `onderwijsdata.db` committen"
    Het SQLite-bestand staat in `.gitignore`. Houd dat zo — databasebestanden horen niet in de repo.

---

## 2. Authenticatie

Er zijn twee manieren van inloggen, die naast elkaar kunnen bestaan:

- **SURF SRAM via OIDC** — institutionele accounts. Actief zodra `OIDC_PROVIDER` en de overige OIDC-variabelen zijn ingesteld (zie [Configuratie → Authenticatie](configuratie/index.md#chatgeschiedenis-authenticatie)). De implementatie staat in `auth/oidc.py` en `routes/auth.py`; de testomgeving draait hiermee.
- **Gebruikersnaam/wachtwoord** via `CHAT_USERS`, met HMAC-tokens. Handig lokaal, voor demo-accounts en als fallback.

Beide vereisen `CHAT_SECRET` voor het ondertekenen van tokens.

---

## 3. Deployment

### Docker

Gebruik de `Dockerfile` in de repo; die bouwt in drie stappen:

1. de frontend (de in de `Dockerfile` vastgepinde `node:26-alpine`, `npm ci && npm run build`; de digest in de `Dockerfile` is leidend);
2. de Python-afhankelijkheden (`python:3.14-slim`, uv gepind, `uv sync --frozen --no-dev --no-editable --extra
   postgres`), met de compiler alleen in deze stap. De bronpakketten uit `packages/` worden eerst gekopieerd en komen als
   gewone (niet-editable) pakketten in de `.venv`, inclusief hun catalogusdata;
3. het runtime-image (`python:3.14-slim`): alleen de `.venv`, de code en de gebouwde frontend, als non-root `appuser`,
   gestart met `.venv/bin/uvicorn server:app --no-server-header --timeout-graceful-shutdown 45`.

`npm run build` schrijft naast de app `frontend/dist/licenties.md`: de gebundelde npm-pakketten met naam, versie,
licentie en licentietekst (`build.license` in `frontend/vite.config.js`). De app serveert het op de vaste URL
`/licenties.md` als `text/markdown`, nooit als de app-shell; de voet van de homepage linkt ernaar. CI faalt als het
overzicht na de build ontbreekt of React, Plotly of Chart.js niet noemt (`frontend/scripts/licentieOverzicht.js`).

```bash
docker build -t onderwijsdata-chat .
```

Geef omgevingsvariabelen mee via Docker of je platform — nooit in de image zelf:

```bash
docker run -p 8000:8000 \
  -e CHAT_SECRET="..." \
  -e CHAT_USERS="admin:wachtwoord" \
  -e AZURE_AI_API_KEY="..." \
  -e MODEL="azure_ai/claude-sonnet-5-5" \
  -e AVAILABLE_MODELS="azure_ai/claude-sonnet-5-5,azure_ai/claude-opus-5-5" \
  onderwijsdata-chat
```

Met database en reverse proxy erbij in één keer: zie [Docker Compose](#docker-compose) hieronder.

### Docker Compose

Voor een installatie buiten SDP staat in de repo `docker-compose.yml` met drie diensten:

| Dienst | Image | Poort | Netwerk |
|--------|-------|-------|---------|
| `app` | `${IMAGE}:${IMAGE_TAG}` (standaard `cr.surf.nl/ceda-onderwijsdata-chat/onderwijsdata-chat`) | geen | `intern`, `uitgaand` |
| `db` | `postgres:17.12-alpine`, op digest | geen | `intern` |
| `proxy` | `caddy:2.11.9-alpine`, op digest (`deploy/compose/Caddyfile`) | `PROXY_PORT` (standaard 8080) | `extern`, `intern` |

Alleen de proxy is van buiten bereikbaar. `intern` heeft `internal: true` en kan niet naar buiten; de app zit daarnaast
op `uitgaand`, zonder poort, om CBS, DUO, RIO en het taalmodel te bereiken. Caddy stuurt ook de WebSocket van de chat
door en zet `X-Forwarded-For`; de app vertrouwt die header (`FORWARDED_ALLOW_IPS`), omdat alleen de proxy haar bereikt.
Alle diensten hebben `restart: unless-stopped` en een healthcheck; de app start pas als de database gezond is, de proxy
pas als de app gezond is. Compose 2.24 of nieuwer (`docker compose version`).

De container `app` is afgeschermd zoals de pod in de Helm-chart (de laag "Pod" in
[Isolatie van `run_analysis`](sandbox-isolatie.md)): niet-root (`user: "1000:1000"`), een alleen-lezen bestandssysteem
(`read_only`), geen capabilities (`cap_drop: [ALL]`), `no-new-privileges` en het standaard-seccompprofiel van Docker.
Schrijven kan de app alleen in `/tmp`, een tmpfs van 1 GiB (`noexec`), zoals de emptyDir van de chart; dat geheugen telt
mee in het geheugen van de container. `tests/test_docker_compose.py` vergelijkt deze instellingen met de chart. Haal ze
in een override niet weg: een script dat uit `run_analysis` ontsnapt, kan dan de servercode herschrijven.

1. Kopieer het voorbeeld: `cp .env.example .env`. Het noemt alle variabelen met hun standaardwaarde.
2. Vul in `.env` minimaal in:
    - `MODEL` en de sleutel van die provider (`ANTHROPIC_API_KEY`, `AZURE_AI_API_KEY`, …);
    - `CHAT_SECRET` en `POSTGRES_PASSWORD`, elk met `python -c "import secrets; print(secrets.token_hex(32))"`;
      zonder een van beide weigert `docker compose` te starten;
    - een login: `CHAT_USERS` of SRAM (`OIDC_PROVIDER` en de rest, zie [Authenticatie](#2-authenticatie)).
      Compose zet `APP_ENV=production`, en dan start de app niet zonder login. Alleen voor een bewust openbare demo
      `ALLOW_ANONYMOUS=true`: elke bezoeker heet dan `gast` en ziet alle gesprekken en rapporten.
3. Start: `docker compose up -d`. `docker compose ps` toont per dienst `healthy` zodra de healthcheck slaagt.
4. Controleer: `curl http://localhost:8080/health` geeft `{"status":"ok", …}` en `curl http://localhost:8080/version`
   noemt de release uit `IMAGE_TAG`. De chat staat op `http://localhost:8080`.

De standaard is http op elke netwerkkaart van de machine (`0.0.0.0:8080`): alleen voor een test. Over http gaan de
wachtwoorden van `CHAT_USERS` onversleuteld over het netwerk, en de HSTS-header van de app negeert een browser dan.
Voor echt gebruik: https via `SITE_ADDRESS` (zie **Https** hieronder), of `PROXY_PORT=127.0.0.1:8080` achter een eigen
proxy met https (zie **Eigen proxy**).

Het image op `cr.surf.nl` staat in de Harbor van SDP en vraagt een login (`docker login cr.surf.nl`). Zonder toegang
bouw je het zelf: `git checkout <IMAGE_TAG>`, zet `IMAGE=onderwijsdata-chat` in `.env` en bouw met
`docker build -t onderwijsdata-chat:<IMAGE_TAG> .` (of via `build:` in de override hieronder).

**Updaten.** `IMAGE_TAG` is verplicht en altijd een release `X.Y.Z`, nooit `latest`. Het voorbeeld staat op de release
die playground draait (`manifests/playground/helmrelease.yaml`); `scripts/promotie.py promote` zet beide tegelijk en
`tests/test_env_example.py` faalt als ze uit elkaar lopen. Een nieuwe release: zet `IMAGE_TAG` in `.env` op die versie
en draai `docker compose pull app && docker compose up -d`. De database blijft in het volume `db-data`; de app maakt
nieuwe tabellen en kolommen bij de start zelf aan. Maak vóór een update een back-up
(`docker compose exec db pg_dump -U onderwijsdata onderwijsdata > backup.sql`).

**Https.** Met `SITE_ADDRESS=chat.instelling.nl` en `PROXY_PORT=80` in `.env`, plus poort 443 in de override, haalt
Caddy zelf een certificaat bij Let's Encrypt. Poort 80 en 443 moeten dan van buiten bereikbaar zijn en de DNS-naam
moet naar de machine wijzen. Zet `SERVER_URL` op `https://chat.instelling.nl` als je SRAM gebruikt.

#### Eigen aanpassingen: `docker-compose.override.yml`

`docker compose` leest naast `docker-compose.yml` vanzelf `docker-compose.override.yml`, als dat bestand bestaat. Zet
daar wat voor jouw installatie anders is; het staat in `.gitignore`, dus een `git pull` raakt het niet. Een lijst (zoals
`ports`) voegt compose samen, een enkele waarde (zoals `image`) vervangt hij. `docker-compose.override.example.yml` is
een voorbeeld om te kopiëren:

```yaml
services:
  proxy:
    ports:
      - "443:443"            # https naast PROXY_PORT; zie Https hierboven
  app:
    build:
      context: .             # het image zelf bouwen: IMAGE=onderwijsdata-chat in .env
    # Een externe PostgreSQL (Compose 2.24+ voor !reset):
    # depends_on: !reset {}
    # environment:
    #   POSTGRES_URI: postgresql://gebruiker:wachtwoord@db.instelling.nl:5432/onderwijsdata?sslmode=require
  # db:
  #   profiles: ["extern"]     # de dienst db start dan niet
```

- **Extra poort:** een `ports:`-regel bij `proxy`. Geef de app of de database geen eigen poort: dan staan ze buiten de
  proxy om open.
- **Eigen proxy:** heb je al een reverse proxy (nginx, Traefik, een load balancer), zet dan in `.env`
  `PROXY_PORT=127.0.0.1:8080`, zodat Caddy alleen op de machine zelf luistert, en laat jouw proxy naar
  `http://127.0.0.1:8080` doorsturen, met WebSocket-ondersteuning voor `/ws`. Caddy vertrouwt standaard geen
  `X-Forwarded-For` van wie hem aanroept en zet daar zijn eigen afzender in. Achter jouw proxy ziet de app dan voor
  elke bezoeker het adres van die proxy, en de inlogbegrenzing telt alleen nog per gebruikersnaam. Koppel daarom in de
  override een eigen kopie van de Caddyfile (`proxy:` → `volumes:` → `./Caddyfile.eigen:/etc/caddy/Caddyfile:ro`;
  compose vervangt de koppeling op hetzelfde pad) met bovenaan dit globale blok:

  ```text
  {
  	servers {
  		trusted_proxies static private_ranges
  	}
  }
  ```

  Laat jouw proxy `X-Forwarded-For` dan vervangen door het adres van de bezoeker (nginx:
  `proxy_set_header X-Forwarded-For $remote_addr;`), niet aanvullen: de app neemt het eerste adres uit die header
  (`FORWARDED_ALLOW_IPS: "*"`), en een aangevulde header laat de bezoeker dat adres zelf kiezen.
- **Externe PostgreSQL:** de regels hierboven: `POSTGRES_URI` met TLS (`sslmode=require`), de dienst `db` op een
  profiel zodat hij niet start. `POSTGRES_PASSWORD` moet in `.env` gevuld blijven, want `docker-compose.yml` vraagt
  hem.

### SURF Research Cloud

1. Maak een component aan met het Docker-image dat je hierboven bouwt (de pipeline pusht alleen naar de eigen
   Harbor-registry van SDP; er is geen openbaar image)
2. Koppel een managed PostgreSQL-instantie
3. Stel omgevingsvariabelen in via de SURF-interface

---

## Checklist productiedeployment

- [ ] `CHAT_SECRET` ingesteld als omgevingsvariabele (niet in repo)
- [ ] `CHAT_USERS` ingesteld met sterke wachtwoorden
- [ ] API keys als secrets in het hostingplatform, niet in code
- [ ] `AVAILABLE_MODELS` ingesteld als de provider meerdere model-deployments heeft
- [ ] `onderwijsdata.db` (SQLite, alleen zonder `POSTGRES_URI`) staat in `.gitignore`
- [ ] PostgreSQL via `POSTGRES_URI`, met TLS (`sslmode=require` of strenger)
- [ ] Inloggen via SRAM (OIDC). De `CHAT_USERS`-fallback vergelijkt wachtwoorden als platte tekst en kent geen wachtwoordhashverificatie: gebruik hem alleen voor lokaal gebruik of een demo, met de waarden als secret (SECURITY.md S21)
- [ ] `APP_ENV=production`: JSON-logs en geen API-documentatie
- [ ] `LOG_LEVEL=INFO` (niet `DEBUG`) en `LOG_HASH_SECRET` als secret
- [ ] Back-ups en een geteste herstelprocedure
