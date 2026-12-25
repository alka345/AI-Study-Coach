import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

const MAX_FILE_BYTES = 10 * 1024 * 1024;

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function Dashboard() {
  const { accessToken, user } = useAuth();
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadDocuments = useCallback(async () => {
    if (!accessToken) return;
    try {
      const data = await api.listDocuments(accessToken);
      setDocuments(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load documents.");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  // Poll while any document is still queued or processing
  useEffect(() => {
    const hasActive = documents.some((d) => d.status === "queued" || d.status === "processing");
    if (!hasActive) return undefined;
    const timer = setInterval(loadDocuments, 3000);
    return () => clearInterval(timer);
  }, [documents, loadDocuments]);

  const handleUpload = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");

    if (!selectedFile) {
      setError("Please choose a PDF file first.");
      return;
    }
    if (!selectedFile.name.toLowerCase().endsWith(".pdf")) {
      setError("Only text PDF files (.pdf) are supported.");
      return;
    }
    if (selectedFile.size > MAX_FILE_BYTES) {
      setError("File exceeds the 10 MB upload limit.");
      return;
    }

    setUploading(true);
    try {
      const result = await api.uploadDocument(accessToken, selectedFile);
      setNotice(`"${result.document.filename}" queued for processing.`);
      setSelectedFile(null);
      event.target.reset();
      await loadDocuments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (docId, filename) => {
    setError("");
    setNotice("");
    try {
      await api.deleteDocument(accessToken, docId);
      setDocuments((prev) => prev.filter((doc) => doc.id !== docId));
      setNotice(`Deleted "${filename}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete document.");
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <div className="card-head">
          <div>
            <p className="pill">My Notes</p>
            <h1>Upload PDF Notes</h1>
          </div>
          <span className="muted small">{user?.email}</span>
        </div>
        <p className="muted">
          Upload text-based PDFs up to 10 MB. Your notes are processed privately in the background
          and marked <strong>Ready</strong> when searchable.
        </p>

        <form onSubmit={handleUpload} className="upload-row">
          <input
            type="file"
            accept=".pdf,application/pdf"
            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            aria-label="Choose PDF file"
          />
          <button type="submit" className="button" disabled={uploading}>
            {uploading ? "Uploading..." : "Upload PDF"}
          </button>
        </form>

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}
        {notice && (
          <div className="notice notice-ok">
            <p>{notice}</p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Your Documents</h2>
          <button type="button" className="button button-secondary" onClick={loadDocuments}>
            Refresh
          </button>
        </div>

        {loading ? (
          <p className="muted">Loading your documents...</p>
        ) : documents.length === 0 ? (
          <p className="muted">No PDFs uploaded yet. Upload your first Control Systems note above.</p>
        ) : (
          <div className="doc-list">
            {documents.map((doc) => (
              <article key={doc.id} className="doc-item">
                <div className="doc-meta">
                  <p className="doc-title">{doc.filename}</p>
                  <p className="muted small">
                    {formatBytes(doc.file_size_bytes)}
                    {doc.page_count > 0 ? ` · ${doc.page_count} pages` : ""}
                    {doc.chunk_count > 0 ? ` · ${doc.chunk_count} chunks` : ""}
                  </p>
                  {doc.error_message && (
                    <p className="small err-text">{doc.error_message}</p>
                  )}
                </div>

                <div className="doc-actions">
                  <span className={`status-badge status-${doc.status}`}>
                    {doc.status === "ready" && "Ready"}
                    {doc.status === "queued" && "Queued"}
                    {doc.status === "processing" && "Processing"}
                    {doc.status === "failed" && "Failed"}
                  </span>
                  {doc.status === "ready" && (
                    <>
                      <Link
                        to={`/highlights?doc=${doc.id}`}
                        className="button button-secondary button-sm"
                      >
                        Highlights
                      </Link>
                      <Link
                        to={`/quiz?doc=${doc.id}`}
                        className="button button-secondary button-sm"
                      >
                        Quiz
                      </Link>
                      <Link
                        to={`/ask?doc=${doc.id}`}
                        className="button button-secondary button-sm"
                      >
                        Ask Notes
                      </Link>
                    </>
                  )}
                  <button
                    type="button"
                    className="button button-danger button-sm"
                    onClick={() => handleDelete(doc.id, doc.filename)}
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
