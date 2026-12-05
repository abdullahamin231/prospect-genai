import Link from "next/link";
import { signIn, googleConfigured } from "@/auth";

export default function LoginPage() {
  return (
    <main className="login-page">
      <section className="login-card">
        <Link className="brand" href="/">
          <span className="brand-mark">P</span>
          <span>PROSPECT</span>
        </Link>
        <h1>Sign in to your research desk.</h1>
        <p>
          PROSPECT uses Google sign-in so it can create Gmail drafts and read replies in the threads it
          created. It never sends email and never reads unrelated mail.
        </p>

        {googleConfigured ? (
          <form
            className="login-actions"
            action={async () => {
              "use server";
              await signIn("google", { redirectTo: "/dashboard" });
            }}
          >
            <button className="btn btn-primary" type="submit">
              Continue with Google <span>→</span>
            </button>
          </form>
        ) : (
          <div className="login-actions">
            <Link className="btn btn-primary" href="/dashboard?demo=1">
              Continue in demo mode <span>→</span>
            </Link>
            <div className="notice" style={{ marginBottom: 0 }}>
              Google OAuth is not configured in this environment. Demo mode uses the local outbox and
              deterministic fallbacks, so you can try the full workflow without credentials.
            </div>
          </div>
        )}

        <p className="login-note">
          Scopes requested: <span className="mono">gmail.compose</span> (create drafts only),
          <span className="mono"> gmail.readonly</span> (replies in tracked threads), and
          <span className="mono"> calendar.events</span> (10-day follow-up reminders). The app does not
          request Google&apos;s Gmail send scope.
        </p>
      </section>
    </main>
  );
}
