"""Het bronblok van een dashboard: per bron wat het dashboard echt laadde, met editie, peildatum en voorlopig (#904).

Eerder stonden de bronnen als vaste lijst in de frontend: zonder editie, zonder peildatum, en niet per se wat de
pagina gebruikte.
"""

from datetime import UTC, datetime

import onderwijsbronnen
import pytest
from onderwijsbronnen import duo

from core import actualiteit
from data import arbeidsmarkt, bronblok, vacatures_cbs
from data.dashboards import arbeidsmarktmatch, duo_bronnen, nationaal, regio, rendement
from tests import bestandskeuze_hulp
from tools import catalog, scopeprofiel

pytestmark = pytest.mark.usefixtures("duo_fixtures", "arbeidsmarkt_fixtures")

_HU = "Hogeschool Utrecht"
_MONDRIAAN = "ROC Mondriaan"
_NU = datetime(2026, 11, 5, 9, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def klok(monkeypatch):
    monkeypatch.setattr(actualiteit, "nu", lambda: _NU)


@pytest.fixture
def bronversie(monkeypatch):
    """De DUO-fixtures met de versie die riodata in df.attrs["bron"] zet (#717): resource-ID en last_modified."""
    fixtures = duo.load

    def load(dataset_id, resource=0, **kwargs):
        df = fixtures(dataset_id, resource, **kwargs)
        df.attrs["bron"] = {
            "dataset_id": dataset_id,
            "resource_id": f"{dataset_id}-r{resource}",
            "last_modified": "2026-04-08T03:04:43.123456",
            "md5": "0" * 32,
        }
        return df

    monkeypatch.setattr(duo, "load", load)


def _per_dataset(result: dict) -> dict[str, dict]:
    return {b["dataset"]: b for b in result["bronnen"]}


def test_de_arbeidsmarkt_noemt_de_duo_bestanden_cbs_en_roa_die_ze_laadde(bronversie):
    result = arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU)

    bronnen = _per_dataset(result)
    # p02ho1ejrs (eerstejaars) gebruikt de arbeidsmarkt niet: hij staat er niet in. De vacatures zijn sinds #1225 van
    # CBS (83599NED), niet meer van UWV.
    assert list(bronnen) == ["p01hoinges", "p04hogdipl", "83599NED", "ais2030"]
    assert [b["bron"] for b in result["bronnen"]] == ["DUO", "DUO", "CBS", "ROA"]

    dipl = bronnen["p04hogdipl"]
    # Dezelfde link als de bronregel in de chat en het rapport: de datasetpagina, niet het datasetsoverzicht.
    assert dipl["url"] == "https://onderwijsdata.duo.nl/datasets/p04hogdipl"
    assert dipl["titel"]  # de titel uit de catalogus, zoals de chat hem noemt
    # De bestanden die de bestandskeuze per instelling en jaar gebruikte (#1238), niet elk bestand dat ze laadde.
    assert dipl["bestanden"] == [
        {"resource": i, "resource_id": f"p04hogdipl-r{i}", "last_modified": "2026-04-08T03:04:43.123456"}
        for i in bestandskeuze_hulp.gebruikt("p04hogdipl")
    ]
    assert len(dipl["bestanden"]) >= 2
    assert dipl["last_modified"] == "2026-04-08T03:04:43.123456"
    assert dipl["peilmoment"] == "versie van 08-04-2026"  # de woorden van de bronregel in de chat (#717)
    assert dipl["peildatum"] == "1 oktober"
    assert dipl["voorlopig"] is False
    assert dipl["opgehaald_op"] == _NU.isoformat()


def test_cbs_noemt_tabel_link_licentie_kwartalen_en_voorlopig():
    cbs = _per_dataset(arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU))["83599NED"]

    assert cbs["bron"] == "CBS"
    assert cbs["titel"] == "Openstaande vacatures; SBI 2008, regio"
    assert cbs["url"] == "https://opendata.cbs.nl/#/CBS/nl/dataset/83599NED/table"
    assert cbs["licentie"] == "CC BY 4.0"
    assert cbs["peilmoment"] == "2026 3e kwartaal; gemiddelde 2025 4e kwartaal t/m 2026 3e kwartaal"
    # CBS noemt elk kwartaal vanaf 2022 voorlopig: de vier van het gemiddelde dus ook.
    assert cbs["voorlopig"] is True
    assert cbs["voorlopig_jaren"] == ["2025 4e kwartaal", "2026 1e kwartaal", "2026 2e kwartaal", "2026 3e kwartaal"]
    assert cbs["opgehaald_op"] == _NU.isoformat()


def test_het_bronblok_geeft_dezelfde_link_als_de_chat(bronversie):
    bronnen = _per_dataset(arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU))
    for dataset in ("p01hoinges", "p04hogdipl", "83599NED"):
        assert bronnen[dataset]["url"] == catalog.documentatie_url(dataset), dataset


def test_een_andere_bron_heeft_geen_licentie_in_het_bronblok(bronversie):
    bronnen = _per_dataset(arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU))
    assert "licentie" not in bronnen["p04hogdipl"]


def test_roa_draagt_de_editie_uit_de_data(monkeypatch):
    roa = arbeidsmarkt._roa()  # de bevroren snapshot van arbeidsmarkt_fixtures
    arbeidsmarkt._roa.cache_clear()
    # Een editie die de catalogus niet noemt: het schema van het geladen bestand gaat voor.
    roa.attrs["schema"] = {"editie": "2027"}
    monkeypatch.setattr("onderwijsbronnen.roa.load", lambda *a, **k: roa)

    result = _per_dataset(arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU))["ais2030"]

    assert result["titel"] == "AIS tot 2030"
    assert result["editie"] == "2027"
    assert result["sis"] == "SIS 2025"  # uit het thema van het bestand (#1091)
    assert result["versie"] == "v20260901"  # de kolom versie van het bestand
    assert result["peilmoment"] == "editie 2027, SIS 2025, versie v20260901"
    assert result["url"] == "https://doi.org/10.34894/DVQTOG"


def test_roa_zonder_editie_in_het_schema_noemt_de_editie_van_de_catalogus():
    roa = _per_dataset(arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU))["ais2030"]

    # De bevroren snapshot heeft geen schema: de editie is die van het bestand dat de app opvroeg (#1091).
    assert (roa["editie"], roa["sis"]) == (arbeidsmarkt.roa_bestand().editie, "SIS 2025") == ("2026", "SIS 2025")
    assert roa["peilmoment"] == "editie 2026, SIS 2025, versie v20260901"


def test_een_mbo_dashboard_noemt_geen_ho_bestanden_en_meldt_voorlopige_cijfers():
    # De ho-poging laadt p01hoinges om de naam te zoeken; daar komen de cijfers van een mbo-instelling niet uit.
    result = regio.load_dashboard_regio(_MONDRIAAN)

    bronnen = _per_dataset(result)
    assert not {"p01hoinges", "p02ho1ejrs", "p04hogdipl"} & set(bronnen)
    instroom = bronnen["instromende-mbo-studenten"]
    # De eerstejaars uit de bestanden "met soorten instroom", de hoofdgroepen uit dat van het laatste jaar (#934).
    assert sorted(b["resource"] for b in instroom["bestanden"]) == sorted(
        [*duo_bronnen._INSTROMENDE_MBO_HISTORISCH, duo_bronnen._INSTROMENDE_MBO_HOOFDGROEP]
    )
    assert instroom["voorlopig"] is True
    assert instroom["voorlopig_jaren"] == ["2025"]
    assert instroom["peildatum"] == "1 oktober van het studiejaar"
    # Zonder versie van riodata (een oudere riodata, een datastore-dump): geen peilmoment, geen fout.
    assert instroom["last_modified"] is None
    assert instroom["peilmoment"] is None


def test_een_cachetreffer_geeft_hetzelfde_bronblok(bronversie):
    eerste = regio.load_dashboard_regio(_MONDRIAAN)["bronnen"]

    assert regio.load_dashboard_regio(_MONDRIAAN)["bronnen"] == eerste


def test_een_bron_die_niet_laadde_staat_niet_als_gebruikt(monkeypatch):
    monkeypatch.setattr(vacatures_cbs, "_tabel", lambda: (_ for _ in ()).throw(ConnectionError("CBS")))

    result = arbeidsmarktmatch.load_dashboard_arbeidsmarktmatch(_HU)

    assert "83599NED" not in _per_dataset(result)
    assert {g["bron"] for g in result["niet_beschikbaar"]} == {"CBS"}


@pytest.mark.parametrize(
    ("lader", "verwacht"),
    [
        (nationaal.load_dashboard_nationaal, ["p01hoinges"]),
        # Hbo en wo krijgen geen rendement, alleen de reden: geen getal, dus geen bron (#898).
        (rendement.load_dashboard_rendement, []),
        # In de volgorde van laden: de regio laadt ROA vóór de vacatures van CBS.
        (regio.load_dashboard_regio, ["p01hoinges", "p02ho1ejrs", "p04hogdipl", "ais2030", "83599NED"]),
    ],
)
def test_elk_dashboard_noemt_de_bestanden_die_het_gebruikt(lader, verwacht):
    assert list(_per_dataset(lader(_HU))) == verwacht


def test_een_onbekende_instelling_heeft_geen_bronblok():
    result = regio.load_dashboard_regio("Hogeschool Nergenshuizen")

    assert result["gevonden"] is False
    assert "bronnen" not in result


def test_het_bronblok_leest_het_dataset_id_zoals_de_rest_van_de_chat():
    """#971: het bronblok had een derde lijst ID-velden (`_ckan_id`, `_roa_id`, `_skdb_id`), zonder SBB, RIO en de
    Inspectie; die kregen geen titel en geen link. Nu leest het `scopeprofiel.dataset_id`, de ene lijst van #967."""
    records = [*onderwijsbronnen.catalog(source="all"), *onderwijsbronnen.catalog(source="skdb")]

    assert set(bronblok._catalogus()) == {scopeprofiel.dataset_id(r) for r in records} - {None}
    assert bronblok._catalogus()["crebolijst"]["_sbb_id"] == "crebolijst"
