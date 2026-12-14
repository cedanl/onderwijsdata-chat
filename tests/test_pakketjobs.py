"""De geplande pakketjobs in .gitlab-ci.yml (#887): de GitHub Actions van de oude pakketrepo's, nu in GitLab.

Een geplande pipeline bouwt en rolt niets uit; elke taak draait alleen in een schema of een handmatige run met haar
eigen variabele. Wat de Actions op main pushten, gaat via scripts/pakketbot.py als MR; bevindingen als issue.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
JOBS = {
    "cbs:laatste-update": "$LAATSTE_UPDATE",
    "catalogus:site": "$CATALOGUS_SITE",
    "cbs:discovery": "$BRONCONTROLE",
    "rio:broncontrole": "$BRONCONTROLE",
}


@pytest.fixture(scope="module")
def ci() -> dict:
    return yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())


def _script(job: dict) -> str:
    return "\n".join(job["script"])


@pytest.mark.parametrize(("naam", "variabele"), JOBS.items())
def test_elke_pakketjob_draait_alleen_gepland_of_met_de_hand_met_zijn_variabele(ci, naam, variabele):
    voorwaarden = [r["if"] for r in ci[naam]["rules"]]
    assert len(voorwaarden) == 2
    for voorwaarde in voorwaarden:
        assert f'{variabele} == "1"' in voorwaarde
        assert '$CI_PIPELINE_SOURCE == "schedule"' in voorwaarde or '$CI_PIPELINE_SOURCE == "web"' in voorwaarde


@pytest.mark.parametrize("naam", JOBS)
def test_elke_pakketjob_controleert_eerst_het_token(ci, naam):
    assert ci[naam]["script"][0] == "uv run python scripts/pakketbot.py controleer"


def test_het_token_staat_nergens_in_de_yaml_behalve_als_naam():
    tekst = (ROOT / ".gitlab-ci.yml").read_text()
    assert "PAKKETBOT_TOKEN" in tekst
    assert "$PAKKETBOT_TOKEN" not in tekst and "${PAKKETBOT_TOKEN}" not in tekst


def test_de_mr_jobs_hebben_git_en_lopen_nooit_tegelijk(ci):
    basis = ci[".pakketbot-mr"]
    assert basis["resource_group"] == "pakketcatalogus"
    assert any("install" in regel and "git" in regel for regel in basis["before_script"])
    assert "uv sync --frozen" in basis["before_script"]
    for naam in ("cbs:laatste-update", "catalogus:site"):
        assert ci[naam]["extends"] == ".pakketbot-mr"


def test_de_gitdiagnose_staat_standaard_uit_en_toont_geen_variabelen(ci):
    """De diagnose van #1387 draait alleen met PAKKETBOT_DIAGNOSE=1, na uv sync en voor controleer; geen job van de
    bot zet env, printenv of set -x in de log."""
    regels = ci[".pakketbot-mr"]["before_script"]
    (diagnose,) = [r for r in regels if "pakketbot.py diagnose" in r]
    assert diagnose.startswith('if [ "${PAKKETBOT_DIAGNOSE:-0}" = "1" ]; then ')
    assert regels.index(diagnose) > regels.index("uv sync --frozen")
    for naam in (".pakketbot-mr", *JOBS):
        for regel in [*ci[naam].get("before_script", []), *ci[naam].get("script", [])]:
            woorden = regel.replace(";", " ").split()
            assert "env" not in woorden and "printenv" not in woorden and "set -x" not in regel


def test_de_pytest_job_heeft_git_voor_de_tests_van_de_bot(ci):
    """tests/test_pakketbot.py commit en pusht echt, naar een lokale bare remote; zonder git falen die tests."""
    assert any("install" in regel and " git " in f"{regel} " for regel in ci[".pytest-basis"]["before_script"])
    assert ci["pytest"]["extends"] == ci["pytest:2"]["extends"] == ".pytest-basis"


def test_de_poort_wacht_op_beide_delen_van_de_suite(ci):
    """De suite loopt in twee CI-jobs (OOMKilled bij één proces, #1303); docker:docker-build mag niet starten voordat
    beide klaar zijn, en de dekking op main wordt pas na het samenvoegen bewaakt."""
    needs = [n if isinstance(n, str) else n["job"] for n in ci["docker:docker-build"]["needs"]]
    assert {"pytest", "pytest:2", "coverage:combine"} <= set(needs)
    optioneel = [
        n for n in ci["docker:docker-build"]["needs"] if not isinstance(n, str) and n["job"] == "coverage:combine"
    ]
    assert optioneel and optioneel[0]["optional"] is True
    assert set(ci["coverage:combine"]["needs"]) == {"pytest", "pytest:2"}


def test_de_wekelijkse_laatste_update_doorloopt_de_hele_keten_voor_de_mr(ci):
    """Uit de pakketrepo (review F2): pas na afleiding, validatie, publicatie en tests komt er iets op main."""
    script = _script(ci["cbs:laatste-update"])
    stappen = [
        "scripts/update_laatste_update.py",
        "catalogus/cbs/verrijk_catalogus.py",
        "catalogus/cbs/verrijk_tableinfo.py",
        "catalogus/cbs/bouw_artefact.py",
        "pytest",
        "scripts/pakketbot.py mr",
    ]
    posities = [script.index(s) for s in stappen]
    assert posities == sorted(posities)
    for pad in (
        "packages/onderwijsbronnen/data/02-prepared",
        "packages/onderwijsbronnen/src/onderwijsbronnen/cbs/catalogusdata",
        "packages/onderwijsbronnen/docs/cbs/catalogus_manifest.json",
    ):
        assert pad in script


def test_de_site_job_publiceert_via_bouwartefact_en_kopieert_niet_zelf(ci):
    script = _script(ci["catalogus:site"])
    assert "catalogus/cbs/bouw_artefact.py" in script and "catalogus/rio/exporteer_site.py" in script
    assert "scripts/catalogussite.py" in script
    assert "cp " not in script
    assert "packages/onderwijsbronnen/docs/cbs" in script and "packages/onderwijsbronnen/docs/rio" in script


def test_discovery_bewaart_het_rapport_en_meldt_via_een_issue(ci):
    job = ci["cbs:discovery"]
    assert "catalogus/cbs/discovery_diff.py" in _script(job) and "meld-discovery" in _script(job)
    assert job["artifacts"]["paths"] == ["packages/onderwijsbronnen/data/03-output/cbs_discovery.json"]


def test_de_broncontrole_houdt_het_manifest_van_de_vorige_controle_in_de_cache(ci):
    job = ci["rio:broncontrole"]
    manifest = "packages/onderwijsbronnen/catalogus/rio/bronmanifest.json"
    assert any(manifest in c["paths"] for c in job["cache"])
    assert all(c.get("when", "on_success") == "on_success" for c in job["cache"])
    script = _script(job)
    assert "--schrijf" in script and '--code "$code"' in script and "|| code=$?" in script


def test_de_oude_github_workflows_staan_niet_meer_in_de_pakketten():
    """GitHub voert alleen root-workflows uit: in packages/ waren ze dood en dubbel met deze jobs."""
    assert not list((ROOT / "packages").glob("*/.github"))


def test_de_helmjobs_loggen_alleen_in_bij_harbor(ci):
    """De SDP-helmcomponenten loggen via .helm_login ook in op $CI_REGISTRY, dat dit project niet heeft; die
    login liep in een time-out en maakte helm:lint en helm:publish rood (#1030). Onze .helm_login overschrijft die."""
    script = _script(ci[".helm_login"])
    assert "$HARBOR_HOST" in script
    assert "CI_REGISTRY" not in script


def test_de_uv_cache_van_de_pakketjobs_staat_buiten_de_pakketbron(ci):
    """cbs:laatste-update draait de pakkettests, en test_release bouwt met `uv build` vanuit packages/onderwijsbronnen.
    Een relatieve UV_CACHE_DIR kwam daar terecht en ging de sdist in, waarna de build faalde (#974)."""
    for naam in (".bronnen-python", ".pytest-basis"):
        assert ci[naam]["variables"]["UV_CACHE_DIR"] == "$CI_PROJECT_DIR/.uv-cache"
