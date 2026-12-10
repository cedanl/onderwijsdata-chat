"""Report generation orchestrator.

Produces a compact, professional report from the loaded session data:
the research question front and centre, chosen definitions (what the
report does and does not answer), the figures the user chose from the
conversation with an explanation, and a conclusion. The report stays focused
on the user's question instead of exploring the full potential of the data.

The report model draws no figures of its own (owner decision 18-11, #993): the figures are exactly the ones the user
chose in the checklist, recreated on the server (`agent.report_figuren`). Without a choice the report has text only.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

from agent import manifest, rapportselectie, rapportvorm, report_tabellen
from agent.aanspreekvorm import in_je_vorm
from agent.afkapping import afkappingsregels
from agent.antwoordtaal import taal
from agent.controlestappen import rapportdefinities
from agent.datasetcontext import build_dataset_context, build_recipe, herstel_data, sources_from_recipe
from agent.figuurbron import figuurbron, figuurperiode
from agent.getalnotatie import nl_notatie
from agent.loop import ToolCall, tool_loop
from agent.probleem import controlenamen, harde, meldingen
from agent.publicatie import RAPPORT, log_publicatie
from agent.recepten import van_session
from agent.report_afwijking import afwijkingen
from agent.report_bronnen import bewijsbronnen, gebruikte_datasets
from agent.report_checks import report_problems
from agent.report_definities import definities_uit_bron, mbo_definities
from agent.report_figuren import maak_figuren
from agent.report_ondergrens import met_ondergrenzen
from agent.report_periode import titelperiode
from agent.report_titel import rapporttitel, rapportvraag
from agent.report_vergelijken import vergelijken
from agent.selectie import stapkeys
from agent.session_data import gebruikersvragen, is_bewijs_zonder_tabel, rekenbewijs
from agent.stream import Emit
from core.config import MODEL
from core.errors import Gebruikersfout
from core.logging_util import tekst_kenmerk
from core.tijd import vandaag_nl
from tools import store
from tools.schemas import TOOL_COMPUTE_KPI, TOOL_QUERY_DATA, TOOL_SCHEMAS

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "report.md"

# Geen grafiek- of kaarttool: het rapport toont alleen de figuren uit het gesprek die de gebruiker koos (besluit 18-11,
# #993). Met compute_kpi: een groeicijfer of verschil komt uit code, niet uit het model; de rapportcontrole toetst elk
# percentage (#872).
_REPORT_TOOLS = [s for s in TOOL_SCHEMAS if s["function"]["name"] in (TOOL_QUERY_DATA, TOOL_COMPUTE_KPI)]

logger = logging.getLogger(__name__)

_MAX_TOOL_ITERATIONS = 15
_MAX_TOOL_RESULT_CHARS = 8000

_DUTCH_MONTHS = [
    "januari",
    "februari",
    "maart",
    "april",
    "mei",
    "juni",
    "juli",
    "augustus",
    "september",
    "oktober",
    "november",
    "december",
]


def _nl_datum(today: date | None = None, *, nu: datetime | None = None) -> str:
    """De rapportdatum, voluit; zonder `today` de dag van vandaag in Nederlandse tijd, niet die van de pod (UTC)."""
    today = today or vandaag_nl(nu)
    return f"{today.day} {_DUTCH_MONTHS[today.month - 1]} {today.year}"


class RapportGeannuleerd(Exception):
    """De gebruiker stopte de rapportgeneratie: er komt geen (half) rapport (#339)."""


# Vaste tekst bij een geweigerd rapport (#515): geen getallen of controlenamen, wel een vervolgstap.
RAPPORT_GEWEIGERD = (
    "De cijfers in het rapport klopten niet met de laatste analyse, daarom heb ik het niet getoond. "
    "Probeer het opnieuw, of stel je vraag opnieuw."
)
# Het model kwam binnen het stappenbudget niet tot een rapport (#754): er was niets om te controleren.
RAPPORT_ONAF = (
    "Het rapport kwam niet af binnen het aantal stappen dat het mag zetten, daarom heb ik het niet getoond. "
    "Probeer het opnieuw."
)


class RapportGeweigerd(Gebruikersfout):
    """De controle hield het rapport tegen (#207); wat ze vond, staat alleen in het log (#515)."""

    def __init__(self, melding: str = RAPPORT_GEWEIGERD) -> None:
        super().__init__(melding)


@dataclass
class ReportSpec:
    title: str = ""
    onderzoeksvraag: str = ""
    definities: list[dict] = field(default_factory=list)
    beantwoordt: list[str] = field(default_factory=list)
    beantwoordt_niet: list[str] = field(default_factory=list)
    visualisaties: list[dict] = field(default_factory=list)
    conclusie: str = ""
    bronnen: list[str] = field(default_factory=list)
    auteur: str = ""
    datum: str = ""
    # Herkomst van het rapport: model, prompt-, catalogus- en dataversie (#345). Reist mee
    # in het workbook en de export; geen inhoud, geen persoonsgegevens.
    manifest: dict = field(default_factory=dict)
    # Waar het rapport meetbaar afwijkt van de vraag (periode, prognose), uit code; vooraan in het rapport (#734).
    afwijkingen: list[str] = field(default_factory=list)
    # De vorm die de gebruiker koos (#997): de volgorde van de secties in het rapport (reportHtml.js).
    vorm: str = rapportvorm.STANDAARD
    # De gekozen tabellen uit het gesprek die de controle doorstonden (#1535): per tabel `titel` en `toelichting` van het
    # model, en `kop`, `rijen` en `bron` uit code, ongewijzigd zoals in de chat.
    tabellen: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _describe_call(call: dict) -> str:
    return f"{call['name']} {json.dumps(call['arguments'], ensure_ascii=False)}"


# Per eerdere berekening in de rapportprompt; de controle ziet het hele resultaat (#397).
_MAX_BEWIJS_TEKENS = 1500


def _describe_herkomst(herkomst: list[dict]) -> str:
    """The tool calls that produced a dataset, so the report reuses that selection (#174)."""
    if not herkomst:
        return "onbekend (niet vastgelegd in dit gesprek)"
    return " → ".join(_describe_call(call) for call in herkomst)


# Per vraag in de prompt; een vraag is hoogstens MAX_MESSAGE_CHARS, de bijsturing staat vooraan (#733).
_MAX_VRAAG_TEKENS = 600


def _describe_vraag(nummer: int | None) -> str:
    return f"- Ontstaan bij vraag: {nummer}\n" if nummer else ""


def _vragen_sectie(vragen: list[str]) -> str:
    """De vragen van de gebruiker, genummerd zoals `Ontstaan bij vraag` ze telt (#733)."""
    if not vragen:
        return ""

    def regel(vraag: str) -> str:
        tekst = " ".join(vraag.split())
        return tekst if len(tekst) <= _MAX_VRAAG_TEKENS else tekst[: _MAX_VRAAG_TEKENS - 1] + "…"

    genummerd = "\n".join(f"{i}. {regel(v)}" for i, v in enumerate(vragen, 1))
    return f"""

## Vragen van de gebruiker in dit gesprek

In volgorde. Een latere vraag kan de afbakening bijsturen; zie de werkwijze.

{genummerd}
"""


def _vaste_figuren_sectie(beschrijvingen: list[str] | None) -> str:
    """De figuren uit het gesprek die het rapport toont, beschreven uit code, in de volgorde van het rapport (#993).

    None: de gebruiker koos geen figuren. Een lege lijst: wel gekozen, maar geen kwam terug."""
    if beschrijvingen is None:
        figuren = "Geen: de gebruiker koos geen figuren uit het gesprek. Het rapport heeft geen figuren."
    elif not beschrijvingen:
        figuren = "Geen: de gekozen figuren konden niet opnieuw gemaakt worden. Het rapport heeft geen figuren."
    else:
        figuren = "\n\n".join(f"### Figuur {i}\n{b}" for i, b in enumerate(beschrijvingen, 1))
    return f"""

## Vaste figuren

{figuren}
"""


def _build_system_prompt(context: dict) -> str:
    """Build the system prompt with injected dataset context.

    `context["vaste_figuren"]`, `context["vragen"]` and `context["vraag_per_key"]` are for the prompt only:
    `generate` keeps them out of the evidence. What the user said is a claim to test, not a source (#211, #733); the
    titles of the fixed figures are model text from the conversation (#993).
    """
    base = _PROMPT_PATH.read_text() if _PROMPT_PATH.exists() else ""

    vraag_per_key = context.get("vraag_per_key") or {}
    dataset_blocks: list[str] = []
    for ds in context.get("datasets", []):
        cols = "\n".join(f"  - {c['naam']} ({c['type']}): {', '.join(c['voorbeelden'])}" for c in ds["columns"])
        dataset_blocks.append(
            f"### {ds['data_key']}\n- Rijen: {ds['row_count']}\n{_describe_vraag(vraag_per_key.get(ds['data_key']))}"
            f"- Herkomst: {_describe_herkomst(ds.get('herkomst') or [])}\n"
            f"- Kolommen:\n{cols}"
        )

    datasets_section = "\n\n".join(dataset_blocks) if dataset_blocks else "Geen datasets geladen."

    instelling = context.get("instelling", "")
    topic = context.get("topic", "")
    onderwerp = (
        "Onderzoeksvraag, bevestigd door de gebruiker" if context.get("bevestigd") else "Onderwerp (onderzoeksvraag)"
    )
    berekeningen = "\n".join(
        f"- {b['tool']}({json.dumps(b['argumenten'], ensure_ascii=False, default=str)}): "
        f"{b['resultaat'] if is_bewijs_zonder_tabel(b) else b['resultaat'][:_MAX_BEWIJS_TEKENS]}"
        for b in context.get("berekeningen") or []
    )
    berekeningen_section = (
        f"""

## Eerder berekend in het gesprek

Deze uitkomsten kwamen uit de data; je mag ze in het rapport gebruiken, met dezelfde selectie.

{berekeningen}
"""
        if berekeningen
        else ""
    )

    injected = f"""

## Beschikbare datasets in deze sessie

{datasets_section}
{berekeningen_section}{_vaste_figuren_sectie(context.get("vaste_figuren"))}{context.get("vaste_tabellen") or ""}{_vragen_sectie(context.get("vragen") or [])}

## Gebruikerscontext
- Instelling: {instelling or "niet opgegeven"}
- {onderwerp}: {topic or "niet opgegeven"}

{rapportvorm.lengteregel(context.get("vorm") or rapportvorm.STANDAARD)}
"""
    return base + injected


async def generate(
    session: dict,
    emit: Emit,
    model: str | None = None,
    stop_event: asyncio.Event | None = None,
    author: str | None = None,
    onderzoeksvraag: str | None = None,
    beurten: frozenset[int] | None = None,
    figuren: tuple[str, ...] = (),
    soorten: dict[str, str] | None = None,
    vorm: str = rapportvorm.STANDAARD,
    tabellen: tuple[str, ...] = (),
) -> ReportSpec:
    """Generate a report from the loaded session data.

    The report must agree with its own data (#175). If it does not, the model
    gets one correction; a report that still contradicts its data is refused.
    `onderzoeksvraag` is what the user confirmed before generating (#750): it becomes
    the topic, the title and the research question, instead of the first question.
    `beurten` are the turns with data the user kept (`rapportselectie.kies`, #908); None is the whole conversation.
    The report then rests on a view of the conversation without the others, so nothing of them reaches it.
    `figuren` are the ids of the figures from the conversation the user chose (#993): they are the report's figures.
    `soorten` maps a figure id to another chart type the user chose (#996, checked in `rapportselectie.kies`).
    `vorm` is the form the user chose (#997, `rapportvorm.kies_vorm`): the model gets only its length rule, the order of
    the sections is code (reportHtml.js), and the checks are the same for both forms.
    `tabellen` are the ids of the tables from the conversation the user chose (#1535, checked in `rapportselectie.kies`):
    read here from the text the server wrote, before the view without the other turns, and checked cell by cell.
    """
    chattabellen = rapportselectie.vaste_tabellen(session, tabellen) if tabellen else None
    if beurten is None:
        return await _genereer(
            session, emit, model, stop_event, author, onderzoeksvraag, figuren, soorten, vorm, chattabellen
        )
    uitgave = rapportselectie.beperk(session, beurten)
    logger.info("RAPPORT selectie  beurten=%d  keys=%d", len(beurten), len(uitgave["data_keys"]))
    # Ook wat een tool over "beschikbare data" zegt (tools/fouten.py) gaat alleen over wat in het rapport mag.
    with store.gesprek(lambda: uitgave["data_keys"]):
        return await _genereer(
            uitgave, emit, model, stop_event, author, onderzoeksvraag, figuren, soorten, vorm, chattabellen
        )


async def _genereer(
    session: dict,
    emit: Emit,
    model: str | None,
    stop_event: asyncio.Event | None,
    author: str | None,
    onderzoeksvraag: str | None,
    figuren: tuple[str, ...] = (),
    soorten: dict[str, str] | None = None,
    vorm: str = rapportvorm.STANDAARD,
    chattabellen: list[rapportselectie.ChatTabel] | None = None,
) -> ReportSpec:
    await herstel_data(session, emit)
    context = build_dataset_context(session)
    if onderzoeksvraag:
        context["topic"] = onderzoeksvraag
        context["bevestigd"] = True

    if not context["datasets"]:
        raise Gebruikersfout("Geen datasets geladen. Stel eerst een vraag waarvoor data wordt opgehaald.")

    # Een KPI of afgeleid getal uit het gesprek is bewijs, alleen als toolresultaat (#397).
    bewijs = rekenbewijs(session)
    context["berekeningen"] = bewijs
    # De gekozen figuren uit het gesprek, opnieuw gemaakt op de herstelde data (#993), in het gekozen type (#996).
    vast = await maak_figuren(session, figuren, stop_event, soorten)
    if stop_event is not None and stop_event.is_set():
        raise RapportGeannuleerd
    # De waarden van de figuren uit code zijn bewijs, zoals een toolresultaat; hun titels niet (#211).
    figuurbewijs = [b for f in vast.figuren for b in f.bewijs]
    # De vraag van de gebruiker is een bewering om te toetsen, geen bewijs (#211): een getal erin dekt geen getal
    # in het rapport, ook niet als de gebruiker haar als onderzoeksvraag bevestigde (#750).
    dataset_context = json.dumps({k: v for k, v in context.items() if k != "topic"}, default=str)
    # De gekozen tabellen uit het gesprek (#1535): elke cel door de controles, tegen het bewijs van de gekozen beurten.
    # Hun data telt daarna ook als bewijs voor de toelichting, want de getallen van een geslaagde tabel staan erin.
    datakeys = [ds["data_key"] for ds in context["datasets"] if ds.get("data_key")]
    databewijs = report_tabellen.databewijs(datakeys) if chattabellen else []
    tabellen, tabelvoorbehoud = report_tabellen.controleer(
        list(chattabellen or []), [dataset_context, *(b["resultaat"] for b in bewijs), *figuurbewijs, *databewijs]
    )
    tabelbewijs = databewijs if tabellen else []
    # De beschrijving van de figuren noemt hun titels (modeltekst uit de chat), de tabellen zijn tekst uit de chat en de
    # vragen zijn wat de gebruiker zei: alleen in de prompt, niet in `context`, dat de controles als bewijs lezen.
    prompt_context = {
        **context,
        "vaste_figuren": [f.beschrijving for f in vast.figuren] if figuren else None,
        "vaste_tabellen": report_tabellen.vaste_tabellen_sectie(
            tabellen if chattabellen else None, len(tabelvoorbehoud)
        ),
        "vragen": gebruikersvragen(session),
        "vraag_per_key": dict(session.get("data_vraag") or {}),
        "vorm": vorm,
    }
    messages: list[dict] = [
        {"role": "system", "content": _build_system_prompt(prompt_context)},
        {"role": "user", "content": "Stel een professioneel rapport op dat antwoord geeft op de onderzoeksvraag."},
    ]
    # De figuren van het rapport: precies de gekozen figuren uit het gesprek, het model tekent er geen (#993).
    figures = [f.figure_json for f in vast.figuren]
    # Per figuur de bronregel eronder, uit de key die de grafiek tekende (#569).
    figuurbronnen = [figuurbron(f.data_key, f.indeling) for f in vast.figuren]
    # Per figuur de periode van haar rijen (startjaren), voor de rapporttitel (#893).
    figuurperioden = [figuurperiode(f.data_key) for f in vast.figuren]
    # De keys die de rapportrun las: haar bevragingen, de figuren en de tabellen die in het rapport komen (#738).
    gelezen: list = [*(k for f in vast.figuren for k in f.keys), *(k for t in tabellen for k in t.keys)]

    async def lees_stap(call: ToolCall, result: str, figure) -> None:
        # Een figuur van het model telt niet: het heeft geen grafiektool, en noemt het er toch een, dan valt ze weg.
        _log_tool_call(call.name, call.args, result)
        gelezen.extend(stapkeys(result))

    def check(text: str, tool_results: list[str]) -> list[str]:
        # De controles oordelen over wat het model schreef, niet over het voorbehoud uit code (#578).
        spec = _parse_spec_from_response(
            text,
            figures,
            context,
            author,
            figuurbronnen,
            met_voorbehoud=False,
            periode=figuurperioden,
            tabellen=tabellen,
        )
        bronnen = [*tool_results, dataset_context, *(b["resultaat"] for b in bewijs), *figuurbewijs, *tabelbewijs]
        return report_problems(spec, figures, bronnen)

    result = await tool_loop(
        messages,
        model=model or MODEL,
        tools=_REPORT_TOOLS,
        emit=emit,
        stop_event=stop_event,
        max_iterations=_MAX_TOOL_ITERATIONS,
        max_result_chars=_MAX_TOOL_RESULT_CHARS,
        on_tool_result=lees_stap,
        check=check,
        correction=_correction,
        keep_partial=lambda: bool(figures),
        recept_van=van_session(session),
    )
    if result.aborted:
        raise RapportGeannuleerd
    if result.exhausted:
        # Geen antwoord, dus geen tekst die de controle zag: anders een lege schil (#189, #754).
        logger.error("RAPPORT GEWEIGERD: stappenbudget op zonder antwoord")
        raise RapportGeweigerd(RAPPORT_ONAF)
    problems = result.problems
    if result.partial_error:
        # De modelfout trof de herkansing of een ronde vóór het antwoord: de tekst die overbleef, zag de controle
        # dan niet (opnieuw). Een rapport gaat alleen door op tekst die zij goedkeurde (#754).
        problems = check(result.text, result.tool_results)
    # Alleen een hard probleem houdt het rapport tegen; een zacht wordt een waarschuwing (#207).
    if harde(problems):
        logger.error("RAPPORT GEWEIGERD: controles=%s", controlenamen(problems))
        logger.debug("RAPPORT MELDINGEN  %s", problems)
        raise RapportGeweigerd
    if result.partial_error:
        # De fout zelf staat onder een fout-ID in het log (agent/loop.py); hier geen soort fout die niet optrad.
        await emit(
            {
                "type": "toast",
                "message": "Rapport deels gegenereerd door een fout bij het model. Figuren tot nu toe bewaard.",
                "level": "warning",
            }
        )
    if problems:
        logger.warning("RAPPORT MET WAARSCHUWING: controles=%s", controlenamen(problems))
        logger.debug("RAPPORT MELDINGEN  %s", problems)
        await emit({"type": "toast", "message": "Let op: " + " ".join(meldingen(problems)), "level": "warning"})
    # Bronnen, definities, voorbehoud en dataversie van wat het rapport gebruikte, niet van het hele gesprek (#738).
    gebruikt = {**context, "datasets": gebruikte_datasets(context["datasets"], gelezen, bewijs, result.text)}
    spec = _parse_spec_from_response(
        result.text,
        figures,
        gebruikt,
        author,
        figuurbronnen,
        periode=figuurperioden,
        voorbehoud=[*vast.voorbehoud, *tabelvoorbehoud],
        tabellen=tabellen,
    )
    # Na de controles: "ten minste" bij een getal dat in een stap of berekening een ondergrens is (#1482).
    stappen = list(getattr(result, "tool_results", None) or [])
    spec = met_ondergrenzen(spec, [*stappen, *(b["resultaat"] for b in bewijs)])
    # Een bron zonder tabel in de store (de mbo-indicatoren) staat erbij als het rapport een getal uit haar uitvoer noemt (#1077).
    spec.bronnen = [*spec.bronnen, *(b for b in bewijsbronnen(bewijs, result.text) if b not in spec.bronnen)]
    keys = [ds["data_key"] for ds in gebruikt["datasets"] if ds.get("data_key")]
    spec.manifest = manifest.bouw(
        model or MODEL,
        keys,
        model_versie=getattr(result, "model_versie", None),
        username=session.get("username"),
        vorm=vorm,
    )
    spec.vorm = vorm
    # Wat gevraagd was, in de woorden van de gebruiker: de bevestigde vraag, anders de laatste vraag eerst (#734).
    onderwerp = str(context.get("topic") or "")
    vragen = [onderwerp] if context.get("bevestigd") else [*reversed(gebruikersvragen(session)), onderwerp]
    spec.afwijkingen = afwijkingen(vragen, spec.visualisaties, [*gelezen, *keys])
    log_publicatie(RAPPORT, keys, spec.manifest, username=session.get("username"))
    return spec


def _correction(problems: list[str]) -> str:
    return (
        "Je rapport klopt niet met de data die je hebt opgehaald:\n"
        + "\n".join(f"- {p}" for p in problems)
        + "\nHerstel dit: gebruik alleen getallen uit de toolresultaten en beschrijf wat de "
        "grafieken tonen. Geef daarna opnieuw het volledige JSON-blok."
    )


def _log_tool_call(name: str, args: dict | None, result: str) -> None:
    """Log what the report fetched: a misfilter must be traceable afterwards (#174).

    Argument values and tool messages carry text from the question, so INFO gets only the argument
    names, lengths and hashes; the arguments themselves go to DEBUG (#475).
    """
    try:
        parsed = json.loads(result)
        outcome = f"totaal_rijen={parsed.get('totaal_rijen')}" if isinstance(parsed, dict) else "ok"
    except (TypeError, ValueError):
        outcome = tekst_kenmerk(result, "melding_")
    argumenten = json.dumps(args, ensure_ascii=False)
    namen = ",".join(sorted(args or {}))
    logger.info("RAPPORT TOOL %s argumenten=%s %s %s", name, namen, tekst_kenmerk(argumenten, "args_"), outcome)
    logger.debug("RAPPORT TOOL %s args=%s", name, argumenten)


def _extract_json_object(text: str) -> dict:
    """Extract the last top-level JSON object from text, handling nested braces.

    strict=False: models put a raw newline or tab inside a string value ("Invalid control
    character", #166); the content is intact, so it is read instead of refused.
    """
    # Try fenced code block first (greedy — captures the whole JSON)
    fence_match = re.search(r"```(?:json)?\s*(\{.+\})\s*```", text, re.DOTALL)
    if fence_match:
        return json.loads(fence_match.group(1), strict=False)

    # Find the last { and scan for its matching }
    candidates: list[str] = []
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        depth = 0
        for j in range(i, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[i : j + 1])
                    break

    # Return the largest candidate that parses as JSON with a "title" key
    for candidate in reversed(candidates):
        try:
            obj = json.loads(candidate, strict=False)
            if isinstance(obj, dict) and "title" in obj:
                return obj
        except json.JSONDecodeError:
            continue

    # Fallback: try the largest candidate
    for candidate in sorted(candidates, key=len, reverse=True):
        try:
            return json.loads(candidate, strict=False)
        except json.JSONDecodeError:
            continue

    return {}


def _parse_spec_from_response(
    response: str,
    figures_json: list[str],
    context: dict,
    author: str | None = None,
    figuurbronnen: list[dict | None] | None = None,
    *,
    met_voorbehoud: bool = True,
    periode: list[tuple[int, int] | None] | None = None,
    voorbehoud: list[str] | None = None,
    tabellen: list[rapportselectie.ChatTabel] | None = None,
) -> ReportSpec:
    """Parse the LLM response into a ReportSpec.

    `figuurbronnen` is per figuur de bronregel uit code (#569), in dezelfde volgorde als
    `figures_json`; een figuur zonder regel krijgt `bron: None`. `met_voorbehoud` zet per
    afgekapte laadkey het voorbehoud uit code vooraan in `beantwoordt_niet` (#578); de controle
    in `generate` zet het uit. `periode` is per figuur de periode van haar rijen (startjaren): de titel noemt die (#893).
    `voorbehoud` zijn regels uit code die erachter komen, zoals een figuur die niet terugkwam (#993). De figuren
    blijven zoals ze in het gesprek waren: geen bijsnijden op een periode uit een titel (#385 gold voor eigen figuren).
    `tabellen` zijn de tabellen uit het gesprek die de controle doorstonden (#1535): kop, rijen en bron komen uit code,
    ongewijzigd; van het model alleen per tabel een titel en een toelichting (`tabellen` in zijn JSON, in dezelfde
    volgorde).
    """
    spec_data: dict = {}
    with contextlib.suppress(json.JSONDecodeError, ValueError):
        spec_data = _extract_json_object(response)

    recipe = build_recipe(context.get("datasets", []))
    topic = context.get("topic", "Rapport")

    bronnen = sources_from_recipe(recipe)

    # Een bevestigde onderzoeksvraag (#750) staat vast; anders formuleert het model haar, met de vraag als terugval.
    if context.get("bevestigd"):
        onderzoeksvraag = rapportvraag(topic)
    else:
        onderzoeksvraag = (spec_data.get("onderzoeksvraag") or "").strip() or topic

    vis_meta = spec_data.get("visualisaties") or []
    visualisaties: list[dict] = []
    for idx, figure_json in enumerate(figures_json):
        meta = vis_meta[idx] if idx < len(vis_meta) else {}
        titel = in_je_vorm((meta.get("titel") or "").strip())
        visualisaties.append(
            {
                "titel": titel or f"Visualisatie {idx + 1}",
                # Getallen als in de conclusie (11.337), onder dezelfde taalregel.
                "toelichting": _in_vorm((meta.get("toelichting") or "").strip()),
                "figure_json": figure_json,
                "bron": figuurbronnen[idx] if figuurbronnen and idx < len(figuurbronnen) else None,
            }
        )

    ruw = spec_data.get("tabellen")
    tab_meta: list = ruw if isinstance(ruw, list) else []
    spec_tabellen: list[dict] = []
    for idx, tabel in enumerate(tabellen or []):
        meta = tab_meta[idx] if idx < len(tab_meta) and isinstance(tab_meta[idx], dict) else {}
        spec_tabellen.append(
            {
                "titel": in_je_vorm(str(meta.get("titel") or "").strip()) or f"Tabel {idx + 1}",
                "toelichting": _in_vorm(str(meta.get("toelichting") or "").strip()),
                # Cel voor cel zoals in de chat: geen je-vorm of getalnotatie, ook "≥" en "ten minste" blijven (#1482).
                "kop": list(tabel.kop),
                "rijen": [list(rij) for rij in tabel.rijen],
                "bron": "; ".join(tabel.bronnen),
            }
        )

    # De modeltekst in de je-vorm (#536); de onderzoeksvraag en de titel citeren de gebruiker en blijven.
    beantwoordt = _lijst_in_je_vorm(spec_data.get("beantwoordt") or [])
    beantwoordt_niet = _lijst_in_je_vorm(spec_data.get("beantwoordt_niet") or [])
    # De vraag van de gebruiker, niet een titel van het model: elke run gaf een andere (#416). Sluit de scope de
    # instelling uit, dan gaat het rapport niet over haar en noemt de titel haar niet (#1380).
    instelling = " ".join((context.get("instelling") or "").split()).casefold()
    buiten_scope = (
        bool(instelling)
        and isinstance(beantwoordt_niet, list)
        and any(instelling in " ".join(str(item).split()).casefold() for item in beantwoordt_niet)
    )
    title = rapporttitel(
        topic, context.get("instelling"), titelperiode(periode or [], onderzoeksvraag), landelijk=buiten_scope
    )
    conclusie = _conclusie((spec_data.get("conclusie") or "").strip())
    # Wat het rapport toont, om te bepalen welke brondefinities erbij horen (#422). Zonder `beantwoordt_niet`: wat
    # het rapport niet beantwoordt ("per opleidingsvorm") haalt geen definitie binnen (#1519).
    rapporttekst = "\n".join(
        [
            title,
            onderzoeksvraag,
            conclusie,
            *map(str, beantwoordt),
            *(f"{v['titel']} {v['toelichting']} {v['figure_json']}" for v in visualisaties),
            *(
                f"{t['titel']} {t['toelichting']}\n{tabel.tekst}"
                for t, tabel in zip(spec_tabellen, tabellen or [], strict=True)
            ),
        ]
    )
    # Na de rapporttekst: het voorbehoud is geen modeltekst en haalt geen definitie binnen.
    if met_voorbehoud:
        regels = [*afkappingsregels(context.get("datasets", [])), *(voorbehoud or [])]
        beantwoordt_niet = _voorbehoud_vooraan(regels, beantwoordt_niet)

    return ReportSpec(
        title=title,
        onderzoeksvraag=onderzoeksvraag,
        # Na de teldefinities: wat een verschil met eigen cijfers kan verklaren, ook uit code (#736).
        definities=[
            *definities_uit_bron(context.get("datasets", []), rapporttekst),
            # De mbo-indicatoren hebben geen metadata in de store: hun definitie komt uit de tooluitvoer (#1518).
            *mbo_definities(context.get("berekeningen") or [], rapporttekst),
            *vergelijken(context.get("datasets", []), rapporttekst),
            # De regels onder de antwoorden waarop het rapport rust, uit het bewijs: andere definities en de
            # kruiscontrole met de tweede bron (#1256, #1259).
            *rapportdefinities(context.get("berekeningen") or []),
        ],
        beantwoordt=beantwoordt,
        beantwoordt_niet=beantwoordt_niet,
        conclusie=conclusie,
        visualisaties=visualisaties,
        tabellen=spec_tabellen,
        bronnen=bronnen,
        auteur=(author or "").strip(),
        datum=_nl_datum(),
    )


def _conclusie(tekst: str) -> str:
    """De conclusie in de vorm van de app: je-vorm, en getallen als in tekst en grafiek (248.930, BEV-10).

    Dezelfde taalregel als het chatantwoord (`run._antwoordtekst`, #326): een Engelse conclusie houdt de
    notatie van het model. Zonder de stappen van de run: codes en jaren herkent `nl_notatie` aan hun vorm
    en het woord ervoor; de grondingscontrole leest 248930 en 248.930 als hetzelfde getal."""
    return _in_vorm(tekst)


def _in_vorm(tekst: str) -> str:
    """Modeltekst in de je-vorm, en niet-Engelse tekst met de Nederlandse getalnotatie (3.303, 6,4).

    Voor de conclusie, de toelichting bij een grafiek en de items van `beantwoordt` en `beantwoordt_niet`, zodat het
    rapport niet 11337 naast 11.337 toont. Jaartallen (2023/24, in 2025) blijven zoals ze zijn."""
    return in_je_vorm(tekst if taal(tekst) == "en" else nl_notatie(tekst))


def _voorbehoud_vooraan(regels: list[str], items: list[str] | str) -> list[str]:
    """De regels uit code vóór wat het model als niet beantwoord noemde, altijd als lijst (#583).

    Het model geeft `beantwoordt_niet` meestal als lijst, maar mag één string teruggeven: die telt als
    één item. Ook zonder regels komt die als lijst terug — `ReportSpec.beantwoordt_niet` is een lijst en
    de export mapt erover."""
    return [*regels, *(items if isinstance(items, list) else [items])]


def _lijst_in_je_vorm(items):
    """Een lijst uit de JSON van het model met elke tekst in de je-vorm en de getalnotatie van `_in_vorm`; wat geen
    tekst of lijst is, blijft."""
    if not isinstance(items, list):
        return items
    return [_in_vorm(item) if isinstance(item, str) else item for item in items]
