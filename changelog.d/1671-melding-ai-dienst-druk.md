### Chat: een limiet bij de AI-dienst zegt dat het aan de AI-dienst ligt (#1671)
- De toast tijdens het wachten heet nu "De AI-dienst is even druk, nieuwe poging over 8 s…" in plaats van "API rate
  limit bereikt, nieuwe poging over 8s…". Lukt het na de laatste poging nog niet, dan staat er "De AI-dienst is even
  druk. Wacht even en probeer het opnieuw." in plaats van "Te veel verzoeken tegelijk.". Zo is het te onderscheiden
  van de berichtlimiet over je eigen vragen ("Te veel verzoeken in korte tijd. …"), die blijft.
- Een test zoekt in de teksten van `agent/`, `core/` en `routes/` naar "API" en "rate limit"; commentaar, logregels,
  de Prometheus-beschrijvingen en de meldingen van `/mcp` voor ontwikkelaars zijn uitgezonderd.
