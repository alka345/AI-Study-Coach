import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

const REPORT_REASONS = [
  "Incorrect answer",
  "Wrong explanation",
  "Wrong source page",
  "Unclear wording",
  "Not in my notes",
];

export default function Quiz() {
  const { accessToken } = useAuth();
  const [searchParams] = useSearchParams();

  const [documents, setDocuments] = useState([]);
  const [quizzes, setQuizzes] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState(searchParams.get("doc") || "");
  const [topicFilter, setTopicFilter] = useState("");
  const [generating, setGenerating] = useState(false);

  const [activeQuiz, setActiveQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [attempt, setAttempt] = useState(null);

  const [reportingId, setReportingId] = useState(null);
  const [reportReason, setReportReason] = useState(REPORT_REASONS[0]);
  const [reportDetails, setReportDetails] = useState("");
  const [reportedIds, setReportedIds] = useState(new Set());

  const [shareUrl, setShareUrl] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    try {
      const [docs, quizList] = await Promise.all([
        api.listDocuments(accessToken),
        api.listQuizzes(accessToken),
      ]);
      const readyDocs = (docs || []).filter((d) => d.status === "ready");
      setDocuments(readyDocs);
      setQuizzes(Array.isArray(quizList) ? quizList : []);
      if (!selectedDocId && readyDocs.length > 0) {
        setSelectedDocId(readyDocs[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load quizzes.");
    }
  }, [accessToken, selectedDocId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openQuiz = async (quizId) => {
    setError("");
    setNotice("");
    setShareUrl("");
    setAttempt(null);
    setAnswers({});
    setReportingId(null);
    try {
      const detail = await api.getQuiz(accessToken, quizId, false);
      setActiveQuiz(detail);
      setReportedIds(new Set(detail.questions.filter((q) => q.reported).map((q) => q.id)));
      if (detail.share_token) {
        setShareUrl(`${window.location.origin}/shared-quiz/${detail.share_token}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load quiz.");
    }
  };

  const handleGenerate = async (event) => {
    event.preventDefault();
    if (!selectedDocId) {
      setError("Upload and finish processing a PDF first.");
      return;
    }
    setGenerating(true);
    setError("");
    setNotice("");
    setAttempt(null);
    setAnswers({});
    setShareUrl("");
    try {
      const created = await api.generateQuiz(accessToken, {
        documentId: selectedDocId,
        topic: topicFilter.trim() || null,
        numQuestions: 5,
      });
      setActiveQuiz(created);
      setReportedIds(new Set());
      setTopicFilter("");
      setNotice("Generated 5 MCQs from your notes.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate quiz.");
    } finally {
      setGenerating(false);
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!activeQuiz) return;
    const total = activeQuiz.questions.length;
    const orderedAnswers = activeQuiz.questions.map((q) =>
      answers[q.id] !== undefined ? answers[q.id] : -1
    );
    if (orderedAnswers.some((idx) => idx < 0)) {
      setError(`Please answer all ${total} questions before submitting.`);
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const result = await api.submitQuiz(accessToken, activeQuiz.id, orderedAnswers);
      setAttempt(result);
      setNotice(
        `Saved! You scored ${result.score}/${result.total_questions} (${result.percentage}%). Missed topics were scheduled sooner in Revise Today.`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit quiz.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReportSubmit = async (questionId) => {
    if (!activeQuiz) return;
    setError("");
    try {
      await api.reportQuestion(accessToken, activeQuiz.id, questionId, {
        reason: reportReason,
        details: reportDetails.trim() || null,
      });
      setReportedIds((prev) => new Set([...prev, questionId]));
      setReportingId(null);
      setReportDetails("");
      setNotice("Question reported. Thank you for helping keep quizzes accurate.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not report question.");
    }
  };

  const handleShare = async (quizId) => {
    setError("");
    try {
      const res = await api.shareQuiz(accessToken, quizId);
      const url = `${window.location.origin}${res.share_path}`;
      setShareUrl(url);
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url).catch(() => {});
      }
      setNotice("Share link created! Send it to a friend so they can take this quiz.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create share link.");
    }
  };

  const resultByQuestionId = attempt
    ? Object.fromEntries(attempt.results.map((r) => [r.question_id, r]))
    : {};

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Auto Quiz</p>
        <h1>Practice with 5-question MCQ quizzes</h1>
        <p className="muted">
          Generate source-backed MCQs directly from your notes, get explanations with exact page
          numbers, save your scores, share links, and report any faulty question.
        </p>

        <form onSubmit={handleGenerate} className="search-row quiz-gen-row">
          <select
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            aria-label="Choose document"
          >
            <option value="">Select ready notes...</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.filename}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={topicFilter}
            onChange={(e) => setTopicFilter(e.target.value)}
            placeholder="Optional topic (e.g. Bode plot)"
          />
          <button type="submit" className="button" disabled={generating || documents.length === 0}>
            {generating ? "Generating..." : "Generate 5 MCQs"}
          </button>
        </form>

        {documents.length === 0 && (
          <p className="muted small">Upload a PDF in My Notes and wait until it is Ready first.</p>
        )}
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

      {activeQuiz && (
        <section className="card">
          <div className="card-head">
            <div>
              <p className="pill">{activeQuiz.topic}</p>
              <h2>{activeQuiz.title}</h2>
            </div>
            <button
              type="button"
              className="button button-secondary button-sm"
              onClick={() => handleShare(activeQuiz.id)}
            >
              Share Quiz Link
            </button>
          </div>

          {shareUrl && (
            <div className="share-box">
              <span className="small muted">Share link:</span>
              <code className="share-url">{shareUrl}</code>
              <button
                type="button"
                className="button button-secondary button-sm"
                onClick={async () => {
                  const text = `Try this free GATE EE quiz (${activeQuiz.title}) and beat my score on the leaderboard: ${shareUrl}`;
                  if (navigator.clipboard?.writeText) {
                    await navigator.clipboard.writeText(text).catch(() => {});
                  }
                  setNotice("WhatsApp / Telegram invite message copied!");
                }}
              >
                Copy Invite Message
              </button>
            </div>
          )}

          {attempt && (
            <div className="score-banner">
              <strong>
                Score: {attempt.score} / {attempt.total_questions} ({attempt.percentage}%)
              </strong>
              <span className="small muted">
                Topic mastery updated in Revise Today &amp; Progress.
              </span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="stack-md quiz-questions">
            {activeQuiz.questions.map((q, idx) => {
              const res = resultByQuestionId[q.id];
              const isReported = reportedIds.has(q.id);
              return (
                <article key={q.id} className="quiz-card">
                  <div className="card-head">
                    <span className="pill">
                      Q{idx + 1} · {q.topic}
                    </span>
                    <span className="muted small">Source: Page {q.source_page}</span>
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
                            name={`q-${q.id}`}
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

                  <div className="quiz-card-footer">
                    {isReported ? (
                      <span className="status-badge status-queued">Reported</span>
                    ) : (
                      <button
                        type="button"
                        className="button button-secondary button-sm"
                        onClick={() => setReportingId(reportingId === q.id ? null : q.id)}
                      >
                        Report wrong question
                      </button>
                    )}
                  </div>

                  {reportingId === q.id && (
                    <div className="report-form">
                      <select
                        value={reportReason}
                        onChange={(e) => setReportReason(e.target.value)}
                      >
                        {REPORT_REASONS.map((reason) => (
                          <option key={reason} value={reason}>
                            {reason}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        value={reportDetails}
                        onChange={(e) => setReportDetails(e.target.value)}
                        placeholder="Optional note (what looked wrong?)"
                      />
                      <button
                        type="button"
                        className="button button-danger button-sm"
                        onClick={() => handleReportSubmit(q.id)}
                      >
                        Submit Report
                      </button>
                    </div>
                  )}
                </article>
              );
            })}

            {!attempt && (
              <div className="hero-actions">
                <button type="submit" className="button" disabled={submitting}>
                  {submitting ? "Grading..." : "Submit Quiz"}
                </button>
              </div>
            )}
          </form>
        </section>
      )}

      <section className="card">
        <h2>Your Saved Quizzes</h2>
        {quizzes.length === 0 ? (
          <p className="muted">No quizzes generated yet. Create your first 5-MCQ quiz above.</p>
        ) : (
          <div className="doc-list">
            {quizzes.map((quiz) => (
              <article key={quiz.id} className="doc-item">
                <div className="doc-meta">
                  <p className="doc-title">{quiz.title}</p>
                  <p className="muted small">
                    {quiz.topic} · {quiz.question_count} questions
                    {quiz.latest_score !== null && quiz.latest_score !== undefined
                      ? ` · Latest score: ${quiz.latest_score}/${quiz.latest_total}`
                      : " · Not attempted yet"}
                  </p>
                </div>
                <div className="doc-actions">
                  <button
                    type="button"
                    className="button button-secondary button-sm"
                    onClick={() => openQuiz(quiz.id)}
                  >
                    Open Quiz
                  </button>
                  <button
                    type="button"
                    className="button button-secondary button-sm"
                    onClick={() => handleShare(quiz.id)}
                  >
                    Share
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
