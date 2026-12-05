"""`relatie` alleen na een mislukte koppeling, geen vaste extra ronde vóór `koppel_data` (#1452, onderzoek #1218).

Bij een koppelvraag riep de agent eerst `relatie` aan en daarna `koppel_data`: een eigen modelronde van 3 tot 4 s per
vraag, terwijl `koppel_data` zelf de sleutels normaliseert en de overlap meldt. De prompt en de toolbeschrijvingen
schrijven nu voor: bij bekende sleutels (`koppelbaar_via`) direct `koppel_data`, en `relatie` als herstel wanneer de
koppeling mislukt (geen sleutelkolom, geen enkele rij `beide`, veel-op-veel). De regels die elke rij houden
(`koppelstatus`, geen 0, geen inner join) blijven staan.
"""

import json
from pathlib import Path

from agent import plankaart
from tools import studiekeuze
from tools.schemas import TOOL_KOPPEL_DATA, TOOL_RELATIE, TOOL_SCHEMAS

_ROOT = Path(__file__).parents[1]
_PROMPT = (_ROOT / "prompts" / "system.md").read_text(encoding="utf-8")


def _regel(begin: str) -> str:
    [regel] = [r for r in _PROMPT.splitlines() if r.startswith(begin)]
    return regel


def _beschrijving(naam: str) -> str:
    [schema] = [s for s in TOOL_SCHEMAS if s["function"]["name"] == naam]
    return schema["function"]["description"]


# --- De prompt ------------------------------------------------------------------------------------------------------


def test_de_prompt_schrijft_geen_relatie_voor_elke_koppeling_meer_voor():
    assert "roep dan eerst `relatie`" not in _PROMPT
    assert "eerst `relatie`" not in _PROMPT
    assert "ga verder met `relatie` en `koppel_data`" not in _PROMPT


def test_bij_bekende_sleutels_koppelt_de_prompt_direct():
    regel = _regel("- **Koppelen**")
    assert "`koppelbaar_via`" in regel
    direct = regel.index("direct met `koppel_data(")
    # `koppel_data` komt eerst; `relatie` staat erna, als herstel.
    assert direct < regel.index("`relatie(data_key, andere_key)`")


def test_relatie_is_het_herstel_na_een_mislukte_koppeling():
    regel = _regel("- **Koppelen**")
    herstel = regel[regel.index("`relatie(data_key, andere_key)`") :]
    assert "mislukt" in herstel
    for geval in ("geen sleutelkolom", "geen rij `beide`", "veel-op-veel"):
        assert geval in herstel, geval
    # Ook voor de vertaling van sleutelwaarden, als `koppel_data` die niet meldt.
    assert "vertalen" in herstel


def test_de_regels_die_elke_rij_houden_blijven_in_de_prompt():
    regel = _regel("- **Koppelen**")
    assert "`koppelstatus`" in regel and "vul nooit 0 in" in regel
    assert "`dropna`" in regel and "inner join" in regel
    assert 'geen eigen `merge` of `how="left"`' in regel


def test_een_bevestigd_plan_gaat_verder_met_koppel_data():
    regel = _regel("- **Plan voorleggen**")
    assert "ga verder met `koppel_data`" in regel
    assert "`relatie` alleen als de koppeling mislukt" in regel


# --- De toolteksten zeggen hetzelfde ------------------------------------------------------------------------------------


def test_de_toolbeschrijvingen_vragen_geen_relatie_vooraf():
    koppel = _beschrijving(TOOL_KOPPEL_DATA)
    assert "na relatie(" not in koppel
    assert "mislukt" in koppel and "relatie" in koppel
    relatie = _beschrijving(TOOL_RELATIE)
    assert "vraag dit vóór je twee bronnen combineert" not in relatie
    assert "mislukt" in relatie
    functie = plankaart.SCHEMA["function"]
    assert isinstance(functie, dict)
    plan = functie["description"]
    assert "ga je verder met relatie en koppel_data" not in plan
    assert "ga je verder met koppel_data" in plan


def test_de_koppelzin_van_de_studiekeuzedatabase_koppelt_direct():
    zin = studiekeuze.KOPPELEN
    assert "eerst relatie" not in zin
    assert zin.index("koppel_data(") < zin.index("relatie(")
    assert "nooit 0" in zin and "dropna" in zin


# --- De eval van een koppelvraag vraagt geen relatie-ronde --------------------------------------------------------------


def test_de_koppeleval_vraagt_geen_relatie_ronde():
    evals = json.loads((_ROOT / "tests" / "e2e" / "evaluations.json").read_text(encoding="utf-8"))
    [case] = [e for e in evals["evaluations"] if e.get("label") == "koppel-duo-cbs-gemeente"]
    verwacht = case["expected"]
    assert "koppel_data" in verwacht["must_contain_tools"]
    assert "relatie" not in verwacht["must_contain_tools"]
    assert "relatie" not in verwacht["tool_flow"]
