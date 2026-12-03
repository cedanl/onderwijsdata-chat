import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from scripts import harbor_onderhoud as ho
from scripts.harbor_onderhoud import (
    IMMUTABLE_PATROON,
    Artifact,
    hoogste_in_range,
    immutability_problemen,
    lees_pins,
    maak_plan,
    semver_sleutel,
)

NU = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)
RANGE = ">=0.0.1-0.0"


def art(*tags, dagen=10, digest=None):
    return Artifact(digest or f"sha256:{'-'.join(tags)}", tuple(tags), NU - timedelta(days=dagen), 350 * 2**20)


def plan(images, charts, pins=None, **kw):
    pins = pins if pins is not None else {"test": RANGE, "playground": "2.5.2"}
    return maak_plan(images, charts, pins, NU, **{"behoud_main": 1, "behoud_mr": 1, "min_uren": 24, **kw})


def weg(p):
    return {t for a in p.weg_images for t in a.tags}


@pytest.fixture
def harbor():
    """Twee releases, drie main-builds, drie MR-builds; de nieuwste main-build is wat test draait."""
    images = [
        art("2.5.2", dagen=30),
        art("2.5.3", dagen=20),
        art("latest", dagen=1.5),
        art("aaaaaaa1", dagen=9),
        art("aaaaaaa2", dagen=8),
        art("aaaaaaa3", dagen=7),
        art("bbbbbbb1", dagen=6),
        art("bbbbbbb2", dagen=5),
        art("bbbbbbb3", dagen=4),
    ]
    charts = [
        art("2.5.2", dagen=30),
        art("2.5.3", dagen=20),
        art("2.5.4-rc.9_aaaaaaa1", dagen=9),
        art("2.5.4-rc.10_aaaaaaa2", dagen=8),
        art("2.5.4-rc.11_aaaaaaa3", dagen=7),
        art("0.0.1-build.12_featx.bbbbbbb1", dagen=6),
        art("0.0.1-build.13_featx.bbbbbbb2", dagen=5),
        art("0.0.1-build.14_featy.bbbbbbb3", dagen=4),
    ]
    return images, charts


def test_semver_prerelease_numeriek_en_build_telt_niet():
    assert semver_sleutel("2.5.4-rc.10_aaaa") > semver_sleutel("2.5.4-rc.9_ffff")
    assert semver_sleutel("2.5.4") > semver_sleutel("2.5.4-rc.999")
    assert semver_sleutel("2.5.4-rc.1") > semver_sleutel("2.5.4-build.99")


def test_range_kiest_hoogste_zoals_flux():
    tags = ["2.5.3", "2.5.4-rc.9_aaaaaaa1", "2.5.4-rc.10_aaaaaaa2", "0.0.1-build.14_featy.bbbbbbb3", "rommel"]
    assert hoogste_in_range(tags, RANGE) == "2.5.4-rc.10_aaaaaaa2"


def test_omgevingen_releases_en_latest_blijven(harbor):
    p = plan(*harbor)
    assert p.fouten == []
    assert p.omgevingen == {"test": ("2.5.4-rc.11_aaaaaaa3", "aaaaaaa3"), "playground": ("2.5.2", "2.5.2")}
    verwijderd = weg(p)
    assert not verwijderd & {"2.5.2", "2.5.3", "latest", "aaaaaaa3"}
    assert verwijderd == {"aaaaaaa1", "aaaaaaa2", "bbbbbbb1", "bbbbbbb2"}


def test_chart_gaat_mee_met_zijn_image_releasecharts_nooit(harbor):
    p = plan(*harbor)
    charts = {t for a in p.weg_charts for t in a.tags}
    assert charts == {
        "2.5.4-rc.9_aaaaaaa1",
        "2.5.4-rc.10_aaaaaaa2",
        "0.0.1-build.12_featx.bbbbbbb1",
        "0.0.1-build.13_featx.bbbbbbb2",
    }


def test_nieuwste_builds_per_soort_blijven(harbor):
    p = plan(*harbor, behoud_main=2, behoud_mr=3)
    assert weg(p) == {"aaaaaaa1"}


def test_jonger_dan_grens_blijft(harbor):
    images, charts = harbor
    images.append(art("ccccccc1", dagen=0.5))
    p = plan(images, charts, behoud_mr=0)
    assert "ccccccc1" not in weg(p)


def test_onbekende_tag_blijft(harbor):
    images, charts = harbor
    images.append(art("handmatig-debug", dagen=60))
    assert "handmatig-debug" not in weg(plan(images, charts))


def test_ontbrekende_pin_verwijdert_niets(harbor):
    images, charts = harbor
    p = plan(images, charts, pins={"test": RANGE, "playground": "2.5.0"})
    assert any("2.5.0" in f for f in p.fouten)
    assert p.weg_images == [] and p.weg_charts == []


def test_image_achter_testchart_ontbreekt_verwijdert_niets(harbor):
    images, charts = harbor
    images = [a for a in images if a.tags != ("aaaaaaa3",)]
    p = plan(images, charts)
    assert any("aaaaaaa3" in f for f in p.fouten)
    assert p.weg_images == []


def test_pins_uit_de_manifests():
    pins = lees_pins()
    assert set(pins) >= {"test", "playground"}
    assert all(isinstance(v, str) and v for v in pins.values())


def regel(patroon, disabled=False):
    return {"disabled": disabled, "tag_selectors": [{"decoration": "matches", "pattern": patroon}]}


def test_immutability_release_regel_aanwezig():
    assert immutability_problemen([regel(IMMUTABLE_PATROON)]) == []
    assert IMMUTABLE_PATROON == (
        "{[0-9],[0-9][0-9],[0-9][0-9][0-9]}.{[0-9],[0-9][0-9],[0-9][0-9][0-9]}.{[0-9],[0-9][0-9],[0-9][0-9][0-9]}"
    )


def test_immutability_ontbreekt_of_staat_uit():
    assert immutability_problemen([])
    assert immutability_problemen([regel(IMMUTABLE_PATROON, disabled=True)])


def test_immutability_met_ster_blokkeert_opruimen():
    problemen = immutability_problemen([regel(IMMUTABLE_PATROON), regel("[0-9]*.[0-9]*.[0-9]*")])
    assert len(problemen) == 1 and "*" in problemen[0]


@pytest.fixture
def nep_harbor(monkeypatch, harbor):
    """Harbor zonder netwerk: artifacts en quotum uit de fixture, elke harbor-aanroep wordt vastgelegd."""
    images, charts = harbor
    aanroepen = []
    monkeypatch.setattr(ho, "artifacts", lambda repo: images if repo == ho.IMAGE_REPO else charts)
    monkeypatch.setattr(ho, "lees_pins", lambda: {"test": RANGE, "playground": "2.5.2"})
    monkeypatch.setattr(ho, "quotum", lambda: (10 * 2**30, 100 * 2**30))
    monkeypatch.setattr(ho, "harbor", lambda *args: aanroepen.append(args) or "")
    return aanroepen


UITVOEREN = ["opruimen", "--uitvoeren", "--behoud-main", "1", "--behoud-mr", "1"]


def deletes(aanroepen):
    return [a for a in aanroepen if a[:2] == ("artifact", "delete")]


def test_dryrun_variabele_overrulet_uitvoeren(monkeypatch, nep_harbor, capsys):
    monkeypatch.setenv("HARBOR_DRYRUN", "1")
    assert ho.main(UITVOEREN) == 0
    assert deletes(nep_harbor) == []
    assert "HARBOR_DRYRUN=1" in capsys.readouterr().out


@pytest.mark.parametrize("waarde", [None, "0", "", "ja"])
def test_zonder_dryrun_variabele_wordt_verwijderd(monkeypatch, nep_harbor, waarde):
    if waarde is None:
        monkeypatch.delenv("HARBOR_DRYRUN", raising=False)
    else:
        monkeypatch.setenv("HARBOR_DRYRUN", waarde)
    assert ho.main(UITVOEREN) == 0
    assert deletes(nep_harbor)


def test_ci_job_kiest_dryrun_op_variabele():
    job = yaml.safe_load((Path(__file__).parents[1] / ".gitlab-ci.yml").read_text())["harbor:onderhoud"]
    script = "\n".join(job["script"])
    assert '"$HARBOR_DRYRUN" = "1"' in script
    dry, _, echt = script.partition("else")
    assert "python scripts/harbor_onderhoud.py opruimen\n" in dry and "--uitvoeren" not in dry
    assert "python scripts/harbor_onderhoud.py opruimen --uitvoeren" in echt
    assert script.rstrip().endswith("python scripts/harbor_onderhoud.py status")


def test_geen_niet_bestaande_robotnamen():
    """Alleen robot +server bestaat; de namen staan in stukken hier, zodat `git grep` op de oude naam leeg blijft."""
    root = Path(__file__).parents[1]
    oud = ["ci-" + "opruimen", "+" + "beheer"]
    for pad in ("Agents.md", ".gitlab-ci.yml", "scripts/harbor_onderhoud.py"):
        tekst = (root / pad).read_text()
        assert not [naam for naam in oud if naam in tekst], pad


def test_ci_harbor_cli_pin_hoort_bij_de_versie():
    """De SHA-256-pin is 64 hex-tekens en de bronregel erboven noemt het archief van dezelfde versie.

    Een pin voor een ander bestand of een versie-bump zonder nieuwe pin valt zo op; zonder netwerk.
    """
    ci = Path(__file__).parents[1] / ".gitlab-ci.yml"
    variabelen = yaml.safe_load(ci.read_text())["harbor:onderhoud"]["variables"]
    versie, pin = variabelen["HARBOR_CLI_VERSIE"], variabelen["HARBOR_CLI_SHA256"]
    assert re.fullmatch(r"[0-9a-f]{64}", pin), pin

    regels = ci.read_text().splitlines()
    begin = regels.index("harbor:onderhoud:")
    eind = next(i for i in range(begin + 1, len(regels)) if regels[i] and not regels[i][0].isspace())
    blok = regels[begin:eind]
    i = next(n for n, r in enumerate(blok) if r.strip().startswith("HARBOR_CLI_VERSIE:"))
    commentaar = []
    while i > 0 and blok[i - 1].strip().startswith("#"):
        i -= 1
        commentaar.insert(0, blok[i].strip())
    bron = " ".join(commentaar)
    assert "checksums.txt" in bron and "goharbor/harbor-cli" in bron, bron
    assert f"v{versie}" in bron and f"harbor-cli_{versie}_linux_amd64.tar.gz" in bron, bron


@pytest.mark.parametrize(
    "summary",
    [
        {"summary": {"repo_count": 2}},
        {"summary": {"quota": {"used": {}}}},
        {"summary": {"quota": {"used": {"storage": 1}, "hard": None}}},
        {"summary": None},
        {},
        [],
        None,
    ],
)
def test_quotum_zonder_quota_is_none(monkeypatch, summary):
    monkeypatch.setattr(ho, "harbor", lambda *args: json.dumps(summary))
    assert ho.quotum() is None


@pytest.mark.parametrize(
    "summary",
    [
        {"summary": {"quota": {"used": {"storage": 5}, "hard": {"storage": 10}}}},
        {"quota": {"used": {"storage": 5}, "hard": {"storage": 10}}},
    ],
)
def test_quotum_leest_beide_vormen(monkeypatch, summary):
    monkeypatch.setattr(ho, "harbor", lambda *args: json.dumps(summary))
    assert ho.quotum() == (5, 10)


def test_quotum_lege_uitvoer_is_none(monkeypatch):
    monkeypatch.setattr(ho, "harbor", lambda *args: "")
    assert ho.quotum() is None


@pytest.fixture
def immutability_goed(monkeypatch):
    monkeypatch.setattr(ho, "immutability_regels", lambda: [regel(IMMUTABLE_PATROON)])


def test_status_zonder_quotum_meldt_en_slaagt(monkeypatch, nep_harbor, immutability_goed, capsys):
    monkeypatch.setattr(ho, "quotum", lambda: None)
    assert ho.main(["status"]) == 0
    uit = capsys.readouterr()
    assert "quotum niet leesbaar voor deze robot" in uit.out
    assert "Omgevingen:" in uit.out and "PROBLEEM" not in uit.err


def test_status_zonder_quotum_andere_problemen_blijven(monkeypatch, nep_harbor, capsys):
    monkeypatch.setattr(ho, "quotum", lambda: None)
    monkeypatch.setattr(ho, "immutability_regels", lambda: [])
    assert ho.main(["status"]) == 1
    uit = capsys.readouterr()
    assert "quotum niet leesbaar voor deze robot" in uit.out
    assert "immutability" in uit.err


def test_status_met_quotum(monkeypatch, nep_harbor, immutability_goed, capsys):
    assert ho.main(["status"]) == 0
    assert "Quotum: 10.0 GiB van 100.0 GiB (10%)" in capsys.readouterr().out
    monkeypatch.setattr(ho, "quotum", lambda: (90 * 2**30, 100 * 2**30))
    assert ho.main(["status"]) == 1
    uit = capsys.readouterr()
    assert "Quotum: 90.0 GiB van 100.0 GiB (90%)" in uit.out
    assert "quotum boven 80%" in uit.err


def test_opruimen_uitvoeren_zonder_quotum(monkeypatch, nep_harbor, capsys):
    monkeypatch.delenv("HARBOR_DRYRUN", raising=False)
    monkeypatch.setattr(ho, "quotum", lambda: None)
    assert ho.main(UITVOEREN) == 0
    assert deletes(nep_harbor)
    uit = capsys.readouterr().out
    assert "Verwijderd." in uit and "quotum niet leesbaar voor deze robot" in uit
