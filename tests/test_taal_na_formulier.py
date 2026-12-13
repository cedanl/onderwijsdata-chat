"""Na een verduidelijkingsformulier beslist de oorspronkelijke vraag de taal van het antwoord (#1449).

De taalinstructie en de taalcontrole lazen alleen het laatste gebruikersbericht. Na een formulier is dat de tekst
van de keuzes ("Sector: mbo\\nDefinitie: National vsv (CBS)"): daarin is geen taal te herkennen, dus kreeg het model
geen taalinstructie en schreef het Nederlands op een Engelse vraag. Nu beslist de vraag met haar keuzes
(`Beurtvraag.met_keuzes`), net als het Uitgangspunt.
"""

import asyncio
import importlib
from types import SimpleNamespace
from unittest.mock import patch

from agent import beurtvraag
from agent.antwoordtaal import verkeerde_antwoordtaal
from agent.controles import antwoordcontrole

run_module = importlib.import_module("agent.run")

_EN = "Schrijf het hele antwoord in het Engels (Answer in English)"
_NL = "Schrijf het antwoord in het Nederlands."
_FORMULIER = "Sector: mbo\nDefinitie: National vsv (CBS)"
_NA_FORMULIER = {"clarify_rondes": 1, "clarify_keuzes": ["mbo", "National vsv (CBS)"]}
_NL_ANTWOORD = (
    "Het percentage voortijdig schoolverlaters in het mbo was in 2023/24 5,9 procent. Dat is meer dan het jaar "
    "ervoor, en het ligt hoger bij de studenten op niveau 1 en 2 dan bij de studenten op niveau 3 en 4."
)


def _gesprek(vraag: str, keuzes: str = _FORMULIER) -> list[dict]:
    return [
        {"role": "user", "content": vraag},
        {"role": "assistant", "content": ""},
        {"role": "user", "content": keuzes},
    ]


def _run(messages: list[dict], session: dict) -> dict:
    """Wat de toolloop van `run` krijgt: de systeemtekst met de beurtcontext en de antwoordcontrole."""
    meegegeven: dict = {}

    async def nep_loop(history, **kwargs):
        meegegeven.update(kwargs)
        return SimpleNamespace(aborted="tools")

    async def emit(_event):
        pass

    with (
        patch("prompts.instellingsprofiel", return_value=None),
        patch.object(run_module, "tool_loop", nep_loop),
        patch.object(run_module, "vaste_vragen", lambda *a, **k: []),
    ):
        asyncio.run(run_module.run(messages, session=dict(session), emit=emit))
    return meegegeven


def _beurtcontext(meegegeven: dict) -> str:
    return meegegeven["system"][0]["content"][-1]["text"]


def test_de_keuzes_alleen_hebben_geen_taal():
    """De oorzaak: het laatste bericht alleen geeft geen instructie en geen probleem."""
    assert run_module._beurtcontext(_FORMULIER, {}, False).find("Taal:") == -1
    assert verkeerde_antwoordtaal(_FORMULIER, _NL_ANTWOORD) == []


def test_na_een_formulier_krijgt_een_engelse_vraag_de_engelse_instructie():
    beurt = _beurtcontext(_run(_gesprek("What is the dropout rate?"), _NA_FORMULIER))
    assert _EN in beurt and _NL not in beurt


def test_de_beurtcontext_neemt_de_vraag_voor_de_taal_apart():
    vraag = beurtvraag.bouw(_gesprek("What is the dropout rate?"), _NA_FORMULIER).met_keuzes
    assert _EN in run_module._beurtcontext(_FORMULIER, _NA_FORMULIER, False, taalvraag=vraag)


def test_na_een_formulier_vindt_de_taalcontrole_een_nederlands_antwoord():
    check = _run(_gesprek("What is the dropout rate?"), _NA_FORMULIER)["check"]
    problemen = check(_NL_ANTWOORD, [])
    assert any("de vraag is in het Engels gesteld" in p for p in problemen), problemen


def test_de_antwoordcontrole_toetst_de_taal_aan_de_taalvraag():
    vraag = beurtvraag.bouw(_gesprek("What is the dropout rate?"), _NA_FORMULIER).met_keuzes
    check = antwoordcontrole(_FORMULIER, [], [], [], [], lambda *_: [], False, taalvraag=vraag)
    assert any("de vraag is in het Engels gesteld" in p for p in check(_NL_ANTWOORD, []))


def test_een_nederlandse_vraag_na_een_formulier_houdt_de_nederlandse_instructie():
    gesprek = _gesprek("Wat is het percentage voortijdig schoolverlaters?")
    meegegeven = _run(gesprek, _NA_FORMULIER)
    beurt = _beurtcontext(meegegeven)
    assert _NL in beurt and _EN not in beurt
    assert not any("gesteld" in p for p in meegegeven["check"](_NL_ANTWOORD, []))


def test_zonder_formulier_beslist_de_vraag_zelf():
    beurt = _beurtcontext(_run([{"role": "user", "content": "What is the dropout rate in the mbo?"}], {}))
    assert _EN in beurt
