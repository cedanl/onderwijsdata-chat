### RIO: `get_rio_instelling` geeft per vestiging ook de plaats (#1468)
- Per instelling staat naast `vestigingscodes` nu `vestigingen_met_plaats`: per vestiging de code en de plaats, gesorteerd
  op code. Bij Aeres Hogeschool (30TX): 30TX00 Ede, 30TX01 Dronten, 30TX02 Almere, 30TX03 Wageningen, 30TX04 Nijmegen. Het
  model kan zo de vraag "in welke plaatsen heeft zij vestigingen?" beantwoorden, zonder naar `get_rio_data` uit te wijken.
- De plaats is het deel achter de laatste puntkomma in de naam van de vestiging in RIO ("Aeres Hogeschool; Ede"), uit
  dezelfde erkenningen op de peildatum: geen extra RIO-aanroep. Heeft de naam geen puntkomma, dan staat er geen plaats
  (niet de hele naam). `vestigingscodes`, `vestigingen` en `aantallen` zijn ongewijzigd.
