"""Het domeinregelbestand data/domeinregels.toml (#363).

Drie lagen. Het schema: een ongeldig bestand laadt niet, met een melding die de regel noemt, en
dan start ook de app niet (fail-closed). Het contract: elke regel in het echte bestand verwijst naar
iets dat in de gepinde riodata-catalogus staat; hernoemt DUO een kolom, dan faalt de regel hier. Het
effect: elke regel is zichtbaar in wat de tools teruggeven. De parametrisatie leest het echte bestand,
dus een nieuwe regel draait vanzelf mee, en een regelsoort zonder contract of effect faalt.
"""

import importlib
import json
import re
import sys
from datetime import date, timedelta

import pandas as pd
import pytest

from core import domeinregels
from core.domeinregels import (
    DomeinregelFout,
    HerkomstIsVestiging,
    Jaarkolomregel,
    Kolomcorrectie,
    Opleidingsvormregel,
    Regel,
    Sentinelregel,
    Telregel,
)
from core.sentinels import mask_sentinels
from tests.zoekuitkomst import treffers
from tools import duo_meta, kolomlabel, periode
from tools.catalog import _cbs, _rio_duo, dataset_details, search_catalog
from tools.duo import column_definitions, count_cells, sentinel_notes

# Een klein, geldig bestand; elke validatietest wijzigt er één ding aan.
_GELDIG = """
[sentinel]
id = "s"
bron = "bron van s"
gecontroleerd = 2026-10-14
waarden = [-1]
betekenis = "onderdrukte cel"
uitgezonderd_als_kolom_bevat = ["MUTATIE"]

[opleidingsvorm]
id = "o"
bron = "bron van o"
gecontroleerd = 2026-10-14
datasets = ["p01hoinges"]
codes = { VT = "voltijd", DT = "deeltijd" }

[[kolomcorrectie]]
id = "k"
bron = "bron van k"
gecontroleerd = 2026-10-08
datasets = ["p04hogdipl"]
kolom = "DIPLOMAJAAR"
definitie = "Jaar van het diploma."

[[herkomst_is_vestiging]]
id = "h"
bron = "bron van h"
gecontroleerd = 2026-10-08
datasets = ["p01hoinges"]
melding = "Niet geschikt voor herkomst."

[herkomst_is_vestiging.voorbeeldvragen]
"Waar wonen ze?" = "Waar liggen de vestigingen?"

[[telregel]]
id = "t"
bron = "bron van t"
gecontroleerd = 2026-12-04
datasets = ["mbo_opleidingsaanbod"]
kolommen = ["ERKENDEOPLEIDINGSCODE"]
regel = "Een opleiding is één ERKENDEOPLEIDINGSCODE."
"""


def _laad(tmp_path, tekst: str) -> domeinregels.Domeinregels:
    pad = tmp_path / "domeinregels.toml"
    pad.write_text(tekst, encoding="utf-8")
    return domeinregels.laad(pad)


def _gewijzigd(oud: str, nieuw: str) -> str:
    assert oud in _GELDIG, f"{oud!r} staat niet in het testbestand"
    return _GELDIG.replace(oud, nieuw, 1)


# --- schema ---


def test_een_geldig_bestand_laadt(tmp_path):
    regels = _laad(tmp_path, _GELDIG)

    assert regels.sentinel.waarden == (-1,)
    assert dict(regels.opleidingsvorm.codes) == {"VT": "voltijd", "DT": "deeltijd"}
    assert regels.kolomcorrecties[0].datasets == ("p04hogdipl",)
    assert regels.kolomcorrecties[0].gecontroleerd == date(2026, 10, 8)
    assert dict(regels.herkomst_is_vestiging[0].voorbeeldvragen) == {"Waar wonen ze?": "Waar liggen de vestigingen?"}
    assert regels.telregels[0].kolommen == ("ERKENDEOPLEIDINGSCODE",)
    assert [r.id for r in regels.alle()] == ["s", "o", "k", "h", "t"]


def test_herschreven_voorbeeldvragen_zijn_optioneel(tmp_path):
    tekst = _gewijzigd(
        '\n[herkomst_is_vestiging.voorbeeldvragen]\n"Waar wonen ze?" = "Waar liggen de vestigingen?"\n', ""
    )

    assert dict(_laad(tmp_path, tekst).herkomst_is_vestiging[0].voorbeeldvragen) == {}


@pytest.mark.parametrize(
    ("oud", "nieuw", "melding"),
    [
        pytest.param(
            'bron = "bron van k"\n', "", r"regel 'k' \(kolomcorrectie\): 'bron' ontbreekt", id="bron-ontbreekt"
        ),
        pytest.param(
            'bron = "bron van k"', 'bron = "  "', r"regel 'k' \(kolomcorrectie\): 'bron' is leeg", id="bron-leeg"
        ),
        pytest.param('id = "k"\n', "", r"kolomcorrectie nr\. 1 \(zonder id\): 'id' ontbreekt", id="id-ontbreekt"),
        pytest.param(
            'id = "h"', 'id = "k"', r"regel 'k' \(herkomst_is_vestiging\): id 'k' staat ook bij", id="id-dubbel"
        ),
        pytest.param(
            'kolom = "DIPLOMAJAAR"', 'kollom = "DIPLOMAJAAR"', r"regel 'k'.*onbekende sleutel 'kollom'", id="typefout"
        ),
        pytest.param(
            "waarden = [-1]",
            'waarden = ["-1"]',
            r"regel 's'.*'waarden' element 1 moet een geheel getal",
            id="verkeerd-type",
        ),
        pytest.param("waarden = [-1]", "waarden = -1", r"regel 's'.*'waarden' moet een lijst", id="geen-lijst"),
        pytest.param("waarden = [-1]", "waarden = []", r"regel 's'.*'waarden' is een lege lijst", id="lege-lijst"),
        pytest.param(
            'regel = "Een opleiding is één ERKENDEOPLEIDINGSCODE."\n',
            "",
            r"regel 't' \(telregel\): 'regel' ontbreekt",
            id="telregel-zonder-regel",
        ),
        pytest.param(
            'kolommen = ["ERKENDEOPLEIDINGSCODE"]',
            "kolommen = []",
            r"regel 't'.*'kolommen' is een lege lijst",
            id="telregel-zonder-kolommen",
        ),
        pytest.param(
            'regel = "Een opleiding is één ERKENDEOPLEIDINGSCODE."',
            'regel = "Een opleiding\\nis één crebo."',
            r"regel 't'.*'regel' moet op één regel staan.*U\+000A",
            id="telregel-regeleinde",
        ),
        pytest.param(
            "gecontroleerd = 2026-10-08",
            'gecontroleerd = "2026-10-08"',
            r"regel 'k'.*'gecontroleerd' moet een datum",
            id="datum-als-tekst",
        ),
        pytest.param("[[kolomcorrectie]]", "[[kolomcorectie]]", r"onbekende regelsoort 'kolomcorectie'", id="soort"),
        pytest.param("[sentinel]", "[[sentinel]]", r"'sentinel' moet één regel zijn", id="sentinel-als-lijst"),
        pytest.param(
            "[[kolomcorrectie]]", "[kolomcorrectie]", r"'kolomcorrectie' moet een lijst", id="lijst-als-tabel"
        ),
        pytest.param("[[kolomcorrectie]]", "[[kolomcorrectie", r"geen geldige TOML", id="toml"),
        pytest.param(
            'codes = { VT = "voltijd", DT = "deeltijd" }',
            "codes = {}",
            r"regel 'o'.*'codes' is een lege tabel",
            id="lege-tabel",
        ),
        pytest.param(
            'codes = { VT = "voltijd", DT = "deeltijd" }',
            'codes = ["VT"]',
            r"regel 'o'.*'codes' moet een tabel zijn, niet lijst",
            id="geen-tabel",
        ),
    ],
)
def test_validatie_weigert(tmp_path, oud, nieuw, melding):
    with pytest.raises(DomeinregelFout, match=melding):
        _laad(tmp_path, _gewijzigd(oud, nieuw))


# Teksten die de tools doorgeven, komen ook in gegenereerde Python (snippet) en in CSV-notities: een
# regeleinde zou daar een opdracht of formulerij beginnen. Alleen `bron` mag over meer regels lopen.
@pytest.mark.parametrize(
    ("oud", "nieuw", "melding"),
    [
        pytest.param(
            'betekenis = "onderdrukte cel"',
            'betekenis = "onderdrukte cel\\nprint(1)  #"',
            r"regel 's'.*'betekenis' moet op één regel staan.*U\+000A",
            id="regeleinde",
        ),
        pytest.param(
            'definitie = "Jaar van het diploma."',
            'definitie = """Jaar van\nhet diploma."""',
            r"regel 'k'.*'definitie' moet op één regel staan.*U\+000A",
            id="meerregelige-string",
        ),
        pytest.param(
            'melding = "Niet geschikt voor herkomst."',
            'melding = "Niet geschikt\\r=1+1 voor herkomst."',
            r"regel 'h'.*'melding' moet op één regel staan.*U\+000D",
            id="carriage-return",
        ),
        pytest.param(
            'uitgezonderd_als_kolom_bevat = ["MUTATIE"]',
            'uitgezonderd_als_kolom_bevat = ["MUTATIE\\t"]',
            r"regel 's'.*'uitgezonderd_als_kolom_bevat' element 1 moet op één regel staan.*U\+0009",
            id="stuurteken-in-lijst",
        ),
        pytest.param('id = "k"', 'id = "k\\u202e"', r"'id' moet op één regel staan.*U\+202E", id="bidi-override-in-id"),
        pytest.param(
            'DT = "deeltijd"',
            'DT = "deel\\u2028tijd"',
            r"regel 'o'.*'codes' moet op één regel staan.*U\+2028",
            id="regelscheiding-in-tabel",
        ),
        pytest.param(
            '"Waar wonen ze?" =',
            '"Waar wonen\\u0000 ze?" =',
            r"regel 'h'.*'voorbeeldvragen' moet op één regel staan.*U\+0000",
            id="stuurteken-in-tabelsleutel",
        ),
    ],
)
def test_een_doorgegeven_tekst_staat_op_een_regel(tmp_path, oud, nieuw, melding):
    with pytest.raises(DomeinregelFout, match=melding):
        _laad(tmp_path, _gewijzigd(oud, nieuw))


def test_alleen_bron_mag_over_meer_regels_lopen(tmp_path):
    regels = _laad(tmp_path, _gewijzigd('bron = "bron van k"', 'bron = """\nPassage uit DUO.\nNagegaan in 2025.\n"""'))

    assert regels.kolomcorrecties[0].bron == "Passage uit DUO.\nNagegaan in 2025.\n"


def test_een_onmisbare_regelsoort_mag_niet_ontbreken(tmp_path):
    """Zonder [sentinel] zou -1 als telwaarde meetellen; geen standaardwaarde, een fout."""
    zonder_sentinel = _GELDIG[_GELDIG.index("[opleidingsvorm]") :]

    with pytest.raises(DomeinregelFout, match=r"regelsoort 'sentinel' ontbreekt"):
        _laad(tmp_path, zonder_sentinel)


def test_twee_correcties_op_dezelfde_kolom_worden_geweigerd(tmp_path):
    """Anders wint stil de laatste; de beheerder ziet de eerste niet meer terug."""
    tweede = '\n[[kolomcorrectie]]\nid = "k2"\nbron = "b"\ngecontroleerd = 2026-10-08\n'
    tweede += 'datasets = ["p04hogdipl"]\nkolom = "DIPLOMAJAAR"\ndefinitie = "Anders."\n'

    with pytest.raises(DomeinregelFout, match=r"regel 'k2'.*DIPLOMAJAAR van p04hogdipl.*regel 'k'"):
        _laad(tmp_path, _GELDIG + tweede)


def test_een_dataset_in_twee_herkomstregels_wordt_geweigerd(tmp_path):
    """Anders bepaalt de volgorde in het bestand welke melding de catalogus toont."""
    tweede = '\n[[herkomst_is_vestiging]]\nid = "h2"\nbron = "b"\ngecontroleerd = 2026-10-08\n'
    tweede += 'datasets = ["p02ho1ejrs", "p01hoinges"]\nmelding = "Anders."\n'

    with pytest.raises(DomeinregelFout, match=r"regel 'h2'.*dataset p01hoinges staat al in regel 'h'"):
        _laad(tmp_path, _GELDIG + tweede)


def test_een_dataset_in_twee_telregels_wordt_geweigerd(tmp_path):
    """Anders staan er twee eenheden voor één bestand in het Telling-blok."""
    tweede = '\n[[telregel]]\nid = "t2"\nbron = "b"\ngecontroleerd = 2026-12-04\n'
    tweede += 'datasets = ["mbo_opleidingsaanbod"]\nkolommen = ["NAAM"]\nregel = "Anders."\n'

    with pytest.raises(DomeinregelFout, match=r"regel 't2'.*mbo_opleidingsaanbod heeft al een telregel in regel 't'"):
        _laad(tmp_path, _GELDIG + tweede)


def test_een_regel_in_een_lijst_moet_een_tabel_zijn(tmp_path):
    begin, eind = _GELDIG.index("[[kolomcorrectie]]"), _GELDIG.index("[[herkomst_is_vestiging]]")
    tekst = 'kolomcorrectie = ["k"]\n' + _GELDIG[:begin] + _GELDIG[eind:]

    with pytest.raises(DomeinregelFout, match=r"kolomcorrectie nr\. 1: moet een tabel zijn, niet tekst"):
        _laad(tmp_path, tekst)


def test_een_ontbrekend_bestand_laadt_niet(tmp_path):
    with pytest.raises(DomeinregelFout, match="niet te lezen"):
        domeinregels.laad(tmp_path / "bestaat-niet.toml")


def test_een_bestand_dat_geen_utf8_is_laadt_niet(tmp_path):
    pad = tmp_path / "domeinregels.toml"
    pad.write_bytes(_GELDIG.replace("onderdrukte cel", "onderdr\xfckte cel").encode("latin-1"))

    with pytest.raises(DomeinregelFout, match=r"niet te lezen \(UnicodeDecodeError\)"):
        domeinregels.laad(pad)


# --- fail-closed ---


@pytest.fixture
def ongeldig_standaardbestand(tmp_path, monkeypatch):
    """Het standaardpad wijst naar een bestand waarin één regel geen bron heeft; de cache is ervoor en erna leeg."""
    pad = tmp_path / "domeinregels.toml"
    pad.write_text(_gewijzigd('bron = "bron van k"\n', ""), encoding="utf-8")
    monkeypatch.setattr(domeinregels, "PAD", pad)
    domeinregels.laad.cache_clear()
    yield
    domeinregels.laad.cache_clear()


def test_de_tools_lezen_geen_ongeldig_bestand(ongeldig_standaardbestand):
    with pytest.raises(DomeinregelFout, match="'bron' ontbreekt"):
        duo_meta.regels()


def test_core_sentinels_laadt_niet_met_een_ongeldig_bestand(ongeldig_standaardbestand, monkeypatch):
    """core.sentinels laadt de regels bij import: de app start niet, in plaats van -1 mee te tellen."""
    monkeypatch.delitem(sys.modules, "core.sentinels")

    with pytest.raises(DomeinregelFout, match="'bron' ontbreekt"):
        importlib.import_module("core.sentinels")


def test_tools_en_core_delen_een_cache():
    assert duo_meta.regels() is domeinregels.laad()


# --- contract en effect, per regel in het echte bestand ---


def _in_scope(dataset: str) -> dict:
    record = next((e for e in _rio_duo() if e.get("_ckan_id") == dataset), None)
    assert record, f"{dataset} staat niet in de gepinde catalogus binnen mbo/hbo/wo"
    return record


def _cbs_in_scope(dataset: str) -> dict | None:
    """Het CBS-record binnen mbo/hbo/wo met dit ID, in de spelling van de catalogus; None voor een ander ID."""
    return next((e for e in _cbs() if e.get("_cbs_id") == dataset), None)


def _beschrijving(record: dict) -> str:
    return str((record.get("_details") or {}).get("notes") or "")


def _contract_sentinel(regel: Sentinelregel) -> None:
    beschrijvingen = [_beschrijving(e) for e in _rio_duo() if e.get("leverancier") == "DUO"]
    for waarde in regel.waarden:
        passage = re.compile(rf"vervangen door\W*{re.escape(str(waarde))}(?!\d)")
        assert any(passage.search(t) for t in beschrijvingen), f"geen DUO-beschrijving noemt {waarde} als sentinel"
    # mask_sentinels vergelijkt met de kolomnaam in hoofdletters: een deel in kleine letters past nooit.
    assert all(deel == deel.upper() for deel in regel.uitgezonderd_als_kolom_bevat)


def _contract_kolomcorrectie(regel: Kolomcorrectie) -> None:
    for dataset in regel.datasets:
        kolommen = {k for per_bestand in _in_scope(dataset)["_kolommen"].values() for k in per_bestand}
        assert regel.kolom in kolommen, f"{regel.kolom} staat niet in _kolommen van {dataset}"


def _contract_herkomst(regel: HerkomstIsVestiging) -> None:
    catalogusvragen = set()
    for dataset in regel.datasets:
        _in_scope(dataset)
        catalogusvragen |= set(duo_meta.record(dataset).get("voorbeeldvragen") or [])
    weg = set(regel.voorbeeldvragen) - catalogusvragen
    assert not weg, f"te herschrijven vragen die de catalogus niet (meer) stelt: {sorted(weg)}"


def _contract_opleidingsvorm(regel: Opleidingsvormregel) -> None:
    # agent/labels.py en agent/report_definities.py zetten codes en woorden ongeëscaped in een regex.
    assert all(re.fullmatch(r"\w+", tekst) for paar in regel.codes.items() for tekst in paar), "alleen losse woorden"
    for dataset in regel.datasets:
        beschrijving = _beschrijving(_in_scope(dataset))
        assert "OPLEIDINGSVORM" in beschrijving, f"de beschrijving van {dataset} noemt OPLEIDINGSVORM niet"
        for code, vorm in regel.codes.items():
            assert re.search(rf"\b{re.escape(code)} {re.escape(vorm)}\b", beschrijving), f"{code} {vorm} in {dataset}"


def _contract_telregel(regel: Telregel) -> None:
    for dataset in regel.datasets:
        if (cbs := _cbs_in_scope(dataset)) is not None:
            # Een CBS-tabel (#1474): _kolommen is plat, met de dimensies en de meetwaarden als sleutel. Is de tabel
            # gearchiveerd, dan noemt de regel haar laatste periode: daar eindigt de reeks.
            kolommen = set(cbs["_kolommen"])
            if cbs.get("_archief"):
                assert cbs["_periode_waarden"][-1] in regel.regel, f"de regel noemt het einde van {dataset} niet"
        else:
            kolommen = {k for per_bestand in _in_scope(dataset)["_kolommen"].values() for k in per_bestand}
        assert set(regel.kolommen) <= kolommen, (
            f"{set(regel.kolommen) - kolommen} staat niet in _kolommen van {dataset}"
        )
    assert all(kolom in regel.regel for kolom in regel.kolommen), "de regel noemt elke kolom uit 'kolommen'"


def _contract_jaarkolom(regel: Jaarkolomregel) -> None:
    """Elk patroon past op kolommen van de gepinde catalogus, en de beschrijving noemt de peildatum."""
    for dataset in regel.datasets:
        record = _in_scope(dataset)
        # _kolommen is per bestand ({bestand: {kolom: …}}) of, bij één bestand, direct {kolom: …}.
        kolommen = set(record["_kolommen"]) | {
            k for per_bestand in record["_kolommen"].values() if isinstance(per_bestand, dict) for k in per_bestand
        }
        for patroon in regel.kolommen:
            passend = [k for k in kolommen if re.fullmatch(re.escape(patroon).replace("<j>", r"\d{4}"), k)]
            assert passend, f"geen kolom van {dataset} past op {patroon}"
            assert all(periode.jaar_in_kolom(k) == (regel.betekenis, int(k[-4:])) for k in passend)
        assert "peildatum 1 oktober" in _beschrijving(record), f"de beschrijving van {dataset} noemt de peildatum niet"


def _effect_sentinel(regel: Sentinelregel) -> None:
    rij = [10, *regel.waarden]
    df = pd.DataFrame({"AANTAL": rij} | {f"{deel}_AANTAL": rij for deel in regel.uitgezonderd_als_kolom_bevat})

    gemaskeerd, cellen = mask_sentinels(df)

    assert gemaskeerd["AANTAL"].isna().sum() == len(regel.waarden)
    for deel in regel.uitgezonderd_als_kolom_bevat:
        assert list(gemaskeerd[f"{deel}_AANTAL"]) == rij
    assert regel.betekenis in sentinel_notes(count_cells(cellen))[0]


def _effect_kolomcorrectie(regel: Kolomcorrectie) -> None:
    for dataset in regel.datasets:
        assert column_definitions([regel.kolom], dataset)[regel.kolom] == regel.definitie
        details = json.loads(dataset_details(dataset))
        assert details["_kolomdefinities"][regel.kolom].startswith(regel.definitie)


def _effect_herkomst(regel: HerkomstIsVestiging) -> None:
    for dataset in regel.datasets:
        assert json.loads(dataset_details(dataset))["niet_geschikt_voor"] == regel.melding
        treffer = next(h for h in treffers(search_catalog(dataset)) if h.get("_ckan_id") == dataset)
        assert treffer["niet_geschikt_voor"] == regel.melding
        vragen = _in_scope(dataset).get("voorbeeldvragen") or []
        for vraag in duo_meta.record(dataset).get("voorbeeldvragen") or []:
            if vraag in regel.voorbeeldvragen:
                assert vraag not in vragen
                assert regel.voorbeeldvragen[vraag] in vragen


def _effect_opleidingsvorm(regel: Opleidingsvormregel) -> None:
    for dataset in regel.datasets:
        definitie = column_definitions(["OPLEIDINGSVORM"], dataset)["OPLEIDINGSVORM"]
        labels = kolomlabel.waardelabels("OPLEIDINGSVORM", dataset)
        for code, vorm in regel.codes.items():
            assert f"{code} = {vorm}" in definitie
            assert labels[code] == vorm.capitalize()


def _effect_telregel(regel: Telregel) -> None:
    for dataset in regel.datasets:
        assert regel.regel in duo_meta.telregels(dataset)
        assert regel.regel in json.loads(dataset_details(dataset))["telregels"]


def _effect_jaarkolom(regel: Jaarkolomregel) -> None:
    for dataset in regel.datasets:
        assert regel.betekenis in duo_meta.jaarkolommen(dataset)
        assert regel.betekenis in json.loads(dataset_details(dataset))["jaarkolommen"]
    kolommen = [patroon.replace("<j>", "2025") for patroon in regel.kolommen]
    # Het Telling-blok krijgt de gebruikerszin met het jaar ingevuld, niet de betekenis voor het model (#1591).
    assert periode.jaarnoten(kolommen) == [periode.jaarzin(regel, 2025)]
    assert "<" not in periode.jaarzin(regel, 2025) and "2025" in periode.jaarzin(regel, 2025)
    # Met een peilmoment noemt de bronregel dat, met het nieuwste geladen kolomjaar ingevuld (#1593).
    for dataset in regel.datasets:
        verwacht = regel.peilmoment.replace("<j>", "2025") if regel.peilmoment else None
        assert periode.kolompeilmoment(dataset, periode.kolomjaar(dataset, kolommen)) == verwacht


_CONTRACT = {
    Sentinelregel: _contract_sentinel,
    Kolomcorrectie: _contract_kolomcorrectie,
    HerkomstIsVestiging: _contract_herkomst,
    Opleidingsvormregel: _contract_opleidingsvorm,
    Telregel: _contract_telregel,
    Jaarkolomregel: _contract_jaarkolom,
}
_EFFECT = {
    Sentinelregel: _effect_sentinel,
    Kolomcorrectie: _effect_kolomcorrectie,
    HerkomstIsVestiging: _effect_herkomst,
    Opleidingsvormregel: _effect_opleidingsvorm,
    Telregel: _effect_telregel,
    Jaarkolomregel: _effect_jaarkolom,
}
_REGELS = domeinregels.laad().alle()


def _controle(controles: dict, regel: Regel):
    if (controle := controles.get(type(regel))) is None:
        pytest.fail(f"geen test voor regelsoort {type(regel).__name__} (regel '{regel.id}')")
    return controle


@pytest.mark.parametrize("regel", _REGELS, ids=[r.id for r in _REGELS])
def test_contract(regel):
    """De regel verwijst naar wat de gepinde catalogus kent, en is niet in de toekomst gecontroleerd."""
    # Eén dag speling: de beheerder schrijft zijn eigen datum, CI kan in UTC nog op gisteren staan.
    assert regel.gecontroleerd <= date.today() + timedelta(days=1)
    _controle(_CONTRACT, regel)(regel)


@pytest.mark.parametrize("regel", _REGELS, ids=[r.id for r in _REGELS])
def test_effect(regel):
    """De regel is zichtbaar in de tools: column_definitions, dataset_details, search_catalog of mask_sentinels."""
    _controle(_EFFECT, regel)(regel)


def test_elke_regelsoort_heeft_regels_in_het_bestand():
    """Een regelsoort zonder regels test hier niets; dan hoort de soort ook niet in het schema."""
    assert {type(r) for r in _REGELS} == set(_CONTRACT) == set(_EFFECT)


_HERNOEMDE_KOLOM = """
[[kolomcorrectie]]
id = "test-hernoemde-kolom"
bron = "test"
gecontroleerd = 2026-10-14
datasets = ["p01hoinges"]
kolom = "PROVINCIE_NAAM_OUD"
definitie = "Een kolom die DUO heeft hernoemd."
"""


def test_een_correctie_op_een_hernoemde_kolom_valt_op(tmp_path):
    """Hernoemt DUO een kolom, dan past de correctie nergens meer en zou ze stil wegvallen."""
    regels = _laad(tmp_path, domeinregels.PAD.read_text(encoding="utf-8") + _HERNOEMDE_KOLOM)
    regel = next(r for r in regels.kolomcorrecties if r.id == "test-hernoemde-kolom")

    with pytest.raises(AssertionError, match="PROVINCIE_NAAM_OUD"):
        _contract_kolomcorrectie(regel)


# --- telregel voor CBS-tabellen (#1474) ---

_VSV_ARCHIEF = ("71291ned", "71292ned", "71293ned", "71294ned")


def _vsv_regel() -> Telregel:
    regels = [r for r in domeinregels.laad().telregels if set(_VSV_ARCHIEF) & set(r.datasets)]
    assert len(regels) == 1, "één telregel voor de vier vsv-archieftabellen"
    return regels[0]


def test_de_vsv_archieftabellen_hebben_een_telregel_over_het_einde_en_de_populatie():
    regel = _vsv_regel()
    assert set(regel.datasets) == set(_VSV_ARCHIEF)
    assert regel.gecontroleerd == date(2026, 12, 12)
    assert "2017/'18" in regel.regel and "geen nieuwe cijfers" in regel.regel
    assert "85368NED" in regel.regel and "andere populatie" in regel.regel


@pytest.mark.parametrize("tabel", _VSV_ARCHIEF)
def test_dataset_details_van_een_vsv_archieftabel_noemt_de_regel(tabel):
    details = json.loads(dataset_details(f"cbs:{tabel.upper()}"))
    assert details["telregels"] == [_vsv_regel().regel]


def test_dataset_details_van_een_andere_cbs_tabel_heeft_geen_telregel():
    assert "telregels" not in json.loads(dataset_details("85368NED"))


def test_get_cbs_data_geeft_de_telregel_mee_aan_het_telling_blok():
    """Zoals get_duo_data: de lading draagt de regel, het Telling-blok onder het antwoord toont hem."""
    from unittest.mock import patch

    from tools import store
    from tools.cbs import get_cbs_data

    rijen = [{"Onderwijssoort": "A025290", "Perioden": "2016SJ00", "AantalVsvErsOnderzoekspopulatie_2": 5000}]
    with patch("tools.cbs.data", return_value=rijen), patch("tools.cbs.definitions", return_value={}):
        result = json.loads(get_cbs_data("71291ned"))

    meta = store.meta(result["data_key"])
    assert meta is not None and meta.telregels == (_vsv_regel().regel,)
