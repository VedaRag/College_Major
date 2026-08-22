import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import './Auth.css';

function Brand() {
  return (
    <Link to="/login" className="auth-brand">
      <span className="brand-logo">V</span>VedaRag
    </Link>
  );
}

export default function LoginPage() {
  const navigate = useNavigate();
  const { setUser } = useApp();
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);

  const login = () => {
    setLoading(true);
    setTimeout(() => {
      setUser(user => ({
        ...user,
        name: email.split('@')[0] || user.name,
        email: email || user.email,
      }));
      navigate('/');
    }, 450);
  };

  return (
    <main className="auth-layout">
      <Brand />
      
      <section className="auth-card">
        <p className="auth-tagline">Welcome back</p>
        <h1 className="auth-title">Log in to your account</h1>
        <p className="auth-subtitle">Enter your details to continue.</p>
        
        <div className="auth-form">
          <label className="auth-label">
            Username or email
            <input
              className="field"
              value={email}
              onChange={e => setEmail(e.target.value)}
              type="text"
              placeholder="you@example.com"
              required
            />
          </label>
          
          <label className="auth-label">
            Password
            <input
              className="field"
              type="password"
              placeholder="••••••••"
              required
            />
          </label>
          
          <button onClick={login} className="primary-button submit-btn" disabled={loading}>
            {loading ? 'Logging in…' : 'Log in'}
          </button>
        </div>

        <div className="auth-divider">
          <span className="divider-line" />
          If you don't have an account, sign up
          <span className="divider-line" />
        </div>
        
        <Link to="/register" className="auth-secondary-btn">
          Sign up
        </Link>
      </section>
    </main>
  );
}