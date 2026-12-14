---
icon: lucide/repeat
---

# Reproduceerbare analyses

## Waarom dit belangrijk is

Onderzoeksinstellingen moeten kunnen aantonen HOE zij tot hun bevindingen zijn gekomen. Een getal zonder code is niet controleerbaar. Dit systeem genereert automatisch het Python-script dat onder de motorkap draait — zodat:

- **Auditeurs** je analyse kunnen nazien
- **Collega's** je bevindingen kunnen reproduceren  
- **Toekomstige onderzoekers** exact kunnen zien wat je hebt gedaan
- **Je** niet hoeft te onthouden welke filters je hebt gebruikt

## Hoe het werkt

### 1. Stel een vraag
```
"Hoeveel eerstejaars had het hbo in 2024/25, per type opleiding?"
```

### 2. De app gebruikt tools

Achter de schermen roept de app functies aan, bijvoorbeeld:
- `get_duo_data` — laadt het DUO-bestand met eerstejaars hbo (`p02ho1ejrs`, bestand 0)
- `query_data` — filtert op `STUDIEJAAR` 2024 en telt `AANTAL_EERSTEJAARS_INGESCHREVENEN` op per `TYPE_HOGER_ONDERWIJS`

### 3. De code per stap

Een laad- of bewerkingsstap krijgt een Python-snippet (`tools/snippet.py`); niet elke stap heeft code, zoals het doorzoeken van de catalogus. Met de instelling "Geavanceerd" (in
Instellingen) staat die in de chat bij de stap, onder "Redenering". "Exporteer gesprek" zet het hele gesprek in één
bestand (`frontend/src/conversationExport.js`). Zonder Geavanceerd toont de kaart de stappen zonder code en
is de export een Markdown-bestand zonder code. Met Geavanceerd kies je Markdown (de standaard) of een Jupyter-notebook.
In het Markdown-bestand staan per antwoord de stappen, elk met zijn snippet als `python`-codeblok. Een grafiek staat
er met haar titel en daaronder dezelfde beschrijving als de toegankelijke naam in de chat (soort, assen, eerste en
laatste waarde); zonder titel alleen die beschrijving. Het notebook (`.ipynb`, nbformat 4) open je in Jupyter, VS Code, Hex of Deepnote en draai
je van boven naar beneden:

```text
[markdown] # <de eerste vraag>               titel en exportdatum
[code]     # Gemaakt met onderwijsbronnen …   één installcel: de versiekop van de snippets en
           %pip install "onderwijsbronnen[analyse] @ git+…@<commit>…" plotly
[markdown] ## Vraag 1 … ### Antwoord …       vraag, antwoord, bronnen, meldingen en Herkomst, zoals in Markdown
[markdown] Stap 1, "Catalogus doorzocht", heeft geen code: voor die stap maakt de app geen code om zelf na te rekenen.
[code]     # Stap 2: Data gefilterd           de snippet van de stap, zonder de versiekop
           import pandas as pd …
```

Mislukte stappen en foutmeldingen gaan alleen mee met "Mislukte stappen en foutmeldingen"; een ingetrokken antwoord
staat alleen als citaat in de markdowncel, nooit als code. In Markdown kopieer je de code van de stap die je wilt
herhalen, in het notebook draai je de cellen. Draaien geeft niet altijd hetzelfde
getal: een bron kan sinds de export nieuwe of herziene cijfers hebben; de regel Dataversie onder Herkomst zegt waarmee
de app rekende. `tests/test_notebook_export.py` draait een geëxporteerd notebook in een kernel tegen een bevroren kopie
van het DUO-bestand.

Vraag je in de chat om de code ("Geef de code om dit zelf na te rekenen"), dan zet de app de snippet van de laatste
datastap van het gesprek onder het antwoord, onder de kop **Code**: dezelfde tekst als bij de stap. Het model schrijft
geen eigen script; dat las eerder een verzonnen CSV-bestand in (`agent/codeverzoek.py`). Heeft de laatste
datastap geen snippet (collegegeld, een Inspectie-oordeel, mbo-indicatoren, accreditatie, een instelling uit RIO), dan
zegt een vaste zin dat er voor die stap geen code is, in plaats van de code van een eerdere stap te tonen; in een
heropend gesprek zonder nieuwe datastap verwijst die zin naar "Bekijk code" bij het eerdere antwoord, met de
instelling "Geavanceerd" erbij: zonder die instelling staat die knop er niet. Alleen een
verzoek om programmacode telt: een vraag naar een CROHO-, BRIN-, ISCED- of opleidingscode, naar "de code van" een
instelling of naar Python-cursussen niet.

Dit is de snippet die de app voor de `query_data`-stap hierboven maakt; de commentaarkop over de databewerking en de
pakketversies is weggelaten:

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
_kolom = df["STUDIEJAAR"].astype(str)
_exact = _kolom.str.lower().isin(["2024"])
df = df[_exact] if _exact.any() else df[_kolom.str.isdigit() & _kolom.str.lstrip("0").replace("", "0").isin(["2024"])]
group_by = ["TYPE_HOGER_ONDERWIJS"]
for kolom in ["AANTAL_EERSTEJAARS_INGESCHREVENEN"]:
    df[kolom] = pd.to_numeric(df[kolom], errors="coerce")
df = (
    df.groupby(group_by, dropna=False)
    .agg({"AANTAL_EERSTEJAARS_INGESCHREVENEN": lambda s: s.sum(min_count=1)})
    .reset_index()
)
print(df)
```

### 4. Jij voert het uit

Zet de code in een bestand, bijvoorbeeld `analyse.py`, en draai het:
```bash
python analyse.py
```

Resultaat, gedraaid op 1 november 2026 tegen het DUO-bestand met versie van 08-04-2026:
```
  TYPE_HOGER_ONDERWIJS  AANTAL_EERSTEJAARS_INGESCHREVENEN
0     associate degree                             6839.0
1             bachelor                            83013.0
```

Dezelfde getallen gaf `query_data` in de app voor die selectie. Vervangt DUO het bestand, dan kan de uitkomst
verschuiven; de bestandsversie en de md5 laten dat zien (zie "Is het dezelfde data?" hieronder). Beide totalen zijn een
ondergrens: in die selectie vallen onderdrukte cellen (-1).

## Tools die snippets genereren

| Tool | Wat het genereert |
|------|------------------|
| `query_data` | Laadstap van de bron + filters + aggregatie |
| `get_duo_data` | `duo.load()` call + resource |
| `get_cbs_data` | `onderwijsbronnen.cbs.data()` call + filters + labels |
| `get_rio_data` | `onderwijsbronnen.rio.fetch()` call + filters |
| `compute_kpi` | KPI-formule (sum, mean, delta, %, ook de grootste daling of stijging: `max_drop`, `max_rise`) |
| `run_analysis` | Laadstap van elke gelezen tabel + het script, met `print(result)` |
| `create_plot` | Plotly visualisatie |
| `create_choropleth_map` | Geografische kaart |

## Zelfstandig draaien

Een snippet begint altijd met de echte laadstap van zijn bron (bron-ID, resource en filters) via het publieke pakket `onderwijsbronnen` (`onderwijsbronnen.cbs`, `.duo`, `.rio`, `.uwv`, `.roa`, `.unl`; eerder de pakketten `onderwijsdata` en `riodata`). Het gebruikt dus nooit iets dat alleen in de app bestaat. Voor DUO-data met een `STUDIEJAAR` voegt de snippet ook `STUDIEJAAR_LABEL` toe (2021 → 2021/2022), zoals de app dat doet.

De laadstap is de aanroep die de app deed, niet de ruwe argumenten van het model: bij DUO de index van het bestand dat de app koos (ook bij een bestandsnaam, een resource-ID, `"4"` of geen resource), de dataset-ID in de spelling van de catalogus (`duo:p01hoinges` en `P01HOINGES` worden `p01hoinges`), bij CBS de `$select` met de dimensies erbij en bij RIO de peildag. Voor CBS voegt de snippet daarna `<dimensie>_label` en `Periodestatus` toe met `onderwijsbronnen.cbs.met_labels`, dezelfde functie als de app, zodat een filter of berekening op een label ook buiten de app draait. Het enige bedoelde verschil is de paginagrens van CBS: de app vraagt hoogstens een pagina rijen, de snippet de hele selectie, met bovenaan een opmerking als de app afkapte.

Ook waar de app na het laden zelf rekent, roept de snippet dezelfde pakketfunctie aan als de app, in plaats van de rekenstappen als losse code te herhalen: bij de openstaande vacatures van CBS (83599NED) `openstaande_tabel` en `openstaande_vacatures`, bij de ontstane vacatures (85081NED) `ontstane_tabel` en `ontstane_vacatures` (beide uit `onderwijsbronnen.cbs`, op de antwoorden van de CBS-client), en bij het WOPI-personeel `unl.personeel_per_jaar` op `unl.load`, na de selectie van jaar of reeks en instelling. De KPI-snippet rekent elke maat van `compute_kpi` na, ook `max_drop` en `max_rise` (de grootste stap tussen twee opeenvolgende waarden, met `s.diff()`). `tests/test_snippet_pariteit.py` draait per variant de tool van de app en de snippet op bevroren data en vergelijkt de tabellen exact: waarden, kolommen, dtypes en lege cellen. `tests/test_snippet_equivalentie.py` bewaakt dit per tool: het zet de app-tool en de snippet aan het werk op dezelfde invoer, met een opnemer op de laders van `onderwijsbronnen`, en vergelijkt de aanroepen. Een nieuwe tool zonder zo'n geval maakt die test rood.

Boven de code staan twee commentaarregels met de pakketversie waarmee de snippet is gemaakt (`onderwijsbronnen`, en de appversie als die bekend is) en een `pip install` die precies die code ophaalt. Het pakket staat in deze repo (`packages/`) en niet op PyPI, dus de regel installeert het uit een subdirectory van de publieke GitHub-spiegel, op de volledige commit waaruit de app is gebouwd:

```text
# Gemaakt met onderwijsbronnen 0.8.0, app 2.6.0, commit 7d3488aa.
# Dezelfde versies installeren: pip install "onderwijsbronnen @ git+https://github.com/cedanl/onderwijsdata-chat@7d3488aa0da386a087f6363b3f2ffa40049f604b#subdirectory=packages/onderwijsbronnen"
```

Wie de snippet later draait, installeert dus wat de app toen gebruikte, niet wat dan actueel is. De versienummers komen uit het geïnstalleerde pakket en de commit uit het image (`GIT_COMMIT`, hetzelfde als `commit` in `/version`, dat hem per pakket noemt), dus een versiebump verandert de regels vanzelf. Kent de omgeving haar commit niet (lokaal, zonder build-arg), dan zegt de kop "Commit onbekend, dus de nieuwste versie installeren" en laat de regel de revisie weg: geen schijnzekerheid. Een commit die niet op `main` staat (een MR-build) bestaat niet op de spiegel; snippets uit test en playground wel. Snippets van vóór de verhuizing naar de monorepo noemen `git+https://github.com/cedanl/<pakket>-onderwijsdata@<commit>`; die blijven installeren zolang de oude repo's bestaan (gearchiveerd, niet verwijderd). Oudere snippets importeren `riodata` of `onderwijsdata` en installeren `#subdirectory=packages/riodata` of `packages/onderwijsdata` op hun eigen commit; die commit heeft die mappen nog, dus ook zij blijven werken. Nog oudere snippets hebben geen kop; ze horen bij de oude repo's (`pip install git+https://github.com/cedanl/rio-onderwijsdata.git`, `…/cbs-onderwijsdata.git`). Het huidige pakket `onderwijsbronnen` kent de oude namen niet meer: draai een oude snippet tegen zijn eigen installatie, of vervang de importregel (`from onderwijsbronnen import duo`, `from onderwijsbronnen.cbs import data`). `tests/test_bron_id_vormen.py` toont met `-m live` dat elke opgeslagen importregel tegen zijn eigen installatie draait.

Is de data het resultaat van een eerdere stap (een selectie, een vaste maat of een eigen berekening), dan herhaalt de snippet de stappen van die ouder uit het recept dat de sessie bewaart: eerst de laadstap van de bron, dan de filters, kolommen en aggregaties, of het script van de berekening, gevolgd door `df = pd.DataFrame(result)` als overgang naar de volgende stap. Zo ontstaat `df` binnen één snippet en draait de code opnieuw tegen actuele data, hoeveel rijen het resultaat ook heeft. Het script van een eigen berekening kent alleen het geheugen van de sessie die haar maakte; de database bewaart geen script. Zonder bekend recept of script — na een herstart — blijft alleen een kopie van de rijen over, tot 200 rijen, met een opmerking dat die waarden niet meegroeien met de bron. Bij meer rijen laadt de snippet de hele bron met een `# NB:` dat de uitkomst kan afwijken van wat de app toonde. Is voor een key geen laadstap bekend, dan zegt de snippet dat in een opmerking.

Leest een eigen berekening meer tabellen, naast `df` of zonder `data_key` met `store_get('key')`, dan laadt de snippet elke gelezen tabel: hij definieert een eigen `store_get` met per key de laadstap uit zijn recept, zoals hierboven. Heeft een gelezen key geen recept of laadstap, dan stopt het script bij die aanroep met een `SystemExit` die de key noemt, in plaats van een `NameError` op `store_get`. De snippet van de berekening zelf eindigt met `print(result)`; in een keten, waar de uitkomst de tabel van de volgende stap is, niet.

## Is het dezelfde data? Peildag, bestandsversie en hash

Een snippet laadt de bron opnieuw, dus de data kan intussen zijn veranderd. Twee dingen laten dat zien:

- **RIO is een levend register** met tijdreizen via `datumGeldigOp`. De app zet voor elke resource die dat filter kent de dag van de aanroep zelf (dezelfde rijen als zonder filter, gemeten op elf resources), en de snippet herhaalt die dag: `fetch("erkenningen", **{'type': 'BEVOEGD_GEZAG', 'datumGeldigOp': '2026-10-26', …})` geeft dezelfde stand, ook als het register veranderd is. Het manifest en de bronregel noemen de dag ("stand van 26-10-2026"). Een eigen `datumGeldigOp` van de gebruiker blijft staan. Een resource zonder dat filter krijgt in de snippet een opmerking dat de uitkomst kan afwijken.
- **Een inhoudshash van de brontabel** voor CBS en RIO: het manifest noemt per dataset `inhoudshash`, de logregel `GEPUBLICEERD` noemt hem bij de bronkey en de CSV-export zet hem in de kop, bij een tabel en bij een grafiek of kaart (`tools/exportnoten.py`). Het is de eerste 12 tekens van de sha256 van de CSV-vorm van de geladen tabel (`df.to_csv(index=False)`), te narekenen met `hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()[:12]`. Alleen de brontabel, niet de selecties erop: die volgen uit bron plus stappen. UWV en ROA zijn momentopnamen met een peilmoment.
- **DUO levert een bestandsversie en een md5**. `onderwijsbronnen.duo` (vanaf riodata 0.7.0) neemt uit CKAN over wanneer DUO het bestand verving en zet de md5 van de geladen bytes in `df.attrs["bron"]`. De bronregel en het manifest noemen de versie ("versie van 10-07-2026", de dag in UTC zoals DUO hem geeft). Loopt die datum achter op het pakket (`metadata_modified` van `package_show` is later, zoals bij `gediplomeerde-mbo-studenten`: bestand 05-02-2025 met de kolommen 2025, pakket 02-02-2026), dan is de dag van `metadata_modified` de versie; een wijziging van alleen de metadata van het pakket maakt de versie dan ook nieuwer (`tools/bestandsversie.py`). Voor `gediplomeerde-mbo-studenten` noemen de bronregel en het manifest niet de versie maar de peildatum van het nieuwste geladen diplomajaar ("peildatum 1 oktober 2025", met de kolommen tot en met `DIPMAN2025`; domeinregel `mbo-diplomakolom-jaar`); de md5 en `last_modified` blijven. Zonder `DIP…`-kolom geldt de versie. Het manifest (`bronhash`, en in `bronbestanden` per md5 de resource, het bestand en zijn versie; de regel Dataversie van het rapport noemt ze zo per bestand), de logregel `GEPUBLICEERD` en de CSV-kop (tabel, grafiek en kaart) noemen de md5. Die is gelijk aan de `hash` die DUO bij het bestand vermeldt (`resource_show`, gemeten op `p01hoinges`), en je rekent hem na met `md5sum` op een download van het bestand. Een DUO-bestand dat als datastore-dump wordt geleverd (15 van de 288) heeft geen versie: dan staat alleen de md5 er. Kiest een vaste maat per jaar haar bestand (`get_maat`, per instelling en jaar het minst onderdrukte bestand), dan noemt de CSV-kop elk gebruikt bestand: per bestand een bronregel met resource en versie, een regel `md5 van het DUO-bestand (<dataset>, resource <n>): …`, en in de selectieregel van de bestandskeuze per schooljaar het bestand met zijn resource en md5 ("2022/23 uit '…' (resource 0, md5 …)"). Met die bestanden en het filter op de instelling in de kop reken je elk jaar na. Kiest elk jaar hetzelfde bestand, dan blijft het één bronregel.
- **Een koppeling noemt elke bron**. Las een eigen berekening meer tabellen (`df` en `store_get`), dan is de kop van haar CSV, en van elke grafiek of selectie die eruit voortkomt, de unie van hun herkomst: elke bronregel één keer, met de stappen die erop volgden en daarna de berekening, en per brontabel de inhoudshash of md5 met de dataset erbij. Een koppeling van de Studiekeuzedatabase met DUO draagt zo altijd de verplichte zin, versie en link van LCSK, in welke volgorde het script de tabellen ook las. Eén functie maakt die regels voor tabel, grafiek en kaart (`tools/exportnoten.py`). De berekening is zo oud als haar oudste bron en onvolledig als één bron dat is.
- **De Studiekeuzedatabase: versie, exportdatum, laaddatum en sha256**. LCSK levert één ZIP met de export van vandaag. De app legt per lading de versie en exportdatum (uit de bestandsnaam), de laaddatum en de sha256 van het ZIP-bestand vast. De bronregel noemt versie, exportdatum en laaddatum, onder het antwoord ook de eerste twaalf tekens van de sha256; het manifest (`bronhash`), de logregel `GEPUBLICEERD` en de CSV-kop noemen de volle sha256, na te rekenen met `sha256sum` op hetzelfde bestand. De snippet leest de export van vandaag, noemt in zijn kop de lading van de app en print een waarschuwing als de hash anders is. Een export van een eerdere dag haalt hij niet op: LCSK biedt die niet aan, en de data mag niet in de repo (leveringsvoorwaarden). Of de snippet een bestand mag lezen dat de gebruiker zelf bewaarde, is een open besluit.
- **De herkomst staat vast bij het afleiden**. Een selectie, vaste maat of eigen berekening legt in haar meta de keten vast waar ze op rust: per ouder, brontabel en tussenstap de meta zoals die toen was (dataset, versie of peilmoment met de LCSK-zin en link, afronding, md5) en per brontabel de inhoudshash (`tools/store.py`, `KeyMeta.keten`). Gooit de store een bron weg terwijl de afgeleide key blijft (boven `STORE_MAX_MB`), dan noemt haar CSV-kop die bron toch, met dezelfde regels. Laadt de app de bron later opnieuw met een nieuwere stand, dan blijft de kop van de afgeleide key de stand noemen waaruit ze berekend is. Na een herstart zet het recept een selectie opnieuw op haar herladen ouder, en die legt de keten dan opnieuw vast.
- **"Herhaal deze analyse" zet de stand van nu naast die van toen**. Met de instelling "Geavanceerd" staat onder
  een data-antwoord met een CBS-tabel de knop **Herhaal deze analyse**. Die haalt de CBS-tabellen achter dat antwoord
  opnieuw op, uit het recept van de gebruiker en langs dezelfde laadtool, scopegrens en meldingen als het herladen na een
  herstart, maar buiten de store: het antwoord en ieder ander die op die data rust, houden de data van toen. Per tabel
  vergelijkt de app alleen getallen en bronversie: de numerieke cellen per rij (herkend aan haar dimensies, met het
  eerste verschil en het aantal), de dag waarop CBS de tabel bijwerkte (`bijgewerkt_op`, uit `TableInfos.Modified`) en
  de inhoudshash hierboven. Gelijke versie en gelijke hash is "ongewijzigd"; anders zegt de regel bijvoorbeeld "Bron
  bijgewerkt op 15-06-2026; cijfer verschilt: 367.960 → 369.120 (…); versie van 14-04-2026 → 15-06-2026". De modeltekst
  wordt nooit vergeleken en er wordt geen model aangeroepen; de herhaling staat als tak onder het antwoord, vervangt
  niets en wordt niet bewaard. "Toen" is de tabel die de app nog in het geheugen heeft, als die niet later is opgehaald
  dan het antwoord af was; na een herstart, de bovengrens of de termijn van een dag is die stand weg en toont de
  regel alleen de stand van nu. Een eigen berekening (`run_analysis`) en een koppeling gaan niet opnieuw (geen script); de tabel waar ze op rekenden wel. Dit is een prototype voor CBS: DUO (bestandsversie en md5) en RIO
  (`datumGeldigOp`) volgen in een eigen issue. Het eindpunt (`POST /api/conversations/{id}/antwoorden/{hash}/herhaal`)
  staat in de [API-referentie](api.md#persistentie).

## De kop van een CSV: '#'-regels en de kolom ondergrens

Elke CSV uit de app (de data-CSV onder een antwoord, de CSV bij een grafiek of kaart en de geciteerde cijfers) begint
met regels die met `#` beginnen; `pandas.read_csv(bestand, sep=";", comment="#")` slaat ze over en leest de tabel
ongewijzigd. Bovenaan staat het voorbehoud van het antwoord, zoals onder het antwoord in de app:

```text
# Uitgangspunt: Hogeschool Utrecht (25DW), voltijd en deeltijd.
# Niet meegeteld: masterstudenten en extraneï.
# Bron en definitie: …
# Let op: …
# Wat is gecontroleerd: 2 getallen tegen de opgehaalde data gelegd. … Niet gecontroleerd: …
```

Leunt een antwoord op meer tabellen, dan staan onder het antwoord eerst de tabellen waar de getallen van het
antwoord uit komen, als "Tabel 1 als CSV", "Tabel 2 als CSV", in de volgorde waarin de tekst ze voor het eerst
citeert. Daarna de tabellen die het antwoord niet citeert, bijvoorbeeld de selectie die een eigen berekening las, als
"Tussenstap 1 als CSV (niet in het antwoord)". De CSV van zo'n tussenstap begint met één regel extra, boven het
voorbehoud:

```text
# Tussenstap: de getallen in deze tabel staan niet in het antwoord. Het Uitgangspunt hieronder hoort bij het antwoord.
```

Citeert geen getal een van de tabellen, dan heten ze allemaal "Tabel N als CSV", in de volgorde van de stappen; één
tabel heet "Download data als CSV".

Daarna de herkomst van de tabel zelf (`tools/exportnoten.py`): bron, selecties, afronding, de inhoudshash of de
md5 van het DUO-bestand, afkap en de onderdrukte cellen per kolom. Een CBS-tabel die met een selectie geladen is,
krijgt direct onder haar bronregel de regel `# selectie bij het laden: Onderwijssoort = Wetenschappelijk onderwijs
(A025297); Studierichting = Totaal (T001072); perioden 2015/16-2025/26`: elke vastgezette dimensie met label en code,
dan de perioden. Een tabel zonder vastgezette dimensie krijgt die regel niet; een selectie of berekening op de
tabel houdt hem, want hij komt uit de keten. Een vaste maat die per jaar haar DUO-bestand kiest, noemt elk gebruikt
bestand met resource, versie en md5 (zie hierboven). Een trendbreuk in een grafiek staat er als
`# Trendbreuk vanaf 2020 (CBS, …): "…"` bij, met de passage letterlijk.

Heeft de tabel onderdrukte cellen die per rij bekend zijn (DUO -1, CBS '.'; ook een groepstotaal van `query_data`),
dan krijgt ze één kolom erbij: `ondergrens`, met `ja` als er in die rij een onderdrukte cel valt (het getal is dan ten
minste zo groot) en anders `nee`. Een regel `# kolom ondergrens: …` boven de tabel zegt dat. Een tabel zonder
onderdrukte cel houdt haar kolommen zoals ze waren; is het een DUO-tabel, dan zegt de regel
`# geen ondergrens (0 onderdrukte cellen in de selectie)` dat expliciet: het totaal van de selectie is dan exact,
ook als het hele DUO-bestand elders onderdrukte cellen heeft. Die regel komt uit dezelfde bron als
wat het antwoord van een vaste maat (`get_maat`) erover zegt (`ondergrens.selectieregels`): de cellen van de selectie,
nooit die van het hele DUO-bestand. De kopregels van het voorbehoud zet de browser erboven: de server
kent de tabel, niet het antwoord.

Wat dit **niet** zegt: dat het frame ná de verwerking van de app (maskering van -1, `STUDIEJAAR_LABEL`, provincie) byte-voor-byte gelijk is aan wat de snippet maakt. Een controleregel in de snippet is een aparte stap.

## Bewijs per antwoord

Onder elk dataantwoord staat bij Export de knop **Bewijs (JSON)**. Het bestand bevat wat het antwoord al over
zijn herkomst weet, in één vorm: geen nieuwe gegevens, geen serveraanroep en geen model. De browser maakt het uit het
bericht (`frontend/src/bewijsJson.js`); een heropend gesprek geeft hetzelfde bestand, want elk veld staat in het
bewaarde gesprek. Een vast antwoord uit code zonder bronnen heeft geen bewijsbestand.

| Sleutel | Inhoud |
|---|---|
| `schema` | Altijd `onderwijsdata-chat/bewijs/1`; een andere vorm krijgt een ander nummer |
| `manifest` | Model, sampling, prompt-hash, catalogus, app-versie en dataversie per dataset, zoals onder "Herkomst" in de gespreksexport |
| `bronnen`, `bronlinks` | De bronregels onder het antwoord en hun links naar de bronpagina |
| `citaties` | Per gecontroleerd getal de maat, selectie, bron en stap |
| `controle` | Wat de controle nog vond (de regels "Let op: …") |
| `controles` | Wat de controle deed: `regel` is de regel "Wat is gecontroleerd" zoals onder het antwoord, altijd met de vaste zin over wat niet gecontroleerd is; daarnaast de tellingen uit code waar die regel op rust (`per_controle`, `getallen`, `gebonden`, `jaar_en_instelling`, `niet_gedraaid`, `ingetrokken`, `gecorrigeerd`) |
| `toolstappen` | Per geslaagde stap `name`, `arguments` en `snippet`; nooit de ruwe uitvoer van de tool |
| `vaste_maat` | Het label "Vaste maat": `maat` (de sleutel van het recept), `titel` (de leesbare naam in het label; ontbreekt bij een antwoord dat bewaard is voordat het label een titel kreeg), `teldefinitie`, `vastgelegd_in`, `vastgelegd_op` |
| `antwoord` | De antwoordtekst zoals hij er staat |

Een sleutel die niet van toepassing is, is `null`: een antwoord zonder vaste maat heeft `"vaste_maat": null`, een
oud antwoord heeft per stap `"arguments": null` en kan `"controles": null` hebben.

De regels die code onder het antwoord zet ("Andere definities", "Ter controle", "Vergelijkingsgroep") staan in
`antwoord`, want ze horen bij de tekst. Hun stappen staan in `toolstappen` na die van het model, met hun argumenten
(een andere telling als `vorm`, het bronpaar en het schooljaar), en hun getallen in `citaties`, met de stap waaruit ze
komen. Het schema blijft daarmee `onderwijsdata-chat/bewijs/1`. De selectieregel per CBS-dataset in het
Telling-blok noemt de gekozen dimensiewaarden van de laatste volledige selectie van de beurt, de selectie waarop de
getallen rusten; een afgekapte pagina (`volledig: false`) noemt ze nooit, want die rijen zijn niet de hele selectie. Een voorbeeld, ingekort:

```json
{
  "schema": "onderwijsdata-chat/bewijs/1",
  "manifest": {
    "model": "mistral/mistral-medium",
    "prompt_hash": "ab12cd34",
    "app": "3.1.0",
    "data_as_of": [{ "bron": "duo", "dataset": "p01hoinges", "bronhash": ["9f8e…"] }],
    "gemaakt_op": "25-11-2026"
  },
  "bronnen": ["DUO p01hoinges"],
  "bronlinks": { "DUO p01hoinges": "https://duo.nl/open_onderwijsdata/…" },
  "citaties": [{ "getal": "38.000", "selectie": "HU, 2024/25", "bron": "DUO p01hoinges", "vastgesteld": true }],
  "controle": null,
  "controles": {
    "regel": "Wat is gecontroleerd: 1 getal tegen de opgehaalde data gelegd. … Niet gecontroleerd: of de bron zelf klopt. …",
    "per_controle": { "ongedekte_getallen": { "gedraaid": true, "uitkomst": "ok" } },
    "getallen": 1,
    "gebonden": 1,
    "jaar_en_instelling": true,
    "niet_gedraaid": 0,
    "ingetrokken": 0,
    "gecorrigeerd": 0
  },
  "toolstappen": [
    {
      "name": "get_maat",
      "arguments": { "maat": "ingeschreven_personen_ho", "instelling": "Hogeschool Utrecht", "schooljaren": ["2024/25"] },
      "snippet": "from onderwijsbronnen import duo\n…"
    }
  ],
  "vaste_maat": {
    "maat": "ingeschreven_personen_ho",
    "titel": "ingeschreven personen per hbo- of wo-instelling",
    "teldefinitie": "personen: hoofdinschrijvingen op 1 oktober, elke persoon één keer in het hele ho (DUO p01hoinges)",
    "vastgelegd_in": "#188",
    "vastgelegd_op": "2026-10-14"
  },
  "antwoord": "De HU had in 2024/25 38.000 ingeschreven personen."
}
```

Met `toolstappen[].snippet` herhaal je de stappen (zie hierboven), met `manifest.data_as_of` zie je of het dezelfde
data is.

## Een antwoord citeren

Onder de kopieerknop van een dataantwoord staat de knop **Citeer**, in de rand rechts van de tekst: hij kopieert een
kant-en-klare bronvermelding in twee lagen naar het klembord. Hij staat alleen bij een afgerond antwoord met bronnen; een vast
antwoord uit code zonder bronnen heeft hem niet. Zonder klembord (een pagina zonder https) zegt de knop "Kopiëren
mislukt", zoals de kopieerknop.

- **Laag 1, de bronnen.** Per bron één regel: de bronregel onder het antwoord (dataset met ID, versie, opgehaald op),
  aangevuld uit het manifest van het antwoord. Een DUO-bestand krijgt zijn bestandsversie en md5: een bronregel
  alleen de md5 van haar eigen bestand, ook als het antwoord meer bestanden van dezelfde dataset las. Een ouder
  manifest zonder bestand per md5 noemt bij meer md5's per dataset geen md5 in de bronregel, alleen in laag 2. Een CBS- of
  RIO-tabel haar inhoudshash, en een CBS-tabel met voorlopige jaren het woord "voorlopig". Heeft de bron onder het
  antwoord een link, dan eindigt de regel op die link (alleen een http(s)-adres). Een koppeling van twee bronnen geeft
  twee regels.
- **Laag 2, de bewerking.** Eén regel: "Bewerkt met openEDUdata+ v&lt;versie&gt; (commit &lt;commit&gt;), CEDA/Npuls,
  &lt;datum van kopiëren&gt;", met de inhoudshashes en md5's erachter, en als laatste het adres van de code bij die
  commit: `https://github.com/cedanl/onderwijsdata-chat/tree/<commit>`. Versie en commit komen uit het manifest: de
  versie die het antwoord maakte. Een antwoord zonder manifest (een gesprek dat uit de database is teruggezet) noemt de
  versie van nu uit `/version` en geen commit, want de commit van nu hoeft niet die van het antwoord te zijn; het adres
  is dan dat van de repository, zonder `/tree/`. De naam is dezelfde als `title` in `CITATION.cff`, het adres
  hetzelfde als `repository-code` daar.

De tekst noemt geen adres van de app en geen gesprek. Het adres van een omgeving (test, playground) verandert en is
niet voor iedereen te openen, en een gesprek is van wie het voerde: een lezer van de bronvermelding kan er niets mee.
De bronlink en de code bij de commit zijn openbaar en blijven gelijk.

Een voorbeeld, voor een antwoord dat CBS en DUO koppelt (de CBS-bron met een link, de DUO-bron zonder):

```text
CBS · Hoger onderwijs; ingeschrevenen (85423NED), 2023/24 t/m 2025/26, cijfers 2025/26 voorlopig, bijgewerkt door CBS op 10-04-2026, opgehaald op 25-11-2026, inhoudshash 3f2a9c01be77. https://opendata.cbs.nl/statline/#/CBS/nl/dataset/85423NED/table
DUO · Ingeschrevenen hbo (p01hoinges), versie van 30-10-2026, md5 9e107d9d372bb6826bd81d3542a419d6.
Bewerkt met openEDUdata+ v2.8.0 (commit 487d8d3), CEDA/Npuls, 26-11-2026; inhoudshash 3f2a9c01be77; md5 9e107d9d372bb6826bd81d3542a419d6. https://github.com/cedanl/onderwijsdata-chat/tree/487d8d3
```

De tekst komt alleen uit het bericht en de appversie (`frontend/src/citeerregel.js`); de knop roept geen nieuwe API
aan. Met de inhoudshash en de md5 controleer je later of het dezelfde data is
([Is het dezelfde data?](#is-het-dezelfde-data-peildag-bestandsversie-en-hash)).

## Voor onderzoekers

- Export je chat-sessie na elke analyse: per antwoord staat er een blok "Herkomst" in met model, versies en dataversie; bij een teruggezet gesprek ontbreekt dat
- Voeg snippets toe aan je rapport als "methodologie"
- Laat collega's ze draaien ter verificatie
- Archiveer ze met je onderzoeksgegevens

Een rapport noemt alleen gebruikte bronnen: bij Bronnen en in de dataversie van het manifest (`data_as_of`) staan
dezelfde datasets, namelijk wat de rapportrun las (de gekozen figuren en de data onder de gekozen tabellen uit het
gesprek) en elke berekening uit het gesprek waaruit het rapport een getal citeert (`agent/report_bronnen.py`). Ook
getallen onder 1.000 tellen mee: een rapport over de instroom van één opleiding (46, 20, 17) noemt zijn DUO-bron. Een
jaartal telt niet, en een getal dat ook een berekening op een andere bron levert, telt voor geen van beide.

Het manifest van een rapport noemt ook de vorm die de gebruiker koos (`vorm`: `kort` of `uitgebreid`), en de
verantwoordingsregel zegt het ("rapportvorm kort"). Zo is te zien waarom een rapport kort is: de vorm verandert de
volgorde van de secties en de lengte van de modeltekst, niet de data, de bronnen of de controles. Een antwoord in de chat
heeft geen vorm; daar ontbreekt de sleutel.

## Anti-hallucinatie

Een snippet maakt een getal controleerbaar, maar voorkomt niet dat het model een getal verzint. Daarvoor zijn de
controles na elk antwoord (ADR-001): een getal van vier of meer cijfers of een percentage dat niet in de toolresultaten
staat, levert een correctieronde op. Die controles verkleinen het risico; ze nemen het niet weg. Wat ze niet dekken,
staat in [Anti-hallucinatie architectuur](anti-hallucination-architecture.md#wat-dit-niet-dekt).

Zie [architecture-decisions.md](architecture-decisions.md) voor details.
