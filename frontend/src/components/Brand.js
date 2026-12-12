import React from 'react';

// Asset di brand serviti dal prodotto stesso (frontend/public/brand).
// Sorgente dei loghi: frontend/scripts/brand/build_logos.py
const BRAND = `${process.env.PUBLIC_URL || ''}/brand`;

export const brandAsset = (file) => `${BRAND}/${file}`;

/** Logo PowerLeave.
 *  variant: 'horizontal' (marchio + wordmark in riga) | 'stacked' (marchio sopra) | 'mark' (solo marchio)
 *  tone:    'on-dark' (fondo scuro) | 'on-light' (fondo chiaro); ignorato per 'mark'
 */
export function BrandLogo({ variant = 'horizontal', tone = 'on-dark', height = 40, className, style, decorative = false }) {
  const file = variant === 'mark'
    ? 'powerleave-mark.svg'
    : `powerleave-logo-${variant}-${tone}.svg`;
  return (
    <img
      src={brandAsset(file)}
      alt={decorative ? '' : 'PowerLeave by Anthera'}
      height={height}
      className={className}
      style={{ height, width: 'auto', display: 'block', ...style }}
    />
  );
}

/** Marchio ufficiale Anthera (copiato da AngeloAng94/antherasystems-site). */
export function AntheraMark({ height = 24, style }) {
  return (
    <img
      src={brandAsset('anthera-mark.svg')}
      alt="Anthera Systems"
      height={height}
      style={{ height, width: 'auto', display: 'block', ...style }}
    />
  );
}

export const ANTHERA_URL = 'https://www.antherasystems.com';
