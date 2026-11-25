import { FormEvent, useState } from "react";
import "./App.css";

type Citation = { index: number; chunk_id: string; label: string; page_number?: number | null; };
type Chunk = { chunk_id: string; text: string; score: number; title?: string | null; file_name?: string | null; };
type ChatResponse = { query: string; answer: string; status: "answered" | "abstained" | "out_of_scope" | "error"; citations: Citation[]; retrieved_chunks: Chunk[]; error: string | null; };
type Message = { role: "user" | "assistant"; text: string; response?: ChatResponse; };

const apiBaseUrl = import.meta.env.VITE_VEDARAG_API_URL || "http://127.0.0.1:8000";

// Submit a chat question to the server-side RAG service without exposing credentials.
async function requestChat(query: string): Promise<ChatResponse> {
  const response = await fetch(`${apiBaseUrl}/api/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query, top_k: 5, verbose: false }) });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail || "The VedaRAG service is unavailable.");
  }
  return response.json();
}

// Render the existing Vite/Tauri surface as a grounded VedaRAG chat client.
function App() {
  const [query, setQuery] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);

  // Keep the user's question and prior conversation while a request is in flight.
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submittedQuery = query.trim();
    if (!submittedQuery || loading) return;
    setMessages((current) => [...current, { role: "user", text: submittedQuery }]);
    setQuery("");
    setLoading(true);
    try {
      const response = await requestChat(submittedQuery);
      const text = response.answer || response.error || "The available corpus does not contain sufficient evidence for a grounded answer.";
      setMessages((current) => [...current, { role: "assistant", text, response }]);
    } catch (error) {
      setMessages((current) => [...current, { role: "assistant", text: error instanceof Error ? error.message : "The VedaRAG service is unavailable." }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="app-header"><div><span className="eyebrow">AYURVEDA EDUCATION</span><h1>VedaRAG</h1></div><p>Grounded answers from your indexed corpus.</p></header>
      <section className="conversation" aria-live="polite">
        {messages.length === 0 && <div className="welcome"><h2>Ask an Ayurveda question</h2><p>VedaRAG explains retrieved source passages. It is an educational assistant, not a substitute for medical care.</p></div>}
        {messages.map((message, index) => <article className={`message ${message.role}`} key={`${message.role}-${index}`}>
          <span className="message-label">{message.role === "user" ? "You" : "VedaRAG"}</span><p>{message.text}</p>
          {message.response?.citations.length ? <div className="citations"><strong>Sources used</strong>{message.response.citations.map((citation) => <span key={citation.chunk_id}>[{citation.index}] {citation.label}{citation.page_number != null ? `, page ${citation.page_number}` : ""}</span>)}</div> : null}
          {message.response?.retrieved_chunks.length ? <details><summary>View retrieved source passages</summary>{message.response.retrieved_chunks.map((chunk, chunkIndex) => <div className="source" key={chunk.chunk_id}><strong>[{chunkIndex + 1}] {chunk.title || chunk.file_name || "Source details unavailable"}</strong><small>Retrieval score: {chunk.score.toFixed(4)}</small><p>{chunk.text}</p></div>)}</details> : null}
        </article>)}
        {loading && <article className="message assistant"><span className="message-label">VedaRAG</span><p className="loading">Retrieving and grounding an answer…</p></article>}
      </section>
      <form className="composer" onSubmit={submit}><label htmlFor="question">Your question</label><div><textarea id="question" value={query} onChange={(event) => setQuery(event.currentTarget.value)} placeholder="For example: What is the role of Agni in digestion?" rows={3} disabled={loading} /><button type="submit" disabled={loading || !query.trim()}>{loading ? "Thinking…" : "Ask"}</button></div></form>
    </main>
  );
}

export default App;
