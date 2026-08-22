import { useEffect, useRef } from 'react';
import { Bot, Copy, Sparkles } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useApp } from '../context/AppContext';
import './ChatWindow.css';

export default function ChatWindow() {
  const { activeChat } = useApp();
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeChat.messages.length]);

  if (!activeChat.messages.length) {
    return (
      <section className="chat-empty-state">
        <div className="chat-welcome-icon">
          <Sparkles size={23} />
        </div>
        <h1 className="chat-welcome-title">Welcome to VedaRag</h1>
        <p className="chat-welcome-subtitle">
          Explore Sanskrit shlokas, subhashitas, and their meanings.
        </p>
      </section>
    );
  }

  return (
    <section className="chat-messages-container">
      {activeChat.messages.map(message => (
        <article
          key={message.id}
          className={`chat-message ${message.role === 'user' ? 'user-message' : 'bot-message'}`}
        >
          {message.role === 'assistant' && (
            <span className="message-avatar">
              <Bot size={16} />
            </span>
          )}

          <div className="message-content-wrapper">
            {message.role === 'user' ? (
              message.content
            ) : (
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code: ({ children, className }) => (
                    <code className={className ? 'markdown-code-block' : 'markdown-code-inline'}>
                      {children}
                    </code>
                  ),
                  table: ({ children }) => (
                    <div className="markdown-table-wrapper">
                      <table>{children}</table>
                    </div>
                  ),
                }}
              >
                {message.content}
              </ReactMarkdown>
            )}

            {message.role === 'assistant' && (
              <button className="message-copy-btn">
                <Copy size={13} />
                Copy
              </button>
            )}
          </div>
        </article>
      ))}
      <div ref={bottom} />
    </section>
  );
}