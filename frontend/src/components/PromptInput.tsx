import { useRef, useState, useEffect } from 'react';
import { ArrowUp, Loader2 } from 'lucide-react';
import { useApp } from '../context/AppContext';
import './PromptInput.css';

interface PromptInputProps {
  onSend: (text: string) => void;
}

export default function PromptInput({ onSend }: PromptInputProps) {
  const [value, setValue] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { isGenerating } = useApp();

  // Auto-resize textarea height as user types
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const scrollHeight = textareaRef.current.scrollHeight;
      textareaRef.current.style.height = `${Math.min(scrollHeight, 180)}px`;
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
                ? 'अनुसंधानम् • Synthesizing classical folios…'
                : 'Inquire into Ayurvedic samhitas, shlokas...'
            }
            className="prompt-textarea"
            aria-label="Manuscript inquiry input"
          />

          <button
            onClick={submit}
            disabled={!value.trim() || isGenerating}
            className={`prompt-send-btn ${isGenerating ? 'generating' : ''}`}
            aria-label={isGenerating ? 'Generating response' : 'Send inquiry'}
            title={isGenerating ? 'Generating...' : 'Send inquiry'}
          >
            {isGenerating ? <Loader2 size={18} className="spinner" /> : <ArrowUp size={19} />}
          </button>
        </div>
        <div className="prompt-footer-caption">
          VedaRAG synthesizes authentic Sanskrit literature. Verify clinical applications.
        </div>
      </div>
    </div>
  );
}