import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import api from '../lib/api';

const KINDS = {
  invite: 'Invito',
  password_reset: 'Reset password',
  new_request: 'Nuova richiesta (agli admin)',
  approved: 'Richiesta approvata',
  rejected: 'Richiesta rifiutata',
};

function useEmailStatus() {
  const [status, setStatus] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    api.get('/api/settings/email')
      .then(d => { if (alive) setStatus(d); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, []);
  return { status, failed };
}

const box = (color) => ({
  padding: '14px 16px', borderRadius: '10px', fontSize: '13px', lineHeight: 1.55,
  color: 'var(--foreground)', border: `1px solid ${color}`, background: 'var(--muted)',
});

// Le date arrivano in UTC senza suffisso
const formatDate = (iso) => new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
  .toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

/** Dashboard admin: compare solo se nelle ultime 24 ore qualche email non è partita. */
export function EmailFailureAlert() {
  const { status } = useEmailStatus();
  const count = status?.failures_24h || 0;
  if (!count) return null;
  return (
    <div data-testid="email-failure-alert" role="alert" style={{ ...box('var(--warning)'), marginBottom: '20px' }}>
      <strong>{count === 1 ? "Un'email non è partita" : `${count} email non sono partite`} nelle ultime 24 ore.</strong>{' '}
      Le persone interessate potrebbero non essere state avvisate.{' '}
      <Link to="/settings?tab=email" style={{ color: 'var(--primary)', fontWeight: 600 }}>Vedi i dettagli</Link>
    </div>
  );
}

/** Impostazioni > Email: stato della configurazione (mai la chiave) e ultimi invii. */
export function EmailSettings() {
  const { status, failed } = useEmailStatus();
  if (failed) return <p style={{ color: 'var(--muted-foreground)', fontSize: '14px' }}>Stato dell'invio email non disponibile. Ricarica la pagina.</p>;
  if (!status) return null;
  const last = status.recent[0];
  const lastFailed = status.configured && last?.status === 'failed';
  const color = !status.configured ? 'var(--muted-foreground)' : lastFailed ? 'var(--warning)' : 'var(--success)';
  const label = !status.configured ? 'Non attivo' : lastFailed ? "Attivo, ma l'ultimo invio è fallito" : 'Attivo';

  return (
    <div data-testid="email-settings" style={{ maxWidth: '640px', padding: '24px', borderRadius: '12px', background: 'var(--card)', border: '1px solid var(--border)' }}>
      <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: '16px', color: 'var(--foreground)' }}>Invio email</h3>
      <div data-testid="email-status" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '15px', fontWeight: 600, color: 'var(--foreground)', marginBottom: '14px' }}>
        <span aria-hidden="true" style={{ width: '10px', height: '10px', borderRadius: '50%', background: color, flexShrink: 0 }} />
        {label}
      </div>

      {status.configured ? (
        <p style={{ fontSize: '13px', color: 'var(--muted-foreground)', lineHeight: 1.6 }}>
          Mittente: <strong style={{ color: 'var(--foreground)' }}>{status.sender}</strong>. PowerLeave invia gli inviti,
          le nuove richieste agli amministratori e l'esito ai dipendenti.
        </p>
      ) : (
        <div style={box('var(--border)')}>
          Nessuna email viene inviata: né inviti, né notifiche. Quando inviti un membro devi comunicargli tu la
          password temporanea. Per attivarlo, chi gestisce il servizio deve impostare sul server:{' '}
          <strong>{status.missing.join(', ')}</strong>.
        </div>
      )}

      {status.recent.length > 0 && (
        <>
          <h4 style={{ fontSize: '14px', fontWeight: 600, margin: '22px 0 4px', color: 'var(--foreground)' }}>Ultimi invii</h4>
          <p style={{ fontSize: '12px', color: 'var(--muted-foreground)', marginBottom: '8px' }}>
            "Inviata" significa accettata dal servizio email: la consegna nella casella non è garantita.
          </p>
          {status.recent.map((e, i) => (
            <div key={i} data-testid="email-log-row" style={{ padding: '10px 0', borderTop: '1px solid var(--border)', fontSize: '13px', color: 'var(--foreground)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap' }}>
                <span>{KINDS[e.kind] || e.kind} · {e.recipient}</span>
                <span style={{ color: 'var(--muted-foreground)' }}>
                  {formatDate(e.created_at)} · <strong style={{ color: e.status === 'sent' ? 'var(--success)' : 'var(--destructive)' }}>{e.status === 'sent' ? 'Inviata' : 'Non inviata'}</strong>
                </span>
              </div>
              {e.error && <div style={{ color: 'var(--muted-foreground)', marginTop: '4px' }}>{e.error}</div>}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
