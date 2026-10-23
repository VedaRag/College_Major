import React, { useRef, useState, useEffect } from 'react';
import { ArrowUp, Square, Layers, Activity, Globe } from 'lucide-react';
import { useApp } from '../context/AppContext';
import './PromptInput.css';

interface PromptInputProps {
  onSend: (text: string) => void;
}

const TOP_K_OPTIONS = [3, 5, 8, 10];

export default function PromptInput({ onSend }: PromptInputProps) {
  const [value, setValue] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const {
    isGenerating,
    ragStageMessage,
    ragProgress,
    cancelGeneration,
    settings,
    updateSettings,
  } = useApp();

  // Auto-resize textarea height smoothly as user types
  useEffect(() => {
    const el = textareaRef.current;
    if (el) {
      el.style.height = 'auto';
      el.style.height = `${Math.min(el.scrollHeight, 176)}px`;
    }
  }, [value]);

  const submit = () => {
    if (!value.trim() || isGenerating) return;
    onSend(value.trim());
    setValue('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  const cycleTopK = () => {
    const idx = TOP_K_OPTIONS.indexOf(settings.topK);
    const next = TOP_K_OPTIONS[(idx + 1) % TOP_K_OPTIONS.length];
    updateSettings({ topK: next });
  };

  const toggleVerbose = () => {
    updateSettings({ verbose: !settings.verbose });
  };

  return (
    <div className="prompt-input-area">
      <div className="prompt-input-form">
        <div className="prompt-controls">
          <textarea
            ref={textareaRef}
            value={value}
            onChange={e => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            disabled={isGenerating}
            placeholder={
              isGenerating
                ? `${ragStageMessage || 'Running RAG pipeline via backend API...'} (${ragProgress}%)`
                : 'Ask a research question on Ayurvedic formulations, pharmaceutics, or classical texts...'
            }
            className="prompt-textarea"
            aria-label="Research query input"
          />

          {isGenerating ? (
            <button
              onClick={cancelGeneration}
              className="prompt-send-btn generating"
              aria-label="Cancel active API query"
              title="Stop / Cancel API query"
              type="button"
            >
              <Square size={15} fill="currentColor" />
            </button>
          ) : (
            <button
              onClick={submit}
              disabled={!value.trim()}
              className="prompt-send-btn"
              aria-label="Send query"
              title="Send Query (Enter)"
              type="button"
            >
              <ArrowUp size={18} />
            </button>
          )}
        </div>

        {/* Integrated API Parameter Bar */}
        <div className="prompt-toolbar-row">
          <div className="prompt-toolbar-pills">
            <button
              type="button"
              onClick={cycleTopK}
              className="composer-param-pill"
              title="Click to cycle top_k retrieved chunks sent to backend API"
            >
              <Layers size={11.5} className="param-pill-icon" />
              <span>
                Top-K: <strong>{settings.topK}</strong>
              </span>
            </button>

            <button
              type="button"
              onClick={toggleVerbose}
              className="composer-param-pill"
              title="Click to toggle verbose trace diagnostics in backend API"
            >
              <Activity size={11.5} className="param-pill-icon" />
              <span>
                Verbose Trace: <strong>{settings.verbose ? 'On' : 'Off'}</strong>
              </span>
            </button>

            <span
              className="composer-param-pill"
              title="Query and response language parameter sent to backend API"
            >
              <Globe size={11.5} className="param-pill-icon" />
              <span>
                Language: <strong>English</strong>
              </span>
            </span>
          </div>

          <div className="prompt-shortcut-hint">
            <span>
              <kbd>↵</kbd> Send
            </span>
            <span className="hint-dot">•</span>
            <span>
              <kbd>⇧↵</kbd> New line
            </span>
          </div>
        </div>
      </div>

      <div className="prompt-footer-caption">
        <span>VedaRAG API</span> • Connected to <code>{settings.apiBaseUrl}/api/chat/stream</code> with real-time pipeline status &amp; CRAG verification.
      </div>
    </div>
  );
}