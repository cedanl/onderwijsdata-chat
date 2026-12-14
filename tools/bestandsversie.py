"""De versie van een geladen DUO-bestand (#717), uit `df.attrs["bron"]` van riodata (vanaf 0.7.0).

DUO vermeldt per bestand wanneer het is vervangen (`last_modified`, UTC) en een md5. riodata neemt die over en zet
er de md5 van de geladen bytes naast. Het peilmoment komt in de bronregel en het manifest, zoals de peildatum van UWV
en de stand van RIO. De bronhash is de md5 van het bestand zelf: gelijk aan wat DUO opgeeft als het geladen bestand
het geregistreerde is, en te narekenen met `md5sum` op een download. Hij vervangt voor DUO de eigen inhoudshash (#715).

Een datastore-dump (15 van de 288 DUO-resources) heeft geen datum; een oudere riodata heeft geen van beide. Dan
valt de app terug op niets: geen fout.

`last_modified` loopt soms achter (#1593): bij `gediplomeerde-mbo-studenten` bleef hij op 05-02-2025 staan, terwijl
het bestand de kolommen 2025 heeft (gepubliceerd 28-01-2026) en het pakket `metadata_modified` 02-02-2026 heeft. De
bronregel deed de data een jaar ouder lijken. Regel: is de dag van `metadata_modified` van het pakket (CKAN
`package_show`, door onderwijsbronnen in `df.attrs["bron"]` gezet) later dan die van `last_modified`, dan is die dag de
versie; anders blijft `last_modified` staan. Keerzijde: een wijziging van alleen de metadata van het pakket (een andere
beschrijving, een ander bestand in hetzelfde pakket) maakt de versie ook nieuwer, terwijl de data van dit bestand
dezelfde bleef. Liever een versie die te nieuw is dan een die de data een jaar ouder doet lijken. Zonder
`last_modified` (een dump) blijft er geen versie: de metadata van het pakket zegt niets over zo'n bestand.

Een bestand met het jaar in de kolomnaam en een jaarkolomregel met `peilmoment` (data/domeinregels.toml) noemt in de
bronregel die peildatum in plaats van de versie: `gediplomeerde-mbo-studenten` met de kolommen t/m DIPMAN2025 is
"peildatum 1 oktober 2025" (besluit 2026-12-12, #1593). Het nieuwste geladen kolomjaar is j; zonder zo'n kolom blijft
de versie. De md5 en `last_modified` blijven zoals ze zijn.
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime

from . import periode

_MD5_LENGTE = 32


def _dag(waarde: object) -> date | None:
    if not isinstance(waarde, str):
        return None
    try:
        return datetime.fromisoformat(waarde).date()
    except ValueError:
        return None


def versiedag(bron: Mapping) -> date | None:
    """De dag (UTC, zoals DUO hem geeft) van de versie van het bestand: `last_modified`, of `metadata_modified` van het
    pakket als die later is (#1593); None zonder `last_modified`."""
    if (bestand := _dag(bron.get("last_modified"))) is None:
        return None
    pakket = _dag(bron.get("metadata_modified"))
    return pakket if pakket is not None and pakket > bestand else bestand


def in_woorden(dag: date | None) -> str | None:
    """'versie van 08-04-2026'; None zonder dag."""
    return f"versie van {dag:%d-%m-%Y}" if dag else None


def peilmoment(bron: Mapping, dataset: str | None = None, kolommen: Iterable = ()) -> str | None:
    """Het peilmoment van het geladen bestand in de bronregel: wat een lader buiten CKAN zelf zegt ('peildatum 1 oktober
    2025, gepubliceerd 29-04-2026' bij de studentenprognoses ho, #1678), bij een jaarkolomregel met peilmoment de
    peildatum van het nieuwste kolomjaar ('peildatum 1 oktober 2025', `periode.kolompeilmoment`), anders 'versie van
    08-04-2026', de versiedag van het bestand (`versiedag`); None zonder een van drieën."""
    if isinstance(eigen := bron.get("peilmoment"), str) and eigen:
        return eigen
    return periode.kolompeilmoment(dataset, periode.kolomjaar(dataset, kolommen)) or in_woorden(versiedag(bron))


def bronhash(bron: Mapping) -> str | None:
    """De md5 van het geladen bestand; None als riodata hem niet levert of hij geen md5 is."""
    waarde = bron.get("md5")
    if isinstance(waarde, str) and len(waarde) == _MD5_LENGTE and all(c in "0123456789abcdef" for c in waarde):
        return waarde
    return None
