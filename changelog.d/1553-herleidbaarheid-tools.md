### Tools: kleine herleidbaarheidsfixes (#1553)
- Het Telling-blok noemt per CBS-dataset de selectie waarop de getallen rusten: de laatste volledige selectie van de
  beurt. Een afgekapte eerste pagina (`volledig: false`) levert geen selectieregel meer, zoals "Startjaar: 2008" naast
  een gerichte selectie (#1490).
- `get_cbs_dimension` geeft code → titel en omschrijving: heeft CBS een omschrijving die iets toevoegt, dan komt die mee
  als `{titel, omschrijving}` ("Totaal mannen en vrouwen (inclusief geslacht onbekend)"); zonder omschrijving blijft het
  een korte titel (#1494).
- `compute_kpi` noemt bij `delta`, `max_drop` en `max_rise` op een percentagekolom (`_pct`, `%`, of CBS-eenheid %) de
  eenheid procentpunt (`"+10 procentpunt"`) en verwijst in `let_op` naar `pct_change` of `max_rise` op de telkolom
  (#1496).
- `compute_kpi` met `van`/`tot` werkt op een eigen kolom met gehele jaartallen, ook bij CBS-data; een CBS-kalenderjaar
  (`2015JJ00`) telt nog steeds niet als schooljaar (#1497).
- Een dimensiecode uit `get_cbs_dimension` houdt haar notatie: "Mannen (3000)" wordt niet meer "Mannen (3.000)" (#1498).
