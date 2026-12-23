import React, { useState } from 'react';
import api from '../lib/api';
import { NotificationService } from '../context/NotificationContext';

// 1.5 -> "1,5"; con segno: "+1,5" / "−1,5"
export const formatDays = (days, signed = false) => {
  const text = Math.abs(days).toLocaleString('it-IT', { maximumFractionDigits: 2 });
  if (days < 0) return `−${text}`;
  return signed ? `+${text}` : text;
};

const card = { padding: '20px', borderRadius: '12px', background: 'var(--card)', border: '1px solid var(--border)' };
const label = { display: 'block', fontSize: '12px', fontWeight: 500, marginBottom: '4px', color: 'var(--foreground)' };
const input = {
  width: '100%', padding: '8px 12px', borderRadius: '8px', border: '1px solid var(--border)',
  background: 'var(--input-bg)', color: 'var(--foreground)', fontSize: '14px', boxSizing: 'border-box',
};
const button = { padding: '10px 16px', borderRadius: '8px', fontSize: '13px', fontWeight: 600, cursor: 'pointer' };

export function AdjustBalanceModal({ name, balances, onClose, onSaved }) {
  const [typeId, setTypeId] = useState((balances.find(b => b.leave_type_id === 'ferie') || balances[0]).leave_type_id);
  const [sign, setSign] = useState(-1);
  const [amount, setAmount] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);

  const balance = balances.find(b => b.leave_type_id === typeId);
  const days = sign * Number(amount);
  const ready = Number(amount) > 0 && reason.trim() !== '';

  const save = async (e) => {
    e.preventDefault();
    if (!ready || saving) return;
    setSaving(true);
    try {
      const entry = await api.post('/api/balance-adjustments', {
        user_id: balance.user_id, leave_type_id: typeId, year: balance.year, days, reason,
      });
      NotificationService.success('Saldo corretto', `${name}, ${entry.leave_type_name}: ora ${formatDays(entry.remaining_after)} giorni disponibili.`);
      onSaved();
    } catch (err) {
      NotificationService.error('Saldo non corretto', err.message);
      setSaving(false);
    }
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex',
      alignItems: 'center', justifyContent: 'center', zIndex: 100, padding: '20px',
    }}>
      <form data-testid="adjust-modal" role="dialog" aria-modal="true" aria-labelledby="adjust-title" onSubmit={save}
        onKeyDown={e => { if (e.key === 'Escape') onClose(); }}
        style={{ ...card, borderRadius: '16px', padding: '28px', width: '100%', maxWidth: '420px', maxHeight: '100%', overflowY: 'auto', boxSizing: 'border-box' }}>
        <h3 id="adjust-title" style={{ fontSize: '18px', fontWeight: 700, marginBottom: '16px', color: 'var(--foreground)' }}>
          Correggi il saldo {balance.year} di {name}
        </h3>

        <div style={{ marginBottom: '12px' }}>
          <label htmlFor="adjust-type" style={label}>Tipo di assenza</label>
          <select id="adjust-type" autoFocus value={typeId} onChange={e => setTypeId(e.target.value)} style={input}>
            {balances.map(b => <option key={b.leave_type_id} value={b.leave_type_id}>{b.leave_type_name}</option>)}
          </select>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
          <div>
            <label htmlFor="adjust-sign" style={label}>Operazione</label>
            <select id="adjust-sign" value={sign} onChange={e => setSign(Number(e.target.value))} style={input}>
              <option value={-1}>Togli</option>
              <option value={1}>Aggiungi</option>
            </select>
          </div>
          <div>
            <label htmlFor="adjust-days" style={label}>Giorni</label>
            <input id="adjust-days" type="number" min="0.25" max="366" step="0.25" required value={amount} onChange={e => setAmount(e.target.value)} style={input} />
          </div>
        </div>

        <div style={{ marginBottom: '16px' }}>
          <label htmlFor="adjust-reason" style={label}>Motivo (obbligatorio)</label>
          <textarea id="adjust-reason" required maxLength={500} rows={3} value={reason} onChange={e => setReason(e.target.value)}
            placeholder="Es. ferie di agosto fatte prima di usare PowerLeave" style={{ ...input, resize: 'vertical', fontFamily: 'inherit' }} />
        </div>

        <div data-testid="adjust-preview" style={{ padding: '12px', borderRadius: '8px', background: 'var(--muted)', fontSize: '13px', color: 'var(--foreground)', marginBottom: '12px' }}>
          Giorni disponibili: {formatDays(balance.remaining_days)}
          {Number(amount) > 0 && <> → <strong>{formatDays(balance.remaining_days + days)}</strong></>}
        </div>
        <p style={{ fontSize: '12px', color: 'var(--muted-foreground)', lineHeight: 1.5, marginBottom: '16px' }}>
          La correzione resta nel registro con il tuo nome e non si può cancellare. Se sbagli, fanne una contraria.
        </p>

        <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
          <button type="button" onClick={onClose} style={{ ...button, border: '1px solid var(--border)', background: 'transparent', color: 'var(--foreground)' }}>Annulla</button>
          <button data-testid="adjust-save" type="submit" disabled={!ready || saving} style={{ ...button, border: 'none', background: 'var(--primary)', color: 'white', opacity: ready && !saving ? 1 : 0.5 }}>
            {saving ? 'Salvataggio...' : 'Correggi saldo'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function AdjustmentLog({ entries }) {
  const cell = { padding: '8px 12px', borderBottom: '1px solid var(--border)', color: 'var(--foreground)', textAlign: 'left', verticalAlign: 'top' };
  const head = { ...cell, borderBottom: '2px solid var(--border)', color: 'var(--muted-foreground)', fontWeight: 600 };
  return (
    <div data-testid="adjustment-log" style={{ ...card, marginTop: '24px' }}>
      <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: '16px', color: 'var(--foreground)' }}>Registro correzioni</h3>
      {entries.length === 0 ? (
        <p style={{ fontSize: '13px', color: 'var(--muted-foreground)' }}>Nessun saldo è stato corretto a mano.</p>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
            <thead>
              <tr>{['Data', 'Dipendente', 'Saldo', 'Giorni', 'Disponibili', 'Motivo', 'Corretto da'].map(h => <th key={h} style={head}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {entries.map(e => (
                <tr key={e.id}>
                  <td style={{ ...cell, whiteSpace: 'nowrap' }}>{new Date(e.created_at).toLocaleString('it-IT', { dateStyle: 'short', timeStyle: 'short' })}</td>
                  <td style={cell}>{e.user_name}</td>
                  <td style={cell}>{e.leave_type_name} {e.year}</td>
                  <td style={{ ...cell, fontWeight: 600 }}>{formatDays(e.days, true)}</td>
                  <td style={{ ...cell, whiteSpace: 'nowrap' }}>{formatDays(e.remaining_before)} → {formatDays(e.remaining_after)}</td>
                  <td style={{ ...cell, minWidth: '180px', overflowWrap: 'anywhere' }}>{e.reason}</td>
                  <td style={cell}>{e.admin_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
