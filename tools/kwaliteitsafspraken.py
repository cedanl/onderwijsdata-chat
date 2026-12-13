"""De indicatoren van de Kwaliteitsafspraken mbo 2024-2027 van één mbo-instelling, uit het bestand van DUO.

De bron en de parsers staan in `onderwijsbronnen.duo.kwaliteitsafspraken`: de nieuwste levering, zes tabbladen met
elk een eigen parser, een markering voor elke cel zonder getal. Hier staat het beleid: welke instelling (alleen mbo),
welke rijen het model ziet (zonder `indicator` alleen de totaalrij van de instelling per indicator; met `indicator`
ook de uitsplitsing, met `opleiding` gefilterd), de definities, de kanttekening bij de vsv en de noot. Het model rekent
niets: het enige afgeleide getal, het verschil tussen de laatste twee jaren, komt uit de code en ontbreekt zodra een
van beide jaren een markering is.

Licentie: op de open onderwijsdata van DUO rust een CC0-verklaring; zonder bevestigde licentie geeft de tool op
playground en productie alleen een melding (`tools.beschikbaarheid.kwaliteitsafspraken`). De JOB-monitor in hetzelfde
bestand wordt niet gelezen: hergebruik van die enquêtecijfers is niet bevestigd.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from onderwijsbronnen.duo import kwaliteitsafspraken as ka

from core import actualiteit, brongebruik
from core.config import TOOL_RESULT_MAX_CHARS
from data import instellingen

from . import beschikbaarheid, fouten
from .buiten_de_bron import ALLEEN_AANBIEDEN

BRONNAAM = "DUO"
BRONTITEL = ka.TITEL
# Het ID in het bron:id-contract en in de catalogus (`duo:kwaliteitsafspraken`, een record buiten CKAN).
CATALOGUS_ID = "kwaliteitsafspraken"
DATASET = f"duo:{CATALOGUS_ID}"
LICENTIE = beschikbaarheid.DUO_LICENTIE
_HEADERS = {"User-Agent": "openEDUdata+ (onderwijsdata-chat)"}
# Zoveel rijen per indicator hooguit; daarna eerst de opleidingsrijen weg (`opleiding` filtert ze).
MAX_RIJEN = 25

# De metadata van de bron (M1): bron-URL, licentie, peil- en leveringsdatum, scope, onderdrukking en per indicator de
# definitie. De data zelf noemt de levering die ze las (`bron` in de uitkomst).
METADATA: dict[str, Any] = {
    "bron": f"{BRONNAAM}, {BRONTITEL}",
    "url": ka.INDEX,
    "licentie": LICENTIE,
    "peildatum": "01-10-2025",
    "leveringsdatum": "04-06-2026",
    "levering": ka.BEKENDE_LEVERING,
    "scope": ka.SCOPE,
    "onderdrukking": ka.ONDERDRUKKINGSREGEL,
    "definities": {i.sleutel: i.definitie for i in ka.INDICATOREN},
    "niet_gelezen": dict(ka.NIET_GELEZEN),
}

NIET_BESCHIKBAAR = (
    "De kwaliteitsafspraken mbo van DUO zijn in deze omgeving nog niet beschikbaar: de licentie is nog niet "
    "bevestigd. Noem geen cijfers en schat er geen."
)
_NOOT = (
    "Noem in het antwoord de bron (DUO, Kwaliteitsafspraken mbo 2024-2027), de levering met haar peildatum en de "
    "definitie van de indicator. Neem de getallen letterlijk over en reken niets zelf: geen som, gemiddelde of verschil "
    "behalve `verschil_procentpunt` uit de tool. Een cel met een markering (zie `markeringen`) heeft geen getal: noem "
    "de markering of 'onderdrukt', nooit 0, en schat er geen. Een jaar in `voorlopig` is voorlopig: zeg dat."
)
_NOOT_ONDERDRUKT = "In deze cijfers zijn cellen onderdrukt (zie `markeringen`): zeg dat in het antwoord."
_NOOT_WEGGELATEN = (
    f"Niet alle rijen passen: per indicator staan er hooguit {MAX_RIJEN}, opleidingsrijen eerst weg "
    "(`weggelaten_rijen`). Noem geen cijfer van een rij die hier niet staat; vraag met `opleiding` voor één opleiding."
)
_NOOT_VSV = "Bij de vsv: neem de `kanttekening` over; vergelijk niet met vsv-cijfers van CBS zonder die kanttekening."


_haler = actualiteit.Voorwaardelijk(headers=_HEADERS)


@actualiteit.Lading
def _bron() -> ka.Kwaliteitsafspraken:
    """De nieuwste levering, een dag bewaard; daarna met If-Modified-Since opnieuw gevraagd (5,3 MB, één levering per
    jaar). De levering meldt zich bij het brongebruik (core/brongebruik.py), zoals de andere bestandsbronnen."""
    data = ka.laad(_haler)
    levering = data.levering
    brongebruik.meld(
        {
            "bron": BRONNAAM,
            "dataset": CATALOGUS_ID,
            "editie": f"levering {levering.jaar}",
            "peildatum": levering.peildatum,
            "versie": levering.publicatiedatum,
            "opgehaald_op": actualiteit.nu().isoformat(),
        }
    )
    return data


def _getal(waarde: ka.Waarde) -> float | int | str:
    return waarde.code if isinstance(waarde, ka.Markering) else waarde


def _verschil(reeks: dict[str, ka.Waarde]) -> dict | None:
    """Het verschil tussen de laatste twee periodes, in procentpunt; None als een van beide geen getal is."""
    if len(reeks) < 2:
        return None
    (van, a), (naar, b) = list(reeks.items())[-2:]
    if isinstance(a, ka.Markering) or isinstance(b, ka.Markering):
        return None
    return {"van": van, "naar": naar, "waarde": float(Decimal(repr(float(b))) - Decimal(repr(float(a))))}


def _rij(r: ka.Rij, indicator: ka.Indicator, met_code: bool) -> dict:
    uit: dict = {"soort": r.soort}
    if met_code:
        uit["instellingscode"] = r.instellingscode
    if r.indeling:
        uit["indeling"] = dict(r.indeling)
    for maat, reeks in r.waarden.items():
        uit[maat] = {periode: _getal(w) for periode, w in reeks.items()}
    if indicator.hoofdmaat.endswith("_procent") and (verschil := _verschil(r.waarden[indicator.hoofdmaat])):
        uit["verschil_procentpunt"] = verschil
    if r.opmerking:
        uit["opmerking"] = r.opmerking
    return uit


def _past(r: ka.Rij, opleiding: str) -> bool:
    zoek = opleiding.casefold()
    return any(zoek == w.casefold() or zoek in w.casefold() for d, w in r.indeling if d != "leerweg")


def _kies(rijen: list[ka.Rij], met_uitsplitsing: bool, opleiding: str) -> tuple[list[ka.Rij], int]:
    """De rijen voor het model: de totaalrij van de instelling, met uitsplitsing ook de rest (met `opleiding` alleen
    wat erop past), tot MAX_RIJEN; daarna vallen eerst de opleidingsrijen weg. Met het aantal weggelaten rijen."""
    if not met_uitsplitsing:
        return [r for r in rijen if r.soort == "instelling"], 0
    if opleiding:
        rijen = [r for r in rijen if r.soort == "instelling" or _past(r, opleiding)]
    volgorde = {"instelling": 0, "deeltotaal": 1, "detail": 2}
    gekozen = sorted(rijen, key=lambda r: volgorde[r.soort])[:MAX_RIJEN]
    return gekozen, len(rijen) - len(gekozen)


def _indicatorblok(
    indicator: ka.Indicator, tabel: ka.Tabel, rijen: list[ka.Rij], weggelaten: int, met_code: bool
) -> dict:
    uit: dict = {
        "naam": indicator.naam,
        "herkomst": indicator.herkomst,
        "definitie": indicator.definitie,
        "teller": indicator.teller,
        "noemer": indicator.noemer,
        "cohort": indicator.cohort,
        "peiljaar": indicator.peiljaar,
        "maten": indicator.maten,
        "tabel": tabel.titel,
    }
    if indicator.kanttekening:
        uit["kanttekening"] = indicator.kanttekening
    if tabel.voorlopig:
        uit["voorlopig"] = list(tabel.voorlopig)
    uit["rijen"] = [_rij(r, indicator, met_code) for r in rijen]
    if weggelaten:
        uit["weggelaten_rijen"] = weggelaten
    return uit


def _bronblok(levering: ka.Levering) -> dict:
    return {
        "naam": f"{BRONNAAM}, {BRONTITEL}",
        "url": levering.url,
        "editie": f"levering {levering.jaar}",
        "peildatum": levering.peildatum,
        "versie": levering.publicatiedatum,
        "peildatum_dd_mm_jjjj": ka.datum(levering.peildatum),
        "leveringsdatum": ka.datum(levering.publicatiedatum),
        "licentie": LICENTIE,
    }


def _markeringen(blokken: dict[str, dict]) -> dict[str, str]:
    codes = {
        w
        for blok in blokken.values()
        for rij in blok["rijen"]
        for maat in blok["maten"]
        for w in rij.get(maat, {}).values()
        if isinstance(w, str)
    }
    return {code: m.reden for code, m in ka.MARKERINGEN.items() if code in codes}


def uitkomst(
    profiel: dict, data: ka.Kwaliteitsafspraken, indicator: str | None = None, opleiding: str = ""
) -> dict | None:
    """De cijfers van één mbo-instelling als dict; None als geen van haar codes in de levering staat."""
    codes = list(dict.fromkeys(profiel.get("instellingscodes") or [profiel["instellingscode"]]))
    per_indicator: dict[str, list[ka.Rij]] = {}
    for code in codes:
        for sleutel, rijen in data.van(code).items():
            per_indicator.setdefault(sleutel, []).extend(rijen)
    if not per_indicator:
        return None
    gevraagd = [indicator] if indicator else [i.sleutel for i in ka.INDICATOREN]
    met_code = len({r.instellingscode for rs in per_indicator.values() for r in rs}) > 1
    blokken: dict[str, dict] = {}
    ontbreekt = []
    for sleutel in gevraagd:
        if sleutel not in per_indicator:
            ontbreekt.append(ka.INDICATOR[sleutel].naam)
            continue
        rijen, weggelaten = _kies(per_indicator[sleutel], indicator is not None, opleiding)
        blokken[sleutel] = _indicatorblok(ka.INDICATOR[sleutel], data.tabellen[sleutel], rijen, weggelaten, met_code)
    markeringen = _markeringen(blokken)
    noten = [_NOOT]
    if any(ka.MARKERINGEN[c].onderdrukt for c in markeringen):
        noten.append(_NOOT_ONDERDRUKT)
    if "vsv" in blokken:
        noten.append(_NOOT_VSV)
    if any(b.get("weggelaten_rijen") for b in blokken.values()):
        noten.append(_NOOT_WEGGELATEN)
    if indicator is None:
        noten.append("Hier staat per indicator alleen de totaalrij; vraag met `indicator` voor de uitsplitsing.")
    if (
        opleiding
        and indicator
        and not any(r["soort"] != "instelling" for r in blokken.get(indicator, {}).get("rijen", []))
    ):
        noten.append(f"Geen rij past op opleiding {opleiding!r}: noem geen cijfer voor die opleiding.")
    if ontbreekt:
        noten.append(
            f"Voor deze instelling staat in de levering geen rij voor: {', '.join(ontbreekt)}. Noem daar geen cijfer voor."
        )
    namen = sorted({r.instelling for rs in per_indicator.values() for r in rs})
    if len(namen) > 1:
        noten.append(
            f"De instelling staat in de bron onder meer namen ({', '.join(namen)}), bijvoorbeeld na een naamswijziging; "
            "elke rij noemt haar cijfers, tel ze niet op."
        )
    # Wat het model altijd moet zien staat vóór de rijen: agent/loop.py kapt een te lang resultaat aan het eind af.
    uit: dict = {
        "dataset": DATASET,
        "noot": " ".join(noten),
        "instelling": {"naam": profiel["naam"], "instellingscodes": codes, "namen_in_bron": namen},
        "bron": _bronblok(data.levering),
        "onderdrukking": ka.ONDERDRUKKINGSREGEL,
    }
    if markeringen:
        uit["markeringen"] = markeringen
    uit["indicatoren"] = blokken
    return uit


def _binnen_de_grens(uit: dict) -> str:
    """Het toolresultaat binnen TOOL_RESULT_MAX_CHARS: past het niet, dan vallen per indicator rijen van achteren weg
    (de totaalrij staat vooraan en blijft), met `weggelaten_rijen` erbij. agent/loop.py zou anders midden in een rij
    afkappen."""
    tekst = _tekst(uit)
    while len(tekst) > TOOL_RESULT_MAX_CHARS:
        blok = max(uit["indicatoren"].values(), key=lambda b: len(b["rijen"]))
        if len(blok["rijen"]) <= 1:
            break
        blok["rijen"].pop()
        blok["weggelaten_rijen"] = blok.get("weggelaten_rijen", 0) + 1
        if _NOOT_WEGGELATEN not in uit["noot"]:
            uit["noot"] += f" {_NOOT_WEGGELATEN}"
        tekst = _tekst(uit)
    return tekst


def _tekst(uit: dict) -> str:
    return json.dumps(uit, ensure_ascii=False, separators=(",", ":"))


def get_kwaliteitsafspraken_mbo(instelling: str, indicator: str | None = None, opleiding: str | None = None) -> str:
    """De indicatoren van de kwaliteitsafspraken mbo 2024-2027 van één mbo-instelling, met definities en bron."""
    if not beschikbaarheid.kwaliteitsafspraken():
        return NIET_BESCHIKBAAR
    indicator = str(indicator or "").strip() or None
    if indicator is not None and indicator not in ka.INDICATOR:
        return fouten.melding(
            fouten.Fout.BRON_WEIGERT,
            f"Onbekende indicator {indicator!r}; kies uit {', '.join(ka.INDICATOR)} of laat hem weg.",
        )
    profiel = instellingen.instellingsprofiel(str(instelling or ""))
    if profiel is None:
        return fouten.melding(
            fouten.Fout.BRON_WEIGERT,
            f"Onbekende instelling {instelling!r}: het register kent deze naam of alias niet. Geen gok; controleer de "
            "naam, bijvoorbeeld met get_rio_instelling.",
        )
    if profiel.get("sector") != "mbo":
        return fouten.melding(
            fouten.Fout.BRON_WEIGERT,
            f"{profiel['naam']} is een {profiel.get('sector')}-instelling. De kwaliteitsafspraken van DUO gelden alleen "
            f"voor mbo-instellingen; noem geen cijfers uit deze bron. {ALLEEN_AANBIEDEN}",
        )
    try:
        data = _bron()
    except ka.KwaliteitsafsprakenOnbereikbaar as e:
        oorzaak = e.__cause__ if isinstance(e.__cause__, Exception) else e
        return fouten.bronfout(BRONNAAM, oorzaak, f" {BRONTITEL}, instelling '{profiel['naam']}'.")
    except ka.KwaliteitsafsprakenAfwijkend as e:
        return fouten.melding(
            fouten.Fout.BRON_FOUT,
            f"{BRONNAAM}: het bestand van de kwaliteitsafspraken wijkt af van de bekende opbouw ({e}). Geen cijfers; "
            "noem geen schatting.",
        )
    uit = uitkomst(profiel, data, indicator, str(opleiding or "").strip())
    if uit is None:
        return (
            f"{profiel['naam']} ({profiel['instellingscode']}) staat niet in de kwaliteitsafspraken mbo van DUO, "
            f"levering {data.levering.jaar}. Noem geen cijfers. {ALLEEN_AANBIEDEN}"
        )
    return _binnen_de_grens(uit)
