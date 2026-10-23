import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { PalmLeafLogo } from '../components/Sidebar';
import { AuthShowcaseAside } from './LoginPage';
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
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('Ayurvedic Researcher');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [loading, setLoading] = useState(false);

  const strength = score(password);
  const mismatch = Boolean(confirm && confirm !== password);

  const register = (e: React.FormEvent) => {
    e.preventDefault();
    if (mismatch) return;

    setLoading(true);
    setTimeout(() => {
      const cleanName = name.trim() || 'Researcher';
      setUser(user => ({
        ...user,
        name: cleanName,
        username: cleanName.toLowerCase().replace(/\s+/g, ''),
        email: email.trim() || user.email,
        role,
      }));
      navigate('/');
    }, 380);
  };

  return (
    <main className="auth-split-shell">
      <AuthShowcaseAside />

      <section className="auth-form-panel">
        <Link to="/login" className="auth-mobile-brand">
          <PalmLeafLogo size={34} />
          <span>VedaRAG</span>
        </Link>

        <div className="auth-card register-card">
          <div className="auth-header-block">
            <p className="auth-tagline">❖ CREATE WORKSPACE ACCOUNT</p>
            <h1 className="auth-title">Create Researcher Account</h1>
            <p className="auth-subtitle">
              Set up your profile to save research queries and inspect RAG retrieval traces.
            </p>
          </div>

          <form onSubmit={register} className="auth-form">
            <div className="auth-grid-two">
              <label className="auth-label">
                <span>Full Name</span>
                <input
                  className="field"
                  value={name}
                  onChange={e => setName(e.target.value)}
                  placeholder="Your Name"
                  required
                />
              </label>

              <label className="auth-label">
                <span>Research Focus</span>
                <select
                  className="field"
                  value={role}
                  onChange={e => setRole(e.target.value)}
                >
                  <option value="Ayurvedic Researcher">Ayurvedic Researcher</option>
                  <option value="Pharmaceutical Scientist">Pharmaceutical Scientist</option>
                  <option value="Clinical Practitioner">Clinical Practitioner</option>
                  <option value="Data & NLP Engineer">Data &amp; NLP Engineer</option>
                </select>
              </label>
            </div>

            <label className="auth-label">
              <span>Email Address</span>
              <input
                className="field"
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="researcher@vedarag.org"
                required
              />
            </label>

            <div className="auth-grid-two">
              <label className="auth-label">
                <span>Password</span>
                <input
                  className="field"
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="Min. 8 characters"
                  minLength={8}
                  required
                />
              </label>

              <label className="auth-label">
                <span>Confirm Password</span>
                <input
                  className="field"
                  type="password"
                  value={confirm}
                  onChange={e => setConfirm(e.target.value)}
                  placeholder="Re-enter password"
                  required
                />
              </label>
            </div>

            <div className="password-strength">
              <div className="strength-header">
                <span>Password strength</span>
                <span className="strength-label-val">{labels[strength] || 'Enter a password'}</span>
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

            {mismatch && <p className="error-text">Passwords do not match.</p>}

            <button
              type="submit"
              className="primary-button submit-btn"
              disabled={loading || mismatch}
            >
              {loading ? 'Creating Account…' : 'Complete Registration'}
            </button>
          </form>

          <div className="auth-divider">
            <span className="divider-line" />
            <span>Already registered?</span>
            <span className="divider-line" />
          </div>

          <Link to="/login" className="auth-secondary-btn">
            Sign in to existing account
          </Link>
        </div>
      </section>
    </main>
  );
}