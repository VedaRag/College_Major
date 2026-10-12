import { useEffect, useRef, useState } from 'react';
import { Copy, Check, BookOpen, ScrollText } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useApp } from '../context/AppContext';
import { MessageCitation } from '../types';
import './ChatWindow.css';

function CitationsList({ citations }: { citations: MessageCitation[] }) {
  if (!citations || citations.length === 0) return null;

  return (
    <div className="citations-container">
      <div className="citations-header">
        <BookOpen size={13.5} className="citations-icon" />
        <span>संहिता मूल प्रमाण • Samhita Textual Evidence</span>
      </div>
      <div className="citations-list">
        {citations.map(cit => (
          <div key={cit.id} className="citation-chip">
            <span className="citation-pos">[{cit.position}]</span>
            <span className="citation-title">{cit.source_title || 'Ayurvedic Reference'}</span>
            {cit.snippet && <span className="citation-snippet">— "{cit.snippet}"</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (e) {
      console.error('Failed to copy', e);
    }
  };

  return (
    <button onClick={handleCopy} className="message-copy-btn" aria-label="Copy folio text">
      {copied ? <Check size={13} className="copied-icon" /> : <Copy size={13} />}
      <span>{copied ? 'Copied' : 'Copy Verse'}</span>
    </button>
  );
}

const MANUSCRIPT_INQUIRIES = [
  {
    sanskritTitle: 'अग्नि विचार',
    englishPrompt: 'What is the concept of Agni and its 13 forms in Ayurveda?',
  },
  {
    sanskritTitle: 'त्रिदोष साम्य',
    englishPrompt: 'Explain the balance of the Tridoshas (Vata, Pitta, Kapha)',
  },
  {
    sanskritTitle: 'हितभुक् मितभुक्',
    englishPrompt: 'Meaning of Hitabhuk Mitabhuk Alpabhuk in dietetics',
  },
];

export default function ChatWindow() {
  const { activeChat, isGenerating, sendMessage } = useApp();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeChat.messages.length, isGenerating]);

  if (!activeChat.messages.length && !isGenerating) {
    return (
      <section className="chat-empty-state">
        {/* Palm-Leaf Inscription Badge */}
        <div className="empty-manuscript-badge">
          <span className="badge-ornament-left">❖</span>
          <span>॥ श्री धन्वन्तरये नमः ॥ • VEDARAG SAMHITA</span>
          <span className="badge-ornament-right">❖</span>
        </div>

        {/* Central Manuscript Icon */}
        <div className="chat-welcome-seal">
          <ScrollText size={32} className="welcome-seal-icon" />
        </div>

        <h1 className="chat-welcome-title">Ayurvedic Manuscript Folio</h1>
        <p className="chat-welcome-subtitle">
          Inquire into ancient Sanskrit samhitas, classical shlokas, and botanical therapeutics, synthesized with modern evidence-grounded intelligence.
        </p>

        {/* Traditional Palm-Leaf Folio Inquiries */}
        <div className="starter-suggestions">
          <div className="suggestions-header-row">
            <span className="suggestion-ornament">❧</span>
            <span>Scholarly Manuscript Inquiries</span>
            <span className="suggestion-ornament">❧</span>
          </div>

          <div className="suggestion-tags">
            {MANUSCRIPT_INQUIRIES.map((item, idx) => (
              <button
                key={idx}
                onClick={() => sendMessage(item.englishPrompt)}
                className="suggestion-pill"
                type="button"
              >
                <div className="pill-devanagari-tag">{item.sanskritTitle}</div>
                <div className="pill-english-title">{item.englishPrompt}</div>
              </button>
            ))}
          </div>
        </div>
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
            <span className="message-avatar" aria-hidden="true">
              <span className="avatar-devanagari">वेद</span>
            </span>
          )}

          <div className="message-content-wrapper">
            {message.role === 'user' ? (
              <div className="user-message-bubble">
                <span className="user-bubble-marker">॥ प्रष्टव्यम् ॥</span>
                <div className="user-bubble-text">{message.content}</div>
              </div>
            ) : (
              <div className="bot-message-bubble">
                {/* Folio Header Ornament */}
                <div className="folio-header-accent">
                  <span className="folio-accent-line" />
                  <span className="folio-accent-glyph">❖ विवरणम् / Explaination ❖</span>
                  <span className="folio-accent-line" />
                </div>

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

                {message.citations && <CitationsList citations={message.citations} />}

                <CopyButton text={message.content} />
              </div>
            )}
          </div>
        </article>
      ))
      }

      {
        isGenerating && (
          <article className="chat-message bot-message generating">
            <span className="message-avatar" aria-hidden="true">
              <span className="avatar-devanagari">वेद</span>
            </span>
            <div className="message-content-wrapper">
              <div className="generating-indicator">
                <span className="manuscript-quill">🪶</span>
                <span className="dot" />
                <span className="dot" />
                <span className="dot" />
                <span className="generating-text">
                  Searching Palm-leaf Samhitas & Classical Folios...
                </span>
              </div>
            </div>
          </article>
        )
      }

      <div ref={bottomRef} className="scroll-anchor" />
    </section >
  );
}