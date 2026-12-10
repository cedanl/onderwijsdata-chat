"""Het definitieblok van een rapport komt uitsluitend uit de bron (#329, #402, #422).

Een model schreef bij p01hoinges "één persoon telt één keer per opleidingsvorm" waar
DUO één keer in het hele domein hoger onderwijs zegt, en verwees naar "resource 3".
Na het weren van zulke tellingzinnen bleef het model eigen begrippen naast de bron
zetten ("Ingeschrevene" naast de DUO-teldefinitie). Wat een bron telt en wat de
opleidingsvormcodes betekenen staat in de metadata van de geladen keys; het model
schrijft geen definities meer.

De mbo-indicatoren (jaarresultaat, diplomaresultaat, nieuwe vsv'ers) hebben geen tabel in de store en dus geen
metadata: hun definities staan in de uitvoer van get_mbo_indicatoren (`tools.mbo_indicatoren.DEFINITIES`). Het rapport
neemt ze daaruit over voor elke indicator die het noemt (#1518).
"""

import json
import re

from agent.session_data import is_bewijs_zonder_tabel
from tools import store
from tools.duo import OPLEIDINGSVORM_DATASETS, OPLEIDINGSVORMEN
from tools.mbo_indicatoren import DEFINITIES as MBO_DEFINITIES
from tools.mbo_indicatoren import MATEN as MBO_MATEN
from tools.schemas import TOOL_GET_MBO_INDICATOREN

# Het rapport gaat over opleidingsvorm als de kolom, een code of een vorm erin staat.
# Anders is de codelijst ruis: het Twente-rapport toonde hem zonder één opleidingsvorm (#422).
_OVER_OPLEIDINGSVORM = re.compile(
    r"opleidingsvorm|\b(?:" + "|".join(OPLEIDINGSVORMEN) + r")\b|\b(?:" + "|".join(OPLEIDINGSVORMEN.values()) + ")",
    re.IGNORECASE,
)


def over_opleidingsvorm(rapporttekst: str) -> bool:
    """Of het rapport over opleidingsvorm gaat: de kolom, een code of een vorm staat in de tekst (#422, #1519)."""
    return bool(_OVER_OPLEIDINGSVORM.search(rapporttekst or ""))


def definities_uit_bron(datasets: list[dict], rapporttekst: str = "") -> list[dict]:
    """De teldefinitie van de geladen datasets en, als het rapport erover gaat, de opleidingsvormcodes."""
    definities: list[dict] = []
    vormen = False
    for ds in datasets:
        known = store.meta(ds["data_key"])
        if known is None:
            continue
        if (
            known.teldefinitie
            and (telling := {"begrip": f"Telling ({known.dataset})", "definitie": known.teldefinitie}) not in definities
        ):
            definities.append(telling)
        vormen = vormen or known.dataset in OPLEIDINGSVORM_DATASETS
    if vormen and over_opleidingsvorm(rapporttekst):
        codes = ", ".join(f"{code} = {vorm}" for code, vorm in OPLEIDINGSVORMEN.items())
        definities.append({"begrip": "Opleidingsvorm", "definitie": codes})
    return definities


# Per mbo-indicator hoe een rapport haar noemt: de sleutel, het label uit MATEN, en bij vsv ook de afkorting.
_MBO_GENOEMD = {
    indicator: re.compile(
        "|".join(
            [re.escape(indicator), re.escape(label)]
            + ([r"\bvsv", r"voortijdig\w*\s+schoolverlat"] if indicator == "nieuwe_vsv" else [])
        ),
        re.IGNORECASE,
    )
    for indicator, label in MBO_MATEN.items()
}


def _mbo_bewijs(berekeningen: list[dict]) -> list[dict]:
    """De uitvoer van elke get_mbo_indicatoren in het rekenbewijs, als dict."""
    uitvoer = []
    for bewijs in berekeningen or []:
        if (
            not (isinstance(bewijs, dict) and is_bewijs_zonder_tabel(bewijs))
            or bewijs["tool"] != TOOL_GET_MBO_INDICATOREN
        ):
            continue
        try:
            parsed = json.loads(str(bewijs.get("resultaat") or ""))
        except ValueError:
            continue
        if isinstance(parsed, dict):
            uitvoer.append(parsed)
    return uitvoer


def mbo_definities(berekeningen: list[dict], rapporttekst: str) -> list[dict]:
    """De definitie van elke mbo-indicator die het rapport noemt, uit het bewijs van get_mbo_indicatoren (#1518).

    Het begrip is het label uit `MATEN` ("Diplomaresultaat"), de definitie de tekst uit het veld `definities` van de
    tooluitvoer; mist dat veld, dan die uit de toolcode, voor een indicator waarvan de uitvoer een reeks heeft. Zonder
    get_mbo_indicatoren in het rekenbewijs geen mbo-definitie: het model schrijft er geen.
    """
    definities: list[dict] = []
    for uitvoer in _mbo_bewijs(berekeningen):
        uit_bron = gegeven if isinstance(gegeven := uitvoer.get("definities"), dict) else {}
        for indicator, label in MBO_MATEN.items():
            tekst = uit_bron.get(indicator) or (MBO_DEFINITIES[indicator] if indicator in uitvoer else None)
            if not isinstance(tekst, str) or not _MBO_GENOEMD[indicator].search(rapporttekst or ""):
                continue
            if (item := {"begrip": label, "definitie": tekst}) not in definities:
                definities.append(item)
    return definities
