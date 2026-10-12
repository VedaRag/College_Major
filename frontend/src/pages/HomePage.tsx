import { useState } from 'react';
import { PanelLeft } from 'lucide-react';
import Sidebar from '../components/Sidebar';
import ChatWindow from '../components/ChatWindow';
import PromptInput from '../components/PromptInput';
import { useApp } from '../context/AppContext';
import './HomePage.css';

export default function HomePage() {
  const [sidebarOpen, setSidebarOpen] = useState(() => {
    return typeof window !== 'undefined' ? window.innerWidth >= 768 : true;
  });
  const { sendMessage } = useApp();

  return (
    <div className="home-layout">
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(prev => !prev)}
        onClose={() => setSidebarOpen(false)}
      />
      
      <main className="main-content">
        {/* Workspace Top Header Bar with Sidebar Toggle */}
        <header className="workspace-header">
          {!sidebarOpen && (
            <button
              onClick={() => setSidebarOpen(true)}
              className="sidebar-toggle-btn"
              title="Open manuscript folios"
              aria-label="Open manuscript folios"
            >
              <PanelLeft size={16} />
              <span className="toggle-btn-label">Folios</span>
            </button>
          )}
        </header>

        {/* Dedicated Scroll Container for Manuscript Stream */}
        <div className="chat-scroll-area">
          <ChatWindow />
        </div>

        {/* Floating Frosted Glass Composer Dock */}
        <div className="prompt-dock-container">
          <PromptInput onSend={sendMessage} />
        </div>
      </main>
    </div>
  );
}