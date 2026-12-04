"""De motor van de telvraagprofielen (#1307): wat de vraag al vastlegt valt weg, `alleen_bij` en de grens van vier."""

from dataclasses import replace

import pytest

from agent import formulier
from agent.gespreksafbakening import Gespreksafbakening
from agent.telprofielen.motor import MAX_ZICHTBAAR, Context, Dimensie, Profiel, max_zichtbaar, vragen


def _opties(*labels: str) -> tuple[dict, ...]:
    return tuple({"label": label, **({"aanbevolen": True} if i == 0 else {})} for i, label in enumerate(labels))


def _open(ctx: Context) -> None:
    return None


def _dim(sleutel: str, *labels: str, bepaald=_open, alleen_bij=None) -> Dimensie:
    return Dimensie(
        sleutel, sleutel.capitalize(), f"Vraag {sleutel}?", _opties(*labels), bepaald, alleen_bij=alleen_bij
    )


def _profiel(*dimensies: Dimensie) -> Profiel:
    return Profiel("test", lambda ctx: True, dimensies)


def _sleutels(kaarten) -> list[str]:
    return [k.slot for k in kaarten]


CTX = Context("een vraag")


def test_een_dimensie_die_de_vraag_vastlegt_komt_niet_in_het_formulier():
    profiel = _profiel(_dim("a", "x", "y"), _dim("b", "x", "y", bepaald=lambda ctx: ""), _dim("c", "x", "y"))
    assert _sleutels(vragen(profiel, CTX)) == ["a", "c"]


def test_de_volgorde_van_het_profiel_blijft():
    profiel = _profiel(_dim("c", "x", "y"), _dim("a", "x", "y"), _dim("b", "x", "y"))
    assert _sleutels(vragen(profiel, CTX)) == ["c", "a", "b"]


def test_alleen_bij_een_open_ouder_houdt_haar_voorwaarde():
    profiel = _profiel(_dim("ouder", "ja", "nee"), _dim("kind", "x", "y", alleen_bij=("ouder", "ja")))
    kind = vragen(profiel, CTX)[1]
    assert kind.alleen_bij == {"vraag": "ouder", "optie": "ja"}


def test_een_ouder_die_de_vraag_kiest_laat_het_kind_staan_zonder_voorwaarde():
    profiel = _profiel(
        _dim("ouder", "ja", "nee", bepaald=lambda ctx: "ja"), _dim("kind", "x", "y", alleen_bij=("ouder", "ja"))
    )
    [kind] = vragen(profiel, CTX)
    assert kind.slot == "kind" and kind.alleen_bij is None


def test_een_ouder_die_de_vraag_anders_kiest_laat_het_kind_weg():
    profiel = _profiel(
        _dim("ouder", "ja", "nee", bepaald=lambda ctx: "nee"), _dim("kind", "x", "y", alleen_bij=("ouder", "ja"))
    )
    assert vragen(profiel, CTX) == []


def test_een_ouder_die_zonder_optie_vastligt_laat_het_kind_weg():
    profiel = _profiel(
        _dim("ouder", "ja", "nee", bepaald=lambda ctx: ""), _dim("kind", "x", "y", alleen_bij=("ouder", "ja"))
    )
    assert vragen(profiel, CTX) == []


def test_een_kind_zonder_ouder_in_het_profiel_valt_weg():
    assert vragen(_profiel(_dim("kind", "x", "y", alleen_bij=("weg", "ja"))), CTX) == []


def test_hoogstens_vier_vragen_tegelijk_en_de_laatste_valt_af():
    profiel = _profiel(*(_dim(s, "x", "y") for s in "abcdef"))
    assert _sleutels(vragen(profiel, CTX)) == list("abcd")


def test_een_vraag_die_pas_bij_een_keuze_verschijnt_telt_niet_altijd_mee():
    """Twee takken van een ouder tellen elk apart: 1 + 3 of 1 + 3 zichtbaar, niet 1 + 6."""
    profiel = _profiel(
        _dim("sector", "ho", "mbo"),
        _dim("ho1", "x", "y", alleen_bij=("sector", "ho")),
        _dim("ho2", "x", "y", alleen_bij=("sector", "ho")),
        _dim("ho3", "x", "y", alleen_bij=("sector", "ho")),
        _dim("mbo1", "x", "y", alleen_bij=("sector", "mbo")),
        _dim("mbo2", "x", "y", alleen_bij=("sector", "mbo")),
        _dim("mbo3", "x", "y", alleen_bij=("sector", "mbo")),
    )
    kaarten = vragen(profiel, CTX)
    assert len(kaarten) == 7 and max_zichtbaar(list(profiel.dimensies)) == 4


def test_valt_de_laatste_af_dan_gaat_ook_haar_voorwaarde_mee():
    profiel = _profiel(
        _dim("ouder", "ja", "nee"),
        _dim("a", "x", "y"),
        _dim("b", "x", "y"),
        _dim("kind", "x", "y", alleen_bij=("ouder", "ja")),
        _dim("laatste", "x", "y"),
    )
    assert _sleutels(vragen(profiel, CTX)) == ["ouder", "a", "b", "kind"]


def test_elke_kaart_past_in_het_formulier_met_een_aanbevolen_optie():
    profiel = _profiel(_dim("ouder", "ja", "nee"), _dim("kind", "x", "y", alleen_bij=("ouder", "ja")))
    form = formulier.maak(
        [
            formulier.vraag(k.slot, k.vraag, k.opties, kop=k.kop, meerdere=k.meerdere, alleen_bij=k.alleen_bij)
            for k in vragen(profiel, CTX)
        ]
    )
    assert [v["kop"] for v in form["vragen"]] == ["Ouder", "Kind"]
    assert formulier.toets(form, {"ouder": {"keuze": "ja"}, "kind": {"keuze": "x"}}) is not None
    assert formulier.toets(form, {"ouder": {"keuze": "nee"}}) is not None
    assert formulier.toets(form, {"ouder": {"keuze": "nee"}, "kind": {"keuze": "x"}}) is None


@pytest.mark.parametrize("aantal", [0, 1, 4])
def test_binnen_de_grens_blijft_alles(aantal):
    profiel = _profiel(*(_dim(f"d{i}", "x", "y") for i in range(aantal)))
    assert len(vragen(profiel, CTX)) == aantal <= MAX_ZICHTBAAR


def test_een_aanbeveling_per_vraag_verzet_alleen_het_aanbevolen_label():
    """Bij een rendementsvraag aan het mbo is het diplomaresultaat aanbevolen, bij een aantal het aantal (#1333)."""
    d = replace(_dim("a", "x", "y", "z"), aanbeveling=lambda ctx: "y" if "y" in ctx.vraag else None)
    [kaart] = vragen(_profiel(d), Context("kies y"))
    assert [(o["label"], o.get("aanbevolen", False)) for o in kaart.opties] == [("x", False), ("y", True), ("z", False)]
    [kaart] = vragen(_profiel(d), CTX)
    assert [o["label"] for o in kaart.opties if o.get("aanbevolen")] == ["x"]
    assert d.opties[0]["aanbevolen"] is True and "aanbevolen" not in d.opties[1]


# ── De afbakening van het vorige antwoord (#1353) ─────────────────────────────


def _noemt(woord: str, label: str = ""):
    return lambda ctx: label if woord in ctx.vraag else None


def test_een_dimensie_die_de_vraag_open_laat_volgt_het_vorige_antwoord():
    profiel = _profiel(
        _dim("sector", "Hbo", "Mbo", bepaald=_noemt("hbo", "Hbo")),
        _dim("periode", "Laatste jaar", "Trend"),
        _dim("regio", "Landelijk", "Per instelling"),
    )
    vorige = Gespreksafbakening(vraag="Hoeveel eerstejaars?", keuzes=("Trend",), sectoren=frozenset({"hbo"}))

    assert _sleutels(vragen(profiel, Context("Hoeveel studenten?"))) == ["sector", "periode", "regio"]
    # Het onderwijs uit de afbakening, de periode uit de vorige keuze; de regio stond ook toen open.
    assert _sleutels(vragen(profiel, Context("Hoeveel studenten?", {}, vorige))) == ["regio"]


def test_de_vraag_zelf_gaat_voor_en_een_vorige_keuze_kiest_de_afhankelijke_dimensie():
    profiel = _profiel(
        _dim("sector", "Hbo", "Mbo", bepaald=lambda ctx: "Mbo" if "mbo" in ctx.vraag else None),
        _dim("definitie", "x", "y", alleen_bij=("sector", "Hbo")),
        _dim("definitie_mbo", "p", "q", alleen_bij=("sector", "Mbo")),
    )
    vorige = Gespreksafbakening(vraag="Hbo-vraag", keuzes=("Hbo", "x"))

    assert _sleutels(vragen(profiel, Context("Hoeveel?", {}, vorige))) == []
    # De vraag noemt het mbo: dat geldt, en de mbo-definitie staat open zoals in een nieuw gesprek.
    assert _sleutels(vragen(profiel, Context("Hoeveel in het mbo?", {}, vorige))) == ["definitie_mbo"]
