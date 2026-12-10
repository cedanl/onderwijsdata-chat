### Herleidbaarheid: elke toolstap houdt haar eigen code, key en status (#1489)
- `tool_start` en `tool_end` dragen nu `id`, het id van de toolaanroep. Vroeg het model twee keer dezelfde tool in één
  ronde (twee vaste maten tegelijk) en eindigde de tweede eerst, dan kreeg de eerste stap de code, de key en de status
  van de tweede: "Bekijk code", de CSV en het bewijsbestand toonden bij `ingeschreven_personen_ho` de snippet van een
  andere maat. De frontend koppelt een einde nu op dat id aan zijn eigen begin; dat blijft zo in een bewaard en
  heropend gesprek.
- Een event zonder `id` (een bewaard begin van vóór deze wijziging) sluit zoals voorheen de eerste open stap met die
  naam.
