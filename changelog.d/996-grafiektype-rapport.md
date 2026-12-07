### Rapport: per figuur een ander grafiektype kiezen (#996)
- In het rapportvenster staat onder elke figuur met een keuze een keuzelijst "Soort grafiek" met alleen de typen die bij
  haar data passen: een lijn of staven bij een tijdreeks, staven of een taart bij een aandeel in hooguit vijf delen, een
  sankey of staven bij stromen, een kaart of staven bij een kaart. Standaard staat het type uit de chat; het aanbevolen
  type is gemarkeerd, met de reden eronder ("Aanbevolen: Lijngrafiek, omdat de as schooljaren/jaren is.").
- De server controleert het gekozen type tegen dezelfde opties en tekent de figuur opnieuw met dat type, op de eigen
  data en kolommen. Een figuur uit een script, of met maar één passend type, is een "Vaste figuur uit het gesprek".
- `chart_type="auto"` volgt dezelfde regel. Een aandeel met meer dan vijf categorieën (zonder `color_by`) wordt nu een
  staafgrafiek in plaats van een taart.
