"""`docker-compose.yml` voor een installatie buiten SDP (#1707): de structuur, zonder Docker.

CI heeft geen Docker; deze test leest de YAML en controleert wat `docker compose config` niet afdwingt: alleen de proxy
publiceert een poort, de database zit alleen op het interne netwerk, healthchecks, vaste images en verplichte geheimen.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "docker-compose.yml"
OVERRIDE_VOORBEELD = ROOT / "docker-compose.override.example.yml"
CADDYFILE = ROOT / "deploy/compose/Caddyfile"
VAR = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)(?::?[-?][^}]*)?\}")


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _netwerken(dienst: dict) -> list[str]:
    netten = dienst.get("networks", [])
    return list(netten) if isinstance(netten, dict) else netten


def _healthcheck_tekst(dienst: dict) -> str:
    test = dienst["healthcheck"]["test"]
    return " ".join(test) if isinstance(test, list) else test


def test_drie_diensten_die_zelf_herstarten():
    diensten = _compose()["services"]
    assert set(diensten) == {"app", "db", "proxy"}
    for naam, dienst in diensten.items():
        assert dienst.get("restart") in ("unless-stopped", "always"), naam


def test_alleen_de_proxy_publiceert_een_poort():
    diensten = _compose()["services"]
    assert "ports" not in diensten["app"] and "expose" not in diensten["app"]
    assert "ports" not in diensten["db"]
    assert diensten["proxy"]["ports"]


def _bytes(maat: str) -> int:
    """`1Gi` (Kubernetes) en `1g` (tmpfs) in bytes; beide rekenen in machten van 1024."""
    m = re.fullmatch(r"(\d+)([kKmMgG]?)i?", maat)
    assert m, maat
    getal, eenheid = m.groups()
    return int(getal) * 1024 ** ("kmg".index(eenheid.lower()) + 1) if eenheid else int(getal)


def _tmpfs(dienst: dict) -> dict[str, list[str]]:
    """`/tmp:size=1g,noexec` → {"/tmp": ["size=1g", "noexec"]}."""
    regels = dienst.get("tmpfs", [])
    regels = [regels] if isinstance(regels, str) else regels
    return {pad: opties.split(",") if opties else [] for pad, _, opties in (r.partition(":") for r in regels)}


def test_app_gehard_zoals_de_chart():
    """De Pod-laag rond run_analysis (docs/sandbox-isolatie.md) geldt ook in compose: een script dat uit de Python-lagen
    ontsnapt, kan de servercode niet herschrijven, geen capability gebruiken en geen setuid-programma.

    De waarden komen uit de securityContext van de chart, zodat compose en chart niet uit elkaar lopen."""
    app = _compose()["services"]["app"]
    waarden = yaml.safe_load((ROOT / "charts/onderwijsdata-chat/values.yaml").read_text(encoding="utf-8"))
    chart = waarden["securityContext"]

    assert chart["readOnlyRootFilesystem"] is True and app.get("read_only") is True
    assert chart["capabilities"]["drop"] == ["ALL"] and app.get("cap_drop") == ["ALL"]
    assert "cap_add" not in app and not app.get("privileged"), "geen capabilities terug, geen privileged"
    opties = app.get("security_opt", [])
    assert chart["allowPrivilegeEscalation"] is False and "no-new-privileges:true" in opties
    # seccomp: Docker legt zelf zijn standaardprofiel op (zoals RuntimeDefault in de chart); niemand zet het uit.
    assert chart["seccompProfile"]["type"] == "RuntimeDefault"
    assert not any(o.startswith("seccomp") for o in opties), opties
    assert app.get("user") == f"{chart['runAsUser']}:{chart['runAsGroup']}", (
        "niet-root, dezelfde gebruiker als de chart"
    )

    # Schrijven kan de app alleen waar de chart een emptyDir koppelt (/tmp, de werkmappen van run_analysis), even groot.
    deployment = (ROOT / "charts/onderwijsdata-chat/templates/deployment.yaml").read_text(encoding="utf-8")
    tmpfs = _tmpfs(app)
    assert set(tmpfs) == set(re.findall(r"mountPath:\s*(\S+)", deployment)) == {"/tmp"}
    grootte = [o.removeprefix("size=") for o in tmpfs["/tmp"] if o.startswith("size=")]
    assert grootte and _bytes(grootte[0]) == _bytes(waarden["tmp"]["sizeLimit"]), tmpfs
    assert {"noexec", "nosuid", "nodev"} <= set(tmpfs["/tmp"]), "in /tmp staan bestanden, geen programma's"
    assert "volumes" not in app, "een schrijfbaar volume op de app maakt read_only ongedaan"


def test_netwerken_db_alleen_intern_proxy_op_beide():
    compose = _compose()
    diensten, netten = compose["services"], compose["networks"]
    intern = {n for n, cfg in netten.items() if (cfg or {}).get("internal") is True}
    assert intern, "geen netwerk met internal: true"
    assert set(_netwerken(diensten["db"])) <= intern
    proxy = set(_netwerken(diensten["proxy"]))
    assert proxy & intern and proxy - intern, "de proxy zit op het interne en op een extern netwerk"
    app = set(_netwerken(diensten["app"]))
    assert app & intern & proxy, "de app deelt een intern netwerk met de proxy"
    # De app haalt data bij CBS, DUO en RIO en roept het taalmodel aan: dat vraagt een uitgaand netwerk. Op dat netwerk
    # zit verder niemand, en de app publiceert er geen poort op.
    for net in app - intern:
        leden = [n for n, d in diensten.items() if net in _netwerken(d)]
        assert leden == ["app"], f"{net}: alleen de app hoort op het uitgaande netwerk, niet {leden}"


def test_app_healthcheck_op_health_zonder_curl():
    app = _compose()["services"]["app"]
    tekst = _healthcheck_tekst(app)
    assert "/health" in tekst and "8000" in tekst
    assert "curl" not in tekst, "het image heeft geen curl"
    db = _compose()["services"]["db"]
    assert "pg_isready" in _healthcheck_tekst(db)
    assert "healthcheck" in _compose()["services"]["proxy"]


def test_app_wacht_op_een_gezonde_database_en_de_proxy_op_de_app():
    diensten = _compose()["services"]
    assert diensten["app"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert diensten["proxy"]["depends_on"]["app"]["condition"] == "service_healthy"


def test_images_vast_en_nooit_latest():
    diensten = _compose()["services"]
    assert re.fullmatch(r"\$\{IMAGE:-[^}]+\}:\$\{IMAGE_TAG:\?[^}]+\}", diensten["app"]["image"]), diensten["app"][
        "image"
    ]
    for naam in ("db", "proxy"):
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", diensten[naam]["image"]), naam
    assert "postgres:17" in diensten["db"]["image"]
    assert "caddy:" in diensten["proxy"]["image"]
    assert "latest" not in COMPOSE.read_text(encoding="utf-8")


def test_geheimen_verplicht_en_productie_als_omgeving():
    tekst = COMPOSE.read_text(encoding="utf-8")
    for naam in ("CHAT_SECRET", "POSTGRES_PASSWORD", "IMAGE_TAG"):
        assert re.search(rf"\$\{{{naam}:\?[^}}]+\}}", tekst), f"{naam} hoort verplicht: ${{{naam}:?…}}"
    omgeving = _compose()["services"]["app"]["environment"]
    assert omgeving["APP_ENV"] == "${APP_ENV:-production}"
    assert omgeving["POSTGRES_URI"].startswith("postgresql://") and "@db:5432/" in omgeving["POSTGRES_URI"]


def test_elke_composevariabele_staat_in_env_example():
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    for naam in sorted(set(VAR.findall(COMPOSE.read_text(encoding="utf-8")))):
        assert re.search(rf"^#?\s?{naam}=", env, re.MULTILINE), (
            f"{naam} uit docker-compose.yml ontbreekt in .env.example"
        )


def test_proxy_stuurt_door_naar_de_app():
    proxy = _compose()["services"]["proxy"]
    assert any("deploy/compose/Caddyfile" in v for v in proxy["volumes"])
    caddy = CADDYFILE.read_text(encoding="utf-8")
    assert "reverse_proxy app:8000" in caddy


def test_override_genegeerd_en_voorbeeld_geldig():
    regels = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "docker-compose.override.yml" in regels
    voorbeeld = yaml.safe_load(OVERRIDE_VOORBEELD.read_text(encoding="utf-8"))
    assert set(voorbeeld["services"]) <= {"app", "db", "proxy"}


def test_docs_beschrijven_de_composeroute():
    hosting = (ROOT / "docs/hosting.md").read_text(encoding="utf-8")
    for tekst in ("docker compose up", "docker-compose.override.yml", "cp .env.example .env", "IMAGE_TAG", "/health"):
        assert tekst in hosting, tekst
    assert "docker compose" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docker compose" in (ROOT / "docs/aan-de-slag.md").read_text(encoding="utf-8")
    assert "`.env.example` bevat alle variabelen" in (ROOT / "docs/configuratie/index.md").read_text(encoding="utf-8")
    assert (ROOT / "changelog.d/1707-docker-compose.md").is_file()
