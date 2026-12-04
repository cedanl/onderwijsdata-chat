### Chat: de terugrekencontrole is snel en houdt de chat niet meer stil (#1423)
- De controle die weigert een onderdrukte cel terug te rekenen (totaal min de zichtbare delen) was kwadratisch: vijf
  DUO-jaarbestanden kostten zo'n drie minuten, synchroon in de chat, zodat de liveness-probe de pod herstartte en alle
  open gesprekken wegvielen. Ze rekent nu per tabel en per unieke waarde één keer: vijf jaarbestanden met hun totaal- en
  selectiebestanden (±450.000 rijen) duren een paar seconden, met exact dezelfde uitkomst.
- De antwoordcontrole en het schrappen van zinnen met een ongedekt getal draaien in een thread: pings en `/health`
  blijven antwoorden. Stopt de vraag of haalt ze haar tijdsgrens tijdens de controle, dan eindigt de beurt gewoon en zegt
  het antwoord dat het niet gecontroleerd is.
- Een tweede `run_analysis` of `compute_kpi` op dezelfde tabellen rekent niet opnieuw, ook niet met andere getypte
  getallen in het script; twee controles tegelijk op dezelfde tabellen rekenen één keer.
