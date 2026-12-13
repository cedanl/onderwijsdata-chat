// Een mbo-lading van /api/dashboard/arbeidsmarktmatch (#1541), naast de hbo-lading van Hogeschool Utrecht in
// dashboards.json. `roa_per_sector` is de echte uitkomst van data/dashboards/roa.py (roa_per_sector) voor ROC van Twente
// (arbeidsmarktregio Twente) op ROA AIS tot 2030, editie 2026, versie v20260901; de gediplomeerden en vacatures zijn
// verzonnen, met de mbo-hoofdgroepen van de koppeltabel (data/sbi_onderwijssector.csv).
export const ARBEIDSMARKT_MBO = {
  "instelling": "ROC van Twente",
  "gevonden": true,
  "type": "mbo",
  "niveau": "mbo",
  "provincie": "Overijssel",
  "provincie_herkomst": "adres",
  "arbeidsmarktregio": "Twente",
  "laatste_jaar": 2025,
  "gediplomeerden_per_sector": {
    "Zorg en welzijn": 1200,
    "Techniek en procesindustrie": 900,
    "Bouw en infra": 400,
    "Handel en ondernemerschap": 350,
    "Economie en administratie": 300,
    "Entree": 120
  },
  "vacatures_per_sector": {
    "Zorg en welzijn": 2600,
    "Techniek en procesindustrie": 1900,
    "Bouw en infra": 700,
    "Handel en ondernemerschap": 1500,
    "Economie en administratie": 900
  },
  "sector_sbi_mapping": {
    "Bouw en infra": [
      "F"
    ],
    "Economie en administratie": [
      "K",
      "L",
      "M",
      "O"
    ],
    "Entree": [],
    "Handel en ondernemerschap": [
      "G"
    ],
    "Techniek en procesindustrie": [
      "B",
      "C",
      "D",
      "E"
    ],
    "Zorg en welzijn": [
      "P",
      "Q"
    ]
  },
  "roa_per_niveau": {
    "Mbo2": {
      "werkloosheid": 7,
      "vast_dienstverband": 38,
      "buiten_vakrichting": 31
    },
    "Mbo3": {
      "werkloosheid": 5,
      "vast_dienstverband": 44,
      "buiten_vakrichting": 28
    },
    "Mbo4": {
      "werkloosheid": 4,
      "vast_dienstverband": 47,
      "buiten_vakrichting": 26
    }
  },
  "roa_per_sector": {
    "bron": "ROA",
    "editie": "2026",
    "regio": "Twente",
    "regiotype": "arbeidsmarktregio",
    "arbeidsmarktregio": "Twente",
    "terugval": null,
    "rijen": [
      {
        "niveau": "Mbo2",
        "laag": "sector",
        "naam": "Mbo2 - economie en maatschappij",
        "sector": null,
        "typering_regio": "matig",
        "typering_nederland": "redelijk"
      },
      {
        "niveau": "Mbo2",
        "laag": "sector",
        "naam": "Mbo2 - techniek en ict",
        "sector": null,
        "typering_regio": "slecht",
        "typering_nederland": "slecht"
      },
      {
        "niveau": "Mbo2",
        "laag": "sector",
        "naam": "Mbo2 - zorg en dienstverlening",
        "sector": null,
        "typering_regio": "slecht",
        "typering_nederland": "slecht"
      },
      {
        "niveau": "Mbo3",
        "laag": "sector",
        "naam": "Mbo3 - economie en maatschappij",
        "sector": null,
        "typering_regio": "matig",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo3",
        "laag": "sector",
        "naam": "Mbo3 - landbouw en natuur",
        "sector": null,
        "typering_regio": "goed",
        "typering_nederland": "goed"
      },
      {
        "niveau": "Mbo3",
        "laag": "subsector",
        "naam": "Mbo3 - voedsel, natuur en leefomgeving",
        "sector": "Mbo3 - landbouw en natuur",
        "typering_regio": "goed",
        "typering_nederland": "goed"
      },
      {
        "niveau": "Mbo3",
        "laag": "sector",
        "naam": "Mbo3 - techniek en ict",
        "sector": null,
        "typering_regio": "slecht",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo3",
        "laag": "subsector",
        "naam": "Mbo3 - techniek, bouw en procesindustrie",
        "sector": "Mbo3 - techniek en ict",
        "typering_regio": "slecht",
        "typering_nederland": "slecht"
      },
      {
        "niveau": "Mbo3",
        "laag": "sector",
        "naam": "Mbo3 - zorg en dienstverlening",
        "sector": null,
        "typering_regio": "slecht",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo3",
        "laag": "subsector",
        "naam": "Mbo3 - dienstverlening",
        "sector": "Mbo3 - zorg en dienstverlening",
        "typering_regio": "matig",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo3",
        "laag": "subsector",
        "naam": "Mbo3 - gezondheidszorg en welzijn",
        "sector": "Mbo3 - zorg en dienstverlening",
        "typering_regio": "slecht",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo4",
        "laag": "sector",
        "naam": "Mbo4 - economie en maatschappij",
        "sector": null,
        "typering_regio": "matig",
        "typering_nederland": "redelijk"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - economie en administratie",
        "sector": "Mbo4 - economie en maatschappij",
        "typering_regio": "matig",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - handel, ondernemerschap, transport en logistiek",
        "sector": "Mbo4 - economie en maatschappij",
        "typering_regio": "matig",
        "typering_nederland": "redelijk"
      },
      {
        "niveau": "Mbo4",
        "laag": "sector",
        "naam": "Mbo4 - landbouw en natuur",
        "sector": null,
        "typering_regio": "goed",
        "typering_nederland": "zeer goed"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - voedsel, natuur en leefomgeving",
        "sector": "Mbo4 - landbouw en natuur",
        "typering_regio": "goed",
        "typering_nederland": "zeer goed"
      },
      {
        "niveau": "Mbo4",
        "laag": "sector",
        "naam": "Mbo4 - techniek en ict",
        "sector": null,
        "typering_regio": "redelijk",
        "typering_nederland": "goed"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - ict, media en vormgeving",
        "sector": "Mbo4 - techniek en ict",
        "typering_regio": "slecht",
        "typering_nederland": "slecht"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - techniek, bouw en procesindustrie",
        "sector": "Mbo4 - techniek en ict",
        "typering_regio": "goed",
        "typering_nederland": "goed"
      },
      {
        "niveau": "Mbo4",
        "laag": "sector",
        "naam": "Mbo4 - zorg en dienstverlening",
        "sector": null,
        "typering_regio": "matig",
        "typering_nederland": "slecht"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - dienstverlening",
        "sector": "Mbo4 - zorg en dienstverlening",
        "typering_regio": "matig",
        "typering_nederland": "matig"
      },
      {
        "niveau": "Mbo4",
        "laag": "subsector",
        "naam": "Mbo4 - gezondheidszorg en welzijn",
        "sector": "Mbo4 - zorg en dienstverlening",
        "typering_regio": "matig",
        "typering_nederland": "slecht"
      }
    ]
  },
  "gedeelde_bedrijfstakken": {
    "Handel en ondernemerschap": [
      {
        "sectie": "G",
        "bedrijfstak": "G Handel",
        "aantal_sectoren": 2,
        "gedeeld_met": [
          "Mobiliteit en voertuigen"
        ]
      }
    ],
    "Bouw en infra": [
      {
        "sectie": "F",
        "bedrijfstak": "F Bouwnijverheid",
        "aantal_sectoren": 2,
        "gedeeld_met": [
          "Afbouw, hout en onderhoud"
        ]
      }
    ]
  }
}
