### Chat: het recept van een tabel gaat mee met het gesprek, ook op een andere server (#1314)
- Een beurt onthoudt hoe elke tabel is opgehaald, tot het gesprek wordt opgeslagen; dan komt dat recept bij het gesprek
  en werkt een export na een herstart nog. Dat wachtende recept stond in het geheugen van één server: werd het gesprek
  op een andere server opgeslagen, of na een herstart, dan ging het stil verloren. Het staat nu in de database (nieuwe
  tabel `wachtende_recepten`, op SQLite en PostgreSQL vanzelf aangemaakt bij de start), onder een pseudoniem van de
  accountnaam, met alleen de datakey, het recept (toolnaam en toolargumenten, nooit een script of data) en het tijdstip.
- Hooguit 10000 recepten, en 2000 per account: één account verdringt de recepten van een ander niet. Het opslaan
  van een gesprek leest ze in één keer, hoeveel tabellen het gesprek ook noemt. Na 30 dagen ruimt de nachtelijke opschoning een recept op. Ze zitten in de export van "Mijn
  gegevens" (`wachtende_recepten`) en gaan weg bij "Verwijder al mijn gegevens", ook van een gesprek dat nooit is
  opgeslagen. Is de database even weg, dan heeft die tabel geen recept; het antwoord gaat door.
