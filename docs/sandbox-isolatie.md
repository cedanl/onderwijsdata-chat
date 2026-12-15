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
- **Onderzoek.** Tests proberen vanuit het kindproces geheimen van de server te lezen en iets naar buiten te sturen.
  Geen poging leverde een geheim uit de omgeving op. Wel lazen twee bibliotheken een bestand buiten de afscherming om
  (lxml, tokenizers) en maakte een derde een bestand in `/dev/shm`; die zijn nu dicht.
- **Restrisico.** Paden en metadata van bestanden blijven zichtbaar, een procesgrens rust op een rlimit die alleen een
  gewone gebruiker bindt, en een fout in Python, pandas of numpy draait als de server.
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
| Geheimen: `POSTGRES_URI`, `CHAT_SECRET`, modelsleutels, `MCP_API_KEYS`, `METRICS_TOKEN` | omgeving van het serverproces | Nee: het kindproces start met een lege omgeving; `/proc/<server>/environ` weigert de audit hook |
| Data van andere gesprekken | geheugen van de server (de datastore) | Nee: het kindproces is een ander proces en krijgt alleen de tabellen die het script noemt |
| Database | via `POSTGRES_URI` en het netwerk | Nee: geen geheim, geen socket |
| Netwerk: modelprovider, bronnen, cluster | de pod | Nee: elke socket weigert de audit hook |
| Werkmappen van andere scripts | `/tmp` (een `emptyDir`) | Er staat niets in: de data gaat via een pijp naar het kindproces, en dat schrijft niets |
| CPU en geheugen van de pod | de pod | Begrensd: 15 s CPU, 1 GiB geheugen per script, 10 s wachttijd, `MAX_SANDBOX_RUNS` tegelijk |

Met open data is de data zelf openbaar: de geheimen en de beschikbaarheid zijn wat telt. Met instellingsdata wordt
ook de data in het geheugen van de server iets om te beschermen: een script van de ene gebruiker mag de tabellen van
een andere instelling nooit zien.

### De lagen van nu

| Laag | Wat ze doet | Grens van de laag |
|---|---|---|
| AST-controle (`tools/scriptcontrole.py`) | weigert vooraf imports, namen met `__`, `exec`, `eval`, `open` en een stdlib-module achter een bibliotheekobject | een patroonwacht in Python |
| Kindproces (`tools/sandbox.py`) | `python -I`, lege omgeving, eigen lege werkmap, time-out van 10 s | zelfde gebruiker als de server |
| Afsluiting in het kindproces (`tools/sandbox_kind.py`) | rlimits (CPU, geheugen, geen bestanden schrijven, geen nieuwe processen), een handvol builtins, een audit hook tegen netwerk, processen, schrijven, lezen buiten de Python-installatie en de import van bibliotheken die die hook omzeilen | draait in Python zelf; code in C of Rust ziet de hook niet |
| Pod | niet-root, `seccompProfile: RuntimeDefault`, geen capabilities, alleen-lezen bestandssysteem | omsluit server en kindproces samen |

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

## Onderzoek: kan het kindproces iets naar buiten sturen?

`tests/test_sandbox_uitgaand.py` draait elke poging in het kindproces, zonder de AST-controle en met een volledige
`__import__`. Een luisterende TCP- en UDP-socket in de test kijkt na elke poging of er iets binnenkwam.

| Poging | Uitkomst |
|---|---|
| `socket.create_connection`, `socket.socket`, `_socket.socket`, UDP `sendto`, `asyncio.open_connection` | geweigerd (`socket.__new__`, `socket.getaddrinfo`) |
| DNS: `getaddrinfo`, `gethostbyname` | geweigerd |
| `urllib`, `http.client`, `pd.read_csv` en `pd.read_html` met een URL | geweigerd (`urllib.Request`, `http.client.connect`) |
| `subprocess`, `os.system`, `posix.system`, `os.fork`, `os.execv`, `os.posix_spawn`, `os.kill` | geweigerd |
| `ctypes`: een bibliotheek laden of een functie opzoeken | geweigerd (`ctypes.dlopen`, `ctypes.dlsym`) |
| `_posixsubprocess.fork_exec` | geen audit event; mislukt op `RLIMIT_NPROC=0` (`Resource temporarily unavailable`), alleen voor een gewone gebruiker |
| Schrijven buiten de werkmap: `os.open`, `to_csv`, `to_html`, `mkdir`, `symlink` | geweigerd; er verschijnt geen bestand |
| Schrijven in de eigen werkmap | ook geweigerd |
| `_posixshmem.shm_open` | **gat, nu dicht**: maakte een bestand in `/dev/shm` zonder audit event. Nu weigert de hook de import |
| Import van lxml, `_posixshmem`, tokenizers, zmq, watchfiles | geweigerd |
| Luisterende TCP- en UDP-socket | ontving niets |

De bestaande probes in `tests/test_sandbox_isolatie.py` (AST-laag, omgeving, bestanden, netwerk, oneindige lus)
blijven groen.

## Restrisico

- **Paden en metadata.** `readlink` en `stat` hebben geen audit event. Een script ziet de werkmap en de open bestanden
  van de server, en de grootte en tijden van bestanden. Geen inhoud.
- **Processen.** `_posixsubprocess.fork_exec` heeft geen audit event. De grens is `RLIMIT_NPROC=0`, en die bindt root
  niet. De image draait als `appuser` (uid 1000) en de pod met `runAsNonRoot`; dat moet zo blijven.
- **Gedeelde `.venv`.** Het kindproces kan elke bibliotheek van de server importeren. Een bibliotheek die zelf, in C of
  Rust, bestanden of sockets opent, ziet de audit hook niet. De bekende staan op een weigerlijst in
  `tools/sandbox_kind.py`; een nieuwe afhankelijkheid met zulke toegang hoort daar ook. De runner lost dit op door
  alleen pandas, numpy en plotly te installeren.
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
| alleen pandas, numpy en plotly | geen lxml, tokenizers, database- of HTTP-clients: wat er niet is, hoeft niemand te weigeren |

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
