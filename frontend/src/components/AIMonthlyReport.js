import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../lib/api';

const MONTHS = ['', 'gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno',
  'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'];

/** Riepilogo del mese scritto dall'IA: parte solo dal pulsante e mostra sempre l'esito. */
export default function AIMonthlyReport({ year, month }) {
  const [settings, setSettings] = useState(null);
  const [settingsError, setSettingsError] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let alive = true;
    api.get('/api/ai/settings')
      .then(d => { if (alive) setSettings(d); })
      .catch(() => { if (alive) setSettingsError(true); });
    return () => { alive = false; };
  }, []);

  const generate = async () => {
    setLoading(true);
    setError('');
    try {
      setResult(await api.post(`/api/ai/monthly-report/${year}/${month}`, {}));
    } catch (err) {
      setResult(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const active = settings?.configured && settings?.enabled;
  const muted = { fontSize: '13px', color: 'var(--muted-foreground)', lineHeight: 1.6, margin: 0 };

  return (
    <div data-testid="ai-monthly-report" style={{
      padding: '20px', borderRadius: '12px', background: 'var(--card)',
      border: '1px solid rgba(139, 92, 246, 0.25)', marginBottom: '24px',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap', marginBottom: '10px' }}>
        <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 600, color: 'var(--foreground)' }}>
          Riepilogo IA di {MONTHS[month]} {year}
        </h3>
        {active && (
          <button data-testid="ai-report-generate" onClick={generate} disabled={loading} style={{
            padding: '8px 18px', borderRadius: '8px', border: 'none', background: 'var(--primary)', color: 'white',
            fontSize: '13px', fontWeight: 600, cursor: loading ? 'wait' : 'pointer', opacity: loading ? 0.7 : 1,
          }}>
            {loading ? 'Generazione in corso...' : result ? 'Genera di nuovo' : 'Genera'}
          </button>
        )}
      </div>

      {settingsError && <p role="alert" style={muted}>Stato dell'IA non disponibile. Ricarica la pagina.</p>}
      {settings && !settings.configured && (
        <p data-testid="ai-report-off" style={muted}>L'IA non è configurata su questo servizio, quindi il riepilogo non è disponibile.</p>
      )}
      {settings?.configured && !settings.enabled && (
        <p data-testid="ai-report-off" style={muted}>
          L'IA non è attiva per la tua azienda. Puoi attivarla in{' '}
          <Link to="/settings?tab=ai" style={{ color: 'var(--primary)', fontWeight: 600 }}>Impostazioni → IA</Link>.
        </p>
      )}

      {active && !result && !error && (
        <p style={muted}>
          {loading ? 'Può servire qualche secondo.'
            : `Un breve testo su ferie e permessi del mese. A ${settings.provider} vengono inviati solo i totali: niente nomi, note, malattia o maternità.`}
        </p>
      )}
      {error && (
        <div data-testid="ai-report-error" role="alert" style={{ padding: '12px 14px', borderRadius: '8px', border: '1px solid var(--destructive)', fontSize: '13px', color: 'var(--foreground)', lineHeight: 1.6 }}>
          <strong>Riepilogo non generato.</strong> {error}
        </div>
      )}
      {result && (
        <div role="status">
          <p data-testid="ai-report-text" style={{ margin: '0 0 10px', fontSize: '14px', lineHeight: 1.7, color: 'var(--foreground)', whiteSpace: 'pre-line' }}>{result.report}</p>
          <p style={{ ...muted, fontSize: '12px' }}>
            Testo scritto dall'IA ({result.provider}, {result.model}); i numeri sono calcolati da PowerLeave.
            Comprende solo ferie e permessi che iniziano nel mese.
          </p>
        </div>
      )}
    </div>
  );
}
