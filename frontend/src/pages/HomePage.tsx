import { useState, useEffect, useMemo } from 'react';
import {
  PanelLeft,
  Search,
  Download,
  Sparkles,
  ScrollText,
  X,
  BookOpen,
} from 'lucide-react';
import Sidebar from '../components/Sidebar';
import ChatWindow from '../components/ChatWindow';
import PromptInput from '../components/PromptInput';
import { useApp } from '../context/AppContext';
import './HomePage.css';

function ThemeIcon({ isMidnight }: { isMidnight: boolean }) {
  if (isMidnight) {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
      </svg>
    );
  }
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
    </svg>
  );
}

const QUICK_PALETTE_QUERIES = [
  'Why are Ghritas (medicated clarified butters) utilized to transport lipophilic active compounds across the blood-brain barrier?',
  'How does self-fermentation in Asava and Arishta improve bioavailability, palatability, and shelf life?',
  'How does Ayurveda incorporate targeted drug delivery concepts through Anupana and formulation design?',
  'What is the pharmaceutical role of sugar and jaggery in Avaleha semi-solid Ayurvedic formulations?',
];

/**
 * Calculates user-visible message count (each user query + bot response exchange counts as 1 message).
 */
function getChatMessageCount(messages?: { role?: string }[]): number {
  if (!messages || messages.length === 0) return 0;
  const userCount = messages.filter(m => m.role === 'user').length;
  return userCount > 0 ? userCount : Math.ceil(messages.length / 2);
}

export default function HomePage() {
  const [sidebarOpen, setSidebarOpen] = useState(() => {
    return typeof window !== 'undefined' ? window.innerWidth >= 768 : true;
  });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState('');

  const {
    sendMessage,
    activeChat,
    recentChats,
    setActiveChatId,
    startNewChat,
    settings,
    updateSettings,
    exportSingleChat,
  } = useApp();

  // Global Cmd+K / Ctrl+K shortcut for Command Palette
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen(prev => !prev);
      } else if (e.key === 'Escape' && paletteOpen) {
        setPaletteOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [paletteOpen]);

  const matchingChats = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase();
    if (!q) return recentChats.slice(0, 5);
    return recentChats.filter(
      c =>
        c.title.toLowerCase().includes(q) ||
        c.messages.some(m => m.content.toLowerCase().includes(q))
    );
  }, [recentChats, paletteQuery]);

  const matchingSampleQueries = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase();
    if (!q) return QUICK_PALETTE_QUERIES;
    return QUICK_PALETTE_QUERIES.filter(item => item.toLowerCase().includes(q));
  }, [paletteQuery]);

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      const q = paletteQuery.trim();
      if (q) {
        e.preventDefault();
        setPaletteOpen(false);
        setPaletteQuery('');
        startNewChat();
        setTimeout(() => sendMessage(q), 30);
      } else if (matchingChats.length > 0) {
        e.preventDefault();
        setActiveChatId(matchingChats[0].id);
        setPaletteOpen(false);
        setPaletteQuery('');
      }
    } else if (e.key === 'Escape') {
      e.preventDefault();
      setPaletteOpen(false);
      setPaletteQuery('');
    }
  };

  const isMidnight = settings.theme === 'midnight';
  const hasMessages = activeChat.messages && activeChat.messages.length > 0;
  const activeMessageCount = useMemo(() => {
    return getChatMessageCount(activeChat.messages);
  }, [activeChat.messages]);

  return (
    <div className="home-layout">
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(prev => !prev)}
        onClose={() => setSidebarOpen(false)}
      />

      <main className="main-content">
        {/* Top Workspace Bar */}
        <header className="workspace-header">
          <div className="workspace-header-left">
            {!sidebarOpen && (
              <button
                onClick={() => setSidebarOpen(true)}
                className="sidebar-toggle-btn"
                title="Open conversations sidebar"
                aria-label="Open conversations sidebar"
                type="button"
              >
                <PanelLeft size={15} />
                <span className="toggle-btn-label">History</span>
              </button>
            )}

            <div className="header-folio-breadcrumb">
              <ScrollText size={14} className="breadcrumb-icon" />
              <span className="breadcrumb-title">
                {hasMessages ? activeChat.title : 'VedaRAG Research Workspace'}
              </span>
              {hasMessages && (
                <span className="breadcrumb-count">
                  {activeMessageCount} {activeMessageCount === 1 ? 'message' : 'messages'}
                </span>
              )}
            </div>
          </div>

          <div className="workspace-header-right">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="header-tool-btn search-trigger"
              title="Quick Search & Command Palette (Ctrl+K)"
            >
              <Search size={14} />
              <span className="tool-btn-text">Search</span>
              <kbd className="header-kbd">⌘K</kbd>
            </button>

            {hasMessages && (
              <button
                type="button"
                onClick={() => exportSingleChat()}
                className="header-tool-btn"
                title="Export conversation as Markdown (.md)"
              >
                <Download size={14} />
                <span className="tool-btn-text">Export</span>
              </button>
            )}

            <button
              type="button"
              onClick={() =>
                updateSettings({ theme: isMidnight ? 'parchment' : 'midnight' })
              }
              className="header-tool-btn theme-toggle"
              title={isMidnight ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label="Toggle color theme"
            >
              <ThemeIcon isMidnight={isMidnight} />
              <span className="tool-btn-text">
                {isMidnight ? 'Light' : 'Dark'}
              </span>
            </button>
          </div>
        </header>

        {/* Scroll Container for Messages */}
        <div className="chat-scroll-area">
          <ChatWindow />
        </div>

        {/* Floating Composer Dock */}
        <div className="prompt-dock-container">
          <PromptInput onSend={sendMessage} />
        </div>

        {/* Command Palette (⌘K) */}
        {paletteOpen && (
          <div
            className="command-palette-backdrop"
            onClick={() => {
              setPaletteOpen(false);
              setPaletteQuery('');
            }}
            role="dialog"
            aria-modal="true"
            aria-label="Command Palette"
          >
            <div
              className="command-palette-modal"
              onClick={e => e.stopPropagation()}
            >
              <div className="palette-search-top">
                <Search size={17} className="palette-search-icon" />
                <input
                  type="text"
                  value={paletteQuery}
                  onChange={e => setPaletteQuery(e.target.value)}
                  onKeyDown={handleInputKeyDown}
                  placeholder="Search saved conversations or type a new research query..."
                  className="palette-search-input"
                  autoFocus
                />
                {paletteQuery && (
                  <button
                    type="button"
                    onClick={() => setPaletteQuery('')}
                    className="palette-close-btn"
                    title="Clear search input"
                    aria-label="Clear search input"
                  >
                    <X size={14} />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setPaletteOpen(false);
                    setPaletteQuery('');
                  }}
                  className="palette-close-btn"
                  title="Close command palette (Esc)"
                  aria-label="Close command palette"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="palette-body">
                {paletteQuery.trim() && (
                  <div className="palette-section">
                    <span className="palette-section-label">Run New RAG Query</span>
                    <button
                      type="button"
                      className="palette-item-btn highlight"
                      onClick={() => {
                        const q = paletteQuery.trim();
                        setPaletteOpen(false);
                        setPaletteQuery('');
                        startNewChat();
                        setTimeout(() => sendMessage(q), 30);
                      }}
                    >
                      <Sparkles size={15} className="palette-item-icon" />
                      <span className="palette-item-title">
                        Ask VedaRAG: &ldquo;{paletteQuery.trim()}&rdquo;
                      </span>
                    </button>
                  </div>
                )}

                <div className="palette-section">
                  <span className="palette-section-label">
                    {paletteQuery.trim() ? 'Matching Conversations' : 'Recent Conversations'}
                  </span>
                  {matchingChats.length > 0 ? (
                    matchingChats.map(chat => {
                      const count = getChatMessageCount(chat.messages);
                      return (
                        <button
                          key={chat.id}
                          type="button"
                          className="palette-item-btn"
                          title={chat.title}
                          onClick={() => {
                            setActiveChatId(chat.id);
                            setPaletteOpen(false);
                            setPaletteQuery('');
                          }}
                        >
                          <ScrollText size={15} className="palette-item-icon" />
                          <span className="palette-item-title">{chat.title}</span>
                          <span className="palette-item-meta">
                            {count} {count === 1 ? 'msg' : 'msgs'}
                          </span>
                        </button>
                      );
                    })
                  ) : (
                    <div className="palette-empty">No matching conversations found.</div>
                  )}
                </div>

                {matchingSampleQueries.length > 0 && (
                  <div className="palette-section">
                    <span className="palette-section-label">Sample Research Queries</span>
                    {matchingSampleQueries.map((q, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="palette-item-btn"
                        title={q}
                        onClick={() => {
                          setPaletteOpen(false);
                          setPaletteQuery('');
                          startNewChat();
                          setTimeout(() => sendMessage(q), 30);
                        }}
                      >
                        <BookOpen size={14} className="palette-item-icon" />
                        <span className="palette-item-title">{q}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}