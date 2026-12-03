"""Welke browser een chatverbinding mag openen (#682).

CORS geldt niet voor een WebSocket: de browser stuurt Origin mee, maar alleen de server kan hem weigeren. Het
token in het subprotocol is het eerste slot; zonder login (lokaal, demo) is dit het enige. Een client zonder
Origin is geen browser en kan zich dus ook niet voordoen als een gebruiker die toevallig een andere site open heeft.

De eigen origin is die van Host. Lokaal weigert `LokaleHostControle` daarom eerst elke vreemde Host (DNS-rebinding,
#1348), voor HTTP en WebSocket.
"""

import ipaddress
from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# Vite (npm run dev) proxiet met changeOrigin: Host wordt de backend, Origin blijft de devserver.
_LOKALE_HOSTS = ("localhost", "127.0.0.1", "::1")


def origin_toegestaan(origin: str | None, host: str | None, toegestaan: list[str], *, lokaal: bool) -> bool:
    """De eigen origin (die van Host), een origin uit CORS_ORIGINS, of lokaal een devserver op deze machine.

    "null" (een frame met een opake origin, zoals het rapportframe) valt overal buiten.
    """
    if origin is None:
        return True
    if origin in toegestaan:
        return True
    delen = urlsplit(origin)
    if host and delen.scheme in ("http", "https") and delen.netloc == host:
        return True
    return lokaal and delen.hostname in _LOKALE_HOSTS


def _ip(tekst: str) -> bool:
    try:
        ipaddress.ip_address(tekst)
    except ValueError:
        return False
    return True


def _poort_geldig(poort: str) -> bool:
    return poort.isascii() and poort.isdigit() and len(poort) <= 5 and int(poort) <= 65535


def host_toegestaan(host: str | None, toegestaan_hosts: Iterable[str]) -> bool:
    """Of een Host-header lokaal mag: localhost, een IP-adres of een host uit `toegestaan_hosts`, met elke poort.

    Met de hand ontleed: een IPv6-adres staat tussen haken (`[::1]:8000`). Een ontbrekende of onleesbare Host mag niet.
    """
    host = (host or "").strip().lower()
    if not host:
        return False
    if host.startswith("["):
        adres, haak, rest = host[1:].partition("]")
        if not haak or (rest and not (rest.startswith(":") and _poort_geldig(rest[1:]))):
            return False
        return _ip(adres) and ":" in adres
    naam, dubbelepunt, poort = host.partition(":")
    if dubbelepunt and not _poort_geldig(poort):
        return False
    if naam == "localhost" or _ip(naam):
        return True
    return naam in {h.lower() for h in toegestaan_hosts}


class LokaleHostControle:
    """ASGI-middleware voor APP_ENV=local: een verzoek of WebSocket-upgrade met een vreemde Host krijgt 400.

    Lokaal is er geen login. Een pagina die haar naam via DNS-rebinding naar deze machine laat wijzen, stuurt die naam
    als Host; de browser ziet de app dan als dezelfde origin, en de Origin-controle hierboven vertrouwt die Host ook.
    Het antwoord herhaalt de Host niet.
    """

    def __init__(self, app: ASGIApp, toegestaan_hosts: Iterable[str] = ()) -> None:
        self.app = app
        self.toegestaan_hosts = frozenset(h.lower() for h in toegestaan_hosts if h)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        hosts = Headers(scope=scope).getlist("host")
        if len(hosts) == 1 and host_toegestaan(hosts[0], self.toegestaan_hosts):
            await self.app(scope, receive, send)
            return
        weigering = PlainTextResponse("Onbekende host.", status_code=400, headers={"X-Content-Type-Options": "nosniff"})
        if scope["type"] == "http":
            await weigering(scope, receive, send)
            return
        if (await receive())["type"] != "websocket.connect":
            return
        if "websocket.http.response" in scope.get("extensions", {}):
            await weigering(scope, receive, send)  # Starlette zet er zelf `websocket.` voor
        else:
            await send({"type": "websocket.close", "code": 1008})
