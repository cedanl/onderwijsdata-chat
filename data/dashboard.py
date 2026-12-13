"""Tijdelijk (#1681): de oude module, nu het package data/dashboards. Verdwijnt in dezelfde MR.

Elke oude naam verwijst door naar de module waar hij nu staat, ook bij toewijzen en verwijderen: een test die
`dashboard._omvang_per_code` vervangt, vervangt `benchmark.omvang_per_code`. Zo draaien de bestaande tests ongewijzigd
op de verplaatste code.
"""

import importlib
import sys
import types

# Geladen, en zichtbaar voor tests/test_importcyclus.py; als `data`, zodat geen modulenaam een oude naam verbergt.
import data.dashboards.aggregatie
import data.dashboards.arbeidsmarktmatch
import data.dashboards.benchmark
import data.dashboards.duo_bronnen
import data.dashboards.kaart
import data.dashboards.lading
import data.dashboards.nationaal
import data.dashboards.regio
import data.dashboards.rendement
import data.dashboards.roa
import data.dashboards.sectoren
import data.dashboards.vacatures
import data.dashboards.vergelijkingsgroep  # noqa: F401

_NAMEN: dict[str, tuple[str, str]] = {
    "BRON_NIET_BESCHIKBAAR": ("lading", "BRON_NIET_BESCHIKBAAR"),
    "BronNietBeschikbaar": ("lading", "BronNietBeschikbaar"),
    "EIGEN_GROEP": ("vergelijkingsgroep", "EIGEN_GROEP"),
    "Kolommen": ("aggregatie", "Kolommen"),
    "PERIODEN": ("lading", "PERIODEN"),
    "REFERENTIELIJSTEN": ("kaart", "REFERENTIELIJSTEN"),
    "RegioContext": ("benchmark", "RegioContext"),
    "TE_WEINIG_PEERS": ("benchmark", "TE_WEINIG_PEERS"),
    "_Afgevallen": ("benchmark", "_Afgevallen"),
    "_BESTAND": ("duo_bronnen", "_BESTAND"),
    "_BOL_DEELTIJD": ("sectoren", "_BOL_DEELTIJD"),
    "_BOL_VOLTIJD": ("sectoren", "_BOL_VOLTIJD"),
    "_CITY_COORDS": ("kaart", "_CITY_COORDS"),
    "_GEEN_DIPLOMAS": ("rendement", "_GEEN_DIPLOMAS"),
    "_GEEN_EERSTEJAARS": ("rendement", "_GEEN_EERSTEJAARS"),
    "_GEEN_RENDEMENT_HO": ("rendement", "_GEEN_RENDEMENT_HO"),
    "_GEEN_SUGGESTIES": ("lading", "GEEN_SUGGESTIES"),
    "_Gaten": ("lading", "_Gaten"),
    "_HOOFDGROEP": ("sectoren", "HOOFDGROEP"),
    "_HO_REEKSEN": ("duo_bronnen", "_HO_REEKSEN"),
    "_INSTELLING": ("sectoren", "INSTELLING"),
    "_INSTROMENDE_MBO": ("duo_bronnen", "_INSTROMENDE_MBO"),
    "_INSTROMENDE_MBO_HISTORISCH": ("duo_bronnen", "_INSTROMENDE_MBO_HISTORISCH"),
    "_INSTROMENDE_MBO_HOOFDGROEP": ("duo_bronnen", "_INSTROMENDE_MBO_HOOFDGROEP"),
    "_INSTROMENDE_MBO_HOOFDGROEP_JAAR": ("duo_bronnen", "INSTROMENDE_MBO_HOOFDGROEP_JAAR"),
    "_INSTROMENDE_MBO_HOOFDGROEP_SOORT": ("duo_bronnen", "_INSTROMENDE_MBO_HOOFDGROEP_SOORT"),
    "_INSTROMENDE_MBO_SOORT": ("duo_bronnen", "_INSTROMENDE_MBO_SOORT"),
    "_INSTROOM_MBO": ("sectoren", "_INSTROOM_MBO"),
    "_LANDELIJK": ("nationaal", "_LANDELIJK"),
    "_MAX_SUGGESTIONS": ("lading", "MAX_SUGGESTIONS"),
    "_MBO_INGESCHREVEN_KOLOM": ("sectoren", "_MBO_INGESCHREVEN_KOLOM"),
    "_MBO_LEERWEGEN": ("sectoren", "MBO_LEERWEGEN"),
    "_MBO_LEERWEG_COLS": ("sectoren", "MBO_LEERWEG_COLS"),
    "_MIN_PEERS": ("benchmark", "MIN_PEERS"),
    "_MIN_PEER_OMVANG": ("benchmark", "MIN_PEER_OMVANG"),
    "_ONDERDEEL_EERSTEJAARS": ("sectoren", "ONDERDEEL_EERSTEJAARS"),
    "_ONDERDEEL_GEDIPLOMEERDEN": ("sectoren", "ONDERDEEL_GEDIPLOMEERDEN"),
    "_ONDERDEEL_HOOFDGROEPEN": ("sectoren", "_ONDERDEEL_HOOFDGROEPEN"),
    "_ONDERDEEL_JAARDOCUMENT": ("rendement", "_ONDERDEEL_JAARDOCUMENT"),
    "_ONDERDEEL_KAART": ("kaart", "_ONDERDEEL_KAART"),
    "_ONDERDEEL_ROA_PER_SECTOR": ("roa", "_ONDERDEEL_ROA_PER_SECTOR"),
    "_ONDERDEEL_ROA_PROGNOSE": ("roa", "_ONDERDEEL_ROA_PROGNOSE"),
    "_ONDERDEEL_ROA_SCHOOLVERLATERS": ("roa", "_ONDERDEEL_ROA_SCHOOLVERLATERS"),
    "_ONDERDEEL_VACATURES": ("vacatures", "_ONDERDEEL_VACATURES"),
    "_ONDERWIJSTYPEN": ("sectoren", "ONDERWIJSTYPEN"),
    "_Onderdeel": ("lading", "Onderdeel"),
    "_PeerReeks": ("benchmark", "_PeerReeks"),
    "_RENDEMENT_MBO": ("rendement", "_RENDEMENT_MBO"),
    "_RENDEMENT_TERMIJN": ("rendement", "_RENDEMENT_TERMIJN"),
    "_ROA_ITA": ("roa", "_ROA_ITA"),
    "_ROA_PROVINCIENAMEN": ("roa", "_ROA_PROVINCIENAMEN"),
    "_Reeks": ("aggregatie", "Reeks"),
    "_SECTOR_GEMIDDELD_JAREN": ("arbeidsmarktmatch", "_SECTOR_GEMIDDELD_JAREN"),
    "_SOORT": ("nationaal", "_SOORT"),
    "_SOORTNAAM": ("benchmark", "SOORTNAAM"),
    "_TE_VEEL_DIPLOMAS": ("rendement", "_TE_VEEL_DIPLOMAS"),
    "_TIKFOUT_GRENS": ("lading", "_TIKFOUT_GRENS"),
    "_TREDEN": ("benchmark", "_TREDEN"),
    "_aanbod_vraag_duiding": ("arbeidsmarktmatch", "_aanbod_vraag_duiding"),
    "_alleen_leeg": ("aggregatie", "alleen_leeg"),
    "_als_lijst": ("aggregatie", "_als_lijst"),
    "_anderen_in_totaal": ("benchmark", "_anderen_in_totaal"),
    "_arbeidsmarktmatch_ho": ("arbeidsmarktmatch", "_arbeidsmarktmatch_ho"),
    "_arbeidsmarktmatch_mbo": ("arbeidsmarktmatch", "_arbeidsmarktmatch_mbo"),
    "_benchmark_kop": ("benchmark", "benchmark_kop"),
    "_benchmark_rendement": ("rendement", "_benchmark_rendement"),
    "_beschikbare_instellingen": ("regio", "_beschikbare_instellingen"),
    "_bestandkolom": ("duo_bronnen", "_bestandkolom"),
    "_build_kaart_figure": ("kaart", "build_kaart_figure"),
    "_build_regio_context": ("benchmark", "build_regio_context"),
    "_code_in_register": ("vergelijkingsgroep", "_code_in_register"),
    "_dashboardlading": ("lading", "dashboardlading"),
    "_duo_bestand": ("duo_bronnen", "_duo_bestand"),
    "_duo_load": ("duo_bronnen", "_duo_load"),
    "_eigen_context": ("vergelijkingsgroep", "_eigen_context"),
    "_eigen_leeg": ("sectoren", "eigen_leeg"),
    "_gaten": ("lading", "_gaten"),
    "_gedeelde_bedrijfstakken": ("arbeidsmarktmatch", "_gedeelde_bedrijfstakken"),
    "_gemiddeld_per_sector": ("arbeidsmarktmatch", "_gemiddeld_per_sector"),
    "_genest": ("aggregatie", "genest"),
    "_geslacht": ("sectoren", "geslacht"),
    "_groep": ("vergelijkingsgroep", "_groep"),
    "_groot_genoeg": ("benchmark", "_groot_genoeg"),
    "_ho_bestandskeuze": ("duo_bronnen", "ho_bestandskeuze"),
    "_ho_kern": ("sectoren", "ho_kern"),
    "_ho_omvang": ("benchmark", "_ho_omvang"),
    "_ho_regio_benchmark": ("benchmark", "ho_regio_benchmark"),
    "_hoofdbron_niet_beschikbaar": ("lading", "hoofdbron_niet_beschikbaar"),
    "_hoofdgroep_afwijkingen": ("duo_bronnen", "_hoofdgroep_afwijkingen"),
    "_ints": ("aggregatie", "ints"),
    "_ita_typeringen": ("roa", "_ita_typeringen"),
    "_jaardocument": ("rendement", "_jaardocument"),
    "_laad_rendement": ("rendement", "_laad_rendement"),
    "_landelijk_definitie": ("nationaal", "_landelijk_definitie"),
    "_leeg": ("aggregatie", "lege_cellen"),
    "_load_dashboard_regio_ho": ("regio", "_load_dashboard_regio_ho"),
    "_load_dashboard_regio_mbo": ("regio", "_load_dashboard_regio_mbo"),
    "_load_ho_dataset": ("duo_bronnen", "_load_ho_dataset"),
    "_load_ho_full": ("duo_bronnen", "load_ho_full"),
    "_load_ho_gediplomeerden": ("duo_bronnen", "load_ho_gediplomeerden"),
    "_load_ho_geslacht": ("duo_bronnen", "load_ho_geslacht"),
    "_load_ho_ingeschrevenen": ("duo_bronnen", "load_ho_ingeschrevenen"),
    "_load_instromende_mbo_historisch": ("duo_bronnen", "load_instromende_mbo_historisch"),
    "_load_instromende_mbo_hoofdgroep": ("duo_bronnen", "load_instromende_mbo_hoofdgroep"),
    "_load_mbo_gediplomeerden": ("duo_bronnen", "load_mbo_gediplomeerden"),
    "_load_mbo_studenten": ("duo_bronnen", "load_mbo_studenten"),
    "_mbo_code_naam": ("sectoren", "mbo_code_naam"),
    "_mbo_cohorten": ("rendement", "_mbo_cohorten"),
    "_mbo_dipl_lang": ("sectoren", "mbo_dipl_lang"),
    "_mbo_dipl_reeks": ("sectoren", "mbo_dipl_reeks"),
    "_mbo_eerstejaars": ("sectoren", "mbo_eerstejaars"),
    "_mbo_ingeschrevenen_per_hoofdgroep": ("sectoren", "mbo_ingeschrevenen_per_hoofdgroep"),
    "_mbo_instroom": ("sectoren", "mbo_instroom"),
    "_mbo_kern": ("sectoren", "mbo_kern"),
    "_mbo_leerwegen": ("sectoren", "_mbo_leerwegen"),
    "_mbo_load_eerstejaars": ("sectoren", "mbo_load_eerstejaars"),
    "_mbo_load_gediplomeerden": ("sectoren", "mbo_load_gediplomeerden"),
    "_mbo_namen": ("sectoren", "mbo_namen"),
    "_mbo_omvang": ("benchmark", "_mbo_omvang"),
    "_mbo_peernamen": ("benchmark", "mbo_peernamen"),
    "_mbo_per_instelling": ("sectoren", "mbo_per_instelling"),
    "_mbo_per_leerweg": ("nationaal", "_mbo_per_leerweg"),
    "_mbo_regio_benchmark": ("benchmark", "mbo_regio_benchmark"),
    "_mbo_sectoren": ("sectoren", "_mbo_sectoren"),
    "_met_aantal_peers": ("benchmark", "_met_aantal_peers"),
    "_met_geen_gegevens": ("benchmark", "_met_geen_gegevens"),
    "_met_gemiddelde": ("benchmark", "_met_gemiddelde"),
    "_met_onderdrukt": ("aggregatie", "met_onderdrukt"),
    "_met_peerdrempel": ("benchmark", "_met_peerdrempel"),
    "_met_peers": ("benchmark", "_met_peers"),
    "_met_regiototaal": ("benchmark", "_met_regiototaal"),
    "_mode_str": ("benchmark", "_mode_str"),
    "_nationaal_cijfers": ("nationaal", "_nationaal_cijfers"),
    "_nationaal_ho": ("nationaal", "_nationaal_ho"),
    "_nationaal_mbo": ("nationaal", "_nationaal_mbo"),
    "_niet_beschikbaar": ("lading", "niet_beschikbaar"),
    "_omvang_per_code": ("benchmark", "omvang_per_code"),
    "_peer_reeks": ("benchmark", "_peer_reeks"),
    "_peerreden": ("vergelijkingsgroep", "_peerreden"),
    "_poging": ("lading", "poging"),
    "_provincie": ("benchmark", "provincie_en_herkomst"),
    "_pseudo_cohorten": ("rendement", "_pseudo_cohorten"),
    "_reden": ("lading", "_reden"),
    "_reeks": ("aggregatie", "reeks"),
    "_regiototaal": ("benchmark", "_regiototaal"),
    "_rendement": ("rendement", "_rendement"),
    "_rendement_ho": ("rendement", "_rendement_ho"),
    "_rendement_mbo": ("rendement", "_rendement_mbo"),
    "_roa_per_sector": ("roa", "roa_per_sector"),
    "_roa_prognose": ("roa", "roa_prognose"),
    "_roa_schoolverlaters": ("roa", "roa_schoolverlaters"),
    "_sleutel": ("aggregatie", "_sleutel"),
    "_som": ("aggregatie", "som"),
    "_soorten_afwijkingen": ("duo_bronnen", "_soorten_afwijkingen"),
    "_terugvalreden": ("benchmark", "_terugvalreden"),
    "_totaalcodes": ("benchmark", "_totaalcodes"),
    "_vacatureaanbod": ("vacatures", "vacatureaanbod"),
    "_vacatures_stand": ("vacatures", "vacatures_stand"),
    "_vergelijkingsgroep_ho": ("vergelijkingsgroep", "_vergelijkingsgroep_ho"),
    "_vergelijkingsgroep_mbo": ("vergelijkingsgroep", "_vergelijkingsgroep_mbo"),
    "instromende_mbo_afwijkingen": ("duo_bronnen", "instromende_mbo_afwijkingen"),
    "load_cohortrendement": ("rendement", "load_cohortrendement"),
    "load_dashboard_arbeidsmarktmatch": ("arbeidsmarktmatch", "load_dashboard_arbeidsmarktmatch"),
    "load_dashboard_nationaal": ("nationaal", "load_dashboard_nationaal"),
    "load_dashboard_regio": ("regio", "load_dashboard_regio"),
    "load_dashboard_rendement": ("rendement", "load_dashboard_rendement"),
    "logger": ("lading", "logger"),
    "tikfout_suggesties": ("lading", "tikfout_suggesties"),
    "vergelijkingsgroep": ("vergelijkingsgroep", "vergelijkingsgroep"),
    **{
        oud: ("lading", oud)
        for oud in ("get_adres_lookup", "get_all_instellingen", "resolve_alias", "instellingsprofiel")
    },
}


def _doel(naam: str) -> tuple[types.ModuleType, str]:
    module, nieuw = _NAMEN[naam]
    return importlib.import_module(f"data.dashboards.{module}"), nieuw


class _Verwijzing:
    """Een oude naam als data-descriptor: lezen, toewijzen en verwijderen gaan naar de module waar hij nu staat (zo
    herstelt `monkeypatch` ook de goede plek)."""

    def __init__(self, oud: str) -> None:
        self.oud = oud

    def __get__(self, obj, cls=None):
        return getattr(*_doel(self.oud))

    def __set__(self, obj, waarde) -> None:
        setattr(*_doel(self.oud), waarde)

    def __delete__(self, obj) -> None:
        delattr(*_doel(self.oud))


class _Doorverwijzing(types.ModuleType):
    duo = property(lambda self: importlib.import_module("onderwijsbronnen.duo"))


for _oud in _NAMEN:
    setattr(_Doorverwijzing, _oud, _Verwijzing(_oud))
sys.modules[__name__].__class__ = _Doorverwijzing
