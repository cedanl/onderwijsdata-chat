"""Een TestClient met Host `localhost` (zie core/herkomst.py).

Met APP_ENV=local weigert de app een Host buiten localhost, IP-adressen en de hosts van SERVER_URL en CORS_ORIGINS
(DNS-rebinding), dus ook `testserver`, de standaard van TestClient. `websocket_connect` negeert base_url en gebruikt
altijd `ws://testserver`; deze client zet daar ook localhost voor.
"""

from urllib.parse import urljoin

from fastapi.testclient import TestClient

LOKAAL = "http://localhost"


class LokaleTestClient(TestClient):
    def __init__(self, app, base_url: str = LOKAAL, **kwargs):
        super().__init__(app, base_url=base_url, **kwargs)

    def websocket_connect(self, url: str, *args, **kwargs):
        return super().websocket_connect(urljoin("ws://localhost", url), *args, **kwargs)
