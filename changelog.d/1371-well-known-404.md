### `/.well-known/…` geeft een JSON-404 in plaats van de app (#1371)
- `/.well-known` (en alles eronder, zoals `/.well-known/oauth-protected-resource` en
  `/.well-known/openid-configuration`) gaf met een gebouwde frontend `index.html` met 200. Een MCP-client die daar
  OAuth-metadata zoekt, kreeg HTML en een parse-fout. Het pad staat nu in `GERESERVEERDE_PADEN` en geeft 404
  `{"detail": "Niet gevonden"}`, voor elke methode. De app heeft geen OAuth-metadata; een echte route op zo'n pad wint.
