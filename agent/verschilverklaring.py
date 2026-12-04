"""Waarom wijkt dit af van ons eigen cijfer? Een eigen getal naast het hoofdgetal, met de bekende redenen en hun grootte
uit code (#1258).

Gebruikers leggen een cijfer naast hun eigen administratie (1CijferHO, jaarverslag) of de cijfers van een koepel en zien
een verschil. In het rapport noemt het definitieblok de mogelijke redenen (`report_vergelijken`, #736); in de chat staat
onder een antwoord met precies één hoofdgetal (uit een vaste maat of een enkele selectie) de knop "Wijkt af van je eigen
cijfer?". De gebruiker typt alleen een getal. Code zet het naast ons getal (verschil absoluut en in %) en loopt de
redenen af die de teldefinitie van de geladen key draagt; per reden de grootte als code die kan uitrekenen (extranei,
personen of inschrijvingen, opleidingsvorm uit de andere definities van #1256; onderdrukte cellen en afronding als
bovengrens), anders "kan meespelen, grootte niet te bepalen uit open data". Elke reden heeft een richting: komt een
telling zonder haar hoger of lager uit dan ons getal? Een reden die de andere kant op werkt dan het verschil (ons getal
telt extranei al mee, het eigen getal ligt hoger), staat er met haar grootte, maar verklaart niets. De slotzin zegt of
het verschil binnen de bekende redenen valt die de goede kant op werken, of hoeveel er overblijft.

Het eigen getal is invoer van de gebruiker, nooit bewijs: het staat in de stap en het bewijs als `eigen_getal`, met
`invoer: gebruiker` en zonder citatie; het rapport en de getalcontrole van een volgend antwoord tellen het niet
(`session_data.rekenbewijs`, `beurtbewijs.eerdere_antwoorden`). Het model schrijft hier niets; de uitkomst zegt nooit
dat een getal fout is.

Na heropenen (#1276): het hoofdgetal staat ook in de rij van zijn antwoord in `beurtbewijs`, zoals de server het zette.
`zet_terug` haalt het daaruit in de verse sessie, nooit uit wat de client stuurt; de client krijgt de ids terug
(`hoofdgetallen`), zodat de knop onder een antwoord zonder zo'n rij uit staat in plaats van na invoer te falen.
"""

import json
import re
from dataclasses import dataclass

from tools import store
from tools.duo import OPLEIDINGSVORM_DATASETS, onderdrukt
from tools.schemas import TOOL_GET_MAAT, TOOL_QUERY_DATA

from . import controlestappen
from .meetwaarden import meetwaarden
from .niet_meegeteld import NIET_MEEGETELD
from .onder_antwoord import KOP_VERSCHILVERKLARING
from .selectie import laadkey
from .session_data import INVOER_GEBRUIKER, leg_hoofdgetal_klaar, voeg_controlebewijs_toe

KOP = KOP_VERSCHILVERKLARING
STAP = "verschilverklaring"
LABEL = "Verschil met je eigen cijfer uitgelegd"
MAX_CIJFERS = 12
GEEN_GETAL = "Geef alleen een heel getal, zonder tekst of decimalen: bijvoorbeeld 475.460."
TE_LANG = f"Dat getal is te lang: geef hoogstens {MAX_CIJFERS} cijfers."
GROEPERING = (
    "Een punt of spatie staat alleen tussen groepen van drie cijfers, zoals in 475.460. "
    "Geef een heel getal, zonder decimalen."
)
GEEN_HOOFDGETAL = (
    "Bij dit antwoord kan ik je getal niet (meer) naast het onze leggen: stel de vraag opnieuw en probeer het dan."
)
ONBEKEND = "kan meespelen, grootte niet te bepalen uit open data"
_MAX_HOOFDGETALLEN = 20
_SESSIE = "hoofdgetallen"
_INVOER_MAX_TEKENS = 40
# Scheiding van duizendtallen: een spatie, ook de harde spaties die een spreadsheet kopieert, of een punt.
_SPATIES = " \u00a0\u202f"
_TEKENS = re.compile(f"[0-9.{_SPATIES}]+")
_HEEL = re.compile(r"[0-9]+")
_GEGROEPEERD = re.compile(f"[0-9]{{1,3}}(?:\\.[0-9]{{3}})+|[0-9]{{1,3}}(?:[{_SPATIES}][0-9]{{3}})+")


def invoer(waarde) -> int | str:
    """Het getal dat de gebruiker typte, of de melding waarom het geen getal is. Een punt of spatie mag alleen als
    scheiding van duizendtallen, tussen groepen van drie cijfers (475.460, 475 460, 1.234.567), zoals in het
    Nederlands; 1.5 of 475.46 is een decimaal getal en geen telling, en wordt geweigerd in plaats van 15 of 47546.
    Een komma, een teken, tekst of meer dan 12 cijfers ook. frontend/src/eigenGetal.js toetst hetzelfde."""
    if isinstance(waarde, bool) or not isinstance(waarde, str | int):
        return GEEN_GETAL
    tekst = str(waarde).strip()
    if not tekst or not _TEKENS.fullmatch(tekst):
        return GEEN_GETAL
    kaal = re.sub(f"[.{_SPATIES}]", "", tekst)
    if not kaal:
        return GEEN_GETAL
    if len(kaal) > MAX_CIJFERS or len(tekst) > _INVOER_MAX_TEKENS:
        return TE_LANG
    if not (_HEEL.fullmatch(tekst) or _GEGROEPEERD.fullmatch(tekst)):
        return GROEPERING
    return int(kaal)


def _json(tekst: str) -> dict:
    try:
        parsed = json.loads(tekst)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _getal(waarde) -> float | None:
    return float(waarde) if isinstance(waarde, int | float) and not isinstance(waarde, bool) else None


def _uit_maat(parsed: dict) -> dict | None:
    """Een get_maat-resultaat met precies één rij met een waarde: het hoofdgetal met zijn teldefinitie."""
    ruw = parsed.get("rijen")
    rijen = [r for r in ruw if isinstance(r, dict)] if isinstance(ruw, list) else []
    kolom = parsed.get("waardekolom")
    if len(rijen) != 1 or not isinstance(kolom, str) or (waarde := _getal(rijen[0].get(kolom))) is None:
        return None
    if not isinstance(key := parsed.get("data_key"), str):
        return None
    return {
        "waarde": waarde,
        "data_key": key,
        "teldefinitie": str(parsed.get("teldefinitie") or ""),
        "maat": parsed.get("maat"),
        "vorm": parsed.get("vorm"),
        "extranei": _getal(rijen[0].get("EX")),  # de examendeelnemers van een mbo-maat per instelling
    }


def _uit_selectie(result: str, tool: str) -> dict | None:
    """Een selectie met precies één meetwaarde (één rij, één telkolom): het hoofdgetal."""
    parsed = _json(result)
    rijen = parsed.get("rijen")
    if not isinstance(rijen, list) or len(rijen) != 1 or not isinstance(rij := rijen[0], dict):
        return None
    waarden = meetwaarden(result, tool)
    if len(waarden) != 1 or not isinstance(key := parsed.get("data_key"), str):
        return None
    return {
        "waarde": _getal(rij.get(waarden[0].maat)),
        "data_key": key,
        "teldefinitie": "",
        "extranei": _getal(rij.get("EX")) if waarden[0].maat != "EX" else None,
    }


def hoofdgetal(steps: list[tuple[str, str]]) -> dict | None:
    """Het ene hoofdgetal van een beurt: uit een vaste maat met één rij, of een enkele selectie met één waarde. None
    als de beurt geen of meer dan één getal geeft (hetzelfde getal uit maat en selectie telt één keer)."""
    kandidaten = []
    for tool, result in steps:
        if tool == TOOL_GET_MAAT:
            gevonden = _uit_maat(_json(result))
        elif tool == TOOL_QUERY_DATA:
            gevonden = _uit_selectie(result, tool)
        else:
            gevonden = None
        if gevonden and gevonden["waarde"] is not None:
            kandidaten.append(gevonden)
    if len({k["waarde"] for k in kandidaten}) != 1:
        return None
    return kandidaten[0]


def _alternatieven(controles: controlestappen.Controles, key: str) -> dict[str, float]:
    """De andere definities van het hoofdgetal die code al uitrekende (#1256), op naam; ook als het antwoord naast de
    vaste maat een andere datastap had (`knopdefinities`, #1403)."""
    return {u.naam: u.waarde for d in controles.knopdefinities if d.hoofd.data_key == key for u in d.uitkomsten}


def onthoud(session: dict, steps: list[tuple[str, str]], controles: controlestappen.Controles) -> dict | None:
    """Zet het hoofdgetal van deze beurt in de sessie, voor de knop eronder; {id, waarde} voor de client, of None."""
    gevonden = hoofdgetal(steps)
    if gevonden is None:
        return None
    key = gevonden["data_key"]
    known = store.meta(laadkey(key)) or store.meta(key)
    gevonden |= {
        "alternatieven": _alternatieven(controles, key),
        "teldefinitie_bron": (known.teldefinitie if known else None) or "",
        "dataset": known.dataset if known else None,
        "bron": known.bron if known else None,
        "afronding": known.afronding if known else None,
        "onderdrukt": sum(onderdrukt(key).values()),
    }
    _bewaar(session, gevonden)
    # Ook in de rij van dit antwoord (beurtbewijs, #1276): zo kent een heropend gesprek het hoofdgetal weer.
    leg_hoofdgetal_klaar(session, gevonden)
    return {"id": key, "waarde": gevonden["waarde"]}


def _bewaar(session: dict, info: dict) -> None:
    """Het hoofdgetal achteraan in de sessie; hoogstens de laatste `_MAX_HOOFDGETALLEN`."""
    bewaard = session.setdefault(_SESSIE, {})
    bewaard.pop(info["data_key"], None)
    bewaard[info["data_key"]] = info
    while len(bewaard) > _MAX_HOOFDGETALLEN:
        bewaard.pop(next(iter(bewaard)))


# Wat `redenen` en `verklaar` lezen: meer neemt `zet_terug` niet over uit een bewaarde rij.
_VELDEN = (
    "waarde",
    "data_key",
    "teldefinitie",
    "maat",
    "vorm",
    "extranei",
    "alternatieven",
    "teldefinitie_bron",
    "dataset",
    "bron",
    "afronding",
    "onderdrukt",
)
_TEKSTVELDEN = ("teldefinitie", "maat", "vorm", "teldefinitie_bron", "dataset", "bron")


def _bewaard_hoofdgetal(info: object) -> dict | None:
    """Een hoofdgetal uit een bewaarde rij, als het de vorm heeft die `onthoud` schreef; anders None (fail closed)."""
    if not isinstance(info, dict) or _getal(info.get("waarde")) is None or not isinstance(info.get("data_key"), str):
        return None
    alternatieven = info.get("alternatieven") or {}
    if not isinstance(alternatieven, dict) or not all(
        isinstance(naam, str) and _getal(waarde) is not None for naam, waarde in alternatieven.items()
    ):
        return None
    if info.get("extranei") is not None and _getal(info["extranei"]) is None:
        return None
    for veld in ("afronding", "onderdrukt"):
        if info.get(veld) is not None and _getal(info[veld]) is None:
            return None
    tekst = {veld: info[veld] if isinstance(info.get(veld), str) else None for veld in _TEKSTVELDEN}
    return {veld: info.get(veld) for veld in _VELDEN} | tekst | {"alternatieven": alternatieven}


def zet_terug(session: dict, rijen) -> list[str]:
    """Zet na heropenen de hoofdgetallen terug uit de bewijsrijen van het gesprek (#1276), in de volgorde van het
    gesprek; geeft de ids die de sessie nu kent.

    `rijen` zijn de rijen van deze gebruiker (`beurtbewijs.rijen_voor`): het hoofdgetal daarin zette de server zelf onder
    het antwoord, met zijn selectie (`data_key`) en teldefinitie. Een rij zonder hoofdgetal, of met een onleesbaar,
    geeft niets; de knop onder dat antwoord staat dan uit."""
    for rij in rijen:
        if isinstance(rij, dict) and (info := _bewaard_hoofdgetal(rij.get("hoofdgetal"))) is not None:
            _bewaar(session, info)
    return list(session.get(_SESSIE) or {})


HOGER, LAGER, BEIDE = 1, -1, 0
_NIET_MEEGETELD_KNOP = {d: NIET_MEEGETELD[d] for d in ("p02ho1ejrs", "p04hogdipl")}
# Een geschatte grootte boven dit veelvoud van het verschil verklaart het niet (#1404).
_TE_GROOT_FACTOR = 2
_HOGER_ZONDER_UITSLUITING = "een telling van nieuw in het wo of nieuw bij de instelling komt hoger uit"


def _teken(getal: float) -> int:
    return (getal > 0) - (getal < 0)


@dataclass(frozen=True)
class Reden:
    tekst: str
    grootte: float | None  # wat de reden ongeveer verklaart, of ten hoogste (`bovengrens`); None: niet te bepalen
    bovengrens: bool = False
    # Komt een telling zonder deze keuze van ons getal hoger (HOGER) of lager (LAGER) uit, of kan het beide (BEIDE)?
    richting: int = BEIDE

    def telt_mee(self, teken: int) -> bool:
        """Verklaart de reden (een deel van) een verschil met dit teken (eigen getal min het onze)?"""
        return self.grootte is not None and self.richting in (BEIDE, teken)

    def te_groot(self, verschil: float) -> bool:
        """Scheelt de reden ongeveer veel meer dan het hele verschil (#1404: 1.753 bij een verschil van 2)? Dan wijst
        ze niet het verschil aan. "Veel meer" is meer dan `_TE_GROOT_FACTOR` keer: een reden van 9.640 bij een verschil
        van 7.960 (de MBO Raad naast CBS, #1403) verklaart het wel, met wat ruis van andere keuzes. Een bovengrens mag
        groter zijn: "ten hoogste 4" dekt een verschil van 2."""
        return self.grootte is not None and not self.bovengrens and self.grootte > _TE_GROOT_FACTOR * abs(verschil)

    def verklaart(self, verschil: float) -> bool:
        """Telt de reden mee in wat het verschil verklaart: de goede kant op en niet groter dan het verschil."""
        return self.telt_mee(_teken(verschil)) and not self.te_groot(verschil)

    def regel(self, verschil: float) -> str:
        if self.grootte is None:
            return f"{self.tekst}: {ONBEKEND}."
        getal = controlestappen.nl_getal(self.grootte)
        woord = "ten hoogste" if self.bovengrens else "ongeveer"
        if not self.telt_mee(_teken(verschil)):
            kant = "hoger" if self.richting == HOGER else "lager"
            return f"{self.tekst}: scheelt {woord} {getal}, maar de andere kant op (zo'n telling komt {kant} uit)."
        if self.te_groot(verschil):
            return f"{self.tekst}: scheelt {woord} {getal}; dat is veel meer dan het verschil."
        return f"{self.tekst}: verklaart {woord} {getal}."


def _verschil_met(
    alternatieven: dict[str, float], namen: tuple[str, ...], ons: float, standaard: int
) -> tuple[float | None, int]:
    """De grootte en de richting van een reden uit de andere definities (#1256); zonder alternatief geen grootte en de
    richting die de teldefinitie geeft."""
    for naam in namen:
        if naam in alternatieven:
            return abs(alternatieven[naam] - ons), _teken(alternatieven[naam] - ons) or standaard
    return None, standaard


def redenen(info: dict) -> list[Reden]:
    """De bekende redenen die de teldefinitie van de geladen key draagt, met hun grootte waar code die kent."""
    recept, bron = str(info.get("teldefinitie") or "").lower(), str(info.get("teldefinitie_bron") or "").lower()
    tel = f"{recept} {bron}"
    alternatieven, ons = info.get("alternatieven") or {}, float(info["waarde"])
    uit: list[Reden] = []
    if "extranei" in tel or "examendeelnemers" in tel:
        zonder = "excl. extranei" in tel or "zonder examendeelnemers" in tel
        # Telt ons getal ze mee, dan komt een telling zonder lager uit; telt het ze niet, dan komt een telling met hoger.
        standaard = HOGER if zonder else LAGER
        grootte, richting = info.get("extranei"), standaard
        if grootte is None:
            grootte, richting = _verschil_met(alternatieven, ("zonder extranei", "met extranei"), ons, standaard)
        mee = "niet mee" if zonder else "mee"
        uit.append(Reden(f"Extranei (examendeelnemers): ons getal telt ze {mee}", grootte, richting=richting))
    # De teldefinitie van het recept begint met wat ze telt; zonder recept die van DUO, zoals report_vergelijken (#736).
    if recept.startswith(("personen", "eerstejaars personen")) or (not recept and "natuurlijke personen" in bron):
        grootte, richting = _verschil_met(alternatieven, ("inschrijvingen",), ons, HOGER)
        uit.append(
            Reden(
                "Personen of inschrijvingen: ons getal telt personen, wie inschrijvingen telt komt hoger",
                grootte,
                richting=richting,
            )
        )
    elif recept.startswith("inschrijvingen") or (not recept and "neveninschrijvingen meegeteld" in bron):
        grootte, richting = _verschil_met(alternatieven, ("personen",), ons, LAGER)
        uit.append(
            Reden(
                "Personen of inschrijvingen: ons getal telt inschrijvingen, wie personen telt komt lager",
                grootte,
                richting=richting,
            )
        )
    alle_vormen = info.get("vorm") in (None, "alle")
    if "alleen voltijd" in alternatieven or (info.get("dataset") in OPLEIDINGSVORM_DATASETS and alle_vormen):
        grootte, richting = _verschil_met(alternatieven, ("alleen voltijd",), ons, LAGER)
        uit.append(Reden("Opleidingsvorm: ons getal telt voltijd, deeltijd en duaal samen", grootte, richting=richting))
    if info.get("bron") == "duo" and (uitgesloten := _NIET_MEEGETELD_KNOP.get(str(info.get("dataset")))):
        # Wat DUO zelf niet meetelt (#1402): wie het wel telt, komt hoger uit. p01hoinges niet: haar uitsluiting (een
        # tweede inschrijving) is al de reden "Personen of inschrijvingen".
        uit.append(Reden(f"Niet meegeteld: {uitgesloten} ({_HOGER_ZONDER_UITSLUITING})", None, richting=HOGER))
    if info.get("bron") == "duo" and (cellen := int(info.get("onderdrukt") or 0)):
        # Wie de weggelaten cellen wel telt, komt hoger uit.
        uit.append(
            Reden(
                f"Onderdrukte cellen: {cellen} cellen met 1 tot en met 4 tellen in ons getal niet mee",
                4 * cellen,
                True,
                richting=HOGER,
            )
        )
    if afronding := info.get("afronding"):
        uit.append(Reden(f"Afronding: CBS rondt af op {afronding}-tallen", afronding / 2, True, richting=BEIDE))
    if "1 oktober" in tel:
        uit.append(
            Reden("Peildatum: ons getal telt op 1 oktober, een telling op een andere datum komt anders uit", None)
        )
    return uit


def verklaar(eigen: int, info: dict) -> dict:
    """De uitkomst bij een eigen getal: het verschil, de redenen met hun grootte en de slotzin, als tekst en als stap."""
    ons = float(info["waarde"])
    verschil = eigen - ons
    pct = round(verschil / ons * 100, 1) if ons else None
    gevonden = redenen(info)
    # Alleen een reden die de kant van het verschil op werkt, verklaart er iets van (audit #1271), en niet een die
    # ongeveer meer scheelt dan het hele verschil (#1404).
    passend = [r for r in gevonden if r.verklaart(verschil)]
    verklaard = sum(r.grootte for r in passend if r.grootte is not None)
    rest = max(abs(verschil) - verklaard, 0)
    nl = controlestappen.nl_getal
    if verschil == 0:
        vergelijking = f"is gelijk aan ons getal {nl(ons)}"
        slot = "Er is geen verschil om te verklaren."
    else:
        richting = "hoger" if verschil > 0 else "lager"
        procent = f" ({controlestappen.nl_pct(pct)})" if pct is not None else ""
        vergelijking = f"ligt {nl(abs(verschil))} {richting} dan ons getal {nl(ons)}{procent}"
        slot = (
            "Het verschil valt binnen de bekende redenen."
            if rest == 0 and passend
            else f"Na deze redenen blijft een verschil van {nl(rest)} over."
        )
    kop = f"{KOP} je eigen getal {nl(eigen)} (jouw invoer, geen bron) {vergelijking}."
    if gevonden:
        midden = "Wat zo'n verschil kan verklaren, volgens de teldefinitie van ons getal:\n" + "\n".join(
            f"- {r.regel(verschil)}" for r in gevonden
        )
    else:
        midden = "De teldefinitie van ons getal noemt geen bekende reden voor een verschil."
    tekst = f"{kop}\n\n{midden}\n\n{slot}" if verschil else f"{kop}\n\n{slot}"
    return {
        "eigen_getal": {"waarde": eigen, "invoer": INVOER_GEBRUIKER, "citatie": None},
        "ons_getal": {"waarde": ons, "data_key": info["data_key"]},
        "verschil": verschil,
        "verschil_pct": pct,
        "redenen": [
            {
                "tekst": r.tekst,
                "grootte": r.grootte,
                "bovengrens": r.bovengrens,
                "richting": r.richting,
                "telt_mee": r.verklaart(verschil),
            }
            for r in gevonden
        ],
        "rest": rest,
        "slot": slot,
        "tekst": tekst,
    }


def behandel(session: dict, id_, getal) -> dict | str:
    """De verschilverklaring bij het hoofdgetal `id_` van deze sessie, of de melding voor de gebruiker. Legt de stap
    vast in het bewijs, met het eigen getal als invoer van de gebruiker."""
    eigen = invoer(getal)
    if isinstance(eigen, str):
        return eigen
    info = (session.get(_SESSIE) or {}).get(id_) if isinstance(id_, str) else None
    if info is None:
        return GEEN_HOOFDGETAL
    uitkomst = verklaar(eigen, info)
    resultaat = {k: v for k, v in uitkomst.items() if k != "tekst"} | {"data_key": info["data_key"]}
    stap = json.dumps(resultaat, ensure_ascii=False, default=str)
    voeg_controlebewijs_toe(
        session,
        [
            {
                "tool": STAP,
                "argumenten": {"data_key": info["data_key"], "eigen_getal": uitkomst["eigen_getal"]},
                "resultaat": stap,
            }
        ],
    )
    return {**uitkomst, "stap": {"name": STAP, "label": LABEL, "input": {"eigen_getal": eigen}, "output": stap}}
