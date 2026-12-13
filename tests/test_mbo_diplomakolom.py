"""De mbo-diplomakolommen DIPMAN<j> en DIPVROUW<j>: kolom j is diplomajaar j, peildatum 1 oktober j (#1591, #1593).

DUO telt de diploma's op peildatum 1 oktober van jaar j en zegt niet welk studiejaar dat is. Besluit van de gebruiker
(2026-12-12): de app noemt kolom j overal "diplomajaar j (peildatum 1 oktober j)" en rekent haar niet om naar een
studiejaar, zoals bij ho DIPLOMAJAAR (tools/periode.GEEN_SCHOOLJAAR). De betekenis staat in data/domeinregels.toml
(regel mbo-diplomakolom-jaar) en gaat mee in get_duo_data, dataset_details, het Telling-blok en de prompt. De bronregel
van dit bestand noemt de peildatum van het nieuwste geladen diplomajaar in plaats van de CKAN-versie (#1593).
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from agent.telling import telling_blok
from core import domeinregels
from data import bronblok
from data.dashboards import duo_bronnen
from data.dashboards import rendement as rendement_dashboard
from tests.test_domeinregels import _GELDIG
from tools import bestandsversie, duo_meta, periode, store
from tools.store import KeyMeta

_DATASET = "gediplomeerde-mbo-studenten"
# Woorden van de teruggedraaide studiejaar-afleiding: geen ervan mag nog bij deze kolommen staan.
_STUDIEJAARTAAL = ("studiejaar", "2024/25", "j-1/j", "voorlopig", "neem dan kolom", "neem kolom")


def _regel() -> domeinregels.Jaarkolomregel:
    (regel,) = [r for r in domeinregels.laad().jaarkolommen if r.id == "mbo-diplomakolom-jaar"]
    return regel


def test_de_domeinregel_noemt_diplomajaar_en_peildatum_en_geen_studiejaar():
    regel = _regel()

    assert regel.datasets == (_DATASET,)
    assert regel.kolommen == ("DIPMAN<j>", "DIPVROUW<j>")
    assert "diplomajaar <j> (peildatum 1 oktober <j>)" in regel.betekenis
    assert "diplomajaar <j> (peildatum 1 oktober <j>)" in regel.gebruikerszin
    assert regel.peilmoment == "peildatum 1 oktober <j>"
    # Vraagt iemand om een studiejaar, dan kiest het model niet zelf een kolom.
    assert "kies niet zelf een kolom" in regel.betekenis
    for tekst in (regel.gebruikerszin, regel.peilmoment):
        assert not [w for w in _STUDIEJAARTAAL if w in tekst], tekst
    assert "j-1/j" not in regel.betekenis and "2024/25" not in regel.betekenis and "voorlopig" not in regel.betekenis
    assert "neem dan kolom" not in regel.betekenis
    # De bronpassage uit de DUO-beschrijving staat erbij, zonder de conclusie over een studiejaar.
    assert "peildatum 1 oktober van het studiejaar" in regel.bron
    assert "studiejaar 2024/25" not in regel.bron and "voorlopig" not in regel.bron


def test_de_regel_heeft_geen_velden_voor_studiejaar_of_voorlopig():
    velden = set(domeinregels.Jaarkolomregel.__dataclass_fields__)
    assert "voorlopig" not in velden
    assert not hasattr(domeinregels, "STUDIEJAAR")
    assert not hasattr(periode, "VOORLOPIG")


def test_kolom_j_is_diplomajaar_j():
    betekenis = _regel().betekenis
    assert periode.jaar_in_kolom("DIPMAN2025") == (betekenis, 2025)
    assert periode.jaar_in_kolom("DIPVROUW2021") == (betekenis, 2021)
    assert periode.jaar_in_kolom("JAAR") is None and periode.jaar_in_kolom("DIPMAN") is None


def test_get_duo_data_en_dataset_details_geven_de_betekenis_mee():
    velden = duo_meta.metadata(duo_meta.record(_DATASET), dataset_id=_DATASET)
    (betekenis,) = velden["jaarkolommen"]
    assert betekenis == _regel().betekenis
    assert "diplomajaar <j> (peildatum 1 oktober <j>)" in betekenis
    assert "jaarkolommen" not in duo_meta.metadata(duo_meta.record("p04hogdipl"), dataset_id="p04hogdipl")


# De modelinstructie uit `betekenis` hoort in de tool-uitvoer, niet in het Telling-blok voor de gebruiker (#1591).
_MODELTAAL = ("<j>", "Vraagt iemand", "kies niet", "reken")


def test_de_jaarnoot_is_een_zin_met_diplomajaar_en_peildatum():
    (noot,) = periode.jaarnoten(["INSTELLINGSCODE", "DIPMAN2025", "DIPVROUW2025"])
    assert "diplomajaar 2025" in noot and "peildatum 1 oktober 2025" in noot
    assert not [woord for woord in _STUDIEJAARTAAL if woord in noot]
    assert not [woord for woord in _MODELTAAL if woord in noot]


def test_meerdere_jaarkolommen_geven_een_zin_per_jaar_oplopend_zonder_dubbelen():
    noten = periode.jaarnoten(["DIPVROUW2025", "DIPMAN2024", "DIPMAN2025", "DIPVROUW2024"])
    assert len(noten) == 2 and len(set(noten)) == 2
    assert "diplomajaar 2024 (peildatum 1 oktober 2024)" in noten[0]
    assert "diplomajaar 2025 (peildatum 1 oktober 2025)" in noten[1]
    assert not [woord for noot in noten for woord in _STUDIEJAARTAAL if woord in noot]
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
    assert "diplomajaar 2025 (peildatum 1 oktober 2025)" in blok
    assert "studiejaar" not in blok and "voorlopig" not in blok
    assert _regel().betekenis not in blok
    assert not [woord for woord in _MODELTAAL if woord in blok]
    assert blok.count("diplomajaar 2025") == 1


def test_het_rendement_van_mijn_instelling_en_get_rendement_mbo_gebruiken_hetzelfde_diplomajaar():
    """Cohort 2021 (eerstejaars op 1 oktober 2021) deelt door de diploma's van diplomajaar 2024 (kolom 2024, peildatum
    1 oktober 2024): drie jaar later. get_rendement_mbo vraagt dezelfde lader (`load_cohortrendement`)."""
    cohort = 2021
    kolom = f"DIPMAN{cohort + rendement_dashboard._RENDEMENT_TERMIJN}"
    gevonden = periode.jaar_in_kolom(kolom)
    assert gevonden is not None
    assert gevonden[1] == cohort + rendement_dashboard._RENDEMENT_TERMIJN == 2024

    rendement, weggelaten = rendement_dashboard._rendement([cohort], {cohort: 100}, {2023: 10, 2024: 60, 2025: 70})
    assert (rendement, weggelaten) == ({cohort: 0.6}, {})
    # De tool rekent niet zelf: ze geeft wat de lader van het dashboard geeft.
    bron = Path("tools/rendement_mbo.py").read_text(encoding="utf-8")
    assert "rendement.load_cohortrendement(" in bron
    # Het commentaar bij de rekenregel noemt geen studiejaar-afleiding meer.
    assert "studiejaar j-1/j" not in Path("data/dashboards/rendement.py").read_text(encoding="utf-8")


def test_de_prompt_noemt_diplomajaar_en_peildatum_en_geen_studiejaar_voor_de_diplomakolommen():
    prompt = Path("prompts/system.md").read_text(encoding="utf-8")
    (alinea,) = [regel for regel in prompt.splitlines() if regel.startswith("**DUO pivot-datasets:**")]
    assert "DIPMAN2025" in alinea and "diplomajaar 2025 (peildatum 1 oktober 2025)" in alinea
    assert "2024/25" not in alinea and "voorlopig" not in alinea and "neem je dus kolom" not in alinea
    assert "kies niet zelf een kolom" in alinea


# --- de bronregel noemt de peildatum, niet de CKAN-versie (#1593) ---


@pytest.mark.parametrize(
    ("kolommen", "verwacht"),
    [
        ([f"DIP{g}{j}" for j in range(2021, 2026) for g in ("MAN", "VROUW")], "peildatum 1 oktober 2025"),
        (["INSTELLINGSCODE", "DIPVROUW2023", "DIPMAN2024"], "peildatum 1 oktober 2024"),
        (["INSTELLINGSCODE", "INSTELLINGSNAAM"], None),
    ],
)
def test_het_peilmoment_van_de_diplomakolommen_is_het_nieuwste_diplomajaar(kolommen, verwacht):
    assert periode.kolompeilmoment(_DATASET, periode.kolomjaar(_DATASET, kolommen)) == verwacht


def test_een_ander_bestand_met_zulke_kolommen_houdt_zijn_versie():
    assert periode.kolomjaar("instromende-mbo-studenten", ["DIPMAN2025"]) is None
    bron = {"last_modified": "2026-04-08T12:51:36"}
    assert bestandsversie.peilmoment(bron, "instromende-mbo-studenten", ["DIPMAN2025"]) == "versie van 08-04-2026"


def test_peilmoment_van_het_bestand_volgt_de_kolommen_en_valt_terug_op_de_versie():
    bron = {"last_modified": "2025-02-05T11:58:10", "metadata_modified": "2026-02-02T09:48:33"}
    kolommen = ["INSTELLINGSCODE", *(f"DIP{g}{j}" for j in range(2021, 2026) for g in ("MAN", "VROUW"))]
    assert bestandsversie.peilmoment(bron, _DATASET, kolommen) == "peildatum 1 oktober 2025"
    # Zonder jaarkolom: de bestaande versieregel.
    assert bestandsversie.peilmoment(bron, _DATASET, ["INSTELLINGSCODE"]) == "versie van 02-02-2026"
    assert bestandsversie.peilmoment(bron) == "versie van 02-02-2026"


def test_het_bronblok_van_een_dashboard_noemt_de_peildatum(monkeypatch):
    df = pd.DataFrame({"INSTELLINGSCODE": ["00GT"], "DIPMAN2024": [800], "DIPMAN2025": [812]})
    df.attrs["bron"] = {"last_modified": "2025-02-05T11:58:10", "metadata_modified": "2026-02-02T09:48:33"}
    monkeypatch.setattr(duo_bronnen.duo, "load", lambda *a, **k: df)

    _, _, melding = duo_bronnen._duo_bestand(_DATASET, 0)
    (regel,) = bronblok.blok([melding])
    assert regel["peilmoment"] == "peildatum 1 oktober 2025"
    # De velden per bestand blijven wat CKAN per bestand geeft.
    assert regel["last_modified"] == "2025-02-05T11:58:10"


def test_een_bronblok_zonder_jaarkolom_houdt_de_versie():
    melding = {
        "bron": "DUO",
        "dataset": _DATASET,
        "resource": 0,
        "last_modified": "2026-04-08T12:51:36",
        "opgehaald_op": "2026-12-12T10:00:00+01:00",
    }
    (regel,) = bronblok.blok([melding])
    assert regel["peilmoment"] == "versie van 08-04-2026"


# --- het regelbestand ---


def _met_jaarkolom(tmp_path, regel: str) -> Path:
    pad = tmp_path / "domeinregels.toml"
    pad.write_text(
        _GELDIG + '\n[[jaarkolom]]\nid = "j"\nbron = "b"\ngecontroleerd = 2026-12-11\ndatasets = ["d"]\n' + regel,
        encoding="utf-8",
    )
    return pad


def test_een_kolompatroon_zonder_jaar_laadt_niet(tmp_path):
    pad = _met_jaarkolom(tmp_path, 'kolommen = ["DIPMAN"]\nbetekenis = "x"\ngebruikerszin = "Diplomajaar <j>."\n')
    with pytest.raises(domeinregels.DomeinregelFout, match="precies één <j>"):
        domeinregels.laad(pad)


@pytest.mark.parametrize(
    ("veld", "zin", "fout"),
    [
        ("gebruikerszin", "Diplomajaar 2025.", "'gebruikerszin' noemt geen <j>"),
        ("gebruikerszin", "Kolom <j> is studiejaar <studiejaar>.", "onbekende plaatshouder '<studiejaar>'"),
        ("peilmoment", "peildatum 1 oktober", "'peilmoment' noemt geen <j>"),
        ("peilmoment", "peildatum <datum>", "onbekende plaatshouder '<datum>'"),
    ],
)
def test_een_zin_zonder_jaar_of_met_een_onbekende_plaatshouder_laadt_niet(tmp_path, veld, zin, fout):
    zinnen = {"gebruikerszin": "Diplomajaar <j>.", "peilmoment": "peildatum 1 oktober <j>", veld: zin}
    velden = "".join(f'{k} = "{v}"\n' for k, v in zinnen.items())
    pad = _met_jaarkolom(tmp_path, f'kolommen = ["DIPMAN<j>"]\nbetekenis = "x"\n{velden}')
    with pytest.raises(domeinregels.DomeinregelFout, match=fout):
        domeinregels.laad(pad)


def test_voorlopig_is_geen_veld_meer(tmp_path):
    regel = 'kolommen = ["DIPMAN<j>"]\nbetekenis = "x"\ngebruikerszin = "Diplomajaar <j>."\nvoorlopig = [2025]\n'
    with pytest.raises(domeinregels.DomeinregelFout, match="onbekende sleutel 'voorlopig'"):
        domeinregels.laad(_met_jaarkolom(tmp_path, regel))


def test_zonder_peilmoment_laadt_de_regel_en_houdt_de_bronregel_de_versie(tmp_path):
    regel = 'kolommen = ["DIPMAN<j>"]\nbetekenis = "x"\ngebruikerszin = "Diplomajaar <j>."\n'
    (jaarkolom,) = domeinregels.laad(_met_jaarkolom(tmp_path, regel)).jaarkolommen
    assert jaarkolom.peilmoment == ""
