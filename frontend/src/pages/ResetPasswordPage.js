import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import api from '../lib/api';
import { useAuth } from '../context/AuthContext';
import { BrandLogo } from '../components/Brand';
import { AuthLayout } from '../components/BrandShell';

export default function ResetPasswordPage() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const { updateUser } = useAuth();
  const [token] = useState(() => new URLSearchParams(search).get('token') || '');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // Il token resta solo in memoria: via dalla barra degli indirizzi e dalla cronologia
  useEffect(() => {
    if (search) navigate('/reset-password', { replace: true });
  }, [search, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (password !== confirm) { setError('Le due password non coincidono'); return; }
    setError('');
    setLoading(true);
    try {
      await api.post('/api/auth/reset-password', { token, new_password: password });
      await api.post('/api/auth/logout', {}).catch(() => {});
      updateUser(null);
      navigate('/login', { replace: true, state: { passwordReset: true } });
    } catch (err) {
      setError(err.message);
      setLoading(false);
    }
  };

  return (
    <AuthLayout cta="login">
      <div className="pl-auth-card">
        <div className="pl-auth-head">
          <BrandLogo variant="mark" height={56} decorative style={{ margin: '0 auto' }} />
          <h1>Scegli una nuova password</h1>
          <p>Le altre sessioni aperte verranno chiuse</p>
        </div>

        {!token && <div data-testid="reset-error" role="alert" className="pl-error">Il link non è completo. Aprilo di nuovo dall'email o richiedine uno nuovo.</div>}
        {error && <div data-testid="reset-error" role="alert" className="pl-error">{error}</div>}

        {token && (
          <form onSubmit={handleSubmit}>
            <div className="pl-field">
              <label htmlFor="reset-password">Nuova password</label>
              <input id="reset-password" data-testid="reset-password" className="pl-input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} placeholder="Almeno 8 caratteri e un numero" />
            </div>
            <div className="pl-field" style={{ marginBottom: 20 }}>
              <label htmlFor="reset-confirm">Ripeti la password</label>
              <input id="reset-confirm" data-testid="reset-confirm" className="pl-input" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required placeholder="••••••••" />
            </div>
            <button data-testid="reset-submit" type="submit" disabled={loading} className="pl-btn pl-btn-primary pl-btn-block">
              {loading ? 'Salvataggio...' : 'Salva la nuova password'}
            </button>
          </form>
        )}

        <p className="pl-auth-alt"><Link to="/forgot-password">Richiedi un nuovo link</Link></p>
      </div>
    </AuthLayout>
  );
}
