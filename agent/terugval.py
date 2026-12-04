"""Een vaste regel onder het antwoord als ROA voor de gevraagde regio terugviel op landelijke cijfers, uit code (#1100).

Op "Hoe staat de arbeidsmarkt voor Mbo4 - zorg en dienstverlening in Midden-Utrecht ervoor?" gaf get_roa_benchmark de
prognose voor Midden-Utrecht en de schoolverlatersinformatie landelijk, met de zin in `terugval`. Of die in het antwoord
kwam, hing van het model af: dan las een landelijk cijfer als regionaal. Nu zet de app de zin zelf onder het antwoord,
één keer; schreef het model hem letterlijk over, dan vervalt die kopie.
"""

import json
import re

from data.arbeidsmarkt import ROA_LANDELIJK
from tools.arbeidsmarkt import (
    ROA_ID,
    ROA_ONDERDELEN,
    ROA_SCHOOLVERLATERS_OUD,
    roa_blokken,
    roa_onderdeel_in_zin,
)

KOP = "**Regio:**"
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


def _ho_zin(parsed: dict) -> str | None:
    """Eén regel voor een ho-resultaat in een regio, per laag: wat landelijk is en wat voor de regio (#1391).

    Elk blok had zijn eigen `terugval`-zin; naast elkaar zeiden die over de prognose eerst "voor de regio" (niveau,
    subsector) en dan "landelijk" (opleidingstype). Nu noemt de regel elk onderdeel met de lagen waarin het landelijk
    is, en de regionale delen erbij."""
    regio = parsed.get("regio")
    if not isinstance(regio, str) or regio == ROA_LANDELIJK:
        return None
    sis = parsed.get("sis") if isinstance(parsed.get("sis"), str) else None
    landelijk: dict[str, list[str]] = {}
    regionaal: dict[str, list[str]] = {}
    for laag, blok in _ho_lagen(parsed):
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
            (landelijk if plek == ROA_LANDELIJK else regionaal).setdefault(naam, []).append(laag)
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


def _zinnen(tool_results: list[str]) -> tuple[list[str], list[str]]:
    """De zinnen voor de regel, en de `terugval`-zinnen per blok die een ho-regel vervangt (die vallen uit het
    antwoord als het model ze overschreef: los gelezen spreken ze elkaar tegen)."""
    zinnen: dict[str, None] = {}
    vervangen: dict[str, None] = {}
    for result in tool_results:
        if (parsed := _json(result)).get("dataset") != ROA_ID:
            continue
        blokzinnen = [
            zin.strip() for blok in roa_blokken(parsed) if isinstance(zin := blok.get("terugval"), str) and zin.strip()
        ]
        if isinstance(parsed.get("ho_opleiding"), dict) and (ho_zin := _ho_zin(parsed)):
            zinnen[ho_zin] = None
            vervangen.update(dict.fromkeys(z for z in blokzinnen if z != ho_zin))
        else:
            zinnen.update(dict.fromkeys(blokzinnen))
    return list(zinnen), [z for z in vervangen if z not in zinnen]


def terugvalzinnen(tool_results: list[str]) -> list[str]:
    """De zinnen van de Regio-regel uit de ROA-resultaten van de beurt, elk één keer: de `terugval`-zin, en bij een
    ho-onderdeel één zin per laag (`_ho_zin`)."""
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
