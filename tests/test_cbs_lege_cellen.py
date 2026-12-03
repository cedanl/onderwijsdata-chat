"""Een lege CBS-cel ('.', in OData null) is een onderdrukte cel, net als DUO -1 (#862).

Bevroren payload: 85701NED, entreeopleiding 2023/'24, vier gemeenten; GM0738 en GM0366 zijn leeg.
Een selectie met zo'n cel krijgt de ondergrens in de tool-output, het Telling-blok en de CSV-kop;
een volledig gevulde selectie niet.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from agent.telling import telling_blok
from core import sentinels
from core.sentinels import CBS_BETEKENIS, lege_cellen, lege_cellen_onderdrukt
from tools import cbs, duo, store
from tools.cbs import get_cbs_data
from tools.exportnoten import herkomstregels
from tools.query import query_data

pytestmark = pytest.mark.usefixtures("zonder_scopegrens")

_PAYLOAD = json.loads((Path(__file__).parent / "fixtures" / "cbs" / "85701NED_entree_2023.json").read_text())
_KOLOM = "LeerlingenStudenten_1"


def _geen_dimensierijen(*_args, **_kwargs):
    raise RuntimeError("geen netwerk in deze test")


@pytest.fixture
def key() -> str:
    with (
        patch("tools.cbs.data", return_value=_PAYLOAD["rows"]),
        patch("tools.cbs.definitions", return_value=_PAYLOAD["definitions"]),
        patch("tools.cbs.get", side_effect=_geen_dimensierijen),
    ):
        return json.loads(get_cbs_data("85701NED"))["data_key"]


def _selectie(key: str, gemeenten: list[str]) -> dict:
    return json.loads(query_data(key, filters={"Regiokenmerken": gemeenten}))


def test_de_geladen_tabel_legt_haar_lege_cellen_vast(key):
    assert duo.count_cells(duo.sentinel_cells(key)) == {_KOLOM: 6}


def test_een_selectie_met_lege_cellen_meldt_ze_per_jaar(key):
    result = _selectie(key, ["GM1680", "GM0738"])

    noten = " ".join(result["databewerking"])
    assert "Onderdrukte cellen ('.')" in noten and "2023/24: 3" in noten
    assert "-1" not in noten


def test_een_deels_lege_selectie_is_een_ondergrens_in_telling_en_csv(key):
    afgeleid = _selectie(key, ["GM1680", "GM0738"])["data_key"]

    blok = telling_blok([json.dumps({"data_key": afgeleid})])
    assert "Ondergrens" in blok and "85701NED" in blok and "lege cellen ('.')" in blok and CBS_BETEKENIS in blok
    assert "cellen met -1" not in blok
    csv = " ".join(herkomstregels(afgeleid))
    assert f"3 lege CBS-cellen ('.') in '{_KOLOM}'" in csv and "ondergrens" in csv


def test_een_volledig_gevulde_selectie_is_geen_ondergrens(key):
    result = _selectie(key, ["GM1680", "GM0358"])

    assert "databewerking" not in result
    assert "Ondergrens" not in telling_blok([json.dumps({"data_key": result["data_key"]})])
    assert not any("ondergrens" in regel for regel in herkomstregels(result["data_key"]))


def test_een_groepstotaal_over_cbs_krijgt_de_cbs_woorden():
    # Rechtstreeks in de store: de dimensiecontrole laat bij een echte CBS-tabel geen som over een open
    # dimensie toe, dus hier heeft één groep twee rijen zonder tweede dimensie.
    store.put(
        "cbs:TEST",
        pd.DataFrame({"Groep": ["a", "a", "b"], "Aantal": [10.0, None, 30.0]}),
        store.KeyMeta(bron="cbs", dataset="TEST"),
    )
    cbs.register_dimensions("TEST", ["Groep"])
    result = json.loads(query_data("cbs:TEST", group_by=["Groep"], aggregate={"Aantal": "sum"}))

    rijen = {r["Groep"]: r for r in result["rijen"]}
    assert rijen["a"]["Aantal"] == 10 and rijen["a"]["Aantal (onderdrukte cellen)"] == 1
    assert "Aantal (onderdrukte cellen)" not in rijen["b"]
    noten = " ".join(result["databewerking"])
    assert "1 lege CBS-cellen ('.') in 'Aantal' uitgesloten" in noten and "ondergrens" in noten
    assert "onderdrukte cellen ('.')" in noten


def test_lege_cellen_slaat_tekst_en_kolommen_met_een_teken_over():
    df = pd.DataFrame({"Code": ["a", None], "Mutatie_1": [None, 3.0], "Aantal_2": [1.0, None]})

    assert duo.count_cells(lege_cellen(df)) == {"Aantal_2": 1}


def test_een_afgeleide_cbs_key_erft_geen_lege_groepstotalen_als_broncellen():
    store.put("cbs:TEST", pd.DataFrame({"Aantal": [1.0]}), store.KeyMeta(bron="cbs", dataset="TEST"))
    store.derive("cbs:TEST", "cbs:TEST:som", pd.DataFrame({"Aantal": [None]}))

    assert duo.sentinel_cells("cbs:TEST:som") is None


# Een combinatie die niet bestaat (#1213): 85424NED heeft geen hbo-associate degree binnen het wo, dus die cel is in elk
# jaar leeg. Dat is geen onderdrukt cijfer; een som erover is volledig en geen ondergrens.
_PERIODEN = ["2022SJ00", "2023SJ00"]


def _laad(
    dataset: str,
    aantallen: Mapping[tuple[str, str], Sequence[float | None]],
    dims_eerst: bool | None = True,
    perioden: Sequence[str] = tuple(_PERIODEN),
    periodekolom: str | None = "Perioden",
) -> str:
    """Een geladen CBS-tabel met de dimensies Onderwijssoort x Opleidingsfase over `perioden` (standaard twee jaren);
    per combinatie de aantallen per jaar. `dims_eerst` None: de dimensies worden nooit bekend; `periodekolom` None: de
    meta noemt geen periodekolom."""
    rijen = [
        {"Onderwijssoort": soort, "Opleidingsfase": fase, "Perioden": jaar, "Aantal": aantal}
        for (soort, fase), per_jaar in aantallen.items()
        for jaar, aantal in zip(perioden, per_jaar, strict=True)
    ]
    key = f"cbs:{dataset}"
    dims = ["Onderwijssoort", "Opleidingsfase", "Perioden"]
    if dims_eerst:
        cbs.register_dimensions(dataset, dims)
    store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron="cbs", dataset=dataset, periodekolom=periodekolom))
    if dims_eerst is False:
        cbs.register_dimensions(dataset, dims)
    return key


_WO_AD_BESTAAT_NIET = {
    ("WO", "AD"): [None, None],
    ("WO", "BA"): [100.0, 110.0],
    ("HBO", "AD"): [20.0, 25.0],
    ("HBO", "BA"): [200.0, 210.0],
}


def _ondergrens_overal(key: str, result: dict) -> tuple[bool, bool, bool]:
    """(Telling-blok, databewerking, CSV-kop): meldt elk de lege cellen als onderdrukt? De databewerking van een
    selectie telt ze per jaar, die van een som noemt de ondergrens."""
    blok = telling_blok([json.dumps({"data_key": key})])
    noten = " ".join(result.get("databewerking", [])).lower()
    return (
        "Ondergrens" in blok,
        "onderdrukte cellen ('.')" in noten or "ondergrens" in noten,
        any("ondergrens" in r for r in herkomstregels(key)),
    )


# De grenzen van de regel (#1233), elk in een eigen test: (a) een combinatie die in elk geladen jaar leeg is, is geen
# ondergrens; (b) een cel die maar in sommige jaren leeg is, blijft er een; (c) bij één geladen jaar blijft de
# ondergrens staan; (d) zonder dimensies of zonder periodekolom ook; (e) een kleine groep die CBS in elk geladen jaar
# onderdrukt, telt als een combinatie die niet bestaat: de gekozen afweging. core/sentinels.py verandert er niet door.


@pytest.mark.parametrize("dims_eerst", [True, False])
def test_een_combinatie_die_in_elk_jaar_leeg_is_is_geen_ondergrens(dims_eerst):
    """(a)"""
    key = _laad("TNVT", _WO_AD_BESTAAT_NIET, dims_eerst)

    assert duo.count_cells(duo.sentinel_cells(key)) == {}
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    assert _ondergrens_overal(result["data_key"], result) == (False, False, False)
    # Geen noot: de lege cel is een combinatie zonder waarde, geen onderdrukt cijfer (#1213).
    assert "databewerking" not in result
    assert "onderdrukt" not in json.dumps(result, ensure_ascii=False).lower()


def test_een_som_over_een_combinatie_die_niet_bestaat_is_volledig():
    key = _laad("TNVT", _WO_AD_BESTAAT_NIET)

    result = json.loads(
        query_data(
            key,
            filters={"Onderwijssoort": ["WO"]},
            group_by=["Opleidingsfase", "Perioden"],
            aggregate={"Aantal": "sum"},
        )
    )
    assert _ondergrens_overal(result["data_key"], result) == (False, False, False)
    assert not any("onderdrukte cellen" in kolom for rij in result["rijen"] for kolom in rij)


def test_een_cel_die_alleen_in_sommige_jaren_leeg_is_blijft_een_ondergrens():
    """(b)"""
    key = _laad("TDEELS", {**_WO_AD_BESTAAT_NIET, ("HBO", "AD"): [20.0, None]})

    result = json.loads(query_data(key, filters={"Onderwijssoort": ["HBO"]}))
    assert _ondergrens_overal(result["data_key"], result) == (True, True, True)
    assert CBS_BETEKENIS in telling_blok([json.dumps({"data_key": result["data_key"]})])


def test_beide_soorten_lege_cellen_tellen_alleen_de_onderdrukte():
    key = _laad("TBEIDE", {**_WO_AD_BESTAAT_NIET, ("WO", "BA"): [100.0, None]})

    assert duo.count_cells(duo.sentinel_cells(key)) == {"Aantal": 1}
    selectie = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    assert _ondergrens_overal(selectie["data_key"], selectie) == (True, True, True)
    noten = " ".join(selectie["databewerking"])
    assert "per jaar (Perioden): 2023/24: 1." in noten and "2022/23" not in noten
    assert "1 lege CBS-cellen ('.') in 'Aantal'" in " ".join(herkomstregels(selectie["data_key"]))

    som = json.loads(
        query_data(
            key,
            filters={"Onderwijssoort": ["WO"]},
            group_by=["Opleidingsfase", "Perioden"],
            aggregate={"Aantal": "sum"},
        )
    )
    assert "1 lege CBS-cellen ('.') in 'Aantal' uitgesloten" in " ".join(som["databewerking"])
    rijen = {(r["Opleidingsfase"], r["Perioden"]): r for r in som["rijen"]}
    assert rijen[("BA", "2023SJ00")]["Aantal (onderdrukte cellen)"] == 1
    assert "Aantal (onderdrukte cellen)" not in rijen[("AD", "2023SJ00")]


def test_get_cbs_data_kent_de_dimensies_al_bij_het_wegen_van_de_lege_cellen():
    # Geconstrueerd: de payload van 85701NED met een tweede jaar erbij, waarin GM0738 wel cijfers heeft en GM0366 weer
    # leeg is. GM0738 is dan deels leeg (onderdrukt), GM0366 in elk jaar (een combinatie zonder cijfer).
    vorig_jaar = [
        {**r, "ID": r["ID"] + 1, "Perioden": "2022SJ00", **({_KOLOM: 5} if r["Regiokenmerken"] == "GM0738" else {})}
        for r in _PAYLOAD["rows"]
    ]
    with (
        patch("tools.cbs.data", return_value=[*vorig_jaar, *_PAYLOAD["rows"]]),
        patch("tools.cbs.definitions", return_value=_PAYLOAD["definitions"]),
        patch("tools.cbs.get", side_effect=_geen_dimensierijen),
    ):
        key = json.loads(get_cbs_data("85701NED"))["data_key"]

    assert duo.count_cells(duo.sentinel_cells(key)) == {_KOLOM: 3}
    assert "Ondergrens" not in telling_blok([json.dumps({"data_key": _selectie(key, ["GM0366"])["data_key"]})])
    assert "Ondergrens" in telling_blok([json.dumps({"data_key": _selectie(key, ["GM0738"])["data_key"]})])


def test_een_lege_combinatie_in_maar_een_geladen_jaar_blijft_onderdrukt():
    """(c) Eén jaar zegt niet of de combinatie bestaat: dan de voorzichtige ondergrens, zoals bij GM0738 hierboven."""
    df = pd.DataFrame({"Soort": ["WO", "HBO"], "Perioden": ["2023SJ00", "2023SJ00"], "Aantal": [None, 5.0]})

    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Soort", "Perioden"], "Perioden")) == {"Aantal": 1}


def test_een_selectie_uit_een_tabel_met_een_jaar_blijft_een_ondergrens():
    """(c) Hetzelfde door de hele keten: WO-AD is in het enige geladen jaar leeg, dus onderdrukt."""
    key = _laad("TEENJAAR", {k: v[-1:] for k, v in _WO_AD_BESTAAT_NIET.items()}, perioden=_PERIODEN[-1:])

    assert duo.count_cells(duo.sentinel_cells(key)) == {"Aantal": 1}
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    assert _ondergrens_overal(result["data_key"], result) == (True, True, True)


def test_zonder_dimensies_is_elke_lege_cel_onderdrukt():
    """(d) Zonder bekende dimensies is er geen combinatie om te wegen: elke lege cel blijft een ondergrens."""
    df = pd.DataFrame({"Soort": ["WO", "WO"], "Perioden": ["2022SJ00", "2023SJ00"], "Aantal": [None, None]})
    df = df.astype({"Aantal": float})

    assert duo.count_cells(lege_cellen_onderdrukt(df, [], "Perioden")) == {"Aantal": 2}
    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Perioden"], "Perioden")) == {"Aantal": 2}  # alleen de periode
    # Met dimensies en periodekolom is dezelfde cel een combinatie die niet bestaat, zoals bij (a).
    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Soort", "Perioden"], "Perioden")) == {}

    key = _laad("TZONDERDIMS", _WO_AD_BESTAAT_NIET, dims_eerst=None)
    assert duo.count_cells(duo.sentinel_cells(key)) == {"Aantal": 2}
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    assert _ondergrens_overal(result["data_key"], result) == (True, True, True)


def test_zonder_periodekolom_is_elke_lege_cel_onderdrukt():
    """(d) Zonder periodekolom is niet te zien of een cel in elk jaar leeg is: elke lege cel blijft een ondergrens."""
    df = pd.DataFrame({"Soort": ["WO", "WO"], "Perioden": ["2022SJ00", "2023SJ00"], "Aantal": [None, None]})
    df = df.astype({"Aantal": float})

    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Soort"], None)) == {"Aantal": 2}
    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Soort", "Perioden"], "Jaar")) == {"Aantal": 2}  # niet in df

    key = _laad("TZONDERPERIODE", _WO_AD_BESTAAT_NIET, periodekolom=None)
    assert duo.count_cells(duo.sentinel_cells(key)) == {"Aantal": 2}
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    # Telling-blok en CSV-kop; de databewerking telt de lege cellen per jaar en heeft daar de periodekolom voor nodig.
    blok, _, csv = _ondergrens_overal(result["data_key"], result)
    assert (blok, csv) == (True, True)


def test_een_kleine_groep_die_in_elk_geladen_jaar_onbekend_is_telt_als_niet_bestaand():
    """(e) De gekozen afweging (#1233, #1213): de code ziet niet of een combinatie niet bestaat of dat CBS haar in elk
    geladen jaar onderdrukt (een kleine groep, bijv. een handvol hbo-masterstudenten). Ze telt dan als niet bestaand:
    geen ondergrens, ook al kan het echte totaal iets hoger liggen. Zo noemt een som over een combinatie die echt niet
    bestaat zich niet onvolledig; het besluit van 25-11 houdt deze regel zo."""
    key = _laad("TKLEIN", {**_WO_AD_BESTAAT_NIET, ("HBO", "MA"): [None, None]})

    assert duo.count_cells(duo.sentinel_cells(key)) == {}
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["HBO"]}))
    assert _ondergrens_overal(result["data_key"], result) == (False, False, False)
    assert "databewerking" not in result


# Een cohortcel na de laatste publicatie (#1367). 83286NED (hbo-cohorten) heeft geen TimeDimension: Startjaar is een
# gewone dimensie naast Peilmoment, dus de tabel heeft geen periodekolom. Startjaar 2020 en 2022 zijn na 5 jaar leeg
# omdat startjaar plus peilmoment na de laatste publicatie valt: nog niet gepubliceerd, geen onderdrukt cijfer.
_COHORT = json.loads((Path(__file__).parent / "fixtures" / "cbs" / "83286NED_cohort_5jaar.json").read_text())
_NA_1_JAAR, _NA_5_JAAR = "A041744", "A041748"


def _cohortrijen(dataset_id: str, dimensie: str) -> list[dict]:
    if dimensie in _COHORT["dimensies"]:
        return _COHORT["dimensies"][dimensie]
    raise RuntimeError("geen netwerk in deze test")


@pytest.fixture(params=["zonder labels", "met labels"])
def cohort(request) -> str:
    """De geladen cohorttabel; met of zonder dimensielabels (Startjaar_label, Peilmoment_label)."""
    met_labels = request.param == "met labels"
    with (
        patch("tools.cbs.data", return_value=_COHORT["rows"]),
        patch("tools.cbs.definitions", return_value=_COHORT["definitions"]),
        patch("tools.cbs.get", side_effect=_cohortrijen if met_labels else _geen_dimensierijen),
    ):
        return json.loads(get_cbs_data("83286NED"))["data_key"]


def _peilmoment(key: str, code: str) -> dict:
    return json.loads(query_data(key, filters={"Peilmoment": [code]}))


def test_een_cohortcel_na_de_laatste_publicatie_heet_nog_niet_gepubliceerd(cohort):
    result = _peilmoment(cohort, _NA_5_JAAR)

    uit = json.dumps(result, ensure_ascii=False)
    assert "onderdrukte cellen" not in uit and "onderdrukt" not in uit.lower()
    noten = " ".join(result["databewerking"])
    assert "Startjaar 2020, 2022: nog niet gepubliceerd" in noten
    assert "2018" not in noten


def test_een_niet_gepubliceerde_cohortcel_is_geen_ondergrens(cohort):
    df = store.get(cohort)
    leeg = df.index[df["Startjaar"].isin(["2020SJ00", "2022SJ00"]) & df["Peilmoment"].eq(_NA_5_JAAR)]
    cellen = duo.sentinel_cells(cohort)

    assert cellen is None or not set(leeg) & set(cellen.index)
    afgeleid = _peilmoment(cohort, _NA_5_JAAR)["data_key"]
    assert "ondergrens" not in telling_blok([json.dumps({"data_key": afgeleid})]).lower()
    assert not any("ondergrens" in regel for regel in herkomstregels(afgeleid))


def test_een_gevuld_startjaar_krijgt_geen_noot(cohort):
    result = json.loads(query_data(cohort, filters={"Peilmoment": [_NA_5_JAAR], "Startjaar": ["2018SJ00"]}))

    assert "nog niet gepubliceerd" not in json.dumps(result, ensure_ascii=False)
    assert "databewerking" not in result
    assert "nog niet gepubliceerd" not in json.dumps(_peilmoment(cohort, _NA_1_JAAR), ensure_ascii=False)


def test_de_noot_reist_mee_naar_een_selectie_uit_de_selectie(cohort):
    afgeleid = _peilmoment(cohort, _NA_5_JAAR)["data_key"]

    result = json.loads(query_data(afgeleid, filters={"Startjaar": ["2022SJ00"]}))
    assert "Startjaar 2022: nog niet gepubliceerd" in " ".join(result["databewerking"])


def test_een_som_per_startjaar_noemt_de_lege_cohorten_nog_niet_gepubliceerd(cohort):
    result = json.loads(
        query_data(
            cohort,
            filters={"Peilmoment": [_NA_5_JAAR]},
            group_by=["Startjaar"],
            aggregate={"TotaalGediplomeerden_2": "sum"},
        )
    )

    rijen = {r["Startjaar"]: r["TotaalGediplomeerden_2"] for r in result["rijen"]}
    assert rijen == {"2018SJ00": 46940, "2020SJ00": None, "2022SJ00": None}
    uit = json.dumps(result, ensure_ascii=False)
    assert "onderdrukt" not in uit.lower()
    noten = " ".join(result["databewerking"])
    assert "Startjaar=2020SJ00, Startjaar=2022SJ00 leeg (null): nog niet gepubliceerd door CBS" in noten
    assert "ondergrens" not in telling_blok([json.dumps({"data_key": result["data_key"]})]).lower()


def _reeks(aantallen: Mapping[str, Sequence[float | None]], startjaren: Sequence[str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"Peilmoment": peil, "Startjaar": jaar, "Aantal": aantal}
            for peil, per_jaar in aantallen.items()
            for jaar, aantal in zip(startjaren, per_jaar, strict=True)
        ]
    )


_STARTJAREN = ["2016SJ00", "2018SJ00", "2020SJ00", "2022SJ00"]


def test_een_afsluitende_lege_reeks_na_een_gevulde_periode_is_nog_niet_gepubliceerd():
    df = _reeks({"1j": [1.0, 2.0, 3.0, 4.0], "5j": [5.0, 6.0, None, None]}, _STARTJAREN)

    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Peilmoment", "Startjaar"], None)) == {}
    assert sorted(
        df.loc[sentinels.nog_niet_gepubliceerd(df, ["Peilmoment", "Startjaar"], None).index, "Startjaar"]
    ) == [
        "2020SJ00",
        "2022SJ00",
    ]


def test_een_gat_midden_in_de_reeks_blijft_onderdrukt():
    df = _reeks({"1j": [1.0, 2.0, 3.0, 4.0], "5j": [5.0, None, 7.0, None]}, _STARTJAREN)

    cellen = lege_cellen_onderdrukt(df, ["Peilmoment", "Startjaar"], None)
    assert list(df.loc[cellen.index, "Startjaar"]) == ["2018SJ00"]
    assert list(df.loc[sentinels.nog_niet_gepubliceerd(df, ["Peilmoment", "Startjaar"], None).index, "Startjaar"]) == [
        "2022SJ00"
    ]


def test_een_reeks_zonder_gevulde_periode_blijft_onderdrukt():
    """Zonder eerdere gevulde periode is niet te zien of CBS nog moet publiceren: bij twijfel de ondergrens."""
    df = _reeks({"1j": [1.0, 2.0, 3.0, 4.0], "5j": [None, None, None, None]}, _STARTJAREN)

    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Peilmoment", "Startjaar"], None)) == {"Aantal": 4}
    assert sentinels.nog_niet_gepubliceerd(df, ["Peilmoment", "Startjaar"], None).empty


def test_zonder_cohortdimensie_of_andere_dimensie_geen_nog_niet_gepubliceerd():
    df = _reeks({"5j": [5.0, 6.0, None, None]}, _STARTJAREN)

    assert sentinels.nog_niet_gepubliceerd(df, ["Startjaar"], None).empty  # geen andere dimensie: geen groep
    assert sentinels.nog_niet_gepubliceerd(
        df.assign(Startjaar=["a", "b", "c", "d"]), ["Peilmoment", "Startjaar"], None
    ).empty


@pytest.mark.parametrize("dims_eerst", [True, False])
def test_zonder_periodekolom_is_de_tijddimensie_geen_cohort(dims_eerst):
    """Mislukt DataProperties, dan noemt de meta geen periodekolom, terwijl de dimensies (met Perioden) al bekend zijn
    of later bekend worden en de store opnieuw weegt. Perioden is de TimeDimension, geen cohort: een leeg laatste jaar
    is een onderdrukte cel, geen nog niet gepubliceerde. Bij twijfel blijft de ondergrens."""
    jaren = ["2020JJ00", "2021JJ00", "2022JJ00"]
    df = pd.DataFrame({"Soort": ["WO"] * 3, "Perioden": jaren, "Aantal": [1.0, 2.0, None]})

    assert sentinels.cohortkolom(df, ["Soort", "Perioden"], None) is None
    assert sentinels.nog_niet_gepubliceerd(df, ["Soort", "Perioden"], None).empty
    assert duo.count_cells(lege_cellen_onderdrukt(df, ["Soort", "Perioden"], None)) == {"Aantal": 1}

    key = _laad(
        f"TTIJDGEENCOHORT{dims_eerst}",
        {("WO", "BA"): [100.0, 110.0, None], ("HBO", "BA"): [200.0, 210.0, 220.0]},
        dims_eerst=dims_eerst,
        perioden=jaren,
        periodekolom=None,
    )
    assert duo.count_cells(duo.sentinel_cells(key)) == {"Aantal": 1}
    assert duo.nog_niet_gepubliceerde_cellen(key, store.get(key)).empty
    result = json.loads(query_data(key, filters={"Onderwijssoort": ["WO"]}))
    assert "nog niet gepubliceerd" not in json.dumps(result, ensure_ascii=False)
    blok, _, csv = _ondergrens_overal(result["data_key"], result)
    assert (blok, csv) == (True, True)
