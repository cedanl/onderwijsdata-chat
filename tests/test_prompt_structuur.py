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
