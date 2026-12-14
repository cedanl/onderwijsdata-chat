"""duo.herkomst: de herkomst van de eerstejaars mbo en ho (leerlingen- en studentenstromen), zonder netwerk.

De regels hieronder zijn echte regels uit de CSV's van DUO (opgehaald 14-12-2026), in hun eigen codering (cp1252, met
'Súdwest-Fryslân') en met CRLF: Windesheim (01VU) B Opleiding tot Verpleegkundige in Zwolle 2021, een rij met de
bestemming 'Niet onderscheiden', en Albeda (00GT) in Maassluis en Rotterdam 2024.
"""

from __future__ import annotations

import httpx
import pytest

import onderwijsbronnen
from onderwijsbronnen.duo import herkomst as hk

_URL = "https://duo.nl/open_onderwijsdata/images/"
_KOP_HO = (
    "Jaar;HO instellingscode;HO naam instelling;HO gemeentecode onderwijslocatie;HO gemeentenaam onderwijslocatie;"
    "Soort HO;HO opleidingscode;HO naam opleiding;Herkomst onderwijssoort;Herkomst instellingscode;Herkomst naam "
    "instelling;Herkomst gemeentecode onderwijslocatie;Herkomst gemeentenaam onderwijslocatie;Aantal\r\n"
)
_WZ = "2021;01VU;Christelijke Hogeschool Windesheim;0193;Zwolle;hbo;34560;B Opleiding tot Verpleegkundige;"
_HO_2021 = (
    _KOP_HO
    + _WZ + "havo-d regulier (direct);00JT;GSG Guido;0307;Amersfoort;1\r\n"
    + _WZ + "havo-d regulier (direct);00ML;Meridiaancollege RK SGM;0307;Amersfoort;3\r\n"
    + _WZ + "havo-d regulier (direct);00MP;De Noordgouw;0246;Heerde;4\r\n"
    + _WZ + "mbo-d regulier (direct);01AA;Landstede MBO;0193;Zwolle;6\r\n"
    + _WZ + "mbo-d regulier (direct);08PG;ROC Friese Poort;0090;Smallingerland;1\r\n"
    + _WZ + "mbo-d regulier (direct);08PG;ROC Friese Poort;1900;Súdwest-Fryslân;1\r\n"
    + _WZ + "mbo-d regulier (direct);XXXX;Niet onderscheiden;;;1\r\n"
    + _WZ + "vwo-d (indirect);;;;;2\r\n"
    + "2021;XXXX;Niet onderscheiden;;;hbo;30029;B International Business;mbo-d regulier (direct);XXXX;Niet onderscheiden;"
    ";;2\r\n"
).encode("cp1252")  # fmt: skip
_KOP_MBO = (
    "Jaar;MBO instellingscode;MBO naam instelling;MBO gemeentecode onderwijslocatie;MBO gemeentenaam onderwijslocatie;"
    "MBO niveau;MBO opleidingscode;MBO naam opleiding;MBO leerweg;Herkomst onderwijssoort;Herkomst instellingscode;"
    "Herkomst naam instelling;Herkomst gemeentecode onderwijslocatie;Herkomst gemeentenaam onderwijslocatie;Aantal\r\n"
)
_KOK = "2024;00GT;Albeda;0556;Maassluis;2;25180;Kok;bol;"
_MONTEUR = (
    "2024;00GT;Albeda;0599;Rotterdam;3;25736;Eerste monteur elektrotechnische installaties in de gebouwde omgeving;"
)
_MBO_2024 = (
    _KOP_MBO
    + _KOK + "vso;01UC;Yulius Onderwijs;0599;Rotterdam;1\r\n"
    + _KOK + "vso + mbo1-d;XXXX;Niet onderscheiden;;;1\r\n"
    + _KOK + "pro + mbo1-d;18VA;Praktijk College Spijkenisse;1930;Nissewaard;1\r\n"
    + _KOK + "vmbo-bb-d;01GX;Chr Lyceum Delft;0503;Delft;2\r\n"
    + _KOK + "vmbo-bb-d;14YD;Lentiz;1842;Midden-Delfland;1\r\n"
    + _KOK + "vmbo-bb-d;20CJ;Het College Vos;0622;Vlaardingen;1\r\n"
    + _MONTEUR + "bbl;hbo;;;;;1\r\n"
    + _MONTEUR + "bbl;indirect of onbekend;;;;;5\r\n"
    + _MONTEUR + "bbl;vmbo-kb-d;11ZH;Maerlant;1992;Voorne aan Zee;1\r\n"
).encode("cp1252")  # fmt: skip
_VO_SCHOLEN = ("GSG Guido", "Meridiaancollege", "Noordgouw", "00JT", "00ML", "00MP", "Amersfoort", "Heerde",
               "Yulius", "01UC", "Praktijk College", "18VA", "Chr Lyceum", "01GX", "Lentiz", "College Vos",
               "Maerlant", "11ZH", "Delft", "Nissewaard", "Vlaardingen", "Midden-Delfland", "Voorne")  # fmt: skip


def _bestand(bestemming: str, jaar: int, voorlopig: bool = False) -> hk.Bestand:
    naam = hk.BESTANDSNAMEN[bestemming].format(jaar=jaar)
    return hk.Bestand(bestemming, jaar, _URL + naam, f"1 oktober {jaar}", "26 maart 2026", voorlopig)


def _ho() -> hk.Herkomst:
    return hk.lees_csv(_HO_2021, _bestand(hk.HO, 2021))


def _mbo() -> hk.Herkomst:
    return hk.lees_csv(_MBO_2024, _bestand(hk.MBO, 2024))


# --- de indexpagina ---------------------------------------------------------------------------------------------------


def _rij(pad: str, tekst: str, peil: str, publicatie: str) -> str:
    return (
        f'<tr><td scope="row"><span class="file__title break-all"><a href="/open_onderwijsdata/images/{pad}" '
        f'target="new" class="">{tekst}</a></span> (csv 6682kb)</td>\n<td >{peil}</td>\n<td >{publicatie}</td></tr>\n'
    )


_PAGINA = (
    _rij(
        "bestemming-voortgezet-onderwijs-gediplomeerden-2025.csv", "Voorlopig - 2025", "1 oktober 2025", "26 maart 2026"
    )
    + _rij("herkomst-middelbaar-beroepsonderwijs-2025.csv", "Voorlopig - 2025", "1 oktober 2025", "26 maart 2026")
    + _rij("herkomst-middelbaar-beroepsonderwijs-2022.csv", "2022", "1 oktober 2022", "27 juni 2025")
    + _rij("herkomst-hoger-onderwijs-2025.csv", "Voorlopig -2025", "1 oktober 2025", "26 maart 2026")
    + _rij("herkomst-hoger-onderwijs-2024.csv", "2024", "1 oktober 2024", "26 maart 2026")
    + '<a href="/open_onderwijsdata/images/herkomst-ho.pdf">pdf</a>'
)


def test_de_index_kent_alleen_de_herkomstbestanden_met_datums_en_voorlopig():
    bestanden = hk.lees_index(_PAGINA)
    assert [(b.bestemming, b.jaar, b.voorlopig) for b in bestanden] == [
        ("ho", 2024, False), ("ho", 2025, True), ("mbo", 2022, False), ("mbo", 2025, True)
    ]  # fmt: skip
    ho_2025 = bestanden[1]
    assert (
        ho_2025.url == _URL + "herkomst-hoger-onderwijs-2025.csv"
        and ho_2025.naam == "herkomst-hoger-onderwijs-2025.csv"
    )
    assert (ho_2025.peildatum, ho_2025.publicatiedatum) == ("1 oktober 2025", "26 maart 2026")
    assert hk.datum(ho_2025.publicatiedatum) == "26-03-2026"
    # De bestemming van vo-gediplomeerden staat op dezelfde pagina maar wordt nooit gelezen.
    assert not any("bestemming" in b.naam for b in bestanden)


def test_een_pagina_zonder_herkomstbestand_is_onbereikbaar():
    with pytest.raises(hk.HerkomstOnbereikbaar):
        hk.lees_index("<html>onderhoud</html>")


def test_kies_neemt_zonder_jaar_het_nieuwste_en_weigert_een_onbekend_jaar():
    bestanden = hk.lees_index(_PAGINA)
    assert hk.kies(bestanden, hk.MBO).jaar == 2025
    assert hk.kies(bestanden, hk.HO, 2024).jaar == 2024
    with pytest.raises(KeyError):
        hk.kies(bestanden, hk.HO, 2019)
    with pytest.raises(ValueError):
        hk.kies(bestanden, "vo")


# --- de rijen ---------------------------------------------------------------------------------------------------------


def test_ho_rijen_met_bestemming_herkomst_gemeente_en_aantal():
    data = _ho()
    [landstede] = [r for r in data.rijen if r.herkomstinstelling.code == "01AA"]
    assert (landstede.bestemming.code, landstede.bestemming.naam, landstede.bestemming.gemeente) == (
        "01VU", "Christelijke Hogeschool Windesheim", "Zwolle"
    )  # fmt: skip
    assert (landstede.soort, landstede.opleidingscode, landstede.opleiding) == (
        "hbo", "34560", "B Opleiding tot Verpleegkundige"
    )  # fmt: skip
    assert (landstede.herkomst, landstede.groep, landstede.aantal) == ("mbo-d regulier (direct)", hk.MBO, 6)
    assert (landstede.herkomstinstelling.naam, landstede.herkomstinstelling.gemeente) == ("Landstede MBO", "Zwolle")
    # cp1252: de gemeentenaam met accenten komt goed door.
    assert "Súdwest-Fryslân" in {r.herkomstinstelling.gemeente for r in data.rijen}
    # Een kleine groep staat als getal (stromenregel): 1 is een gewoon aantal.
    assert min(r.aantal for r in data.rijen) == 1


def test_niet_onderscheiden_blijft_een_markering_zonder_code_of_naam():
    data = _ho()
    [verborgen] = [r for r in data.rijen_van(["01VU"]) if r.herkomstinstelling.niet_onderscheiden]
    assert verborgen.herkomstinstelling.code is None and verborgen.herkomstinstelling.naam is None
    assert verborgen.herkomstinstelling.label == hk.NIET_ONDERSCHEIDEN.code == "niet onderscheiden"
    assert verborgen.aantal == 1
    [bestemming] = data.niet_onderscheiden_bestemming(["30029"])
    assert bestemming.bestemming.niet_onderscheiden and bestemming.bestemming.code is None
    assert data.niet_onderscheiden_bestemming(["34560"]) == []
    assert "XXXX" in hk.ONDERDRUKKINGSREGEL and "ondergrens" in hk.ONDERDRUKKINGSREGEL


def test_een_vo_herkomst_verliest_haar_school_en_telt_per_onderwijssoort():
    """AC3: van een rij met herkomst uit het vo blijven alleen soort en aantal; de rijen gaan per bestemming en soort op
    in één rij. Geen vo-schoolnaam, -code of -gemeente komt uit de lezer, ook niet in de repr van de data."""
    for data in (_ho(), _mbo()):
        tekst = repr(data)
        assert not [s for s in _VO_SCHOLEN if s in tekst], data.bestemming
        for r in data.rijen:
            if r.vo:
                assert r.herkomstinstelling == hk.ZONDER
    ho = {(r.herkomst, r.aantal, r.bronrijen) for r in _ho().rijen if r.vo}
    assert ho == {("havo-d regulier (direct)", 8, 3), ("vwo-d (indirect)", 2, 1)}
    mbo = {(r.opleidingscode, r.herkomst, r.aantal, r.bronrijen) for r in _mbo().rijen if r.vo}
    assert mbo == {
        ("25180", "vso", 1, 1), ("25180", "vso + mbo1-d", 1, 1), ("25180", "pro + mbo1-d", 1, 1),
        ("25180", "vmbo-bb-d", 4, 3), ("25736", "vmbo-kb-d", 1, 1),
    }  # fmt: skip


def test_mbo_rijen_hebben_niveau_en_leerweg_en_een_herkomst_zonder_instelling():
    data = _mbo()
    [hbo] = [r for r in data.rijen if r.herkomst == "hbo"]
    assert (hbo.niveau, hbo.leerweg, hbo.groep, hbo.aantal) == ("3", "bbl", hk.HO, 1)
    assert hbo.herkomstinstelling == hk.ZONDER and hbo.bestemming.gemeente == "Rotterdam"
    assert {r.groep for r in data.rijen} == {hk.VO, hk.HO, hk.OVERIG}
    assert sum(r.aantal for r in data.rijen) == 1 + 1 + 1 + 2 + 1 + 1 + 1 + 5 + 1  # alle negen regels


def test_rijen_van_filtert_op_instelling_en_opleiding():
    data = _ho()
    assert {r.opleidingscode for r in data.rijen_van(["01vu"])} == {"34560"}
    assert data.rijen_van(opleidingscodes=["30029"])[0].bestemming.niet_onderscheiden
    assert data.rijen_van(["25DW"]) == []
    assert len(data.rijen_van()) == len(data.rijen)


def test_elke_onderwijssoort_heeft_een_groep_en_vo_soorten_zijn_vo():
    assert set(hk.HERKOMSTGROEPEN) == {hk.MBO, hk.HO}
    for groepen in hk.HERKOMSTGROEPEN.values():
        assert set(groepen.values()) <= {hk.MBO, hk.HO, hk.VO, hk.OVERIG}
        for soort, groep in groepen.items():
            if soort.startswith(("havo", "vwo", "vmbo", "vso", "pro", "vavo", "brugjaar", "internat. ")):
                assert groep == hk.VO, soort


# --- afwijkingen: weigeren in plaats van gokken ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("inhoud", "melding"),
    [
        (b"", "leeg bestand"),
        (_KOP_HO.replace("Aantal", "Totaal").encode(), "onbekende kolommen"),
        (_KOP_HO.replace(";Soort HO", "").encode(), "ontbreken"),
        ((_KOP_HO + _WZ + "basisonderwijs;;;;;3\r\n").encode("cp1252"), "onbekende herkomst"),
        ((_KOP_HO + _WZ + "onbekend;;;;;<5\r\n").encode("cp1252"), "geen aantal"),
        ((_KOP_HO + _WZ.replace("2021", "2020", 1) + "onbekend;;;;;3\r\n").encode("cp1252"), "jaar"),
        ((_KOP_HO + _WZ + "mbo-d regulier (direct);ROC;Landstede;0193;Zwolle;3\r\n").encode("cp1252"),
         "geen instellingscode"),
        ((_KOP_HO + _WZ + "onbekend;;;;3\r\n").encode("cp1252"), "cellen"),
    ],
)  # fmt: skip
def test_een_afwijkend_bestand_is_een_fout(inhoud, melding):
    with pytest.raises(hk.HerkomstAfwijkend, match=melding):
        hk.lees_csv(inhoud, _bestand(hk.HO, 2021))


# --- laden ------------------------------------------------------------------------------------------------------------


def _haler(antwoorden: dict[str, tuple[bytes, str]]):
    gevraagd: list[str] = []

    def haler(url: str) -> tuple[bytes, str]:
        gevraagd.append(url)
        return antwoorden[url]

    haler.gevraagd = gevraagd  # type: ignore[attr-defined]
    return haler


def test_laad_haalt_de_index_en_alleen_het_gevraagde_bestand():
    haler = _haler({
        hk.INDEX: (_PAGINA.encode(), "text/html"),
        _URL + "herkomst-hoger-onderwijs-2025.csv": (_HO_2021.replace(b"2021;", b"2025;"), "text/csv"),
    })  # fmt: skip
    data = hk.laad(hk.HO, haler=haler)
    assert data.jaar == 2025 and data.bestand.voorlopig and data.bestemming == hk.HO
    assert haler.gevraagd == [hk.INDEX, _URL + "herkomst-hoger-onderwijs-2025.csv"]


def test_laad_herkent_een_soft_404_en_een_http_fout():
    soft = _haler({
        hk.INDEX: (_PAGINA.encode(), "text/html"),
        _URL + "herkomst-middelbaar-beroepsonderwijs-2025.csv": (b"<!DOCTYPE html><html>", "text/html"),
    })  # fmt: skip
    with pytest.raises(hk.HerkomstOnbereikbaar, match="soft 404"):
        hk.laad(hk.MBO, haler=soft)

    def kapot(url: str) -> tuple[bytes, str]:
        raise httpx.ConnectTimeout("te laat")

    with pytest.raises(hk.HerkomstOnbereikbaar):
        hk.laad(hk.MBO, haler=kapot)


# --- metadata (M1) en catalogus --------------------------------------------------------------------------------------


def test_de_metadata_in_de_module_is_compleet():
    assert hk.INDEX.startswith("https://duo.nl/open_onderwijsdata/") and hk.PEILDATUM == "1 oktober"
    assert set(hk.SCOPE) == {hk.MBO, hk.HO} and "hbo en wo" in hk.SCOPE[hk.HO]
    assert set(hk.DEFINITIES) == {"cohort_mbo", "cohort_ho", "herkomst", "aantal", "jaar"}
    assert all(v.strip() for v in hk.DEFINITIES.values())
    assert "stromenregel" in hk.ONDERDRUKKINGSREGEL and "vo-school" in hk.VO_REGEL
    assert "Jaarlijks" in hk.VERVERSING and hk.BEKEND_VOORLOPIG == (2025,)


def test_het_catalogusrecord_staat_buiten_ckan_bij_duo():
    [record] = [r for r in onderwijsbronnen.catalog(source="duo") if r.get("_ckan_id") == "herkomst-studenten"]
    assert record["_buiten_ckan"] is True and record["onderwijstype"] == ["MBO", "HBO", "WO"]
    assert record["documentatie"]["url"] == hk.INDEX
    assert any("vo-scholen" in n.lower() for n in record["niet_geschikt_voor"])
