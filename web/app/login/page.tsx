import Link from "next/link";
import { redirect } from "next/navigation";
import { signIn, googleConfigured } from "@/auth";

export default function LoginPage() {
  if (!googleConfigured) redirect("/dashboard");
  return (
    <main className="login-page">
      <section className="login-card">
        <Link className="brand" href="/dashboard">
          <span className="brand-mark">P</span>
          <span>PROSPECT</span>
        </Link>
        <h1>Sign in.</h1>
        <p>
          Google sign-in lets PROSPECT create Gmail drafts and read replies in the threads it created.
          It never sends email and never reads unrelated mail.
        </p>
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
        <p className="login-note">
          Scopes: <span className="mono">gmail.compose</span> (drafts only),{" "}
          <span className="mono">gmail.readonly</span> (tracked replies),{" "}
          <span className="mono">calendar.events</span> (follow-up reminders). No send scope.
        </p>
      </section>
    </main>
  );
}
