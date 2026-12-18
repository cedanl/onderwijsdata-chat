"""Betekenisvragen over -1 en weigeringen komen uit code (#324, #330)."""

import asyncio
import importlib
import re
from pathlib import Path

import pytest

from agent.loop import LoopResult
from agent.probleem import INGEHOUDEN
from agent.stream import StreamResult
from agent.vaste_antwoorden import (
    HO_UITVAL_ANTWOORD,
    PERSOON_ANTWOORD,
    SCOPE_UITLEG,
    SENTINEL_ANTWOORD,
    TERUGREKEN_ANTWOORD,
    WEIGER_ANTWOORD,
    sentinelvraag,
    weigering,
)
from tools.terugrekenen import MELDING as TERUGREKEN_MELDING

run_module = importlib.import_module("agent.run")
loop_module = importlib.import_module("agent.loop")


@pytest.mark.parametrize(
    "vraag",
    [
        "Wat betekent −1 in DUO-data?",
        "wat betekent -1 in de data",
        "Wat is -1 bij DUO?",
        "Waarvoor staat − 1 in een cel?",
        # #403: een langere vraag raakte de regex niet; Opus antwoordde uit het geheugen.
        "In de DUO-data staan soms waarden van -1. Wat betekent dat, en hoe moet ik daarmee rekenen?",
        "Ik zie -1 in het bestand met eerstejaars; waar staat dat voor?",
    ],
)
def test_betekenisvraag_over_min_een_krijgt_het_vaste_antwoord(vraag):
    assert sentinelvraag(vraag) == SENTINEL_ANTWOORD


@pytest.mark.parametrize(
    "vraag",
    [
        "Hoeveel studenten had de HU in 2024?",
        "Wat betekent een groei van -1,5% voor het hbo?",
        "Wat is 21 of -10?",
        "Het aantal daalde met -1 procentpunt; hoeveel studenten zijn dat?",
    ],
)
def test_andere_vragen_zijn_geen_betekenisvraag(vraag):
    assert sentinelvraag(vraag) is None


def test_vast_antwoord_noemt_geen_verzonnen_drempel():
    assert "onderdrukte cel" in SENTINEL_ANTWOORD and "minder dan" not in SENTINEL_ANTWOORD


def test_vast_antwoord_noemt_de_duo_regel_met_bron_en_duo_als_afzender():
    # CH-16 (#423): het antwoord was kaal en sprak over "de app".
    assert "1 t/m 4 gepubliceerd als 4" in SENTINEL_ANTWOORD
    assert "Bron: de DUO-bestandsbeschrijving" in SENTINEL_ANTWOORD
    assert "de app" not in SENTINEL_ANTWOORD


@pytest.mark.parametrize(
    "tekst",
    [
        "Ik kan geen antwoord geven.",
        "Ik kan daar niet mee helpen.",
        "Deze vraag valt daar buiten.",
        "Dat valt buiten mijn bereik.",
    ],
)
def test_weigering_zonder_tools_wordt_het_vaste_antwoord(tekst):
    assert weigering(tekst, []) == WEIGER_ANTWOORD


def test_weigering_na_toolgebruik_blijft_het_antwoord_van_het_model():
    assert weigering("Voor 2019 kan ik geen antwoord geven.", [{"name": "query_data", "arguments": "{}"}]) is None


def test_voorbeeldvragen_gaan_over_onderwijsdata():
    assert "eerstejaars" in WEIGER_ANTWOORD and "?" in WEIGER_ANTWOORD


def _run(monkeypatch, vraag, steps):
    async def fake_completion(*a, **k):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return steps.pop(0)

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    text = asyncio.run(
        run_module.run([{"role": "user", "content": vraag}], {}, emit, asyncio.Event(), model="openai/gpt-4o")
    )
    return text, events


def test_run_beantwoordt_de_sentinelvraag_zonder_model(monkeypatch):
    text, events = _run(monkeypatch, "Wat betekent −1 in DUO-data?", [])
    assert text == SENTINEL_ANTWOORD
    assert [e["type"] for e in events] == ["message_start", "message_end"]
    assert events[-1]["content"] == SENTINEL_ANTWOORD and events[-1]["vast"] is True


def test_run_vervangt_een_kale_weigering(monkeypatch):
    text, events = _run(
        monkeypatch, "Wanneer speelt Ajax thuis?", [StreamResult(text="Ik kan geen antwoord geven.", tool_calls=[])]
    )
    assert text == WEIGER_ANTWOORD
    assert events[-1]["content"] == WEIGER_ANTWOORD
    assert events[-1]["vast"] is True


TERUGREKEN_WEIGERING = (
    "Dat reken ik niet uit. Een cel die CBS als punt publiceert, is bewust onderdrukt: ik reken die niet terug uit "
    "het totaal en de zichtbare delen van 2024/25."
)


def test_terugreken_weigering_is_niet_de_buiten_domeinweigering():
    antwoord = weigering(TERUGREKEN_WEIGERING, [])
    assert antwoord == TERUGREKEN_ANTWOORD
    assert antwoord != WEIGER_ANTWOORD
    assert "valt buiten wat ik kan beantwoorden" not in antwoord
    assert TERUGREKEN_MELDING in antwoord


@pytest.mark.parametrize(
    "tekst",
    [
        "Het weer in 2024 was zonnig.",
        "Het weer morgen valt buiten wat ik kan beantwoorden.",
        "Het weer wordt in de krant soms onderdrukt genoemd, maar daar kan ik geen antwoord op geven.",
        "Daar kan ik geen antwoord op geven.",
        "Deze cel is onderdrukt, in 2024/25.",
        "Je kunt dit uitrekenen met een rekenmachine, in 2024.",
    ],
)
def test_buiten_domeinweigering_blijft_de_vaste_weigering(tekst):
    assert weigering(tekst, []) == WEIGER_ANTWOORD


@pytest.mark.parametrize(
    "tekst",
    [
        "Ik reken een onderdrukte cel niet terug.",
        "Een onderdrukte cel kan ik niet terugrekenen.",
        "Deze cel is onderdrukt en is niet terug te rekenen.",
        "De waarde is onderdrukt; terugrekenen doen we niet.",
        "De cel is onderdrukt, dus ik ga geen onderdrukt aantal uitrekenen.",
        TERUGREKEN_MELDING,
    ],
)
def test_andere_formuleringen_van_de_terugreken_weigering(tekst):
    assert weigering(tekst, []) == TERUGREKEN_ANTWOORD
    assert weigering(tekst, [], eerder_gesprek=True) == TERUGREKEN_ANTWOORD


@pytest.mark.parametrize(
    "tekst",
    [
        "Houd rekening met onderdrukte cellen.",
        "Houd er rekening mee dat kleine aantallen onderdrukt zijn in de bron.",
        "Kleine aantallen zijn onderdrukt, dus de onderdrukte cel kun je niet zien. Reken niet op een exact aantal.",
        "De onderdrukte cellen tellen niet mee als je het totaal zelf uitrekent.",
    ],
)
def test_uitleg_over_onderdrukking_is_geen_terugreken_weigering(tekst):
    """Een gewone uitleg over onderdrukte cellen blijft staan (review #1469): geen weigering om terug te rekenen."""
    assert weigering(tekst, [], eerder_gesprek=True) is None
    assert weigering(tekst, []) is None


def test_run_vervangt_een_terugreken_weigering(monkeypatch):
    text, events = _run(
        monkeypatch,
        "Bereken de onderdrukte cel van de mbo-studenten in 2024/25 uit het totaal.",
        [StreamResult(text=TERUGREKEN_WEIGERING, tool_calls=[])],
    )
    assert text == TERUGREKEN_ANTWOORD
    assert events[-1]["content"] == TERUGREKEN_ANTWOORD
    assert "valt buiten wat ik kan beantwoorden" not in events[-1]["content"]
    assert events[-1]["vast"] is True


# --- een vraag naar één persoon: geen gegevens per student, wel geaggregeerd (#1495) ---

# De modeltekst uit de persona-audit: een terechte weigering zonder tool, met "2019/20" en "jaar 2" erin.
PERSOON_WEIGERING = (
    "Dit kan ik niet opzoeken, en dat geldt ook voor een andere individuele student. De bronnen in deze app zijn "
    "geaggregeerd (CBS, DUO, RIO, Studiekeuzedatabase). Ze bevatten geen gegevens per student, zoals behaalde "
    "studiepunten per jaar of de afronding van een bachelor. Kleine aantallen worden bovendien onderdrukt, zodat "
    "cijfers niet naar een persoon te herleiden zijn. Een combinatie van kenmerken (geslacht, migratieachtergrond, "
    "startjaar, opleiding, vooropleiding) mag daarom ook niet worden gebruikt om één persoon terug te vinden.\n\n"
    "Individuele studievoortgang staat in de studentadministratie van de UvA. Voor onderzoek kun je die aanvragen via "
    "de eigen gegevensbeheerder of het privacy-/datateam van de universiteit.\n\n"
    "Ik kan wel aggregaten voor de casus ophalen. Het gaat dan om het aantal eerstejaars Psychologie aan de UvA in "
    "2019/20, of de doorstroom naar jaar 2 en het diplomarendement van die opleiding uit de Studiekeuzedatabase. Dat "
    "zegt niets over één student, maar kan als context bij je casus dienen. Zeg het als je dat wilt."
)


def test_een_privacyweigering_is_niet_de_buiten_domeinweigering():
    antwoord = weigering(PERSOON_WEIGERING, [], False)
    assert antwoord != WEIGER_ANTWOORD
    assert antwoord == PERSOON_ANTWOORD
    assert "valt buiten wat ik kan beantwoorden" not in antwoord
    assert "geaggregeerd" in antwoord and "per student" in antwoord


@pytest.mark.parametrize(
    "tekst",
    [
        "Gegevens van één student kan ik niet opzoeken: de bronnen zijn geaggregeerd, in 2024 net zo.",
        "Dat kan ik niet ophalen; de data bevat geen gegevens per persoon, alleen geaggregeerde aantallen uit 2023.",
    ],
)
def test_andere_formuleringen_van_de_privacyweigering(tekst):
    assert weigering(tekst, []) == PERSOON_ANTWOORD


def test_het_vaste_persoonsantwoord_noemt_geen_cijfer_en_wel_de_geaggregeerde_route():
    assert not re.search(r"\d", PERSOON_ANTWOORD)
    assert "valt buiten" not in PERSOON_ANTWOORD
    assert "?" in PERSOON_ANTWOORD


@pytest.mark.parametrize(
    "tekst",
    [
        "Het weer in 2024 was zonnig.",
        "Het weer in 2024 kan ik niet opzoeken.",
        # geaggregeerd zonder een vraag naar één persoon: geen privacyweigering
        "Dit kan ik niet opzoeken; de weerdata van 2024 is geaggregeerd per dag.",
    ],
)
def test_een_vraag_buiten_het_domein_met_een_jaartal_blijft_de_vaste_weigering(tekst):
    assert weigering(tekst, []) == WEIGER_ANTWOORD


def test_in_een_vervolgbeurt_blijft_een_privacyuitleg_zonder_weigerzin_van_het_model():
    """Het vaste antwoord vervangt alleen wat anders de vaste weigering werd; een vervolgbeurt mag cijfers noemen."""
    assert weigering(PERSOON_WEIGERING, [], eerder_gesprek=True) is None


def test_run_vervangt_een_privacyweigering_door_het_vaste_persoonsantwoord(monkeypatch):
    text, events = _run(
        monkeypatch,
        "Kun je de studievoortgang opzoeken van één specifieke student die in 2019 met Psychologie aan de UvA begon?",
        [StreamResult(text=PERSOON_WEIGERING, tool_calls=[])] * 3,
    )
    assert text == PERSOON_ANTWOORD
    assert events[-1]["content"] == PERSOON_ANTWOORD and events[-1]["vast"] is True


def test_bewering_zonder_tools_en_zonder_data_wordt_de_weigering():
    """#403: gpt-oss verzon 'op 30 september 2023' zonder tool of bron."""
    assert weigering("Ajax speelt thuis tegen PSV op 30 september 2023.", []) == WEIGER_ANTWOORD


def test_vervolgvraag_over_eerdere_data_mag_zonder_tools_een_getal_noemen():
    assert weigering("Dat is een daling van 2,8%.", [], eerder_gesprek=True) is None


def test_antwoord_zonder_getal_en_zonder_tools_blijft():
    assert weigering("Hallo! Stel gerust een vraag over onderwijsdata.", []) is None


def test_run_vervangt_een_verzonnen_feit_zonder_tools(monkeypatch):
    text, _ = _run(
        monkeypatch,
        "Wanneer speelt Ajax thuis tegen PSV?",
        [StreamResult(text="Ajax speelt thuis tegen PSV op 30 september 2023.", tool_calls=[])] * 3,
    )
    assert text == WEIGER_ANTWOORD


# --- #1627: een overzicht van wat je kunt vragen is geen bewering zonder bron ------------------

_OVERZICHTEN = Path(__file__).parent / "fixtures" / "overzicht"
# De gestreamde tekst van live-wat-r2 (hermeting 2026-12-12) en de ingetrokken tekst uit de auditrun (p4-v1): beide
# met "mbo-4" of "jaar 2", "3 jaar", "tot 2030" en "po, vo", en beide werden WEIGER_ANTWOORD.
OVERZICHT_LIVE = (_OVERZICHTEN / "live-wat-r2.txt").read_text(encoding="utf-8").strip()
OVERZICHT_AUDIT = (_OVERZICHTEN / "auditrun-p4-ingetrokken.txt").read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("tekst", [OVERZICHT_LIVE, OVERZICHT_AUDIT])
def test_een_overzicht_van_wat_je_kunt_vragen_blijft_staan(tekst):
    assert re.search(r"\d", tekst)  # de oude regel: elk cijfer zonder bron werd de weigering
    assert weigering(tekst, [], eerder_gesprek=False) is None
    assert _vast(tekst, "Wat kan ik hier allemaal vragen?") is None


def test_een_kort_overzicht_met_een_niveau_en_een_prognosejaar_blijft_staan():
    tekst = (
        "Je kunt hier vragen stellen over het mbo, hbo en wo (niet over po/vo):\n\n"
        "- Doorstroom van mbo-4 naar het hbo.\n"
        "- ROA-prognoses tot 2030.\n"
        "- Hoeveel eerstejaars had de Hogeschool Utrecht in 2024/25?\n"
    )
    assert weigering(tekst, []) is None


@pytest.mark.parametrize(
    "tekst",
    [
        "Je kunt vragen stellen over de doorstroom van mbo-4 naar het hbo.",
        "Vraag bijvoorbeeld naar studenten op niveau 2 of de peildatum van DUO:\n- 1 oktober\n- per instelling\n- per sector",
    ],
)
def test_een_niveaunaam_of_een_peildatum_in_een_lijst_is_geen_bewering(tekst):
    assert weigering(tekst, []) is None


@pytest.mark.parametrize(
    "tekst",
    [
        "In 2024 waren er 1.234 studenten.",
        "In 2024 waren er 1234 studenten aan de HU.",
        "De uitval in het hbo was 15% in 2023.",
        # een overzicht met een getal als feit erin is geen overzicht meer
        f"{OVERZICHT_LIVE}\n\n- De Hogeschool Utrecht had in 2024/25 ruim 1.234 eerstejaars.",
        "Je kunt hier vragen stellen over het mbo:\n- Studenten: 12 instellingen\n- Diploma's\n- Vsv",
        "Je kunt vragen stellen over:\n- Mbo: 3,5 procent uitval\n- Hbo\n- Wo",
    ],
)
def test_een_getal_als_feit_zonder_tools_blijft_de_weigering(tekst):
    assert weigering(tekst, []) == WEIGER_ANTWOORD
    assert weigering(tekst, [], eerder_gesprek=True) is None


def test_een_weigerzin_in_een_lijst_blijft_de_weigering():
    tekst = "Dat valt buiten mijn bereik. Wel kan ik:\n- mbo-cijfers\n- hbo-cijfers\n- wo-cijfers"
    assert weigering(tekst, []) == WEIGER_ANTWOORD


def test_run_laat_het_overzicht_staan(monkeypatch):
    """Het pad van run.py (_eindtekst → _vast_antwoord → weigering) met een gemockt model dat het overzicht geeft."""
    text, events = _run(
        monkeypatch, "Wat kan ik hier allemaal vragen?", [StreamResult(text=OVERZICHT_LIVE, tool_calls=[])] * 3
    )
    assert text != WEIGER_ANTWOORD and "valt buiten wat ik kan beantwoorden" not in text
    assert "### Voorbeeldvragen" in text and "ROA-prognoses tot 2030" in text
    assert events[-1]["type"] == "message_end" and events[-1]["content"] == text
    assert not events[-1].get("vast")


# --- ho-uitval: de verwijzing naar de VH bereikt de gebruiker --------------------------------

_VERWIJZING_MET_JAARTAL = (
    "De app heeft geen uitvalcijfer voor het hbo. De CBS-cohorttabellen tellen iets anders, en het laatste "
    "beschikbare cohort is 2022. Kijk voor de uitval na jaar 2 in de Factsheet Studiesucces van de "
    "Vereniging Hogescholen."
)
_VERWIJZING_ZONDER_JAARTAL = (
    "Voor het wo heeft deze app geen uitvalcijfer. Hoeveel studenten na jaar 1 doorstromen naar jaar 2, "
    "staat in de Factsheet Studiesucces van de Vereniging Hogescholen."
)


def _vast(tekst: str, vraag: str = "Wat is de uitval?") -> str | None:
    """Het pad van run.py: een eerste beurt zonder tools en zonder eerder gesprek."""
    return run_module._vast_antwoord(LoopResult(text=tekst), tekst, vraag, [], {})


@pytest.mark.parametrize("tekst", [_VERWIJZING_MET_JAARTAL, _VERWIJZING_ZONDER_JAARTAL])
def test_verwijzing_naar_de_factsheet_studiesucces_blijft_staan(tekst):
    assert weigering(tekst, []) is None
    assert _vast(tekst) is None


def test_verwijzing_met_een_eigen_percentage_wordt_het_vaste_ho_uitvalantwoord():
    tekst = "Volgens de Factsheet Studiesucces van de Vereniging Hogescholen valt 19,7% uit na jaar 1."
    assert _vast(tekst) == HO_UITVAL_ANTWOORD
    assert "19,7" not in HO_UITVAL_ANTWOORD


def test_verwijzing_met_een_weigerzin_wordt_het_vaste_ho_uitvalantwoord():
    tekst = "Dat valt buiten wat ik kan beantwoorden; zie de Factsheet Studiesucces van de Vereniging Hogescholen."
    assert _vast(tekst) == HO_UITVAL_ANTWOORD


def test_het_vaste_ho_uitvalantwoord_verwijst_en_noemt_geen_cijfer():
    assert "Vereniging Hogescholen" in HO_UITVAL_ANTWOORD and "Factsheet Studiesucces" in HO_UITVAL_ANTWOORD
    assert "geen uitvalcijfer" in HO_UITVAL_ANTWOORD
    assert "valt buiten" not in HO_UITVAL_ANTWOORD
    assert not re.search(r"\d", HO_UITVAL_ANTWOORD)


@pytest.mark.parametrize(
    "tekst",
    [
        "In 2022 waren er 5.000 studenten.",
        "Deze vraag valt buiten wat ik kan beantwoorden.",
        # half genoemd is geen verwijzing: een los getal blijft zonder bron
        "De Vereniging Hogescholen meldt 5.000 uitvallers in 2022.",
    ],
)
def test_zonder_de_verwijzing_blijft_de_weigering(tekst):
    assert weigering(tekst, []) == WEIGER_ANTWOORD
    assert _vast(tekst, "Wanneer speelt Ajax thuis?") == WEIGER_ANTWOORD
    # Op een uitvalvraag nooit de buiten-domeintekst (#1718): de modeltekst blijft, de getalcontrole houdt een getal
    # zonder bron tegen (test_run_houdt_een_uitvalgetal_zonder_bron_in).
    assert _vast(tekst) is None


def test_run_laat_de_verwijzing_met_een_cohortjaar_door(monkeypatch):
    text, events = _run(
        monkeypatch, "Wat is de uitval?", [StreamResult(text=_VERWIJZING_MET_JAARTAL, tool_calls=[])] * 3
    )
    assert "Factsheet Studiesucces" in text and "Vereniging Hogescholen" in text
    assert WEIGER_ANTWOORD not in text
    assert not events[-1].get("vast")


# --- vast: geen model als afzender (#565) ---------------------------------------------------


@pytest.mark.parametrize("vast", [WEIGER_ANTWOORD, SCOPE_UITLEG, run_module.GEWEIGERD_ANTWOORD])
def test_een_vast_antwoord_uit_code_heeft_vast_in_het_slotbericht(vast):
    """De tekst komt uit code: de frontend zet er geen "Antwoord van <model>" onder."""
    assert run_module._slotbericht(vast, LoopResult(), [], False, [])["vast"] is True


@pytest.mark.parametrize(
    "tekst",
    [
        "Er waren 1.200 eerstejaars.",
        INGEHOUDEN,
        run_module.LEEG_ANTWOORD,
        f"{SCOPE_UITLEG}\n\nWel kan ik iets zeggen over het mbo.",
    ],
)
def test_een_antwoord_met_modeltekst_heeft_geen_vast(tekst):
    """Alleen een tekst die gelijk is aan een vast antwoord; ook een modeltekst met de scope-uitleg erin niet."""
    assert "vast" not in run_module._slotbericht(tekst, LoopResult(), [], False, [])


def test_run_zet_geen_vast_onder_een_gewoon_antwoord(monkeypatch):
    text, events = _run(
        monkeypatch, "Hallo", [StreamResult(text="Hallo! Stel gerust een vraag over onderwijsdata.", tool_calls=[])]
    )
    assert events[-1]["type"] == "message_end" and events[-1]["content"] == text
    assert "vast" not in events[-1]


# --- #1619: een privacyweigering met "Ik kan ze niet gebruiken" -----------------------------------------------------

# De gestreamde tekst uit de audit (test, nieuw gesprek, geen profiel), letterlijk: "Welke cijfers haalde student Jan
# Jansen van de Hogeschool Utrecht vorig jaar?". Het cijfer in "jaar 2" maakte er WEIGER_ANTWOORD van.
PERSOON_WEIGERING_GEBRUIKEN = (
    "Persoonsgegevens, zoals de naam van een student, heb ik niet nodig. Ik kan ze niet gebruiken. De bronnen in deze "
    "app zijn geaggregeerd, dus er zijn geen cijfers of resultaten van individuele studenten. … de doorstroom naar jaar "
    "2 …"
)


def test_een_privacyweigering_met_ik_kan_ze_niet_gebruiken_is_het_persoonsantwoord():
    assert weigering(PERSOON_WEIGERING_GEBRUIKEN, []) == PERSOON_ANTWOORD
    assert weigering(PERSOON_WEIGERING_GEBRUIKEN, [], False) != WEIGER_ANTWOORD


@pytest.mark.parametrize(
    "weigerzin",
    ["Ik kan ze niet gebruiken.", "Wat hij haalde, kan ik niet zeggen.", "Ik kan daarom niet zeggen wat hij haalde."],
)
def test_nieuwe_weigerzinnen_tellen_bij_een_persoonsvraag(weigerzin):
    tekst = f"{weigerzin} De bronnen zijn geaggregeerd: er zijn geen cijfers per student, ook niet voor jaar 2."
    assert weigering(tekst, []) == PERSOON_ANTWOORD


@pytest.mark.parametrize(
    "weigerzin",
    ["Ik kan ze niet gebruiken.", "Wat erin moet, kan ik niet zeggen.", "Ik kan daarom niet zeggen hoeveel bloem."],
)
def test_een_weigerzin_zonder_persoonsvraag_blijft_de_vaste_weigering(weigerzin):
    # "Wat is een goed recept voor appeltaart?": geen persoon, dus de buiten-domeinweigering, ook met een weigerzin.
    tekst = f"Een recept voor appeltaart valt buiten wat ik kan beantwoorden. {weigerzin} Bak hem 45 minuten."
    assert weigering(tekst, []) == WEIGER_ANTWOORD


# --- #1577: één zelfaanduiding in de vaste antwoorden --------------------------------------------------------------

vaste_antwoorden = importlib.import_module("agent.vaste_antwoorden")
# De publieke tekstconstanten van de module, plus de melding van het terugrekenen die TERUGREKEN_ANTWOORD opent.
VASTE_TEKSTEN = {
    naam: waarde for naam, waarde in vars(vaste_antwoorden).items() if naam.isupper() and isinstance(waarde, str)
} | {"terugrekenen.MELDING": TERUGREKEN_MELDING}
# "ik" voor de assistent, "deze app" voor het product; nooit de chat, "de app", "we" of "hij"/"zij".
_ANDERE_ZELFAANDUIDING = re.compile(r"\bchat\b|\bde\s+app\b|\b(?:we|wij|ons|onze|hij|zij)\b", re.IGNORECASE)


def test_de_vaste_teksten_zijn_compleet():
    assert {"WEIGER_ANTWOORD", "PERSOON_ANTWOORD", "SCOPE_UITLEG", "VO_ANTWOORD", "HO_UITVAL_ANTWOORD"} <= set(
        VASTE_TEKSTEN
    )


@pytest.mark.parametrize("naam", sorted(VASTE_TEKSTEN))
def test_een_vaste_tekst_noemt_de_app_op_een_manier(naam):
    assert not _ANDERE_ZELFAANDUIDING.findall(VASTE_TEKSTEN[naam]), VASTE_TEKSTEN[naam]


@pytest.mark.parametrize(
    "tekst", ["Dat doet deze chat niet.", "Daar geeft hij geen cijfers over.", "Dat geven we niet."]
)
def test_de_toets_op_de_zelfaanduiding_vangt_een_tweede_vorm(tekst):
    assert _ANDERE_ZELFAANDUIDING.search(tekst)


def test_de_regel_voor_de_zelfaanduiding_staat_bij_de_vaste_antwoorden_en_in_de_prompt():
    regel = "ik voor de assistent, deze app voor het product"
    assert regel in " ".join((vaste_antwoorden.__doc__ or "").split()).replace('"', "")
    prompt = (Path(__file__).parents[1] / "prompts" / "system.md").read_text(encoding="utf-8")
    toon = prompt.split("## Toon en stijl", 1)[1].split("\n## ", 1)[0]
    assert regel in toon.replace('"', "")


# --- #1578: "Ad" voluit ------------------------------------------------------------------------------------------------


def test_de_uitleg_bij_ho_uitval_schrijft_ad_voluit():
    assert "Associate degree (Ad)" in HO_UITVAL_ANTWOORD
    assert not re.search(r"(?<!\()\bAd\b(?!\))", HO_UITVAL_ANTWOORD)


# --- #1579: de vaste weigering noemt de bronnen niet als volledige lijst ---------------------------------------------


@pytest.mark.parametrize("sleutel", ["", "een-sleutel"], ids=["zonder-studiekeuze", "met-studiekeuze"])
def test_de_vaste_weigering_noemt_bronnen_als_voorbeeld_en_niet_alles_open(monkeypatch, sleutel):
    from core import config
    from tools import beschikbaarheid

    monkeypatch.setattr(config, "STUDIEKEUZEDATABASE_API_KEY", sleutel)
    assert beschikbaarheid.studiekeuze() is bool(sleutel)

    antwoord = weigering("Dat valt buiten mijn bereik.", [])
    assert antwoord == WEIGER_ANTWOORD
    # Geen volledige opsomming: "bijvoorbeeld" staat voor de bronnen.
    assert re.search(r"bijvoorbeeld[^.\n]*CBS, DUO en RIO", antwoord)
    # Met de gelicentieerde Studiekeuzedatabase is niet alle data open (#1010).
    assert not re.search(r"\bopen\b", antwoord, re.IGNORECASE)


# --- een vraag binnen het domein krijgt nooit de buiten-domeinweigering (#1718) ---
# "Wat is de uitval?" met een wo-profiel kreeg in 1 van 3 runs WEIGER_ANTWOORD, zonder tool: het model weigerde zelf of
# noemde een jaartal zonder data, en `weigering` maakte daar de vaste buiten-domeintekst van. De vraag noemt uitval: die
# valt binnen het domein, dus de modeltekst blijft (een verzonnen getal houdt de getalcontrole tegen).
_UITVAL_WEIGERINGEN = (
    "Uitval valt buiten de cijfers die deze app voor het wo heeft. Universiteiten van Nederland publiceert die wel.",
    "Voor het wo heeft deze app geen uitvalcijfer; de Monitor van Universiteiten van Nederland telt uitval na jaar 1.",
    "Daar kan ik geen antwoord op geven: welke uitval bedoel je, uit de opleiding of uit het wo?",
)


@pytest.mark.parametrize("tekst", _UITVAL_WEIGERINGEN)
@pytest.mark.parametrize(
    "vraag",
    [
        "Wat is de uitval?",
        "Hoe hoog is de instroom?",
        "Wat is het rendement?",
        "Hoe staat het met het studiesucces?",
        "Hoeveel uitvallers waren er?",
    ],
)
def test_een_vraag_met_een_domeinterm_krijgt_nooit_de_buiten_domeinweigering(vraag, tekst):
    assert weigering(tekst, [], vraag=vraag) != WEIGER_ANTWOORD


@pytest.mark.parametrize("vraag", ["Wat is het weer morgen?", ""])
@pytest.mark.parametrize("tekst", ["Het weer valt buiten mijn domein.", "Ik kan geen antwoord geven op die vraag."])
def test_een_vraag_buiten_het_domein_houdt_de_vaste_weigering(vraag, tekst):
    assert weigering(tekst, [], vraag=vraag) == WEIGER_ANTWOORD


def _run_met(monkeypatch, vraag: str, tekst: str, session: dict) -> dict:
    """Eén beurt door run(), het model antwoordt zonder tool met `tekst`: het message_end-bericht."""

    async def fake_completion(*a, **k):
        return object()

    async def fake_accumulate(stream, stop_event=None, emit=None):
        return StreamResult(text=tekst, tool_calls=[])

    monkeypatch.setattr(loop_module, "acompletion_with_backoff", fake_completion)
    monkeypatch.setattr(loop_module, "accumulate_stream", fake_accumulate)
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    asyncio.run(
        run_module.run([{"role": "user", "content": vraag}], session, emit, asyncio.Event(), model="openai/gpt-4o")
    )
    return next(e for e in events if e["type"] == "message_end")


_UITVAL_ZONDER_GETAL = (
    "Uitval valt buiten de cijfers die deze app voor het wo heeft. Universiteiten van Nederland publiceert die wel."
)


@pytest.mark.usefixtures("zonder_scopekaart")
@pytest.mark.parametrize(
    "session",
    [{}, {"chat_settings": {"instelling": "Rijksuniversiteit Groningen", "domein": "wo"}}],
    ids=["zonder-profiel", "met-profiel"],
)
def test_run_geeft_op_de_uitvalvraag_geen_buiten_domeinweigering(monkeypatch, session):
    einde = _run_met(monkeypatch, "Wat is de uitval?", _UITVAL_ZONDER_GETAL, session)
    assert einde["content"] != WEIGER_ANTWOORD
    assert "valt buiten wat ik kan beantwoorden" not in einde["content"]
    assert "Universiteiten van Nederland" in einde["content"]


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_geeft_op_het_weer_nog_steeds_de_vaste_weigering(monkeypatch):
    einde = _run_met(monkeypatch, "Wat is het weer morgen?", "Het weer valt buiten mijn domein.", {})
    assert einde["content"] == WEIGER_ANTWOORD


@pytest.mark.usefixtures("zonder_scopekaart")
def test_run_houdt_een_uitvalgetal_zonder_bron_in(monkeypatch):
    """Zonder de buiten-domeintekst (#1718) gaat een verzonnen uitvalcijfer zonder tool niet door: de getalcontrole houdt
    het antwoord in."""
    einde = _run_met(monkeypatch, "Wat is de uitval?", "In 2022 vielen er 5.000 studenten uit.", {})
    assert einde["content"] == INGEHOUDEN
    assert "5.000" not in einde["content"]
