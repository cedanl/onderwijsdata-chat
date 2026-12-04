"""Rapportdatum, manifest en RIO-peildatum volgen de Nederlandse kalender, niet de UTC-klok van de pod (#1416)."""

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from agent import manifest
from agent.report import _nl_datum
from core.tijd import vandaag_nl
from tools import rio

# 23:30 UTC op 3 december: in Nederland al 00:30 op 4 december.
_LAAT = datetime(2026, 12, 3, 23, 30, tzinfo=UTC)


@pytest.fixture
def vaste_klok(monkeypatch):
    monkeypatch.setattr("core.tijd._nu", lambda: _LAAT)


def test_helper_rekent_om_naar_europe_amsterdam():
    assert vandaag_nl(_LAAT) == date(2026, 12, 4)
    assert vandaag_nl(datetime(2026, 12, 3, 22, 59, tzinfo=UTC)) == date(2026, 12, 3)


def test_tijdzonedata_is_er():
    assert datetime(2026, 1, 1, tzinfo=ZoneInfo("Europe/Amsterdam")).utcoffset() == timedelta(hours=1)


def test_rapportdatum(vaste_klok):
    assert _nl_datum() == "4 december 2026"


def test_rio_peildatum_en_opgehaald_op(vaste_klok, monkeypatch):
    monkeypatch.setattr(rio, "rio_filters", lambda resource: ["datumGeldigOp"])
    assert rio._peil("erkenningen", {}) == ("2026-12-04", "stand van 04-12-2026")
    monkeypatch.setattr(rio, "rio_filters", lambda resource: [])
    assert rio._peil("erkenningen", {}) == (None, "opgehaald op 04-12-2026")


def test_manifest_gemaakt_op(vaste_klok):
    with patch("agent.manifest.get_supported_openai_params", return_value=[]):
        assert manifest.bouw("m/x", [])["gemaakt_op"] == "04-12-2026"


@pytest.mark.parametrize("pad", ["agent/report.py", "agent/manifest.py", "agent/report_afwijking.py", "tools/rio.py"])
def test_geen_kale_date_today(pad):
    bron = (Path(__file__).parent.parent / pad).read_text(encoding="utf-8")
    assert not re.search(r"\bdate\.today\(\)", bron), (
        f"{pad} leest de UTC-klok van de pod; gebruik core.tijd.vandaag_nl"
    )
