"""CBS DataDerden: de AZW-tabellen (Arbeidsmarkt Zorg en Welzijn) naast StatLine.

CBS publiceert tabellen die het voor derden maakt in een eigen catalogus, `dataderden.cbs.nl`: dezelfde OData v3 als
StatLine (`opendata.cbs.nl`), met een andere basis-URL. De client kiest de basis per tabel (`basis_voor`): een tabel uit
`AZW_TABELLEN` gaat naar DataDerden, elke andere naar StatLine. Een aanroep kan de basis ook zelf noemen
(`client.get(..., basis="dataderden")`).

De AZW-tabellen gaan over mbo-, hbo- en wo-opleidingen in zorg en welzijn: instroom, deelnemers, gediplomeerden,
rendement, studie- en sectoruitval, per leerweg of opleidingsvorm, opleiding en (een deel) per regio. Daarnaast de
ontstane vacatures in zorg en welzijn naar gevraagd onderwijsniveau (24147NED). Paden, catalogus en licentie gemeten op
14-12-2026: `/ODataApi/OData`, `/ODataFeed/OData` en `/ODataCatalog` antwoorden zoals bij StatLine.
"""

from dataclasses import dataclass

STATLINE = "statline"
DATADERDEN = "dataderden"


@dataclass(frozen=True)
class Basis:
    """De drie ingangen van een CBS-catalogus: de API (metadata, dimensies), de feed (TypedDataSet met paginering) en
    de catalogus (Tables, Themes)."""

    api: str
    feed: str
    catalogus: str
    # De tabelpagina voor mensen, met het tabel-ID op de plek van {}.
    tabelpagina: str


BASISSEN: dict[str, Basis] = {
    STATLINE: Basis(
        "https://opendata.cbs.nl/ODataApi/OData",
        "https://opendata.cbs.nl/ODataFeed/OData",
        "https://opendata.cbs.nl/ODataCatalog",
        "https://opendata.cbs.nl/#/CBS/nl/dataset/{}/table",
    ),
    DATADERDEN: Basis(
        "https://dataderden.cbs.nl/ODataApi/OData",
        "https://dataderden.cbs.nl/ODataFeed/OData",
        "https://dataderden.cbs.nl/ODataCatalog",
        "https://azwstatline.cbs.nl/#/AZW/nl/dataset/{}/table",
    ),
}

# De catalogus binnen DataDerden (veld `Catalog` in /ODataCatalog/Tables) waar deze tabellen in staan.
AZW_CATALOGUS = "AZW"

# De AZW-tabellen in de catalogus van de chat, met hun sector (het `onderwijstype` van het record). 24147NED gaat over
# vacatures, niet over studenten: 'Allen', zoals de andere vacaturetabellen van CBS.
AZW_TABELLEN: dict[str, str] = {
    **dict.fromkeys(("24102NED", "24103NED", "24104NED", "24105NED", "24106NED"), "MBO"),
    **dict.fromkeys(("24107NED", "24108NED", "24109NED", "24110NED", "24111NED"), "HBO"),
    **dict.fromkeys(("24112NED", "24113NED", "24114NED", "24115NED", "24116NED"), "WO"),
    "24142NED": "MBO",
    "24143NED": "HBO",
    "24144NED": "WO",
    "24168NED": "MBO",
    "24169NED": "HBO",
    "24170NED": "WO",
    "24171NED": "MBO",
    "24172NED": "HBO",
    "24173NED": "MBO",
    "24174NED": "HBO",
    "24147NED": "Allen",
}
_AZW = frozenset(t.upper() for t in AZW_TABELLEN)

# Licentie, nagelezen op 14-12-2026 op de copyrightpagina van CBS: "Tenzij anders vermeld, is op de inhoud van deze
# website de Creative Commons Naamsvermelding (CC BY 4.0) van toepassing". De TableInfos van de AZW-tabellen vermelden
# niets anders (Source: "CBS.").
LICENTIE = "CC BY 4.0"
LICENTIE_URL = "https://www.cbs.nl/nl-nl/over-ons/website/copyright"
LICENTIE_GECONTROLEERD_OP = "2026-12-14"

# Uit de verklaring van symbolen in de TableInfos van de AZW-tabellen (24142NED, 24147NED; gemeten 14-12-2026).
ONDERDRUKKING_STUDENTEN = (
    "Een cel met '.' is onbekend, onvoldoende betrouwbaar of geheim: CBS onderdrukt een percentage als de noemer "
    "kleiner is dan 10. Een lege cel kan op logische gronden niet voorkomen (bijvoorbeeld een instroom van 0)."
)
ONDERDRUKKING_VACATURES = (
    "Cellen met minder dan 1000 waarnemingen zijn onderdrukt, en cellen die niet robuust genoeg zijn voor een correcte "
    "classificatie of door variatie in de online waarneming."
)

# De vaste beperking van elke AZW-tabel, voor de zoektreffer, het toolresultaat en de bronregel.
ALLEEN_ZORG = "alleen zorg en welzijn"
AZW_REGIO = "AZW-regio's (RegioPlus) zijn geen arbeidsmarktregio's van UWV"
# Het etiket achter de titel in een zoektreffer en een bronregel: de bron en de twee beperkingen, kort.
ETIKET = f"CBS DataDerden (AZW): {ALLEEN_ZORG}; {AZW_REGIO}"
BEPERKING = (
    "CBS DataDerden, AZW: de cijfers dekken alleen opleidingen en werk in zorg en welzijn, niet het hele mbo, hbo of "
    "wo. De regio's met (RA) zijn de 28 RegioPlus-regio's van zorg en welzijn, geen arbeidsmarktregio's van UWV: "
    "vergelijk ze niet met cijfers per arbeidsmarktregio. De regio is de woonregio van de student. De opleidingsindeling "
    "is die van AZW (dossiers van SBB, opleidingen in zorg en welzijn) en wijkt af van DUO en van CBS StatLine: zet de "
    "cijfers niet naast elkaar zonder dat te zeggen."
)

# Wat een antwoord op basis van een AZW-tabel noemt (de toolnoot van get_cbs_data in de chat).
NOOT = (
    "Noem in het antwoord de bron (CBS DataDerden, AZW, met het tabel-ID), het laatste studiejaar of de laatste "
    "periode van de cijfers en de beperking: alleen zorg en welzijn, de AZW-regio's zijn geen arbeidsmarktregio's van "
    "UWV, en de opleidingsindeling wijkt af van DUO en CBS StatLine. Een cel met '.' is onderdrukt of onbekend: noem "
    "haar onderdrukt, nooit 0, en schat er geen."
)


def is_dataderden(dataset_id: object) -> bool:
    """Staat deze tabel in de catalogus DataDerden (AZW)? Hoofdletterongevoelig, zonder bron-voorvoegsel."""
    tekst = str(dataset_id or "").strip()
    return tekst.split(":", 1)[-1].upper() in _AZW


def basis_voor(dataset_id: object) -> str:
    """De basis van een tabel: DataDerden voor een AZW-tabel, anders StatLine."""
    return DATADERDEN if is_dataderden(dataset_id) else STATLINE


def basis(dataset_id: object, naam: str | None = None) -> Basis:
    """De ingangen voor deze tabel; `naam` (statline of dataderden) wint van de keuze per tabel."""
    gekozen = naam or basis_voor(dataset_id)
    if gekozen not in BASISSEN:
        raise ValueError(f"onbekende CBS-basis {gekozen!r}; kies uit {sorted(BASISSEN)}")
    return BASISSEN[gekozen]


def tabelpagina(dataset_id: str) -> str:
    """De tabelpagina voor mensen: AZW StatLine voor een AZW-tabel, StatLine voor de rest."""
    return basis(dataset_id).tabelpagina.format(dataset_id)
