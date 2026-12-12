"""Schooljaren: van de vraag naar de broncode en terug (#187).

Een schooljaar heet naar zijn startjaar: 2025/26 is CBS-periode 2025SJ00 en
DUO STUDIEJAAR 2025 (peildatum 1 oktober 2025). Het model vertaalde dat zelf en
koos daarbij soms het jaar ervoor; hier gebeurt het in code, op één plek.
"""

import re

import pandas as pd

from core import domeinregels

# 2025/26, 2025-2026, 2025/'26, 2025–26. Een los "2025" is dubbelzinnig en telt niet.
_SCHOOLJAAR = re.compile(r"(?<!\d)(20\d{2})\s*[/\-–]\s*'?(\d{4}|\d{2})(?!\d)")
# 2024 tot 2030, 2024 t/m 2030, 2030-2024, 2024 → 2030: kale jaartallen, zoals DUO's JAAR ze heeft.
# Twee opeenvolgende jaren met een streepje (2024-2025) zijn een schooljaar, geen bereik.
_JAARBEREIK = re.compile(r"(?<![\d/'])(20\d{2})\s*(tot(?:\s+en\s+met)?|t/m|[-–→]|naar)\s*(20\d{2})(?![\d/])")
_CBS_SCHOOLJAAR = re.compile(r"^(\d{4})SJ\d{2}$")
# Elke CBS-periodecode: schooljaar (SJ), kalenderjaar (JJ), kwartaal (KW), maand (MM), ….
_CBS_PERIODECODE = re.compile(r"^\d{4}[A-Z]{2}\d{2}$")
_DUO_PERIODEKOLOMMEN = ("STUDIEJAAR", "JAAR")

# Jaarkolommen die geen schooljaar zijn en waarvan de bron niet zegt welk soort jaar het is
# (CH-41). Bewust geen omzetting: diplomajaar 2023 blijft diplomajaar 2023, tenzij een
# officiële bron onderbouwt welk studiejaar dat is.
GEEN_SCHOOLJAAR = {
    "DIPLOMAJAAR": (
        "DIPLOMAJAAR is het jaar van het diploma; DUO legt niet vast of dat een kalenderjaar of een "
        "studiejaar is. Diplomajaar 2023 is dus niet aantoonbaar studiejaar 2023/24."
    ),
}

# Elke DUO-kolom met een jaar erin, schooljaar of niet: een selectie-as, geen meetwaarde (#976).
JAARKOLOMMEN = frozenset({*_DUO_PERIODEKOLOMMEN, *GEEN_SCHOOLJAAR})


SCHOOLJAAR = "schooljaar"


def jaarsoort(kolom: str) -> str:
    """Wat een jaar in deze DUO-jaarkolom is, als woord voor een label (#904).

    'schooljaar' voor STUDIEJAAR en JAAR (peildatum 1 oktober: 2025 is 2025/26); voor een kolom uit GEEN_SCHOOLJAAR
    de naam van die kolom ('diplomajaar'), want dat jaar blijft een jaartal (CH-41).
    """
    if kolom in GEEN_SCHOOLJAAR:
        return kolom.lower()
    if kolom in _DUO_PERIODEKOLOMMEN:
        return SCHOOLJAAR
    raise ValueError(f"onbekende jaarkolom: {kolom}")


def _jaarpatroon(patroon: str) -> re.Pattern[str]:
    return re.compile(re.escape(patroon).replace(re.escape(domeinregels.JAAR), r"(\d{4})"), re.IGNORECASE)


def _jaarkolomregel(kolom: object) -> tuple[domeinregels.Jaarkolomregel, int] | None:
    """(regel, j) als de kolom het jaar in haar naam heeft volgens een jaarkolomregel (DIPMAN2025, #1591)."""
    for regel in domeinregels.laad().jaarkolommen:
        for patroon in regel.kolommen:
            if isinstance(kolom, str) and (treffer := _jaarpatroon(patroon).fullmatch(kolom.strip())):
                return regel, int(treffer.group(1))
    return None


def jaar_in_kolom(kolom: object) -> tuple[str, int] | None:
    """(betekenis, j) als de kolom het jaar in haar naam heeft volgens een jaarkolomregel (DIPMAN2025, #1591)."""
    gevonden = _jaarkolomregel(kolom)
    return None if gevonden is None else (gevonden[0].betekenis, gevonden[1])


def jaarzin(regel: domeinregels.Jaarkolomregel, j: int) -> str:
    """De gebruikerszin van de regel voor kolomjaar j: "Kolom 2025 telt … diplomajaar 2025 (peildatum 1 oktober 2025)."

    Voor de gebruiker, niet voor het model: geen <j>, geen opdracht."""
    return regel.gebruikerszin.replace(domeinregels.JAAR, str(j))


def jaarnoten(kolommen) -> list[str]:
    """Wat het Telling-blok zegt over de jaarkolommen van deze data die geen schooljaar zijn: DIPLOMAJAAR, en per
    jaar in een kolomnaam de gebruikerszin van de domeinregel (DIPMAN2025: diplomajaar 2025, peildatum 1 oktober 2025,
    #1591). Eén zin per jaar, oplopend; DIPMAN2025 en DIPVROUW2025 geven samen één zin. De `betekenis` met de
    aanwijzing aan het model blijft in de tool-uitvoer."""
    noten = [noot for kolom, noot in GEEN_SCHOOLJAAR.items() if kolom in kolommen]
    jaren = {gevonden for kolom in kolommen if (gevonden := _jaarkolomregel(kolom)) is not None}
    for regel, j in sorted(jaren, key=lambda gevonden: (gevonden[0].id, gevonden[1])):
        if (zin := jaarzin(regel, j)) not in noten:
            noten.append(zin)
    return noten


def _peilmomentregel(dataset: str | None) -> domeinregels.Jaarkolomregel | None:
    """De jaarkolomregel van de dataset die de bronregel een peilmoment geeft (#1593); None zonder."""
    return next((r for r in domeinregels.laad().jaarkolommen if dataset in r.datasets and r.peilmoment), None)


def kolomjaar(dataset: str | None, kolommen) -> int | None:
    """Het nieuwste jaar onder de kolommen die de jaarkolomregel met peilmoment van deze dataset noemt (DIPMAN2025 en
    DIPVROUW2024 geven 2025, #1593); None voor een ander bestand of zonder zo'n kolom."""
    if (regel := _peilmomentregel(dataset)) is None:
        return None
    jaren = [
        int(treffer.group(1))
        for kolom in kolommen
        if isinstance(kolom, str)
        for patroon in regel.kolommen
        if (treffer := _jaarpatroon(patroon).fullmatch(kolom.strip()))
    ]
    return max(jaren, default=None)


def kolompeilmoment(dataset: str | None, jaar: int | None) -> str | None:
    """Het peilmoment van de bronregel voor kolomjaar `jaar` ("peildatum 1 oktober 2025", #1593): het `peilmoment` van de
    jaarkolomregel van de dataset met het jaar ingevuld; None zonder jaar of zonder zo'n regel. Geen studiejaar: alleen
    wat de bron definieert (besluit 2026-12-12)."""
    if jaar is None or (regel := _peilmomentregel(dataset)) is None:
        return None
    return regel.peilmoment.replace(domeinregels.JAAR, str(jaar))


def _startjaar_uit_paar(start: str, eind: str) -> int | None:
    """Startjaar als `start` en `eind` samen één schooljaar vormen (2024 + 25, 2024 + 2025)."""
    begin = int(start)
    volgend = begin + 1 if len(eind) == 4 else (begin + 1) % 100
    return begin if int(eind) == volgend else None


def gevraagde_schooljaren(tekst: str) -> set[int]:
    """Startjaren van de schooljaren die de tekst eenduidig noemt."""
    jaren: set[int] = set()
    for start, eind in _SCHOOLJAAR.findall(tekst):
        if (jaar := _startjaar_uit_paar(start, eind)) is not None:
            jaren.add(jaar)
    return jaren


def startjaar_van_spelling(waarde) -> int | None:
    """Startjaar als `waarde` in zijn geheel één schooljaar spelt (2024/25, 2024/'25, 2024-2025, 2024SJ00).

    None voor al het andere, ook een kaal jaartal: dat kan net zo goed een kalenderjaar zijn.
    """
    tekst = str(waarde).strip()
    if match := _CBS_SCHOOLJAAR.match(tekst):
        return int(match.group(1))
    if match := _SCHOOLJAAR.fullmatch(tekst):
        return _startjaar_uit_paar(match.group(1), match.group(2))
    return None


def jaarbereiken(tekst: str) -> set[int]:
    """Begin- en eindjaar van elk bereik in kale jaartallen dat de tekst noemt."""
    jaren: set[int] = set()
    for begin, scheiding, eind in _JAARBEREIK.findall(tekst):
        if abs(int(begin) - int(eind)) == 1 and scheiding in "-–":
            continue
        jaren |= {int(begin), int(eind)}
    return jaren


def genoemd_bereik(tekst: str) -> tuple[int, int] | None:
    """Eerste en laatste startjaar van het periodebereik dat de tekst noemt; None zonder bereik."""
    jaren = gevraagde_schooljaren(tekst) | jaarbereiken(tekst)
    return (min(jaren), max(jaren)) if len(jaren) >= 2 else None


def schooljaarbereik(van: str, tot: str) -> tuple[int, int] | None:
    """Startjaren van twee periodelabels (2024/25); None als een van beide geen schooljaar is."""
    begin = next(iter(gevraagde_schooljaren(van)), None)
    eind = next(iter(gevraagde_schooljaren(tot)), None)
    return None if begin is None or eind is None else (begin, eind)


def label(startjaar: int) -> str:
    return f"{startjaar}/{(startjaar + 1) % 100:02d}"


STUDIEJAAR_LABEL = "STUDIEJAAR_LABEL"


def studiejaar_label(startjaar: int) -> str:
    """Het volledige label van een DUO-studiejaar: 2021 is 2021/2022 (#115)."""
    return f"{startjaar}/{startjaar + 1}"


def met_studiejaarlabel(df: pd.DataFrame) -> pd.DataFrame:
    """Zet naast een DUO-STUDIEJAAR het label, zodat het model de jaren niet zelf omrekent."""
    if "STUDIEJAAR" not in df.columns or STUDIEJAAR_LABEL in df.columns:
        return df
    jaren = pd.to_numeric(df["STUDIEJAAR"], errors="coerce")
    labels = jaren.map(lambda j: studiejaar_label(int(j)) if pd.notna(j) else None)
    return df.assign(**{STUDIEJAAR_LABEL: labels})


def met_labelkolom_in_groep(df: pd.DataFrame, group_by: list[str] | None) -> list[str] | None:
    """Groepeer je op STUDIEJAAR, dan reist het label mee: het hangt er één-op-één aan."""
    if group_by and "STUDIEJAAR" in group_by and STUDIEJAAR_LABEL in df.columns and STUDIEJAAR_LABEL not in group_by:
        return [*group_by, STUDIEJAAR_LABEL]
    return group_by


def labels(startjaren) -> list[str]:
    return [label(j) for j in startjaren or ()]


def broncode(bron: str, startjaar: int) -> str:
    """Hoe de bron dit schooljaar noemt, voor in een foutmelding aan het model."""
    return f"{startjaar}SJ00" if bron == "cbs" else f"STUDIEJAAR={startjaar}"


def startjaar(bron: str, waarde) -> int | None:
    """Startjaar van een periodewaarde; None als het geen schooljaar is (bijv. CBS-kalenderjaar)."""
    if bron == "cbs":
        match = _CBS_SCHOOLJAAR.match(str(waarde).strip())
        return int(match.group(1)) if match else None
    try:
        return int(float(waarde))
    except (TypeError, ValueError):
        return None


def is_periodecode(waarde) -> bool:
    """Of `waarde` een CBS-periodecode is (2024SJ00, 2024JJ00, 2024KW01, 2024MM01)."""
    return bool(_CBS_PERIODECODE.match(str(waarde).strip()))


def duo_periodekolom(kolommen) -> str | None:
    return next((k for k in _DUO_PERIODEKOLOMMEN if k in kolommen), None)


def dekking(df: pd.DataFrame, bron: str, kolom: str | None) -> tuple[int, ...] | None:
    """De schooljaren (startjaren) in `df`; () bij een lege selectie, None als onbekend."""
    if not kolom or kolom not in df.columns:
        return None
    if df.empty:
        return ()
    jaren = {startjaar(bron, v) for v in df[kolom].dropna().unique()} - {None}
    return tuple(sorted(jaren)) if jaren else None
