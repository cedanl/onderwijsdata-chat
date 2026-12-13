### Privacy: één register van de tabellen met gegevens per gebruiker (#1683)
- Export van "Mijn gegevens", "Verwijder al mijn gegevens" en de nachtelijke opschoning lezen hun tabellen nu uit één
  register (`persistence/gebruikersgegevens.py`), met per tabel de sleutel (accountnaam of pseudoniem), de bewaartermijn
  en de SQL. Een test vergelijkt het register met de tabellen in de database: een nieuwe tabel zonder registerregel
  valt op voordat ze uit de export of het verwijderen kan vallen. Voor gebruikers verandert er niets.
