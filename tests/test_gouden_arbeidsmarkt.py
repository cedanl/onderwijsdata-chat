"""Gouden tests voor get_uwv_vacatures en get_roa_benchmark op bevroren bronnen (#870).

De bronnen zijn op 02-11-2026 via riodata opgehaald met `scripts/gouden_testfixtures.py`, ROA (editie 2026) opnieuw op
24-11-2026 (#1091; zie `tests/fixtures/gouden/bronnen.json`); de fixture `gouden` zet ze klaar en sluit het netwerk af. De verwachte waarden
zijn met pandas op de bevroren bestanden nagerekend, buiten de tools om; de berekening staat bij elke test.
"""

import json
from datetime import UTC, datetime

import pytest

from agent.terugval import met_terugval
from core import actualiteit
from tools.arbeidsmarkt import get_roa_benchmark, get_uwv_vacatures

pytestmark = pytest.mark.usefixtures("gouden")

# Bron: UWV Open Match (riodata uwv.load("latest", rec_type="Vacature"), bevroren stand van 16-05-2023), opgehaald
# 02-11-2026, gefilterd op PROVINCIE Flevoland. Nagerekend met pandas:
#   u = pd.read_csv(gz); u.AANTAL.sum() → 5848; u.BEROEPENCLUSTER.nunique() → 301
#   u.groupby("BEROEPENCLUSTER").AANTAL.sum().nlargest(4)
#     Chauffeurs goederenvervoer 423, Magazijnmedewerkers 353, Monteurs werktuigbouw 225, Productiemedewerkers 204
#   gemeente Almere: u[u.GEMEENTE == "Almere"].AANTAL.sum() → 2573; 241 clusters
#     Chauffeurs goederenvervoer 164, Magazijnmedewerkers 142, Klantenservice- en callcentermedewerkers 106,
#     Monteurs werktuigbouw 94


def test_uwv_vacatures_in_een_provincie():
    uit = json.loads(get_uwv_vacatures("Flevoland"))

    assert (uit["provincie"], uit["peildatum"], uit["totaal_vacatures"]) == ("Flevoland", "2023-05-16", 5848)
    assert list(uit["clusters"].items())[:4] == [
        ("Chauffeurs goederenvervoer", 423),
        ("Magazijnmedewerkers", 353),
        ("Monteurs werktuigbouw", 225),
        ("Productiemedewerkers", 204),
    ]
    assert uit["clusters_getoond"] == "de 15 grootste van 301 beroepenclusters"


def test_uwv_vacatures_noemen_de_ouderdom_van_de_peildatum(monkeypatch):
    # #1219: 16-05-2023 is op 25-11-2026 42 hele maanden oud (3 jaar, 6 maanden en 9 dagen), meer dan de grens van 12.
    monkeypatch.setattr(actualiteit, "nu", lambda: datetime(2026, 11, 25, tzinfo=UTC))

    uit = json.loads(get_uwv_vacatures("Flevoland"))

    assert (uit["peildatum"], uit["peildatum_ouderdom_maanden"], uit["verouderd"]) == ("2023-05-16", 42, True)
    assert uit["ouderdom_toelichting"].startswith("De peildatum is ruim 3 jaar oud")


def test_uwv_vacatures_in_een_gemeente():
    uit = json.loads(get_uwv_vacatures("Flevoland", gemeente="Almere"))

    assert (uit["gemeente"], uit["totaal_vacatures"]) == ("Almere", 2573)
    assert list(uit["clusters"].items())[:4] == [
        ("Chauffeurs goederenvervoer", 164),
        ("Magazijnmedewerkers", 142),
        ("Klantenservice- en callcentermedewerkers", 106),
        ("Monteurs werktuigbouw", 94),
    ]
    assert uit["clusters_getoond"] == "de 15 grootste van 241 beroepenclusters"


# Bron: ROA AIS 2030, editie 2026 (onderwijsbronnen roa.load("ais2030", "arbeidsmarkt_editie2026"), versie v20260901,
# thema's "Schoolverlatersinformatie (SIS 2025)" en "Risicoindicatoren en arbeidsmarktprognoses tot 2030,
# actualisering"), opgehaald 24-11-2026 (#1091; daarvoor editie 2025), gefilterd op regionaam Nederland,
# aggregatieniveau "opleidingsniveau (ONR2019)" en de indicatoren van de tool.
# Nagelezen met pandas: r = pd.read_csv(gz); r.pivot_table(index="detailniveau", columns="onderwerp",
# values=["perc", "aantal"]) en de kolom typering:
#                   werkloosheid  vast dienstverband  buiten vakrichting  baanopeningen  instroom  ITA 2030
#   Mbo2                       5                  78                  50         103900    130800  matig
#   Mbo3                       2                  84                  37         141300    168300  matig
#   Mbo4                       3                  80                  34         335200    358700  redelijk
#   Bachelor                   5                  62                  26         452700    533700  redelijk
#   Master, doctor             4                  49                  24         348600    285200  goed
_SIS = {
    "Mbo2": (5, 78, 50),
    "Mbo3": (2, 84, 37),
    "Mbo4": (3, 80, 34),
    "Bachelor": (5, 62, 26),
    "Master, doctor": (4, 49, 24),
}
_PROGNOSE = {
    "Mbo2": (103900, 130800, "matig"),
    "Mbo3": (141300, 168300, "matig"),
    "Mbo4": (335200, 358700, "redelijk"),
    "Bachelor": (452700, 533700, "redelijk"),  # editie 2025: matig
    "Master, doctor": (348600, 285200, "goed"),
}


def test_roa_benchmark_landelijk_per_opleidingsniveau():
    uit = json.loads(get_roa_benchmark())

    assert (uit["regio"], uit["versie"], uit["editie"], uit["sis"]) == ("Nederland", "v20260901", "2026", "SIS 2025")
    assert {
        niveau: tuple(w[i]["perc"] for i in ("werkloosheid", "vast dienstverband", "buiten de vakrichting"))
        for niveau, w in uit["schoolverlaters"].items()
    } == _SIS
    assert {
        niveau: (
            w["verwachte baanopeningen tot 2030"]["aantal"],
            w["verwachte instroom van schoolverlaters tot 2030"]["aantal"],
            w["ITA toekomstige arbeidsmarktsituatie in 2030"]["typering"],
        )
        for niveau, w in uit["prognose_tot_2030"].items()
    } == _PROGNOSE
    assert "ho_opleiding" not in uit  # zonder onderdeel blijft het mbo/hbo/wo-overzicht zoals het was


# ── #745: de opleidingen van de RUG en de arbeidsmarkt in de regio ───────────────────────────────────────────────────
# Dezelfde bron, nu ook de ho-categorieën (sector, subsector, type) in Nederland, Groningen en provincie Groningen
# (`ROA_HO_REGIOS` in scripts/gouden_testfixtures.py). Nagerekend met pandas op het bevroren bestand:
#   r[r.detailniveau == naam].pivot_table(index=["regionaam", "aggregatieniveau"], columns="onderwerp",
#                                         values=["perc", "aantal", "typering"], aggfunc="first")
#   Groningen, ITA 2030: Bachelor matig, Master, doctor redelijk; Master - journalistiek, gedrag en maatschappij
#                        matig; Master - economie en recht redelijk; Bachelor - economie en recht matig
#   Nederland (werkloosheid, vast dienstverband, buiten de vakrichting in %; baanopeningen tot 2030; ITA 2030):
#     Master - journalistiek, gedrag en maatschappij   6  39  30   35400  matig
#     Master - psychologie (type)                       5  41  20   15200  matig
#     Master - recht (type)                             7  52  19   28300  redelijk
#     Bachelor - recht (type)                           3  55  26    7200  slecht
#   Opleidingstypen staan er alleen voor Nederland: geen rij voor Groningen.
_ITA = "ITA toekomstige arbeidsmarktsituatie in 2030"
_GM = "Master - journalistiek, gedrag en maatschappij"


def _sis(blok: dict, naam: str) -> tuple:
    w = blok["schoolverlaters"][naam]
    return tuple(w[i]["perc"] for i in ("werkloosheid", "vast dienstverband", "buiten de vakrichting"))


def test_rug_gedrag_en_maatschappij_in_groningen_krijgt_de_mastersubsector_regionaal():
    uit = json.loads(get_roa_benchmark(regio="Groningen", onderdeel="GEDRAG_EN_MAATSCHAPPIJ"))

    # Het niveau: alleen ho, de prognose voor Groningen, de schoolverlaters landelijk.
    assert set(uit["prognose_tot_2030"]) == {"Bachelor", "Master, doctor"}
    assert uit["prognose_tot_2030"]["Master, doctor"][_ITA]["typering"] == "redelijk"
    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Groningen"}
    ho = uit["ho_opleiding"]
    assert ho["koppeling"]["Master, doctor"]["subsector"] == _GM
    assert set(ho["koppeling"]["Bachelor"]) == {"ongekoppeld"}
    # De subsector: de prognose van Groningen, de schoolverlaters van Nederland.
    assert ho["categorie"]["prognose_tot_2030"][_GM][_ITA]["typering"] == "matig"
    assert ho["categorie"]["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Groningen"}
    assert _sis(ho["categorie"], _GM) == (6, 39, 30)


def test_rug_opleidingstypen_zijn_landelijk_en_de_tool_zegt_dat():
    ho = json.loads(get_roa_benchmark(regio="Groningen", onderdeel="GEDRAG_EN_MAATSCHAPPIJ"))["ho_opleiding"]

    typen = ho["opleidingstype"]
    assert list(typen["prognose_tot_2030"]) == [
        "Master - communicatie en journalistiek",
        "Master - psychologie",
        "Master - sociale en maatschappijwetenschappen",
    ]
    assert typen["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Nederland"}
    assert _sis(typen, "Master - psychologie") == (5, 41, 20)
    assert typen["prognose_tot_2030"]["Master - psychologie"]["verwachte baanopeningen tot 2030"]["aantal"] == 15200
    meldingen = " ".join(ho["meldingen"])
    assert "Opleidingstype alleen landelijk" in meldingen and "niet voor Groningen" in meldingen
    assert "GEDRAG_EN_MAATSCHAPPIJ is voor Bachelor niet aan een ROA-categorie te koppelen" in meldingen
    assert "niet naar hbo en wo" in meldingen
    assert "UWV legt bij vacatures geen opleidingsniveau vast" in meldingen


def test_rug_recht_krijgt_het_opleidingstype_recht_en_niet_de_hele_subsector():
    ho = json.loads(get_roa_benchmark(regio="Groningen", onderdeel="RECHT"))["ho_opleiding"]

    # De ITA-typering per categorie; sinds #1613 staan de percentages van de werkgelegenheid ernaast.
    assert {naam: w[_ITA] for naam, w in ho["categorie"]["prognose_tot_2030"].items()} == {
        "Bachelor - economie en recht": {"typering": "matig"},
        "Master - economie en recht": {"typering": "redelijk"},
    }
    assert set(ho["opleidingstype"]["prognose_tot_2030"]) == {"Bachelor - recht", "Master - recht"}
    assert _sis(ho["opleidingstype"], "Master - recht") == (7, 52, 19)
    assert _sis(ho["opleidingstype"], "Bachelor - recht") == (3, 55, 26)
    assert ho["opleidingstype"]["prognose_tot_2030"]["Master - recht"][_ITA]["typering"] == "redelijk"
    assert not any("onderverdeling" in m for m in ho["meldingen"])


def test_rug_natuur_is_niet_te_koppelen_en_houdt_alleen_het_niveau():
    uit = json.loads(get_roa_benchmark(regio="Groningen", onderdeel="NATUUR"))

    ho = uit["ho_opleiding"]
    assert set(ho["koppeling"]["Bachelor"]) == set(ho["koppeling"]["Master, doctor"]) == {"ongekoppeld"}
    assert "categorie" not in ho and "opleidingstype" not in ho
    assert sum("NATUUR is voor" in m for m in ho["meldingen"]) == 2
    assert uit["prognose_tot_2030"]["Bachelor"][_ITA]["typering"] == "matig"


def test_landelijk_onderdeel_zonder_melding_over_de_regio():
    ho = json.loads(get_roa_benchmark(onderdeel="Gedrag en maatschappij"))["ho_opleiding"]

    assert ho["onderdeel"] == "GEDRAG_EN_MAATSCHAPPIJ"
    assert ho["categorie"]["prognose_tot_2030"][_GM]["verwachte baanopeningen tot 2030"]["aantal"] == 35400
    assert not any("alleen landelijk" in m for m in ho["meldingen"])


def test_tabel_meetwaarden_recept_en_snippet_dragen_de_ho_cijfers(monkeypatch):
    from onderwijsbronnen import roa

    from agent.meetwaarden import meetwaarden
    from data import arbeidsmarkt
    from tools import snippet, store

    resultaat = get_roa_benchmark(regio="Groningen", onderdeel="GEDRAG_EN_MAATSCHAPPIJ")
    key = json.loads(resultaat)["data_key"]

    assert key == "roa:groningen:gedrag-en-maatschappij"
    tabel = store.get(key)
    rijen = {(r["REGIO"], r["OPLEIDING"], r["INDICATOR"]): r for r in tabel.to_dict("records")}
    assert rijen[("Groningen", _GM, _ITA)]["TYPERING"] == "matig"
    assert rijen[("Nederland", "Master - psychologie", "werkloosheid")]["PERCENTAGE"] == 5
    psychologie = [w for w in meetwaarden(resultaat) if "Opleiding: Master - psychologie" in w.selectie]
    assert psychologie and {w.selectie[1] for w in psychologie} == {"Regio: Nederland"}
    known = store.meta(key)
    assert known is not None and known.laad == (
        "get_roa_benchmark",
        {"regio": "Groningen", "onderdeel": "GEDRAG_EN_MAATSCHAPPIJ"},
    )

    # De snippet haalt dezelfde categorieën uit het ROA-bestand (hier: de bevroren rijen), zonder de app.
    monkeypatch.setattr(roa, "load", lambda *a, **k: arbeidsmarkt._roa())
    ruimte: dict = {}
    exec("\n".join(snippet._laadregels(key)), ruimte)
    assert set(ruimte["df"]["detailniveau"]) == set(tabel["OPLEIDING"])


def test_uwv_bij_een_ho_onderdeel_zegt_dat_vacatures_geen_opleidingsniveau_hebben():
    uit = json.loads(get_uwv_vacatures("Flevoland", sector="GEDRAG_EN_MAATSCHAPPIJ"))

    assert uit["opleidingsniveau"].startswith("onbekend: UWV legt bij vacatures geen opleidingsniveau vast")


def test_rug_gedrag_en_maatschappij_in_groningen_krijgt_een_regio_regel_per_laag():
    """De Regio-regel onder het antwoord (#1391): de schoolverlaters landelijk, de prognose per opleidingstype
    landelijk, de prognose per niveau en subsector voor Groningen; geen zin die de prognose zonder laag landelijk noemt."""
    resultaat = get_roa_benchmark(onderdeel="GEDRAG_EN_MAATSCHAPPIJ", regio="Groningen")

    tekst = met_terugval("De arbeidsmarkt voor gedrag en maatschappij in Groningen is redelijk.", [resultaat])

    regel = tekst.split("\n\n")[-1]
    assert regel == (
        "**Regio:** ROA heeft voor Groningen geen cijfers voor schoolverlaters (SIS 2025) per niveau, subsector en "
        "opleidingstype, en voor prognose tot 2030 per opleidingstype; daar staan de landelijke cijfers. ROA publiceert "
        "opleidingstypen niet per regio. Wel voor Groningen: prognose tot 2030 per niveau en subsector."
    )
    assert tekst.count("**Regio:**") == 1
    # De oude blokzin zei zonder laag dat de prognose voor Groningen landelijk is.
    assert "geen cijfers voor schoolverlaters (SIS 2025) en prognose tot 2030;" not in tekst


# ── #1500: ROA voor het mbo per subsector en opleidingstype ───────────────────────────────────────────────────────────
# Dezelfde bron, nu ook elke Mbo2-4-categorie (sector, subsector, type) in Nederland en Rijnmond (`ROA_MBO_REGIO` in
# scripts/gouden_testfixtures.py), opnieuw gefilterd op 09-12-2026 uit dezelfde versie v20260901. Nagelezen met pandas:
#   r[r.detailniveau == naam][["regionaam", "aggregatieniveau", "onderwerp", "perc", "aantal", "typering"]]
#   Mbo4 - verpleegkunde en medische ondersteuning (alleen type, alleen Nederland):
#     werkloosheid 1, vast dienstverband 87, buiten de vakrichting 16; baanopeningen 30700, instroom 31500, ITA redelijk
#   Mbo4 - handel, ondernemerschap, transport en logistiek (subsector): Nederland baanopeningen 29500, instroom 32100,
#     ITA redelijk; Rijnmond alleen ITA slecht (instroom staat er zonder waarde, schoolverlaters niet)
#   Mbo3 - economie en administratie is subsector én type, met dezelfde landelijke cijfers (4, 67, 57; 4700, 3600, goed);
#     Rijnmond: subsector ITA matig, geen type
_VERPLEEG = "Mbo4 - verpleegkunde en medische ondersteuning"
_LOGISTIEK = "Mbo4 - handel, ondernemerschap, transport en logistiek"
_BAAN = "verwachte baanopeningen tot 2030"
_INSTROOM = "verwachte instroom van schoolverlaters tot 2030"


def test_mbo_opleidingstype_landelijk():
    uit = json.loads(get_roa_benchmark(sector=_VERPLEEG))

    prognose = uit["prognose_tot_2030"][_VERPLEEG]
    assert (prognose[_ITA]["typering"], prognose[_BAAN]["aantal"], prognose[_INSTROOM]["aantal"]) == (
        "redelijk",
        30700,
        31500,
    )
    assert _sis(uit, _VERPLEEG) == (1, 87, 16)
    assert (uit["regio"], uit["editie"]) == ("Nederland", "2026")
    assert "meldingen" not in uit and "herkomst" not in uit


def test_mbo_subsector_per_regio():
    uit = json.loads(get_roa_benchmark(sector=_LOGISTIEK, regio="Rijnmond"))

    assert uit["prognose_tot_2030"][_LOGISTIEK][_ITA] == {"typering": "slecht"}
    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Rijnmond"}
    assert _sis(uit, _LOGISTIEK) == (3, 76, 57)  # landelijk: ROA heeft schoolverlaters niet per regio
    assert "meldingen" not in uit


def test_mbo_opleidingstype_met_regio_is_landelijk_en_de_tool_zegt_dat():
    uit = json.loads(get_roa_benchmark(sector=_VERPLEEG, regio="Rijnmond"))

    assert uit["herkomst"] == {"schoolverlaters": "Nederland", "prognose_tot_2030": "Nederland"}
    assert uit["prognose_tot_2030"][_VERPLEEG][_BAAN]["aantal"] == 30700
    (melding,) = uit["meldingen"]
    assert melding.startswith("Opleidingstype alleen landelijk") and "niet voor Rijnmond" in melding
    assert uit["terugval"].endswith("ROA publiceert opleidingstypen niet per regio.")


def test_mbo_naam_in_twee_lagen_landelijk_het_type_regionaal_de_subsector():
    """'Mbo3 - economie en administratie' is subsector en type, met dezelfde cijfers: landelijk wint de fijnste laag
    (type), met een regio de fijnste die ROA per regio heeft (subsector), zodat de regionale prognose niet wegvalt."""
    naam = "Mbo3 - economie en administratie"
    landelijk = json.loads(get_roa_benchmark(sector=naam))
    regionaal = json.loads(get_roa_benchmark(sector=naam, regio="Rijnmond"))

    assert landelijk["prognose_tot_2030"][naam][_ITA]["typering"] == "goed"
    assert landelijk["prognose_tot_2030"][naam][_BAAN]["typering"] == "erg laag"  # die typering heeft alleen het type
    assert set(regionaal["prognose_tot_2030"]) == {naam}
    assert regionaal["prognose_tot_2030"][naam][_ITA] == {"typering": "matig"}
    assert regionaal["herkomst"]["prognose_tot_2030"] == "Rijnmond"
    assert "meldingen" not in regionaal


def test_mbo_onbekende_naam_noemt_sectoren_subsectoren_en_typen():
    uit = get_roa_benchmark(sector="Mbo4 - bestaat niet")

    with pytest.raises(json.JSONDecodeError):
        json.loads(uit)
    assert "'Mbo4 - bestaat niet' is onbekend" in uit
    for naam in ("Mbo4 - zorg en dienstverlening", _LOGISTIEK, _VERPLEEG, "Mbo2 - techniek en ict", "Mbo3 - horeca"):
        assert naam in uit
    assert "subsectoren" in uit and "opleidingstypen" in uit
    assert "Master - techniek en ict" in uit


@pytest.mark.parametrize(
    "naam",
    ["Havo, vwo", "Vmbo-b/k, mbo1 - techniek en ict", "Basisonderwijs", "Mbo1 - techniek en ict", "Master - recht"],
)
def test_namen_buiten_het_profiel_en_ho_typen_blijven_onbekend(naam):
    assert "is onbekend" in get_roa_benchmark(sector=naam)


def test_ho_sector_werkt_zoals_voorheen():
    uit = json.loads(get_roa_benchmark(sector="Master - techniek en ict"))

    assert set(uit["prognose_tot_2030"]) == {"Master - techniek en ict"}
    assert uit["data_key"] == "roa:nederland:master-techniek-en-ict"


def test_mbo_sector_en_onderdeel_samen_blijft_een_fout():
    assert get_roa_benchmark(sector=_VERPLEEG, onderdeel="RECHT") == (
        "Kies een ROA-opleidingssector of een DUO-onderdeel, niet beide."
    )


def test_mbo_subsector_en_type_dragen_key_args_tabel_en_snippet(monkeypatch):
    from onderwijsbronnen import roa

    from data import arbeidsmarkt
    from tools import snippet, store

    type_ = json.loads(get_roa_benchmark(sector=_VERPLEEG, regio="Rijnmond"))
    sub = json.loads(get_roa_benchmark(sector=_LOGISTIEK, regio="Rijnmond"))

    assert type_["data_key"] == "roa:rijnmond:mbo4-verpleegkunde-en-medische-ondersteuning"
    assert sub["data_key"] == "roa:rijnmond:mbo4-handel-ondernemerschap-transport-en-logistiek"
    for uit, naam in ((type_, _VERPLEEG), (sub, _LOGISTIEK)):
        known = store.meta(uit["data_key"])
        assert known is not None and known.laad == ("get_roa_benchmark", {"sector": naam, "regio": "Rijnmond"})
        tabel = store.get(uit["data_key"])
        assert set(tabel["OPLEIDING"]) == {naam}
    rijen = {(r["REGIO"], r["INDICATOR"]): r for r in store.get(sub["data_key"]).to_dict("records")}
    assert rijen[("Rijnmond", _ITA)]["TYPERING"] == "slecht"
    assert set(store.get(type_["data_key"])["REGIO"]) == {"Nederland"}

    # De snippet leest de categorie in dezelfde laag als de tool.
    monkeypatch.setattr(roa, "load", lambda *a, **k: arbeidsmarkt._roa())
    for uit in (type_, sub):
        ruimte: dict = {}
        exec("\n".join(snippet._laadregels(uit["data_key"])), ruimte)
        assert len(ruimte["df"]) and set(ruimte["df"]["detailniveau"]) == set(store.get(uit["data_key"])["OPLEIDING"])


# ── #1612: een mbo-type en een mbo-subsector in dezelfde regio krijgen één Regio-regel per laag ─────────────────────────
# Op "Wat is het arbeidsmarktperspectief tot 2030 voor mbo-4 Pedagogisch werk en voor mbo-4 Sociaal werk in de regio
# Rijnmond?" las het model het type (alleen landelijk) en de subsector gezondheidszorg en welzijn (prognose ook voor
# Rijnmond). De twee `terugval`-zinnen naast elkaar zeiden eerst dat de prognose voor Rijnmond landelijk is, en daarna
# niets meer over de prognose; de schoolverlaterszin stond er twee keer.
_PEDAGOGISCH = "Mbo4 - pedagogisch werk"
_ZORG_WELZIJN = "Mbo4 - gezondheidszorg en welzijn"


def test_mbo_type_en_subsector_in_rijnmond_krijgen_een_regio_regel_per_laag():
    uit = [
        get_roa_benchmark(sector=_PEDAGOGISCH, regio="Rijnmond"),
        get_roa_benchmark(sector=_ZORG_WELZIJN, regio="Rijnmond"),
    ]
    # De oude blokzinnen, zoals het model ze kan overschrijven: die vallen weg.
    blokzinnen = [json.loads(u)["terugval"] for u in uit]

    tekst = met_terugval(f"De arbeidsmarkt voor zorg en welzijn in Rijnmond is matig. {blokzinnen[0]}", uit)

    assert tekst.count("**Regio:**") == 1
    regel = tekst.split("\n\n")[-1]
    assert regel == (
        "**Regio:** ROA heeft voor Rijnmond geen cijfers voor schoolverlaters (SIS 2025) per subsector en "
        "opleidingstype, en voor prognose tot 2030 per opleidingstype; daar staan de landelijke cijfers. ROA publiceert "
        "opleidingstypen niet per regio. Wel voor Rijnmond: prognose tot 2030 per subsector."
    )
    zinnen = [z.strip() for z in regel.removeprefix("**Regio:**").split(".") if z.strip()]
    assert len(zinnen) == len(set(zinnen)), "geen zin twee keer"
    assert not any(z in tekst for z in blokzinnen)


def test_mbo_type_alleen_houdt_de_zin_van_de_tool():
    """Eén mbo-resultaat in de regio: de zin van de tool, zoals voorheen."""
    uit = get_roa_benchmark(sector=_PEDAGOGISCH, regio="Rijnmond")

    regel = met_terugval("Antwoord.", [uit]).split("\n\n")[-1]

    assert regel == f"**Regio:** {json.loads(uit)['terugval']}"


# ── #1613: de regionale prognose met de percentages van ROA ─────────────────────────────────────────────────────────────
# Dezelfde bron, nu met de uitbreidings- en vervangingsvraag en de kolommen totaal6jrperc en gemjaarlijksperc
# (`ROA_KOLOMMEN` in scripts/gouden_testfixtures.py, ververst 13-12-2026 uit hetzelfde bestand v20260901). Nagelezen met
# pandas:
#   r[(r.regionaam == "Rijnmond") & (r.detailniveau == _LOGISTIEK)][["onderwerp", "totaal6jrperc", "gemjaarlijksperc"]]
#     uitbreidingsvraag 1 / 0,2; vervangingsvraag 14 / 2,2; instroom van schoolverlaters 34 / 5; ITA slecht
#   Nederland, dezelfde subsector: uitbreidingsvraag 1900 (1 / 0,2), vervangingsvraag 27500 (18 / 2,8)
_UITBREIDING = "verwachte uitbreidingsvraag tot 2030"
_VERVANGING = "verwachte vervangingsvraag tot 2030"
_TOT_2030 = "perc_werkgelegenheid_tot_2030"
_PER_JAAR = "perc_werkgelegenheid_per_jaar"


def test_mbo_subsector_in_rijnmond_geeft_de_percentages_van_de_werkgelegenheid():
    uit = json.loads(get_roa_benchmark(sector=_LOGISTIEK, regio="Rijnmond"))

    prognose = uit["prognose_tot_2030"][_LOGISTIEK]
    assert prognose[_INSTROOM] == {_TOT_2030: 34, _PER_JAAR: 5}
    assert prognose[_UITBREIDING] == {_TOT_2030: 1, _PER_JAAR: 0.2}
    assert prognose[_VERVANGING] == {_TOT_2030: 14, _PER_JAAR: 2.2}
    assert prognose[_ITA] == {"typering": "slecht"}
    assert uit["herkomst"]["prognose_tot_2030"] == "Rijnmond"
    assert uit["eenheden"][_TOT_2030] == "% van de werkgelegenheid tot 2030"
    assert uit["eenheden"][_PER_JAAR] == "% van de werkgelegenheid per jaar"


def test_mbo_subsector_landelijk_houdt_de_aantallen_naast_de_percentages():
    uit = json.loads(get_roa_benchmark(sector=_LOGISTIEK))

    prognose = uit["prognose_tot_2030"][_LOGISTIEK]
    assert prognose[_UITBREIDING] == {"aantal": 1900, _TOT_2030: 1, _PER_JAAR: 0.2}
    assert prognose[_VERVANGING] == {"aantal": 27500, _TOT_2030: 18, _PER_JAAR: 2.8}
    assert prognose[_BAAN]["aantal"] == 29500


def test_de_percentages_staan_in_de_tabel_en_krijgen_hun_eenheid_in_de_citatie():
    from agent.meetwaarden import meetwaarden
    from tools import store

    resultaat = get_roa_benchmark(sector=_LOGISTIEK, regio="Rijnmond")
    uit = json.loads(resultaat)

    rijen = {r["INDICATOR"]: r for r in store.get(uit["data_key"]).to_dict("records") if r["REGIO"] == "Rijnmond"}
    assert (rijen[_INSTROOM]["PERC_WERKGELEGENHEID_TOT_2030"], rijen[_INSTROOM]["PERC_WERKGELEGENHEID_PER_JAAR"]) == (
        34,
        5,
    )
    assert rijen[_VERVANGING]["PERC_WERKGELEGENHEID_TOT_2030"] == 14
    waarden = {(w.maat, w.eenheid) for w in meetwaarden(resultaat, "get_roa_benchmark") if "34" in w.cijfers}
    assert (_INSTROOM, "% van de werkgelegenheid tot 2030") in waarden
