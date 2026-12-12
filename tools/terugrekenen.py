"""Een onderdrukte cel terugrekenen als totaal min de zichtbare delen, geven we niet (#1265).

DUO schrijft een aantal van 1 tot en met 4 als -1, CBS een geheim of onbetrouwbaar cijfer als '.'. De store maakt die
cellen leeg (`core.sentinels`), zodat een som een ondergrens is. Maar staat het totaal ergens anders (een totaalrij in
dezelfde tabel, of een totaalbestand), dan is de cel exact terug te rekenen: totaal min de zichtbare delen. Dat is
differencing, en de bron onderdrukte de cel juist om dat kleine aantal niet te publiceren.

Deze module zoekt per onderdrukte cel de groep waarin zij het enige ontbrekende deel is (de rijen die alleen in één
dimensie verschillen, zonder totaalrij) en de totalen die precies bij die groep horen: een totaalrij van dezelfde
tabel, of een andere tabel die die dimensie niet heeft (of alleen als totaal) en op de andere dimensies past. Totaal
min de zichtbare delen is de reconstructie. Een uitkomst van run_analysis of compute_kpi, of een getal in het antwoord,
die gelijk is aan een reconstructie, wordt geweigerd met `MELDING`.

Wat niet als reconstructie telt (geen valse weigering): een verschil van twee totalen die allebei de onderdrukte cel
bevatten (de cel valt weg), een groep met twee of meer onderdrukte cellen (dan is geen van beide exact), en een
tabel die van de onderdrukte tabel zelf is afgeleid (haar som is een ondergrens, geen totaal). Bij DUO is een
reconstructie 1 tot en met 4: een verschil daarbuiten is niet de cel. Een getypt getal van 1 tot en met 4 is geen totaal
(een as, een positie), en een mbo-niveau in de uitkomst ("niveau 1", een kolom NIVEAU) is een label, geen getal (#1589).

Snelheid (#1423): de eerste vorm rekende per key, kolom, dimensie en andere tabel opnieuw de totaalrijen (een regex per
cel) en de groepen; vijf DUO-jaarbestanden kostten drie minuten. Nu rekent `_Tabel` per tabel één keer (totaalmaskers
per unieke waarde, groepen als gehele codes, de totalen per groepvorm) en `_paar` per paar tabellen één keer; een paar
zonder één gedeelde waarde (een ander jaar) slaat de merge over. De uitkomst per scope staat los van de getypte
constanten, en twee controles op dezelfde scope tegelijk rekenen één keer. Een lange berekening stopt met `Afgebroken`
als `afbreken.gevraagd()`: de antwoordcontrole draait in een thread (`agent/loop.py`) die bij een stop of de tijdsgrens
wordt afgebroken. `tests/terugrekenen_referentie.py` is de eerste vorm: de uitkomst moet gelijk blijven.
"""

from __future__ import annotations

import json
import math
import re
import threading
import weakref
from collections.abc import Iterable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from . import afbreken, duo, periode, store

# De zelfaanduiding volgt de vaste antwoorden (agent/vaste_antwoorden.py, #1577): "ik" voor de assistent.
MELDING = "Deze cel is door de bron onderdrukt; terugrekenen doe ik niet."

# DUO onderdrukt 1 tot en met 4 (data/domeinregels.toml, [sentinel]): een exacte reconstructie ligt daartussen.
_DUO_BEREIK = (1, 4)
# Een totaalrij: "Totaal", "Totaal hbo", "Total", of een CBS-totaalcode (T001038 = mannen en vrouwen).
_TOTAAL = re.compile(r"totaa?l|^T\d{6}$", re.IGNORECASE)
_GETAL = re.compile(r"-?\d+(?:[.,]\d+)?")
_DECIMALEN = 6
# De ruime voorselectie op het bereik vóór de exacte afronding: ruimer dan de afronding op _DECIMALEN.
_MARGE = 1e-6


@dataclass(frozen=True)
class Reconstructie:
    """Eén onderdrukte cel, terug te rekenen als `totaal - zichtbaar`."""

    waarde: float
    totaal: float
    zichtbaar: float
    label: str  # de waarde van de cel in de dimensie waarin ze van de andere delen verschilt
    kolom: str
    key: str


class Afgebroken(RuntimeError):
    """De controle is afgebroken (een stop of de tijdsgrens van de run): geen uitkomst, dus niet gecontroleerd."""


def _afbreken_als_gevraagd() -> None:
    if afbreken.gevraagd():
        raise Afgebroken("terugrekencontrole afgebroken")


def _is_totaal(waarde: Any) -> bool:
    return isinstance(waarde, str) and bool(_TOTAAL.search(waarde.strip()))


def _totaalrijen(kolom: pd.Series) -> pd.Series:
    """Per rij: is het een totaalrij? De regex draait één keer per unieke waarde, niet per cel."""
    try:
        codes, uniek = pd.factorize(kolom.astype(object), use_na_sentinel=True)
    except TypeError:  # een onhashbare waarde (een lijst): dan per cel
        return kolom.map(_is_totaal).astype(bool)
    oordeel = np.fromiter((_is_totaal(w) for w in uniek), dtype=bool, count=len(uniek))
    masker = np.zeros(len(kolom), dtype=bool)
    gevuld = codes >= 0
    masker[gevuld] = oordeel[codes[gevuld]]
    return pd.Series(masker, index=kolom.index)


def _dimensies(df: pd.DataFrame, meta: store.KeyMeta | None) -> list[str]:
    """De kolommen die een rij aanwijzen: tekst, en een periodekolom (ook als getal)."""
    periodekolom = meta.periodekolom if meta else None
    return [
        str(k)
        for k in df.columns
        if not pd.api.types.is_numeric_dtype(df[k])
        or pd.api.types.is_bool_dtype(df[k])
        or k == periodekolom
        or k in periode.JAARKOLOMMEN
    ]


def _meetkolommen(df: pd.DataFrame, dims: list[str]) -> list[str]:
    return [str(k) for k in df.columns if k not in dims and pd.api.types.is_numeric_dtype(df[k])]


def _bron(key: str, meta: store.KeyMeta | None) -> str:
    return meta.bron if meta and meta.bron else key.split(":", 1)[0]


def _in_bereik(waarde: float, bron: str) -> bool:
    if not math.isfinite(waarde) or waarde <= 0:
        return False
    if bron == "duo":
        laag, hoog = _DUO_BEREIK
        return laag <= waarde <= hoog
    return True


def _scope(keys: Iterable[str]) -> list[str]:
    """De keys en de geladen tabellen waar ze op rusten, elk één keer, alleen wat de store nog heeft."""
    uit: list[str] = []
    for key in keys:
        if not isinstance(key, str):
            continue
        key = store.canoniek(key)
        for k in (key, *store.bronsleutels(key)):
            if k not in uit and isinstance(store.get(k), pd.DataFrame):
                uit.append(k)
    return uit


class _Tabel:
    """Eén tabel in de scope, met wat de controle er per kolom en dimensie aan rekent, één keer.

    De totaalmaskers, de groepen en de totalen die een andere tabel bij haar zoekt, hangen niet af van de rest van de
    scope: een tweede controle, een grotere scope of een andere key met dezelfde kolommen hergebruikt ze. De tabel
    zelf houdt ze alleen zwak vast: verdwijnt ze uit de store, dan houdt deze cache haar niet in het geheugen.
    """

    def __init__(self, key: str, df: pd.DataFrame, cellen: pd.DataFrame | None, meta: store.KeyMeta | None) -> None:
        self.key = key
        self._df = weakref.ref(df)
        self._cellen = weakref.ref(cellen) if cellen is not None else None
        self.periodekolom = meta.periodekolom if meta else None
        self.bron = _bron(key, meta)
        self.groepstotaal = duo.is_groepstotaal(key)
        self.dims = _dimensies(df, meta)
        self.meetkolommen = _meetkolommen(df, self.dims)
        self.onderdrukte_kolommen = (
            [str(c) for c in cellen.columns if cellen[c].any() and c in df.columns]
            if cellen is not None and not cellen.empty
            else []
        )
        self._maskers: dict[Any, pd.Series] = {}
        self._meervoudig: dict[str, bool] = {}
        self._groepen: dict[tuple[str, str], pd.DataFrame] = {}
        self._groep_ids: dict[str, np.ndarray] = {}
        self._codes: dict[str, tuple[np.ndarray, int]] = {}
        self._waarden: dict[tuple, tuple[frozenset, bool]] = {}
        self._passend: dict[tuple, pd.DataFrame] = {}
        self._passend_waarden: dict[tuple, tuple[frozenset, bool]] = {}
        self._elders: dict[tuple, pd.DataFrame | None] = {}
        self._eigen: set[Reconstructie] | None = None
        # Per andere tabel (key) haar uitkomst, met die tabel erbij: is zij vervangen, dan telt het niet meer.
        self.paren: dict[str, tuple[_Tabel, set[Reconstructie]]] = {}

    def is_van(self, df: Any, cellen: Any, meta: store.KeyMeta | None) -> bool:
        """Is dit nog dezelfde tabel: hetzelfde object, dezelfde cellen en dezelfde periodekolom en bron?"""
        mijn_cellen = self._cellen() if self._cellen is not None else None
        return (
            self._df() is df
            and mijn_cellen is cellen
            and self.periodekolom == (meta.periodekolom if meta else None)
            and self.bron == _bron(self.key, meta)
            and self.groepstotaal == duo.is_groepstotaal(self.key)
        )

    @property
    def df(self) -> pd.DataFrame:
        df = self._df()
        if df is None:  # alleen als de tabel tijdens de berekening verdween; de scope houdt haar vast
            raise Afgebroken(f"tabel {self.key} is niet meer geladen")
        return df

    @property
    def cellen(self) -> pd.DataFrame:
        cellen = self._cellen() if self._cellen is not None else None
        if cellen is None:
            raise Afgebroken(f"cellen van {self.key} zijn niet meer geladen")
        return cellen

    @property
    def onderdrukt(self) -> bool:
        """Heeft de tabel onderdrukte cellen die de controle terugrekent? Een groepstotaal niet: die telt broncellen."""
        return bool(self.onderdrukte_kolommen) and not self.groepstotaal

    def totaal(self, kolom: Any) -> pd.Series:
        """De totaalrijen van `kolom` (een masker over de hele tabel)."""
        if (masker := self._maskers.get(kolom)) is None:
            masker = self._maskers[kolom] = _totaalrijen(self.df[kolom])
        return masker

    def meervoudig(self, kolom: str) -> bool:
        if (uitkomst := self._meervoudig.get(kolom)) is None:
            uitkomst = self._meervoudig[kolom] = bool(self.df[kolom].nunique(dropna=False) > 1)
        return uitkomst

    def groepen(self, kolom: str, dim: str) -> pd.DataFrame:
        if (groepen := self._groepen.get((kolom, dim))) is None:
            groepen = self._groepen[(kolom, dim)] = _groepen(self, kolom, dim)
        return groepen

    def groep_ids(self, dim: str) -> np.ndarray:
        """Per rij een gehele code van de waarden in de andere dimensies dan `dim` (een ontbrekende waarde telt als
        waarde, zoals `groupby(dropna=False)`): rijen met dezelfde code verschillen alleen in `dim`."""
        if (gid := self._groep_ids.get(dim)) is None:
            gid = np.zeros(len(self.df), dtype=np.int64)
            for d in self.dims:
                if d != dim:
                    codes, aantal = self.codes(d)
                    gid = pd.factorize(gid * aantal + codes, use_na_sentinel=False)[0].astype(np.int64)
            gid = self._groep_ids[dim] = gid
        return gid

    def codes(self, kolom: str) -> tuple[np.ndarray, int]:
        """De waarden van `kolom` als gehele codes (een ontbrekende waarde is ook een code), en het aantal codes."""
        if (uitkomst := self._codes.get(kolom)) is None:
            codes, uniek = pd.factorize(self.df[kolom], use_na_sentinel=False)
            uitkomst = self._codes[kolom] = (codes.astype(np.int64), len(uniek))
        return uitkomst

    def delen(self) -> list[tuple[str, str, list[str], pd.DataFrame]]:
        """Per onderdrukte kolom en dimensie de groepen met precies één onderdrukte cel als ontbrekend deel."""
        uit = []
        for kolom in self.onderdrukte_kolommen:
            for dim in self.dims:
                _afbreken_als_gevraagd()
                if not (groepen := self.groepen(kolom, dim)).empty:
                    uit.append((kolom, dim, [d for d in self.dims if d != dim], groepen))
        return uit

    def passend(self, kolom: str, dim: str, gedeeld: list[str]) -> pd.DataFrame:
        """De groepen van (kolom, dim) waarvoor een totaal over `gedeeld` past (`_passend`), één keer per vorm."""
        sleutel = (kolom, dim, tuple(gedeeld))
        if (passend := self._passend.get(sleutel)) is None:
            andere = [d for d in self.dims if d != dim]
            passend = self._passend[sleutel] = _passend(self.groepen(kolom, dim), self, andere, gedeeld)
        return passend

    def passend_waarden(self, kolom: str, dim: str, gedeeld: list[str], d: str) -> tuple[frozenset, bool]:
        sleutel = (kolom, dim, tuple(gedeeld), d)
        if (uitkomst := self._passend_waarden.get(sleutel)) is None:
            uitkomst = self._passend_waarden[sleutel] = _waardeset(self.passend(kolom, dim, gedeeld)[d])
        return uitkomst

    def eigen(self) -> set[Reconstructie]:
        """De reconstructies met een totaalrij van deze tabel zelf."""
        if self._eigen is None:
            uit: set[Reconstructie] = set()
            for kolom, dim, andere, groepen in self.delen():
                totalen = _totalen_zelfde(self, kolom, dim, andere)
                paren = groepen.merge(totalen, on=andere) if andere else groepen.merge(totalen, how="cross")
                uit |= _uit_paren(paren, self.key, kolom, self.bron)
            self._eigen = uit
        return self._eigen

    def waarden(self, kolom: str, dim: str, andere: list[str], d: str) -> tuple[frozenset, bool]:
        """De waarden van dimensie `d` in de totalen voor deze groepvorm (`totalen`), en of er een lege tussen zit."""
        sleutel = (kolom if kolom in self.df.columns else None, dim, tuple(andere), d)
        if (uitkomst := self._waarden.get(sleutel)) is None:
            totalen = self.totalen(kolom, dim, andere)
            uitkomst = self._waarden[sleutel] = _waardeset(totalen[d]) if totalen is not None else (frozenset(), False)
        return uitkomst

    def totalen(self, kolom: str, dim: str, andere: list[str]) -> pd.DataFrame | None:
        """De totalen van deze tabel voor een groep van een andere tabel (`_totalen_elders`), één keer per vorm."""
        sleutel = (kolom if kolom in self.df.columns else None, dim, tuple(andere))
        if sleutel not in self._elders:
            self._elders[sleutel] = _totalen_elders(self, kolom, dim, andere)
        return self._elders[sleutel]


def _groepen(t: _Tabel, kolom: str, dim: str) -> pd.DataFrame:
    """Per groep van rijen die alleen in `dim` verschillen (zonder totaalrij): de groepen met precies één ontbrekend
    deel, en dat deel een onderdrukte cel. Kolommen: de andere dimensies, `_zichtbaar` (som van de andere delen) en
    `_label` (de waarde van de cel in `dim`).

    De groepen zijn gehele codes per rij (`_Tabel.groep_ids`); tellen gaat met `np.bincount`. Alleen de som van de
    zichtbare delen gaat via pandas, en alleen voor de groepen die er een zijn: dezelfde rijen in dezelfde volgorde,
    dus exact dezelfde som als een groupby op de kolommen zelf."""
    df = t.df
    andere = [d for d in t.dims if d != dim]
    delen = ~t.totaal(dim).to_numpy()
    if not delen.any():
        return pd.DataFrame()
    onderdrukt = t.cellen[kolom].astype(bool).reindex(df.index, fill_value=False).to_numpy(dtype=bool) & delen
    if not onderdrukt.any():
        return pd.DataFrame()
    waarde = pd.to_numeric(df[kolom][delen], errors="coerce")
    leeg = np.zeros(len(df), dtype=bool)
    leeg[delen] = waarde.isna().to_numpy()
    gid = t.groep_ids(dim)
    aantal = int(gid.max()) + 1
    n = np.bincount(gid[delen], minlength=aantal)
    goed = (
        (n >= 2)
        & (np.bincount(gid[leeg], minlength=aantal) == 1)
        & (np.bincount(gid[onderdrukt], minlength=aantal) == 1)
    )
    if not goed.any():
        return pd.DataFrame()
    # De som van de zichtbare delen per goede groep, over de niet-totaalrijen; de onderdrukte cel is leeg.
    in_goed = goed[gid[delen]]
    zichtbaar = waarde[in_goed].groupby(gid[delen][in_goed], sort=False).sum(min_count=0)
    # De onderdrukte cel zelf: één per goede groep. Haar andere dimensies zijn die van de groep.
    cel = onderdrukt & goed[gid]
    uit = df.loc[cel, andere].reset_index(drop=True)
    uit["_zichtbaar"] = zichtbaar.reindex(gid[cel]).to_numpy()
    uit["_label"] = df.loc[cel, dim].astype(str).to_numpy()
    return uit


def _totalen_zelfde(t: _Tabel, kolom: str, dim: str, andere: list[str]) -> pd.DataFrame:
    """De totaalrijen van `dim` in dezelfde tabel: kolommen `andere` en `_totaal`."""
    rijen = t.df.loc[t.totaal(dim)]
    uit = rijen[andere].copy() if andere else pd.DataFrame(index=rijen.index)
    uit["_totaal"] = pd.to_numeric(rijen[kolom], errors="coerce")
    return uit.dropna(subset=["_totaal"])


def _totalen_elders(t2: _Tabel, kolom: str, dim: str, andere: list[str]) -> pd.DataFrame | None:
    """De totalen van tabel `t2` die bij een groep van een andere tabel passen, over de gedeelde dimensies.

    Heeft `t2` `dim`, dan telt alleen haar totaalrij; zonder `dim` is ze een totaal erover. Een dimensie van de andere
    tabel die zij mist, moet in de groep een totaal of overal dezelfde zijn (`_passend`): anders telt zij over meer dan
    de groep. Een eigen dimensie van haar met een totaalrij telt alleen in die rij; zonder totaalrij telt de som (het
    script dat het totaalbestand optelt)."""
    df2 = t2.df
    masker = np.ones(len(df2), dtype=bool)
    if dim in df2.columns:
        masker = t2.totaal(dim).to_numpy()
        if not masker.any():
            return None
    for eigen in [d for d in t2.dims if d not in andere and d != dim]:
        totaal = masker & t2.totaal(eigen).to_numpy()
        if totaal.any():
            masker = totaal
    kolommen = [kolom] if kolom in df2.columns else t2.meetkolommen
    if not kolommen or not masker.any():
        return None
    rijen = df2.loc[masker]
    gedeeld = [d for d in andere if d in t2.dims]
    waarden = rijen[kolommen].apply(pd.to_numeric, errors="coerce")
    if gedeeld:
        som = waarden.join(rijen[gedeeld]).groupby(gedeeld, dropna=False).sum(min_count=1).reset_index()
    else:
        som = waarden.sum(min_count=1).to_frame().T
    lang = som.melt(id_vars=gedeeld, value_vars=kolommen, value_name="_totaal").drop(columns="variable")
    return lang.dropna(subset=["_totaal"])


def _passend(groepen: pd.DataFrame, t: _Tabel, andere: list[str], gedeeld: list[str]) -> pd.DataFrame:
    """De groepen waarvoor een totaal over `gedeeld` past: elke andere dimensie is daar een totaal of constant."""
    houd = np.ones(len(groepen), dtype=bool)
    for d in andere:
        if d not in gedeeld and t.meervoudig(d):
            houd &= _totaalrijen(groepen[d]).to_numpy()
    return groepen.loc[houd]


def _waardeset(kolom: pd.Series) -> tuple[frozenset, bool]:
    """De unieke waarden van `kolom` zonder de lege, en of er een lege is (een merge koppelt leeg aan leeg)."""
    uniek = pd.unique(kolom)
    leeg = pd.isna(uniek)
    return frozenset(uniek[~leeg]), bool(leeg.any())


def _los(waarden: tuple[frozenset, bool], waarden2: tuple[frozenset, bool]) -> bool:
    """Delen twee kolommen geen enkele waarde (ook geen lege)? Dan koppelt een merge erop niets."""
    eigen, eigen_leeg = waarden
    andere, andere_leeg = waarden2
    return not (eigen_leeg and andere_leeg) and eigen.isdisjoint(andere)


def _uit_paren(paren: pd.DataFrame, key: str, kolom: str, bron: str) -> set[Reconstructie]:
    uit: set[Reconstructie] = set()
    if paren.empty:
        return uit
    # Eerst ruim op het bereik schiften (een vector), dan per kandidaat precies zoals altijd: round en `_in_bereik`.
    verschil = pd.to_numeric(paren["_totaal"]).to_numpy(dtype=float) - pd.to_numeric(paren["_zichtbaar"]).to_numpy(
        dtype=float
    )
    laag, hoog = _DUO_BEREIK if bron == "duo" else (0, math.inf)
    with np.errstate(invalid="ignore"):
        kandidaat = np.isfinite(verschil) & (verschil > laag - _MARGE) & (verschil <= hoog + _MARGE)
    for zichtbaar, totaal, label in paren.loc[kandidaat, ["_zichtbaar", "_totaal", "_label"]].itertuples(index=False):
        waarde = round(float(totaal) - float(zichtbaar), _DECIMALEN)
        if _in_bereik(waarde, bron):
            uit.add(Reconstructie(waarde, float(totaal), float(zichtbaar), label, kolom, key))
    return uit


def _paar(t: _Tabel, t2: _Tabel) -> set[Reconstructie]:
    """De reconstructies van de cellen van `t` met de totalen van `t2`; per paar tabellen één keer."""
    if (bekend := t.paren.get(t2.key)) is not None and bekend[0] is t2:
        return bekend[1]
    uit: set[Reconstructie] = set()
    for kolom, dim, andere, _ in t.delen():
        _afbreken_als_gevraagd()
        gedeeld = [d for d in andere if d in t2.dims]
        # Eerst welke groepen een totaal over `gedeeld` kunnen hebben: zonder zulke groepen hoeft t2 niets op te tellen.
        passend = t.passend(kolom, dim, gedeeld)
        if passend.empty or (totalen2 := t2.totalen(kolom, dim, andere)) is None:
            continue
        # Een gedeelde dimensie zonder één gemeenschappelijke waarde (een ander jaar) koppelt niets: geen merge nodig.
        # De dimensie met de minste waarden eerst: dat is meestal het jaar, en dat beslist het snelst.
        waarden2 = {d: t2.waarden(kolom, dim, andere, d) for d in gedeeld}
        if any(
            _los(t.passend_waarden(kolom, dim, gedeeld, d), waarden2[d])
            for d in sorted(gedeeld, key=lambda d: len(waarden2[d][0]))
        ):
            continue
        paren = passend.merge(totalen2, on=gedeeld) if gedeeld else passend.merge(totalen2, how="cross")
        uit |= _uit_paren(paren, t.key, kolom, t.bron)
    t.paren[t2.key] = (t2, uit)
    return uit


@dataclass
class _Scope:
    keys: list[str]
    tabellen: dict[str, _Tabel]
    # Per key de hele keten waar hij op rust, ook afgeleide keys: een tabel die van een andere is afgeleid, is voor
    # die andere geen totaal (haar som is een ondergrens).
    ketens: dict[str, set[str]]


def _van_key(key: str, scope: _Scope) -> set[Reconstructie]:
    t = scope.tabellen.get(key)
    if t is None or not t.onderdrukt:
        return set()
    afgeleid = {k for k in scope.keys if k != key and key in scope.ketens.get(k, ())}
    uit = set(t.eigen())
    for k2 in scope.keys:
        if k2 == key or k2 in afgeleid or (t2 := scope.tabellen.get(k2)) is None:
            continue
        uit |= _paar(t, t2)
    return uit


def _constanten(scope: _Scope, getypt: tuple[float, ...]) -> set[Reconstructie]:
    """Een getal dat het script zelf typte, kan het totaal zijn dat het model eerder las: alleen bij DUO, waar de
    reconstructie 1-4 is; zonder grens zou elke getypte constante min een deelsom een treffer geven. Los van de
    scope-uitkomst: die hangt niet af van de constanten, dus een andere set constanten rekent de scope niet opnieuw."""
    uit: set[Reconstructie] = set()
    # Een totaal met een onderdrukte DUO-cel erin is minstens 5: de zichtbare delen zijn 0 of minstens 5, en een totaal
    # van alleen de cel is de cel zelf, geen verschil. Een getypte 1 tot en met 4 (`axis=1`, een positie) is geen totaal
    # (#1589).
    getypt = tuple(g for g in getypt if g > _DUO_BEREIK[1])
    if not getypt:
        return uit
    totalen = pd.DataFrame({"_totaal": list(getypt)})
    for key in scope.keys:
        t = scope.tabellen.get(key)
        if t is None or not t.onderdrukt or t.bron != "duo":
            continue
        for kolom, _dim, _andere, groepen in t.delen():
            uit |= _uit_paren(groepen.merge(totalen, how="cross"), key, kolom, t.bron)
    return uit


# Per key de tabel met wat er al aan gerekend is; per scope (de keys met hun tabel en cellen) de uitkomst zonder de
# getypte constanten, want elke antwoordcontrole en elke tool vraagt het opnieuw. Beide houden de tabellen alleen zwak
# vast. De controle draait in een thread (`afbreken.in_thread`): `_slot` beschermt de caches, en twee controles op
# dezelfde scope tegelijk rekenen één keer (de tweede wacht op de `Future` van de eerste).
_tabellen: dict[str, _Tabel] = {}
_TABELLEN_MAX = 128
_cache: dict[tuple, tuple[tuple, frozenset[Reconstructie]]] = {}
_CACHE_MAX = 32
_bezig: dict[tuple, Future[frozenset[Reconstructie]]] = {}
_slot = threading.Lock()


def _tabel(key: str, df: pd.DataFrame, cellen: pd.DataFrame | None) -> _Tabel:
    meta = store.meta(key)
    with _slot:
        if (t := _tabellen.get(key)) is not None and t.is_van(df, cellen, meta):
            return t
    t = _Tabel(key, df, cellen, meta)
    with _slot:
        if len(_tabellen) >= _TABELLEN_MAX:
            _tabellen.clear()
        _tabellen[key] = t
    return t


def _maak_scope(scope: list[str], objecten: list[tuple[pd.DataFrame, pd.DataFrame | None]]) -> _Scope:
    tabellen = {k: _tabel(k, df, cellen) for k, (df, cellen) in zip(scope, objecten, strict=True)}
    ketens = {k: set(store.bronsleutels(k, met_afgeleid=True)) for k in scope}
    return _Scope(scope, tabellen, ketens)


def _levend(bewaard: tuple, objecten: list) -> bool:
    return len(bewaard) == len(objecten) and all(
        (df_ref() is df) and ((c_ref() if c_ref is not None else None) is c)
        for (df_ref, c_ref), (df, c) in zip(bewaard, objecten, strict=True)
    )


def _vast(sleutel: tuple, s: _Scope, objecten: list) -> frozenset[Reconstructie]:
    """De uitkomst van de scope zonder constanten: uit de cache, van een controle die haar al rekent, of zelf."""
    while True:
        with _slot:
            if (bekend := _cache.get(sleutel)) is not None and _levend(bekend[0], objecten):
                return bekend[1]
            toekomst = _bezig.get(sleutel)
            eigen = toekomst is None
            if toekomst is None:
                toekomst = _bezig[sleutel] = Future()
        if not eigen:
            try:
                return toekomst.result()
            except Afgebroken:
                continue  # wie rekende, werd afgebroken; deze controle niet: dan rekent zij zelf
        try:
            uit = frozenset(r for k in s.keys for r in _van_key(k, s))
        except BaseException as exc:
            with _slot:
                _bezig.pop(sleutel, None)
            toekomst.set_exception(exc)
            raise
        refs = tuple((weakref.ref(df), weakref.ref(c) if c is not None else None) for df, c in objecten)
        with _slot:
            if len(_cache) >= _CACHE_MAX:
                _cache.clear()
            _cache[sleutel] = (refs, uit)
            _bezig.pop(sleutel, None)
        toekomst.set_result(uit)
        return uit


def reconstructies(keys: Iterable[str], constanten: Iterable[Any] = ()) -> frozenset[Reconstructie]:
    """Elke onderdrukte cel in (de bronnen van) `keys` die met de totalen in die keys exact terug te rekenen is.

    Een lange berekening kijkt naar `afbreken.gevraagd()` en stopt dan met `Afgebroken`: in een thread van
    `afbreken.in_thread` die is afgebroken (een stop, of de tijdsgrens van de run)."""
    scope = _scope(keys)
    getypt = tuple(sorted({float(c) for c in constanten if _is_getal(c)}))
    objecten = [(store.get(k), duo.sentinel_cells(k)) for k in scope]
    if any(not isinstance(df, pd.DataFrame) for df, _ in objecten):  # verdwenen tussen de scope en nu
        keep = [i for i, (df, _) in enumerate(objecten) if isinstance(df, pd.DataFrame)]
        scope, objecten = [scope[i] for i in keep], [objecten[i] for i in keep]
    sleutel = tuple((k, id(df), id(c)) for k, (df, c) in zip(scope, objecten, strict=True))
    s = _maak_scope(scope, objecten)
    vast = _vast(sleutel, s, objecten)
    return vast | _constanten(s, getypt) if getypt else vast


# "niveau 1", "Niveau 2", "mbo-niveau 3" en "niveau 1-2": het getal is een label.
_NIVEAULABEL = re.compile(r"\bniveau\s*\d(?:\s*[-–/]\s*\d)?\b", re.IGNORECASE)
_NIVEAUSLEUTEL = re.compile(r"(?:mbo[_ -]?)?niveau", re.IGNORECASE)


def _is_niveau(sleutel: Any) -> bool:
    return isinstance(sleutel, str) and bool(_NIVEAUSLEUTEL.fullmatch(sleutel.strip()))


def _is_getal(waarde: Any) -> bool:
    return isinstance(waarde, int | float) and not isinstance(waarde, bool) and math.isfinite(waarde)


def getallen(uitkomst: Any) -> list[float]:
    """Elk getal in een uitkomst: losse getallen, in dicts, lijsten, tekst en een Plotly-figuur als dict.

    Een mbo-niveau is een label, geen aantal (#1589): de waarde onder een sleutel NIVEAU en het getal na "niveau" in
    een tekst tellen niet. Een niveaucode 1-4 naast een onderdrukte cel weigerde anders een gewone som per niveau."""
    if _is_getal(uitkomst):
        return [float(uitkomst)]
    if isinstance(uitkomst, str):
        return [float(n.replace(",", ".")) for n in _GETAL.findall(_NIVEAULABEL.sub("niveau", uitkomst))]
    if isinstance(uitkomst, dict):
        return [g for k, v in uitkomst.items() if not _is_niveau(k) for g in getallen(v)]
    if isinstance(uitkomst, list | tuple | set):
        return [g for v in uitkomst for g in getallen(v)]
    if hasattr(uitkomst, "to_json"):
        try:
            return getallen(json.loads(uitkomst.to_json()))
        except (TypeError, ValueError):
            return []
    if hasattr(uitkomst, "item"):
        try:
            return getallen(uitkomst.item())
        except (TypeError, ValueError):
            return []
    return []


def treffers(uitkomst: Any, keys: Iterable[str], constanten: Iterable[Any] = ()) -> list[Reconstructie]:
    """De reconstructies die als getal in `uitkomst` staan."""
    gezocht = reconstructies(keys, constanten)
    if not gezocht:
        return []
    waarden = {round(g, _DECIMALEN) for g in getallen(uitkomst)}
    return [r for r in gezocht if r.waarde in waarden]


def teruggerekend(uitkomst: Any, keys: Iterable[str], constanten: Iterable[Any] = ()) -> bool:
    """Staat er in `uitkomst` een onderdrukte cel, teruggerekend als totaal min de zichtbare delen?"""
    return bool(treffers(uitkomst, keys, constanten))
