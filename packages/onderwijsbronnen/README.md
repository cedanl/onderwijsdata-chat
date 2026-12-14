# onderwijsbronnen

Python client voor Nederlandse onderwijs- en arbeidsmarktdata uit acht bronnen, elk in een eigen subpakket:

- **CBS** — StatLine-tabellen over onderwijs via de OData API (`onderwijsbronnen.cbs`, zie [CBS.md](CBS.md))

- **RIO LOD API v3** — dagelijks bijgewerkt register van instellingen en opleidingen (14 resources, waarvan 3 alleen als sub-resource) (`onderwijsbronnen.rio`)
- **DUO Open Data** — 61 datasets: 56 via [onderwijsdata.duo.nl](https://onderwijsdata.duo.nl) (CKAN API), de financiële verantwoording uit XBRL per bestuur (`onderwijsbronnen.duo`, `duo.financien`), de kwaliteitsafspraken mbo 2024-2027 per instelling (`duo.kwaliteitsafspraken`), de mbo-hoofdinschrijvingen per onderwijslocatie en onderwijsaanbieder (`duo.mbo_locaties`), de herkomst van eerstejaars mbo en ho (`duo.herkomst`) en de studentenprognoses hbo en wo per instelling (`duo.studentenprognoses_ho`)
- **ROA** — arbeidsmarktprognoses (2 datasets) (`onderwijsbronnen.roa`)
- **UWV** — Open Match Data (1 dataset) (`onderwijsbronnen.uwv`)
- **Inspectie van het Onderwijs** — open data (2 datasets) (`onderwijsbronnen.inspectie`)
- **SBB** — CREBO-lijst en kwalificatiedossiers (2 datasets) (`onderwijsbronnen.sbb`, met `sbb.crebo` en `sbb.dossiers`)
- **UNL** — WOPI-personeelsbestand van de 14 universiteiten (`onderwijsbronnen.unl`, zie [UNL](#unl-wopi-personeel)); niet in `catalog(source="all")`
- **SKDB** — Studiekeuzedatabase van het Landelijk Centrum Studiekeuze, hbo en wo (`onderwijsbronnen.skdb`, zie [SKDB](#skdb-studiekeuzedatabase)); eigen API-sleutel, niet in `catalog(source="all")`

Tot november 2026 waren dit twee pakketten: `onderwijsdata` (CBS) en `riodata` (de rest). Sinds 0.9.0 (#914) bestaan
die namen niet meer in dit pakket. Overstappen: `from riodata import duo` wordt `from onderwijsbronnen import duo`
(net zo `roa`, `uwv`, `inspectie`, `sbb`), `from riodata import fetch` wordt `from onderwijsbronnen.rio import fetch`,
en `from onderwijsdata import data` wordt `from onderwijsbronnen.cbs import data`. Code met de oude namen draait
tegen haar eigen installatie: een installatieregel met een oudere commit en `#subdirectory=packages/riodata` of
`packages/onderwijsdata` blijft werken, want die commit heeft de oude mappen nog.

Elke bron heeft dezelfde interface (`BRON`, `catalogusrecords()`, `laad`, `metadata(record)`; zie
`src/onderwijsbronnen/_kern/broncontract.py`), en een bron importeert nooit een andere bron, alleen `_kern`.

## Installatie

Niet op PyPI. Het pakket woont in de repo van de chat
([`packages/onderwijsbronnen`](https://github.com/cedanl/onderwijsdata-chat/tree/main/packages/onderwijsbronnen)).
Installeer vanaf GitHub op een vaste commit van die repo (gebruik niet `main` voor reproduceerbare omgevingen):

```bash
pip install "onderwijsbronnen @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"             # alleen clients (httpx)
pip install "onderwijsbronnen[analyse] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"    # + pandas, matplotlib, openpyxl
pip install "onderwijsbronnen[duo] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"        # + openpyxl (DUO Excel)
pip install "onderwijsbronnen[sbb] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"        # + openpyxl (sbb.crebo)
pip install "onderwijsbronnen[catalogus] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"  # + anthropic, pyyaml
```

Een snippet uit de chat installeert met `[analyse]`: hij leest elke lading als DataFrame, en de financiën van DUO en
de crebolijst van SBB lezen Excel.

`sbb.crebo` bewaart gevalideerde edities van de CREBO-lijst in `~/.cache/onderwijsbronnen/crebo`; een andere map zet
je met `ONDERWIJSBRONNEN_CACHE`. De namen van vóór de hernoeming (`RIODATA_CACHE`, `~/.cache/riodata`) werken nog.

Met uv: `uv add "onderwijsbronnen[analyse] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"`.

De oude repo's `cedanl/rio-onderwijsdata` en `cedanl/cbs-onderwijsdata` zijn gearchiveerd en blijven bestaan: een
bestaande regel met een tag of commit van die repo's werkt nog.
Controle na installatie: `python -c "import onderwijsbronnen as o; print(o.__version__, o.contract.catalog_manifest()['inhoudshash'], o.cbs.catalog_manifest()['consistent'])"`.

## RIO LOD API

```python
from onderwijsbronnen.rio import fetch, get, related

# Alle onderwijslocaties ophalen (pagineert automatisch)
locaties = fetch("onderwijslocaties")

# Typefilters heten in v3 overal `type` (v2: erkenningtype, opleidingseenheidtype, ...)
besturen = fetch("erkenningen", type="BEVOEGD_GEZAG", volledigeNaam="ROC Mondriaan")

# Aangeboden opleidingen per instelling via BRIN-code
aanbod = fetch("aangeboden-opleidingen", organisatorischeEenheidcode="25LH")

# Één record ophalen via UUID
instelling = get("organisatorische-eenheden", "some-uuid")

# Sub-resources van een record
cohorten = related("aangeboden-opleidingen", uuid, "aangeboden-opleiding-cohorten")
```

### Fusies en overdrachten

RIO legt elke overgang vast als instellingsrelatie `OVERGANG_VOLLEDIG` of `OVERGANG_GEDEELTELIJK`. `opvolgers` en
`voorgangers` volgen die, ook door een keten (A → B → C) en veilig bij een cyclus, en geven altijd `datumGeldigOp` mee.
Per stap: `code`, `naam`, `overgang` (`"volledig"`/`"gedeeltelijk"`), `datum` en `via` (de erkenning aan de andere kant). Een bestuursnummer
werkt net zo: besturen fuseren langs dezelfde relaties (`opvolgers("40864")` → Stichting Talland College, 40877).

```python
from onderwijsbronnen.rio import opvolgers, voorgangers

opvolgers("25LG", "2026-11-05")
# [Stap(code='08PG', naam='Firda', overgang='volledig', datum='2023-08-01', via='25LG')]
voorgangers("08PG", sinds="2021-10-01")
# [Stap(code='25LG', naam='Regionaal Opleidingen Centrum Friesland College', overgang='volledig', datum='2023-08-01', via='08PG')]
```

### Aanbieders van een instelling

Het aanbod per onderwijslocatie (RIO, en DUO's `mbo_opleidingsaanbod`) noemt de onderwijsaanbieder, niet het BRIN.
`onderwijsaanbieders` geeft de aanbieders van een erkenning op een peildatum (standaard vandaag), via
`/erkenningen/{brin}/organisatorische-eenheden`:

```python
from onderwijsbronnen.rio import onderwijsaanbieders

onderwijsaanbieders("31JC", "2026-11-05")
# ['100A932', '100A933', '110A638']  (Zone.college mbo, Zone.college vmbo, Zone.college)
```

### Onderwijslicenties van een instelling

`onderwijslicenties` geeft de licenties van een erkenning op een peildatum (standaard vandaag), met `begindatum` en
`einddatum` maar zonder opleidingscode; `met_erkenning` vult die aan uit de opleidingserkenning (één aanroep per
licentie): `croho`, `onderdeel` en `instroom_einddatum`. Twee dagen naast elkaar laten zien welke opleiding er bij kwam
en welke verdween; de chat gebruikt dat voor een SKDB-rij zonder DUO-rij (#1060).

```python
from onderwijsbronnen.rio import met_erkenning, onderwijslicenties

toen, nu = onderwijslicenties("07GR", "2025-10-01"), onderwijslicenties("07GR")
nieuw = [met_erkenning(lic) for lic in nu if lic.begindatum > "2025-10-01"]
# HBO-ICT (30020, TECHNIEK) per 2026-09-01, en vier andere; Informatica (34479) eindigt dan
```

## DUO Open Data

```python
from onderwijsbronnen import duo

# Catalogus bekijken: live van CKAN (netwerk), het aantal volgt CKAN
datasets = duo.catalog()

# Zonder netwerk: de gepinde snapshot met verrijking, plus de financiën uit XBRL (staan niet in CKAN)
records = duo.catalogusrecords()

# Zoeken op trefwoord
hits = duo.search("prognose mbo")

# Beschikbare bestanden per dataset
duo.resources("studentprognoses-mbo-per-instelling")

# Data laden als DataFrame (vereist pandas)
df = duo.load("studentprognoses-mbo-per-instelling", "mbo-studentenprognose_instelling")
df = duo.load("p01hoinges", 1)           # WO ingeschrevenen per geslacht
df = duo.load("p01hoinges", "b88721ef-9787-4299-afc7-5d74380d29ba")  # op CKAN resource-UUID (stabiel)
# Een naam-substring die op meer resources past geeft AmbigueResource met de opties.

# Herkomst van wat er geladen is: dataset, resource en url, plus de bestandsversie
df.attrs["bron"]["last_modified"]  # '2026-04-08T12:51:36.650779': wanneer DUO het bestand verving (UTC)
df.attrs["bron"]["metadata_modified"]  # wanneer DUO het pakket het laatst wijzigde; de chat neemt die dag als versie als hij later is
df.attrs["bron"]["hash"]           # md5 die DUO opgeeft; None bij een datastore-dump
df.attrs["bron"]["md5"]            # md5 van de geladen bytes: gelijk aan hash als het DUO's bestand is
df.attrs["bron"]["etag"]           # ETag van de download

# Officiële kolomtypes per resource (offline; '0106' blijft tekst)
duo.resource_schemas("p01hoinges")
```

### Financiën per bestuur (verantwoording uit XBRL)

DUO's financiële verantwoording staat niet in CKAN maar op een eigen pagina, met de jaren in de bestandsnaam.
`duo.financien` leest de nieuwste editie (variant `standaard`, alleen mbo, hbo en wo) en rekent het gewogen
sectorcijfer van de Inspectie en de toets aan haar signaleringswaarden (vereist `onderwijsbronnen[duo]`, #935):

```python
from onderwijsbronnen import Bestuurssleutel
from onderwijsbronnen.duo import financien

f = financien.laad()
f.editie.jaren                         # '2021-2025'
financien.overzicht(f, "40597")        # per verslagjaar: kengetallen, *_sector, signaleringen (onafgerond)
f.sectorcijfer("MBO", 2025, "liquiditeit").waarde
Bestuurssleutel.parse("40833-25PZ")    # bestuur 40833 heeft drie eenheden, één per BRIN: nooit optellen
```

### Kwaliteitsafspraken mbo 2024-2027

DUO publiceert de indicatoren van de kwaliteitsafspraken mbo per levering als één xlsx op een eigen pagina, niet in
CKAN. `duo.kwaliteitsafspraken` leest de nieuwste levering en zes tabbladen, elk met een eigen parser: vsv per leerweg
en niveau (de definitie van DUO, niet die van CBS), studiesucces in het hbo van mbo-4-doorstromers, werk verwant aan de
opleiding en arbeidsmarktrendement (CBS/OCW), startersresultaat en practoraten. Een cel zonder getal (`<5`,
`verborgen`, `.`, `NA`, leeg, een percentage dat CBS/OCW op 0 zette) wordt een `Markering`, nooit 0. De JOB-monitor
in hetzelfde bestand wordt niet gelezen.

```python
from onderwijsbronnen.duo import kwaliteitsafspraken as ka

k = ka.laad()
k.levering.peildatum                  # '1 oktober 2025'
rijen = k.van("25LH")["hbo_studiesucces"]
ka.INDICATOR["vsv"].kanttekening      # waarom de vsv niet te vergelijken is met CBS
```

### Mbo-studenten per onderwijslocatie en onderwijsaanbieder

DUO publiceert per jaar (peildatum 1 oktober, nu 2021-2025) twee CSV's met hoofdinschrijvingen uit het Register
Onderwijsdeelnemers: één rij per instelling en onderwijslocatie, en één per instelling, onderwijsaanbieder en locatie.
Niet in CKAN. `duo.mbo_locaties` leest alle jaren op de pagina en herkent de soort aan de kop: in 2021 en 2022 staat de
inhoud onder de verwisselde bestandsnaam. De koppen, de codering en de schrijfwijze van een onderdrukt aantal (`<5`,
`minder dan 5`, `< 5`) verschillen per jaar; een onderdrukt aantal wordt de markering `<5`, nooit 0. De
arbeidsmarktregio staat alleen in de locatiebestanden van 2024 en 2025. Geen uitsplitsing naar opleiding.

```python
from onderwijsbronnen.duo import mbo_locaties as ml

data = ml.laad()
data.jaren()                                        # [2021, 2022, 2023, 2024, 2025]
data.rijen(ml.LOCATIE, jaar=2025, plaats="Doetinchem")
ml.DEFINITIES["teleenheid"]                         # hoofdinschrijvingen, geen unieke personen
```

### Herkomst van eerstejaars mbo en ho (leerlingen- en studentenstromen)

DUO publiceert per jaar (peildatum 1 oktober, nu 2021-2025, het nieuwste voorlopig) twee herkomstbestanden: de
eerstejaars in het mbo en die in het ho (bachelor en associate degree), per bestemming (instelling, gemeente, opleiding)
naar herkomst (onderwijssoort, instelling, gemeente). Niet in CKAN. `duo.herkomst` leest één jaar van één bestemming.
Beveiligd volgens de stromenregel: aantallen staan altijd als getal, een te kleine groep heeft geen instelling (`XXXX`,
"Niet onderscheiden"), wat de markering `NIET_ONDERSCHEIDEN` wordt. Vo-scholen leest het pakket niet: een herkomst uit
het vo houdt alleen soort en aantal, samengevoegd per bestemming en soort (`Rij.vo`, `Rij.bronrijen`). De bestanden
"Bestemming vo-gediplomeerden" op dezelfde pagina leest het niet.

```python
from onderwijsbronnen.duo import herkomst as hk

data = hk.laad(hk.HO)                               # het nieuwste jaar; hk.laad(hk.MBO, 2023) voor een ander
data.bestand.voorlopig                              # True voor 2025
rijen = data.rijen_van(instellingscodes=["01VU"], opleidingscodes=["34560"])
hk.DEFINITIES["herkomst"]                           # wat de herkomst is
hk.ONDERDRUKKINGSREGEL                              # de stromenregel en wat de lezer ermee doet
```

### Studentenprognoses hbo en wo per instelling

DUO publiceert op de pagina "Aantallen en prognoses ho" één xlsx per editie (`studentenprognoses-2026.xlsx`: tellingen
2018-2025 uit het 1-cijferbestand ho, prognoses 2026-2039 op basis van de Referentieraming OCW 2026; peildatum 1 oktober
2025, gepubliceerd 29 april 2026). Niet in CKAN. `duo.studentenprognoses_ho` leest de nieuwste editie van de pagina en
van het bestand alleen het tabblad `i` (per instelling); de kolom `status` (realisatie of prognose) wordt `Telling` of
`Prognose`. Een prognose is een raming, geen telling (`NOOT`); prognosecijfers blijven onafgerond. Een telling `<5` is
None in `Rij`, -1 in `dataframe()` (zoals de CKAN-bestanden van DUO). Een andere kop, status of tekst in een getalcel is
een fout (`StudentenprognosesAfwijkend`), een HTTP-fout of soft 404 `StudentenprognosesOnbereikbaar`.

```python
from onderwijsbronnen.duo import studentenprognoses_ho as sp

prognoses = sp.laad()                               # de nieuwste editie op de pagina
prognoses.teljaren, prognoses.prognosejaren         # (2018, …, 2025), (2026, …, 2039)
prognoses.referentieraming                          # 'RR2026'
uu = prognoses.van("21PD")                          # de rijen van de Universiteit Utrecht
df = prognoses.dataframe()                          # kolommen sp.KOLOMMEN, met TELLING_OF_PROGNOSE
sp.DEFINITIES["INSTROOM_RR"]                        # de definitie van elke kolom
sp.ONDERDRUKKINGSREGEL, sp.LICENTIE, sp.VERVERSING
```

## Datasetcontract

Modelonafhankelijk contract voor de zes bronnen naast CBS, afgestemd op `onderwijsbronnen.cbs.contract`:

```python
from onderwijsbronnen import contract

contract.catalog_records(sector="mbo")            # alleen datasets waar mbo 'supported' is
contract.get_dataset("duo:p01hoinges")             # of de alias "p01hoinges"
contract.get_resource("duo:p01hoinges", "c454d7e1-b9b1-4460-b9ff-55938c85788e")
contract.scope_review()                            # dekking nog onbekend
contract.catalog_manifest()                        # versie, inhoudshash, aantallen
```

Dekking is `supported`/`unsupported`/`unknown`, nooit afgeleid uit een ontbrekend veld. HO-breed
(`ho_breed`) staat los van hbo en wo; `sectorselectie[sector].verplicht` zegt wanneer een sector
alleen met een filter (RIO-type), resourcekeuze of rijselectie (DUO) leverbaar is.

## ID-contract `bron:id`

Eén sleutel per dataset, voor alle acht bronnen (#912):

```python
import onderwijsbronnen as o

o.normaliseer_bron_id("cbs_85423ned")   # 'cbs:85423NED'
o.normaliseer_bron_id("71733NED")       # 'cbs:71733ned' (de spelling van de catalogus, nooit upper())
o.parse_bron_id("rio/aangeboden-opleidingen")  # BronId(bron='rio', id='aangeboden-opleidingen')
o.catalogus()                           # {"cbs": [...], "rio": [...], "duo": [...], ...}: de samengevoegde catalogus
```

Een kale ID die bij twee bronnen past geeft `AmbigueBronId` (met `.opties`), een onbekende `OnbekendBronId`.

## Koppelsleutels

Welke sleutels bronnen delen, onder welke kolomnamen en hoe hun waarden naar één vorm gaan (#958), op één plek:

```python
from onderwijsbronnen import sleutels

sleutels.normaliseer("gemeente", "GM0344")         # '0344', net als 344 en '344.0'
sleutels.normaliseer("schooljaar", "2021SJ00")     # '2021', net als 2021/2022; 2021JJ00 is geen schooljaar
[s.naam for s in sleutels.van_kolom("ERKENDEOPLEIDINGSCODE")]   # ['croho', 'crebo']
sleutels.paren(["STUDIEJAAR", "INSTELLINGSCODE_ACTUEEL"])      # [{'kolom': 'STUDIEJAAR', 'sleutel': 'schooljaar'}, …]
```

Elk catalogusrecord van elke bron heeft `_sleutels` (`{"kolom", "sleutel"}` per kolom), of zonder sleutel
`_sleutels_reden`. Bij DUO uit de kolommen van de schemasnapshot (ERKENDEOPLEIDINGSCODE versmald naar de sector:
CROHO in het ho, crebo in het mbo), bij CBS uit de regiodimensie en Perioden (alleen schooljaarcodes), bij RIO, ROA en
UWV uit de kolommen, en vast bij de Studiekeuzedatabase, WOPI en de financiën. Het contract neemt ze over als
`join_sleutels`. Puur: of een waarde bestaat en hoeveel twee tabellen overlappen, toetst de gebruiker op de data.

## UNL: WOPI-personeel

Het WOPI-personeelsbestand van Universiteiten van Nederland (#936): personeel in dienst op 31 december, per
universiteit (BRIN) en landelijk. De lader leest de link naar de nieuwste editie van de
[downloadpagina](https://www.universiteitenvannederland.nl/downloadbare-gegevens-personeel) en daarna de records van
de draaitabellen (de pivotcaches), niet de getoonde cellen. Een cache wordt gekozen op de naam van zijn brontabel;
velden, de 14 BRIN-codes en het editiejaar worden gecontroleerd (`unl.WopiFout` als iets afwijkt).

```python
from onderwijsbronnen import unl

df = unl.load("functie")                  # fte per functie en vast/tijdelijk, zonder GEZO (standaard), totaal
df = unl.load("functie", gezo="incl")     # met het HOOP-gebied Gezondheid; nooit door elkaar
df = unl.load("personen", geslacht="vrouwen")  # personen per leeftijdsklasse, alleen vrouwen

wopi = unl.lees(*unl.haal_op())           # alle tabellen van één download, met de herkomst
wopi.herkomst                             # url, editiejaar, sha256, bytes, Last-Modified; .peildatum = "31-12-2025"

# Fte per jaar, met wetenschappelijk personeel en OBP: dezelfde rekenstappen als de chat (#1682)
df = df[(df["jaar"] >= unl.reeks_vanaf("incl", "wp_obp")) & (df["brin"] == "21PD")]  # met GEZO vanaf 2006
uit = unl.personeel_per_jaar(df, "fte", "wp_obp")
```

`personeel_per_jaar` somt over de records (nooit over een rij "Totaal") per jaar en per groep van de uitsplitsing
(`geen`, `wp_obp`, `functie`, `vast_tijdelijk`, `geslacht` met `vrouwen=`, `leeftijd`), met het aandeel tijdelijk of
vrouwen; `reeks_vanaf` geeft het eerste vergelijkbare jaar na een breuk in de reeks (met GEZO 2006, vast/tijdelijk 2003).

Licentie: UNL zegt niets over hergebruik. Er staat geen data van UNL in dit pakket; de tests gebruiken een
synthetisch bestand met dezelfde XML-vorm (`unl.proefbestand`). Het XML gaat door `defusedxml`.

## SKDB: Studiekeuzedatabase

De Studiekeuzedatabase van het Landelijk Centrum Studiekeuze (#957), de data achter Studiekeuze123: per opleiding van
een hogeschool of universiteit (CROHO × BRIN × vestiging, per vorm) de NSE-oordelen, doorstroom naar jaar 2,
diplomarendement en numerus fixus; per opleiding de wettelijke vooropleidingseisen (havo, vwo, mbo; RATHO); per
landelijke studie het ROA-opleidingstype en de arbeidsmarkt van de SOI-rubriek; de doorstroom mbo-4 → hbo en bachelor
→ master. Alleen hbo en wo. Wat een andere bron leidend heeft, geven de overzichten niet (#878): aantallen studenten en
eerstejaars (DUO), wettelijk collegegeld, accreditatie en de aansluiting studie-baan (ROA-AIS); de ruwe tabellen blijven
met `load` te lezen. De lader haalt de
dagelijkse export (`/export/json`, één ZIP van ongeveer 18 MB) met een eigen sleutel (`STUDIEKEUZEDATABASE_API_KEY`,
aan te vragen bij LCSK) en leest een tabel pas als je erom vraagt.

```python
from onderwijsbronnen import skdb

df = skdb.load("opleidingvormen")                    # één tabel van de export van vandaag

export = skdb.lees(*skdb.haal_op())                  # alle tabellen, met de herkomst (versie "26.6", exportdatum)
skdb.opleidingen(export, brin="25DW", croho=30020)   # per opleiding en vorm, met het landelijke NSE-oordeel ernaast
skdb.studie(export, 56604)                           # een landelijke studie, met de arbeidsmarkt van de SOI-rubriek
skdb.toelating(export, naam="verpleegkunde")         # de vooropleidingseisen, per gelijke set eisen met de instellingen
skdb.doorstroom_mbo_hbo(export, mbo="verpleeg")      # waar mbo-4-gediplomeerden in het hbo naartoe gaan
skdb.schema(export)                                  # het schema uit de export zelf (45 tabellen, 639 kolommen)
```

`skdb.schema` leest de beschrijving die elke export meelevert (`exporttabellen`, `exportkolommen`) en geeft per tabel
de omschrijving, de kolommen met type, de korrel (de parameters van het endpoint), de relaties (tabellen waarvan de
korrel in deze tabel staat), de jaarkolommen en wat er met de tabel kan: een van de zes overzichten, alleen `load`, of
bewust niet omdat een andere bron leidend is (`schemakaart.MOGELIJKHEDEN`, met per kolom `ANDERE_BRON_KOLOMMEN`, #878).
Daarbij de editie (versie, exportdatum, NSE- en 1cijferHO-jaar) en wat een leeg veld betekent. De omschrijvingen zijn
het woordenboek van LCSK en staan niet in dit pakket; alleen de tabelnamen staan in de code (#978).

`spec.ontbreekt(spec.haal_spec())` (`from onderwijsbronnen.skdb import spec`) toetst de openbare OpenAPI-spec (zonder sleutel) tegen wat het pakket
leest: `/export/json` als ZIP en de tabellen van de zes overzichten, als eigen pad of als lijst in het antwoord van een
ander pad. De dagelijkse bron-ping van de chat gebruikt het (#878).

`brin` en `croho` zijn de codes van RIO en DUO; `studiecode` is een code van LCSK en niet altijd een CROHO-code.
Licentie: de Algemene Leveringsvoorwaarden Data van LCSK (v25.1). Bij elke uiting `skdb.VERPLICHTE_ZIN` ("Er is
gebruik gemaakt van de data van Landelijk Centrum Studiekeuze.") met een link naar `skdb.DOCUMENTATIE`
(lcsk.nl/over-ons/studiekeuzedata-raadplegen), het versienummer en bij NSE-cijfers "NSE {jaar}"; geen doorlevering. Er staat daarom geen data van LCSK in dit pakket; de tests gebruiken een synthetische export
(`skdb.proefbestand`).

## Broncontrole

Een wekelijkse GitLab-job in de chatrepo (`rio:broncontrole`, zie `docs/operatie.md` daar) vergelijkt de DUO
CKAN-inventaris en de RIO-spec met de catalogus, doet één GET per RIO-lijstresource (een verwijderde API-versie valt zo
op bij de eerstvolgende controle) en meldt verschillen in één open issue. De catalogus wordt daarbij niet automatisch
vernieuwd. SBB, ROA, UWV en Inspectie worden nog niet gecontroleerd.

De live contracttest tegen RIO v3 (elke lijstresource, elk filter, de sub-resources en de ID-formaten) draait
alleen op verzoek: `RIODATA_LIVE=1 uv run pytest tests/test_rio_live.py` (de naam van de vlag is gebleven).

## Catalogus

```python
import onderwijsbronnen

onderwijsbronnen.catalog(source="rio")   # 14 RIO-resources (offline, lokale JSON)
onderwijsbronnen.catalog(source="duo")   # 61 DUO-datasets (offline, lokale JSON; met financien, kwaliteitsafspraken, mbo-studenten-locatie, herkomst-studenten en studentenprognoses-ho)
onderwijsbronnen.catalog(source="all")   # 82 gecombineerd (RIO, DUO, ROA, UWV, Inspectie, SBB)

# Live DUO-catalogus vernieuwen vanuit CKAN
onderwijsbronnen.catalog(source="duo", live=True)

# CBS heeft (nog) een eigen catalogus: onderwijsbronnen.cbs.catalog()
```

Elk record heeft dezelfde velden: `leverancier`, `bron`, `beschrijving`, `periode`,
`onderwijstype`, `tags`, `voorbeeldvragen`, `combineerbaar_met`, en voor DUO ook
`_ckan_id`, `_resources` en `_kolommen`.

## Structuur

```
src/onderwijsbronnen/
  __init__.py           catalog(source=...), BRONNEN; de bovenlaag mag alle bronnen gebruiken
  contract.py           datasetcontract voor RIO, DUO, ROA, UWV, Inspectie en SBB
  scope.py              scopebesluit per catalogusrecord (mbo/hbo/wo)
  _kern/                gedeeld: resolutie, lezen, verrijking, broncontract, versie (importeert geen bron)
  cbs/                  CBS OData-client, contract, validatie; data/ met de CBS-catalogus
  duo/                  DUO CKAN-client (resources, load, search), notes; data/ met de DUO-catalogus
  rio/                  RIO LOD API-client (fetch, get, related), filtercontract, overgangen; data/
  roa/ uwv/ inspectie/  loaders; elk een data/ met de eigen catalogus
  sbb/                  SBB-loader, crebo (CREBO-lijst), dossiers (kwalificatiedossiers-XML); data/
data/02-prepared/       bron-JSONs voor de catalogus (CBS en RIO)
catalogus/cbs/, catalogus/rio/     scripts die de catalogi en sites bouwen
voorbeelden/cbs/, voorbeelden/rio/ analysescripts + plots
docs/cbs/, docs/rio/    de catalogussites (/catalogus/cbs/ en /catalogus/rio/ op GitHub Pages)
RIO_LOD_API_v3.yml      OpenAPI spec van de RIO API (v3; v2 is op 19-10-2026 verwijderd)
```

## Links

- Catalogussites: [RIO, DUO en de rest](https://cedanl.github.io/onderwijsdata-chat/catalogus/rio/) en
  [CBS](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/)
- [RIO LOD API documentatie](https://lod.onderwijsregistratie.nl/rio-api)
- [DUO Open Data portaal](https://onderwijsdata.duo.nl/datasets)
