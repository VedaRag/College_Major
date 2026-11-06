import { useState, useEffect, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  UserRound,
  Settings,
  CircleHelp,
  X,
  Check,
  Search,
  ChevronDown,
  Download,
  Trash2,
  BookOpen,
  Sparkles,
  Keyboard,
  ShieldCheck,
  AlertTriangle,
  RotateCcw,
  RefreshCw,
} from 'lucide-react';
import { useApp, DEFAULT_USER } from '../context/AppContext';
import { DEFAULT_API_BASE_URL } from '../config';
import { AppSettings, User } from '../types';
import './UserAccountModal.css';

interface UserAccountModalProps {
  isOpen: boolean;
  initialTab?: 'profile' | 'settings' | 'help';
  onClose: () => void;
}

interface FAQItem {
  id: string;
  category: 'api' | 'retrieval' | 'usage' | 'shortcuts';
  question: string;
  subtitle: string;
  answer: string;
}

const FAQS: FAQItem[] = [
  {
    id: 'api-1',
    category: 'api',
    question: 'How does VedaRAG communicate with the backend RAG server?',
    subtitle: 'API Integration',
    answer:
      `Every query sends a POST request to /api/chat on your configured backend server (default ${DEFAULT_API_BASE_URL}) with {"query": "...", "top_k": 5, "verbose": false, "language": "english"}. You can also verify server connectivity at any time via GET /health.`,
  },
  {
    id: 'api-2',
    category: 'retrieval',
    question: 'Why does the system sometimes return an "Abstained" status?',
    subtitle: 'CRAG Grounding Verification',
    answer:
      'VedaRAG uses Corrective Retrieval-Augmented Generation (CRAG) to evaluate whether the retrieved passages fully cover every aspect of your question. If the reranker finds high-scoring passages but detects incomplete evidence coverage, the API sets status to "abstained" rather than hallucinating an unsupported answer, while still displaying all retrieved source passages and the CRAG diagnostic reason.',
  },
  {
    id: 'api-3',
    category: 'retrieval',
    question: 'What do Top-K and Verbose Trace control?',
    subtitle: 'Query Parameters',
    answer:
      '• Top-K (top_k): Controls how many top-ranked passages are returned from the hybrid dense vector + BM25 search and cross-encoder reranker (3, 5, 8, or 10).\n• Verbose Trace (verbose): Requests detailed pipeline diagnostics and automatically expands the RAG Pipeline Trace panel showing query expansion variants, collection routing, noise filtering, CRAG scores, and stage-by-stage latency in milliseconds.',
  },
  {
    id: 'usage-1',
    category: 'usage',
    question: 'How do I pin, search, rename, or export conversations?',
    subtitle: 'Workspace Organization',
    answer:
      'Your research conversations are listed in the left sidebar. Hover over any conversation to pin it to the top, rename it, or delete it. You can filter conversations using the sidebar search bar, press Cmd+K / Ctrl+K to open the Command Palette, or click Export in the top header to download a Markdown (.md) transcript.',
  },
  {
    id: 'shortcuts-1',
    category: 'shortcuts',
    question: 'What keyboard shortcuts are available?',
    subtitle: 'Quick Navigation',
    answer:
      '• Cmd/Ctrl + K: Open Command & Search Palette\n• Enter: Send query to /api/chat\n• Shift + Enter: Insert a new line in the query box\n• Esc: Close active modal or command palette\n• Double-Click Sidebar Border: Reset sidebar width to 276px.',
  },
];

export default function UserAccountModal({
  isOpen,
  initialTab = 'profile',
  onClose,
}: UserAccountModalProps) {
  const {
    user,
    updateUserProfile,
    resetUserProfile,
    settings,
    updateSettings,
    resetSettings,
    chats,
    clearAllChats,
    exportChatsData,
    apiHealth,
    apiLatencyMs,
    apiHealthError,
    refreshApiHealth,
  } = useApp();

  const [activeTab, setActiveTab] = useState<'profile' | 'settings' | 'help'>(initialTab);
  const [profileForm, setProfileForm] = useState<User>({ ...user });
  const [saveStatus, setSaveStatus] = useState<'saved' | 'saving'>('saved');
  const [statusMessage, setStatusMessage] = useState<string>('Autosaved to device');
  const isFirstRender = useRef(true);
  const [confirmClear, setConfirmClear] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [expandedFaqId, setExpandedFaqId] = useState<string | null>('api-1');

  useEffect(() => {
    if (isOpen) {
      setActiveTab(initialTab);
      setProfileForm({ ...user });
      setConfirmClear(false);
      setSaveStatus('saved');
      setStatusMessage('Autosaved to device');
      isFirstRender.current = true;
    }
  }, [isOpen, initialTab, user]);

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }

    setSaveStatus('saving');
    setStatusMessage('Saving changes...');

    const timer = setTimeout(() => {
      updateUserProfile(profileForm);
      setSaveStatus('saved');
      setStatusMessage('Profile autosaved');
    }, 360);

    return () => clearTimeout(timer);
  }, [profileForm, updateUserProfile]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  const totalUserInquiries = useMemo(() => {
    return chats.reduce((acc, chat) => {
      return acc + (chat.messages ? chat.messages.filter(m => m.role === 'user').length : 0);
    }, 0);
  }, [chats]);

  const filteredFaqs = useMemo(() => {
    return FAQS.filter(faq => {
      const matchesCategory = selectedCategory === 'all' || faq.category === selectedCategory;
      const q = searchQuery.toLowerCase().trim();
      const matchesSearch =
        !q ||
        faq.question.toLowerCase().includes(q) ||
        faq.answer.toLowerCase().includes(q) ||
        faq.subtitle.toLowerCase().includes(q);
      return matchesCategory && matchesSearch;
    });
  }, [searchQuery, selectedCategory]);

  const handleSettingChange = (patch: Partial<AppSettings>) => {
    updateSettings(patch);
    setSaveStatus('saved');
    setStatusMessage('Settings autosaved');
  };

  const handleResetSettings = () => {
    resetSettings();
    setSaveStatus('saved');
    setStatusMessage('Settings restored to defaults');
  };

  const handleResetProfile = () => {
    resetUserProfile();
    setProfileForm({ ...DEFAULT_USER });
    setSaveStatus('saved');
    setStatusMessage('Profile restored to defaults');
  };

  const handleClearHistory = async () => {
    await clearAllChats();
    setConfirmClear(false);
    setSaveStatus('saved');
    setStatusMessage('Conversation history cleared');
  };

  if (!isOpen) return null;

  return createPortal(
    <div className="account-modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="account-modal-container" onClick={e => e.stopPropagation()}>
        <header className="account-modal-header">
          <div className="modal-header-ornament-row">
            <span className="modal-glyph">❖</span>
            <span className="modal-sanskrit-tag">VEDARAG WORKSPACE CONFIGURATION</span>
            <span className="modal-glyph">❖</span>
          </div>

          <div className="modal-title-row">
            <div className="modal-title-text">
              <h2 className="modal-heading">
                {activeTab === 'profile' && 'Researcher Profile'}
                {activeTab === 'settings' && 'API & Workspace Settings'}
                {activeTab === 'help' && 'Help & Documentation'}
              </h2>
              <p className="modal-subheading">
                {activeTab === 'profile' &&
                  'Manage your researcher profile and workspace identity.'}
                {activeTab === 'settings' &&
                  'Configure RAG API parameters (top_k, verbose, endpoint URL), theme, and typography.'}
                {activeTab === 'help' &&
                  'Learn about the RAG API contract, CRAG verification, and keyboard shortcuts.'}
              </p>
            </div>

            <button
              onClick={onClose}
              className="modal-close-btn"
              title="Close modal (Esc)"
              aria-label="Close modal"
              type="button"
            >
              <X size={18} />
            </button>
          </div>

          <nav className="account-modal-tabs" aria-label="Account Tabs">
            <button
              onClick={() => setActiveTab('profile')}
              className={`modal-tab-btn ${activeTab === 'profile' ? 'active' : ''}`}
              type="button"
            >
              <UserRound size={15} />
              <span>Profile</span>
            </button>

            <button
              onClick={() => setActiveTab('settings')}
              className={`modal-tab-btn ${activeTab === 'settings' ? 'active' : ''}`}
              type="button"
            >
              <Settings size={15} />
              <span>API &amp; Settings</span>
            </button>

            <button
              onClick={() => setActiveTab('help')}
              className={`modal-tab-btn ${activeTab === 'help' ? 'active' : ''}`}
              type="button"
            >
              <CircleHelp size={15} />
              <span>Help &amp; FAQs</span>
            </button>
          </nav>
        </header>

        <div className="account-modal-body">
          {activeTab === 'profile' && (
            <div className="tab-pane-content">
              <div className="scholar-hero-card">
                <div className="scholar-avatar-frame">
                  <span className="scholar-avatar-initial">
                    {(profileForm.name || 'Y').slice(0, 1).toUpperCase()}
                  </span>
                  <span className="scholar-badge-seal" title="Verified Researcher">
                    🌿
                  </span>
                </div>

                <div className="scholar-hero-info">
                  <div className="scholar-hero-name-row">
                    <h3 className="scholar-hero-name">{profileForm.name || 'Yash'}</h3>
                    <span className="scholar-hero-badge">Researcher</span>
                  </div>
                  <div className="scholar-hero-email">
                    {profileForm.email || 'yash@vedarag.local'}
                  </div>
                  <div className="scholar-hero-role">
                    {profileForm.role || 'Ayurvedic Researcher'}
                  </div>
                </div>

                <div className="scholar-stats-cluster">
                  <div className="stat-pill">
                    <span className="stat-num">{chats.length}</span>
                    <span className="stat-label">Chats</span>
                  </div>
                  <div className="stat-pill">
                    <span className="stat-num">{totalUserInquiries}</span>
                    <span className="stat-label">Queries</span>
                  </div>
                </div>
              </div>

              <div className="modal-form">
                <div className="form-grid-2">
                  <div className="form-field">
                    <label className="field-label" htmlFor="scholar-name">
                      Full Name
                    </label>
                    <input
                      id="scholar-name"
                      type="text"
                      className="text-input"
                      value={profileForm.name}
                      onChange={e => setProfileForm({ ...profileForm, name: e.target.value })}
                      placeholder="e.g. Yash"
                    />
                  </div>

                  <div className="form-field">
                    <label className="field-label" htmlFor="scholar-username">
                      Username
                    </label>
                    <div className="input-with-prefix">
                      <span className="input-prefix">@</span>
                      <input
                        id="scholar-username"
                        type="text"
                        className="text-input prefix-input"
                        value={profileForm.username || ''}
                        onChange={e => setProfileForm({ ...profileForm, username: e.target.value })}
                        placeholder="yash"
                      />
                    </div>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-field">
                    <label className="field-label" htmlFor="scholar-email">
                      Email Address
                    </label>
                    <input
                      id="scholar-email"
                      type="email"
                      className="text-input"
                      value={profileForm.email}
                      onChange={e => setProfileForm({ ...profileForm, email: e.target.value })}
                      placeholder="yash@vedarag.local"
                    />
                  </div>

                  <div className="form-field">
                    <label className="field-label" htmlFor="scholar-role">
                      Role / Title
                    </label>
                    <input
                      id="scholar-role"
                      type="text"
                      className="text-input"
                      value={profileForm.role || ''}
                      onChange={e => setProfileForm({ ...profileForm, role: e.target.value })}
                      placeholder="e.g. Ayurvedic Researcher"
                    />
                  </div>
                </div>

                <div className="form-footer-actions">
                  <div className={`autosave-status-badge ${saveStatus}`}>
                    <Check size={14} className="autosave-icon" />
                    <span>{statusMessage}</span>
                  </div>

                  <button
                    type="button"
                    onClick={handleResetProfile}
                    className="reset-action-btn"
                    title="Restore default profile"
                  >
                    <RotateCcw size={14} />
                    <span>Reset Profile</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'settings' && (
            <div className="tab-pane-content">
              <div className="modal-form">
                <div className="settings-section">
                  <div className="section-title-row">
                    <Sparkles size={16} className="section-icon" />
                    <h4 className="section-heading">Backend API &amp; Retrieval Parameters</h4>
                  </div>
                  <p className="section-desc">
                    Configure parameters sent directly to <code>POST /api/chat</code> and test server health via <code>GET /health</code>.
                  </p>

                  <div className="settings-options-grid">
                    {/* API Endpoint & Health Check */}
                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Backend Server URL</span>
                        <span className="setting-tag">
                          {apiHealth === 'online'
                            ? `Online (${apiLatencyMs ?? 0}ms)`
                            : apiHealth === 'checking'
                            ? 'Checking...'
                            : 'Offline'}
                        </span>
                      </div>
                      <p className="setting-description">
                        Base URL for <code>POST /api/chat</code> and <code>GET /health</code> (default: <code>{DEFAULT_API_BASE_URL}</code>).
                      </p>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                        <input
                          type="text"
                          className="text-input"
                          value={settings.apiBaseUrl}
                          onChange={e => handleSettingChange({ apiBaseUrl: e.target.value })}
                          placeholder={DEFAULT_API_BASE_URL}
                        />
                        <button
                          type="button"
                          onClick={refreshApiHealth}
                          className="reset-action-btn"
                          style={{ flexShrink: 0 }}
                        >
                          <RefreshCw size={14} />
                          <span>Test /health</span>
                        </button>
                      </div>
                      {apiHealthError && apiHealth === 'offline' && (
                        <p
                          style={{
                            margin: '8px 0 0',
                            fontSize: '12px',
                            color: 'var(--status-danger)',
                          }}
                        >
                          Health check notice: {apiHealthError}
                        </p>
                      )}
                    </div>

                    {/* Top-K Setting */}
                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Retrieved Passages Count (top_k)</span>
                        <span className="setting-tag">API Param</span>
                      </div>
                      <p className="setting-description">
                        Number of top-scored chunks requested in the <code>POST /api/chat</code> payload.
                      </p>
                      <div className="choice-pills-row">
                        {[3, 5, 8, 10].map(k => (
                          <label
                            key={k}
                            className={`choice-pill ${settings.topK === k ? 'selected' : ''}`}
                          >
                            <input
                              type="radio"
                              name="topK"
                              value={k}
                              checked={settings.topK === k}
                              onChange={() => handleSettingChange({ topK: k })}
                            />
                            <span>Top {k} Chunks</span>
                          </label>
                        ))}
                      </div>
                    </div>

                    {/* Verbose Trace Setting */}
                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Verbose Pipeline Trace (verbose)</span>
                        <span className="setting-tag">API Param</span>
                      </div>
                      <p className="setting-description">
                        Send <code>&quot;verbose&quot;: true</code> in <code>POST /api/chat</code> and automatically expand the RAG trace panel on responses.
                      </p>
                      <label className="toggle-switch-label">
                        <input
                          type="checkbox"
                          className="toggle-checkbox"
                          checked={settings.verbose}
                          onChange={e => handleSettingChange({ verbose: e.target.checked })}
                        />
                        <span className="toggle-switch-slider" />
                        <span className="toggle-text">
                          {settings.verbose ? 'Verbose trace enabled (true)' : 'Standard mode (false)'}
                        </span>
                      </label>
                    </div>
                  </div>
                </div>

                <div className="settings-section">
                  <div className="section-title-row">
                    <BookOpen size={16} className="section-icon" />
                    <h4 className="section-heading">Appearance &amp; Reading Preferences</h4>
                  </div>
                  <p className="section-desc">
                    Customize color theme, reading font size, and scroll behavior.
                  </p>

                  <div className="settings-options-grid">
                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Color Theme</span>
                        <span className="setting-tag">UI</span>
                      </div>
                      <p className="setting-description">
                        Switch between warm parchment light mode and dark mode.
                      </p>
                      <div className="choice-pills-row">
                        <label
                          className={`choice-pill ${
                            (settings.theme || 'parchment') === 'parchment' ? 'selected' : ''
                          }`}
                        >
                          <input
                            type="radio"
                            name="theme"
                            value="parchment"
                            checked={(settings.theme || 'parchment') === 'parchment'}
                            onChange={() => handleSettingChange({ theme: 'parchment' })}
                          />
                          <span>Light (Parchment)</span>
                        </label>
                        <label
                          className={`choice-pill ${settings.theme === 'midnight' ? 'selected' : ''}`}
                        >
                          <input
                            type="radio"
                            name="theme"
                            value="midnight"
                            checked={settings.theme === 'midnight'}
                            onChange={() => handleSettingChange({ theme: 'midnight' })}
                          />
                          <span>Dark (Midnight)</span>
                        </label>
                      </div>
                    </div>

                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Reading Font Size</span>
                        <span className="setting-tag">UI</span>
                      </div>
                      <p className="setting-description">
                        Adjust text scale for reading retrieved passages and responses.
                      </p>
                      <div className="choice-pills-row">
                        <label
                          className={`choice-pill ${
                            settings.fontSize === 'standard' ? 'selected' : ''
                          }`}
                        >
                          <input
                            type="radio"
                            name="fontSize"
                            value="standard"
                            checked={settings.fontSize === 'standard'}
                            onChange={() => handleSettingChange({ fontSize: 'standard' })}
                          />
                          <span>Standard (15px)</span>
                        </label>
                        <label
                          className={`choice-pill ${
                            settings.fontSize === 'scholarly-large' ? 'selected' : ''
                          }`}
                        >
                          <input
                            type="radio"
                            name="fontSize"
                            value="scholarly-large"
                            checked={settings.fontSize === 'scholarly-large'}
                            onChange={() => handleSettingChange({ fontSize: 'scholarly-large' })}
                          />
                          <span>Large (17px)</span>
                        </label>
                      </div>
                    </div>

                    <div className="setting-card">
                      <div className="setting-card-header">
                        <span className="setting-title">Auto-Scroll on Response</span>
                        <span className="setting-tag">UI</span>
                      </div>
                      <p className="setting-description">
                        Automatically scroll to the latest message when a response arrives.
                      </p>
                      <label className="toggle-switch-label">
                        <input
                          type="checkbox"
                          className="toggle-checkbox"
                          checked={settings.autoScroll}
                          onChange={e => handleSettingChange({ autoScroll: e.target.checked })}
                        />
                        <span className="toggle-switch-slider" />
                        <span className="toggle-text">
                          {settings.autoScroll ? 'Auto-scroll enabled' : 'Manual scroll only'}
                        </span>
                      </label>
                    </div>
                  </div>
                </div>

                <div className="settings-section">
                  <div className="section-title-row">
                    <ShieldCheck size={16} className="section-icon" />
                    <h4 className="section-heading">Conversation Data &amp; Export</h4>
                  </div>
                  <p className="section-desc">
                    Export all saved conversations as JSON or clear local history.
                  </p>

                  <div className="data-actions-row">
                    <button
                      type="button"
                      onClick={exportChatsData}
                      className="data-action-btn export-btn"
                    >
                      <Download size={15} />
                      <span>Export All Conversations (.json)</span>
                    </button>

                    {!confirmClear ? (
                      <button
                        type="button"
                        onClick={() => setConfirmClear(true)}
                        className="data-action-btn danger-btn"
                      >
                        <Trash2 size={15} />
                        <span>Clear All Conversations</span>
                      </button>
                    ) : (
                      <div className="confirm-delete-box">
                        <AlertTriangle size={16} className="alert-icon" />
                        <span>Delete all {chats.length} conversations? This cannot be undone.</span>
                        <button
                          type="button"
                          onClick={handleClearHistory}
                          className="confirm-btn danger"
                        >
                          Yes, Clear
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmClear(false)}
                          className="confirm-btn neutral"
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                <div className="form-footer-actions">
                  <div className="autosave-status-badge">
                    <Check size={14} className="autosave-icon" />
                    <span>{statusMessage}</span>
                  </div>

                  <button
                    type="button"
                    onClick={handleResetSettings}
                    className="reset-action-btn"
                    title="Restore all settings to defaults"
                  >
                    <RotateCcw size={14} />
                    <span>Reset Settings to Default</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'help' && (
            <div className="tab-pane-content">
              <div className="faq-search-wrapper">
                <Search size={16} className="search-icon" />
                <input
                  type="text"
                  className="faq-search-input"
                  placeholder="Search questions about /api/chat, CRAG abstention, top_k, or shortcuts..."
                  value={searchQuery}
                  onChange={e => setSearchQuery(e.target.value)}
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery('')}
                    className="clear-search-btn"
                    title="Clear search"
                  >
                    <X size={14} />
                  </button>
                )}
              </div>

              <div className="faq-category-pills">
                {[
                  { id: 'all', label: 'All Topics' },
                  { id: 'api', label: 'API Integration' },
                  { id: 'retrieval', label: 'CRAG & Retrieval' },
                  { id: 'usage', label: 'Workspace Usage' },
                  { id: 'shortcuts', label: 'Shortcuts' },
                ].map(cat => (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => setSelectedCategory(cat.id)}
                    className={`category-pill ${selectedCategory === cat.id ? 'active' : ''}`}
                  >
                    <span>{cat.label}</span>
                  </button>
                ))}
              </div>

              <div className="faqs-accordion-list">
                {filteredFaqs.length === 0 ? (
                  <div className="faqs-empty-state">
                    <p className="empty-title">No matching help topics found</p>
                    <button
                      type="button"
                      onClick={() => {
                        setSearchQuery('');
                        setSelectedCategory('all');
                      }}
                      className="reset-search-btn"
                    >
                      Reset filters
                    </button>
                  </div>
                ) : (
                  filteredFaqs.map(faq => {
                    const isExpanded = expandedFaqId === faq.id;
                    return (
                      <article key={faq.id} className={`faq-card ${isExpanded ? 'expanded' : ''}`}>
                        <button
                          type="button"
                          className="faq-question-btn"
                          onClick={() => setExpandedFaqId(isExpanded ? null : faq.id)}
                          aria-expanded={isExpanded}
                        >
                          <div className="faq-question-titles">
                            <span className="faq-sanskrit-tag">{faq.subtitle}</span>
                            <h4 className="faq-question-text">{faq.question}</h4>
                          </div>
                          <span className={`faq-toggle-icon ${isExpanded ? 'rotated' : ''}`}>
                            <ChevronDown size={18} />
                          </span>
                        </button>

                        {isExpanded && (
                          <div className="faq-answer-panel">
                            <div className="faq-answer-divider" />
                            <div className="faq-answer-text">
                              {faq.answer.split('\n').map((paragraph, idx) => (
                                <p key={idx}>{paragraph}</p>
                              ))}
                            </div>
                          </div>
                        )}
                      </article>
                    );
                  })
                )}
              </div>

              <div className="shortcuts-cheat-card">
                <div className="cheat-header">
                  <Keyboard size={16} className="cheat-icon" />
                  <span className="cheat-title">Workspace Keyboard Shortcuts</span>
                </div>
                <div className="cheat-grid">
                  <div className="cheat-item">
                    <span className="key-combo">
                      <kbd className="key-cap">⌘/Ctrl</kbd> + <kbd className="key-cap">K</kbd>
                    </span>
                    <span className="key-desc">Open Command &amp; Search Palette</span>
                  </div>
                  <div className="cheat-item">
                    <kbd className="key-cap">Enter</kbd>
                    <span className="key-desc">Submit query to POST /api/chat</span>
                  </div>
                  <div className="cheat-item">
                    <span className="key-combo">
                      <kbd className="key-cap">Shift</kbd> + <kbd className="key-cap">Enter</kbd>
                    </span>
                    <span className="key-desc">New line in prompt input</span>
                  </div>
                  <div className="cheat-item">
                    <span className="key-cap-special">Drag Border</span>
                    <span className="key-desc">Resize sidebar (220px–480px)</span>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
