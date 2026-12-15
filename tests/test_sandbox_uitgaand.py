"""Onderzoek: kan modelcode in het kindproces van run_analysis iets naar buiten sturen? (#1704)

Netwerk (TCP, UDP, DNS, urllib, http.client, asyncio, libc via cffi, een subinterpreter), nieuwe processen, de server
via sys.remote_exec, schrijven buiten de eigen werkmap en de import van modules buiten de stdlib en wat al geladen is. Elke
poging draait in het kindproces zelf (`tools/sandbox.voer_uit`), zonder de AST-controle ervoor, met een volledige
`__import__` via sys.modules: de tweede laag op zichzelf. Een luisterende TCP- en UDP-socket in de test ontvangt
niets. Uitkomst en restrisico: docs/sandbox-isolatie.md; de bestaande probes staan in tests/test_sandbox_isolatie.py.
"""

import importlib.util
import os
import socket
import uuid
from pathlib import Path

import pandas as pd
import pytest

from tools import sandbox

_IMPORT = "imp = pd.compat.sys.modules['builtins'].__import__\n"
_OS = "os = pd.io.common.os\n"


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
}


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
    "ctypes libc": "c = imp('ctypes')\nresult = c.CDLL(None).system(b'true')",
    "ctypes pythonapi": "c = imp('ctypes')\nresult = c.pythonapi.getpid()",
    # PEP 768: de server zou het script draaien. Het pad bestaat niet; zonder weigering volgt FileNotFoundError.
    "sys.remote_exec naar de server": _OS + "result = imp('sys').remote_exec(os.getppid(), '/bestaat-niet.py')",
}


@pytest.mark.parametrize("poging", list(PROCESSEN))
def test_geen_nieuwe_processen_vanuit_het_kindproces(luisteraars, poging):
    _geweigerd(_in_sandbox(_IMPORT + PROCESSEN[poging]))


@pytest.mark.skipif(os.geteuid() == 0, reason="RLIMIT_NPROC bindt root niet; de image draait als appuser (uid 1000)")
def test_fork_exec_zonder_audit_event_stuit_op_de_proceslimiet():
    """`_posixsubprocess.fork_exec` geeft geen audit event; RLIMIT_NPROC=0 houdt hem tegen, voor een gewone gebruiker."""
    code = (
        _IMPORT
        + _OS
        + "ps = imp('_posixsubprocess')\nr, w = os.pipe()\n"
        + "result = ps.fork_exec([b'/bin/true'], [b'/bin/true'], True, (), None, None, -1, -1, -1, -1, -1, -1, r, w,"
        + " False, False, -1, None, None, None, -1, None)"
    )
    uitkomst = _in_sandbox(code)
    assert uitkomst.result is None
    assert "Resource temporarily unavailable" in (uitkomst.fout or "")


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


@pytest.mark.parametrize(
    "module",
    [
        # Bibliotheken in de .venv van de server die het kindproces niet vooraf laadt; een deel opent zelf bestanden
        # of sockets, in C of Rust, zonder audit event.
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
        # Uit de stdlib: gedeeld geheugen, semaforen, subinterpreters, het geheugen van een ander proces, syslog, dbm
        # en de testmodules van CPython.
        "_posixshmem",
        "_multiprocessing",
        "_interpqueues",
        "_interpchannels",
        "concurrent.interpreters",
        "_remote_debugging",
        "syslog",
        "_dbm",
        "_testinternalcapi",
    ],
)
def test_alleen_de_stdlib_en_wat_al_geladen_is_is_te_importeren(module):
    """De audit hook laat een nieuwe import alleen toe uit de stdlib (min een paar modules) of uit een pakket dat het
    kindproces al geladen had (pandas, numpy, plotly en hun afhankelijkheden). Het kindproces deelt de .venv van de
    server, dus zonder die regel is elke bibliotheek daarin te importeren."""
    if importlib.util.find_spec(module) is None:
        pytest.skip(f"{module} staat niet in deze omgeving")
    uitkomst = _in_sandbox(_IMPORT + f"result = str(imp({module!r}, fromlist=['x']))")
    _geweigerd(uitkomst)
    assert f"import {module}" in (uitkomst.fout or "")


def test_een_stdlib_module_die_nog_niet_geladen_is_blijft_te_importeren():
    """pandas en numpy importeren soms pas bij gebruik een stdlib-module; die moet blijven werken."""
    uitkomst = _in_sandbox(
        _IMPORT + "result = [imp('statistics').mean([1, 2, 3]), str(imp('fractions').Fraction(1, 3))]"
    )
    assert uitkomst.fout is None, uitkomst.fout
    assert uitkomst.result == [2, "1/3"]
