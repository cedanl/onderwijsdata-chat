import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, TypedDict, TypeVar, Unpack, cast

import plotly.io as pio

from core.config import (
    MAX_TOOL_ITERATIONS,
    MODEL,
    RUN_SLOW_S,
    RUN_TIMEOUT_S,
    SEARCH_CATALOG_LIMIT,
    TOOL_RESULT_MAX_CHARS,
)
from core.errors import log_interne_fout
from core.logging_util import tekst_kenmerk
from core.metrics import meet_herkansing, meet_ingehouden
from tools import LABELS, SCHEMAS, afbreken, cbs_standaard, herlaad, ho_markers
from tools.csv_export import export_key, geen_export_reden
from tools.verklaring_markers import vraagt_verklaring

from . import (
    controlestappen,
    figuurstappen,
    formulier,
    formulierroute,
    gespreksafbakening,
    manifest,
    modelformulier,
    plankaart,
    recepten,
    verschilverklaring,
    vervolgvragen,
)
from .aanspreekvorm import in_je_vorm
from .antwoordsoort import GEWEIGERD_ANTWOORD, LEEG_ANTWOORD, Antwoordsoort, Eindtekst
from .antwoordtaal import taalinstructie
from .beurtbewijs import eerdere_antwoorden
from .bronkeuze import met_bronregel
from .bronvermelding import (
    actualiteitsregels,
    bronlinks_van,
    bronnen_van,
    buiten_bronnensectie,
    vervolgbronnen,
    zonder_eigen_bronnen,
)
from .budget import AFRONDEN, DEELANTWOORD, zonder_antwoord
from .citaties import citaties
from .codeverzoek import codeblok, is_codeverzoek, met_code, onthoud
from .controleoverzicht import overzicht
from .controles import antwoordcontrole, correctie, geschreven_taal, maak_getalcontrole
from .datasetcontext import herstel_data_voor_beurt
from .genoemde_bronnen import genoemde_bronnen
from .getalnotatie import heeft_tabel, nl_notatie, versienummers
from .grounding import getalregel
from .history import afgeronde_stappen, trim, zonder_vaste_blokken
from .instellingswissel import eerdere_instellingen, wisselcontext
from .interpretatie import interpretatie_bij, is_vervolgvraag
from .kernzinnen import kernzin_eerst, voorbehoud_bij
from .loop import LoopResult, ToolCall, tenzij_gestopt, tool_loop
from .metatekst import zonder_toolnamen
from .models import build_system
from .niet_meegeteld import regel as niet_meegeteld_regel
from .ondergrenstekst import met_ondergrens
from .periodetekst import periodecode_als_label
from .po_vraag import po_vraag
from .premisse import premisse_bij, premisse_instructie
from .probleem import INGEHOUDEN, controlenamen, harde, meldingen, niet_op_tijd
from .publicatie import ANTWOORD, FIGUUR, log_publicatie
from .schrappen import zonder_ongedekte_zinnen
from .scopevraag import Kaart
from .selectie import data_keys
from .session_data import record_data_key, record_rekenbewijs, voeg_controlebewijs_toe, vorige_databeurt
from .stream import Emit
from .tabelnoot import met_tabelnoot
from .tekens import zonder_citaatkop
from .telling import met_telling
from .terugval import met_terugval
from .timebox import harde_grens, timebox
from .uitgangspunt import uitgangspunt_en_rest
from .vaste_antwoorden import scope_uitleg, sentinelvraag, weigering
from .vaste_maat import vaste_maat
from .vaste_vragen import vaste_vragen
from .verklaringsverzoek import verklaringinstructie
from .vo_school import vo_schoolvraag
from .vorige_werkwijze import werkwijze_vorige_databeurt
from .zelfcorrectie import zonder_zelfcorrectie

logger = logging.getLogger(__name__)

# LEEG_ANTWOORD en GEWEIGERD_ANTWOORD staan bij hun soort in agent/antwoordsoort.py.
# LiteLLM zet Anthropics "refusal" om naar "content_filter"; Azure OpenAI stuurt dat zelf. "refusal" staat erbij
# voor het geval LiteLLM die waarde ooit doorgeeft.
_WEIGERREDENEN = frozenset({"content_filter", "refusal"})

_TOOL_LIMITS: dict[str, int] = {"search_catalog": SEARCH_CATALOG_LIMIT}
_MAX_TOOL_RESULT_CHARS = TOOL_RESULT_MAX_CHARS

_F = TypeVar("_F", bound=Callable[..., Any])


# LiteLLM bug: transform_request for ollama_chat converts tool_calls in history
# messages but never writes them to the output Ollama message, causing orphaned
# tool-result messages on the second LLM call. Patch it here.
def _ollama_patched_transform(orig_transform: _F) -> _F:
    """Wikkel OllamaChatConfig.transform_request zodat history-tool_calls in het uitvoerbericht komen.

    Het resultaat van LiteLLM is niet nauw getypeerd (in 1.113 `object`): een uitvoer zonder berichtenlijst blijft
    ongewijzigd, net als een lege lijst.
    """

    def _patched_transform(self, model, messages, optional_params, litellm_params, headers):
        result = orig_transform(self, model, messages, optional_params, litellm_params, headers)
        out_messages = result.get("messages") if isinstance(result, dict) else None
        if not isinstance(out_messages, list):
            return result
        for orig, out in zip(messages, out_messages, strict=False):
            if not isinstance(orig, dict) or not isinstance(out, dict):
                continue
            raw_tools = orig.get("tool_calls")
            if raw_tools and "tool_calls" not in out:
                converted = []
                for tc in raw_tools:
                    args = tc.get("function", {}).get("arguments", "{}")
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except Exception:
                            args = {}
                    converted.append({"function": {"name": tc["function"]["name"], "arguments": args}})
                out["tool_calls"] = converted
        return result

    # Zelfde signatuur als het origineel, zodat de toewijzing aan OllamaChatConfig klopt.
    return cast(_F, _patched_transform)


if MODEL.startswith(("ollama_chat/", "ollama/")):
    from litellm.llms.ollama.chat.transformation import OllamaChatConfig

    OllamaChatConfig.transform_request = _ollama_patched_transform(OllamaChatConfig.transform_request)


async def _handle_figure(name: str, figure, session: dict, emit: Emit) -> None:
    """Store *figure* with the current turn and emit a figure event.

    Alleen bij de beurt: een lijst van alle figuren van de verbinding werd nooit gelezen en groeide buiten het
    STORE_MAX_MB-budget (#546, #790).
    """
    if figure is None:
        return
    session.setdefault("turn_figures", []).append(figure)
    await emit(
        {
            "type": "figure",
            "label": LABELS.get(name, name),
            "figure_json": pio.to_json(figure),
        }
    )


async def _handle_plan(
    call: ToolCall,
    turn_history: list[dict],
    messages: list[dict],
    session: dict,
    emit: Emit,
    steps: list[tuple[str, str]],
) -> str:
    """Beëindig de beurt met de plankaart (#1268): het plan wacht in de sessie op "Klopt, ga door" of "Pas aan".

    De kaart komt uit code (agent/plankaart.py); wat het model vóór de aanroep schreef, komt niet in beeld en niet op de
    kaart. Net als bij een verduidelijking gaat de uitwisseling het gesprek in (de assistentbeurt met de kaart als tekst,
    het toolresultaat "voorgelegd"), en bewaart de chatroute de beurt niet als antwoord (`_clarified`)."""
    # Op de kaart de vraag met haar gekozen opties ("Pas aan" zet die terug); in de beurt de vraag van deze beurt.
    plan = plankaart.maak(call, _vraag_met_keuzes(messages, session), steps)
    plan["vraag"] = _laatste_vraag(messages)
    tekst = plankaart.tekst(plan["kaart"])
    for m in turn_history:
        if m.get("role") == "assistant" and any(tc.get("id") == call.id for tc in m.get("tool_calls") or []):
            m["content"] = tekst
        if m.get("role") == "tool" and m.get("tool_call_id") == call.id:
            m["content"] = plankaart.OPEN_MELDING
    messages.extend(turn_history)
    session["_clarified"] = True
    session[plankaart.OPEN] = plan
    logger.info("PLANKAART voorgelegd  bronnen=%d  sleutel=%s", len(plan["stappen"]), bool(plan["kaart"]["sleutel"]))
    await emit({"type": "message_cancel"})
    await emit({"type": "plan", "tekst": tekst, **plan["kaart"]})
    return ""


async def _handle_modelformulier(
    call: ToolCall, turn_history: list[dict], messages: list[dict], session: dict, emit: Emit
) -> str:
    """Beëindig de beurt met het formulier van het model (#1317), zoals een formulier uit code, maar zonder `vast`.

    De vragen en opties komen van het model, na de toets in code (agent/modelformulier.py), in de je-vorm; het vrije
    "Anders" voegt het formulier zelf toe. In het gesprek staat het formulier als tekst (de assistentbeurt met de
    aanroep) en het toolresultaat "voorgelegd"; tekst die het model vóór de aanroep schreef, komt niet in beeld."""
    form = formulier.maak(modelformulier.vragen(call.args))
    tekst = formulier.als_tekst(form)
    for m in turn_history:
        if m.get("role") == "assistant" and any(tc.get("id") == call.id for tc in m.get("tool_calls") or []):
            m["content"] = tekst
        if m.get("role") == "tool" and m.get("tool_call_id") == call.id:
            m["content"] = modelformulier.OPEN_MELDING
    messages.extend(turn_history)
    session["_clarified"] = True
    logger.info("MODELFORMULIER voorgelegd  vragen=%d", len(form["vragen"]))
    await emit({"type": "message_cancel"})
    await _open_formulier(form, messages, session, emit, vast=False)
    return ""


async def _herstel_vooraf(session: dict, emit: Emit, stop: asyncio.Event) -> None:
    """De data van een heropend gesprek terug in de store vóór de beurt (#1086). Een extra: lukt het niet door een fout,
    dan gaat de beurt door zoals vóór deze stap. Een stop tijdens het herladen telt meteen."""
    try:
        await tenzij_gestopt(herstel_data_voor_beurt(session, emit), stop)
    except Exception as exc:
        log_interne_fout(exc, "herstel vooraf")


def _veilige_citaties(text: str, steps: list[tuple[str, str]]) -> list[dict]:
    """Citaties zijn geen controle: lukt het niet, dan gaat het antwoord zonder citaties (#392, #419)."""
    try:
        return citaties(text, steps)
    except Exception as exc:
        log_interne_fout(exc, "citaties")
        return []


def _veilige_bronnen(steps: list[tuple[str, str]]) -> list[str]:
    """Net als de citaties: lukt het niet, dan blijft de eigen Bronnen-sectie van het model staan (#416)."""
    try:
        return bronnen_van(steps)
    except Exception as exc:
        log_interne_fout(exc, "bronnen")
        return []


def _veilige_actualiteit(steps: list[tuple[str, str]]) -> list[str]:
    """De regels over voorlopige cijfers en een verwachte editie (#1266) zijn een extra, zoals de links."""
    try:
        return actualiteitsregels(steps)
    except Exception as exc:
        log_interne_fout(exc, "actualiteit")
        return []


def _veilige_bronlinks(steps: list[tuple[str, str]]) -> dict[str, str]:
    """De links bij de bronnen (#621) zijn een extra: lukt het niet, dan staan de bronnen er als tekst."""
    try:
        return bronlinks_van(steps)
    except Exception as exc:
        log_interne_fout(exc, "bronlinks")
        return {}


async def _veilige_controles(
    result: LoopResult, messages: list[dict], session: dict, emit: Emit, stop: asyncio.Event
) -> controlestappen.Controles:
    """De regels onder het antwoord uit code (#1256, #1259, #1267): een extra, zoals de citaties. Lukt het niet, of
    stopte de gebruiker, dan gaat het antwoord zonder. In de context van de beurt: dezelfde zoekpoort en standaard.

    De stappen van code worden geen data van het gesprek (geen `data_keys`): een rapport of een heropend gesprek rust
    niet op een key die het model nooit zag, en hoeft die dus ook niet terug te halen. Hun getallen en de regel staan in
    het bewijs (`voeg_controlebewijs_toe`). Een stap met een tabel krijgt wel een recept van deze gebruiker
    (`_onthoud_controlestap`), zodat haar CSV-knop werkt (#1275)."""
    if not result.steps or stop.is_set():
        return controlestappen.Controles()
    try:
        with ho_markers.beurtvraag(_poortvraag(messages, session)), cbs_standaard.gesprek(_vragen(messages)):
            gestopt, controles = await tenzij_gestopt(
                controlestappen.voer_uit(result.steps, emit, partial(_onthoud_controlestap, session)), stop
            )
    except Exception as exc:
        log_interne_fout(exc, "controlestappen")
        return controlestappen.Controles()
    if gestopt or controles is None:
        return controlestappen.Controles()
    voeg_controlebewijs_toe(session, controles.bewijs())
    return controles


async def _onthoud_controlestap(session: dict, call: ToolCall, result: str, figure) -> None:
    """De tabel van een controlestap met een CSV-knop (`export_key`) krijgt een recept van deze gebruiker (#1275).

    Zonder recept gaf de knop meteen een 404: de export geeft alleen een key vrij waar de gebruiker een recept van heeft.
    Het recept komt uit de aanroep die code zelf deed, nooit uit de client, en is als controle gemarkeerd: geen
    `data_keys`, geen data van het gesprek (`recepten.CONTROLESTAP`)."""
    try:
        key = export_key(call.name, result)
        if key is None or (recept := herlaad.recept(key, {"name": call.name, "arguments": call.args})) is None:
            return
        recepten.onthoud_controlestap(session.get("username"), key, recept)
    except Exception as exc:
        # Een extra, zoals de regel zelf: zonder recept blijft de regel staan, alleen de CSV-knop werkt dan niet.
        log_interne_fout(exc, "recept controlestap")


def _veilig_hoofdgetal(session: dict, result: LoopResult, controles: controlestappen.Controles) -> dict | None:
    """Het ene hoofdgetal onder dit antwoord, voor "Wijkt af van je eigen cijfer?" (#1258); een extra, faalt zacht."""
    try:
        return verschilverklaring.onthoud(session, result.steps, controles)
    except Exception as exc:
        log_interne_fout(exc, "hoofdgetal")
        return None


def _veilige_vaste_maat(steps: list[tuple[str, str]]) -> dict | None:
    """Het label "Vaste maat" (#1242) is een extra, net als de citaties: lukt het niet, dan gaat het antwoord zonder."""
    try:
        return vaste_maat(steps)
    except Exception as exc:
        log_interne_fout(exc, "vaste maat")
        return None


def _veilige_vervolgbronnen(tekst: str, session: dict) -> tuple[list[str], dict[str, str]]:
    """De bronregels van eerder geladen data die een antwoord zonder toolaanroep noemt (#975); faalt zacht, als hierboven."""
    try:
        return vervolgbronnen(tekst, vorige_databeurt(session), session.get("data_bronnen"))
    except Exception as exc:
        log_interne_fout(exc, "vervolgbronnen")
        return [], {}


# Hoogstens één formulier voor één vraag, uit code of van het model (#1304, besluit 4); daarna gaat het model door met
# aannames, die het onder "Uitgangspunt" noemt.
_MAX_CLARIFY_RONDES = formulier.MAX_RONDES

# De optielabels van de kaarten uit code in deze reeks: een keuze daaruit telt niet voor de zoekpoort (#968).
_CODE_OPTIES = "clarify_code_opties"


async def _open_formulier(form: dict, messages: list[dict], session: dict, emit: Emit, *, vast: bool) -> None:
    """Zet het formulier open in de sessie en stuur het naar de browser (#1306).

    De sessie onthoudt hoe het gesprek erbij stond (`na`, de keuzes, het aantal rondes), zodat "Wijzig" het antwoord op
    dit formulier kan vervangen zonder dat de eerste keuze in de vraag blijft hangen."""
    session[formulier.OPEN] = {
        **form,
        "na": len(messages),
        "rondes": session.get("clarify_rondes", 0),
        "keuzes": list(session.get("clarify_keuzes", [])),
    }
    # `vast`: het formulier komt uit code, dus de frontend noemt er geen model onder (#1111).
    await emit(
        {"type": "clarification", "id": form["id"], "vragen": form["vragen"], **({"vast": True} if vast else {})}
    )


async def _vaste_verduidelijking(kaarten: list[Kaart], messages: list[dict], session: dict, emit: Emit) -> str:
    """Het formulier uit code (#348, #1306): alle open slots samen, zonder modelronde.

    De vragen komen als assistentbeurt in het gesprek, zodat de antwoorden erna hun context hebben; `_clarified` laat
    de chatroute de beurt niet als gewoon antwoord bewaren."""
    logger.info("SCOPEVRAAG  slots=%s", ",".join(k.slot for k in kaarten))
    form = formulier.maak(
        [
            formulier.vraag(k.slot, k.vraag, k.opties, kop=k.kop, meerdere=k.meerdere, alleen_bij=k.alleen_bij)
            for k in kaarten
        ]
    )
    messages.append({"role": "assistant", "content": formulier.als_tekst(form)})
    session.setdefault(_CODE_OPTIES, []).extend(o["label"] for v in form["vragen"] for o in v["opties"])
    session["_clarified"] = True
    session["_last_turn_tool_calls"] = []
    await _open_formulier(form, messages, session, emit, vast=True)
    return ""


def tools_for(session: dict) -> list[dict]:
    """De toolset van deze beurt. `formulier_voorleggen` (#1317) staat erin zolang de vraag geen formulier had, uit
    code of van het model; na een formulier voor deze vraag (`_MAX_CLARIFY_RONDES`) is hij er niet meer (#75, #932,
    #1306): daarna gaat het model door met aannames, in code en niet alleen in de prompt.

    Met "Geavanceerd" komt `plan_voorleggen` erbij (#1268), behalve in de beurt die een bevestigd plan uitvoert; de
    plankaart telt niet als verduidelijking. Zonder Geavanceerd is de toolset dezelfde lijst als vóór #1268."""
    tools = [*SCHEMAS, modelformulier.SCHEMA] if session.get("clarify_rondes", 0) < _MAX_CLARIFY_RONDES else SCHEMAS
    if session.get(plankaart.AAN) and not session.get(plankaart.BEVESTIGD):
        return [*tools, plankaart.SCHEMA]
    return tools


def _tekst(content) -> str:
    return (
        " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        if isinstance(content, list)
        else str(content)
    )


def _laatste_vraag(messages: list[dict]) -> str:
    return _tekst(next((m["content"] for m in reversed(messages) if m.get("role") == "user"), ""))


def _vragen(messages: list[dict]) -> list[str]:
    return [_tekst(m["content"]) for m in messages if m.get("role") == "user"]


def _vraag_met_keuzes(messages: list[dict], session: dict) -> str:
    """De vraag van de gebruiker samen met de keuzes op de verduidelijkingskaarten die erop volgden (een keuze als
    "2023/24" noemt zelf niets): een gekozen plaats, instelling of jaar hoort bij de vraag."""
    return " ".join(_vragen(messages)[-(session.get("clarify_rondes", 0) + 1) :])


def _poortvraag(messages: list[dict], session: dict) -> str:
    """De tekst waarop de zoekpoort voor vo-context beslist (#597): de vraag met haar keuzes, zonder de keuzes op een
    kaart uit code (#968). Zo'n label is tekst van code, niet van de gebruiker: "Landelijk: mbo, hbo en wo samen"
    noemt het hbo zonder dat de vraag over vervolgonderwijs gaat."""
    vraag = (_vragen(messages)[-(session.get("clarify_rondes", 0) + 1) :] or [""])[0]
    uit_code = set(session.get(_CODE_OPTIES, []))
    # Per keuze, niet per beurt: het antwoord op een formulier is één beurt met alle keuzes (#1306).
    return " ".join([vraag, *(k for k in session.get("clarify_keuzes", []) if k not in uit_code)])


def _verklaring_gevraagd(messages: list[dict], session: dict) -> bool:
    """Vraagt de gebruiker in deze beurt om een verklaring (#1036)? Op de vraag met haar keuzes zoals de zoekpoort
    hem leest (`_poortvraag`): een antwoord op een verduidelijkingskaart houdt het verzoek, een label uit code telt
    niet. De vraag vóór deze beurt telt voor een elliptisch vervolg ("En voor wo?")."""
    vragen = _vragen(messages)
    beurt = session.get("clarify_rondes", 0) + 1
    vorige = vragen[-beurt - 1] if len(vragen) > beurt else ""
    return vraagt_verklaring(_poortvraag(messages, session), vorige)


async def _vast_vooraf(vraag: str, messages: list[dict], session: dict) -> str | None:
    """Een vast antwoord uit code, vóór elke kaart en vóór het model, met zijn soort (`Eindtekst`); anders None.

    De betekenis van -1, een vo-school (#549), of een po/so/vo-vraag zonder ho-context (#647). Die laatste alleen
    bij een nieuwe vraag: een keuze op een verduidelijkingskaart beslist het model. Het register laadt bij een
    schoolnaam of een po/so/vo-vraag over het netwerk: niet op de event loop."""
    if vast := sentinelvraag(vraag):
        return Eindtekst(vast, Antwoordsoort.SENTINEL)
    if vast := await asyncio.to_thread(vo_schoolvraag, vraag):
        return Eindtekst(vast, Antwoordsoort.VO)
    if session.get("clarify_rondes", 0):
        return None
    vragen = _vragen(messages)
    vast = await asyncio.to_thread(po_vraag, vraag, vragen[-2] if len(vragen) > 1 else "")
    return Eindtekst(vast, Antwoordsoort.SCOPE) if vast else None


def _met_kopregels(
    tekst: str, messages: list[dict], session: dict, steps: list[tuple[str, str]], antwoord: str | None = None
) -> str:
    """Bij een antwoord met data de regels uit code, op één plek in hun volgorde (#1536): de premisse (#1255), dan de
    kernzin van het model met de voorbehouden die erin horen (UWV-weging, UWV-archief, ROA hbo en wo samen, correlatie
    op weinig punten, #1320) in dezelfde alinea, dan de lezing van een vaag thema (#514), de Uitgangspunt-regel (#620)
    en wat de telling niet meetelt (#743), elk als eigen alinea, dan de rest van de modeltekst. Opent de tekst met een
    tabel, kop of lijst, dan staan de regels erboven zoals voorheen (`kernzin_eerst`).

    `antwoord` is de tekst van het model (zonder argument `tekst`): de voorbehouden kijken naar haar eerste zin. De
    lezing beslist op de modeltekst zelf: de regel mag een eigen "Ik ga uit van" van het model niet uit de eerste
    regels duwen. Op `messages`, niet op de ingekorte history: daar kunnen oude beurten uit zijn (#545). De
    Uitgangspunt-regel kijkt naar de vraag met de gekozen verduidelijkingsopties: een gekozen instelling of jaar noemde
    de gebruiker. Een fout in de premisse of de voorbehouden laat dat deel weg, niet het antwoord."""
    # Een deelantwoord houdt zijn melding bovenaan: de regels horen bij het antwoord eronder.
    deel = f"{DEELANTWOORD}\n\n"
    if tekst.startswith(deel):
        return deel + _met_kopregels(tekst.removeprefix(deel), messages, session, steps, antwoord)
    antwoord = tekst if antwoord is None else antwoord
    vraag = _laatste_vraag(messages)
    lezing = interpretatie_bij(tekst, vraag, steps, session, vervolg=is_vervolgvraag(messages))
    niet_meegeteld = niet_meegeteld_regel([result for _, result in steps]) if tekst.strip() else None
    uitgangspunt, tekst = uitgangspunt_en_rest(tekst, _vraag_met_keuzes(messages, session), steps)
    try:
        premisse = premisse_bij(vraag, steps)
    except Exception as exc:
        log_interne_fout(exc, "premisse")
        premisse = None
    try:
        voorbehoud, tekst = voorbehoud_bij(tekst, antwoord, vraag, steps)
    except Exception as exc:
        log_interne_fout(exc, "kernzinnen")
        voorbehoud = []
    return kernzin_eerst(
        tekst,
        voorbehoud=voorbehoud,
        premisse=premisse,
        kopregels=[regel for regel in (lezing, uitgangspunt, niet_meegeteld) if regel],
    )


_KOPPELTOOLS = frozenset({"relatie", "koppel_data"})


def _log_plan_overgeslagen(result: LoopResult) -> None:
    """Met Geavanceerd een koppeling zonder plankaart (#1268): het model sloeg het plan over. Mag, maar wordt geteld."""
    if any(c.get("name") in _KOPPELTOOLS for c in result.tool_calls):
        logger.info("PLANKAART overgeslagen  koppeling zonder plan")


def _berichtstart() -> dict:
    """message_start met de regel van de getalcontrole: de frontend houdt die getallen achter tot message_end (#1254)."""
    return {"type": "message_start", "getalregel": getalregel()}


def _formulierroute(vraag: str, session: dict) -> formulierroute.Route | None:
    """De route na een formulier (#1568, #1569, #1570): alleen in de beurt na een formulier, en als stuurtekst en
    toolkeuze een extra, faalt ze zacht zoals de werkwijze hieronder. Het register laadt over het netwerk: niet op de
    event loop."""
    if not session.get("clarify_rondes", 0):
        return None
    try:
        return formulierroute.route(vraag, session.get("chat_settings") or {})
    except Exception as exc:
        log_interne_fout(exc, "formulierroute")
        return None


def _veilige_werkwijze(session: dict) -> str:
    """De werkwijze van de vorige databeurt (#992) is context, geen controle: lukt het niet, dan gaat de beurt zonder."""
    try:
        return werkwijze_vorige_databeurt(session)
    except Exception as exc:
        log_interne_fout(exc, "vorige werkwijze")
        return ""


def _beurtcontext(
    vraag: str,
    session: dict,
    verklaring_gevraagd: bool,
    taalvraag: str | None = None,
    route: formulierroute.Route | None = None,
) -> str:
    """Systeemtekst voor deze vraag: de taal van het antwoord (#326), de dataset-ID's die ze noemt (#334), een
    instellingswissel in dit gesprek (#543), de werkwijze van de vorige databeurt (#992), of de gebruiker om een
    verklaring vroeg (#1036) en, na een formulier, de bron die de keuze vastlegde (`route`, #1568, #1569, #1570).

    `taalvraag` beslist de taal, als die er is: na een verduidelijkingsformulier de vraag met haar keuzes
    (`_vraag_met_keuzes`). De keuzes alleen ("Sector: mbo") hebben geen taal; dan kreeg een Engelse vraag een
    Nederlands antwoord (#1449)."""
    settings: dict = session.get("chat_settings") or {}
    delen = (
        taalinstructie(vraag if taalvraag is None else taalvraag),
        genoemde_bronnen(vraag),
        wisselcontext(settings.get("instelling"), eerdere_instellingen(session.get("turns") or [])),
        _veilige_werkwijze(session),
        verklaringinstructie(verklaring_gevraagd),
        premisse_instructie(vraag),
        route.stuurtekst if route else "",
    )
    return "\n\n".join(tekst for tekst in delen if tekst)


async def _intrekken(emit: Emit, problems: list[str]) -> None:
    # Welke controle afging, voor de afvuurfrequentie: elke herschrijving kost een modelronde (CH-01).
    logger.info("HERKANSING  controles=%s", controlenamen(problems))
    meet_herkansing()
    # De reden in gewone taal gaat mee, zodat de ingetrokken versie haar kan tonen.
    await emit({"type": "message_cancel", "reden": meldingen(problems)})
    await emit(
        {
            "type": "toast",
            "message": "Een controle vond iets om aan te passen; het antwoord wordt herschreven.",
            "level": "info",
        }
    )


def _onthoudt_code(session: dict, emit: Emit) -> Emit:
    """`emit` die de laatste datastap in de sessie onthoudt, met of zonder snippet: de code onder een codeverzoek
    (#959, #969).

    Het model ziet de snippet niet; het tool_end-event is de plek waar hij ontstaat (agent/loop.py)."""

    async def door(event: dict) -> None:
        onthoud(session, event)
        await emit(event)

    return door


def _codeblok_bij_verzoek(soort: Antwoordsoort, vraag: str, session: dict) -> str:
    """Het codeblok onder het antwoord als de vraag om code vraagt (#959); anders leeg. Niet onder een antwoord dat niet
    op de data van de beurt rust (`soort.zonder_bronnen`).

    Apart van de antwoordtekst: een getal in de code is geen bewering, dus de citaties lezen alleen de tekst (#969)."""
    if soort.zonder_bronnen or not is_codeverzoek(vraag):
        return ""
    blok = codeblok(session)
    logger.info("CODEVERZOEK  onder het antwoord  %s", tekst_kenmerk(blok, "code_"))
    return blok


async def _bewaar_stap(session: dict, emit: Emit, call: ToolCall, result: str, figure) -> None:
    record_data_key(session, result, {"name": call.name, "arguments": call.args})
    record_rekenbewijs(session, result, {"name": call.name, "arguments": call.args})
    # De stap achter de figuur, zodat het rapport haar opnieuw kan maken (#993).
    figuurstappen.leg_vast(session, call.name, call.args, result, figure)
    if figure is not None:
        # De figuur gaat met haar rijen naar de client (export, #183): herkomst in het log (#169).
        keys = [k for k in ((call.args or {}).get("data_key"),) if isinstance(k, str)]
        log_publicatie(FIGUUR, keys, username=session.get("username"))
    await _handle_figure(call.name, figure, session, emit)


async def _geschrapt_op_tijd(
    result: LoopResult,
    check: Callable[[str, list[str]], list[str]],
    getalcontrole: Callable[[str, list[str]], Sequence[str]],
    rest_s: float,
) -> LoopResult:
    """`zonder_ongedekte_zinnen` in een thread, binnen wat er van de tijdsgrens van de beurt over is.

    Het schrappen draait de getalcontrole per zin en de hele controle op de rest: synchroon hield dat de event loop
    stil (geen ping, geen /health). Is de tijd op, dan blijft het resultaat zoals het was (met een hard probleem houdt
    de app het antwoord dan in) en zegt een melding dat het niet gecontroleerd is.
    """
    if not harde(result.problems):
        return result  # dan schrapt zonder_ongedekte_zinnen niets
    try:
        async with asyncio.timeout(max(rest_s, 0)):
            return await afbreken.in_thread(zonder_ongedekte_zinnen, result, check, getalcontrole)
    except TimeoutError:
        logger.warning(
            "SCHRAPPEN AFGEBROKEN na de tijdsgrens van %ss: het antwoord blijft zoals het was", RUN_TIMEOUT_S
        )
        return replace(result, problems=[*result.problems, niet_op_tijd()])


async def _vroeg_einde(
    result: LoopResult, nieuw: list[dict], messages: list[dict], session: dict, emit: Emit, gestopt: dict
) -> str | None:
    """Het einde van een beurt zonder gewoon antwoord; None als er een gewoon antwoord is.

    `gestopt` zegt bij een gestopte run of de tijdsgrens het deed (Timebox.einde, #775).
    """
    if result.aborted == "tools":
        # Stopped while tools ran: close the open message as aborted. No
        # content key, so the client keeps the text it already has.
        await emit({"type": "message_end", "aborted": True, **gestopt})
        return ""
    if result.aborted == "stream":
        await emit({"type": "message_end", "content": result.text, "aborted": True, **gestopt})
        return result.text
    if result.halted_on:
        session["_last_turn_tool_calls"] = result.tool_calls
        if result.halted_on.name == plankaart.TOOL_PLAN:
            return await _handle_plan(result.halted_on, nieuw, messages, session, emit, result.steps)
        if result.halted_on.name == modelformulier.TOOL_FORMULIER:
            return await _handle_modelformulier(result.halted_on, nieuw, messages, session, emit)
        # halt_on in run() kent alleen het plan en het formulier: een andere naam is een fout in code, geen kaart.
        raise ValueError(f"Onbekende halt-tool: {result.halted_on.name}")
    if result.exhausted:
        text_content = zonder_antwoord(result.steps)
        # partial: the frontend offers 'Opnieuw met <ander model>' (#405). No data answer, so no sources (#416).
        await emit({"type": "message_end", "content": text_content, "actions": [], "bronnen": [], "partial": True})
        return text_content
    return None


def _antwoordtekst(result: LoopResult, antwoord: str, earlier: list[str], bronnen: list[str]) -> str:
    """De modeltekst in de vorm van de app: zonder eigen Bronnen als de app ze geeft, met Telling, de voetnoot onder een
    tabel met onderdrukte cellen (#811), de regel over een landelijke ROA-terugval (#1100) en de regel over de
    bronkeuze van een vaste maat (#667).

    Elk antwoord krijgt een CBS-periodecode als jaar (2023SJ00 wordt 2023/24, #989). Alleen een antwoord dat niet
    Engels is, krijgt de Nederlandse getalnotatie (#326), de je-vorm (#536) en "ten minste" of "≥" bij een getal dat
    een ondergrens is (#1438); de taal komt van `geschreven_taal`, net als in de controle. Een eigen Bronnen-sectie
    die blijft, citeert brontitels: daar blijven een u-vorm en een periodecode staan, net als in de Telling die de app
    eronder zet."""
    tekst = zonder_citaatkop(zonder_toolnamen(zonder_eigen_bronnen(antwoord, bronnen)))
    tekst = buiten_bronnensectie(tekst, periodecode_als_label)
    if geschreven_taal(antwoord) != "en":
        tekst = buiten_bronnensectie(nl_notatie(tekst, result.steps, earlier, versienummers(bronnen)), in_je_vorm)
        tekst = buiten_bronnensectie(tekst, partial(met_ondergrens, tool_results=result.tool_results))
    tekst = met_tabelnoot(met_telling(tekst, result.tool_results), result.tool_results)
    return met_bronregel(met_terugval(tekst, result.tool_results), result.steps)


def _vast_antwoord(result: LoopResult, antwoord: str, vraag: str, earlier: list[str], session: dict) -> str | None:
    """Een vast antwoord uit code in plaats van de modeltekst: de weigering of de scope-uitleg (BEV-12)."""
    return weigering(antwoord, result.tool_calls, eerder_gesprek=bool(earlier or session.get("data_keys"))) or (
        scope_uitleg(antwoord, result.tool_results, vraag)
    )


def _eindtekst(
    result: LoopResult, antwoord: str, vraag: str, earlier: list[str], session: dict, model: str, bronnen: list[str]
) -> Eindtekst:
    """Het antwoord zoals de gebruiker het ziet: weigering, scope-uitleg of antwoord met Telling, of ingehouden. Met de
    soort die deze keuze maakt (`Eindtekst`): de rest van de beurt leest die, niet opnieuw de tekst.

    Een vast antwoord rust niet op de modeltekst: wat de controle daarin vond, houdt het niet tegen. Het vaste
    antwoord krijgt de soort van zijn tekst; een modelantwoord dat precies een vaste zin is ook (zo besliste de app
    vóór de soort al)."""
    if vast := _vast_antwoord(result, antwoord, vraag, earlier, session):
        logger.info("VAST ANTWOORD  %s  controles=%s", tekst_kenmerk(vast), controlenamen(result.problems))
        return Eindtekst(vast, Antwoordsoort.van(vast))
    text_content = _antwoordtekst(result, antwoord, earlier, bronnen)
    if result.wrapped_up:
        text_content = f"{DEELANTWOORD}\n\n{text_content}"
    # Geen antwoordtekst op INFO: het log valt buiten "gesprek verwijderen" (#475).
    logger.info("FINALE ANTWOORD  %s", tekst_kenmerk(text_content))
    logger.debug("FINALE ANTWOORD TEKST  %r", text_content[:500])
    eind = Eindtekst(text_content, Antwoordsoort.van(text_content))
    if not text_content.strip():
        # Zonder tekst: een weigering van de provider of een lege respons; opnieuw sturen geeft weer niets (CH-32).
        logger.warning("LEEG ANTWOORD  model=%s  finish_reason=%s", model, result.finish_reason)
        eind = _leeg_antwoord(result)
    if result.problems:
        logger.warning(
            "CONTROLE niet in orde of niet gecontroleerd  model=%s  controles=%s",
            model,
            controlenamen(result.problems),
        )
        logger.debug("CONTROLE MELDINGEN  %s", result.problems)
    if harde(result.problems):
        logger.warning("ANTWOORD INGEHOUDEN  model=%s  %s", model, tekst_kenmerk(eind))
        meet_ingehouden()
        return Eindtekst(INGEHOUDEN, Antwoordsoort.INGEHOUDEN)
    return eind


def _leeg_antwoord(result: LoopResult) -> Eindtekst:
    """De tekst voor een beurt zonder modeltekst: een weigering als de provider de beurt zo afsloot (#1022)."""
    if result.finish_reason in _WEIGERREDENEN:
        return Eindtekst(GEWEIGERD_ANTWOORD, Antwoordsoort.GEWEIGERD)
    return Eindtekst(LEEG_ANTWOORD, Antwoordsoort.LEEG)


def _vast(soort: Antwoordsoort) -> dict:
    """`{"vast": True}` voor een message_end met een tekst die helemaal uit code komt; anders leeg.

    Code beslist op de soort van de eindtekst: een modelantwoord waar een vaste zin in staat, is geen vaste zin en
    houdt het label."""
    return {"vast": True} if soort.uit_code else {}


@dataclass
class Controleverslag:
    """Wat de antwoordcontrole in deze beurt deed, voor het veld `controles` (#1260): de uitkomst per controle van de
    laatste controle, hoe vaak het antwoord daarna is ingetrokken en herschreven, en of de app er zinnen uit haalde."""

    per_controle: dict[str, str] = field(default_factory=dict)
    ingetrokken: int = 0
    gecorrigeerd: int = 0

    def overzicht(self, antwoord: str, citaties: list[dict]) -> dict:
        return overzicht(self.per_controle, antwoord, citaties, self.ingetrokken, self.gecorrigeerd)


class Slotvelden(TypedDict, total=False):
    """De optionele velden van `_slotbericht` (parameterobject). `soort` is de soort antwoord die de beurt koos; zonder
    soort geldt die van de tekst (`Antwoordsoort.van`)."""

    bronlinks: dict[str, str] | None
    manifest: dict | None
    vervolgvragen: list[str] | None
    code: str
    controleverslag: Controleverslag | None
    hoofdgetal: dict | None
    modelstappen: list[tuple[str, str]] | None
    soort: Antwoordsoort


def _slotbericht(
    text_content: str,
    result: LoopResult,
    herzien: list[str],
    truncated: bool,
    bronnen: list[str],
    **velden: Unpack[Slotvelden],
) -> dict:
    """Het message_end-event van een gewoon antwoord, met alleen de velden die er zijn.

    `bronnen` staat er altijd, ook leeg: zo weet de frontend dat het een nieuw antwoord is (#416).
    `bronlinks` (bronregel → bronpagina, #621) alleen als er links zijn, en nooit onder een vast antwoord.
    `code` (het codeblok bij een codeverzoek) komt onder de tekst, na de citaties: die gaan alleen over de tekst.
    `controles` (wat de antwoordcontrole deed, #1260) alleen onder een data-antwoord: met bronnen, geen vast antwoord.
    `actualiteit` (#1266) net zo: "Let op: voorlopig cijfer" en een verwachte editie die de bron zelf noemt.
    De velden na `partial` staan in `_onder_het_antwoord`."""
    soort = velden.get("soort") or Antwoordsoort.van(text_content)
    met_data = bool(bronnen) and not soort.zonder_bronnen
    cites = _veilige_citaties(text_content, result.steps)
    verslag = velden.get("controleverslag")
    controles = verslag.overzicht(result.text, cites) if verslag is not None and met_data else None
    actualiteit = _veilige_actualiteit(result.steps) if met_data else []
    bronlinks = velden.get("bronlinks")
    manifest = velden.get("manifest")
    return {
        "type": "message_end",
        "content": met_code(text_content, velden.get("code", "")),
        "actions": [],
        "bronnen": [] if soort.zonder_bronnen else bronnen,
        **({"bronlinks": bronlinks} if bronlinks and not soort.zonder_bronnen else {}),
        **({"manifest": manifest} if manifest else {}),
        **({"citaties": cites} if cites else {}),
        **({"controles": controles} if controles is not None else {}),
        **({"actualiteit": actualiteit} if actualiteit else {}),
        **({"tussentekst": herzien} if herzien else {}),
        **({"truncated": True} if truncated else {}),
        **({"partial": True} if result.wrapped_up else {}),
        **_onder_het_antwoord(soort, result, velden),
    }


def _onder_het_antwoord(soort: Antwoordsoort, result: LoopResult, velden: Slotvelden) -> dict:
    """De laatste velden van message_end: de controlemeldingen, de vervolgvragen, het hoofdgetal, de vaste maat en `vast`.

    `vaste_maat` (#1242) alleen als elke datastap een get_maat was, uit de stappen en het recept; nooit onder een tekst
    uit code (#565) of een ingehouden antwoord: die rusten niet op de maat. Het leest `modelstappen` als die er zijn:
    de stappen van het model, zonder de stappen van code onder het antwoord (#1271). Een andere definitie of de DUO-kant
    van een bronpaar verandert de route van het hoofdgetal niet; `result.steps` draagt ze wel, voor de citaties."""
    vervolg = velden.get("vervolgvragen")
    hoofdgetal = velden.get("hoofdgetal")
    stappen = velden.get("modelstappen")
    return {
        # Een vast antwoord rust niet op de modeltekst: de meldingen over die tekst horen er niet onder.
        **({"controle": meldingen(result.problems)} if result.problems and not soort.vast_antwoord else {}),
        **({"vervolgvragen": vervolg} if vervolg else {}),
        # Precies één hoofdgetal uit een vaste maat of een enkele selectie: de knop "Wijkt af van je eigen cijfer?"
        # (#1258). Nooit onder een vast of ingehouden antwoord.
        **({"hoofdgetal": hoofdgetal} if hoofdgetal and not soort.zonder_bronnen else {}),
        **(
            {"vaste_maat": maat}
            if not (soort.zonder_bronnen or soort.uit_code)
            and (maat := _veilige_vaste_maat(result.steps if stappen is None else stappen))
            else {}
        ),
        **_vast(soort),
    }


def _log_export(text_content: str, steps: list[tuple[str, str]]) -> None:
    """Per antwoord: staat er een tabel in, en welke stap leverde een exporteerbare tabel (#544)?

    De CSV-knop onder een tabelantwoord ontbrak wisselend. Alleen tellingen en toolnamen: zo is per beurt
    te meten hoe vaak een antwoord met een tabel geen tabel-key kreeg, en via welke tools het dan liep.
    Kreeg een tabelantwoord geen key, dan zegt `reden` waarom dat een keuze van de code is (#605)."""
    tabellen = [tool for tool, result in steps if export_key(tool, result)]
    tabel = heeft_tabel(text_content)
    logger.info(
        "EXPORT  tabel_in_antwoord=%s  tabellen=%d  tabelstap=%s  tools=%s  reden=%s",
        tabel,
        len(tabellen),
        tabellen[-1] if tabellen else "-",
        ",".join(dict.fromkeys(tool for tool, _ in steps)) or "-",
        geen_export_reden(steps) if tabel and not tabellen else "-",
    )


async def _vervolgvragen(
    result: LoopResult,
    text_content: str,
    vraag: str,
    session: dict,
    met_keuzes: str | None = None,
    soort: Antwoordsoort | None = None,
) -> list[str]:
    """Vervolgvragen onder elk gewoon antwoord met data (#364): code biedt ze aan, geen keuze van het model (#539).
    De eerste twee uit de vraag zelf (zelfde maat, ander schooljaar, ontwikkeling; #615), de rest uit de dataset.

    Een weigering, een ingehouden of leeg antwoord, een deelantwoord en een afgekapt antwoord krijgen er geen.
    Wat dit gesprek al aanbood, onthoudt de sessie: een nieuw gesprek begint met een lege sessie.

    Een antwoord met toolstappen legt zijn afbakening in de sessie (#1351, #1353): de knoppen blijven erbinnen, en het
    formulier van de volgende vraag vraagt niet opnieuw wat ze vastlegt. `met_keuzes` is de vraag met haar keuzes;
    `soort` de soort antwoord die de beurt koos (zonder: die van de tekst)."""
    if (
        result.wrapped_up
        or result.finish_reason == "length"
        or (soort or Antwoordsoort.van(text_content)).zonder_bronnen
    ):
        return []
    getoond = session.setdefault("vervolgvragen_getoond", [])
    datasets: list[str] = []
    gekozen: list[str] = []
    try:
        datasets = vervolgvragen.datasets_van(result.steps)
        afbakening = None
        if result.steps:
            # Het register laadt over het netwerk als het antwoord een instelling noemt: niet op de event loop.
            afbakening = await asyncio.to_thread(
                gespreksafbakening.uit_beurt,
                met_keuzes or vraag,
                list(session.get("clarify_keuzes", [])),
                text_content,
                result.steps,
            )
            session[gespreksafbakening.SESSIE] = afbakening
        # Een dataset die nog niet getoetst is, kost een paar zoekacties in de catalogus: niet op de event loop.
        gekozen = await asyncio.to_thread(
            vervolgvragen.kies, result.steps, vraag, getoond, tekst=text_content, afbakening=afbakening
        )
    except Exception as exc:
        # Vervolgvragen zijn een extra: lukt het niet, dan gaat het antwoord zonder (zoals bij citaties).
        log_interne_fout(exc, "vervolgvragen")
    getoond.extend(gekozen)
    # Bij elk gewoon antwoord, ook zonder aanbod: zo is te tellen hoe vaak er knoppen komen, en (met datasets=) hoe
    # vaak een antwoord met data er geen kreeg. Alleen aantallen: het log houdt het bij tellingen, ook voor catalogustekst.
    logger.info("VERVOLGVRAGEN  aangeboden=%d  datasets=%d", len(gekozen), len(datasets))
    return gekozen


@dataclass
class Beurtstaat:
    """Wat de drie fasen van `run` delen: de beurt zoals de voorbereiding haar maakte, en wat de modelloop vastlegt
    voor het afwerken (`deadline`, `gestopt`)."""

    messages: list[dict]
    session: dict
    emit: Emit
    stop: asyncio.Event
    vraag: str  # het laatste bericht van de gebruiker
    model: str
    plan: dict | None  # een bevestigd plan (#1268)
    settings: dict
    history: list[dict]
    initial_history_len: int
    earlier: list[str]
    getalcontrole: Callable[[str, list[str]], Sequence[str]]
    verslag: Controleverslag
    check: Callable[[str, list[str]], list[str]]
    route: formulierroute.Route | None
    system: list[dict]
    deadline: float = 0.0
    gestopt: dict = field(default_factory=dict)

    def nieuw(self) -> list[dict]:
        """De berichten die de modelloop in deze beurt aan de history toevoegde."""
        return self.history[self.initial_history_len :]


async def run(
    messages: list[dict],
    session: dict,
    emit: Emit,
    stop_event: asyncio.Event | None = None,
    model: str | None = None,
) -> str:
    """Eén beurt: voorbereiden (of code antwoordt zelf), de modelloop, en het antwoord afwerken."""
    beurt = await _bereid_beurt_voor(messages, session, emit, stop_event, model or MODEL)
    if isinstance(beurt, str):
        return beurt
    result = await _modelloop(beurt)
    return await _werk_af(beurt, result)


async def _zonder_model(
    messages: list[dict], session: dict, emit: Emit, vraag: str, plan: dict | None, settings: dict
) -> str | None:
    """Het einde van een beurt die code zelf afhandelt, vóór het model: een vast antwoord of het formulier uit code.
    None als het model aan de beurt is."""
    # Wat code zelf beantwoordt (-1, een vo-school, een po/so/vo-vraag), krijgt geen kaart en geen model.
    if not plan and (vast := await _vast_vooraf(vraag, messages, session)):
        soort, vast = Antwoordsoort.van(vast), str(vast)
        await emit(_berichtstart())
        await emit({"type": "message_end", "content": vast, "actions": [], "bronnen": [], **_vast(soort)})
        return vast

    # De open slots (plaats of instelling, maat, fase, afbakening) komen samen in één formulier uit code, vóór het model
    # (#348, #1306), alleen bij een nieuwe vraag. Het register en de catalogus laden over het netwerk: niet op de event
    # loop. Een codeverzoek vraagt naar een stap die er al is, niet naar nieuwe data: "Geef de code" kreeg een maatkaart
    # (#969).
    if not plan and session.get("clarify_rondes", 0) < _MAX_CLARIFY_RONDES and not is_codeverzoek(vraag):
        # Wat het vorige antwoord met data vastlegde, vraagt het formulier niet opnieuw (#1353); zonder vorig antwoord
        # (een nieuw of heropend gesprek) is de aanroep die van vóór #1353.
        vorig = {"vorige": vorige} if (vorige := session.get(gespreksafbakening.SESSIE)) else {}
        kaarten = await asyncio.to_thread(vaste_vragen, _vraag_met_keuzes(messages, session), settings, **vorig)
        if kaarten:
            return await _vaste_verduidelijking(kaarten, messages, session, emit)
    return None


async def _bereid_beurt_voor(
    messages: list[dict], session: dict, emit: Emit, stop_event: asyncio.Event | None, chosen_model: str
) -> Beurtstaat | str:
    """Fase 1: de beurt voorbereiden. Beantwoordt code de vraag zelf of legt ze een formulier voor, dan is dat het
    einde van de beurt (een str); anders de beurtstaat voor de modelloop: de ingekorte history, de systeemtekst en de
    antwoordcontrole."""
    settings: dict = session.get("chat_settings") or {}
    last_user_msg = _laatste_vraag(messages)
    logger.info("RUN START  model=%s  %s", chosen_model, tekst_kenmerk(last_user_msg, "vraag_"))
    logger.debug("RUN VRAAG  %r", last_user_msg[:200])

    # Een bevestigd plan (#1268) hervat de vraag die al door de vaste antwoorden en de kaarten uit code kwam.
    plan = session.get(plankaart.BEVESTIGD)
    if (einde := await _zonder_model(messages, session, emit, last_user_msg, plan, settings)) is not None:
        return einde

    # Zonder de Uitgangspunt-regel en het Telling-blok van eerdere antwoorden: die zet de app er zelf bij (#1083).
    history, was_trimmed = trim([zonder_vaste_blokken(m) for m in messages])
    if was_trimmed:
        await emit(
            {
                "type": "toast",
                "message": "Oudere berichten vallen buiten de context van het model.",
                "level": "warning",
            }
        )

    # Vóór de loop: dan maakt het correctiebericht met de verdachte getallen ze geen bron.
    # Na heropenen alleen de eigen beurten: een antwoord zonder rij in beurtbewijs schreef de client (#876).
    earlier = eerdere_antwoorden(history, session)
    said_by_user = [str(m.get("content") or "") for m in history if m.get("role") == "user"]

    # Of de gebruiker om een verklaring vroeg, beslist code één keer per beurt: voor het model en de controle (#1036).
    verklaring = _verklaring_gevraagd(messages, session)
    # Het profiel kan de instellingenlijst laden (DUO, #448): niet op de event loop.
    # De taal beslist de vraag met haar keuzes, voor het model en de controle: na een formulier is het laatste
    # bericht alleen de keuzes (#1449).
    taalvraag = _vraag_met_keuzes(messages, session)
    # Na een formulier legt de keuze de bron vast; code stuurt het model erheen (#1568, #1569, #1570). Niet bij een
    # bevestigd plan: dat legt zijn eigen laadstappen vast.
    route = None if plan else await asyncio.to_thread(_formulierroute, taalvraag, session)
    context = _beurtcontext(last_user_msg, session, verklaring, taalvraag, route)
    system = await asyncio.to_thread(build_system, settings, beurt=context)
    stop = stop_event or asyncio.Event()
    # De tools van deze beurt zien de vraag van de gebruiker: de zoekpoort voor vo-context beslist erop (#597). En
    # alle vragen van het gesprek: een uitsluiting als "zonder extranei" geldt ook voor een vervolgvraag (#653).
    getalcontrole = maak_getalcontrole(earlier, said_by_user)
    # Wat de controle deed, voor de regel "Wat is gecontroleerd" onder het antwoord (#1260).
    verslag = Controleverslag()
    # Dezelfde lijst als die van de sessie: een tool die midden in de beurt een key aanmaakt, telt voor de controle mee.
    check = antwoordcontrole(
        last_user_msg,
        earlier,
        said_by_user,
        session.get("clarify_keuzes", []),
        session.setdefault("data_keys", []),
        getalcontrole,
        verklaring,
        verslag.per_controle,
        taalvraag,
    )
    return Beurtstaat(
        messages=messages,
        session=session,
        emit=emit,
        stop=stop,
        vraag=last_user_msg,
        model=chosen_model,
        plan=plan,
        settings=settings,
        history=history,
        initial_history_len=len(history),
        earlier=earlier,
        getalcontrole=getalcontrole,
        verslag=verslag,
        check=check,
        route=route,
        system=system,
    )


async def _modelloop(beurt: Beurtstaat) -> LoopResult:
    """Fase 2: de modelloop met de tools, binnen de tijdsgrens van de beurt. Legt in de beurtstaat de deadline voor het
    schrappen vast en hoe de run eindigde (`gestopt`, Timebox.einde, #775)."""
    session, emit, stop, plan = beurt.session, beurt.emit, beurt.stop, beurt.plan
    settings, route = beurt.settings, beurt.route

    async def ingetrokken(problems: list[str]) -> None:
        beurt.verslag.ingetrokken += 1
        await _intrekken(emit, problems)

    # De plankaart (#1268): of er in deze run al geladen is, welke halt-tools er zijn en welke laadaanroep niet mag.
    stand = plankaart.Stand()
    met_plan = bool(session.get(plankaart.AAN) or plan)

    async def na_stap(call: ToolCall, uitkomst: str, figure) -> None:
        if call.name in plankaart.LAADSTAPPEN:
            stand.geladen = True
        await _bewaar_stap(session, emit, call, uitkomst, figure)

    # Het formulier van het model (#1317): wat de vraag of het profiel al vastlegt, één keer per beurt en buiten de event
    # loop (het register laadt over het netwerk); alleen nodig zolang de tool er is.
    formuliervraag = _vraag_met_keuzes(beurt.messages, session)
    formulier_vast = (
        await asyncio.to_thread(
            modelformulier.vastgelegd, formuliervraag, settings, session.get(gespreksafbakening.SESSIE)
        )
        if session.get("clarify_rondes", 0) < _MAX_CLARIFY_RONDES
        else frozenset()
    )

    def halt_afgekeurd(call: ToolCall) -> str | None:
        if call.name == plankaart.TOOL_PLAN:
            return plankaart.afgekeurd(call, session, stand)
        return modelformulier.afgekeurd(
            call,
            session,
            formuliervraag,
            settings,
            vast=formulier_vast,
            max_jaren=modelformulier.beschikbare_jaren(session),
        )

    def weiger(call: ToolCall, ronde: list[ToolCall]) -> str | None:
        if met_plan and (melding := plankaart.weigering(call, ronde, session, stand)):
            return melding
        return formulierroute.weigering(route, call)

    # De tools die de route na het formulier niet geeft (de mbo-tools bij het ho-rendement, #1570).
    tools = [t for t in tools_for(session) if not route or t.get("function", {}).get("name") not in route.zonder_tools]

    # De tijdsgrens van de beurt geldt ook voor het schrappen na de loop: dat draait een controle opnieuw.
    beurt.deadline = asyncio.get_running_loop().time() + RUN_TIMEOUT_S
    with ho_markers.beurtvraag(_poortvraag(beurt.messages, session)), cbs_standaard.gesprek(_vragen(beurt.messages)):
        async with timebox(emit, stop, RUN_SLOW_S, RUN_TIMEOUT_S) as box:
            try:
                async with harde_grens(box.afbreken_s):
                    await _herstel_vooraf(session, emit, stop)
                    if plan:
                        # De laadstappen van het plan lopen vóór de eerste modelronde: hun stappen staan in dit antwoord.
                        await emit(_berichtstart())
                    result = await tool_loop(
                        beurt.history,
                        model=beurt.model,
                        tools=tools,
                        emit=_onthoudt_code(session, emit),
                        stop_event=stop,
                        system=beurt.system,
                        stream_text=True,
                        on_llm_start=lambda: emit(_berichtstart()),
                        on_tool_result=na_stap if met_plan else partial(_bewaar_stap, session, emit),
                        tool_limits=_TOOL_LIMITS,
                        # Het modelformulier staat er altijd in: ook als de tool niet in de toolset staat, toont een
                        # aanroep geen formulier maar een melding (halt_afgekeurd).
                        halt_on=frozenset(
                            {
                                modelformulier.TOOL_FORMULIER,
                                *([plankaart.TOOL_PLAN] if met_plan else []),
                            }
                        ),
                        halt_check=halt_afgekeurd,
                        max_iterations=MAX_TOOL_ITERATIONS,
                        max_result_chars=_MAX_TOOL_RESULT_CHARS,
                        check=beurt.check,
                        correction=correctie,
                        on_correction=ingetrokken,
                        wrap_up=AFRONDEN,
                        recept_van=recepten.van_session(session),
                        vooraf=plankaart.aanroepen(plan) if plan else None,
                        weiger=weiger if met_plan or route else None,
                    )
            except TimeoutError:
                # Vastgelopen aanroep die het stopsignaal niet zag.
                result = LoopResult(aborted="tools")
            except Exception:
                # Bijvoorbeeld een rate limit na alle pogingen: wat al opgehaald is, blijft in het
                # gesprek, zodat een nieuwe poging erop voortbouwt (#431).
                beurt.messages.extend(afgeronde_stappen(beurt.nieuw()))
                raise
    if box.verlopen:
        logger.warning("RUN TIMEOUT na %ss  model=%s", RUN_TIMEOUT_S, beurt.model)

    beurt.gestopt = box.einde()
    if session.get(plankaart.AAN) and not plan and not result.halted_on:
        _log_plan_overgeslagen(result)
    return result


def _bronnen_en_links(result: LoopResult, antwoord: str, session: dict) -> tuple[list[str], dict[str, str]]:
    """De bronregels en hun links onder het antwoord, uit de stappen van de beurt."""
    bronnen = _veilige_bronnen(result.steps)
    bronlinks = _veilige_bronlinks(result.steps) if bronnen else {}
    if not result.steps:
        # Een vervolgantwoord zonder toolaanroep dat data uit een eerdere beurt noemt, houdt haar bronregels (#975).
        bronnen, bronlinks = _veilige_vervolgbronnen(antwoord, session)
    return bronnen, bronlinks


async def _werk_af(beurt: Beurtstaat, result: LoopResult) -> str:
    """Fase 3: het antwoord afwerken. Hier bepaalt de beurt de soort antwoord (`_eindtekst`), één keer; de regels uit
    code, de controlestappen, het hoofdgetal, het codeblok, de vervolgvragen en message_end lezen die soort."""
    messages, session, emit = beurt.messages, beurt.session, beurt.emit
    if (einde := await _vroeg_einde(result, beurt.nieuw(), messages, session, emit, beurt.gestopt)) is not None:
        return einde

    # Blijven alleen zinnen met een ongedekt getal over, dan vervalt alleen die zin, niet het antwoord (#619).
    rest_s = beurt.deadline - asyncio.get_running_loop().time()
    geschrapt = await _geschrapt_op_tijd(result, beurt.check, beurt.getalcontrole, rest_s)
    if geschrapt.text != result.text:
        beurt.verslag.gecorrigeerd += 1
    result = geschrapt
    # Wat het model onderweg herzag, gaat naar de redeneerkaart; het antwoord zelf herziet niets (#412).
    antwoord, herzien = zonder_zelfcorrectie(result.text)
    if herzien:
        logger.info("ZELFCORRECTIE naar redeneerkaart  herzien=%d", len(herzien))
        logger.debug("ZELFCORRECTIE TEKST  %r", herzien)
    bronnen, bronlinks = _bronnen_en_links(result, antwoord, session)
    eind = _eindtekst(result, antwoord, beurt.vraag, beurt.earlier, session, beurt.model, bronnen)
    # De soort die _eindtekst koos; de rest van de beurt leest die, ook als de tekst er regels bij krijgt.
    soort, text_content = Antwoordsoort.van(eind), str(eind)
    if result.steps and bronnen and not soort.zonder_bronnen:
        # De regels uit code, op één plek in hun volgorde (#1536): de premisse (#1255), de kernzin met haar
        # voorbehouden (#1320), dan de lezing (#514), het Uitgangspunt (#620) en "Niet meegeteld" (#743).
        text_content = _met_kopregels(text_content, messages, session, result.steps, antwoord)
    controles = controlestappen.Controles()
    if result.steps and not soort.zonder_bronnen:
        # Onder het antwoord, uit code: andere definities, de kruiscontrole en de vergelijkingsgroep (#1271). Hun
        # stappen tellen voor de citaties, de bronnen en het manifest, niet voor de modeltekst en haar controle.
        controles = await _veilige_controles(result, messages, session, emit, beurt.stop)
        text_content = controlestappen.met_regels(text_content, controles)
        bronnen = [*bronnen, *(b for b in _veilige_bronnen(controles.stappen) if b not in bronnen)]
        bronlinks = {**_veilige_bronlinks(controles.stappen), **bronlinks} if controles.stappen else bronlinks
    hoofdgetal = None if soort.zonder_bronnen else _veilig_hoofdgetal(session, result, controles)
    met_controles = replace(result, steps=[*result.steps, *controles.stappen])
    code = _codeblok_bij_verzoek(soort, beurt.vraag, session)
    session["_last_turn_tool_calls"] = result.tool_calls
    _log_export(text_content, result.steps)
    truncated = result.finish_reason == "length"
    if truncated:
        logger.warning("ANTWOORD AFGEKAPT op outputlimiet  model=%s", beurt.model)
    # Herkomst van dit antwoord: model, prompt-, catalogus- en dataversie (#345).
    mani = manifest.bouw(
        beurt.model,
        data_keys(met_controles.tool_results),
        model_versie=result.model_versie,
        username=session.get("username"),
    )
    gekozen = await _vervolgvragen(
        result, text_content, beurt.vraag, session, _vraag_met_keuzes(messages, session), soort=soort
    )
    if not soort.zonder_bronnen:
        log_publicatie(ANTWOORD, data_keys(met_controles.tool_results), mani, username=session.get("username"))
    await emit(
        _slotbericht(
            text_content,
            met_controles,
            herzien,
            truncated,
            bronnen,
            bronlinks=bronlinks,
            manifest=mani,
            vervolgvragen=gekozen,
            code=code,
            controleverslag=beurt.verslag,
            hoofdgetal=hoofdgetal,
            modelstappen=result.steps,
            soort=soort,
        )
    )
    return met_code(text_content, code)
