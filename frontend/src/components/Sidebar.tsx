import React, { useState } from 'react';
import {
  ChevronLeft,
  Pencil,
  Trash2,
  Check,
  X,
  Scroll,
  Plus,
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
  onSelect: () => void;
  onRename: (id: string, newTitle: string) => void;
  onDelete: (id: string) => void;
}

// Custom Palm-leaf and Medicinal Leaf SVG Emblem
function PalmLeafLogo() {
  return (
    <svg
      width="34"
      height="34"
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="palm-leaf-logo-svg"
      aria-hidden="true"
    >
      {/* Background seal */}
      <rect width="36" height="36" rx="10" fill="#203325" stroke="#A96F4C" strokeWidth="1.2" />
      {/* Palm-leaf Manuscript Base (Tala-Patra Scroll) */}
      <path
        d="M7 13.5C7 12.3954 7.89543 11.5 9 11.5H27C28.1046 11.5 29 12.3954 29 13.5V17.5C29 18.6046 28.1046 19.5 27 19.5H9C7.89543 19.5 7 18.6046 7 17.5V13.5Z"
        fill="#ECE5D3"
        stroke="#B6B98A"
        strokeWidth="0.8"
      />
      {/* Palm-leaf Manuscript Sanskrit Inscription Lines */}
      <line x1="10" y1="14" x2="26" y2="14" stroke="#526B4D" strokeWidth="0.9" strokeLinecap="round" />
      <line x1="10" y1="16.8" x2="23" y2="16.8" stroke="#526B4D" strokeWidth="0.9" strokeLinecap="round" />
      <circle cx="18" cy="15.5" r="1.1" fill="#A96F4C" />
      {/* Sacred Medicinal Leaf (Tulsi / Ayurveda Leaf) curving over the folio */}
      <path
        d="M18 29C18 29 12 25 12 18.5C12 13.5 18 8 18 8C18 8 24 13.5 24 18.5C24 25 18 29 18 29Z"
        fill="#526B4D"
        fillOpacity="0.85"
        stroke="#A96F4C"
        strokeWidth="1.2"
      />
      {/* Leaf Central Vein and Botanical Ribs */}
      <path d="M18 9V27.5" stroke="#F5F0E3" strokeWidth="1" strokeLinecap="round" />
      <path d="M18 14L15 17" stroke="#F5F0E3" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.8" />
      <path d="M18 15L21 18" stroke="#F5F0E3" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.8" />
      <path d="M18 19L14.5 22.5" stroke="#F5F0E3" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.8" />
      <path d="M18 20L21.5 23.5" stroke="#F5F0E3" strokeWidth="0.8" strokeLinecap="round" strokeOpacity="0.8" />
    </svg>
  );
}

// Cleanly format long folio titles with four dots (....)
function formatFolioTitle(title: string, maxLength = 24): string {
  if (!title) return '';
  const clean = title.trim();
  if (clean.length <= maxLength) {
    return clean;
  }
  
  const sliced = clean.slice(0, maxLength);
  const lastSpace = sliced.lastIndexOf(' ');
  const base = lastSpace > 11 ? sliced.slice(0, lastSpace) : sliced;
  return base.trim() + '....';
}

function ChatItem({ chat, active, onSelect, onRename, onDelete }: ChatItemProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [editTitle, setEditTitle] = useState(chat.title);
  const displayTitle = formatFolioTitle(chat.title, 23);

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
          >
            <Check size={14} />
          </button>
          <button
            onClick={handleCancelRename}
            className="item-action-btn cancel"
            title="Cancel"
            aria-label="Cancel editing"
          >
            <X size={14} />
          </button>
        </div>
      ) : (
        <div className="chat-item-row" onClick={onSelect}>
          <div className="chat-item-btn-wrapper">
            <button
              className={`chat-item-btn ${active ? 'active' : ''}`}
              title={chat.title}
            >
              <span className="chat-item-copper-bar" />
              <Scroll size={14} className="chat-item-icon" />
              <span className="folio-title-text">{displayTitle}</span>
            </button>
          </div>

          <div className="chat-item-actions">
            <button
              onClick={e => {
                e.stopPropagation();
                setEditTitle(chat.title);
                setIsEditing(true);
              }}
              className="item-action-btn"
              title="Rename folio"
              aria-label={`Rename ${chat.title}`}
            >
              <Pencil size={12.5} />
            </button>
            <button
              onClick={e => {
                e.stopPropagation();
                onDelete(chat.id);
              }}
              className="item-action-btn delete"
              title="Delete folio"
              aria-label={`Delete ${chat.title}`}
            >
              <Trash2 size={12.5} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Sidebar({ isOpen, onToggle, onClose }: SidebarProps) {
  const {
    recentChats,
    activeChatId,
    setActiveChatId,
    startNewChat,
    renameChat,
    deleteChat,
  } = useApp();

  const handleNewChat = () => {
    startNewChat();
    if (typeof window !== 'undefined' && window.innerWidth < 520) {
      onClose();
    }
  };

  return (
    <>
      <aside className={`sidebar-aside ${isOpen ? 'open' : 'collapsed'}`}>
        {/* Refined Manuscript Header */}
        <div className="sidebar-header">
          <div className="brand-logo-text">
            <PalmLeafLogo />
            <div className="brand-details">
              <span className="brand-name">VedaRag</span>
              <span className="brand-tagline">तालपत्र • Classical AI</span>
            </div>
          </div>

          <button
            onClick={onToggle}
            className="sidebar-collapse-btn"
            title="Collapse folio navigation"
            aria-label="Collapse folio navigation"
          >
            <ChevronLeft size={18} />
          </button>
        </div>

        {/* New Chat Button with refined traditional accents */}
        <div className="sidebar-actions">
          <button onClick={handleNewChat} className="primary-button new-chat-btn">
            <Plus size={16} strokeWidth={2.5} />
            <span>New Folio Inquiry</span>
          </button>
        </div>

        {/* Recent Inquiries List */}
        <nav className="sidebar-nav">
          <div className="nav-section-header">
            <div className="nav-section-title-wrapper">
              <span className="nav-ornament">❖</span>
              <p className="nav-section-title">Manuscript Inquiries</p>
            </div>
            {recentChats.length > 0 && (
              <span className="chat-count-badge">{recentChats.length}</span>
            )}
          </div>

          <div className="nav-list">
            {recentChats.length > 0 ? (
              recentChats.map(chat => (
                <ChatItem
                  key={chat.id}
                  chat={chat}
                  active={chat.id === activeChatId}
                  onSelect={() => {
                    setActiveChatId(chat.id);
                    if (typeof window !== 'undefined' && window.innerWidth < 520) {
                      onClose();
                    }
                  }}
                  onRename={renameChat}
                  onDelete={deleteChat}
                />
              ))
            ) : (
              <div className="empty-recent-wrapper">
                <span className="empty-manuscript-icon">📜</span>
                <p className="empty-recent-notice">
                  No folios opened yet.<br />Initiate an inquiry above.
                </p>
              </div>
            )}
          </div>
        </nav>

        <AccountMenu />
      </aside>

      {isOpen && (
        <button
          onClick={onClose}
          className="sidebar-overlay"
          aria-label="Close navigation overlay"
        />
      )}
    </>
  );
}