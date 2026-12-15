"""Het kindproces van run_analysis: voert één modelgeschreven script uit (#410, #62).

`tools/sandbox.py` start dit bestand met `python -I`, een lege omgeving en een eigen
werkmap. Het leest de invoer (gepickeld, van de server) van stdin en schrijft de
uitkomst als JSON naar stdout; de server ontpickelt nooit iets van dit proces.

Vóór het script draait, sluit het proces zichzelf af:
- resourcelimieten: CPU-tijd, geheugen, geen bestanden schrijven, geen nieuwe processen;
- een audit hook (niet te verwijderen) weigert netwerk, processen, schrijven en elk
  bestand buiten de Python-installatie, en elke import die niet op een vaste lijst staat; C-code
  alleen uit het eigen bestand van die module;
- wat al geladen is en buiten de hook om gaat, is uitgeschakeld: subinterpreters, elke functie die
  een ander proces aanwijst (kill, pidfd, prlimit, prioriteit), fork_exec, mknod, mkfifo, en
  nieuwe ingebouwde C-code;
- het script krijgt alleen een handvol builtins en pd, np, math, px, go, df en store_get.

Dit is geen beveiligingsgrens: hook en script delen één proces (docs/sandbox-isolatie.md).
Dit bestand importeert niets uit het project: het draait buiten het projectpad.
"""

import _imp
import base64
import io
import json
import math
import os
import pathlib
import pickle
import resource
import sys
import traceback
import warnings

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

_CPU_SECONDS = 15
_GEHEUGEN_BYTES = 1024**3
# De uitkomst gaat als JSON door een pipe naar de server en door alle antwoordcontroles; een tabel van
# tientallen MB hoort daar niet doorheen (#629). De server kapt de rijen voor het model verder af.
_MAX_UITVOER_TEKENS = 8_000_000
_MAX_FOUT_TEKENS = 400

# Audit-events (prefix) die het script nooit nodig heeft.
_VERBODEN_EVENTS = (
    "socket.",
    "subprocess.",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "os.fork",
    "os.forkpty",
    "os.kill",
    "os.killpg",
    "os.putenv",
    "os.unsetenv",
    "os.remove",
    "os.rmdir",
    "os.rename",
    "os.mkdir",
    "os.symlink",
    "os.link",
    "os.truncate",
    "os.chmod",
    "os.chown",
    "os.chdir",
    "os.chroot",
    "os.setxattr",
    "os.removexattr",
    "os.utime",
    "shutil.",
    "ctypes.",
    "urllib.",
    "http.",
    "ftplib.",
    "smtplib.",
    "webbrowser.",
    "pty.",
    "mmap.",
    "sqlite3.",
    # PEP 768: laat een ander Python-proces (de server, met zijn geheimen) een script draaien (#1704).
    "sys.remote_exec",
    # De limieten van een ander proces: de server met 3 open bestanden of een paar MB geheugen (#1704).
    "resource.prlimit",
)
# Geladen C-functies zonder audit event die een ander proces aanwijzen, met een parameter `pid`, `pidfd`, `pgid`, `pgrp`
# of `who` (#1704). Het kindproces kon zo de server stoppen (`signal.pidfd_send_signal` na `os.pidfd_open`), zijn
# limieten verlagen (`resource.prlimit`), hem op één cpu zetten (`os.sched_setaffinity`) of zijn prioriteit verlagen
# (`os.setpriority`). Het script heeft er geen nodig. De regel gaat op de parameters, niet op namen: een functie die een
# nieuwere Python toevoegt, valt er ook onder.
_PROCESMODULES = ("posix", "_signal", "resource")
_PROCESPARAMETERS = frozenset({"pid", "pidfd", "pgid", "pgrp", "who"})
# Per module wat verder zonder audit event een proces start, van naamruimte wisselt of een bestand maakt.
_ZONDER_EVENT = {"_posixsubprocess": ("fork_exec",), "posix": ("unshare", "setns", "mknod", "mkfifo")}
_C_FUNCTIE = type(len)
# Een nieuwe import (van een module die nog niet geladen is) mag alleen als de module op deze lijst staat of eronder
# valt: `numpy` dekt `numpy.linalg` (#1704). Een allowlist, geen denylist: het kindproces deelt de .venv van de server,
# en ook de stdlib heeft modules die in C bestanden en sockets openen zonder audit event. Gevonden, buiten de hook om:
# libc via cffi, lxml, tokenizers, Tcl via tkinter (bestanden en sockets), subinterpreters (zonder hook), gedeeld
# geheugen, dbm. Wat hier niet staat, weigert de hook, ook een module die er later bij komt. De import geeft een audit
# event vóór het zoeken, en opnieuw bij het laden van C-code (`_imp.create_dynamic`, met het bestand: zie
# `_c_bestand_toegestaan`); nieuwe C-code die in de interpreter is ingebouwd, weigert `_sluit_ingebouwde_modules_af`.
# De lijst: wat pandas, numpy en plotly na de afsluiting nog importeren (gemeten met een logregel per import in de tests
# van run_analysis en in alledaagse scripts, tests/test_sandbox_uitgaand.py), plus een paar rekenmodules uit de stdlib.
_TOEGESTANE_IMPORTS = frozenset(
    {
        # wat het kindproces vooraf laadt, met de afhankelijkheden die het zelf meeneemt
        "numpy",
        "pandas",
        "plotly",
        "_plotly_utils",
        "narwhals",
        "dateutil",
        "six",
        # stdlib: rekenen en tekencodes
        "_suggestions",  # traceback: "bedoelde je ...?" in de foutmelding voor het model
        "statistics",
        "_statistics",
        "fractions",
        "encodings",
        "_multibytecodec",
        "_codecs_cn",
        "_codecs_hk",
        "_codecs_iso2022",
        "_codecs_jp",
        "_codecs_kr",
        "_codecs_tw",
    }
)
# Events met een pad: alleen lezen, en alleen binnen de Python-installatie (lazy imports).
_PAD_EVENTS = ("open", "os.listdir", "os.scandir", "glob.glob")
_SCHRIJVEN = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_LEESBAAR = tuple(
    os.path.join(os.path.realpath(p), "")
    for p in {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix, "/usr/share/zoneinfo"}
)
# Paden uit pathlib: hun `__fspath__` is die van de klasse zelf. Een ander object met `__fspath__` telt niet als pad.
_PADKLASSEN = (pathlib.PosixPath, pathlib.PurePosixPath)
# Per naam op de lijst de mappen waar haar C-code mag staan; vastgelegd bij de afsluiting (`_c_mappen`).
_C_MAPPEN: dict[str, tuple[str, ...]] = {}

# Geen `type`: met drie argumenten maakt die een klasse, met methoden die de sandbox misleiden (#1704).
_BUILTINS = {
    "len": len,
    "range": range,
    "sorted": sorted,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "set": set,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "zip": zip,
    "enumerate": enumerate,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "abs": abs,
    "isinstance": isinstance,
    "True": True,
    "False": False,
    "None": None,
    "print": lambda *a, **kw: None,
}


class Geweigerd(PermissionError):
    pass


class GeweigerdeImport(ModuleNotFoundError):
    """Een import buiten de lijst valt als een ontbrekende module: een bibliotheek met een optionele import valt terug."""


def _schrijft(args: tuple) -> bool:
    mode, flags = (args[1], args[2]) if len(args) >= 3 else (None, 0)
    if isinstance(mode, str):
        return any(c in mode for c in "wax+")
    return bool(isinstance(flags, int) and flags & _SCHRIJVEN)


def _tekst(waarde) -> str | None:
    """De tekens die C gebruikt, als gewone str; None voor iets anders dan een str (#1704).

    Een subklasse van str kan eigen methoden hebben: met een `split` die liegt, liet `os.path.realpath` de hook een pad
    in de installatie zien, terwijl C de tekens van `/proc/<ppid>/environ` opende. C kijkt alleen naar de tekens, en
    `str.__str__` geeft die zonder code van de subklasse. Geen `isinstance`: dat vraagt het object om zijn `__class__`.
    """
    soort = type(waarde)
    if soort is str:
        return waarde
    return str.__str__(waarde) if issubclass(soort, str) else None


def _pad(waarde) -> str | None:
    """Het pad dat C opent, als gewone str; None als het geen betrouwbaar pad is (#1704).

    Een str of bytes (ook een subklasse: de tekens zelf), of een pad uit pathlib. Een ander object met een eigen
    `__fspath__` kan bij elke aanroep iets anders teruggeven: de hook roept het niet aan, en het telt niet als pad.
    """
    soort = type(waarde)
    if soort is _PADKLASSEN[0] or soort is _PADKLASSEN[1]:
        waarde = os.fspath(waarde)
        soort = type(waarde)
    if issubclass(soort, bytes):
        return os.fsdecode(bytes.__bytes__(waarde))
    return _tekst(waarde)


def _leesbaar(pad) -> bool:
    if pad is None:
        return True  # de eigen, lege werkmap
    tekst = _pad(pad)  # een fd (int) of een eigen object is geen pad: geweigerd
    return tekst is not None and os.path.join(os.path.realpath(tekst), "").startswith(_LEESBAAR)


def _op_de_lijst(naam: str) -> str | None:
    """De naam op de lijst waar `naam` onder valt, of None."""
    deel = naam
    while deel:  # `numpy.linalg._umath_linalg` valt onder `numpy`; `concurrent.interpreters` niet onder iets
        if deel in _TOEGESTANE_IMPORTS:
            return deel
        deel = deel.rpartition(".")[0]
    return None


def module_op_de_lijst(naam: str) -> bool:
    """Mag de sandbox `naam` importeren? Ook de AST-controle vooraf (`tools/scriptcontrole.py`) leest deze lijst."""
    return _op_de_lijst(naam) is not None


def _map(pad: str) -> str:
    return os.path.join(os.path.realpath(pad), "")


def _c_mappen() -> dict[str, tuple[str, ...]]:
    """Per naam op de lijst de mappen waar haar C-code staat: van een pakket zijn eigen map (`__path__`, zoals het bij de
    afsluiting geladen is), van een losse module (`_statistics`, de tekencodes) `lib-dynload` van de stdlib."""
    dynload = tuple(_map(p) for p in sys.path if os.path.basename(p) == "lib-dynload")
    mappen: dict[str, tuple[str, ...]] = {}
    for naam in _TOEGESTANE_IMPORTS:
        pakket = getattr(sys.modules.get(naam), "__path__", None)
        mappen[naam] = tuple(_map(p) for p in pakket) if pakket is not None else dynload
    return mappen


def _c_bestand_toegestaan(naam: str, bestand) -> bool:
    """C-code uit een eigen bestand (`_imp.create_dynamic`) alleen uit het bestand van die module zelf (#1704).

    CPython zoekt de init-functie op het laatste deel van de naam; de naam zegt dus niets over het bestand. Zo laadde de
    C-code van cffi als `numpy._cffi_backend`, en daarmee libc buiten de hook om. Het echte bestand (na symlinks) moet in
    de map van de naam op de lijst staan en heten zoals het laatste deel van de naam (`_umath_linalg.cpython-...so`).
    """
    op_de_lijst = _op_de_lijst(naam)
    pad = _pad(bestand)
    if op_de_lijst is None or pad is None:
        return False
    echt = os.path.realpath(pad)
    return os.path.basename(echt).partition(".")[0] == naam.rpartition(".")[2] and echt.startswith(
        _C_MAPPEN.get(op_de_lijst, ())
    )


def _toon(pad) -> str:
    """Het pad voor een melding, zonder code van het object zelf (geen `repr` van iets onbekends)."""
    tekst = _pad(pad)
    return repr(tekst) if tekst is not None else repr(pad) if type(pad) is int else "(geen pad)"


def _audit(event: str, args: tuple) -> None:
    if event.startswith(_VERBODEN_EVENTS):
        raise Geweigerd(f"Niet toegestaan in de sandbox: {event}")
    if event == "import" and args:
        naam = _tekst(args[0])
        bestand = args[1] if len(args) > 1 else None  # alleen bij C-code uit een eigen bestand
        if (
            naam is None
            or not module_op_de_lijst(naam)
            or (bestand is not None and not _c_bestand_toegestaan(naam, bestand))
        ):
            raise GeweigerdeImport(f"Niet toegestaan in de sandbox: import {naam}", name=naam)
    if event in _PAD_EVENTS:
        pad = args[0] if args else None
        if (event == "open" and _schrijft(args)) or not _leesbaar(pad):
            raise Geweigerd(f"Niet toegestaan in de sandbox: {event} {_toon(pad)}")


def _weigering(wat: str):
    def weiger(*args, **kwargs):
        raise Geweigerd(f"Niet toegestaan in de sandbox: {wat}")

    return weiger


def _parameters(functie) -> set[str]:
    """De parameternamen van een C-functie, uit `__text_signature__` (`($module, /, pid, flags=0)`)."""
    tekst = getattr(functie, "__text_signature__", None) or "()"
    return {deel.strip().partition("=")[0].lstrip("*") for deel in tekst.strip("()").split(",")}


def _gaat_om_de_hook_heen(modulenaam: str, naam: str, functie) -> bool:
    if modulenaam == "_interpreters":  # een subinterpreter heeft de hook niet: die geldt per interpreter
        return True
    if naam in _ZONDER_EVENT.get(modulenaam, ()):
        return True
    return modulenaam in _PROCESMODULES and bool(_parameters(functie) & _PROCESPARAMETERS)


def _uit_te_schakelen() -> dict[int, tuple[object, str]]:
    """De geladen C-functies die buiten de audit hook om gaan, per id; het object zelf houdt de id geldig."""
    uit: dict[int, tuple[object, str]] = {}
    for modulenaam in dict.fromkeys((*_PROCESMODULES, *_ZONDER_EVENT, "_interpreters")):
        module = sys.modules.get(modulenaam)
        for naam, waarde in vars(module).items() if module is not None else ():
            if isinstance(waarde, _C_FUNCTIE) and _gaat_om_de_hook_heen(modulenaam, naam, waarde):
                uit[id(waarde)] = (waarde, f"{modulenaam}.{naam}")
    return uit


def _schakel_uit() -> None:
    """Vervang wat al geladen is en zonder audit event buiten de hook om gaat door een weigering (#1704).

    Ook in elke module die zo'n functie overnam: `os` en `signal` doen `from posix import *` en `from _signal import *`,
    `subprocess` bewaart `fork_exec`. concurrent.futures laadt `_interpreters`; daarom staan die functies erbij.
    """
    uit = _uit_te_schakelen()
    for module in list(sys.modules.values()):
        attributen = getattr(module, "__dict__", None)
        if not isinstance(attributen, dict):
            continue
        for naam, waarde in list(attributen.items()):
            if id(waarde) in uit and uit[id(waarde)][0] is waarde:
                attributen[naam] = _weigering(uit[id(waarde)][1])


def _weiger_ingebouwde_module(spec, /):
    naam = _tekst(getattr(spec, "name", None))
    raise GeweigerdeImport(f"Niet toegestaan in de sandbox: import {naam}", name=naam)


def _sluit_ingebouwde_modules_af() -> None:
    """Geen nieuwe C-code die in de interpreter is ingebouwd (#1704).

    `importlib.import_module` geeft geen `import`-event voor de module zelf, en `_imp.create_builtin` heeft er geen. In
    deze Python zijn onder meer `_posixshmem`, `_socket`, `_remote_debugging` en `syslog` ingebouwd. Wat daarvan op de
    lijst staat (de tekencodes, `_statistics`), laadt het kindproces hier vooraf; daarna weigert `create_builtin` elke
    module. De oorspronkelijke functie blijft nergens bewaard: een bewaking die haar in een closure hield, gaf haar terug.
    Een geweigerde module valt als een ontbrekende, zoals bij een `import`. C-code in een eigen bestand (`.so`) geeft wel
    een event (`_imp.create_dynamic`).
    """
    for naam in sys.builtin_module_names:
        if module_op_de_lijst(naam) and naam not in sys.modules:
            __import__(naam)
    vars(_imp)["create_builtin"] = _weiger_ingebouwde_module  # in het modulewoordenboek, zoals _schakel_uit


def _sluit_af() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_AS, (_GEHEUGEN_BYTES, _GEHEUGEN_BYTES))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    _schakel_uit()
    _sluit_ingebouwde_modules_af()
    _C_MAPPEN.update(_c_mappen())
    sys.addaudithook(_audit)


def _standaard(waarde):
    if isinstance(waarde, np.generic):
        return waarde.item()
    return str(waarde)


def _plat(waarde):
    """Plotly's binaire arrays ({'dtype', 'bdata'}) als gewone lijsten: de server leest ze als JSON."""
    if isinstance(waarde, dict):
        if set(waarde) <= {"dtype", "bdata", "shape"} and {"dtype", "bdata"} <= set(waarde):
            array = np.frombuffer(base64.b64decode(waarde["bdata"]), dtype=waarde["dtype"])
            if "shape" in waarde:
                array = array.reshape([int(n) for n in str(waarde["shape"]).split(",")])
            return array.tolist()
        return {k: _plat(v) for k, v in waarde.items()}
    if isinstance(waarde, (list, tuple)):
        return [_plat(v) for v in waarde]
    if isinstance(waarde, np.ndarray):
        return waarde.tolist()
    return waarde


def _weigering_als_oorzaak(fout: BaseException | None) -> str | None:
    """Een weigering van de sandbox die een bibliotheek in een eigen fout verpakte (#1704).

    pandas maakt van een geweigerde import "`Import lxml.etree` failed. Use pip ...": het model hoort dat de module
    hier niet mag, niet dat ze ontbreekt.
    """
    if fout is None:
        return None
    gezien: set[int] = set()
    oorzaak = fout.__cause__ or fout.__context__
    while oorzaak is not None and id(oorzaak) not in gezien:
        if isinstance(oorzaak, (Geweigerd, GeweigerdeImport)):
            return str(oorzaak)
        gezien.add(id(oorzaak))
        oorzaak = oorzaak.__cause__ or oorzaak.__context__
    return None


def _fouttekst(code: str) -> str:
    """De fout van het script voor het model: de scriptregels en de laatste regel, geen serverpaden (#629).

    Een volledige traceback loopt door pandas en numpy en noemt de paden van de server; het model heeft de
    regel in zijn eigen script en de foutmelding nodig.
    """
    soort, waarde, spoor = sys.exc_info()
    bron = code.splitlines()
    regels = ["Traceback (most recent call last):"]
    for frame in traceback.extract_tb(spoor):
        if frame.filename != "<analysis>":
            continue
        regels.append(f'  File "<analysis>", line {frame.lineno}, in {frame.name}')
        if frame.lineno and 0 < frame.lineno <= len(bron):
            regels.append(f"    {bron[frame.lineno - 1].strip()}")
    laatste = "".join(traceback.format_exception_only(soort, waarde)).strip()
    if len(laatste) > _MAX_FOUT_TEKENS:
        laatste = laatste[:_MAX_FOUT_TEKENS] + "…"
    regels.append(laatste)
    weigering = _weigering_als_oorzaak(waarde)
    if weigering:
        regels.append(f"Oorzaak: {weigering}")
    if isinstance(waarde, FloatingPointError):
        regels.append("De noemer van een deling is 0 (of de waarde is ongeldig); controleer de noemer vóór je deelt.")
    return "\n".join(regels)


def _voer_uit(invoer: dict) -> dict:
    gelezen: list[str] = []
    tabellen = invoer["tabellen"]

    def store_get(key: str):
        gelezen.append(key)
        waarde = tabellen.get(key)
        return waarde.copy() if hasattr(waarde, "copy") else waarde

    namespace = {
        "__builtins__": _BUILTINS,
        "pd": pd,
        "np": np,
        "math": math,
        "px": px,
        "go": go,
        "store_get": store_get,
        "result": None,
        "figure": None,
    }
    if invoer["df"] is not None:
        namespace["df"] = invoer["df"]

    # Een waarschuwing (numpy: deling door nul) doet in de C-code een lazy import, en `__import__` staat niet in
    # de builtins van het script: het script eindigde dan in `KeyError: '__import__'`. Waarschuwingen gaan dus uit
    # en een numpy-deling door nul of een ongeldige waarde is een gewone fout, zoals bij een Python-float (#629).
    # pandas rekent met inf en NaN in een eigen errstate en blijft ongemoeid.
    try:
        with np.errstate(divide="raise", invalid="raise", over="ignore", under="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(compile(invoer["code"], "<analysis>", "exec"), namespace)
    except Exception:
        return {"fout": _fouttekst(invoer["code"])}

    result, figure = namespace["result"], namespace["figure"]
    if isinstance(result, pd.DataFrame):
        result = result.to_dict(orient="records")
    return {
        "result": result,
        "figure": _plat(figure.to_plotly_json()) if isinstance(figure, go.Figure) else None,
        "gelezen": gelezen,
    }


def main() -> None:
    invoer = pickle.load(sys.stdin.buffer)  # van de server, vóór de afsluiting
    uit = sys.stdout
    sys.stdout = io.StringIO()  # wat een library print, hoort niet in de uitkomst
    _sluit_af()
    uitkomst = _voer_uit(invoer)
    try:
        tekst = json.dumps(uitkomst, ensure_ascii=False, default=_standaard)
    except (ValueError, RecursionError):  # o.a. een result dat naar zichzelf verwijst
        tekst = json.dumps({"fout": _fouttekst("")})
    if len(tekst) > _MAX_UITVOER_TEKENS:
        tekst = json.dumps(
            {
                "fout": (
                    f"De uitkomst is te groot ({len(tekst) // 1_000_000} MB; het maximum is {_MAX_UITVOER_TEKENS // 1_000_000} MB). "
                    "Filter, aggregeer of selecteer minder kolommen en geef dat als result."
                )
            }
        )
    uit.write(tekst)
    uit.flush()


if __name__ == "__main__":
    main()
