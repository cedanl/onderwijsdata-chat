### ROA: sector en regio ongeacht hoofdletters en koppeltekens (#1615)
- `get_roa_benchmark` weigerde "Mbo4 - ICT- en mediabeheer", "Mbo4 - Elektro- en installatietechniek", "Mbo4 - Bouw en
  infra" en de regio "Groot-Amsterdam" als onbekend, omdat ROA ze anders spelt ("Mbo4 - ict- en mediabeheer", "Groot
  Amsterdam"). Hoofdletters, koppeltekens en dubbele spaties doen er nu niet toe; de tool en de snippet gebruiken de
  naam zoals ROA hem spelt. Bij twee namen die alleen in koppeltekens verschillen wint de exacte naam en raadt de tool
  anders niet. Een echt onbekende naam geeft nog steeds de lijst met bekende namen.
