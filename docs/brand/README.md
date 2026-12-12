# PowerLeave — identità visiva (famiglia Anthera)

Asset serviti dal prodotto da `frontend/public/brand/` e `frontend/public/fonts/`.
Nessun logo, immagine o font viene caricato da CDN esterni.

## Loghi

| File | Uso |
|------|-----|
| `powerleave-mark.svg` | solo marchio (razzo), su fondo chiaro o scuro |
| `powerleave-logo-horizontal-on-dark.svg` | marchio + wordmark + "by ANTHERA", fondo scuro (header, footer) |
| `powerleave-logo-horizontal-on-light.svg` | come sopra, fondo chiaro |
| `powerleave-logo-stacked-on-dark.svg` / `-on-light.svg` | versione verticale |
| `favicon.svg` + `favicon-16/32.png`, `apple-touch-icon.png`, `icon-192/512.png` | favicon e icone app |
| `email-logo.png` | logo per le email (i client email non mostrano SVG) |
| `anthera-mark.svg` | marchio Anthera ufficiale, copiato da `AngeloAng94/antherasystems-site` |

Il marchio è la vettorializzazione del logo PowerLeave raster esistente (razzo +
wordmark POWERLEAVE verde + "by ANTHERA"), allineata alla famiglia Anthera:

- gradiente ufficiale Anthera `#D6F3FC → #6FC3F6 → #2F82E0 → #0E48B8`, dalla punta alla base;
- wordmark geometrico a tratto costante, come il wordmark ANTHERA (nessun font incorporato);
- firma "by ANTHERA" con il tracciato ufficiale del wordmark Anthera.

Il verde del wordmark (`#22C55E` su scuro, `#15803D` su chiaro) mantiene la riconoscibilità PowerLeave.

### Rigenerare

```bash
python3 frontend/scripts/brand/build_logos.py                       # SVG
NODE_PATH=$(npm root -g) node frontend/scripts/brand/render_png.js  # PNG (richiede Playwright)
```

## Colori

| Ruolo | Valore |
|-------|--------|
| Sfondo scuro Anthera | `#070A16` → `#0E1428` |
| Blu primario PowerLeave | `#2563EB` (bottoni, contrasto AA con testo bianco) / `#3B82F6` |
| Cyan Anthera (accenti, focus) | `#6FC3F6` ≈ `oklch(0.72 0.15 200)` |
| Success / Warning | `#22C55E` / `#F97316` |
| Accento AI | `#8B5CF6` |

## Font (self-hosted, SIL Open Font License 1.1)

- **Space Grotesk**: titoli e numeri grandi
- **Inter**: testo e interfaccia
- **JetBrains Mono**: etichette tecniche e piccole maiuscole spaziate

## Screenshot

Confronti prima/dopo in `docs/brand/screenshots/`.
