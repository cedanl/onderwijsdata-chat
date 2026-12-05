"""De systeemprompt vraagt om kern eerst en koppen of lijsten bij een lang antwoord (#618)."""

import re
from pathlib import Path

_PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "system.md").read_text(encoding="utf-8")


def _sectie(kop: str) -> str:
    """De tekst onder een `## `- of `### `-kop, tot de volgende kop van gelijk of hoger niveau."""
    niveau = re.search(rf"^(#+) {re.escape(kop)}\s*$", _PROMPT, flags=re.MULTILINE)
    assert niveau, kop
    rest = _PROMPT[niveau.end() :]
    volgende = re.search(rf"^#{{1,{len(niveau.group(1))}}} ", rest, flags=re.MULTILINE)
    return rest[: volgende.start()] if volgende else rest


def test_een_lang_antwoord_begint_met_de_kern_en_krijgt_koppen_of_een_lijst():
    stijl = _sectie("Toon en stijl")
    regel = next(r for r in stijl.splitlines() if "kern" in r)

    assert "drie of meer onderdelen" in regel and "600 tekens" in regel
    assert "één of twee zinnen" in regel
    assert "`###`-kop" in regel and "lijst" in regel


def test_een_kort_antwoord_blijft_een_alinea_zonder_kop():
    regel = next(r for r in _sectie("Toon en stijl").splitlines() if "kern" in r)

    assert "blijft één alinea zonder kop" in regel


def test_de_getalregels_gelden_ook_in_koppen_en_lijsten():
    regel = next(r for r in _sectie("Toon en stijl").splitlines() if "kern" in r)

    assert "elk getal" in regel and "uit de data" in regel


def test_de_onderzoeksvraag_staat_bij_een_lang_antwoord_na_de_kern():
    tekst = _sectie("Onderzoeksvraag formalisering")

    assert "eerst de kern" in tekst
    assert "**Onderzoeksvraag:**" in tekst


def test_de_kop_van_de_onderzoeksvraag_volgt_de_antwoordtaal():
    """Een Engels antwoord krijgt de Engelse kop, een Nederlands de Nederlandse (#1466)."""
    tekst = _sectie("Onderzoeksvraag formalisering")
    [regel] = [r for r in tekst.splitlines() if "**Research question:**" in r]

    assert "Engels" in regel and "**Onderzoeksvraag:**" in regel


def test_de_onderzoeksvraag_is_geen_citaatblok():
    """Een `>`-regel midden in het antwoord blijft een citaatblok; alleen een eerste blok wordt omgezet (#405)."""
    regels = [r for r in _sectie("Onderzoeksvraag formalisering").splitlines() if "Onderzoeksvraag:" in r]

    assert regels and not any(r.lstrip().startswith(">") for r in regels)


# --- Scopevragen via het formulier van het model (#1318) ----------------------------------------------------------

_SCOPESTAP = "Stap 1 — Scope bepalen via `formulier_voorleggen`"


def test_de_prompt_noemt_clarify_scope_niet_meer_en_wel_formulier_voorleggen():
    """Zolang beide tools bestaan, stuurt de prompt scopevragen naar `formulier_voorleggen`."""
    assert "clarify_scope" not in _PROMPT
    assert "formulier_voorleggen" in _sectie(_SCOPESTAP)


def test_de_scopestap_houdt_zijn_regels_voor_de_nieuwe_tool():
    stap = _sectie(_SCOPESTAP)

    assert "`formulier_voorleggen` tool — NOOIT als platte tekst" in stap
    assert "Roep `formulier_voorleggen` direct aan als eerste actie" in stap and "geen inleidende tekst" in stap
    assert "één formulier" in stap
    assert '"Instroom: …"' in stap and "vraag er niet opnieuw naar" in stap
    assert "Herhaal nooit een vraag die de gebruiker al beantwoordde" in stap
    assert "aanname" in stap


def test_hoogstens_vier_vragen_in_een_formulier_zoals_de_tool_toestaat():
    from agent.formulier import MAX_VRAGEN

    stap = _sectie(_SCOPESTAP)
    regel = next(r for r in stap.splitlines() if "Maximaal" in r)
    assert f"Maximaal {MAX_VRAGEN} vragen in één formulier" in regel
    assert "drie" not in regel and "kaarten" not in regel
    assert "derde antwoord" not in stap


def test_na_een_formulier_van_de_app_vraagt_het_model_niets_meer():
    stap = " ".join(_sectie(_SCOPESTAP).split())
    assert "zelf met een formulier" in stap
    na = stap.split("zelf met een formulier", 1)[1].split(")", 1)[0]
    assert "vraag dan niets meer" in na and "aanname" in na


def test_meer_studies_vaag_thema_bronkeuze_en_needs_clarification_wijzen_naar_formulier_voorleggen():
    regels = _PROMPT.splitlines()
    for begin in ("**Meer studies of instellingen:**", "**Een vaag thema zonder maat**", "- **`needs_clarification`**"):
        regel = next(r for r in regels if r.startswith(begin))
        assert "formulier_voorleggen" in regel, begin
    assert "formulier_voorleggen" in _sectie("Stap 2 — Bronkeuze (alleen als nodig)")


def test_een_toolmelding_met_een_andere_tool_wijst_naar_formulier_voorleggen():
    """Toolmeldingen in code noemen de oude tool nog tot de opruimjob; de prompt zegt dat de nieuwe bedoeld is."""
    regel = next(r for r in _sectie(_SCOPESTAP).splitlines() if "toolmelding" in r)
    assert "andere" in regel and "formulier_voorleggen" in regel


# --- Geen vaste dimensielijst meer in de scopestap (#1310) ------------------------------------------------------------


def test_de_scopestap_heeft_geen_vaste_dimensielijst_meer():
    """Het model kiest zelf wat het vraagt; de vijf vaste dimensies met voorbeeldopties zijn weg."""
    stap = _sectie(_SCOPESTAP)

    for woord in ("Tijdsperiode", "Geografisch niveau", "Onderwijs-/opleidingsniveau", "Doel van de analyse"):
        assert woord.lower() not in _PROMPT.lower(), woord
    assert "**Uitsplitsing**" not in _PROMPT
    assert not re.search(r"^\d+\. \*\*", stap, flags=re.MULTILINE)


def test_een_redelijke_default_is_geen_reden_meer_om_niet_te_vragen():
    assert "redelijke default" not in _PROMPT
    assert "default volstaat" not in _PROMPT


def test_verduidelijken_gaat_via_het_formulier_en_wat_openblijft_staat_onder_het_uitgangspunt():
    stap = " ".join(_sectie(_SCOPESTAP).split())

    assert "Verduidelijken doe je alleen met `formulier_voorleggen`" in stap
    regel = stap.split("Verduidelijken doe je alleen met `formulier_voorleggen`", 1)[1].split("**Sla over**", 1)[0]
    assert "openstaat" in regel and "aanname" in regel and "Uitgangspunt" in regel


def test_de_scopestap_houdt_de_vaste_regels_zonder_lijst():
    stap = " ".join(_sectie(_SCOPESTAP).split())

    assert "2 tot 4 klikbare antwoordopties" in stap
    assert "Na het antwoord op het formulier stel je geen scopevraag meer" in stap
    assert "de gebruiker al expliciet benoemde" in stap and "het gebruikersprofiel al bepaalt" in stap
    for uitzondering in (
        "cataloguszoekopdracht",
        "definitievraag",
        "3 of meer dimensies",
        "herhaling",
        "gewoon te beginnen",
    ):
        assert uitzondering in stap, uitzondering


# --- Sector en definitie in hetzelfde formulier (#1327, #1329, #1333) --------------------------------------------------------


def _verduidelijkregel() -> str:
    """De tekst tussen "Verduidelijken doe je alleen met …" en "**Sla over**" in de scopestap, op één regel."""
    stap = " ".join(_sectie(_SCOPESTAP).split())
    start = "Verduidelijken doe je alleen met `formulier_voorleggen`"
    assert start in stap and "**Sla over**" in stap
    return stap.split(start, 1)[1].split("**Sla over**", 1)[0]


def test_een_maat_over_meerdere_sectoren_vraagt_de_sector_in_het_formulier():
    """Bij "het rendement van onze instelling" vraagt het model de sector, tenzij vraag of profiel die vastleggen.

    "Niveau" is eenduidig (#1333): hbo, wo of mbo heet de sector, niveau 2, 3 of 4 het mbo-niveau."""
    regel = _verduidelijkregel()

    assert "de sector (hbo, wo of mbo)" in regel
    assert "niveau" not in regel.lower()
    for maat in ("rendement", "uitval", "instroom", "doorstroom"):
        assert maat in regel, maat
    assert "in het formulier" in regel
    assert "tenzij de gebruiker het noemde of het profiel het bepaalt" in regel


def test_de_sectorregel_laat_de_vaste_formulierregels_staan():
    stap = " ".join(_sectie(_SCOPESTAP).split())

    assert "**Maximaal 4 vragen in één formulier, en één formulier per vraag.**" in stap
    assert "zet de beste keuze als aanbevolen optie" in stap
    assert "Uitgangspunt" in _verduidelijkregel()
    for woord in ("Tijdsperiode", "Geografisch niveau", "Onderwijs-/opleidingsniveau", "Doel van de analyse"):
        assert woord.lower() not in _PROMPT.lower(), woord
    assert not re.search(r"^\d+\. \*\*", _sectie(_SCOPESTAP), flags=re.MULTILINE)


def test_een_maat_met_meer_definities_vraagt_de_definitie_in_hetzelfde_formulier():
    """Rendement is het ho-rendement na 4, 5 of 7 jaar of het mbo-diplomaresultaat, de definities die de catalogus
    (agent/telprofielen) kent: de definitie komt bij de sector, niet in een tweede formulier. Geen definitie die de app
    niet kan laden, zoals de doorstroom naar jaar 2 (#1333)."""
    regel = _verduidelijkregel()

    assert "definitie" in regel
    assert "na 4, 5 of 7 jaar, landelijk" in regel and "diplomaresultaat per instelling" in regel
    assert "doorstroom naar jaar 2" not in regel and "diplomarendement" not in regel and "per opleiding" not in regel
    assert "in hetzelfde formulier als de sector" in regel and "nooit in een tweede formulier" in regel
    assert "de definitie al noemde" in regel


def test_de_regel_is_een_vangnet_voor_een_vraag_zonder_formulier_van_de_app():
    """Een rendementsvraag die een profiel herkent, krijgt het formulier uit code; de regel geldt voor de rest (#1333)."""
    assert _verduidelijkregel().count("Kreeg de vraag geen formulier van de app") == 1


def test_bij_te_veel_open_punten_gaat_de_sector_voor_de_definitie():
    regel = _verduidelijkregel()

    assert "meer dan 4" in regel
    daarna = regel.split("meer dan 4", 1)[1]
    assert "de sector voor de definitie" in daarna
    assert "aanname" in daarna and "Uitgangspunt" in daarna


def test_ho_uitval_krijgt_een_vaste_verwijzing_en_geen_eigen_cijfer():
    # #1406: geen uitvalcijfer uit de CBS-cohorten; zeggen dat de app het niet heeft en naar de VH verwijzen.
    [regel] = [r for r in _PROMPT.splitlines() if r.startswith("- Uitval in het hbo of wo")]
    for deel in (
        "geen uitvalcijfer voor hbo/wo",
        "83286NED/83282NED",
        "uit het hbo op peilmoment",
        "overstap naar het wo telt mee",
        "Ad en deeltijd",
        "laatste cohort 2022",
        "voltijd bachelor",
        "noem geen eigen percentage",
        "Factsheet Studiesucces van de Vereniging Hogescholen",
    ):
        assert deel in regel, deel


def test_landelijk_vsv_verwijst_naar_de_definitienoot():
    # #1405: het CBS-cijfer is niet het OCW/DUO-cijfer.
    [regel] = [r for r in _PROMPT.splitlines() if r.startswith("- VSV / voortijdig schoolverlaten landelijk")]
    assert "definitienoot" in regel and "OCW/DUO" in regel


_OUDE_INSTROOMZIN = "voor het eerst staan ingeschreven in een opleiding of instelling"


def test_het_definitievoorbeeld_noemt_de_onjuiste_instroomdefinitie_niet():
    # Eerstejaars zijn personen die voor het eerst in het hoger onderwijs staan ingeschreven, niet
    # "inschrijvingen in een opleiding of instelling": het model nam die zin letterlijk over.
    assert _OUDE_INSTROOMZIN not in _PROMPT
    assert "Eerstejaars inschrijvingen" not in _PROMPT
    start = _PROMPT.index("**Vermeld kolomdefinities**")
    blok = _PROMPT[start : _PROMPT.index("Vermeld alleen definities", start)]
    assert "- **Gediplomeerden**:" in blok
    assert "`definitie`-veld" in blok
    assert "**Instroom**" not in blok


def test_de_duo_glossary_heeft_geen_instroomdefinitie():
    from onderwijsbronnen.duo import DUO_COLUMN_GLOSSARY

    assert "INSTROOM" not in DUO_COLUMN_GLOSSARY
    assert not any(_OUDE_INSTROOMZIN in tekst for tekst in DUO_COLUMN_GLOSSARY.values())
