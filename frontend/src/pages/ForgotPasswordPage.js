import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../lib/api';
import { BrandLogo } from '../components/Brand';
import { AuthLayout } from '../components/BrandShell';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [result, setResult] = useState(null); // { email_active, minutes }: uguale per qualunque indirizzo
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      setResult(await api.post('/api/auth/forgot-password', { email }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout cta="login">
      <div className="pl-auth-card">
        <div className="pl-auth-head">
          <BrandLogo variant="mark" height={56} decorative style={{ margin: '0 auto' }} />
          <h1>Password dimenticata</h1>
          {!result && <p>Inserisci l'email con cui accedi: ti mandiamo un link per sceglierne una nuova</p>}
        </div>

        {error && <div data-testid="forgot-error" role="alert" className="pl-error">{error}</div>}

        {result?.email_active && (
          <div data-testid="forgot-sent" role="status" className="pl-success">
            Se <strong>{email}</strong> è registrata, tra poco arriverà un'email con il link, valido {result.minutes} minuti.
            Se non la vedi controlla lo spam, oppure contatta il tuo amministratore.
          </div>
        )}
        {result && !result.email_active && (
          <div data-testid="forgot-disabled" role="alert" className="pl-error">
            Non abbiamo inviato nulla: il recupero via email non è attivo su questo servizio.
            Contatta il tuo amministratore per rientrare nell'account.
          </div>
        )}

        {!result && (
          <form onSubmit={handleSubmit}>
            <div className="pl-field" style={{ marginBottom: 20 }}>
              <label htmlFor="forgot-email">Email</label>
              <input id="forgot-email" data-testid="forgot-email" className="pl-input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required maxLength={254} placeholder="nome@azienda.it" />
            </div>
            <button data-testid="forgot-submit" type="submit" disabled={loading} className="pl-btn pl-btn-primary pl-btn-block">
              {loading ? 'Invio...' : 'Invia il link'}
            </button>
          </form>
        )}

        <p className="pl-auth-alt"><Link to="/login">Torna all'accesso</Link></p>
      </div>
    </AuthLayout>
  );
}
