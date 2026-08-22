import { ChevronLeft, Menu, MessageSquarePlus } from 'lucide-react';
import { useApp } from '../context/AppContext';
import AccountMenu from './AccountMenu';
import { Chat } from '../types';
import './Sidebar.css';

interface SidebarProps {
  mobileOpen: boolean;
  setMobileOpen: (open: boolean) => void;
}

function ChatItem({ chat, active, onSelect }: { chat: Chat; active?: boolean; onSelect: () => void }) {
  return (
    <div className="chat-item-wrapper">
      <button
        onClick={onSelect}
        className={`chat-item-btn ${active ? 'active' : ''}`}
      >
        <span className="truncate">{chat.title}</span>
      </button>
    </div>
  );
}

export default function Sidebar({ mobileOpen, setMobileOpen }: SidebarProps) {
  const {
    chats,
    archivedChats,
    activeChatId,
    setActiveChatId,
    createChat,
  } = useApp();

  const newChat = () => {
    createChat();
    setMobileOpen(false);
  };

  return (
    <>
      <button
        onClick={() => setMobileOpen(true)}
        className="mobile-menu-btn icon-btn"
        aria-label="Open menu"
      >
        <Menu size={20} />
      </button>

      <aside className={`sidebar-aside ${mobileOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div className="brand-logo-text">
            <span className="brand-icon">V</span>
            VedaRag
          </div>

          <button
            onClick={() => setMobileOpen(false)}
            className="mobile-close-btn icon-btn"
            aria-label="Close menu"
          >
            <ChevronLeft size={20} />
          </button>
        </div>

        <div className="sidebar-actions">
          <button onClick={newChat} className="primary-button new-chat-btn">
            <MessageSquarePlus size={18} />
            New chat
          </button>
        </div>

        <nav className="sidebar-nav">
          <p className="nav-section-title">Recent chats</p>
          <div className="nav-list">
            {chats.map(chat => (
              <ChatItem
                key={chat.id}
                chat={chat}
                active={chat.id === activeChatId}
                onSelect={() => {
                  setActiveChatId(chat.id);
                  setMobileOpen(false);
                }}
              />
            ))}
          </div>

          <p className="nav-section-title archived">Archived chats</p>
          <div className="nav-list">
            {archivedChats.length ? (
              archivedChats.map(chat => (
                <ChatItem key={chat.id} chat={chat} onSelect={() => {}} />
              ))
            ) : (
              <p className="empty-archived">No archived chats</p>
            )}
          </div>
        </nav>

        <AccountMenu />
      </aside>

      {mobileOpen && (
        <button
          onClick={() => setMobileOpen(false)}
          className="sidebar-overlay"
          aria-label="Close navigation overlay"
        />
      )}
    </>
  );
}