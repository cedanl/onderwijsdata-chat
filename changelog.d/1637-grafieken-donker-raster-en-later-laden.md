### Chat en dashboards: zacht raster in het donkere thema, grafieken en kaart laden pas wanneer nodig
- In het donkere thema had een grafiek in de chat een bijna wit raster en witte aslijnen, feller dan de lijnen en staven
  zelf. De chat gebruikt nu hetzelfde zachte, donkere raster als het rapport; in het lichte thema verandert niets.
- De chat begint de grafiekbibliotheek (Plotly) te laden zodra het model een grafiek gaat maken, terwijl de server de
  grafiek nog bouwt. Een gesprek zonder grafiek laadt Plotly niet. Lukt het voorladen niet, dan probeert de grafiek het
  zelf opnieuw.
- Een grafiek in de chat tekent pas als ze bijna in beeld komt; tot dan houdt een lege plaats haar hoogte vast, zodat de
  pagina niet verspringt. Het label, de CSV-knop, de noten en "Toon de waarden" staan er meteen. Een getekende grafiek
  blijft staan als ze uit beeld scrolt. Zo houdt een gesprek met meer grafieken een telefoon niet meer seconden vast.
- Op Mijn instelling laden Plotly en de basiskaart van "Locaties" pas als die sectie bijna in beeld is, en dan
  tegelijk. Het openen van het dashboard blijft zo vlot op een telefoon; de tabel en de regel "Niet op de kaart" staan
  er meteen.
