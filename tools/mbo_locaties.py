"""Hoofdinschrijvingen mbo per onderwijslocatie, plaats, gemeente of arbeidsmarktregio, uit de CSV's van DUO.

De bron en de parser staan in `onderwijsbronnen.duo.mbo_locaties`: per jaar (peildatum 1 oktober) een locatie- en een
aanbiedersbestand, de soort uit de kop, een markering voor elk onderdrukt aantal. Hier staat het beleid: welk gebied
(plaats, gemeente of arbeidsmarktregio van de locatie) en welke instelling, welke jaren, welke rijen het model ziet, en
de sommen die de code maakt zodat het model niets optelt.

Anders dan de andere mbo-bestanden telt deze bron per locatie: de grens "aantallen alleen per hoofdvestiging" van
`tools/regiolocaties.py` geldt hier niet. Wel telt hij hoofdinschrijvingen, zonder uitsplitsing naar opleiding, en
wijkt zijn som per instelling af van de aantallen per instelling in mbo-studenten-per-instelling: dat staat in het
resultaat (`telling`, `noot`) en in het Telling-blok onder het antwoord (`telregels`).

Gemeente en regio: de bron noemt de plaats van de locatie, geen gemeente. De gemeente komt uit de CBS-indeling van
woonplaatsen (`data/woonplaatsen.py`); een woonplaatsnaam in meer gemeenten (Velp, Hoorn, Beek, Valkenburg) krijgt
geen gemeente, geen gok. De arbeidsmarktregio komt uit de bron zelf (de locatiebestanden van 2024 en 2025, ook voor
dezelfde locatiecode in de andere jaren), anders uit de gemeente en de CBS-indeling 86247NED (`data/arbeidsmarktregio.py`).
Op 13-12-2026 gaven beide indelingen voor elke locatie met één gemeente dezelfde regio.

Licentie: op de open onderwijsdata van DUO rust een CC0-verklaring (`tools.beschikbaarheid.mbo_locaties`).
"""

from __future__ import annotations

import json
from typing import Any

from onderwijsbronnen.duo import mbo_locaties as ml

from core import actualiteit, brongebruik
from core.config import TOOL_RESULT_MAX_CHARS
from data import arbeidsmarktregio, instellingen, woonplaatsen

from . import beschikbaarheid, fouten
from .buiten_de_bron import ALLEEN_AANBIEDEN

BRONNAAM = "DUO"
BRONTITEL = ml.TITEL
# Het ID in het bron:id-contract en in de catalogus (`duo:mbo-studenten-locatie`, een record buiten CKAN).
CATALOGUS_ID = "mbo-studenten-locatie"
DATASET = f"duo:{CATALOGUS_ID}"
LICENTIE = beschikbaarheid.DUO_LICENTIE
_HEADERS = {"User-Agent": "openEDUdata+ (onderwijsdata-chat)"}
# Zoveel locatierijen hooguit; de sommen per jaar, instelling en gemeente gaan over alle rijen van de selectie.
MAX_LOCATIES = 40
NIVEAUS = (ml.LOCATIE, ml.AANBIEDER)
REGIO_INDELING = (
    f"CBS {arbeidsmarktregio.bron()['tabel']} ({arbeidsmarktregio.bron()['titel']}) via de gemeente van de plaats"
)

TELLING = (
    "Hoofdinschrijvingen mbo op peildatum 1 oktober van elk jaar: per instelling per student één inschrijving (bol en "
    "bbl, bekostigd en niet-bekostigd, en examendeelnemers), geen unieke personen, en zonder uitsplitsing naar "
    "opleiding, niveau of leerweg."
)
VERSCHIL_MET_INSTELLING = (
    "Een aantal per locatie is een andere telling dan het aantal per instelling in de andere mbo-bestanden van DUO "
    "(mbo-studenten-per-instelling): de som over de locaties van een instelling kan daarvan afwijken. Tel een "
    "locatietelling niet op bij een instellingstotaal en meng ze niet zonder dat te zeggen."
)

# De metadata van de bron (M1): bron-URL en bestandsnamen, licentie, peil- en publicatiedatum, scope, onderdrukking en
# de definitie van elke grootheid. De data zelf noemt de bestanden die ze las (`bron.bestanden` in de uitkomst).
METADATA: dict[str, Any] = {
    "bron": f"{BRONNAAM}, {BRONTITEL}",
    "url": ml.INDEX,
    "bestandsnamen": dict(ml.BESTANDSNAMEN),
    "licentie": LICENTIE,
    "peildatum": "1 oktober van elk jaar (2021-2025)",
    "publicatiedatum": "21-01-2026 (het jaar 2025; elk jaar heeft een eigen publicatiedatum)",
    "jaren": list(ml.BEKENDE_JAREN),
    "scope": ml.SCOPE,
    "onderdrukking": ml.ONDERDRUKKINGSREGEL,
    "definities": {
        **ml.DEFINITIES,
        "arbeidsmarktregio": f"{ml.DEFINITIES['arbeidsmarktregio']} Anders: {REGIO_INDELING}.",
    },
}

NIET_BESCHIKBAAR = (
    "De mbo-studenten per onderwijslocatie van DUO zijn in deze omgeving nog niet beschikbaar: de licentie is nog niet "
    "bevestigd. Noem geen cijfers en schat er geen."
)
_NOOT = (
    "Noem in het antwoord de bron (DUO, Mbo-studenten per onderwijslocatie en onderwijsaanbieder), de peildatum 1 "
    "oktober van het jaar en dat het hoofdinschrijvingen zijn, zonder uitsplitsing naar opleiding. Neem de getallen "
    "letterlijk over en reken niets zelf: de sommen staan in `totaal_per_jaar`, `per_instelling` en `per_gemeente`. "
    f"{VERSCHIL_MET_INSTELLING} Het laatste jaar is voorlopig: zeg dat."
)
_NOOT_ONDERDRUKT = (
    "In deze cijfers zijn aantallen onderdrukt (<5, 1 tot en met 4): noem ze '<5', nooit 0, reken ze niet terug, en "
    "noem een som met `ondergrens` een ondergrens ('minstens')."
)
_NOOT_WEGGELATEN = (
    f"Niet alle locaties passen: hier staan er hooguit {MAX_LOCATIES} (`weggelaten_locaties`); de sommen gaan wel over "
    "alle. Noem geen cijfer van een locatie die hier niet staat; vraag met een kleiner gebied, een instelling of een jaar."
)
_NOOT_AANBIEDER = (
    "Dit zijn de rijen per onderwijsaanbieder op een locatie (het aanbiedersbestand). Het locatiebestand is apart "
    "onderdrukt: tel aanbieders niet op tot een locatieaantal en vergelijk ze niet zonder dat te zeggen."
)
_NOOT_GEEN_GEMEENTE = (
    "Locaties in een woonplaats met een naam die in meer gemeenten bestaat ({plaatsen}) hebben geen gemeente en tellen "
    "niet mee bij een filter op gemeente; filter op de plaats voor die locaties."
)


_haler = actualiteit.Voorwaardelijk(headers=_HEADERS)


@actualiteit.Lading
def _bron() -> ml.MboLocaties:
    """Alle jaren op de pagina, een dag bewaard; daarna met If-Modified-Since opnieuw gevraagd (tien CSV's, samen
    ongeveer 1 MB, één nieuw jaar per jaar). Het nieuwste jaar meldt zich bij het brongebruik (core/brongebruik.py)."""
    data = ml.laad(_haler)
    jaar = data.jaren()[-1]
    bestand = data.tabel(ml.LOCATIE, jaar).bestand
    brongebruik.meld(
        {
            "bron": BRONNAAM,
            "dataset": CATALOGUS_ID,
            "editie": f"{data.jaren()[0]}-{jaar}",
            "peildatum": bestand.peildatum,
            "versie": bestand.publicatiedatum,
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return data


def _gemeenten_per_plaats() -> dict[str, list[str]]:
    return {naam.casefold(): codes for naam, codes in woonplaatsen.woonplaatsen().items()}


def _gemeente(plaats: str | None, indeling: dict[str, list[str]]) -> str | None:
    """De gemeentecode van een woonplaats; None als de naam onbekend is of in meer gemeenten ligt."""
    codes = indeling.get((plaats or "").casefold()) or []
    return codes[0] if len(codes) == 1 else None


def _gemeentecode(naam: str) -> str | None:
    zoek = naam.strip().casefold()
    return next((code for code, g in woonplaatsen.gemeenten().items() if g["naam"].casefold() == zoek), None)


def _regionaam(naam: str) -> str | None:
    zoek = naam.strip().casefold()
    return next((r for r in sorted(set(arbeidsmarktregio.gemeenten().values())) if r.casefold() == zoek), None)


def _getal(waarde: ml.Aantal) -> int | str:
    return waarde.code if isinstance(waarde, ml.Markering) else waarde


def _som(rijen: list[ml.Rij]) -> dict:
    """De som van de aantallen; met een onderdrukte cel erin een ondergrens, met het aantal onderdrukte cellen."""
    onderdrukt = sum(1 for r in rijen if isinstance(r.aantal, ml.Markering))
    uit: dict = {"aantal": sum(r.aantal for r in rijen if isinstance(r.aantal, int)), "rijen": len(rijen)}
    if onderdrukt:
        uit |= {"onderdrukte_cellen": onderdrukt, "ondergrens": True}
    return uit


def _bronblok(data: ml.MboLocaties, jaren: list[int], soort: str) -> dict:
    bestanden = [data.tabel(soort, j).bestand for j in jaren]
    laatste = bestanden[-1]
    uit: dict = {
        "naam": f"{BRONNAAM}, {BRONTITEL}",
        "url": ml.INDEX,
        "editie": str(jaren[0]) if len(jaren) == 1 else f"{jaren[0]}-{jaren[-1]}",
        "peildatum": laatste.peildatum
        if len(jaren) == 1
        else f"1 oktober van elk jaar, {jaren[0]} tot en met {jaren[-1]}",
        "versie": laatste.publicatiedatum if len(jaren) == 1 else f"{laatste.publicatiedatum} (jaar {laatste.jaar})",
        "licentie": LICENTIE,
        "bestanden": [
            {
                "jaar": b.jaar,
                "bestand": b.naam,
                "peildatum": ml.datum(b.peildatum),
                "publicatiedatum": ml.datum(b.publicatiedatum),
            }
            for b in bestanden
        ],
    }
    if jaren[-1] == data.jaren()[-1]:
        uit["voorlopig"] = [jaren[-1]]
    return uit


def _regio_per_locatie(data: ml.MboLocaties) -> dict[str, str]:
    """De arbeidsmarktregio die DUO zelf bij een locatiecode noemt, uit welk jaar ook (de nieuwste wint)."""
    uit: dict[str, str] = {}
    for r in data.rijen(ml.LOCATIE):
        if r.onderwijslocatie and r.arbeidsmarktregio:
            uit[r.onderwijslocatie] = r.arbeidsmarktregio
    return uit


def _sleutel(r: ml.Rij) -> tuple:
    return (r.instellingscode, r.onderwijsaanbieder or "", r.onderwijslocatie or "")


def uitkomst(
    data: ml.MboLocaties,
    *,
    plaats: str | None = None,
    gemeente: str | None = None,
    regio: str | None = None,
    codes: list[str] | None = None,
    instelling: str | None = None,
    jaar: int | None = None,
    niveau: str = ml.LOCATIE,
) -> dict | None:
    """De selectie als dict: per locatie de aantallen per jaar, en de sommen per jaar, instelling en gemeente. None
    als geen rij in de selectie valt. `gemeente` is een gemeentecode, `regio` een regionaam uit de CBS-indeling."""
    indeling = _gemeenten_per_plaats()
    gemeenten = woonplaatsen.gemeenten()
    bron_regio = _regio_per_locatie(data)
    jaren = [jaar] if jaar is not None else data.jaren()
    rijen: list[tuple[ml.Rij, str | None, str | None, str | None]] = []  # rij, gemeentecode, regio, herkomst van regio
    zonder_gemeente: set[str] = set()
    for r in data.rijen(niveau):
        if r.jaar not in jaren or (codes and r.instellingscode not in codes):
            continue
        if plaats and (r.plaats or "").casefold() != plaats.strip().casefold():
            continue
        code = _gemeente(r.plaats, indeling)
        if code is None and r.plaats and len(indeling.get(r.plaats.casefold(), [])) > 1:
            zonder_gemeente.add(r.plaats)
        if gemeente and code != gemeente:
            continue
        regionaam = r.arbeidsmarktregio or bron_regio.get(r.onderwijslocatie or "")
        herkomst = "DUO" if regionaam else None
        if regionaam is None and code and (regionaam := arbeidsmarktregio.van_gemeente(code)):
            herkomst = "CBS"
        if regio and regionaam != regio:
            continue
        rijen.append((r, code, regionaam, herkomst))
    if not rijen:
        return None

    locaties: dict[tuple, dict] = {}
    for r, code, regionaam, herkomst in rijen:
        blok = locaties.setdefault(
            _sleutel(r),
            {
                "instellingscode": r.instellingscode,
                "instelling": r.instelling,
                **({"onderwijsaanbieder": r.onderwijsaanbieder, "naam_onderwijsaanbieder": r.naam_onderwijsaanbieder}
                   if niveau == ml.AANBIEDER else {}),
                "onderwijslocatie": r.onderwijslocatie or "onbekend",
                "plaats": r.plaats,
                "gemeente": gemeenten[code]["naam"] if code else None,
                "arbeidsmarktregio": regionaam,
                "adres": r.adres,
                "aantallen": {},
            },
        )  # fmt: skip
        if herkomst == "CBS":
            blok["regio_uit"] = REGIO_INDELING
        blok["aantallen"][str(r.jaar)] = _getal(r.aantal)
        blok["instelling"] = r.instelling  # de naam van het nieuwste jaar
        blok["adres"] = r.adres or blok["adres"]

    per_jaar = {
        str(j): _som([r for r, *_ in rijen if r.jaar == j]) for j in jaren if any(r.jaar == j for r, *_ in rijen)
    }
    per_instelling = {}
    for c in dict.fromkeys(r.instellingscode for r, *_ in rijen):
        eigen = [r for r, *_ in rijen if r.instellingscode == c]
        per_instelling[c] = {
            "instelling": eigen[-1].instelling,
            "per_jaar": {
                str(j): _som([r for r in eigen if r.jaar == j]) for j in jaren if any(r.jaar == j for r in eigen)
            },
        }
    per_gemeente = {}
    if regio or (not plaats and not gemeente):
        for naam in sorted({gemeenten[c]["naam"] if c else "zonder gemeente" for _, c, *_ in rijen}):
            eigen = [r for r, c, *_ in rijen if (gemeenten[c]["naam"] if c else "zonder gemeente") == naam]
            per_gemeente[naam] = {
                str(j): _som([r for r in eigen if r.jaar == j]) for j in jaren if any(r.jaar == j for r in eigen)
            }

    markeringen = {m.code: m.reden for m in ml.MARKERINGEN.values() if any(r.aantal is m for r, *_ in rijen)}
    noten = [_NOOT]
    if ml.ONDERDRUKT.code in markeringen:
        noten.append(_NOOT_ONDERDRUKT)
    if niveau == ml.AANBIEDER:
        noten.append(_NOOT_AANBIEDER)
    if gemeente and zonder_gemeente:
        noten.append(_NOOT_GEEN_GEMEENTE.format(plaatsen=", ".join(sorted(zonder_gemeente))))
    gekozen = list(locaties.values())
    weggelaten = max(0, len(gekozen) - MAX_LOCATIES)
    if weggelaten:
        noten.append(_NOOT_WEGGELATEN)
    selectie = {
        k: v
        for k, v in {
            "plaats": plaats,
            "gemeente": gemeenten[gemeente]["naam"] if gemeente else None,
            "arbeidsmarktregio": regio,
            "instelling": instelling,
            "jaren": jaren,
            "niveau": niveau,
        }.items()
        if v
    }
    # Wat het model altijd moet zien staat vóór de rijen: agent/loop.py kapt een te lang resultaat aan het eind af.
    uit: dict = {
        "dataset": DATASET,
        "noot": " ".join(noten),
        "telling": TELLING,
        "uitsplitsing_naar_opleiding": False,
        "verschil_met_instellingstotalen": VERSCHIL_MET_INSTELLING,
        "selectie": selectie,
        "bron": _bronblok(data, jaren, niveau),
        "onderdrukking": ml.ONDERDRUKKINGSREGEL,
    }
    if markeringen:
        uit["markeringen"] = markeringen
    uit["totaal_per_jaar"] = per_jaar
    if len(per_instelling) > 1:
        uit["per_instelling"] = per_instelling
    if len(per_gemeente) > 1:
        uit["per_gemeente"] = per_gemeente
    uit["locaties"] = gekozen[:MAX_LOCATIES]
    if weggelaten:
        uit["weggelaten_locaties"] = weggelaten
    return uit


def telregels(parsed: dict) -> list[str]:
    """De vaste regels voor het Telling-blok onder het antwoord (agent/telling.py): uit code, niet uit het resultaat;
    alleen of er onderdrukte cellen in zaten komt uit de uitkomst."""
    regels = [TELLING, VERSCHIL_MET_INSTELLING]
    if isinstance(parsed.get("markeringen"), dict) and ml.ONDERDRUKT.code in parsed["markeringen"]:
        regels.append(
            "Aantallen van 1 tot en met 4 zijn door DUO onderdrukt (<5); een som met zo'n cel is een ondergrens."
        )
    return regels


def _binnen_de_grens(uit: dict) -> str:
    """Het toolresultaat binnen TOOL_RESULT_MAX_CHARS: past het niet, dan vallen locaties van achteren weg (de sommen
    blijven), met `weggelaten_locaties` erbij."""
    tekst = _tekst(uit)
    while len(tekst) > TOOL_RESULT_MAX_CHARS and len(uit["locaties"]) > 1:
        uit["locaties"].pop()
        uit["weggelaten_locaties"] = uit.get("weggelaten_locaties", 0) + 1
        if _NOOT_WEGGELATEN not in uit["noot"]:
            uit["noot"] += f" {_NOOT_WEGGELATEN}"
        tekst = _tekst(uit)
    return tekst


def _tekst(uit: dict) -> str:
    return json.dumps(uit, ensure_ascii=False, separators=(",", ":"))


def _weiger(tekst: str) -> str:
    return fouten.melding(fouten.Fout.BRON_WEIGERT, tekst)


def get_mbo_studenten_locatie(
    plaats: str | None = None,
    gemeente: str | None = None,
    arbeidsmarktregio: str | None = None,
    instelling: str | None = None,
    jaar: int | str | None = None,
    niveau: str | None = None,
) -> str:
    """Hoofdinschrijvingen mbo per onderwijslocatie in een plaats, gemeente of arbeidsmarktregio, of van een
    instelling, per jaar (peildatum 1 oktober), met de sommen uit code."""
    if not beschikbaarheid.mbo_locaties():
        return NIET_BESCHIKBAAR
    plaats, gemeente, regio, instelling = (
        str(w or "").strip() or None for w in (plaats, gemeente, arbeidsmarktregio, instelling)
    )
    niveau = str(niveau or "").strip() or ml.LOCATIE
    if niveau not in NIVEAUS:
        return _weiger(f"Onbekend niveau {niveau!r}; kies uit {', '.join(NIVEAUS)} of laat het weg.")
    if not any((plaats, gemeente, regio, instelling)):
        return _weiger(
            "Geef een plaats, gemeente, arbeidsmarktregio of instelling: zonder gebied of instelling zijn het alle "
            "locaties van Nederland."
        )
    gemeentecode = None
    if gemeente and (gemeentecode := _gemeentecode(gemeente)) is None:
        return _weiger(f"Onbekende gemeente {gemeente!r}: de CBS-indeling kent deze naam niet. Geen gok.")
    regionaam = None
    if regio and (regionaam := _regionaam(regio)) is None:
        regios = ", ".join(sorted(set(arbeidsmarktregio_namen())))
        return _weiger(f"Onbekende arbeidsmarktregio {regio!r}; kies uit: {regios}.")
    codes = None
    naam = None
    if instelling:
        profiel = instellingen.instellingsprofiel(instelling)
        if profiel is None:
            return _weiger(
                f"Onbekende instelling {instelling!r}: het register kent deze naam of alias niet. Geen gok; controleer de "
                "naam, bijvoorbeeld met get_rio_instelling."
            )
        if profiel.get("sector") != "mbo":
            return _weiger(
                f"{profiel['naam']} is een {profiel.get('sector')}-instelling. Deze bron van DUO telt alleen "
                f"mbo-hoofdinschrijvingen; noem geen cijfers uit deze bron. {ALLEEN_AANBIEDEN}"
            )
        codes = list(dict.fromkeys(profiel.get("instellingscodes") or [profiel["instellingscode"]]))
        naam = profiel["naam"]
    try:
        data = _bron()
    except ml.MboLocatiesOnbereikbaar as e:
        oorzaak = e.__cause__ if isinstance(e.__cause__, Exception) else e
        return fouten.bronfout(BRONNAAM, oorzaak, f" {BRONTITEL}.")
    except ml.MboLocatiesAfwijkend as e:
        return fouten.melding(
            fouten.Fout.BRON_FOUT,
            f"{BRONNAAM}: een bestand van de mbo-studenten per onderwijslocatie wijkt af van de bekende opbouw ({e}). "
            "Geen cijfers; noem geen schatting.",
        )
    jaartal = None
    if jaar not in (None, ""):
        try:
            jaartal = int(str(jaar).strip())
        except ValueError:
            jaartal = None
        if jaartal not in data.jaren():
            jaren = ", ".join(map(str, data.jaren()))
            return _weiger(f"Geen bestand voor jaar {jaar!r}; de bron heeft peildatum 1 oktober van {jaren}.")
    uit = uitkomst(
        data,
        plaats=plaats,
        gemeente=gemeentecode,
        regio=regionaam,
        codes=codes,
        instelling=naam,
        jaar=jaartal,
        niveau=niveau,
    )
    if uit is None:
        gebied = ", ".join(w for w in (plaats, gemeente, regionaam, naam) if w)
        return (
            f"Geen mbo-onderwijslocatie met hoofdinschrijvingen in deze selectie ({gebied}) in {BRONTITEL} van DUO, "
            f"peildatum 1 oktober van {', '.join(map(str, [jaartal] if jaartal else data.jaren()))}. Noem geen cijfers. "
            f"{ALLEEN_AANBIEDEN}"
        )
    return _binnen_de_grens(uit)


def arbeidsmarktregio_namen() -> list[str]:
    return sorted(set(arbeidsmarktregio.gemeenten().values()))
