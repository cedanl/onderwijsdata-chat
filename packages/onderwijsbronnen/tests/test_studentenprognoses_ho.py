"""duo.studentenprognoses_ho: de studentenprognoses hbo en wo per instelling (#1678), zonder netwerk.

De rijen hieronder zijn echte rijen uit tabblad `i` van `studentenprognoses-2026.xlsx` (opgehaald 14-12-2026), met de
celwaarden zoals DUO ze schrijft (tekst, ook de getallen): de Universiteit Utrecht (21PD) in 2025 (telling) en 2030
(prognose) en de Protestantse Theologische Universiteit (00DV) in 2024, met '<5'.
"""

from __future__ import annotations

import io

import httpx
import openpyxl
import pytest

import onderwijsbronnen
from onderwijsbronnen.duo import studentenprognoses_ho as sp

_KOP = list(sp.KOLOMMEN)
_UU_2025 = ("21PD", "Universiteit Utrecht", "2025", "realisatie", "37099", "13026", "6020", "6153", "24926", "12413",
            "9613", "15073")  # fmt: skip
_UU_2030 = ("21PD", "Universiteit Utrecht", "2030", "prognose", "34666.231", "12605.03", "6099.39497577932",
            "5802.41796652712", "22764.4180576936", "11973.9136388874", "8996.54382282644",
            "13695.7735382861")  # fmt: skip
_PTHU_2024 = ("00DV", "Protestantse Theologische Universiteit", "2024", "realisatie", "136", "46", "6", "<5", "127",
              "27", "18", "91")  # fmt: skip
_TOELICHTING = [
    (None, "Dit bestand bevat de HO instellingsprognoses van DUO informatieproducten", None),
    (None, "prognoseversie", 2026.1),
    (None, "Gebruikte Referentieraming", "RR2026"),
    (None, "Gebruikte eencijferbestand", "eencijfer ho 2025 definitief"),
    (None, "Gebruikte Primos", 2025),
]
_PAGINA = """
<tbody><tr>
 <td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/studentenprognoses-2026.xlsx"
 target="new" class="">Studentenprognoses 2026</a></span> (xlsx 9212kb)</td>
 <td >1 oktober 2025</td>
 <td >29 april 2026</td>
</tr></tbody>
"""
_BESTAND = sp.Bestand(2026, "https://duo.nl/open_onderwijsdata/images/studentenprognoses-2026.xlsx", "1 oktober 2025",
                      "29 april 2026")  # fmt: skip


def _xlsx(rijen=(_PTHU_2024, _UU_2025, _UU_2030), kop=_KOP, tabbladen=(sp.TOELICHTING, sp.TABBLAD)) -> bytes:
    boek = openpyxl.Workbook()
    boek.remove(boek.active)
    for naam in tabbladen:
        blad = boek.create_sheet(naam)
        if naam == sp.TOELICHTING:
            for rij in _TOELICHTING:
                blad.append(list(rij))
        elif naam == sp.TABBLAD:
            blad.append(list(kop))
            for rij in rijen:
                blad.append(list(rij))
    buffer = io.BytesIO()
    boek.save(buffer)
    return buffer.getvalue()


def _haler(antwoorden: dict[str, tuple[bytes, str]]):
    def haal(url: str) -> tuple[bytes, str]:
        if url not in antwoorden:
            raise httpx.ConnectError(f"geen antwoord voor {url}")
        return antwoorden[url]

    return haal


# --- de pagina ------------------------------------------------------------------------------------------------------


def test_de_pagina_geeft_de_editie_met_peil_en_publicatiedatum():
    assert sp.lees_index(_PAGINA) == _BESTAND
    assert _BESTAND.naam == sp.BEKEND_BESTAND
    assert sp.datum("29 april 2026") == "29-04-2026" and sp.iso("29 april 2026") == "2026-04-29"


def test_bij_meer_edities_telt_de_nieuwste_en_zonder_bestand_weigert_de_lezer():
    nieuwer = _PAGINA.replace("2026.xlsx", "2027.xlsx").replace("29 april 2026", "28 april 2027")
    assert sp.lees_index(_PAGINA + nieuwer).editie == 2027
    with pytest.raises(sp.StudentenprognosesOnbereikbaar, match="noemt geen bestand"):
        sp.lees_index("<html>geen prognoses</html>")


# --- de rijen -------------------------------------------------------------------------------------------------------


def test_telling_en_prognose_staan_er_zoals_de_bron_ze_aangeeft():
    p = sp.lees(_xlsx(), _BESTAND)
    assert (p.teljaren, p.prognosejaren) == ((2024, 2025), (2030,))
    telling, prognose = p.van("21pd")
    assert (telling.jaar, telling.soort, telling.waarde("ingeschrevenen_HO")) == (2025, sp.TELLING, 37099)
    assert (prognose.jaar, prognose.soort) == (2030, sp.PROGNOSE)
    # Een prognose blijft onafgerond: afronden doet de lezer van de cijfers (de chat: op hele personen).
    assert prognose.waarde("ingeschrevenen_HO") == pytest.approx(34666.231)
    assert prognose.waarde("instroom_HO") == pytest.approx(6099.39497577932)


def test_een_kleine_telling_is_onderdrukt_en_niet_nul():
    [pthu] = sp.lees(_xlsx(), _BESTAND).van("00DV")
    assert pthu.waarde("tweedejaars_HO") is None and pthu.waarde("instroom_HO") == 6


def test_de_toelichting_geeft_prognoseversie_en_referentieraming():
    p = sp.lees(_xlsx(), _BESTAND)
    assert (p.prognoseversie, p.referentieraming, p.eencijferbestand) == (
        "2026.1", "RR2026", "eencijfer ho 2025 definitief",
    )  # fmt: skip
    assert len(p.md5) == 32 and p.onbekende_tabbladen == ()


def test_de_tabel_heeft_een_kolom_telling_of_prognose_en_onderdrukt_als_min_een():
    df = sp.lees(_xlsx(), _BESTAND).dataframe()
    assert list(df.columns) == list(sp.KOLOMMEN.values())
    assert df.set_index("JAAR")["TELLING_OF_PROGNOSE"].to_dict() == {2024: "Telling", 2025: "Telling", 2030: "Prognose"}
    assert df.loc[df.INSTELLINGSCODE == "00DV", "TWEEDEJAARS_HO"].tolist() == [sp.ONDERDRUKT]
    bron = df.attrs["bron"]
    assert bron["dataset_id"] == sp.DATASET and bron["resource_id"] == sp.TABBLAD
    assert bron["url"] == _BESTAND.url and bron["last_modified"] == "2026-04-29"
    assert bron["peilmoment"] == "peildatum 1 oktober 2025, gepubliceerd 29-04-2026"
    assert (bron["prognoseversie"], bron["referentieraming"]) == ("2026.1", "RR2026")


def test_een_onbekend_extra_tabblad_wordt_gemeld_en_niet_gelezen():
    p = sp.lees(_xlsx(tabbladen=(sp.TOELICHTING, sp.TABBLAD, "i s t", "nieuw")), _BESTAND)
    assert p.onbekende_tabbladen == ("nieuw",)


@pytest.mark.parametrize(
    ("inhoud", "melding"),
    [
        (_xlsx(kop=[*_KOP[:4], "ingeschrevenen", *_KOP[5:]]), "kop"),
        (_xlsx(rijen=[(*_UU_2025[:3], "raming", *_UU_2025[4:])]), "status"),
        (_xlsx(rijen=[(*_UU_2025[:4], "n.v.t.", *_UU_2025[5:])]), "geen getal"),
        (_xlsx(rijen=[(*_UU_2030[:2], "2024", *_UU_2030[3:]), _UU_2025]), "door elkaar"),
        (_xlsx(rijen=[("XXXX", *_UU_2025[1:])]), "instellingscode"),
        (_xlsx(tabbladen=(sp.TOELICHTING,)), "ontbreekt"),
        (b"PK geen zip", "geen leesbaar"),
    ],
)
def test_een_afwijkend_bestand_is_een_fout_geen_gok(inhoud, melding):
    with pytest.raises(sp.StudentenprognosesAfwijkend, match=melding):
        sp.lees(inhoud, _BESTAND)


def test_laad_leest_de_pagina_en_het_bestand():
    haler = _haler({sp.INDEX: (_PAGINA.encode(), "text/html"), _BESTAND.url: (_xlsx(), "application/xlsx")})
    p = sp.laad(haler)
    assert p.bestand == _BESTAND and len(p.rijen) == 3


def test_laad_herkent_een_soft_404_en_een_http_fout():
    soft = _haler({sp.INDEX: (_PAGINA.encode(), "text/html"), _BESTAND.url: (b"<!DOCTYPE html>", "text/html")})
    with pytest.raises(sp.StudentenprognosesOnbereikbaar, match="soft 404"):
        sp.laad(soft)
    with pytest.raises(sp.StudentenprognosesOnbereikbaar):
        sp.laad(_haler({}))


def _transport(antwoorden: dict[str, httpx.Response], gevraagd: list[str]) -> httpx.MockTransport:
    def antwoord(request: httpx.Request) -> httpx.Response:
        gevraagd.append(str(request.url))
        return antwoorden.get(str(request.url), httpx.Response(404))

    return httpx.MockTransport(antwoord)


def test_haal_volgt_een_redirect_binnen_duo():
    gevraagd: list[str] = []
    transport = _transport(
        {
            _BESTAND.url: httpx.Response(301, headers={"location": "https://www.duo.nl/x.xlsx"}),
            "https://www.duo.nl/x.xlsx": httpx.Response(200, content=b"PK..", headers={"content-type": "application/x"}),
        },
        gevraagd,
    )
    assert sp.haal(_BESTAND.url, transport=transport) == (b"PK..", "application/x")
    assert gevraagd == [_BESTAND.url, "https://www.duo.nl/x.xlsx"]


@pytest.mark.parametrize("doel", ["https://elders.example/x.xlsx", "http://duo.nl/x.xlsx", "http://127.0.0.1/x"])
def test_haal_volgt_geen_redirect_buiten_duo_of_zonder_https(doel):
    gevraagd: list[str] = []
    transport = _transport({_BESTAND.url: httpx.Response(302, headers={"location": doel})}, gevraagd)
    with pytest.raises(sp.StudentenprognosesOnbereikbaar, match=r"niet naar https://duo\.nl"):
        sp.haal(_BESTAND.url, transport=transport)
    assert gevraagd == [_BESTAND.url]  # het doel van de redirect is nooit gevraagd


def test_haal_stopt_boven_de_grootte_van_een_prognosebestand(monkeypatch):
    monkeypatch.setattr(sp, "MAX_BYTES", 1000)
    gevraagd: list[str] = []
    transport = _transport({_BESTAND.url: httpx.Response(200, content=b"PK" + b"x" * 1000)}, gevraagd)
    with pytest.raises(sp.StudentenprognosesOnbereikbaar, match="groter dan"):
        sp.haal(_BESTAND.url, transport=transport)
    transport = _transport({_BESTAND.url: httpx.Response(200, content=b"PK" + b"x" * 998)}, gevraagd)
    assert len(sp.haal(_BESTAND.url, transport=transport)[0]) == 1000


# --- metadata (M1) en catalogus -------------------------------------------------------------------------------------


def test_de_metadata_in_de_module_is_compleet():
    assert sp.INDEX.startswith("https://duo.nl/open_onderwijsdata/hoger-onderwijs/")
    assert sp.LICENTIE.startswith("CC0") and "Jaarlijks" in sp.VERVERSING and "hbo en wo" in sp.SCOPE
    assert (sp.BEKENDE_PEILDATUM, sp.BEKENDE_PUBLICATIEDATUM) == ("1 oktober 2025", "29 april 2026")
    assert sp.BEKENDE_TELJAREN == tuple(range(2018, 2026)) and sp.BEKENDE_PROGNOSEJAREN == tuple(range(2026, 2040))
    assert set(sp.DEFINITIES) == set(sp.KOLOMMEN.values()) and all(v.strip() for v in sp.DEFINITIES.values())
    assert "<5" in sp.ONDERDRUKKINGSREGEL and "Referentieramingen van OCW" in sp.NOOT
    assert "geen telling" in sp.NOOT and "geen telling" in sp.ETIKET


def test_het_catalogusrecord_staat_buiten_ckan_bij_duo_met_de_metadata_van_de_module():
    [r] = [r for r in onderwijsbronnen.catalog(source="duo") if r.get("_ckan_id") == sp.DATASET]
    assert r["_buiten_ckan"] is True and r["onderwijstype"] == ["HO"]
    assert r["documentatie"]["url"] == sp.INDEX
    assert [b["url"] for b in r["_resources"]] == [f"{sp.BASIS}/open_onderwijsdata/images/{sp.BEKEND_BESTAND}"]
    assert r["_kolomdefinities"] == sp.DEFINITIES and list(r["_kolommen"]) == list(sp.KOLOMMEN.values())
    assert (r["_beperking"], r["_onderdrukking"], r["_licentie"]) == (sp.NOOT, sp.ONDERDRUKKINGSREGEL, sp.LICENTIE)
    assert {s["sleutel"] for s in r["_sleutels"]} == {"brin", "schooljaar"}
    tijd = r["_zoekkaart"]["tijd"]
    assert tijd["historie_prognose"] == "kolom TELLING_OF_PROGNOSE: historie 2018-2025, prognose 2026-2039"
    assert {"prognose", "verwachting", "raming"} <= set(r["tags"])


def test_de_broncontrole_van_ckan_meldt_het_bestand_niet_als_ontbrekend():
    """Het record staat buiten CKAN: rio:broncontrole vergelijkt alleen de CKAN-namen, dus het is nooit 'niet meer in
    CKAN' of 'nieuw' (de bron-ping duo-studentenprognoses-ho bewaakt de editie)."""
    import importlib.util
    from pathlib import Path

    pad = Path(__file__).resolve().parent.parent / "catalogus" / "rio" / "broncontrole.py"
    spec = importlib.util.spec_from_file_location("broncontrole_prognoses", pad)
    bc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bc)
    ids = bc._catalogus_ids()
    assert sp.DATASET not in ids and sp.DATASET not in bc.BEOORDEELDE_DUO_IDS
    pakketten = [{"name": i, "metadata_modified": None, "notes": "", "resources": []} for i in sorted(ids)]
    assert bc.meldingen_duo(None, bc.duo_inventaris(pakketten), ids) == []
