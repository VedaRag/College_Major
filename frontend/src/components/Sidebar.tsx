import React, { useState, useCallback, useEffect, useRef, useMemo, memo } from 'react';
import {
  ChevronLeft,
  Pencil,
  Trash2,
  Check,
  X,
  Scroll,
  Plus,
  Search,
  Activity,
  RefreshCw,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import AccountMenu from './AccountMenu';
import { Chat } from '../types';
import './Sidebar.css';

interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  onClose: () => void;
}

interface ChatItemProps {
  chat: Chat;
  active: boolean;
  sidebarWidth: number;
  onSelect: (id: string) => void;
  onRename: (id: string, newTitle: string) => void;
  onTogglePin: (id: string) => void;
  onDelete: (id: string) => void;
}

export function PalmLeafLogo({ size = 36 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="palm-leaf-logo-svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="vedaSealGrad" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#26422F" />
          <stop offset="100%" stopColor="#142419" />
        </linearGradient>
        <linearGradient id="vedaCopperGrad" x1="6" y1="6" x2="30" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#DF9B6D" />
          <stop offset="100%" stopColor="#A96F4C" />
        </linearGradient>
      </defs>
      <rect width="36" height="36" rx="10" fill="url(#vedaSealGrad)" stroke="url(#vedaCopperGrad)" strokeWidth="1.3" />
      <circle cx="18" cy="18" r="13.5" stroke="#B6B98A" strokeOpacity="0.22" strokeWidth="0.7" strokeDasharray="2 2" />
      <rect
        x="6.5"
        y="12"
        width="23"
        height="8"
        rx="2.2"
        fill="#F5EFE0"
        stroke="#C89065"
        strokeWidth="0.9"
      />
      <line x1="9.5" y1="14.6" x2="26.5" y2="14.6" stroke="#304B38" strokeWidth="0.9" strokeLinecap="round" />
      <line x1="9.5" y1="17.4" x2="23.5" y2="17.4" stroke="#304B38" strokeWidth="0.9" strokeLinecap="round" />
      <circle cx="18" cy="16" r="1.2" fill="#B06D44" />
      <path
        d="M18 29.5C18 29.5 11.8 25.2 11.8 18.2C11.8 13 18 7 18 7C18 7 24.2 13 24.2 18.2C24.2 25.2 18 29.5 18 29.5Z"
        fill="#4A6B46"
        fillOpacity="0.9"
        stroke="url(#vedaCopperGrad)"
        strokeWidth="1.2"
      />
      <path d="M18 8.5V28" stroke="#F6F1E4" strokeWidth="1" strokeLinecap="round" />
      <path d="M18 13.8L14.8 16.8" stroke="#F6F1E4" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.85" />
      <path d="M18 14.8L21.2 17.8" stroke="#F6F1E4" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.85" />
      <path d="M18 18.8L14.3 22.3" stroke="#F6F1E4" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.85" />
      <path d="M18 19.8L21.7 23.3" stroke="#F6F1E4" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.85" />
    </svg>
  );
}

function PinIcon({ filled }: { filled?: boolean }) {
  return (
    <svg width="12.5" height="12.5" viewBox="0 0 24 24" fill={filled ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 17v5" />
      <path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z" />
    </svg>
  );
}

function formatFolioTitle(title: string, sidebarWidth = 272): string {
  if (!title) return '';
  const clean = title.trim();
  const availablePx = Math.max(76, sidebarWidth - 122);
  const maxChars = Math.max(12, Math.floor(availablePx / 7.8));

  if (clean.length <= maxChars) {
    return clean;
  }

  const sliced = clean.slice(0, maxChars);
  const lastSpace = sliced.lastIndexOf(' ');
  const base = lastSpace >= maxChars - 6 && lastSpace > 6 ? sliced.slice(0, lastSpace) : sliced;
  return base.trim() + '…';
}

const ChatItem = memo(function ChatItem({
  chat,
  active,
  sidebarWidth,
  onSelect,
  onRename,
  onTogglePin,
  onDelete,
}: ChatItemProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [editTitle, setEditTitle] = useState(chat.title);
  const displayTitle = formatFolioTitle(chat.title, sidebarWidth);

  const handleSaveRename = (e: React.MouseEvent | React.KeyboardEvent) => {
    e.stopPropagation();
    if (editTitle.trim() && editTitle.trim() !== chat.title) {
      onRename(chat.id, editTitle.trim());
    }
    setIsEditing(false);
  };

  const handleCancelRename = (e: React.MouseEvent | React.KeyboardEvent) => {
    e.stopPropagation();
    setEditTitle(chat.title);
    setIsEditing(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      handleSaveRename(e);
    } else if (e.key === 'Escape') {
      handleCancelRename(e);
    }
  };

  return (
    <div className={`chat-item-wrapper ${active ? 'active' : ''}`}>
      {isEditing ? (
        <div className="chat-item-edit-mode" onClick={e => e.stopPropagation()}>
          <input
            type="text"
            className="chat-edit-input"
            value={editTitle}
            onChange={e => setEditTitle(e.target.value)}
            onKeyDown={handleKeyDown}
            autoFocus
          />
          <button
            onClick={handleSaveRename}
            className="item-action-btn check"
            title="Save title"
            aria-label="Save title"
            type="button"
          >
            <Check size={13.5} />
          </button>
          <button
            onClick={handleCancelRename}
            className="item-action-btn cancel"
            title="Cancel"
            aria-label="Cancel editing"
            type="button"
          >
            <X size={13.5} />
          </button>
        </div>
      ) : (
        <div className="chat-item-row" onClick={() => onSelect(chat.id)}>
          <button
            className={`chat-item-btn ${active ? 'active' : ''}`}
            title={chat.title}
            type="button"
          >
            <span className="chat-item-copper-bar" />
            <Scroll size={14} className="chat-item-icon" />
            <span className="folio-title-text">{displayTitle}</span>
          </button>

          <div className="chat-item-actions">
            <button
              onClick={e => {
                e.stopPropagation();
                onTogglePin(chat.id);
              }}
              className={`item-action-btn ${chat.is_pinned ? 'pinned' : ''}`}
              title={chat.is_pinned ? 'Unpin conversation' : 'Pin conversation to top'}
              aria-label={chat.is_pinned ? 'Unpin conversation' : 'Pin conversation'}
              type="button"
            >
              <PinIcon filled={chat.is_pinned} />
            </button>
            <button
              onClick={e => {
                e.stopPropagation();
                setEditTitle(chat.title);
                setIsEditing(true);
              }}
              className="item-action-btn"
              title="Rename conversation"
              aria-label={`Rename ${chat.title}`}
              type="button"
            >
              <Pencil size={12} />
            </button>
            <button
              onClick={e => {
                e.stopPropagation();
                onDelete(chat.id);
              }}
              className="item-action-btn delete"
              title="Delete conversation"
              aria-label={`Delete ${chat.title}`}
              type="button"
            >
              <Trash2 size={12} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
});

export default function Sidebar({ isOpen, onToggle, onClose }: SidebarProps) {
  const {
    recentChats,
    activeChatId,
    setActiveChatId,
    startNewChat,
    renameChat,
    togglePinChat,
    deleteChat,
    apiHealth,
    apiLatencyMs,
    refreshApiHealth,
    settings,
  } = useApp();

  const [sidebarWidth, setSidebarWidth] = useState<number>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('vedarag_sidebar_width');
      if (saved) {
        const parsed = parseInt(saved, 10);
        if (!isNaN(parsed) && parsed >= 220 && parsed <= 480) {
          return parsed;
        }
      }
    }
    return 276;
  });

  const [isResizing, setIsResizing] = useState(false);
  const [filterQuery, setFilterQuery] = useState('');
  const asideRef = useRef<HTMLElement>(null);
  const widthRef = useRef<number>(sidebarWidth);

  const startResizing = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    setIsResizing(true);
  }, []);

  useEffect(() => {
    if (!isResizing) return;

    let rafId: number | null = null;

    const handleMouseMove = (e: MouseEvent) => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        const maxWidth = Math.min(480, Math.floor(window.innerWidth * 0.45));
        const newWidth = Math.max(220, Math.min(e.clientX, maxWidth));
        widthRef.current = newWidth;
        if (asideRef.current) {
          asideRef.current.style.width = `${newWidth}px`;
        }
      });
    };

    const handleMouseUp = () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      setIsResizing(false);
      setSidebarWidth(widthRef.current);
      localStorage.setItem('vedarag_sidebar_width', widthRef.current.toString());
    };

    document.addEventListener('mousemove', handleMouseMove, { passive: true });
    document.addEventListener('mouseup', handleMouseUp);
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
    };
  }, [isResizing]);

  const handleResetWidth = useCallback(() => {
    widthRef.current = 276;
    setSidebarWidth(276);
    if (asideRef.current) {
      asideRef.current.style.width = '276px';
    }
    localStorage.setItem('vedarag_sidebar_width', '276');
  }, []);

  const handleNewChat = useCallback(() => {
    startNewChat();
    if (typeof window !== 'undefined' && window.innerWidth < 640) {
      onClose();
    }
  }, [startNewChat, onClose]);

  const handleSelectChat = useCallback(
    (id: string) => {
      setActiveChatId(id);
      if (typeof window !== 'undefined' && window.innerWidth < 640) {
        onClose();
      }
    },
    [setActiveChatId, onClose]
  );

  const filteredChats = useMemo(() => {
    const q = filterQuery.trim().toLowerCase();
    if (!q) return recentChats;
    return recentChats.filter(
      c =>
        c.title.toLowerCase().includes(q) ||
        c.messages.some(m => m.content.toLowerCase().includes(q))
    );
  }, [recentChats, filterQuery]);

  const pinnedChats = useMemo(() => filteredChats.filter(c => c.is_pinned), [filteredChats]);
  const unpinnedChats = useMemo(() => filteredChats.filter(c => !c.is_pinned), [filteredChats]);

  return (
    <>
      <aside
        ref={asideRef}
        className={`sidebar-aside ${isOpen ? 'open' : 'collapsed'} ${isResizing ? 'resizing' : ''}`}
        style={isOpen ? { width: `${sidebarWidth}px` } : { width: 0, visibility: 'hidden' }}
      >
        {/* Top Brand Header */}
        <div className="sidebar-header">
          <div className="brand-logo-text" onClick={handleNewChat} role="button" tabIndex={0}>
            <PalmLeafLogo size={36} />
            <div className="brand-details">
              <div className="brand-name-row">
                <span className="brand-name">VedaRAG</span>
                <span className="brand-version-pill">RAG API</span>
              </div>
              <span className="brand-tagline">Ayurvedic Knowledge Engine</span>
            </div>
          </div>

          <button
            onClick={onToggle}
            className="sidebar-collapse-btn"
            title="Collapse sidebar"
            aria-label="Collapse sidebar"
            type="button"
          >
            <ChevronLeft size={17} />
          </button>
        </div>

        {/* Primary Action & Quick Filter */}
        <div className="sidebar-actions">
          <button onClick={handleNewChat} className="primary-button new-chat-btn" type="button">
            <Plus size={16} strokeWidth={2.4} />
            <span>New Research Query</span>
          </button>

          {recentChats.length > 0 && (
            <div className="sidebar-search-box">
              <Search size={13.5} className="sidebar-search-icon" />
              <input
                type="text"
                value={filterQuery}
                onChange={e => setFilterQuery(e.target.value)}
                placeholder="Filter conversations..."
                className="sidebar-search-input"
                aria-label="Filter conversations"
              />
              {filterQuery && (
                <button
                  onClick={() => setFilterQuery('')}
                  className="sidebar-search-clear"
                  aria-label="Clear filter"
                  type="button"
                >
                  <X size={12.5} />
                </button>
              )}
            </div>
          )}
        </div>

        {/* Scrollable Conversations Navigation */}
        <nav className="sidebar-nav" aria-label="Research Conversations">
          {pinnedChats.length > 0 && (
            <div className="nav-group">
              <div className="nav-section-header">
                <div className="nav-section-title-wrapper">
                  <span className="nav-ornament">✦</span>
                  <p className="nav-section-title">Pinned Queries</p>
                </div>
                <span className="chat-count-badge">{pinnedChats.length}</span>
              </div>
              <div className="nav-list">
                {pinnedChats.map(chat => (
                  <ChatItem
                    key={chat.id}
                    chat={chat}
                    active={chat.id === activeChatId}
                    sidebarWidth={sidebarWidth}
                    onSelect={handleSelectChat}
                    onRename={renameChat}
                    onTogglePin={togglePinChat}
                    onDelete={deleteChat}
                  />
                ))}
              </div>
            </div>
          )}

          <div className="nav-group">
            <div className="nav-section-header">
              <div className="nav-section-title-wrapper">
                <span className="nav-ornament">❖</span>
                <p className="nav-section-title">Recent Queries</p>
              </div>
              {unpinnedChats.length > 0 && (
                <span className="chat-count-badge">{unpinnedChats.length}</span>
              )}
            </div>

            <div className="nav-list">
              {unpinnedChats.length > 0 ? (
                unpinnedChats.map(chat => (
                  <ChatItem
                    key={chat.id}
                    chat={chat}
                    active={chat.id === activeChatId}
                    sidebarWidth={sidebarWidth}
                    onSelect={handleSelectChat}
                    onRename={renameChat}
                    onTogglePin={togglePinChat}
                    onDelete={deleteChat}
                  />
                ))
              ) : filteredChats.length === 0 && filterQuery ? (
                <div className="empty-recent-wrapper">
                  <p className="empty-recent-notice">No queries match &ldquo;{filterQuery}&rdquo;</p>
                </div>
              ) : pinnedChats.length === 0 ? (
                <div className="empty-recent-wrapper">
                  <span className="empty-manuscript-icon">📜</span>
                  <p className="empty-recent-notice">
                    No saved queries yet.<br />Start a new query above.
                  </p>
                </div>
              ) : null}
            </div>
          </div>
        </nav>

        {/* Live Backend API Health Card */}
        <div
          className="sidebar-corpus-card"
          onClick={refreshApiHealth}
          style={{ cursor: 'pointer' }}
          title="Click to check GET /health status"
        >
          <div className="corpus-card-top">
            <span
              className="corpus-pulse-dot"
              style={{
                backgroundColor:
                  apiHealth === 'online'
                    ? '#4CC37A'
                    : apiHealth === 'checking'
                    ? '#E2A94B'
                    : '#F0796B',
              }}
            />
            <Activity size={12} className="corpus-sparkle" />
            <span className="corpus-card-title">
              API: {apiHealth === 'online' ? 'Online' : apiHealth === 'checking' ? 'Checking…' : 'Offline'}
              {apiLatencyMs != null && apiHealth === 'online' ? ` (${apiLatencyMs}ms)` : ''}
            </span>
            <RefreshCw size={11} style={{ marginLeft: 'auto', opacity: 0.7 }} />
          </div>
          <p className="corpus-card-sub">{settings.apiBaseUrl.replace(/^https?:\/\//, '')}</p>
        </div>

        <AccountMenu />

        {/* Resize Handle */}
        {isOpen && (
          <div
            className={`sidebar-resizer ${isResizing ? 'active' : ''}`}
            onMouseDown={startResizing}
            onDoubleClick={handleResetWidth}
            title="Drag to resize sidebar (double-click to reset)"
            aria-label="Resize sidebar"
          >
            <div className="sidebar-resizer-line" />
          </div>
        )}
      </aside>

      {isOpen && (
        <button
          onClick={onClose}
          className="sidebar-overlay"
          aria-label="Close navigation overlay"
          type="button"
        />
      )}
    </>
  );
}