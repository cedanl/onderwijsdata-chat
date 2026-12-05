### Playground-pod krijgt 3 GiB geheugen, gelijk aan test (#1459)
- `manifests/playground/values.yaml`: geheugenlimiet van 2Gi naar 3Gi (de OOMKills van test op 2 GiB, #546). Bewust zonder voorafgaande meting.
