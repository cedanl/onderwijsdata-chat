import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { plotlyRapport } from './src/plotlyRapportBouw.js'

export default defineConfig({
  // Plotly zonder maplibre voor rapporten en dashboards (#660).
  plugins: [react(), plotlyRapport()],
  // De manifest is de bron voor de routebudgetten (scripts/bundleBudget.js, #689); hij staat in dist/.vite, buiten
  // /assets, en wordt dus niet uitgeserveerd.
  // license: een overzicht van de gebundelde npm-pakketten (naam, versie, licentie, licentietekst) in dist/; de app
  // serveert het als tekst op /licenties.md (frontend_static.py), de voet van de homepage linkt ernaar.
  build: { manifest: true, license: { fileName: 'licenties.md' } },
  test: {
    environment: 'node',
    setupFiles: ['./vitest.setup.js'],
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
