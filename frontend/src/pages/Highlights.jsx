import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Highlights() {
  const { accessToken } = useAuth();
  const [searchParams] = useSearchParams();

  const [documents, setDocuments] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState(searchParams.get("doc") || "");
  const [data, setData] = useState(null);
  const [activePage, setActivePage] = useState(null);
  const [onlyKeyPoints, setOnlyKeyPoints] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!accessToken) return;
    api
      .listDocuments(accessToken)
      .then((docs) => {
        const ready = (docs || []).filter((d) => d.status === "ready");
        setDocuments(ready);
        if (!selectedDocId && ready.length > 0) {
          setSelectedDocId(ready[0].id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load notes."));
  }, [accessToken, selectedDocId]);

  useEffect(() => {
    if (!accessToken || !selectedDocId) {
      setData(null);
      return;
    }
    setLoading(true);
    setError("");
    api
      .getHighlights(accessToken, selectedDocId)
      .then((res) => {
        setData(res);
        setActivePage(res.pages?.[0]?.page_number || null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not extract highlights."))
      .finally(() => setLoading(false));
  }, [accessToken, selectedDocId]);

  const currentPageData = data?.pages?.find((p) => p.page_number === activePage) || null;

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Key-Point Highlights · TextRank</p>
        <h1>Key sentences marked on every page</h1>
        <p className="muted">
          TextRank automatically identifies the most important sentences on each page of your PDF
          notes so you can revise faster.
        </p>

        <div className="search-row highlights-toolbar">
          <select
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            aria-label="Choose document for highlights"
          >
            <option value="">Select ready notes...</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.filename}
              </option>
            ))}
          </select>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={onlyKeyPoints}
              onChange={(e) => setOnlyKeyPoints(e.target.checked)}
            />
            <span>Show key points only</span>
          </label>
        </div>

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}
      </section>

      {loading && (
        <section className="card">
          <p className="muted">Running TextRank across your pages...</p>
        </section>
      )}

      {!loading && data && data.pages.length > 0 && (
        <section className="card">
          <div className="card-head">
            <h2>{data.filename}</h2>
            <span className="muted small">{data.page_count} page(s)</span>
          </div>

          <div className="page-tabs" role="tablist" aria-label="PDF pages">
            {data.pages.map((page) => (
              <button
                key={page.page_number}
                type="button"
                className={`page-tab ${activePage === page.page_number ? "active" : ""}`}
                onClick={() => setActivePage(page.page_number)}
              >
                Page {page.page_number} ({page.highlighted_count})
              </button>
            ))}
          </div>

          {currentPageData && (
            <div className="highlight-page">
              <p className="muted small">
                {currentPageData.highlighted_count} key sentence(s) highlighted out of{" "}
                {currentPageData.total_sentences}.
              </p>

              <div className="highlight-sentences">
                {currentPageData.sentences
                  .filter((s) => (onlyKeyPoints ? s.is_highlighted : true))
                  .map((sentence) =>
                    sentence.is_highlighted ? (
                      <p key={sentence.index} className="sentence-row">
                        <span className="rank-badge">#{sentence.rank}</span>
                        <mark className="key-mark">{sentence.text}</mark>
                      </p>
                    ) : (
                      <p key={sentence.index} className="sentence-plain">
                        {sentence.text}
                      </p>
                    )
                  )}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
