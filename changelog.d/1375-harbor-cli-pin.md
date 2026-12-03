### Harbor-onderhoud: juiste SHA-256 voor harbor-cli (#1375)
- Job `harbor:onderhoud` faalde bij `sha256sum -c`: `HARBOR_CLI_SHA256` hoorde niet bij
  `harbor-cli_0.0.27_linux_amd64.tar.gz`. De pin is nu de waarde uit `checksums.txt` van release v0.0.27, met een
  bronregel erboven. Een test controleert dat die bronregel het archief van `HARBOR_CLI_VERSIE` noemt, en Agents.md
  beschrijft hoe je de pin controleert en dat versie en pin samen veranderen.
