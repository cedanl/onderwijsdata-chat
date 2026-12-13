"""De regiocontext van een instelling en het peergemiddelde van het dashboard Mijn instelling: de smalste regio
met genoeg instellingen van hetzelfde type (#1007), het regiototaal (#1339) en de provincie met haar herkomst (#904)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

from . import aggregatie, duo_bronnen, lading, sectoren

# ─── Regio context ────────────────────────────────────────────────────────────
# De vergelijkingsgroep van Mijn instelling is type-zuiver (#926): een hogeschool naast hogescholen, een universiteit
# naast universiteiten, een mbo-instelling naast mbo-instellingen. De regio verbreedt van arbeidsmarktregio via
# provincie naar landelijk, tot er ten minste _MIN_PEERS andere instellingen van hetzelfde type in zitten; de trede die
# afviel, staat met reden in het label. Instelling en peers krijgen hun regio van dezelfde regel: het DUO-adres.
# Een peer telt alleen vanaf _MIN_PEER_OMVANG van de eigen omvang, in elke trede (#1008). Het regiototaal telt wel elke
# instelling van het type in de trede, ook onder die drempel (`regio_codes`, #1339): "landelijk" is dan het totaal van
# het Landelijk dashboard.

# Een gemiddelde over één andere instelling is die instelling, over twee nog erg smal: daarom ten minste drie (#948).
MIN_PEERS = 3
# Een peer telt vanaf dit deel van de eigen omvang (ingeschrevenen in het laatste jaar), grens inbegrepen (#1008). Zonder
# deze drempel vergeleek de Universiteit Utrecht (37.090) met drie theologische universiteiten van 118 tot 445
# studenten. Alleen een ondergrens: een veel grotere peer telt wel.
MIN_PEER_OMVANG = 0.10
# Waarom een kerncijfer geen gemiddelde toont: in het laatste jaar hebben te weinig peers een waarde (#1007).
TE_WEINIG_PEERS = "te weinig vergelijkbare instellingen met cijfers"
_TREDEN = ("arbeidsmarktregio", "provincie")  # van smal naar breed; daarna landelijk
# Het type van een instelling als zelfstandig naamwoord: enkelvoud, meervoud.
SOORTNAAM = {
    "hbo": ("hogeschool", "hogescholen"),
    "wo": ("universiteit", "universiteiten"),
    "mbo": ("mbo-instelling", "mbo-instellingen"),
}


@dataclass(frozen=True)
class RegioContext:
    """De vergelijkingsgroep van een instelling: de andere instellingen van hetzelfde type in de smalste regio waarin
    er genoeg zijn (#926)."""

    regio_naam: str  # "Midden-Utrecht", "Noord-Brabant"; "Nederland" bij landelijk
    regio_type: str  # "arbeidsmarktregio" | "provincie" | "nationaal"
    provincie: str | None  # Altijd de provincie (voor de CBS-vacatures en display)
    self_code: str  # BRIN-code van de target-instelling
    peer_codes: frozenset  # BRIN-codes van de peers: hetzelfde type, dezelfde regio, excl. zichzelf
    soort: str  # "hbo" | "wo" | "mbo": het type van de instelling en van elke peer
    terugval: str | None  # waarom de vergelijking niet in een smallere regio staat; None als dat niet speelde
    # Elke andere instelling van het type in de trede, ook onder de omvangsdrempel: de codes achter het regiototaal
    # (#1339). None bij een groep zonder trede (de eigen groep van de chat): dan telt het totaal over de peers.
    regio_codes: frozenset | None = None


@dataclass(frozen=True)
class _Afgevallen:
    """Een trede zonder genoeg peers: hoeveel er van vergelijkbare omvang waren, en hoeveel te klein (#1008)."""

    regio_type: str
    regio_naam: str
    n: int  # andere instellingen van het type in de regio die meetellen
    te_klein: int  # andere instellingen van het type in de regio onder de omvangsdrempel (of zonder omvang)


def _terugvalreden(soort: str, afgevallen: list[_Afgevallen], zonder_adres: bool) -> str | None:
    """Waarom de vergelijking niet in een smallere regio staat: de breedste trede die afviel, met haar aantal. Vielen
    daar instellingen af op omvang, dan zegt de reden dat, met het aantal van vergelijkbare omvang (#1008)."""
    if zonder_adres:
        return "regio onbekend: DUO heeft geen adres van de instelling"
    if not afgevallen:
        return None
    trede = afgevallen[-1]
    meer = SOORTNAAM[soort][1]
    if not trede.te_klein:
        return f"te weinig {meer} in {trede.regio_type} {trede.regio_naam} ({trede.n} andere)"
    return (
        f"te weinig {meer} van vergelijkbare omvang in {trede.regio_type} {trede.regio_naam} "
        f"({trede.n} van {trede.n + trede.te_klein} andere; minder dan {MIN_PEER_OMVANG:.0%} van de eigen omvang)"
    )


def _ho_omvang(df_inges: pd.DataFrame) -> dict[str, int]:
    """{INSTELLINGSCODE_ACTUEEL: ingeschrevenen} in het laatste STUDIEJAAR, hbo en wo samen."""
    laatste = df_inges[df_inges["STUDIEJAAR"] == df_inges["STUDIEJAAR"].max()]
    som = aggregatie.som(laatste, "INSTELLINGSCODE_ACTUEEL", "AANTAL_INGESCHREVENEN").dropna()
    return {str(code): int(n) for code, n in som.items()}


def _mbo_omvang(df_mbo: pd.DataFrame) -> dict[str, int]:
    """{instellingscode: ingeschrevenen} in het laatste JAAR: de leerwegen opgeteld per naam, over al haar codes (#923),
    en die som bij elke code van de naam."""
    laatste = df_mbo[df_mbo["JAAR"] == df_mbo["JAAR"].max()]
    per_naam = aggregatie.som(laatste, "INSTELLINGSNAAM", sectoren.MBO_LEERWEG_COLS).dropna()
    return {
        code: int(per_naam[naam]) for code, naam in sectoren.mbo_code_naam(df_mbo).items() if naam in per_naam.index
    }


def omvang_per_code(onderwijs_type: str) -> dict[str, int]:
    """De omvang van elke instelling van `onderwijs_type` ("ho" of "mbo"): haar ingeschrevenen in het laatste jaar.
    Een lege cel telt niet mee (een ondergrens); een instelling met alleen lege cellen heeft geen omvang. Laadt de bron
    niet, dan {}: de vergelijkingsgroep komt dan zonder omvangsdrempel, het dashboard breekt er niet op (#1008)."""
    try:
        if onderwijs_type == "ho":
            return _ho_omvang(duo_bronnen.load_ho_ingeschrevenen())
        return _mbo_omvang(duo_bronnen.load_mbo_studenten())
    except Exception as e:
        lading.niet_beschikbaar(e, "regio-context: omvang van de instellingen niet beschikbaar")
        return {}


def _groot_genoeg(codes: frozenset, omvang: dict[str, int], eigen: int | None) -> frozenset:
    """De codes met een omvang van ten minste _MIN_PEER_OMVANG van `eigen`. Zonder eigen omvang (onbekend of 0) geen
    drempel; met eigen omvang telt een code zonder omvang niet."""
    if not eigen:
        return codes
    return frozenset(c for c in codes if omvang.get(c, 0) / eigen >= MIN_PEER_OMVANG)


def build_regio_context(instelling_naam: str, onderwijs_type: str) -> RegioContext | None:
    """De vergelijkingsgroep van een instelling (#926); None als het register haar niet kent als `onderwijs_type`
    ("ho": hbo of wo; "mbo").

    Per trede (arbeidsmarktregio, provincie) de instellingen van hetzelfde type met hun DUO-adres in die regio en met ten
    minste _MIN_PEER_OMVANG van de eigen omvang (#1008); de eerste trede met ten minste _MIN_PEERS wint. Anders
    landelijk: alle andere instellingen van hetzelfde type, met dezelfde omvangsdrempel.
    """
    adres = lading.get_adres_lookup()
    registry = lading.get_all_instellingen()

    target = next((i for i in registry if i["naam"].lower() == instelling_naam.lower()), None)
    if not target or target.get("type") not in sectoren.ONDERWIJSTYPEN[onderwijs_type]:
        return None
    self_code = target.get("instellingscode")
    if not self_code:
        return None

    soort = target["type"]
    zelfde_soort = frozenset(
        i["instellingscode"]
        for i in registry
        if i.get("type") == soort and i.get("instellingscode") and i["instellingscode"] != self_code
    )
    self_info = adres.get(self_code, {})
    provincie = self_info.get("provincie")
    omvang = omvang_per_code(onderwijs_type)

    def vergelijkbaar(codes: frozenset) -> frozenset:
        return _groot_genoeg(codes, omvang, omvang.get(self_code))

    def context(
        regio_naam: str, regio_type: str, alle: frozenset, peers: frozenset, terugval: str | None
    ) -> RegioContext:
        return RegioContext(regio_naam, regio_type, provincie, self_code, peers, soort, terugval, alle)

    afgevallen: list[_Afgevallen] = []
    for regio_type in _TREDEN:
        regio_naam = self_info.get(regio_type)
        if not regio_naam:
            continue
        in_regio = frozenset(c for c in zelfde_soort if adres.get(c, {}).get(regio_type) == regio_naam)
        peers = vergelijkbaar(in_regio)
        if len(peers) >= MIN_PEERS:
            return context(
                regio_naam, regio_type, in_regio, peers, _terugvalreden(soort, afgevallen, zonder_adres=False)
            )
        afgevallen.append(_Afgevallen(regio_type, regio_naam, len(peers), len(in_regio) - len(peers)))
    landelijk = vergelijkbaar(zelfde_soort)
    return context("Nederland", "nationaal", zelfde_soort, landelijk, _terugvalreden(soort, afgevallen, not self_info))


# ─── Benchmark helpers ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _PeerReeks:
    """Eén reeks over de peers van een regio, alleen over de peers met gegevens (#903, #925).

    Een peer met in elk jaar 0 of een lege cel (BBO de Schalm: elk jaar 0 en een onderdrukte cel) heeft geen gegevens.
    Hij telt niet mee in het gemiddelde, het aantal peers, het totaal en de lege cellen; hij staat in `geen_gegevens`,
    zodat de lijst en het aantal niet stil uiteenlopen. Een peer met één echt nuljaar en verder waarden telt wel mee.
    Het regiototaal komt niet uit deze reeks: dat telt elke instelling van de trede (_anderen_in_totaal, #1339).
    """

    gemiddelde: dict[int, float]  # {jaar: gemiddelde over de peers met een waarde in dat jaar}
    n_per_jaar: dict[int, int]  # {jaar: aantal peers achter dat gemiddelde}; niet elke peer heeft elk jaar een waarde
    per_peer: dict[str, dict[int, int]]  # {naam: {jaar: waarde}}; een jaar met alleen lege cellen ontbreekt
    leeg: dict[int, int]  # {jaar: lege cellen}: het gemiddelde en het totaal van zo'n jaar zijn een ondergrens
    totaal: dict[int, int]  # {jaar: som over de peers}
    geen_gegevens: list[str]  # de peers zonder één waarde boven 0, op naam


def _peer_reeks(
    df: pd.DataFrame,
    code_col: str,
    inst_col: str,
    peer_codes: frozenset,
    jaar_col: str,
    kolommen: aggregatie.Kolommen,
) -> _PeerReeks:
    """De reeks van de peers in `peer_codes` (waarden van code_col), met hun naam uit inst_col."""
    subset = df[df[code_col].isin(peer_codes)]
    namen = subset.groupby(code_col)[inst_col].first()
    per_inst = aggregatie.som(subset, [code_col, jaar_col], kolommen).dropna()
    met_gegevens = per_inst[per_inst > 0].index.unique(level=code_col)
    subset = subset[subset[code_col].isin(met_gegevens)]
    per_inst = per_inst[per_inst.index.get_level_values(code_col).isin(met_gegevens)]
    per_jaar = per_inst.groupby(level=jaar_col)
    return _PeerReeks(
        gemiddelde={int(k): round(float(v), 1) for k, v in per_jaar.mean().items()},
        n_per_jaar=aggregatie.ints(per_jaar.count()),
        per_peer={str(namen[c]): aggregatie.ints(r.droplevel(code_col)) for c, r in per_inst.groupby(level=code_col)},
        leeg=aggregatie.alleen_leeg(aggregatie.lege_cellen(subset, jaar_col, kolommen)),
        totaal=aggregatie.ints(aggregatie.som(subset, jaar_col, kolommen)),
        geen_gegevens=sorted(str(namen[c]) for c in namen.index.difference(met_gegevens)),
    )


def _met_aantal_peers(bm: dict, sleutel: str, n_per_jaar: dict[int, int]) -> None:
    """Zet het aantal peers achter het gemiddelde per jaar onder bm["n_per_jaar"][sleutel]; `n_instellingen` is dat
    aantal in het laatste jaar met ingeschrevenen, niet het aantal instellingen in het register van de regio (#903)."""
    bm.setdefault("n_per_jaar", {})[sleutel] = n_per_jaar
    if sleutel == "ingeschrevenen":
        bm["n_instellingen"] = n_per_jaar[max(n_per_jaar)] if n_per_jaar else 0


def _met_peerdrempel(bm: dict, sleutel: str, n_per_jaar: dict[int, int]) -> None:
    """Hebben in het laatste jaar minder dan _MIN_PEERS peers een waarde, dan staat de reden onder
    bm["te_weinig_peers"][sleutel]: het kerncijfer toont dan geen gemiddelde (#1007). De groep kan groot genoeg zijn
    terwijl maar één peer cijfers heeft; dan is het "gemiddelde" die ene instelling. De reeks zelf blijft staan."""
    if n_per_jaar and n_per_jaar[max(n_per_jaar)] < MIN_PEERS:
        bm.setdefault("te_weinig_peers", {})[sleutel] = TE_WEINIG_PEERS


def _met_geen_gegevens(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    if reeks.geen_gegevens:
        bm.setdefault("geen_gegevens", {})[sleutel] = reeks.geen_gegevens


def _met_gemiddelde(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    """Het regiogemiddelde van een reeks in de benchmark: per jaar, met het aantal peers en de lege cellen erachter."""
    bm[sleutel] = reeks.gemiddelde
    _met_aantal_peers(bm, sleutel, reeks.n_per_jaar)
    _met_peerdrempel(bm, sleutel, reeks.n_per_jaar)
    aggregatie.met_onderdrukt(bm, sleutel, reeks.leeg)
    _met_geen_gegevens(bm, sleutel, reeks)


def _met_peers(bm: dict, sleutel: str, reeks: _PeerReeks) -> None:
    """De peers van een reeks in de benchmark: wie meetelt onder `peers`, wie geen gegevens heeft onder `geen_gegevens`."""
    bm.setdefault("peers", {})[sleutel] = reeks.per_peer
    _met_geen_gegevens(bm, sleutel, reeks)


def mbo_peernamen(ctx: RegioContext, code_naam: dict[str, str], eigen: str) -> frozenset[str]:
    """De peers op naam (_mbo_namen)."""
    return sectoren.mbo_namen(ctx.peer_codes, code_naam, eigen)


def benchmark_kop(ctx: RegioContext, n: int) -> dict:
    """Wie de vergelijkingsgroep is, voor de kop van het dashboard (#926).

    `label` noemt regio, aantal en type van de peers en een eventuele terugval: "Provincie Noord-Brabant, 5 andere
    hogescholen". `populatie` is de groep in een zin, voor ondertitels en legenda: "hogescholen in provincie
    Noord-Brabant". `n` is het aantal peers achter het gemiddelde in het laatste jaar (`n_instellingen`, #903).
    """
    enkel, meer = SOORTNAAM[ctx.soort]
    landelijk = ctx.regio_type == "nationaal"
    plaats = "Landelijk" if landelijk else f"{ctx.regio_type.capitalize()} {ctx.regio_naam}"
    label = f"{plaats}, {n} andere {enkel if n == 1 else meer}"
    return {
        "label": f"{label} — {ctx.terugval}" if ctx.terugval else label,
        "populatie": f"{meer} in heel Nederland" if landelijk else f"{meer} in {ctx.regio_type} {ctx.regio_naam}",
        "soort": ctx.soort,
        "regio_type": ctx.regio_type,
        "regio_naam": ctx.regio_naam,
        "terugval": ctx.terugval,
    }


def _mode_str(series: pd.Series) -> str | None:
    vals = series.dropna()
    if vals.empty:
        return None
    return str(vals.mode().iloc[0])


def provincie_en_herkomst(
    ctx: RegioContext | None, self_code: str, in_bestand: pd.Series
) -> tuple[str | None, str | None]:
    """De provincie van de instelling en waar ze vandaan komt (#904): (provincie, herkomst).

    - "adres": het adres van de hoofdvestiging in het DUO-adressenbestand (adressen_ho, adressen_mbo), via de
      regiocontext of de instellingscode. Vestigingen elders tellen niet mee (#744).
    - "inschrijvingen": zonder adres de provincie die in het DUO-bestand het vaakst bij de instelling staat; die kan per
      lading anders uitvallen, dus het dashboard zegt het erbij.
    - None: geen van beide; het dashboard toont dan geen provincie.
    """
    adres = ctx.provincie if ctx else lading.get_adres_lookup().get(self_code, {}).get("provincie")
    if adres:
        return adres, "adres"
    if uit_bestand := _mode_str(in_bestand):
        return uit_bestand, "inschrijvingen"
    return None, None


def _regiototaal(eigen: dict[int, int], anderen: dict[int, int]) -> dict[int, int]:
    """{jaar: ingeschrevenen van de eigen instelling plus die van de andere instellingen in de trede}: het totaal van de
    regio, met de eigen instelling erin (#951). Het is de noemer van het marktaandeel e / (e + t); alleen jaren met
    beide. Tot #951 stond hier het totaal van de peers alleen, onder "Regio totaal"."""
    return {jaar: eigen[jaar] + anderen[jaar] for jaar in sorted(eigen) if jaar in anderen}


def _totaalcodes(ctx: RegioContext) -> frozenset:
    """De andere instellingen in het regiototaal: elke instelling van het type in de trede, ook onder de omvangsdrempel
    en zonder gegevens (#1339); de drempel geldt alleen voor de vergelijking. Zonder trede (de eigen groep van de chat)
    de peers; zo ook een context zonder het veld (een SimpleNamespace in de tests van de peerreeks)."""
    regio_codes = getattr(ctx, "regio_codes", None)
    return ctx.peer_codes if regio_codes is None else regio_codes


def _anderen_in_totaal(
    df: pd.DataFrame, code_col: str, codes: Iterable, jaar_col: str, kolommen: aggregatie.Kolommen
) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    """({jaar: som}, {jaar: instellingen met een waarde}, {jaar: lege cellen}) over de instellingen in `codes` (waarden
    van code_col). Anders dan _peer_reeks valt een instelling zonder gegevens er niet uit: een 0 is een waarde, en
    haar lege cellen maken het totaal een ondergrens, zoals in de ranking van het Landelijk dashboard."""
    subset = df[df[code_col].isin(frozenset(codes))]
    if subset.empty:
        return {}, {}, {}
    per_inst = aggregatie.som(subset, [code_col, jaar_col], kolommen).dropna()
    totaal, leeg = aggregatie.reeks(subset, jaar_col, kolommen)
    return totaal, aggregatie.ints(per_inst.groupby(level=jaar_col).count()), leeg


def _met_regiototaal(
    bm: dict,
    eigen: dict[int, int],
    eigen_leeg: dict[int, int],
    anderen: tuple[dict[int, int], dict[int, int], dict[int, int]],
) -> None:
    """Het regiototaal in de benchmark (#951, #1339): `totaal_regio` (eigen plus elke andere instelling van de trede),
    `n_totaal_regio` (hoeveel andere er in dat jaar een waarde hebben) en onder `onderdrukt.totaal_regio` de lege
    cellen van elke instelling in het totaal, de eigen inbegrepen. Alle drie over dezelfde jaren."""
    som, n, leeg = anderen
    bm["totaal_regio"] = _regiototaal(eigen, som)
    bm["n_totaal_regio"] = {jaar: n.get(jaar, 0) for jaar in bm["totaal_regio"]}
    lege = {jaar: eigen_leeg.get(jaar, 0) + leeg.get(jaar, 0) for jaar in bm["totaal_regio"]}
    aggregatie.met_onderdrukt(bm, "totaal_regio", {jaar: v for jaar, v in lege.items() if v})


def ho_regio_benchmark(
    ctx, df_inges, df_ej, df_dipl, code_col, inst_col, eigen_ingeschrevenen, eigen_leeg: dict | None = None
) -> dict:
    """De regiovergelijking van een ho-instelling: het gemiddelde en de peers na de omvangsdrempel, het regiototaal
    over elke instelling van het type in de trede (#1339). `eigen_leeg`: de lege cellen van de eigen ingeschrevenen."""
    reeksen = {
        "ingeschrevenen": (df_inges, "STUDIEJAAR", "AANTAL_INGESCHREVENEN"),
        "eerstejaars": (df_ej, "STUDIEJAAR", "AANTAL_EERSTEJAARS_INGESCHREVENEN"),
        "gediplomeerden": (df_dipl, "DIPLOMAJAAR", "AANTAL_GEDIPLOMEERDEN"),
    }
    bm: dict = {"peers": {}}
    for sleutel, (df, jaar_col, kolom) in reeksen.items():
        reeks = _peer_reeks(df, code_col, inst_col, ctx.peer_codes, jaar_col, kolom)
        _met_gemiddelde(bm, sleutel, reeks)
        if sleutel != "eerstejaars":
            _met_peers(bm, sleutel, reeks)
    anderen = _anderen_in_totaal(df_inges, code_col, _totaalcodes(ctx), "STUDIEJAAR", "AANTAL_INGESCHREVENEN")
    _met_regiototaal(bm, eigen_ingeschrevenen, eigen_leeg or {}, anderen)
    return benchmark_kop(ctx, bm["n_instellingen"]) | bm


def mbo_regio_benchmark(
    ctx, df_mbo, instroom, df_dipl_mbo, code_naam, eigen, eigen_ingeschrevenen, eigen_leeg: dict | None = None
) -> dict:
    """De regiovergelijking van een mbo-instelling: elke peer op naam, over al zijn codes (#923). De gediplomeerden
    krijgen een gemiddelde zoals bij het ho: tot #951 beloofde "Gediplomeerden per jaar" een vergelijking die er bij
    het mbo niet was. Het regiototaal telt elke mbo-instelling van de trede, ook over al haar codes (#1339)."""
    peers = mbo_peernamen(ctx, code_naam, eigen)

    def reeks(df: pd.DataFrame, kolommen: aggregatie.Kolommen) -> _PeerReeks:
        return _peer_reeks(df, sectoren.INSTELLING, sectoren.INSTELLING, peers, "JAAR", kolommen)

    bm: dict = {"peers": {}}
    per_instelling = sectoren.mbo_per_instelling(df_mbo, code_naam)
    ingeschrevenen = reeks(per_instelling, sectoren.MBO_LEERWEG_COLS)
    eerstejaars = reeks(instroom, "AANTAL")
    for sleutel, r in (("ingeschrevenen", ingeschrevenen), ("eerstejaars", eerstejaars)):
        _met_gemiddelde(bm, sleutel, r)
        _met_peers(bm, sleutel, r)
    anderen = sectoren.mbo_namen(_totaalcodes(ctx), code_naam, eigen)
    totaal = _anderen_in_totaal(per_instelling, sectoren.INSTELLING, anderen, "JAAR", sectoren.MBO_LEERWEG_COLS)
    _met_regiototaal(bm, eigen_ingeschrevenen, eigen_leeg or {}, totaal)
    if df_dipl_mbo is not None:
        gediplomeerden = reeks(sectoren.mbo_per_instelling(sectoren.mbo_dipl_lang(df_dipl_mbo), code_naam), "AANTAL")
        _met_gemiddelde(bm, "gediplomeerden", gediplomeerden)
        _met_peers(bm, "gediplomeerden", gediplomeerden)
    return benchmark_kop(ctx, bm["n_instellingen"]) | bm
