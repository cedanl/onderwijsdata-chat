### Chat: de melding "opnieuw opgehaald" overleeft een herstart en geldt op elke server (#1313)
- Haalt de app data voor een gebruiker opnieuw bij de bron op (na een herstart, uit het recept), dan meldt het antwoord
  dat de cijfers kunnen afwijken. Die vlag stond in het geheugen van één server: na een herstart of op een tweede
  server ontbrak de melding. Ze staat nu in de database (nieuwe tabel `herlaadvlaggen`, op SQLite en PostgreSQL vanzelf
  aangemaakt bij de start), onder een pseudoniem van de accountnaam, met alleen de datakey en de dag.
- Hooguit 5000 vlaggen; na 30 dagen ruimt de nachtelijke opschoning een vlag op. Ze zitten in de export van "Mijn
  gegevens" (`herlaadvlaggen`) en gaan weg bij "Verwijder al mijn gegevens". Is de database even weg, dan ontbreekt de
  melding; het antwoord gaat door.
