const state = {
  profileId: null,
  profile: null,
  institutions: [],
  currentShortlistId: null,
  currentProfessor: null,
  currentDraft: null,
  health: null,
  unlocked: 1,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const COUNTRY_NAMES = {
  CA: "Canada",
  GB: "United Kingdom",
  DE: "Germany",
  SG: "Singapore",
  AU: "Australia",
  US: "United States",
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clear(node) {
  node.replaceChildren();
}

let noticeTimer = null;

function notice(message, type = "") {
  const box = $("#notice");
  clearTimeout(noticeTimer);
  if (!message) {
    box.hidden = true;
    return;
  }
  box.textContent = message;
  box.className = `notice ${type}`;
  box.title = "Click to dismiss";
  box.hidden = false;
  noticeTimer = setTimeout(() => {
    box.hidden = true;
  }, type === "error" ? 9000 : 5200);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok) {
    const detail = payload.detail || payload.reason || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return payload;
}

function busy(button, active, label) {
  if (active) {
    button.dataset.label = button.textContent;
    button.disabled = true;
    button.textContent = label;
  } else {
    button.disabled = false;
    button.textContent = button.dataset.label || label;
  }
}

function listValue(selector) {
  return $(selector).value.split(",").map((item) => item.trim()).filter(Boolean);
}

function pct(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return `${Math.round(Number(value) * 100)}%`;
}

function num(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(digits);
}

function money(value) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  if (n === 0) return "$0";
  return `$${n.toFixed(n < 0.01 ? 5 : 4)}`;
}

function countryName(code) {
  return COUNTRY_NAMES[code] || code || "";
}

const STEP_PANELS = { 1: "profile-panel", 2: "targets-panel", 3: "shortlist-panel", 4: "drafts-panel" };
const STEP_HINTS = {
  1: "Step 1 of 4 · Upload your CV, check the extracted fields, then confirm.",
  2: "Step 2 of 4 · Choose where you want to go, then build the shortlist.",
  3: "Step 3 of 4 · Read the evidence for a match, then write one email.",
  4: "Step 4 of 4 · Review every flagged claim, then save a Gmail draft. It is never sent.",
};

function scrollToAnchor(node, block = "start") {
  if (!node) return;
  node.scrollIntoView({ behavior: "smooth", block });
}

/**
 * Only one workflow panel is visible at a time. The step rail is the map, so a
 * student always knows where they are and can go back without hunting.
 */
function setStep(number, { scroll = true, focus = false } = {}) {
  const step = Math.min(4, Math.max(1, Number(number) || 1));
  if (step > state.unlocked) {
    notice("Finish the current step first.", "error");
    return;
  }
  Object.entries(STEP_PANELS).forEach(([num, id]) => {
    $(`#${id}`).hidden = Number(num) !== step;
  });
  $$(".step").forEach((button) => {
    const n = Number(button.dataset.step);
    button.classList.toggle("active", n === step);
    button.classList.toggle("done", n < step);
  });
  $("#step-hint").textContent = STEP_HINTS[step];
  document.body.classList.add("app-active");
  if (scroll) scrollToAnchor($("#workflow-anchor"));
  if (focus) $("#workflow-anchor").focus({ preventScroll: true });
}

function setTab(name) {
  $$(".tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.tab === name));
  ["workflow", "evaluation", "outreach"].forEach((key) => {
    $(`#tab-${key}`).hidden = key !== name;
  });
  if (name === "evaluation") loadEvaluation();
  if (name === "outreach") loadOutreach();
  scrollToAnchor($("#tabs"));
}

/* ------------------------------------------------------------------ health */

async function loadHealth() {
  try {
    const health = await api("/health");
    state.health = health;
    const pill = $("#mode-pill");
    const llm = health.llm || "none";
    const gmail = health.gmail_mode || "local_outbox";
    if (gmail === "gmail") {
      pill.textContent = "Gmail drafts connected";
      pill.className = "pill good";
    } else if (llm === "none" || llm === "deterministic") {
      pill.textContent = "Offline-safe demo";
      pill.className = "pill";
    } else {
      pill.textContent = `${llm} · ${gmail === "gmail" ? "Gmail" : "local outbox"}`;
      pill.className = "pill good";
    }
    pill.title = JSON.stringify(health.providers || {}, null, 2);
    if (!health.professors) {
      notice("The supervisor corpus is empty. Fetch the OpenAlex pilot data before building a shortlist.", "error");
    }
  } catch {
    const pill = $("#mode-pill");
    pill.textContent = "API offline";
    pill.className = "pill bad";
    notice("The API is not responding. Start the server and refresh this page.", "error");
  }
}

/* ----------------------------------------------------------------- profile */

function fillProfile(row) {
  state.profileId = row.id;
  state.profile = row.data || {};
  const profile = state.profile;
  $("#p-name").value = profile.name || "";
  $("#p-email").value = profile.email || "";
  $("#p-degree").value = profile.degree_goal || "MS";
  $("#p-interests").value = (profile.research_interests || []).join(", ");
  $("#p-skills").value = (profile.skills || []).join(", ");
  $("#p-summary").value = profile.summary || "";
  $("#profile-editor").hidden = false;
  state.unlocked = Math.max(state.unlocked, 1);
  setStep(1, { scroll: false });
  scrollToAnchor($("#profile-editor"));
}

function renderTargets() {
  const countries = [...new Set(state.institutions.map((item) => item.country).filter(Boolean))].sort();
  const countryRoot = $("#countries");
  clear(countryRoot);
  for (const country of countries) {
    const label = el("label", "chip");
    const input = el("input");
    input.type = "checkbox";
    input.name = "country";
    input.value = country;
    label.append(input, el("span", "", countryName(country)));
    countryRoot.append(label);
  }

  const institutionRoot = $("#institutions");
  clear(institutionRoot);
  for (const institution of state.institutions) {
    const label = el("label", "institution-option");
    const input = el("input");
    input.type = "checkbox";
    input.name = "institution";
    input.value = institution.id;
    label.append(
      input,
      el("span", "", `${institution.name}${institution.country ? ` · ${countryName(institution.country)}` : ""}`)
    );
    institutionRoot.append(label);
  }
}

/* --------------------------------------------------------------- shortlist */

function scoreBar(label, value) {
  const row = el("div", "score-row");
  row.append(el("span", "", label));
  const track = el("div", "score-track");
  const fill = el("i");
  fill.style.width = `${Math.max(2, Math.min(100, Number(value || 0) * 100))}%`;
  track.append(fill);
  row.append(track, el("b", "", pct(value)));
  return row;
}

function citationLink(cite) {
  const link = el(
    "a",
    "citation",
    `${cite.title}${cite.year ? ` (${cite.year})` : ""} ↗`
  );
  link.href = cite.url || `https://openalex.org/${encodeURIComponent(cite.paper_id)}`;
  link.target = "_blank";
  link.rel = "noreferrer";
  return link;
}

function renderShortlist(rows) {
  const root = $("#shortlist");
  clear(root);
  if (!rows.length) {
    root.append(el("div", "empty-state", "No supervisors matched those targets. Try another country or topic."));
  }
  rows.forEach((row, index) => {
    const professor = row.professor || {};
    const card = el("article", "match");
    const top = el("div", "match-top");
    const identity = el("div", "match-identity");
    identity.append(el("div", "rank", String(row.rank || index + 1).padStart(2, "0")));
    const nameWrap = el("div");
    nameWrap.append(
      el("div", "match-name", professor.name || "Unknown professor"),
      el("div", "match-sub", `${professor.institution || ""}${professor.country ? ` · ${countryName(professor.country)}` : ""} · last publication ${professor.last_pub_year || "n/a"}`)
    );
    identity.append(nameWrap);
    const score = el("div", "score", `MATCH ${pct(row.score)}`);
    top.append(identity, score);
    card.append(top);

    const topics = el("div", "topic-list");
    (professor.topics || []).slice(0, 5).forEach((topic) => topics.append(el("span", "tag", topic.name || String(topic))));
    card.append(topics);

    const breakdown = el("div", "score-breakdown");
    breakdown.append(
      scoreBar("research fit", row.fit),
      scoreBar("recency", row.recency),
      scoreBar("activity", row.activity)
    );
    card.append(breakdown);

    const meta = el("div", "match-meta");
    if (professor.homepage) {
      const link = el("a", "text-link", "Faculty page ↗");
      link.href = professor.homepage;
      link.target = "_blank";
      link.rel = "noreferrer";
      meta.append(link);
    }
    meta.append(el("span", "muted", `${professor.works_count || 0} works · h-index ${professor.h_index || 0}`));
    card.append(meta);

    const actions = el("div", "match-actions");
    const explanation = el("div", "explanation-box");
    explanation.hidden = true;
    actions.append(
      actionButton("Why this match?", async (event) => {
        const button = event.currentTarget;
        if (!explanation.hidden) {
          explanation.hidden = true;
          button.textContent = "Why this match?";
          return;
        }
        busy(button, true, "Reading papers…");
        clear(explanation);
        explanation.append(el("div", "empty-state small", "Reading the professor’s recent papers…"));
        explanation.hidden = false;
        scrollToAnchor(explanation, "nearest");
        try {
          const exp = await api(`/api/shortlists/${encodeURIComponent(row.id)}/explain`, { method: "POST" });
          clear(explanation);
          explanation.append(el("div", "evidence-title", "Evidence from recent papers"));
          explanation.append(el("p", "explanation", exp.text));
          const citations = el("div", "citation-list");
          (exp.citations || []).forEach((cite) => citations.append(citationLink(cite)));
          if (!citations.children.length) citations.append(el("span", "muted", "No citations returned."));
          explanation.append(citations);
          if (!exp.verified) {
            explanation.append(el("div", "draft-status warn", "Some explanation sentences could not be verified against the cited abstracts."));
          }
          button.textContent = "Hide evidence";
          notice("Evidence loaded from the professor’s recent papers.", "success");
        } catch (error) {
          clear(explanation);
          explanation.append(el("div", "notice error inline", `Could not load evidence: ${error.message}`));
          button.textContent = "Try again";
          notice(error.message, "error");
        } finally {
          button.disabled = false;
          scrollToAnchor(explanation, "nearest");
        }
      }),
      actionButton(
        "Write email",
        async (event) => {
          const button = event.currentTarget;
          busy(button, true, "Writing and checking…");
          try {
            const mode = $("#draft-mode").value || "rag_verified";
            const draft = await api(`/api/shortlists/${encodeURIComponent(row.id)}/draft`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ mode }),
            });
            state.currentShortlistId = row.id;
            state.currentProfessor = professor;
            $("#draft-placeholder").hidden = true;
            $("#draft-editor").hidden = false;
            setDraft(draft);
            state.unlocked = Math.max(state.unlocked, 4);
            setStep(4, { scroll: false });
            scrollToAnchor($("#draft-editor"));
            notice("Draft is ready for your review.", "success");
          } catch (error) {
            notice(error.message, "error");
          } finally {
            button.disabled = false;
            button.textContent = "Write email";
          }
        },
        false
      )
    );
    card.append(actions, explanation);
    root.append(card);
  });
  state.unlocked = Math.max(state.unlocked, 3);
  setStep(3);
}

/* ------------------------------------------------------------------- draft */

function setDraft(draft) {
  state.currentDraft = draft;
  $("#draft-subject").value = draft.subject || "";
  $("#draft-body").value = draft.body || "";
  renderDraftPreview();
  renderClaims(draft);
  const status = $("#draft-status");
  clear(status);
  const chip = el(
    "span",
    draft.verified ? "status-chip good" : "status-chip warn",
    draft.verified ? "Claims checked against cited papers" : `${draft.unsupported || 0} unsupported claim(s) flagged`
  );
  status.append(chip);
  status.append(
    el("span", "status-chip", `${draft.word_count || 0} words`),
    el("span", "status-chip", `mode: ${draft.mode || "rag_verified"}`),
    el("span", "status-chip", `${num(draft.latency_ms, 0)} ms`),
    el("span", "status-chip", money(draft.cost_usd))
  );
  if (draft.regenerated) status.append(el("span", "status-chip", "regenerated once"));
  if (draft.banned_phrases?.length) {
    status.append(el("span", "status-chip bad", `style flags: ${draft.banned_phrases.join(", ")}`));
  }
  const approve = $("#approve-draft");
  approve.disabled = false;
  approve.textContent = "Save as a Gmail draft →";
}

function renderDraftPreview() {
  const body = $("#draft-body").value;
  const root = $("#draft-preview");
  clear(root);
  const claims = state.currentDraft?.claims || [];
  const normalizedClaims = claims.map((claim) => ({
    ...claim,
    probe: (claim.text || "").replace(/\s+/g, " ").trim().slice(0, 70),
  }));
  const lines = body.split("\n");
  lines.forEach((line, lineIndex) => {
    const parts = line.split(/(?<=[.!?])\s+/);
    parts.forEach((part) => {
      const normalized = part.replace(/\s+/g, " ").trim();
      const match = normalizedClaims.find((claim) => claim.probe && normalized.includes(claim.probe.slice(0, 45)));
      const span = el("span", "", part);
      if (match) {
        if (match.supported === true) span.className = "claim supported";
        else if (match.supported === false) span.className = "claim unsupported";
        else span.className = "claim uncited";
        span.title = match.reason || (match.paper_ids?.length ? `cites ${match.paper_ids.join(", ")}` : "no citation");
      }
      root.append(span);
    });
    if (lineIndex < lines.length - 1) root.append(document.createElement("br"));
  });
}

function renderClaims(draft) {
  const root = $("#claim-table");
  clear(root);
  const claims = draft.claims || [];
  if (!claims.length) {
    root.append(el("div", "empty-state small", "No professor-work claims were detected in this draft."));
    return;
  }
  const table = el("table", "claims");
  const head = el("thead");
  const headRow = el("tr");
  ["Claim", "Support", "Score", "Reason / evidence"].forEach((label) => headRow.append(el("th", "", label)));
  head.append(headRow);
  const body = el("tbody");
  claims.forEach((claim) => {
    const tr = el("tr");
    tr.append(el("td", "claim-text", claim.text));
    const support = claim.supported === true ? "supported" : claim.supported === false ? "unsupported" : "uncited";
    tr.append(el("td", "", "").appendChild(el("span", `status-chip ${support === "supported" ? "good" : support === "unsupported" ? "bad" : "warn"}`, support)).parentElement);
    tr.append(el("td", "", claim.support_score !== undefined ? num(claim.support_score, 2) : "—"));
    const reason = el("td", "claim-reason");
    reason.append(el("div", "", claim.reason || "—"));
    if (claim.evidence_sentence) reason.append(el("blockquote", "", claim.evidence_sentence));
    tr.append(reason);
    body.append(tr);
  });
  table.append(head, body);
  root.append(table);
}

/* ---------------------------------------------------------------- outreach */

async function loadOutreach() {
  if (!state.profileId) {
    $("#outreach-summary").replaceChildren(
      el("div", "empty-state", "Complete the workflow first, then your drafts and reminders will appear here."),
      actionButton("Go to workflow", () => setTab("workflow"), false)
    );
    $("#outreach-table").replaceChildren();
    $("#reminders").replaceChildren();
    return;
  }
  try {
    const data = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/dashboard`);
    renderOutreach(data);
  } catch (error) {
    notice(error.message, "error");
  }
}

function statusBadge(status) {
  const labels = {
    draft_saved: "draft saved",
    sent: "sent",
    replied_interested: "replied · interested",
    replied_apply: "replied · apply",
    replied_no_funding: "no funding",
    replied_decline: "declined",
    replied_auto: "auto-reply",
  };
  return el("span", `status-chip status-${status || "unknown"}`, labels[status] || status || "unknown");
}

function renderOutreach(data) {
  const summary = $("#outreach-summary");
  clear(summary);
  const counts = data.status_counts || {};
  const cards = [
    ["Drafts", (data.drafts || []).length],
    ["In outreach", (data.outreach || []).length],
    ["Sent", counts.sent || 0],
    ["Replies to confirm", data.pending_replies || 0],
  ];
  cards.forEach(([label, value]) => {
    const card = el("div", "summary-card");
    card.append(el("b", "", String(value)), el("span", "", label));
    summary.append(card);
  });
  summary.append(
    el("div", "summary-note", `Gmail: ${data.gmail_mode === "gmail" ? "connected (drafts only)" : "local outbox"} · Calendar: ${data.calendar_mode === "google_calendar" ? "connected" : "local outbox"}`)
  );

  const root = $("#outreach-table");
  clear(root);
  if (!(data.outreach || []).length) {
    root.append(el("div", "empty-state", "No outreach yet. Approve a draft in the workflow to create a tracked item."));
  } else {
    const table = el("table", "outreach");
    const head = el("thead");
    const headRow = el("tr");
    ["Professor", "Status", "Sent", "Follow-up", "Reply", "Next action", ""].forEach((label) => headRow.append(el("th", "", label)));
    head.append(headRow);
    const body = el("tbody");
    data.outreach.forEach((item) => {
      const tr = el("tr");
      const who = el("td");
      who.append(el("strong", "", item.professor_name || "—"), el("small", "", item.institution || ""));
      tr.append(who);
      tr.append(el("td", "", "").appendChild(statusBadge(item.status)).parentElement);
      tr.append(el("td", "", item.sent_at || "—"));
      tr.append(el("td", "", item.follow_up_at || "—"));
      const reply = el("td");
      if (item.suggested_status) {
        reply.append(el("div", "suggested", `suggested: ${item.suggested_reply_label || item.suggested_status}`));
        const confirm = actionButton("Confirm", async () => {
          try {
            await api(`/api/outreach/${encodeURIComponent(item.id)}/confirm-reply`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status: item.suggested_status, reply_label: item.suggested_reply_label || "" }),
            });
            notice("Reply status confirmed.", "success");
            loadOutreach();
          } catch (error) {
            notice(error.message, "error");
          }
        });
        reply.append(confirm);
      } else {
        reply.append(el("span", "muted", item.reply_label || "—"));
      }
      tr.append(reply);
      tr.append(el("td", "next-action", item.next_action || "—"));
      const actions = el("td", "row-actions");
      if (item.status === "draft_saved") {
        actions.append(
          actionButton("Mark sent", async () => {
            try {
              await api(`/api/outreach/${encodeURIComponent(item.id)}/sent`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ days: 10 }),
              });
              notice("Marked sent. A 10-day follow-up reminder was created.", "success");
              loadOutreach();
            } catch (error) {
              notice(error.message, "error");
            }
          })
        );
      }
      tr.append(actions);
      body.append(tr);
    });
    table.append(head, body);
    root.append(table);
  }

  const reminders = $("#reminders");
  clear(reminders);
  const items = data.reminders || [];
  reminders.append(el("h3", "", "Follow-up reminders"));
  if (!items.length) {
    reminders.append(el("div", "empty-state small", "No reminders yet. Mark a draft as sent to schedule one."));
  } else {
    const list = el("div", "reminder-list");
    items.forEach((item) => {
      const start = item.start?.date || item.start || item.date || "—";
      const summary = item.summary || "Follow up";
      const card = el("div", "reminder");
      card.append(el("b", "", summary), el("span", "", start));
      list.append(card);
    });
    reminders.append(list);
  }
}

/* -------------------------------------------------------------- evaluation */

async function loadEvaluation() {
  const status = $("#eval-status");
  const grid = $("#eval-grid");
  try {
    const data = await api("/api/eval/summary");
    if (!data.available) {
      status.replaceChildren(el("div", "empty-state", data.note || "No evaluation run found."));
      grid.replaceChildren();
      return;
    }
    clear(status);
    status.append(
      el("span", "status-chip good", `run ${data.generated_at || "unknown"}`),
      el("span", "status-chip", `provider: ${data.provider?.choice || "none"}`),
      el("span", "status-chip", `trace events: ${data.trace_summary?.events ?? "—"}`)
    );
    clear(grid);
    grid.append(t1Card(data.t1), t2Card(data.t2), f4Card(data.f4), t3Card(data.t3), t4Card(data.t4));
    renderDatasets(data);
    renderTraces(data);
    renderEvalNotes(data);
  } catch (error) {
    status.replaceChildren(el("div", "empty-state", error.message));
  }
}

function metric(label, value) {
  const item = el("div", "metric");
  item.append(el("b", "", value), el("span", "", label));
  return item;
}

function evalCard(title, subtitle, body) {
  const card = el("article", "eval-card");
  card.append(el("h3", "", title), el("p", "eval-sub", subtitle));
  card.append(body);
  return card;
}

function t1Card(t1) {
  const body = el("div", "metrics");
  if (!t1) return evalCard("T1 · Retrieval", "No run", el("div", "empty-state small", "Not run"));
  body.append(metric("usable seeds", t1.usable_examples ?? "—"), metric("dense available", t1.dense_available ? "yes" : "no"));
  const table = el("table", "mini");
  const head = el("tr");
  ["method", "nDCG@10", "MRR", "p50 ms"].forEach((x) => head.append(el("th", "", x)));
  table.append(head);
  Object.entries(t1.methods || {}).forEach(([name, m]) => {
    const tr = el("tr");
    tr.append(el("td", "", name), el("td", "", num(m.ndcg_at_10, 3)), el("td", "", num(m.mrr, 3)), el("td", "", num(m.latency_ms, 1)));
    table.append(tr);
  });
  body.append(table);
  return evalCard("T1 · Retrieval", `${t1.label_type || "silver labels"} · ${t1.usable_examples ?? 0} usable seeds`, body);
}

function t2Card(t2) {
  const body = el("div", "metrics");
  if (!t2) return evalCard("T2 · Grounded drafting", "No run", el("div", "empty-state small", "Not run"));
  body.append(metric("examples", t2.examples ?? "—"), metric("model", t2.model || "—"));
  const table = el("table", "mini");
  const head = el("tr");
  ["condition", "unsupported", "words", "p95 ms", "cost"].forEach((x) => head.append(el("th", "", x)));
  table.append(head);
  Object.entries(t2.modes || {}).forEach(([name, m]) => {
    const tr = el("tr");
    tr.append(
      el("td", "", name),
      el("td", "", m.unsupported_claim_rate === null ? "n/a" : pct(m.unsupported_claim_rate)),
      el("td", "", num(m.mean_words, 0)),
      el("td", "", num(m.latency?.p95_ms, 1)),
      el("td", "", money(m.cost?.mean_usd))
    );
    table.append(tr);
  });
  body.append(table);
  return evalCard("T2 · Grounded drafting", `${t2.examples ?? 0} examples · human ratings pending`, body);
}

function f4Card(f4) {
  const body = el("div", "metrics");
  if (!f4) return evalCard("F4 · Cited explanations", "No run", el("div", "empty-state small", "Not run"));
  body.append(
    metric("verified", pct(f4.verified_rate)),
    metric("citation correctness", num(f4.mean_citation_correctness, 3)),
    metric("groundedness", num(f4.mean_groundedness, 3)),
    metric("p95 ms", num(f4.latency?.p95_ms, 1)),
    metric("examples", f4.examples ?? "—")
  );
  return evalCard("F4 · Cited explanations", `${f4.examples ?? 0} examples · deterministic checks`, body);
}

function t3Card(t3) {
  const body = el("div", "metrics");
  if (!t3) return evalCard("T3 · Model comparison", "No run", el("div", "empty-state small", "Not run"));
  const table = el("table", "mini");
  const head = el("tr");
  ["model", "unsupported", "verified", "p95 ms", "cost"].forEach((x) => head.append(el("th", "", x)));
  table.append(head);
  Object.entries(t3.models || {}).forEach(([name, m]) => {
    const tr = el("tr");
    tr.append(
      el("td", "", name),
      el("td", "", pct(m.unsupported_claim_rate)),
      el("td", "", pct(m.verified_rate)),
      el("td", "", num(m.latency?.p95_ms, 0)),
      el("td", "", money(m.cost?.mean_usd))
    );
    table.append(tr);
  });
  body.append(table);
  return evalCard("T3 · Model comparison", `${t3.examples_per_model ?? 0} examples per model`, body);
}

function t4Card(t4) {
  const body = el("div", "metrics");
  if (!t4) return evalCard("T4 · Reply classifier", "No run", el("div", "empty-state small", "Not run"));
  body.append(metric("test replies", t4.test_examples ?? "—"), metric("classes", (t4.labels || []).length || "—"));
  const table = el("table", "mini");
  const head = el("tr");
  ["method", "accuracy", "macro-F1"].forEach((x) => head.append(el("th", "", x)));
  table.append(head);
  Object.entries(t4.methods || {}).forEach(([name, m]) => {
    const tr = el("tr");
    tr.append(el("td", "", name), el("td", "", pct(m.accuracy)), el("td", "", num(m.macro_f1, 3)));
    table.append(tr);
  });
  body.append(table);
  return evalCard("T4 · Reply classifier", `${t4.test_examples ?? 0} held-out replies · 5 classes`, body);
}

function renderDatasets(data) {
  const root = $("#eval-datasets");
  clear(root);
  const rows = [
    ["Pilot professors", data.t1?.usable_examples ? `${data.t1.usable_examples} usable seeds` : "—"],
    ["T2 examples", data.t2?.examples ?? "—"],
    ["T4 dev / test", `${data.t4?.dev_examples ?? "—"} / ${data.t4?.test_examples ?? "—"}`],
    ["T3 models", (data.t3?.models_run || []).join(", ") || "—"],
    ["T4 methods", Object.keys(data.t4?.methods || {}).join(", ") || "—"],
  ];
  rows.forEach(([label, value]) => {
    const row = el("div", "data-row");
    row.append(el("span", "", label), el("b", "", String(value)));
    root.append(row);
  });
}

function renderTraces(data) {
  const root = $("#eval-traces");
  clear(root);
  const trace = data.trace_summary || {};
  const rows = [
    ["events", trace.events ?? "—"],
    ["p50 latency", trace.p50_ms !== undefined ? `${num(trace.p50_ms, 0)} ms` : "—"],
    ["p95 latency", trace.p95_ms !== undefined ? `${num(trace.p95_ms, 0)} ms` : "—"],
    ["total cost", trace.total_cost_usd !== undefined ? money(trace.total_cost_usd) : "—"],
    ["failed events", trace.failed ?? "—"],
  ];
  rows.forEach(([label, value]) => {
    const row = el("div", "data-row");
    row.append(el("span", "", label), el("b", "", String(value)));
    root.append(row);
  });
}

function renderEvalNotes(data) {
  const root = $("#eval-notes");
  clear(root);
  const notes = [];
  if (data.provider?.choice === "none" || data.t2?.model === "deterministic") {
    notes.push("This run used deterministic offline components. Add GEMINI_API_KEY or set PROSPECT_LLM=hf for real-model rows.");
  }
  if (data.t1?.dense_available === false) {
    notes.push("Dense retrieval was unavailable in this environment; only BM25 was evaluated locally.");
  }
  if (data.t2?.note) notes.push(data.t2.note);
  if (data.t4?.note) notes.push(data.t4.note);
  notes.forEach((text) => root.append(el("p", "eval-note", text)));
}

/* --------------------------------------------------------------- reply demo */

async function classifyReply() {
  const text = $("#reply-text").value.trim();
  if (!text) {
    notice("Paste a reply first.", "error");
    return;
  }
  const button = $("#classify-reply");
  busy(button, true, "Classifying…");
  try {
    const result = await api("/api/replies/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, method: $("#reply-method").value }),
    });
    const root = $("#reply-result");
    clear(root);
    root.append(
      el("span", "status-chip good", result.label),
      el("span", "status-chip", `confidence ${pct(result.confidence)}`),
      el("span", "status-chip", result.method || "auto")
    );
    root.append(el("p", "", result.next_action || ""));
    const scores = el("div", "score-list");
    Object.entries(result.scores || {}).forEach(([label, value]) => {
      const row = el("div", "score-row");
      row.append(el("span", "", label));
      const track = el("div", "score-track");
      const fill = el("i");
      fill.style.width = `${Math.max(2, Math.min(100, Number(value || 0) * 100))}%`;
      track.append(fill);
      row.append(track, el("b", "", num(value, 2)));
      scores.append(row);
    });
    root.append(scores);
  } catch (error) {
    notice(error.message, "error");
  } finally {
    button.disabled = false;
    button.innerHTML = "Classify reply <span>→</span>";
  }
}

/* ------------------------------------------------------------------ events */

function actionButton(label, action, secondary = true) {
  const button = el("button", `button ${secondary ? "secondary" : "primary"}`, label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

function bind() {
  $$(".tab").forEach((tab) => tab.addEventListener("click", () => setTab(tab.dataset.tab)));
  $$(".step").forEach((button) => button.addEventListener("click", () => setStep(button.dataset.step)));
  $("#notice").addEventListener("click", () => { $("#notice").hidden = true; });
  $("#choose-cv").addEventListener("click", () => $("#cv-file").click());
  $("#cv-file").addEventListener("change", () => {
    const file = $("#cv-file").files[0];
    $("#file-label").textContent = file ? file.name : "Choose a PDF CV";
    $("#upload-submit").disabled = !file;
  });

  $("#upload-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = $("#upload-submit");
    busy(button, true, "Reading your CV…");
    notice("");
    try {
      const form = new FormData();
      form.append("file", $("#cv-file").files[0]);
      const row = await api("/api/profiles", { method: "POST", body: form });
      fillProfile(row);
      notice("Profile extracted. Review the fields and confirm them to continue.", "success");
    } catch (error) {
      notice(error.message, "error");
    } finally {
      button.disabled = false;
      button.innerHTML = "Extract profile <span>→</span>";
    }
  });

  $("#confirm-profile").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    busy(button, true, "Saving profile…");
    try {
      const profile = {
        ...state.profile,
        name: $("#p-name").value.trim(),
        email: $("#p-email").value.trim(),
        degree_goal: $("#p-degree").value,
        research_interests: listValue("#p-interests"),
        skills: listValue("#p-skills"),
        summary: $("#p-summary").value.trim(),
      };
      const row = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/confirm`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profile),
      });
      state.profile = row.data;
      if (!state.institutions.length) state.institutions = await api("/api/institutions");
      renderTargets();
      $("#target-degree").value = profile.degree_goal || "MS";
      $("#target-topics").value = (profile.research_interests || []).join(", ");
      state.unlocked = Math.max(state.unlocked, 2);
      setStep(2);
      notice("Profile confirmed. Now choose where you want to go.", "success");
    } catch (error) {
      notice(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Confirm profile →";
    }
  });

  $("#build-shortlist").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    busy(button, true, "Finding and ranking supervisors…");
    try {
      const targets = {
        countries: $$('input[name="country"]:checked').map((x) => x.value),
        institution_ids: $$('input[name="institution"]:checked').map((x) => x.value),
        topics: listValue("#target-topics"),
        degree: $("#target-degree").value,
        intake: $("#target-intake").value.trim(),
      };
      await api(`/api/profiles/${encodeURIComponent(state.profileId)}/targets`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(targets),
      });
      const rows = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/shortlist`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ method: "hybrid_rerank", top: 10 }),
      });
      $("#draft-editor").hidden = true;
      $("#draft-placeholder").hidden = false;
      renderShortlist(rows);
      notice(`Found ${rows.length} potential supervisor match(es). Choose one to email.`, "success");
    } catch (error) {
      notice(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Build my shortlist →";
    }
  });

  $("#draft-body").addEventListener("input", renderDraftPreview);
  $("#regenerate-draft").addEventListener("click", async (event) => {
    if (!state.currentShortlistId) {
      notice("Choose a supervisor and create a draft first.", "error");
      return;
    }
    const button = event.currentTarget;
    busy(button, true, "Regenerating…");
    try {
      const draft = await api(`/api/shortlists/${encodeURIComponent(state.currentShortlistId)}/draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: $("#draft-mode").value }),
      });
      setDraft(draft);
      notice("Draft regenerated with the selected condition.", "success");
    } catch (error) {
      notice(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Regenerate";
    }
  });

  $("#approve-draft").addEventListener("click", async (event) => {
    if (!state.currentDraft?.id) return;
    const button = event.currentTarget;
    busy(button, true, "Saving draft…");
    try {
      const result = await api(`/api/drafts/${encodeURIComponent(state.currentDraft.id)}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to: $("#draft-to").value.trim() }),
      });
      const mode = result.gmail_mode === "gmail" ? "Gmail" : "local outbox";
      notice(`Saved as a ${mode} draft (${result.gmail_id}). It was not sent.`, "success");
      button.textContent = "Draft saved · not sent";
      const status = $("#draft-status");
      const open = actionButton("Open outreach tracker →", () => setTab("outreach"), false);
      status.append(open);
      loadOutreach();
    } catch (error) {
      notice(error.message, "error");
      button.disabled = false;
      button.textContent = "Save as a Gmail draft →";
    }
  });

  $("#refresh-outreach").addEventListener("click", loadOutreach);
  $("#sync-replies").addEventListener("click", async () => {
    if (!state.profileId) return;
    const button = $("#sync-replies");
    busy(button, true, "Reading tracked threads…");
    try {
      const result = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/sync-replies`, { method: "POST" });
      const changed = (result.updated || []).filter((item) => item.suggested).length;
      notice(changed ? `${changed} reply suggestion(s) ready for confirmation.` : "No new replies found in tracked threads.", changed ? "success" : "");
      loadOutreach();
    } catch (error) {
      notice(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Sync tracked replies";
    }
  });

  $("#delete-data").addEventListener("click", async () => {
    if (!state.profileId) {
      notice("No profile to delete.", "error");
      return;
    }
    const ok = window.confirm(
      "Delete this profile, its shortlist, drafts, outreach rows and reminders? This cannot be undone."
    );
    if (!ok) return;
    try {
      await api(`/api/profiles/${encodeURIComponent(state.profileId)}`, { method: "DELETE" });
      state.profileId = null;
      state.profile = null;
      state.currentDraft = null;
      state.currentShortlistId = null;
      state.unlocked = 1;
      $("#profile-editor").hidden = true;
      $("#draft-editor").hidden = true;
      $("#draft-placeholder").hidden = false;
      setStep(1);
      loadOutreach();
      notice("Your profile and related data were deleted.", "success");
    } catch (error) {
      notice(error.message, "error");
    }
  });

  $("#classify-reply").addEventListener("click", classifyReply);
}

bind();
loadHealth();
