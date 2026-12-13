"""De verrijkingen van koppel_data bij SKDB naast DUO (#1060, #1231, #1273, #1274): de opvolgers uit RIO en de signalen.

Koppelt koppel_data een SKDB-tabel en een DUO-tabel (`tools/koppel.py`), dan zetten deze stappen na de join wat het
model eerder zelf telde: per SKDB-rij zonder DUO-rij de reden uit RIO (`Opvolgers`), en de kleine-n-vlag per SKDB-rij,
de rijen per graad en de rijen alleen in DUO (`SkdbSignalen`). Beide volgen het protocol `koppel.Verrijking`; koppel.py
zet ze in zijn register VERRIJKINGEN.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

import pandas as pd
from onderwijsbronnen import skdb as skdbbron
from onderwijsbronnen import sleutels as kern

from . import opvolger, store, studiekeuze
from .kolomlabel import is_labelkolom
from .koppel_kern import (
    ALLEEN_DUO,
    BEIDE,
    GEKOPPELD_PER_GRAAD,
    KOPPELSTATUS,
    PER_GRAAD,
    _bezet,
    _hernoeming,
    _is_koppeling,
    _Kant,
    _Uitkomst,
)

# SKDB naast DUO (#1231): per SKDB-rij de vlag van de kleine-n-regel van get_studiekeuze, en de SKDB-rijen zonder
# DUO-rij per graad. De code telt; het model neemt over.
ONZEKER = "onzeker"
GEEN_GRAAD = "onbekend"
_GRADEN = ("bachelor", "master", "associate degree")
# "Alle opleidingen" van een instelling (#1274): ook de rijen `beide` per graad (GEKOPPELD_PER_GRAAD), per graad met het
# aantal met een NSE-score en het aantal onzeker, en de rijen `alleen DUO` met een vaste reden (ALLEEN_DUO). De delen
# tellen op tot de telling. De veldnamen staan in koppel_kern: de tekst van koppel_data neemt die velden over.
REDEN_ALLEEN_DUO = "alleen in DUO: de Studiekeuzedatabase heeft geen opleiding met deze brin en croho"


def _een_brin(kant: _Kant) -> str | None:
    """De BRIN van een tabel die aantoonbaar uit één instelling bestaat: elke kolom die de sleutel brin draagt
    (`_kandidaten`; labelkolommen niet als er een bronkolom is) heeft in elke rij dezelfde BRIN. Geen brin-kolom, een
    lege tabel, een lege cel of twee BRINs: None."""
    opties = kant.kandidaten.get("brin", [])
    kolommen = [k for k in opties if not is_labelkolom(k)] or opties
    if not kolommen or kant.df.empty:
        return None
    normaliseer = kern.SLEUTELS["brin"].normaliseer
    waarden: set[str] = set()
    for kolom in kolommen:
        reeks = kant.df[kolom].map(normaliseer)
        if reeks.isna().any():
            return None
        waarden.update(reeks)
    return next(iter(waarden)) if len(waarden) == 1 else None


def _skdb_duo(
    links: _Kant, rechts: _Kant, sleutels: list[str], *, een_instelling: bool = False
) -> tuple[_Kant, _Kant] | None:
    """De SKDB- en de DUO-kant bij SKDB naast DUO op precies brin + croho, geen van beide zelf een koppeling; anders
    None. Met `een_instelling` ook op alleen croho, als beide kanten aantoonbaar dezelfde ene BRIN hebben (`_een_brin`,
    #1273): twee tabellen die al tot één instelling zijn begrensd, koppelen dan zoals op brin + croho. Over meer
    instellingen kan één CROHO rijen van verschillende instellingen samenbrengen: dan None, zoals vóór #1273."""
    vormen = ({"brin", "croho"}, {"croho"}) if een_instelling else ({"brin", "croho"},)
    if set(sleutels) not in vormen:
        return None
    bron = {k.key: m.bron.lower() for k in (links, rechts) if (m := store.meta(k.key)) and not _is_koppeling(k.key)}
    skdb = next((k for k in (links, rechts) if bron.get(k.key) == "skdb"), None)
    duo = next((k for k in (links, rechts) if bron.get(k.key) == "duo"), None)
    if not (skdb and duo):
        return None
    if "brin" not in sleutels and ((brin := _een_brin(skdb)) is None or _een_brin(duo) != brin):
        return None
    return skdb, duo


def _opvolgers(links: _Kant, rechts: _Kant, sleutels: list[str], uitkomst: _Uitkomst) -> tuple[_Uitkomst, dict]:
    """SKDB naast DUO op brin + croho: per SKDB-rij zonder DUO-rij de reden uit RIO (#1060, `tools/opvolger.py`).

    Een andere koppeling (andere bronnen, andere sleutels, of een kant die zelf een koppeling is) raakt RIO niet aan,
    ook alleen croho bij één instelling niet: RIO wordt per brin + CROHO van een rij gevraagd.
    """
    paar = _skdb_duo(links, rechts, sleutels)
    tabel = opvolger.DuoTabel.van(paar[1].df, paar[1].kolommen, store.meta(paar[1].key)) if paar else None
    if paar is None or tabel is None:
        return uitkomst, {}
    df, extra = opvolger.bij_koppeling(uitkomst.df, KOPPELSTATUS, paar[0].alleen, tabel)
    return replace(uitkomst, df=df), extra


def _met_onzeker(links: _Kant, rechts: _Kant, sleutels: list[str]) -> bool:
    """Krijgt de koppeling de kolom `onzeker`: SKDB naast DUO (op brin + croho, of op alleen croho bij één instelling),
    de SKDB-kant heeft een NSE-cijfer en geen van beide tabellen heeft zelf een kolom met die naam. Ook de celtelling
    vooraf rekent haar mee."""
    paar = _skdb_duo(links, rechts, sleutels, een_instelling=True)
    if paar is None or any(ONZEKER in k.df.columns for k in paar):
        return False
    return any(k in paar[0].df.columns for k in studiekeuze.NSE_CIJFERS)


def _graadsoort(waarde: object) -> str:
    """De graad van een SKDB-rij als sleutel van PER_GRAAD: bachelor, master, associate degree (ook 'ad'); een andere
    waarde in kleine letters, een lege onder GEEN_GRAAD. Nooit weggelaten."""
    tekst = str(waarde).strip().lower() if isinstance(waarde, str) else ""
    if not tekst:
        return GEEN_GRAAD
    return skdbbron.overzicht.GRADEN.get(tekst, tekst).lower()


def _per_graad(graad: pd.Series, met_score: pd.Series | None, onzeker: pd.Series) -> dict[str, dict[str, int]]:
    """Per graadsoort het aantal rijen en, als de SKDB-kant NSE-cijfers heeft, het aantal met een NSE-cijfer en het
    aantal onzeker (#1274): eerst bachelor, master, associate degree, dan de rest op naam. Dezelfde index overal."""
    tabel = pd.DataFrame({"graad": graad.map(_graadsoort), "onzeker": onzeker})
    velden = {"rijen": ("graad", "size")}
    if met_score is not None:
        tabel["met_score"] = met_score
        velden |= {"met_score": ("met_score", "sum"), "onzeker": ("onzeker", "sum")}
    tel = tabel.groupby("graad", sort=False).agg(**velden)
    volgorde = [*(g for g in _GRADEN if g in tel.index), *sorted(g for g in tel.index if g not in _GRADEN)]
    return {g: {k: int(tel.at[g, k]) for k in velden} for g in volgorde}


def _alleen_duo(df: pd.DataFrame, status: str, sleutels: list[str], maximum: int) -> dict:
    """De rijen `alleen DUO` (#1274): hun aantal, en per opleiding (de sleutels, hooguit `maximum`) de vaste
    reden. Een DUO-rij die vaker voorkomt (meer jaren) staat er één keer in; `rijen` telt ze allemaal."""
    rijen = df.loc[df[KOPPELSTATUS] == status, sleutels]
    uniek = rijen.drop_duplicates()
    getoond = uniek.head(maximum).astype(object)
    opleidingen = getoond.where(getoond.notna(), None).to_dict(orient="records")
    uit: dict = {"rijen": len(rijen), "opleidingen": [{**o, "reden": REDEN_ALLEEN_DUO} for o in opleidingen]}
    if len(uniek) > len(getoond):
        uit["niet_getoond"] = len(uniek) - len(getoond)
    return uit


def _onzekerheid(df: pd.DataFrame, van_skdb: pd.Series, nse: dict[str, str]) -> list[bool | None]:
    """Per rij de vlag van studiekeuze.is_onzeker voor een SKDB-rij, None voor een rij zonder SKDB-kant. `nse` zegt per
    NSE-kolom van de SKDB hoe ze in de koppeling heet."""
    rijen = df[list(nse.values())].set_axis(list(nse), axis=1).to_dict(orient="records")
    return [bool(studiekeuze.is_onzeker(r)) if s else None for r, s in zip(rijen, van_skdb, strict=True)]


@dataclass(frozen=True)
class _Signalen:
    """Per rij van de koppeling: de kleine-n-vlag (`_onzekerheid`), of er een NSE-cijfer (oordeel of thema) is, en of
    de rij onzeker is. `met_score` is None als de SKDB-kant geen NSE-cijfer heeft. Telt ook als de SKDB-tabel een eigen
    kolom onzeker heeft."""

    vlag: list[bool | None]
    met_score: pd.Series | None
    onzeker: pd.Series

    @classmethod
    def van(cls, df: pd.DataFrame, skdb: _Kant, naam: dict[str, str]) -> "_Signalen":
        """`naam` zegt per kolom van de SKDB hoe ze in de koppeling heet."""
        van_skdb = df[KOPPELSTATUS].isin((BEIDE, skdb.alleen))
        nse = {k: naam[k] for k in ("nse_respondenten", *studiekeuze.NSE_CIJFERS) if k in naam}
        vlag = _onzekerheid(df, van_skdb, nse)
        cijfers = [nse[k] for k in studiekeuze.NSE_CIJFERS if k in nse]
        met_score = df[cijfers].notna().any(axis=1) if cijfers else None
        return cls(vlag, met_score, pd.Series([v is True for v in vlag], index=df.index))

    def per_graad(self, df: pd.DataFrame, graad: str, masker: pd.Series) -> dict[str, dict[str, int]]:
        """`_per_graad` van de rijen in `masker`."""
        return _per_graad(df.loc[masker, graad], _deel(self.met_score, masker), self.onzeker[masker])


def _met_vlag(df: pd.DataFrame, vlag: list[bool | None], statussen: tuple[str, ...]) -> tuple[pd.DataFrame, dict]:
    """De koppeling met de kolom `onzeker` na `koppelstatus` (en een `koppelreden`), en de toelichting per status die
    voorkomt."""
    na = [k for k in (KOPPELSTATUS, opvolger.KOPPELREDEN) if k in df.columns][-1]
    df = df.copy()
    df.insert(list(df.columns).index(na) + 1, ONZEKER, vlag)
    zin = (
        f"Een rij met {ONZEKER}: true heeft minder dan {studiekeuze.MIN_RESPONDENTEN} NSE-respondenten of geen "
        "bekend aantal: noem het NSE-oordeel en de thema's van die rij onzeker. De code zette de vlag; neem haar "
        "over en tel de respondenten niet zelf."
    )
    return df, {s: zin for s in statussen if (df[KOPPELSTATUS] == s).any()}


def _per_graad_delen(df: pd.DataFrame, skdb: _Kant, graad: str, signalen: _Signalen) -> tuple[dict, dict]:
    """De rijen `alleen SKDB` (PER_GRAAD) en `beide` (GEKOPPELD_PER_GRAAD) per graad, elk met de toelichting van hun
    status; een status zonder rijen geeft niets."""
    extra: dict = {}
    toelichting: dict[str, str] = {}
    met_nse = signalen.met_score is not None
    if (alleen := df[KOPPELSTATUS] == skdb.alleen).any():
        extra[PER_GRAAD] = signalen.per_graad(df, graad, alleen)
        velden = ", met per graad rijen, met_score (een NSE-cijfer) en onzeker" if met_nse else ""
        toelichting[skdb.alleen] = (
            f"{PER_GRAAD} telt deze rijen per graad (bachelor, master, associate degree; zonder graad: {GEEN_GRAAD})"
            f"{velden}, in code: noem die aantallen zoals ze er staan en tel de rijen niet zelf."
        )
    if (beide := df[KOPPELSTATUS] == BEIDE).any():
        extra[GEKOPPELD_PER_GRAAD] = signalen.per_graad(df, graad, beide)
        toelichting[BEIDE] = _alle(met_nse)
    return extra, toelichting


def _alleen_duo_deel(df: pd.DataFrame, duo: _Kant, sleutels: list[str], maximum: int) -> tuple[dict, dict]:
    """De rijen `alleen DUO` (ALLEEN_DUO) met hun toelichting; zonder zulke rijen niets."""
    if not (df[KOPPELSTATUS] == duo.alleen).any():
        return {}, {}
    zin = f"{ALLEEN_DUO} noemt deze rijen met hun reden en hun aantal, in code: neem ze over en tel niet zelf."
    return {ALLEEN_DUO: _alleen_duo(df, duo.alleen, sleutels, maximum)}, {duo.alleen: zin}


def _samen(delen: list[tuple[dict, dict]]) -> dict:
    """De velden van de delen naast elkaar en hun toelichting per status aan elkaar geregen, in de volgorde van de
    delen; een lege toelichting komt er niet in."""
    extra: dict = {}
    toelichting: dict[str, str] = {}
    for velden, zinnen in delen:
        extra |= velden
        for status, zin in zinnen.items():
            toelichting[status] = f"{toelichting.get(status, '')} {zin}".strip()
    return {**extra, "toelichting": toelichting} if toelichting else extra


def _skdb_signalen(
    links: _Kant, rechts: _Kant, sleutels: list[str], uitkomst: _Uitkomst, max_alleen_duo: int
) -> tuple[_Uitkomst, dict]:
    """SKDB naast DUO op brin + croho (#1231), of op alleen croho als beide kanten uit dezelfde ene BRIN bestaan
    (#1273): de kleine-n-vlag per SKDB-rij en de SKDB-rijen zonder DUO-rij per graad, in code. Bij HU telde het model
    zelf: een opleiding met 28 respondenten heette niet onzeker, en 31 opleidingen zonder DUO-rij heetten "bijna allemaal
    masters".

    De kolom `onzeker` (na `koppelstatus` en een `koppelreden`) volgt dezelfde regel als get_studiekeuze
    (`studiekeuze.is_onzeker`, MIN_RESPONDENTEN): true of false bij een SKDB-rij, leeg bij een rij alleen uit DUO. Alleen
    als de SKDB-kant een NSE-cijfer heeft en geen tabel een eigen kolom `onzeker` (_met_onzeker).
    `niet_gekoppeld_per_graad` telt de rijen `alleen SKDB` per `graad`, `gekoppeld_per_graad` de rijen `beide` (#1274),
    elk per graad met `rijen`, `met_score` (een NSE-cijfer) en `onzeker` (dezelfde regel, ook als de tabel een eigen
    kolom onzeker heeft); `alleen_duo` noemt de rijen `alleen DUO` met een vaste reden. De delen tellen op tot hun
    `telling`. Ook bij alleen croho voor één BRIN (#1273) dezelfde vorm. Andere koppelingen blijven zoals ze waren.
    """
    paar = _skdb_duo(links, rechts, sleutels, een_instelling=True)
    if paar is None:
        return uitkomst, {}
    skdb, duo = paar
    hernoemd = _hernoeming(skdb, _bezet(sleutels, duo))
    naam = {k: hernoemd.get(k, k) for k in skdb.df.columns}
    df = uitkomst.df
    signalen = _Signalen.van(df, skdb, naam)
    delen: list[tuple[dict, dict]] = []
    if _met_onzeker(links, rechts, sleutels):
        df, toelichting = _met_vlag(df, signalen.vlag, (BEIDE, skdb.alleen))
        delen.append(({}, toelichting))
    if "graad" in naam:
        delen.append(_per_graad_delen(df, skdb, naam["graad"], signalen))
    delen.append(_alleen_duo_deel(df, duo, sleutels, max_alleen_duo))
    return replace(uitkomst, df=df), _samen(delen)


def _deel(reeks: pd.Series | None, masker: pd.Series) -> pd.Series | None:
    return None if reeks is None else reeks[masker]


def _alle(met_nse: bool) -> str:
    """De regel voor een vraag naar "alle opleidingen" van een instelling (#1274; besluit van de eigenaar: een tabel
    per graad, geen ongevraagde vernauwing). Kort: de tekst stuurt het model. Zonder NSE-cijfers geen zin over score
    of onzeker."""
    if not met_nse:
        return (
            "Vraagt de gebruiker naar alle opleidingen, toon dan één tabel per graad uit "
            f"{GEKOPPELD_PER_GRAAD}; daarna de rijen zonder match uit {PER_GRAAD} en {ALLEEN_DUO}, elk met hun reden. "
            "Vernauw de graad niet zonder dat de gebruiker erom vroeg (doe je een aanname, noem die dan vóór het "
            "getal). De aantallen per graad staan in die velden: neem ze over, tel niet zelf."
        )
    return (
        "Vraagt de gebruiker naar alle opleidingen, toon dan één tabel per graad: de rijen beide per graad uit "
        f"{GEKOPPELD_PER_GRAAD} (bachelor, associate degree, master) en een graad zonder DUO-rij maar met NSE-score "
        f"(met_score in {PER_GRAAD}, zoals master); daarna de rijen zonder match uit {PER_GRAAD} en {ALLEEN_DUO}, "
        "elk met hun reden. Een rij met onzeker: true staat erin met dat label: laat ze niet weg; vernauw de graad "
        "niet zonder dat de gebruiker erom vroeg (doe je een aanname, noem die dan vóór het getal). De aantallen per "
        "graad (rijen, met_score, onzeker) staan in die velden: neem ze over, tel niet zelf."
    )


class Opvolgers:
    """De reden uit RIO per SKDB-rij zonder DUO-rij (`_opvolgers`), alleen op precies brin + croho.

    De kolom `koppelreden` telt niet mee in de celtelling vooraf: zo was het, en dat blijft zo in deze stap
    (tests/test_koppel_gouden.py legt het vast)."""

    def van_toepassing(self, links: _Kant, rechts: _Kant, sleutels: list[str]) -> bool:
        return _skdb_duo(links, rechts, sleutels) is not None

    def extra_kolommen(self, links: _Kant, rechts: _Kant, sleutels: list[str]) -> int:
        return 0

    def pas_toe(self, links: _Kant, rechts: _Kant, sleutels: list[str], uit: _Uitkomst) -> tuple[_Uitkomst, dict]:
        return _opvolgers(links, rechts, sleutels, uit)


@dataclass(frozen=True)
class SkdbSignalen:
    """De kleine-n-vlag, de tellingen per graad en alleen DUO bij SKDB naast DUO (`_skdb_signalen`).

    `max_alleen_duo` geeft bij elke koppeling hoeveel opleidingen `alleen DUO` het resultaat hooguit noemt: koppel.py
    geeft zijn MAX_ALLEEN_DUO mee, op het importpad waar het altijd stond. Een DUO-tabel van alle instellingen naast de
    SKDB van één instelling geeft er duizenden."""

    max_alleen_duo: Callable[[], int]

    def van_toepassing(self, links: _Kant, rechts: _Kant, sleutels: list[str]) -> bool:
        return _skdb_duo(links, rechts, sleutels, een_instelling=True) is not None

    def extra_kolommen(self, links: _Kant, rechts: _Kant, sleutels: list[str]) -> int:
        return int(_met_onzeker(links, rechts, sleutels))

    def pas_toe(self, links: _Kant, rechts: _Kant, sleutels: list[str], uit: _Uitkomst) -> tuple[_Uitkomst, dict]:
        return _skdb_signalen(links, rechts, sleutels, uit, self.max_alleen_duo())
