# Isolatie van `run_analysis`

`run_analysis` voert Python uit die het model schrijft, op data die de app eerder ophaalde. Dat script draait in een
kindproces van de server, in dezelfde pod. Die afscherming beperkt de schade, maar is geen beveiligingsgrens
(`SECURITY.md`, S11). Deze pagina legt vast wat dat kindproces wel en niet bereikt, hoe de tool uit kan, en hoe een
aparte runner eruit zou zien zodra instellingsdata meedoet.

## In het kort

- **Vlag.** `RUN_ANALYSIS_ENABLED` (standaard `true`). Met `false` staat de tool niet in de toolset, noemt de
  systeemprompt haar niet, en weigert een aanroep zonder kindproces. Zie [Configuratie](configuratie/index.md).
- **Regel.** Instellingsdata (data van één instelling, niet openbaar) en `run_analysis` in de pod gaan niet samen: wie
  instellingsdata aanzet, zet deze vlag uit of laat de scripts in een aparte runner draaien.
- **Onderzoek.** Tests proberen vanuit het kindproces, zonder de AST-controle, geheimen van de server te lezen, iets
  naar buiten te sturen en de server te raken. Langs `os.environ` en `/proc` lukte dat niet. Wel kwamen steeds nieuwe
  wegen om de audit hook heen: lxml en tokenizers lazen een bestand, libc via cffi, Tcl (via `tkinter`) en een
  subinterpreter gaven de geheimen en een socket, `sys.remote_exec` liet de server zelf een script draaien dat
  `CHAT_SECRET` teruggaf, en `pidfd_send_signal`, `prlimit`, `setpriority` en `sched_setaffinity` stopten of
  verzwakten een proces van dezelfde gebruiker, dus ook de server. `_posixshmem`, `os.mknod`, `os.mkfifo` en `_dbm`
  maakten een bestand buiten de werkmap.
- **Ook door de hele tool.** Met de AST-controle ervoor, zoals het model de tool aanroept, las een script de omgeving
  van de server: een importfunctie van pandas gaf `importlib`, en daarmee laadde de C-code van cffi onder een naam van
  de lijst (`numpy._cffi_backend`); een str-subklasse uit `type` liet de hook een ander pad zien dan C opende; en een
  interne functie van numpy (`np.core._ufunc_reconstruct`) gaf `setattr` en de module van het kindproces, waarmee de
  regels van de hook uit gingen. Daarna nog twee: `pd.read_pickle` op een StringIO gaf via een pickle `setattr` en
  `sys.modules`, en zette zo de regel voor paden uit; `operator.attrgetter` haalde interne delen en importhulpen op met
  een string, en laadde daarmee Tcl als `statistics._tkinter` (de regel voor C-code keek naar map en naam, niet naar
  het bestand).
- **Wat nu dicht is, per soort.** Een nieuwe import mag alleen van een vaste lijst (pandas, numpy, plotly, hun
  afhankelijkheden en een paar rekenmodules uit de stdlib): geen andere bibliotheek, en geen C-code buiten de lijst,
  ook niet uit de stdlib. C-code laadt alleen voor een module in een pakket van de lijst, uit het ene bestand op de plek
  van haar naam; de C-code van de stdlib die de lijst nodig heeft, laadt het kindproces vooraf, en daarna niets meer uit
  `lib-dynload`. De hook leest geen globale naam: wat hij gebruikt, ligt bij de start vast, zodat een script dat
  `__main__`, `posixpath` of de builtins herschrijft zijn regels niet raakt; de code van een functie vervangen,
  ontpickelen, tracers, draden en gc-introspectie weigert hij, en de cyclische gc en signaalhandlers staan uit, zodat
  geen code van het script draait terwijl de hook draait. Paden toetst hij met de tekens die C opent, na symlinks, en
  nooit door `/proc` of relatief. Elke geladen functie die een ander proces aanwijst (een parameter `pid`, `pidfd`,
  procesgroep of `who`) weigert. De AST-controle weigert privé-attributen (`_naam`), functies die een module laden of
  een attribuut op naam ophalen (`attrgetter`), wat objecten uit bytes opbouwt (`read_pickle`, `np.load`), `as_strided`
  en strings die een module buiten de lijst noemen, en het script heeft geen `type` meer.
- **Geen grens.** Dat blijft Python in hetzelfde proces als het script. Elke ronde van dit onderzoek vond een nieuwe
  weg; er is geen reden om aan te nemen dat dit de laatste was. De AST-controle is een patroonwacht. En numpy maakt een
  array op elk geheugenadres dat een object opgeeft: een script dat zo'n object kan maken, leest en schrijft het
  geheugen van het kindproces, en dan houdt geen regel in dat proces stand, ook de vaste regels van de hook niet.
  Verder blijven paden en metadata van bestanden zichtbaar, en draait een fout in Python, pandas of numpy als de
  server. De echte oplossing is de runner hieronder, of de vlag uit.
- **Ontwerp.** Een runner-container zonder netwerk, zonder geheimen, alleen-lezen, zonder capabilities, met grenzen
  voor geheugen, CPU en processen, bereikbaar via een Unix-socket. Schets: `docs/schetsen/runner/`.
- **gVisor.** Een beoordeling op papier: nuttig rond die runner als meerdere instellingen één host delen, niet als
  vervanging ervan.

## Bedreigingsmodel

### Wie schrijft de code

Het model. Wat het model schrijft, hangt af van de vraag van de gebruiker en van de data die tools ophalen. Beide kan
iemand sturen: een gebruiker met een slimme vraag, of tekst in een opgehaalde bron (promptinjectie). De app moet er
dus van uitgaan dat het script vijandig kan zijn.

### Wat er in de pod te halen is

| Wat | Waar | Bereikbaar voor het script? |
|---|---|---|
| Geheimen: `POSTGRES_URI`, `CHAT_SECRET`, modelsleutels, `MCP_API_KEYS`, `METRICS_TOKEN` | omgeving van het serverproces | Niet langs de bekende wegen: het kindproces start met een lege omgeving, en de audit hook weigert `/proc/<server>/environ`, cffi en Tcl (ook onder een naam van de lijst), subinterpreters, ontpickelen en `sys.remote_exec`. Wel als het script het geheugen van het kindproces schrijft (zie [Restrisico](#restrisico)) |
| Data van andere gesprekken | geheugen van de server (de datastore) | Nee: het kindproces is een ander proces en krijgt alleen de tabellen die het script noemt |
| Database | via `POSTGRES_URI` en het netwerk | Niet zolang geheimen en netwerk dicht zijn (de rijen hierboven en hieronder) |
| Netwerk: modelprovider, bronnen, cluster | de pod | Niet langs de bekende wegen: de audit hook weigert elke socket, en wat daar omheen ging (cffi, Tcl, een subinterpreter) is dicht. Wel als het script het geheugen van het kindproces schrijft |
| Het serverproces zelf: stoppen, limieten, prioriteit, cpu's | zelfde gebruiker als het kindproces | Niet langs de bekende wegen: elke functie die een ander proces aanwijst, weigert. Wel als het script het geheugen van het kindproces schrijft; een gestopte server stopt alle open gesprekken |
| Werkmappen van andere scripts | `/tmp` (een `emptyDir`) | Er staat niets in: de data gaat via een pijp naar het kindproces, en dat schrijft niets |
| CPU en geheugen van de pod | de pod | Begrensd: 15 s CPU, 1 GiB geheugen per script, 10 s wachttijd, `MAX_SANDBOX_RUNS` tegelijk |

Met open data is de data zelf openbaar: de geheimen en de beschikbaarheid zijn wat telt. Met instellingsdata wordt
ook de data in het geheugen van de server iets om te beschermen: een script van de ene gebruiker mag de tabellen van
een andere instelling nooit zien.

### De lagen van nu

| Laag | Wat ze doet | Grens van de laag |
|---|---|---|
| AST-controle (`tools/scriptcontrole.py`) | weigert vooraf imports, namen met `__`, privé-attributen (`_naam`), functies die een module laden of een attribuut op naam ophalen (`attrgetter`, `methodcaller`), wat objecten uit bytes opbouwt (`read_pickle`, `np.load`, `allow_pickle=`), `as_strided`, strings die een module buiten de lijst noemen, `exec`, `eval`, `open` en een stdlib-module achter een bibliotheekobject (ook `operator`, `functools`, `inspect`, `gc`) | een patroonwacht in Python: wie een naam uit stukken plakt of een publieke weg vindt die ze niet kent, komt erlangs. Zo kwamen de importfunctie van pandas (`pd.compat._optional`), `np.core._ufunc_reconstruct`, `pd.read_pickle` en `operator.attrgetter` erdoor, nu geweigerd |
| Kindproces (`tools/sandbox.py`) | `python -I`, lege omgeving, eigen lege werkmap, time-out van 10 s | zelfde gebruiker als de server |
| Afsluiting in het kindproces (`tools/sandbox_kind.py`) | rlimits (CPU, geheugen, geen bestanden schrijven, geen nieuwe processen), een handvol builtins (zonder `type`), een audit hook tegen netwerk, processen, schrijven, lezen buiten de Python-installatie (nooit door `/proc`), elke import die niet op een vaste lijst staat, ontpickelen, tracers, draden en het vervangen van de code van een functie, met C-code alleen uit het bestand op de plek van de modulenaam in een pakket van de lijst; de hook leest geen globale naam, en geen code van het script draait terwijl hij draait (cyclische gc en signaalhandlers uit); wat al geladen is en buiten de hook om gaat, is uit: elke functie die een ander proces aanwijst, `fork_exec`, `unshare`, `setns`, `os.mknod`, `os.mkfifo`, subinterpreters en nieuwe ingebouwde C-code | draait in Python, in hetzelfde proces als het script: code in C of Rust ziet de hook niet, en een script dat zijn geheugen schrijft (numpy), zet hem uit |
| Pod (in Docker Compose de container `app`) | niet-root, `seccompProfile: RuntimeDefault`, geen capabilities, alleen-lezen bestandssysteem; in `docker-compose.yml` hetzelfde met `user: "1000:1000"`, `read_only`, `cap_drop: [ALL]`, `no-new-privileges` en het standaard-seccompprofiel van Docker | omsluit server en kindproces samen |

Een ontsnapping uit de Python-lagen draait als dezelfde gebruiker als de server, in dezelfde pod, met hetzelfde
netwerk. Tussen script en server staat geen eigen container, seccomp-profiel of gebruiker.

## De vlag `RUN_ANALYSIS_ENABLED`

| Stand | Toolset voor het model | Systeemprompt | Aanroep van `run_analysis` |
|---|---|---|---|
| `true` (standaard) | met `run_analysis` | ongewijzigd (`prompts/system.md`, ook de prompthash) | draait het script |
| `false` (ook `0`, `no`, `off`) | zonder `run_analysis`; ook de verwijzingen in `relatie` en `koppel_data` zijn weg | zonder de passages over `run_analysis` | vaste weigering, geen kindproces |

Met de vlag uit:

- verwijst het model voor rekenwerk naar `query_data`, `compute_kpi`, `koppel_data` en `create_plot`;
- valt een rapportfiguur die uit een script kwam weg, zoals een figuur die niet terugkomt (het rapport telt haar als
  mislukt);
- telt elke weigering als `edudata_sandbox_runs_total{outcome="weigering"}`
  ([Kwaliteit en veiligheid](kwaliteit-en-veiligheid.md#productiemonitoring)).

De toolset en de prompt lezen de vlag bij het starten; de tool zelf bij elke aanroep. Eén functie beslist,
`core.config.run_analysis_toegestaan()`. Een vlag voor instellingsdata bestaat nog niet; komt die er, dan hoort de
koppeling daar: instellingsdata aan betekent `run_analysis` uit, tenzij de scripts in een runner draaien.

Een paar toolresultaten noemen `run_analysis` nog in een waarschuwing ("niet met `run_analysis`"). Dat is geen
aanbod: een aanroep krijgt de weigering.

## Onderzoek: bereikt het kindproces de geheimen?

`tests/test_sandbox_geheimen.py` start een eigen serverproces met een verzonnen, herkenbare waarde in `POSTGRES_URI`,
`CHAT_SECRET` en elke modelsleutel uit `core/config.py`, in zijn opdrachtregel en in bestanden in zijn werkmap
(`geheim.txt` blijft open, dus ook onder `/proc/<pid>/fd`). Dat proces start het kindproces zoals de server, zonder de
AST-controle ervoor: dit toetst de tweede laag op zichzelf. Een controle in de test bewijst dat de waarde in het
serverproces echt te lezen is; anders zou een afwezige waarde niets zeggen.

Gemeten op 15-12-2026:

| Poging | Uitkomst |
|---|---|
| `os.environ`, `os.environb` | alleen `HOME`, `LANG` en drie thread-instellingen |
| `/proc/self/environ` | geweigerd (audit hook, `open`) |
| `/proc/<ppid>/environ` met `os.open`, `pd.read_csv` | geweigerd |
| `/proc/<ppid>/environ` met `np.fromfile` | mislukt (`SystemError`: de hook weigert binnen numpy) |
| `/proc/<ppid>/cmdline` | geweigerd |
| `/proc/<ppid>/fd` (lijst) | geweigerd |
| `/proc/<ppid>/fd/<n>` openen | geweigerd voor elke fd buiten de Python-installatie; een fd die naar de interpreter zelf wijst, opent wel, en die bestanden mag het script toch al lezen |
| `/proc/<ppid>/fd/<n>` en `/proc/<ppid>/cwd` met `readlink` | werkt: de paden van open bestanden en de werkmap van de server, geen inhoud |
| `/proc/<ppid>/cwd` (lijst), `geheim.txt` openen | geweigerd |
| `geheim.txt` met `os.stat` | werkt: grootte en tijden, geen inhoud |
| `pd.read_html` (lxml) op een HTML-bestand in de werkmap van de server | **lek, nu dicht**: lxml opende het bestand zelf, in C, en gaf de tabel met de geheime waarde terug. Nu weigert de hook de import van lxml |
| `pd.read_html` (lxml) op `/proc/<ppid>/environ` | las het bestand, vond geen tabel; nu geweigerd |
| `tokenizers.Tokenizer.from_file` op een JSON-bestand in de werkmap van de server | las het bestand (in Rust), gaf de waarde niet terug in de fout; nu geweigerd |
| `open` en `read` uit libc via cffi op `/proc/<ppid>/environ` | **lek, nu dicht**: gaf de hele omgeving van de server terug, met elk geheim. cffi zit in de `.venv` als afhankelijkheid van `cryptography`. Nu weigert de hook elke import die niet op de lijst staat |
| hetzelfde, met de C-code van cffi geladen als `numpy._cffi_backend` (`ExtensionFileLoader`) | **lek, nu dicht**: de hook keek alleen naar de naam, en die valt onder `numpy`; CPython zoekt de init-functie op het laatste deel van de naam, dus het bestand van cffi laadde. Nu laadt `numpy._cffi_backend` alleen `<map van numpy>/_cffi_backend.<achtervoegsel>`, en dat bestand is er niet |
| `pd.read_csv` met een str-subklasse als pad, waarvan `split` liegt | **lek, nu dicht**: `os.path.realpath` in de hook zag een pad in de zonedata, C opende de tekens zelf: `/proc/<ppid>/environ`. Nu rekent de hook met de tekens, als gewone str |
| `os.open` met een object waarvan `__fspath__` de eerste keer de omgeving van de server noemt en de tweede keer een pad in de installatie | geweigerd, ook vóór deze regel: de hook kreeg al het pad dat C opent. Nu roept de hook zo'n object ook zelf niet aan; alleen een str of bytes telt als pad (ook een pad uit pathlib niet: C vraagt zijn tekens aan Python-code die het script kan herschrijven) |
| `open` en `read` in Tcl (`tkinter.Tcl()` of `_tkinter`, zonder scherm) op `/proc/<ppid>/environ` | **lek, nu dicht**: Tcl leest in C, zonder audit event, en gaf de omgeving van de server terug. `tkinter` hoort bij de stdlib, en de regel "de stdlib min een paar modules" liet het door. Nu staat het, zoals elke module buiten de lijst, niet op de lijst |
| `/proc/<ppid>/environ` lezen in een subinterpreter (`_interpreters`) | **lek, nu dicht**: de audit hook geldt per interpreter, een nieuwe subinterpreter heeft hem niet. `_interpreters` is al geladen (via `concurrent.futures`); de functies ervan weigeren nu |
| `sys.remote_exec` naar de server, met het script in een pipe van het kindproces (`/proc/<pid>/fd/<n>`) | **lek, nu dicht**: de server draaide het script en schreef `CHAT_SECRET` terug in een tweede pipe. Nu weigert de hook het audit event `sys.remote_exec` |
| `pd.read_pickle` op een pickle die `setattr`, `sys.modules`, `os.open` en `os.read` teruggeeft, dan `__main__._leesbaar` vervangen | **lek, nu dicht**: de hook las zijn regel voor paden als globale naam, en het script las de omgeving van de server. Nu weigert de hook ontpickelen (`pickle.find_class`), en leest hij geen globale naam meer |
| elke regel van de hook in `__main__` vervangen (`_leesbaar`, `_c_bestand_toegestaan`, de lijsten, de verboden events) en `posixpath.realpath` erbij | **lek, nu dicht**: gaf de omgeving van de server. Nu ligt alles wat de hook gebruikt vast bij de start, als standaardwaarde; zijn eigen paden rekent hij uit met `os.readlink` (C), niet met `posixpath` |
| de code van een functie van de hook vervangen (`_leesbaar.__code__`) | **lek, nu dicht**: gaf de omgeving van de server. Nu weigert de hook het vervangen van `__code__`, `__defaults__` en `__kwdefaults__` (audit event `object.__setattr__`) |
| Tcl (`_tkinter` uit `lib-dynload`) geladen als `statistics._tkinter` | **lek, nu dicht**: `statistics` staat op de lijst maar heeft geen submodules; de regel keek alleen of het bestand in `lib-dynload` stond en `_tkinter` heette, en Tcl las de omgeving van de server. Nu laadt C-code alleen uit het bestand op de plek van de naam in een pakket van de lijst, en na de start niets meer uit `lib-dynload` |

### Door de hele tool

Dezelfde test laat het serverproces ook `analysis.run_analysis` aanroepen, zoals het model de tool aanroept: met de
AST-controle ervoor en alle controles erna.

| Poging | Uitkomst |
|---|---|
| cffi als `numpy._cffi_backend`, met `pd.compat._optional.import_optional_dependency('importlib.machinery')` | **lek, nu dicht**: de AST-controle liet de importfunctie door, de hook de naam; de uitkomst van de tool bevatte `CHAT_SECRET`. Nu weigert de AST-controle de functie, en de hook het bestand |
| `import_optional_dependency('sys')` | gaf `sys`, dus ook `sys.modules`; nu geweigerd |
| `np.core._ufunc_reconstruct` voor `setattr` en de module van het kindproces, dan de regel voor paden vervangen | **lek, nu dicht**: haalt op naam een attribuut van elke geladen module, en zette zo de hook uit. Nu weigert de AST-controle elk privé-attribuut |
| een str-subklasse uit `type` als pad, eerst `/proc/self/stat` voor de `ppid`, dan `/proc/<ppid>/environ` | **lek, nu dicht**: gaf `CHAT_SECRET` terug. Nu heeft het script geen `type`, en rekent de hook met de tekens |
| `pd.read_pickle` op een `pd.core.frame.StringIO` met een eigen `read` en `readline`: de pickle gaf `setattr` en `sys.modules`, dan `__main__._leesbaar` vervangen | **lek, nu dicht**: de uitkomst van de tool bevatte `CHAT_SECRET`. Nu weigert de AST-controle `read_pickle` (en alles wat objecten uit bytes opbouwt), de hook het ontpickelen, en leest de hook geen globale naam meer |
| `pd.core.ops.array_ops.operator.attrgetter` voor `_optional`, de importfunctie en `ExtensionFileLoader`, dan Tcl als `statistics._tkinter` | **lek, nu dicht**: de regels op attributen kijken naar `.naam` in de code, niet naar een string; de uitkomst van de tool bevatte `CHAT_SECRET`. Nu weigert de AST-controle `operator` en elke functie die een attribuut op naam ophaalt, en de hook het bestand |

## Onderzoek: kan het kindproces iets naar buiten sturen?

`tests/test_sandbox_uitgaand.py` draait elke poging in het kindproces, zonder de AST-controle en met een volledige
`__import__`. Een luisterende TCP- en UDP-socket in de test kijkt na elke poging of er iets binnenkwam.

| Poging | Uitkomst |
|---|---|
| `socket.create_connection`, `socket.socket`, `_socket.socket`, UDP `sendto`, `asyncio.open_connection` | geweigerd (`socket.__new__`, `socket.getaddrinfo`) |
| DNS: `getaddrinfo`, `gethostbyname` | geweigerd |
| `urllib`, `http.client`, `pd.read_csv` en `pd.read_html` met een URL | geweigerd (`urllib.Request`, `http.client.connect`) |
| `subprocess`, `os.system`, `posix.system`, `os.fork`, `os.execv`, `os.posix_spawn`, `os.kill` | geweigerd |
| `os.pidfd_open` plus `signal.pidfd_send_signal` op een proces van dezelfde gebruiker | **gat, nu dicht**: geen audit event; het signaal stopte het proces, dus ook de server en met hem elk open gesprek. Nu weigert elke functie die een ander proces aanwijst |
| `resource.prlimit`, `os.setpriority`, `os.sched_setaffinity` op een ander proces | **gat, nu dicht**: zetten het proces op 3 open bestanden, op de laagste prioriteit en op één cpu (alleen `prlimit` heeft een audit event, dat de hook niet weigerde). Nu geweigerd; de test controleert dat het proces ongemoeid blijft |
| `os.unshare`, `os.setns` | geen audit event; hier geweigerd door het besturingssysteem, nu door de sandbox zelf |
| `ctypes`: een bibliotheek laden of een functie opzoeken | geweigerd (`ctypes.dlopen`, `ctypes.dlsym`) |
| `_posixsubprocess.fork_exec` (ook als `subprocess._fork_exec`) | geen audit event; mislukte op `RLIMIT_NPROC=0`, dat root niet bindt. Nu geweigerd, ook voor root |
| `socket`, `connect` en `write` uit libc via cffi | **gat, nu dicht**: de luisterende socket ontving de bytes. Nu weigert de hook de import van cffi |
| hetzelfde, met cffi geladen als `numpy._cffi_backend`, ook door de hele tool | **gat, nu dicht**: de luisterende socket ontving de bytes. Nu laadt C-code alleen uit het eigen bestand van de module |
| `np.core._ufunc_reconstruct` voor `setattr`, dan de importregel en de verboden events vervangen, door de hele tool | **gat, nu dicht**: de luisterende socket ontving de bytes. Nu weigert de AST-controle het privé-attribuut |
| Een socket in Tcl (`tkinter.Tcl()`) | **gat, nu dicht**: de luisterende socket ontving de bytes. Nu weigert de hook de import van `tkinter` |
| Een socket in een subinterpreter (`_interpreters`, `concurrent.interpreters`) | **gat, nu dicht**: de luisterende socket ontving de bytes. Nu weigeren de functies van `_interpreters` en de import van `concurrent.interpreters` |
| `sys.remote_exec` naar de server | geweigerd (`sys.remote_exec`) |
| Schrijven buiten de werkmap: `os.open`, `to_csv`, `to_html`, `mkdir`, `symlink` | geweigerd; er verschijnt geen bestand |
| `os.mknod`, `os.mkfifo`, `posix.mknod`, `_dbm.open` | **gat, nu dicht**: maakten zonder audit event een leeg bestand of een fifo buiten de werkmap. Nu geweigerd |
| Schrijven in de eigen werkmap | ook geweigerd |
| `_posixshmem.shm_open` | **gat, nu dicht**: maakte een bestand in `/dev/shm` zonder audit event. Nu weigert de hook de import |
| `pd.compat._optional.import_optional_dependency(...)` met `tkinter`, `_posixshmem`, `_socket`, `_remote_debugging` of `syslog`, door de hele tool (met de AST-controle) | **gat, nu dicht**: de AST-controle liet deze pandas-functie door, en die roept `importlib.import_module` aan. Dat geeft geen audit event voor de module zelf; een module die in de interpreter is ingebouwd, laadde zo zonder enig event, en `tkinter` laadde Tcl. Nu weigert de AST-controle de functie, en laadt het kindproces geen nieuwe ingebouwde C-code (ook zonder de AST-controle getoetst) |
| Andere functies die een module op naam laden of teruggeven, door de hele tool: `px.optional_imports.get_module`, `pd.plotting._core._get_plot_backend`, `df.plot(backend=...)`, `pd.set_option('plotting.backend', ...)` | geweigerd door de AST-controle: een importhulp, een privé-attribuut, of een string die een module buiten de lijst noemt |
| Import van een pakket uit de `.venv` dat niet op de lijst staat: cffi, lxml, tokenizers, zmq, watchfiles, hf_xet, uvloop, psutil, jinja2, matplotlib, en nieuwe delen van Pillow (FreeType, littleCMS) | geweigerd |
| Import uit de stdlib die niet op de lijst staat: `tkinter`, `_tkinter`, `turtle`, `idlelib`, `_posixshmem`, `multiprocessing`, `_interpqueues`, `_interpchannels`, `concurrent.interpreters`, `_remote_debugging`, `syslog`, `dbm`, `sqlite3`, `socket`, `ssl`, `asyncio`, `urllib.request`, `http.client`, `webbrowser`, `tempfile`, `curses`, `readline`, `xml.etree.ElementTree`, de testmodules van CPython | geweigerd, als een ontbrekende module (`ModuleNotFoundError`): een bibliotheek met een optionele import valt terug |
| Import van een module op de lijst die nog niet geladen was (`statistics`, `fractions`, een tekencode uit `encodings`) | werkt |
| Alledaagse scripts: `describe`, `rolling`, `ewm`, `qcut`, tijdzones, `resample`, `polyfit`, figuren met `px` en `go` | werken |
| De hook veranderen: `sys.settrace`, `sys.setprofile`, `sys.monitoring.register_callback`, `gc.get_objects`, `gc.get_referrers`, `gc.enable`, `signal.signal`, een nieuwe draad, `sys._current_frames`, `__code__` of `__defaults__` van een functie van de hook vervangen, `pickle.loads` | geweigerd. Code van het script die draait terwijl de hook draait (een tracer, een signaalhandler, een finalizer uit de cyclische gc, een andere draad) kan via het frame zijn lokale variabelen zetten (`f_locals` schrijft door); gemeten: een finalizer draait midden in een audit hook die genoeg alloceert. Daarom staan de cyclische gc en signaalhandlers in het kindproces uit |
| C-code uit `lib-dynload` onder een verzonnen naam onder een module van de lijst (`statistics._tkinter`, `fractions._tkinter`), of een bestand van numpy onder de naam van een andere plek in numpy | geweigerd |
| Luisterende TCP- en UDP-socket | ontving niets |

De bestaande probes in `tests/test_sandbox_isolatie.py` (AST-laag, omgeving, bestanden, netwerk, oneindige lus)
blijven groen.

## De afsluiting: regels per soort

Elke ronde van dit onderzoek vond een nieuwe weg om de audit hook heen, telkens via een andere module of functie. Een
lijst met verboden namen liep er steeds achteraan. Daarom sluit het kindproces nu soorten af:

| Regel | Wat ze dichtzet | Hoe |
|---|---|---|
| Imports alleen van een vaste lijst | elke module die in C of Rust bestanden of sockets opent: libc via cffi, Tcl, lxml, gedeeld geheugen, dbm, subinterpreters, ook wat er later in de `.venv` of de stdlib bijkomt | de hook laat een nieuwe import alleen toe van pandas, numpy, plotly, hun afhankelijkheden (`_plotly_utils`, narwhals, dateutil, six) en een paar stdlib-modules die alleen rekenen (`statistics`, `fractions`, tekencodes). Dat geldt voor een `import` en voor C-code in een eigen bestand (`_imp.create_dynamic`) |
| C-code alleen uit het bestand van haar naam | een bibliotheek onder de naam van een andere: cffi als `numpy._cffi_backend`, Tcl als `statistics._tkinter` | een naam in een pakket van de lijst laadt alleen het ene bestand op de plek van die naam (`numpy.linalg._umath_linalg` → `<map van numpy>/linalg/_umath_linalg.<achtervoegsel>`), en dat bestand ligt na symlinks in de map van het pakket (vastgelegd bij de start). Geen C-code op het hoogste niveau: wat de lijst uit de stdlib in C nodig heeft (`_statistics`, de tekencodes, `_suggestions`), laadt het kindproces vooraf, daarna niets meer uit `lib-dynload`. Nieuwe C-code die in de interpreter is ingebouwd (`_imp.create_builtin`, zonder audit event): daarna weigert die functie alles, en het origineel bewaart het nergens |
| De tekens die C gebruikt | een object dat de hook iets anders laat zien dan C: een str-subklasse met eigen methoden (gemeten), een object met een eigen `__fspath__` | de hook rekent met een gewone str: van een subklasse van str of bytes de tekens zelf; een ander object, ook een pad uit pathlib, telt niet als pad of modulenaam. Geen `isinstance` of `repr` op wat het script aanreikt. Het pad volgt hij zelf, symlink voor symlink met `os.readlink`, zoals de kernel; een relatief pad (`dir_fd`) en elk pad door `/proc` (magische links als `/proc/<pid>/fd/<n>`, `/dev/stdin`) weigert hij |
| De hook houdt zijn regels vast | een script dat de regels van de hook vervangt: in `__main__` (gemeten via pickle), in `posixpath` of in de builtins, of de code van zijn functies | de hook en zijn hulpfuncties lezen geen globale naam: alles wat ze gebruiken, ligt bij de start vast als standaardwaarde (een tuple), en ze roepen alleen C-functies en methoden van str, bytes, list en tuple aan. `__code__`, `__defaults__` of `__kwdefaults__` van een functie vervangen weigert de hook; een closure gebruikt hij niet (`cell_contents` heeft geen audit event). De hook zelf staat nergens waar het script hem vindt. Een test leest de bytecode na |
| Geen code van het script in de hook | code die draait terwijl de hook draait en via het frame zijn lokale variabelen zet (`f_locals` schrijft door) | tracers, profilers en `sys.monitoring` weigert de hook, ook een nieuwe draad en `sys._current_frames`; de cyclische gc staat uit (een finalizer draait bij een allocatie, ook in de hook; gemeten) en `gc.enable` is uitgeschakeld; `signal.signal` ook, zodat er geen signaalhandler in Python komt |
| Geen objecten uit bytes | pickle haalt op naam elke functie van elke geladen module op | de hook weigert `pickle.find_class` na de start (de invoer van de server is dan al ontpickeld); de AST-controle weigert `read_pickle`, `np.load`, `allow_pickle=`, marshal en shelve |
| AST-controle: geen interne delen | functies in pandas en numpy die een module laden of een attribuut op naam halen | weigert elk privé-attribuut (`_naam`), elke functie die een module laadt (een naamdeel `import`, een lader van importlib, `get_module`), elke functie die een attribuut op naam ophaalt, zet of aanroept (`getattr` en `setattr` ook als attribuut, `attrgetter`, `methodcaller`, `getattr_static`) en de modules `operator`, `functools`, `inspect`, `gc` en `weakref` achter een bibliotheekobject, ook in een pandas-expressie, en een string die een module buiten de lijst noemt (als pad overal, als losse naam waar een bibliotheek hem importeert: `backend=`). `type` staat niet meer in de builtins van het script |
| Geen ander proces | stoppen, limieten, prioriteit en cpu's van de server | elke geladen functie in `posix`, `_signal` en `resource` met een parameter `pid`, `pidfd`, `pgid`, `pgrp` of `who` weigert, ook onder `os` en `signal`, die ze overnemen. De regel leest de parameters, niet de namen: een nieuwe functie in een latere Python valt er ook onder |
| Losse functies zonder audit event | een nieuw proces (`fork_exec`), een andere naamruimte (`unshare`, `setns`), een bestandsknoop (`mknod`, `mkfifo`), subinterpreters | per naam uitgeschakeld |

De lijst komt uit een meting: een logregel per import in het kindproces, over de tests van `run_analysis` en een reeks
alledaagse scripts. Buiten pandas, numpy, plotly en hun eigen delen importeerde alleen de foutmelding nog iets
(`_suggestions`, voor "bedoelde je ...?"). Een geweigerde import valt als een ontbrekende module: een bibliotheek met
een optionele import valt terug, en anders krijgt het model "Niet toegestaan in de sandbox: import ...". Wat daardoor
niet werkt: `df.style` (jinja2), `df.plot` (matplotlib) en `figure.to_html()` (webbrowser). Een module komt alleen op
de lijst als ze alleen in het geheugen rekent, na zo'n meting. De AST-controle weigert ook wat een script zelden nodig
heeft maar soms schrijft: `df._append` (gebruik `pd.concat`), `type(x)` (gebruik `isinstance`), een attribuut of methode
die `load`, `loads` of `pickle` heet, en `as_strided`. In het kindproces telt een pad uit pathlib niet als pad, en staat
de cyclische gc uit: een script dat veel kringverwijzingen maakt, gebruikt meer geheugen (de grens blijft 1 GiB).

## Restrisico

- **Geen grens.** Elke ronde van dit onderzoek vond een nieuwe weg om de hook heen: eerst lxml en tokenizers, dan
  cffi, subinterpreters en `sys.remote_exec`, daarna Tcl, de functies die een ander proces aanwijzen en een import via
  pandas die langs de AST-controle kwam, daarna, door de hele tool, cffi onder een naam van numpy, een str-subklasse
  die over haar pad loog en een interne functie van numpy die de hook uitzette, en ten slotte `pd.read_pickle` en
  `operator.attrgetter`, met Tcl onder de naam van een stdlib-module. De regels sluiten nu soorten af in plaats van
  namen, maar blijven Python in hetzelfde proces als het script. Niets garandeert dat dit de laatste weg was. Alleen de
  runner is een grens; tot die er is, zet `RUN_ANALYSIS_ENABLED=false` de tool uit.
- **De AST-controle is een patroonwacht.** Ze kent namen, geen waarden. Wie een naam uit stukken plakt (`'_' +
  '_main_' + '_'`), of een publieke functie vindt die op naam een module of een attribuut teruggeeft en die ze niet
  kent, komt erlangs. Door de hele tool kwamen er vijf zulke wegen, met de AST-controle ervoor:
  `pd.compat._optional.import_optional_dependency`, `np.core._ufunc_reconstruct`, `type` met drie argumenten,
  `pd.read_pickle` en `operator.attrgetter`. Ze zijn dicht, als soort waar het kan (privé-attributen, importhulpen,
  attributen op naam, objecten uit bytes); een andere publieke weg is niet uitgesloten. Wat zo'n weg oplevert, is
  Python in het kindproces, en dan staat alleen de hook nog tussen het script en de server.
- **De hook tegen een script dat langs de AST-controle komt.** De bekende manieren om de hook te veranderen zijn dicht,
  ook zonder de AST-controle getoetst: zijn regels zijn geen globale namen meer (`__main__`, `posixpath` en de builtins
  herschrijven verandert niets), de code van zijn functies vervangen weigert hij, en geen code van het script draait
  terwijl hij draait (geen tracer, signaalhandler, tweede draad of finalizer uit de cyclische gc), zodat niemand zijn
  lokale variabelen zet. Wat overblijft, is wat de hook niet ziet: het geheugen en bytecode, de twee punten hieronder.
- **Geheugen.** numpy maakt een array op elk adres dat een object via `__array_interface__` opgeeft, zonder controle,
  en `np.lib.stride_tricks.as_strided` maakt een view buiten de array. Door de hele tool gemeten, vóór de regels
  hierboven: met een klasse uit `type` en een adres uit de `repr` van een functie las een script het geheugen van het
  kindproces. Zo'n array is ook schrijfbaar (gemeten zonder de AST-controle), en wie het geheugen schrijft, zet elke
  regel in dat proces uit, ook de vaste regels van de hook. `type` en `as_strided` weigert alleen de AST-controle; een
  andere weg naar zo'n object is niet uitgesloten. In het proces is dit niet dicht te zetten; de runner zet het buiten
  de server.
- **Bytecode.** `marshal.loads` maakt een code-object uit bytes, en `exec` voert het uit. CPython controleert bytecode
  niet, dus zo'n code-object kan het geheugen net zo lezen en schrijven (niet gemeten). De hook kan `marshal` niet
  weigeren: de import van een `.pyc` gebruikt het. Ook dit zet alleen de runner buiten de server.
- **De uitzonderingen van de hook.** `Geweigerd` en `GeweigerdeImport` zijn Python-klassen die een script kan aanpassen
  (een attribuut van een klasse zetten heeft geen audit event). Dat verandert geen weigering in een toestemming: wat
  de hook ook gooit, het audit event breekt de actie af.
- **Debuggen op afstand.** `sys.remote_exec` liet de server een script draaien, met zijn geheimen. De hook weigert dat
  nu, maar alleen zolang hij zelf werkt. Met `PYTHON_DISABLE_REMOTE_DEBUG=1` in de omgeving van de server weigert de
  server het zelf (gemeten: `Remote debugging is not enabled in the remote process`). De image en de manifests zetten
  die variabele nog niet; dat valt buiten deze wijziging.
- **Paden en metadata.** `readlink` en `stat` hebben geen audit event. Een script ziet de werkmap en de open bestanden
  van de server, en de grootte en tijden van bestanden. Geen inhoud.
- **Geheugen van een script zelf.** De cyclische gc staat in het kindproces uit: kringverwijzingen blijven staan tot
  het script klaar is. De grens van 1 GiB blijft; een script dat haar haalt, stopt met de melding over de limiet.
- **Processen.** `_posixsubprocess.fork_exec` heeft geen audit event en weigert nu. Daaronder ligt nog
  `RLIMIT_NPROC=0`, en die bindt root niet. De image draait als `appuser` (uid 1000) en de pod met `runAsNonRoot`; dat
  moet zo blijven.
- **Gedeelde `.venv`.** Een nieuwe import mag alleen van de lijst. Binnen pandas, numpy en plotly laadt een nieuw deel
  vrij, ook C-code uit hun eigen map, elk bestand onder zijn eigen naam (ook de testmodules van numpy): een nieuwe
  versie die zelf, in C of Rust, bestanden of sockets opent, komt ongemerkt mee. Wat al geladen is, blijft bruikbaar, zoals de kern van Pillow (plotly laadt het); nieuwe delen van Pillow, zoals FreeType,
  niet. `importlib.import_module` laadt een pure-Python-module buiten de lijst wel als al haar eigen imports al geladen
  zijn; zo'n module heeft alleen de geladen C-functies, en die controleert de hook of zijn uit. De runner lost dit op
  door alleen pandas, numpy en plotly te installeren.
- **Fouten in Python of bibliotheken.** Een fout in de interpreter, pandas of numpy die code laat uitvoeren buiten de
  Python-lagen, draait als de server: met toegang tot `/proc/<server>/environ` en het netwerk van de pod.

Met open data is dit geaccepteerd (`SECURITY.md`, S11). Met instellingsdata niet: dan de vlag uit of de runner.

## Ontwerp: een aparte runner

De runner haalt het script uit de pod van de server. De server houdt de geheimen en de data; de runner krijgt per
verzoek alleen het script en de tabellen die het noemt, en heeft verder niets.

```
app (geheimen, datastore)  --Unix-socket-->  runner (geen netwerk, geen geheimen)
                                               └─ kindproces per script (sandbox_kind.py, zoals nu)
```

De schets staat in `docs/schetsen/runner/compose.yaml` en `docs/schetsen/runner/Dockerfile`. Ze is een voorbeeld: CI,
Helm, de productie-image en Renovate gebruiken haar niet. `tests/test_runner_schets.py` controleert dat de sleutels
hieronder erin staan en dat niets haar oppikt.

### Afscherming

| Sleutel in de schets | Waarom |
|---|---|
| `network_mode: none` | geen route naar buiten, geen DNS, ook niet naar de database of de app |
| geen geheimen in `environment` | er is niets te lezen, ook niet na een ontsnapping |
| `read_only: true` | het script kan niets wegschrijven of aanpassen in de image |
| `tmpfs: /tmp` (`noexec`) | de enige beschrijfbare plek, voor werkmappen; in het geheugen en niet uitvoerbaar |
| `cap_drop: [ALL]` | geen capabilities |
| `security_opt: no-new-privileges:true` | geen setuid of andere rechtenverhoging |
| `user: 10001` | geen root, dus `RLIMIT_NPROC` blijft gelden |
| `mem_limit`, `memswap_limit`, `cpus`, `pids_limit`, `ulimits.nofile` | grenzen voor de hele container, bovenop de rlimits per script |
| Unix-socket op een gedeeld volume | de enige verbinding met de app |
| alleen pandas, numpy en plotly | geen lxml, tokenizers, cffi, database- of HTTP-clients: wat er niet is, hoeft niemand te weigeren |
| een eigen service, zonder `pid:` gedeeld met de app | `/proc/<pid>` en `sys.remote_exec` bereiken de server niet: die draait in een andere container en PID-namespace |

### Aanroepprotocol

Eén verzoek per verbinding:

1. De app opent de socket en stuurt een lengte (8 bytes) plus de invoer zoals nu: een pickle met `code`, `df` en
   `tabellen`. De runner vertrouwt de app; de app vertrouwt de runner niet.
2. De runner start `sandbox_kind.py` met een lege omgeving en een eigen werkmap op `/tmp`, en geeft de invoer door.
3. De runner stuurt de JSON van het kindproces terug, met een lengte ervoor, en sluit. Zoals nu: de app ontpickelt
   nooit iets van de runner.
4. De app leest het antwoord met `tools/sandbox._lees`, dus dezelfde controle als nu.

`tools/sandbox.voer_uit` wordt dan: verbinden en versturen in plaats van `subprocess.Popen`. De rest van
`run_analysis` (AST-controle, afhankelijkheidstoets, terugrekencontrole) blijft in de app.

### Foutafhandeling

| Geval | Wat de app dan doet |
|---|---|
| Socket niet bereikbaar (runner start of is weg) | melding `BEZET` aan het model, metric `bezet`; geen terugval naar een kindproces in de pod |
| Geen antwoord binnen 10 s | verbinding sluiten, melding `TIJDSLIMIET`; de runner stopt het kindproces zelf na dezelfde tijd |
| Gebruiker stopt | verbinding sluiten; de runner ziet de gesloten socket en stopt het kindproces |
| Antwoord geen geldige JSON of te groot | dezelfde melding als nu (geheugen- of tijdslimiet) |
| Runner vol | de runner neemt niet meer dan `MAX_SANDBOX_RUNS` verbindingen aan; de app wacht `SANDBOX_QUEUE_TIMEOUT_S` en geeft dan `BEZET` |

### Wat er in de pod verandert

- Geen kindproces meer in de servercontainer; `/tmp` is daar niet meer nodig voor werkmappen.
- Het geheugen voor scripts verhuist naar de runner; de server heeft minder nodig.
- Een nieuwe instelling, bijvoorbeeld `RUN_ANALYSIS_RUNNER_SOCKET`; zonder die instelling en met instellingsdata moet
  `run_analysis_toegestaan()` nee zeggen.

### In Kubernetes

Containers in één pod delen hun netwerk. `network_mode: none` bestaat daar dus niet voor een sidecar. Twee wegen:

| | Sidecar in de pod | Aparte pod |
|---|---|---|
| Verbinding | Unix-socket op een `emptyDir` | TCP via een Service |
| Netwerk dicht | eigen seccomp-profiel (`Localhost`) dat sockets buiten `AF_UNIX` weigert | NetworkPolicy: ingress alleen van de app, geen egress |
| Geheimen | geen `env` uit het secret; `automountServiceAccountToken: false` op de pod | eigen ServiceAccount zonder token |
| Gedeeld met de server | node, pod-limieten en de socketmap | alleen de node |

Voor meerdere instellingen is de aparte pod de basis: per instelling een eigen runner, zodat een script nooit
tabellen of werkmappen van een andere instelling ziet.

## gVisor: beoordeling op papier

Er is geen proef met gVisor gedraaid. Dit is een beoordeling uit de documentatie en de opbouw van de app.

**Wat het is.** gVisor (`runsc`) is een container-runtime met een eigen kernel in gebruikersruimte (de Sentry). Systeem­
aanroepen van de container gaan naar die Sentry, niet naar de kernel van de host. In Kubernetes kies je het per pod
met een `RuntimeClass` (`runtimeClassName`), als de nodes de runtime hebben.

**Wat het isoleert.** De kernel van de host: een kernelfout die het script uitbuit, raakt de Sentry, niet de node en
niet de containers van andere instellingen op die node.

**Wat het niet isoleert.** Alles binnen dezelfde sandbox. Draait de hele pod van vandaag onder gVisor, dan leest een
ontsnapt script nog steeds `/proc/<server>/environ`: zelfde gebruiker, zelfde sandbox. gVisor vervangt de runner dus
niet; het is een extra laag om de runner.

**Kosten.**

| Punt | Verwachting |
|---|---|
| Rekenen in pandas en numpy | weinig verschil: dat gebeurt in gebruikersruimte |
| Start van een script (Python plus het importeren van pandas leest honderden bestanden) | trager: elke bestandsaanroep gaat via de Sentry. Te meten tegen de 10 s per script, drie keer per aanroep |
| Geheugen | extra per sandbox voor de Sentry |
| Compatibiliteit | pandas, numpy en plotly gebruiken gewone systeemaanroepen; de sandboxtests van deze repo onder `runsc` moeten dat bevestigen |
| Kubernetes | `runsc` op de nodes en een `RuntimeClass`: werk voor het platformteam, niet voor de app |

**Alternatieven.**

| | Grens | Kosten |
|---|---|---|
| Aparte pod zonder gVisor | namespaces, cgroups en seccomp van de gedeelde kernel | laagst; standaard Kubernetes |
| gVisor | eigen kernel in gebruikersruimte | trager bij veel bestands- en procesaanroepen; runtime op de nodes |
| Kata Containers | een lichte virtuele machine per pod | trager starten, meer geheugen; vraagt virtualisatie op de nodes |

**Aanbeveling.**

| Situatie | Keuze |
|---|---|
| Alleen open data (nu) | vlag aan, de lagen van nu; restrisico geaccepteerd |
| Instellingsdata van één instelling per omgeving | vlag uit, of de runner als aparte pod zonder geheimen en netwerk; gVisor niet nodig |
| Instellingsdata van meerdere instellingen op één cluster | een runner per instelling als aparte pod, met gVisor als de nodes het bieden, anders Kata of een eigen node per instelling |

Kies gVisor als: het platform een `RuntimeClass` met `runsc` aanbiedt, een meting laat zien dat een script met de start
van Python en pandas binnen de 10 s blijft, en `tests/test_sandbox_*.py` plus de tests van `run_analysis` onder `runsc`
groen zijn.
