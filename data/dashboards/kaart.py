"""De kaart van het dashboard Mijn instelling: de instellingen van de benchmarkregio op stadscoördinaten."""

from __future__ import annotations

from core.plaatsnaam import plaatsnaam

from .. import kaart_regio
from . import benchmark, lading

_ONDERDEEL_KAART = lading.Onderdeel("Kaart", "DUO")

# Handgemaakte referentielijsten met datum en bron (#316); zie tests/test_referentielijsten.py.
REFERENTIELIJSTEN: dict[str, dict[str, str]] = {
    "_CITY_COORDS": {"bijgewerkt": "2026-11-05", "bron": "handmatig: benaderde coördinaten van onderwijssteden"},
}

# Benaderde coördinaten van de plaatsen van de hoofdvestigingen (PLAATSNAAM in hoofdletters, zoals de DUO-adressen hem
# spellen, ook "HENGELO OV" en "VELP GLD") → lat/lon. Elke plaats uit adressen_ho en adressen_mbo staat erin:
# tests/test_dashboard_kaart.py legt dat vast tegen de bevroren bestanden. Tot #951 ontbrak Etten-Leur, en daarmee
# Curio op haar eigen kaart.
_CITY_COORDS: dict[str, tuple[float, float]] = {
    "AMSTERDAM": (52.374, 4.899),
    "ROTTERDAM": (51.922, 4.480),
    "'S-GRAVENHAGE": (52.081, 4.313),
    "S GRAVENHAGE": (52.081, 4.313),
    "DEN HAAG": (52.081, 4.313),
    "HAAG": (52.081, 4.313),
    "UTRECHT": (52.091, 5.114),
    "EINDHOVEN": (51.438, 5.480),
    "GRONINGEN": (53.222, 6.568),
    "TILBURG": (51.560, 5.090),
    "ALMERE": (52.370, 5.215),
    "BREDA": (51.588, 4.776),
    "NIJMEGEN": (51.842, 5.853),
    "ENSCHEDE": (52.222, 6.897),
    "HAARLEM": (52.381, 4.637),
    "ARNHEM": (51.985, 5.899),
    "AMERSFOORT": (52.157, 5.389),
    "'S-HERTOGENBOSCH": (51.696, 5.304),
    "DEN BOSCH": (51.696, 5.304),
    "MAASTRICHT": (50.852, 5.691),
    "LEIDEN": (52.160, 4.494),
    "DORDRECHT": (51.810, 4.668),
    "ZWOLLE": (52.508, 6.090),
    "LEEUWARDEN": (53.201, 5.799),
    "ALKMAAR": (52.631, 4.750),
    "DELFT": (52.012, 4.357),
    "APELDOORN": (52.217, 5.967),
    "DEVENTER": (52.254, 6.163),
    "VENLO": (51.370, 6.173),
    "EDE": (52.048, 5.665),
    "ZAANDAM": (52.438, 4.819),
    "WAGENINGEN": (51.968, 5.665),
    "MEPPEL": (52.698, 6.196),
    "ROOSENDAAL": (51.530, 4.461),
    "DRACHTEN": (53.107, 6.099),
    "ROERMOND": (51.194, 5.987),
    "SITTARD": (51.001, 5.870),
    "HEERLEN": (50.889, 5.979),
    "MIDDELBURG": (51.499, 3.614),
    "VLISSINGEN": (51.453, 3.573),
    "LELYSTAD": (52.517, 5.469),
    "EMMEN": (52.785, 6.899),
    "ASSEN": (52.992, 6.563),
    "ZUTPHEN": (52.138, 6.197),
    "HELMOND": (51.482, 5.665),
    "DOETINCHEM": (51.963, 6.296),
    "HARDERWIJK": (52.340, 5.619),
    "KAMPEN": (52.554, 5.914),
    "ALMELO": (52.358, 6.664),
    "HENGELO": (52.265, 6.792),
    "ZOETERMEER": (52.059, 4.500),
    "ALPHEN AAN DEN RIJN": (52.132, 4.659),
    "PURMEREND": (52.503, 4.954),
    "SNEAK": (53.033, 5.659),
    "SNEEK": (53.033, 5.659),
    "VENRAY": (51.527, 5.978),
    "SITTARD-GELEEN": (51.001, 5.870),
    "GOES": (51.505, 3.889),
    "TERNEUZEN": (51.335, 3.830),
    "BERGEN OP ZOOM": (51.495, 4.287),
    "WOERDEN": (52.088, 4.887),
    "NIEUWEGEIN": (52.033, 5.083),
    "HOUTEN": (52.031, 5.168),
    "ZEIST": (52.088, 5.229),
    "BUSSUM": (52.274, 5.163),
    "HILVERSUM": (52.224, 5.179),
    "ZAANSTAD": (52.438, 4.819),
    "GOUDA": (52.017, 4.707),
    "SCHIEDAM": (51.916, 4.387),
    "SPIJKENISSE": (51.845, 4.331),
    "HOOFDDORP": (52.302, 4.692),
    "AMSTERDAM-ZUIDOOST": (52.317, 4.966),
    "DIEMEN": (52.336, 4.949),
    "WEESP": (52.308, 5.040),
    "ETTEN-LEUR": (51.571, 4.636),
    "HENGELO OV": (52.265, 6.792),
    "LOCHEM": (52.160, 6.415),
    "TIEL": (51.887, 5.430),
    "VLAARDINGEN": (51.912, 4.342),
    "VELP GLD": (51.995, 5.974),
}


# ─── Kaart ──────────────────────────────────────────────────────────────────


def build_kaart_figure(ctx: benchmark.RegioContext, instelling_naam: str) -> str | None:
    """Return Plotly Scattergeo figure JSON for instelling locations in the benchmark regio.

    De punten staan op benaderde stadscoördinaten (_CITY_COORDS), op een ondergrond met provinciegrenzen. Instellingen
    in dezelfde plaats delen één punt met hun aantal (data/kaart_regio.py, #1079). Wie in een plaats buiten die lijst
    zit, valt van de kaart; layout.meta noemt die instellingen (zonder_locatie) en geeft de punten als rijen (data),
    zodat de app ze kan melden en de kaart als tabel kan tonen als ze niet tekent (#906).
    """
    try:
        import plotly.graph_objects as go
        import plotly.io as pio

        adres = lading.get_adres_lookup()
        registry = lading.get_all_instellingen()
        code_to_naam = {inst["instellingscode"]: inst["naam"] for inst in registry if inst.get("instellingscode")}

        def _plaats(code: str) -> str:
            return (adres.get(code, {}).get("plaatsnaam") or "").upper()

        def _coords(code: str) -> tuple[float, float] | None:
            return _CITY_COORDS.get(_plaats(code))

        def _rij(code: str, naam: str, rol: str) -> dict[str, str]:
            return {"Instelling": naam, "Plaats": plaatsnaam(_plaats(code)), "Rol": rol}

        rijen: list[dict[str, str]] = []
        zonder_locatie: list[str] = []
        peers: list[tuple[tuple[float, float], str, str]] = []
        for code in sorted(ctx.peer_codes, key=lambda c: code_to_naam.get(c, c)):
            naam = code_to_naam.get(code, code)
            c = _coords(code)
            if c:
                peers.append((c, plaatsnaam(_plaats(code)), naam))
                rijen.append(_rij(code, naam, "vergelijking"))
            else:
                zonder_locatie.append(naam)

        own = _coords(ctx.self_code)
        if not own:
            zonder_locatie.insert(0, instelling_naam)
        else:
            rijen.insert(0, _rij(ctx.self_code, instelling_naam, "eigen instelling"))

        lat_range, lon_range = kaart_regio.bereik([c for c, _, _ in peers] + ([own] if own else []))

        fig = go.Figure()
        grond = kaart_regio.ondergrond(lat_range, lon_range)
        if grond is not None:
            fig.add_trace(grond)
        if peers:
            fig.add_trace(kaart_regio.vergelijkingsgroep(kaart_regio.groepeer(peers)))
        if own:
            buren = tuple(naam for c, _, naam in peers if c == own)
            fig.add_trace(
                kaart_regio.eigen_instelling(
                    own,
                    instelling_naam,
                    plaatsnaam(_plaats(ctx.self_code)),
                    buren,
                    kaart_regio.labelpositie(own[1], lon_range),
                )
            )

        fig.update_layout(
            meta={"data": rijen, "zonder_locatie": zonder_locatie},
            showlegend=True,
            # Onder de kaart, niet erop: bovenin links viel het label van de eigen instelling onder de legenda (#1079).
            legend={
                "orientation": "h",
                "x": 0,
                "y": 0,
                "yanchor": "top",
                "bgcolor": "rgba(255,255,255,0.9)",
                "bordercolor": "#E2E8F0",
                "borderwidth": 1,
                "font": {"size": 11},
            },
            margin={"t": 10, "b": 56, "l": 10, "r": 10},
            paper_bgcolor="rgba(0,0,0,0)",
            height=340,
            geo={
                "scope": "europe",
                "resolution": 50,
                "showcountries": True,
                "countrycolor": "#CBD5E1",
                "showcoastlines": False,
                "showland": True,
                "landcolor": "#F8FAFC",
                "showocean": True,
                "oceancolor": "#EFF6FF",
                "showlakes": False,
                "lataxis": {"range": lat_range},
                "lonaxis": {"range": lon_range},
                "bgcolor": "rgba(0,0,0,0)",
            },
        )
        return pio.to_json(fig)
    except Exception as e:
        lading.niet_beschikbaar(e, "kaart-figure: kon Plotly-kaart niet bouwen", onderdeel=_ONDERDEEL_KAART)
        return None
