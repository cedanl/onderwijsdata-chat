"""Wat elke omgeving uit manifests/ nodig heeft om te draaien zoals test (#421).

Productie stond in geen audit; daar ontbrak de middleware waar de ingress naar
verwijst, en draaiden drie pods met staat in het geheugen.
"""

import os
import re
from pathlib import Path

import pytest
import yaml

from core.config import prompt_library_adres

_ROOT = Path(__file__).resolve().parent.parent
_CHART = yaml.safe_load((_ROOT / "charts/onderwijsdata-chat/values.yaml").read_text())
_OMGEVINGEN = sorted(p.parent for p in _ROOT.glob("manifests/*/values.yaml"))
_MIDDLEWARE = "traefik.ingress.kubernetes.io/router.middlewares"


def _values(omgeving: Path) -> dict:
    return yaml.safe_load((omgeving / "values.yaml").read_text())


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_middleware_van_de_ingress_wordt_meegeleverd(omgeving):
    # Helm voegt de annotaties van chart en omgeving samen; null haalt er een weg.
    annotaties = {
        **_CHART["ingress"]["web"]["annotations"],
        **(_values(omgeving)["ingress"]["web"].get("annotations") or {}),
    }
    resources = yaml.safe_load((omgeving / "kustomization.yaml").read_text())["resources"]
    if annotaties.get(_MIDDLEWARE):
        assert "middleware.yaml" in resources


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_een_pod_zolang_de_staat_in_het_geheugen_leeft(omgeving):
    # tools/store.py en de rate limiters zijn per pod: een tweede pod kent de tabel
    # achter een CSV-download niet. Eén pod is het besluit voor de eerste productie (ADR-011, #677); opschalen is #984.
    values = _values(omgeving)
    assert values.get("replicaCount", _CHART["replicaCount"]) == 1
    # Geen HPA-knop: de chart had `autoscaling.enabled` zonder HPA-template; aan liet hij alleen `replicas` weg.
    assert "autoscaling" not in values
    assert "autoscaling" not in _CHART


def test_app_url_van_test_is_de_testapp():
    """`vervolg` in een /mcp-resultaat wijst naar APP_URL; zonder zet staat dat op playground (#941)."""
    values = _values(_ROOT / "manifests" / "test")
    env = {e["name"]: e.get("value") for e in values["env"]}
    host = values["ingress"]["web"]["hosts"][0]["host"]
    assert env["APP_URL"] == f"https://{host}"


def test_playground_zet_mcp_aan_en_app_url_op_de_playgroundapp():
    """/mcp op playground (#1709): de sleutels komen optioneel uit het eigen secret `onderwijsdata-chat-mcp`, en
    `vervolg` wijst naar de playground-app zelf."""
    values = _values(_ROOT / "manifests" / "playground")
    env = {e["name"]: e for e in values["env"]}
    host = values["ingress"]["web"]["hosts"][0]["host"]
    assert env["APP_URL"]["value"] == f"https://{host}"
    assert env["CORS_ORIGINS"]["value"] == f"https://{host}"
    ref = env["MCP_API_KEYS"]["valueFrom"]["secretKeyRef"]
    assert ref == {"name": "onderwijsdata-chat-mcp", "key": "MCP_API_KEYS", "optional": True}


# De verwijzing naar de Prompt Library staat aan op test en playground; de andere omgevingen laten haar leeg, zoals
# het chart.
_PROMPT_LIBRARY = {
    "test": "https://prompt-library.test.sdp.surf.nl",
    "playground": "https://prompt-library.playground.sdp.surf.nl",
}


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_prompt_library_alleen_op_test_en_playground(omgeving):
    env = {e["name"]: e.get("value") for e in _values(omgeving).get("env") or []}
    verwacht = _PROMPT_LIBRARY.get(omgeving.name)
    assert env.get("PROMPT_LIBRARY_BASE_URL") == verwacht
    if verwacht:
        # Een ongeldige waarde laat de app niet starten: de validatie van de app moet haar ongewijzigd accepteren.
        assert prompt_library_adres(verwacht) == verwacht


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_alleen_test_stelt_demo_vrij_van_de_berichtlimiet(omgeving):
    """`demo` is alleen op test vrijgesteld van de berichtlimiet van de chat (#1365); de andere omgevingen noemen de
    variabele niet."""
    env = {e["name"]: e.get("value") for e in _values(omgeving).get("env") or []}
    if omgeving.name == "test":
        assert env.get("CHAT_RATE_LIMIT_VRIJGESTELD") == "demo"
    else:
        assert "CHAT_RATE_LIMIT_VRIJGESTELD" not in (omgeving / "values.yaml").read_text()


def test_playground_heeft_een_ruimer_budget_en_langere_wachttijden_zonder_vrijstelling():
    """Playground: 3 mln per dag en 30 mln per maand, 120 s op een runplaats en 45 s op een sandboxplaats (#1458,
    #1460); geen account is er vrijgesteld van budget of berichtlimiet."""
    omgeving = _ROOT / "manifests/playground"
    env = {e["name"]: e.get("value") for e in _values(omgeving).get("env") or []}
    assert env["TOKENBUDGET_DAG"] == "3000000"
    assert env["TOKENBUDGET_MAAND"] == "30000000"
    assert env["RUN_QUEUE_TIMEOUT_S"] == "120"
    assert env["SANDBOX_QUEUE_TIMEOUT_S"] == "45"
    assert "VRIJGESTELD" not in (omgeving / "values.yaml").read_text()


# ── Opschoning na de bewaartermijn (#485): CronJob in de chart, per omgeving aan of uit ──

# De opschoning draait op test, playground en de OTC-omgevingen (#674): de bewaartermijn van docs/privacy.md geldt
# daar ook. Development en de vervallen map production doen niet mee.
_OPSCHONEN_AAN = {"test", "playground", "staging-otc", "production-otc"}
_QUOTUM_CPU_MILLI = 1000  # ResourceQuota limits.cpu van de namespace op test en playground


def _milli(cpu: str) -> int:
    return int(cpu[:-1]) if cpu.endswith("m") else int(float(cpu) * 1000)


def test_de_chart_schoont_standaard_niet_op():
    assert _CHART["opschonen"]["enabled"] is False
    assert _CHART["opschonen"]["droog"] is False


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_opschonen_alleen_op_de_omgevingen_met_een_bewaartermijn(omgeving):
    aan = (_values(omgeving).get("opschonen") or {}).get("enabled", _CHART["opschonen"]["enabled"])
    assert aan is (omgeving.name in _OPSCHONEN_AAN)


def test_privacy_md_noemt_de_omgevingen_waar_de_opschoning_aanstaat():
    """docs/privacy.md zei "niet op productie" toen de OTC-omgevingen haar al aan hadden (#1119): de omgevingen in de
    alinea over de bewaartermijn zijn precies die met `opschonen.enabled` in hun manifests."""
    aan = {
        omgeving.name
        for omgeving in _OMGEVINGEN
        if (_values(omgeving).get("opschonen") or {}).get("enabled", _CHART["opschonen"]["enabled"])
    }
    privacy = (_ROOT / "docs/privacy.md").read_text()
    alinea = next(a for a in privacy.split("\n\n") if a.startswith("Bewaartermijn"))
    alinea = " ".join(alinea.split())
    assert "niet op productie" not in privacy
    assert aan == _OPSCHONEN_AAN
    for naam in aan:
        assert f"`{naam}`" in alinea
    for naam in {omgeving.name for omgeving in _OMGEVINGEN} - aan:
        assert f"`{naam}`" not in alinea.split("`opschonen.enabled`")[0]


@pytest.mark.parametrize("omgeving", sorted(_OPSCHONEN_AAN))
def test_opschonen_past_in_het_quotum_en_heeft_postgres(omgeving):
    """De CronJob-pod draait naast de app; samen mogen ze niet boven limits.cpu uit, anders start hij nooit."""
    values = _values(_ROOT / "manifests" / omgeving)
    app = _milli(values["resources"]["limits"]["cpu"])
    opschonen = _milli(_CHART["opschonen"]["resources"]["limits"]["cpu"])
    assert app + opschonen <= _QUOTUM_CPU_MILLI
    assert "POSTGRES_URI" in {e["name"] for e in values["env"]}


def _helm(*args: str) -> str:
    import os
    import shutil
    import subprocess

    if not shutil.which("helm"):
        # Lokaal een skip; in CI zou een image zonder helm de chart-tests stil overslaan (#768).
        if os.environ.get("CI"):
            pytest.fail("helm ontbreekt in CI: de chart-tests (#675) mogen daar niet worden overgeslagen")
        pytest.skip("helm niet geïnstalleerd")
    return subprocess.run(["helm", *args], capture_output=True, text=True, check=True).stdout


def test_cronjob_draait_de_opschoning_zonder_andere_geheimen_en_buiten_de_service():
    documenten = [
        d
        for d in yaml.safe_load_all(
            _helm(
                "template",
                "onderwijsdata-chat",
                str(_ROOT / "charts/onderwijsdata-chat"),
                "-f",
                str(_ROOT / "manifests/base/values-base.yaml"),
                "-f",
                str(_ROOT / "manifests/test/values.yaml"),
            )
        )
        if d
    ]
    cronjob = next(d for d in documenten if d["kind"] == "CronJob")
    service = next(d for d in documenten if d["kind"] == "Service")
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]
    container = pod["spec"]["containers"][0]
    assert container["command"][-2:] == ["-m", "persistence.opschonen"]
    assert "args" not in container  # niet droog: echt opschonen
    assert [e["name"] for e in container["env"]] == ["POSTGRES_URI"]
    assert pod["spec"]["automountServiceAccountToken"] is False
    selector = service["spec"]["selector"]
    assert any(pod["metadata"]["labels"].get(k) != v for k, v in selector.items())
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"


def test_cronjob_weigert_zonder_postgres():
    import subprocess

    with pytest.raises(subprocess.CalledProcessError) as fout:
        _helm("template", "x", str(_ROOT / "charts/onderwijsdata-chat"), "--set", "opschonen.enabled=true")
    assert "POSTGRES_URI" in fout.value.stderr


# ── Chart-hardening (#675) ──


def _gerenderd(omgeving: str) -> list[dict]:
    uitvoer = _helm(
        "template",
        "onderwijsdata-chat",
        str(_ROOT / "charts/onderwijsdata-chat"),
        "-f",
        str(_ROOT / "manifests/base/values-base.yaml"),
        "-f",
        str(_ROOT / f"manifests/{omgeving}/values.yaml"),
    )
    return [d for d in yaml.safe_load_all(uitvoer) if d]


def _pods(documenten: list[dict]) -> list[dict]:
    deployment = next(d for d in documenten if d["kind"] == "Deployment")
    cronjob = next(d for d in documenten if d["kind"] == "CronJob")
    return [deployment["spec"]["template"]["spec"], cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]]


@pytest.mark.parametrize("omgeving", ["test", "playground"])
def test_readiness_kijkt_naar_de_database_en_liveness_is_geduldig(omgeving):
    pod = _pods(_gerenderd(omgeving))[0]
    container = pod["containers"][0]
    assert container["readinessProbe"]["httpGet"]["path"] == "/ready"
    assert container["livenessProbe"]["httpGet"]["path"] == "/health"
    assert container["livenessProbe"]["timeoutSeconds"] >= 5
    assert container["startupProbe"]["httpGet"]["path"] == "/health"
    assert pod["terminationGracePeriodSeconds"] > 45  # ruimer dan --timeout-graceful-shutdown


@pytest.mark.parametrize("omgeving", ["test", "playground"])
def test_alleen_tmp_is_beschrijfbaar(omgeving):
    for pod in _pods(_gerenderd(omgeving)):
        container = pod["containers"][0]
        assert container["securityContext"]["readOnlyRootFilesystem"] is True
        assert {"name": "tmp", "mountPath": "/tmp"} in container["volumeMounts"]
        assert any(v["name"] == "tmp" and "emptyDir" in v for v in pod["volumes"])


def test_geen_serviceaccount_token_en_geen_nepsleutels_in_de_chart():
    documenten = _gerenderd("test")
    account = next(d for d in documenten if d["kind"] == "ServiceAccount")
    assert account["automountServiceAccountToken"] is False
    assert not [e for e in _CHART["env"] if e["name"].endswith("_API_KEY")]


def _uvicorn_termijn() -> int:
    cmd = (_ROOT / "Dockerfile").read_text().split("CMD ")[-1]
    argumenten = yaml.safe_load(cmd)
    return int(argumenten[argumenten.index("--timeout-graceful-shutdown") + 1])


def test_uvicorn_stopt_binnen_de_termijn_van_kubernetes():
    assert _uvicorn_termijn() < _CHART["terminationGracePeriodSeconds"]


@pytest.mark.parametrize("omgeving", [p.name for p in _OMGEVINGEN])
def test_elke_omgeving_rendert_een_pod_zonder_hpa(omgeving):
    """Wat Flux uitrolt, niet alleen wat de values zeggen (#677): één replica, geen HPA en geen PDB.

    Een PDB met één pod blokkeert een node-drain (minAvailable 1) of beschermt niets (maxUnavailable 1).
    """
    documenten = _gerenderd(omgeving)
    soorten = {d["kind"] for d in documenten}
    assert not soorten & {"HorizontalPodAutoscaler", "PodDisruptionBudget"}
    deployment = next(d for d in documenten if d["kind"] == "Deployment")
    assert deployment["spec"]["replicas"] == 1


@pytest.mark.parametrize("omgeving", [p.name for p in _OMGEVINGEN])
def test_stoppen_wacht_eerst_tot_de_ingress_de_pod_loslaat(omgeving):
    """preStop vóór SIGTERM (#677): Kubernetes haalt de pod uit de endpoints terwijl de container nog luistert.

    Zonder die pauze stopt uvicorn met luisteren terwijl Traefik nog verkeer naar de pod stuurt (bij RollingUpdate een
    korte reeks 502's). De pauze, de 45 s van uvicorn en wat uitloop passen samen binnen de termijn.
    """
    deployment = next(d for d in _gerenderd(omgeving) if d["kind"] == "Deployment")
    pod = deployment["spec"]["template"]["spec"]
    commando = pod["containers"][0]["lifecycle"]["preStop"]["exec"]["command"]
    assert commando[0] == "sleep"
    pauze = int(commando[1])
    assert 0 < pauze <= 15
    assert pauze + _uvicorn_termijn() < pod["terminationGracePeriodSeconds"]


# ── Voorbereid op meer pods (ADR-012): sticky cookie en PDB, allebei standaard uit ──

_STICKY = "traefik.ingress.kubernetes.io/service.sticky.cookie"


def _chart(*sets: str) -> list[dict]:
    argumenten = [a for s in sets for a in ("--set", s)]
    uitvoer = _helm("template", "onderwijsdata-chat", str(_ROOT / "charts/onderwijsdata-chat"), *argumenten)
    return [d for d in yaml.safe_load_all(uitvoer) if d]


def _service(documenten: list[dict]) -> dict:
    return next(d for d in documenten if d["kind"] == "Service")


def test_sticky_cookie_zet_de_traefik_annotaties_op_de_service():
    annotaties = _service(_chart("sticky.cookie.enabled=true"))["metadata"]["annotations"]
    assert annotaties == {
        _STICKY: "true",
        f"{_STICKY}.name": "odc_affinity",
        f"{_STICKY}.secure": "true",
        f"{_STICKY}.httponly": "true",
        f"{_STICKY}.samesite": "lax",
    }


def test_zonder_sticky_cookie_heeft_de_service_geen_annotaties():
    assert "annotations" not in _service(_chart())["metadata"]


@pytest.mark.parametrize("omgeving", [p.name for p in _OMGEVINGEN])
def test_geen_omgeving_zet_de_sticky_cookie_aan(omgeving):
    annotaties = _service(_gerenderd(omgeving))["metadata"].get("annotations") or {}
    assert not [k for k in annotaties if "sticky" in k]


def test_pdb_met_twee_pods_houdt_er_een_beschikbaar():
    documenten = _chart("replicaCount=2", "podDisruptionBudget.enabled=true")
    pdb = next(d for d in documenten if d["kind"] == "PodDisruptionBudget")
    assert pdb["spec"]["minAvailable"] == 1
    assert pdb["spec"]["selector"]["matchLabels"] == _service(documenten)["spec"]["selector"]


@pytest.mark.parametrize("sets", [(), ("podDisruptionBudget.enabled=true",), ("replicaCount=2",)])
def test_geen_pdb_met_een_pod_of_standaard(sets):
    # Een PDB met minAvailable 1 op één pod blokkeert elke node-drain.
    assert "PodDisruptionBudget" not in {d["kind"] for d in _chart(*sets)}


def test_zonder_helm_faalt_ci_en_slaat_lokaal_over(monkeypatch):
    """Een CI-image zonder helm mag de chart-tests niet stil overslaan (#768); lokaal blijft het een skip."""
    monkeypatch.setattr("shutil.which", lambda _naam: None)

    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception, match="helm ontbreekt in CI"):
        _helm("version")

    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception, match="helm niet geïnstalleerd"):
        _helm("version")


# ── Het sjabloon voor de secret noemt wat de omgeving leest (#856) ──

_SECRET = "onderwijsdata-chat-secrets"


def _secretsleutels(omgeving: Path) -> set[str]:
    """De sleutels die values.yaml met secretKeyRef uit onderwijsdata-chat-secrets leest."""
    return {
        ref["key"]
        for var in _values(omgeving).get("env") or []
        if (ref := (var.get("valueFrom") or {}).get("secretKeyRef")) and ref.get("name") == _SECRET
    }


@pytest.mark.parametrize(
    "omgeving", [p.parent for p in sorted(_ROOT.glob("manifests/*/secret.yaml.example"))], ids=lambda p: p.name
)
def test_secret_sjabloon_noemt_de_sleutels_die_values_lezen(omgeving):
    # Alleen het sjabloon met placeholders; de versleutelde secret.yaml blijft dicht.
    sjabloon = yaml.safe_load((omgeving / "secret.yaml.example").read_text())
    assert sjabloon["metadata"]["name"] == _SECRET
    assert set(sjabloon["stringData"]) == _secretsleutels(omgeving)
    assert set(sjabloon["stringData"].values()) == {"..."}


def test_playground_heeft_hetzelfde_geheugen_als_test():
    playground = _values(_ROOT / "manifests" / "playground")
    test = _values(_ROOT / "manifests" / "test")
    assert playground["resources"]["limits"]["memory"] == "3Gi"
    assert playground["resources"]["limits"]["memory"] == test["resources"]["limits"]["memory"]
    assert playground["resources"]["requests"]["memory"] == "512Mi"
    assert playground["strategy"]["type"] == "Recreate"


# ── GlitchTip: alleen een verwijzing naar de secret, nooit een DSN (#1699) ──

# Zoals `git grep -nE 'https://[^ ]*@[^ ]*glitchtip'`, tot het einde van het adres, zodat de host te zien is.
_DSN = re.compile(r"https://[^\s\"'`]*@[^\s\"'`]*glitchtip[^\s\"'`]*")
_NIET_DOORZOEKEN = {".git", ".venv", "node_modules", "dist", "__pycache__", ".factory", ".pytest_cache", ".ruff_cache"}


# Playground leest de DSN uit een eigen secret buiten git (#1700): `onderwijsdata-chat-secrets` beheert Flux uit git
# en zet een met kubectl toegevoegde sleutel terug, net als bij `onderwijsdata-chat-mcp` (#941).
_GLITCHTIP_SECRET = {"playground": "onderwijsdata-chat-glitchtip"}


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_glitchtip_dsn_alleen_als_optionele_verwijzing_naar_de_secret(omgeving):
    # Zonder de sleutel in het secret start de pod zoals nu (optional); een `value:` zou de DSN in git zetten.
    naam = _GLITCHTIP_SECRET.get(omgeving.name, _SECRET)
    for var in _values(omgeving).get("env") or []:
        if var["name"] == "GLITCHTIP_DSN":
            assert "value" not in var
            assert var["valueFrom"] == {
                "secretKeyRef": {"name": naam, "key": "GLITCHTIP_DSN", "optional": True},
            }


def test_playground_leest_glitchtip_dsn_uit_een_eigen_secret():
    env = [var for var in _values(_ROOT / "manifests" / "playground")["env"] if var["name"] == "GLITCHTIP_DSN"]
    assert env == [
        {
            "name": "GLITCHTIP_DSN",
            "valueFrom": {
                "secretKeyRef": {"name": "onderwijsdata-chat-glitchtip", "key": "GLITCHTIP_DSN", "optional": True},
            },
        }
    ]
    # Het eigen secret staat niet in git: de sleutel hoort dus niet in het SOPS-secret van playground.
    assert "GLITCHTIP_DSN" not in _secretsleutels(_ROOT / "manifests" / "playground")


def test_test_leest_glitchtip_dsn_uit_de_secret():
    assert "GLITCHTIP_DSN" in _secretsleutels(_ROOT / "manifests" / "test")
    sjabloon = yaml.safe_load((_ROOT / "manifests" / "test" / "secret.yaml.example").read_text())
    assert sjabloon["stringData"]["GLITCHTIP_DSN"] == "..."


def test_geen_glitchtip_dsn_in_de_repo():
    """Alleen de nep-DSN van de tests (host `glitchtip.invalid`) mag er staan."""
    gevonden = []
    for map_, mappen, bestanden in os.walk(_ROOT):
        mappen[:] = [m for m in mappen if m not in _NIET_DOORZOEKEN]
        for naam in bestanden:
            pad = Path(map_, naam)
            try:
                tekst = pad.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            gevonden += [
                f"{pad.relative_to(_ROOT)}: {m.group()}" for m in _DSN.finditer(tekst) if ".invalid" not in m.group()
            ]
    assert gevonden == []


# ── GlitchTip-tracing: alleen op test en playground, als gewone waarde (#1702) ──

_TRACING_AAN = {"test", "playground"}


@pytest.mark.parametrize("omgeving", _OMGEVINGEN, ids=lambda p: p.name)
def test_tracing_sample_alleen_op_test_en_playground(omgeving):
    variabelen = [v for v in _values(omgeving).get("env") or [] if v["name"] == "GLITCHTIP_TRACES_SAMPLE_RATE"]
    if omgeving.name in _TRACING_AAN:
        # Een gewone waarde, geen geheim: een op de tien verzoeken en beurten.
        assert variabelen == [{"name": "GLITCHTIP_TRACES_SAMPLE_RATE", "value": "0.1"}]
    else:
        assert variabelen == []


def test_de_chart_zet_tracing_niet_aan():
    assert "GLITCHTIP_TRACES_SAMPLE_RATE" not in yaml.safe_dump(_CHART)
