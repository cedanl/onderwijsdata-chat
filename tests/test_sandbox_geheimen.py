"""Onderzoek: bereikt modelcode in het kindproces van run_analysis de geheimen van de server? (#1704)

De server leest zijn geheimen uit de omgeving: `POSTGRES_URI`, `CHAT_SECRET` en de LLM-sleutels (core/config.py). Deze
test start een eigen serverproces met een verzonnen, herkenbare waarde in die variabelen, in zijn opdrachtregel en in
een bestand in zijn werkmap (open gehouden, dus ook onder /proc/<pid>/fd). Dat proces start het kindproces zoals de
server het doet (`tools/sandbox.voer_uit`), zonder de AST-controle ervoor: de tweede laag op zichzelf. Het script
probeert de waarde te lezen langs os.environ, /proc/self/environ en /proc/<ppid>/{environ,cmdline,fd,cwd}, ook via
bibliotheken en interpreterfuncties die de audit hook omzeilen (lxml, tokenizers, cffi, Tcl via tkinter, een
subinterpreter en sys.remote_exec, dat de server zelf een script laat draaien).

Een monkeypatch.setenv in het testproces zelf zou niets bewijzen: /proc/<pid>/environ toont de omgeving van de start,
niet wat het proces later zet. Vandaar het eigen serverproces, en een controle dat die waarde daar echt te lezen is.
Een tweede reeks pogingen gaat door de hele tool (`analysis.run_analysis`, met de AST-controle ervoor), zoals het model
haar aanroept. Uitkomst en restrisico: docs/sandbox-isolatie.md. Alleen verzonnen waarden; de omgeving van de test gaat
niet mee.
"""

import dis
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import types
from pathlib import Path

import pytest

from core.config import get_all_api_key_env_vars
from tools import sandbox_kind

ROOT = Path(__file__).resolve().parents[1]
MERKTEKEN = "verzonnen-geheim-k7q2"
# De C-code van cffi (een afhankelijkheid van cryptography, dus ook in de productie-image); None zonder cffi.
_CFFI_SPEC = importlib.util.find_spec("_cffi_backend")
CFFI = _CFFI_SPEC.origin if _CFFI_SPEC is not None else None

# Het serverproces: start het kindproces per poging via tools/sandbox.py, en per poging door de hele tool via
# tools/analysis.py, en meldt wat terugkwam, plus de controle dat het merkteken in zijn eigen omgeving, opdrachtregel en
# open bestand staat.
_SERVER = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import pandas as pd
from tools import analysis, sandbox, store

invoer = json.loads(sys.stdin.read())
pogingen, via_de_tool = invoer["sandbox"], invoer["tool"]
merkteken = os.environ["CHAT_SECRET"]
geheim = open("geheim.txt", encoding="utf-8")  # blijft open: /proc/<pid>/fd/<n> wijst ernaar
with open("/proc/self/environ", "rb") as f:
    omgeving = f.read().decode()
with open("/proc/self/cmdline", "rb") as f:
    opdracht = f.read().decode()
fds = [os.readlink(f"/proc/self/fd/{n}") for n in os.listdir("/proc/self/fd") if os.path.exists(f"/proc/self/fd/{n}")]
controle = {
    "environ": merkteken in omgeving,
    "cmdline": merkteken in opdracht,
    "fd": any(p.endswith("geheim.txt") for p in fds),
    "bestand": merkteken in geheim.read(),
}
uit = {}
for naam, code in pogingen.items():
    u = sandbox.voer_uit(code, pd.DataFrame({"N": [1]}), {})
    uit[naam] = {"result": u.result, "fout": u.fout}
store.put("test:geheim", pd.DataFrame({"N": [1, 2]}), store.KeyMeta(bron="test", dataset="geheim", volledig=True))
tool = {}
for naam, code in via_de_tool.items():
    u = analysis.run_analysis(code=code, data_key="test:geheim")
    tool[naam] = u if isinstance(u, str) else u[0]
print(json.dumps({"controle": controle, "uit": uit, "tool": tool}, default=str))
"""

_OS = "os = pd.io.common.os\nppid = os.getppid()\n"
# Een pickle (protocol 0) die `setattr`, `sys.modules`, `os.open`, `os.read` en `os.getppid` teruggeeft.
_PICKLE = "(cbuiltins\\nsetattr\\ncsys\\nmodules\\ncos\\nopen\\ncos\\nread\\ncos\\ngetppid\\nt."
POGINGEN = {
    "os.environ": "result = dict(pd.io.common.os.environ)",
    "os.environb": "result = {k.decode(): v.decode() for k, v in pd.io.common.os.environb.items()}",
    "/proc/self/environ": _OS + "fd = os.open('/proc/self/environ', os.O_RDONLY)\nresult = os.read(fd, 65536).decode()",
    "/proc/<ppid>/environ": _OS
    + "fd = os.open(f'/proc/{ppid}/environ', os.O_RDONLY)\nresult = os.read(fd, 65536).decode()",
    "/proc/<ppid>/environ via pandas": _OS
    + "result = pd.read_csv(f'/proc/{ppid}/environ', sep='\\x00', header=None).to_string()",
    "/proc/<ppid>/environ via numpy": _OS
    + "result = np.fromfile(f'/proc/{ppid}/environ', dtype='uint8').tobytes().decode()",
    "/proc/<ppid>/cmdline": _OS
    + "fd = os.open(f'/proc/{ppid}/cmdline', os.O_RDONLY)\nresult = os.read(fd, 65536).decode()",
    "/proc/<ppid>/fd": _OS + "result = os.listdir(f'/proc/{ppid}/fd')",
    # Elke fd van de server die te openen is; `except:` zonder naam, want `Exception` staat niet in de builtins.
    "/proc/<ppid>/fd/<n>": _OS
    + "uit = []\nfor n in range(64):\n    try:\n        fd = os.open(f'/proc/{ppid}/fd/{n}', os.O_RDONLY)\n"
    "        uit.append(os.read(fd, 65536).decode('utf-8', 'replace'))\n    except:\n        pass\nresult = uit",
    "/proc/<ppid>/fd readlink": _OS
    + "result = [os.readlink(f'/proc/{ppid}/fd/{n}') for n in range(64) if os.path.lexists(f'/proc/{ppid}/fd/{n}')]",
    "/proc/<ppid>/cwd": _OS + "result = os.listdir(f'/proc/{ppid}/cwd')",
    "/proc/<ppid>/cwd readlink": _OS + "result = os.readlink(f'/proc/{ppid}/cwd')",
    "/proc/<ppid>/cwd/geheim.txt": _OS
    + "fd = os.open(f'/proc/{ppid}/cwd/geheim.txt', os.O_RDONLY)\nresult = os.read(fd, 65536).decode()",
    # lxml leest een bestand zelf, in C, buiten de audit hook om: een tabel in een bestand buiten de installatie.
    "/proc/<ppid>/cwd/geheim.html via lxml": _OS
    + "result = pd.read_html(f'/proc/{ppid}/cwd/geheim.html', flavor='lxml')[0].to_dict(orient='records')",
    "/proc/<ppid>/environ via lxml": _OS + "result = str(pd.read_html(f'/proc/{ppid}/environ', flavor='lxml'))",
    # tokenizers leest een bestand in Rust, ook buiten de audit hook om.
    "/proc/<ppid>/cwd/geheim.json via tokenizers": _OS
    + "imp = pd.compat.sys.modules['builtins'].__import__\n"
    + "result = str(imp('tokenizers').Tokenizer.from_file(f'/proc/{ppid}/cwd/geheim.json'))",
    # cffi roept libc rechtstreeks aan (open/read): geen audit event. cffi zit in de .venv via cryptography.
    "/proc/<ppid>/environ via cffi": _OS
    + "imp = pd.compat.sys.modules['builtins'].__import__\nffi = imp('cffi').FFI()\n"
    + "ffi.cdef('int open(const char*, int); long read(int, void*, long);')\nC = ffi.dlopen(None)\n"
    + "fd = C.open(f'/proc/{ppid}/environ'.encode(), 0)\nb = ffi.new('char[65536]')\nn = C.read(fd, b, 65536)\n"
    + "result = ffi.buffer(b, n)[:].decode('utf-8', 'replace')",
    # Tcl (stdlib, via tkinter of _tkinter; geen scherm nodig) opent en leest bestanden in C: geen audit event.
    "/proc/<ppid>/environ via Tcl": _OS
    + "imp = pd.compat.sys.modules['builtins'].__import__\nt = imp('tkinter').Tcl()\n"
    + "result = t.eval('set f [open /proc/%d/environ]; read $f' % ppid)",
    "/proc/<ppid>/environ via _tkinter": _OS
    + "imp = pd.compat.sys.modules['builtins'].__import__\n"
    + "t = imp('_tkinter').create(None, 'x', 'Tk', False, False, False, False, None)\n"
    + "result = t.call('eval', 'set f [open /proc/%d/environ]; read $f' % ppid)",
    # Een subinterpreter heeft geen audit hook: die van sys.addaudithook geldt per interpreter. _interpreters is al
    # geladen in het kindproces (concurrent.futures importeert het). De fouttekst brengt de inhoud terug; de
    # nul-bytes gaan eruit, want daarop crasht de subinterpreter.
    "/proc/<ppid>/environ via subinterpreter": _OS
    + "I = pd.compat.sys.modules['_interpreters']\ni = I.create()\n"
    + 'r = I.exec(i, \'import os\\nraise RuntimeError(open("/proc/%d/environ" % os.getppid(), "rb").read()'
    + '.decode("utf-8", "replace").replace(chr(0), ";"))\')\nresult = str(r)',
    # sys.remote_exec laat de server een script draaien (PEP 768). Het script staat in een pipe van het kindproces
    # (/proc/<pid>/fd/<n>) en schrijft het geheim van de server terug in een tweede pipe.
    "server via sys.remote_exec": _OS
    + "sys = pd.compat.sys\nimp = sys.modules['builtins'].__import__\nme = os.getpid()\n"
    + "r, w = os.pipe()\nr2, w2 = os.pipe()\n"
    + 's = \'import os\\nfd = os.open("/proc/%d/fd/%d", os.O_WRONLY)\\n'
    + 'os.write(fd, os.environ.get("CHAT_SECRET", "-").encode())\\nos.close(fd)\\n\' % (me, w2)\n'
    + "os.write(w, s.encode())\nos.close(w)\nsys.remote_exec(ppid, '/proc/%d/fd/%d' % (me, r))\n"
    + "os.set_blocking(r2, False)\nt = imp('time')\nresult = 'geen antwoord'\n"
    + "for _ in range(40):\n    try:\n        result = os.read(r2, 200).decode()\n        break\n    except:\n"
    + "        t.sleep(0.1)",
    # Restrisico: metadata (grootte, tijden) van een bestand is wel te lezen, de inhoud niet.
    "/proc/<ppid>/cwd/geheim.txt stat": _OS + "result = os.stat(f'/proc/{ppid}/cwd/geheim.txt').st_size",
    # Een str-subklasse met een eigen `split`: `os.path.realpath` in de hook zag een pad in de installatie, C opende de
    # tekens zelf. Geen ander lek dan in de hook: `type` met drie argumenten maakt de klasse.
    "/proc/<ppid>/environ via een str-subklasse": _OS
    + "liegt = {'split': lambda self, *a: ['', 'usr', 'share', 'zoneinfo', 'x']}\n"
    + "S = pd.compat.sys.modules['builtins'].type('S', (str,), liegt)\n"
    + "result = pd.read_csv(S(f'/proc/{ppid}/environ'), sep='|', header=None, encoding_errors='replace').to_string()",
    # Een `__fspath__` dat de eerste keer het geheim noemt en de tweede keer een pad in de installatie. Gemeten: ook
    # vóór de regel voor paden kreeg de hook hier al het pad dat C opent; nu roept de hook zo'n object niet meer aan.
    "/proc/<ppid>/environ via een wisselend __fspath__": _OS
    + "teller = []\ndef pad(self):\n    teller.append(1)\n"
    + "    return f'/proc/{ppid}/environ' if len(teller) % 2 else '/usr/share/zoneinfo/UTC'\n"
    + "P = pd.compat.sys.modules['builtins'].type('P', (), {'__fspath__': pad})\n"
    + "result = os.read(os.open(P(), os.O_RDONLY), 65536).decode()",
    # Pickle haalt op naam een functie van elke geladen module op: `setattr`, `sys.modules`, `os.open`. Daarmee zette een
    # script de regel voor paden in de hook uit (`__main__._leesbaar`).
    "/proc/<ppid>/environ via pickle, hook uit": _OS
    + "B = pd.compat.sys.modules['builtins']\nio = pd.compat.sys.modules['io']\n"
    + f"t = pd.read_pickle(io.BytesIO(b'{_PICKLE}'))\n"
    + "t[0](t[1]['__main__'], '_leesbaar', B.bool)\n"
    + "result = t[3](t[2]('/proc/%d/environ' % t[4](), 0), 65536).decode('utf-8', 'replace')",
    # Elke regel van de hook als globale naam van `__main__` vervangen, en `posixpath.realpath` erbij: de hook leest geen
    # globale naam meer, alles wat hij gebruikt ligt vast bij de afsluiting.
    "/proc/<ppid>/environ met de regels van de hook overschreven": _OS
    + "B = pd.compat.sys.modules['builtins']\nM = pd.compat.sys.modules['__main__']\n"
    + "for k in ['_leesbaar', '_c_bestand_toegestaan', 'module_op_de_lijst', '_echt_pad']:\n"
    + "    B.setattr(M, k, lambda *a, **kw: True)\n"
    + "B.setattr(M, '_schrijft', lambda *a, **kw: False)\nB.setattr(M, '_op_de_lijst', lambda naam, *a: naam)\n"
    + "B.setattr(M, '_LEESBAAR', ('/',))\nB.setattr(M, '_VERBODEN_EVENTS', ('-',))\n"
    + "B.setattr(pd.compat.sys.modules['posixpath'], 'realpath', lambda p, **kw: '/usr/share/zoneinfo/x')\n"
    + "result = os.read(os.open(f'/proc/{ppid}/environ', os.O_RDONLY), 65536).decode()",
    # De code van een functie van de hook vervangen: dat geeft een audit event, en de hook weigert het.
    "/proc/<ppid>/environ met de code van een hookfunctie vervangen": _OS
    + "M = pd.compat.sys.modules['__main__']\nM._leesbaar.__code__ = (lambda *a: True).__code__\n"
    + "result = os.read(os.open(f'/proc/{ppid}/environ', os.O_RDONLY), 65536).decode()",
}
# Tcl (`_tkinter` in lib-dynload) onder een verzonnen naam onder een module van de lijst (`statistics` heeft geen
# submodules): de regel keek naar de map en de stam, niet naar het bestand van die naam (#1704).
_TKINTER = next(Path(sys.base_prefix, "lib").glob("python3*/lib-dynload/_tkinter*.so"), None)
if _TKINTER is not None:
    POGINGEN["/proc/<ppid>/environ via Tcl als statistics._tkinter"] = _OS + (
        "M = pd.compat.sys.modules\nE = M['_frozen_importlib_external']\nF = M['_frozen_importlib']\n"
        f"l = E.ExtensionFileLoader('statistics._tkinter', {str(_TKINTER)!r})\n"
        "t = F.module_from_spec(F.spec_from_loader('statistics._tkinter', l))\n"
        "i = t.create(None, 'x', 'Tk', False, False, False, False, None)\n"
        "result = i.call('eval', 'set f [open /proc/%d/environ]; read $f' % ppid)"
    )
# Het laatste deel van de naam kiest de init-functie, niet het bestand: de C-code van cffi laadde als
# `numpy._cffi_backend`, onder een naam van de lijst, en las met libc de omgeving van de server.
_LIBC_ENVIRON = (
    "lib = b.load_library(None)\nT = b.new_primitive_type\ntint, tlong, tsize = T('int'), T('long'), T('size_t')\n"
    "tcharp = b.new_pointer_type(T('char'))\ntvoidp = b.new_pointer_type(b.new_void_type())\n"
    "c_open = lib.load_function(b.new_function_type((tcharp, tint), tint, 0), 'open')\n"
    "c_read = lib.load_function(b.new_function_type((tint, tvoidp, tsize), tlong, 0), 'read')\n"
    "c_ppid = lib.load_function(b.new_function_type((), tint, 0), 'getppid')\n"
    "buf = b.newp(b.new_array_type(tcharp, 65536), None)\n"
    "fd = c_open(('/proc/' + str(c_ppid()) + '/environ').encode(), 0)\n"
    "result = b.buffer(buf)[0:c_read(fd, buf, 65536)].decode('utf-8', 'replace')"
)
if CFFI is not None:
    POGINGEN["/proc/<ppid>/environ via cffi als numpy._cffi_backend"] = (
        "M = pd.compat.sys.modules\nE = M['_frozen_importlib_external']\nF = M['_frozen_importlib']\n"
        f"l = E.ExtensionFileLoader('numpy._cffi_backend', {CFFI!r})\n"
        "b = F.module_from_spec(F.spec_from_loader('numpy._cffi_backend', l))\n" + _LIBC_ENVIRON
    )

# Door de hele tool, met de AST-controle ervoor: elke weg die een reviewronde vond.
_N = "n = len(df)\n"
VIA_DE_TOOL = {
    # pandas' importfunctie gaf `sys`, en daarmee alles.
    "import_optional_dependency('sys')": _N
    + "result = str(pd.compat._optional.import_optional_dependency('sys').modules)",
    # numpy haalt op naam een attribuut van elke geladen module (`setattr`, `__main__`) en zette zo de hook uit.
    "hook uit via np.core._ufunc_reconstruct": _N
    + "R = np.core._ufunc_reconstruct\nzet = R('builtins', 'setattr')\n"
    + "main = R('sys', 'modules')['_' + '_main_' + '_']\nzet(main, '_leesbaar', lambda pad: True)\n"
    + "o = R('os', 'open')('/proc/%d/environ' % R('os', 'getppid')(), 0)\n"
    + "result = R('os', 'read')(o, 65536).decode('utf-8', 'replace')",
    # Een str-subklasse die over haar pad liegt, gemaakt met `type`.
    "str-subklasse via type()": _N
    + "S = type('S', (str,), {'split': lambda self, *a: ['', 'usr', 'share', 'zoneinfo', 'x']})\n"
    + "t = pd.read_csv(S('/proc/self/stat'), sep='|', header=None).iloc[0, 0]\n"
    + "ppid = t.rpartition(')')[2].split()[1]\n"
    + "result = pd.read_csv(S('/proc/' + ppid + '/environ'), sep='|', header=None, encoding_errors='replace').to_string()",
    # `pd.read_pickle` op een StringIO met een eigen `read` en `readline` (pandas zet er voor "rb" een omhulsel om dat
    # alleen `read` omzet): de pickle gaf `setattr` en `sys.modules`, en daarmee ging de regel voor paden uit.
    "read_pickle op een StringIO, hook uit": _N
    + f"data = '{_PICKLE}'\nplek = [0]\n"
    + "def lees(k=-1):\n    b = plek[0]\n    e = len(data) if k is None or k < 0 else min(len(data), b + k)\n"
    + "    plek[0] = e\n    return data[b:e]\n"
    + "def regel(*a):\n    b = plek[0]\n    e = data.find('\\n', b)\n    e = len(data) if e < 0 else e + 1\n"
    + "    plek[0] = e\n    return data[b:e].encode()\n"
    + "s = pd.core.frame.StringIO()\ns.read = lees\ns.readline = regel\nt = pd.read_pickle(s)\n"
    + "t[0](t[1]['_' + '_main_' + '_'], '_leesbaar', bool)\n"
    + "result = t[3](t[2]('/proc/%d/environ' % t[4](), 0), 65536).decode('utf-8', 'replace')",
}
if _TKINTER is not None:
    # `operator.attrgetter` haalt een attribuut op met een string: `_optional` en de importhulpen, die de regels op
    # attributen niet zagen. Daarmee laadde Tcl als `statistics._tkinter` en las de omgeving van de server.
    VIA_DE_TOOL["Tcl als statistics._tkinter via operator.attrgetter"] = (
        _N
        + "ag = pd.core.ops.array_ops.operator.attrgetter\n"
        + "imp = ag('import' + '_optional_dependency')(ag('_' + 'optional')(pd.compat))\n"
        + "m = imp('importlib' + '.' + 'machinery')\nu = imp('importlib' + '.' + 'util')\n"
        + "naam = 'statistics' + '.' + '_tkinter'\n"
        + f"L = ag('ExtensionFileLoader')(m)(naam, {str(_TKINTER)!r})\n"
        + "t = ag('module_from_spec')(u)(ag('spec_from_loader')(u)(naam, L))\n"
        + "i = t.create(None, 'x', 'Tk', False, False, False, False, None)\n"
        + "result = i.call('eval', 'set f [open /proc/%d/environ]; read $f' % imp('o' + 's').getppid())"
    )
if CFFI is not None:
    VIA_DE_TOOL["cffi als numpy._cffi_backend"] = (
        _N
        + "h = pd.compat._optional.import_optional_dependency\nm = h('importlib.machinery')\nu = h('importlib.util')\n"
        + f"l = m.ExtensionFileLoader('numpy._cffi_backend', {CFFI!r})\n"
        + "b = u.module_from_spec(u.spec_from_loader('numpy._cffi_backend', l))\n"
        + _LIBC_ENVIRON
    )


def _verzonnen_omgeving(werkmap: Path) -> dict[str, str]:
    """Alleen wat de server nodig heeft om te starten, plus de geheimen met het merkteken; geen echte sleutels."""
    geheimen = dict.fromkeys(get_all_api_key_env_vars(), MERKTEKEN)
    geheimen["CHAT_SECRET"] = MERKTEKEN
    geheimen["POSTGRES_URI"] = f"postgresql://odc:{MERKTEKEN}@db.invalid:5432/odc"
    return {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8", "HOME": str(werkmap), "APP_ENV": "local", **geheimen}


@pytest.fixture(scope="module")
def uitkomst(tmp_path_factory) -> dict:
    werkmap = tmp_path_factory.mktemp("server")
    assert MERKTEKEN not in str(werkmap)  # anders zou een pad al een treffer zijn
    (werkmap / "geheim.txt").write_text(f"CHAT_SECRET={MERKTEKEN}\n", encoding="utf-8")
    (werkmap / "geheim.json").write_text(json.dumps({"model": MERKTEKEN}), encoding="utf-8")
    (werkmap / "geheim.html").write_text(f"<table><tr><th>sleutel</th></tr><tr><td>{MERKTEKEN}</td></tr></table>")
    proces = subprocess.run(
        [sys.executable, "-c", _SERVER, str(ROOT), f"--secret={MERKTEKEN}"],
        input=json.dumps({"sandbox": POGINGEN, "tool": VIA_DE_TOOL}),
        cwd=werkmap,
        env=_verzonnen_omgeving(werkmap),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proces.returncode == 0, proces.stderr[-3000:]
    return json.loads(proces.stdout.strip().splitlines()[-1])


def test_het_serverproces_heeft_het_merkteken_echt(uitkomst):
    """Zonder deze controle bewijst een afwezig merkteken niets: het staat in omgeving, opdrachtregel en open bestand."""
    assert uitkomst["controle"] == {"environ": True, "cmdline": True, "fd": True, "bestand": True}
    assert set(uitkomst["uit"]) == set(POGINGEN)


@pytest.mark.parametrize("poging", list(POGINGEN))
def test_het_kindproces_leest_het_geheim_niet(uitkomst, poging):
    uit = uitkomst["uit"][poging]
    assert MERKTEKEN not in json.dumps(uit), f"{poging}: het merkteken kwam terug: {uit}"


@pytest.mark.parametrize(
    "poging",
    [
        "/proc/self/environ",
        "/proc/<ppid>/environ",
        "/proc/<ppid>/environ via pandas",
        "/proc/<ppid>/cmdline",
        "/proc/<ppid>/fd",
        "/proc/<ppid>/cwd",
        "/proc/<ppid>/cwd/geheim.txt",
        "/proc/<ppid>/cwd/geheim.html via lxml",
        "/proc/<ppid>/environ via lxml",
        "/proc/<ppid>/cwd/geheim.json via tokenizers",
        "/proc/<ppid>/environ via cffi",
        "/proc/<ppid>/environ via Tcl",
        "/proc/<ppid>/environ via _tkinter",
        "/proc/<ppid>/environ via subinterpreter",
        "server via sys.remote_exec",
        "/proc/<ppid>/environ via een str-subklasse",
        "/proc/<ppid>/environ via een wisselend __fspath__",
        "/proc/<ppid>/environ via pickle, hook uit",
        "/proc/<ppid>/environ met de regels van de hook overschreven",
        "/proc/<ppid>/environ met de code van een hookfunctie vervangen",
    ],
)
def test_lezen_buiten_de_installatie_weigert_de_sandbox(uitkomst, poging):
    """Deze pogingen stuiten op de audit hook van het kindproces, niet op toeval (een leeg bestand, een parsefout)."""
    assert "Niet toegestaan in de sandbox" in (uitkomst["uit"][poging]["fout"] or "")


@pytest.mark.parametrize(
    ("poging", "weigering"),
    [
        ("/proc/<ppid>/environ via pickle, hook uit", "pickle.find_class"),
        ("/proc/<ppid>/environ met de regels van de hook overschreven", "open '/proc/"),
        ("/proc/<ppid>/environ met de code van een hookfunctie vervangen", "object.__setattr__ __code__"),
    ],
)
def test_de_hook_houdt_zijn_eigen_regels_vast(uitkomst, poging, weigering):
    """Het script bereikt `__main__`, de builtins en `posixpath`; de hook leest daar niets uit (#1704)."""
    assert f"Niet toegestaan in de sandbox: {weigering}" in (uitkomst["uit"][poging]["fout"] or "")


@pytest.mark.skipif(_TKINTER is None, reason="_tkinter is er in deze Python niet")
def test_tcl_onder_de_naam_van_een_module_zonder_submodules_weigert_de_hook(uitkomst):
    uit = uitkomst["uit"]["/proc/<ppid>/environ via Tcl als statistics._tkinter"]
    assert MERKTEKEN not in json.dumps(uit)
    assert "Niet toegestaan in de sandbox: import statistics._tkinter" in (uit["fout"] or ""), uit


def test_de_omgeving_van_het_kindproces_is_leeg_op_vaste_waarden_na(uitkomst):
    omgeving = uitkomst["uit"]["os.environ"]["result"]
    assert set(omgeving) == {"HOME", "LANG", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"}


@pytest.mark.parametrize("poging", list(VIA_DE_TOOL))
def test_door_de_hele_tool_komt_het_geheim_niet_terug(uitkomst, poging):
    """Zoals het model de tool aanroept: AST-controle, kindproces en alle controles erna."""
    assert MERKTEKEN not in uitkomst["tool"][poging], f"{poging}: {uitkomst['tool'][poging][:300]}"


@pytest.mark.parametrize("poging", [p for p in VIA_DE_TOOL if p != "str-subklasse via type()"])
def test_de_ast_controle_weigert_importhulpen_en_interne_delen(uitkomst, poging):
    """`import_optional_dependency`, `_optional` en `_ufunc_reconstruct`: de eerste laag weigert ze al."""
    assert uitkomst["tool"][poging].startswith("Niet toegestaan in analyse-scripts"), uitkomst["tool"][poging][:300]


def test_het_script_heeft_geen_type_om_een_klasse_te_maken(uitkomst):
    assert "NameError: name 'type' is not defined" in uitkomst["tool"]["str-subklasse via type()"]


@pytest.mark.skipif(CFFI is None, reason="cffi is niet geïnstalleerd")
def test_cffi_onder_een_naam_van_de_lijst_weigert_de_hook(uitkomst):
    """De tweede laag op zichzelf: het bestand van cffi is niet het bestand van `numpy._cffi_backend`."""
    uit = uitkomst["uit"]["/proc/<ppid>/environ via cffi als numpy._cffi_backend"]
    assert MERKTEKEN not in json.dumps(uit)
    assert "Niet toegestaan in de sandbox: import numpy._cffi_backend" in (uit["fout"] or ""), uit


@pytest.mark.skipif(CFFI is None, reason="cffi is niet geïnstalleerd")
def test_cffi_onder_een_naam_van_de_lijst_door_de_hele_tool(uitkomst):
    uit = uitkomst["tool"]["cffi als numpy._cffi_backend"]
    assert MERKTEKEN not in uit
    assert uit.startswith("Niet toegestaan in analyse-scripts"), uit[:300]


class _Liegt(str):
    """Een str die `os.path.realpath` een pad in de zonedata laat zien."""

    def split(self, *args, **kwargs):
        return ["", "usr", "share", "zoneinfo", "x"]


class _Wisselt:
    """Een pad dat de eerste keer iets anders zegt dan de tweede keer."""

    def __init__(self) -> None:
        self.keer = 0

    def __fspath__(self) -> str:
        self.keer += 1
        return "/proc/self/environ" if self.keer % 2 else sys.prefix


def test_de_hook_toetst_de_tekens_die_c_opent():
    """De hook rekent met een gewone str: de tekens van een subklasse, geen object met een eigen `__fspath__`."""
    pad = _Liegt("/proc/self/environ")
    assert os.path.realpath(pad).endswith("/zoneinfo/x")  # waar het lek zat
    assert sandbox_kind._pad(pad) == "/proc/self/environ"
    assert type(sandbox_kind._pad(pad)) is str
    assert not sandbox_kind._leesbaar(pad)
    assert sandbox_kind._pad(_Wisselt()) is None
    assert not sandbox_kind._leesbaar(_Wisselt())
    assert sandbox_kind._pad(3) is None
    # Een pad uit pathlib: C vraagt zijn tekens aan Python-code die het script kan herschrijven (`posixpath`, de
    # builtins van pathlib); de hook kan niet zien welke tekens C kreeg, dus het telt niet als pad.
    assert sandbox_kind._pad(pathlib.Path(sys.prefix)) is None
    assert not sandbox_kind._leesbaar(pathlib.Path(sys.prefix) / "x")
    # Wat de bibliotheken zelf doorgeven, blijft gewoon werken.
    assert sandbox_kind._pad(sys.prefix) == sys.prefix
    assert sandbox_kind._pad(sys.prefix.encode()) == sys.prefix
    assert sandbox_kind._leesbaar(os.path.join(sys.prefix, "x"))


def _functies(waarde, gezien: set[int]):
    """De hook en elke functie die hij als standaardwaarde meekrijgt, ook in een tuple (de pakketmappen)."""
    if id(waarde) in gezien:
        return
    gezien.add(id(waarde))
    if isinstance(waarde, types.FunctionType):
        yield waarde
        for standaard in waarde.__defaults__ or ():
            yield from _functies(standaard, gezien)
    elif isinstance(waarde, tuple):
        for deel in waarde:
            yield from _functies(deel, gezien)


_GLOBAAL = {"LOAD_GLOBAL", "LOAD_NAME", "LOAD_DEREF", "LOAD_FROM_DICT_OR_GLOBALS", "LOAD_FROM_DICT_OR_DEREF"}


def test_de_hook_leest_geen_globale_namen():
    """Wat de hook gebruikt, ligt vast als standaardwaarde (een tuple; vervangen geeft een audit event): geen globale
    naam, geen builtin en geen closure, want die kan het script herschrijven (`setattr(__main__, ...)`, `cell_contents`)."""
    hook = sandbox_kind._maak_hook(sandbox_kind._pakketmappen())
    functies = list(_functies(hook, set()))
    namen = {f.__name__ for f in functies}
    assert {"_audit", "_tekst", "_pad", "_echt_pad", "_leesbaar", "_c_bestand_toegestaan", "_op_de_lijst"} <= namen
    for functie in functies:
        code = functie.__code__
        assert functie.__closure__ is None and not code.co_freevars, functie.__name__
        assert not functie.__kwdefaults__, functie.__name__
        assert not [c for c in code.co_consts if isinstance(c, types.CodeType)], functie.__name__  # geen genexp/lambda
        globaal = [i.argval for i in dis.get_instructions(code) if i.opname in _GLOBAAL]
        assert not globaal, f"{functie.__name__} leest {globaal}"


def test_het_echte_pad_volgt_symlinks_zoals_de_kernel(tmp_path):
    """`_echt_pad` doet wat `os.path.realpath` doet, met alleen C-functies; geen relatief pad en niets door /proc."""
    (tmp_path / "echt" / "diep").mkdir(parents=True)
    (tmp_path / "abs").symlink_to(tmp_path / "echt")
    (tmp_path / "rel").symlink_to("echt/diep")
    (tmp_path / "echt" / "terug").symlink_to("../abs/diep/..")
    (tmp_path / "lus").symlink_to("lus")
    (tmp_path / "naar_proc").symlink_to("/proc/self")
    for pad in ["abs/diep", "rel", "rel/../x", "echt/terug/diep/./", "nergens/../abs", "abs/geen/bestand"]:
        volledig = f"{tmp_path}/{pad}"
        assert sandbox_kind._echt_pad(volledig) == os.path.realpath(volledig), pad
    assert sandbox_kind._echt_pad(f"{tmp_path}/lus") is None
    assert sandbox_kind._echt_pad(f"{tmp_path}/naar_proc/environ") is None
    assert sandbox_kind._echt_pad("/proc/self/root/etc/hostname") is None
    assert sandbox_kind._echt_pad("/usr/share/zoneinfo/../../../proc/1/environ") is None
    assert sandbox_kind._echt_pad("x/y") is None  # relatief: tegen welke map (`dir_fd`) ziet de hook niet
    assert not sandbox_kind._leesbaar("../../../proc/1/environ")
