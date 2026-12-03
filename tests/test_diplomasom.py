"""Een som over diplomasoorten heet in de grafiektitel een som (#1300, audit A04 T03).

De grafiek met wo-gediplomeerden telde bachelor, wo-master en vervolgopleidingen op (CBS 85424NED); de titel zei niet
dat het een som van diploma's is, en dat het unieke personen zijn, is niet vastgesteld.
"""

import json

import pandas as pd
import pytest

from tools import cbs, store
from tools.diplomasom import soorten_in_som, titel_met_som
from tools.plot import create_plot
from tools.query import query_data

_SOORTEN = {"A1": "Bachelor", "A2": "Wo-master", "A3": "Vervolgopleidingen"}
_JAREN = ["2020JJ00", "2021JJ00", "2022JJ00", "2023JJ00", "2024JJ00"]


@pytest.fixture
def cbs_key() -> str:
    rijen = [
        {"Diplomasoort": code, "Diplomasoort_label": label, "Perioden": jaar, "Gediplomeerden": 1000 + i}
        for code, label in _SOORTEN.items()
        for i, jaar in enumerate(_JAREN)
    ]
    key = "cbs:85424NED:test"
    cbs.register_dimensions("85424NED", ["Diplomasoort", "Perioden"])
    store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron="cbs", dataset="85424NED", periodekolom="Perioden"))
    return key


def _meta(key: str) -> store.KeyMeta:
    known = store.meta(key)
    assert known is not None
    return known


def _berekend(bron: str, soorten: list[str]) -> str:
    """Wat een eigen berekening (run_analysis) maakt: per jaar de som van `soorten`, afgeleid met `gelezen`."""
    df = store.get(bron)
    som = df[df["Diplomasoort"].isin(soorten)].groupby("Perioden", as_index=False)["Gediplomeerden"].sum()
    key = f"{bron}:analyse:{'-'.join(soorten)}"
    store.derive(bron, key, som, gelezen=(bron,))
    return key


def _titel(key: str, titel: str = "Wo-gediplomeerden") -> str:
    _, fig = create_plot(data_key=key, x="Perioden", y="Gediplomeerden", title=titel, chart_type="line")
    assert fig is not None
    return fig.layout.title.text


def test_een_berekende_som_van_drie_diplomasoorten_zegt_som_van_in_de_titel(cbs_key):
    """Het geval uit de audit: CBS 85424NED, bachelor + wo-master + vervolg per jaar, via een eigen berekening."""
    titel = _titel(_berekend(cbs_key, ["A1", "A2", "A3"]))
    assert titel.startswith("Wo-gediplomeerden (som van bachelor, wo-master en vervolgopleidingen)")


def test_een_som_van_twee_soorten_noemt_die_twee(cbs_key):
    assert "(som van bachelor en wo-master)" in _titel(_berekend(cbs_key, ["A1", "A2"]))


def test_een_soort_of_per_soort_is_geen_som(cbs_key):
    assert "som van" not in _titel(_berekend(cbs_key, ["A1"]), "Bachelors")
    assert "som van" not in _titel(cbs_key, "Per diplomasoort")  # de soortkolom staat nog in de figuurdata


def test_een_titel_die_al_som_van_zegt_blijft(cbs_key):
    titel = "Som van bachelor-, master- en vervolgdiploma's"
    assert _titel(_berekend(cbs_key, ["A1", "A2", "A3"]), titel).startswith(titel)
    assert "(som van" not in _titel(_berekend(cbs_key, ["A1", "A2", "A3"]), titel)


@pytest.fixture
def duo_key() -> str:
    df = pd.DataFrame(
        {
            "DIPLOMAJAAR": [2023, 2023, 2024, 2024],
            "SOORT_DIPLOMA": ["bachelor", "master", "bachelor", "master"],
            "AANTAL": [10, 5, 12, 6],
        }
    )
    key = "duo:p04hogdipl:0"
    store.put(key, df, store.KeyMeta(bron="duo", dataset="p04hogdipl", periodekolom="DIPLOMAJAAR"))
    return key


def test_query_data_legt_een_som_over_soorten_vast_met_een_noot(duo_key):
    uit = json.loads(query_data(duo_key, group_by=["DIPLOMAJAAR"], aggregate={"AANTAL": "sum"}))

    assert _meta(uit["data_key"]).som_over == ("bachelor", "master")
    assert any("som" in noot and "unieke personen" in noot for noot in uit["databewerking"])
    _, fig = create_plot(data_key=uit["data_key"], x="DIPLOMAJAAR", y="AANTAL", title="Diploma's", chart_type="bar")
    assert fig is not None
    assert fig.layout.title.text.startswith("Diploma's (som van bachelor en master)")


def test_query_data_per_soort_is_geen_som_over_soorten(duo_key):
    uit = json.loads(query_data(duo_key, group_by=["DIPLOMAJAAR", "SOORT_DIPLOMA"], aggregate={"AANTAL": "sum"}))
    assert _meta(uit["data_key"]).som_over == ()


def test_duo_soort_diploma_zonder_labelkolom():
    df = pd.DataFrame(
        {
            "DIPLOMAJAAR": [2023, 2023, 2024, 2024],
            "SOORT_DIPLOMA": ["bachelor", "master", "bachelor", "master"],
            "AANTAL": [10, 5, 12, 6],
        }
    )
    assert soorten_in_som(df, ["DIPLOMAJAAR"], {"AANTAL": "sum"}) == ("bachelor", "master")
    assert soorten_in_som(df, ["DIPLOMAJAAR"], {"AANTAL": "mean"}) == ()  # een gemiddelde is geen som


@pytest.mark.parametrize(
    ("titel", "verwacht"),
    [
        ("Diploma's per jaar", "Diploma's per jaar (som van bachelor en master)"),
        ("Som van bachelor en master per jaar", "Som van bachelor en master per jaar"),
        ("", "Som van bachelor en master"),
    ],
)
def test_titel_met_som(titel, verwacht):
    assert titel_met_som(titel, ("Bachelor", "Master")) == verwacht
    assert titel_met_som(titel, ()) == titel


def test_een_fout_in_de_toets_laat_de_titel_en_logt_geen_fouttekst_of_traceback(monkeypatch, caplog):
    """De toets mag een grafiek nooit breken; op INFO+ alleen het type en een kenmerk van de fout (Agents.md)."""
    from tools import plot

    def stuk(*a):
        raise ValueError("geheime kolomnaam")

    monkeypatch.setattr(plot, "soorten_in_grafiek", stuk)
    with caplog.at_level("DEBUG"):
        assert plot._diplomasom("cbs:x", "Perioden", "Gediplomeerden") == ()
    hoog = [r for r in caplog.records if r.levelno >= 20]
    assert hoog and all(r.exc_info is None and "geheime kolomnaam" not in r.getMessage() for r in hoog)
    assert any("ValueError" in r.getMessage() for r in hoog)


# ── Alleen de soortkolom bij naam: een telling van personen is geen som van diploma's (#1345) ───────────────────────
# DUO p01hoinges en p02ho1ejrs hebben een kolom TYPE_HOGER_ONDERWIJS met bachelor, master en associate degree: dat is
# het type opleiding van een ingeschrevene, geen diplomasoort. De som over die kolom telt personen (teldefinitie).

_TYPE_HO = pd.DataFrame(
    {
        "STUDIEJAAR": [2023, 2023, 2023, 2024, 2024, 2024],
        "TYPE_HOGER_ONDERWIJS": ["bachelor", "master", "associate degree"] * 2,
        "AANTAL_INGESCHREVENEN": [100, 20, 5, 110, 22, 6],
    }
)


def test_een_som_over_het_type_hoger_onderwijs_is_geen_som_van_diplomas():
    assert soorten_in_som(_TYPE_HO, ["STUDIEJAAR"], {"AANTAL_INGESCHREVENEN": "sum"}) == ()


def test_dezelfde_waarden_onder_soort_diploma_zijn_wel_een_som_van_diplomas(cbs_key):
    df = _TYPE_HO.rename(columns={"TYPE_HOGER_ONDERWIJS": "SOORT_DIPLOMA"})
    assert soorten_in_som(df, ["STUDIEJAAR"], {"AANTAL_INGESCHREVENEN": "sum"}) == (
        "bachelor", "master", "associate degree"
    )  # fmt: skip
    cbs = store.get(cbs_key)
    assert soorten_in_som(cbs, ["Perioden"], {"Gediplomeerden": "sum"}) == tuple(_SOORTEN.values())


@pytest.fixture
def ingeschrevenen_key() -> str:
    """De rijen van Hogeschool Utrecht (25DW) uit de bevroren DUO-fixture p01hoinges bestand 0 (#766)."""
    from scripts.duo_testfixtures import MAP, bestandsnaam

    naam = bestandsnaam("p01hoinges", 0)
    tekst = json.loads((MAP / "tekstkolommen.json").read_text())[naam]
    df = pd.read_csv(MAP / naam, dtype=dict.fromkeys(tekst, str))
    df = df[df["INSTELLINGSCODE_ACTUEEL"] == "25DW"].reset_index(drop=True)
    assert df["TYPE_HOGER_ONDERWIJS"].nunique() > 1, "de fixture heeft meer dan één type hoger onderwijs"
    key = "duo:p01hoinges:0"
    store.put(key, df, store.KeyMeta(bron="duo", dataset="p01hoinges", periodekolom="STUDIEJAAR"))
    return key


def test_query_data_over_ingeschrevenen_geeft_geen_diplomanoot_en_geen_som_van(ingeschrevenen_key):
    uit = json.loads(
        query_data(ingeschrevenen_key, group_by=["STUDIEJAAR"], aggregate={"AANTAL_INGESCHREVENEN": "sum"})
    )

    assert _meta(uit["data_key"]).som_over == ()
    assert not any("diploma's" in noot for noot in uit.get("databewerking", []))
    _, fig = create_plot(
        data_key=uit["data_key"], x="STUDIEJAAR", y="AANTAL_INGESCHREVENEN", title="Ingeschrevenen", chart_type="line"
    )
    assert fig is not None
    assert "som van" not in fig.layout.title.text.lower()
