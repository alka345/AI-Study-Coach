import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../lib/api.js";

export default function SharedQuiz() {
  const { shareToken } = useParams();
  const [quiz, setQuiz] = useState(null);
  const [leaderboard, setLeaderboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [takerName, setTakerName] = useState("");
  const [answers, setAnswers] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(null);
  const [error, setError] = useState("");

  const loadLeaderboard = useCallback(async () => {
    try {
      const lb = await api.getSharedQuizLeaderboard(shareToken);
      setLeaderboard(lb);
    } catch {
      // Non-blocking
    }
  }, [shareToken]);

  useEffect(() => {
    setLoading(true);
    api
      .getSharedQuiz(shareToken)
      .then((data) => {
        setQuiz(data);
        setError("");
        loadLeaderboard();
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Shared quiz not found."))
      .finally(() => setLoading(false));
  }, [shareToken, loadLeaderboard]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!quiz) return;
    const ordered = quiz.questions.map((q) => (answers[q.id] !== undefined ? answers[q.id] : -1));
    if (ordered.some((idx) => idx < 0)) {
      setError(`Please answer all ${quiz.questions.length} questions.`);
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const result = await api.submitSharedQuiz(shareToken, {
        answers: ordered,
        takerName: takerName.trim() || "Friend",
      });
      setAttempt(result);
      await loadLeaderboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit quiz.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <section className="card">
        <p className="muted">Loading shared quiz...</p>
      </section>
    );
  }

  if (!quiz) {
    return (
      <section className="card">
        <h1>Shared quiz not found</h1>
        <p className="muted">{error || "This link may be invalid or no longer available."}</p>
        <Link to="/" className="button">
          Go to AI Study Coach
        </Link>
      </section>
    );
  }

  const resultByQuestionId = attempt
    ? Object.fromEntries(attempt.results.map((r) => [r.question_id, r]))
    : {};

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Shared GATE EE Quiz</p>
        <h1>{quiz.title}</h1>
        <p className="muted">
          Topic: <strong>{quiz.topic}</strong> · {quiz.questions.length} questions. No account
          required to take this quiz.
        </p>

        {!attempt && (
          <label className="field shared-name-field">
            <span>Your name (shown on leaderboard)</span>
            <input
              type="text"
              value={takerName}
              onChange={(e) => setTakerName(e.target.value)}
              placeholder="e.g. Rohan"
            />
          </label>
        )}

        {attempt && (
          <div className="score-banner">
            <strong>
              Your score: {attempt.score} / {attempt.total_questions} ({attempt.percentage}%)
            </strong>
            <Link to="/auth" className="button button-sm">
              Try AI Study Coach
            </Link>
          </div>
        )}

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}

        <form onSubmit={handleSubmit} className="stack-md quiz-questions">
          {quiz.questions.map((q, idx) => {
            const res = resultByQuestionId[q.id];
            return (
              <article key={q.id} className="quiz-card">
                <div className="card-head">
                  <span className="pill">
                    Q{idx + 1} · {q.topic}
                  </span>
                  <span className="muted small">Page {q.source_page}</span>
                </div>
                <p className="qa-question">{q.question_text}</p>
                <div className="option-list">
                  {q.options.map((opt, optIdx) => {
                    const selected = answers[q.id] === optIdx;
                    let stateClass = "";
                    if (res) {
                      if (optIdx === res.correct_index) stateClass = "option-correct";
                      else if (optIdx === res.selected_index && !res.is_correct) {
                        stateClass = "option-wrong";
                      }
                    } else if (selected) {
                      stateClass = "option-selected";
                    }
                    return (
                      <label key={optIdx} className={`option-item ${stateClass}`}>
                        <input
                          type="radio"
                          name={`shared-q-${q.id}`}
                          checked={selected}
                          disabled={Boolean(attempt)}
                          onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: optIdx }))}
                        />
                        <span>
                          <strong>{String.fromCharCode(65 + optIdx)}.</strong> {opt}
                        </span>
                      </label>
                    );
                  })}
                </div>
                {res && (
                  <div className={`explanation-box ${res.is_correct ? "exp-ok" : "exp-wrong"}`}>
                    <p className="small">
                      <strong>{res.is_correct ? "Correct!" : "Incorrect."}</strong>{" "}
                      {res.explanation} <em>(Page {res.source_page})</em>
                    </p>
                  </div>
                )}
              </article>
            );
          })}

          {!attempt && (
            <button type="submit" className="button" disabled={submitting}>
              {submitting ? "Checking answers..." : "Submit Answers"}
            </button>
          )}
        </form>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Leaderboard</h2>
          <span className="muted small">
            {leaderboard?.total_submissions || 0} attempt(s)
          </span>
        </div>

        {!leaderboard || leaderboard.entries.length === 0 ? (
          <p className="muted">Be the first to submit and claim #1 on this quiz leaderboard!</p>
        ) : (
          <div className="table-wrap">
            <table className="score-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Student</th>
                  <th>Score</th>
                  <th>Accuracy</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.entries.map((entry) => (
                  <tr key={`${entry.rank}-${entry.taker_name}-${entry.created_at}`}>
                    <td>
                      <strong>#{entry.rank}</strong>
                    </td>
                    <td>{entry.taker_name}</td>
                    <td>
                      {entry.score}/{entry.total_questions}
                    </td>
                    <td>
                      <span
                        className={`status-badge ${
                          entry.percentage >= 80
                            ? "status-ready"
                            : entry.percentage >= 60
                              ? "status-queued"
                              : "status-failed"
                        }`}
                      >
                        {entry.percentage}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
