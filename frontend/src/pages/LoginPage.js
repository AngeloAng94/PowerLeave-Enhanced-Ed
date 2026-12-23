import React, { useState } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { BrandLogo } from '../components/Brand';
import { AuthLayout, GoogleSignIn, useGoogleError } from '../components/BrandShell';

export default function LoginPage() {
  const { login, loginWithGoogle } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const googleError = useGoogleError();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data = await login(email, password);
      // Redirect based on must_change_password flag
      if (data.must_change_password) {
        navigate('/first-login', { replace: true });
      } else {
        navigate('/dashboard', { replace: true });
      }
    } catch (err) {
      setError(err.message || 'Errore di login');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout cta="register">
      <div className="pl-auth-card">
        <div className="pl-auth-head">
          <BrandLogo variant="mark" height={56} decorative style={{ margin: '0 auto' }} />
          <h1>Accedi a PowerLeave</h1>
          <p>Ferie, permessi e approvazioni del tuo team</p>
        </div>

        {(error || googleError) && (
          <div data-testid="login-error" role="alert" className="pl-error">{error || googleError}</div>
        )}

        {!error && !googleError && location.state?.passwordReset && (
          <div data-testid="login-notice" role="status" className="pl-success">Password aggiornata. Accedi con quella nuova: le altre sessioni aperte sono state chiuse.</div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="pl-field">
            <label htmlFor="login-email">Email</label>
            <input id="login-email" data-testid="login-email" className="pl-input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="nome@azienda.it" />
          </div>
          <div className="pl-field" style={{ marginBottom: 20 }}>
            <label htmlFor="login-password">Password</label>
            <input id="login-password" data-testid="login-password" className="pl-input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="••••••••" />
          </div>
          <button data-testid="login-submit" type="submit" disabled={loading} className="pl-btn pl-btn-primary pl-btn-block">
            {loading ? 'Accesso...' : 'Accedi'}
          </button>
          <p className="pl-auth-alt" style={{ marginTop: 14 }}>
            <Link to="/forgot-password" data-testid="forgot-link">Password dimenticata?</Link>
          </p>
        </form>

        <GoogleSignIn testId="google-login" onClick={() => loginWithGoogle('login')} />

        <p className="pl-auth-alt">
          Non hai un account? <Link to="/register">Registrati</Link>
        </p>

        <div className="pl-demo">
          <strong>Demo:</strong> admin@demo.it — la password demo e' configurata dall'amministratore (variabile DEMO_PASSWORD).
        </div>
      </div>
    </AuthLayout>
  );
}
