---
icon: lucide/rocket
---

# Installatie voor ontwikkelaars

## Vereisten

- [uv](https://docs.astral.sh/uv/getting-started/installation/) — Python package manager
- Python 3.11 of hoger (uv beheert dit; `.python-version` pint 3.14)
- Een API key voor een ondersteund taalmodel — zie [Providers & modellen](configuratie/providers.md)
- Node.js **24 of hoger** (`.nvmrc` en de CI gebruiken Node 26) — nodig om de frontend te installeren en te starten (`make dev`) en voor de frontendtests; op Node 20 faalt `npm ci` (`EBADENGINE`) en falen de tests met een cryptische `undici`-importfout

### uv installeren

=== "Linux / macOS"
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

=== "Windows"
    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    ```

---

## Installatie

```bash
# 1. Clone de repository
git clone https://github.com/cedanl/onderwijsdata-chat.git
cd onderwijsdata-chat

# 2. Kopieer de voorbeeldconfiguratie
cp .env.example .env

# 3. Vul je model en API key in .env in (zie Configuratie)

# 4. Installeer de Python- en de frontend-dependencies (`make install` doet beide met `npm install`)
uv sync
(cd frontend && npm ci)
```

Wil je de app niet ontwikkelen maar draaien, op een server buiten SDP: dan heb je alleen Docker nodig. Kopieer
`.env.example` naar `.env`, vul het aan en start app, PostgreSQL en reverse proxy met `docker compose up -d`; zie
[Professioneel hosten](hosting.md#docker-compose).

---

## Starten

```bash
make dev
```

`make dev` installeert geen dependencies en stopt eerst lopende `uvicorn server:app`-processen (`pkill -f`), ook buiten deze map. De app herstart automatisch bij bestandswijzigingen. Open vervolgens je browser op de juiste URL (zie hieronder).

### Bereikbaarheid vanuit de browser

`make dev` start de frontend (Vite) op poort 5173 (`FRONTEND_PORT`) en de backend op 8000 (`BACKEND_PORT`); de
frontend stuurt `/api` door naar de backend. Open de frontend:

=== "Lokaal of met doorgestuurde poorten"
    ```
    http://localhost:5173
    ```

=== "Container zonder doorgestuurde poorten"
    Komen de poorten van de container niet op de host (bijvoorbeeld met devcontainer-cli zonder VS Code), gebruik dan
    het IP van de container:
    ```bash
    make url   # print de juiste URL, bijv. http://172.17.0.2:5173
    ```

`make dev` luistert op alle netwerkinterfaces (`HOST=0.0.0.0`), en lokaal is er geen login: wie je machine over het
netwerk bereikt, kan de app gebruiken, met jouw API-sleutel. Met `HOST=127.0.0.1 make dev` is de app alleen vanaf je
eigen machine bereikbaar (dan werkt het IP van de container hierboven niet). De backend neemt lokaal alleen een `Host`
aan die `localhost`, een IP-adres of de host van `SERVER_URL` of `CORS_ORIGINS` is; een andere naam krijgt HTTP 400
(bescherming tegen DNS-rebinding).

---

## Chatgeschiedenis inschakelen (optioneel)

Standaard werkt de app lokaal zonder login. Gesprekken worden dan wel bewaard, maar allemaal onder één gedeelde gebruiker
(`gast`). Een eigen geschiedenis per gebruiker krijg je met een login. Voeg daarvoor twee variabelen toe aan `.env`:

```dotenv
CHAT_USERS=gebruikersnaam:wachtwoord
CHAT_SECRET=<willekeurige lange string>
```

`CHAT_SECRET` is het HMAC-secret voor sessiebeheer. Met een login is het verplicht: zonder `CHAT_SECRET` start de app
niet en noemt de melding hoe je een waarde maakt (`python -c "import secrets; print(secrets.token_hex(32))"`).

Meerdere gebruikers zijn mogelijk als kommalijst: `CHAT_USERS=alice:ww1,bob:ww2`.

Na een herstart verschijnt het loginscherm en wordt elk gesprek automatisch opgeslagen — lokaal in het SQLite-bestand `onderwijsdata.db`, of in PostgreSQL als `POSTGRES_URI` is ingesteld. Eerdere gesprekken zijn terug te vinden in de linkerzijbalk, of met **Ctrl+K** (⌘K op een Mac) of de zoekknop in de kop: dat zoekt in één keer in je gesprekken (titel en tekst) en rapporten (titel).

!!! tip "Uitschakelen"
    Verwijder `CHAT_USERS` uit `.env` om terug te gaan naar de modus zonder login, met de gedeelde gebruiker `gast`.

---

## Je eerste vraag

Na het opstarten verschijnt het chatvenster. Probeer bijvoorbeeld:

> *"Hoeveel studenten zijn er in 2023 ingeschreven in het wo?"*

> *"Vergelijk mbo-diplomering in de G4-steden over de afgelopen 5 jaar en maak een grafiek."*

> *"Welke DUO-datasets zijn beschikbaar over studentprognoses?"*

De assistent zoekt automatisch de juiste datasets op, haalt de data op en presenteert resultaten direct in de chat. Met
de instelling **Geavanceerd** (hieronder) staat bij de datastappen ook een reproduceerbaar Python-snippet (niet elke stap heeft er een).

---

## Een rapport maken: Kort of Uitgebreid

Met **Maak rapport** (bij een gesprek met data) open je het rapportvenster. Daar kies je eerst de **vorm van het rapport**:

| Vorm | Wat erin staat |
|---|---|
| **Kort** | De conclusie direct onder je onderzoeksvraag, dan de figuren (standaard hooguit 2) en de tabellen, en daarna compact de reikwijdte met de voorbehouden, de definities, de bronnen en de verantwoording. Afgedrukt past het op twee A4'tjes. |
| **Uitgebreid** | Eerst de reikwijdte en de definities, dan de figuren en tabellen met toelichting, de conclusie en de bronnen. |

Met de functie **Bestuurder** of **Directeur** in je profiel staat de keuze op Kort, anders op Uitgebreid. Een andere
keuze geldt alleen voor dat rapport; je profiel verandert niet. In beide vormen staan dezelfde bronnen, voorbehouden,
definities en verantwoording; Kort zet ze kleiner achteraan.

Daaronder vink je aan welke vragen met data in het rapport horen, en per vraag de figuren en de **tabellen** uit het
antwoord ("Tabel: <kop>"). Tabellen staan bij Uitgebreid standaard aan, bij Kort uit; wat je zelf aan- of uitzet, blijft
staan als je van vorm wisselt. Een gekozen tabel komt in het rapport zoals in de chat, maar pas nadat de app elke cel
opnieuw tegen de data heeft gecontroleerd. Klopt één cel niet, dan valt die tabel weg en zegt het rapport dat bij "Wat dit
rapport niet beantwoordt" (zie [Kwaliteit en veiligheid](kwaliteit-en-veiligheid.md#welke-tabellen-uit-het-gesprek-in-het-rapport-komen)).

---

## Instelling "Geavanceerd"

In **Instellingen** (je naam rechtsboven) staat de schakelaar **Geavanceerd**, standaard uit. Hij is voor wie de
analyse achter een antwoord zelf wil zien en bijsturen. Aan zet hij erbij:

- de Python-code per stap in de kaart "Redenering", en in de gespreksexport de keuze "Code per stap";
- de technische key onder "Technische details" bij een getal met herkomst;
- de downloads "Download data als CSV" en "Download cijfers als CSV", met "Vraag opnieuw stellen" als een download
  mislukt;
- **Herhaal deze analyse** onder een antwoord met een CBS-tabel: de app haalt die tabellen opnieuw op en zet de stand
  van nu naast die van toen, alleen getallen en bronversie (zie
  [Reproduceerbare analyses](reproducibility.md#is-het-dezelfde-data-peildag-bestandsversie-en-hash));
- de modelkiezer en "Opnieuw met <ander model>" na een fout. Uit gaat elke vraag met het standaardmodel (`MODEL`); de
  server houdt zich daar zelf ook aan;
- de plankaart bij een vraag over meer bronnen die de app koppelt of naast elkaar zet: vóór er data geladen wordt,
  zie je per bron de titel, dataset en versie, de selectie in woorden, de koppelsleutel en hoe lang het ongeveer duurt.
  **Klopt, ga door** laadt precies dat plan; **Pas aan** zet je vraag met het plan in het invoerveld, zonder iets te
  laden. Na herladen is een open plankaart verlopen: dan kan alleen nog **Pas aan**.

Geavanceerd zet alleen iets erbij. De controles en waarschuwingen bij een antwoord, de herkomst van een getal in
woorden, de bronnen en de CSV onder een grafiek staan er altijd, ook als hij uit staat (zie
[Kwaliteit en veiligheid](kwaliteit-en-veiligheid.md#geavanceerd-alleen-erbij-nooit-minder-bescherming)).

Bij de eerste keer inloggen vraagt de welkomstdialoog: *"Wil je de code en de data achter een antwoord zien en zelf
bijsturen?"*, met **Nee** als standaard; **Ja** zet Geavanceerd aan. Met een login staat je keuze bij je account op de
server, dus op elk apparaat dezelfde. Zonder login (de gedeelde gebruiker `gast`) bewaart alleen deze browser hem.

Een beheerder kan de instelling voor een pilotgroep aanzetten met `GEAVANCEERD_PILOT` (zie
[Configuratie](configuratie/index.md)): bij de eerste login van zo'n account staat hij dan aan. Daarna beslis je zelf; zet
je hem uit, dan blijft hij uit. Nooit bepaalt je rol, instelling of functie of hij aan staat.
