"""De stand van het tokenbudget (#1462), los van de chatverbinding.

Dezelfde stand als het event `usage` op de chatverbinding (`tokenbudget.stand`): voor een tweede tabblad en na een
herverbinding haalt de client hem hier. Zonder stand (gast, vrijgesteld account, beide budgetten 0 of de database
niet bereikbaar) een 204 zonder body: er is dan niets te tonen.
"""

import asyncio

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse

from core import tokenbudget
from core.auth import get_current_user

router = APIRouter(tags=["chat"])


@router.get(
    "/api/usage",
    responses={
        200: {"description": "De stand: `periode`, `percentage`, `vragen_over`, `reset`, `dag`, `maand`, `melding`."},
        204: {"description": "Geen budget voor dit account (gast, vrijgesteld, budgetten uit) of geen stand."},
    },
)
async def verbruik(username: str = Depends(get_current_user)) -> Response:
    """De stand van het tokenbudget van de ingelogde gebruiker, zonder sleutel of accountnaam."""
    stand = await asyncio.to_thread(tokenbudget.stand, username)
    if stand is None:
        return Response(status_code=204)
    return JSONResponse(stand)
