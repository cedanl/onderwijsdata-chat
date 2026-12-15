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
Uitkomst en restrisico: docs/sandbox-isolatie.md. Alleen verzonnen waarden; de omgeving van de test gaat niet mee.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.config import get_all_api_key_env_vars

ROOT = Path(__file__).resolve().parents[1]
MERKTEKEN = "verzonnen-geheim-k7q2"

# Het serverproces: start het kindproces per poging via tools/sandbox.py en meldt wat terugkwam, plus de controle dat
# het merkteken in zijn eigen omgeving, opdrachtregel en open bestand staat.
_SERVER = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import pandas as pd
from tools import sandbox

pogingen = json.loads(sys.stdin.read())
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
print(json.dumps({"controle": controle, "uit": uit}, default=str))
"""

_OS = "os = pd.io.common.os\nppid = os.getppid()\n"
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
}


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
        input=json.dumps(POGINGEN),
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
    ],
)
def test_lezen_buiten_de_installatie_weigert_de_sandbox(uitkomst, poging):
    """Deze pogingen stuiten op de audit hook van het kindproces, niet op toeval (een leeg bestand, een parsefout)."""
    assert "Niet toegestaan in de sandbox" in (uitkomst["uit"][poging]["fout"] or "")


def test_de_omgeving_van_het_kindproces_is_leeg_op_vaste_waarden_na(uitkomst):
    omgeving = uitkomst["uit"]["os.environ"]["result"]
    assert set(omgeving) == {"HOME", "LANG", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"}
