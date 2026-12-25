import { Link } from "react-router-dom";

export default function Privacy() {
  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">Privacy Policy · DPDP Act (India)</p>
        <h1>Your privacy &amp; data rights</h1>
        <p className="muted">
          Policy version <strong>1.0</strong> · Applies to AI Study Coach (for GATE EE aspirants
          aged 18 and older).
        </p>

        <div className="stack-md" style={{ marginTop: "1.25rem" }}>
          <div>
            <h2>1. Who can use AI Study Coach</h2>
            <p className="muted feature-copy">
              This service is intended strictly for students aged <strong>18 years or older</strong>.
              During sign-in, you must confirm your age and consent to this policy before accessing
              your account.
            </p>
          </div>

          <div>
            <h2>2. What data we collect</h2>
            <ul className="checklist">
              <li>
                <strong>Account identity:</strong> Your Google account ID, email address, display
                name, and profile picture from Google Sign-In.
              </li>
              <li>
                <strong>Study content:</strong> Text-based PDF notes you upload (up to 10 MB),
                extracted page text, semantic search embeddings, questions you ask, quizzes, scores,
                question reports, and spaced-repetition revision schedules.
              </li>
              <li>
                <strong>Preferences &amp; consent:</strong> Your email reminder opt-in/opt-out
                setting, daily AI usage count, consent timestamp, and beta feedback messages.
              </li>
            </ul>
          </div>

          <div>
            <h2>3. How your data is used &amp; processed</h2>
            <ul className="checklist">
              <li>
                Your PDFs and scores are stored privately so only your authenticated account can
                read or delete them.
              </li>
              <li>
                When you use <strong>Ask Notes</strong> or <strong>Auto Quiz</strong>, relevant text
                excerpts from your notes are sent to <strong>Groq</strong> to generate answers or
                MCQs.
              </li>
              <li>
                Shared quiz links expose only that quiz&apos;s questions, explanations, and source
                page numbers — never your PDFs, email, or other study history.
              </li>
              <li>We do not sell your personal data or use it for third-party advertising.</li>
            </ul>
          </div>

          <div>
            <h2>4. Your rights under India&apos;s DPDP Act</h2>
            <ul className="checklist">
              <li>
                <strong>Right to withdraw consent / opt out:</strong> Turn off email reminders
                anytime in <strong>Progress</strong>.
              </li>
              <li>
                <strong>Right to access &amp; export:</strong> Download a JSON copy of all your data
                from <strong>Progress → Privacy &amp; Account</strong>.
              </li>
              <li>
                <strong>Right to erasure (account deletion):</strong> Permanently delete your
                account data and all uploaded PDFs from <strong>Progress → Privacy &amp; Account</strong>{" "}
                by typing <code>DELETE</code>.
              </li>
            </ul>
          </div>

          <div>
            <h2>5. Security &amp; limits</h2>
            <p className="muted feature-copy">
              All API requests use verified Google ID tokens. Secret keys are kept strictly on the
              server (never in browser code or GitHub). Daily AI limits and monthly caps protect
              service reliability and prevent abuse.
            </p>
          </div>
        </div>

        <div className="hero-actions" style={{ marginTop: "1.5rem" }}>
          <Link to="/" className="button button-secondary">
            Back to Home
          </Link>
        </div>
      </section>
    </div>
  );
}
