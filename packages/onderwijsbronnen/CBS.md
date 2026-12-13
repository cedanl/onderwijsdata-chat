# onderwijsbronnen.cbs (was: onderwijsdata)

Python client voor publieke Nederlandse onderwijsdata via de [CBS OData API](https://opendata.cbs.nl/ODataCatalog/).

## Installatie

De CBS-client is het subpakket `onderwijsbronnen.cbs` van het pakket `onderwijsbronnen` (tot november 2026 het
losse pakket `onderwijsdata`; die naam bestaat sinds #914 niet meer). Het staat **niet op PyPI** en woont in
de repo van de chat
([`packages/onderwijsbronnen`](https://github.com/cedanl/onderwijsdata-chat/tree/main/packages/onderwijsbronnen)).
Installeer vanuit Git met een vaste commit van die repo (gebruik niet `main` voor reproduceerbare omgevingen):

```bash
pip install "onderwijsbronnen @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"
pip install "onderwijsbronnen[analyse] @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"  # + pandas, matplotlib
```

Met uv: `uv add "onderwijsbronnen @ git+https://github.com/cedanl/onderwijsdata-chat@<commit>#subdirectory=packages/onderwijsbronnen"`.

De oude repo `cedanl/cbs-onderwijsdata` is gearchiveerd en blijft bestaan: een bestaande regel met de tag `v0.2.2`
werkt nog.

De installatie bevat de catalogus en `cbs_manifest.json`. Controle na installatie:

```python
import onderwijsbronnen.cbs
onderwijsbronnen.cbs.catalog_manifest()["consistent"]   # True: geleverde bestanden horen bij het manifest
```

De test `tests/test_release.py` bouwt wheel en sdist, controleert catalogus en manifest daarin
en installeert de wheel in een schone omgeving. Een PyPI-release volgt pas als die test slaagt.

### Brede catalogus en chatprofiel

De package levert de **brede** publieke CBS-catalogus (alle onderwijsthema's, inclusief po/vo en
historische tabellen). Het mbo/hbo/wo-profiel voor de chat is een selectie daarvan:
`catalog_records(sector="mbo")`. Historische tabellen zijn gemarkeerd (`archief.gearchiveerd`).

## Gebruik

```python
import pandas as pd
from onderwijsbronnen.cbs import data, dimension, met_labels, properties

# Dimensiewaarden ophalen
geslacht = dimension("85423NED", "Geslacht")

# Labels naast de codes: Geslacht_label ("Mannen" naast 3000) en Periodestatus ("Voorlopig"), zoals de chat-app
df = met_labels(pd.DataFrame(data("85423NED")), "85423NED")

# Data ophalen met filter
rows = data("85380NED", **{
    "$filter": "Onderwijssoort eq 'A041920' and trim(Regiokenmerken) eq 'GM0363'"
})

# Kolommen en meetwaarden bekijken
props = properties("85353NED")
```

De vacaturetabellen hebben eigen rekenstappen, dezelfde als de chat-app (#1682): de functies rekenen op de antwoorden
van de client, dus zonder netwerk te testen.

```python
from onderwijsbronnen.cbs import client, ontstane_tabel, ontstane_vacatures, openstaande_tabel, openstaande_vacatures
from onderwijsbronnen.cbs import vacatures_ontstaan, vacatures_openstaand

# 83599NED: per regio en SBI-sectie het laatste kwartaal en het gemiddelde van vier kwartalen, als aantal
tabel = openstaande_tabel(
    client.dimension("83599NED", "BedrijfstakkenBranchesSBI2008"),
    client.dimension("83599NED", "RegioS"),
    client.get("83599NED", "Perioden"),
    client.data("83599NED", **{"$filter": vacatures_openstaand.LAADFILTER}),
)
df = openstaande_vacatures(tabel, "Gelderland", sectie="Q")  # of "Nederland"; zonder sectie alle secties

# 85081NED: ontstane vacatures per jaar en beroep (BRC 2014), de eenheid uit de metadata
tabel = ontstane_tabel(
    client.properties("85081NED"),
    client.dimension("85081NED", "Beroepenindeling"),
    client.get("85081NED", "Perioden"),
    client.data("85081NED", **{"$filter": vacatures_ontstaan.FILTER}),
)
df = ontstane_vacatures(tabel, "segment", beroep="07")  # een klasse met haar segmenten
```

### Catalogus (versieerbaar contract, offline)

```python
from onderwijsbronnen.cbs import catalog_records, get_dataset, catalog_manifest, scope_review

catalog_records(sector="mbo")      # alleen records waar mbo `supported` is
scope_review()                     # onbekende sectordekking: eerst verifiëren
get_dataset("cbs:85423NED")        # exacte ID-resolutie (ook zonder prefix)
catalog_manifest()                 # schemaversie, aantallen, inhoudshash
```

Onbekende informatie staat als `{"status": "unknown", ...}`, nooit als lege lijst.
`catalog()` blijft ongewijzigd werken.

## Structuur

```
src/onderwijsbronnen/cbs/   Python-subpakket (CBS OData client)
catalogus/            Catalogus builder + AI-verrijking
data/02-prepared/     Verrijkte CBS catalogus (JSON)
voorbeelden/cbs/          Voorbeeldanalyses + gegenereerde plots
docs/cbs/                 GitHub Pages catalogussite
```

## Catalogus opbouwen

```bash
uv run python catalogus/cbs/catalogus.py
uv run python catalogus/cbs/catalogus_ai.py submit
uv run python catalogus/cbs/catalogus_ai.py collect
```

## Links

- [Catalogussite](https://cedanl.github.io/onderwijsdata-chat/catalogus/cbs/)
- [CBS OData API](https://opendata.cbs.nl/ODataCatalog/)
