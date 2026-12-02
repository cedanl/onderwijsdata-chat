"""Het recept per data-key van een gebruiker: hoe hij ontstond, zodat hij een herstart overleeft (#472).

Zodra een tool een key oplevert, onthoudt de sessie hier zijn recept, uit de aanroep die de
server zelf deed. Welk gesprek dat is weet de server dan nog niet: het gesprek-id kiest de
frontend. Tot dan wacht het recept in de database (`wachtende_recepten`, #1314), zodat elke pod
het ziet: ook als het gesprek op een andere pod wordt opgeslagen dan waar de beurt liep. Bij het
opslaan van het gesprek gaan de recepten van alle data waarop het rust (de keys die de stappen
meldden, met hun ouders) naar `data_recipes`. Opzoeken gaat altijd per gebruiker: nooit via het
recept van een ander.
"""

import logging
import time
from collections import OrderedDict

from core.logging_util import foutkenmerk
from persistence import db
from tools import herlaad, store
from tools.schemas import TOOL_RUN_ANALYSIS
from tools.snippet import Receptbron

logger = logging.getLogger(__name__)

# Wacht tot het gesprek is opgeslagen, in de tabel `wachtende_recepten` onder een pseudoniem van de gebruikersnaam.
# Begrensd: een gesprek dat nooit wordt opgeslagen blijft niet hangen; boven dit aantal gaan de oudste rijen weg, en na
# 30 dagen ruimt de opschoning ze op. Het maximum geldt voor de hele tabel, niet meer per proces (dat was 2000 per pod):
# 10000 geeft vijf pods de ruimte van toen, en een rij is klein (toolnaam en -argumenten, nooit data of een script).
_MAX_WACHTEND = 10_000
# Per account (per pseudoniem) hooguit zoveel: daarboven gaan eerst de eigen oudste weg. Zo verdringt één account, of het
# gedeelde `gast`, de recepten van anderen niet, en blijft het lezen van alle eigen recepten bij het opslaan klein
# (`bewaar`). 2000 is wat vroeger heel een pod had; een account vult zo hooguit een vijfde van de tabel.
_MAX_WACHTEND_PER_GEBRUIKER = 2000
# Hoeveel keys `bewaar` hooguit uit de berichten van een gesprek neemt, de laatste. Meer recepten dan het maximum per
# account kunnen er niet wachten, dus meer keys vinden er ook niet meer; de body komt van de client.
_MAX_DATAKEYS = _MAX_WACHTEND_PER_GEBRUIKER

# Welke keys een gebruiker in dit proces zelf live maakte (#762). Los van de wachtende recepten: daar haalt het
# verwijderen van een ander gesprek met dezelfde key het recept weg, en de begrenzing verdringt het, terwijl de data nog
# die van zijn antwoord is. Alleen "verwijder al mijn gegevens" en een herstart legen dit. Begrensd door eerst keys te
# laten vallen die de store niet meer heeft: komen die terug, dan zijn ze opnieuw opgehaald en hoort de melding er wel.
_MAX_LIVE = 5000
_live: OrderedDict[tuple[str, str], None] = OrderedDict()

# Het recept van een tabel die een controlestap van code maakte (#1275), zoals een andere definitie onder het antwoord.
# Haar CSV-knop werkt zo meteen, na heropenen en na een herstart, net als die van een eigen stap; maar het is geen data
# van het gesprek: een heropend gesprek (`keys_van_gesprek`) en dus een rapport rusten er niet op.
CONTROLESTAP = "controlestap"


def van_session(session: dict) -> Receptbron:
    """De receptopzoeker voor de snippets van een sessie (#624): alleen de eigen gebruiker.

    Zelfde vorm als Receptbron uit tools.snippet: per key het recept waarmee hij ontstond,
    zodat een afgeleide snippet de stappen van zijn ouder kan herhalen. Een eigen berekening
    krijgt daarbij haar script mee uit het geheugen van deze sessie (data_provenance): het
    recept zelf bewaart geen script (#472), dus na een herstart blijft voor zo'n stap de kopie
    van de rijen over.
    """
    username = session.get("username")

    def van(key: str) -> dict | None:
        if not isinstance(username, str):
            return None
        return _met_script(voor(username, key), (session.get("data_provenance") or {}).get(key))

    return van


def _met_script(recept: dict | None, aanroep: object) -> dict | None:
    """Het recept van een eigen berekening met het script van de aanroep die haar maakte."""
    if recept is None or recept.get("stap") != herlaad.STAP_ANALYSE or "tool" in recept:
        return recept
    args = aanroep.get("arguments") if isinstance(aanroep, dict) and aanroep.get("name") == TOOL_RUN_ANALYSIS else None
    code = args.get("code") if isinstance(args, dict) else None
    if not isinstance(code, str):
        return recept
    return {**recept, "tool": TOOL_RUN_ANALYSIS, "args": {"code": code}}


def onthoud(username: str, key: str, recept: dict) -> None:
    """Leg het recept van `key` vast; de eerste maker is de echte, zoals bij de herkomst.

    Eén uitzondering: maakte eerst een controlestap de key en daarna het model zelf, dan wint het model (#1275). Anders
    bleef data die het gesprek wél gebruikt, buiten een heropend gesprek. Het recept gaat naar de database (#1314); een
    databasefout breekt het antwoord niet: dan heeft deze key geen recept, zoals een key die uit de wachtrij viel."""
    try:
        db.wachtend_recept_zet(
            db.wachtend_recept_sleutel(username), key, recept, _nu(), _MAX_WACHTEND, _MAX_WACHTEND_PER_GEBRUIKER
        )
    except Exception as e:  # de database is even weg: geen recept, het antwoord gaat door
        _receptfout("onthouden", e)


def live(username: str | None, key: str) -> None:
    """`username` maakte `key` net zelf: zijn antwoord rust op de data zoals ze nu in de store staat (#472, #762)."""
    if not username:
        return
    herlaad.wis_markering(username, key)
    _live[username, key] = None
    _live.move_to_end((username, key))
    if len(_live) > _MAX_LIVE:
        for sleutel in [s for s in _live if store.meta(s[1]) is None]:
            del _live[sleutel]
    while len(_live) > _MAX_LIVE:
        _live.popitem(last=False)


def onthoud_controlestap(username: str | None, key: str, recept: dict) -> None:
    """`username` kreeg `key` net van een controlestap onder zijn antwoord (#1275): zijn recept, gemarkeerd als controle.

    Alleen voor deze gebruiker, zoals elk recept: een ander krijgt op dezelfde key nog steeds een 404."""
    if not username:
        return
    live(username, key)
    onthoud(username, key, {**recept, CONTROLESTAP: True})


def voor(username: str | None, key: str) -> dict | None:
    """Het recept van deze gebruiker voor `key`: nog wachtend, anders dat van een opgeslagen gesprek.

    Een leesfout van de database is "geen recept": de aanroeper geeft dan zijn gewone antwoord daarop (een 404, de
    melding dat de data er niet meer is), geen crash."""
    if not username:
        return None
    if recept := _wachtend_recept(username, key):
        return recept
    try:
        return db.recipe_for_key(username, key)
    except Exception as e:
        _receptfout("lezen", e)
        return None


def bewaar(username: str, conv_id: str, messages: list) -> None:
    """Bewaar de recepten achter de data van een opgeslagen gesprek, ouders erbij.

    Ze komen uit de database, dus ook van een beurt die op een andere pod liep (#1314). De keys komen van de client:
    daarom één leesopdracht voor alle wachtende recepten van de gebruiker en de ouders in het geheugen, niet een query
    per key. Lukt het lezen niet, dan heeft geen key een recept; het gesprek zelf is dan al opgeslagen."""
    keys = _datakeys(messages)
    if not keys:
        return
    wachtend = _wachtende_recepten(username)
    recepten: dict[str, dict] = {}
    for key in keys:
        while isinstance(key, str) and key not in recepten and (recept := wachtend.get(key)):
            recepten[key] = recept
            key = recept.get("afgeleid_van")
    db.save_recipes(username, conv_id, recepten)


def keys_van_gesprek(username: str, conv_id: object) -> list[str]:
    """De data-keys van een eigen, opgeslagen gesprek met een recept, ouders eerst.

    Een heropend gesprek kent zo zijn data weer; wat de store kwijt is, komt pas terug als een
    rapport erom vraagt (herstel_data_keys). Alleen de recepten van deze gebruiker. Zonder de tabellen van een
    controlestap (#1275): die bewaart het gesprek alleen voor hun CSV.
    """
    if not isinstance(conv_id, str) or not conv_id:
        return []
    bewaard = {key: r for key, r in db.recipes_for(username, conv_id).items() if not r.get(CONTROLESTAP)}

    def diepte(key: str) -> int:
        stappen, ouder = 0, bewaard[key].get("afgeleid_van")
        while isinstance(ouder, str) and ouder in bewaard and stappen < len(bewaard):
            stappen, ouder = stappen + 1, bewaard[ouder].get("afgeleid_van")
        return stappen

    return sorted(bewaard, key=diepte)


def vergeet(username: str, keys) -> None:
    """Een verwijderd gesprek laat ook bij de wachtende recepten geen recept achter."""
    try:
        db.wachtend_recept_wis(db.wachtend_recept_sleutel(username), keys)
    except Exception as e:
        _receptfout("wissen", e)


def vergeet_gebruiker(username: str) -> None:
    """Na "verwijder al mijn gegevens" (#646) geen recept van deze gebruiker meer, ook niet van een nooit opgeslagen
    gesprek: die staan niet in `data_recipes`, dus `vergeet` met de keys daaruit mist ze. De transactie van het
    verwijderen wist de wachtende recepten ook (persistence/verwijderen.py); dit is voor wie haar niet doorliep."""
    try:
        db.wachtend_recept_vergeet(db.wachtend_recept_sleutel(username))
    except Exception as e:
        _receptfout("vergeten", e)
    for sleutel in [s for s in list(_live) if s[0] == username]:
        _live.pop(sleutel, None)
    herlaad.vergeet_gebruiker(username)


def terughalen(username: str | None, key: str) -> herlaad.Herlaadresultaat | None:
    """Zet `key` terug in de store als hij weg is; None als hij er is of geen recept heeft."""
    if store.get(key) is not None:
        markeer_na_herstart(username, key)
        return None
    if (recept := voor(username, key)) is None:
        return None
    return herlaad.herlaad(key, recept, lambda ouder: voor(username, ouder), username)


def markeer_na_herstart(username: str | None, key: str) -> None:
    """Markeer `key` voor deze gebruiker als herladen als hij hem vóór de laatste herstart maakte.

    Dan heeft hij er een recept van in de database, maar maakte hij de key in dit proces niet zelf live (#762). Wat de
    store nu onder die key heeft, haalde dit proces op: een recept, of de live vraag van een ander. Het eerdere
    antwoord van deze gebruiker rust niet op die data. Een ander merkt hier niets van (#788).
    """
    if not username or store.meta(key) is None or (username, key) in _live or herlaad.herladen_op(username, key):
        return
    if db.recipe_for_key(username, key) is not None:
        herlaad.markeer(username, key)


def wis() -> None:
    """Alles weg, voor de tests: de wachtende recepten (zonder database of tabel is er niets te wissen), `_live` en de
    herlaadvlaggen."""
    try:
        db.wachtend_recept_leeg()
    except Exception as e:
        logger.debug("wachtende recepten wissen mislukt: %s", foutkenmerk(e))
    _live.clear()
    herlaad.wis()


def _wachtend_recept(username: str, key: str) -> dict | None:
    """Het wachtende recept van `username` voor `key`, of None; ook bij een databasefout."""
    try:
        return db.wachtend_recept_lees(db.wachtend_recept_sleutel(username), key)
    except Exception as e:
        _receptfout("lezen", e)
        return None


def _wachtende_recepten(username: str) -> dict[str, dict]:
    """Alle wachtende recepten van `username` per key, in één opdracht; leeg bij een databasefout."""
    try:
        return db.wachtend_recept_lees_alle(db.wachtend_recept_sleutel(username))
    except Exception as e:
        _receptfout("lezen", e)
        return {}


def _nu() -> float:
    return time.time()


def _receptfout(wat: str, e: Exception) -> None:
    """Een databasefout bij een recept in het log: alleen wat er misging en het kenmerk van de fout, nooit de
    gebruikersnaam, de key of het recept. Ook geen traceback op DEBUG: de tekst van een driverfout kan de parameters
    noemen."""
    logger.warning("wachtend recept %s mislukt: %s", wat, foutkenmerk(e))


def _datakeys(messages: list) -> list[str]:
    """De data achter de stappen van een gesprek: de tabellen onder een antwoord (tools[].exportKey, #269) en
    de key die elke stap meldde (tools[].dataKey, #551), elk één keer, in volgorde.

    Alleen op exportKey kende een gesprek met een lader en een KPI, zonder selectie in de store, bij
    heropenen geen data meer: dan vroeg de app om eerst een nieuwe vraag te stellen.

    Hooguit `_MAX_DATAKEYS`, de laatste (#1314): de berichten komen van de client. De laatste zijn die van de jongste
    beurten; die van eerdere beurten kreeg het gesprek al bij een eerdere PUT."""
    keys = [
        tool[veld]
        for m in messages or []
        if isinstance(m, dict) and isinstance(m.get("tools"), list)
        for tool in m["tools"]
        if isinstance(tool, dict)
        for veld in ("exportKey", "dataKey")
        if isinstance(tool.get(veld), str)
    ]
    return list(dict.fromkeys(keys))[-_MAX_DATAKEYS:]
