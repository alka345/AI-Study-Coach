import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Ask() {
  const { accessToken } = useAuth();
  const [searchParams] = useSearchParams();

  const [documents, setDocuments] = useState([]);
  const [documentId, setDocumentId] = useState(searchParams.get("doc") || "");
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!accessToken) return;
    api
      .listDocuments(accessToken)
      .then((data) => setDocuments((data || []).filter((d) => d.status === "ready")))
      .catch(() => {});
    api
      .getQaHistory(accessToken)
      .then((items) => setHistory(Array.isArray(items) ? items : []))
      .catch(() => {});
  }, [accessToken]);

  const handleAsk = async (event) => {
    event.preventDefault();
    if (!question.trim()) return;
    setAsking(true);
    setError("");
    try {
      const answer = await api.askNotes(accessToken, {
        question: question.trim(),
        documentId: documentId || null,
        topK: 5,
      });
      setHistory((prev) => [answer, ...prev]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not answer question.");
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Ask My Notes</p>
        <h1>Get page-cited answers from your PDFs</h1>
        <p className="muted">
          Answers are generated strictly from your uploaded notes with source page numbers. If a
          topic isn&apos;t in your notes, you&apos;ll see &ldquo;not found.&rdquo;
        </p>

        <form onSubmit={handleAsk} className="form-stack">
          <div className="search-row">
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What is gain margin and how is it calculated?"
            />
            <select value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
              <option value="">All ready notes</option>
              {documents.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
            </select>
            <button type="submit" className="button" disabled={asking}>
              {asking ? "Thinking..." : "Ask"}
            </button>
          </div>
        </form>

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}
      </section>

      <section className="stack-md">
        {history.length === 0 ? (
          <div className="card">
            <p className="muted">Your questions and page-cited answers will appear here.</p>
          </div>
        ) : (
          history.map((item) => (
            <article key={item.id} className="card">
              <div className="card-head">
                <p className="qa-question">{item.question}</p>
                <span className={`status-badge ${item.found ? "status-ready" : "status-notfound"}`}>
                  {item.found ? "Cited" : "Not in notes"}
                </span>
              </div>
              <p className="qa-answer">{item.answer}</p>

              {item.citations && item.citations.length > 0 && (
                <div className="citations">
                  <p className="small muted citation-label">Sources</p>
                  <div className="citation-list">
                    {item.citations.map((cite, idx) => (
                      <div key={`${cite.document_id}-${cite.page_number}-${idx}`} className="citation-chip">
                        <span className="pill">Page {cite.page_number}</span>
                        <span className="small">
                          <strong>{cite.filename}</strong>: {cite.excerpt}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </article>
          ))
        )}
      </section>
    </div>
  );
}
