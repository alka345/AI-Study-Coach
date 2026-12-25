import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

const FEATURES = [
  {
    title: "Ask My Notes",
    description:
      "Upload your Control Systems PDF notes and get clear answers with exact page citations — or an honest 'not found' when the answer isn't in your notes.",
  },
  {
    title: "Key-Point Highlights",
    description:
      "TextRank marks the most important sentences right on each page so revision takes minutes, not hours.",
  },
  {
    title: "Auto Quiz & Sharing",
    description:
      "Generate 5 MCQs with explanations, source pages, a report button, and shareable quiz links with a leaderboard.",
  },
  {
    title: "Revise Today & Progress",
    description:
      "Spaced repetition brings missed topics back sooner, while the weak-topic dashboard tracks your scores over time.",
  },
];

export default function Home() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const [status, setStatus] = useState("checking");
  const [latencyMs, setLatencyMs] = useState(null);

  const [waitEmail, setWaitEmail] = useState("");
  const [waitName, setWaitName] = useState("");
  const [waitCollege, setWaitCollege] = useState("");
  const [waitAdult, setWaitAdult] = useState(false);
  const [waitBusy, setWaitBusy] = useState(false);
  const [waitNotice, setWaitNotice] = useState("");
  const [waitError, setWaitError] = useState("");

  const referralCode = (searchParams.get("ref") || "").trim();

  const checkBackend = useCallback(async () => {
    setStatus("checking");
    const started = performance.now();

    try {
      await api.health();
      setLatencyMs(Math.round(performance.now() - started));
      setStatus("connected");
    } catch {
      setLatencyMs(null);
      setStatus("offline");
    }
  }, []);

  useEffect(() => {
    checkBackend();
  }, [checkBackend]);

  const handleWaitlist = async (event) => {
    event.preventDefault();
    setWaitError("");
    setWaitNotice("");
    if (!waitAdult) {
      setWaitError("Please confirm that you are aged 18 or older.");
      return;
    }
    setWaitBusy(true);
    try {
      const res = await api.joinWaitlist({
        email: waitEmail.trim(),
        name: waitName.trim() || null,
        college: waitCollege.trim() || null,
        referralCode: referralCode || null,
        confirmedAge18Plus: true,
      });
      setWaitNotice(res.message);
      if (!res.already_registered) {
        setWaitEmail("");
        setWaitName("");
        setWaitCollege("");
      }
    } catch (err) {
      setWaitError(err instanceof Error ? err.message : "Could not join waitlist.");
    } finally {
      setWaitBusy(false);
    }
  };

  return (
    <div className="stack-lg">
      <section className="hero card">
        <p className="pill">GATE EE · Control Systems</p>
        <h1>Turn your own notes into daily scores</h1>
        <p className="lead">
          AI Study Coach helps you search your notes, get source-backed answers with page
          citations, and revise smarter every day.
        </p>
        <div className="hero-actions">
          <Link to={user ? "/dashboard" : "/auth"} className="button">
            {user ? "Go to My Notes" : "Sign in to Upload Notes"}
          </Link>
          <button type="button" className="button button-secondary" onClick={checkBackend}>
            <span className={`dot dot-${status}`} aria-hidden="true" />
            {status === "connected" && `API Online${latencyMs !== null ? ` (${latencyMs} ms)` : ""}`}
            {status === "checking" && "Checking API..."}
            {status === "offline" && "API Offline — Retry"}
          </button>
        </div>
      </section>

      <section className="grid-2" aria-label="Core features">
        {FEATURES.map((feature) => (
          <article key={feature.title} className="card">
            <h2>{feature.title}</h2>
            <p className="muted feature-copy">{feature.description}</p>
          </article>
        ))}
      </section>

      {!user && (
        <section className="card">
          <p className="pill">Early Access</p>
          <h2>Join the GATE EE student list</h2>
          <p className="muted">
            Get notified about free weekly mock tests, leaderboards, and new subjects.
            {referralCode ? ` (Referred by: ${referralCode.toUpperCase()})` : ""}
          </p>

          <form onSubmit={handleWaitlist} className="form-stack">
            <div className="search-row">
              <input
                type="text"
                value={waitName}
                onChange={(e) => setWaitName(e.target.value)}
                placeholder="Your name (optional)"
              />
              <input
                type="text"
                value={waitCollege}
                onChange={(e) => setWaitCollege(e.target.value)}
                placeholder="College (optional)"
              />
              <button type="submit" className="button" disabled={waitBusy}>
                {waitBusy ? "Joining..." : "Join Waitlist"}
              </button>
            </div>
            <input
              type="email"
              required
              value={waitEmail}
              onChange={(e) => setWaitEmail(e.target.value)}
              placeholder="you@example.com"
            />
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={waitAdult}
                onChange={(e) => setWaitAdult(e.target.checked)}
              />
              <span>
                I confirm I am aged 18+ and agree to the <Link to="/privacy">Privacy Policy</Link>.
              </span>
            </label>
          </form>

          {waitError && (
            <div className="notice">
              <p>{waitError}</p>
            </div>
          )}
          {waitNotice && (
            <div className="notice notice-ok">
              <p>{waitNotice}</p>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
