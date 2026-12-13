"""De vaste dashboards, per dashboard een module (#1681; tot dan één bestand, data/dashboard.py).

Mijn instelling: `regio` (de lader van /api/dashboard/regio), met `kaart`, `benchmark` (regiocontext en peers) en
`vergelijkingsgroep` (ook de chattool, #1267). Arbeidsmarkt: `arbeidsmarktmatch`, met `roa` en `vacatures`.
Landelijk: `nationaal`. Rendement: `rendement` (ook de chattool get_rendement_mbo). Financiën, personeel en
opleidingen: `financien`, `personeel`, `opleidingen`.

Gedeeld: `lading` (de omhulling van elke lader: bronblok, perioden en wat er niet laadde, #901), `duo_bronnen` (de
DUO-bestanden met hun caches), `aggregatie` (sommen met onderdrukte cellen, #902) en `sectoren` (de kerncijfers per
sector, een mbo-instelling over al haar codes). `register` is de ene lijst van dashboards voor de routes en het
opwarmen, met de caches van de laders.

Een module importeert de andere als module (`from . import lading`, dan `lading.niet_beschikbaar(...)`), zodat een
test een naam op één plek vervangt. Hulpmodules van `tools` direct (`import tools.periode as periode`), nooit het
pakket `tools` zelf (tests/test_importcyclus.py).
"""
