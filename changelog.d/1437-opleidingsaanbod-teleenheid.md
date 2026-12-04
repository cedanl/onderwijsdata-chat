### Wat "een opleiding" is in het mbo-opleidingsaanbod (#1437)
- Na `get_duo_data("mbo_opleidingsaanbod")` staat in het Telling-blok een vaste regel: een opleiding is één
  `ERKENDEOPLEIDINGSCODE` (crebo) met `OPLEIDINGSEENHEID_TYPE` = `MBOKWALIFICATIE`, het niveau komt uit `MBONIVEAU`, en
  een rij is één aangeboden opleiding per locatie en leerweg. `dataset_details` geeft dezelfde regel als `telregels`.
- De regel staat in `data/domeinregels.toml` als nieuwe regelsoort `[[telregel]]`, niet in het CKAN-record dat bij elke
  verversing wordt overschreven. `tests/test_domeinregels.py` toetst hem tegen de catalogus.
