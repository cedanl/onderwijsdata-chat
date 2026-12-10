### Chat: een berekende scriptconstante in een dict per label of een lijst telt weer niet als bewijs (#1561)
- De afhankelijkheidstoets van `run_analysis` vergelijkt een sleutel zonder tegenhanger in een dict (een dict per
  instelling na een top-n, `to_dict('index')`, een sleutel uit de data) met de waarde onder elke sleutel van de
  herhaling, zoals al bij een rij zonder tegenhanger. Een lijst van losse getallen met een andere lengte lijnt vanaf
  het begin en vanaf het eind uit. Een getal dat het script zelf uitrekent (`a + b`) en dat in elke herhaling op zijn
  plek blijft, is zo weer een scriptconstante; de getalcontrole meldt "255.000" als het model het als data noemt.
- Een berekend percentage dat in de herhaling onder een andere sleutel terugkomt, blijft bewijs (#1475).
