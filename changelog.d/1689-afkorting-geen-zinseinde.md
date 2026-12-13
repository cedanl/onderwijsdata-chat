### Antwoordcontroles: een afkorting is geen zinseinde (#1689)
- De controle op tellingen ("10 van de 12 hogescholen daalden") en de controle op rekensommen knippen een antwoord nu
  in zinnen met dezelfde splitser als de kernzinnen (`agent/zinnen.py`). Een punt achter een afkorting ("ca.",
  "bijv.", "o.a.", "1 okt. 2025") sluit geen zin meer af. "Bij ca. 10 van de 12 hogescholen daalde de instroom" is
  zo één zin met een benadering en geeft geen valse melding meer.
- Een antwoord met duizenden zinnen op één regel kost de splitser lineair werk.
