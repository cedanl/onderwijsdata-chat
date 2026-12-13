"""Which cached datasets belong to one conversation.

The store is shared by every session, so a report must ask the
session which of its keys are theirs instead of listing the whole store.
"""

import json
from dataclasses import dataclass, field

from tools import fouten, herlaad, store
from tools.schemas import TOOL_COMPUTE_KPI, TOOL_GET_MBO_INDICATOREN, TOOL_QUERY_DATA, TOOL_RUN_ANALYSIS

from . import recepten
from .bronvermelding import vastgelegde_bronnen

# Rekentools waarvan de uitkomst in de chat al uit de data kwam: bewijs voor het rapport (#397).
# query_data alleen met aggregatie: een rijenselectie staat al in de datasetcontext.
_REKENTOOLS = frozenset({TOOL_COMPUTE_KPI, TOOL_RUN_ANALYSIS})
# Tools zonder tabel in de store (geen data_key) waarvan het toolresultaat zelf het bewijs is: het rapport mag de getallen
# erin noemen, en het bewijs hoort bij de beurt waarin ze ontstonden (#1077). De mbo-indicatoren per instelling.
BEWIJSTOOLS = frozenset({TOOL_GET_MBO_INDICATOREN})
_MAX_REKENBEWIJS = 30

# Wat lineage, rekenbewijs en bronregels sinds de vorige afgeronde beurt kregen: de inhoud van haar rij in
# `beurtbewijs` (agent/beurtbewijs.py). Een gestopte, afgebroken of mislukte beurt en een verduidelijkingskaart maken
# geen rij, dus wat zij opleverden blijft hier staan tot de volgende afgeronde beurt.
_NIEUWE_LINEAGE = "_nieuwe_lineage"
_NIEUW_REKENBEWIJS = "_nieuw_rekenbewijs"
_NIEUWE_BRONNEN = "_nieuwe_bronnen"
# Het hoofdgetal onder het antwoord van deze beurt (#1258), voor haar rij in `beurtbewijs` (#1276). Anders dan de lineage
# gaat het niet mee naar een volgende beurt: het hoort bij dit ene antwoord (`neem_hoofdgetal`, `vergeet_hoofdgetal`).
_NIEUW_HOOFDGETAL = "_nieuw_hoofdgetal"


def is_bewijs_zonder_tabel(bewijs: dict) -> bool:
    """Of een item uit het rekenbewijs het resultaat van een `BEWIJSTOOLS`-tool is: het rust op geen key."""
    return bewijs.get("tool") in BEWIJSTOOLS


def met_vraag(bewijs: dict, vraag: int | None) -> dict:
    """Het item met het nummer van zijn vraag, of zonder nummer als dat onbekend is (een antwoord buiten de geschiedenis).

    Een item van een bron met een tabel in de store heeft er geen en blijft zoals het was."""
    if "vraag" not in bewijs:
        return bewijs
    zonder = {k: v for k, v in bewijs.items() if k != "vraag"}
    return {**zonder, "vraag": vraag} if vraag else zonder


def _rekent(call: dict) -> bool:
    if call.get("name") in _REKENTOOLS | BEWIJSTOOLS:
        return True
    return call.get("name") == TOOL_QUERY_DATA and bool((call.get("arguments") or {}).get("aggregate"))


def record_data_key(session: dict, tool_result: str, call: dict | None = None) -> None:
    """Remember the data_key a tool result points to, if it has one.

    `call` ({"name", "arguments"}) is the tool call that produced it: its
    provenance. A report needs that to reuse the selection the conversation
    made instead of guessing it again from the key (#174).
    """
    try:
        parsed = json.loads(tool_result)
    except (TypeError, ValueError):
        return
    key = parsed.get("data_key") if isinstance(parsed, dict) else None
    if isinstance(key, str):
        keys = session.setdefault("data_keys", [])
        if key not in keys:
            keys.append(key)
        # Bij welke vraag van de gebruiker de key ontstond, zodat het rapport een latere bijsturing ziet (#733).
        if nummer := len(gebruikersvragen(session)):
            session.setdefault("data_vraag", {}).setdefault(key, nummer)
        _leg_bronnen_vast(session, key)
        if call is not None:
            # Keys are deterministic per selection: the first producer is the real one.
            provenance = session.setdefault("data_provenance", {})
            if key not in provenance:
                # Wat sinds de vorige afgeronde beurt bijkwam gaat in de rij van de volgende (ADR-009, #875).
                session.setdefault(_NIEUWE_LINEAGE, {})[key] = call
            provenance.setdefault(key, call)
            # Dit antwoord rust op de data zoals ze nu is: voor deze gebruiker is ze niet herladen (#472, #788).
            recepten.live(session.get("username"), key)
            # Buiten het geheugen bewaard bij het opslaan van het gesprek: zo overleeft de key een herstart (#472).
            if session.get("username") and (recept := herlaad.recept(key, call)) is not None:
                recepten.onthoud(session["username"], key, recept)


def _leg_bronnen_vast(session: dict, key: str) -> None:
    """De bronregels van de tabellen achter een nieuwe key, zoals nu geladen: een vervolgantwoord dat de data noemt,
    krijgt ze ook als de store haar kwijt is, of na heropenen in een nieuw proces (#987). De eerste vastlegging wint,
    zoals de eerste maker in `data_provenance`; ook zonder aanroep en zonder gebruikersnaam (geen rij, wel live)."""
    vastgelegd = session.setdefault("data_bronnen", {})
    if key in vastgelegd or not (bronnen := vastgelegde_bronnen(key)):
        return
    vastgelegd[key] = bronnen
    session.setdefault(_NIEUWE_BRONNEN, {})[key] = bronnen


def is_vraag(bericht: dict) -> bool:
    """Is dit bericht een vraag van de gebruiker: een gebruikersbericht met tekst."""
    return (
        bericht.get("role") == "user" and isinstance(bericht.get("content"), str) and bool(bericht["content"].strip())
    )


def gebruikersvragen(session: dict) -> list[str]:
    """De vragen van de gebruiker in dit gesprek, in volgorde: elk gebruikersbericht met tekst.

    Ook na heropenen (de geschiedenis) en met het antwoord op een verduidelijkingskaart (#732, #733).
    """
    return [m["content"] for m in session.get("messages") or [] if is_vraag(m)]


def beschikbare_jaren(session: dict) -> int | None:
    """Het grootste aantal schooljaren van de data die bij de huidige vraag geladen is; None zonder zulke data.

    Uit de store (`KeyMeta.schooljaren`, dezelfde jaren als `beschikbare_schooljaren` in het toolresultaat), alleen voor
    de keys die bij deze vraag ontstonden (`data_vraag`)."""
    nummer = len(gebruikersvragen(session))
    keys = [k for k, n in (session.get("data_vraag") or {}).items() if n == nummer]
    aantallen = [len(m.schooljaren) for k in keys if (m := store.meta(k)) is not None and m.schooljaren]
    return max(aantallen) if aantallen else None


# Elke regel van een formulier uit `formulier.als_tekst` eindigt zo; het gesprek bewaart geen ander merkteken.
_FORMULIERREGEL_EINDE = "; of anders)"


def _regels(tekst: object) -> list[str]:
    return [r.strip() for r in tekst.splitlines() if r.strip()] if isinstance(tekst, str) else []


def _formulieropties(tekst: object) -> list[set[str]]:
    """Per regel van een formulier (`formulier.als_tekst`: "Vraag (A; B; of anders)") de labels van de opties; leeg als
    `tekst` geen formulier is. Het haakje dat de opties opent zoekt terug vanaf het slothaakje, zodat een haakje in een
    label of in de vraag meetelt."""
    uit: list[set[str]] = []
    for regel in _regels(tekst):
        if not regel.endswith(_FORMULIERREGEL_EINDE):
            return []
        diepte = 0
        for i in range(len(regel) - 1, -1, -1):
            diepte += {")": 1, "(": -1}.get(regel[i], 0)
            if diepte == 0:
                break
        else:
            return []
        uit.append({o.strip() for o in regel[i + 1 : -len(_FORMULIERREGEL_EINDE)].split("; ") if o.strip()})
    return uit


def is_formulier_tekst(tekst: object) -> bool:
    """Is dit de tekst van een verduidelijkingsformulier (`formulier.als_tekst`): elke regel eindigt op "; of anders)"."""
    return bool(_formulieropties(tekst))


def is_formulierantwoord(antwoord: object, formuliertekst: object) -> bool:
    """Is `antwoord` het antwoord op dit formulier (`formulier.tekst`), en geen nieuwe vraag van de gebruiker.

    Een antwoord heeft per zichtbare vraag een regel "Kop: keuze", dus hoogstens zoveel regels als het formulier, en
    minstens één regel begint met een optie van het formulier (de rest mag vrije tekst bij "Anders" zijn). De gebruiker
    mag een open formulier laten liggen en een nieuwe vraag typen; ook een vraag met een dubbele punt ("Even iets anders:
    …") is zo'n vraag. Bij twijfel geldt het bericht als vraag: een beurt te veel is een extra regel in de checklist, een
    ingeslikte vraag verbergt haar data onder een andere beurt.
    """
    opties = _formulieropties(formuliertekst)
    regels = _regels(antwoord)
    if not opties or not regels or len(regels) > len(opties):
        return False
    labels = set().union(*opties)
    met_optie = False
    for regel in regels:
        kop, scheiding, waarde = regel.partition(": ")
        if not scheiding or not kop.strip() or not waarde.strip():
            return False
        met_optie = met_optie or any(waarde == label or waarde.startswith(f"{label}, ") for label in labels)
    return met_optie


def oorspronkelijke_vragen(session: dict) -> dict[int, int]:
    """Per vraagnummer van `gebruikersvragen` (1-based) het nummer van de vraag die de gebruiker echt stelde.

    Het antwoord op een formulier is een gebruikersbericht, maar geen nieuwe vraag: het volgt op de assistentbeurt met de
    formuliertekst (de toolberichten van het modelformulier ertussen tellen niet) en heeft de vorm van een antwoord
    (`is_formulierantwoord`); een nieuwe vraag na een formulier dat de gebruiker liet liggen, blijft een eigen vraag. Dat
    antwoord verwijst naar de vraag waarop het formulier volgde, ook als die zelf een antwoord was (een tweede formulier).
    Alleen uit de berichtvolgorde en de tekst, dus ook voor een heropend gesprek, zonder sessieveld; de nummering van
    `gebruikersvragen` blijft zoals ze was.
    """
    wortels: dict[int, int] = {}
    nummer = 0
    vorige_assistent: object = None
    for bericht in session.get("messages") or []:
        if is_vraag(bericht):
            nummer += 1
            na_formulier = nummer > 1 and is_formulierantwoord(bericht["content"], vorige_assistent)
            wortels[nummer] = wortels[nummer - 1] if na_formulier else nummer
            vorige_assistent = None
        elif bericht.get("role") == "assistant":
            vorige_assistent = bericht.get("content")
        elif bericht.get("role") != "tool":
            vorige_assistent = None
    return wortels


def vorige_databeurt(session: dict) -> list[str]:
    """De keys van de laatste eerdere vraag waarbij data ontstond, in volgorde; leeg als er geen was (#975).

    Uit `data_vraag`: ook na heropenen bekend (beurtbewijs.zet_terug). Een key van de huidige vraag telt niet mee.
    """
    nu = len(gebruikersvragen(session))
    eerder = {key: nummer for key, nummer in (session.get("data_vraag") or {}).items() if nummer < nu}
    laatste = max(eerder.values(), default=None)
    return [key for key, nummer in eerder.items() if nummer == laatste]


def data_lineage(session: dict, key: str) -> list[dict]:
    """The tool calls that produced `key`, from the load call to the last query.

    A query_data call names its parent in its data_key argument; follow that
    back as far as provenance was recorded. Empty when nothing was recorded.
    """
    provenance = session.get("data_provenance", {})
    lineage: list[dict] = []
    while key in provenance and len(lineage) < len(provenance):
        call = provenance[key]
        lineage.insert(0, call)
        key = call.get("arguments", {}).get("data_key")
    return lineage


# De store leeft in het geheugen: na een herstart is de data van een gesprek weg (CH-44).
_OPNIEUW = "Stel je vraag opnieuw om de data op te halen; daarna kun je het rapport maken."
_OPNIEUW_BEURT = "Stel je vraag opnieuw om de data op te halen."
DATA_WEG = f"De data van dit gesprek is niet meer beschikbaar: de server is intussen herstart. {_OPNIEUW}"


def session_data_keys(session: dict) -> list[str]:
    """This conversation's data keys that are still in the store, in load order."""
    return [key for key in session.get("data_keys", []) if store.get(key) is not None]


def ontbrekende_data_keys(session: dict) -> list[str]:
    """Keys this conversation loaded that the store no longer holds."""
    return [key for key in session.get("data_keys", []) if store.get(key) is None]


@dataclass(frozen=True)
class Herstel:
    """Wat herstel_data_keys terugzette en wat niet."""

    # Per herladen key van het gesprek de melding dat de bron kan zijn gewijzigd.
    notities: tuple[str, ...] = ()
    # Key -> waarom hij niet terugkwam; leeg als er geen recept van was.
    onherstelbaar: dict[str, str] = field(default_factory=dict)

    @property
    def melding(self) -> str:
        """Per key de stap of bron die het tegenhield; zonder recept de melding van vóór #472."""
        redenen = list(dict.fromkeys(r for r in self.onherstelbaar.values() if r))
        if not redenen:
            return DATA_WEG
        return f"De data van dit gesprek is niet meer beschikbaar. {' '.join(redenen)} {_OPNIEUW}"

    @property
    def melding_voor_beurt(self) -> str:
        """Dezelfde melding voor een chatbeurt, zonder de verwijzing naar het rapport (#1086)."""
        return self.melding.replace(_OPNIEUW, _OPNIEUW_BEURT)

    @property
    def notitie(self) -> str | None:
        """De melding bij herladen data, of None als het gesprek alleen data van zijn eigen antwoorden heeft."""
        # De langste noemt ook wanneer een CBS-tabel laatst wijzigde.
        return f"De data van dit gesprek is {max(self.notities, key=len)}." if self.notities else None


def herstel_data_keys(session: dict, username: str | None) -> Herstel:
    """Haal de keys van dit gesprek die de store kwijt is terug uit hun recept (#472).

    Wat niet terugkomt, staat met zijn reden in `onherstelbaar`: wie daarop doorgaat,
    werkt op een deel van de data. De melding komt van elke key die na zijn antwoord is
    opgehaald, ook door een eerder verzoek of de vraag van een ander.

    Bij de eerste bronfout stopt het herladen (#1050): elke volgende key wachtte anders opnieuw op de herhalingen en
    timeouts van een bron die eruit ligt, minutenlang zonder bericht, terwijl één onherstelbare key al genoeg is om
    het rapport te stoppen. De melding noemt dan alleen die eerste bron.
    """
    onherstelbaar: dict[str, str] = {}
    for key in session.get("data_keys", []):
        if store.get(key) is not None:
            recepten.markeer_na_herstart(username, key)  # er nog, of al terug als ouder van een eerdere key
            continue
        uitkomst = recepten.terughalen(username, key)
        if uitkomst is None:
            onherstelbaar[key] = ""
        elif not uitkomst.gelukt:
            onherstelbaar[key] = uitkomst.melding
            if uitkomst.bronfout:
                break
    notities = (tekst for key in session_data_keys(session) if (tekst := herlaad.notitie(username, key)))
    return Herstel(tuple(dict.fromkeys(notities)), onherstelbaar)


def record_rekenbewijs(session: dict, tool_result: str, call: dict) -> None:
    """Bewaar de uitkomst van een geslaagde rekentool met zijn aanroep (#397).

    Een KPI of afgeleid getal (som, verschil) dat compute_kpi of run_analysis gaf, is in de
    rapportfase anders geen bewijs: die controleert alleen zijn eigen toolresultaten.
    Alleen het toolresultaat telt, nooit de vrije antwoordtekst.

    Hetzelfde geldt voor een tool zonder tabel in de store (`BEWIJSTOOLS`, #1077): haar cijfers staan nergens anders. Zo'n
    item krijgt het nummer van de vraag waarbij het ontstond (`vraag`), want er is geen key die het aan een beurt bindt.
    """
    if not _rekent(call) or fouten.code(tool_result) is not None:
        return
    try:
        parsed = json.loads(tool_result)
    except (TypeError, ValueError):
        return
    if not isinstance(parsed, dict) or "fout" in parsed:
        return
    nieuw = {"tool": call["name"], "argumenten": call.get("arguments") or {}, "resultaat": tool_result}
    if call["name"] in BEWIJSTOOLS:
        nieuw["vraag"] = len(gebruikersvragen(session))
    voeg_rekenbewijs_toe(session, [nieuw])
    voeg_rekenbewijs_toe(session, [nieuw], sleutel=_NIEUW_REKENBEWIJS)


def voeg_controlebewijs_toe(session: dict, items: list[dict]) -> None:
    """De regels onder het antwoord uit code (andere definities, kruiscontrole; #1256, #1259) in het bewijs: in de
    sessie voor het rapport, en in de rij van deze beurt (beurtbewijs)."""
    if items:
        voeg_rekenbewijs_toe(session, items)
        voeg_rekenbewijs_toe(session, items, sleutel=_NIEUW_REKENBEWIJS)


# Het rekenbewijs met een getal dat de gebruiker zelf invoerde (#1258): het staat in de rij van zijn beurt, maar is
# nooit bewijs voor een ander getal, ook niet in het rapport.
INVOER_GEBRUIKER = "gebruiker"


def is_invoer_van_gebruiker(bewijs: dict) -> bool:
    eigen = (bewijs.get("argumenten") or {}).get("eigen_getal") if isinstance(bewijs, dict) else None
    return isinstance(eigen, dict) and eigen.get("invoer") == INVOER_GEBRUIKER


def voeg_rekenbewijs_toe(session: dict, items: list[dict], sleutel: str = "rekenbewijs") -> None:
    """Zet rekenuitkomsten achteraan in het bewijs van de sessie; hoogstens de laatste `_MAX_REKENBEWIJS` blijven."""
    bewijs = session.setdefault(sleutel, [])
    bewijs.extend(items)
    bewijs[:] = begrens_rekenbewijs(bewijs)


def begrens_rekenbewijs(items: list[dict]) -> list[dict]:
    """De laatste `_MAX_REKENBEWIJS` rekenuitkomsten: zo veel kent de sessie, live en na heropenen."""
    return items[-_MAX_REKENBEWIJS:]


def leg_hoofdgetal_klaar(session: dict, info: dict) -> None:
    """Het hoofdgetal van het antwoord dat nu afrondt, voor zijn rij in `beurtbewijs` (#1276)."""
    session[_NIEUW_HOOFDGETAL] = info


def neem_hoofdgetal(session: dict) -> dict | None:
    """Het hoofdgetal van het antwoord dat nu een rij krijgt, of None; daarna is het weg."""
    return session.pop(_NIEUW_HOOFDGETAL, None)


def vergeet_hoofdgetal(session: dict) -> None:
    """Een nieuwe beurt begint: een hoofdgetal van een beurt zonder rij (gestopt, mislukt) hoort niet bij de volgende."""
    session.pop(_NIEUW_HOOFDGETAL, None)


def neem_beurtbewijs(session: dict) -> tuple[dict[str, dict], list[dict], dict[str, list[dict]]]:
    """Lineage, rekenbewijs en bronregels per key die bijkwamen sinds de vorige afgeronde beurt; daarna begint de
    telling opnieuw."""
    lineage = session.pop(_NIEUWE_LINEAGE, None) or {}
    rekenbewijs = session.pop(_NIEUW_REKENBEWIJS, None) or []
    bronnen = session.pop(_NIEUWE_BRONNEN, None) or {}
    return lineage, rekenbewijs, bronnen


def rekenbewijs(session: dict) -> list[dict]:
    """De bewaarde rekenuitkomsten van dit gesprek, oudste eerst; zonder een getal dat de gebruiker invoerde (#1258)."""
    return [b for b in session.get("rekenbewijs") or [] if not is_invoer_van_gebruiker(b)]
