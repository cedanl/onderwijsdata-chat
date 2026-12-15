# Schets van een aparte runner voor run_analysis. Alleen een voorbeeld: CI, Helm en de productie-image gebruiken dit
# bestand niet, en Renovate slaat docs/schetsen over. Het ontwerp staat in docs/sandbox-isolatie.md.
#
# Bij invoering: het base-image op digest pinnen zoals de Dockerfile in de root, de versies uit uv.lock halen en
# runner.py schrijven (de lus uit het aanroepprotocol in het ontwerp). Tot dan bouwt deze schets niet.
FROM python:3.14-slim

# Alleen wat een script mag gebruiken: pandas, numpy en plotly (met hun eigen afhankelijkheden). Geen lxml, tokenizers,
# database- of HTTP-clients en geen compiler: wat niet geïnstalleerd is, hoeft de audit hook niet te weigeren.
RUN pip install --no-cache-dir pandas==3.1.2 numpy==2.4.6 plotly==7.2.0 \
    && useradd --no-create-home --shell /usr/sbin/nologin --uid 10001 runner

WORKDIR /runner

# Het kindproces van de app, ongewijzigd: dezelfde afsluiting (rlimits, audit hook, beperkte builtins) als in de pod.
COPY tools/sandbox_kind.py ./sandbox_kind.py
# De lus: leest per verbinding één verzoek van de Unix-socket, start sandbox_kind.py als kindproces met een lege
# omgeving en een eigen werkmap op /tmp, en stuurt de JSON-uitkomst terug.
COPY docs/schetsen/runner/runner.py ./runner.py

USER runner

CMD ["python", "-I", "-B", "/runner/runner.py", "--socket", "/run/runner/runner.sock"]
