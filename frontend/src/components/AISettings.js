import React, { useEffect, useState } from 'react';
import { toast } from 'sonner';
import api from '../lib/api';

const KINDS = { monthly_report: 'Riepilogo mensile', settings: 'Impostazioni IA' };
const OUTCOMES = {
  ok: ['Riuscita', 'var(--success)'],
  error: ['Non riuscita', 'var(--destructive)'],
  limit: ['Fermata dal tetto mensile', 'var(--warning)'],
  on: ['Attivata', 'var(--foreground)'],
  off: ['Disattivata', 'var(--foreground)'],
};

const formatDate = (iso) => new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
  .toLocaleString('it-IT', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

const formatCost = (usd) => (usd === null || usd === undefined
  ? 'costo non disponibile'
  : `circa ${usd.toLocaleString('it-IT', { maximumFractionDigits: 5 })} $`);

/** Impostazioni > IA: stato, attivazione per azienda, uso e registro. Mai le chiavi. */
export default function AISettings() {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let alive = true;
    api.get('/api/ai/settings')
      .then(d => { if (alive) setData(d); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, []);

  const toggle = async () => {
    setSaving(true);
    try {
      const updated = await api.put('/api/ai/settings', { enabled: !data.enabled });
      setData(updated);
      toast.success(updated.enabled ? 'IA attivata per la tua azienda' : 'IA disattivata');
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const muted = { fontSize: '13px', color: 'var(--muted-foreground)', lineHeight: 1.6 };
  if (failed) return <p style={muted}>Stato dell'IA non disponibile. Ricarica la pagina.</p>;
  if (!data) return null;

  const active = data.configured && data.enabled;
  const atLimit = data.calls_this_month >= data.monthly_limit;
  const label = !data.configured ? 'Non attiva: servizio non configurato'
    : !data.enabled ? 'Non attiva per la tua azienda'
      : atLimit ? 'Attiva, ma ferma: raggiunto il tetto mensile' : 'Attiva';
  const color = !active ? 'var(--muted-foreground)' : atLimit ? 'var(--warning)' : 'var(--success)';
  const rows = [
    ['Provider', data.provider],
    ['Modello', data.model || 'non definito'],
    ['Generazioni di questo mese', `${data.calls_this_month} su ${data.monthly_limit}`],
    ['Ultimo uso', data.last_used_at ? formatDate(data.last_used_at) : 'nessuno negli ultimi 12 mesi'],
  ];

  return (
    <div data-testid="ai-settings" style={{ maxWidth: '640px', padding: '24px', borderRadius: '12px', background: 'var(--card)', border: '1px solid var(--border)' }}>
      <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: '16px', color: 'var(--foreground)' }}>Intelligenza artificiale</h3>
      <div data-testid="ai-status" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '15px', fontWeight: 600, color: 'var(--foreground)', marginBottom: '14px' }}>
        <span aria-hidden="true" style={{ width: '10px', height: '10px', borderRadius: '50%', background: color, flexShrink: 0 }} />
        {label}
      </div>

      {!data.configured && (
        <p data-testid="ai-missing" style={{ ...muted, marginBottom: '14px' }}>
          Per usarla, chi gestisce il servizio deve impostare sul server: <strong style={{ color: 'var(--foreground)' }}>{data.missing.join(', ')}</strong>.
        </p>
      )}

      <dl style={{ margin: '0 0 18px' }}>
        {rows.map(([name, value]) => (
          <div key={name} style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap', padding: '9px 0', borderTop: '1px solid var(--border)', fontSize: '13px' }}>
            <dt style={{ color: 'var(--muted-foreground)' }}>{name}</dt>
            <dd style={{ margin: 0, fontWeight: 600, color: 'var(--foreground)' }}>{value}</dd>
          </div>
        ))}
      </dl>

      <p style={{ ...muted, marginBottom: '14px' }}>
        L'IA scrive soltanto il riepilogo mensile in Statistiche, quando premi Genera. A {data.provider} vengono inviati
        i totali di ferie e permessi: mai nomi, note, malattia o maternità. Suggerimento del tipo di assenza e
        insight del team sono calcolati da PowerLeave e non usano l'IA.
      </p>

      {(data.configured || data.enabled) && (
        <button data-testid="ai-toggle" onClick={toggle} disabled={saving} style={{
          padding: '10px 18px', borderRadius: '8px', fontSize: '13px', fontWeight: 600, cursor: saving ? 'wait' : 'pointer',
          border: data.enabled ? '1px solid var(--border)' : 'none',
          background: data.enabled ? 'transparent' : 'var(--primary)', color: data.enabled ? 'var(--foreground)' : 'white',
        }}>
          {data.enabled ? "Disattiva l'IA" : "Attiva l'IA per la mia azienda"}
        </button>
      )}

      {data.recent.length > 0 && (
        <>
          <h4 style={{ fontSize: '14px', fontWeight: 600, margin: '22px 0 8px', color: 'var(--foreground)' }}>Registro</h4>
          <p style={{ ...muted, fontSize: '12px', marginBottom: '8px' }}>Le ultime 20 voci. Ogni voce viene cancellata automaticamente dopo 12 mesi.</p>
          {data.recent.map((e, i) => {
            const [text, tone] = OUTCOMES[e.outcome] || [e.outcome, 'var(--foreground)'];
            return (
              <div key={i} data-testid="ai-audit-row" style={{ padding: '10px 0', borderTop: '1px solid var(--border)', fontSize: '13px', color: 'var(--foreground)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap' }}>
                  <span>{KINDS[e.kind] || e.kind} · {e.user_name}</span>
                  <span style={{ color: 'var(--muted-foreground)' }}>{formatDate(e.created_at)} · <strong style={{ color: tone }}>{text}</strong></span>
                </div>
                {e.input_tokens + e.output_tokens > 0 && (
                  <div style={{ color: 'var(--muted-foreground)', marginTop: '4px' }}>{e.model} · {e.input_tokens + e.output_tokens} token · {formatCost(e.cost_usd)}</div>
                )}
                {e.error && <div style={{ color: 'var(--muted-foreground)', marginTop: '4px' }}>{e.error}</div>}
              </div>
            );
          })}
        </>
      )}
    </div>
  );
}
