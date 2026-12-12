"""De mbo-diplomakolommen DIPMAN<j> en DIPVROUW<j>: kolom j is studiejaar j-1/j (#1591).

DUO telt de diploma's op peildatum 1 oktober van jaar j: kolom 2025 zijn de diploma's van studiejaar 2024/25 (voorlopig).
Live werd "studiejaar 2024/25" kolom DIPMAN2024, de diploma's van een jaar eerder. De betekenis staat in
data/domeinregels.toml (regel mbo-diplomakolom-jaar) en gaat mee in get_duo_data, dataset_details, het Telling-blok en
de prompt; het rendement van Mijn instelling en get_rendement_mbo rekenen met dezelfde betekenis.
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from agent.telling import telling_blok
from core import domeinregels
from data import dashboard
from tests.test_domeinregels import _GELDIG
from tools import duo_meta, periode, store
from tools.store import KeyMeta

_DATASET = "gediplomeerde-mbo-studenten"


def _regel() -> domeinregels.Jaarkolomregel:
    (regel,) = [r for r in domeinregels.laad().jaarkolommen if r.id == "mbo-diplomakolom-jaar"]
    return regel


def test_de_domeinregel_legt_de_betekenis_van_de_diplomakolommen_vast():
    regel = _regel()

    assert regel.datasets == (_DATASET,)
    assert regel.kolommen == ("DIPMAN<j>", "DIPVROUW<j>")
    assert "peildatum 1 oktober" in regel.betekenis and "studiejaar j-1/j" in regel.betekenis
    assert "Kolom 2025 is studiejaar 2024/25 (voorlopige cijfers)" in regel.betekenis
    assert "diplomajaar 2024" in regel.betekenis
    # De bronpassage uit de DUO-beschrijving staat erbij.
    assert "peildatum 1 oktober van het studiejaar" in regel.bron and "voorlopige cijfers" in regel.bron


def test_kolom_j_is_studiejaar_j_min_1():
    betekenis = _regel().betekenis
    assert periode.jaar_in_kolom("DIPMAN2025") == (betekenis, 2025)
    assert periode.jaar_in_kolom("DIPVROUW2021") == (betekenis, 2021)
    assert periode.jaar_in_kolom("JAAR") is None and periode.jaar_in_kolom("DIPMAN") is None


def test_get_duo_data_en_dataset_details_geven_de_betekenis_mee():
    velden = duo_meta.metadata(duo_meta.record(_DATASET), dataset_id=_DATASET)
    assert velden["jaarkolommen"] == [_regel().betekenis]
    assert "jaarkolommen" not in duo_meta.metadata(duo_meta.record("p04hogdipl"), dataset_id="p04hogdipl")


# De modelinstructie uit `betekenis` hoort in de tool-uitvoer, niet in het Telling-blok voor de gebruiker (#1591).
_MODELTAAL = ("<j>", "Vraagt iemand", "neem dan", "noem anders", "j-1/j")


def test_de_jaarnoot_is_een_zin_voor_de_gebruiker_met_het_jaar_van_de_kolom():
    (noot,) = periode.jaarnoten(["INSTELLINGSCODE", "DIPMAN2025", "DIPVROUW2025"])
    assert "Kolom 2025 telt de diploma's op 1 oktober 2025: studiejaar 2024/25 (voorlopige cijfers)" in noot
    assert not [woord for woord in _MODELTAAL if woord in noot]


def test_alleen_het_laatste_jaar_is_voorlopig():
    (noot,) = periode.jaarnoten(["INSTELLINGSCODE", "DIPMAN2024", "DIPVROUW2024"])
    assert "Kolom 2024 telt de diploma's op 1 oktober 2024: studiejaar 2023/24" in noot
    assert "voorlopig" not in noot


def test_meerdere_jaarkolommen_geven_een_zin_per_jaar_zonder_dubbelen():
    noten = periode.jaarnoten(["DIPVROUW2025", "DIPMAN2024", "DIPMAN2025", "DIPVROUW2024"])
    assert len(noten) == 2 and len(set(noten)) == 2
    assert "studiejaar 2023/24" in noten[0] and "studiejaar 2024/25 (voorlopige cijfers)" in noten[1]
    assert periode.jaarnoten(["INSTELLINGSCODE", "JAAR"]) == []


def test_het_telling_blok_toont_de_zin_en_niet_de_modelinstructie():
    store.clear()
    try:
        store.put(
            f"duo:{_DATASET}:0",
            pd.DataFrame({"INSTELLINGSCODE": ["25PA"], "DIPMAN2025": [120], "DIPVROUW2025": [140]}),
            KeyMeta(bron="duo", dataset=_DATASET),
        )
        blok = telling_blok([json.dumps({"data_key": f"duo:{_DATASET}:0"})])
    finally:
        store.clear()
    assert "studiejaar 2024/25 (voorlopige cijfers)" in blok and "1 oktober 2025" in blok
    assert _regel().betekenis not in blok
    assert not [woord for woord in _MODELTAAL if woord in blok]
    assert blok.count("Kolom 2025") == 1


def test_het_rendement_van_mijn_instelling_en_get_rendement_mbo_gebruiken_dezelfde_jaarbetekenis():
    """Cohort 2021 (eerstejaars op 1 oktober 2021, studiejaar 2021/22) deelt door de diploma's van kolom 2024: studiejaar
    2023/24, het derde studiejaar van dat cohort. get_rendement_mbo vraagt dezelfde lader (`load_cohortrendement`)."""
    cohort = 2021
    kolom = f"DIPMAN{cohort + dashboard._RENDEMENT_TERMIJN}"
    gevonden = periode.jaar_in_kolom(kolom)
    assert gevonden is not None
    _, j = gevonden
    studiejaar = j - 1
    assert studiejaar == cohort + dashboard._RENDEMENT_TERMIJN - 1 == 2023  # 2021/22, 2022/23, 2023/24

    rendement, weggelaten = dashboard._rendement([cohort], {cohort: 100}, {2023: 10, 2024: 60, 2025: 70})
    assert (rendement, weggelaten) == ({cohort: 0.6}, {})
    # De tool rekent niet zelf: ze geeft wat de lader van het dashboard geeft.
    bron = Path("tools/rendement_mbo.py").read_text(encoding="utf-8")
    assert "dashboard.load_cohortrendement(" in bron


def test_de_prompt_noemt_de_betekenis_van_de_diplomakolommen():
    prompt = Path("prompts/system.md").read_text(encoding="utf-8")
    assert "DIPMAN2025" in prompt and "studiejaar 2024/25" in prompt


def test_een_kolompatroon_zonder_jaar_laadt_niet(tmp_path):
    pad = tmp_path / "domeinregels.toml"
    pad.write_text(
        _GELDIG
        + '\n[[jaarkolom]]\nid = "j"\nbron = "b"\ngecontroleerd = 2026-12-11\ndatasets = ["d"]\n'
        + 'kolommen = ["DIPMAN"]\nbetekenis = "x"\ngebruikerszin = "Kolom <j>: studiejaar <studiejaar>."\n',
        encoding="utf-8",
    )
    with pytest.raises(domeinregels.DomeinregelFout, match="precies één <j>"):
        domeinregels.laad(pad)


@pytest.mark.parametrize(
    ("zin", "fout"),
    [
        ("Kolom 2025 is studiejaar 2024/25.", "noemt geen <j> of <studiejaar>"),
        ("Kolom <j> is studiejaar <jaar>.", "onbekende plaatshouder '<jaar>'"),
    ],
)
def test_een_gebruikerszin_zonder_jaar_of_met_een_onbekende_plaatshouder_laadt_niet(tmp_path, zin, fout):
    pad = tmp_path / "domeinregels.toml"
    pad.write_text(
        _GELDIG
        + '\n[[jaarkolom]]\nid = "j"\nbron = "b"\ngecontroleerd = 2026-12-11\ndatasets = ["d"]\n'
        + f'kolommen = ["DIPMAN<j>"]\nbetekenis = "x"\ngebruikerszin = "{zin}"\n',
        encoding="utf-8",
    )
    with pytest.raises(domeinregels.DomeinregelFout, match=fout):
        domeinregels.laad(pad)
