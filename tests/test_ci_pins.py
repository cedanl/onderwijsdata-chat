"""CI-tools staan op een vaste versie die Renovate volgt, en uv in CI is uv uit de Dockerfile (#1418, #1419).

Een `pip install uv` zonder versie haalt elke run de nieuwste release binnen, ook in jobs op main die bij schrijftokens
kunnen. Een pin die Renovate niet ziet, veroudert stil; twee uv-versies laten CI iets anders testen dan het image draait.
"""

import json
import re
from fnmatch import fnmatch
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CI_TEKST = (ROOT / ".gitlab-ci.yml").read_text()
CI = yaml.safe_load(CI_TEKST)


def _renovate_ci_regexen() -> list[re.Pattern[str]]:
    """De matchStrings van de customManagers in renovate.json die .gitlab-ci.yml lezen, als Python-regex."""
    config = json.loads((ROOT / "renovate.json").read_text())
    regexen = []
    for manager in config.get("customManagers", []):
        patronen = [p.strip("/") for p in manager.get("managerFilePatterns", [])]
        if not any(re.search(p, ".gitlab-ci.yml") for p in patronen):
            continue
        regexen.extend(re.compile(match.replace("(?<", "(?P<")) for match in manager["matchStrings"])
    return regexen


def _pip_installs() -> list[str]:
    return [regel.strip() for regel in CI_TEKST.splitlines() if "pip install" in regel]


def test_elke_pip_install_in_ci_heeft_een_exacte_versie():
    regels = _pip_installs()
    assert regels, "geen pip install gevonden: klopt de test nog?"
    for regel in regels:
        pakketten = [w.strip("\"'") for w in regel.split("pip install", 1)[1].split() if not w.startswith("-")]
        assert pakketten, regel
        for pakket in pakketten:
            assert "==" in pakket, f"ongepind in .gitlab-ci.yml: {regel}"


def test_elke_ci_pin_wordt_door_renovate_gevolgd():
    regexen = _renovate_ci_regexen()
    assert regexen, "renovate.json heeft geen customManager voor .gitlab-ci.yml"
    gevolgd = {}
    for regex in regexen:
        for m in regex.finditer(CI_TEKST):
            variabele = re.search(r"(\w+):\s*\"[^\"]*\"$", m.group(0))
            assert variabele is not None, f'matchString vangt geen `NAAM: "versie"`-regel: {m.group(0)!r}'
            gevolgd[variabele.group(1)] = m.group("currentValue")
    variabelen = set(re.findall(r"==\$\{(\w+)\}", CI_TEKST))
    assert variabelen, "geen pin via een variabele gevonden"
    for naam in variabelen:
        assert naam in gevolgd, f"{naam} staat niet onder een # renovate:-regel die renovate.json leest"
        assert gevolgd[naam] == str(CI["variables"][naam])


def test_uv_in_ci_is_uv_in_de_dockerfile():
    dockerfile = (ROOT / "Dockerfile").read_text()
    m = re.search(r"ghcr\.io/astral-sh/uv:([0-9][^@\s]*)@sha256:", dockerfile)
    assert m, "Dockerfile pint uv niet meer op ghcr.io/astral-sh/uv:<versie>@sha256"
    assert CI["variables"]["UV_VERSIE"] == m.group(1)


def test_helm_package_komt_uit_dezelfde_component_als_lint_en_publish():
    includes = CI["include"]
    assert not any("local" in i and "helm-package" in i["local"] for i in includes)
    assert not (ROOT / ".gitlab" / "helm-package.yaml").exists()
    versies = {}
    for i in includes:
        m = re.search(r"/components/helm/(helm-(?:lint|package|publish))@([\d.]+)$", i.get("component", ""))
        if m:
            versies.setdefault(m.group(1), set()).add(m.group(2))
    assert set(versies) == {"helm-lint", "helm-package", "helm-publish"}
    assert len(set().union(*versies.values())) == 1, versies


def _renovate_pakketregels(pad: Path = ROOT / "renovate.json") -> list[dict]:
    return json.loads(pad.read_text()).get("packageRules", [])


def _docker_deps_in_ci() -> list[str]:
    return re.findall(r"# renovate: datasource=docker depName=(\S+)", CI_TEKST)


def _digest_pin_uit_voor_custom_regex(regels: list[dict]) -> bool:
    return any(
        "custom.regex" in r.get("matchManagers", [])
        and r.get("pinDigests") is False
        and "docker" in r.get("matchDatasources", ["docker"])
        for r in regels
    )


def test_docker_datasource_in_ci_krijgt_geen_digest_pin_van_renovate():
    """De customManager kan geen digest schrijven: zonder pinDigests=false blijft de dependency op Errored staan."""
    if not _docker_deps_in_ci():
        return
    assert _digest_pin_uit_voor_custom_regex(_renovate_pakketregels()), (
        "datasource=docker in .gitlab-ci.yml, maar renovate.json mist een packageRule met "
        "matchManagers custom.regex en pinDigests false"
    )


def test_zonder_de_regel_faalt_de_digestcontrole():
    zonder = [r for r in _renovate_pakketregels() if r.get("pinDigests") is not False]
    assert not _digest_pin_uit_voor_custom_regex(zonder)
    assert _docker_deps_in_ci(), "geen datasource=docker meer in CI: de test hierboven controleert niets"


_PROMOTIEPINS = [
    "manifests/playground/helmrelease.yaml",
    "manifests/production-otc/helmrelease.yaml",
    "manifests/staging-otc/helmrelease.yaml",
]


def _renovate_blijft_van_de_promotiepins(regels: list[dict]) -> bool:
    """Een uitgeschakelde regel waarvan een matchFileNames-patroon elke pin in manifests/ dekt."""
    return any(
        r.get("enabled") is False
        and all(any(fnmatch(pad, patroon) for patroon in r.get("matchFileNames", [])) for pad in _PROMOTIEPINS)
        for r in regels
    )


def test_renovate_werkt_de_chartpins_in_manifests_niet_bij():
    """Die pins veranderen alleen via een promotie-MR (docs/promoten.md), niet via Renovate (#1472)."""
    assert _renovate_blijft_van_de_promotiepins(_renovate_pakketregels()), (
        "renovate.json mist een packageRule met enabled false en matchFileNames manifests/**/helmrelease.yaml"
    )


def test_zonder_de_regel_faalt_de_promotiepincontrole():
    zonder = [r for r in _renovate_pakketregels() if "matchFileNames" not in r]
    assert not _renovate_blijft_van_de_promotiepins(zonder)
    ontbreekt = [pad for pad in _PROMOTIEPINS if not (ROOT / pad).is_file()]
    assert not ontbreekt, f"verplaatst, pas _PROMOTIEPINS aan: {ontbreekt}"
