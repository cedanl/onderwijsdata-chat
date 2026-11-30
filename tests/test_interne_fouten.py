"""Een interne fout blijft onder haar fout-ID na te gaan, ook als het log van de pod weg is (#1305)."""

import logging
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core import errors
from persistence import db, interne_fout, opschonen

GEHEIM = "vraag van de gebruiker: hoeveel studenten heeft Utrecht"


@pytest.fixture
def pad(tmp_path, monkeypatch):
    pad = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_PATH", str(pad))
    db.init_db()
    monkeypatch.setattr(errors, "BEWAREN", True)
    return pad


def _wacht():
    """Tot de achtergrondthread alles van vóór deze aanroep heeft geschreven (één thread, dus op volgorde)."""
    errors._BEWAARDER.submit(lambda: None).result(timeout=5)


def _diep():
    raise KeyError(GEHEIM)


def _gooi():
    _diep()


def _gevangen() -> Exception:
    try:
        _gooi()
    except Exception as exc:
        return exc
    raise AssertionError("geen uitzondering")


def test_de_fout_staat_onder_haar_id_met_plek_en_zonder_tekst(pad):
    fout_id = errors.log_interne_fout(_gevangen(), "verwerking")
    _wacht()

    rij = db.interne_fout(fout_id)
    assert rij is not None
    assert rij["waar"] == "verwerking"
    assert rij["kenmerk"].startswith("KeyError ")
    assert rij["plek"].startswith("tests/test_interne_fouten.py:")
    assert rij["plek"].split(" < ")[:2] == [
        f"tests/test_interne_fouten.py:{_diep.__code__.co_firstlineno + 1} _diep",
        f"tests/test_interne_fouten.py:{_gooi.__code__.co_firstlineno + 1} _gooi",
    ]
    assert rij["versie"]
    alles = sqlite3.connect(pad).execute("SELECT * FROM interne_fouten").fetchall()
    assert GEHEIM not in repr(alles) and "Utrecht" not in repr(alles)


def test_de_melding_aan_de_gebruiker_noemt_een_bewaard_id(pad):
    event = errors.error_event(_gevangen())
    _wacht()

    fout_id = event["message"].split("fout-ID ")[1][:8]
    rij = db.interne_fout(fout_id)
    assert rij is not None and rij["waar"] == "verwerking"


def test_bij_een_keten_telt_de_plek_van_de_oorzaak():
    try:
        try:
            _gooi()
        except KeyError as oorzaak:
            raise RuntimeError("buiten") from oorzaak
    except RuntimeError as exc:
        assert errors.plek(exc).startswith("tests/test_interne_fouten.py:") and " _diep" in errors.plek(exc)


def test_een_fout_zonder_traceback_heeft_geen_plek():
    assert errors.plek(ValueError("nooit opgegooid")) == ""


def test_een_pakketpad_verliest_de_map_van_de_installatie():
    pad = "/app/.venv/lib/python3.14/site-packages/litellm/main.py"
    assert errors._bestand(pad) == "litellm/main.py"


def test_een_databasefout_bij_het_bewaren_blijft_bij_een_waarschuwing(pad, monkeypatch, caplog):
    def kapot(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "interne_fout_bewaar", kapot)
    with caplog.at_level(logging.WARNING):
        fout_id = errors.log_interne_fout(_gevangen(), "verwerking")
        _wacht()

    assert f"Interne fout {fout_id} niet bewaard: OperationalError" in caplog.text
    assert "locked" not in caplog.text


def test_zonder_bewaren_schrijft_een_fout_niets(pad, monkeypatch):
    monkeypatch.setattr(errors, "BEWAREN", False)
    fout_id = errors.log_interne_fout(_gevangen(), "verwerking")
    _wacht()

    assert db.interne_fout(fout_id) is None


def test_de_opdrachtregel_toont_een_bewaarde_fout(pad, capsys):
    fout_id = errors.log_interne_fout(_gevangen(), "citaties")
    _wacht()

    assert interne_fout.main([fout_id.upper()]) == 0
    uitvoer = capsys.readouterr().out
    assert f"fout-ID  {fout_id}" in uitvoer and "waar     citaties" in uitvoer and " _diep" in uitvoer


def test_de_opdrachtregel_meldt_een_onbekend_id(pad, capsys):
    assert interne_fout.main(["00000000"]) == 1
    assert "Geen interne fout 00000000" in capsys.readouterr().out


def test_de_opschoning_ruimt_een_fout_van_31_dagen_op_en_houdt_die_van_29(pad):
    nu = datetime(2026, 11, 30, 3, 30, tzinfo=UTC)
    for fout_id, dagen in (("0000oud0", 31), ("0000jong", 29)):
        tijd = int((nu - timedelta(days=dagen)).timestamp())
        db.interne_fout_bewaar(fout_id, tijd, "verwerking", "KeyError", "", "test")

    aantallen = opschonen.schoon_op(opschonen.grenzen(opschonen.termijnen(), nu))

    assert db.interne_fout("0000oud0") is None
    assert db.interne_fout("0000jong") is not None
    assert aantallen["interne_fouten"] == 1
