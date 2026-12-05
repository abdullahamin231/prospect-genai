import Link from "next/link";
import { auth, googleConfigured } from "@/auth";

const features = [
  ["F1", "CV to profile", "A PDF CV becomes a structured, editable research profile. Deterministic parsing always works; a model normalises it when configured."],
  ["F2–F3", "Targeted discovery", "Choose countries or institutions, then rank professors by research fit, recency and activity over a frozen OpenAlex pilot corpus."],
  ["F4", "Cited explanations", "Every fit explanation points to the professor’s papers. Unsupported sentences are flagged before they reach you."],
  ["F5–F6", "Checked outreach", "Draft a 120–180 word email, verify every claim about the professor, then save a Gmail draft. The system has no send scope."],
  ["F7", "Tracked replies", "Read replies in the threads PROSPECT created, classify the intent, and schedule a 10-day Calendar follow-up."],
  ["F8", "One dashboard", "Drafts, sent dates, replies, reminders and next actions in one place. You confirm every status change."],
];

export default async function Home() {
  const session = await auth();
  return (
    <>
      <header className="landing-nav">
        <Link className="brand" href="/">
          <span className="brand-mark">P</span>
          <span>PROSPECT</span>
        </Link>
        <div className="nav-spacer" />
        <nav className="nav-links">
          <a className="nav-link" href="#features">Features</a>
          <a className="nav-link" href="#evidence">Evidence</a>
          {session?.user ? (
            <Link className="btn btn-primary btn-sm nav-cta" href="/dashboard">Open dashboard</Link>
          ) : (
            <Link className="btn btn-primary btn-sm nav-cta" href="/login">
              {googleConfigured ? "Sign in" : "Try the demo"}
            </Link>
          )}
        </nav>
      </header>

      <main className="landing">
        <section className="landing-hero">
          <div className="eyebrow">YOUR RESEARCH, BETTER MATCHED</div>
          <h1>Find the people behind<br /><em>the papers.</em></h1>
          <p>
            PROSPECT turns your CV into a supervisor shortlist, shows the research behind every match,
            and prepares a grounded outreach email for your review. Every claim about a professor is tied
            to a real paper.
          </p>
          <div className="landing-actions">
            <Link className="btn btn-primary" href={session?.user ? "/dashboard" : "/login"}>
              {session?.user ? "Open dashboard" : googleConfigured ? "Start with my CV" : "Try the demo"} <span>→</span>
            </Link>
            <a className="btn btn-ghost" href="#features">See how it works</a>
          </div>
          <div className="privacy-line">
            <span className="dot" />
            <span>Nothing is sent automatically. You approve every Gmail draft, and the OAuth grant has no send scope.</span>
          </div>
        </section>

        <section className="landing-grid" id="features">
          <div className="feature-grid">
            {features.map(([num, title, body]) => (
              <article className="feature-card" key={num}>
                <div className="num">{num}</div>
                <h3>{title}</h3>
                <p>{body}</p>
              </article>
            ))}
          </div>

          <aside className="preview-card" id="evidence">
            <div className="preview-top">
              <div>
                <div className="preview-name">Prof. Ada Lovelace</div>
                <div className="preview-sub">Test University · Canada · last publication 2025</div>
              </div>
              <span className="score-pill">MATCH 91%</span>
            </div>
            <div className="tags">
              <span className="tag">privacy</span>
              <span className="tag">machine learning</span>
              <span className="tag">differential privacy</span>
            </div>
            <p className="preview-text">
              Your work on differentially private training is close to my interest in privacy-preserving
              machine learning. In particular, the utility/privacy trade-off you report is the problem I
              want to study.
              <a className="preview-cite" href="#evidence">Differentially private training with utility guarantees (2025) ↗</a>
            </p>
            <div className="legend">
              <span><i className="swatch supported" /> supported claim</span>
              <span><i className="swatch unsupported" /> unsupported claim</span>
              <span><i className="swatch uncited" /> uncited claim</span>
            </div>
            <div className="notice success" style={{ marginBottom: 0 }}>
              Claims checked against cited papers. Nothing is sent.
            </div>
          </aside>
        </section>

        <footer className="landing-footer">
          <span>PROSPECT · AI-4009 · Pure Product</span>
          <span>AI suggests. You decide. Never auto-send.</span>
        </footer>
      </main>
    </>
  );
}
