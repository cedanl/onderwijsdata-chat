"""Welke beurten met data in een rapport komen: de keuze van de gebruiker bij "Genereer rapport" (#908).

Het rapport kreeg alles wat het gesprek ophaalde. Een zijsprong, een verkeerde dataset of een vervangen vraag ging dus
mee, tenzij de gebruiker de afbakening typte. Nu toont de app een checklist van de beurten met data, en de server
rapporteert alleen over de beurten die de gebruiker aanliet. Alles in code, zonder model.

**Een beurt** is een vraag van de gebruiker (`session_data.gebruikersvragen`, 1-based) waarbij minstens één key
ontstond (`session["data_vraag"]`, #733). Een key hoort bij de beurt waarin hij voor het eerst ontstond. Een beurt die
alleen data van een eerdere beurt hergebruikt, heeft geen eigen regel.

**Een formulierantwoord is geen eigen beurt.** Het antwoord op een verduidelijkingsformulier ("Telling: Personen") is
wel een gebruikersbericht en telt dus in `gebruikersvragen` en in `data_vraag`, maar de data erna hoort bij de vraag
waarop het formulier volgde. Die vraag is de beurt in de checklist (`session_data.oorspronkelijke_vragen`, uit de
berichtvolgorde, dus ook na heropenen en voor gesprekken van vóór deze regel). De nummers van `data_vraag` en van
`gebruikersvragen` blijven zoals ze zijn; alleen de checklist, `kies` en `beperk` rekenen met de oorspronkelijke vraag.
Zet de gebruiker die beurt uit, dan gaan het formulier en zijn antwoord mee weg.
Een nieuwe vraag na een formulier dat de gebruiker liet liggen, is geen antwoord en blijft een eigen beurt
(`session_data.is_formulierantwoord`); bij twijfel geldt een bericht als vraag.

**Een bron zonder tabel in de store** (`session_data.BEWIJSTOOLS`, #1077) heeft geen key; haar bewijs draagt het nummer van de
vraag waarbij het ontstond. Zo staat een beurt met alleen zo'n bron in de checklist, met haar bronregel, en gaat haar bewijs
alleen mee als de gebruiker die beurt aanliet. Een item zonder geldig nummer hoort bij geen beurt en gaat niet mee.

**Geen checklist** zonder bewijs per beurt: heeft een key van het gesprek geen vraagnummer (een gesprek van vóór #875,
of een antwoord dat de geschiedenis niet meer haalt), dan weten we niet bij welke beurt hij hoort en blijft het
huidige gedrag staan, het hele gesprek. Een selectie bij zo'n gesprek wordt geweigerd, niet geraden.

**Het filter** bouwt een weergave van het gesprek zonder de uitgezette beurten (`beperk`): hun vraag en antwoord, hun
keys, het rekenbewijs en de figuren die erop rustten. Daarna ziet `agent.report` niets meer van wat de gebruiker
uitzette: de datasets, bronnen, definities, dataversie, controles (#754, #872) en afwijkingen volgen vanzelf uit die
weergave. Bewust een witte lijst van velden: een veld dat hier niet staat, bereikt het rapport niet.

**Eén uitzondering, met reden:** de herkomst van een geselecteerde key blijft zijn hele keten tot de laadaanroep. Bouwt
een beurt voort op de key van een uitgezette beurt, dan komt de bron van die laadaanroep in de bronnen: de data van het
rapport komt er immers vandaan. De uitgezette beurt zelf (vraag, figuur, tabel) blijft weg, en de regel van de
checklist zegt waar een beurt op voortbouwt (`bouwt_voort_op`), zodat de gebruiker dit voor zijn keuze weet.

**Figuren** (#993): per beurt ook de figuren die op haar data rusten (`figuren`, uit `agent.figuurstappen`), met de
titel van de figuur die de server maakte. Een figuur hoort bij de beurt waarin de data van haar `data_key` ontstond,
of anders de key die ze maakte: een latere beurt als "maak hem horizontaal" zonder nieuwe data heeft geen eigen regel,
haar figuur staat bij de beurt van de data. Het rapport bevat alleen de figuren die de gebruiker koos (hoogstens
`MAX_FIGUREN`); een gekozen figuur trekt de beurten van haar keys mee in de selectie. Welke beurten dat zijn, staat
per figuur in de checklist (`beurten`, #1045), zodat de app ze aanvinkt en het rapport niet stil rust op een beurt die
in de checklist uit staat.

**Grafiektype** (#996): per figuur ook het type uit de chat (`soort`), de typen die bij haar data passen (`opties`) en
het aanbevolen type met de reden (`aanbevolen`), uit `agent.figuursoort`. De gebruiker kiest er een (`soorten`, per
figuur-id); `kies` laat alleen een type door dat in de opties van een gekozen figuur staat, met dezelfde functie als de
checklist, zodat ze het eens zijn.

**Tabellen** (#1535): per beurt ook elke markdowntabel uit het antwoord (`tabellen`, `{id, kop}`, in tekstvolgorde, uit
`agent.mdtabel.tabellen`). Alleen tekst die de server zelf schreef telt: in een levend gesprek het antwoord uit de sessie,
na heropenen alleen een antwoord met een rij in `beurtbewijs` (`beurtbewijs.is_eigen_antwoord`, dezelfde regel als
`eerdere_antwoorden`); een afgebroken antwoord niet. Tabeltekst van de client telt nooit: de server leest de tabel zelf
uit de sessie (`vaste_tabellen`), de client stuurt alleen ids. Een gekozen tabel trekt haar beurt mee, zoals een figuur;
het rapport neemt hoogstens `MAX_TABELLEN` tabellen over, en pas na een eigen controle van elke cel (agent/report.py).

**Niet gecontroleerd** (#1618): stopte het laatste antwoord van een beurt vóór de controle (stopknop, tijdsgrens,
verbinding weg), dan blijft de beurt in de checklist, want haar data is er, maar met `niet_gecontroleerd`. De app zegt
dat bij de vraag; de gebruiker kiest zelf of die data in het rapport komt.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from core.errors import Gebruikersfout

from . import beurtbewijs, figuursoort, figuurstappen
from .bronvermelding import bronnen_van
from .datasetcontext import build_recipe, sources_from_recipe
from .history import AFGEBROKEN
from .mdtabel import tabellen as md_tabellen
from .selectie import stapkeys
from .session_data import (
    data_lineage,
    gebruikersvragen,
    is_bewijs_zonder_tabel,
    is_vraag,
    oorspronkelijke_vragen,
    rekenbewijs,
)

# Een vraag in de checklist: genoeg om de beurt te herkennen, op één regel. De volledige tekst blijft in het gesprek.
MAX_VRAAG_TEKENS = 200

LEGE_SELECTIE = "Kies minstens één vraag met data voor het rapport. Zonder data kan ik geen rapport maken."
VEROUDERDE_SELECTIE = "Je keuze past niet meer bij dit gesprek. Sluit het venster en open het opnieuw."

# Zoveel figuren uit het gesprek neemt een rapport hoogstens over (besluit 10-11, #993).
MAX_FIGUREN = 4
TE_VEEL_FIGUREN = f"Kies hoogstens {MAX_FIGUREN} figuren voor het rapport."
ZONDER_TITEL = "Figuur zonder titel"

# Zoveel tabellen uit het gesprek neemt een rapport hoogstens over (#1535).
MAX_TABELLEN = 4
TE_VEEL_TABELLEN = f"Kies hoogstens {MAX_TABELLEN} tabellen voor het rapport."
# De kop van een tabel in de checklist: genoeg om haar te herkennen, op één regel.
MAX_KOP_TEKENS = 120


@dataclass(frozen=True)
class Keuze:
    """Wat de gebruiker voor het rapport koos: de beurten (None is het hele gesprek), de figuren in volgorde, en per
    figuur-id een ander grafiektype dan in de chat (#996)."""

    beurten: frozenset[int] | None = None
    figuren: tuple[str, ...] = ()
    soorten: dict[str, str] = field(default_factory=dict)
    tabellen: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChatTabel:
    """Een tabel uit een antwoord dat de server schreef (#1535): de kop, de datarijen en de markdown zoals in de chat."""

    id: str
    beurt: int
    kop: tuple[str, ...]
    rijen: tuple[tuple[str, ...], ...]
    tekst: str
    bronnen: tuple[str, ...] = ()
    keys: tuple[str, ...] = ()  # de keys van haar beurt: waar het rapport voor deze tabel op rust


def beurten_met_data(session: dict) -> list[dict]:
    """De checklist van een gesprek: per beurt met data `beurt`, `vraag`, `bronnen`, `bouwt_voort_op`, `figuren` en
    `tabellen`.

    `bronnen` zijn de bronregels van de data van die beurt, zoals het rapport ze noemt (catalogustitel en dataset-ID,
    uit code). `figuren` zijn de figuren van die beurt als `{id, titel, beurten, soort, opties, aanbevolen}`, in de
    volgorde waarin ze ontstonden; `beurten` zijn de gesorteerde nummers van de beurten van al haar keys, haar eigen
    beurt inbegrepen (#1045); de rest is het grafiektype (`figuursoort.velden`, #996). `tabellen` zijn de tabellen uit
    het antwoord van die beurt als `{id, kop}` (#1535, zie boven). `niet_gecontroleerd` (alleen als het zo is) zegt dat
    het laatste antwoord van die beurt afbrak vóór de controle (#1618). Leeg als het gesprek geen beurten met data
    heeft, of als niet elke key bij een beurt te plaatsen is.
    """
    nummers = _vraagnummers(session)
    per_beurt: dict[int, list[str]] = {}
    for key, nummer in nummers.items():
        per_beurt.setdefault(nummer, []).append(key)
    figuren: dict[int, list[dict]] = {}
    for stap in figuurstappen.stappen(session):
        if (thuis := _thuisbeurt(stap, nummers)) is not None:
            figuren.setdefault(thuis, []).append(
                {
                    "id": stap["id"],
                    "titel": stap.get("titel") or ZONDER_TITEL,
                    "beurten": sorted(_beurten_van(stap, nummers)),
                    **figuursoort.velden(stap),
                }
            )
    zonder_tabel = _bewijs_zonder_tabel(session) if nummers else {}
    tabellen = _tabellen_per_beurt(session) if nummers else {}
    afgebroken = _afgebroken_beurten(session) if nummers else set()
    vragen = gebruikersvragen(session)
    return [
        {
            "beurt": nummer,
            "vraag": _kort(vragen[nummer - 1]),  # `nummer` is de oorspronkelijke vraag, nooit een formulierantwoord
            "bronnen": _bronnen(session, per_beurt.get(nummer, []), zonder_tabel.get(nummer, [])),
            "bouwt_voort_op": sorted(
                {
                    vorig
                    for key in per_beurt.get(nummer, [])
                    for ouder in _voorouders(session, key)
                    if (vorig := nummers.get(ouder)) is not None and vorig != nummer
                }
            ),
            "figuren": figuren.get(nummer, []),
            "tabellen": [{"id": t.id, "kop": _kop(t.kop)} for t in tabellen.get(nummer, [])],
            **({"niet_gecontroleerd": True} if nummer in afgebroken else {}),
        }
        for nummer in sorted({*per_beurt, *zonder_tabel})
    ]


def kies(
    session: dict, beurten: object, figuren: object = None, soorten: object = None, tabellen: object = None
) -> Keuze:
    """De beurten en figuren die de gebruiker koos, gecontroleerd tegen het gesprek; de client wordt niet vertrouwd.

    `beurten` None betekent het hele gesprek: er is geen selectie gestuurd, of alle beurten staan aan (ook doordat een
    gekozen figuur haar beurt meetrok), zodat het rapport hetzelfde is als zonder selectie. `figuren` zijn ids uit de
    checklist; zonder (een oudere client) of leeg komt er geen figuur in het rapport. Een lege selectie, een onbekend
    nummer of id, iets dat geen lijst getallen of ids is, meer dan `MAX_FIGUREN` figuren en een selectie bij een gesprek
    zonder checklist worden geweigerd (`Gebruikersfout`). Onbekende nummers negeren zou stil een ander rapport geven dan
    de gebruiker op zijn scherm kiest. `soorten` (#996) is per gekozen figuur een type uit haar opties; zonder blijft
    elke figuur zoals in de chat. Een id die niet bij de gekozen figuren hoort, een type buiten haar opties of iets dat
    geen object is, wordt net zo geweigerd. `tabellen` (#1535) zijn ids van tabellen uit de checklist, hoogstens
    `MAX_TABELLEN`; een onbekende of dubbele id wordt geweigerd, en een gekozen tabel trekt haar beurt mee.
    """
    items = beurten_met_data(session) if beurten is not None or figuren or tabellen else []
    gekozen_figuren = _gekozen_figuren(items, figuren)
    gekozen_soorten = _gekozen_soorten(items, gekozen_figuren, soorten)
    gekozen_tabellen = _gekozen_tabellen(items, tabellen)
    if beurten is None:
        return Keuze(None, gekozen_figuren, gekozen_soorten, gekozen_tabellen)
    if not isinstance(beurten, list) or not all(type(n) is int for n in beurten):
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    bekend = {item["beurt"] for item in items}
    if not set(beurten) <= bekend:
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    # Een gekozen figuur trekt de beurten van haar keys mee (besluit 10-11), een gekozen tabel haar beurt (#1535).
    gekozen = set(beurten) | _beurten_van_figuren(session, gekozen_figuren)
    gekozen |= {item["beurt"] for item in items for t in item["tabellen"] if t["id"] in gekozen_tabellen}
    if not gekozen:
        raise Gebruikersfout(LEGE_SELECTIE)
    return Keuze(None if gekozen == bekend else frozenset(gekozen), gekozen_figuren, gekozen_soorten, gekozen_tabellen)


def _gekozen_figuren(items: list[dict], figuren: object) -> tuple[str, ...]:
    """De gekozen figuur-ids, gecontroleerd tegen de checklist; leeg zonder keuze."""
    if figuren is None or figuren == []:
        return ()
    if not isinstance(figuren, list) or not all(isinstance(f, str) for f in figuren):
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    if len(figuren) > MAX_FIGUREN:
        raise Gebruikersfout(TE_VEEL_FIGUREN)
    bekend = {figuur["id"] for item in items for figuur in item["figuren"]}
    if len(set(figuren)) != len(figuren) or not set(figuren) <= bekend:
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    return tuple(figuren)


def _gekozen_tabellen(items: list[dict], tabellen: object) -> tuple[str, ...]:
    """De gekozen tabel-ids, gecontroleerd tegen de checklist; leeg zonder keuze."""
    if tabellen is None or tabellen == []:
        return ()
    if not isinstance(tabellen, list) or not all(isinstance(t, str) for t in tabellen):
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    if len(tabellen) > MAX_TABELLEN:
        raise Gebruikersfout(TE_VEEL_TABELLEN)
    bekend = {t["id"] for item in items for t in item["tabellen"]}
    if len(set(tabellen)) != len(tabellen) or not set(tabellen) <= bekend:
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    return tuple(tabellen)


def vaste_tabellen(session: dict, ids: tuple[str, ...]) -> list[ChatTabel]:
    """De gekozen tabellen uit het gesprek, in de volgorde van de keuze, gelezen uit de tekst die de server schreef.

    De ids zijn al gecontroleerd (`kies`); een id die hier niet (meer) bestaat, valt weg. Met de bronregels van de data
    van haar beurt, zoals de checklist ze noemt: die komen onder de tabel in het rapport."""
    if not ids:
        return []
    nummers = _vraagnummers(session)
    per_beurt = _tabellen_per_beurt(session) if nummers else {}
    zonder_tabel = _bewijs_zonder_tabel(session)
    keys: dict[int, list[str]] = {}
    for key, nummer in nummers.items():
        keys.setdefault(nummer, []).append(key)
    op_id = {t.id: t for lijst in per_beurt.values() for t in lijst}
    gekozen = []
    for i in ids:
        if (t := op_id.get(i)) is not None:
            bronnen = _bronnen(session, keys.get(t.beurt, []), zonder_tabel.get(t.beurt, []))
            eigen = tuple(keys.get(t.beurt, []))
            gekozen.append(ChatTabel(t.id, t.beurt, t.kop, t.rijen, t.tekst, tuple(bronnen), eigen))
    return gekozen


def _tabellen_per_beurt(session: dict) -> dict[int, list[ChatTabel]]:
    """Per beurt (de oorspronkelijke vraag) de tabellen uit de antwoorden die de server schreef, in tekstvolgorde."""
    wortels = oorspronkelijke_vragen(session)
    per_beurt: dict[int, list[ChatTabel]] = {}
    nummer = 0
    for bericht in session.get("messages") or []:
        if is_vraag(bericht):
            nummer += 1
            continue
        tekst = bericht.get("content")
        if bericht.get("role") != "assistant" or not isinstance(tekst, str) or nummer not in wortels:
            continue
        if AFGEBROKEN in tekst or not beurtbewijs.is_eigen_antwoord(tekst, session):
            continue
        regels = tekst.split("\n")
        beurt = wortels[nummer]
        for tabel in md_tabellen(regels):
            markdown = "\n".join(regels[tabel.begin : tabel.einde + 1]).strip()
            lijst = per_beurt.setdefault(beurt, [])
            kenmerk = hashlib.sha256(markdown.encode("utf-8", errors="replace")).hexdigest()[:10]
            lijst.append(ChatTabel(f"t{beurt}-{len(lijst) + 1}-{kenmerk}", beurt, tabel.kop, tabel.rijen, markdown))
    return per_beurt


def _afgebroken_beurten(session: dict) -> set[int]:
    """De beurten (de oorspronkelijke vraag) waarvan het laatste antwoord afbrak vóór de controle (#1618).

    Stopknop, tijdsgrens of een weggevallen verbinding: de geschiedenis houdt dan de afbreekmarkering
    (`history.afgebroken_beurt`), live en na heropenen. Een gewoon antwoord daarna in dezelfde beurt (na een formulier)
    telt weer als gecontroleerd."""
    wortels = oorspronkelijke_vragen(session)
    laatste: dict[int, str] = {}
    nummer = 0
    for bericht in session.get("messages") or []:
        if is_vraag(bericht):
            nummer += 1
            continue
        tekst = bericht.get("content")
        if bericht.get("role") == "assistant" and isinstance(tekst, str) and tekst.strip() and nummer in wortels:
            laatste[wortels[nummer]] = tekst
    return {beurt for beurt, tekst in laatste.items() if AFGEBROKEN in tekst}


def _kop(kop: tuple[str, ...]) -> str:
    tekst = " · ".join(c for c in kop if c) or "Tabel"
    return tekst if len(tekst) <= MAX_KOP_TEKENS else tekst[: MAX_KOP_TEKENS - 1] + "…"


def _gekozen_soorten(items: list[dict], figuren: tuple[str, ...], soorten: object) -> dict[str, str]:
    """De gekozen grafiektypen per figuur-id, gecontroleerd tegen de opties van de checklist; leeg zonder keuze."""
    if soorten is None or soorten == {}:
        return {}
    if not isinstance(soorten, dict):
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    opties = {f["id"]: {o["soort"] for o in f["opties"]} for item in items for f in item["figuren"]}
    for figuur, soort in soorten.items():
        if figuur not in figuren or not isinstance(soort, str) or soort not in opties.get(figuur, set()):
            raise Gebruikersfout(VEROUDERDE_SELECTIE)
    return dict(soorten)


def _beurten_van_figuren(session: dict, ids: tuple[str, ...]) -> set[int]:
    nummers = _vraagnummers(session)
    return {b for stap in figuurstappen.stappen(session) if stap["id"] in ids for b in _beurten_van(stap, nummers)}


def _thuisbeurt(stap: dict, nummers: dict[str, int]) -> int | None:
    """De beurt van de eerste key van de stap die een beurt heeft: haar data_key, anders de key die ze maakte."""
    return next((nummers[k] for k in stap.get("keys") or [] if k in nummers), None)


def _beurten_van(stap: dict, nummers: dict[str, int]) -> set[int]:
    """De beurten van alle keys waar de figuur op rust, ook die van een script dat een andere key las."""
    return {nummers[k] for k in stap.get("keys") or [] if k in nummers}


def beperk(session: dict, beurten: frozenset[int]) -> dict:
    """Het gesprek zonder de uitgezette beurten, als sessie voor `agent.report.generate`.

    De overgebleven vragen krijgen opnieuw een nummer vanaf 1, zodat "Ontstaan bij vraag N" in de rapportprompt
    klopt. Een witte lijst: alleen de velden die het rapport leest.
    """
    nummers = _vraagnummers(session)
    zonder_tabel = _bewijs_zonder_tabel(session)
    alle = {*nummers.values(), *zonder_tabel}
    if not nummers or not set(beurten) <= alle:
        raise Gebruikersfout(VEROUDERDE_SELECTIE)
    uit = alle - beurten
    wortels = oorspronkelijke_vragen(session)
    # De vraagnummers van het gesprek dat overblijft: elke weggelaten vraag, formulierantwoorden inbegrepen, schuift op.
    weg = {n for n, wortel in wortels.items() if wortel in uit}
    gekozen = [key for key in session["data_keys"] if nummers[key] in beurten]
    # De keys waarop het rapport rust: de gekozen en waar zij van afstammen (hun herkomst, zie boven).
    toegestaan = {*gekozen, *(ouder for key in gekozen for ouder in _voorouders(session, key))}
    provenance = session.get("data_provenance") or {}
    return {
        "username": session.get("username"),
        "chat_settings": session.get("chat_settings"),
        "messages": _zonder_beurten(session.get("messages") or [], uit, wortels),
        "data_keys": gekozen,
        "data_vraag": {key: _opgeschoven(session["data_vraag"][key], weg) for key in gekozen},
        "data_provenance": {key: call for key, call in provenance.items() if key in toegestaan},
        "rekenbewijs": [
            *(
                b
                for b in rekenbewijs(session)
                if not is_bewijs_zonder_tabel(b) and _rust_op(b) <= toegestaan and _rust_op(b)
            ),
            # Zonder key hoort het bewijs bij zijn beurt; de nummers volgen de overgebleven vragen.
            *(
                {**b, "vraag": _opgeschoven(b["vraag"], weg)}
                for nummer, bewijs in zonder_tabel.items()
                if nummer in beurten
                for b in bewijs
            ),
        ],
        # De figuren die op de overgebleven beurten rusten; welke ervan in het rapport komen, kiest de gebruiker.
        "figuurstappen": [
            s for s in figuurstappen.stappen(session) if (b := _beurten_van(s, nummers)) and b <= beurten
        ],
        "turns": [],
    }


def _vraagnummers(session: dict) -> dict[str, int]:
    """Per key van het gesprek zijn beurt, of niets als één key er geen heeft (zie boven: dan geen checklist)."""
    keys = list(session.get("data_keys") or [])
    nummers = session.get("data_vraag") or {}
    aantal = len(gebruikersvragen(session))
    if not keys or any(type(nummers.get(key)) is not int or not 1 <= nummers[key] <= aantal for key in keys):
        return {}
    wortels = oorspronkelijke_vragen(session)
    return {key: wortels[nummers[key]] for key in keys}


def _voorouders(session: dict, key: str) -> list[str]:
    """De keys waarvan `key` is afgeleid, van zijn ouder tot de laadkey (de aanroep noemt zijn ouder in `data_key`)."""
    provenance = session.get("data_provenance") or {}
    ouders: list[str] = []
    while key in provenance and len(ouders) < len(provenance):
        ouder = (provenance[key].get("arguments") or {}).get("data_key")
        if not isinstance(ouder, str) or ouder in ouders:
            break
        ouders.append(ouder)
        key = ouder
    return ouders


def _bronnen(session: dict, keys: list[str], zonder_tabel: list[dict]) -> list[str]:
    datasets = [{"data_key": key, "herkomst": data_lineage(session, key)} for key in keys]
    regels = sources_from_recipe(build_recipe(datasets))
    zonder_key = bronnen_van([(b["tool"], b["resultaat"]) for b in zonder_tabel])
    return [*regels, *(regel for regel in zonder_key if regel not in regels)]


def _bewijs_zonder_tabel(session: dict) -> dict[int, list[dict]]:
    """Het rekenbewijs van bronnen zonder tabel per beurt, naar het nummer van hun vraag; een item zonder geldig nummer
    hoort bij geen beurt (#1077)."""
    wortels = oorspronkelijke_vragen(session)
    per_beurt: dict[int, list[dict]] = {}
    for bewijs in rekenbewijs(session):
        vraag = bewijs.get("vraag")
        if is_bewijs_zonder_tabel(bewijs) and type(vraag) is int and vraag in wortels:
            per_beurt.setdefault(wortels[vraag], []).append(bewijs)
    return per_beurt


def _rust_op(bewijs: dict) -> set[str]:
    """De keys waarop een rekenuitkomst rust: wat de stap las en de key die zij kreeg."""
    argument = (bewijs.get("argumenten") or {}).get("data_key")
    return {*stapkeys(bewijs["resultaat"]), *([argument] if isinstance(argument, str) else [])}


def _zonder_beurten(berichten: list[dict], uit: set[int], wortels: dict[int, int]) -> list[dict]:
    """De berichten zonder de uitgezette beurten: elke vraag met alles wat erna komt tot de volgende vraag. Een
    formulierantwoord hoort bij de vraag van het formulier (`wortels`): het formulier en zijn antwoord gaan samen weg."""
    over: list[dict] = []
    nummer = 0
    weg = False
    for bericht in berichten:
        if is_vraag(bericht):
            nummer += 1
            weg = wortels[nummer] in uit
        if not weg:
            over.append(bericht)
    return over


def _opgeschoven(vraag: int, weg: set[int]) -> int:
    """Het nummer van een vraag nadat de weggelaten vragen (`weg`) uit het gesprek zijn."""
    return vraag - sum(1 for u in weg if u < vraag)


def _kort(vraag: str) -> str:
    tekst = " ".join(vraag.split())
    return tekst if len(tekst) <= MAX_VRAAG_TEKENS else tekst[: MAX_VRAAG_TEKENS - 1] + "…"
