import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { supabase, isSupabaseConfigured } from '../services/supabase';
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
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const strength = score(password);
  const mismatch = Boolean(confirm && confirm !== password);

  const register = async (e: React.FormEvent) => {
    e.preventDefault();
    if (mismatch) return;

    setLoading(true);
    setErrorMsg(null);
    setInfoMsg(null);
    const cleanName = name.trim() || 'Researcher';

    if (isSupabaseConfigured() && supabase) {
      try {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: {
              name: cleanName,
              role,
            },
          },
        });

        if (error) {
          setLoading(false);
          setErrorMsg(error.message);
          return;
        }

        if (data?.session) {
          setUser({
            id: data.user!.id,
            name: cleanName,
            username: cleanName.toLowerCase().replace(/\s+/g, ''),
            email: email.trim(),
            role,
            specialization: 'Ayurvedic Pharmaceutics',
            institution: 'VedaRAG Research Workspace',
          });
          navigate('/');
          return;
        } else {
          setLoading(false);
          setInfoMsg(
            'Account created! If email confirmation is enabled in your Supabase project, check your inbox or toggle OFF "Confirm email" in Supabase Authentication settings to log in immediately.'
          );
          return;
        }
      } catch (err) {
        setLoading(false);
        setErrorMsg(err instanceof Error ? err.message : 'Registration failed');
        return;
      }
    }

    setUser(user => ({
      ...user,
      name: cleanName,
      username: cleanName.toLowerCase().replace(/\s+/g, ''),
      email: email.trim() || user.email,
      role,
    }));
    navigate('/');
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

          {errorMsg && (
            <div className="auth-alert error" role="alert" style={{
              padding: '10px 14px',
              borderRadius: '8px',
              backgroundColor: 'rgba(239, 68, 68, 0.12)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              color: '#dc2626',
              fontSize: '13px',
              marginBottom: '14px',
              lineHeight: 1.4
            }}>
              {errorMsg}
            </div>
          )}

          {infoMsg && (
            <div className="auth-alert info" role="status" style={{
              padding: '10px 14px',
              borderRadius: '8px',
              backgroundColor: 'rgba(59, 130, 246, 0.12)',
              border: '1px solid rgba(59, 130, 246, 0.35)',
              color: '#2563eb',
              fontSize: '13px',
              marginBottom: '14px',
              lineHeight: 1.4
            }}>
              {infoMsg}
            </div>
          )}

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