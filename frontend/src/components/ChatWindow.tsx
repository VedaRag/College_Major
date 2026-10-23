import React, { useEffect, useRef, useState, memo } from 'react';
import {
  Copy,
  Check,
  BookOpen,
  ScrollText,
  Sparkles,
  RotateCcw,
  AlertTriangle,
  Activity,
  FileText,
  ChevronDown,
  ChevronUp,
  Layers,
  Loader2,
  XCircle,
} from 'lucide-react';
import ReactMarkdown, { Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useApp } from '../context/AppContext';
import {
  Message,
  MessageCitation,
  RetrievedChunk,
  RagTrace,
} from '../types';
import './ChatWindow.css';

const MARKDOWN_COMPONENTS: Components = {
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
};

const TOP_K_CHOICES = [3, 5, 8, 10];

const STARTER_INQUIRIES = [
  {
    domain: 'NOVEL DRUG DELIVERY • GHRITA',
    categoryLabel: 'Blood-Brain Barrier Transport',
    englishPrompt:
      'Why are Ghritas (medicated clarified butters) utilized to transport lipophilic active compounds across the blood-brain barrier?',
    sourceTag: 'Translational Ayurveda • Chapter 4 (C. K. Katiyar)',
  },
  {
    domain: 'BHAISAJYA KALPANA • FERMENTATION',
    categoryLabel: 'Asava & Arishta Dosage Forms',
    englishPrompt:
      'How does self-fermentation in Asava and Arishta improve bioavailability, palatability, and shelf life of active phytochemicals?',
    sourceTag: 'Evolution of Ayurvedic Dosage Forms • Section 4.4',
  },
  {
    domain: 'TARGETED DELIVERY • ANUPANA',
    categoryLabel: 'Adjunct Routes & Formulation Design',
    englishPrompt:
      'How does Ayurveda incorporate targeted drug delivery concepts through Anupana (adjunct vehicles) and dosage form design?',
    sourceTag: 'Concepts of New Drug Delivery System • Section 4.6',
  },
  {
    domain: 'PHARMACEUTICS • AVALEHA',
    categoryLabel: 'Semi-Solid Preparations & Preservation',
    englishPrompt:
      'What is the pharmaceutical role of sugar and jaggery in Avaleha semi-solid Ayurvedic formulations?',
    sourceTag: 'Ayurvedic Pharmaceutics & Manufacturing Processes',
  },
];

function formatDuration(ms?: number): string {
  if (ms == null || isNaN(ms)) return '';
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)}s`;
  }
  return `${Math.round(ms)}ms`;
}

function RetrievedChunksList({
  chunks,
  citations,
}: {
  chunks?: RetrievedChunk[];
  citations?: MessageCitation[];
}) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Normalize either retrieved_chunks or citations into a unified display list
  const items: RetrievedChunk[] = React.useMemo(() => {
    if (chunks && chunks.length > 0) {
      return chunks;
    }
    if (citations && citations.length > 0) {
      return citations.map((c, idx) => ({
        chunk_id: c.chunk_id || c.id || `cit-${idx}`,
        document_id: c.document_id,
        text: c.text || c.snippet || '',
        score: c.score ?? c.retrieval_score,
        title: c.title || c.source_title || 'Retrieved Reference',
        author: c.author,
        file_name: c.file_name,
        page_number: c.page_number,
        chapter: c.chapter,
        section: c.section,
        source_url: c.source_url,
      }));
    }
    return [];
  }, [chunks, citations]);

  if (items.length === 0) return null;

  const handleCopyChunk = async (chunk: RetrievedChunk, idx: number) => {
    const idKey = chunk.chunk_id || String(idx);
    const metaParts = [
      chunk.title,
      chunk.author ? `Author: ${chunk.author}` : '',
      chunk.section ? `Section: ${chunk.section}` : '',
      chunk.page_number != null ? `Page ${chunk.page_number}` : '',
    ].filter(Boolean);
    const copyText = `${metaParts.join(' • ')}\n\n${chunk.text}`;
    try {
      await navigator.clipboard.writeText(copyText);
      setCopiedId(idKey);
      setTimeout(() => setCopiedId(null), 1800);
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="citations-container">
      <div className="citations-header">
        <div className="citations-header-left">
          <BookOpen size={14} className="citations-icon" />
          <span>Retrieved Source Passages ({items.length})</span>
        </div>
        <span className="citations-rag-badge">Hybrid Dense + BM25 + Cross-Encoder Reranker</span>
      </div>

      <div className="citations-list">
        {items.map((chunk, idx) => {
          const idKey = chunk.chunk_id || String(idx);
          const scorePct =
            chunk.score != null ? `${(chunk.score * 100).toFixed(1)}%` : null;

          return (
            <div key={idKey} className="citation-card">
              <div className="citation-card-top">
                <div className="citation-title-group">
                  <span className="citation-pos">[{idx + 1}]</span>
                  <span className="citation-title">
                    {chunk.title || 'Ayurvedic Corpus Document'}
                  </span>
                </div>
                <div className="citation-card-right">
                  {scorePct && (
                    <span
                      className="citation-score-badge"
                      title="Reranker Relevance Score"
                    >
                      {scorePct} Match
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => handleCopyChunk(chunk, idx)}
                    className="citation-copy-mini"
                    title="Copy passage and source metadata"
                  >
                    {copiedId === idKey ? <Check size={12} /> : <Copy size={12} />}
                  </button>
                </div>
              </div>

              {/* Metadata Pills Row */}
              <div className="chunk-meta-row">
                {chunk.author && (
                  <span className="citation-chapter-pill">Author: {chunk.author}</span>
                )}
                {chunk.chapter && (
                  <span className="citation-chapter-pill">Chapter {chunk.chapter}</span>
                )}
                {chunk.section && (
                  <span className="citation-chapter-pill">{chunk.section}</span>
                )}
                {chunk.page_number != null && (
                  <span className="citation-chapter-pill">Page {chunk.page_number}</span>
                )}
                {chunk.file_name && (
                  <span className="citation-chapter-pill mono-pill">
                    <FileText size={10} />
                    <span>{chunk.file_name}</span>
                  </span>
                )}
              </div>

              {chunk.text && <div className="chunk-passage-text">{chunk.text}</div>}

              {chunk.source_url && (
                <div className="chunk-source-link">
                  <a href={chunk.source_url} target="_blank" rel="noreferrer">
                    View Source Document ↗
                  </a>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function RagTraceInspector({ trace }: { trace: RagTrace }) {
  const timings = trace.timings_ms || {};
  const timingEntries: Array<{ label: string; value?: number }> = [
    { label: 'Query Processing', value: timings.query_processing },
    { label: 'Domain Classification', value: timings.domain_classification },
    { label: 'Query Expansion', value: timings.query_expansion },
    { label: 'Dense Query Embedding', value: timings.dense_query_embedding },
    { label: 'Dense Vector Search', value: timings.dense_vector_search },
    { label: 'BM25 Lexical Search', value: timings.bm25_search },
    { label: 'RRF Fusion', value: timings.rrf_fusion },
    { label: 'Noise Filtering', value: timings.noise_filtering },
    { label: 'Reranker Inference', value: timings.reranker_total },
    { label: 'CRAG Evaluation', value: timings.crag_evaluation },
    { label: 'Final Context Selection', value: timings.final_context_selection },
    { label: 'Total Retrieval Wall-Clock', value: timings.total_retrieval },
  ].filter(item => item.value != null);

  return (
    <div className="rag-trace-panel">
      <div className="rag-trace-header">
        <Activity size={14} className="citations-icon" />
        <span>RAG Pipeline Trace &amp; CRAG Diagnostics</span>
      </div>

      <div className="rag-trace-grid">
        {trace.domain_decision && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">Domain Scope</span>
            <span className="trace-stat-value">{trace.domain_decision}</span>
          </div>
        )}
        {trace.crag?.decision && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">CRAG Decision</span>
            <span className="trace-stat-value">{trace.crag.decision}</span>
          </div>
        )}
        {trace.crag?.score != null && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">Top Reranker Score</span>
            <span className="trace-stat-value">
              {(trace.crag.score * 100).toFixed(1)}%
            </span>
          </div>
        )}
        {trace.retrieval_routes?.collections && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">Target Collections</span>
            <span className="trace-stat-value">
              {trace.retrieval_routes.collections.join(', ')}
            </span>
          </div>
        )}
        {trace.noise_filter && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">Noise Filter</span>
            <span className="trace-stat-value">
              {trace.noise_filter.before ?? 0} → {trace.noise_filter.after ?? 0} chunks
            </span>
          </div>
        )}
        {trace.candidate_broadened != null && (
          <div className="trace-stat-box">
            <span className="trace-stat-label">Candidate Broadened</span>
            <span className="trace-stat-value">
              {trace.candidate_broadened ? 'Yes' : 'No'}
            </span>
          </div>
        )}
      </div>

      {trace.crag?.reason && (
        <div className="trace-crag-reason">
          <strong>CRAG Assessment:</strong> {trace.crag.reason}
        </div>
      )}

      {trace.query_variants && trace.query_variants.length > 0 && (
        <div className="trace-subblock">
          <div className="trace-subtitle">
            Expanded Query Variants ({trace.variant_fusion?.mode || 'multi-query'})
          </div>
          <ul className="trace-variants-list">
            {trace.query_variants.map((variant, i) => (
              <li key={i}>{variant}</li>
            ))}
          </ul>
        </div>
      )}

      {timingEntries.length > 0 && (
        <div className="trace-subblock">
          <div className="trace-subtitle">Pipeline Stage Latency Breakdown</div>
          <div className="trace-timings-grid">
            {timingEntries.map((item, idx) => (
              <div key={idx} className="trace-timing-row">
                <span className="trace-timing-name">{item.label}</span>
                <span className="trace-timing-val">{formatDuration(item.value)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function CopyButton({ text, label = 'Copy Response' }: { text: string; label?: string }) {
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
    <button onClick={handleCopy} className="message-action-btn" aria-label={label} type="button">
      {copied ? <Check size={13} className="copied-icon" /> : <Copy size={13} />}
      <span>{copied ? 'Copied' : label}</span>
    </button>
  );
}

interface MessageArticleProps {
  message: Message;
  isLatestAssistant: boolean;
  defaultShowTrace: boolean;
  onRegenerate: () => void;
}

const MessageArticle = memo(function MessageArticle({
  message,
  isLatestAssistant,
  defaultShowTrace,
  onRegenerate,
}: MessageArticleProps) {
  const [showTrace, setShowTrace] = useState<boolean>(
    Boolean(defaultShowTrace || message.request_params?.verbose)
  );

  const isAbstained =
    message.api_status === 'abstained' ||
    (!message.content?.trim() && Boolean(message.error) && message.status !== 'failed');
  const isError =
    message.status === 'failed' ||
    message.api_status === 'error' ||
    message.api_status === 'cancelled';

  const passageCount =
    message.retrieved_chunks?.length || message.citations?.length || 0;

  // Build copyable text even when abstained (copies retrieved chunks summary)
  const copyPayload = React.useMemo(() => {
    if (message.content?.trim()) return message.content;
    const lines: string[] = [];
    if (message.error) lines.push(`Status (${message.api_status || 'abstained'}): ${message.error}`);
    if (message.trace?.crag?.reason) lines.push(`CRAG Reason: ${message.trace.crag.reason}`);
    if (message.retrieved_chunks?.length) {
      lines.push('\nRetrieved Passages:');
      message.retrieved_chunks.forEach((c, idx) => {
        lines.push(`[${idx + 1}] ${c.title || 'Document'} (Page ${c.page_number ?? 'N/A'}):\n${c.text}`);
      });
    }
    return lines.join('\n\n');
  }, [message]);

  return (
    <article
      className={`chat-message ${message.role === 'user' ? 'user-message' : 'bot-message'}`}
    >
      {message.role === 'assistant' && (
        <span className="message-avatar" aria-hidden="true">
          <span className="avatar-devanagari">VR</span>
        </span>
      )}

      <div className="message-content-wrapper">
        {message.role === 'user' ? (
          <div className="user-message-bubble">
            <div className="user-bubble-header">
              <span className="user-bubble-marker">Research Query</span>
              {message.request_params && (
                <span className="user-scope-tag">
                  TOP-K: {message.request_params.top_k}
                </span>
              )}
            </div>
            <div className="user-bubble-text">{message.content}</div>
          </div>
        ) : (
          <div className="bot-message-bubble">
            {/* Header Bar with API Status & Telemetry */}
            <div className="folio-header-accent">
              <div className="folio-header-left">
                <span className="folio-accent-glyph">VedaRAG Response</span>
                {isError ? (
                  <span className="telemetry-pill status-error-pill">
                    {message.api_status === 'cancelled' ? 'Cancelled' : 'API Error'}
                  </span>
                ) : isAbstained ? (
                  <span className="telemetry-pill status-abstained-pill">
                    Abstained • Insufficient Grounding
                  </span>
                ) : (
                  <span className="telemetry-pill emerald">Grounded Answer</span>
                )}
              </div>

              <div className="folio-telemetry-badges">
                {message.retrieval_ms != null && (
                  <span className="telemetry-pill">
                    <Sparkles size={11} />
                    <span>{formatDuration(message.retrieval_ms)} Retrieval</span>
                  </span>
                )}
                {passageCount > 0 && (
                  <span className="telemetry-pill emerald">
                    {passageCount} {passageCount === 1 ? 'Passage' : 'Passages'} Retrieved
                  </span>
                )}
              </div>
            </div>

            {/* Synthesized Answer Body */}
            {message.content && message.content.trim().length > 0 && (
              <div className="folio-markdown-body">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
                  {message.content}
                </ReactMarkdown>
              </div>
            )}

            {/* Abstained / Insufficient Evidence Notice */}
            {(isAbstained || isError) && (
              <div className={`abstained-alert-box ${isError ? 'error-mode' : ''}`}>
                <div className="abstained-alert-header">
                  <AlertTriangle size={15} className="abstained-alert-icon" />
                  <strong>
                    {message.api_status === 'cancelled'
                      ? 'Query Cancelled'
                      : isError
                      ? 'Backend Request Failed'
                      : 'Answer Abstained by CRAG Grounding Gate'}
                  </strong>
                </div>
                {message.error && <p className="abstained-alert-text">{message.error}</p>}
                {message.trace?.crag?.reason && (
                  <p className="abstained-crag-detail">
                    <strong>CRAG Diagnostic ({message.trace.crag.decision}):</strong>{' '}
                    {message.trace.crag.reason}
                  </p>
                )}
              </div>
            )}

            {/* Retrieved Passages & Citations */}
            <RetrievedChunksList
              chunks={message.retrieved_chunks}
              citations={message.citations}
            />

            {/* Expandable RAG Pipeline Trace */}
            {showTrace && message.trace && <RagTraceInspector trace={message.trace} />}

            {/* Action Toolbar */}
            <div className="message-actions-bar">
              {copyPayload && <CopyButton text={copyPayload} label="Copy Output" />}

              {message.trace && (
                <button
                  type="button"
                  onClick={() => setShowTrace(prev => !prev)}
                  className="message-action-btn"
                >
                  <Activity size={13} />
                  <span>{showTrace ? 'Hide RAG Trace' : 'View RAG Trace'}</span>
                  {showTrace ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                </button>
              )}

              {isLatestAssistant && (
                <button
                  onClick={onRegenerate}
                  className="message-action-btn"
                  title="Re-run query against backend API"
                  type="button"
                >
                  <RotateCcw size={13} />
                  <span>Retry Query</span>
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </article>
  );
});

export default function ChatWindow() {
  const {
    activeChat,
    isGenerating,
    ragStep,
    ragTotalSteps,
    ragProgress,
    ragStage,
    ragStageMessage,
    ragStageDetail,
    ragStages,
    cancelGeneration,
    sendMessage,
    regenerateLastResponse,
    settings,
    updateSettings,
  } = useApp();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (settings.autoScroll) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [activeChat.messages.length, isGenerating, ragStages.length, settings.autoScroll]);

  if (!activeChat.messages.length && !isGenerating) {
    return (
      <section className="chat-empty-state">
        <div className="empty-manuscript-badge">
          <span className="badge-ornament-left">❖</span>
          <span>VEDARAG • AYURVEDIC RETRIEVAL-AUGMENTED GENERATION</span>
          <span className="badge-ornament-right">❖</span>
        </div>

        <div className="chat-welcome-seal">
          <ScrollText size={32} className="welcome-seal-icon" />
        </div>

        <h1 className="chat-welcome-title">Ayurvedic Research &amp; RAG Workspace</h1>
        <p className="chat-welcome-subtitle">
          Query Ayurvedic pharmaceutics, classical formulations, and scholarly literature with hybrid vector + BM25 retrieval, cross-encoder reranking, and CRAG verification.
        </p>

        {/* Top-K Retrieval Depth Selector */}
        <div
          className="corpus-selector-strip"
          role="group"
          aria-label="Select Top-K Retrieval Count"
        >
          {TOP_K_CHOICES.map(k => {
            const active = settings.topK === k;
            return (
              <button
                key={k}
                type="button"
                onClick={() => updateSettings({ topK: k })}
                className={`corpus-filter-pill ${active ? 'active' : ''}`}
              >
                <Layers size={13} className="param-pill-icon" />
                <span className="corpus-pill-label">Top {k} Passages</span>
                <span className="corpus-pill-meta">top_k={k}</span>
              </button>
            );
          })}
        </div>

        {/* Starter Research Queries */}
        <div className="starter-suggestions">
          <div className="suggestions-header-row">
            <span className="suggestion-ornament">✦</span>
            <span>Sample Research Queries</span>
            <span className="suggestion-ornament">✦</span>
          </div>

          <div className="suggestion-tags">
            {STARTER_INQUIRIES.map((item, idx) => (
              <button
                key={idx}
                onClick={() => sendMessage(item.englishPrompt)}
                className="suggestion-pill"
                type="button"
              >
                <div className="pill-top-row">
                  <span className="pill-domain-badge">{item.domain}</span>
                  <span className="pill-arrow-icon">↗</span>
                </div>
                <div className="pill-devanagari-tag">{item.categoryLabel}</div>
                <div className="pill-english-title">{item.englishPrompt}</div>
                <div className="pill-source-footer">{item.sourceTag}</div>
              </button>
            ))}
          </div>
        </div>
      </section>
    );
  }

  const lastAssistantIdx = activeChat.messages.reduce(
    (acc, m, idx) => (m.role === 'assistant' ? idx : acc),
    -1
  );

  const totalStepsCount = Math.max(1, ragTotalSteps || 4);
  const currentStepNum = Math.max(1, Math.min(totalStepsCount, ragStep || 1));

  return (
    <section className="chat-messages-container">
      {activeChat.messages.map((message, idx) => (
        <MessageArticle
          key={message.id}
          message={message}
          isLatestAssistant={idx === lastAssistantIdx}
          defaultShowTrace={settings.verbose}
          onRegenerate={regenerateLastResponse}
        />
      ))}

      {isGenerating && (
        <article className="chat-message bot-message generating" aria-live="polite">
          <span className="message-avatar" aria-hidden="true">
            <span className="avatar-devanagari">VR</span>
          </span>
          <div className="message-content-wrapper">
            <div className="rag-pipeline-card">
              <div className="rag-pipeline-top-row">
                <div className="rag-pipeline-header">
                  <span className="manuscript-quill">⚡</span>
                  <span className="generating-text">
                    {ragStageMessage || 'Connecting to VedaRAG backend pipeline...'}
                  </span>
                </div>

                <div className="rag-pipeline-badges">
                  <span className="rag-live-api-pill">
                    LIVE API • Step {currentStepNum}/{totalStepsCount} ({ragProgress}%)
                  </span>
                  <button
                    type="button"
                    onClick={cancelGeneration}
                    className="rag-cancel-btn"
                    title="Cancel active API query"
                  >
                    <XCircle size={13} />
                    <span>Cancel</span>
                  </button>
                </div>
              </div>

              {ragStageDetail && (
                <div className="rag-stage-detail-line">
                  <span className="rag-stage-code">{ragStage || 'pipeline'}</span>
                  <span className="rag-stage-detail-text">{ragStageDetail}</span>
                </div>
              )}

              <div
                className="rag-steps-bar"
                style={{ gridTemplateColumns: `repeat(${totalStepsCount}, 1fr)` }}
              >
                {Array.from({ length: totalStepsCount }).map((_, idx) => (
                  <span
                    key={idx}
                    className={`rag-step-segment ${currentStepNum >= idx + 1 ? 'active' : ''}`}
                  />
                ))}
              </div>

              {ragStages.length > 0 && (
                <div className="rag-live-stages-log">
                  {ragStages.map((stageEvt, idx) => {
                    const isRunning = stageEvt.status === 'running';
                    return (
                      <div
                        key={`${stageEvt.stage}-${idx}`}
                        className={`rag-live-stage-item ${isRunning ? 'running' : 'done'}`}
                      >
                        {isRunning ? (
                          <Loader2 size={12} className="spinner rag-stage-icon" />
                        ) : (
                          <Check size={12} className="rag-stage-icon done-icon" />
                        )}
                        <span className="rag-live-stage-msg">{stageEvt.message}</span>
                        {stageEvt.elapsed_ms != null && (
                          <span className="rag-live-stage-ms">
                            {formatDuration(stageEvt.elapsed_ms)}
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </article>
      )}

      <div ref={bottomRef} className="scroll-anchor" />
    </section>
  );
}