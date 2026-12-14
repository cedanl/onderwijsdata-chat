"""De bot van de geplande pakketjobs (#887): MR met auto-merge in plaats van een push op main, één issue per controle."""

import argparse
import base64
import http.server
import json
import os
import subprocess
import threading
from pathlib import Path
from typing import ClassVar

import httpx
import pytest

from scripts import pakketbot

ENV = {
    "PAKKETBOT_TOKEN": "geheim-token",
    "CI_API_V4_URL": "https://gitlab.test/api/v4",
    "CI_PROJECT_ID": "42",
    "CI_JOB_NAME": "cbs:discovery",
    "CI_PIPELINE_URL": "https://gitlab.test/p/1",
    "CI_DEFAULT_BRANCH": "main",
}


class NepGitLab:
    """Een minimale GitLab-API in het geheugen: issues, notes en MR's, met een log van elke schrijfactie."""

    def __init__(self, issues=None, mrs=None, mr_reeks=None, merge_status=405):
        self.issues = issues or []
        self.mrs = mrs or []
        self.mr_reeks = list(mr_reeks or [])  # opeenvolgende antwoorden op GET merge_requests/<iid>
        self.merge_status = merge_status
        self.schrijf = []
        self.headers = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.headers.append(dict(request.headers))
        pad = request.url.path.removeprefix("/api/v4/projects/42/")
        if request.method != "GET":
            json_body = "json" in request.headers.get("content-type", "")
            body = json.loads(request.content) if json_body else request.content.decode()
            self.schrijf.append((request.method, pad, body))
        if pad == "":
            return httpx.Response(200, json={"path_with_namespace": "groep/onderwijsdata-chat"})
        if pad == "issues" and request.method == "GET":
            return httpx.Response(200, json=self.issues)
        if pad == "issues" and request.method == "POST":
            return httpx.Response(201, json={"iid": 900, "web_url": "https://gitlab.test/i/900"})
        if pad.startswith("issues/"):
            return httpx.Response(200, json={})
        if pad == "merge_requests" and request.method == "GET":
            return httpx.Response(200, json=self.mrs)
        if pad == "merge_requests" and request.method == "POST":
            return httpx.Response(201, json={"iid": 77, "web_url": "https://gitlab.test/mr/77"})
        if pad.endswith("/merge"):
            return httpx.Response(self.merge_status, json={})
        if pad.startswith("merge_requests/") and request.method == "PUT":
            return httpx.Response(200, json={"iid": int(pad.split("/")[1]), "web_url": "https://gitlab.test/mr/x"})
        if pad.startswith("merge_requests/"):
            return httpx.Response(200, json=self.mr_reeks.pop(0) if len(self.mr_reeks) > 1 else self.mr_reeks[0])
        return httpx.Response(404)


def _gl(nep: NepGitLab, env=ENV) -> httpx.Client:
    return pakketbot.gitlab(env, transport=httpx.MockTransport(nep))


# --- token -----------------------------------------------------------------------------------


def test_zonder_token_faalt_de_job_met_een_melding_die_de_variabele_noemt(capsys):
    code = pakketbot.main(["controleer"], env={k: v for k, v in ENV.items() if k != "PAKKETBOT_TOKEN"})
    fout = capsys.readouterr().err
    assert code == 2
    assert "PAKKETBOT_TOKEN ontbreekt" in fout and "masked en protected" in fout and "write_repository" in fout


def test_een_leeg_token_telt_als_ontbrekend():
    with pytest.raises(pakketbot.BotFout) as fout:
        pakketbot.token({"PAKKETBOT_TOKEN": "  "})
    assert fout.value.code == 2


def test_het_token_gaat_alleen_als_header_mee_en_komt_niet_in_de_uitvoer(capsys, monkeypatch):
    nep = NepGitLab()
    echte = pakketbot.gitlab
    monkeypatch.setattr(pakketbot, "gitlab", lambda env: echte(env, transport=httpx.MockTransport(nep)))
    assert pakketbot.main(["controleer"], env=ENV) == 0
    uit = capsys.readouterr()
    assert "groep/onderwijsdata-chat" in uit.out
    assert "geheim-token" not in uit.out + uit.err
    assert nep.headers[0]["private-token"] == "geheim-token"


def test_een_geweigerd_token_noemt_rol_en_scopes():
    def weiger(_request):
        return httpx.Response(401, json={"message": "401 Unauthorized"})

    with pytest.raises(pakketbot.BotFout, match="rol en scopes van PAKKETBOT_TOKEN"):
        pakketbot.controleer(pakketbot.gitlab(ENV, transport=httpx.MockTransport(weiger)))


# --- issues met dedup ------------------------------------------------------------------------


def test_een_nieuwe_bevinding_maakt_een_issue():
    nep = NepGitLab()
    uit = pakketbot.issue_bijwerken(_gl(nep), "Titel", "kern", ENV, "2026-11-09")
    assert uit.startswith("nieuw issue #900")
    ((methode, pad, body),) = nep.schrijf
    assert (methode, pad) == ("POST", "issues")
    assert body["title"] == "Titel" and body["description"].startswith("kern\n\n<!-- pakketbot -->")
    assert "cbs:discovery" in body["description"]


def test_dezelfde_stand_raakt_het_open_issue_niet_aan_ook_als_de_pipeline_anders_is():
    bestaand = {
        "iid": 5,
        "title": "Titel",
        "web_url": "u",
        "description": "kern\n\n<!-- pakketbot -->\n_andere pipeline_",
    }
    nep = NepGitLab(issues=[bestaand])
    uit = pakketbot.issue_bijwerken(_gl(nep), "Titel", "kern", ENV, "2026-11-09")
    assert "niets gewijzigd" in uit
    assert nep.schrijf == []


def test_een_andere_stand_vervangt_de_beschrijving_en_zet_een_notitie():
    bestaand = {"iid": 5, "title": "Titel", "web_url": "u", "description": "oude kern\n\n<!-- pakketbot -->"}
    nep = NepGitLab(issues=[bestaand])
    pakketbot.issue_bijwerken(_gl(nep), "Titel", "nieuwe kern", ENV, "2026-11-09")
    assert [(m, p) for m, p, _ in nep.schrijf] == [("PUT", "issues/5"), ("POST", "issues/5/notes")]
    assert nep.schrijf[0][2]["description"].startswith("nieuwe kern")
    assert "2026-11-09" in nep.schrijf[1][2]["body"] and "nieuwe kern" in nep.schrijf[1][2]["body"]


def test_een_issue_met_een_langere_titel_telt_niet_als_hetzelfde():
    nep = NepGitLab(issues=[{"iid": 5, "title": "Titel (oud)", "web_url": "u", "description": "kern"}])
    assert pakketbot.open_issue(_gl(nep), "Titel") is None


def _rapport(n: int) -> dict:
    nieuw = [
        {"dataset_id": f"8{i:04d}NED", "titel": f"Tabel {i}", "classificatie": "ho", "thema": "Onderwijs"}
        for i in range(n)
    ]
    samenvatting = {"nieuw_voor_review": n, "nieuw_voor_review_actief": n, "nieuw_voor_review_historisch": 0}
    return {"samenvatting": samenvatting, "nieuw_voor_review": nieuw}


def test_discovery_zonder_nieuwe_tabellen_meldt_niets():
    assert pakketbot.discovery_tekst(_rapport(0)) is None


def test_discovery_noemt_hoogstens_vijftig_tabellen_met_id_en_classificatie():
    tekst = pakketbot.discovery_tekst(_rapport(60))
    assert tekst is not None
    assert tekst.startswith("60 nieuwe tabel(len)")
    assert "- `80000NED` Tabel 0 (ho; Onderwijs)" in tekst
    assert tekst.count("\n- `") == 50


def _broncontrole(code: int, tmp_path: Path) -> argparse.Namespace:
    pad = tmp_path / "meldingen.txt"
    pad.write_text("DUO: nieuwe dataset in CKAN die niet in de catalogus staat: x\n\n")
    return argparse.Namespace(meldingen=str(pad), code=code)


def test_broncontrole_zonder_meldingen_maakt_geen_issue(tmp_path):
    nep = NepGitLab()
    assert "niets te melden" in pakketbot.cmd_meld_broncontrole(_broncontrole(0, tmp_path), ENV, _gl(nep))
    assert nep.schrijf == []


def test_een_mislukte_broncontrole_is_een_rode_job_en_geen_issue(tmp_path):
    nep = NepGitLab()
    with pytest.raises(pakketbot.BotFout, match="mislukt"):
        pakketbot.cmd_meld_broncontrole(_broncontrole(1, tmp_path), ENV, _gl(nep))
    assert nep.schrijf == []


def test_reviewmeldingen_van_de_broncontrole_komen_als_lijst_in_het_issue(tmp_path):
    nep = NepGitLab()
    pakketbot.cmd_meld_broncontrole(_broncontrole(10, tmp_path), ENV, _gl(nep))
    body = nep.schrijf[0][2]
    assert body["title"] == pakketbot.BRONCONTROLE_TITEL
    assert "- DUO: nieuwe dataset in CKAN die niet in de catalogus staat: x" in body["description"]


# --- MR met auto-merge -----------------------------------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Een checkout met een bare remote, zoals de runner hem maakt (detached HEAD op main)."""
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(remote))
    werk = tmp_path / "werk"
    werk.mkdir()
    _git(werk, "init", "--quiet", "-b", "main")
    (werk / "data").mkdir()
    (werk / "data/a.json").write_text("1")
    (werk / "data/weg.json").write_text("x")
    (werk / "elders.txt").write_text("blijft")
    _git(werk, "add", ".")
    _git(werk, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "start")
    _git(werk, "checkout", "--quiet", "--detach")
    monkeypatch.chdir(werk)
    return werk, remote


def test_alleen_wijzigingen_onder_de_paden_tellen(repo):
    werk, _ = repo
    assert pakketbot.gewijzigde_paden(["data"]) == []
    (werk / "elders.txt").write_text("anders")
    assert pakketbot.gewijzigde_paden(["data"]) == []
    (werk / "data/a.json").write_text("2")
    (werk / "data/nieuw").mkdir()
    (werk / "data/nieuw/b.png").write_bytes(b"png")
    (werk / "data/weg.json").unlink()
    assert pakketbot.gewijzigde_paden(["data"]) == ["data/a.json", "data/nieuw/b.png", "data/weg.json"]


def test_de_commit_bevat_alleen_de_paden_en_gaat_met_force_naar_de_botbranch(repo):
    werk, remote = repo
    (werk / "data/a.json").write_text("2")
    (werk / "data/weg.json").unlink()
    (werk / "elders.txt").write_text("anders")
    sha = pakketbot.commit_en_push("bot/test", "chore: test", ["data"], str(remote), ENV)
    assert _git(remote, "rev-parse", "refs/heads/bot/test").strip() == sha
    assert sorted(_git(remote, "diff", "--name-only", f"{sha}~1", sha).split()) == [
        "data/a.json",
        "data/weg.json",
    ]
    assert "pakketbot" in _git(remote, "log", "-1", "--format=%an", sha)
    # Een tweede run schrijft de branch opnieuw vanaf de basis, ook als die al bestond.
    _git(werk, "checkout", "--quiet", "--detach", "HEAD~1")
    (werk / "data/a.json").write_text("3")
    sha2 = pakketbot.commit_en_push("bot/test", "chore: test", ["data"], str(remote), ENV)
    assert _git(remote, "rev-parse", "refs/heads/bot/test").strip() == sha2


def test_het_token_staat_niet_op_de_opdrachtregel_van_git(repo):
    werk, remote = repo
    (werk / "data/a.json").write_text("2")
    gezien = []

    def run(cmd, **kw):
        gezien.append((cmd, kw.get("env")))
        return subprocess.run(cmd, **kw)

    pakketbot.commit_en_push("bot/test", "chore: test", ["data"], str(remote), ENV, run=run)
    assert all("geheim-token" not in " ".join(cmd) for cmd, _ in gezien)
    push_cmd, push_env = next((c, e) for c, e in gezien if "push" in c)
    assert push_env["PAKKETBOT_TOKEN"] == "geheim-token"
    assert "${PAKKETBOT_TOKEN}" in " ".join(push_cmd)


def _nep_git(push_stderr: str):
    """Een nep-`run`: elk git-commando slaagt, behalve push, die faalt met de gegeven stderr."""

    def run(cmd, **kw):
        if "push" in cmd:
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr=push_stderr)
        uit = "abc123\n" if "rev-parse" in cmd else ""
        return subprocess.CompletedProcess(cmd, 0, stdout=uit, stderr="")

    return run


@pytest.mark.parametrize(
    "stderr",
    [
        "remote: You are not allowed to push code to this project.\n"
        "fatal: unable to access 'https://oauth2:geheim-token@gitlab.test/groep/repo.git/': "
        "The requested URL returned error: 403",
        "remote: GitLab: You are NOT ALLOWED TO PUSH code to protected branches on this project.",
    ],
)
def test_een_geweigerde_push_noemt_de_oorzaak_zonder_token_of_ruwe_uitvoer(stderr):
    with pytest.raises(pakketbot.BotFout) as fout:
        pakketbot.commit_en_push(
            "bot/test", "chore: test", ["data"], "https://gitlab.test/groep/repo.git", ENV, run=_nep_git(stderr)
        )
    melding = str(fout.value)
    assert "PAKKETBOT_TOKEN mag niet pushen" in melding
    assert "write_repository" in melding and "bot/*" in melding and "protected" in melding
    assert "geheim-token" not in melding and "oauth2:" not in melding and "@gitlab.test" not in melding
    assert "remote:" not in melding and "allowed to push" not in melding.lower()
    assert fout.value.code == 1


def test_een_andere_pushfout_houdt_de_gewone_melding():
    with pytest.raises(pakketbot.BotFout, match=r"^git push faalde: fatal: Could not read from remote repository"):
        pakketbot.commit_en_push(
            "bot/test", "chore: test", ["data"], "u", ENV, run=_nep_git("fatal: Could not read from remote repository")
        )


def test_een_403_buiten_push_houdt_de_gewone_melding():
    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="returned error: 403")

    with pytest.raises(pakketbot.BotFout, match=r"^git status faalde: returned error: 403"):
        pakketbot.gewijzigde_paden(["data"], run=run)


def test_de_bothelper_gaat_voor_de_jobtokenhelper_van_de_runner(repo, monkeypatch):
    """De runner zet een helper met het job-token in de git-config; die mag niet pushen (#974). Systeem- en
    gebruikersconfig staan buiten de test, zodat een echte helper van de ontwikkelaar hier nooit antwoordt."""
    werk, _ = repo
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(werk.parent))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    runner = "!f() { echo username=gitlab-ci-token; echo password=job-token; }; f"
    _git(werk, "config", "credential.helper", runner)
    _git(werk, "config", "credential.https://gitlab.test.helper", runner)

    def gevraagd(*config: str) -> str:
        return subprocess.run(
            ["git", *config, "credential", "fill"],
            input="protocol=https\nhost=gitlab.test\n\n",
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "PAKKETBOT_TOKEN": "geheim-token", "GIT_TERMINAL_PROMPT": "0"},
        ).stdout

    assert "username=gitlab-ci-token" in gevraagd("-c", f"credential.helper={pakketbot.CREDENTIAL_HELPER}")
    uit = gevraagd(*pakketbot.CREDENTIAL_CONFIG)
    assert "username=oauth2" in uit
    assert "password=geheim-token" in uit


class _NepGitServer(http.server.BaseHTTPRequestHandler):
    """Een git-server over http die elke Authorization-kop bewaart: zonder kop 401 (vraag om inloggen), met kop 403."""

    koppen: ClassVar[list[str]] = []

    def do_GET(self):
        gezien = self.headers.get_all("Authorization") or []
        type(self).koppen.extend(gezien)
        self.send_response(403 if gezien else 401)
        if not gezien:
            self.send_header("WWW-Authenticate", 'Basic realm="git"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_POST = do_GET

    def log_message(self, format: str, *args: object) -> None:  # geen toegangslog in de testuitvoer
        pass


def _als_gebruiker(kop: str) -> str:
    """Basic-kop → gebruiker:wachtwoord; elke andere kop blijft zoals hij is."""
    soort, _, waarde = kop.partition(" ")
    return base64.b64decode(waarde).decode() if soort.lower() == "basic" else kop


JOB_BASIC = "Authorization: Basic " + base64.b64encode(b"gitlab-ci-token:job-token").decode()


@pytest.fixture
def nep_gitserver(repo, monkeypatch, tmp_path):
    """De checkout uit `repo` met een nep-gitserver op 127.0.0.1; geeft de basis-URL. Systeem-, gebruikers- en
    proxyconfig staan buiten de test."""
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    for var in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(var, raising=False)
    _NepGitServer.koppen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _NepGitServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    "mechanisme",
    ["insteadof", "insteadof-via-include", "extraheader", "extraheader-per-url", "helper"],
)
def test_de_push_gaat_alleen_met_het_bottoken_wat_de_runner_ook_in_de_git_config_zet(
    repo, nep_gitserver, tmp_path, mechanisme
):
    """Runner 19.x zet het job-token in de git-config (#1387). Een lege credential.helper (#974) helpt niet tegen een
    insteadOf-herschrijving met inloggegevens of een extraheader: dan vraagt git geen helper. Een nep-gitserver
    bewaart elke Authorization-kop van de push; die mag alleen het bottoken bevatten."""
    werk, _ = repo
    basis = nep_gitserver
    met_job_token = basis.replace("http://", "http://gitlab-ci-token:job-token@")
    if mechanisme == "insteadof":
        _git(werk, "config", f"url.{met_job_token}.insteadOf", basis)
    elif mechanisme == "insteadof-via-include":
        extra = tmp_path / "runner.gitconfig"
        _git(tmp_path, "config", "--file", str(extra), f"url.{met_job_token}.insteadOf", basis)
        _git(werk, "config", "include.path", str(extra))
    elif mechanisme == "extraheader":
        _git(werk, "config", "--global", "http.extraheader", JOB_BASIC)
    elif mechanisme == "extraheader-per-url":
        _git(werk, "config", f"http.{basis}.extraheader", JOB_BASIC)
    else:
        _git(werk, "config", "credential.helper", "!f() { echo username=gitlab-ci-token; echo password=job-token; }; f")
    (werk / "data/a.json").write_text("2")
    with pytest.raises(pakketbot.BotFout, match="mag niet pushen"):  # de nep-server weigert elke push
        pakketbot.commit_en_push("bot/test", "chore: test", ["data"], basis + "groep/repo.git", ENV)
    gebruikers = [_als_gebruiker(k) for k in _NepGitServer.koppen]
    assert gebruikers, "git stuurde nooit inloggegevens"
    assert set(gebruikers) == {"oauth2:geheim-token"}


def test_de_push_zet_de_runnerconfig_buiten_spel_zonder_token_of_inlog_in_de_argumenten():
    url = "https://gitlab.test/groep/repo.git"
    config = pakketbot.push_config(url)
    tekst = " ".join(config)
    assert "geheim-token" not in tekst and "@" not in tekst
    assert config[: len(pakketbot.CREDENTIAL_CONFIG)] == pakketbot.CREDENTIAL_CONFIG
    paren = list(zip(config[::2], config[1::2], strict=True))
    assert all(optie == "-c" for optie, _ in paren)
    instellingen = [waarde for _, waarde in paren]
    assert f"url.{url}.pushInsteadOf={url}" in instellingen
    assert "http.extraheader=" in instellingen and f"http.{url}.extraheader=" in instellingen

    gezien = []

    def run(cmd, **kw):
        gezien.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")

    pakketbot.commit_en_push("bot/test", "chore: test", ["data"], url, ENV, run=run)
    push = next(c for c in gezien if "push" in c)
    assert push[1 : 1 + len(config)] == list(config)
    assert url in push and not any("@" in deel for deel in push)
    assert "geheim-token" not in " ".join(push)
    ci = {"CI_SERVER_URL": "https://gitlab.test", "CI_PROJECT_PATH": "groep/repo"}
    assert pakketbot.push_url(ci) == url


# --- diagnose (#1387) ------------------------------------------------------------------------


def test_de_diagnose_toont_herkomst_en_sleutel_maar_geen_inlog_of_kop():
    uitvoer = "\0".join(
        [
            "file:.git/config",
            "url.https://gitlab-ci-token:job-geheim@gitlab.test/.insteadof\nhttps://gitlab.test/",
            "file:/runner/extra.gitconfig",
            "http.https://gitlab.test.extraheader\nAUTHORIZATION: bearer job-geheim",
            "file:.git/config",
            "credential.https://gitlab.test.helper\n!f() { echo password=job-geheim; }; f",
            "file:.git/config",
            "url.https://gitlab.test/.pushinsteadof\nhttps://oauth2:job-geheim@gitlab.test/",
            "file:/etc/gitconfig",
            "http.sslverify\ntrue",
            "file:.git/config",
            "include.path\n/runner/extra.gitconfig",
            "file:.git/config",
            "http.novalue",
            "",
        ]
    )
    regels = pakketbot.config_regels(uitvoer)
    tekst = "\n".join(regels)
    assert "job-geheim" not in tekst and "gitlab-ci-token:" not in tekst and "bearer" not in tekst.lower()
    assert regels == [
        "file:.git/config\turl.https://<verborgen>@gitlab.test/.insteadof = https://gitlab.test/",
        "file:/runner/extra.gitconfig\thttp.https://gitlab.test.extraheader = <verborgen>",
        "file:.git/config\tcredential.https://gitlab.test.helper = <verborgen>",
        "file:.git/config\turl.https://gitlab.test/.pushinsteadof = <verborgen>",
        "file:/etc/gitconfig\thttp.sslverify = true",
        "file:.git/config\tinclude.path = /runner/extra.gitconfig",
        "file:.git/config\thttp.novalue",
    ]


def test_de_diagnose_weert_bekende_geheime_waarden_ook_zonder_herkenbaar_patroon():
    geheimen = pakketbot._geheimen({"CI_JOB_TOKEN": "abc123xyz", "HOME": "/root", "KORT_TOKEN": "x"})
    assert geheimen == ["abc123xyz"]
    regel = pakketbot.configregel("file:.git/config", "http.proxy", "http://abc123xyz.proxy.test", geheimen)
    assert "abc123xyz" not in regel and "<verborgen>" in regel


def test_de_curluitvoer_verliest_authorization_cookie_en_inlog_in_urls():
    stderr = "\n".join(
        [
            "> GET /groep/repo.git/info/refs?service=git-upload-pack HTTP/1.1",
            "> Authorization: Basic <redacted>",
            "> authorization: Bearer job-geheim",
            "> Cookie: sessie=1",
            "< Set-Cookie: sessie=2",
            "< PRIVATE-TOKEN: x",
            "< HTTP/1.1 403 Forbidden",
            "* Server auth using Basic with user 'gitlab-ci-token'",
            "fatal: unable to access 'https://gitlab-ci-token:job-geheim@gitlab.test/groep/repo.git/': 403",
        ]
    )
    regels = pakketbot.curl_regels(stderr)
    tekst = "\n".join(regels)
    for verboden in ("Authorization", "authorization", "Cookie", "job-geheim", "PRIVATE-TOKEN"):
        assert verboden not in tekst
    assert "< HTTP/1.1 403 Forbidden" in regels
    assert "* Server auth using Basic with user 'gitlab-ci-token'" in regels
    assert "fatal: unable to access 'https://<verborgen>@gitlab.test/groep/repo.git/': 403" in regels
    assert regels.count("[regel weggelaten]") == 5


def test_de_diagnose_noemt_de_herschrijving_van_de_runner_zonder_het_job_token(
    repo, nep_gitserver, monkeypatch, capsys
):
    """Zoals in CI: de runner herschrijft de project-URL met het job-token en zet een extraheader. De diagnose draait
    zonder bottoken en toont het mechanisme, maar nergens het job-token of een Authorization-regel."""
    werk, _ = repo
    basis = nep_gitserver
    met_job_token = basis.replace("http://", "http://gitlab-ci-token:job-geheim-123@")
    _git(werk, "config", f"url.{met_job_token}.insteadOf", basis)
    _git(werk, "config", f"http.{basis}.extraheader", "Authorization: Bearer job-geheim-123")
    monkeypatch.setenv("CI_JOB_TOKEN", "job-geheim-123")
    env = {"CI_SERVER_URL": basis.rstrip("/"), "CI_PROJECT_PATH": "groep/repo"}
    assert pakketbot.main(["diagnose"], env=env) == 0
    uit = capsys.readouterr()
    log = uit.out + uit.err
    assert "job-geheim-123" not in log
    assert "authorization:" not in log.lower() and "cookie:" not in log.lower()
    assert f"file:.git/config\turl.{basis.replace('http://', 'http://<verborgen>@')}.insteadof = {basis}" in log
    assert f"file:.git/config\thttp.{basis}.extraheader = <verborgen>" in log
    assert f"{basis.replace('http://', 'http://<verborgen>@')}groep/repo.git" in log  # URL na herschrijving
    assert "[regel weggelaten]" in log and "exitcode 128" in log  # de nep-server weigert met 403
    assert _NepGitServer.koppen, "de ls-remote bereikte de server niet"


def test_de_diagnose_zonder_projectvariabelen_faalt_met_een_melding(capsys):
    assert pakketbot.main(["diagnose"], env={}) == 2
    assert "CI_SERVER_URL ontbreekt" in capsys.readouterr().err


def test_een_open_mr_van_de_botbranch_wordt_hergebruikt():
    nep = NepGitLab(mrs=[{"iid": 12, "web_url": "u"}])
    mr = pakketbot.mr_openen(_gl(nep), "bot/test", "titel", "tekst", "main")
    assert mr["iid"] == 12
    assert [(m, p) for m, p, _ in nep.schrijf] == [("PUT", "merge_requests/12")]


def test_een_nieuwe_mr_ruimt_de_botbranch_op_na_de_merge():
    nep = NepGitLab()
    pakketbot.mr_openen(_gl(nep), "bot/test", "titel", "tekst", "main")
    ((methode, pad, body),) = nep.schrijf
    assert (methode, pad) == ("POST", "merge_requests")
    assert body["source_branch"] == "bot/test" and body["target_branch"] == "main" and body["remove_source_branch"]


def test_auto_merge_wacht_op_de_lopende_pipeline_van_de_gepushte_commit():
    reeks = [
        {"sha": "oud", "head_pipeline": {"status": "success"}},  # de MR staat nog op de vorige push
        {"sha": "abc", "head_pipeline": None},  # pipeline bestaat nog niet: een PUT gaf hier 405
        {"sha": "abc", "head_pipeline": {"status": "running"}},
        {"sha": "abc", "head_pipeline": {"status": "running"}, "merge_when_pipeline_succeeds": True},
    ]
    nep = NepGitLab(mr_reeks=reeks, merge_status=200)
    gewacht = []
    assert pakketbot.auto_merge(_gl(nep), 77, "abc", wacht=gewacht.append) is True
    puts = [(p, b) for m, p, b in nep.schrijf if m == "PUT"]
    assert len(puts) == 1 and puts[0][0] == "merge_requests/77/merge"
    assert "auto_merge=true" in puts[0][1] and "sha=abc" in puts[0][1]


def test_auto_merge_probeert_opnieuw_na_een_405_en_geeft_op_na_de_pogingen():
    nep = NepGitLab(mr_reeks=[{"sha": "abc", "head_pipeline": {"status": "running"}}], merge_status=405)
    assert pakketbot.auto_merge(_gl(nep), 77, "abc", wacht=lambda s: None, pogingen=3) is False
    assert sum(1 for m, _, _ in nep.schrijf if m == "PUT") == 3


def test_een_rode_mr_pipeline_stopt_het_wachten():
    nep = NepGitLab(mr_reeks=[{"sha": "abc", "head_pipeline": {"status": "failed", "web_url": "p"}}])
    with pytest.raises(pakketbot.BotFout, match="failed"):
        pakketbot.auto_merge(_gl(nep), 77, "abc", wacht=lambda s: None)


def test_zonder_wijzigingen_geen_commit_en_geen_mr(repo):
    nep = NepGitLab()
    args = argparse.Namespace(paden=["data"], branch="bot/test", titel="t", toelichting="")
    assert "Geen wijzigingen" in pakketbot.cmd_mr(args, ENV, _gl(nep))
    assert nep.schrijf == []


def test_de_mr_beschrijving_noemt_de_bestanden_en_de_job():
    tekst = pakketbot.mr_beschrijving(["a.json", "b.json"], "Waarom.", ENV)
    assert tekst.startswith("Waarom.")
    assert "Gewijzigde bestanden (2)" in tekst and "- `a.json`" in tekst and "cbs:discovery" in tekst
    for woord in ("Closes", "Fixes", "Resolves"):
        assert woord not in tekst
