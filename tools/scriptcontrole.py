"""Wat run_analysis vóór uitvoering uit een script leest en weigert (#11, #410).

De eerste verdedigingslaag; de tweede is het afgeschermde proces (`tools/sandbox.py`).
De controle werkt op de AST, niet op tekst:

- geen import, geen dunder (`__globals__`, `__class__`, ...) en geen frame-attributen,
  ook niet in een string (`df.query('x.__class__')`, `'{0.__class__}'.format`);
- geen privé-attribuut (`_naam`) en geen importhulp van een bibliotheek, ook niet in een pandas-expressie, en geen
  string-argument dat een module buiten de lijst van de sandbox noemt (#1704): in de interne delen van pandas en numpy
  zitten functies die een module laden of een attribuut ophalen op naam (`pd.compat._optional.import_optional_dependency`,
  `np.core._ufunc_reconstruct`), en daarmee kwam een script door de hele tool bij `importlib`, `setattr` en `__main__`;
- niets dat een attribuut op naam ophaalt, zet of aanroept (`operator.attrgetter`, `methodcaller`, `getattr` als
  attribuut), niets dat objecten uit bytes opbouwt (`pd.read_pickle`, `np.load`, `allow_pickle=`, marshal, shelve) en
  geen view zonder grenscontrole (`as_strided`) (#1704): elk gaf een script door de hele tool `setattr`, `sys.modules`
  of het geheugen van het kindproces;
- geen stdlib-module als attribuut van een bibliotheekobject (`pd.io.common.os`,
  `pd.compat.sys`, #443): het kindproces heeft geen omgeving, netwerk of schrijfrechten,
  maar `os.getpid()`, `os.getcwd()` en `os.environ` waren zo nog bereikbaar; ook niet in
  een string, want pandas lost `@naam` in `df.query`/`df.eval` en elke naam in `pd.eval`
  op in de variabelen van het script (`df.eval('@pd.io.common.os.getpid()')`);
- `store_get` alleen met een letterlijke key: de sandbox krijgt precies die tabellen mee;
- geen overgetypte data, en het script leest data (`df` of `store_get`);
- welke `merge`, `join` of `concat` tabellen van twee of meer keys samenvoegt (#1014): `analysis` weigert die en
  verwijst naar `koppel_data`, dat in code koppelt zonder rijen te verliezen. De herkomst van elke naam volgt de
  toewijzingen (`a = store_get('x').groupby('k').sum()`, `for`, `with ... as`, comprehensions, `lijst.append(...)`,
  ook met keywords), over alle takken samen: een naam die in één tak een andere key krijgt, draagt beide. Een `join`
  telt op een tabel en op de klasse zelf (`pd.DataFrame.join(a, b)`, ook via `DF = pd.DataFrame`, #1019), niet op een
  string (`", ".join(...)`). Het werk is lineair in de lengte van het script (#1018): een werklijst voor de herkomst en
  één pass voor de keys per expressie. Dit is een patroonwacht, geen sluitende dataflow-analyse: `DF = a.join`,
  `map`, `isin`, `reindex`, een opzoeking in een dict of een functie die een tabel als argument krijgt, combineren
  twee keys zonder dat de controle het ziet. Ze dwingt de gewone koppeling naar de tool, niet elk gebruik van twee keys
  samen.

Welke getallen in de uitkomst niet van de data afhangen, meet `tools/afhankelijkheid.py`
na de uitvoering (CH-27): een lijst van getypte constanten miste variabelen.

De controle op strings is een heuristiek: wie een expressie uit stukken plakt, komt erlangs.
Het geheel is een patroonwacht op namen, geen grens: een publieke functie die hier niet staat en een module of
attribuut op naam teruggeeft, komt erlangs (#1704). Wat dan bereikbaar is, is het kindproces zelf, met de audit hook,
zonder omgeving, bestanden, netwerk of processen; `tests/test_sandbox_isolatie.py` legt dat restrisico vast.
"""

import ast
import io
import pkgutil
import sys
import tokenize
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache

from .sandbox_kind import module_op_de_lijst

_VERBODEN_NAMEN = frozenset(
    {
        "exec",
        "eval",
        "compile",
        "open",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "dir",
        "breakpoint",
        "input",
        "help",
        "memoryview",
    }
)
# Attributen die zonder dunder bij frames, code en globals komen.
_VERBODEN_ATTRIBUTEN = frozenset(
    {
        "gi_frame",
        "gi_code",
        "cr_frame",
        "cr_code",
        "ag_frame",
        "ag_code",
        "f_globals",
        "f_locals",
        "f_builtins",
        "f_back",
        "f_code",
        "tb_frame",
        "tb_next",
    }
)
# Modules die via een attribuut van pandas of numpy te bereiken zijn (`pd.io.common.os`) en bij het
# besturingssysteem, het proces, bestanden of het netwerk komen (#443). Geen importnaam: `import` is al weg.
_VERBODEN_MODULES = frozenset(
    {
        "os",
        "posix",
        "sys",
        "subprocess",
        "multiprocessing",
        "threading",
        "builtins",
        "importlib",
        "pkgutil",
        "runpy",
        "code",
        "socket",
        "ssl",
        "http",
        "urllib",
        "ctypes",
        "signal",
        "resource",
        "shutil",
        "pathlib",
        "tempfile",
        "glob",
        "io",
        "pickle",
        "marshal",
        "pty",
        "fcntl",
        "select",
        "platform",
        "webbrowser",
        # Attributen op naam en wat de interpreter zelf toont (#1704): `operator.attrgetter('_optional')` is `getattr` met
        # een string, `inspect.getattr_static` ook; gc en weakref geven objecten die het script anders niet bereikt.
        "operator",
        "functools",
        "inspect",
        "gc",
        "weakref",
        "copyreg",
        "shelve",
    }
)
# Tokens waar pandas overheen leest tussen een punt en de naam erna.
_TUSSENRUIMTE = frozenset({tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT})
_HARDCODED_MIN = 6
# Aanroepen die tabellen samenvoegen (#1014): als `pd.x(...)` of `tabel.x(...)`.
_KOPPELAANROEPEN = frozenset({"merge", "merge_asof", "merge_ordered", "join", "concat"})
# Methoden die hun argumenten in het object zelf zetten: `delen.append(ander)` geeft `delen` de herkomst van `ander`.
_VULLERS = frozenset({"append", "extend", "insert", "update", "setdefault", "add"})
# Klassen waarvan `Klasse.join(a, b)` twee tabellen samenvoegt, net als `a.join(b)` (#1019).
_TABELKLASSEN = frozenset({"DataFrame", "Series"})
# Importhulpen die publiek zijn (#1704; de privé-delen weigert de regel op `_`): ze laden een module op naam of uit een
# bestand, of geven er een uit `sys.modules` (plotly's `get_module(..., should_load=False)`). Ook elke naam met een deel
# `import` (`import_module`, `relative_import`, `optional_imports`) en elke lader, vinder of importer van importlib.
_IMPORTHULPEN = frozenset(
    {
        "get_module",
        "machinery",
        "module_from_spec",
        "spec_from_loader",
        "spec_from_file_location",
        "find_spec",
        "exec_module",
        "create_module",
        "load_module",
        "reload",
    }
)
_IMPORTDELEN = frozenset({"import", "imports", "importer", "importers"})
_LADERS = ("loader", "finder", "importer")
# Wat een attribuut op naam ophaalt, zet of aanroept, ook als attribuut van een module (#1704): `attrgetter('_optional')`
# kwam langs de regel op privé-attributen, want die kijkt naar `.naam` in de code, niet naar een string. `eval` en `open`
# niet: `df.eval` is gewone pandas, en `open` als attribuut opent via de hook.
_OP_NAAM = frozenset(
    {
        "getattr",
        "setattr",
        "delattr",
        "vars",
        "globals",
        "locals",
        "exec",
        "compile",
        "breakpoint",
        "attrgetter",
        "methodcaller",
        "getattr_static",
        "getmembers",
        "getmembers_static",
        "resolve_name",
    }
)
# Wat objecten uit bytes opbouwt en daarbij functies op naam ophaalt (#1704): pickle (`pd.read_pickle`, `np.load` met
# `allow_pickle`, `pickle_compat`, `read_array`), marshal en shelve. Ook als keyword (`allow_pickle=True`).
_UIT_BYTES = ("pickle", "marshal", "shelve", "copyreg")
_LADEN = frozenset({"load", "loads", "read_array", "NpzFile"})
# Een view zonder grenscontrole: leest en schrijft het geheugen van het kindproces buiten de array (#1704).
_GEHEUGEN = frozenset({"as_strided"})
# Waar een bibliotheek een string als module importeert (#1704): `df.plot(backend=...)`, `pd.set_option(
# 'plotting.backend', ...)`, `pd.options.plotting.backend = ...`. Daar telt ook een losse naam (`'tkinter'`).
_MODULE_ARGUMENTEN = frozenset({"backend"})
_MODULE_AANROEPEN = frozenset({"set_option", "option_context"})


class Geweigerd(ValueError):
    """Het script mag niet draaien; de tekst is de melding voor het model."""


@dataclass(frozen=True)
class Koppeling:
    """Een merge, join of concat in het script en de keys waar haar invoer uit komt (#1014)."""

    aanroep: str
    keys: frozenset[str]  # zoals het script ze noemt; `analysis` maakt ze canoniek


@dataclass(frozen=True)
class Script:
    keys: tuple[str, ...]  # letterlijke store_get-keys, in volgorde
    koppelingen: tuple[Koppeling, ...] = ()  # elke aanroep die invoer van twee of meer keys samenvoegt


def _niet_toegestaan(wat: str) -> Geweigerd:
    return Geweigerd(f"Niet toegestaan in analyse-scripts: '{wat}'. Gebruik de beschikbare libraries (pd, np, px, go).")


def _is_importhulp(naam: str) -> bool:
    """`import_optional_dependency`, `get_module`, `ExtensionFileLoader`; niet een woord als `Import` in gewone tekst."""
    laag = naam.lower()
    return (
        naam in _IMPORTHULPEN
        or laag.endswith(_LADERS)
        or ("_" in naam and not _IMPORTDELEN.isdisjoint(laag.split("_")))
    )


def _uit_bytes(naam: str) -> bool:
    """`read_pickle`, `Unpickler`, `allow_pickle`, `np.load`: een naam die objecten uit bytes opbouwt."""
    laag = naam.lower()
    return naam in _LADEN or any(deel in laag for deel in _UIT_BYTES)


def _verboden_attribuut(naam: str) -> str | None:
    """Een attribuut dat niet mag: privé of dunder (`_optional`, `__class__`), een frame-attribuut, een importhulp, een
    attribuut op naam (`attrgetter`), iets dat uit bytes ontpickelt (`read_pickle`) of geheugen buiten een array."""
    if naam.startswith("_") or naam in _VERBODEN_ATTRIBUTEN:
        return naam
    if _is_importhulp(naam):
        return f"{naam} (laadt een module)"
    if naam in _OP_NAAM:
        return f"{naam} (een attribuut op naam)"
    if _uit_bytes(naam):
        return f"{naam} (bouwt objecten uit bytes)"
    if naam in _GEHEUGEN:
        return f"{naam} (geheugen buiten de array)"
    return None


@cache
def _modulenamen() -> frozenset[str]:
    """De modules op het hoogste niveau: de stdlib en wat in `sys.path` staat. Gezocht zonder iets te importeren."""
    return frozenset(sys.stdlib_module_names) | {module.name for module in pkgutil.iter_modules()}


def _noemt_module_buiten_de_lijst(tekst: str, op_moduleplek: bool) -> bool:
    """Een string die een module noemt die de sandbox niet laadt (#1704).

    Een pad als `importlib.machinery` telt in elk argument; een losse naam (`tkinter`) alleen waar een bibliotheek hem
    importeert (`backend=`), want `'time'` of `'code'` is ook een gewone kolomnaam.
    """
    delen = tekst.split(".")
    if (len(delen) == 1 and not op_moduleplek) or not all(deel.isidentifier() for deel in delen):
        return False
    return delen[0] in _modulenamen() and not module_op_de_lijst(tekst)


def _naam_van(functie: ast.AST) -> str:
    if isinstance(functie, ast.Attribute):
        return functie.attr
    return functie.id if isinstance(functie, ast.Name) else ""


def _module_in_argument(node: ast.AST) -> str | None:
    """Een string-argument dat een module buiten de lijst noemt, ook als waarde van `….backend = '...'`."""
    if isinstance(node, ast.Call):
        moduleplek = _naam_van(node.func) in _MODULE_AANROEPEN
        argumenten = [(arg, moduleplek) for arg in node.args]
        argumenten += [(kw.value, moduleplek or kw.arg in _MODULE_ARGUMENTEN) for kw in node.keywords]
    elif isinstance(node, ast.Assign) and any(_naam_van(doel) in _MODULE_ARGUMENTEN for doel in node.targets):
        argumenten = [(node.value, True)]
    else:
        return None
    for waarde, plek in argumenten:
        if (
            isinstance(waarde, ast.Constant)
            and isinstance(waarde.value, str)
            and _noemt_module_buiten_de_lijst(waarde.value, plek)
        ):
            return f"{waarde.value} (een module buiten de lijst van de sandbox)"
    return None


def _verboden_in_tekst(tekst: str) -> str | None:
    """Wat een string niet mag bevatten: een dunder, of een verboden naam achter een punt.

    Een string kan een pandas-expressie zijn (`df.query`, `df.eval`, `pd.eval`). pandas leest
    die als Python-tokens en lost `@naam`, en zonder kolomresolvers elke naam, op in de
    variabelen van het script: `@pd.io.common.os` komt zo bij `os` zonder import en zonder
    attribuut in de AST. Dezelfde regel als voor de AST, op dezelfde tokens: geen module en geen
    verboden attribuut achter een punt.
    """
    if "__" in tekst:
        return tekst
    if "." not in tekst:
        return None
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(tekst).readline))
    except (tokenize.TokenError, SyntaxError):
        return None  # geen tekst die pandas als expressie kan lezen
    na_punt = False
    for tok in tokens:
        if tok.type in _TUSSENRUIMTE:
            continue
        if na_punt and tok.type == tokenize.NAME and tok.string in _VERBODEN_MODULES:
            return f"{tok.string} (een module via een bibliotheekobject, in een pandas-expressie)"
        if na_punt and tok.type == tokenize.NAME and (wat := _verboden_attribuut(tok.string)):
            return f"{wat}, in een pandas-expressie"
        na_punt = tok.type == tokenize.OP and tok.string == "."
    return None


def _verboden(node: ast.AST) -> str | None:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return "import"
    if isinstance(node, ast.Name) and (node.id in _VERBODEN_NAMEN or node.id.startswith("__")):
        return node.id
    if isinstance(node, ast.Attribute) and (wat := _verboden_attribuut(node.attr)):
        return wat
    if isinstance(node, ast.Attribute) and node.attr in _VERBODEN_MODULES:
        return f"{node.attr} (een module via een bibliotheekobject)"
    if isinstance(node, ast.keyword) and node.arg is not None and _uit_bytes(node.arg):
        return f"{node.arg} (bouwt objecten uit bytes)"
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return _verboden_in_tekst(node.value)
    return _module_in_argument(node)


def _store_key(node: ast.Call) -> str:
    if len(node.args) == 1 and not node.keywords:
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    raise _niet_toegestaan("store_get met een berekende key; schrijf de key letterlijk, zoals store_get('cbs:...')")


def _hardcoded(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Dict, ast.Tuple)):
            nums = [n for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))]
            if len(nums) >= _HARDCODED_MIN:
                return True
    return False


def _store_get_key(node: ast.AST) -> str | None:
    """De key van een `store_get('...')`; na de controle in `ontleed` is die altijd letterlijk."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "store_get":
        arg = node.args[0] if node.args else None
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    return None


def _namen(doel: ast.AST) -> tuple[str, ...]:
    """De namen die een toewijzing raakt: `a, b = ...` beide, `df['x'] = ...` en `t.loc[i, 'y'] = ...` de tabel zelf,
    niet de namen in de index."""
    if isinstance(doel, ast.Name):
        return (doel.id,)
    if isinstance(doel, (ast.Tuple, ast.List)):
        return tuple(n for deel in doel.elts for n in _namen(deel))
    if isinstance(doel, (ast.Starred, ast.Subscript, ast.Attribute)):
        return _namen(doel.value)
    return ()


def _stromen(tree: ast.AST) -> Iterator[tuple[tuple[str, ...], ast.AST]]:
    """Elke plek waar data een naam in gaat: (de namen, de expressie waar ze vandaan komt)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            yield tuple(n for doel in node.targets for n in _namen(doel)), node.value
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            yield _namen(node.target), node.value
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            yield _namen(node.target), node.iter
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            yield _namen(node.optional_vars), node.context_expr
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _VULLERS:
            yield _namen(node.func.value), ast.Tuple(elts=[*node.args, *(k.value for k in node.keywords)])


@dataclass(frozen=True)
class _Stroom:
    """Een toewijzing, eenmalig gelezen: welke namen ze vult, welke namen ze leest en welke store_get-keys erin staan."""

    namen: tuple[str, ...]
    leest: frozenset[str]
    keys: frozenset[str]


def _stroom(namen: tuple[str, ...], bron: ast.AST) -> _Stroom:
    leest = {n.id for n in ast.walk(bron) if isinstance(n, ast.Name)}
    keys = {key for n in ast.walk(bron) if (key := _store_get_key(n)) is not None}
    return _Stroom(namen, frozenset(leest), frozenset(keys))


def _stroomkeys(stroom: _Stroom, herkomst: dict[str, frozenset[str]]) -> frozenset[str]:
    """De keys die een toewijzing nu in haar namen zet: haar eigen store_get-keys plus de herkomst van wat ze leest."""
    return stroom.keys.union(*(herkomst.get(naam, frozenset()) for naam in stroom.leest))


def _herkomst(tree: ast.AST, data_key: str | None) -> dict[str, frozenset[str]]:
    """Per naam de keys waar hij uit leest, over alle toewijzingen tot er niets meer bijkomt; `df` is `data_key`.

    Een werklijst (#1018): groeit de herkomst van een naam, dan komen alleen de toewijzingen die die naam lezen opnieuw
    aan de beurt. Elke naam groeit hooguit zo vaak als het script keys heeft, dus een keten in omgekeerde volgorde
    (`x0 = x1`, `x1 = x2`, ...) kost lineair werk in plaats van een ronde per schakel.
    """
    herkomst: dict[str, frozenset[str]] = {"df": frozenset({data_key})} if data_key else {}
    stromen = [_stroom(namen, bron) for namen, bron in _stromen(tree)]
    lezers: dict[str, list[int]] = {}
    for i, stroom in enumerate(stromen):
        for naam in stroom.leest:
            lezers.setdefault(naam, []).append(i)
    wachtrij = deque(range(len(stromen)))
    in_wachtrij = set(wachtrij)
    while wachtrij:
        i = wachtrij.popleft()
        in_wachtrij.discard(i)
        keys = _stroomkeys(stromen[i], herkomst)
        for naam in stromen[i].namen:
            if keys <= (oud := herkomst.get(naam, frozenset())):
                continue
            herkomst[naam] = oud | keys
            for j in lezers.get(naam, ()):
                if j not in in_wachtrij:
                    wachtrij.append(j)
                    in_wachtrij.add(j)
    return herkomst


def _klassenamen(tree: ast.AST) -> frozenset[str]:
    """Namen die een pandas-klasse dragen (`DF = pd.DataFrame`), zodat `DF.join(a, b)` als tabel-join telt (#1019)."""
    return frozenset(
        naam
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and _is_klasse(node.value, frozenset())
        for doel in node.targets
        for naam in _namen(doel)
    )


def _is_klasse(node: ast.AST, klassenamen: frozenset[str]) -> bool:
    """`pd.DataFrame`, `pd.Series` (of een attribuut met die naam), of een naam die zo'n klasse draagt."""
    if isinstance(node, ast.Attribute):
        return node.attr in _TABELKLASSEN
    return isinstance(node, ast.Name) and node.id in klassenamen


def _is_tabel_join(ontvanger: ast.AST, bronkeys: dict[ast.AST, frozenset[str]], klassenamen: frozenset[str]) -> bool:
    """Een `join` op een tabel: het object leest uit een key, of is de klasse zelf (`pd.DataFrame.join(a, b)`).

    `", ".join(...)` of `sep.join(...)` is een string en telt niet.
    """
    return _is_klasse(ontvanger, klassenamen) or bool(bronkeys[ontvanger])


def _van_onder_naar_boven(tree: ast.AST) -> Iterator[ast.AST]:
    """Elke knoop na al zijn kinderen, zonder recursie: een keten `a.merge(b).merge(c)...` kan duizenden diep zijn."""
    stapel: list[tuple[ast.AST, bool]] = [(tree, False)]
    while stapel:
        node, kinderen_gedaan = stapel.pop()
        if kinderen_gedaan:
            yield node
            continue
        stapel.append((node, True))
        stapel.extend((kind, False) for kind in ast.iter_child_nodes(node))


def _bronkeys(tree: ast.AST, herkomst: dict[str, frozenset[str]]) -> dict[ast.AST, frozenset[str]]:
    """Per knoop de keys waar die expressie uit leest: de herkomst van elke naam erin plus elke store_get erin.

    Eén pass van onder naar boven (#1018): een geneste keten van koppelingen kost zo lineair werk, niet een pass per
    koppeling over alles eronder.
    """
    uit: dict[ast.AST, frozenset[str]] = {}
    for node in _van_onder_naar_boven(tree):
        keys = frozenset().union(*(uit[kind] for kind in ast.iter_child_nodes(node)))
        if isinstance(node, ast.Name):
            keys |= herkomst.get(node.id, frozenset())
        elif (key := _store_get_key(node)) is not None:
            keys |= {key}
        uit[node] = keys
    return uit


def _koppelingen(tree: ast.AST, herkomst: dict[str, frozenset[str]]) -> tuple[Koppeling, ...]:
    """Elke merge, join of concat waarvan de aanroep (object, argumenten, keywords) uit twee of meer keys leest."""
    klassenamen = _klassenamen(tree)
    bronkeys = _bronkeys(tree, herkomst)
    uit = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        aanroep = node.func.attr
        if aanroep not in _KOPPELAANROEPEN:
            continue
        if aanroep == "join" and not _is_tabel_join(node.func.value, bronkeys, klassenamen):
            continue
        if len(keys := bronkeys[node]) >= 2:
            uit.append(Koppeling(aanroep, keys))
    return tuple(uit)


def ontleed(code: str, data_key: str | None = None) -> Script:
    """Controleer `code`; Geweigerd (of SyntaxError) als het niet mag draaien.

    `data_key` is de key achter `df`: zo weet de controle uit welke keys een merge, join of concat leest.
    """
    tree = ast.parse(code)
    keys: list[str] = []
    leest = False
    for node in ast.walk(tree):
        if wat := _verboden(node):
            raise _niet_toegestaan(wat)
        if isinstance(node, ast.Name) and node.id in ("df", "store_get"):
            leest = True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "store_get":
            keys.append(_store_key(node))
    if _hardcoded(tree):
        raise Geweigerd(
            "Script bevat een literal datastructuur met ≥6 getallen. "
            "Dit ziet eruit als overgetypte data. Lees data via df of store_get(key)."
        )
    if not leest:
        raise Geweigerd("Script leest geen data. Lees data via `df` of `store_get(key)`; typ nooit data over.")
    return Script(keys=tuple(dict.fromkeys(keys)), koppelingen=_koppelingen(tree, _herkomst(tree, data_key)))
