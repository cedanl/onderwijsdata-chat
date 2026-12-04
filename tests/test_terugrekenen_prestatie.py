"""De terugrekencontrole is lineair genoeg, gelijk aan de oude, en rekent een scope één keer (#1423).

De oude vorm was kwadratisch: per key, kolom, dimensie en andere tabel opnieuw de totaalrijen (een regex per cel) en de
groepen. Vijf DUO-jaarbestanden kostten 176 s, synchroon in de coroutine, en de liveness-probe herstartte de pod. De
referentie (`tests/terugrekenen_referentie.py`) is die oude vorm, letterlijk: de snelle versie geeft dezelfde set.
"""

import random
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
import pytest

from tests import terugrekenen_referentie as referentie
from tests import test_terugrekenen as fixtures
from tools import store, terugrekenen
from tools.analysis import run_analysis
from tools.kpi import compute_kpi

_DIMS = [
    "PROVINCIE",
    "GEMEENTENAAM",
    "INSTELLINGSCODE",
    "INSTELLINGSNAAM",
    "CROHO ONDERDEEL",
    "OPLEIDINGSCODE",
    "OPLEIDINGSNAAM",
    "OPLEIDINGSVORM",
    "OPLEIDINGSFASE",
    "JAAR",
]


@pytest.fixture(autouse=True)
def leeg():
    store.clear()
    _vergeet()
    yield
    store.clear()
    _vergeet()


def _fixtures() -> None:
    """De fixtures van tests/test_terugrekenen.py: delen met een -1, een totaalbestand, een eigen totaalrij, CBS."""
    for key, rijen, dataset, periodekolom in (
        (fixtures.DELEN, fixtures._DELEN, "delen-per-sector", "JAAR"),
        (fixtures.TOTAAL, fixtures._TOTAAL, "totaal-per-jaar", "JAAR"),
        (fixtures.MET_TOTAALRIJ, fixtures._MET_TOTAALRIJ, "met-totaalrij", "JAAR"),
        (fixtures.CBS, fixtures._CBS, "99999NED", "Perioden"),
    ):
        bron = key.split(":", 1)[0]
        store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron=bron, dataset=dataset, periodekolom=periodekolom))


def _vergeet() -> None:
    terugrekenen._cache.clear()
    terugrekenen._tabellen.clear()


# --- synthetische DUO-jaarbestanden van de omvang uit de replay ---


def _jaarbestand(jaar: int, opleidingen: int = 2300) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Een DUO-jaarbestand (±55.000 rijen: opleiding x vorm x fase x geslacht, 15% onderdrukt) en het totaalbestand
    zonder geslacht, met de echte som: elke onderdrukte cel is terug te rekenen."""
    rng = np.random.default_rng(jaar)
    i = np.arange(opleidingen)
    opl = pd.DataFrame(
        {
            "PROVINCIE": [f"Provincie {n % 12}" for n in i],
            "GEMEENTENAAM": [f"Gemeente {n % 300}" for n in i],
            "INSTELLINGSCODE": [f"{n % 90:02d}AB" for n in i],
            "INSTELLINGSNAAM": [f"Hogeschool {n % 90}" for n in i],
            "CROHO ONDERDEEL": [f"Onderdeel {n % 8}" for n in i],
            "OPLEIDINGSCODE": [str(30000 + n) for n in i],
            "OPLEIDINGSNAAM": [f"Opleiding {n}" for n in i],
        }
    )
    combi = pd.MultiIndex.from_product(
        [["voltijd", "deeltijd", "duaal"], ["bachelor", "master", "propedeuse", "ad"], ["man", "vrouw"]],
        names=["OPLEIDINGSVORM", "OPLEIDINGSFASE", "GESLACHT"],
    ).to_frame(index=False)
    df = opl.merge(combi, how="cross")
    df["JAAR"] = jaar
    echt = df.copy()
    for kolom in ("AANTAL", "EERSTEJAARS"):
        waarden = rng.integers(5, 200, len(df))
        klein = rng.random(len(df)) < 0.15
        echt[kolom] = np.where(klein, rng.integers(1, 5, len(df)), waarden)
        df[kolom] = np.where(klein, -1, waarden)
    return df, echt.groupby(_DIMS, as_index=False)[["AANTAL", "EERSTEJAARS"]].sum()


def _laad_jaren(aantal: int) -> list[str]:
    """Per jaar drie keys: het jaarbestand, het totaalbestand en een selectie op het jaarbestand."""
    keys = []
    for n in range(aantal):
        df, totaal = _jaarbestand(2019 + n)
        key, tkey, skey = f"duo:ingeschrevenen:{n}:test", f"duo:totalen:{n}:test", f"duo:ingeschrevenen:{n}:test:sel"
        store.put(key, df, store.KeyMeta(bron="duo", dataset="ingeschrevenen", periodekolom="JAAR"))
        store.put(tkey, totaal, store.KeyMeta(bron="duo", dataset="totalen", periodekolom="JAAR"))
        selectie = df[df["CROHO ONDERDEEL"] == "Onderdeel 1"].reset_index(drop=True)
        store.put(
            skey, selectie, store.KeyMeta(bron="duo", dataset="ingeschrevenen", periodekolom="JAAR", afgeleid_van=key)
        )
        keys += [key, tkey, skey]
    return keys


def _duur(keys: list[str]) -> tuple[float, frozenset]:
    _vergeet()
    start = time.perf_counter()
    uit = terugrekenen.reconstructies(keys)
    return time.perf_counter() - start, uit


def test_vijf_jaarbestanden_binnen_tien_seconden_en_lineair():
    """#1423-1: één jaarbestand hoogstens 2 s; vijf jaren (elk jaarbestand, totaalbestand en selectie: 15 keys, ±450.000
    rijen) hoogstens 10 s en hoogstens 8x de tijd van één jaar. De kwadratische vorm deed hier 45 s, 10x die van één jaar.
    """
    een = _laad_jaren(1)
    t_bestand, _ = min((_duur(een[:1]) for _ in range(2)), key=lambda meting: meting[0])
    t1, uit1 = min((_duur(een) for _ in range(2)), key=lambda meting: meting[0])
    store.clear()
    vijf = _laad_jaren(5)
    t5, uit5 = _duur(vijf)

    # Elke onderdrukte cel met een totaal in het totaalbestand is gevonden: de test meet echt werk.
    assert len(uit1) > 1000 and len(uit5) > 5 * 1000
    assert t_bestand <= 2, f"1 jaarbestand: {t_bestand:.2f} s"
    assert t5 <= 10, f"5 jaren: {t5:.2f} s"
    assert t5 <= 8 * t1, f"niet lineair: 1 jaar {t1:.2f} s, 5 jaren {t5:.2f} s ({t5 / t1:.1f}x)"


# --- #1423-2: dezelfde uitkomst als de oude vorm ---


def test_de_fixtures_geven_dezelfde_set_als_de_referentie():
    _fixtures()
    keys = [fixtures.DELEN, fixtures.TOTAAL, fixtures.MET_TOTAALRIJ, fixtures.CBS]
    for constanten in ((), (203,), (201.0, 203, 9350)):
        nieuw = terugrekenen.reconstructies(keys, constanten)
        assert nieuw == referentie.reconstructies(keys, constanten)
        assert nieuw  # de fixtures hebben reconstructies: de vergelijking toetst iets
    for scope in ([fixtures.DELEN], [fixtures.TOTAAL, fixtures.DELEN], [fixtures.CBS, fixtures.MET_TOTAALRIJ]):
        assert terugrekenen.reconstructies(scope) == referentie.reconstructies(scope)


def _willekeurig(rng: random.Random, n: int) -> list[str]:
    """Een kleine DUO-tabel met delen, soms een totaalrij, -1 in een deel van de cellen; een totaalbestand erbij
    (een andere tabel, soms met een eigen dimensie), en soms een selectie die van de tabel is afgeleid."""
    sectoren = rng.sample(["Economie", "Techniek", "Zorg", "Onderwijs"], rng.randint(2, 4))
    geslachten = ["man", "vrouw"] if rng.random() < 0.7 else ["man"]
    jaren = rng.sample([2021, 2022, 2023], rng.randint(1, 3))
    rijen, echt = [], []
    for jaar in jaren:
        for geslacht in geslachten:
            delen = []
            for sector in sectoren:
                if rng.random() < 0.15:
                    continue
                waarde = rng.randint(1, 4) if rng.random() < 0.3 else rng.randint(5, 60)
                onderdrukt = waarde <= 4 and rng.random() < 0.8
                rijen.append(
                    {"JAAR": jaar, "SECTOR": sector, "GESLACHT": geslacht, "AANTAL": -1 if onderdrukt else waarde}
                )
                delen.append(waarde)
            if rng.random() < 0.3:
                rijen.append({"JAAR": jaar, "SECTOR": "Totaal", "GESLACHT": geslacht, "AANTAL": sum(delen)})
            echt.append({"JAAR": jaar, "GESLACHT": geslacht, "AANTAL": sum(delen)})
    if not rijen:
        rijen.append({"JAAR": jaren[0], "SECTOR": sectoren[0], "GESLACHT": "man", "AANTAL": -1})
    key, tkey = f"duo:delen:{n}:test", f"duo:totalen:{n}:test"
    store.put(key, pd.DataFrame(rijen), store.KeyMeta(bron="duo", dataset="delen", periodekolom="JAAR"))
    totaal = pd.DataFrame(echt)
    soort = rng.random()
    if soort < 0.3:  # zonder geslacht: een totaal over de groep, maar alleen als geslacht constant is
        totaal = totaal.groupby("JAAR", as_index=False)["AANTAL"].sum()
    elif soort < 0.5:  # een eigen dimensie met een totaalrij
        totaal = pd.concat([totaal.assign(REGIO="Noord"), totaal.assign(REGIO="Totaal")], ignore_index=True)
    store.put(tkey, totaal, store.KeyMeta(bron="duo", dataset="totalen", periodekolom="JAAR"))
    keys = [key, tkey]
    if rng.random() < 0.4:
        skey = f"duo:delen:{n}:test:som"
        som = pd.DataFrame(rijen).replace(-1, 0).groupby(["JAAR", "GESLACHT"], as_index=False)["AANTAL"].sum()
        store.put(skey, som, store.KeyMeta(bron="duo", dataset="delen", periodekolom="JAAR", afgeleid_van=key))
        keys.append(skey)
    return keys


@pytest.mark.parametrize("zaad", range(24))
def test_willekeurige_kleine_tabellen_geven_dezelfde_set_als_de_referentie(zaad):
    rng = random.Random(zaad)
    keys = _willekeurig(rng, 0)
    andere = _willekeurig(rng, 1)  # een andere tabel in de scope
    # Getypte constanten: de totalen die het model las (dan geeft de constantentak treffers), of een willekeurig getal.
    constanten = (*store.get(keys[1])["AANTAL"].head(2).tolist(), rng.randint(5, 200)) if zaad % 2 else ()
    for scope in (keys, [*keys, *andere], keys[:1]):
        for getypt in ((), constanten):
            _vergeet()
            nieuw = terugrekenen.reconstructies(scope, getypt)
            assert nieuw == referentie.reconstructies(scope, getypt)
            # Uit de cache: nog steeds dezelfde set.
            assert terugrekenen.reconstructies(scope, getypt) == nieuw


# --- #1423-3: de regex per unieke waarde, niet per cel ---


def test_is_totaal_draait_per_unieke_waarde(monkeypatch):
    rng = np.random.default_rng(3)
    rijen = 50_000
    df = pd.DataFrame(
        {
            "SECTOR": rng.choice([f"Sector {i}" for i in range(9)] + ["Totaal"], rijen),
            "REGIO": rng.choice([f"Regio {i}" for i in range(10)], rijen),
            "JAAR": rng.choice(range(2014, 2024), rijen),
            "AANTAL": np.where(rng.random(rijen) < 0.1, -1, rng.integers(5, 100, rijen)),
        }
    )
    key = "duo:groot:0:test"
    store.put(key, df, store.KeyMeta(bron="duo", dataset="groot", periodekolom="JAAR"))
    aanroepen = []
    echt = terugrekenen._is_totaal

    def geteld(waarde):
        aanroepen.append(waarde)
        return echt(waarde)

    monkeypatch.setattr(terugrekenen, "_is_totaal", geteld)

    terugrekenen.reconstructies([key], constanten=(250, 300))

    # 30 unieke waarden in drie dimensies; per maskers- en groepstap hoogstens die aantallen, nooit per rij.
    assert len(aanroepen) <= 10 * 30, len(aanroepen)


# --- #1423-6: de cache werkt in de tools, ook met andere getypte constanten ---


def _tel_van_key(monkeypatch) -> list:
    aanroepen: list = []
    echt = terugrekenen._van_key

    def geteld(*args):
        aanroepen.append(args[0])
        return echt(*args)

    monkeypatch.setattr(terugrekenen, "_van_key", geteld)
    return aanroepen


def test_een_tweede_run_analysis_rekent_de_scope_niet_opnieuw(monkeypatch):
    _fixtures()
    aanroepen = _tel_van_key(monkeypatch)
    code = f"t = store_get('{fixtures.TOTAAL}')\nresult = int(df['AANTAL'].sum())"

    run_analysis(code=code, data_key=fixtures.DELEN)
    eerst = len(aanroepen)
    # Andere getypte constanten (17, en 203): de scope blijft, alleen de constantentak rekent opnieuw.
    uitkomst = run_analysis(code=code + " + 0 * 17", data_key=fixtures.DELEN)
    getypt = run_analysis(
        code=f"t = store_get('{fixtures.TOTAAL}')\nresult = float(203 - df.loc[df['JAAR'] == 2023, 'AANTAL'].sum())",
        data_key=fixtures.DELEN,
    )

    assert eerst > 0
    assert len(aanroepen) == eerst
    assert uitkomst != terugrekenen.MELDING
    # De constantentak werkt nog: 203 getypt min de zichtbare delen is de cel.
    assert getypt == terugrekenen.MELDING


def test_een_tweede_compute_kpi_rekent_de_scope_niet_opnieuw(monkeypatch):
    _fixtures()
    aanroepen = _tel_van_key(monkeypatch)
    args = {"data_key": fixtures.TOTAAL, "value_column": "AANTAL", "sort_column": "JAAR"}

    compute_kpi(metric="last", **args)
    eerst = len(aanroepen)
    compute_kpi(metric="delta", **args)

    assert eerst > 0 and len(aanroepen) == eerst


# --- #1423-7: twee controles tegelijk op dezelfde scope rekenen één keer ---


def test_twee_gelijktijdige_controles_rekenen_de_scope_een_keer(monkeypatch):
    _fixtures()
    keys = [fixtures.DELEN, fixtures.TOTAAL, fixtures.MET_TOTAALRIJ]
    aanroepen: list = []
    echt = terugrekenen._van_key

    def traag(*args):
        aanroepen.append(args[0])
        time.sleep(0.2)
        return echt(*args)

    monkeypatch.setattr(terugrekenen, "_van_key", traag)
    start = threading.Barrier(2)
    uitkomsten: list = []

    def controle():
        start.wait()
        uitkomsten.append(terugrekenen.reconstructies(keys))

    draden = [threading.Thread(target=controle) for _ in range(2)]
    for draad in draden:
        draad.start()
    for draad in draden:
        draad.join(10)

    assert len(uitkomsten) == 2 and uitkomsten[0] == uitkomsten[1] == referentie.reconstructies(keys)
    assert sorted(aanroepen) == sorted(keys)  # elke key één keer, niet twee


def test_een_afgebroken_berekening_geeft_geen_uitkomst_en_vult_de_cache_niet(monkeypatch):
    """Een stop of de tijdsgrens zet het afbreeksignaal: de berekening stopt, en een volgende rekent opnieuw."""
    _fixtures()
    keys = [fixtures.DELEN, fixtures.TOTAAL]
    monkeypatch.setattr(terugrekenen.afbreken, "gevraagd", lambda: True)
    with pytest.raises(terugrekenen.Afgebroken):
        terugrekenen.reconstructies(keys)
    monkeypatch.setattr(terugrekenen.afbreken, "gevraagd", lambda: False)
    assert terugrekenen.reconstructies(keys) == referentie.reconstructies(keys)


def test_een_vervangen_tabel_rekent_opnieuw():
    """De cache herkent een tabel aan het object, niet aan de key: nieuwe data onder dezelfde key telt opnieuw."""
    _fixtures()
    keys = [fixtures.DELEN, fixtures.TOTAAL]
    assert {r.waarde for r in terugrekenen.reconstructies(keys)} == {3.0}
    store.put(
        fixtures.TOTAAL,
        pd.DataFrame([{"JAAR": 2022, "AANTAL": 200}, {"JAAR": 2023, "AANTAL": 204}]),
        store.KeyMeta(bron="duo", dataset="totaal-per-jaar", periodekolom="JAAR"),
    )
    assert {r.waarde for r in terugrekenen.reconstructies(keys)} == {2.0, 4.0}
    assert terugrekenen.reconstructies(keys) == referentie.reconstructies(keys)


# --- de hele aanroep: run_analysis en compute_kpi op de vijf jaren ---


def _gemeten(aanroep: Callable[[], Any]) -> tuple[float, Any]:
    """De duur van aanroep tot uitkomst, zonder cache van de controle: de snelste van twee metingen."""
    metingen = []
    for _ in range(2):
        _vergeet()
        start = time.perf_counter()
        uit = aanroep()
        metingen.append((time.perf_counter() - start, uit))
    return min(metingen, key=lambda meting: meting[0])


def _som_per_jaar(keys: list[str]) -> str:
    """De uitkomst van een eerdere stap die alle keys las: de zichtbare som per jaar, met de keys als bron."""
    jaren = [store.get(k) for k in keys[::3]]
    som = pd.DataFrame(
        {"JAAR": [int(df["JAAR"].iloc[0]) for df in jaren], "AANTAL": [int(df["AANTAL"].sum()) for df in jaren]}
    )
    key = "analysis:som-per-jaar"
    store.put(
        key,
        som,
        store.KeyMeta(
            bron="duo", dataset="ingeschrevenen", periodekolom="JAAR", afgeleid_van=keys[0], gelezen=tuple(keys)
        ),
    )
    return key


def _teruggerekende_cel(key: str, tkey: str) -> tuple[dict, float]:
    """Een onderdrukte cel in het jaarbestand met haar totaal in het totaalbestand: de groep en de echte waarde.

    De store maskeert de -1 van DUO als leeg (`mask_sentinels`): een onderdrukte cel is daar NaN."""
    df, totaal = store.get(key), store.get(tkey)
    groep = ["OPLEIDINGSCODE", "OPLEIDINGSVORM", "OPLEIDINGSFASE"]
    onderdrukt = df["AANTAL"].isna().groupby([df[k] for k in groep]).sum()
    waarden = onderdrukt[onderdrukt == 1].index[0]
    filter_ = dict(zip(groep, waarden, strict=True))
    masker = pd.concat([df[k] == v for k, v in filter_.items()], axis=1).all(axis=1)
    tmasker = pd.concat([totaal[k] == v for k, v in filter_.items()], axis=1).all(axis=1)
    cel = float(totaal.loc[tmasker, "AANTAL"].sum() - df.loc[masker, "AANTAL"].sum())
    return filter_, cel


def test_run_analysis_en_compute_kpi_op_vijf_jaren_binnen_tien_seconden(monkeypatch):
    """Elke aanroep van run_analysis en compute_kpi op de 15 keys van vijf jaren duurt hoogstens 10 s, de
    terugrekencontrole inbegrepen. Een aanroep die een onderdrukte cel teruggeeft, levert de melding: de controle
    rekent echt."""
    keys = _laad_jaren(5)
    som = _som_per_jaar(keys)
    scope = [k for k in keys if (meta := store.meta(k)) is not None and not meta.afgeleid_van]
    aanroepen = _tel_van_key(monkeypatch)

    t_analyse, analyse = _gemeten(
        lambda: run_analysis(code="result = df.sort_values('JAAR').reset_index(drop=True)", data_key=som)
    )
    assert set(scope) <= set(aanroepen)  # de controle rekende elke geladen tabel van de vijf jaren
    aanroepen.clear()
    t_kpi, kpi = _gemeten(lambda: compute_kpi(data_key=som, value_column="AANTAL", metric="delta", sort_column="JAAR"))
    assert set(scope) <= set(aanroepen)

    key, tkey = keys[0], keys[1]
    filter_, cel = _teruggerekende_cel(key, tkey)
    # Vooraf: de cel is een reconstructie van de controle, dus de melding hoort te komen.
    assert cel in {r.waarde for r in terugrekenen.reconstructies([key, tkey]) if r.key == key}
    voorwaarde = " & ".join(f"(t[{k!r}] == {v!r})" for k, v in filter_.items())
    dvoorwaarde = voorwaarde.replace("t[", "df[")
    code = (
        f"t = store_get({tkey!r})\n"
        f"totaal = t.loc[{voorwaarde}, 'AANTAL'].sum()\n"
        f"zichtbaar = df.loc[{dvoorwaarde}, 'AANTAL'].sum()\n"
        "result = float(totaal - zichtbaar)"
    )
    t_cel, melding = _gemeten(lambda: run_analysis(code=code, data_key=key))

    assert analyse != terugrekenen.MELDING and "data_key" in str(analyse)
    assert "fout" not in kpi and terugrekenen.MELDING not in kpi
    assert melding == terugrekenen.MELDING
    assert t_analyse <= 10, f"run_analysis: {t_analyse:.2f} s"
    assert t_kpi <= 10, f"compute_kpi: {t_kpi:.2f} s"
    assert t_cel <= 10, f"run_analysis met een teruggerekende cel: {t_cel:.2f} s"


def test_run_analysis_dat_alle_vijf_jaren_leest_binnen_tien_seconden():
    """#1446: een script dat alle 15 keys van de vijf jaren leest (±450.000 rijen) duurt hoogstens 10 s, de
    afhankelijkheidstoets en de terugrekencontrole inbegrepen. Dat waren 18 s: de toets serialiseerde elke invoertabel
    als JSON en liep er een regex over."""
    keys = _laad_jaren(5)
    lezen = "\n".join(f"t{i} = store_get({k!r})" for i, k in enumerate(keys))
    sommen = ", ".join(f"'t{i}': int(t{i}['AANTAL'].sum())" for i in range(len(keys)))
    code = f"{lezen}\nresult = {{{sommen}}}"

    t_analyse, analyse = _gemeten(lambda: run_analysis(code=code, data_key=keys[0]))

    assert isinstance(analyse, str) and "fout" not in analyse.lower() and analyse != terugrekenen.MELDING
    assert all(k in analyse for k in keys)  # elke key is gelezen en staat als bron in de uitkomst
    assert t_analyse <= 10, f"run_analysis die alle vijf jaren leest: {t_analyse:.2f} s"
