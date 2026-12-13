"""De verduidelijkingsstaat in de sessie (agent/verduidelijkstaat.py): de schrijffuncties en wat ze achterlaten."""

import inspect
import re
from pathlib import Path

from agent import formulier, modelformulier, plankaart, session_data, verduidelijkstaat
from agent.formulier import Antwoord


def test_de_sleutels_van_formulier_en_plankaart_komen_uit_de_staat():
    assert formulier.OPEN == verduidelijkstaat.FORMULIER_OPEN == "clarify_formulier"
    assert plankaart.OPEN == verduidelijkstaat.PLAN_OPEN and plankaart.BEVESTIGD == verduidelijkstaat.PLAN_BEVESTIGD
    assert formulier.MAX_RONDES == verduidelijkstaat.MAX_RONDES == 1


def test_een_lege_sessie_leest_als_een_nieuwe_vraag():
    assert verduidelijkstaat.rondes({}) == 0
    assert verduidelijkstaat.keuzes({}) == [] and verduidelijkstaat.code_opties({}) == []
    assert verduidelijkstaat.keuzes_per_vraag({}) == {}
    assert verduidelijkstaat.formulier_mogelijk({})
    assert not verduidelijkstaat.formulier_mogelijk({verduidelijkstaat.RONDES: 1})


def test_reset_clarify_zet_de_staat_terug_en_sluit_open_alles():
    sessie = {
        verduidelijkstaat.RONDES: 2,
        verduidelijkstaat.KEUZES: ["Hbo"],
        verduidelijkstaat.CODE_OPTIES: ["Landelijk"],
        verduidelijkstaat.KEUZES_PER_VRAAG: {"sector": ["Hbo"]},
        verduidelijkstaat.FORMULIER_OPEN: {"id": "f"},
        verduidelijkstaat.PLAN_OPEN: {"id": "p"},
        verduidelijkstaat.PLAN_BEVESTIGD: {"id": "q"},
    }
    verduidelijkstaat.sluit_open(sessie)
    verduidelijkstaat.reset_clarify(sessie)
    assert sessie == {
        verduidelijkstaat.RONDES: 0,
        verduidelijkstaat.KEUZES: [],
        verduidelijkstaat.CODE_OPTIES: [],
        verduidelijkstaat.KEUZES_PER_VRAAG: {},
    }


def test_een_losse_keuze_telt_als_ronde_en_houdt_haar_sleutel():
    sessie: dict = {}
    verduidelijkstaat.kies(sessie, "Hbo")
    verduidelijkstaat.kies(sessie, "Bachelor")
    assert verduidelijkstaat.rondes(sessie) == 2
    assert verduidelijkstaat.keuzes(sessie) == ["Hbo", "Bachelor"]
    assert verduidelijkstaat.keuzes_per_vraag(sessie) == {verduidelijkstaat.LOSSE_KEUZE: ("Hbo", "Bachelor")}


def test_wijzig_vervangt_het_antwoord_en_laat_de_opties_uit_code_staan():
    sessie: dict = {}
    verduidelijkstaat.reset_clarify(sessie)
    verduidelijkstaat.voeg_code_opties_toe(sessie, ["Hbo", "Wo"])
    verduidelijkstaat.open_formulier(sessie, {"id": "f", "vragen": []}, na=2)
    open_form = sessie[verduidelijkstaat.FORMULIER_OPEN]
    assert open_form == {"id": "f", "vragen": [], "na": 2, "rondes": 0, "keuzes": [], "keuzes_per_vraag": {}}

    eerste = [Antwoord("sector", "Sector", ("Hbo",), None), Antwoord("niveau", "Niveau", ("Bachelor",), "Ad")]
    assert verduidelijkstaat.beantwoord_formulier(sessie, open_form, eerste) is False
    assert verduidelijkstaat.keuzes(sessie) == ["Hbo", "Bachelor", "Ad"]
    assert verduidelijkstaat.keuzes_per_vraag(sessie) == {"sector": ("Hbo",), "niveau": ("Bachelor", "Ad")}

    tweede = [Antwoord("sector", "Sector", ("Wo",), None), Antwoord("niveau", "Niveau", ("Master",), None)]
    assert verduidelijkstaat.beantwoord_formulier(sessie, open_form, tweede) is True
    assert verduidelijkstaat.rondes(sessie) == 1
    assert verduidelijkstaat.keuzes(sessie) == ["Wo", "Master"]
    assert verduidelijkstaat.keuzes_per_vraag(sessie) == {"sector": ("Wo",), "niveau": ("Master",)}
    assert verduidelijkstaat.code_opties(sessie) == ["Hbo", "Wo"]
    assert open_form["beantwoord"] is True


def test_een_plan_gaat_van_open_naar_bevestigd_en_weer_weg():
    sessie: dict = {}
    plan = {"id": "p"}
    verduidelijkstaat.open_plan(sessie, plan)
    assert sessie == {verduidelijkstaat.PLAN_OPEN: plan}
    verduidelijkstaat.bevestig_plan(sessie, plan)
    assert sessie == {verduidelijkstaat.PLAN_BEVESTIGD: plan}
    verduidelijkstaat.vergeet_bevestigd_plan(sessie)
    verduidelijkstaat.sluit_plan(sessie)
    verduidelijkstaat.sluit_formulier(sessie)
    assert sessie == {}


# ── Eén schrijver: de rest van de code noemt de sleutels niet en schrijft ze niet ──

_ROOT = Path(__file__).resolve().parent.parent
_MODULE = _ROOT / "agent" / "verduidelijkstaat.py"
_SLEUTEL_ALS_TEKST = re.compile(r"""["']clarify_[a-z_]+["']""")
_SLEUTELS = r"(?:(?:formulier|plankaart)\.(?:OPEN|BEVESTIGD)|verduidelijkstaat\.[A-Z_]+)"
_SCHRIJFT = re.compile(rf"\[{_SLEUTELS}\]\s*=(?!=)|\.(?:pop|setdefault)\(\s*{_SLEUTELS}|\bdel\s+\w+\[{_SLEUTELS}\]")


def _bronbestanden(*mappen: str) -> list[Path]:
    return [p for m in mappen for p in sorted((_ROOT / m).rglob("*.py")) if p != _MODULE]


def test_alleen_de_staat_noemt_de_clarify_sleutels():
    treffers = [
        f"{p.relative_to(_ROOT)}:{nr}"
        for p in _bronbestanden("agent", "routes", "core", "tools")
        for nr, regel in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if _SLEUTEL_ALS_TEKST.search(regel)
    ]
    assert treffers == []


def test_alleen_de_staat_schrijft_de_sleutels():
    treffers = [
        f"{p.relative_to(_ROOT)}:{nr}"
        for p in _bronbestanden("agent", "routes")
        for nr, regel in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if _SCHRIJFT.search(regel)
    ]
    assert treffers == []


def test_het_modelformulier_leest_de_sessie_niet():
    assert "session" not in inspect.signature(modelformulier.afgekeurd).parameters
    assert "formulier_mogelijk" in inspect.signature(modelformulier.afgekeurd).parameters
    assert not hasattr(modelformulier, "beschikbare_jaren")
    assert callable(session_data.beschikbare_jaren)
