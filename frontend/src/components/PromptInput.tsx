import { useRef, useState, ChangeEvent, useEffect } from 'react';
import { FileText, Image as ImageIcon, Paperclip, Send, X } from 'lucide-react';
import { useApp } from '../context/AppContext';
import './PromptInput.css';

interface PromptInputProps {
  onSend: (text: string) => void;
}

export default function PromptInput({ onSend }: PromptInputProps) {
  const [value, setValue] = useState('');
  const [attachmentsOpen, setAttachmentsOpen] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const { uploadedFiles, setUploadedFiles } = useApp();

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setAttachmentsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  const submit = () => {
    if (!value.trim()) return;
    onSend(value.trim());
    setValue('');
    setAttachmentsOpen(false);
  };

  const attach = (event: ChangeEvent<HTMLInputElement>) => {
    if (!event.target.files || event.target.files.length === 0) return;
    
    const file = event.target.files[0];
    const newFile = {
      id: crypto.randomUUID(),
      name: file.name,
      type: file.type,
    };
    
    setUploadedFiles([newFile]);
    
    setAttachmentsOpen(false); 
    
    event.target.value = '';
  };

  return (
    <div className="prompt-input-area">
      <div className="prompt-input-form">
        <input
          ref={fileInput}
          onChange={attach}
          type="file"
          className="hidden-file-input"
        />

        {uploadedFiles.length > 0 && (
          <div className="prompt-attachments">
            {uploadedFiles.map(file => (
              <span key={file.id} className="attachment-pill">
                {file.type.includes('image') ? (
                  <ImageIcon size={13} />
                ) : (
                  <FileText size={13} />
                )}
                <span className="attachment-filename">{file.name}</span>
                <button
                  className="attachment-remove"
                  onClick={() => setUploadedFiles([])}
                  aria-label={`Remove ${file.name}`}
                >
                  <X size={13} />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="prompt-controls">
          <div ref={dropdownRef} className="attachment-dropdown-wrapper">
            <button
              onClick={() => setAttachmentsOpen(!attachmentsOpen)}
              className="icon-btn"
              aria-label="Add attachment"
            >
              <Paperclip size={19} />
            </button>

            {attachmentsOpen && (
              <div className="attachment-dropdown">
                <button
                  onClick={() => {
                    if (fileInput.current) {
                      fileInput.current.accept = 'image/*'; 
                      fileInput.current.click();
                    }
                  }}
                  className="dropdown-action"
                >
                  <ImageIcon size={16} /> Upload image
                </button>
                <button
                  onClick={() => {
                    if (fileInput.current) {
                      fileInput.current.accept = '.pdf,application/pdf'; 
                      fileInput.current.click();
                    }
                  }}
                  className="dropdown-action"
                >
                  <FileText size={16} /> Upload PDF
                </button>
              </div>
            )}
          </div>

          <textarea
            value={value}
            onChange={event => setValue(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
            rows={1}
            placeholder="Message VedaRag…"
            className="prompt-textarea"
          />

          <button
            onClick={submit}
            disabled={!value.trim()}
            className="prompt-send-btn"
            aria-label="Send message"
          >
            <Send size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}