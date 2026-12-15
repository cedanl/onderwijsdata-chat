"""`.env.example` noemt elke omgevingsvariabele die de app leest, met uitleg en met de default uit de code (#1707).

De lijst komt uit de code zelf: elke `os.getenv`, `os.environ.get`, `os.environ[...]` en `... in os.environ` in de
modules die het image meeneemt (de COPY-regels van de Dockerfile) en in het bronpakket `onderwijsbronnen`. Een nieuwe
variabele zonder regel in `.env.example` laat deze test falen. Uitzonderingen staan in `UITZONDERINGEN`, met reden.
"""

import ast
import re
from pathlib import Path

import yaml

from core.config import get_all_api_key_env_vars

ROOT = Path(__file__).resolve().parent.parent
ENV_EXAMPLE = ROOT / ".env.example"

# Namen die de app leest maar die niet in .env.example horen.
UITZONDERINGEN = {
    "KUBERNETES_SERVICE_HOST": "zet Kubernetes zelf in elke pod; core/foutmelding.py kijkt er alleen of hij bestaat",
    "GIT_COMMIT": "build-arg van het image (Dockerfile, CI geeft CI_COMMIT_SHA mee), geen instelling bij het starten",
    "RIODATA_CACHE": "oude naam van ONDERWIJSBRONNEN_CACHE, alleen nog een terugval voor een bestaande cache (#971)",
}

# Een getenv met een naam die pas bij het draaien bekend is: (bestand, functie) -> de namen die hij leest.
DYNAMISCH = {
    ("core/config.py", "llm_sleutel_aanwezig"): get_all_api_key_env_vars,
}


def _app_bestanden() -> list[Path]:
    """De Python-bestanden die het image meeneemt (COPY-regels van de runtime-stap) plus het bronpakket."""
    paden = []
    for regel in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
        m = re.match(r"COPY --chown=\S+ (?!--from)(\S+) \./", regel)
        if not m:
            continue
        doel = ROOT / m.group(1)
        paden += sorted(doel.rglob("*.py")) if doel.is_dir() else [doel] if doel.suffix == ".py" else []
    paden += sorted((ROOT / "packages/onderwijsbronnen/src").rglob("*.py"))
    return paden


def _is_os_environ(knoop: ast.AST) -> bool:
    return isinstance(knoop, ast.Attribute) and knoop.attr == "environ" and getattr(knoop.value, "id", None) == "os"


def _leest_env(knoop: ast.AST) -> tuple[ast.AST, ast.AST | None] | None:
    """(naam-expressie, default-expressie) als de knoop de omgeving leest, anders None."""
    if isinstance(knoop, ast.Call) and isinstance(knoop.func, ast.Attribute) and knoop.args:
        f = knoop.func
        if (f.attr == "getenv" and getattr(f.value, "id", None) == "os") or (
            f.attr == "get" and _is_os_environ(f.value)
        ):
            return knoop.args[0], knoop.args[1] if len(knoop.args) > 1 else None
    if isinstance(knoop, ast.Subscript) and _is_os_environ(knoop.value):
        return knoop.slice, None
    if isinstance(knoop, ast.Compare) and any(_is_os_environ(c) for c in knoop.comparators):
        return knoop.left, None
    return None


def _als_tekst(knoop: ast.AST | None) -> str | None:
    if (
        isinstance(knoop, ast.Constant)
        and isinstance(knoop.value, str | int | float)
        and not isinstance(knoop.value, bool)
    ):
        return str(knoop.value)
    return None


def _functie_van(knoop: ast.AST, ouders: dict) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    while knoop in ouders:
        knoop = ouders[knoop]
        if isinstance(knoop, ast.FunctionDef | ast.AsyncFunctionDef):
            return knoop
    return None


def _via_hulpfunctie(boom: ast.Module, functie, naam_expr, default_expr) -> list[tuple[str | None, str | None]] | None:
    """Een hulpfunctie met de naam als parameter (`_uren_uit_env(naam, standaard)`): de namen staan bij de aanroepen in
    hetzelfde bestand. Een lijst (naam, default), met naam None voor een aanroep zonder letterlijke naam; None als de
    knoop zo niet te volgen is. Leest de hulpfunctie met een lege default (`getenv(naam, "")`) en heeft ze één
    parameter naast de naam, dan is dat argument de default (`_uren_uit_env("SESSION_TTL_HOURS", 8)` → 8)."""
    params = [a.arg for a in functie.args.args] if functie else []
    if not (isinstance(naam_expr, ast.Name) and naam_expr.id in params):
        return None
    i = params.index(naam_expr.id)
    j = params.index(default_expr.id) if isinstance(default_expr, ast.Name) and default_expr.id in params else None
    if j is None and not _als_tekst(default_expr) and len(params) == 2:
        j = 1 - i
    aanroepen = [
        c
        for c in ast.walk(boom)
        if isinstance(c, ast.Call) and getattr(c.func, "id", None) == functie.name and len(c.args) > i
    ]
    return [
        (
            _als_tekst(c.args[i]),
            _als_tekst(c.args[j]) if j is not None and len(c.args) > j else _als_tekst(default_expr),
        )
        for c in aanroepen
    ] or None


def _env_variabelen() -> dict[str, set[str | None]]:
    """Naam -> de defaults die de code meegeeft (None: geen default of geen letterlijke)."""
    gevonden: dict[str, set[str | None]] = {}
    onbekend = []
    for pad in _app_bestanden():
        rel = pad.relative_to(ROOT).as_posix()
        boom = ast.parse(pad.read_text(encoding="utf-8"))
        constanten = {
            d.id: k.value
            for n in boom.body
            if isinstance(n, ast.Assign) and isinstance(k := n.value, ast.Constant) and isinstance(k.value, str)
            for d in n.targets
            if isinstance(d, ast.Name)
        }
        ouders = {kind: ouder for ouder in ast.walk(boom) for kind in ast.iter_child_nodes(ouder)}
        for knoop in ast.walk(boom):
            if not (lezing := _leest_env(knoop)):
                continue
            naam_expr, default_expr = lezing
            if (naam := _als_tekst(naam_expr)) is not None:
                gevonden.setdefault(naam, set()).add(_als_tekst(default_expr))
                continue
            if isinstance(naam_expr, ast.Name) and naam_expr.id in constanten:
                gevonden.setdefault(constanten[naam_expr.id], set()).add(_als_tekst(default_expr))
                continue
            functie = _functie_van(knoop, ouders)
            if functie and (rel, functie.name) in DYNAMISCH:
                for naam in DYNAMISCH[(rel, functie.name)]():
                    gevonden.setdefault(naam, set()).add(None)
                continue
            paren = _via_hulpfunctie(boom, functie, naam_expr, default_expr)
            if paren is None or any(naam is None for naam, _ in paren):
                onbekend.append(f"{rel}:{getattr(knoop, 'lineno', '?')}")
                continue
            for naam, standaard in paren:
                if naam is not None:
                    gevonden.setdefault(naam, set()).add(standaard)
    assert not onbekend, f"getenv met een naam die deze test niet kan bepalen; zet hem in DYNAMISCH: {onbekend}"
    return gevonden


def _regels() -> list[str]:
    return ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()


_TOEWIJZING = re.compile(r"^#?\s?([A-Z][A-Z0-9_]*)=(.*)$")


def _blok_om(regels: list[str], i: int) -> list[str]:
    """De aaneengesloten niet-lege regels rond regel i."""
    begin, eind = i, i
    while begin > 0 and regels[begin - 1].strip():
        begin -= 1
    while eind + 1 < len(regels) and regels[eind + 1].strip():
        eind += 1
    return regels[begin : eind + 1]


def test_de_extractie_vindt_bekende_variabelen():
    """Bewaakt de test zelf: een AST-wijziging die niets meer vindt, mag niet stil groen worden."""
    namen = _env_variabelen()
    for naam in ("MODEL", "CBS_ROW_LIMIT", "POSTGRES_URI", "SESSION_TTL_HOURS", "TOKENBUDGET_VRIJGESTELD"):
        assert naam in namen, naam
    assert "ANTHROPIC_API_KEY" in namen and "WILLMA_API_KEY" in namen
    assert "ONDERWIJSBRONNEN_CACHE" in namen
    assert namen["CBS_ROW_LIMIT"] == {"5000"}
    # De default van een hulpfunctie staat bij de aanroep, niet bij getenv: `_uren_uit_env("SESSION_TTL_HOURS", 8)`.
    assert namen["SESSION_TTL_HOURS"] == {"8"} and namen["SESSION_MAX_HOURS"] == {"24"}


def test_env_example_noemt_elke_variabele_met_uitleg():
    regels = _regels()
    toewijzingen = {}
    for i, regel in enumerate(regels):
        if m := _TOEWIJZING.match(regel):
            toewijzingen.setdefault(m.group(1), []).append(i)
    ontbreekt = sorted(n for n in _env_variabelen() if n not in UITZONDERINGEN and n not in toewijzingen)
    assert not ontbreekt, f".env.example noemt deze variabelen niet (als NAAM= of # NAAM=): {ontbreekt}"
    zonder_uitleg = []
    for naam, posities in toewijzingen.items():
        blokken = [_blok_om(regels, i) for i in posities]
        if not any(any(r.startswith("#") and not _TOEWIJZING.match(r) for r in blok) for blok in blokken):
            zonder_uitleg.append(naam)
    assert not zonder_uitleg, f"Zonder commentaarregel eromheen in .env.example: {sorted(zonder_uitleg)}"


def test_uitzonderingen_bestaan_nog():
    """Een uitzondering voor een variabele die de code niet meer leest, hoort weg."""
    namen = _env_variabelen()
    assert set(UITZONDERINGEN) <= set(namen), set(UITZONDERINGEN) - set(namen)


def test_env_example_noemt_de_defaults_uit_de_code():
    regels = _regels()
    waarden: dict[str, set[str]] = {}
    for regel in regels:
        if m := _TOEWIJZING.match(regel):
            waarden.setdefault(m.group(1), set()).add(m.group(2).strip())
    fout = [
        f"{naam}: code {standaard!r}, .env.example {sorted(waarden[naam])}"
        for naam, defaults in sorted(_env_variabelen().items())
        for standaard in defaults - {None, ""}
        if naam in waarden and standaard not in waarden[naam]
    ]
    assert not fout, "Default in .env.example wijkt af van de code: " + "; ".join(fout)


def test_kopregel_zegt_niet_meer_alleen_de_kern():
    kop = _regels()[0]
    assert "alleen de kern" not in kop
    assert "alle" in kop.lower()


def test_geen_latest_en_een_semver_tag_die_playground_volgt():
    tekst = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "latest" not in tekst
    tags = [m.group(2).strip() for r in _regels() if (m := _TOEWIJZING.match(r)) and m.group(1) == "IMAGE_TAG"]
    assert len(tags) == 1 and re.fullmatch(r"\d+\.\d+\.\d+", tags[0]), tags
    pin = yaml.safe_load((ROOT / "manifests/playground/helmrelease.yaml").read_text())["spec"]["chart"]["spec"]
    assert tags[0] == str(pin["version"]), (
        f"IMAGE_TAG in .env.example ({tags[0]}) volgt de playground-pin ({pin['version']}); "
        "scripts/promotie.py promote zet ze samen"
    )


def test_geheimen_zijn_leeg_in_het_voorbeeld():
    geheim = re.compile(r"(SECRET|PASSWORD|_KEY|_KEYS|TOKEN|_DSN|CHAT_USERS)$")
    gevuld = [
        regel
        for regel in _regels()
        if (m := _TOEWIJZING.match(regel)) and geheim.search(m.group(1)) and m.group(2).strip()
    ]
    assert not gevuld, f"Geheimen horen leeg in .env.example: {gevuld}"
