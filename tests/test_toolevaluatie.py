"""De toolevaluatie (tests/toolevaluatie): de vragenset direct, via MCP en via de chatroute, zonder model of netwerk.

`test_de_set_slaagt_direct_en_via_mcp` is de meting zelf; `scripts/meet_toolevaluatie.py` draait die test en leest
het rapport dat hij schrijft (TOOLEVALUATIE_RAPPORT). De andere tests bewijzen dat de meting kan falen.
"""

import copy
import json
import os
from pathlib import Path

import pytest

import server
from routes import mcp_http
from tests.toolevaluatie import harnas
from tests.toolevaluatie.bronnen import zet_niveaubestand

RAPPORT = "TOOLEVALUATIE_RAPPORT"
VRAGEN = "TOOLEVALUATIE_VRAGEN"


@pytest.fixture(autouse=True)
def _bronnen(gouden, monkeypatch, tmp_path):
    """De gouden bronnen met het niveaubestand; /mcp aan met alleen de dummysleutel van de harnas."""
    zet_niveaubestand(monkeypatch)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "toolevaluatie.db"))
    monkeypatch.setattr(mcp_http, "MCP_API_KEYS", (harnas.SLEUTEL,))
    harnas.store_leeg()
    yield
    harnas.store_leeg()


def _app():
    return server.create_app(api_docs=False)


def _vraag(vragen, vraag_id):
    return copy.deepcopy(next(v for v in vragen if v["id"] == vraag_id))


def test_de_set_dekt_wat_de_verkenning_vraagt():
    vragen = harnas.laad_vragen()
    assert len(vragen) >= 12
    tools = {v["tool"] for v in vragen}
    assert {"search_catalog", "dataset_details", "aantallen_per_jaar", "vergelijk_instellingen"} <= tools
    soorten = {v["verwacht"]["soort"] for v in vragen}
    assert set(harnas.SOORTEN) <= soorten
    klassen = {v["verwacht"].get("foutklasse") for v in vragen}
    assert {"schema", "onbekende_instelling", "onbekende_tool"} <= klassen
    assert any("opleiding" in v["argumenten"] for v in vragen), "get_maat voor een opleiding"
    assert any(v.get("chat", {}).get("tool") == "get_maat" for v in vragen), "get_maat voor een instelling"
    assert any("bewijs.kwaliteit.onderdrukte_cellen" in v["verwacht"].get("waarden", {}) for v in vragen)


def test_de_set_slaagt_direct_en_via_mcp():
    pad = os.environ.get(VRAGEN)
    meting = harnas.meet(_app(), harnas.laad_vragen(Path(pad) if pad else None))
    if uit := os.environ.get(RAPPORT):
        Path(uit).write_text(json.dumps(meting.als_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + harnas.rapport(meting))

    assert meting.afwijkend == [], harnas.rapport(meting)
    defs = meting.tooldefinities
    assert defs["schema_anders"] == [], "MCP en chat delen elk invoerschema"
    assert "get_maat" in defs["alleen_chat"]


def test_een_foute_waarde_is_een_fail():
    vraag = _vraag(harnas.laad_vragen(), "maat-instelling-wo")
    vraag["verwacht"]["per_jaar"]["2025/26"] += 1

    afwijkingen = harnas.beoordeel(vraag, harnas.direct(vraag))

    assert len(afwijkingen) == 1 and afwijkingen[0].startswith("per_jaar {")
    assert "'2025/26': 36769}, verwacht" in afwijkingen[0]


@pytest.mark.parametrize(
    ("vraag_id", "wijziging", "melding"),
    [
        ("onbekende-instelling", {"foutklasse": "schema"}, "foutklasse 'onbekende_instelling', verwacht 'schema'"),
        ("zoek-zonder-treffer", {"soort": "waarde"}, "soort 'no_match', verwacht 'waarde'"),
        ("details-p01hoinges", {"bron": "CBS"}, "bewijs.bron 'DUO', verwacht 'CBS'"),
        ("maat-opleiding", {"waarden": {"opleiding.code": "60400"}}, "opleiding.code: '50400', verwacht '60400'"),
        ("schema-onbekende-parameter", {"bevat": "onzin"}, "de foutmelding noemt 'onzin' niet"),
    ],
    ids=["foutklasse", "soort", "bron", "waarde", "foutmelding"],
)
def test_een_bewust_foute_verwachting_is_een_fail(vraag_id, wijziging, melding):
    vraag = _vraag(harnas.laad_vragen(), vraag_id)
    vraag["verwacht"] |= wijziging

    afwijkingen = harnas.beoordeel(vraag, harnas.direct(vraag))

    assert len(afwijkingen) == 1 and afwijkingen[0].startswith(melding), afwijkingen


def test_een_ontbrekende_dimensie_is_een_fail():
    vraag = _vraag(harnas.laad_vragen(), "maat-instelling-wo")
    vraag["dimensies"] = {"reeks": ["schooljaar", "aantal", "geslacht"]}

    assert harnas.beoordeel(vraag, harnas.direct(vraag)) == ["dimensie reeks[0]: mist geslacht"]


def test_de_meting_meldt_een_foute_verwachting_als_fail_in_het_totaal():
    """Eind tot eind: een set met één foute verwachting geeft één afwijking, ook via MCP, en het rapport zegt FAIL."""
    vragen = [_vraag(harnas.laad_vragen(), i) for i in ("maat-instelling-wo", "onbekende-instelling")]
    vragen[0]["verwacht"]["waarden"]["bewijs.dataset_id"] = "p01hoopl"

    meting = harnas.meet(_app(), vragen)

    assert meting.afwijkend == ["maat-instelling-wo"]
    fout = meting.resultaten[0]
    assert fout.afwijkingen == fout.mcp_afwijkingen == ["bewijs.dataset_id: 'p01hoinges', verwacht 'p01hoopl'"]
    assert "| maat-instelling-wo | aantallen_per_jaar | waarde | FAIL: " in harnas.rapport(meting)
    assert "Totaal: 1 van 2 geslaagd." in harnas.rapport(meting)


def test_vergelijk_routes_benoemt_het_verschil():
    gelijk = harnas.Uitkomst('{"a": 1}', False)
    afgekapt = harnas.Uitkomst(json.dumps({"melding": "Afgekapt: het resultaat had 20 tekens", "begin": "{"}), False)

    assert harnas.vergelijk_routes(gelijk, gelijk)[0] == "gelijk"
    assert harnas.vergelijk_routes(gelijk, afgekapt) == (
        "verschil",
        "afkapping: MCP begrenst het resultaat (begin, bewijs en vervolg blijven)",
    )
    assert harnas.vergelijk_routes(gelijk, harnas.Uitkomst('{"a": 2}', False))[0] == "afwijking"
    assert harnas.vergelijk_routes(gelijk, harnas.Uitkomst("kapot", True))[0] == "afwijking"


def test_het_script_geeft_exit_1_bij_een_afwijking(capsys):
    from scripts import meet_toolevaluatie

    goed = {
        "server": {},
        "totaal": 1,
        "geslaagd": 1,
        "afwijkend": [],
        "tooldefinities": _defs(),
        "vragen": [_regel(True)],
    }
    fout = goed | {"geslaagd": 0, "afwijkend": ["v"], "vragen": [_regel(False)]}

    assert meet_toolevaluatie.uitslag(goed, pytest_code=0) == 0
    assert meet_toolevaluatie.uitslag(fout, pytest_code=1) == 1
    assert meet_toolevaluatie.uitslag(None, pytest_code=1) == 1
    uit = capsys.readouterr().out
    assert "Totaal: 1 van 1 geslaagd." in uit and "FAIL: x" in uit and "geen rapport" in uit


def _defs():
    return {k: [] for k in ("schema_gelijk", "schema_anders", "beschrijving_anders", "alleen_chat", "alleen_mcp")}


def _regel(geslaagd):
    return {
        "id": "v",
        "tool": "t",
        "verwacht": "waarde",
        "geslaagd": geslaagd,
        "afwijkingen": [] if geslaagd else ["x"],
        "mcp_afwijkingen": [],
        "route": ["gelijk", "envelope"],
        "chat": None,
    }
