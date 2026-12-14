"""De keuzes van het formulier in de beurt erna: de route (agent/formulierroute.py) en de Uitgangspunt-regel van het
rendement, op de vraag met haar keuzes als tekst (#1687).

Karakterisering: deze tests liepen groen op de code van vóór de keuzes als data, en houden het tekstpad vast dat een
heropend gesprek (alleen tekst, geen sleutels in de sessie) nog neemt.
"""

import importlib
import json

import pandas as pd
import pytest

from agent import beurtvraag, formulierroute
from agent.telprofielen.bepaald import HO, MBO
from agent.telprofielen.diplomas import (
    DIPLOMARESULTAAT,
    RENDEMENT_5,
    RENDEMENT_MBO,
    UITGANGSPUNT_HO,
    UITGANGSPUNT_MBO,
    UITGANGSPUNT_RENDEMENT_MBO,
)
from agent.telprofielen.instroom import CBS_PER_FASE, DUO_ERSTEJAARS
from agent.uitgangspunt import rendement_delen as uitgangspunt_delen
from tests.telprofiel_hulp import zet_register
from tools import store

run_module = importlib.import_module("agent.run")

_ZONDER_MBO_TOOLS = frozenset({"get_rendement_mbo", "get_mbo_indicatoren"})
_PERIODE = "Periode: Laatste beschikbare jaar"
_MBO_GEKOZEN = f"Wat is het rendement? Onderwijs: {MBO}\nDiploma's: {RENDEMENT_MBO}\n{_PERIODE}"
_HO_GEKOZEN = f"Wat is het rendement in het wo? Termijn: {RENDEMENT_5}\n{_PERIODE}"
_INSTROOM = f"Hoeveel instroom? Onderwijs: {HO}\n"
_EERSTEJAARS = f"{_INSTROOM}Instroom: {DUO_ERSTEJAARS}\n{_PERIODE}\nRegio: Landelijk"
_MASTERS = f"{_INSTROOM}Instroom: {CBS_PER_FASE}\n{_PERIODE}\nRegio: Landelijk"
_RENDEMENT_MBO_STAP = ("get_rendement_mbo", '{"instelling": "Curio", "rendement_per_jaar": []}')


@pytest.fixture(autouse=True)
def register(monkeypatch):
    zet_register(monkeypatch)


def _cohort(key: str = "cbs:83285NED:karakter") -> tuple[str, str]:
    """Een geladen CBS-cohorttabel in de store, als toolstap."""
    tabel = key.split(":")[1]
    meta = store.KeyMeta(
        bron="cbs", dataset=tabel, laad=("get_cbs_data", {"dataset_id": tabel, "filters": {"$filter": "x"}})
    )
    store.put(key, pd.DataFrame({"Startjaar": ["2018"], "TotaalGediplomeerden_10": [79.0]}), meta)
    return ("get_cbs_data", json.dumps({"data_key": key}))


# ── De route op tekst ─────────────────────────────────────────────────────────


def test_mbo_met_na_3_jaar_is_geen_termijn_maar_de_mbo_maat_zonder_instelling():
    route = formulierroute.route(_MBO_GEKOZEN, {})
    assert route is not None
    assert route.bron == "85356NED" and route.tools == ("get_cbs_data",)
    assert route.geweigerd == frozenset() and route.zonder_tools == _ZONDER_MBO_TOOLS
    assert route.stuurtekst.startswith(f'De gebruiker koos op het formulier "{RENDEMENT_MBO}", een maat per')


def test_een_termijn_van_het_ho_kiest_de_cohorttabel():
    route = formulierroute.route(_HO_GEKOZEN, {})
    assert route is not None and route.bron == "83285NED" and route.geweigerd == {"83282NED", "83286NED"}
    assert route.stuurtekst.startswith(f'De gebruiker koos op het formulier "{RENDEMENT_5}"')


def test_eerstejaars_ho_en_daarna_ook_masters():
    eerstejaars = formulierroute.route(_EERSTEJAARS, {})
    assert eerstejaars is not None and eerstejaars.bron == "p02ho1ejrs"
    assert eerstejaars.tools == ("get_duo_data", "query_data") and eerstejaars.geweigerd == {"85422NED", "85421NED"}
    masters = formulierroute.route(_MASTERS, {})
    assert masters is not None and masters.bron == "85422NED" and masters.geweigerd == frozenset()
    # Staan beide in de tekst (de eerste keuze en daarna "Ook masters"), dan gaat "Ook masters" voor.
    beide = formulierroute.route(f"{_EERSTEJAARS}\nInstroom: {CBS_PER_FASE}", {})
    assert beide == masters


def test_eerstejaars_hoger_is_geen_keuze_voor_eerstejaars_ho():
    """Woordgrens: het label "Eerstejaars ho" staat niet in "Eerstejaars hoger onderwijs"."""
    assert formulierroute.route(f"{_INSTROOM}Instroom: Eerstejaars hoger onderwijs\nRegio: Landelijk", {}) is None
    assert formulierroute.route("Hoeveel Eerstejaars hogeschool-studenten landelijk?", {}) is None


# ── De Uitgangspunt-delen van het rendement op tekst ──────────────────────────


def test_het_mbo_label_met_na_3_jaar_geeft_geen_ho_rendement():
    """ "na 3 jaar" in "Diploma's na 3 jaar per eerstejaars" is geen termijn, ook niet met een cohorttabel geladen."""
    stappen = [_cohort(), _RENDEMENT_MBO_STAP]
    assert uitgangspunt_delen(_MBO_GEKOZEN, stappen) == [UITGANGSPUNT_RENDEMENT_MBO]
    getypt = "Hoeveel diploma's na 3 jaar per eerstejaars heeft Albeda?"
    assert uitgangspunt_delen(getypt, stappen) == [UITGANGSPUNT_RENDEMENT_MBO]


def test_een_termijn_geeft_het_ho_rendement_met_de_populatie():
    assert uitgangspunt_delen(_HO_GEKOZEN, [_cohort()]) == [f"{UITGANGSPUNT_HO}, starters in het wo (CBS 83285NED)"]
    # Ook als de vraag de termijn zelf noemt.
    getypt = "Wat is het rendement na 5 jaar in het wo?"
    assert uitgangspunt_delen(getypt, [_cohort()]) == [f"{UITGANGSPUNT_HO}, starters in het wo (CBS 83285NED)"]


def test_het_diplomaresultaat():
    vraag = f"Wat is het rendement? Onderwijs: {MBO}\nDiploma's: {DIPLOMARESULTAAT}\n{_PERIODE}"
    assert uitgangspunt_delen(vraag, [("get_mbo_indicatoren", "{}")]) == [UITGANGSPUNT_MBO]
    assert uitgangspunt_delen(vraag, []) == []


# ── Een heropend gesprek: alleen tekst, geen sleutels in de sessie ────────────


def _heropend(antwoord: str) -> tuple[list[dict], dict]:
    """Een gesprek met een vraag en het antwoord op het formulier, en een sessie zonder de keuzes per vraag."""
    berichten = [
        {"role": "user", "content": "Wat is het rendement in het wo?"},
        {"role": "assistant", "content": "Na hoeveel jaar tel je het rendement?"},
        {"role": "user", "content": antwoord},
    ]
    return berichten, {"clarify_rondes": 1, "clarify_keuzes": []}


def test_een_heropend_gesprek_leest_de_keuzes_uit_de_tekst():
    berichten, sessie = _heropend(f"Termijn: {RENDEMENT_5}\n{_PERIODE}")
    bv = beurtvraag.bouw(berichten, sessie)
    route = run_module._formulierroute(bv, sessie)
    assert bv.met_keuzes == _HO_GEKOZEN
    assert route == formulierroute.route(_HO_GEKOZEN, {})
    assert route is not None and route.bron == "83285NED"
    tekst = run_module._met_kopregels("Het rendement is 79%.", berichten, sessie, [_cohort()], bv=bv)
    assert f"{UITGANGSPUNT_HO}, starters in het wo (CBS 83285NED)" in tekst
