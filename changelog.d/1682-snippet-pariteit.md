### Snippets: KPI met de grootste daling of stijging, en vacatures en WOPI via het pakket (#1682)
- De code bij een KPI met de grootste daling (`max_drop`) of de grootste stijging (`max_rise`) was leeg. Nu rekent
  de snippet dezelfde stap na als de app en geeft hetzelfde verschil.
- De snippets van de openstaande vacatures, de ontstane vacatures (CBS) en het WOPI-personeel (UNL) roepen nu
  dezelfde functies van `onderwijsbronnen` aan als de app, in plaats van de rekenstappen als losse code te herhalen.
  De uitkomst is dezelfde; de code in de snippet is korter.
