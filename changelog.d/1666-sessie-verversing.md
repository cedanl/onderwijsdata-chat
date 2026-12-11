### Inloggen: de sessie wordt ook na het wachtwoordformulier ververst en overleeft een haperende verbinding (#1666)
- Na inloggen met het wachtwoordformulier startte de tokenverversing pas na het herladen van de pagina; wie de app open
  liet staan, werd na `SESSION_TTL_HOURS` (8 uur) uitgelogd. Nu start de verversing na elke manier van inloggen, en ook
  bij het laden als de gebruikersgegevens even niet opgehaald konden worden.
- Een mislukte verversing (geen netwerk, een serverfout) gaf de sessie op. Nu volgt elke minuut een nieuwe poging met
  hetzelfde token, tot het lukt of het token verloopt. Een 401 beëindigt de sessie zoals voorheen; zonder SRAM (geen
  verversing op de server) blijft het bij één stille poging.
- Na uitloggen, het einde van de sessie of een nieuwe login loopt er hooguit één verversing, nooit met het oude token.
