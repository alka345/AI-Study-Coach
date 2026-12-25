import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

function formatDueDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function formatInterval(days) {
  if (days < 1) {
    return `${Math.round(days * 24)} hr`;
  }
  return `${days} day${days === 1 ? "" : "s"}`;
}

export default function ReviseToday() {
  const { accessToken } = useAuth();
  const [state, setState] = useState({ due_count: 0, due_items: [], upcoming_items: [] });
  const [loading, setLoading] = useState(true);
  const [busyTopic, setBusyTopic] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadSchedule = useCallback(async () => {
    if (!accessToken) return;
    try {
      const data = await api.getReviseToday(accessToken);
      setState(data);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load revision schedule.");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    loadSchedule();
  }, [loadSchedule]);

  const handleReview = async (item, rating) => {
    setBusyTopic(item.topic);
    setError("");
    setNotice("");
    try {
      const updated = await api.reviewTopic(accessToken, {
        topic: item.topic,
        rating,
        documentId: item.document_id,
      });
      setNotice(
        `"${updated.topic}" scheduled again in ${formatInterval(updated.interval_days)}.`
      );
      await loadSchedule();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save review.");
    } finally {
      setBusyTopic("");
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <div className="card-head">
          <div>
            <p className="pill">Revise Today</p>
            <h1>Spaced repetition queue</h1>
          </div>
          <span className="status-badge status-queued">{state.due_count} due</span>
        </div>
        <p className="muted">
          Topics you miss in quizzes return sooner than mastered ones. Rate each topic honestly to
          update your next review interval.
        </p>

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
        <h2>Due Now</h2>
        {loading ? (
          <p className="muted">Loading your revision queue...</p>
        ) : state.due_items.length === 0 ? (
          <div className="empty-state">
            <p className="muted">
              Nothing overdue right now! Take a quiz to track more topics.
            </p>
            <Link to="/quiz" className="button button-sm">
              Go to Auto Quiz
            </Link>
          </div>
        ) : (
          <div className="doc-list">
            {state.due_items.map((item) => (
              <article key={item.id} className="doc-item revision-item">
                <div className="doc-meta">
                  <div className="card-head">
                    <p className="doc-title">{item.topic}</p>
                    <span className="status-badge status-failed">Needs revision</span>
                  </div>
                  <p className="muted small">
                    Correct: {item.times_correct} · Missed: {item.times_wrong} · Interval:{" "}
                    {formatInterval(item.interval_days)}
                  </p>
                </div>

                <div className="rating-row">
                  <button
                    type="button"
                    className="button button-danger button-sm"
                    disabled={busyTopic === item.topic}
                    onClick={() => handleReview(item, "missed")}
                  >
                    Missed (6 hr)
                  </button>
                  <button
                    type="button"
                    className="button button-secondary button-sm"
                    disabled={busyTopic === item.topic}
                    onClick={() => handleReview(item, "hard")}
                  >
                    Hard
                  </button>
                  <button
                    type="button"
                    className="button button-sm"
                    disabled={busyTopic === item.topic}
                    onClick={() => handleReview(item, "good")}
                  >
                    Good
                  </button>
                  <button
                    type="button"
                    className="button button-secondary button-sm"
                    disabled={busyTopic === item.topic}
                    onClick={() => handleReview(item, "easy")}
                  >
                    Easy
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="card">
        <h2>Upcoming &amp; Mastered</h2>
        {state.upcoming_items.length === 0 ? (
          <p className="muted">Topics you answer correctly will appear here with longer intervals.</p>
        ) : (
          <div className="doc-list">
            {state.upcoming_items.map((item) => (
              <article key={item.id} className="doc-item">
                <div className="doc-meta">
                  <p className="doc-title">{item.topic}</p>
                  <p className="muted small">
                    Next review: {formatDueDate(item.next_review_at)} · Interval:{" "}
                    {formatInterval(item.interval_days)} · Correct: {item.times_correct} · Missed:{" "}
                    {item.times_wrong}
                  </p>
                </div>
                <span
                  className={`status-badge ${
                    item.status_label === "mastered" ? "status-ready" : "status-queued"
                  }`}
                >
                  {item.status_label === "mastered" ? "Mastered" : "Reviewing"}
                </span>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
