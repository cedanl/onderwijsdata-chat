### Beveiliging: run_analysis uit te zetten, en de sandbox onderzocht
- Met `RUN_ANALYSIS_ENABLED=false` staat `run_analysis` niet in de toolset en noemt de systeemprompt de tool niet; een
  aanroep, ook een rapportfiguur uit een script, krijgt een vaste weigering zonder kindproces (metric
  `edudata_sandbox_runs_total{outcome="weigering"}`). Standaard aan; met de vlag aan blijven toolset, prompt en
  prompthash gelijk. Wie instellingsdata aanzet, zet de vlag uit of laat de scripts in een aparte runner draaien.
- Nieuwe tests proberen vanuit het kindproces geheimen van de server te lezen (omgeving, `/proc`), iets naar buiten
  te sturen (netwerk, DNS, processen, schrijven) en de server te raken. Langs `os.environ` en `/proc` kwam geen geheim
  terug. Wel kwamen lxml, tokenizers, libc via cffi, Tcl, een subinterpreter en `sys.remote_exec` om de afscherming
  heen, konden `pidfd_send_signal`, `prlimit`, `setpriority` en `sched_setaffinity` een proces van dezelfde gebruiker
  stoppen of verzwakken, en maakten `_posixshmem`, `os.mknod` en `os.mkfifo` een bestand buiten de werkmap. Die wegen
  zijn dicht, per soort: het kindproces importeert alleen nog van een vaste lijst (pandas, numpy, plotly, hun
  afhankelijkheden en een paar rekenmodules), en elke functie die een ander proces aanwijst, weigert. Wat daardoor niet
  meer werkt in een script: `df.style`, `df.plot` en `figure.to_html()`.
- Ook door de hele tool, met de AST-controle ervoor, las een script de geheimen van de server: via een importfunctie
  van pandas laadde de C-code van cffi onder een naam van numpy, en een tekst die over zijn eigen pad loog, liet de
  controle een ander bestand zien dan er geopend werd. Een interne functie van numpy zette de controle uit. Nu weigert
  de AST-controle privé-attributen (`_naam`), functies die een module laden en teksten die een module buiten de lijst
  noemen; het kindproces laadt C-code alleen uit het eigen bestand van de module, toetst de tekens die echt geopend
  worden, en kent `type` niet meer. Een script dat `df._append` of `type(x)` gebruikt, krijgt nu een weigering of een
  `NameError`.
- Daarna kwamen er nog twee wegen door de hele tool: `pd.read_pickle` gaf via een pickle de functies om de regels van
  de controle in het kindproces te vervangen, en `operator.attrgetter` haalde interne delen op met een tekst, waarmee
  Tcl uit de stdlib laadde onder de naam van een module zonder submodules. Nu leest de controle in het kindproces geen
  naam meer die een script kan vervangen (alles ligt vast bij de start), weigert ze ontpickelen, tracers en het
  vervangen van de code van een functie, gaat geen pad door `/proc`, en laadt C-code alleen uit het bestand op de plek
  van de modulenaam in pandas of numpy. De AST-controle weigert ook `read_pickle`, `np.load`, `attrgetter`,
  `methodcaller` en `as_strided`. De afscherming blijft geen grens: numpy geeft een script dat de eerste controle
  omzeilt toegang tot het eigen geheugen, en de eerste controle is een patroonwacht; een aparte runner is de oplossing.
- Nieuw ontwerpdocument "Isolatie van run_analysis": bedreigingsmodel, de uitkomst van de tests, een aparte
  runner-container (schets in `docs/schetsen/runner/`, niet in gebruik) en een beoordeling van gVisor.
