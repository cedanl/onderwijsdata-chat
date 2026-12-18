---
icon: lucide/arrow-up-right
---

# Promoten naar playground

De ladder heeft twee sporten: **test** en **playground**. `development` volgt net als test elke main-build (open
range `>=0.0.1-0.0` in `manifests/development/helmrelease.yaml`), maar is geen sport: er is geen bereikbare URL en
niemand promoveert ernaartoe. `production` doet niet mee (nog niet uitrolbaar), en `staging-otc` en `production-otc` staan ook niet op deze ladder (nog niet uitgerold); hun pins en de rest van de omgevingen staan in `manifests/README.md`.

| Omgeving | Beweegt wanneer | Pin in `helmrelease.yaml` |
|---|---|---|
| `test` | elke push naar `main`, vanzelf | open range `>=0.0.1-0.0` |
| `playground` | alleen door jouw promotie-MR | vaste release `"X.Y.Z"` |

Eerst zie je een wijziging op test; pas als jij het goed vindt, promoveer je naar
playground. Een tag deployt zelf niets: de pin is de deploy. Renovate werkt de pins in `manifests/` niet bij (een
`enabled: false`-regel in `renovate.json`): alleen een promotie-MR verandert ze.

## Release maken

0. **Vóór de tag**, in de laatste MR naar `main`:
   - `version` in `pyproject.toml` (en `uv lock`) en `CITATION.cff` (`version`, `date-released`) op de nieuwe release;
   - `uv run python scripts/changelog.py X.Y.Z` zet de changelog-fragmenten uit `changelog.d/` onder de kop
     `## X.Y.Z — <datum>` in `CHANGELOG.md`, direct onder "Niet uitgebracht", en verwijdert ze. Items die nog
     onder "Niet uitgebracht" staan, komen onder de fragmenten mee. Draai het eerst met `--droog`: dat toont de nieuwe
     versiesectie en schrijft niets. Die sectie (of daarna `git diff <vorige tag>..X.Y.Z -- CHANGELOG.md`) is de bron
     voor de release-omschrijving op GitHub (stap 3). De kopzin van `CHANGELOG.md` noemt de nieuwe laatste tag;
   - groen of bewust geaccepteerd: `bron:ping` (`scripts/bronping.py`), `scripts/ijkwaarden.py`, `audit:python` en
     `audit:npm` in de pipeline;
   - een recente `eval:bronwaarheid`-run: de uitslag van de bronwaarheid-evals tegen test. De job is
     informatief (`allow_failure`) en blokkeert dus niets; deze stap is de enige borging. Start hem met "Run pipeline"
     op `main` (de job staat dan op handmatig en vraagt de CI-variabelen `EVAL_BASE_URL`, `EVAL_USERNAME` en
     `EVAL_PASSWORD`); het slagingspercentage per model en vraag staat in het artifact
     `eval_results/slagingspercentage-<datum>.json` (90 dagen bewaard). Zet het totaal in de beschrijving van die laatste
     MR (of, bij een promotie van een bestaande release, van de promotie-MR). Zet er de regel
     `kritiek …: N van M gehaald; rood: …` uit de joblog bij. Kritiek zijn de ijk-cases, de weigeringen en het
     vaste paar kritieke vragen (`expected.kritiek` in `tests/e2e/evaluations.json`):
     - een weigering moet in elke herhaling slagen;
     - een andere kritieke vraag in een meerderheid (2 van 3 bij `TEST_REPEATS=3`).

     De details per vraag, met de reden van elke mislukte run, staan in `eval_results/kritiek-<datum>.json`. Is er een
     kritieke vraag rood, dan wacht de promotie. Of de MR zegt waarom ze toch doorgaat.

     De job stopt zelf: een waakhond (`EVAL_WATCHDOG_S`, standaard 9000 s) laat een run die vastloopt falen, met zijn
     artifacts, en de job heeft een `timeout:` van 3 h. Met `EVAL_GREP=<patroon>` draait een pipeline alleen de tests
     waarvan de titel op het patroon past, bijvoorbeeld de tests die een afgebroken run niet haalde. Zo'n deelrun toont
     in `kritiek-<datum>.json` elke kritieke vraag die hij niet draaide als "niet gedraaid" (rood): het kritieke
     oordeel voor de promotie komt uit een volledige run (`tests/ijkwaarden/README.md`).

     Zet de uitslag daarna op de docs-site: draai met de versie en de volledige commit van de gemeten build
     (`curl https://<test-url>/version`)

     ```bash
     uv run python scripts/betrouwbaarheid.py --versie X.Y.Z --commit <volledige commit> \
       --slagingspercentage eval_results/slagingspercentage-<datum>.json
     ```

     en neem `docs/betrouwbaarheid.md` mee in die laatste MR. Het script leest `kritiek-<datum>.json` uit dezelfde map,
     zet er een rij en een sectie per vraag bij en laat oudere releases staan. Ook een slechte score gaat erin.
1. Wacht tot de pipeline van `main` groen is. Zonder groene pipeline publiceert
   `version:promote` geen chart.
2. Tag kaal, **zonder `v`**: SDP matcht `^[0-9]+\.` op de ref-naam, dus `v2.1.0`
   is onzichtbaar (geen basis voor het versienummer, geen chart).

   ```bash
   git checkout main && git pull
   git tag X.Y.Z && git push origin X.Y.Z
   ```
3. De tag-pipeline publiceert de schone chart `X.Y.Z` en `sync:github` spiegelt
   de tag naar GitHub. Maak daar daarna de GitHub-release.

## Naar playground promoveren

```bash
git checkout main && git pull
git checkout -b chore/promote-playground
uv run python scripts/promotie.py promote              # nieuwste release-tag
uv run python scripts/promotie.py promote --version X.Y.Z   # of een specifieke
git commit -am "chore: promote playground to X.Y.Z"
git push -u origin chore/promote-playground
glab mr create --fill
```

Het diff is twee regels: de pin en `IMAGE_TAG` in `.env.example`, de release die `docker-compose.yml` draait
(`tests/test_env_example.py` eist dat ze gelijk zijn). Na de merge pakt Flux de pin binnen ~1 minuut op.

Brengt de promotie een bron voor het eerst naar playground, dan kan de licentie een melding vragen:

- [ ] **Studiekeuzedatabase (LCSK):** de eerste release na 2.8.0 zet hem op playground aan (de sleutel staat al
  in `manifests/playground`): de tool `get_studiekeuze`, de suggestievragen in de categorie Studiekeuze en het
  dashboard Opleidingen. Stuur binnen drie weken na de merge een link of pdf naar info@lcsk.nl (art. 4.6 van de
  Algemene Leveringsvoorwaarden Data v25.1, zie
  `docs/databronnen.md` in de repository) en
  zet in de promotie-MR wie dat doet. `promotie.py promote` toont deze melding zelf bij die promotie
  (`LAATSTE_ZONDER_SKDB`).

Controleer daarna of het cluster echt is verplaatst:

```bash
kubectl --context playground get helmrelease onderwijsdata-chat \
  -n services-onderwijsdata-chat \
  -o jsonpath='{.spec.chart.spec.version} -> {.status.history[0].chartVersion}'
curl https://<playground-url>/version   # "version" = release-tag (zonder "+dev"), "commit" = gebouwde commit
```

Leg het vast met een marker; die start geen pipeline:

```bash
uv run python scripts/promotie.py mark
git push origin env/playground/X.Y.Z
```

## De poort in CI

`env:promotion-ladder` draait op MR's en `main` en faalt wanneer:

- `test` geen open range meer heeft;
- `playground` geen vaste `X.Y.Z` pint (een range of rc-build);
- de gepinde release-tag niet op de remote bestaat (de chart bestaat dan ook niet).

## Bevriezing tijdens de overgang naar onderwijsbronnen (afgerond)

Besluit 04-11: de bronpakketten `riodata` en `onderwijsdata` gingen op in één pakket `onderwijsbronnen`
(in de vorige stappen), met het ID-contract `bron:id` eerst achter de vlag `BRON_ID_CONTRACT`. Besluit 05-11
verving de bevriezing: geen aparte release vooraf en geen schaduwperiode; release 2.7.0 ging
met `BRON_ID_CONTRACT: "aan"` naar test en playground.

Afgerond: de vlag, de oude herleiding en de shims `riodata`/`onderwijsdata` zijn weg, en met de promotie naar
2.8.0 ook `BRON_ID_CONTRACT` uit `manifests/playground/values.yaml`. Een terugval gaat via de pin, niet via een vlag.
Terug naar 2.7.0 vraagt dan de vlag (`BRON_ID_CONTRACT: "aan"`) weer in de manifests: 2.7.0 leest hem nog en valt
zonder op het oude pad (`uit`).

## Jaarlijks

Loop eens per jaar [Operatie](operatie.md), [Uitrol naar SDP](deployment.md), `manifests/README.md` en
[Testomgeving](test-environment.md) na tegen de manifests en het cluster (replica's, resources, ingress, ladder).
Ze liepen eerder een jaar achter.

Rond 1 september: lees de tabel met het wettelijk collegegeld (`tools/collegegeld.py`) na tegen artikel 9 van
de [Regeling financiën hoger onderwijs](https://wetten.overheid.nl/BWBR0024005), in de geldende versie en in een
aangekondigde wijziging (`https://wetten.overheid.nl/BWBR0024005/<datum>`). Voeg het nieuwe studiejaar toe met zijn
versie en ophaaldatum, zet de ophaaldatum van de nagelezen jaren bij, en werk de tabel in
`docs/databronnen.md` en `tests/test_collegegeld.py` mee bij. Neem alleen bedragen op die in de wettekst
staan. `bron:ping` wordt rood zodra het lopende studiejaar ontbreekt.

## Nooit

- Playground niet terugzetten op een range: dan volgt het weer elke main-build.
- Niet pinnen op `2.0.0`: die tag heeft geen chart. `promotie.py promote` weigert hem.
- Geen `v`-prefix op release-tags.
- Niet taggen voordat `main` groen is.
