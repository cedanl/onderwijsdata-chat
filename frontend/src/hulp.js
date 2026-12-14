// Hulp vanuit de app (#1697): de docs-site met de catalogus en de veelgestelde vragen. Eén adres voor de hele app, zodat
// de catalogus-links (DataSourcesModal) en de Hulp-links niet uit elkaar lopen. `site_url` in mkdocs.yml is hetzelfde
// adres; tests/test_docs_faq_nav.py legt vast dat FAQ_PAD bij een pagina in de navigatie van de docs-site hoort.
export { NIEUW_TABBLAD } from './promptLibrary'

export const DOCS_SITE_URL = 'https://cedanl.github.io/onderwijsdata-chat/'

// docs/product/faq.md, gepubliceerd als map (use_directory_urls): product/faq/.
export const FAQ_PAD = 'product/faq/'
export const FAQ_URL = `${DOCS_SITE_URL}${FAQ_PAD}`
