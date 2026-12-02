### `/redoc` geeft een JSON-404 in plaats van de app (#1277)
- `/redoc` (en alles eronder) gaf met een gebouwde frontend `index.html` met 200, alsof daar ReDoc stond. Het pad staat
  nu in `GERESERVEERDE_PADEN` en geeft 404 `{"detail": "Niet gevonden"}`, voor elke methode, net als `/docs`.
