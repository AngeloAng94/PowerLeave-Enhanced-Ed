import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { BrandLogo } from '../components/Brand';
import { AuthLayout, GoogleIcon } from '../components/BrandShell';

export default function RegisterPage() {
  const { register, loginWithGoogle } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [orgName, setOrgName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (password.length < 8) { setError('La password deve avere almeno 8 caratteri'); return; }
    setError('');
    setLoading(true);
    try {
      await register(email, name, password, orgName);
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setError(err.message || 'Errore di registrazione');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout cta="login">
      <div className="pl-auth-card">
        <div className="pl-auth-head">
          <BrandLogo variant="mark" height={56} decorative style={{ margin: '0 auto' }} />
          <h1>Crea l'account della tua azienda</h1>
          <p>Diventi amministratore e inviti il tuo team</p>
        </div>

        {error && (
          <div data-testid="register-error" role="alert" className="pl-error">{error}</div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="pl-field">
            <label htmlFor="register-name">Nome completo</label>
            <input id="register-name" data-testid="register-name" className="pl-input" type="text" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required placeholder="Mario Rossi" />
          </div>
          <div className="pl-field">
            <label htmlFor="register-email">Email</label>
            <input id="register-email" data-testid="register-email" className="pl-input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="nome@azienda.it" />
          </div>
          <div className="pl-field">
            <label htmlFor="register-org">Nome azienda</label>
            <input id="register-org" data-testid="register-org" className="pl-input" type="text" autoComplete="organization" value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="La Mia Azienda SRL" />
          </div>
          <div className="pl-field" style={{ marginBottom: 20 }}>
            <label htmlFor="register-password">Password</label>
            <input id="register-password" data-testid="register-password" className="pl-input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="Minimo 8 caratteri" />
          </div>
          <button data-testid="register-submit" type="submit" disabled={loading} className="pl-btn pl-btn-primary pl-btn-block">
            {loading ? 'Registrazione...' : 'Registrati'}
          </button>
        </form>

        <div className="pl-divider">oppure</div>

        <button data-testid="google-register" type="button" onClick={loginWithGoogle} className="pl-btn pl-btn-google pl-btn-block">
          <GoogleIcon />
          Registrati con Google
        </button>

        <p className="pl-auth-alt">
          Hai già un account? <Link to="/login">Accedi</Link>
        </p>
      </div>
    </AuthLayout>
  );
}
