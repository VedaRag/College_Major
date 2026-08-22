import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import './Auth.css';

function score(password: string) {
  return [
    password.length >= 8,
    /[a-z]/.test(password) && /[A-Z]/.test(password),
    /\d/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ].filter(Boolean).length;
}

const labels = ['', 'Weak', 'Fair', 'Good', 'Strong'];

export default function RegisterPage() {
  const navigate = useNavigate();
  const { setUser } = useApp();
  
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [loading, setLoading] = useState(false);
  
  const strength = score(password);
  const mismatch = confirm && confirm !== password;

  const register = () => {
    if (mismatch) return;
    
    setLoading(true);
    setTimeout(() => {
      setUser(user => ({ ...user, name: name || 'New member' }));
      navigate('/');
    }, 450);
  };

  return (
    <main className="auth-layout register">
      <Link to="/login" className="auth-brand">
        <span className="brand-logo">V</span>VedaRag
      </Link>
      
      <section className="auth-card register-card">
        <p className="auth-tagline">Join VedaRag</p>
        <h1 className="auth-title">Create your account</h1>
        <p className="auth-subtitle">A few details and you're ready to begin.</p>
        
        <div className="auth-form">
          <label className="auth-label">
            Name
            <input
              className="field"
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="Your full name"
              required
            />
          </label>
          
          <label className="auth-label">
            Email address
            <input
              className="field"
              type="email"
              placeholder="you@example.com"
              required
            />
            <span className="help-text">Used for verification.</span>
          </label>
          
          <label className="auth-label">
            Password
            <input
              className="field"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              minLength={8}
              required
            />
          </label>
          
          <div className="password-strength">
            <div className="strength-header">
              <span>Password strength</span>
              <span>{labels[strength] || 'Enter a password'}</span>
            </div>
            <div className="strength-bars">
              {[1, 2, 3, 4].map(num => (
                <span
                  key={num}
                  className={`bar ${num <= strength ? `strength-${strength}` : 'empty'}`}
                />
              ))}
            </div>
          </div>
          
          <label className="auth-label">
            Confirm password
            <input
              className="field"
              type="password"
              value={confirm}
              onChange={e => setConfirm(e.target.value)}
              placeholder="Re-enter your password"
              required
            />
          </label>
          
          {mismatch && <p className="error-text">Passwords do not match.</p>}
          
          <button
            onClick={register}
            className="primary-button submit-btn"
            disabled={loading || Boolean(mismatch)}
          >
            {loading ? 'Creating account…' : 'Create account'}
          </button>
        </div>

        <div className="auth-divider">
          <span className="divider-line" />
          Already have an account?
          <span className="divider-line" />
        </div>
        
        <Link to="/login" className="auth-secondary-btn">
          Log in
        </Link>
      </section>
    </main>
  );
}