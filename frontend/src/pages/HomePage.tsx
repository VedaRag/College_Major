import { useState } from 'react';
import Sidebar from '../components/Sidebar';
import ChatWindow from '../components/ChatWindow';
import PromptInput from '../components/PromptInput';
import './HomePage.css';

export default function HomePage() {
  const [mobileOpen, setMobileOpen] = useState(false);

  // Note: Add your send function logic here as before

  return (
    <div className="home-layout">
      <Sidebar mobileOpen={mobileOpen} setMobileOpen={setMobileOpen} />
      
      <main className="main-content">
        <ChatWindow />
        <PromptInput onSend={() => {}} />
      </main>
    </div>
  );
}