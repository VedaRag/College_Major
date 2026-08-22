import { useState } from 'react';
import { CircleHelp, LogOut, Settings, UserRound } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import './AccountMenu.css';

export default function AccountMenu() {
  const { user } = useApp();
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  
  const username = user.username || user.name;

  return (
    <div className="account-menu-container">
      <button onClick={() => setOpen(!open)} className="account-trigger">
        <span className="avatar">
          {username.slice(0, 1).toUpperCase()}
        </span>
        <span className="username-wrapper">
          <span className="truncate">{username}</span>
        </span>
      </button>
      
      {open && (
        <div className="dropdown-menu">
          <button className="dropdown-item">
            <UserRound size={16} /> Profile
          </button>
          
          <button className="dropdown-item">
            <Settings size={16} /> Settings
          </button>
          
          <button className="dropdown-item">
            <CircleHelp size={16} /> Help
          </button>
          
          <div className="dropdown-divider" />
          
          <button 
            onClick={() => navigate('/login')} 
            className="dropdown-item danger"
          >
            <LogOut size={16} /> Log out
          </button>
        </div>
      )}
    </div>
  );
}