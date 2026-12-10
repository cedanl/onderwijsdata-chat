### Herleidbaarheid: de CSV-kop van een CBS-tabel noemt haar laadselectie (#1499)
- Onder de bronregel van een CBS-tabel die met een selectie geladen is, staat nu de regel "selectie bij het laden:
  Onderwijssoort = Wetenschappelijk onderwijs (A025297); Studierichting = Totaal (T001072); perioden 2015/16-2025/26":
  elke vastgezette dimensie met label en code, en de perioden. Zonder die regel was niet te zien op welk deel van de
  tabel de getallen rusten.
- Een tabel zonder vastgezette dimensie krijgt geen lege regel; een selectie, som of grafiek op de tabel houdt de regel.
