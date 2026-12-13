"""Een vaste regel onder het antwoord als ROA voor de gevraagde regio terugviel op landelijke cijfers, uit code (#1100).

Op "Hoe staat de arbeidsmarkt voor Mbo4 - zorg en dienstverlening in Midden-Utrecht ervoor?" gaf get_roa_benchmark de
prognose voor Midden-Utrecht en de schoolverlatersinformatie landelijk, met de zin in `terugval`. Of die in het antwoord
kwam, hing van het model af: dan las een landelijk cijfer als regionaal. Nu zet de app de zin zelf onder het antwoord,
één keer; schreef het model hem letterlijk over, dan vervalt die kopie.

Twee of meer mbo-resultaten in dezelfde regio met elk een andere zin (een opleidingstype, alleen landelijk, naast een
subsector, ook per regio) krijgen samen één zin per laag, net als een ho-resultaat (#1391, #1612): naast elkaar zeiden
hun zinnen eerst dat de prognose voor de regio landelijk is en daarna niets meer over de prognose.
"""

import json
import logging
import re

from data import arbeidsmarkt
from data.arbeidsmarkt import ROA_LANDELIJK
from tools.arbeidsmarkt import (
    ROA_ID,
    ROA_ONDERDELEN,
    ROA_SCHOOLVERLATERS_OUD,
    roa_blokken,
    roa_onderdeel_in_zin,
)

logger = logging.getLogger(__name__)

KOP = "**Regio:**"
# De laag van een mbo-resultaat (`roa_categorielaag`) zoals de regel haar noemt, in de volgorde van grof naar fijn.
_MBO_LAAGNAMEN = {"niveau": "niveau", "sector": "sector", "subsector": "subsector", "type": "opleidingstype"}
_LAAGVOLGORDE = tuple(_MBO_LAAGNAMEN.values())
_LEGE_REGELS = re.compile(r"\n{3,}")
# Wat er van een regel overblijft als de zin eruit is en die regel verder niets zei: leeg, een opsommingsteken, de kop.
_RESTEN = {"", "-", "*", "+", KOP}


def _json(result: str) -> dict:
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _opsomming(delen: list[str]) -> str:
    return delen[0] if len(delen) == 1 else f"{', '.join(delen[:-1])} en {delen[-1]}"


def _ho_lagen(parsed: dict) -> list[tuple[str, dict]]:
    """De blokken van een ho-resultaat met de naam van hun laag: het niveau, de gekoppelde subsector of sector, het
    opleidingstype."""
    ho = parsed["ho_opleiding"]
    koppelingen = [k for k in (ho.get("koppeling") or {}).values() if isinstance(k, dict)]
    categorie = "/".join(dict.fromkeys(laag for k in koppelingen for laag in ("subsector", "sector") if laag in k))
    lagen = [("niveau", parsed)]
    for sleutel, naam in (("categorie", categorie or "categorie"), ("opleidingstype", "opleidingstype")):
        if isinstance(blok := ho.get(sleutel), dict):
            lagen.append((naam, blok))
    return lagen


def _regio(parsed: dict) -> str | None:
    """De gevraagde regio van een resultaat; None landelijk of zonder regio."""
    regio = parsed.get("regio")
    return regio if isinstance(regio, str) and regio != ROA_LANDELIJK else None


def _sis(parsed: dict) -> str | None:
    return parsed.get("sis") if isinstance(parsed.get("sis"), str) else None


def _ho_zin(parsed: dict) -> str | None:
    """Eén regel voor een ho-resultaat in een regio, per laag: wat landelijk is en wat voor de regio (#1391).

    Elk blok had zijn eigen `terugval`-zin; naast elkaar zeiden die over de prognose eerst "voor de regio" (niveau,
    subsector) en dan "landelijk" (opleidingstype). Nu noemt de regel elk onderdeel met de lagen waarin het landelijk
    is, en de regionale delen erbij."""
    if not (regio := _regio(parsed)):
        return None
    return _laagzin(regio, _sis(parsed), _ho_lagen(parsed))


def _mbo_laag(parsed: dict) -> str | None:
    """De laag van een resultaat zonder ho-onderdeel, zoals de tool haar las (`roa_categorielaag`, #1500): "niveau"
    zonder sector, anders sector, subsector of opleidingstype. None als ze niet vast te stellen is."""
    namen = {naam for sleutel in ROA_ONDERDELEN for naam in (parsed.get(sleutel) or {})}
    if namen and not any(" - " in naam for naam in namen):
        return "niveau"
    if len(namen) != 1:
        return None
    try:
        lagen = arbeidsmarkt.roa_sectorlagen(next(iter(namen)))
        laag = arbeidsmarkt.roa_categorielaag(lagen, parsed["regio"]) if lagen else None
    except Exception as exc:  # de regel valt dan terug op de zinnen van de tool, het antwoord gaat door
        logger.warning("ROA-laag niet vast te stellen voor de Regio-regel: %s", type(exc).__name__)
        return None
    return _MBO_LAAGNAMEN.get(laag) if laag else None


def _mbo_zin(resultaten: list[dict]) -> str | None:
    """Eén regel voor de mbo-resultaten van één regio, per laag (#1612); None als een laag niet vast te stellen is."""
    lagen = [(laag, parsed) for parsed in resultaten if (laag := _mbo_laag(parsed))]
    if len(lagen) < len(resultaten):
        return None
    lagen.sort(key=lambda lb: _LAAGVOLGORDE.index(lb[0]))
    return _laagzin(resultaten[0]["regio"], _sis(resultaten[0]), lagen)


def _laagzin(regio: str, sis: str | None, lagen: list[tuple[str, dict]]) -> str | None:
    """De zin over `regio` per laag: elk onderdeel met de lagen waarin het landelijk is, en de regionale erbij. Een
    laag staat per onderdeel één keer; None als niets landelijk is."""
    landelijk: dict[str, list[str]] = {}
    regionaal: dict[str, list[str]] = {}
    for laag, blok in lagen:
        herkomst = blok.get("herkomst")
        if not isinstance(herkomst, dict):
            continue
        for sleutel, plek in herkomst.items():
            if sleutel == ROA_SCHOOLVERLATERS_OUD:
                naam = "schoolverlaters (SIS 2024)"
            elif sleutel in ROA_ONDERDELEN:
                naam = roa_onderdeel_in_zin(sleutel, sis)
            else:
                continue
            per_laag = (landelijk if plek == ROA_LANDELIJK else regionaal).setdefault(naam, [])
            if laag not in per_laag:
                per_laag.append(laag)
    if not landelijk:
        return None

    def delen(per_onderdeel: dict[str, list[str]], tussen: str) -> str:
        # Onderdelen met dezelfde lagen samen: "schoolverlaters en prognose tot 2030 per opleidingstype".
        groepen: dict[tuple[str, ...], list[str]] = {}
        for naam, lagen in per_onderdeel.items():
            groepen.setdefault(tuple(lagen), []).append(naam)
        return tussen.join(f"{_opsomming(namen)} per {_opsomming(list(lagen))}" for lagen, namen in groepen.items())

    zin = (
        f"ROA heeft voor {regio} geen cijfers voor {delen(landelijk, ', en voor ')}; daar staan de landelijke cijfers."
    )
    if any("opleidingstype" in lagen for lagen in landelijk.values()):
        zin += " ROA publiceert opleidingstypen niet per regio."
    if regionaal:
        zin += f" Wel voor {regio}: {delen(regionaal, '; ')}."
    return zin


def _blokzinnen(parsed: dict) -> list[str]:
    return [zin.strip() for blok in roa_blokken(parsed) if isinstance(zin := blok.get("terugval"), str) and zin.strip()]


def _mbo_zinnen(resultaten: list[dict]) -> dict[int, str]:
    """Per regio met mbo-resultaten die elk een andere zin hebben: de zin per laag, bij de plek van het eerste
    resultaat van die regio (#1612). Eén resultaat, of steeds dezelfde zin: geen; dan blijft de zin van de tool."""
    per_regio: dict[str, list[tuple[int, dict]]] = {}
    for plek, parsed in enumerate(resultaten):
        if not isinstance(parsed.get("ho_opleiding"), dict) and (regio := _regio(parsed)):
            per_regio.setdefault(regio, []).append((plek, parsed))
    uit: dict[int, str] = {}
    for groep in per_regio.values():
        if len({z for _, parsed in groep for z in _blokzinnen(parsed)}) < 2:
            continue
        if zin := _mbo_zin([parsed for _, parsed in groep]):
            uit[groep[0][0]] = zin
    return uit


def _zinnen(tool_results: list[str]) -> tuple[list[str], list[str]]:
    """De zinnen voor de regel, en de `terugval`-zinnen per blok die een regel per laag vervangt (die vallen uit het
    antwoord als het model ze overschreef: los gelezen spreken ze elkaar tegen)."""
    zinnen: dict[str, None] = {}
    vervangen: dict[str, None] = {}
    resultaten = [parsed for result in tool_results if (parsed := _json(result)).get("dataset") == ROA_ID]
    mbo_zinnen = _mbo_zinnen(resultaten)
    mbo_regios = {resultaten[plek]["regio"] for plek in mbo_zinnen}
    for plek, parsed in enumerate(resultaten):
        blokzinnen = _blokzinnen(parsed)
        if isinstance(parsed.get("ho_opleiding"), dict) and (ho_zin := _ho_zin(parsed)):
            zinnen[ho_zin] = None
            vervangen.update(dict.fromkeys(z for z in blokzinnen if z != ho_zin))
        elif not isinstance(parsed.get("ho_opleiding"), dict) and _regio(parsed) in mbo_regios:
            if mbo_zin := mbo_zinnen.get(plek):
                zinnen[mbo_zin] = None
            vervangen.update(dict.fromkeys(blokzinnen))
        else:
            zinnen.update(dict.fromkeys(blokzinnen))
    return list(zinnen), [z for z in vervangen if z not in zinnen]


def terugvalzinnen(tool_results: list[str]) -> list[str]:
    """De zinnen van de Regio-regel uit de ROA-resultaten van de beurt, elk één keer: de `terugval`-zin, en bij een
    ho-onderdeel of bij mbo-resultaten met verschillende zinnen in dezelfde regio één zin per laag (`_ho_zin`,
    `_mbo_zinnen`)."""
    return _zinnen(tool_results)[0]


def _zonder_zin(tekst: str, zin: str) -> str:
    """De tekst zonder de letterlijke zin; een regel die daarna niets meer zegt, vervalt."""
    regels = []
    for regel in tekst.split("\n"):
        if zin in regel:
            regel = regel.replace(f" {zin}", "").replace(f"{zin} ", "").replace(zin, "").rstrip()
            if regel.strip() in _RESTEN:
                continue
        regels.append(regel)
    return _LEGE_REGELS.sub("\n\n", "\n".join(regels)).strip("\n")


def met_terugval(tekst: str, tool_results: list[str]) -> str:
    """Het antwoord met de terugvalregel eronder, als ROA voor de regio landelijke cijfers gaf; anders ongewijzigd."""
    zinnen, vervangen = _zinnen(tool_results)
    if not zinnen or not tekst.strip():
        return tekst
    for zin in [*zinnen, *vervangen]:
        if zin in tekst:
            tekst = _zonder_zin(tekst, zin)
    regel = f"{KOP} {' '.join(zinnen)}"
    return f"{tekst.rstrip()}\n\n{regel}" if tekst.strip() else regel
