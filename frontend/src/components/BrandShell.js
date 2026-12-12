import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { API_URL } from '../lib/api';
import { BrandLogo, AntheraMark, ANTHERA_URL } from './Brand';
import '../brand.css';

/** Testata fissa comune a landing, login e registrazione (stile antherasystems.com). */
export function BrandHeader({ nav = [], cta = 'both' }) {
  return (
    <header className="pl-header">
      <div className="pl-container pl-header-inner">
        <Link to="/" className="pl-header-logo" aria-label="PowerLeave, torna alla home">
          <BrandLogo variant="horizontal" tone="on-dark" height={34} decorative />
        </Link>
        {nav.length > 0 && (
          <nav className="pl-nav" aria-label="Sezioni della pagina">
            {nav.map(([href, label]) => <a key={href} href={href}>{label}</a>)}
          </nav>
        )}
        <div className="pl-header-cta">
          {(cta === 'both' || cta === 'login') && (
            <Link to="/login" data-testid="nav-login" className="pl-btn pl-btn-outline pl-btn-sm">Accedi</Link>
          )}
          {(cta === 'both' || cta === 'register') && (
            <Link to="/register" data-testid="nav-register" className="pl-btn pl-btn-primary pl-btn-sm">Registrati</Link>
          )}
        </div>
      </div>
    </header>
  );
}

/** Layout delle pagine di accesso: stessa testata, sfondo e colori della landing. */
export function AuthLayout({ children, cta }) {
  return (
    <div className="pl-brand pl-auth">
      <a href="#contenuto" className="pl-skip">Vai al contenuto</a>
      <div className="pl-glow" aria-hidden="true" />
      <div className="pl-grid-bg" aria-hidden="true" />
      <BrandHeader cta={cta} />
      <main id="contenuto" className="pl-auth-main">{children}</main>
      <footer className="pl-auth-foot">
        <a href={ANTHERA_URL} target="_blank" rel="noopener noreferrer" className="pl-anthera-link" style={{ justifyContent: 'center' }}>
          <AntheraMark height={18} />
          <span>PowerLeave è un prodotto <strong>ANTHERA</strong> Systems</span>
        </a>
      </footer>
    </div>
  );
}

export const GoogleIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z" fill="#4285F4"/><path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/><path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/><path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/></svg>
);

// Messaggi per i codici d'errore restituiti dal backend dopo il ritorno da Google.
const GOOGLE_ERRORS = {
  denied: "Accesso con Google annullato: il consenso non è stato concesso.",
  email_not_verified: "Google non ha verificato questa email. Verificala nel tuo account Google oppure accedi con email e password.",
  account_disabled: "Questo account è disabilitato. Contatta l'amministratore della tua azienda.",
  account_conflict: "Questa email è già collegata a un altro account Google. Accedi con l'account Google usato in precedenza o con email e password.",
  invalid_state: "La richiesta di accesso è scaduta o non è valida. Riprova.",
  token_invalid: "Non è stato possibile verificare l'identità con Google. Riprova.",
  exchange_failed: "Google non ha completato l'accesso. Riprova tra qualche istante.",
  not_configured: "L'accesso con Google non è attivo su questo servizio. Usa email e password.",
  google_error: "Google ha restituito un errore. Riprova.",
};

/** Messaggio d'errore Google letto da ?google_error=... (solo codici, mai token). */
export function useGoogleError() {
  const { search } = useLocation();
  const code = new URLSearchParams(search).get('google_error');
  return code ? (GOOGLE_ERRORS[code] || GOOGLE_ERRORS.google_error) : '';
}

/** Chiede al backend quali metodi di accesso sono attivi. */
export function useGoogleEnabled() {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    let alive = true;
    window.fetch(`${API_URL}/api/auth/providers`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : {}))
      .then((d) => { if (alive) setEnabled(Boolean(d.google)); })
      .catch(() => {});
    return () => { alive = false; };
  }, []);
  return enabled;
}

/** Pulsante "Continua con Google": compare solo se il backend ha Google configurato. */
export function GoogleSignIn({ onClick, testId }) {
  const enabled = useGoogleEnabled();
  if (!enabled) return null;
  return (
    <>
      <div className="pl-divider">oppure</div>
      <button data-testid={testId} type="button" onClick={onClick} className="pl-btn pl-btn-google pl-btn-block">
        <GoogleIcon />
        Continua con Google
      </button>
    </>
  );
}
