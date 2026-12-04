### Chat: `run_analysis` met een script dat vijf jaarbestanden leest blijft binnen 10 seconden (#1446)
- Een script dat alle vijf DUO-jaarbestanden met hun totaal- en selectiebestanden las (±450.000 rijen) kostte zo'n
  18 seconden, vooral in de afhankelijkheidstoets: die zette elke invoertabel om naar JSON en zocht daar de getallen in.
  Ze leest de getallen nu per unieke waarde per kolom, een tabel die als `df` en via `store_get` meegaat één keer, en
  draait tegelijk met de terugrekencontrole: de hele aanroep duurt een seconde of negen, met dezelfde uitkomst.
