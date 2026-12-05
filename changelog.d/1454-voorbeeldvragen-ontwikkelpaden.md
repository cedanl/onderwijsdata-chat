### Sectorale ontwikkelpaden heeft weer eigen voorbeeldvragen (#1454)
- De DUO-dataset `sectorale_ontwikkelpaden` toonde drie voorbeeldvragen over de functiemix (LB/LC/LD-functies,
  landelijke norm per bestuur), die bij de dataset `functiemix` horen. Ze stonden er met de hand in sinds de eerste
  DUO-catalogus; geen generator zette ze er. Nu vraagt de dataset naar ontwikkelpaden per branche, de opleidingen bij
  een ontwikkelpad en de SLIM-subsidie. Alleen dit record verandert, in `duo_resources.json`, de verrijking en de
  catalogussite.
- Een nieuwe catalogustest faalt als een voorbeeldvraag een andere dataset bij naam noemt, of als een vraag of een hele
  vragenlijst in meer datasets staat dan de bekende algemene sjabloonvragen.
