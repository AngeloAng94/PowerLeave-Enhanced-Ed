// Genera i PNG di fallback dagli SVG di frontend/public/brand/:
//  - favicon e icone app da favicon.svg
//  - logo per le email (i client email non mostrano gli SVG) dal lockup orizzontale.
// Richiede Playwright (non e' una dipendenza del progetto):
//   NODE_PATH=$(npm root -g) node frontend/scripts/brand/render_png.js
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');

const BRAND = path.resolve(__dirname, '..', '..', 'public', 'brand');
const SIZES = { 'favicon-16.png': 16, 'favicon-32.png': 32, 'apple-touch-icon.png': 180, 'icon-192.png': 192, 'icon-512.png': 512 };

(async () => {
  const svg = fs.readFileSync(path.join(BRAND, 'favicon.svg'), 'utf8');
  const browser = await chromium.launch();
  for (const [name, size] of Object.entries(SIZES)) {
    const page = await browser.newPage({ viewport: { width: size, height: size } });
    await page.setContent(`<html><body style="margin:0;background:transparent">${svg.replace('<svg ', `<svg style="display:block;width:${size}px;height:${size}px" `)}</body></html>`);
    await page.screenshot({ path: path.join(BRAND, name), omitBackground: true });
    await page.close();
    console.log('scritto', name);
  }
  // Logo email: lockup orizzontale su fondo scuro, alto 96px (mostrato a 48px: nitido su schermi 2x)
  const logo = fs.readFileSync(path.join(BRAND, 'powerleave-logo-horizontal-on-dark.svg'), 'utf8');
  const [, w, h] = logo.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/);
  const page = await browser.newPage({ viewport: { width: Math.ceil(+w), height: Math.ceil(+h) } });
  await page.setContent(`<html><body style="margin:0;background:transparent">${logo}</body></html>`);
  await page.screenshot({ path: path.join(BRAND, 'email-logo.png'), omitBackground: true });
  console.log('scritto email-logo.png');
  await browser.close();
})();
