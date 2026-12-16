# Nemotron 3.5 Super VL 120B via Willma: verkenning

*Naslag voor ontwikkelaars. Een verkenning zonder meting: wat zonder modelsleutel vast te stellen is, plus een
meetplan voor wie een Willma-sleutel heeft. Geen besluit en geen wijziging van de modelkeuze.*

## Vraagstelling

Is `nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4`, een model dat SURF op aanvraag ("on demand") via Willma
aanbiedt, bruikbaar als model voor de chat? Bruikbaar betekent hier: het roept de tools goed aan, het kost per vraag
minder dan het huidige model bij een gelijk slagingspercentage, en het past in de privacy-afspraken.

Deze verkenning is gemaakt zonder Willma-sleutel en zonder netwerk. Alles wat het model zelf nodig heeft, staat
gemarkeerd als "niet gemeten: heeft een Willma-sleutel nodig". Wat alleen SURF of Willma kan zeggen, staat als "te
bevestigen bij Willma/SURF". De modelnaam en de prijs zijn door de gebruiker aangeleverd, 15-12-2026; ze zijn hier niet
geverifieerd.

## Bestaande aansluiting

De app kan elk Willma-model al gebruiken zonder codewijziging. Zo werkt het, per bestand na te lezen:

| Wat | Waar | Hoe |
|---|---|---|
| Sleutel en endpoint | `core/config.py` | `WILLMA_API_KEY` en `WILLMA_BASE_URL` uit de omgeving; de manifests zetten `WILLMA_BASE_URL` op `https://willma.surf.nl/api/v0` en de sleutel via een `secretKeyRef` |
| Routering | `agent/models.py`, `litellm_kwargs` | met `WILLMA_API_KEY` gaat elk model dat met `openai/` begint naar Willma: `api_base` is `WILLMA_BASE_URL`, de sleutel gaat mee als `api_key` en als header `X-API-KEY`, en het volledige model-id gaat mee in `extra_body.model` |
| Standaardmodel | `MODEL` | het model zonder keuze, in de vorm `openai/<naam>` voor een Willma-model |
| Modelkiezer | `AVAILABLE_MODELS` in `manifests/<omgeving>/values.yaml` | een kommalijst van model-id's; alleen die staan in de kiezer, en `toegestaan_model` in `core/config.py` valt stil terug op `MODEL` voor een model dat niet in het aanbod staat |
| Naam in de kiezer | `core/config.py`, `_KNOWN_NAMES` en `model_naam` | een model dat niet in `_KNOWN_NAMES` staat, heet naar het deel na de laatste `/`: hier `NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4` |
| Bijschrift "Via …" | `core/config.py`, `model_provider` | met `WILLMA_API_KEY` is elk `openai/`-model "SURF Willma"; zonder sleutel geeft het voorvoegsel `openai` "OpenAI" (en gaat de aanroep ook naar OpenAI) |

Het verwachte model-id is `openai/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4`: het voorvoegsel `openai/` voor
de routering, daarna de naam zoals Willma hem noemt. Te bevestigen bij Willma: de exacte naam die het endpoint
verwacht, en of het model in de modellijst van `WILLMA_BASE_URL` staat zolang het niet is opgestart.

Twee Willma-modellen staan al in `_KNOWN_NAMES`: `openai/openai/gpt-oss-120b` en twee Qwen-modellen. Nemotron staat er
niet in; dat hoeft ook niet voor een meting, alleen voor een nette naam en omschrijving in de kiezer.

## Kosten

De door de gebruiker aangeleverde prijs is "0,0224 / 0,1792", gelezen als invoer / uitvoer. De eenheid (per miljoen of
per duizend tokens) en de valuta zijn niet bevestigd. Daarom twee scenario's.

**Aannames voor een typische vraag.** `core/tokenbudget.py` rekent een vraag als `VRAAGKOSTEN` = 20.000
invoertoken-equivalenten. De gewichten daar: nieuwe invoer x1, gelezen cache x0,1, uitvoer x5. Deze verkenning neemt
als typische vraag:

| Deel | Tokens | Gewicht | Equivalenten |
|---|---|---|---|
| nieuwe invoer | 15.000 | x1 | 15.000 |
| gelezen cache | 0 | x0,1 | 0 |
| uitvoer | 1.000 | x5 | 5.000 |
| **samen** | | | **20.000** |

Geen cache, omdat niet bekend is of Willma promptcaching doet of goedkoper rekent (te bevestigen bij Willma).

**Kosten per vraag.**

| Scenario | Invoer (15.000 tokens) | Uitvoer (1.000 tokens) | Per vraag | Per 1.000 vragen |
|---|---|---|---|---|
| A: prijs per miljoen tokens | 15.000 / 1.000.000 x 0,0224 = 0,000336 | 1.000 / 1.000.000 x 0,1792 = 0,0001792 | 0,0005152 | 0,52 |
| B: prijs per duizend tokens | 15.000 / 1.000 x 0,0224 = 0,336 | 1.000 / 1.000 x 0,1792 = 0,1792 | 0,5152 | 515,20 |

Valuta in beide scenario's onbekend. Het verschil tussen A en B is een factor duizend; pas een bevestigde eenheid maakt
een van beide bruikbaar.

**Uitvoer weegt zwaarder dan het budget telt.** De verhouding uitvoer/invoer in de prijs is 0,1792 / 0,0224 = 8. Het
tokenbudget weegt uitvoer met 5. In Willma-prijs kost de typische vraag dus 15.000 + 8 x 1.000 = 23.000
invoertoken-equivalenten, terwijl het budget 20.000 telt: het budget telt 3.000 (13 procent) te weinig voor deze vraag,
en meer naarmate een vraag meer uitvoer heeft. Voor een vergelijking tussen modellen is dat geen probleem; voor een
budget per gebruiker op dit model wel.

**Vergelijking met het huidige model.** De repo bevat geen prijs van het huidige model (`azure_ai/claude-sonnet-5-5`).
Die vergelijking is niet gemeten; zet de prijs uit het contract naast het gemeten tokengebruik per vraag.

## Privacy en AI Act

**Uit de repo.** `docs/privacy.md` (in de repository) noemt bij de open punten: een verwerkersovereenkomst met de AI-aanbieder, de
regio van het eindpunt, de afspraak dat invoer niet wordt bewaard of gebruikt voor training, en of er een DPIA nodig
is. Die punten gelden voor elke AI-aanbieder, dus ook voor Willma. [AI Act art. 50](compliance/ai-act-art-50.md)
legt de melding en de markering bij de app, niet bij de aanbieder van het model: onder elk antwoord staat welk model
het schreef, en een modelantwoord krijgt `ai_generated`. Een ander model verandert daar niets aan; de modelnaam onder
het antwoord wordt dan die van Nemotron.

**Te bevestigen bij Willma/SURF.** Niets hiervan staat in de repo, en deze pagina neemt geen van deze punten als feit
aan:

| Punt | Vraag aan Willma/SURF |
|---|---|
| Plaats | waar draait het model (land, eigen hardware van SURF of een derde partij)? |
| Bewaren | worden prompts en antwoorden gelogd of bewaard, en hoe lang? |
| Training | wordt invoer gebruikt voor training of verbetering van modellen? |
| Verwerkersovereenkomst | dekt een overeenkomst met SURF dit gebruik, en is er een subverwerker (bijvoorbeeld de maker van het model of een hostingpartij)? |
| Op aanvraag | wat gebeurt er bij het opstarten van een on-demandmodel: hoe lang duurt het, wordt het na een tijd weer gestopt, en ziet de app dan een fout of een wachttijd? |

**De VL-variant.** "VL" in de naam staat voor een model dat ook beelden leest. De chat stuurt alleen tekst en
toolresultaten naar het model, geen afbeeldingen; die mogelijkheid is dus niet nodig en speelt geen rol in de meting.

## Meetplan

Voor wie een Willma-sleutel heeft. Geen enkele stap schrijft de sleutel naar een bestand: hij staat alleen in de
omgeving van de shell, of in CI als masked variabele.

### a. De offline toolevaluatie rangschikt geen modellen

```bash
uv run --frozen --no-sync python scripts/meet_toolevaluatie.py
```

Dit script draait de vragenset van `tests/toolevaluatie` direct en via MCP, zonder model, netwerk of sleutel (zie
[Generieke chat via MCP](generieke-chat-mcp.md)). Het toetst de tools, niet het model: de uitkomst is voor elk model
gelijk. Een `--model`-vlag zou daarom niets meten.

### b. De modelmeting: de bronwaarheid-evals tegen een eigen instantie

De meting van een model is dezelfde flow als de CI-job `eval:bronwaarheid` in `.gitlab-ci.yml`: Playwright zonder
browser (`playwright.eval.config.js`) speelt de vragen van `tests/e2e/real-questions.spec.js` en de rapportscenario's
van `tests/e2e/rapport-bijsturing.spec.js` via de WebSocket af, per model in `TEST_MODELS` en `TEST_REPEATS` keer.
`tests/e2e/matrix.js` maakt daar het slagingspercentage per model en vraag van.

Draai dit tegen een lokale of tijdelijke instantie, nooit door `AVAILABLE_MODELS` in de manifests van test, playground
of productie aan te passen. Elk model in `TEST_MODELS` moet in `AVAILABLE_MODELS` van die instantie staan, anders stopt
de run vóór de eerste vraag.

1. Start de instantie (terminal 1). De sleutel wordt zonder echo ingelezen, dus niet in de shellgeschiedenis;
   `CHAT_USERS` is een lokaal wegwerpaccount voor de evals, geen geheim van een omgeving. Met `CHAT_USERS` weigert de
   app te starten zonder `CHAT_SECRET`; de regel hieronder maakt daarvoor een willekeurige wegwerpwaarde die alleen in
   deze shell bestaat, geen sleutel van een omgeving. Voor Sonnet zijn ook
   `AZURE_AI_API_KEY` en `AZURE_AI_API_BASE` nodig, op dezelfde manier ingelezen; zonder die twee laat je Sonnet weg uit
   `AVAILABLE_MODELS` en `TEST_MODELS`.

    ```bash
    read -rs WILLMA_API_KEY && export WILLMA_API_KEY
    export WILLMA_BASE_URL=https://willma.surf.nl/api/v0
    export MODEL=openai/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4
    export AVAILABLE_MODELS=openai/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4,openai/openai/gpt-oss-120b,azure_ai/claude-sonnet-5-5
    export CHAT_USERS=eval:lokaal-eval CHAT_RATE_LIMIT=1000
    export CHAT_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    export APP_ENV=local DATABASE_PATH=/tmp/willma-eval.db
    uv run --frozen uvicorn server:app --host 127.0.0.1 --port 8000 2>&1 | tee /tmp/willma-eval.log
    ```

    `CHAT_RATE_LIMIT` hoger dan de standaard 30 per tien minuten, anders wacht de runner tussen de vragen.
    `APP_ENV=local` is de standaard ([Configuratie](configuratie/index.md)) en houdt de foutmeldingen naar GlitchTip uit.

2. Meet de opstarttijd (terminal 2), vóór de evals: een vraag in de chat op `http://127.0.0.1:8000` met Nemotron
   gekozen, en daarna de regel `MODELAANROEP` in het log. Het veld `open` is de tijd tot de provider antwoordde,
   inclusief wachten; de eerste aanroep van een on-demandmodel toont de opstarttijd. Het log noemt geen vraagtekst.

    ```bash
    grep -E 'MODELAANROEP|TOKENS' /tmp/willma-eval.log
    ```

3. Draai de evals (terminal 2):

    ```bash
    npm ci --prefer-offline --ignore-scripts
    curl -s http://127.0.0.1:8000/version
    EVAL_BASE_URL=http://127.0.0.1:8000 EVAL_USERNAME=eval EVAL_PASSWORD=lokaal-eval \
      TEST_MODELS=openai/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4,openai/openai/gpt-oss-120b,azure_ai/claude-sonnet-5-5 \
      TEST_REPEATS=3 \
      npx playwright test real-questions rapport-bijsturing --config=playwright.eval.config.js
    ```

    De uitslag staat in `eval_results/`: `slagingspercentage-<datum>.json` en `kritiek-<datum>.json`. Elke beurt is
    een modelaanroep; drie modellen keer drie herhalingen is een veelvoud van een gewone run.

4. Zet de uitslag in een tabel, naar een eigen bestand zodat `docs/betrouwbaarheid.md` (de pagina van de releases)
   niet verandert. Het script wil een versie `X.Y.Z` en de volledige commit van 40 tekens. Een lokale instantie meldt in
   `/version` een ontwikkellabel (`X.Y.Z+dev…`) en een korte commit, of `onbekend`; neem daarom de versie uit
   `pyproject.toml` zonder `+dev` en de commit van de werkboom waaruit de instantie draait:

    ```bash
    uv run --frozen --no-sync python scripts/betrouwbaarheid.py \
      --slagingspercentage eval_results/slagingspercentage-<datum>.json \
      --versie <X.Y.Z uit pyproject.toml> --commit "$(git rev-parse HEAD)" \
      --pagina /tmp/willma-betrouwbaarheid.md
    ```

In CI kan dezelfde job tegen een tijdelijke instantie draaien met de CI-variabelen `EVAL_BASE_URL`, `EVAL_USERNAME`
en `EVAL_PASSWORD` (masked) en `TEST_MODELS` en `TEST_REPEATS` bij een handmatige pipeline. De Willma-sleutel hoort
dan bij die instantie, niet bij de eval-job: de runner praat alleen met de app.

### c. Wat vast te leggen

| Meting | Bron |
|---|---|
| goede toolaanroepen | het slagingspercentage per model en vraag; de asserties op toolaanroepen met argumenten (`must_call`, `tests/e2e/toolasserties.js`) |
| fouten | de gefaalde beurten per model in `slagingspercentage-<datum>.json` en de kritieke set in `kritiek-<datum>.json` |
| tokens per vraag | de regel `TOKENS` per run: `invoer`, `uitvoer`, `cache_gelezen`, `cache_geschreven`, `aanroepen`; gemiddeld per model |
| kosten per vraag | tokens per vraag maal de bevestigde prijs, en de tokenbudget-equivalenten (zie Kosten) |
| opstart- en wachttijd | `open` in de eerste `MODELAANROEP` na een tijd zonder gebruik, en de mediaan daarna |
| gesloten selectieschema | of het model codes kiest binnen het schema van [ADR-006](architecture-decisions.md) en niet faalt op een schemafout |
| `run_analysis` | of een vraag die rekenen vraagt de analysetool aanroept met geldige invoer |
| meerdere tools na elkaar | zoeken, laden en rekenen in één beurt, zonder dat het stappenbudget op raakt |
| gestructureerde uitvoer | of het rapport (rapport-bijsturing) als geldige JSON terugkomt |

Onzeker: of Willma voor een on-demandmodel tijdens het opstarten een fout of een trage eerste respons geeft. Een fout
toont zich als een gefaalde beurt met een fouttype in `MODELAANROEP`; noteer die apart, niet als toolfout.

## Vergelijkingstabel

| Model | Goede toolaanroepen | Fouten | Kosten per vraag |
|---|---|---|---|
| `openai/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4` | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig |
| `openai/openai/gpt-oss-120b` | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig |
| `azure_ai/claude-sonnet-5-5` (huidig) | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig | niet gemeten: heeft een Willma-sleutel nodig |

## Aanbeveling

**Voorlopig: alleen als optie in `AVAILABLE_MODELS` na een meting, niet als standaard.** `MODEL` en
`AVAILABLE_MODELS` blijven in alle omgevingen ongewijzigd tot de meting er is.

Wat de aanbeveling verandert:

| Uitkomst | Gevolg |
|---|---|
| De toolaanroepen falen op de controles (selectieschema, `run_analysis`, meerdere tools, rapport-JSON) | niet gebruiken |
| Het model slaagt en is goedkoper bij een gelijk slagingspercentage | als optie in `AVAILABLE_MODELS` op playground |
| Verwerkersafspraken, regio, bewaren en training zijn niet bevestigd door SURF | geen gebruik met echte gebruikersdata, ook niet als optie |
