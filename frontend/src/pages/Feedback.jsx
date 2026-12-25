import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Feedback() {
  const { accessToken } = useAuth();
  const [category, setCategory] = useState("bug");
  const [message, setMessage] = useState("");
  const [pagePath, setPagePath] = useState("/dashboard");
  const [items, setItems] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadFeedback = useCallback(async () => {
    if (!accessToken) return;
    try {
      const data = await api.listFeedback(accessToken);
      setItems(Array.isArray(data) ? data : []);
    } catch {
      // Non-blocking
    }
  }, [accessToken]);

  useEffect(() => {
    loadFeedback();
  }, [loadFeedback]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (message.trim().length < 5) {
      setError("Please describe your feedback in at least 5 characters.");
      return;
    }
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      await api.submitFeedback(accessToken, {
        category,
        message: message.trim(),
        pagePath,
      });
      setMessage("");
      setNotice("Thanks for the feedback! Your report has been logged.");
      await loadFeedback();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit feedback.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Beta Feedback</p>
        <h1>Help improve AI Study Coach</h1>
        <p className="muted">
          Found a bug, a wrong answer, or a feature idea? Send a quick note directly to the team.
        </p>

        <form onSubmit={handleSubmit} className="form-stack">
          <div className="search-row">
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="bug">Bug / error</option>
              <option value="wrong_answer">Wrong AI answer</option>
              <option value="feature">Feature suggestion</option>
              <option value="other">Other</option>
            </select>
            <select value={pagePath} onChange={(e) => setPagePath(e.target.value)}>
              <option value="/dashboard">My Notes</option>
              <option value="/highlights">Highlights</option>
              <option value="/search">Search</option>
              <option value="/ask">Ask Notes</option>
              <option value="/quiz">Quiz</option>
              <option value="/revise">Revise Today</option>
              <option value="/progress">Progress</option>
            </select>
            <button type="submit" className="button" disabled={submitting}>
              {submitting ? "Sending..." : "Send Feedback"}
            </button>
          </div>

          <textarea
            rows={4}
            required
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Describe what happened, what you expected, and any error message..."
          />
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
        <h2>Your Submitted Feedback</h2>
        {items.length === 0 ? (
          <p className="muted">No feedback submitted yet.</p>
        ) : (
          <div className="doc-list">
            {items.map((item) => (
              <article key={item.id} className="doc-item">
                <div className="doc-meta">
                  <p className="doc-title">{item.category.replace("_", " ")}</p>
                  <p className="muted small">{item.message}</p>
                </div>
                <span className="status-badge status-queued">{item.status}</span>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
