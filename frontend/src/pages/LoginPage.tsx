import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Sparkles, BookOpen, ShieldCheck } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { supabase, isSupabaseConfigured } from '../services/supabase';
import { PalmLeafLogo } from '../components/Sidebar';
import './Auth.css';

export function AuthShowcaseAside() {
  return (
    <aside className="auth-showcase-panel" aria-hidden="true">
      <div className="showcase-top-brand">
        <PalmLeafLogo size={40} />
        <div className="showcase-brand-text">
          <span className="showcase-brand-name">VedaRAG</span>
          <span className="showcase-brand-sub">Ayurvedic RAG Intelligence</span>
        </div>
      </div>

      <div className="showcase-center-content">
        <div className="showcase-invocation-pill">
          <span>❖ HYBRID VECTOR + BM25 + CRAG ENGINE ❖</span>
        </div>

        <h2 className="showcase-headline">
          Ayurvedic Literature &amp; Pharmaceutics, Grounded in Verifiable Retrieval.
        </h2>

        <p className="showcase-description">
          Query Ayurvedic dosage forms, novel drug delivery systems, and classical literature with hybrid dense + lexical search, cross-encoder reranking, and CRAG verification.
        </p>

        {/* Live Passage Preview Card */}
        <div className="showcase-shloka-card">
          <div className="showcase-shloka-header">
            <span className="showcase-shloka-source">
              <BookOpen size={13} />
              <span>Translational Ayurveda • Chapter 4, Page 38</span>
            </span>
            <span className="showcase-match-pill">94.9% Reranker Match</span>
          </div>
          <p className="showcase-verse-translation">
            &ldquo;Medicated oils and medicated ghee are novel dosage forms of Ayurveda to provide lipophilic compounds in convenient dosage forms. Products like Brahmi Ghrita are used to enhance memory by transporting active compounds across the blood-brain barrier.&rdquo;
          </p>
        </div>

        <div className="showcase-corpus-badges">
          <span className="showcase-corpus-chip">Hybrid Vector Search</span>
          <span className="showcase-corpus-chip">BM25 + RRF Fusion</span>
          <span className="showcase-corpus-chip">Cross-Encoder Reranker</span>
          <span className="showcase-corpus-chip">CRAG Verification</span>
        </div>
      </div>

      <div className="showcase-footer-meta">
        <ShieldCheck size={14} className="showcase-footer-icon" />
        <span>Connected to live RAG API (POST /api/chat &amp; GET /health)</span>
      </div>
    </aside>
  );
}

export default function LoginPage() {
  const navigate = useNavigate();
  const { setUser } = useApp();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);

    if (isSupabaseConfigured() && supabase) {
      try {
        const { data, error } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });

        if (error) {
          setLoading(false);
          setErrorMsg(error.message);
          return;
        }

        if (data?.user) {
          setUser({
            id: data.user.id,
            name: data.user.user_metadata?.name || data.user.email?.split('@')[0] || 'Researcher',
            username: data.user.user_metadata?.username || data.user.email?.split('@')[0] || 'researcher',
            email: data.user.email || email.trim(),
            role: data.user.user_metadata?.role || 'Ayurvedic Researcher',
            specialization: data.user.user_metadata?.specialization || 'Ayurvedic Pharmaceutics',
            institution: data.user.user_metadata?.institution || 'VedaRAG Research Workspace',
          });
          navigate('/');
          return;
        }
      } catch (err) {
        setLoading(false);
        setErrorMsg(err instanceof Error ? err.message : 'Login failed');
        return;
      }
    }

    const cleanName = email.trim() ? email.trim().split('@')[0] : 'Yash';
    setUser(user => ({
      ...user,
      name: cleanName.charAt(0).toUpperCase() + cleanName.slice(1),
      username: cleanName.toLowerCase(),
      email: email.trim() || user.email,
    }));
    navigate('/');
  };

  const handleGuestScholar = () => {
    setLoading(true);
    setErrorMsg(null);
    setUser(user => ({
      ...user,
      name: 'Yash',
      username: 'yash',
      email: 'yash@vedarag.local',
      role: 'Ayurvedic Researcher',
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

        <div className="auth-card">
          <div className="auth-header-block">
            <p className="auth-tagline">❖ RESEARCH WORKSPACE ACCESS</p>
            <h1 className="auth-title">Sign in to VedaRAG</h1>
            <p className="auth-subtitle">
              Access your Ayurvedic RAG workspace, retrieved passages, and pipeline diagnostics.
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

          <form onSubmit={handleLogin} className="auth-form">
            <label className="auth-label">
              <span>Username or Email</span>
              <input
                className="field"
                value={email}
                onChange={e => setEmail(e.target.value)}
                type="text"
                placeholder="yash@vedarag.org"
                required
              />
            </label>

            <label className="auth-label">
              <span>Password</span>
              <div className="password-field-wrapper">
                <input
                  className="field password-input"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(prev => !prev)}
                  className="password-toggle-btn"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </label>

            <button type="submit" className="primary-button submit-btn" disabled={loading}>
              {loading ? 'Signing in…' : 'Sign In'}
            </button>

            <button
              type="button"
              onClick={handleGuestScholar}
              className="guest-scholar-btn"
              disabled={loading}
            >
              <Sparkles size={14} className="guest-sparkle" />
              <span>Instant Access • Continue as Guest Researcher</span>
            </button>
          </form>

          <div className="auth-divider">
            <span className="divider-line" />
            <span>New to VedaRAG?</span>
            <span className="divider-line" />
          </div>

          <Link to="/register" className="auth-secondary-btn">
            Create Researcher Account
          </Link>
        </div>
      </section>
    </main>
  );
}