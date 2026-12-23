import React, { useEffect, useState } from 'react';
import api from '../lib/api';

/** Propone il tipo di assenza dalle parole delle note. Regole di PowerLeave, non IA. */
export default function AILeaveTypeSuggestion({ notes, onSelect }) {
  const [suggestion, setSuggestion] = useState(null);
  const [dismissed, setDismissed] = useState('');

  useEffect(() => {
    if (!notes || notes.trim().length < 3) { setSuggestion(null); return undefined; }
    let alive = true;
    const timer = setTimeout(() => {
      api.post('/api/ai/suggest-leave-type', { notes })
        .then(d => { if (alive) setSuggestion(d.suggestion); })
        .catch(() => { if (alive) setSuggestion(null); }); // e' solo un aiuto: la richiesta si compila comunque
    }, 800);
    return () => { alive = false; clearTimeout(timer); };
  }, [notes]);

  if (!suggestion || dismissed === suggestion.suggested_type_id) return null;
  const close = () => setDismissed(suggestion.suggested_type_id);

  return (
    <div data-testid="ai-leave-suggestion" style={{
      marginTop: '12px', padding: '12px 16px', borderRadius: '8px', background: 'var(--muted)', border: '1px solid var(--border)',
      display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px',
    }}>
      <div style={{ fontSize: '14px', color: 'var(--foreground)' }}>
        Tipo suggerito: <strong>{suggestion.suggested_type_name}</strong>
        <div style={{ fontSize: '12px', color: 'var(--muted-foreground)', marginTop: '4px' }}>Perché nelle note c'è "{suggestion.word}"</div>
      </div>
      <div style={{ display: 'flex', gap: '8px' }}>
        <button type="button" data-testid="use-ai-suggestion" onClick={() => { onSelect(suggestion.suggested_type_id); close(); }} style={{
          padding: '6px 14px', borderRadius: '6px', border: 'none', background: 'var(--primary)', color: 'white', fontSize: '12px', fontWeight: 600, cursor: 'pointer',
        }}>Usa questo</button>
        <button type="button" aria-label="Ignora il suggerimento" onClick={close} style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: 'var(--muted-foreground)', fontSize: '16px' }}>×</button>
      </div>
    </div>
  );
}
