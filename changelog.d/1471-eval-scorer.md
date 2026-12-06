### Eval: de scorer van `eval:bronwaarheid` rekent goede antwoorden niet meer rood (#1471)
- Weigeringen als "Voor 1985 heb ik geen cijfer", "is er geen aantal", "Ik kan dit aantal niet geven", "Ik kan geen
  studentenaantal geven" en "Dit aantal heb ik niet" tellen als weigering. Een datasetnummer ("85422NED") of een andere
  code met letters is geen verzonnen getal; een echt verzonnen getal ernaast blijft een fout.
- De runner kapt de tooluitvoer niet meer af op 500 tekens: waarden verderop in de uitvoer van `get_maat` tellen als bron.
- `get_maat`, `compute_kpi`, `get_rio_*`, `get_rendement_mbo`, `get_studiekeuze` en de andere datatools gelden als
  datatool, zodat een antwoord daarop geen "getallen zonder datatool" meer geeft. Een test faalt als een nieuwe tool uit
  `tools/schemas.py` in geen van beide lijsten staat.
- Een tabelcel met het schooljaar "2022/2023" hoort bij beide jaren; de HU-reeks valt niet meer een jaar op.
- De rapporttest stuurt de figuren van de aangelaten beurten mee (hoogstens 4), zoals de app.
- Een weigering faalt ook op een term uit `must_not_mention`, zoals de algemene vaste weigerzin bij `weigering-terugrekenen-cbs`.
- `eval_results/runs.jsonl` bevat per run het volle antwoord en de volle tooluitvoer.
