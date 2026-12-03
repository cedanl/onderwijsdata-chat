### Een formulier dat niet meer klopt geeft een melding, en een interne fout noemt de actie (#1305)
- De stromen rond het verduidelijkingsformulier (vage vraag, formulier uit code of van het model, antwoord, Wijzig,
  een keuze op de oude kaart, drie vensters van één account tegelijk) zijn met tests vastgelegd; de vier meldingen uit de
  audit van 30-11 waren daarmee niet te reproduceren.
- Een open formulier in de sessie dat niet de vorm heeft die de app zelf zet, geeft nu "Dit formulier is niet meer
  open. Stel je vraag opnieuw." in plaats van een uitzondering die de verbinding sloot; een ongeldige `na` wist geen
  beurten meer uit het gesprek. Zo'n staat komt onder een fout-ID in het log en in `interne_fouten`.
- Een interne fout in een beurt bewaart bij `waar` na welke websocket-actie ze kwam (`verwerking (clarification_form)`),
  zodat een volgende melding na een keuze direct te herkennen is.
