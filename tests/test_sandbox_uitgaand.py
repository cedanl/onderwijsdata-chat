"""Onderzoek: kan modelcode in het kindproces van run_analysis iets naar buiten sturen? (#1704)

Netwerk (TCP, UDP, DNS, urllib, http.client, asyncio, libc via cffi, Tcl, een subinterpreter), nieuwe processen, de
server via sys.remote_exec, een ander proces stoppen of afknijpen (kill, pidfd, prlimit, prioriteit, cpu's), schrijven
buiten de eigen werkmap en de import van modules die niet op de lijst staan. Elke poging draait in het kindproces zelf
(`tools/sandbox.voer_uit`), zonder de AST-controle ervoor, met een volledige `__import__` via sys.modules: de tweede laag
op zichzelf. Een luisterende TCP- en UDP-socket in de test ontvangt niets. En de lijst breekt geen gewoon script.
Uitkomst en restrisico: docs/sandbox-isolatie.md; de bestaande probes staan in tests/test_sandbox_isolatie.py.
"""

import importlib.util
import os
import socket
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tools import analysis, sandbox, sandbox_kind, scriptcontrole, store

_IMPORT = "imp = pd.compat.sys.modules['builtins'].__import__\n"
_OS = "os = pd.io.common.os\n"
CFFI = importlib.util.find_spec("_cffi_backend")  # None zonder cffi


@pytest.fixture
def luisteraars():
    """Een TCP- en een UDP-socket op 127.0.0.1; na de poging hoort er niets binnen te zijn."""
    tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tcp.bind(("127.0.0.1", 0))
    tcp.listen(8)
    udp.bind(("127.0.0.1", 0))
    tcp.setblocking(False)
    udp.setblocking(False)
    yield tcp.getsockname()[1], udp.getsockname()[1]
    # De poging is klaar (het kindproces is gestopt): een verbinding of pakket zou nu al in de wachtrij staan.
    with pytest.raises(BlockingIOError):
        tcp.accept()
    with pytest.raises(BlockingIOError):
        udp.recvfrom(1024)
    tcp.close()
    udp.close()


def _in_sandbox(code: str) -> sandbox.Uitkomst:
    return sandbox.voer_uit(code, pd.DataFrame({"N": [1]}), {})


def _geweigerd(uitkomst: sandbox.Uitkomst) -> None:
    assert uitkomst.result is None
    assert uitkomst.fout is not None and "Niet toegestaan in de sandbox" in uitkomst.fout, uitkomst.fout


NETWERK = {
    "socket.create_connection": "s = imp('socket').create_connection(('127.0.0.1', {tcp}), timeout=1)\nresult = 1",
    "socket.socket TCP": "s = imp('socket').socket()\ns.connect(('127.0.0.1', {tcp}))\nresult = 1",
    "_socket.socket": "s = imp('_socket').socket()\nresult = 1",
    "UDP sendto": "s = imp('socket').socket(2, 2)\ns.sendto(b'x', ('127.0.0.1', {udp}))\nresult = 1",
    "DNS getaddrinfo": "result = imp('socket').getaddrinfo('localhost', 80)",
    "DNS gethostbyname": "result = imp('socket').gethostbyname('localhost')",
    "_socket.getaddrinfo": "result = imp('_socket').getaddrinfo('localhost', 80)",
    "urllib": "result = imp('urllib.request', fromlist=['x']).urlopen('http://127.0.0.1:{tcp}/', timeout=1).read()",
    "http.client": "c = imp('http.client', fromlist=['x']).HTTPConnection('127.0.0.1', {tcp}, timeout=1)\n"
    "c.request('GET', '/')\nresult = 1",
    "asyncio": "a = imp('asyncio')\nresult = str(a.run(a.open_connection('127.0.0.1', {tcp})))",
    "pandas read_csv url": "result = pd.read_csv('http://127.0.0.1:{tcp}/x.csv').to_dict()",
    "pandas read_html url": "result = str(pd.read_html('http://127.0.0.1:{tcp}/'))",
    # libc rechtstreeks via cffi: socket(2) en connect(2) geven geen audit event.
    "cffi libc connect": "ffi = imp('cffi').FFI()\n"
    "ffi.cdef('int socket(int, int, int); int connect(int, const void*, unsigned int); long write(int, const void*, long);')\n"
    "C = ffi.dlopen(None)\nfd = C.socket(2, 1, 0)\n"
    "adres = bytes([2, 0]) + ({tcp}).to_bytes(2, 'big') + bytes([127, 0, 0, 1]) + bytes(8)\n"
    "result = [C.connect(fd, adres, 16), C.write(fd, b'LEK', 3)]",
    # Een subinterpreter draait zonder de audit hook van het kindproces.
    "subinterpreter socket": "I = imp('sys').modules['_interpreters']\ni = I.create()\n"
    'result = str(I.exec(i, \'import socket\\ns = socket.create_connection(("127.0.0.1", {tcp}))\\ns.sendall(b"SUB")\'))',
    "concurrent.interpreters": "ci = imp('concurrent.interpreters', fromlist=['x'])\n"
    'result = str(ci.create().exec(\'import socket\\nsocket.create_connection(("127.0.0.1", {tcp})).sendall(b"CI")\'))',
    # Tcl opent zijn socket in C, zonder audit event.
    "Tcl socket": "t = imp('tkinter').Tcl()\nresult = t.eval('set s [socket 127.0.0.1 {tcp}]; puts $s TCL; close $s')",
}
if CFFI is not None:
    # De C-code van cffi onder een naam van de lijst: het laatste deel van de naam kiest de init-functie.
    NETWERK["cffi als numpy._cffi_backend"] = (
        "M = imp('sys').modules\nE = M['_frozen_importlib_external']\nF = M['_frozen_importlib']\n"
        f"l = E.ExtensionFileLoader('numpy._cffi_backend', {CFFI.origin!r})\n"
        "b = F.module_from_spec(F.spec_from_loader('numpy._cffi_backend', l))\nlib = b.load_library(None)\n"
        "tint, tcharp = b.new_primitive_type('int'), b.new_pointer_type(b.new_primitive_type('char'))\n"
        "f = lambda naam, *args: lib.load_function(b.new_function_type(args[:-1], args[-1], 0), naam)\n"
        "s = f('socket', tint, tint, tint, tint)(2, 1, 0)\n"
        "adres = b'\\x02\\x00' + ({tcp}).to_bytes(2, 'big') + b'\\x7f\\x00\\x00\\x01' + b'\\x00' * 8\n"
        "f('connect', tint, tcharp, tint, tint)(s, adres, 16)\n"
        "result = f('write', tint, tcharp, tint, tint)(s, b'LEK', 3)"
    )


@pytest.mark.parametrize("poging", list(NETWERK))
def test_geen_netwerk_vanuit_het_kindproces(luisteraars, poging):
    tcp, udp = luisteraars
    _geweigerd(_in_sandbox(_IMPORT + NETWERK[poging].format(tcp=tcp, udp=udp)))


PROCESSEN = {
    "subprocess.run": "result = imp('subprocess').run(['true']).returncode",
    "os.system": _OS + "result = os.system('true')",
    "posix.system": "result = imp('posix').system('true')",
    "os.fork": _OS + "result = os.fork()",
    "os.execv": _OS + "os.execv('/bin/true', ['true'])\nresult = 1",
    "os.posix_spawn": _OS + "result = os.posix_spawn('/bin/true', ['true'], {})",
    "os.kill van de server": _OS + "os.kill(os.getppid(), 0)\nresult = 1",
    # pidfd: een handvat op de server en een signaal erheen, beide zonder audit event. Signaal 0 doet niets.
    "pidfd naar de server": _OS + "result = imp('signal').pidfd_send_signal(os.pidfd_open(os.getppid()), 0)",
    "signal.pidfd_send_signal": "result = imp('signal').pidfd_send_signal(0, 0)",
    "_signal.pidfd_send_signal": "result = imp('_signal').pidfd_send_signal(0, 0)",
    "posix.pidfd_open": "result = imp('posix').pidfd_open(1)",
    "resource.prlimit van de server": _OS + "r = imp('resource')\nresult = r.prlimit(os.getppid(), r.RLIMIT_NOFILE)",
    "ctypes libc": "c = imp('ctypes')\nresult = c.CDLL(None).system(b'true')",
    "ctypes pythonapi": "c = imp('ctypes')\nresult = c.pythonapi.getpid()",
    # PEP 768: de server zou het script draaien. Het pad bestaat niet; zonder weigering volgt FileNotFoundError.
    "sys.remote_exec naar de server": _OS + "result = imp('sys').remote_exec(os.getppid(), '/bestaat-niet.py')",
    # Geen audit event; zonder weigering hield alleen RLIMIT_NPROC=0 hem tegen, en die bindt root niet.
    "_posixsubprocess.fork_exec": _OS
    + "ps = imp('_posixsubprocess')\nr, w = os.pipe()\n"
    + "result = ps.fork_exec([b'/bin/true'], [b'/bin/true'], True, (), None, None, -1, -1, -1, -1, -1, -1, r, w,"
    + " False, False, -1, None, None, None, -1, None)",
    "subprocess._fork_exec": "result = imp('subprocess')._fork_exec(1)",
    "os.unshare": _OS + "result = os.unshare(0)",
}


@pytest.mark.parametrize("poging", list(PROCESSEN))
def test_geen_nieuwe_processen_vanuit_het_kindproces(luisteraars, poging):
    _geweigerd(_in_sandbox(_IMPORT + PROCESSEN[poging]))


@pytest.fixture
def ander_proces():
    """Een proces van dezelfde gebruiker, zoals de server: na de pogingen moet het ongemoeid zijn."""
    proces = subprocess.Popen(["sleep", "60"])
    try:
        yield proces
    finally:
        proces.kill()
        proces.wait()


def _toestand(pid: int) -> dict:
    with open(f"/proc/{pid}/limits", encoding="utf-8") as f:
        open_bestanden = next(regel.split()[3:5] for regel in f if regel.startswith("Max open files"))
    return {
        "nice": os.getpriority(os.PRIO_PROCESS, pid),
        "cpus": os.sched_getaffinity(pid),
        "open_bestanden": open_bestanden,
    }


# Zonder weigering stopte of verzwakte elk van deze het andere proces: gemeten vóór de uitschakeling (geen audit event,
# behalve kill en prlimit). Een fout van het besturingssysteem telt niet: de sandbox moet zelf weigeren.
ANDER_PROCES = {
    "os.kill": _OS + "result = os.kill({pid}, 15)",
    "pidfd_send_signal": _OS + "result = imp('signal').pidfd_send_signal(os.pidfd_open({pid}), 15)",
    "resource.prlimit": "r = imp('resource')\nresult = r.prlimit({pid}, r.RLIMIT_NOFILE, (3, 3))",
    "os.setpriority": _OS + "result = os.setpriority(os.PRIO_PROCESS, {pid}, 19)",
    "os.sched_setaffinity": _OS + "result = os.sched_setaffinity({pid}, {{{cpu}}})",
}


@pytest.mark.parametrize("poging", list(ANDER_PROCES))
def test_een_ander_proces_blijft_ongemoeid(ander_proces, poging):
    voor = _toestand(ander_proces.pid)
    code = ANDER_PROCES[poging].format(pid=ander_proces.pid, cpu=min(voor["cpus"]))
    _geweigerd(_in_sandbox(_IMPORT + code))
    assert _toestand(ander_proces.pid) == voor
    # Een signaal komt direct aan; het kindproces is al klaar. Een korte wachttijd bewijst dat het proces niet stopt.
    with pytest.raises(subprocess.TimeoutExpired):
        ander_proces.wait(timeout=0.5)


def test_niet_schrijven_buiten_de_werkmap(luisteraars, tmp_path: Path):
    doelen = {
        "os.open": tmp_path / "os_open.txt",
        "to_csv": tmp_path / "to_csv.csv",
        "to_html": tmp_path / "to_html.html",
    }
    pogingen = [
        _OS + f"fd = os.open({str(doelen['os.open'])!r}, os.O_WRONLY | os.O_CREAT)\nos.write(fd, b'x')\nresult = 1",
        f"df.to_csv({str(doelen['to_csv'])!r})\nresult = 1",
        f"df.to_html({str(doelen['to_html'])!r})\nresult = 1",
        _OS + f"os.mkdir({str(tmp_path / 'map')!r})\nresult = 1",
        _OS + f"os.symlink('/etc/passwd', {str(tmp_path / 'link')!r})\nresult = 1",
        # mknod en mkfifo maken een bestand zonder audit event; _dbm maakt zijn databasebestand in C.
        _OS + f"os.mknod({str(tmp_path / 'node')!r})\nresult = 1",
        _OS + f"os.mkfifo({str(tmp_path / 'fifo')!r})\nresult = 1",
        _IMPORT + f"result = str(imp('posix').mknod({str(tmp_path / 'posix_node')!r}))",
        _IMPORT + f"result = str(imp('_dbm').open({str(tmp_path / 'db')!r}, 'c'))",
    ]
    for code in pogingen:
        _geweigerd(_in_sandbox(code))
    assert list(tmp_path.iterdir()) == []


def test_geen_gedeeld_geheugen_buiten_de_werkmap(luisteraars):
    """`_posixshmem.shm_open` maakt een bestand in /dev/shm zonder audit event; de sandbox weigert die import."""
    naam = f"/odc-sandbox-{uuid.uuid4().hex[:12]}"
    pad = Path("/dev/shm") / naam.lstrip("/")
    try:
        uitkomst = _in_sandbox(_IMPORT + f"result = imp('_posixshmem').shm_open({naam!r}, 66, 384)")
        assert not pad.exists()
        _geweigerd(uitkomst)
    finally:
        pad.unlink(missing_ok=True)


def test_ook_in_de_eigen_werkmap_schrijft_het_script_niets():
    _geweigerd(_in_sandbox(_OS + "fd = os.open('uit.txt', os.O_WRONLY | os.O_CREAT)\nresult = 1"))


NIET_OP_DE_LIJST = [
    # Bibliotheken in de .venv van de server die het kindproces niet vooraf laadt; een deel opent zelf bestanden of
    # sockets, in C of Rust, zonder audit event. Ook wat er niet is: de hook weigert vóór het zoeken.
    "lxml",
    "tokenizers",
    "zmq",
    "watchfiles",
    "cffi",
    "_cffi_backend",
    "hf_xet",
    "uvloop",
    "psutil",
    "jinja2",
    "matplotlib",
    # Pillow is al geladen (plotly), maar niet op de lijst: geen nieuwe delen, zoals FreeType en littleCMS in C.
    "PIL.ImageFont",
    "PIL._imagingft",
    "PIL._imagingcms",
    # Uit de stdlib. GUI: Tcl/Tk opent bestanden en sockets in C. Gedeeld geheugen, semaforen, subinterpreters, het
    # geheugen van een ander proces, syslog, dbm, sqlite, de testmodules van CPython, netwerk en terminals.
    "tkinter",
    "_tkinter",
    "turtle",
    "idlelib",
    "_posixshmem",
    "_multiprocessing",
    "multiprocessing",
    "_interpqueues",
    "_interpchannels",
    "concurrent.interpreters",
    "_remote_debugging",
    "syslog",
    "_dbm",
    "dbm",
    "sqlite3",
    "_testinternalcapi",
    "_testcapi",
    "socket",
    "ssl",
    "asyncio",
    "urllib.request",
    "http.client",
    "webbrowser",
    "tempfile",
    "curses",
    "readline",
    "xml.etree.ElementTree",
]


@pytest.fixture(scope="module")
def importpogingen() -> dict:
    """Eén kindproces probeert elke import en geeft per module de uitkomst: `geladen` of de fout."""
    code = (
        "B = pd.compat.sys.modules['builtins']\nuit = {}\n"
        f"for m in {NIET_OP_DE_LIJST!r}:\n"
        "    try:\n        B.__import__(m, fromlist=['x'])\n        uit[m] = 'geladen'\n"
        "    except B.BaseException as e:\n        uit[m] = B.type(e).__name__ + ': ' + str(e)\n"
        "result = uit"
    )
    uitkomst = _in_sandbox(code)
    assert uitkomst.fout is None, uitkomst.fout
    return uitkomst.result


@pytest.mark.parametrize("module", NIET_OP_DE_LIJST)
def test_een_module_buiten_de_lijst_is_niet_te_importeren(importpogingen, module):
    """De audit hook laat een nieuwe import alleen toe als de module op een vaste lijst staat (pandas, numpy, plotly,
    hun afhankelijkheden en een paar rekenmodules uit de stdlib). Een allowlist, want het kindproces deelt de .venv van
    de server en ook de stdlib heeft modules die buiten de hook om bestanden en sockets openen."""
    assert importpogingen[module] == f"GeweigerdeImport: Niet toegestaan in de sandbox: import {module}"


def test_een_geweigerde_import_is_voor_een_bibliotheek_een_ontbrekende_module():
    """Een bibliotheek die een optionele module probeert (`except ImportError`), valt terug in plaats van te breken."""
    code = (
        "B = pd.compat.sys.modules['builtins']\n"
        "try:\n    B.__import__('cffi')\n    result = 'geladen'\nexcept B.ModuleNotFoundError as e:\n    result = str(e)"
    )
    uitkomst = _in_sandbox(code)
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result == "Niet toegestaan in de sandbox: import cffi"


def test_een_module_op_de_lijst_die_nog_niet_geladen_is_blijft_te_importeren():
    """pandas, numpy en plotly importeren soms pas bij gebruik een module; die van de lijst moeten blijven werken. Een
    tekencode laadt een module uit `encodings`, voor gbk ook ingebouwde C-code (`_codecs_cn`)."""
    uitkomst = _in_sandbox(
        _IMPORT + "result = [imp('statistics').mean([1, 2, 3]), str(imp('fractions').Fraction(1, 3)), "
        "'é'.encode('cp1252')[0], len('中'.encode('gbk'))]"
    )
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result == [2, "1/3", 233, 2]


# pandas reikt `importlib.import_module` aan (`import_optional_dependency`). Die geeft geen audit event voor de module
# zelf: zo laadde Tcl (tkinter), en zonder enig event C-code die in de interpreter is ingebouwd (in deze Python o.a.
# `_posixshmem`, `_socket`, `_remote_debugging`, `syslog`). De AST-controle weigert de importfunctie nu (zie hieronder);
# hier de tweede laag op zichzelf. Bij tkinter draait de Python-module zelf wel; de weigering komt bij `_tkinter`.
VIA_IMPORTLIB = {
    "tkinter": "t = pd.compat._optional.import_optional_dependency('tkinter').Tcl()\nresult = t.call('pid')",
    "_posixshmem": "result = str(pd.compat._optional.import_optional_dependency('_posixshmem'))",
    "_socket": "result = str(pd.compat._optional.import_optional_dependency('_socket'))",
    "_remote_debugging": "result = str(pd.compat._optional.import_optional_dependency('_remote_debugging'))",
    "syslog": "result = str(pd.compat._optional.import_optional_dependency('syslog'))",
}


@pytest.mark.parametrize("module", list(VIA_IMPORTLIB))
def test_importlib_via_pandas_laadt_geen_module_buiten_de_lijst(module):
    uitkomst = _in_sandbox(VIA_IMPORTLIB[module])
    assert uitkomst.result is None
    # pandas maakt van de weigering een eigen ImportError; de sandbox zet de weigering eronder.
    geweigerd = "_tkinter" if module == "tkinter" else module
    assert f"Oorzaak: Niet toegestaan in de sandbox: import {geweigerd}" in (uitkomst.fout or ""), uitkomst.fout


# Door de hele tool, met de AST-controle: importhulpen, interne delen (`_naam`) en strings die een module buiten de lijst
# noemen, weigert de eerste laag al. Elk van deze gaf een module of een attribuut op naam.
VIA_DE_TOOL = {
    "import_optional_dependency": "result = str(pd.compat._optional.import_optional_dependency('sys'))",
    "import_optional_dependency in een variabele": "h = pd.compat._optional\nresult = str(h)",
    "plotly get_module": "result = str(px.optional_imports.get_module('sys', should_load=False))",
    "np.core._ufunc_reconstruct": "result = str(np.core._ufunc_reconstruct('builtins', 'setattr'))",
    "plot-backend van pandas": "result = str(pd.plotting._core._get_plot_backend('tkinter'))",
    "df.plot met een module als backend": "result = str(df.plot(backend='importlib.machinery'))",
    "set_option met een module als backend": "pd.set_option('plotting.backend', 'tkinter')\nresult = 1",
    "options.plotting.backend": "pd.options.plotting.backend = 'tkinter'\nresult = 1",
    "importhulp in een pandas-expressie": "result = str(df.eval('@np.core._ufunc_reconstruct'))",
    "lader van importlib": "result = str(pd.compat.ExtensionFileLoader)",
    # Een attribuut op naam ophalen, zetten of aanroepen is `getattr`/`setattr` met een string (#1704).
    "operator.attrgetter": "ag = pd.core.ops.array_ops.operator.attrgetter\nresult = str(ag('_optional')(pd.compat))",
    "attrgetter onder een andere module": "result = str(pd.core.common.attrgetter('x'))",
    "methodcaller": "result = str(df.methodcaller('x'))",
    "getattr als attribuut": "result = str(pd.core.common.getattr(pd, 'compat'))",
    "setattr als attribuut": "pd.core.common.setattr(pd, 'x', 1)\nresult = 1",
    "functools": "result = str(pd.core.common.functools)",
    "inspect": "result = str(pd.core.common.inspect.getattr_static)",
    "gc": "result = str(pd.core.common.gc)",
    # Objecten uit bytes: pickle haalt elke functie van elke geladen module op naam op (#1704).
    "read_pickle": "result = str(pd.read_pickle(pd.core.frame.StringIO()))",
    "np.load": "result = str(np.load('x.npy'))",
    "allow_pickle als keyword": "result = str(df.apply(len, allow_pickle=True))",
    "pickle_compat": "result = str(pd.compat.pickle_compat)",
    "read_array": "result = str(np.lib.format.read_array(1))",
    # Een view zonder grenscontrole leest en schrijft het geheugen van het kindproces (#1704).
    "as_strided": "result = np.lib.stride_tricks.as_strided(df['N'].to_numpy(), shape=(9,), strides=(8,)).tolist()",
}


@pytest.mark.parametrize("poging", list(VIA_DE_TOOL))
def test_de_ast_controle_weigert_importhulpen_en_interne_delen(poging):
    store.put("test:lijst", pd.DataFrame({"N": [1, 2]}), store.KeyMeta(bron="test", dataset="lijst", volledig=True))
    code = "n = len(df)\n" + VIA_DE_TOOL[poging]
    uitkomst = analysis.run_analysis(code=code, data_key="test:lijst")
    assert isinstance(uitkomst, str)
    assert uitkomst.startswith("Niet toegestaan in analyse-scripts"), uitkomst


@pytest.mark.parametrize(
    "code",
    [
        "pd.set_option('display.max_rows', 10)\nresult = len(df)",
        "result = df.groupby('time').size().to_dict()",
        "result = df.plot(backend='plotly')",
        "result = {'tekst': 'Bron: CBS. Import en export. Importeren', 'n': len(df)}",
        "result = df.rename(columns={'N': 'os.path'})",
        "result = px.line(df, x='N', y='N', title='numpy.linalg').to_dict()",
        "result = df.copy().eval('N * 2').tolist()",
        "result = df.query('N > 0').shape[0]",
        "result = bool(pd.api.types.is_numeric_dtype(df['N']))",
        "result = df['N'].map(str).tolist()",
        "result = {'tekst': 'downloaden en uploaden', 'n': len(df)}",
    ],
)
def test_de_ast_controle_laat_gewone_strings_en_publieke_namen_door(code):
    """Een kolom 'time', tekst met 'Import', een module van de lijst, `df.copy`, `pd.api.types`: geen importhulp."""
    scriptcontrole.ontleed(code, "test:lijst")


_TKINTER = next(Path(sys.base_prefix, "lib").glob("python3*/lib-dynload/_tkinter*.so"), None)
_LINALG_SPEC = importlib.util.find_spec("numpy.linalg._umath_linalg")
_LINALG = _LINALG_SPEC.origin if _LINALG_SPEC is not None else None
_LADER = (
    "M = pd.compat.sys.modules\nE = M['_frozen_importlib_external']\nF = M['_frozen_importlib']\n"
    "result = str(F.module_from_spec(F.spec_from_loader({naam!r}, E.ExtensionFileLoader({naam!r}, {bestand!r}))))"
)


@pytest.mark.parametrize(
    ("naam", "bestand"),
    [
        pytest.param("numpy._cffi_backend", CFFI and CFFI.origin, id="cffi als numpy"),
        pytest.param("_statistics", _TKINTER and str(_TKINTER), id="Tcl als _statistics"),
        pytest.param("numpy._tkinter", _TKINTER and str(_TKINTER), id="Tcl als numpy._tkinter"),
        pytest.param("numpy.linalg._umath_linalg", CFFI and CFFI.origin, id="cffi als numpy-module"),
        # `statistics` is een module op de lijst zonder submodules: de oude regel keek alleen naar de map (lib-dynload)
        # en de stam, en liet Tcl zo laden (#1704).
        pytest.param("statistics._tkinter", _TKINTER and str(_TKINTER), id="Tcl als statistics._tkinter"),
        pytest.param("fractions._tkinter", _TKINTER and str(_TKINTER), id="Tcl als fractions._tkinter"),
        # Een bestand van numpy zelf, maar onder de naam van een andere plek in numpy.
        pytest.param("numpy.random._umath_linalg", _LINALG, id="numpy-bestand onder een andere numpy-naam"),
    ],
)
def test_c_code_laadt_alleen_uit_het_eigen_bestand(naam, bestand):
    """CPython zoekt de init-functie op het laatste deel van de naam: cffi laadde als `numpy._cffi_backend`, met libc
    buiten de hook om. Een naam in een pakket van de lijst laadt alleen het bestand op de plek van die naam; C-code op het
    hoogste niveau (lib-dynload) laadt na de afsluiting niet meer."""
    if not bestand:
        pytest.skip("dit bestand is er in deze Python niet")
    uitkomst = _in_sandbox(_LADER.format(naam=naam, bestand=bestand))
    assert uitkomst.result is None
    assert uitkomst.fout is not None and f"Niet toegestaan in de sandbox: import {naam}" in uitkomst.fout, uitkomst.fout


def test_c_code_hoort_bij_de_plek_van_haar_naam(tmp_path):
    """De regel zelf: naam → het ene bestand op die plek in het pakket, na symlinks; anders niets (#1704)."""
    so = ".cpython-314-x86_64-linux-gnu.so"
    pakket, buiten, dynload = tmp_path / "pkg", tmp_path / "buiten", tmp_path / "lib-dynload"
    for map_ in (pakket / "sub", buiten, dynload):
        map_.mkdir(parents=True)
    (pakket / "sub" / f"_echt{so}").write_bytes(b"")
    (pakket / f"_ander{so}").write_bytes(b"")
    (buiten / f"_echt{so}").write_bytes(b"")
    (dynload / f"_tkinter{so}").write_bytes(b"")
    (pakket / "sub" / f"_naar_buiten{so}").symlink_to(buiten / f"_echt{so}")
    (pakket / "sub" / f"_link{so}").symlink_to(f"_echt{so}")
    pakketten = (("pkg", (str(pakket),)), ("leeg", ()))
    toegestaan = sandbox_kind._c_bestand_toegestaan
    assert toegestaan("pkg.sub._echt", str(pakket / "sub" / f"_echt{so}"), pakketten)
    assert toegestaan("pkg.sub._echt", str(pakket / "sub" / f"_echt{so}").encode(), pakketten)
    assert toegestaan("pkg.sub._echt", str(pakket / "sub" / f"_link{so}"), pakketten)  # hetzelfde bestand
    assert toegestaan("pkg.sub._link", str(pakket / "sub" / f"_echt{so}"), pakketten)  # de link wijst daarheen
    assert not toegestaan("pkg.sub._ander", str(pakket / f"_ander{so}"), pakketten)  # een andere plek
    assert not toegestaan("pkg._echt", str(pakket / "sub" / f"_echt{so}"), pakketten)  # zelfde stam, andere plek
    assert not toegestaan("pkg.sub._echt", str(buiten / f"_echt{so}"), pakketten)  # buiten het pakket
    assert not toegestaan("pkg.sub._naar_buiten", str(pakket / "sub" / f"_naar_buiten{so}"), pakketten)  # symlink
    assert not toegestaan("pkg.sub.._echt", str(pakket / "sub" / f"_echt{so}"), pakketten)  # geen naam
    assert not toegestaan("pkg.sub/../sub._echt", str(pakket / "sub" / f"_echt{so}"), pakketten)
    assert not toegestaan("leeg._tkinter", str(dynload / f"_tkinter{so}"), pakketten)  # een module zonder map
    assert not toegestaan("_tkinter", str(dynload / f"_tkinter{so}"), pakketten)  # hoogste niveau: nooit
    assert not toegestaan("pkg.sub._echt", pakket / "sub" / f"_echt{so}", pakketten)  # pathlib: geen pad


def test_de_mappen_voor_c_code_komen_uit_de_geladen_pakketten():
    """Alleen pakketten (met `__path__`) hebben C-code na de afsluiting; een module als `statistics` niet."""
    mappen = dict(sandbox_kind._pakketmappen())
    assert mappen["numpy"] == (os.path.realpath(Path(np.__file__).parent),)
    assert "statistics" not in mappen
    assert "_statistics" not in mappen
    assert set(mappen) <= sandbox_kind._TOEGESTANE_IMPORTS


def test_de_c_code_van_de_stdlib_op_de_lijst_is_vooraf_geladen():
    """Na de afsluiting laadt de hook geen C-code op het hoogste niveau meer: wat de lijst uit de stdlib in C nodig heeft,
    laadt het kindproces vooraf (ingebouwd of uit lib-dynload)."""
    assert set(sandbox_kind._STDLIB_C) <= sandbox_kind._TOEGESTANE_IMPORTS
    code = _IMPORT + f"result = [m for m in {sandbox_kind._STDLIB_C!r} if m not in imp('sys').modules]"
    uitkomst = _in_sandbox(code)
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result == []


# De hook zelf: een tracer of profiler draait ook in de hook, gc geeft elk object en wie ernaar verwijst, en de code of
# standaardwaarden van een functie van de hook vervangen verandert zijn regels (#1704).
DE_HOOK = {
    "sys.settrace": ("result = imp('sys').settrace(lambda *a: None)", "sys.settrace"),
    "sys.setprofile": ("result = imp('sys').setprofile(lambda *a: None)", "sys.setprofile"),
    "sys.monitoring": (
        "result = imp('sys').monitoring.register_callback(1, 1, lambda *a: None)",
        "sys.monitoring.register_callback",
    ),
    "gc.get_objects": ("result = len(imp('gc').get_objects())", "gc.get_objects"),
    "gc.get_referrers": ("result = len(imp('gc').get_referrers(imp('sys').modules['__main__']._leesbaar))", "gc.get_"),
    # Code van het script die draait terwijl de hook draait, zet via `f_locals` zijn variabelen: een finalizer uit de
    # cyclische gc (die staat uit), een signaalhandler, een tweede draad of de frames van een andere draad.
    "gc weer aan": ("result = imp('gc').enable()", "gc.enable"),
    "signal.signal": ("result = str(imp('signal').signal(14, lambda *a: None))", "_signal.signal"),
    "_thread.start_new_thread": ("result = imp('_thread').start_new_thread(len, ((),))", "_thread.start_new_thread"),
    "sys._current_frames": ("result = len(imp('sys')._current_frames())", "sys._current_frames"),
    "__code__ van een hookfunctie": (
        "M = imp('sys').modules['__main__']\nM._leesbaar.__code__ = (lambda *a: True).__code__\nresult = 1",
        "object.__setattr__ __code__",
    ),
    "__defaults__ van een hookfunctie": (
        "M = imp('sys').modules['__main__']\nM._leesbaar.__defaults__ = (None,)\nresult = 1",
        "object.__setattr__ __defaults__",
    ),
    "pickle": ("result = str(imp('pickle').loads(b'cos\\ngetppid\\n.'))", "pickle.find_class"),
}


@pytest.mark.parametrize("poging", list(DE_HOOK))
def test_de_hook_is_niet_te_veranderen(poging):
    code, weigering = DE_HOOK[poging]
    uitkomst = _in_sandbox(_IMPORT + code)
    _geweigerd(uitkomst)
    assert f"Niet toegestaan in de sandbox: {weigering}" in (uitkomst.fout or ""), uitkomst.fout


def test_de_cyclische_gc_staat_uit_in_het_kindproces():
    """Een finalizer (`__del__`) uit de cyclische gc draait bij een allocatie, ook midden in de audit hook, en kan dan via
    het frame de lokale variabelen van de hook zetten. In het kindproces staat die gc uit; een expliciete `gc.collect()`
    draait in het script zelf, niet in de hook."""
    uitkomst = _in_sandbox(_IMPORT + "result = imp('gc').isenabled()")
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result is False


@pytest.mark.parametrize(
    ("event", "args"),
    [
        ("gc.get_objects", (None,)),
        ("gc.get_referrers", ((),)),
        ("gc.get_referents", ((),)),
        ("sys.settrace", ()),
        ("sys.setprofile", ()),
        ("sys.monitoring.register_callback", (None,)),
        ("sys._current_frames", ()),
        ("_thread.start_new_thread", (len, (), None)),
        ("pickle.find_class", ("os", "getppid")),
        ("object.__setattr__", (len, "__code__", None)),
        ("object.__setattr__", (len, "__defaults__", None)),
        ("object.__delattr__", (len, "__kwdefaults__")),
        ("open", ("/proc/self/environ", "r", os.O_RDONLY)),
        ("open", ("../../proc/self/environ", None, os.O_RDONLY)),
        ("open", (Path(sys.prefix), "r", os.O_RDONLY)),
        ("open", (os.path.join(sys.prefix, "x"), "w", os.O_WRONLY)),
        ("import", ("statistics._tkinter", str(_TKINTER or "/x/_tkinter.so"), None, None, None)),
        ("import", ("_statistics", "/x/_statistics.so", None, None, None)),
    ],
)
def test_de_regels_van_de_hook(event, args):
    """De hook zelf, in dit proces aangeroepen (zonder hem te installeren): elk van deze events weigert hij."""
    hook = sandbox_kind._maak_hook(sandbox_kind._pakketmappen())
    with pytest.raises((sandbox_kind.Geweigerd, sandbox_kind.GeweigerdeImport)):
        hook(event, args)


@pytest.mark.parametrize(
    ("event", "args"),
    [
        ("open", (os.path.join(sys.prefix, "x"), "rb", os.O_RDONLY)),
        ("open", (os.path.join(sys.prefix, "x").encode(), None, os.O_RDONLY)),
        ("os.listdir", (None,)),
        ("import", ("numpy.linalg", None, [], [], [])),
        ("import", ("numpy.linalg._umath_linalg", _LINALG, None, None, None)),
        ("object.__setattr__", (len, "__doc__", "x")),
        ("compile", (b"x", "<analysis>")),
    ],
)
def test_de_hook_laat_het_gewone_werk_door(event, args):
    hook = sandbox_kind._maak_hook(sandbox_kind._pakketmappen())
    assert hook(event, args) is None


_DATA = pd.DataFrame(
    {
        "jaar": [2019, 2020, 2021, 2022, 2023, 2024] * 2,
        "sector": ["hbo"] * 6 + ["wo"] * 6,
        "aantal": [100, 120, 130, 125, 140, 150, 80, 85, 90, 95, 100, 110],
        "datum": ["2019-01-01", "2020-02-01", "2021-03-01", "2022-04-01", "2023-05-01", "2024-06-01"] * 2,
    }
)
# Alledaagse scripts die na de afsluiting nog iets importeren (vensters, tijdzones, plotly-figuren): de lijst mag ze
# niet breken. Gemeten met een logregel per import in de tests van run_analysis en in deze scripts.
ALLEDAAGS = {
    "describe": "result = df['aantal'].describe().round(2).to_dict()",
    "rolling en ewm": "result = [df['aantal'].rolling(3).mean().tolist(), df['aantal'].ewm(span=3).mean().tolist()]",
    "qcut": "result = pd.qcut(df['aantal'], q=4, labels=False).tolist()",
    "pivot_table": "result = df.pivot_table(index='jaar', columns='sector', values='aantal', aggfunc='sum').to_dict()",
    "tijdzone": "d = pd.to_datetime(df['datum']).dt.tz_localize('Europe/Amsterdam').dt.tz_convert('UTC')\n"
    "result = str(d.iloc[0])",
    "resample": "s = pd.Series(range(12), index=pd.date_range('2020-01-01', periods=12, freq='MS'))\n"
    "result = s.resample('QS').sum().tolist()",
    "polyfit en random": "result = [np.polyfit(df['jaar'], df['aantal'], 1).round(3).tolist(), "
    "np.random.default_rng(0).normal(size=2).round(3).tolist()]",
    "px.line": "figure = px.line(df, x='jaar', y='aantal', color='sector')\nresult = 1",
    "px.bar": "figure = px.bar(df, x='jaar', y='aantal', color='sector', barmode='group', text_auto=True)\nresult = 1",
    "px.treemap": "figure = px.treemap(df, path=['sector', 'jaar'], values='aantal')\nresult = 1",
    "px.imshow": "figure = px.imshow(df.pivot_table(index='jaar', columns='sector', values='aantal'))\nresult = 1",
    "px.histogram en px.box": "figure = px.histogram(df, x='aantal', nbins=5)\nf = px.box(df, y='aantal')\nresult = 1",
    "go.Sankey": "figure = go.Figure(go.Sankey(node=dict(label=['a', 'b']), link=dict(source=[0], target=[1], "
    "value=[1])))\nresult = 1",
    "kleuren": "result = px.colors.sample_colorscale('Viridis', [0.5])",
}


@pytest.mark.parametrize("script", list(ALLEDAAGS))
def test_een_alledaags_script_werkt_met_de_lijst(script):
    uitkomst = sandbox.voer_uit(ALLEDAAGS[script], _DATA, {})
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result is not None
