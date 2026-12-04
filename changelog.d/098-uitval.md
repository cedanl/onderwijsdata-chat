### Chat: landelijk vsv-cijfer is niet het OCW-cijfer, en geen eigen ho-uitvalcijfer (#1405, #1406)
- `get_cbs_data` geeft bij CBS 85368NED een vaste `definitienoot`: het is niet het cijfer nieuwe vsv'ers van OCW/DUO
  (andere definitie en populatie: bekostigd, DUO-registratie, leeftijdsgrens; dat ligt lager). De optie "Voortijdig
  schoolverlaten, landelijk (CBS)" op het uitvalformulier en de systeemprompt zeggen het ook (#1405).
- Uitval in het hbo of wo: de app heeft geen uitvalcijfer en het model rekent er geen uit CBS 83286NED/83282NED ("uit
  het hbo op peilmoment" telt de overstap naar het wo mee, alle hbo-starters, laatste cohort 2022). Het zegt dat en
  verwijst naar de Factsheet Studiesucces van de Vereniging Hogescholen (besluit b, #1406).
