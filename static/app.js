const state = { profileId: null, profile: null, institutions: [], currentDraftId: null };
const $ = (selector) => document.querySelector(selector);

function notice(message, type = "") {
  const box = $("#notice");
  box.textContent = message;
  box.className = `notice ${type}`;
  box.hidden = !message;
  if (message) box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let payload;
  try { payload = await response.json(); } catch { payload = {}; }
  if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`);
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

function listValue(id) {
  return $(id).value.split(",").map((item) => item.trim()).filter(Boolean);
}

function setStep(number) {
  document.querySelectorAll(".step").forEach((step) => {
    const n = Number(step.dataset.step);
    step.classList.toggle("active", n === number);
    step.classList.toggle("done", n < number);
  });
}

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
  $("#targets-panel").hidden = true;
  $("#shortlist-panel").hidden = true;
  $("#drafts-panel").hidden = true;
  setStep(1);
}

function countryName(code) {
  const names = { CA: "Canada", GB: "United Kingdom", DE: "Germany", SG: "Singapore", AU: "Australia", US: "United States" };
  return names[code] || code;
}

function renderTargets() {
  const countries = [...new Set(state.institutions.map((i) => i.country).filter(Boolean))].sort();
  const countryRoot = $("#countries");
  countryRoot.replaceChildren();
  for (const country of countries) {
    const label = document.createElement("label");
    label.className = "chip";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = "country";
    input.value = country;
    const span = document.createElement("span");
    span.textContent = countryName(country);
    label.append(input, span);
    countryRoot.append(label);
  }

  const institutionRoot = $("#institutions");
  institutionRoot.replaceChildren();
  for (const institution of state.institutions) {
    const label = document.createElement("label");
    label.className = "institution-option";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = "institution";
    input.value = institution.id;
    const span = document.createElement("span");
    span.textContent = `${institution.name}${institution.country ? ` · ${countryName(institution.country)}` : ""}`;
    label.append(input, span);
    institutionRoot.append(label);
  }
}

function addText(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text || "";
  return node;
}

function actionButton(label, action, secondary = true) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `button ${secondary ? "secondary" : "primary"}`;
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

function renderShortlist(rows) {
  const root = $("#shortlist");
  root.replaceChildren();
  for (const row of rows) {
    const professor = row.professor;
    const card = document.createElement("article");
    card.className = "match";
    const top = document.createElement("div");
    top.className = "match-top";
    const identity = document.createElement("div");
    identity.append(
      addText("div", "match-name", professor.name),
      addText("div", "match-sub", `${professor.institution} · ${professor.country || ""} · last publication ${professor.last_pub_year || "n/a"}`)
    );
    top.append(identity, addText("div", "score", `MATCH ${Math.round(row.score * 100)}%`));
    card.append(top);

    const topics = document.createElement("div");
    topics.className = "topic-list";
    (professor.topics || []).slice(0, 5).forEach((topic) => topics.append(addText("span", "tag", topic.name)));
    card.append(topics);

    if (professor.homepage) {
      const link = document.createElement("a");
      link.className = "text-link";
      link.href = professor.homepage;
      link.target = "_blank";
      link.rel = "noreferrer";
      link.textContent = "Faculty page ↗";
      card.append(link);
    }

    const actions = document.createElement("div");
    actions.className = "match-actions";
    const explanation = document.createElement("div");
    actions.append(
      actionButton("Show evidence", async (event) => {
        const button = event.currentTarget;
        busy(button, true, "Checking papers…");
        try {
          const exp = await api(`/api/shortlists/${encodeURIComponent(row.id)}/explain`, { method: "POST" });
          explanation.replaceChildren(addText("p", "explanation", exp.text));
          const citations = document.createElement("div");
          citations.className = "citation-list";
          for (const cite of exp.citations || []) {
            const link = document.createElement("a");
            link.href = cite.url || `https://openalex.org/${encodeURIComponent(cite.paper_id)}`;
            link.target = "_blank";
            link.rel = "noreferrer";
            link.textContent = `${cite.title}${cite.year ? ` (${cite.year})` : ""} ↗`;
            citations.append(link);
          }
          explanation.append(citations);
          if (!exp.verified) explanation.append(addText("div", "draft-status warn", "Some explanation sentences could not be verified."));
          button.textContent = "Refresh evidence";
          notice("Evidence loaded from the professor’s recent papers.", "success");
        } catch (error) { notice(error.message, "error"); }
        finally { button.disabled = false; }
      }),
      actionButton("Draft email", async (event) => {
        setStep(4);
        $("#drafts-panel").hidden = false;
        $("#draft-placeholder").hidden = true;
        $("#draft-editor").hidden = false;
        $("#draft-editor").scrollIntoView({ behavior: "smooth", block: "center" });
        const button = event.currentTarget;
        busy(button, true, "Writing and checking…");
        try {
          const draft = await api(`/api/shortlists/${encodeURIComponent(row.id)}/draft`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: "rag_verified" })
          });
          state.currentDraftId = draft.id;
          $("#draft-to").value = "";
          $("#draft-subject").value = draft.subject || "";
          $("#draft-body").value = draft.body || "";
          const status = $("#draft-status");
          status.replaceChildren(addText("span", draft.verified ? "ok" : "warn", draft.verified ? "Claims checked against cited papers." : `${draft.unsupported} unsupported claim(s) flagged. Review before saving.`));
          if (draft.banned_phrases?.length) status.append(addText("span", "warn", ` Style phrases flagged: ${draft.banned_phrases.join(", ")}.`));
          $("#approve-draft").disabled = false;
          notice("Draft is ready for your review.", "success");
        } catch (error) { notice(error.message, "error"); }
        finally { button.disabled = false; button.textContent = "Draft email"; }
      }, false)
    );
    card.append(actions, explanation);
    root.append(card);
  }
  $("#shortlist-panel").hidden = false;
  setStep(3);
}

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
  } catch (error) { notice(error.message, "error"); }
  finally { button.disabled = false; button.innerHTML = 'Extract profile <span>→</span>'; }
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
      summary: $("#p-summary").value.trim()
    };
    const row = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/confirm`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(profile)
    });
    state.profile = row.data;
    if (!state.institutions.length) state.institutions = await api("/api/institutions");
    renderTargets();
    $("#targets-panel").hidden = false;
    $("#target-degree").value = profile.degree_goal || "MS";
    $("#target-topics").value = (profile.research_interests || []).join(", ");
    setStep(2);
    notice("Profile confirmed. Set your target countries and institutions.", "success");
  } catch (error) { notice(error.message, "error"); }
  finally { button.disabled = false; button.textContent = "Confirm profile →"; }
});

$("#build-shortlist").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  busy(button, true, "Finding and ranking supervisors…");
  try {
    const targets = {
      countries: [...document.querySelectorAll('input[name="country"]:checked')].map((x) => x.value),
      institution_ids: [...document.querySelectorAll('input[name="institution"]:checked')].map((x) => x.value),
      topics: listValue("#target-topics"),
      degree: $("#target-degree").value,
      intake: $("#target-intake").value.trim()
    };
    await api(`/api/profiles/${encodeURIComponent(state.profileId)}/targets`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(targets)
    });
    const rows = await api(`/api/profiles/${encodeURIComponent(state.profileId)}/shortlist`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ method: "hybrid_rerank", top: 10 })
    });
    renderShortlist(rows);
    $("#drafts-panel").hidden = false;
    $("#draft-editor").hidden = true;
    $("#draft-placeholder").hidden = false;
    notice(`Found ${rows.length} potential supervisor match(es).`, "success");
  } catch (error) { notice(error.message, "error"); }
  finally { button.disabled = false; button.textContent = "Build my shortlist →"; }
});

$("#approve-draft").addEventListener("click", async (event) => {
  if (!state.currentDraftId) return;
  const button = event.currentTarget;
  busy(button, true, "Saving draft…");
  try {
    const result = await api(`/api/drafts/${encodeURIComponent(state.currentDraftId)}/approve`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ to: $("#draft-to").value.trim() })
    });
    const mode = result.gmail_mode === "gmail" ? "Gmail" : "local outbox";
    notice(`Saved as a ${mode} draft (${result.gmail_id}). It was not sent.`, "success");
    button.textContent = "Draft saved · not sent";
  } catch (error) { notice(error.message, "error"); button.disabled = false; button.textContent = "Save as a Gmail draft →"; }
});

api("/health").then((health) => {
  if (!health.professors) notice("The supervisor corpus is empty. Fetch the OpenAlex pilot data before building a shortlist.", "error");
}).catch(() => notice("The API is not responding. Start the server and refresh this page.", "error"));
