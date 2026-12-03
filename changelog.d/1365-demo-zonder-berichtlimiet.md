### Geen berichtlimiet voor `demo` op test
- Het gedeelde account `demo` heeft op de testomgeving geen berichtlimiet op de chat meer (30 vragen per tien minuten),
  omdat live audits daar meer vragen stellen en zo werden tegengehouden. Elk ander account houdt de limiet; het
  gebruik van `demo` telt nog wel mee en de login-limiet blijft. Een nieuwe instelling `CHAT_RATE_LIMIT_VRIJGESTELD`
  noemt de vrijgestelde accounts; playground en productie zetten haar niet (#1365).
