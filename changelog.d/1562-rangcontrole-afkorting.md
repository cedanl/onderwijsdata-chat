### Chat: de rangcontrole leest een afkorting, "N hebben meer dan Y" tegen de berekening en een #-kolom (#1562)
- Een afkorting in de rangzin ("HU staat op de vierde plaats van 17", "Drie hogescholen hebben meer eerstejaars dan
  HU") wijst de rij aan waarvan het label die initialen heeft (Hogeschool Utrecht). Past de afkorting bij twee rijen,
  dan blijft de controle stil.
- Een rangkolom `#` of `Nr.` naast één maatkolom telt niet meer als tweede maat; de foute rangzin wordt gemeld.
- "Drie hogescholen hebben meer eerstejaars dan HU" zonder tabel toetst de controle tegen de rang uit de berekening
  van de beurt (`rang_hu: 5`: vier erboven). "N hebben minder … dan Y" toetst ze alleen tegen een tabel.
