"""Het kindproces van run_analysis: voert één modelgeschreven script uit (#410, #62).

`tools/sandbox.py` start dit bestand met `python -I`, een lege omgeving en een eigen
werkmap. Het leest de invoer (gepickeld, van de server) van stdin en schrijft de
uitkomst als JSON naar stdout; de server ontpickelt nooit iets van dit proces.

Vóór het script draait, sluit het proces zichzelf af:
- resourcelimieten: CPU-tijd, geheugen, geen bestanden schrijven, geen nieuwe processen;
- een audit hook (niet te verwijderen) weigert netwerk, processen, schrijven, elk bestand buiten
  de Python-installatie (en alles door /proc), elke import die niet op een vaste lijst staat,
  ontpickelen, tracers en het vervangen van de code van een functie; C-code alleen voor een module
  in een pakket van de lijst, uit het bestand op de plek van haar naam;
- de hook leest geen globale naam: wat hij gebruikt, ligt bij de afsluiting vast als
  standaardwaarde, zodat het script zijn regels niet kan herschrijven; en geen code van het script
  draait terwijl de hook draait (geen tracer, signaalhandler, tweede draad of cyclische gc);
- wat al geladen is en buiten de hook om gaat, is uitgeschakeld: subinterpreters, elke functie die
  een ander proces aanwijst (kill, pidfd, prlimit, prioriteit), fork_exec, mknod, mkfifo, en
  nieuwe C-code van buiten de pakketten;
- het script krijgt alleen een handvol builtins en pd, np, math, px, go, df en store_get.

Dit is geen beveiligingsgrens: hook en script delen één proces (docs/sandbox-isolatie.md).
Dit bestand importeert niets uit het project: het draait buiten het projectpad.
"""

import _imp
import base64
import contextlib
import gc
import importlib.machinery
import io
import json
import math
import os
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
    # Ontpickelen haalt op naam een functie van elke geladen module op (`pd.read_pickle`, `np.load` met `allow_pickle`):
    # zo kreeg een script `setattr`, `sys.modules` en `os.open` (#1704). De invoer van de server is dan al ontpickeld.
    "pickle.find_class",
    # Code van het script die draait terwijl de hook draait, kan via het frame zijn lokale variabelen zetten (`f_locals`
    # schrijft door, PEP 667): een tracer, profiler of monitor (in de hook als die `__cantrace__` heeft), een tweede
    # draad, en de frames van een andere draad. gc geeft elk object en wie ernaar verwijst, ook wat de hook vasthoudt.
    # Een signaalhandler en een finalizer uit de cyclische gc zet `_sluit_af` uit (#1704).
    "sys.settrace",
    "sys.setprofile",
    "sys.monitoring",
    "sys._current_frames",
    "_thread.start",
    "gc.get_",
)
# Delen van een functie die bepalen wat ze doet: vervangen geeft een audit event (`object.__setattr__`), en de hook
# weigert het, zodat zijn eigen functies blijven wat ze bij de afsluiting waren (#1704).
_FUNCTIEDELEN = frozenset({"__code__", "__defaults__", "__kwdefaults__"})
# Geladen C-functies zonder audit event die een ander proces aanwijzen, met een parameter `pid`, `pidfd`, `pgid`, `pgrp`
# of `who` (#1704). Het kindproces kon zo de server stoppen (`signal.pidfd_send_signal` na `os.pidfd_open`), zijn
# limieten verlagen (`resource.prlimit`), hem op één cpu zetten (`os.sched_setaffinity`) of zijn prioriteit verlagen
# (`os.setpriority`). Het script heeft er geen nodig. De regel gaat op de parameters, niet op namen: een functie die een
# nieuwere Python toevoegt, valt er ook onder.
_PROCESMODULES = ("posix", "_signal", "resource")
_PROCESPARAMETERS = frozenset({"pid", "pidfd", "pgid", "pgrp", "who"})
# Per module wat verder zonder audit event een proces start, van naamruimte wisselt of een bestand maakt, of code van het
# script laat draaien terwijl de hook draait: een signaalhandler (`signal.signal`), en de cyclische gc weer aan (die
# roept `__del__` aan bij elke allocatie, ook in de hook; `_sluit_af` zet haar uit) (#1704).
_ZONDER_EVENT = {
    "_posixsubprocess": ("fork_exec",),
    "posix": ("unshare", "setns", "mknod", "mkfifo"),
    "_signal": ("signal",),
    "gc": ("enable",),
}
_C_FUNCTIE = type(len)
# De C-code uit de stdlib die de lijst hieronder nodig heeft: ingebouwd of een bestand in `lib-dynload`. Het kindproces
# laadt ze bij de afsluiting vooraf; daarna laadt het geen C-code op het hoogste niveau meer (#1704).
_STDLIB_C = (
    "_suggestions",  # traceback: "bedoelde je ...?" in de foutmelding voor het model
    "_statistics",
    "_multibytecodec",
    "_codecs_cn",
    "_codecs_hk",
    "_codecs_iso2022",
    "_codecs_jp",
    "_codecs_kr",
    "_codecs_tw",
)
# Een nieuwe import (van een module die nog niet geladen is) mag alleen als de module op deze lijst staat of eronder
# valt: `numpy` dekt `numpy.linalg` (#1704). Een allowlist, geen denylist: het kindproces deelt de .venv van de server,
# en ook de stdlib heeft modules die in C bestanden en sockets openen zonder audit event. Gevonden, buiten de hook om:
# libc via cffi, lxml, tokenizers, Tcl via tkinter (bestanden en sockets), subinterpreters (zonder hook), gedeeld
# geheugen, dbm. Wat hier niet staat, weigert de hook, ook een module die er later bij komt. De import geeft een audit
# event vóór het zoeken, en opnieuw bij het laden van C-code (`_imp.create_dynamic`, met het bestand: zie
# `_c_bestand_toegestaan`); nieuwe C-code die in de interpreter is ingebouwd, weigert `_sluit_nieuwe_c_code_af`.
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
        "statistics",
        "fractions",
        "encodings",
        *_STDLIB_C,
    }
)
# Events met een pad: alleen lezen, en alleen binnen de Python-installatie (lazy imports).
_PAD_EVENTS = ("open", "os.listdir", "os.scandir", "glob.glob")
_SCHRIJVEN = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# Hoe een bestand met C-code heet: `<naam>.cpython-314-x86_64-linux-gnu.so`, `<naam>.abi3.so`, `<naam>.so`.
_ACHTERVOEGSELS = tuple(importlib.machinery.EXTENSION_SUFFIXES)
_MAX_LINKS = 40  # zoals de kernel (ELOOP)
_FS_CODERING, _FS_FOUTEN = sys.getfilesystemencoding(), sys.getfilesystemencodeerrors()  # zoals os.fsdecode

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


# De functies van de hook (#1704). Het script bereikt via omwegen elke geladen module: `__main__`, de builtins,
# `posixpath`. Een hook die bij elke aanroep een globale naam opzoekt (`_leesbaar`, `os.path.realpath`, `type`), doet wat
# het script daar neerzet. Daarom leest geen van deze functies een globale naam: alles wat ze gebruiken, krijgen ze als
# standaardwaarde (een tuple; die vervangen geeft een audit event, en de hook weigert dat), en ze roepen alleen C-functies
# en methoden van str, bytes, list en tuple aan (vaste typen). Geen closure: `cell_contents` is zonder event te zetten.
# tests/test_sandbox_geheimen.py controleert dat in de bytecode.


def _tekst(waarde, _type=type, _str=str, _issubclass=issubclass, _als_str=str.__str__) -> str | None:
    """De tekens die C gebruikt, als gewone str; None voor iets anders dan een str (#1704).

    Een subklasse van str kan eigen methoden hebben: met een `split` die liegt, liet `os.path.realpath` de hook een pad
    in de installatie zien, terwijl C de tekens van `/proc/<ppid>/environ` opende. C kijkt alleen naar de tekens, en
    `str.__str__` geeft die zonder code van de subklasse. Geen `isinstance`: dat vraagt het object om zijn `__class__`.
    """
    soort = _type(waarde)
    if soort is _str:
        return waarde
    return _als_str(waarde) if _issubclass(soort, _str) else None


def _pad(
    waarde,
    _type=type,
    _bytes=bytes,
    _issubclass=issubclass,
    _als_bytes=bytes.__bytes__,
    _decodeer=bytes.decode,
    _codering=_FS_CODERING,
    _fouten=_FS_FOUTEN,
    _tekst=_tekst,
) -> str | None:
    """Het pad dat C opent, als gewone str; None als het geen betrouwbaar pad is (#1704).

    Alleen een str of bytes (ook een subklasse: de tekens zelf). Een ander object, ook een pad uit pathlib, geeft C zijn
    tekens via Python-code (`__fspath__`, `str()`, `posixpath`) die het script kan herschrijven: de hook kan niet zien welke
    tekens C kreeg, dus het telt niet als pad.
    """
    if _issubclass(_type(waarde), _bytes):
        return _decodeer(_als_bytes(waarde), _codering, _fouten)
    return _tekst(waarde)


def _echt_pad(pad: str, _leeslink=os.readlink, _OSError=OSError, _max_links=_MAX_LINKS) -> str | None:
    """Het pad dat de kernel opent, met elke symlink gevolgd; None voor een relatief pad of een pad door /proc (#1704).

    Wat `os.path.realpath` doet, met alleen `os.readlink` (C, geen audit event): `posixpath` kan het script herschrijven.
    /proc heeft magische links (`/proc/<pid>/fd/<n>`, `/proc/<pid>/cwd`, `/dev/stdin`) die de kernel naar een object
    volgt, niet naar de tekst die readlink geeft; daarom gaat geen pad door /proc. Een relatief pad hangt af van een map
    die de hook niet ziet (`os.open(pad, dir_fd=...)`).
    """
    if not pad.startswith("/"):
        return None
    te_doen = pad.split("/")
    te_doen.reverse()
    klaar = []
    links = 0
    while te_doen:
        deel = te_doen.pop()
        if deel == "" or deel == ".":
            continue
        if deel == "..":
            if klaar:
                klaar.pop()
            continue
        klaar.append(deel)
        if klaar[0] == "proc":
            return None
        try:
            doel = _leeslink("/" + "/".join(klaar))
        except _OSError:
            continue  # geen symlink, of er is niets: het deel blijft staan, zoals bij realpath
        links += 1
        if links > _max_links:
            return None
        klaar.pop()
        if doel.startswith("/"):
            klaar = []
        nieuw = doel.split("/")
        nieuw.reverse()
        te_doen += nieuw
    return "/" + "/".join(klaar)


_LEESBAAR = tuple(
    echt + "/"
    for echt in (
        _echt_pad(os.path.abspath(p))
        for p in sorted({sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix, "/usr/share/zoneinfo"})
    )
    if echt is not None
)


def _leesbaar(pad, _pad=_pad, _echt_pad=_echt_pad, _mappen=_LEESBAAR) -> bool:
    if pad is None:
        return True  # de eigen, lege werkmap (`os.listdir()`)
    tekst = _pad(pad)  # een fd (int), een pad uit pathlib of een eigen object is geen pad: geweigerd
    echt = _echt_pad(tekst) if tekst is not None else None
    return echt is not None and (echt + "/").startswith(_mappen)


def _schrijft(args: tuple, _len=len, _type=type, _int=int, _tekst=_tekst, _schrijven=_SCHRIJVEN) -> bool:
    """Opent dit `open`-event (pad, modus, vlaggen) om te schrijven? De modus van `open()` en de vlaggen van `os.open`."""
    if _len(args) < 3:
        return False
    modus, vlaggen = _tekst(args[1]), args[2]
    if modus is not None and ("w" in modus or "a" in modus or "x" in modus or "+" in modus):
        return True
    return _type(vlaggen) is _int and (vlaggen & _schrijven) != 0


def _op_de_lijst(naam: str, _lijst=_TOEGESTANE_IMPORTS) -> str | None:
    """De naam op de lijst waar `naam` onder valt, of None."""
    deel = naam
    while deel:  # `numpy.linalg._umath_linalg` valt onder `numpy`; `concurrent.interpreters` niet onder iets
        if deel in _lijst:
            return deel
        deel = deel.rpartition(".")[0]
    return None


def module_op_de_lijst(naam: str) -> bool:
    """Mag de sandbox `naam` importeren? Ook de AST-controle vooraf (`tools/scriptcontrole.py`) leest deze lijst."""
    return _op_de_lijst(naam) is not None


def _c_bestand_toegestaan(
    naam: str, bestand, pakketten, _len=len, _pad=_pad, _echt_pad=_echt_pad, _achtervoegsels=_ACHTERVOEGSELS
) -> bool:
    """C-code uit een bestand (`_imp.create_dynamic`) alleen uit het bestand dat bij die naam hoort (#1704).

    CPython zoekt de init-functie op het laatste deel van de naam; de naam zegt dus niets over het bestand. Zo laadde de
    C-code van cffi als `numpy._cffi_backend`, en Tcl uit `lib-dynload` als `statistics._tkinter`: beide buiten de hook
    om. Daarom één bestand per naam: `numpy.linalg._umath_linalg` laadt alleen
    `<map van numpy>/linalg/_umath_linalg.<achtervoegsel>`, en dat bestand ligt (na symlinks) in die map. `pakketten` zijn
    de mappen van de pakketten op de lijst bij de afsluiting (`_pakketmappen`). Geen C-code op het hoogste niveau: wat de
    lijst uit de stdlib in C nodig heeft, laadt het kindproces vooraf (`_STDLIB_C`).
    """
    delen = naam.split(".")
    pad = _pad(bestand)
    if _len(delen) < 2 or pad is None:
        return False
    for deel in delen:
        if not deel.isidentifier():
            return False
    echt = _echt_pad(pad)
    if echt is None:
        return False
    rest = "/" + "/".join(delen[1:])
    for pakket, mappen in pakketten:
        if pakket != delen[0]:
            continue
        for map_ in mappen:
            if not echt.startswith(map_ + "/"):
                continue
            for achtervoegsel in _achtervoegsels:
                if _echt_pad(map_ + rest + achtervoegsel) == echt:
                    return True
    return False


def _toon(pad, _pad=_pad, _repr=repr, _type=type, _int=int) -> str:
    """Het pad voor een melding, zonder code van het object zelf (geen `repr` van iets onbekends)."""
    tekst = _pad(pad)
    return _repr(tekst) if tekst is not None else _repr(pad) if _type(pad) is _int else "(geen pad)"


def _maak_hook(pakketten: tuple[tuple[str, tuple[str, ...]], ...]):
    """De audit hook, met alles wat hij gebruikt als standaardwaarde, vastgelegd bij de afsluiting (#1704).

    De hook zelf staat nergens waar het script hem vindt: alleen in de lijst van de interpreter (gc is dicht).
    """

    def _audit(
        event: str,
        args: tuple,
        _verboden=_VERBODEN_EVENTS,
        _functiedelen=_FUNCTIEDELEN,
        _pad_events=_PAD_EVENTS,
        _len=len,
        _tekst=_tekst,
        _op_de_lijst=_op_de_lijst,
        _c_bestand_toegestaan=_c_bestand_toegestaan,
        _pakketten=pakketten,
        _schrijft=_schrijft,
        _leesbaar=_leesbaar,
        _toon=_toon,
        _Geweigerd=Geweigerd,
        _GeweigerdeImport=GeweigerdeImport,
    ) -> None:
        if event.startswith(_verboden):
            raise _Geweigerd(f"Niet toegestaan in de sandbox: {event}")
        if event == "object.__setattr__" or event == "object.__delattr__":
            naam = _tekst(args[1]) if _len(args) > 1 else None
            if naam in _functiedelen:
                raise _Geweigerd(f"Niet toegestaan in de sandbox: {event} {naam}")
        elif event == "import" and args:
            naam = _tekst(args[0])
            bestand = args[1] if _len(args) > 1 else None  # alleen bij C-code uit een eigen bestand
            if (
                naam is None
                or _op_de_lijst(naam) is None
                or (bestand is not None and not _c_bestand_toegestaan(naam, bestand, _pakketten))
            ):
                raise _GeweigerdeImport(f"Niet toegestaan in de sandbox: import {naam}", name=naam)
        elif event in _pad_events:
            pad = args[0] if args else None
            if (event == "open" and _schrijft(args)) or not _leesbaar(pad):
                raise _Geweigerd(f"Niet toegestaan in de sandbox: {event} {_toon(pad)}")

    return _audit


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


def _weiger_ingebouwde_module(spec, /, _getattr=getattr, _tekst=_tekst, _GeweigerdeImport=GeweigerdeImport):
    naam = _tekst(_getattr(spec, "name", None))
    raise _GeweigerdeImport(f"Niet toegestaan in de sandbox: import {naam}", name=naam)


def _sluit_nieuwe_c_code_af() -> None:
    """Na de afsluiting geen C-code meer van buiten de pakketten op de lijst (#1704).

    De C-code uit de stdlib die de lijst nodig heeft (`_STDLIB_C`, ingebouwd of in `lib-dynload`), laadt het kindproces
    hier vooraf. Daarna laadt de hook alleen nog C-code uit het eigen bestand van een module in een pakket op de lijst
    (`_c_bestand_toegestaan`), dus niets meer uit `lib-dynload`. `importlib.import_module` geeft geen `import`-event voor
    de module zelf, en `_imp.create_builtin` heeft er geen: in deze Python zijn onder meer `_posixshmem`, `_socket`,
    `_remote_debugging` en `syslog` ingebouwd. Daarom weigert `create_builtin` nu elke module. De oorspronkelijke functie
    blijft nergens bewaard: een bewaking die haar in een closure hield, gaf haar terug. Een geweigerde module valt als een
    ontbrekende, zoals bij een `import`.
    """
    for naam in _STDLIB_C:
        with contextlib.suppress(ImportError):  # niet in elke build; wie haar nodig heeft, valt terug of meldt het
            __import__(naam)
    vars(_imp)["create_builtin"] = _weiger_ingebouwde_module  # in het modulewoordenboek, zoals _schakel_uit


def _pakketmappen() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Per pakket op de lijst zijn mappen (`__path__`, na symlinks), zoals het bij de afsluiting geladen is.

    Een module zonder `__path__` (`statistics`, `fractions`) heeft geen submodules, dus ook geen C-code eronder.
    """
    uit = []
    for naam in sorted(_TOEGESTANE_IMPORTS):
        mappen = getattr(sys.modules.get(naam), "__path__", None)
        if mappen is None:
            continue
        echt = (_echt_pad(os.path.abspath(p)) for p in mappen if isinstance(p, str))
        uit.append((naam, tuple(m for m in echt if m is not None)))
    return tuple(uit)


def _sluit_af() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_AS, (_GEHEUGEN_BYTES, _GEHEUGEN_BYTES))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    gc.disable()  # geen finalizer van het script midden in de hook; `gc.enable` zet _schakel_uit uit
    _schakel_uit()
    _sluit_nieuwe_c_code_af()
    sys.addaudithook(_maak_hook(_pakketmappen()))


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
