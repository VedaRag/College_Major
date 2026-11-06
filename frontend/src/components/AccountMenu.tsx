import { useState, useRef, useEffect } from 'react';
import { CircleHelp, LogOut, Settings, UserRound } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { supabase, isSupabaseConfigured } from '../services/supabase';
import UserAccountModal from './UserAccountModal';
import './AccountMenu.css';

export default function AccountMenu() {
  const { user } = useApp();
  const [open, setOpen] = useState(false);
  const [modalTab, setModalTab] = useState<'profile' | 'settings' | 'help' | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  const displayName = user.name || user.username || 'Researcher';
  const roleLabel = user.role || 'Ayurvedic Researcher';

  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (event: MouseEvent | TouchEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('touchstart', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('touchstart', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={menuRef} className="account-menu-container">
      <button
        onClick={() => setOpen(!open)}
        className={`account-trigger ${open ? 'active' : ''}`}
        aria-expanded={open}
        aria-label="User account menu"
        type="button"
      >
        <span className="avatar">
          {displayName.slice(0, 1).toUpperCase()}
          <span className="avatar-status-dot" />
        </span>
        <span className="username-wrapper">
          <span className="truncate">{displayName}</span>
          <span className="user-role-sub truncate">{roleLabel}</span>
        </span>
      </button>

      {open && (
        <div className="dropdown-menu">
          <div className="dropdown-user-header">
            <span className="dropdown-user-avatar">
              {displayName.slice(0, 1).toUpperCase()}
            </span>
            <div className="dropdown-user-details">
              <span className="dropdown-user-name">{displayName}</span>
              <span className="dropdown-user-email">
                {user.email || `${displayName.toLowerCase()}@vedarag.local`}
              </span>
            </div>
          </div>

          <div className="dropdown-divider" />

          <button
            onClick={() => {
              setOpen(false);
              setModalTab('profile');
            }}
            className="dropdown-item"
            type="button"
          >
            <UserRound size={15} /> <span>Researcher Profile</span>
          </button>

          <button
            onClick={() => {
              setOpen(false);
              setModalTab('settings');
            }}
            className="dropdown-item"
            type="button"
          >
            <Settings size={15} /> <span>API &amp; App Settings</span>
          </button>

          <button
            onClick={() => {
              setOpen(false);
              setModalTab('help');
            }}
            className="dropdown-item"
            type="button"
          >
            <CircleHelp size={15} /> <span>Help &amp; FAQs</span>
          </button>

          <div className="dropdown-divider" />

          <button
            onClick={async () => {
              setOpen(false);
              if (isSupabaseConfigured() && supabase) {
                await supabase.auth.signOut().catch(() => {});
              }
              navigate('/login');
            }}
            className="dropdown-item danger"
            type="button"
          >
            <LogOut size={15} /> <span>Sign out</span>
          </button>
        </div>
      )}

      {modalTab && (
        <UserAccountModal
          isOpen={true}
          initialTab={modalTab}
          onClose={() => setModalTab(null)}
        />
      )}
    </div>
  );
}