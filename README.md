# openEDUdata+

**Een controleerbare chatbot voor onderwijsonderzoek.**

Stel vragen over CBS, RIO en DUO onderwijsdata. De app genereert antwoorden met volledig traceerbare bronnen — elke analyse exporteert automatisch als Python-code die je kunt auditen en reproduceren.

**Voor onderzoeksinstellingen:** de AI rekent nooit zelf. Getallen komen uit een tool die op officiële CBS-, DUO- en RIO-data rekent en zijn herleidbaar tot de brontabel. Noemt het model toch een getal van vier of meer cijfers of een percentage dat niet in de data staat, dan trekt een controle in code het antwoord in; kleinere getallen en jaartallen vallen buiten die controle. De tekst stroomt live binnen, maar elk getal dat de controle toetst staat tijdens het streamen als "…" in beeld en verschijnt pas als de controle klaar is; een ingetrokken getal komt zo niet in beeld, en het ingetrokken antwoord blijft herkenbaar. Wat die controles wel en niet dekken staat in [Anti-hallucinatie architectuur](docs/anti-hallucination-architecture.md).

https://github.com/user-attachments/assets/9ab68b2a-7c00-4b2b-82ea-cbba245f1edb

De assistent heeft toegang tot CBS, RIO en DUO via tool calling en genereert antwoorden met volledige herkomstketen — per analysestap toont de app de Python-code die is uitgevoerd.

## Live proberen

De omgeving voor gebruikers is **playground**: <https://onderwijsdata-chat.playground.sdp.surf.nl>. Die draait een vaste release (zie [docs/promoten.md](docs/promoten.md)); `test` volgt elke push naar `main`. Alle omgevingen en hun adressen staan in [manifests/README.md](manifests/README.md).

## Reproduceerbare analyses

**Elke analyse exporteert zichzelf als draaibare Python-code.** Dit is cruciaal voor onderzoeksinstellingen:

1. **Stel een vraag**: "Hoeveel eerstejaars hbo-studenten kozen per studiejaar voor techniek?"
2. **De app genereert**: Charts, KPI's, aggregaties
3. **Exporteer als Python**: De app genereert het exacte script dat je gebruikte — tool-aanroepen, filters, aggregaties — zodat je het resultaat kunt nazien en aanpassen
4. **Reproducibiliteit**: Perfect voor rapport, archief, of audit — iedereen kan je analyse opnieuw runnen

Voorbeeld: het script dat de app voor die vraag maakt (DUO `p02ho1ejrs`, resource 0: eerstejaars hbo). `ONDERDEEL` is
de sector van de opleiding, geen opleidingsnaam. Boven het script zet de app nog twee regels met de versie van onderwijsbronnen en
commit waarmee het gemaakt is, en een `pip install` die precies die code ophaalt; `tests/test_readme_voorbeeld.py` draait dit voorbeeld tegen een bevroren kopie van het bestand.

"Exporteer gesprek" geeft het hele gesprek als Markdown of als Jupyter-notebook (`.ipynb`): per vraag het antwoord met
bronnen en herkomst, per stap het script als codecel en bovenaan één `%pip install`-cel, te openen in Jupyter, Hex of
Deepnote.

```python
import pandas as pd
from onderwijsbronnen import duo

df = duo.load("p02ho1ejrs", 0)
# DUO-sentinel -1 = onderdrukte cel: DUO publiceert kleine aantallen niet, geen telwaarde. De app sluit ze uit.
# Totalen over een selectie met zulke cellen zijn een ondergrens.
for kolom in df.select_dtypes("number").columns:
    if not any(h in str(kolom).upper() for h in ("MUTATIE", "SALDO", "VERSCHIL", "GROEI", "DELTA")):
        df[kolom] = df[kolom].mask(df[kolom].isin([-1]))
if "STUDIEJAAR" in df.columns:
    df["STUDIEJAAR_LABEL"] = df["STUDIEJAAR"].map(lambda j: f"{j}/{j + 1}")
df = df[df["ONDERDEEL"].astype(str).str.lower().isin(["techniek"])]
group_by = ["STUDIEJAAR"]
if "STUDIEJAAR_LABEL" in df.columns and "STUDIEJAAR_LABEL" not in group_by:
    group_by.append("STUDIEJAAR_LABEL")
for kolom in ["AANTAL_EERSTEJAARS_INGESCHREVENEN"]:
    df[kolom] = pd.to_numeric(df[kolom], errors="coerce")
df = (
    df.groupby(group_by, dropna=False)
    .agg({"AANTAL_EERSTEJAARS_INGESCHREVENEN": lambda s: s.sum(min_count=1)})
    .reset_index()
)
print(df)
```

Zie [reproducibility.md](docs/reproducibility.md) voor details.

## Databronnen

| Bron | Inhoud | Catalogus |
|------|--------|-----------|
| **CBS** | 171 datasets met onderwijsstatistieken over mbo, hbo en wo; negen daarvan gaan over het vo, alleen als vo-context voor vervolgonderwijs, en twee over vacatures: 83599NED (openstaand, per provincie en bedrijfstak, per kwartaal; in de chat via `get_vacatures`, in de dashboards sinds #1225) en 85081NED (ontstaan, per beroep, landelijk, per jaar; via `get_ontstane_vacatures`). 26 tabellen komen uit CBS DataDerden (AZW): instroom, deelnemers, diploma's, rendement en uitval van mbo-, hbo- en wo-opleidingen in zorg en welzijn, en de vacatures in zorg en welzijn naar gevraagd onderwijsniveau | [catalogus/cbs](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/) |
| **RIO** | Register van onderwijsinstellingen en opleidingen, met sectorfilter op mbo/hbo/wo (8 resources) | [catalogus/rio](https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/) |
| **DUO** | 16 open datasets over mbo, hbo en wo: prognoses, diplomering, instroom, adressen; één daarvan (`voprognoses`) is alleen vo-context voor vervolgonderwijs | [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl) |
| **ROA** | Arbeidsmarkt-prognoses per opleidingsniveau en -sector, voor het mbo ook per subsector en opleidingstype (AIS 2030, de nieuwste editie in de catalogus, met de schoolverlatersinformatie SIS); in de chat via `get_roa_benchmark` en in de dashboards | — |
| **UWV** | Open match vacatures (momentopname mei 2023, UWV maakt de reeks niet meer); in de chat alleen als archief via `get_uwv_vacatures`, de actuele vacatures komen van CBS | — |

## Vereisten

- [uv](https://docs.astral.sh/uv/) — Python package manager
- Een API key voor een ondersteund taalmodel (zie `.env.example`)

## Installatie

```bash
cp .env.example .env
# Vul je API key in .env in
uv sync
```

Draaien met Docker, met PostgreSQL en een reverse proxy erbij: vul `.env` aan (zie de kop van `.env.example`) en start
met `docker compose up -d`; zie [Professioneel hosten](docs/hosting.md#docker-compose).

## Configuratie

Kopieer `.env.example` naar `.env` en stel minimaal `MODEL` en de bijbehorende API key in:

```dotenv
MODEL=anthropic/claude-sonnet-4-6
ANTHROPIC_API_KEY=sk-ant-...
```

Ondersteunde providers via [LiteLLM](https://docs.litellm.ai/docs/providers): Anthropic, OpenAI, Azure OpenAI, Azure AI Foundry, Google Gemini, Ollama en SURF Willma.

Optionele instellingen:

| Variabele | Standaard | Betekenis |
|-----------|-----------|-----------|
| `AVAILABLE_MODELS` | *(afgeleid uit API keys)* | Kommagescheiden lijst van modellen in de UI-picker, bijv. `azure_ai/claude-sonnet-4-6,azure_ai/gpt-4o`. Gebruik dit als je meerdere modellen via één provider aanbiedt. |
| `MAX_TOKENS` | `40960` | Maximum tokens per LLM-aanroep |
| `TEMPERATURE` | `0` | Sampling-temperatuur van het model; 0 voor herhaalbare analyses |
| `SEED` | `42` | Vaste seed voor providers die dat ondersteunen; de rest negeert hem |
| `MAX_TOOL_ITERATIONS` | `25` | Maximum aantal modelrondes met tools per vraag, herkansing inbegrepen; één ronde kan meer tools tegelijk aanroepen |
| `CBS_ROW_LIMIT` | `5000` | Maximum rijen uit CBS-datasets |
| `RIO_PAGE_SIZE` | `50` | Maximum records per RIO-aanroep |
| `DUO_ROW_LIMIT` | `500` | Maximum rijen uit DUO-datasets |
| `MAX_HISTORY` | `40` | Maximum berichten in chat-geschiedenis (de eerste vraag blijft); de helft is het maximum aantal vragen per gesprek |
| `MAX_MESSAGE_CHARS` | `4000` | Maximum tekens per nieuw chatbericht; langere berichten weigert de server |
| `PROMPT_LIBRARY_BASE_URL` | *(leeg)* | Adres van de Prompt Library, alleen `https://<host>`. Met een adres een link naar de sjablonen onder de startvragen in de lege chat en het blok "Meer van Npuls" in de voettekst; leeg = geen van beide. Een andere waarde laat de app niet starten |
| `RUN_SLOW_S` | `20` | Seconden tot de chat onder de voortgang zegt dat het even kan duren |
| `RUN_TIMEOUT_S` | `300` | Seconden tot een vraag wordt gestopt |
| `GENEREER_TIMEOUT_S` | `480` | Seconden tot een rapport aan de serverkant wordt gestopt (onder de 10 min van de frontend, #759) |
| `BRONSTATUS_INTERVAL_S` | `120` | Seconden tussen twee metingen of CBS, DUO, RIO, UWV en de inspectie antwoorden (#1057); een bron die niet antwoordt staat dan bij het openen van de app als niet live. `0` zet de meting uit |

### Foutmeldingen naar GlitchTip

Met `GLITCHTIP_DSN` meldt de server (en de MCP-server) fouten aan GlitchTip, de foutenverzamelaar van CEDA
(`core/foutmelding.py`). Het staat standaard uit, en met `APP_ENV=local` altijd. Wat meegaat: het type van de fout,
de plaatsen in de code (module, functie, regel, het pad vanaf de map van de app), het niveau, de versie (zoals
`/version`), de commit en de omgeving. Van een logregel uit de eigen code alleen het vaste sjabloon (`Tool %s faalde:
%s`), niet de ingevulde waarden. Daarbij tags en contexts uit een vaste lijst: route-sjabloon, methode en
status, toolnaam, de plek in de app, model, keten van typen, foutcode, Python, OS, bibliotheekversies,
installatiewijze, en CPU, geheugen, duur en tokens in klassen; de volledige lijst staat in
[Privacy](docs/privacy.md#het-logboek). Wat niet meegaat: de fouttekst, vraag- of antwoordtekst, gesprekken,
toolargumenten, lokale variabelen, broncode, het verzoek (body, query, cookies, headers), de gebruiker, de servernaam
en volledige paden. Uitzetten:
haal `GLITCHTIP_DSN` weg (of maak hem leeg) en herstart de app.

Met `GLITCHTIP_TRACES_SAMPLE_RATE` (van 0 tot en met 1, standaard 0 = uit; test en playground `0.1`) meet de server
daarnaast hoe lang een steekproef van de API-verzoeken en chatbeurten duurt (tracing, het tabblad Performance), alleen
als het melden aanstaat. Een transactie heet naar het route-sjabloon en heeft spans per data-tool en modelaanroep. Ook
hier een vaste lijst: methode en status, route-sjabloon, toolnaam, model, tokens in klassen en de duur; nooit een URL
met waarden, query, SQL, vraag, prompt of gebruiker. `/health`, probes en statische bestanden krijgen geen transactie.
Zie [Operatie](docs/operatie.md#tracing-performance).

## Starten

```bash
make dev
```

De app herstart automatisch bij bestandswijzigingen.

Zonder API-sleutel start je met het nepmodel (#1065): `MODEL=mock/default APP_ENV=local make dev`. Vraag, toolstappen,
antwoord en rapport werken dan met de echte app, maar het antwoord is vast en komt niet van een taalmodel. Alleen
voor `local` en `development`; scenario's en details in [docs/configuratie](docs/configuratie/index.md#nepmodel-voor-lokaal-testen).

### Bereikbaarheid vanuit de host-browser

`make dev` start de frontend op poort 5173 (`FRONTEND_PORT`) en de backend op 8000 (`BACKEND_PORT`); open de
frontend, lokaal op `http://localhost:5173`. Komen de poorten van de container niet op de host (bijvoorbeeld met
devcontainer-cli zonder VS Code), gebruik dan het IP van de container:

```bash
make url   # print de juiste URL, bijv. http://172.17.0.2:5173
```

## MCP-server

De catalogus is ook te doorzoeken vanuit een MCP-client (Claude Desktop, Cursor, VS Code), zonder de chat-app te draaien:

```bash
uv sync
uv run python mcp_server.py
```

Drie catalogustools met dezelfde schema's als in de chat: `search_catalog` (altijd één JSON-envelope met `status`, `kandidaten` en `vervolgstap`), `dataset_details` en `dataset_counts`. Daarnaast twee sessieloze datatools die in één aanroep ophalen en rekenen met de code van de chat: `aantallen_per_jaar` (studenten, eerstejaars of inschrijvingen van een instelling of opleiding per studiejaar, met verloop) en `vergelijk_instellingen`. Hun `bewijs.verwijzing` is de bronpagina zoals in de chat: de StatLine-tabel voor CBS, de datasetpagina in de DUO-portal voor DUO. Voor de catalogus- en datatools is geen API-sleutel nodig. Met de sleutel van de Studiekeuzedatabase (`STUDIEKEUZEDATABASE_API_KEY`) komt `get_studiekeuze` erbij, met het schema van de chat: per hbo- of wo-opleiding het NSE-oordeel, de numerus fixus, de toelating en de doorstroom uit de Studiekeuzedatabase van LCSK, met de versie en exportdatum in `bewijs.versie` en zonder `data_key`; zonder sleutel staat de tool niet in de lijst. Welke andere tools van de chat bewust niet via MCP gaan, staat in [docs/generieke-chat-mcp.md](docs/generieke-chat-mcp.md). Dezelfde server staat ook op `/mcp` in de app (streamable HTTP), alleen met sleutels in `MCP_API_KEYS`. Deze koppeling is nog niet door een mens getest en daarom niet op de documentatiesite beschreven. Lokaal (`APP_ENV=local`, de standaard) meldt `mcp_server.py` geen fouten aan GlitchTip; met `GLITCHTIP_DSN` en een andere `APP_ENV` wel, zoals de app (zie [Foutmeldingen naar GlitchTip](#foutmeldingen-naar-glitchtip)).
