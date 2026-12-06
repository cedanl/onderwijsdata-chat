### Chat: een weigering om een onderdrukte cel terug te rekenen blijft een eigen antwoord (#1469)
- Weigert het model zonder tools om een onderdrukte cel uit het totaal en de zichtbare delen terug te rekenen, dan ziet de
  gebruiker nu dat een onderdrukte cel niet wordt teruggerekend. Eerder verving de code die weigering door "valt buiten
  wat ik kan beantwoorden", terwijl de vraag wel over open onderwijsdata ging.
- De tekst komt uit code: geen bronnen en geen "Antwoord van <model>" eronder. Een weigering van een vraag buiten het
  domein, zoals over het weer, houdt de vaste weigering.
