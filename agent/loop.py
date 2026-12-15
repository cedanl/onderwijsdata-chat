"""One tool loop for chat and report (#192).

The model answers or calls tools; the tools run, their results go back into the
conversation, and the model continues until it answers. What differs per caller
— the events around an answer, what happens to a figure, which tools exist —
comes in through hooks, so a guard on the answer (``check``) is written once
instead of three times.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from core import foutmelding, tokenbudget
from core.config import MAX_TOKENS
from core.errors import log_interne_fout
from core.geheugen import rss_mb
from core.logging_util import tekst_kenmerk
from core.metrics import meet_beurt, meet_modelaanroep, meet_stappenbudget_op, meet_tokens, meet_toolweigering
from tools import LABELS, afbreken, dispatch, fouten, outcome, store
from tools.canoniek import aanroep as _canonieke_aanroep
from tools.csv_export import export_key
from tools.snippet import Receptbron
from tools.snippet import generate as _generate_snippet

from .model_context import clamp_max_tokens
from .models import litellm_kwargs
from .probleem import controlenamen, herstelbare, niet_op_tijd
from .ratelimit import acompletion_with_backoff
from .search_trace import SearchTrace
from .selectie import data_keys
from .stream import Emit, StreamResult, Tokens, accumulate_stream
from .terugrekening import voor_model
from .timebox import grens_verstreken

logger = logging.getLogger(__name__)

# Zo lang krijgt een geannuleerde modelaanroep om zijn HTTP-verbinding op te ruimen voordat de stop doorgaat (#759).
_OPRUIMEN_S = 0.5


async def tenzij_gestopt(aanroep: Awaitable[Any], stop_event: asyncio.Event | None) -> tuple[bool, Any]:
    """`aanroep`, tenzij er eerst een stop komt: (gestopt, uitkomst) (#759).

    Het stopsignaal werd pas gezien tussen rondes en per ontvangen chunk. Tot de eerste byte van het model (tot
    `LITELLM_REQUEST_TIMEOUT`, een grens per leesoperatie) deed Annuleer niets, en hield het rapport zijn runplaats en de verbinding bezet. Wint
    de stop, dan wordt de aanroep geannuleerd; dat loopt door tot de HTTP-aanroep van litellm, die zijn verbinding
    sluit. Een afbreken van buitenaf (reset, ander gesprek) neemt de aanroep mee.
    """
    if stop_event is None:
        return False, await aanroep
    taak = asyncio.ensure_future(aanroep)
    stop = asyncio.ensure_future(stop_event.wait())
    try:
        await asyncio.wait({taak, stop}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        taak.cancel()
        raise
    finally:
        stop.cancel()
    if taak.done():
        return False, taak.result()
    taak.cancel()
    # Een fout uit de opruiming hoort bij een aanroep die niemand meer wil; niet laten rondzweven als "never retrieved".
    taak.add_done_callback(lambda t: t.cancelled() or t.exception())
    await asyncio.wait({taak}, timeout=_OPRUIMEN_S)
    return True, None


# What a tool_end event carries of the output; the full result stays in the loop.
_EVENT_OUTPUT_CHARS = 2000

# Een stap met deze uitkomst leverde geen data en krijgt geen codefragment (#1072); een leeg filter wel: het toont hoe.
_ZONDER_SNIPPET = frozenset({"error", "buiten_scope"})


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON as the model sent it
    args: dict | None  # parsed; None when not a JSON object

    @property
    def key(self) -> str:
        """De identiteit van de aanroep: het canonieke plan, niet de letterlijke modeljson (#342).

        Dezelfde selectie in een andere spelling (sleutelvolgorde, `__in` met één waarde,
        een andere periodenotatie) deelt zo één uitvoering, één snippet en één figuur.
        """
        if self.args is None:
            return f"{self.name}:{self.arguments}"
        return _canonieke_aanroep(self.name, self.args)


def _figure_identity(figure: Any) -> str:
    """Wat de gebruiker ziet, niet hoe het model de argumenten schreef (#327).

    Na een correctieronde riep het model create_plot opnieuw aan met dezelfde argumenten in
    een andere volgorde of spatiëring: een andere cachesleutel, dezelfde grafiek, twee keer in beeld.
    """
    data = figure.to_json() if hasattr(figure, "to_json") else repr(figure)
    return hashlib.sha256(data.encode()).hexdigest()


ToolHook = Callable[[ToolCall, str, Any], Awaitable[None]]
Check = Callable[[str, list[str]], list[str]]
HaltCheck = Callable[[ToolCall], str | None]
# Waarom een aanroep in deze ronde niet mag lopen (de melding voor het model), of None; met alle aanroepen van de ronde.
Weigering = Callable[[ToolCall, list[ToolCall]], str | None]


@dataclass
class LoopResult:
    text: str = ""
    finish_reason: str | None = None
    steps: list[tuple[str, str]] = field(default_factory=list)  # (tool, result in full), in order
    tool_calls: list[dict] = field(default_factory=list)  # {"name", "arguments"} as sent
    aborted: str | None = None  # "tools" or "stream": where a stop landed
    halted_on: ToolCall | None = None  # a halt_on tool ended the turn
    exhausted: bool = False  # max_iterations without an answer, also after the wrap-up round
    wrapped_up: bool = False  # the answer came from the wrap-up round: a partial answer
    problems: list[str] = field(default_factory=list)  # check problems left after the correction
    partial_error: str | None = None  # model call failed; kept what was collected
    model_versie: str | None = None  # wat de provider terugmeldde als model, voor het manifest (#345)
    tokens: Tokens = field(default_factory=Tokens)  # over alle modelaanroepen van deze run (#678)
    aanroepen: int = 0

    @property
    def tool_results(self) -> list[str]:
        """The results in full, for checks."""
        return [result for _, result in self.steps]


def _parse_arguments(arguments: str) -> dict | None:
    """Tool-call JSON arguments; None when malformed or not an object.

    Models sometimes emit control characters or trailing garbage. The model gets
    that back as feedback, so a later, well-formed step can still succeed.
    """
    try:
        parsed = json.loads(arguments)
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _truncate(result: str, limit: int, *, tool: str) -> str:
    if len(result) <= limit:
        return result
    # Wat na de grens staat, heeft het model niet gezien; de log maakt dat in de trace zichtbaar (#395).
    logger.warning("TOOL_AFGEKAPT tool=%s tekens=%d limiet=%d", tool, len(result), limit)
    meet_toolweigering(tool, "afgekapt")
    return result[:limit] + (
        f"\n... (afgekapt: {len(result) - limit} van {len(result)} tekens niet getoond. Wat hierna kwam heb je "
        "niet gezien; concludeer niet dat het ontbreekt. Gebruik filters of selecteer kolommen.)"
    )


def _limiet(name: str, limit: int) -> str:
    """What a call over its limit gets instead of a result."""
    return (
        f"LIMIET: {name} is al {limit}x aangeroepen. Werk met de resultaten die je hebt "
        "of geef aan dat de data niet beschikbaar is."
    )


def _is_hit(content: str) -> bool:
    """Gaf de zoekactie kandidaten? Alleen een envelope met status `candidates` telt (#358)."""
    try:
        envelop = json.loads(content)
    except (TypeError, ValueError):
        return False
    return isinstance(envelop, dict) and envelop.get("status") == "candidates" and bool(envelop.get("kandidaten"))


async def _execute_tool(
    call: ToolCall, emit: Emit, recept_van: Receptbron | None = None, label: str | None = None
) -> tuple[str, Any]:
    """Voer één toolaanroep uit met haar events voor de redeneerkaart; `label` noemt een stap die code zette (#1256)."""
    label = label or LABELS.get(call.name, call.name)
    logger.debug("TOOL CALL  %-30s args=%s", call.name, call.arguments)
    # Het id van de aanroep gaat mee in begin en einde (#1489): twee aanroepen van dezelfde tool lopen tegelijk en
    # eindigen in willekeurige volgorde; de redeneerkaart koppelt elk einde zo aan zijn eigen begin.
    await emit({"type": "tool_start", "id": call.id, "name": call.name, "label": label, "input": call.args})
    # Met een afbreeksignaal: wordt de aanroep geannuleerd (stop), dan stopt een tool die dat kan, zoals de sandbox (#1087).
    result, figure = await afbreken.in_thread(dispatch, call.name, call.args)
    result = str(result)
    # Welke stap het geheugen opjaagt (#546): het proces en de datastore na elke tool, alleen getallen.
    gebruik = store.gebruik()
    logger.info(
        "GEHEUGEN  tool=%s  rss_mb=%s  store_mb=%s  store_keys=%d", call.name, rss_mb(), gebruik["mb"], gebruik["keys"]
    )

    uitkomst = outcome(call.name, result)
    # Een stap zonder data heeft niets om te herhalen: een snippet zou de mislukte aanroep als geslaagd laten zien (#1072).
    # Het recept van een key kan alleen nog in de database staan (#763); to_thread neemt de context mee, dus
    # store.gesprek ziet in de thread dezelfde keys.
    snippet = (
        None
        if uitkomst.get("status") in _ZONDER_SNIPPET
        else await asyncio.to_thread(_generate_snippet, call.name, call.args, result, recept_van=recept_van)
    )
    if snippet:
        # De snippet bevat de toolargumenten, dus tekst uit de vraag: alleen op DEBUG (#475).
        logger.info("REPRODUCEER %-28s %s", call.name, tekst_kenmerk(snippet))
        logger.debug("REPRODUCEER %-28s\n%s", call.name, snippet)
    end_event = {
        "type": "tool_end",
        "id": call.id,
        "name": call.name,
        "output": result[:_EVENT_OUTPUT_CHARS],
        **uitkomst,
    }
    if snippet:
        end_event["snippet"] = snippet
    if key := export_key(call.name, result):
        end_event["export_key"] = key
    # Ook de key van een lader of KPI-bron: zo bewaart het opgeslagen gesprek het recept van álle data
    # waarop het rust, en kent een heropend gesprek zijn data weer zonder nieuwe vraag (#551).
    if keys := data_keys([result]):
        end_event["data_key"] = keys[0]
    await emit(end_event)
    logger.debug("TOOL RESULT %-29s → %s", call.name, result[:_EVENT_OUTPUT_CHARS])
    return result, figure


async def codestap(
    name: str, args: dict, emit: Emit, label: str, recept_van: Receptbron | None = None
) -> tuple[str, Any]:
    """Een toolaanroep die code zet na het antwoord, niet het model (#1256, #1259): dezelfde uitvoering, snippet en
    events als een modelstap, met een eigen label in de redeneerkaart."""
    call = ToolCall(id=f"code-{name}", name=name, arguments=json.dumps(args, ensure_ascii=False), args=args)
    return await _execute_tool(call, emit, recept_van, label=label)


@dataclass
class _Loop:
    """One run of the loop; state shared by the first round and the correction."""

    messages: list[dict]
    model: str
    tools: list[dict]
    emit: Emit
    stop_event: asyncio.Event | None
    max_iterations: int
    max_result_chars: int
    system: list[dict]
    stream_text: bool
    on_llm_start: Callable[[], Awaitable[None]] | None
    on_tool_result: ToolHook | None
    tool_limits: dict[str, int]
    halt_on: frozenset[str]
    wrap_up: str | None
    # Een halt_on-aanroep die dit afkeurt (de melding) beëindigt de beurt niet: het model krijgt de melding terug (#1067).
    halt_check: HaltCheck | None = None
    # Het recept per key, zodat een afgeleide snippet de stappen van zijn ouder herhaalt (#624).
    recept_van: Receptbron | None = None
    # Een aanroep die dit weigert, loopt niet; het model krijgt de melding (de plankaart, #1268).
    weiger: Weigering | None = None
    result: LoopResult = field(default_factory=LoopResult)
    cache: dict[str, tuple[str, Any]] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    # Per (tool, foutcode) hoe vaak; de tweede keer gaat de tool op slot voor de rest van de beurt (#331).
    errors: dict[tuple[str, str], int] = field(default_factory=dict)
    locked: dict[str, str] = field(default_factory=dict)
    figure_shown: set[str] = field(default_factory=set)
    trace: SearchTrace = field(default_factory=SearchTrace)
    # Modelrondes met tools tot nu toe, over de eerste ronde en de herkansing samen: het budget geldt per vraag (#1090).
    rondes: int = 0
    # time.monotonic() bij het begin van de beurt en bij het eerste tekstevent naar de client (#1453); None: nog geen tekst.
    begin: float = 0.0
    eerste_tekst: float | None = None

    def _stopped(self) -> bool:
        return bool(self.stop_event and self.stop_event.is_set())

    async def _ask(self, **extra: Any) -> StreamResult | None:
        """One model call; None when a stop landed before or during the stream."""
        start = time.monotonic()
        meting = _Aanroepmeting(start)
        tokens_voor = self.result.tokens.invoer + self.result.tokens.uitvoer
        try:
            sr = await self._ask_gemeten(meting, **extra)
            meting.uitkomst = "gestopt" if sr is None else "ok"
            return sr
        except BaseException as exc:
            # BaseException: ook een afbraak (CancelledError) krijgt zijn eigen uitkomst en gaat daarna door (#800).
            meting.uitkomst = _uitkomst_van(exc)
            raise
        finally:
            duur = _log_aanroep(self.model, meting)
            # Voor een melding later in de beurt (#1701) en met tracing een span (#1702): alleen bij een actieve
            # GlitchTip, met de tokens van deze aanroep, en daar in klassen.
            tokens = self.result.tokens.invoer + self.result.tokens.uitvoer - tokens_voor
            foutmelding.modelaanroep(self.model, duur, tokens, fout=meting.uitkomst not in ("ok", "gestopt"))

    async def _ask_gemeten(self, meting: _Aanroepmeting, **extra: Any) -> StreamResult | None:
        gestopt, stream = await tenzij_gestopt(
            acompletion_with_backoff(
                self.emit,
                model=self.model,
                max_tokens=clamp_max_tokens(self.model, MAX_TOKENS),
                messages=[*self.system, *self.messages],
                tools=self.tools,
                stream=True,
                **extra,
                **litellm_kwargs(self.model),
            ),
            self.stop_event,
        )
        meting.open = time.monotonic()
        if gestopt:
            # Nog geen tekst van deze ronde: wat er stond, blijft zoals bij een stop tussen rondes.
            self.result.aborted = "stream"
            return None
        if self.on_llm_start:
            await self.on_llm_start()
        sr = await accumulate_stream(
            stream,
            stop_event=self.stop_event,
            emit=self._stuur_tekst if self.stream_text else None,
        )
        self.result.text, self.result.finish_reason = sr.text, sr.finish_reason
        self.result.model_versie = sr.model_versie or self.result.model_versie
        self.result.tokens += sr.tokens
        self.result.aanroepen += 1
        meting.eerste_chunk, meting.uitvoer = sr.eerste_chunk, sr.tokens.uitvoer
        if self._stopped():
            self.result.aborted = "stream"
            return None
        return sr

    async def _stuur_tekst(self, event: dict) -> None:
        """Een tekstevent naar de client; het eerste van de beurt legt de tijd tot de eerste tekst vast (#1453)."""
        if self.eerste_tekst is None and event.get("type") == "text_delta" and event.get("content"):
            self.eerste_tekst = time.monotonic()
        await self.emit(event)

    async def rounds(self) -> None:
        """Call the model until it answers, a tool halts the turn, or a stop lands.

        Het stappenbudget geldt voor de hele vraag: een herkansing na een mislukte controle krijgt hooguit wat er van
        het budget over is, en geen tools als het op is (#1090)."""
        result = self.result
        if self.rondes >= self.max_iterations:
            await self._herkansing_zonder_tools()
            return
        for _ in range(self.max_iterations - self.rondes):
            if self._stopped():
                result.aborted = "tools"
                return
            self.rondes += 1
            logger.debug("ITERATIE   %d", self.rondes)
            sr = await self._ask()
            if sr is None:
                return
            if sr.text:
                logger.debug("LLM TEKST  iter=%d  %r", self.rondes, sr.text[:500])
            if not sr.tool_calls:
                return

            calls = [
                ToolCall(tc["id"], tc["name"], tc["arguments"], _parse_arguments(tc["arguments"]))
                for tc in sr.tool_calls
            ]
            logger.debug("LLM KIEST  %d tool(s): %s", len(calls), ", ".join(c.name for c in calls))
            self.messages.append(
                {
                    "role": "assistant",
                    "content": sr.text or "",
                    "tool_calls": [
                        {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                        for c in calls
                    ],
                }
            )
            result.tool_calls.extend({"name": c.name, "arguments": c.arguments} for c in calls)
            if not await self._run_tools(calls):
                result.aborted = "tools"
                return

            halt = next((c for c in calls if self._haltend(c)), None)
            if halt:
                result.halted_on = halt
                return
        await self._wrap_up()

    async def vooraf(self, calls: list[ToolCall]) -> None:
        """Aanroepen die code doet vóór de eerste modelronde, als één ronde in het gesprek: een bevestigd plan (#1268).

        Dezelfde uitvoering, events, cache en stappen als een modelronde; het telt niet mee voor het stappenbudget."""
        if not calls:
            return
        self.messages.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                    for c in calls
                ],
            }
        )
        self.result.tool_calls.extend({"name": c.name, "arguments": c.arguments} for c in calls)
        if not await self._run_tools(calls):
            self.result.aborted = "tools"

    async def _herkansing_zonder_tools(self) -> None:
        """De herkansing na een op budget: één ronde zonder tools, op wat al is opgehaald (#1090).

        Een model dat toch een toolaanroep levert of niets schrijft, is zoals bij de afrondronde: `exhausted`."""
        if self._stopped():
            self.result.aborted = "tools"
            return
        sr = await self._ask(tool_choice="none")
        if sr is not None and (sr.tool_calls or not sr.text.strip()):
            self.result.exhausted = True

    async def _wrap_up(self) -> None:
        """The budget is spent: one last call without tools, for an answer from what was fetched (#381)."""
        if not self.wrap_up or self._stopped():
            self.result.exhausted = True
            return
        logger.warning("STAPPENBUDGET OP na %d stappen, afrondronde", self.max_iterations)
        meet_stappenbudget_op()
        self.messages.append({"role": "user", "content": self.wrap_up})
        sr = await self._ask(tool_choice="none")
        if sr is None:
            return
        if sr.tool_calls or not sr.text.strip():
            self.result.exhausted = True
            return
        self.result.wrapped_up = True

    def _afkeuring(self, c: ToolCall) -> str | None:
        """Waarom een halt_on-aanroep de beurt niet kan beëindigen: de melding voor het model, of None."""
        return self.halt_check(c) if self.halt_check else None

    def _haltend(self, c: ToolCall) -> bool:
        """Beëindigt deze aanroep de beurt? Niet bij kapotte argumenten of een afgekeurde inhoud (#1067): de kaart
        zou leeg zijn, dus het model hoort dat en gaat door."""
        return c.name in self.halt_on and c.args is not None and self._afkeuring(c) is None

    def _note_error(self, name: str, content: str) -> None:
        code = fouten.code(content)
        if code is None:
            return
        n = self.errors[name, code] = self.errors.get((name, code), 0) + 1
        if n >= 2 and name not in self.locked:
            self.locked[name] = code
            logger.warning("TOOL OP SLOT  %s: %dx %s", name, n, code)
            meet_toolweigering(name, "op_slot")

    async def _run_tools(self, calls: list[ToolCall]) -> bool:
        """Draai de tools van deze ronde en zet hun uitkomsten in het gesprek; False als een stop ze afbrak (#1087)."""
        blocked: dict[str, str] = {}
        for c in calls:
            if c.name in self.locked:
                blocked[c.id] = fouten.op_slot(c.name, self.locked[c.name])
                continue
            if self.weiger and (melding := self.weiger(c, calls)):
                blocked[c.id] = melding
                continue
            self.counts[c.name] = self.counts.get(c.name, 0) + 1
            limit = self.tool_limits.get(c.name)
            if limit and self.counts[c.name] > limit:
                blocked[c.id] = _limiet(c.name, limit)
                logger.warning("TOOL LIMIET  %s aangeroepen %d/%d keer", c.name, self.counts[c.name], limit)
                meet_toolweigering(c.name, "limiet")

        runnable = {
            c.key: c
            for c in calls
            if c.id not in blocked and c.name not in self.halt_on and c.args is not None and c.key not in self.cache
        }
        # Een stop wacht niet tot de tools klaar zijn: een tool die niet af te breken is (een bronaanroep) loopt in zijn
        # thread af en zijn uitkomst gaat verloren, de beurt eindigt als gestopt (#1087).
        gestopt, outcomes = await tenzij_gestopt(
            asyncio.gather(*[_execute_tool(c, self.emit, self.recept_van) for c in runnable.values()]),
            self.stop_event,
        )
        if gestopt:
            return False
        self.cache.update(zip(runnable, outcomes, strict=True))

        for c in calls:
            if c.id in blocked:
                content = blocked[c.id]
            elif self._haltend(c):
                content = "OK"
            elif c.args is None:
                content = (
                    f"Fout: de argumenten voor `{c.name}` waren geen geldige JSON."
                    " Lever opnieuw aan met geldige JSON-argumenten."
                )
            elif c.name in self.halt_on:
                content = self._afkeuring(c) or "OK"
            else:
                content, figure = self.cache[c.key]
                # The same chart is shown once per run, whichever call made it (#218, #327).
                # The text still goes back to the model, and cache hits don't count toward tool limits.
                if figure is not None:
                    identity = _figure_identity(figure)
                    if identity in self.figure_shown:
                        figure = None
                    else:
                        self.figure_shown.add(identity)
                if c.name in self.tool_limits and not _is_hit(content):
                    # Only searches that found something use up the limit (#323): a miss is a reason to rephrase.
                    self.counts[c.name] -= 1
                self._note_error(c.name, content)
                self.result.steps.append((c.name, content))
                self.trace.note(c.name, c.args, content)
                if self.on_tool_result:
                    await self.on_tool_result(c, content, figure)
            self.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": c.id,
                    "content": _truncate(voor_model(c.name, content), self.max_result_chars, tool=c.name),
                }
            )
        return True


async def tool_loop(
    messages: list[dict],
    *,
    model: str,
    tools: list[dict],
    emit: Emit,
    max_iterations: int,
    max_result_chars: int,
    stop_event: asyncio.Event | None = None,
    system: list[dict] | None = None,
    stream_text: bool = False,
    on_llm_start: Callable[[], Awaitable[None]] | None = None,
    on_tool_result: ToolHook | None = None,
    tool_limits: dict[str, int] | None = None,
    halt_on: frozenset[str] = frozenset(),
    check: Check | None = None,
    correction: Callable[[list[str]], str] | None = None,
    on_correction: Callable[[list[str]], Awaitable[None]] | None = None,
    keep_partial: Callable[[], bool] | None = None,
    wrap_up: str | None = None,
    halt_check: HaltCheck | None = None,
    recept_van: Receptbron | None = None,
    vooraf: list[ToolCall] | None = None,
    weiger: Weigering | None = None,
) -> LoopResult:
    """Let the model call tools until it answers.

    ``messages`` is extended in place with the assistant turns and tool results;
    ``system`` is sent with every call but not stored. ``check(text, tool_results)``
    returns problems with a finished answer: the model then gets one correction
    round with ``correction(problems)``, announced to the caller through
    ``on_correction(problems)`` before it runs; problems left after that are returned in
    ``LoopResult.problems`` for the caller to act on. A check that could not run
    (``niet_gecontroleerd``) gets no correction round but is returned as well. When the model call fails
    and ``keep_partial()`` says what was collected is usable, the error is
    returned in ``partial_error`` instead of raised. With ``wrap_up``, a spent
    budget gets one more call without tools with that message, instead of ending
    as ``exhausted`` right away.

    A ``halt_on`` tool ends the turn instead of an answer (a clarification); it runs no handler. A call with
    malformed arguments, or one that ``halt_check(call)`` rejects with a message, does not end the turn: the model
    gets the error back like any other tool and goes on (#1067).

    ``vooraf`` are calls code makes before the first model round, as one round of their own (a confirmed plan, #1268);
    a call that ``weiger(call, round)`` refuses does not run, and the model gets the refusal as its result.
    """
    run = _Loop(
        messages=messages,
        model=model,
        tools=tools,
        emit=emit,
        stop_event=stop_event,
        max_iterations=max_iterations,
        max_result_chars=max_result_chars,
        system=system or [],
        stream_text=stream_text,
        on_llm_start=on_llm_start,
        on_tool_result=on_tool_result,
        tool_limits=tool_limits or {},
        halt_on=halt_on,
        wrap_up=wrap_up,
        halt_check=halt_check,
        recept_van=recept_van,
        weiger=weiger,
        # Alleen een chatbeurt (stream_text) krijgt de BEURT-meting (#1453); een rapport leest de klok hier niet.
        begin=time.monotonic() if stream_text else 0.0,
    )
    result = run.result
    try:
        await run.vooraf(vooraf or [])
        if not result.aborted:
            await run.rounds()
        if check and _answered(result):
            problems = await _controleer(check, result, stop_event)
            # Alleen wat het model kan herstellen geeft een herkansing; een niet-gecontroleerd
            # punt (#419) gaat zonder herkansing mee in result.problems.
            if te_herstellen := herstelbare(problems):
                logger.warning("CONTROLE MISLUKT, herkansing: controles=%s", controlenamen(te_herstellen))
                logger.debug("CONTROLE MELDINGEN  %s", te_herstellen)
                if on_correction:
                    await on_correction(te_herstellen)
                messages += [
                    {"role": "assistant", "content": result.text},
                    {"role": "user", "content": correction(te_herstellen) if correction else "\n".join(te_herstellen)},
                ]
                await run.rounds()
                problems = await _controleer(check, result, stop_event) if _answered(result) else []
            result.problems = problems
    except Exception as exc:
        if not (keep_partial and keep_partial()):
            raise
        # Ingeslikt, dus hier gelogd: het type en een kenmerk onder een fout-ID, de tekst alleen op DEBUG (#502, #754).
        log_interne_fout(exc, "toolloop, deels bewaard")
        result.partial_error = str(exc)
    finally:
        _log_tokens(model, result)
        if stream_text:
            _log_beurt(model, run)
        # Dezelfde tokens tellen mee voor het budget van de gebruiker (#678); een databasefout breekt de run niet.
        with contextlib.suppress(Exception):
            await asyncio.to_thread(tokenbudget.boek, result.tokens)
    return result


async def _controleer(check: Check, result: LoopResult, stop_event: asyncio.Event | None) -> list[str]:
    """De antwoordcontrole in een thread, zodat de event loop blijft lopen: pings, /health en andere gesprekken.

    De controle kan seconden duren (de terugrekencontrole op grote DUO-bestanden); synchroon in de coroutine hield
    ze alles stil en herstartte de liveness-probe de pod. Komt er eerst een stop (de stopknop, of de tijdsgrens van de
    run die het stopsignaal zet), dan wacht de loop er niet meer op: de thread krijgt het afbreeksignaal en het
    antwoord geldt op dat punt als niet gecontroleerd, met een melding, nooit als geslaagd.
    """
    gestopt, problems = await tenzij_gestopt(afbreken.in_thread(check, result.text, result.tool_results), stop_event)
    if not gestopt:
        return problems
    logger.warning("CONTROLE AFGEBROKEN door stop of tijdsgrens: het antwoord is niet gecontroleerd")
    return [niet_op_tijd()]


def _log_tokens(model: str, result: LoopResult) -> None:
    """Wat de run kostte, ook als hij afbrak (#678); het verbindings-ID koppelt de regel aan een gebruiker."""
    t = result.tokens
    logger.info(
        "TOKENS  model=%s  aanroepen=%d  invoer=%d  uitvoer=%d  cache_gelezen=%d  cache_geschreven=%d",
        model,
        result.aanroepen,
        t.invoer,
        t.uitvoer,
        t.cache_gelezen,
        t.cache_geschreven,
    )
    meet_tokens(model, t.invoer, t.uitvoer)


def _log_beurt(model: str, run: _Loop) -> None:
    """Eén regel per chatbeurt, zonder vraagtekst of gebruiker, om de wachttijd te volgen (#1453, onderzoek #1218).

    Alleen een beurt die tekst naar de client streamt (`stream_text`, de chat); een rapport streamt niet en telt niet.
    eerste_tekst: van het begin van tool_loop (ook een bevestigd plan, `vooraf`) tot het eerste text_delta-event naar de
    client, ook tekst vóór een toolaanroep; één keer per beurt, ook als een herkansing de tekst later vervangt. Een beurt
    zonder tekst (een formulier, een stop, een fout vóór de tekst) heeft geen waarde: "-" in het log, niets in de
    histogram. rondes: `_Loop.rondes`, de modelrondes met tools van de eerste ronde en de herkansing samen, zoals het
    stappenbudget ze telt; de afrondronde en de herkansing zonder tools tellen niet mee (die staan in `aanroepen` van
    TOKENS).
    """
    logger.info("BEURT  model=%s  rondes=%d  eerste_tekst=%s", model, run.rondes, _sec(run.eerste_tekst, run.begin))
    meet_beurt(model, run.rondes, None if run.eerste_tekst is None else run.eerste_tekst - run.begin)


@dataclass
class _Aanroepmeting:
    """The timings of one model call, all time.monotonic() (#800)."""

    start: float
    open: float | None = None
    eerste_chunk: float | None = None
    uitvoer: int = 0
    uitkomst: str = "ok"


def _uitkomst_van(exc: BaseException) -> str:
    """Hoe een aanroep eindigde die niet terugkwam: een afbraak van de harde grens, een annulering, of het fouttype.

    Een CancelledError is de harde grens van de run of het rapport (`agent.timebox.harde_grens`) als die verstreken
    is, anders een annulering van buitenaf: een gesloten WebSocket, een reset of een ander gesprek (#800).
    """
    if isinstance(exc, asyncio.CancelledError):
        return "afgebroken_runlimiet" if grens_verstreken() else "geannuleerd"
    return type(exc).__name__


def _sec(moment: float | None, start: float) -> str:
    return "-" if moment is None else f"{moment - start:.1f}s"


def _log_aanroep(model: str, m: _Aanroepmeting) -> float:
    """One line per model call, without user text, to choose LITELLM_REQUEST_TIMEOUT by measurement (#800).

    open: until the provider answered the request, including the waits of acompletion_with_backoff after a rate limit
    or time-out (each logged on its own); eerste_chunk: until the first chunk of the stream; totaal: until the stream
    ended, or the stop, error or abort. uitkomst is ok, gestopt, afgebroken_runlimiet (the hard limit of the run or
    report cut it off), geannuleerd (cancelled from outside) or the type of the error. Returns totaal in seconds.
    """
    einde = time.monotonic()
    logger.info(
        "MODELAANROEP  model=%s  uitkomst=%s  open=%s  eerste_chunk=%s  totaal=%s  uitvoer=%d",
        model,
        m.uitkomst,
        _sec(m.open, m.start),
        _sec(m.eerste_chunk, m.start),
        _sec(einde, m.start),
        m.uitvoer,
    )
    # Dezelfde meting in de metrics (#678): aantal per uitkomst, fouten, duur en tijd tot de eerste chunk.
    meet_modelaanroep(model, m.uitkomst, einde - m.start, None if m.eerste_chunk is None else m.eerste_chunk - m.start)
    return einde - m.start


def _answered(result: LoopResult) -> bool:
    return not (result.aborted or result.halted_on or result.exhausted)
