"""De herkomst van een eigen berekening is die van elke tabel die ze las, niet alleen van de eerste (#977).

Een koppeling van de Studiekeuzedatabase (LCSK) met DUO leidde haar key af van de eerste gelezen tabel. Stond DUO
vooraan en kwam SKDB via `store_get`, dan droeg het bestand alleen de DUO-regels: de verplichte zin van LCSK, de
versie en de link ontbraken, terwijl de rijen NSE-waarden bevatten. Er staat geen data van LCSK in de repo;
`onderwijsbronnen.skdb.proefbestand` bouwt een export met dezelfde vorm en verzonnen getallen.

De herkomst wordt bij het afleiden vastgelegd (#985): de store kan een bron weggooien (boven STORE_MAX_MB) terwijl de
koppeling blijft, en dan mag haar kop die bron, de LCSK-zin en de hash niet kwijtraken.

Sinds #1014 weigert run_analysis een merge van twee keys: de koppeling hier is koppel_data, met daarna een eigen
berekening op de koppeling, zoals het model het nu moet doen. Een berekening die twee keys leest zonder ze samen te
voegen, draagt nog steeds beide bronnen.
"""

import json
from dataclasses import replace
from datetime import timedelta

import pandas as pd
import plotly.io as pio
import pytest
from onderwijsbronnen import skdb
from onderwijsbronnen.skdb import proefbestand

from data import instellingen
from tools import store, studiekeuze
from tools.analysis import run_analysis
from tools.csv_export import naar_csv
from tools.exportnoten import ONVOLLEDIG_EXPORT, herkomstregels
from tools.koppel import koppel_data
from tools.plot import create_plot
from tools.query import query_data
from tools.store import KeyMeta

_DUO = "duo:p01hoinges:0"
_MD5 = "0123abcd" * 4
_DUO_BRON = "bron: DUO, dataset p01hoinges, resource 0"


@pytest.fixture(autouse=True)
def proefexport(monkeypatch):
    monkeypatch.setattr(skdb, "haal_op", lambda *a, **k: proefbestand.standaard())
    monkeypatch.setattr(
        instellingen,
        "instellingsprofiel",
        lambda naam: (
            {"naam": "Hogeschool Utrecht", "sector": "hbo", "instellingscode": "25DW"}
            if naam.lower() in ("hu", "hogeschool utrecht")
            else None
        ),
    )
    studiekeuze._export.cache_clear()
    yield
    studiekeuze._export.cache_clear()


def _skdb() -> str:
    """De NSE van HU-ICT voltijd: één rij met brin 25DW en croho 30020."""
    return json.loads(studiekeuze.get_studiekeuze(instelling="HU", opleiding="ICT", vorm="voltijd"))["data_key"]


def _duo() -> str:
    df = pd.DataFrame({"INSTELLINGSCODE": ["25DW", "21PD"], "CROHO": [30020, 30020], "AANTAL": [120, 80]})
    store.put(_DUO, df, KeyMeta(bron="duo", dataset="p01hoinges", resource=0, bronhash=_MD5))
    return _DUO


def _meta(key: str) -> KeyMeta:
    known = store.meta(key)
    assert known is not None, key
    return known


def _analyse(code: str, data_key: str | None = None) -> str:
    uit = run_analysis(code=code, data_key=data_key)
    assert isinstance(uit, str), uit
    return json.loads(uit)["data_key"]


def _koppeling(eerst: str, dan: str) -> str:
    """De koppeling van `eerst` met `dan` via koppel_data, en daarop een eigen berekening, zoals het model het doet."""
    gekoppeld = json.loads(koppel_data(eerst, dan, sleutels=["brin", "croho"]))["data_key"]
    return _analyse("result = df[['brin', 'croho', 'nse_oordeel', 'AANTAL']].to_dict(orient='records')", gekoppeld)


def _lcsk(regels: list[str]) -> list[str]:
    return [r for r in regels if skdb.VERPLICHTE_ZIN in r]


def _draagt_beide_bronnen(regels: list[str], skdb_key: str, skdb_bron: str | None = None) -> None:
    """`skdb_bron`: de bronregel van SKDB zoals hij was, als de store de tabel intussen kwijt is (#985)."""
    (skdb_bron,) = [skdb_bron] if skdb_bron else store.herkomst(skdb_key)[:1]
    (lcsk,) = _lcsk(regels)  # precies één keer, ook als de tabel langs twee wegen gelezen is
    assert lcsk == skdb_bron
    assert "versie 26.6" in lcsk and skdb.DOCUMENTATIE in lcsk
    assert regels.count(_DUO_BRON) == 1
    assert sum(_MD5 in r for r in regels) == 1


@pytest.mark.parametrize("volgorde", ["skdb_eerst", "duo_eerst"])
def test_een_koppeling_draagt_de_herkomst_van_beide_bronnen(volgorde):
    skdb_key, duo_key = _skdb(), _duo()
    eerst, dan = (skdb_key, duo_key) if volgorde == "skdb_eerst" else (duo_key, skdb_key)

    key = _koppeling(eerst, dan)

    regels = herkomstregels(key)
    _draagt_beide_bronnen(regels, skdb_key)
    assert "selectie: eigen berekening (run_analysis)" in regels
    # Twee brontabellen: elke hash zegt bij welke dataset hij hoort.
    assert any(r.startswith("md5 van het DUO-bestand (p01hoinges): ") for r in regels)
    assert any(r.startswith(f"inhoudshash van de brontabel ({studiekeuze.DATASET}): ") for r in regels)


def test_een_berekening_die_twee_keys_via_store_get_leest():
    """Twee getallen naast elkaar, zonder de tabellen samen te voegen: dat mag in run_analysis (#1014)."""
    skdb_key, duo_key = _skdb(), _duo()
    code = (
        f"duo = store_get('{duo_key}')\nnse = store_get('{skdb_key}')\n"
        "result = [{'bron': 'DUO', 'AANTAL': int(duo['AANTAL'].sum())}, "
        "{'bron': 'SKDB', 'nse_oordeel': float(nse['nse_oordeel'].mean())}]"
    )

    _draagt_beide_bronnen(herkomstregels(_analyse(code)), skdb_key)


def test_de_csv_van_de_koppeling_noemt_lcsk_ook_als_duo_vooraan_staat():
    skdb_key = _skdb()
    csv = naar_csv(_koppeling(_duo(), skdb_key)) or ""

    kop = [r.removeprefix("# ") for r in csv.splitlines() if r.startswith("# ")]
    _draagt_beide_bronnen(kop, skdb_key)


@pytest.mark.parametrize("volgorde", ["skdb_eerst", "duo_eerst"])
def test_de_csv_van_de_koppeling_noemt_de_sha256_van_lcsk_en_de_md5_van_duo_elk_bij_naam(volgorde):
    """#981: de SKDB-lading heeft een sha256 als bronhash. In de unie van de herkomst heet die nooit "md5 van het
    DUO-bestand"; elke hash staat bij zijn eigen bron en dataset."""
    skdb_key, duo_key = _skdb(), _duo()
    eerst, dan = (skdb_key, duo_key) if volgorde == "skdb_eerst" else (duo_key, skdb_key)
    sha256 = studiekeuze._export().herkomst.sha256
    csv = naar_csv(_koppeling(eerst, dan)) or ""

    kop = [r.removeprefix("# ") for r in csv.splitlines() if r.startswith("# ")]
    (lcsk,) = [r for r in kop if sha256 in r]
    assert lcsk.startswith(f"sha256 van de export van de Studiekeuzedatabase ({studiekeuze.DATASET}): {sha256}")
    (md5,) = [r for r in kop if r.startswith("md5 van het DUO-bestand")]
    assert md5.startswith(f"md5 van het DUO-bestand (p01hoinges): {_MD5}") and sha256 not in md5


def test_een_bestand_met_alleen_skdb_inhoud_en_een_duo_kop_noemt_lcsk():
    """De rijen zijn NSE-waarden, de key is afgeleid van DUO: de kop van het bestand is niet de bron van de inhoud."""
    skdb_key, duo_key = _skdb(), _duo()
    code = (
        f"nse = store_get('{skdb_key}')\n"
        "m = nse[nse['brin'].isin(df['INSTELLINGSCODE'])]\n"
        "result = m[['nse_oordeel', 'nse_oordeel_landelijk']].to_dict(orient='records')"
    )
    key = _analyse(code, duo_key)

    assert _meta(key).bron == "duo"
    assert _lcsk(herkomstregels(key)) == _lcsk(store.herkomst(skdb_key))


def test_meer_dan_een_afgeleide_stap_houdt_elke_bron_en_elke_selectie():
    """Een selectie op SKDB, een koppeling met DUO vooraan, een selectie daarop en nog een berekening."""
    skdb_key, duo_key = _skdb(), _duo()
    nse_sel = json.loads(query_data(skdb_key, filters={"brin": "25DW"}))["data_key"]
    koppeling = _koppeling(duo_key, nse_sel)
    sel = json.loads(query_data(koppeling, filters={"AANTAL__gte": 100}))["data_key"]
    som = _analyse("result = df.groupby('brin', as_index=False)['AANTAL'].sum().to_dict(orient='records')", sel)

    regels = herkomstregels(som)
    _draagt_beide_bronnen(regels, skdb_key)
    assert 'selectie: filters {"brin": "25DW"}' in regels
    assert 'selectie: filters {"AANTAL__gte": 100}' in regels
    assert regels.count("selectie: eigen berekening (run_analysis)") == 2
    # Oudste eerst: elke bron vóór de stappen die erop volgen, de laatste berekening als laatste stap.
    assert regels.index(_DUO_BRON) < regels.index('selectie: filters {"AANTAL__gte": 100}')
    assert regels.index(_lcsk(regels)[0]) < regels.index('selectie: filters {"brin": "25DW"}')
    stappen = [r for r in regels if r.startswith("selectie: ")]
    assert stappen[-1] == "selectie: eigen berekening (run_analysis)"


def test_de_grafiek_en_de_antwoordselectie_op_een_koppeling_noemen_lcsk():
    skdb_key = _skdb()
    koppeling = _koppeling(_duo(), skdb_key)
    selectie = json.loads(query_data(koppeling, columns=["brin", "nse_oordeel"]))["data_key"]

    _, fig = create_plot(chart_type="bar", x="brin", y="nse_oordeel", title="NSE", data_key=selectie)
    grafiek = json.loads(pio.to_json(fig))["layout"]["meta"]["herkomst"]

    assert grafiek == herkomstregels(selectie)
    _draagt_beide_bronnen(grafiek, skdb_key)
    assert _lcsk([r.removeprefix("# ") for r in (naar_csv(selectie) or "").splitlines()])


def test_een_afgekapte_tweede_bron_maakt_de_koppeling_onvolledig():
    """Alleen de eerste bron telde ook voor de afkap: een berekening op een afgekapte pagina zei niets."""
    skdb_key = _skdb()
    store.put(
        "rio:x:0", pd.DataFrame({"brin": ["25DW"], "naam": ["HU"]}), KeyMeta(bron="rio", dataset="x", volledig=False)
    )
    code = (
        "rio = store_get('rio:x:0')\n"
        "result = df[df['brin'].isin(rio['brin'])][['brin', 'nse_oordeel']].to_dict(orient='records')"
    )
    key = _analyse(code, skdb_key)

    assert not store.volledig(key)
    assert ONVOLLEDIG_EXPORT in herkomstregels(key)


def test_een_koppeling_is_zo_oud_als_haar_oudste_bron():
    """De store laat een key na de TTL gaan (#864); een koppeling mag haar oudste bron niet overleven, anders verliest
    haar herkomst die bron."""
    skdb_key, duo_key = _skdb(), _duo()
    oud = _meta(skdb_key)
    store.put(skdb_key, store.get(skdb_key), replace(oud, opgehaald_op=oud.opgehaald_op - timedelta(hours=3)))

    key = _koppeling(duo_key, skdb_key)

    assert _meta(key).opgehaald_op == _meta(skdb_key).opgehaald_op


def test_een_enkele_keten_houdt_haar_herkomst():
    """Zonder tweede bron verandert er niets: bron, stappen oudste eerst, de md5 één keer."""
    duo_key = _duo()
    sel = json.loads(query_data(duo_key, filters={"INSTELLINGSCODE": "25DW"}))["data_key"]

    assert herkomstregels(sel) == [
        _DUO_BRON,
        'selectie: filters {"INSTELLINGSCODE": "25DW"}',
        f"md5 van het DUO-bestand: {_MD5} (zoals DUO het levert, na te rekenen met md5sum; zie docs/reproducibility.md)",
        "geen ondergrens (0 onderdrukte cellen in de selectie)",  # #1279
    ]


# --- De herkomst is vastgelegd bij het afleiden (#985) ---


def _weg(*keys: str) -> None:
    """De store gooit `keys` weg, zoals de LRU boven STORE_MAX_MB doet (#13)."""
    for key in keys:
        store._verwijder(key, "bovengrens")
        assert store.meta(key) is None, key


def _csvkop(key: str) -> list[str]:
    return [r.removeprefix("# ") for r in (naar_csv(key) or "").splitlines() if r.startswith("# ")]


@pytest.mark.parametrize("weg", ["skdb", "duo", "beide"])
def test_de_kop_van_een_koppeling_houdt_een_bron_die_de_store_kwijt_is(weg):
    skdb_key, duo_key = _skdb(), _duo()
    skdb_bron = store.herkomst(skdb_key)[0]
    key = _koppeling(duo_key, skdb_key)
    voor = herkomstregels(key)

    _weg(*{"skdb": [skdb_key], "duo": [duo_key], "beide": [skdb_key, duo_key]}[weg])

    assert herkomstregels(key) == voor
    _draagt_beide_bronnen(_csvkop(key), skdb_key, skdb_bron)


def test_een_kleine_bovengrens_gooit_de_bronnen_weg_en_de_kop_houdt_ze(monkeypatch):
    """De koppeling zelf duwt beide bronnen eruit: daarna staat alleen zij nog in de store."""
    skdb_key, duo_key = _skdb(), _duo()
    skdb_bron = store.herkomst(skdb_key)[0]
    monkeypatch.setattr(store, "_MAX_BYTES", 1)

    key = _koppeling(duo_key, skdb_key)

    assert store.list_keys() == [key]
    regels = _csvkop(key)
    _draagt_beide_bronnen(regels, skdb_key, skdb_bron)
    assert any(r.startswith("md5 van het DUO-bestand (p01hoinges): ") for r in regels)
    assert any(r.startswith(f"inhoudshash van de brontabel ({studiekeuze.DATASET}): ") for r in regels)


def test_een_keten_van_meer_stappen_houdt_elke_bron_en_stap_als_de_store_ze_kwijt_is():
    """Selectie op SKDB, dan is SKDB weg; koppeling, selectie, berekening; daarna is alles onder de som weg."""
    skdb_key, duo_key = _skdb(), _duo()
    nse_sel = json.loads(query_data(skdb_key, filters={"brin": "25DW"}))["data_key"]
    lcsk = _lcsk(store.herkomst(skdb_key))
    _weg(skdb_key)  # vóór de koppeling: haar selectie draagt de bron verder
    koppeling = _koppeling(duo_key, nse_sel)
    sel = json.loads(query_data(koppeling, filters={"AANTAL__gte": 100}))["data_key"]
    som = _analyse("result = df.groupby('brin', as_index=False)['AANTAL'].sum().to_dict(orient='records')", sel)
    voor = herkomstregels(som)

    _weg(duo_key, nse_sel, koppeling, sel)

    regels = herkomstregels(som)
    assert regels == voor
    assert _lcsk(regels) == lcsk
    assert regels.count(_DUO_BRON) == 1 and sum(_MD5 in r for r in regels) == 1
    assert 'selectie: filters {"brin": "25DW"}' in regels and 'selectie: filters {"AANTAL__gte": 100}' in regels
    assert regels.count("selectie: eigen berekening (run_analysis)") == 2
    assert any(r.startswith(f"inhoudshash van de brontabel ({studiekeuze.DATASET}): ") for r in regels)


def test_een_opnieuw_geladen_bron_verandert_de_kop_van_een_eerdere_koppeling_niet():
    """De koppeling is berekend op de stand van toen; een nieuwere lading van de bron is niet haar herkomst."""
    skdb_key, duo_key = _skdb(), _duo()
    key = _koppeling(duo_key, skdb_key)
    voor = herkomstregels(key)

    oud = _meta(skdb_key)
    nieuw = pd.DataFrame({"brin": ["25DW"], "croho": [30020], "nse_oordeel": [1.0]})
    store.put(skdb_key, nieuw, replace(oud, peilmoment=(oud.peilmoment or "").replace("26.6", "27.1")))

    assert herkomstregels(key) == voor


def test_een_enkele_keten_houdt_haar_herkomst_als_de_bron_weg_is():
    duo_key = _duo()
    sel = json.loads(query_data(duo_key, filters={"INSTELLINGSCODE": "25DW"}))["data_key"]
    voor = herkomstregels(sel)

    _weg(duo_key)

    assert voor == herkomstregels(sel)
    assert voor == [
        _DUO_BRON,
        'selectie: filters {"INSTELLINGSCODE": "25DW"}',
        f"md5 van het DUO-bestand: {_MD5} (zoals DUO het levert, na te rekenen met md5sum; zie docs/reproducibility.md)",
        "geen ondergrens (0 onderdrukte cellen in de selectie)",  # #1279
    ]


def test_de_hash_van_een_brontabel_wordt_een_keer_berekend_en_bij_nieuwe_data_opnieuw(monkeypatch):
    """Elke selectie legt de hash vast; een tweede selectie op dezelfde tabel rekent hem niet opnieuw uit, een tabel
    die opnieuw gezet is wel."""
    from tools import inhoudshash

    berekend: list[str] = []
    echt = inhoudshash.inhoudshash
    monkeypatch.setattr(inhoudshash, "inhoudshash", lambda df: berekend.append("x") or echt(df))
    oud = pd.DataFrame({"a": [1, 2]})
    store.put("cbs:x", oud, KeyMeta(bron="cbs", dataset="x"))

    store.derive("cbs:x", "cbs:x:1", oud.head(1), stap="een")
    store.derive("cbs:x", "cbs:x:2", oud.tail(1), stap="twee")
    assert len(berekend) == 1

    nieuw = pd.DataFrame({"a": [3, 4]})
    store.put("cbs:x", nieuw, KeyMeta(bron="cbs", dataset="x"))
    store.derive("cbs:x", "cbs:x:3", nieuw.head(1), stap="drie")

    assert len(berekend) == 2
    hashes = {k: dict(_meta(k).keten)["cbs:x"].inhoudshash for k in ("cbs:x:1", "cbs:x:2", "cbs:x:3")}
    assert hashes == {"cbs:x:1": echt(oud), "cbs:x:2": echt(oud), "cbs:x:3": echt(nieuw)}
