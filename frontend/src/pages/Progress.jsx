import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Progress() {
  const { accessToken, signOut } = useAuth();
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [usage, setUsage] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [prefs, setPrefs] = useState({
    email_reminders_enabled: true,
    reminder_frequency: "daily",
    preferred_hour_utc: 13,
  });
  const [preview, setPreview] = useState(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadAll = useCallback(async () => {
    if (!accessToken) return;
    try {
      const [sumData, prefData, usageData] = await Promise.all([
        api.getDashboardSummary(accessToken),
        api.getReminderPreferences(accessToken),
        api.getUsage(accessToken).catch(() => null),
      ]);
      setSummary(sumData);
      setUsage(usageData);
      setPrefs({
        email_reminders_enabled: Boolean(prefData.email_reminders_enabled),
        reminder_frequency: prefData.reminder_frequency || "daily",
        preferred_hour_utc: prefData.preferred_hour_utc ?? 13,
      });
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load dashboard.");
    }
  }, [accessToken]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSavePrefs = async (event) => {
    event.preventDefault();
    setSaving(true);
    setNotice("");
    setError("");
    try {
      const updated = await api.updateReminderPreferences(accessToken, prefs);
      setPrefs({
        email_reminders_enabled: updated.email_reminders_enabled,
        reminder_frequency: updated.reminder_frequency,
        preferred_hour_utc: updated.preferred_hour_utc,
      });
      const prevData = await api.getReminderPreview(accessToken);
      setPreview(prevData);
      setNotice(
        updated.email_reminders_enabled
          ? "Reminder preferences saved."
          : "You have opted out of email reminders."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handlePreview = async () => {
    setError("");
    try {
      const prevData = await api.getReminderPreview(accessToken);
      setPreview(prevData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load reminder preview.");
    }
  };

  const handleExport = async () => {
    setExporting(true);
    setError("");
    try {
      const payload = await api.exportMyData(accessToken);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ai-study-coach-my-data.json";
      a.click();
      URL.revokeObjectURL(url);
      setNotice("Your data export download has started.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export data.");
    } finally {
      setExporting(false);
    }
  };

  const handleDeleteAccount = async (event) => {
    event.preventDefault();
    if (deleteConfirm.trim().toUpperCase() !== "DELETE") {
      setError("Please type DELETE to confirm permanent account deletion.");
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await api.deleteAccount(accessToken, deleteConfirm.trim());
      signOut();
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete account.");
      setDeleting(false);
    }
  };

  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Progress &amp; Reminders</p>
        <h1>Weak-topic dashboard</h1>
        <p className="muted">
          Track your score by topic over time, spot weak areas early, and control your study
          reminders.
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

        {summary && (
          <div className="stats-grid">
            <article className="stat-card">
              <p className="stat-label">Average Score</p>
              <p className="stat-value">{summary.average_score_pct}%</p>
            </article>
            <article className="stat-card">
              <p className="stat-label">Study Streak</p>
              <p className="stat-value">{summary.streak_days} day(s)</p>
            </article>
            <article className="stat-card">
              <p className="stat-label">Due Revisions</p>
              <p className="stat-value">{summary.due_revisions_count}</p>
            </article>
            <article className="stat-card">
              <p className="stat-label">Reported Rate</p>
              <p className="stat-value">{summary.reported_rate_pct}%</p>
            </article>
          </div>
        )}
      </section>

      {summary && (
        <section className="grid-2">
          <article className="card">
            <h2>Weak Topics (&lt; 60%)</h2>
            {summary.weak_topics.length === 0 ? (
              <p className="muted">
                No weak topics flagged yet. Take more quizzes to surface topics needing attention.
              </p>
            ) : (
              <div className="doc-list">
                {summary.weak_topics.map((item) => (
                  <div key={item.topic} className="topic-bar-row">
                    <div className="card-head">
                      <strong>{item.topic}</strong>
                      <span className="status-badge status-failed">{item.accuracy_pct}%</span>
                    </div>
                    <div className="progress-track">
                      <div
                        className="progress-fill fill-weak"
                        style={{ width: `${Math.max(4, item.accuracy_pct)}%` }}
                      />
                    </div>
                    <p className="muted small">
                      {item.correct}/{item.total} correct
                    </p>
                  </div>
                ))}
              </div>
            )}
            <div className="hero-actions" style={{ marginTop: "1rem" }}>
              <Link to="/revise" className="button button-secondary button-sm">
                Open Revise Today
              </Link>
            </div>
          </article>

          <article className="card">
            <h2>All Topics Accuracy</h2>
            {summary.topic_breakdown.length === 0 ? (
              <p className="muted">Complete a quiz to see your score breakdown by topic.</p>
            ) : (
              <div className="doc-list">
                {summary.topic_breakdown.map((item) => (
                  <div key={item.topic} className="topic-bar-row">
                    <div className="card-head">
                      <span>{item.topic}</span>
                      <span className="small muted">
                        {item.accuracy_pct}% ({item.correct}/{item.total})
                      </span>
                    </div>
                    <div className="progress-track">
                      <div
                        className={`progress-fill fill-${item.status}`}
                        style={{ width: `${Math.max(4, item.accuracy_pct)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </article>
        </section>
      )}

      {summary && (
        <section className="card">
          <h2>Score by Topic Over Time</h2>
          {summary.score_over_time.length === 0 ? (
            <p className="muted">Your quiz history by date and topic will appear here.</p>
          ) : (
            <div className="table-wrap">
              <table className="score-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Topic</th>
                    <th>Score</th>
                    <th>Accuracy</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.score_over_time.map((point, idx) => (
                    <tr key={`${point.date}-${point.topic}-${idx}`}>
                      <td>{point.date}</td>
                      <td>{point.topic}</td>
                      <td>
                        {point.score}/{point.total}
                      </td>
                      <td>
                        <span
                          className={`status-badge ${
                            point.percentage < 60
                              ? "status-failed"
                              : point.percentage < 80
                                ? "status-queued"
                                : "status-ready"
                          }`}
                        >
                          {point.percentage}%
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <section className="card">
        <h2>Email Reminders</h2>
        <p className="muted">
          Receive gentle nudges when topics are due for revision. You can opt out anytime.
        </p>

        <form onSubmit={handleSavePrefs} className="form-stack">
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={prefs.email_reminders_enabled}
              onChange={(e) =>
                setPrefs((prev) => ({
                  ...prev,
                  email_reminders_enabled: e.target.checked,
                  reminder_frequency: e.target.checked
                    ? prev.reminder_frequency === "off"
                      ? "daily"
                      : prev.reminder_frequency
                    : "off",
                }))
              }
            />
            <span>Send me email reminders for due revisions</span>
          </label>

          <div className="search-row">
            <select
              disabled={!prefs.email_reminders_enabled}
              value={prefs.reminder_frequency === "off" ? "daily" : prefs.reminder_frequency}
              onChange={(e) =>
                setPrefs((prev) => ({ ...prev, reminder_frequency: e.target.value }))
              }
            >
              <option value="daily">Daily</option>
              <option value="every_2_days">Every 2 days</option>
              <option value="weekly">Weekly</option>
            </select>

            <select
              disabled={!prefs.email_reminders_enabled}
              value={prefs.preferred_hour_utc}
              onChange={(e) =>
                setPrefs((prev) => ({ ...prev, preferred_hour_utc: Number(e.target.value) }))
              }
            >
              {[3, 6, 9, 12, 13, 15, 18].map((hr) => (
                <option key={hr} value={hr}>
                  {String(hr).padStart(2, "0")}:00 UTC
                </option>
              ))}
            </select>

            <div className="doc-actions">
              <button type="submit" className="button" disabled={saving}>
                {saving ? "Saving..." : "Save Settings"}
              </button>
              <button type="button" className="button button-secondary" onClick={handlePreview}>
                Preview
              </button>
            </div>
          </div>
        </form>

        {preview && (
          <div className="preview-box">
            <p className="small">
              <strong>Status:</strong>{" "}
              {preview.will_send ? `Scheduled for ${preview.recipient}` : "Turned off (opted out)"}
            </p>
            <p className="small">
              <strong>Subject:</strong> {preview.subject}
            </p>
            <pre className="preview-body">{preview.body}</pre>
          </div>
        )}
      </section>

      {usage && (
        <section className="card">
          <div className="card-head">
            <h2>Daily AI Usage Quota</h2>
            <span className="pill">
              {usage.remaining_today} left today
            </span>
          </div>
          <p className="muted small">
            Used <strong>{usage.used_today}</strong> of <strong>{usage.daily_limit}</strong> AI
            requests today (Ask Notes &amp; Quiz generation). Resets daily at 00:00 UTC.
          </p>
          <div className="progress-track">
            <div
              className={`progress-fill ${
                usage.used_today >= usage.daily_limit ? "fill-weak" : "fill-strong"
              }`}
              style={{
                width: `${Math.min(100, (usage.used_today / Math.max(1, usage.daily_limit)) * 100)}%`,
              }}
            />
          </div>
        </section>
      )}

      <section className="card">
        <h2>Privacy &amp; Account (DPDP Act)</h2>
        <p className="muted">
          Download a copy of all your stored data or permanently delete your account and uploaded
          PDFs. Review the full <Link to="/privacy">Privacy Policy</Link>.
        </p>

        <div className="hero-actions" style={{ marginTop: "0.9rem" }}>
          <button
            type="button"
            className="button button-secondary"
            onClick={handleExport}
            disabled={exporting}
          >
            {exporting ? "Preparing export..." : "Download My Data (JSON)"}
          </button>
        </div>

        <form onSubmit={handleDeleteAccount} className="delete-box">
          <p className="small err-text">
            <strong>Danger zone:</strong> Deleting your account permanently erases all uploaded
            PDFs, chunks, quizzes, scores, and revision history.
          </p>
          <div className="search-row">
            <input
              type="text"
              value={deleteConfirm}
              onChange={(e) => setDeleteConfirm(e.target.value)}
              placeholder="Type DELETE to confirm"
              aria-label="Type DELETE to confirm account deletion"
            />
            <button type="submit" className="button button-danger" disabled={deleting}>
              {deleting ? "Deleting..." : "Delete Account"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
