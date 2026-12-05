"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";

type Json = Record<string, any>;
type Section = "profile" | "targets" | "shortlist" | "draft" | "outreach" | "evaluation";

const SECTIONS: { id: Section; label: string; icon: string }[] = [
  { id: "profile", label: "Profile", icon: "01" },
  { id: "targets", label: "Targets", icon: "02" },
  { id: "shortlist", label: "Shortlist", icon: "03" },
  { id: "draft", label: "Outreach draft", icon: "04" },
  { id: "outreach", label: "Tracker", icon: "05" },
  { id: "evaluation", label: "Evaluation", icon: "06" },
];

const FLOW: { id: Section; label: string; n: string }[] = [
  { id: "profile", label: "Profile", n: "01" },
  { id: "targets", label: "Targets", n: "02" },
  { id: "shortlist", label: "Shortlist", n: "03" },
  { id: "draft", label: "Email", n: "04" },
];

const STATUS_LABELS: Record<string, string> = {
  draft_saved: "draft saved",
  sent: "sent",
  replied_interested: "replied · interested",
  replied_apply: "replied · apply",
  replied_no_funding: "no funding",
  replied_decline: "declined",
  replied_auto: "auto-reply",
};

function pct(value: any): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return `${Math.round(Number(value) * 100)}%`;
}

function num(value: any, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(digits);
}

function money(value: any): string {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  if (!n) return "$0";
  return `$${n.toFixed(n < 0.01 ? 5 : 4)}`;
}

function splitList(value: string): string[] {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

async function call<T = Json>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !(init.body instanceof FormData) && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  const response = await fetch(`/api/proxy/${path.replace(/^\/+/, "")}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  let payload: any = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok) {
    throw new Error(payload.detail || payload.reason || `Request failed (${response.status})`);
  }
  return payload as T;
}

function Notice({ message, type }: { message: string; type: string }) {
  if (!message) return null;
  return <div className={`notice ${type}`}>{message}</div>;
}

function SectionHead({ eyebrow, title, body, icon }: { eyebrow: string; title: string; body: string; icon: string }) {
  return (
    <div className="card-head">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h2>{title}</h2>
        <p>{body}</p>
      </div>
      <span className="card-icon">{icon}</span>
    </div>
  );
}

function StatusChip({ status }: { status: string }) {
  const tone =
    status === "replied_interested" || status === "replied_apply"
      ? "good"
      : status === "replied_decline" || status === "replied_no_funding"
        ? "bad"
        : status === "sent"
          ? ""
          : "warn";
  return <span className={`status-chip ${tone}`}>{STATUS_LABELS[status] || status || "unknown"}</span>;
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  return (
    <div className="row" style={{ gap: 8, marginBottom: 4, fontSize: 10, color: "var(--faint)" }}>
      <span style={{ width: 86 }}>{label}</span>
      <span style={{ flex: 1, height: 1, background: "var(--rule)", overflow: "hidden" }}>
        <span
          style={{
            display: "block",
            height: "100%",
            width: `${Math.max(2, Math.min(100, Number(value || 0) * 100))}%`,
            background: "var(--oxblood)",
          }}
        />
      </span>
      <b className="mono" style={{ width: 36, textAlign: "right", color: "var(--muted)" }}>{pct(value)}</b>
    </div>
  );
}

function ClaimPreview({ body, claims }: { body: string; claims: Json[] }) {
  const normalized: Json[] = claims.map((claim: Json) => ({
    ...claim,
    probe: String(claim.text || "").replace(/\s+/g, " ").trim().slice(0, 70),
  }));
  return (
    <div className="preview">
      {body.split("\n").map((line, lineIndex) => (
        <span key={`line-${lineIndex}`}>
          {line.split(/(?<=[.!?])\s+/).map((part, partIndex) => {
            const text = part.replace(/\s+/g, " ").trim();
            const match = normalized.find((claim) => claim.probe && text.includes(claim.probe.slice(0, 45)));
            if (!match) return <span key={`part-${lineIndex}-${partIndex}`}>{part}</span>;
            const kind =
              match.supported === true ? "supported" : match.supported === false ? "unsupported" : "uncited";
            return (
              <span
                className={`claim ${kind}`}
                key={`part-${lineIndex}-${partIndex}`}
                title={match.reason || (match.paper_ids?.length ? `cites ${match.paper_ids.join(", ")}` : "no citation")}
              >
                {part}
              </span>
            );
          })}
          {lineIndex < body.split("\n").length - 1 ? <br /> : null}
        </span>
      ))}
    </div>
  );
}

export default function Dashboard({
  user,
  demo,
  authEnabled,
}: {
  user: { name: string; email: string; image: string };
  demo: boolean;
  authEnabled: boolean;
}) {
  const [section, setSection] = useState<Section>("profile");
  const [health, setHealth] = useState<Json | null>(null);
  const [institutions, setInstitutions] = useState<Json[]>([]);
  const [profileId, setProfileId] = useState<string>("");
  const [profile, setProfile] = useState<Json | null>(null);
  const [profileData, setProfileData] = useState<Json>({});
  const [shortlist, setShortlist] = useState<Json[]>([]);
  const [evidence, setEvidence] = useState<Record<string, Json>>({});
  const [draft, setDraft] = useState<Json | null>(null);
  const [draftMode, setDraftMode] = useState("rag_verified");
  const [dashboard, setDashboard] = useState<Json | null>(null);
  const [evalData, setEvalData] = useState<Json | null>(null);
  const [notice, setNotice] = useState({ message: "", type: "" });
  const [loading, setLoading] = useState("");
  const [selectedCountries, setSelectedCountries] = useState<string[]>([]);
  const [selectedInstitutions, setSelectedInstitutions] = useState<string[]>([]);
  const [targets, setTargets] = useState({ degree: "MS", intake: "Fall 2027", topics: "" });
  const [cvFile, setCvFile] = useState<File | null>(null);
  const [to, setTo] = useState("");

  const flash = (message: string, type = "") => setNotice({ message, type });

  const loadProfile = useCallback(async (id: string) => {
    try {
      const row = await call<Json>(`profiles/${id}`);
      setProfileId(row.id);
      setProfile(row);
      setProfileData(row.data || {});
      setTargets((current) => ({
        ...current,
        degree: row.data?.degree_goal || current.degree,
        topics: (row.data?.research_interests || []).join(", "),
      }));
      localStorage.setItem("prospect.profileId", row.id);
    } catch {
      localStorage.removeItem("prospect.profileId");
    }
  }, []);

  useEffect(() => {
    call<Json>("health").then(setHealth).catch(() => setHealth(null));
    call<Json[]>("institutions").then(setInstitutions).catch(() => setInstitutions([]));
    const saved = localStorage.getItem("prospect.profileId");
    if (saved) loadProfile(saved);
  }, [loadProfile]);

  useEffect(() => {
    if (section === "outreach" && profileId) {
      call<Json>(`profiles/${profileId}/dashboard`).then(setDashboard).catch((error) => flash(error.message, "error"));
    }
    if (section === "evaluation") {
      call<Json>("eval/summary").then(setEvalData).catch((error) => flash(error.message, "error"));
    }
  }, [section, profileId]);

  const countries = useMemo(
    () => [...new Set(institutions.map((item) => item.country).filter(Boolean))].sort(),
    [institutions],
  );

  const healthPill = useMemo(() => {
    if (!health) return { label: "API offline", tone: "bad" };
    if (health.gmail_mode === "gmail") return { label: "Gmail drafts connected", tone: "good" };
    if (health.llm === "none") return { label: "Offline-safe demo", tone: "" };
    return { label: `${health.llm} · local outbox`, tone: "good" };
  }, [health]);

  async function uploadCv() {
    if (!cvFile) return flash("Choose a PDF CV first.", "error");
    setLoading("upload");
    try {
      const form = new FormData();
      form.append("file", cvFile);
      const row = await call<Json>("profiles", { method: "POST", body: form });
      setProfile(row);
      setProfileId(row.id);
      setProfileData(row.data || {});
      setTargets((current) => ({
        ...current,
        degree: row.data?.degree_goal || current.degree,
        topics: (row.data?.research_interests || []).join(", "),
      }));
      localStorage.setItem("prospect.profileId", row.id);
      flash("Profile extracted. Review every field and confirm.", "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function confirmProfile() {
    if (!profileId) return;
    setLoading("confirm");
    try {
      const row = await call<Json>(`profiles/${profileId}/confirm`, {
        method: "PUT",
        body: JSON.stringify(profileData),
      });
      setProfile(row);
      setProfileData(row.data || {});
      setTargets((current) => ({
        ...current,
        degree: row.data?.degree_goal || current.degree,
        topics: (row.data?.research_interests || []).join(", "),
      }));
      setSection("targets");
      flash("Profile confirmed. Choose your targets.", "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function buildShortlist() {
    if (!profileId) return;
    setLoading("shortlist");
    try {
      await call<Json>(`profiles/${profileId}/targets`, {
        method: "PUT",
        body: JSON.stringify({
          countries: selectedCountries,
          institution_ids: selectedInstitutions,
          topics: splitList(targets.topics),
          degree: targets.degree,
          intake: targets.intake,
        }),
      });
      const rows = await call<Json[]>(`profiles/${profileId}/shortlist`, {
        method: "POST",
        body: JSON.stringify({ method: "hybrid_rerank", top: 10 }),
      });
      setShortlist(rows);
      setSection("shortlist");
      flash(`Found ${rows.length} potential supervisor match(es).`, "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function showEvidence(row: Json) {
    setLoading(`evidence-${row.id}`);
    try {
      const exp = await call<Json>(`shortlists/${row.id}/explain`, { method: "POST" });
      setEvidence((current) => ({ ...current, [row.id]: exp }));
    } catch (error: any) {
      setEvidence((current) => ({ ...current, [row.id]: { error: error.message } }));
      flash(error.message, "error");
    } finally {
      setLoading("");
      requestAnimationFrame(() => {
        document.getElementById(`evidence-${row.id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }
  }

  async function makeDraft(row: Json) {
    setLoading(`draft-${row.id}`);
    try {
      const result = await call<Json>(`shortlists/${row.id}/draft`, {
        method: "POST",
        body: JSON.stringify({ mode: draftMode }),
      });
      setDraft(result);
      setSection("draft");
      flash("Draft is ready for your review.", "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function regenerateDraft() {
    if (!draft?.shortlist_id) return;
    setLoading("regenerate");
    try {
      const result = await call<Json>(`shortlists/${draft.shortlist_id}/draft`, {
        method: "POST",
        body: JSON.stringify({ mode: draftMode }),
      });
      setDraft(result);
      flash("Draft regenerated with the selected condition.", "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function approveDraft() {
    if (!draft?.id) return;
    setLoading("approve");
    try {
      const result = await call<Json>(`drafts/${draft.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ to }),
      });
      setDraft(result);
      flash(
        `Saved as a ${result.gmail_mode === "gmail" ? "Gmail" : "local outbox"} draft (${result.gmail_id}). It was not sent.`,
        "success",
      );
      const data = await call<Json>(`profiles/${profileId}/dashboard`);
      setDashboard(data);
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function markSent(item: Json) {
    setLoading(`sent-${item.id}`);
    try {
      await call<Json>(`outreach/${item.id}/sent`, { method: "POST", body: JSON.stringify({ days: 10 }) });
      flash("Marked sent. A 10-day follow-up reminder was created.", "success");
      const data = await call<Json>(`profiles/${profileId}/dashboard`);
      setDashboard(data);
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function confirmReply(item: Json) {
    setLoading(`reply-${item.id}`);
    try {
      await call<Json>(`outreach/${item.id}/confirm-reply`, {
        method: "POST",
        body: JSON.stringify({ status: item.suggested_status, reply_label: item.suggested_reply_label || "" }),
      });
      flash("Reply status confirmed.", "success");
      const data = await call<Json>(`profiles/${profileId}/dashboard`);
      setDashboard(data);
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function syncReplies() {
    if (!profileId) return;
    setLoading("sync");
    try {
      const result = await call<Json>(`profiles/${profileId}/sync-replies`, { method: "POST" });
      const changed = (result.updated || []).filter((item: Json) => item.suggested).length;
      flash(changed ? `${changed} reply suggestion(s) ready for confirmation.` : "No new replies found in tracked threads.", changed ? "success" : "");
      const data = await call<Json>(`profiles/${profileId}/dashboard`);
      setDashboard(data);
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  async function deleteData() {
    if (!profileId) return;
    if (!window.confirm("Delete this profile, shortlist, drafts, outreach rows and reminders? This cannot be undone.")) return;
    setLoading("delete");
    try {
      await call<Json>(`profiles/${profileId}`, { method: "DELETE" });
      localStorage.removeItem("prospect.profileId");
      setProfileId("");
      setProfile(null);
      setProfileData({});
      setShortlist([]);
      setDraft(null);
      setDashboard(null);
      setSection("profile");
      flash("Your profile and related data were deleted.", "success");
    } catch (error: any) {
      flash(error.message, "error");
    } finally {
      setLoading("");
    }
  }

  const activeTitle = SECTIONS.find((item) => item.id === section)?.label || "Profile";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="sidebar-brand" href="/">
          <span className="brand-mark">P</span>
          <span>PROSPECT</span>
        </Link>
        <nav className="sidebar-nav">
          <div className="nav-label">Workflow</div>
          {SECTIONS.slice(0, 4).map((item) => (
            <button
              key={item.id}
              className={`sidebar-link ${section === item.id ? "active" : ""}`}
              onClick={() => setSection(item.id)}
            >
              <span>{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
          <div className="nav-label">Manage</div>
          {SECTIONS.slice(4).map((item) => (
            <button
              key={item.id}
              className={`sidebar-link ${section === item.id ? "active" : ""}`}
              onClick={() => setSection(item.id)}
            >
              <span>{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className={`pill ${healthPill.tone}`}>{healthPill.label}</span>
          <div className="user-chip">
            {user.image ? <img src={user.image} alt="" /> : <span className="brand-mark" style={{ width: 26, height: 26, fontSize: 16 }}>P</span>}
            <span>{user.email}</span>
          </div>
          {demo && authEnabled && (
            <Link className="btn btn-secondary btn-sm" href="/login">Sign in</Link>
          )}
          {demo && !authEnabled && <span className="small faint">Demo mode · local data</span>}
          {!demo && (
            <Link className="btn btn-secondary btn-sm" href="/api/auth/signout">Sign out</Link>
          )}
        </div>
      </aside>

      <main className="main">
        <div className="topline">
          <h1>{activeTitle}</h1>
          <span className="spacer" />
          {demo && <span className="pill">demo mode</span>}
          <a className="nav-link" href="/docs" target="_blank" rel="noreferrer">API docs ↗</a>
        </div>

        <div className="content">
          {FLOW.some((item) => item.id === section) && (
            <div className="flow-strip" aria-label="Workflow progress">
              {FLOW.map((item, index) => {
                const current = FLOW.findIndex((f) => f.id === section);
                const done = index < current;
                return (
                  <button
                    key={item.id}
                    className={`flow-step ${item.id === section ? "active" : ""} ${done ? "done" : ""}`}
                    onClick={() => setSection(item.id)}
                    type="button"
                  >
                    <span>{item.n}</span>
                    <b>{item.label}</b>
                  </button>
                );
              })}
            </div>
          )}
          <Notice message={notice.message} type={notice.type} />

          {section === "profile" && (
            <>
              <section className="card">
                <SectionHead
                  eyebrow="STEP 01 · F1"
                  title="Start with your CV"
                  body="Upload a text-based PDF. PROSPECT extracts a structured profile, then you review and edit every field before it is used."
                  icon="↗"
                />
                <div className="upload-zone">
                  <span className="upload-icon">↑</span>
                  <div style={{ flex: 1 }}>
                    <strong>{cvFile ? cvFile.name : "Choose a PDF CV"}</strong>
                    <small>Maximum 12 MB · text-based PDF</small>
                  </div>
                  <input
                    id="cv"
                    type="file"
                    accept="application/pdf,.pdf"
                    hidden
                    onChange={(event) => setCvFile(event.target.files?.[0] || null)}
                  />
                  <label className="btn btn-secondary" htmlFor="cv">Browse</label>
                  <button className="btn btn-primary" onClick={uploadCv} disabled={!cvFile || loading === "upload"}>
                    {loading === "upload" ? "Reading your CV…" : "Extract profile →"}
                  </button>
                </div>
              </section>

              {profile && (
                <section className="card">
                  <div className="card-head">
                    <div>
                      <div className="eyebrow">REVIEW</div>
                      <h2>Confirm your profile</h2>
                      <p>These fields drive retrieval and drafting. Correct anything the parser missed.</p>
                    </div>
                  </div>
                  <div className="grid-2">
                    <label className="field">Full name
                      <input className="input" value={profileData.name || ""} onChange={(e) => setProfileData({ ...profileData, name: e.target.value })} />
                    </label>
                    <label className="field">Email
                      <input className="input" type="email" value={profileData.email || ""} onChange={(e) => setProfileData({ ...profileData, email: e.target.value })} />
                    </label>
                    <label className="field">Degree goal
                      <select className="select" value={profileData.degree_goal || "MS"} onChange={(e) => setProfileData({ ...profileData, degree_goal: e.target.value })}>
                        <option>MS</option><option>MSc</option><option>MASc</option><option>PhD</option>
                      </select>
                    </label>
                    <label className="field">Research interests
                      <input className="input" value={(profileData.research_interests || []).join(", ")} onChange={(e) => setProfileData({ ...profileData, research_interests: splitList(e.target.value) })} />
                    </label>
                    <label className="field">Skills
                      <input className="input" value={(profileData.skills || []).join(", ")} onChange={(e) => setProfileData({ ...profileData, skills: splitList(e.target.value) })} />
                    </label>
                    <label className="field">Summary
                      <textarea className="textarea" value={profileData.summary || ""} onChange={(e) => setProfileData({ ...profileData, summary: e.target.value })} />
                    </label>
                  </div>
                  <button className="btn btn-primary" onClick={confirmProfile} disabled={loading === "confirm"}>
                    {loading === "confirm" ? "Saving…" : "Confirm profile →"}
                  </button>
                </section>
              )}
            </>
          )}

          {section === "targets" && (
            <section className="card">
              <SectionHead
                eyebrow="STEP 02 · F2"
                title="Where do you want to go?"
                body="Choose countries or institutions and confirm the topics that should drive the ranking."
                icon="◎"
              />
              <div className="grid-2">
                <label className="field">Degree
                  <select className="select" value={targets.degree} onChange={(e) => setTargets({ ...targets, degree: e.target.value })}>
                    <option>MS</option><option>MSc</option><option>MASc</option><option>PhD</option>
                  </select>
                </label>
                <label className="field">Intake
                  <input className="input" value={targets.intake} onChange={(e) => setTargets({ ...targets, intake: e.target.value })} />
                </label>
              </div>
              <label className="field">Research topics <small>Separate with commas</small>
                <textarea className="textarea" value={targets.topics} onChange={(e) => setTargets({ ...targets, topics: e.target.value })} />
              </label>
              <div className="field">Countries</div>
              <div className="row" style={{ marginBottom: 14 }}>
                {countries.map((code) => {
                  const active = selectedCountries.includes(code);
                  return (
                    <button
                      key={code}
                      className={`tag`}
                      style={active ? { borderColor: "var(--oxblood)", color: "var(--oxblood)", background: "transparent" } : {}}
                      onClick={() => setSelectedCountries(active ? selectedCountries.filter((x) => x !== code) : [...selectedCountries, code])}
                    >
                      {code}
                    </button>
                  );
                })}
              </div>
              <div className="field">Institutions <small>Leave blank to use the selected countries</small></div>
              <div className="grid-2" style={{ maxHeight: 260, overflow: "auto", marginBottom: 16 }}>
                {institutions.map((institution) => {
                  const active = selectedInstitutions.includes(institution.id);
                  return (
                    <button
                      key={institution.id}
                      className="tag"
                      style={{ textAlign: "left", padding: "8px 10px", ...(active ? { borderColor: "var(--oxblood)", color: "var(--oxblood)", background: "transparent" } : {}) }}
                      onClick={() => setSelectedInstitutions(active ? selectedInstitutions.filter((x) => x !== institution.id) : [...selectedInstitutions, institution.id])}
                    >
                      {institution.name} · {institution.country}
                    </button>
                  );
                })}
              </div>
              <button className="btn btn-primary" onClick={buildShortlist} disabled={loading === "shortlist"}>
                {loading === "shortlist" ? "Finding and ranking…" : "Build my shortlist →"}
              </button>
            </section>
          )}

          {section === "shortlist" && (
            <section className="card">
              <SectionHead
                eyebrow="STEP 03 · F3 / F4"
                title="Your research matches"
                body="Ranked by research fit, recent publication activity, and match evidence. Open the evidence to see the cited papers."
                icon="⌕"
              />
              {!shortlist.length && <div className="empty">Build a shortlist from the Targets step first.</div>}
              <div className="match-list">
                {shortlist.map((row) => {
                  const professor = row.professor || {};
                  const exp = evidence[row.id];
                  return (
                    <article className="match-card" key={row.id}>
                      <div className="match-head">
                        <div>
                          <div className="match-name">{professor.name}</div>
                          <div className="match-sub">{professor.institution} · {professor.country} · last publication {professor.last_pub_year || "n/a"}</div>
                        </div>
                        <span className="score-pill">MATCH {pct(row.score)}</span>
                      </div>
                      <div className="tags">
                        {(professor.topics || []).slice(0, 5).map((topic: Json) => (
                          <span className="tag" key={topic.name || topic}>{topic.name || topic}</span>
                        ))}
                      </div>
                      <ScoreBar label="research fit" value={row.fit} />
                      <ScoreBar label="recency" value={row.recency} />
                      <ScoreBar label="activity" value={row.activity} />
                      <div className="match-actions">
                        <button className="btn btn-secondary btn-sm" onClick={() => showEvidence(row)} disabled={loading === `evidence-${row.id}`}>
                          {loading === `evidence-${row.id}` ? "Checking…" : exp ? "Refresh evidence" : "Show evidence"}
                        </button>
                        <button className="btn btn-primary btn-sm" onClick={() => makeDraft(row)} disabled={loading === `draft-${row.id}`}>
                          {loading === `draft-${row.id}` ? "Writing…" : "Draft email"}
                        </button>
                        {professor.homepage && <a className="btn btn-ghost btn-sm" href={professor.homepage} target="_blank" rel="noreferrer">Faculty page ↗</a>}
                      </div>
                      {exp && (
                        <div className="explanation" id={`evidence-${row.id}`}>
                          {exp.error ? (
                            <div className="notice error" style={{ marginBottom: 0 }}>
                              Could not load evidence: {exp.error}
                            </div>
                          ) : (
                            <>
                              <div className="eyebrow" style={{ marginBottom: 7 }}>Evidence from recent papers</div>
                              <p style={{ marginBottom: 8 }}>{exp.text}</p>
                              <div className="citation-list">
                                {(exp.citations || []).map((cite: Json) => (
                                  <a className="citation" key={cite.paper_id} href={cite.url || `https://openalex.org/${cite.paper_id}`} target="_blank" rel="noreferrer">
                                    {cite.title}{cite.year ? ` (${cite.year})` : ""} ↗
                                  </a>
                                ))}
                              </div>
                              {!exp.verified && <div className="notice error" style={{ marginTop: 10, marginBottom: 0 }}>Some explanation sentences could not be verified.</div>}
                            </>
                          )}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            </section>
          )}

          {section === "draft" && (
            <section className="card">
              <SectionHead
                eyebrow="STEP 04 · F5 / F6"
                title="Prepare your outreach"
                body="Generated claims are checked against the cited abstracts. Review the email, inspect every flagged sentence, then approve a Gmail draft."
                icon="✉"
              />
              {!draft && <div className="empty">Choose “Draft email” on a supervisor card to start.</div>}
              {draft && (
                <>
                  <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
                    <label className="field" style={{ minWidth: 260, marginBottom: 0 }}>Draft condition
                      <select className="select" value={draftMode} onChange={(e) => setDraftMode(e.target.value)}>
                        <option value="rag_verified">RAG + verifier (product)</option>
                        <option value="rag">RAG only (ablation)</option>
                        <option value="no_retrieval">No retrieval (ablation)</option>
                      </select>
                    </label>
                    <button className="btn btn-secondary" onClick={regenerateDraft} disabled={loading === "regenerate"}>
                      {loading === "regenerate" ? "Regenerating…" : "Regenerate"}
                    </button>
                  </div>
                  <div className="grid-2">
                    <label className="field">To
                      <input className="input" type="email" placeholder="professor@university.edu" value={to} onChange={(e) => setTo(e.target.value)} />
                    </label>
                    <label className="field">Subject
                      <input className="input" value={draft.subject || ""} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} />
                    </label>
                  </div>
                  <div className="draft-grid">
                    <label className="field">Email body
                      <textarea className="textarea" rows={14} value={draft.body || ""} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
                    </label>
                    <div>
                      <div className="field" style={{ marginBottom: 6 }}>Claim-checked preview</div>
                      <ClaimPreview body={draft.body || ""} claims={draft.claims || []} />
                    </div>
                  </div>
                  <div className="legend">
                    <span><i className="swatch supported" /> supported</span>
                    <span><i className="swatch unsupported" /> unsupported / needs review</span>
                    <span><i className="swatch uncited" /> claim without a citation</span>
                  </div>
                  <div className="row" style={{ marginBottom: 12 }}>
                    <span className={`status-chip ${draft.verified ? "good" : "warn"}`}>
                      {draft.verified ? "Claims checked against cited papers" : `${draft.unsupported || 0} unsupported claim(s) flagged`}
                    </span>
                    <span className="status-chip">{draft.word_count || 0} words</span>
                    <span className="status-chip">mode: {draft.mode || "rag_verified"}</span>
                    <span className="status-chip">{num(draft.latency_ms, 0)} ms</span>
                    <span className="status-chip">{money(draft.cost_usd)}</span>
                    {draft.regenerated && <span className="status-chip">regenerated once</span>}
                    {draft.banned_phrases?.length > 0 && <span className="status-chip bad">style flags: {draft.banned_phrases.join(", ")}</span>}
                  </div>
                  <div className="table-wrap" style={{ marginBottom: 14 }}>
                    <table className="claims">
                      <thead><tr><th>Claim</th><th>Support</th><th>Score</th><th>Reason / evidence</th></tr></thead>
                      <tbody>
                        {(draft.claims || []).map((claim: Json, index: number) => {
                          const kind = claim.supported === true ? "supported" : claim.supported === false ? "unsupported" : "uncited";
                          return (
                            <tr key={index}>
                              <td>{claim.text}</td>
                              <td><span className={`status-chip ${kind === "supported" ? "good" : kind === "unsupported" ? "bad" : "warn"}`}>{kind}</span></td>
                              <td className="mono">{num(claim.support_score, 2)}</td>
                              <td className="muted">
                                {claim.reason || "—"}
                                {claim.evidence_sentence && <blockquote>{claim.evidence_sentence}</blockquote>}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <button className="btn btn-primary" onClick={approveDraft} disabled={loading === "approve" || !!draft.gmail_id}>
                    {draft.gmail_id ? "Draft saved · not sent" : loading === "approve" ? "Saving draft…" : "Save as a Gmail draft →"}
                  </button>
                  {draft.gmail_id && (
                    <button className="btn btn-secondary" style={{ marginLeft: 8 }} onClick={() => setSection("outreach")}>
                      Open tracker →
                    </button>
                  )}
                </>
              )}
            </section>
          )}

          {section === "outreach" && (
            <section className="card">
              <SectionHead
                eyebrow="F8"
                title="Outreach tracker"
                body="Every draft, sent date, reply classification and 10-day follow-up in one place. Suggested status changes wait for your confirmation."
                icon="▤"
              />
              {!dashboard ? (
                <div className="empty">{profileId ? "Loading tracker…" : "Complete the workflow first to create outreach items."}</div>
              ) : (
                <>
                  <div className="summary-grid">
                    <div className="summary-card"><b>{(dashboard.drafts || []).length}</b><span>Drafts</span></div>
                    <div className="summary-card"><b>{(dashboard.outreach || []).length}</b><span>In outreach</span></div>
                    <div className="summary-card"><b>{dashboard.status_counts?.sent || 0}</b><span>Sent</span></div>
                    <div className="summary-card"><b>{dashboard.pending_replies || 0}</b><span>Replies to confirm</span></div>
                  </div>
                  <p className="small faint">
                    Gmail: {dashboard.gmail_mode === "gmail" ? "connected (drafts only)" : "local outbox"} ·
                    Calendar: {dashboard.calendar_mode === "google_calendar" ? "connected" : "local outbox"}
                  </p>
                  <div className="table-wrap">
                    <table className="data">
                      <thead><tr><th>Professor</th><th>Status</th><th>Sent</th><th>Follow-up</th><th>Reply</th><th>Next action</th><th /></tr></thead>
                      <tbody>
                        {(dashboard.outreach || []).map((item: Json) => (
                          <tr key={item.id}>
                            <td><strong>{item.professor_name || "—"}</strong><small>{item.institution}</small></td>
                            <td><StatusChip status={item.status} /></td>
                            <td>{item.sent_at || "—"}</td>
                            <td>{item.follow_up_at || "—"}</td>
                            <td>
                              {item.suggested_status ? (
                                <>
                                  <span className="small" style={{ color: "var(--ochre)", display: "block", marginBottom: 4 }}>
                                    suggested: {item.suggested_reply_label || item.suggested_status}
                                  </span>
                                  <button className="btn btn-secondary btn-sm" onClick={() => confirmReply(item)} disabled={loading === `reply-${item.id}`}>Confirm</button>
                                </>
                              ) : <span className="faint">{item.reply_label || "—"}</span>}
                            </td>
                            <td className="muted">{item.next_action || "—"}</td>
                            <td>
                              {item.status === "draft_saved" && (
                                <button className="btn btn-secondary btn-sm" onClick={() => markSent(item)} disabled={loading === `sent-${item.id}`}>Mark sent</button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="row" style={{ marginTop: 12 }}>
                    <button className="btn btn-secondary" onClick={syncReplies} disabled={loading === "sync"}>
                      {loading === "sync" ? "Reading threads…" : "Sync tracked replies"}
                    </button>
                    <button className="btn btn-danger" onClick={deleteData} disabled={loading === "delete"}>Delete my data</button>
                  </div>
                  <h3 style={{ font: "600 16px var(--serif)", marginTop: 22 }}>Follow-up reminders</h3>
                  {!(dashboard.reminders || []).length && <div className="empty">No reminders yet. Mark a draft as sent to schedule one.</div>}
                  <div style={{ display: "grid", gap: 6 }}>
                    {(dashboard.reminders || []).map((item: Json, index: number) => (
                      <div key={index} className="row" style={{ justifyContent: "space-between", borderTop: "1px solid var(--rule)", borderLeft: "2px solid var(--oxblood)", borderRadius: 0, background: "transparent", padding: "8px 10px", fontSize: 11 }}>
                        <b>{item.summary || "Follow up"}</b>
                        <span className="mono faint">{item.start?.date || item.start || item.date || "—"}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </section>
          )}

          {section === "evaluation" && (
            <section className="card">
              <SectionHead
                eyebrow="LIVE RESULTS"
                title="AI evaluation dashboard"
                body="Every number is read from the latest run in results/. Deterministic rows are marked as such; the harness never invents a metric."
                icon="▥"
              />
              {!evalData?.available ? (
                <div className="empty">{evalData?.note || "Loading evaluation results…"}</div>
              ) : (
                <>
                  <div className="row" style={{ marginBottom: 12 }}>
                    <span className="status-chip good">run {evalData.generated_at}</span>
                    <span className="status-chip">provider: {evalData.provider?.choice || "none"}</span>
                    <span className="status-chip">trace events: {evalData.trace_summary?.events ?? "—"}</span>
                  </div>
                  <div className="eval-grid">
                    <EvalT1 data={evalData.t1} />
                    <EvalT2 data={evalData.t2} />
                    <EvalF4 data={evalData.f4} />
                    <EvalT3 data={evalData.t3} />
                    <EvalT4 data={evalData.t4} />
                  </div>
                  <div className="grid-2" style={{ marginTop: 12 }}>
                    <div className="eval-card">
                      <h3>Datasets</h3>
                      {Object.entries(evalData.datasets || {}).map(([key, value]) => (
                        <div className="row" key={key} style={{ justifyContent: "space-between", borderBottom: "1px solid var(--rule)", padding: "5px 0", fontSize: 11 }}>
                          <span className="muted">{key}</span><b className="mono">{String(value)}</b>
                        </div>
                      ))}
                    </div>
                    <div className="eval-card">
                      <h3>Traces &amp; cost</h3>
                      <div className="row" style={{ justifyContent: "space-between", fontSize: 11 }}><span className="muted">events</span><b className="mono">{evalData.trace_summary?.events ?? "—"}</b></div>
                      <div className="row" style={{ justifyContent: "space-between", fontSize: 11 }}><span className="muted">p50 latency</span><b className="mono">{num(evalData.trace_summary?.p50_ms, 0)} ms</b></div>
                      <div className="row" style={{ justifyContent: "space-between", fontSize: 11 }}><span className="muted">p95 latency</span><b className="mono">{num(evalData.trace_summary?.p95_ms, 0)} ms</b></div>
                      <div className="row" style={{ justifyContent: "space-between", fontSize: 11 }}><span className="muted">total cost</span><b className="mono">{money(evalData.trace_summary?.total_cost_usd)}</b></div>
                      <div className="row" style={{ justifyContent: "space-between", fontSize: 11 }}><span className="muted">failed events</span><b className="mono">{evalData.trace_summary?.failed ?? "—"}</b></div>
                    </div>
                  </div>
                  <div style={{ marginTop: 14 }}>
                    {evalData.provider?.choice === "none" && <p className="small muted">This run used deterministic offline components. Set GEMINI_API_KEY or PROSPECT_LLM=hf for real-model rows.</p>}
                    {evalData.t1?.dense_available === false && <p className="small muted">Dense retrieval was unavailable in this environment; only BM25 was evaluated locally.</p>}
                    {evalData.t2?.note && <p className="small muted">{evalData.t2.note}</p>}
                    {evalData.t4?.note && <p className="small muted">{evalData.t4.note}</p>}
                  </div>
                </>
              )}
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function EvalT1({ data }: { data: Json }) {
  return (
    <article className="eval-card">
      <h3>T1 · Retrieval</h3>
      <p className="eval-sub">{data?.label_type || "silver labels"} · {data?.usable_examples ?? 0} usable seeds</p>
      <div className="metrics">
        <div className="metric"><b>{data?.usable_examples ?? "—"}</b><span>usable seeds</span></div>
        <div className="metric"><b>{data?.dense_available ? "yes" : "no"}</b><span>dense available</span></div>
      </div>
      <table className="mini">
        <thead><tr><th>method</th><th>nDCG@10</th><th>MRR</th><th>p50 ms</th></tr></thead>
        <tbody>
          {Object.entries(data?.methods || {}).map(([name, m]: [string, any]) => (
            <tr key={name}><td>{name}</td><td>{num(m.ndcg_at_10, 3)}</td><td>{num(m.mrr, 3)}</td><td>{num(m.latency_ms, 1)}</td></tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}

function EvalT2({ data }: { data: Json }) {
  return (
    <article className="eval-card">
      <h3>T2 · Grounded drafting</h3>
      <p className="eval-sub">{data?.examples ?? 0} examples · human ratings pending</p>
      <table className="mini">
        <thead><tr><th>condition</th><th>unsupported</th><th>words</th><th>p95 ms</th></tr></thead>
        <tbody>
          {Object.entries(data?.modes || {}).map(([name, m]: [string, any]) => (
            <tr key={name}><td>{name}</td><td>{m.unsupported_claim_rate === null ? "n/a" : pct(m.unsupported_claim_rate)}</td><td>{num(m.mean_words, 0)}</td><td>{num(m.latency?.p95_ms, 1)}</td></tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}

function EvalF4({ data }: { data: Json }) {
  return (
    <article className="eval-card">
      <h3>F4 · Cited explanations</h3>
      <p className="eval-sub">{data?.examples ?? 0} examples · deterministic checks</p>
      <div className="metrics">
        <div className="metric"><b>{pct(data?.verified_rate)}</b><span>verified</span></div>
        <div className="metric"><b>{num(data?.mean_citation_correctness, 3)}</b><span>citation correctness</span></div>
        <div className="metric"><b>{num(data?.mean_groundedness, 3)}</b><span>groundedness</span></div>
        <div className="metric"><b>{num(data?.latency?.p95_ms, 1)}</b><span>p95 ms</span></div>
      </div>
    </article>
  );
}

function EvalT3({ data }: { data: Json }) {
  return (
    <article className="eval-card">
      <h3>T3 · Model comparison</h3>
      <p className="eval-sub">{data?.examples_per_model ?? 0} examples per model</p>
      <table className="mini">
        <thead><tr><th>model</th><th>unsupported</th><th>verified</th><th>p95 ms</th></tr></thead>
        <tbody>
          {Object.entries(data?.models || {}).map(([name, m]: [string, any]) => (
            <tr key={name}><td>{name}</td><td>{pct(m.unsupported_claim_rate)}</td><td>{pct(m.verified_rate)}</td><td>{num(m.latency?.p95_ms, 0)}</td></tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}

function EvalT4({ data }: { data: Json }) {
  return (
    <article className="eval-card">
      <h3>T4 · Reply classifier</h3>
      <p className="eval-sub">{data?.test_examples ?? 0} held-out replies · 5 classes</p>
      <table className="mini">
        <thead><tr><th>method</th><th>accuracy</th><th>macro-F1</th></tr></thead>
        <tbody>
          {Object.entries(data?.methods || {}).map(([name, m]: [string, any]) => (
            <tr key={name}><td>{name}</td><td>{pct(m.accuracy)}</td><td>{num(m.macro_f1, 3)}</td></tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}
