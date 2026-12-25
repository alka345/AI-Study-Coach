import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Search() {
  const { accessToken } = useAuth();
  const [documents, setDocuments] = useState([]);
  const [documentId, setDocumentId] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!accessToken) return;
    api
      .listDocuments(accessToken)
      .then((data) => setDocuments((data || []).filter((d) => d.status === "ready")))
      .catch(() => {});
  }, [accessToken]);

  const handleSearch = async (event) => {
    event.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const data = await api.searchNotes(accessToken, {
        query: query.trim(),
        documentId: documentId || null,
        topK: 5,
      });
      setResults(data.results || []);
      setHasSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Semantic Search</p>
        <h1>Search your notes by topic</h1>
        <p className="muted">
          Find the most relevant passages across your indexed PDFs with exact source page numbers.
        </p>

        <form onSubmit={handleSearch} className="form-stack">
          <div className="search-row">
            <input
              type="text"
              required
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. Routh-Hurwitz stability criterion"
            />
            <select value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
              <option value="">All ready notes</option>
              {documents.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
            </select>
            <button type="submit" className="button" disabled={loading}>
              {loading ? "Searching..." : "Search"}
            </button>
          </div>
        </form>

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}
      </section>

      {hasSearched && (
        <section className="card">
          <h2>Matching Passages ({results.length})</h2>
          {results.length === 0 ? (
            <p className="muted">No matching passages found in your uploaded notes.</p>
          ) : (
            <div className="result-list">
              {results.map((item) => (
                <article key={item.chunk_id} className="result-item">
                  <div className="card-head">
                    <span className="pill">Page {item.page_number}</span>
                    <span className="muted small">
                      {item.filename} · Score {(item.similarity * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="result-text">{item.content}</p>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
