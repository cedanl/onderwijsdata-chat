### De logregel per chatverbinding noemt geen client-adres en geen query meer (#1349)
- Uvicorn schreef per WebSocket-verbinding een regel met het client-adres en het pad met de query
  (`198.51.100.41:0 - "WebSocket /api/chat?..." [accepted]`). Achter een vertrouwde proxy (`FORWARDED_ALLOW_IPS`)
  is dat het adres van de bezoeker. Een logfilter in `logging_config.py` maakt er `- - "WebSocket /api/chat"
  [accepted]` (of `403`) van; de regel zelf blijft, net als de start-, stop- en foutregels.
