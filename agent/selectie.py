"""Past het antwoord bij de selectie waarop het rust? (#187, #143, #195)

Het model koos soms het jaar vóór het gevraagde schooljaar, of de code van een
andere instelling (30TX, Aeres, voor Hogeschool Utrecht). De getallen die het
daarna gaf staan wél in de tooluitvoer, dus de getalcontrole ziet het niet. Deze
controles vergelijken wat de vraag noemt met wat de selecties van de beurt
bevatten (KeyMeta, #193), en wat het antwoord concludeert met wat een onvolledige
selectie kan dragen.
"""

import json
import re

import pandas as pd

from tools import instelling, periode, store
from tools.catalog import bron_titel, resource_titel, tabelbestanden
from tools.store import KeyMeta

from .probleem import Probleem, hard

SCHEIDING = " · "


def data_keys(tool_results: list[str]) -> list[str]:
    keys = []
    for result in tool_results:
        try:
            parsed = json.loads(result)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("data_key"), str):
            keys.append(parsed["data_key"])
    return keys


def stapkeys(result: str) -> list[str]:
    """De keys waarop één toolstap rust: zijn data_key, wat run_analysis las, of de bron van een KPI."""
    try:
        parsed = json.loads(result)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, dict):
        return []
    kandidaten = [parsed.get("data_key"), *(parsed.get("gelezen") or [])]
    if isinstance(bron := parsed.get("bron"), dict):
        kandidaten.append(bron.get("data_key"))
    return [k for k in kandidaten if isinstance(k, str)]


def bron_in_woorden(known: KeyMeta) -> str:
    """De bron van een selectie in woorden: DUO · <titel>, met het deel dat de chat laadt (CH-45), en bij een
    momentopname (UWV, ROA) de peildatum of versie erachter (#577). Het deel is dat van deze lading (#879, #880)."""
    tekst = f"{known.bron.upper()}{SCHEIDING}{bron_titel(known.dataset, vo_context=known.vo_context)}"
    return f"{tekst}, {known.peilmoment}" if known.peilmoment else tekst


def bestand_in_woorden(known: KeyMeta) -> str | None:
    """De naam van het DUO-bestand achter een selectie, als de dataset er meer dan één heeft (#540).

    Drie hbo-bestanden van p01hoinges gaven voor dezelfde instelling en hetzelfde studiejaar
    34.751, 34.754 en 34.755, elk met andere onderdrukte cellen. Met alleen de datasettitel leken
    twee antwoorden dezelfde bron te hebben; met het bestand erbij is het verschil te herleiden.
    """
    if known.bron != "duo" or known.resource is None or len(tabelbestanden(known.dataset)) < 2:
        return None
    return resource_titel(known.dataset, known.resource)


def bron_met_bestand(known: KeyMeta) -> str:
    """De bron in woorden en, bij meer DUO-bestanden, het bestand erachter (#540); de vaste samenstelling
    achter de selectie in woorden en de afkappingsregel (#583)."""
    tekst = bron_in_woorden(known)
    if bestand := bestand_in_woorden(known):
        tekst += f", bestand {bestand}"
    return tekst


def selectie_in_woorden(data_key: str) -> str | None:
    """De selectie van een key in woorden, voor de gebruiker: DUO · <titel>, bij meer bestanden het
    bestand, en de periode als die bekend is. None als de key onbekend is; de key zelf hoort er
    niet in (CH-30)."""
    if not (known := store.meta(laadkey(data_key))):
        return None
    return meta_in_woorden(known)


def meta_in_woorden(known: KeyMeta) -> str:
    """Als `selectie_in_woorden`, uit de meta zelf: ook voor een tabel die de store intussen kwijt is (#985, #986)."""
    tekst = bron_met_bestand(known)
    if jaren := periode_in_woorden(known):
        tekst += f", {jaren}"
    return tekst


def periode_in_woorden(known: KeyMeta) -> str | None:
    """De schooljaren die een key dekt als bereik, 2019/20 t/m 2024/25; None als ze onbekend zijn."""
    if not known.schooljaren:
        return None
    van, tot = min(known.schooljaren), max(known.schooljaren)
    return periode.label(van) + (f" t/m {periode.label(tot)}" if tot != van else "")


def keten(key: str) -> list[str]:
    """De key en waar hij van is afgeleid, tot en met de laadkey."""
    stappen = [key]
    while (known := store.meta(key)) and known.afgeleid_van and known.afgeleid_van not in stappen:
        key = known.afgeleid_van
        stappen.append(key)
    return stappen


def laadkey(key: str) -> str:
    """De laadkey waar een afgeleide key uiteindelijk vandaan komt."""
    return keten(key)[-1]


def bladeren(keys: list[str]) -> list[str]:
    """De keys waar geen andere key uit `keys` van is afgeleid, in volgorde en zonder dubbele: de selecties."""
    uniek = list(dict.fromkeys(keys))
    ouders = {known.afgeleid_van for k in uniek if (known := store.meta(k)) and known.afgeleid_van}
    return [k for k in uniek if k not in ouders]


def _selecties(tool_results: list[str], veld: str) -> dict[str, set]:
    """Per laadkey: de waarden van `veld` over alle selecties van de beurt die het weten."""
    gekozen: dict[str, set] = {}
    for key in data_keys(tool_results):
        known = store.meta(key)
        if known and known.afgeleid_van and getattr(known, veld) is not None:
            gekozen.setdefault(laadkey(key), set()).update(getattr(known, veld))
    return gekozen


def _bron(root: str, veld: str) -> KeyMeta | None:
    known = store.meta(root)
    return known if known and getattr(known, veld) else None


def ontbrekende_schooljaren(vraag: str, tool_results: list[str]) -> list[str]:
    """Gevraagde schooljaren die in de data staan maar in geen enkele selectie van de beurt."""
    gevraagd = periode.gevraagde_schooljaren(vraag)
    if not gevraagd:
        return []
    problemen = []
    for root, jaren in _selecties(tool_results, "schooljaren").items():
        if not (bron := _bron(root, "schooljaren")):
            continue
        for jaar in sorted(gevraagd & set(bron.schooljaren) - jaren):
            selectie = ", ".join(periode.labels(sorted(jaren))) or "geen schooljaar"
            problemen.append(
                Probleem(
                    f"Gevraagd schooljaar {periode.label(jaar)} staat in de data ({bron.dataset}), maar niet in de "
                    f"selectie waarop het antwoord rust ({selectie}).",
                    f"Selecteer {periode.broncode(bron.bron, jaar)}.",
                )
            )
    return problemen


def ontbrekende_instellingen(vraag: str, tool_results: list[str]) -> list[str]:
    """Genoemde instellingen die in de data staan maar in geen enkele selectie van de beurt."""
    problemen = []
    for root, codes in _selecties(tool_results, "instellingen").items():
        if not (bron := _bron(root, "instellingen")):
            continue
        namen = instelling.namen(store.get(root), bron.instellingskolom)
        for code in sorted(instelling.genoemde(vraag, namen) - codes):
            selectie = ", ".join(f"{namen.get(c, c)} ({c})" for c in sorted(codes)) or "geen instelling"
            problemen.append(
                Probleem(
                    f"De vraag noemt {namen[code]} ({code}), maar de selectie waarop het antwoord rust bevat {selectie}.",
                    f"Filter op {bron.instellingskolom}={code}.",
                )
            )
    return problemen


# Een telling of afwezigheid is op een afgekapte pagina niet vast te stellen (#186).
# De zinnen hieronder erkennen dat; een zin die het getal zo benoemt is geen telling.
_AFWEZIG = re.compile(
    r"\b(?:niet (?:gevonden|aangetroffen|te vinden|vindbaar)|bestaat niet|bestaan niet"
    r"|komt niet voor|komen niet voor|ontbreekt|ontbreken)\b",
    re.IGNORECASE,
)
_ALS_PAGINA = re.compile(r"\b(?:eerste|opgehaald\w*|pagina|afgekapt|niet vastgesteld|onvolledig)\b", re.IGNORECASE)
# Een zin eindigt bij een leesteken gevolgd door witruimte, niet bij de punt in 475.460.
_ZIN = re.compile(r"\S.*?(?:[.!?](?=\s|$)|\n|$)")
# Een heel getal als één token: 475.460, 48,3 en 1–4 vallen niet uiteen in losse cijfers.
_GETAL = re.compile(r"(?<![\w.,])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w])|(?<![\w.,])\d+(?:,\d+)?(?![\w])")
_BEREIK = re.compile(r"^\s*(?:[-\u2010-\u2014]|tot\b)\s*\d")
_BEREIK_VOOR = re.compile(r"\d\s*(?:[-\u2010-\u2014]|tot)\s*$")
# Een klein getal ("1 opleiding", "3 jaar") is bijna nooit de lengte van een afgekapte
# pagina; het vals alarm erop ondermijnde correcte antwoorden (#380).
_KLEIN = 12


def _tellingen(zin: str) -> set[int]:
    """De gehele getallen in `zin` die als telling kunnen gelden: geen decimaal, percentage, bereik of klein getal."""
    tellingen = set()
    for m in _GETAL.finditer(zin):
        token, voor, na = m.group(0), zin[: m.start()], zin[m.end() :]
        if "," in token or na.lstrip().startswith("%") or _BEREIK.match(na) or _BEREIK_VOOR.search(voor):
            continue
        if (getal := int(token.replace(".", ""))) > _KLEIN:
            tellingen.add(getal)
    return tellingen


# Een zin die een instelling noemt, gaat over iets wat alleen een selectie met instellingen kan bevatten (#1478).
_INSTELLING = re.compile(r"\b\w*(?:instelling|hogeschool|hogescholen|universiteit|university|roc)\w*\b", re.IGNORECASE)
# Een kolom met instellingen: DUO's INSTELLINGSCODE_ACTUEEL en BRIN, RIO's volledigeNaam van een onderwijsbestuur, ...
_INSTELLINGSKOLOM = re.compile(r"instelling|brin|bestuur|school|vestiging", re.IGNORECASE)
# RIO is zelf het register van instellingen en opleidingen: elke selectie eruit kan een instelling bevatten.
_BRONNAMEN = {"rio": r"rio|register"}


def _noemt_bron(zin: str, known: KeyMeta) -> bool:
    """Noemt de zin de dataset of de bron van de selectie (85421NED, CBS, RIO, het register)?"""
    namen = rf"{re.escape(known.dataset)}|{re.escape(known.bron)}|{_BRONNAMEN.get(known.bron, '(?!)')}"
    return re.search(rf"\b(?:{namen})\b", zin, re.IGNORECASE) is not None


def _met_instellingen(key: str, known: KeyMeta) -> bool:
    """Kan de selectie een instelling bevatten: een instellingskolom, of een register van instellingen (RIO)?"""
    if known.instellingskolom or known.bron == "rio":
        return True
    data = store.get(key)
    return isinstance(data, pd.DataFrame) and any(_INSTELLINGSKOLOM.search(str(k)) for k in data.columns)


def _rust_op(zin: str, key: str, known: KeyMeta) -> bool:
    """Rust een afwezigheidsclaim op deze afgekapte selectie (#1478)?

    Ja als de zin haar dataset of bron noemt, of als ze kan bevatten waarover de zin gaat. Een zin over een instelling
    rust niet op een landelijke tabel zonder instellingen: daar kon die instelling nooit in staan, afgekapt of niet. Bij
    twijfel (de zin noemt geen onderwerp dat de controle kent) rust ze er wel op, zoals voorheen (#186)."""
    if _noemt_bron(zin, known):
        return True
    return not _INSTELLING.search(zin) or _met_instellingen(key, known)


def _waarden(data) -> set[int]:
    """De gehele getallen die als cel in de selectie staan."""
    if not isinstance(data, pd.DataFrame):
        return set()
    cellen = data.select_dtypes("number").stack()
    return {int(v) for v in cellen if float(v).is_integer()}


def onvolledige_selecties(tekst: str, tool_results: list[str]) -> list[str]:
    """Tellingen en afwezigheidsclaims in `tekst` die rusten op een afgekapte selectie.

    Eén melding per getal en één voor afwezigheid: dezelfde waarschuwing drie keer
    onder een antwoord zei niets extra's (#380). Een getal dat als waarde in de selectie
    staat, is daaruit overgenomen en geen rijtelling (#384).

    Een telling van de opgehaalde rijen is een getal dat niet in de bron staat: hard (#195). Een afwezigheidsclaim is
    zacht: ze gaat over één zin en houdt het hele antwoord niet in (#1478). Ze geldt alleen als de zin rust op een
    afgekapte selectie (`_rust_op`), en de melding noemt alleen die selecties.
    """
    onvolledig = {key: known for key in data_keys(tool_results) if (known := store.meta(key)) and not known.volledig}
    if not onvolledig:
        return []
    waarden = set().union(*(_waarden(store.get(key)) for key in onvolledig))
    datasets_per_rijen: dict[int, set[str]] = {}
    for key, known in onvolledig.items():
        if (rijen := len(store.get(key))) not in waarden:
            datasets_per_rijen.setdefault(rijen, set()).add(known.dataset)
    problemen = []
    gemeld: set[int] = set()
    afwezig_gemeld = False
    for zin in (m.group(0).strip() for m in _ZIN.finditer(tekst)):
        if _ALS_PAGINA.search(zin):
            continue
        for getal in sorted(_tellingen(zin) & datasets_per_rijen.keys() - gemeld):
            gemeld.add(getal)
            datasets = ", ".join(sorted(datasets_per_rijen[getal]))
            problemen += hard(
                [
                    Probleem(
                        f"'{zin}': {getal} is het aantal opgehaalde rijen van een afgekapte selectie ({datasets}), "
                        "geen telling.",
                        "Noem geen totaal, of zeg dat het met deze data niet vast te stellen is.",
                    )
                ]
            )
        if afwezig_gemeld or not _AFWEZIG.search(zin):
            continue
        if datasets := ", ".join(sorted({k.dataset for key, k in onvolledig.items() if _rust_op(zin, key, k)})):
            afwezig_gemeld = True
            problemen.append(
                Probleem(
                    f"'{zin}': de selectie ({datasets}) is afgekapt, dus dat iets ontbreekt is niet vast te stellen.",
                    "Zoek gericht met een filter, of zeg dat het met deze data niet vast te stellen is.",
                )
            )
    return problemen
