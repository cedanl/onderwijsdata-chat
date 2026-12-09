### Chat: een afgerond gemiddelde wordt niet meer ingetrokken (#1476)
- Een heel getal dat de afronding (half naar boven) is van een decimaal in de opgehaalde data, telt als gedekt: 26.342
  bij een gemiddelde van 26.341,5, zoals een percentage al afgerond mocht worden. 26.343 blijft ongedekt.
- Na een intrekking vraagt de herschrijfinstructie een aantal personen (studenten, eerstejaars, inschrijvingen) als
  heel getal, half naar boven afgerond, en nooit met een decimaal ("26.341,5 studenten").
