"""Een proefbestand van de Kwaliteitsafspraken mbo 2024-2027, voor tests en voorbeelden zonder netwerk.

De koppen van de zes gelezen tabbladen zijn letterlijk die van de levering 2026
(https://duo.nl/open_onderwijsdata/images/kwaliteitsafspraken-mbo-2024-2027-2026.xlsx, opgehaald 13-12-2026), met
dezelfde lege rijen, opvulspaties en kolommen. De datarijen zijn een fragment van datzelfde bestand (CC0 van DUO):
ROC Midden Nederland (25LH) met haar totaalrij en een paar uitsplitsingen, rijen met onderdrukte cellen (`<5`,
`verborgen`, `.`, `NA`, een percentage op 0 in tabel 8), een BRIN onder twee namen (25LJ in tabel 7), de
landelijke totalen, de `nvt`-rijen van de practoraten en de voetnoten. De andere tabbladen staan er met hun naam in;
de JOB-monitor heeft een rij van 25LH, zodat een test kan bewijzen dat die niet gelezen wordt.

    from onderwijsbronnen.duo import kwaliteitsafspraken as ka, kwaliteitsafspraken_proef as proef

    k = ka.lees(proef.bestand(), proef.LEVERING)
"""

from __future__ import annotations

import io
from collections.abc import Callable

from .kwaliteitsafspraken import BASIS, Levering

URL = f"{BASIS}/open_onderwijsdata/images/kwaliteitsafspraken-mbo-2024-2027-2026.xlsx"
PAGINA = f"{BASIS}/open_onderwijsdata/middelbaar-beroepsonderwijs/kwaliteitsafspraken/kwaliteitsafspraken-2024-2027-l2026.jsp"
LEVERING = Levering(2026, PAGINA, URL, "1 oktober 2025", "4 juni 2026")

TABBLADEN = (
    "Voorblad", "Inhoudsopgave", "Toelichting", "Tabel 1 gediplomeerde studenten", "Tabel 2 instromers en switchers",
    "Tabel 3a exam. niveau rek. oud", "Tabel 3b exam. niv. Rek. nieuw", "Tabel 3c examenniveau NL IE",
    "Tabel 3d examenniveau NL CE", "Tabel 4a personeel in L-schalen", "Tabel 4b MBO-instructeurs", "Tabel 5 vsv",
    "Tabel 6 studiesucces in het hbo", "Tabel 7 werk verwant opleiding", "Tabel 8 arbeidsmarktrendement",
    "Tabel 9 startersresultaat", "Tabel 10 JOB-monitor", "Tabel 10a JOB-monitor", "Tabel 11 practoraten",
)  # fmt: skip

_V5 = ("2020/'21", "2021/'22", "2022/'23", "2023/'24", "2024/'25*")
_V6 = ("2019/'20", "2020/'21", "2021/'22", "2022/'23", "2023/'24*")
_V8 = ("2019/'20", "2020/'21", "2021/'22", "2022/'23", "2023/'24")


def _blok(*begin_en_jaren: tuple[int, tuple]) -> dict[int, object]:
    return {begin + i: jaar for begin, jaren in begin_en_jaren for i, jaar in enumerate(jaren)}


# Per tabblad de koprijen (kolom → waarde, vanaf 0) zoals in de levering 2026.
KOPPEN: dict[str, list[dict[int, object]]] = {
    "Tabel 5 vsv": [
        {0: "Tabel 5. "},
        {0: "Voortijdig schoolverlaten per instelling leerweg en niveau, 2020/'21 - 2024/'25*"},
        {0: "Voor totalen per instelling, leerweg, niveau, zie tabblad toelichting"},
        {5: "Populatie VSV", 11: "Aantal VSV'ers", 17: "Aandeel VSV'ers"},
        _blok((5, _V5), (11, _V5), (17, _V5)),
        {},
        {0: "instellingscode", 1: "instelling", 2: "leerweg", 3: "niveau"},
    ],
    "Tabel 6 studiesucces in het hbo": [
        {0: "Tabel 6."},
        {0: "Studiesucces in het hbo van mbo-doorstromers, cohorten met mbo-diplomajaar 2019/'20-2023/'24*"},
        {},
        {10: "Doorstromers naar hbo1", 16: "w.v. succes na eerste jaar hbo",
         22: "Percentage van het cohort met succes na eerste jaar hbo"},
        {},
        _blok((10, _V6), (16, _V6), (22, _V6)),
        {},
        {0: "instellingscode", 1: "instelling", 2: "gemeentecode", 3: "gemeente", 4: "hoofdgroepcode", 5: "hoofdgroep",
         6: "beroepsopleidingcode", 7: "beroepsopleiding", 8: "niveau"},
    ],
    "Tabel 7 werk verwant opleiding": [
        {0: "Tabel 7."},
        {0: "Aansluiting opleiding en werk (12u) van mbo-gediplomeerden (2019/'20 - 2022/'23) naar instelling, domein "
            "en beroepsopleiding, 2021 - 2024"},
        {},
        {5: "richting gelijk of verwant aan opleiding", 7: 2021, 9: "richting gelijk of verwant aan opleiding",
         11: 2022, 13: "richting gelijk of verwant aan opleiding", 15: 2023,
         17: "richting gelijk of verwant aan opleiding", 19: 2024},
        {6: "betrouwbaarheidsinterval", 10: "betrouwbaarheidsinterval", 14: "betrouwbaarheidsinterval",
         18: "betrouwbaarheidsinterval"},
        {6: "ondergrens", 7: "bovengrens", 10: "ondergrens", 11: "bovengrens", 14: "ondergrens", 15: "bovengrens",
         18: "ondergrens", 19: "bovengrens"},
        {},
        {0: "Instellingscode", 1: "Instellingsnaam", 2: "Domein", 3: "Beroepsopleiding"},
    ],
    "Tabel 8 arbeidsmarktrendement": [
        {0: "Tabel 8."},
        {0: "Het aandeel uitstromers (gediplomeerd en ongediplomeerd) vanuit entree en niveau 2 dat een jaar na "
            "afstuderen meer dan 12 uur per week werkt als werknemer, per instellingsniveau, beroepsopleiding, niveau "
            "en leerweg; 2019/'20 -2023/'24 (uitstroomjaar)"},
        {},
        {9: "uitstromers ", 15: "werknemer 12 uur of meer per week ", 21: "aandeel (in procenten) "},
        _blok((9, _V8), (15, _V8), (21, _V8)),
        {},
        {0: "Instellingscode", 1: "Instelling", 2: "Hoofdgroep", 3: "Subgroep", 4: "Beroepsopleidingsnaam",
         5: "Beroepsopleidingscode", 6: "Leerweg", 7: "Niveau"},
    ],
    "Tabel 9 startersresultaat": [
        {0: "Tabel 9."},
        {0: "Succes eerstejaars studenten gestart in 2020/'21 - 2024/'25 (Startersresultaat)"},
        {},
        {9: "Instromers", 15: "w.v. instromers met studiesucces een jaar later",
         21: "Aandeel instromers met studiesucces"},
        _blok((9, _V5), (15, _V5), (21, _V5)),
        {},
        {0: "Instellingscode", 1: "Instellingsnaam", 2: "Gemeente", 3: "Hoofdgroepcode", 4: "Hoofdgroepnaam",
         5: "Beroepsopleidingcode", 6: "Beroepsopleidingnaam", 7: "Niveau"},
    ],
    "Tabel 11 practoraten": [
        {0: "Tabel 11."},
        {0: "Aantal practoraten, lopend en in oprichting per instelling, per februari 2026"},
        {},
        {0: "Instellingscode", 1: "Naam instelling", 2: "lopend", 3: "in oprichting", 4: "opmerking"},
    ],
}  # fmt: skip

_RMN = ("25LH", "ROC Midden Nederland")
_UTR = (*_RMN, "UTRECHT                 ")
# Per tabblad de datarijen, letterlijk uit de levering 2026, gevolgd door de voetnoten.
RIJEN: dict[str, list[tuple]] = {
    "Tabel 5 vsv": [
        (*_RMN, "BBL", "1", None, "88", "73", "59", "77", "90", None, "21", "23", "21", "27", "29", None,
         "0.24", "0.32", "0.36", "0.35", "0.32"),
        (*_RMN, "BOL", "totaal", None, "11570", "11018", "10029", "9549", "9876", None, "521", "653", "542", "490",
         "562", None, "0.05", "0.06", "0.05", "0.05", "0.06"),
        (*_RMN, "totaal", "4", None, "9197", "8757", "8111", "7751", "7817", None, "338", "418", "382", "335",
         "verborgen", None, "0.04", "0.05", "0.05", "0.04", "verborgen"),
        (*_RMN, "totaal", "totaal", None, "14414", "13823", "13057", "12687", "13032", None, "757", "890", "797",
         "772", "781", None, "0.05", "0.06", "0.06", "0.06", "0.06"),
        ("31JC", "Zone.college", "examendeelnemer", "totaal", None, "34", "29", "verborgen", "37", "verborgen", None,
         "<5", "<5", "<5", "0", "<5", None, "verborgen", "verborgen", "verborgen", "0", "verborgen"),
        ("totaal", "totaal", "totaal", "totaal", None, "406616", "397114", "378472", "368860", "372632", None,
         "20303", "25544", "24286", "22469", "21747", None, "0.05", "0.06", "0.06", "0.06", "0.06"),
        (),
        ("Bron: DUO-IP.",),
        ("* voorlopig cijfer.",),
        ("Fusies zijn met terugwerkende kracht verwerkt. Dit is niet het geval in het vsv-dashboard "
         "(https://informatieproducten.duo.rijkscloud.nl/public/dashboardvsvopen/), en daarom kunnen de cijfers "
         "afwijken van de cijfers in het dashboard.",),
    ],
    "Tabel 6 studiesucces in het hbo": [
        (*_RMN, 344, "UTRECHT", "hg001", "Afbouw, hout en onderhoud", "bc508", "Meubels en (scheeps)interieurs maken",
         4, None, "0", "0", "NA", "NA", "NA", None, "0", "0", "NA", "NA", "NA", None, ".", ".", "NA", "NA", "NA"),
        (*_RMN, 344, "UTRECHT", "hg003", "Ambacht, laboratorium en gezondheidstechniek", "bc281", "Analisten", 4, None,
         "60", "30", "30", "30", "20", None, "50", "30", "20", "30", "20", None, "85", "93", "71", "87", "77"),
        (*_RMN, 344, "UTRECHT", "Totaal", "Totaal", "Totaal", "Totaal", 4, None, "920", "940", "850", "760", "640",
         None, "790", "780", "650", "610", "520", None, "86", "83", "76", "80", "80"),
        ("Totaal", "Totaal", None, "Totaal", "Totaal", "Totaal", "Totaal", "Totaal", 4, None, "25490", "24660",
         "22090", "20420", "18550", None, "21810", "20170", "17680", "16530", "15370", None, "86", "82", "80", "81",
         "83"),
        (),
        ("Bron: DUO.",),
        ("* voorlopig cijfer.",),
        ("1) Het verslagjaar verwijst steeds naar het diplomajaar van het gevolgde cohort. ",),
    ],
    "Tabel 7 werk verwant opleiding": [
        (*_RMN, "Afbouw, hout en onderhoud", "Dekvloeren leggen", "", None, None, None, "", None, None, None, "",
         None, None, None, ""),
        (*_RMN, "Afbouw, hout en onderhoud", "Totaal", "", 53.7, 41.8, 65, "", 55.5, 44.4, 66.2, "", 55.4, 43.6, 66.7,
         "", 48.7, 38.8, 58.3),
        (*_RMN, "Zorg en welzijn", "Totaal", "", 78.9, 76, 81.5, "", 77.4, 74.7, 80, "", 80.8, 78.2, 83.3, "", 76.9,
         74.4, 79.3),
        (*_RMN, "Totaal", "Totaal", "", 64.6, 62.5, 66.6, "", 65.1, 62.9, 67.2, "", 67.2, 64.7, 69.5, "", 62.9, 60.7,
         65),
        ("25LJ", "ROC Ter AA", "Totaal", "Totaal", "", 69.4, 65.2, 73.6, "", 73.2, 69.6, 76.8, "", 68.3, 64.1, 72.5,
         ""),
        ("25LJ", "Ter AA", "Totaal", "Totaal", "", None, None, None, "", None, None, None, "", None, None, None, "",
         66.2, 62.5, 69.9),
        (),
        ("Bron: CBS/OCW, SVO 2024.",),
    ],
    "Tabel 8 arbeidsmarktrendement": [
        (*_RMN, "Totaal", "Totaal", "Totaal", "Totaal", "Bbl", "Entreeopleiding", "", 40, 30, 40, 30, 40, "", 30, 20,
         30, 10, 20, "", 67, 71, 63, 42, 44),
        (*_RMN, "002 entree", "061 entree", "entree", "365", "Bbl", "Entreeopleiding", "", 40, 30, 40, 30, 40, "", 30,
         20, 30, 10, 20, "", 67, 71, 63, 42, 44),
        (*_RMN, "001 afbouw, hout en onderhoud", "022 hout en meubel", "Totaal", "Totaal", "Bbl", "Niveau 2", "", 30,
         20, 20, 30, 10, "", 30, 20, 20, 20, 10, "", 82, 81, 79, 71, 0),
        (*_RMN, "Totaal", "Totaal", "Totaal", "Totaal", "Totaal", "Totaal", "", 4380, 4790, 5550, 5630, 5210, "",
         3440, 3630, 4120, 4230, 3920, "", 79, 76, 74, 75, 75),
        (),
        ("Bron: CBS, bewerking OCW.",),
        ("Percentages zijn op 0 gezet als deze gebaseerd zijn op een aantal kleiner dan 10.",),
    ],
    "Tabel 9 startersresultaat": [
        (*_UTR, "hg009", "Media en vormgeving", "bc031", "AV-productie", "niveau 3", "", 15, 14, 10, 9, 9, "", 13, 6,
         8, 7, "<5", "", 0.867, 0.429, 0.8, 0.778, "verborgen"),
        (*_UTR, "hg009", "Media en vormgeving", "bc031", "AV-productie", "niveau 4", "", 63, 39, 50, 39, 43, "", 46,
         28, 35, 29, 31, "", 0.73, 0.718, 0.7, 0.744, 0.721),
        (*_UTR, "Totaal", None, "Totaal", "Totaal", "Totaal", "", 4914, 5022, 5242, 5415, 5613, "", 4037, 4049,
         4215, 4469, 4575, "", 0.822, 0.806, 0.804, 0.825, 0.815),
        (*_UTR, "Totaal", "Totaal", "Totaal", "Totaal", "niveau 2", "", 1621, 1632, 1543, 1536, 1843, "", 1315,
         1332, 1226, 1266, 1475, "", 0.811, 0.816, 0.795, 0.824, 0.8),
        ("MBO Totaal", "MBO Totaal", "MBO Totaal", "Totaal", None, "Totaal", "Totaal", "Totaal", "", 119832, 121332,
         132747, 136380, 142479, "", 101618, 99112, 109058, 113675, 120038, "", 0.848, 0.817, 0.822, 0.834, 0.842),
        (),
        ("Bron: DUO.",),
        ('"<5" cellen gebaseerd op minder dan 5 waarnemingen zijn onderdrukt.',),
    ],
    "Tabel 10 JOB-monitor": [
        ("Tabel 10.",),
        ("JOB-monitor: enquête onder studenten, 2022, 2024 en 2026",),
        ("Brinnummer instelling", "Naam instelling"),
        (*_RMN, 78.1, 74.2, 76.8),
    ],
    "Tabel 11 practoraten": [
        ("00GT", "Albeda", 3, 2, "1 lopende met Zadkine, 1 in oprichting met Zadkine en ROC Mondriaan"),
        (*_RMN, 2, None, "1 lopende met Zadkine, ROC Mondriaan en ROC van Amsterdam"),
        ("30RM", "ROC TOP"),
        (),
        ("nvt", "Federatie Christelijk MBO", 1),
        ("nvt", "CIOSNL", 1, 1, "1 lopende met 19 mbo-instellingen, 1 in oprichting met Scalda"),
        (),
        ("Bron: Stichting Practoraten, bewerking OCW.",),
    ],
}  # fmt: skip


def bestand(wijzig: Callable[[dict[str, list[list]]], None] | None = None) -> bytes:
    """Het proefbestand als xlsx. `wijzig` krijgt per tabblad de rijen (koppen en data, als lijsten) en mag ze
    aanpassen voordat het boek geschreven wordt: zo maakt een test een afwijkende kop of cel."""
    import openpyxl

    bladen: dict[str, list[list]] = {}
    for naam in TABBLADEN:
        koppen = [[kop.get(k) for k in range(max(kop, default=-1) + 1)] for kop in KOPPEN.get(naam, [])]
        bladen[naam] = koppen + [list(r) for r in RIJEN.get(naam, [])]
    if wijzig is not None:
        wijzig(bladen)
    boek = openpyxl.Workbook()
    boek.remove(boek.active)
    for naam, rijen in bladen.items():
        blad = boek.create_sheet(naam)
        for i, rij in enumerate(rijen, start=1):
            for k, waarde in enumerate(rij, start=1):
                if waarde is not None:
                    blad.cell(i, k, waarde)
    uit = io.BytesIO()
    boek.save(uit)
    return uit.getvalue()
