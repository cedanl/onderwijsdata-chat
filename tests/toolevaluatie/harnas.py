"""De toolevaluatie: een vaste vragenset tegen de tools, direct en via MCP, zonder model, netwerk of sleutels.

Per vraag uit `vragen.json` staan de verwachte tool, de argumenten, de dimensies van het resultaat en de verwachte
uitkomst (een soort, eventueel een foutklasse, en waarden op een pad). De meting

1. voert elke vraag direct uit (`mcp_server.voer_uit`, wat stdio ook doet) en toetst de verwachting;
2. stelt dezelfde vraag als MCP-client over JSON-RPC aan /mcp van de app (`initialize`, `tools/list`, `tools/call`,
   in-process over ASGI) en vergelijkt die uitkomst met de directe: gelijk, of een benoemd verschil;
3. legt bij een vraag met een `chat`-route het toolpad van de chat (`tools.dispatch`, zoals `get_maat`) ernaast en
   vergelijkt de getallen per schooljaar;
4. vergelijkt `tools/list` met de toolschema's van de chat (`TOOL_SCHEMAS` en `kernvragen.SCHEMAS`).

De bronnen zijn de bevroren bestanden van de fixture `gouden` met het niveaubestand uit `bronnen.py`; de pytest-test
(`tests/test_toolevaluatie.py`) zet ze klaar, en `scripts/meet_toolevaluatie.py` draait die test.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VRAGEN = Path(__file__).with_name("vragen.json")
SLEUTEL = "toolevaluatie-dummy-0123456789abcdef"  # geen echte sleutel: alleen voor de app in dit proces

SOORTEN = ("waarde", "no_match", "buiten_scope", "niet_gevonden", "fout")
# Foutklassen, herkend aan de vaste tekst van mcp_server en tools/kernvragen.py.
FOUTKLASSEN = {
    "onbekende_tool": "Onbekende tool:",
    "schema": ("verplichte parameter ontbreekt", "onbekende parameter"),
    "onbekende_instelling": "Onbekende instelling",
}
AFKAPPING = "Afgekapt:"


# ── De set ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def laad_vragen(pad: Path | None = None) -> list[dict[str, Any]]:
    vragen = json.loads((pad or VRAGEN).read_text(encoding="utf-8"))["vragen"]
    ids = [v["id"] for v in vragen]
    if len(ids) != len(set(ids)):
        raise ValueError("dubbele id in de vragenset")
    for vraag in vragen:
        if vraag["verwacht"]["soort"] not in SOORTEN:
            raise ValueError(f"{vraag['id']}: onbekende soort {vraag['verwacht']['soort']!r}")
    return vragen


# ── Uitkomsten ──────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Uitkomst:
    """Wat een tool teruggaf: de tekst en of het een fout is (isError bij MCP)."""

    tekst: str
    fout: bool

    @property
    def json(self) -> dict[str, Any] | None:
        try:
            geladen = json.loads(self.tekst)
        except ValueError:
            return None
        return geladen if isinstance(geladen, dict) else None


def foutklasse(tekst: str) -> str:
    for klasse, kenmerk in FOUTKLASSEN.items():
        kenmerken = (kenmerk,) if isinstance(kenmerk, str) else kenmerk
        if any(k in tekst for k in kenmerken):
            return klasse
    return "melding"


def soort(uitkomst: Uitkomst) -> str:
    """De soort uitkomst: een fout, een zoekactie zonder treffer, buiten scope, niet gevonden of een waarde."""
    if uitkomst.fout:
        return "fout"
    data = uitkomst.json or {}
    if data.get("status") == "no_match":
        return "no_match"
    if data.get("status") == "out_of_scope" or data.get("buiten_scope") is True:
        return "buiten_scope"
    if "niet gevonden" in str(data.get("melding", "")) and set(data) <= {
        "melding",
        "bewijs",
        "vervolg",
        "ai_generated",
    }:
        return "niet_gevonden"
    return "waarde"


_GEEN = object()


def pad(data: Any, weg: str) -> Any:
    """De waarde op een pad met punten (`verloop.verschil`, `kandidaten.0.status`); `_GEEN` als het er niet is."""
    if weg == "":
        return data
    for stap in weg.split("."):
        if isinstance(data, list) and stap.isdigit() and int(stap) < len(data):
            data = data[int(stap)]
        elif isinstance(data, dict) and stap in data:
            data = data[stap]
        else:
            return _GEEN
    return data


def per_jaar(data: dict[str, Any]) -> dict[str, Any]:
    return {r["schooljaar"]: r["aantal"] for r in data.get("reeks", [])}


# ── Toetsen ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def beoordeel(vraag: dict[str, Any], uitkomst: Uitkomst) -> list[str]:
    """De afwijkingen van de verwachting; leeg als de vraag slaagt."""
    verwacht = vraag["verwacht"]
    gevonden = soort(uitkomst)
    if gevonden != verwacht["soort"]:
        return [f"soort {gevonden!r}, verwacht {verwacht['soort']!r}: {uitkomst.tekst[:200]}"]
    afwijkingen: list[str] = []
    if gevonden == "fout":
        if (klasse := foutklasse(uitkomst.tekst)) != verwacht.get("foutklasse", klasse):
            afwijkingen.append(f"foutklasse {klasse!r}, verwacht {verwacht['foutklasse']!r}")
        if (bevat := verwacht.get("bevat")) and bevat not in uitkomst.tekst:
            afwijkingen.append(f"de foutmelding noemt {bevat!r} niet")
        return afwijkingen
    data = uitkomst.json
    if data is None:
        return [f"geen JSON-object: {uitkomst.tekst[:200]}"]
    if (bron := verwacht.get("bron")) is not None and (gezien := pad(data, "bewijs.bron")) != bron:
        afwijkingen.append(f"bewijs.bron {gezien!r}, verwacht {bron!r}")
    for weg, sleutels in vraag.get("dimensies", {}).items():
        deel = pad(data, weg)
        items = deel if isinstance(deel, list) else [deel]
        if deel is _GEEN or not items:
            afwijkingen.append(f"dimensie {weg or '(resultaat)'}: ontbreekt of is leeg")
            continue
        for i, item in enumerate(items):
            if missend := [s for s in sleutels if not isinstance(item, dict) or s not in item]:
                afwijkingen.append(f"dimensie {weg or '(resultaat)'}[{i}]: mist {', '.join(missend)}")
                break
    if (reeks := verwacht.get("per_jaar")) is not None and (gezien := per_jaar(data)) != reeks:
        afwijkingen.append(f"per_jaar {gezien}, verwacht {reeks}")
    for weg, waarde in verwacht.get("waarden", {}).items():
        if (gezien := pad(data, weg)) != waarde:
            afwijkingen.append(f"{weg}: {'ontbreekt' if gezien is _GEEN else repr(gezien)}, verwacht {waarde!r}")
    return afwijkingen


def vergelijk_routes(direct: Uitkomst, mcp: Uitkomst) -> tuple[str, str]:
    """(oordeel, uitleg) voor dezelfde vraag direct en via MCP. Oordeel: `gelijk`, `verschil` (benoemd) of `afwijking`."""
    if direct.fout != mcp.fout:
        return "afwijking", f"isError {mcp.fout} via MCP, direct {direct.fout}"
    if direct.fout:
        if direct.tekst == mcp.tekst:
            return "gelijk", "foutvorm: dezelfde tekst, als isError"
        return "afwijking", "andere fouttekst via MCP"
    if direct.json == mcp.json:
        return "gelijk", "envelope: dezelfde JSON met bewijs en vervolg"
    if (mcp.json or {}).get("melding", "").startswith(AFKAPPING):
        return "verschil", "afkapping: MCP begrenst het resultaat (begin, bewijs en vervolg blijven)"
    return "afwijking", "andere JSON via MCP"


def chat_per_jaar(uit: dict[str, Any]) -> dict[str, Any]:
    """De rijen van `get_maat` in de chat als schooljaar -> aantal, in de spelling van de MCP-reeks (2021/22)."""
    kolom, waarde = uit["periodekolom"], uit["waardekolom"]
    return {f"{r[kolom]}/{(r[kolom] + 1) % 100:02d}": r[waarde] for r in uit["rijen"]}


def vergelijk_chat(direct: Uitkomst, chat: Uitkomst) -> tuple[str, str]:
    """De MCP-datatool naast het toolpad van de chat: dezelfde getallen per schooljaar, in een andere envelope."""
    if chat.fout or direct.fout or chat.json is None or direct.json is None:
        return "afwijking", f"geen vergelijkbare uitkomst: {chat.tekst[:120]}"
    chat_reeks, mcp_reeks = chat_per_jaar(chat.json), per_jaar(direct.json)
    if chat_reeks != mcp_reeks:
        return "afwijking", f"chat {chat_reeks}, MCP {mcp_reeks}"
    return "verschil", "envelope: zelfde getallen; de chat geeft data_key en rijen per STUDIEJAAR, MCP een reeks"


def vergelijk_tooldefinities(mcp_tools: list[dict[str, Any]]) -> dict[str, list[str]]:
    """`tools/list` naast de schema's van de chat: per tool gelijk schema, ander schema of andere beschrijving, en
    welke tools alleen in de chat of alleen via MCP bestaan."""
    import mcp_server
    from tools import kernvragen
    from tools.schemas import TOOL_SCHEMAS

    chat = {s["function"]["name"]: s["function"] for s in TOOL_SCHEMAS}
    schemas = chat | {s["function"]["name"]: s["function"] for s in kernvragen.SCHEMAS}
    uit: dict[str, list[str]] = {"schema_gelijk": [], "schema_anders": [], "beschrijving_anders": []}
    for tool in mcp_tools:
        functie = schemas.get(tool["name"])
        if functie is None:
            uit["schema_anders"].append(f"{tool['name']} (geen schema in de chat)")
            continue
        sleutel = "schema_gelijk" if tool["input_schema"] == functie["parameters"] else "schema_anders"
        uit[sleutel].append(tool["name"])
        if tool["description"] != functie["description"]:
            extra = tool["description"].removeprefix(functie["description"]).strip()
            reden = "REGEL_GETALLEN erachter" if extra == mcp_server.REGEL_GETALLEN else "andere tekst"
            uit["beschrijving_anders"].append(f"{tool['name']} ({reden})")
    namen = {t["name"] for t in mcp_tools}
    uit["alleen_chat"] = sorted(set(chat) - namen)
    uit["alleen_mcp"] = sorted(namen - set(chat))
    return uit


# ── Uitvoeren ───────────────────────────────────────────────────────────────────────────────────────────────────────


def direct(vraag: dict[str, Any]) -> Uitkomst:
    import mcp_server
    from tools import store

    store.clear()
    return Uitkomst(*mcp_server.voer_uit(vraag["tool"], vraag["argumenten"]))


def chatroute(vraag: dict[str, Any]) -> Uitkomst | None:
    import tools
    from tools import fouten, store

    if (chat := vraag.get("chat")) is None:
        return None
    store.clear()
    tekst, _ = tools.dispatch(chat["tool"], chat["argumenten"])
    return Uitkomst(tekst, fouten.code(tekst) is not None)


def via_mcp(app: Any, vragen: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]], list[Uitkomst]]:
    """(initialize, tools/list, uitkomst per vraag) als JSON-RPC-client over ASGI tegen /mcp van de app, binnen haar
    lifespan, met de dummysleutel. Eén verbinding per verzoek, zoals de stateless transport het wil."""
    import anyio
    import httpx2

    koppen = {
        "Authorization": f"Bearer {SLEUTEL}",
        # Wat een MCP-client bij een POST meestuurt; zonder dit weigert de transport van de SDK het verzoek (406).
        "Accept": "application/json, text/event-stream",
    }

    async def rpc(http, nummer: int, methode: str, params: dict[str, Any]) -> dict[str, Any]:
        antwoord = await http.post(
            "/mcp", json={"jsonrpc": "2.0", "id": nummer, "method": methode, "params": params}, headers=koppen
        )
        antwoord.raise_for_status()
        bericht = antwoord.json()
        if "error" in bericht:
            raise RuntimeError(f"{methode}: {bericht['error']}")
        return bericht["result"]

    async def draai():
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://localhost") as http,
        ):
            init = await rpc(
                http,
                1,
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "toolevaluatie", "version": "0"},
                },
            )
            lijst = await rpc(http, 2, "tools/list", {})
            uitkomsten = []
            for i, vraag in enumerate(vragen, start=3):
                store_leeg()
                res = await rpc(http, i, "tools/call", {"name": vraag["tool"], "arguments": vraag["argumenten"]})
                uitkomsten.append(Uitkomst(res["content"][0]["text"], bool(res.get("isError"))))
            return init, [_tooldefinitie(t) for t in lijst["tools"]], uitkomsten

    return anyio.run(draai)


def store_leeg() -> None:
    from tools import store

    store.clear()


def _tooldefinitie(tool: dict[str, Any]) -> dict[str, Any]:
    return {"name": tool["name"], "description": tool.get("description", ""), "input_schema": tool["inputSchema"]}


# ── De meting ───────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Resultaat:
    id: str
    tool: str
    verwacht: str
    afwijkingen: list[str]
    mcp_afwijkingen: list[str]
    route: tuple[str, str]
    chat: tuple[str, str] | None = None

    @property
    def geslaagd(self) -> bool:
        return (
            not self.afwijkingen
            and not self.mcp_afwijkingen
            and self.route[0] != "afwijking"
            and (self.chat is None or self.chat[0] != "afwijking")
        )


@dataclass
class Meting:
    resultaten: list[Resultaat]
    tooldefinities: dict[str, list[str]]
    server: dict[str, Any] = field(default_factory=dict)

    @property
    def geslaagd(self) -> int:
        return sum(r.geslaagd for r in self.resultaten)

    @property
    def afwijkend(self) -> list[str]:
        return [r.id for r in self.resultaten if not r.geslaagd]

    def als_dict(self) -> dict[str, Any]:
        return {
            "server": self.server,
            "totaal": len(self.resultaten),
            "geslaagd": self.geslaagd,
            "afwijkend": self.afwijkend,
            "tooldefinities": self.tooldefinities,
            "vragen": [
                {
                    "id": r.id,
                    "tool": r.tool,
                    "verwacht": r.verwacht,
                    "geslaagd": r.geslaagd,
                    "afwijkingen": r.afwijkingen,
                    "mcp_afwijkingen": r.mcp_afwijkingen,
                    "route": list(r.route),
                    "chat": list(r.chat) if r.chat else None,
                }
                for r in self.resultaten
            ],
        }


def _verwacht(vraag: dict[str, Any]) -> str:
    verwacht = vraag["verwacht"]
    return f"fout: {verwacht['foutklasse']}" if "foutklasse" in verwacht else verwacht["soort"]


def meet(app: Any, vragen: list[dict[str, Any]]) -> Meting:
    """De hele meting: elke vraag direct, via MCP en (waar gegeven) via de chatroute; daarna tools/list."""
    directe = [direct(vraag) for vraag in vragen]
    chats = [chatroute(vraag) for vraag in vragen]
    init, mcp_tools, via = via_mcp(app, vragen)
    resultaten = []
    for vraag, d, m, c in zip(vragen, directe, via, chats, strict=True):
        resultaten.append(
            Resultaat(
                id=vraag["id"],
                tool=vraag["tool"],
                verwacht=_verwacht(vraag),
                afwijkingen=beoordeel(vraag, d),
                mcp_afwijkingen=beoordeel(vraag, m),
                route=vergelijk_routes(d, m),
                chat=vergelijk_chat(d, c) if c is not None else None,
            )
        )
    server = {"naam": init["serverInfo"]["name"], "protocol": init["protocolVersion"]}
    return Meting(resultaten, vergelijk_tooldefinities(mcp_tools), server)


def rapport(meting: Meting | dict[str, Any]) -> str:
    """De uitkomst als tekst: per vraag pass/fail met de route-vergelijking, het totaal en de tooldefinities."""
    data = meting.als_dict() if isinstance(meting, Meting) else meting
    regels = ["| vraag | tool | verwacht | uitkomst | direct vs MCP | chatroute |", "|---|---|---|---|---|---|"]
    for v in data["vragen"]:
        uitkomst = "pass" if v["geslaagd"] else "FAIL: " + "; ".join(v["afwijkingen"] + v["mcp_afwijkingen"])
        route = f"{v['route'][0]} ({v['route'][1]})"
        chat = f"{v['chat'][0]} ({v['chat'][1]})" if v["chat"] else "-"
        regels.append(f"| {v['id']} | {v['tool']} | {v['verwacht']} | {uitkomst} | {route} | {chat} |")
    regels.append("")
    regels.append(f"Totaal: {data['geslaagd']} van {data['totaal']} geslaagd.")
    defs = data["tooldefinities"]
    regels += [
        "",
        "tools/list naast de chat:",
        f"- invoerschema gelijk: {', '.join(defs['schema_gelijk']) or '-'}",
        f"- invoerschema anders: {', '.join(defs['schema_anders']) or '-'}",
        f"- beschrijving anders: {', '.join(defs['beschrijving_anders']) or '-'}",
        f"- alleen via MCP: {', '.join(defs['alleen_mcp']) or '-'}",
        f"- alleen in de chat ({len(defs['alleen_chat'])}): {', '.join(defs['alleen_chat']) or '-'}",
    ]
    return "\n".join(regels)
