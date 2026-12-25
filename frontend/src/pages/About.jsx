import { Link } from "react-router-dom";

export default function About() {
  return (
    <div className="stack-lg">
      <section className="card">
        <p className="pill">About</p>
        <h1>Built for GATE EE aspirants</h1>
        <p className="lead">
          Many students study hard but score below their potential because they skip revision,
          miss key takeaways, and don&apos;t test themselves regularly. AI Study Coach turns your
          own PDF notes into an active study loop — starting with Control Systems.
        </p>
        <ul className="checklist">
          <li>Private notes: your files and quiz scores belong only to your account.</li>
          <li>Source-grounded answers: every answer points back to a page in your notes.</li>
          <li>Designed for students aged 18+ studying on phone or laptop browsers.</li>
        </ul>
        <div className="hero-actions">
          <Link to="/" className="button">
            Back to Home
          </Link>
        </div>
      </section>
    </div>
  );
}
