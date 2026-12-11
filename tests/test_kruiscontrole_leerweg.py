"""De kruiscontrole vergelijkt dezelfde afbakening als het hoofdgetal (#1590).

"Bol en bbl samen" laat get_maat CBS Totaal mbo (excl. extranei) (A041867) laden. De kruiscontrole zette daar de DUO-som
mét examendeelnemers (EX) tegenover: het verschil was alleen de extranei. Nu telt DUO dan zonder EX; de gewone vraag
(A025290, incl. extranei) houdt dezelfde regel. De bronnen zijn de fixtures van tests/test_kruiscontrole.py: CBS 475.460
(incl.) en 465.820 (excl.), DUO 2024 BBL 137.000 + BOLDT 30.000 + BOLVT 300.000 + EX 9.079.
"""

import asyncio
import json
from pathlib import Path

import pytest

from agent import controlestappen
from agent.onder_antwoord import KOP_KRUISCONTROLE
from tests.test_kruiscontrole import _GELDIG, bronnen  # noqa: F401 (fixture)
from tools import bronparen, cbs_standaard, maten
from tools.maten import MBO_STUDENTEN_LANDELIJK, get_maat
from tools.schemas import TOOL_GET_MAAT

_GEWOON = "Hoeveel mbo-studenten waren er in 2024/25?"
_BOL_EN_BBL = "Hoeveel mbo-studenten stonden volgens CBS in 2024/25 landelijk ingeschreven, bol en bbl samen?"


def _regel(vraag: str) -> tuple[str, dict]:
    with cbs_standaard.gesprek([vraag]):
        hoofd = (TOOL_GET_MAAT, get_maat(MBO_STUDENTEN_LANDELIJK, schooljaren=["2024/25"]))

    async def emit(ev):
        pass

    async def draai():
        with cbs_standaard.gesprek([vraag]):
            return await controlestappen.voer_uit([hoofd], emit)

    controles = asyncio.run(draai())
    (regel,) = controles.regels()
    (_, stap) = controles.stappen[0]
    return regel, json.loads(stap)


def test_de_variant_telt_dezelfde_leerwegen_als_de_maat_zonder_extranei():
    (paar,) = [p for p in bronparen.laad() if p.id == "mbo-studenten-landelijk"]
    duo, cbs = maten.MATEN[maten.MBO_STUDENTEN], maten.MATEN[MBO_STUDENTEN_LANDELIJK]
    assert isinstance(duo, maten.DuoBreedRecept) and isinstance(cbs, maten.CbsRecept)

    (variant,) = paar.varianten
    assert variant.codes == {"Leerweg": cbs.vormen[maten.ZONDER_EXTRANEI]} == {"Leerweg": "A041867"}
    assert variant.kolommen == duo.leerwegen[maten.ZONDER_EXTRANEI] and "EX" not in variant.kolommen
    assert "zonder examendeelnemers" in variant.afbakening and "EX" in paar.duo.kolommen


def test_bol_en_bbl_vergelijkt_duo_zonder_ex_met_cbs_zonder_extranei(bronnen):  # noqa: F811
    regel, stap = _regel(_BOL_EN_BBL)

    assert regel.startswith(KOP_KRUISCONTROLE)
    assert "telt in 2024/25 467.000" in regel and "zonder examendeelnemers" in regel
    assert "1.180 meer dan CBS 85354NED (465.820), +0,3%" in regel
    assert "binnen de drempel" in regel
    assert stap["recept"]["som"] == ["BBL", "BOLDT", "BOLVT"] and stap["variant"] == "A041867"
    assert stap["rijen"][0]["AANTAL"] == 467000


def test_de_gewone_vraag_houdt_de_regel_met_extranei(bronnen):  # noqa: F811
    regel, stap = _regel(_GEWOON)

    assert "DUO 'Mbo-studenten per instelling' telt in 2024/25 476.079" in regel
    assert "bol, bbl en examendeelnemers" in regel
    assert "619 meer dan CBS 85354NED (475.460), +0,1%" in regel
    assert stap["recept"]["som"] == ["BBL", "BOLDT", "BOLVT", "EX"] and "variant" not in stap


def test_paar_voor_volgt_de_geladen_leerweg():
    resultaat = {"maat": MBO_STUDENTEN_LANDELIJK, "vorm": "alle"}
    met = {**resultaat, "recept": {"selectie": {"dimensies": {"Leerweg": "A025290", "Geslacht": "T001038"}}}}
    zonder = {**resultaat, "recept": {"selectie": {"dimensies": {"Leerweg": "A041867", "Geslacht": "T001038"}}}}
    andere = {**resultaat, "recept": {"selectie": {"dimensies": {"Leerweg": "A041868"}}}}

    gewoon = bronparen.paar_voor(met)
    assert gewoon is not None and gewoon.variant is None and gewoon.cbs.codes["Leerweg"] == "A025290"
    assert bronparen.paar_voor(resultaat) == gewoon
    variant = bronparen.paar_voor(zonder)
    assert variant is not None and variant.cbs.codes["Leerweg"] == "A041867"
    assert variant.duo.kolommen == ("BBL", "BOLDT", "BOLVT")
    # Een leerweg zonder variant (alleen bol) krijgt geen kruiscontrole: dat zou twee afbakeningen vergelijken.
    assert bronparen.paar_voor(andere) is None


@pytest.mark.parametrize(
    ("variant", "melding"),
    [
        ('[[paar.variant]]\ncodes = { Leerweg = "A025290" }\nkolommen = ["BBL"]\nafbakening = "x"\n', "dezelfde codes"),
        ('[[paar.variant]]\ncodes = { Onbekend = "X" }\nkolommen = ["BBL"]\nafbakening = "x"\n', "buiten [paar.cbs]"),
        ('[[paar.variant]]\ncodes = { Leerweg = "A041867" }\nafbakening = "x"\n', "'kolommen'"),
    ],
    ids=["zelfde-codes", "onbekende-dimensie", "zonder-kolommen"],
)
def test_een_ongeldige_variant_laadt_niet(tmp_path: Path, variant, melding):
    pad = tmp_path / "bronparen.toml"
    pad.write_text(_GELDIG + variant, encoding="utf-8")
    with pytest.raises(bronparen.BronpaarFout, match=melding.replace("[", r"\[").replace("]", r"\]")):
        bronparen.laad(pad)
