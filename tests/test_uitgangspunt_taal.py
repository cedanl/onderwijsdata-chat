"""Een Engels antwoord met het Nederlandse Telling-blok uit code krijgt de Engelse Uitgangspunt-regel (#1389).

De eerste reparatie haalde alleen de regel "Niet meegeteld:" weg voor de taalkeuze. Het Telling-blok met de
teldefinitie van DUO staat er ook onder, en die definitie is lang en Nederlands: daarmee las de hele tekst als
Nederlands en kreeg een Engels antwoord "**Uitgangspunt:**" en "aanname:". Deze tests gebruiken de echte
`met_telling` met de echte teldefinitie uit de DUO-catalogus, en de echte regel "Niet meegeteld:".
"""

import importlib
import json

import pandas as pd
import pytest

from agent.niet_meegeteld import KOP as NIET_MEEGETELD_KOP
from agent.telling import met_telling
from agent.uitgangspunt import AANNAME, AANNAME_EN, KOP, KOP_EN
from tools import TOOL_GET_MAAT, duo_meta, store
from tools.maten import MBO_STUDENTEN, PERSONEN_HO
from tools.store import KeyMeta

run_module = importlib.import_module("agent.run")


def _maat(key: str, dataset: str, maat: str, code: str, naam: str, kolom: str, aantal: int) -> tuple[str, str]:
    """Een get_maat-stap op een DUO-bestand met de echte teldefinitie uit de catalogus in zijn metadata."""
    definitie = duo_meta.teldefinitie(duo_meta.record(dataset))
    assert definitie, f"de catalogus heeft geen teldefinitie voor {dataset}"
    store.put(
        key,
        pd.DataFrame({"STUDIEJAAR": [2024], "INSTELLINGSCODE_ACTUEEL": [code], kolom: [aantal]}),
        KeyMeta(
            bron="duo",
            dataset=dataset,
            resource=3,
            periodekolom="STUDIEJAAR",
            schooljaren=(2024,),
            instellingskolom="INSTELLINGSCODE_ACTUEEL",
            instellingen=(code,),
            teldefinitie=definitie,
        ),
    )
    result = {
        "data_key": key,
        "maat": maat,
        "vorm": "alle",
        "instelling": {"naam": naam, "instellingscode": code},
        "recept": {"bron": "duo", "dataset": dataset},
        "rijen": [{"STUDIEJAAR": 2024, kolom: aantal}],
    }
    return TOOL_GET_MAAT, json.dumps(result)


def _uva() -> tuple[str, str]:
    return _maat(
        "duo:p01hoinges:3:uva", "p01hoinges", PERSONEN_HO, "21PK", "Universiteit van Amsterdam", "AANTAL", 41234
    )


def _albeda() -> tuple[str, str]:
    return _maat(
        "duo:mbo-studenten-per-instelling:3:albeda",
        "mbo-studenten-per-instelling",
        MBO_STUDENTEN,
        "00GT",
        "Albeda",
        "AANTAL",
        18456,
    )


def _antwoord(modeltekst: str, vraag: str, stap: tuple[str, str], session: dict | None = None) -> str:
    """Zoals `run`: eerst het Telling-blok onder de modeltekst (`_eindtekst`), dan de kopregels erboven."""
    tekst = met_telling(modeltekst, [stap[1]])
    assert "**Telling**" in tekst, "de echte met_telling zet het blok met de teldefinitie eronder"
    messages = [{"role": "user", "content": vraag}]
    return run_module._met_kopregels(tekst, messages, session or {}, [stap])


def _regel(tekst: str) -> str:
    """De alinea direct onder de kernzin: daar staat de regel (#1536)."""
    return tekst.split("\n\n")[1]


_VRAAG_UVA = "How many students did the University of Amsterdam have in 2024?"
_EN_UVA = (
    "**Assumption:** students = enrolled persons on 1 October.\n\n"
    "The University of Amsterdam had 41,234 students in 2024."
)


def test_een_engels_ho_antwoord_met_teldefinitie_krijgt_de_engelse_kop_en_marker():
    tekst = _antwoord(_EN_UVA, _VRAAG_UVA, _uva())

    regel = _regel(tekst)
    assert regel.startswith(KOP_EN), regel
    assert f"{AANNAME_EN} students = enrolled persons on 1 October" in regel
    assert KOP not in tekst and AANNAME not in tekst
    # De regels uit code staan er allebei: de taal kwam niet doordat er een ontbrak.
    assert NIET_MEEGETELD_KOP in tekst and "**Telling**" in tekst


def test_een_engels_mbo_antwoord_met_teldefinitie_krijgt_de_engelse_kop_en_marker():
    vraag = "How many students did Albeda have in 2024?"
    modeltekst = "**Assumption:** all learning pathways together.\n\nAlbeda had 18,456 students in 2024."

    tekst = _antwoord(modeltekst, vraag, _albeda(), {"chat_settings": {"instelling": "Albeda"}})

    regel = _regel(tekst)
    assert regel.startswith(KOP_EN), regel
    assert f"{AANNAME_EN} all learning pathways together" in regel
    assert KOP not in tekst and AANNAME not in tekst and "**Telling**" in tekst


def test_een_kort_engels_antwoord_met_teldefinitie_volgt_de_vraag():
    tekst = _antwoord("41,234.", _VRAAG_UVA, _uva())
    assert _regel(tekst).startswith(KOP_EN) and KOP not in tekst


@pytest.mark.parametrize(
    ("modeltekst", "vraag"),
    [
        (
            "**Aanname:** studenten = ingeschreven personen op 1 oktober.\n\n"
            "De Universiteit van Amsterdam had in 2024 41.234 studenten.",
            "Hoeveel studenten had de Universiteit van Amsterdam in 2024?",
        ),
        ("41.234.", "Hoeveel studenten had de Universiteit van Amsterdam in 2024?"),
    ],
)
def test_een_nederlands_antwoord_met_teldefinitie_houdt_de_nederlandse_kop(modeltekst, vraag):
    tekst = _antwoord(modeltekst, vraag, _uva())

    regel = _regel(tekst)
    assert regel.startswith(KOP), regel
    assert KOP_EN not in tekst and AANNAME_EN not in tekst
    if "Aanname" in modeltekst:
        assert f"{AANNAME} studenten = ingeschreven personen" in regel
