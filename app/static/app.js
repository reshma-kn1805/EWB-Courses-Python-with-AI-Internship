"use strict";

// All user-supplied text is rendered strictly via textContent / DOM nodes
// to prevent XSS. Never interpolate record or question text into innerHTML.

function getMetaContent(name, fallback) {
  const el = document.querySelector(`meta[name="${name}"]`);
  return el ? el.content : fallback;
}

let isDemoMode = getMetaContent("crdesk-demo-mode", "false") === "true";
let maxQuestionLength = Number(getMetaContent("crdesk-max-question-length", "2000")) || 2000;

const els = {
  healthPill: document.getElementById("health-pill"),
  healthText: document.getElementById("health-text"),
  recordForm: document.getElementById("record-form"),
  formHeading: document.getElementById("form-heading"),
  cancelEditBtn: document.getElementById("cancel-edit-btn"),
  recordId: document.getElementById("record-id"),
  recordType: document.getElementById("record-type"),
  recordStatus: document.getElementById("record-status"),
  recordDueDate: document.getElementById("record-due-date"),
  recordTitle: document.getElementById("record-title"),
  recordContent: document.getElementById("record-content"),
  saveRecordBtn: document.getElementById("save-record-btn"),
  recordFeedback: document.getElementById("record-feedback"),
  filterType: document.getElementById("filter-type"),
  filterStatus: document.getElementById("filter-status"),
  refreshRecordsBtn: document.getElementById("refresh-records-btn"),
  recordCount: document.getElementById("record-count"),
  recordsList: document.getElementById("records-list"),
  askForm: document.getElementById("ask-form"),
  questionInput: document.getElementById("question-input"),
  askBtn: document.getElementById("ask-btn"),
  askLimitHint: document.getElementById("ask-limit-hint"),
  askStatus: document.getElementById("ask-status"),
  askFeedback: document.getElementById("ask-feedback"),
  latestAnswer: document.getElementById("latest-answer"),
  latestGroundedBadge: document.getElementById("latest-grounded-badge"),
  latestModelBadge: document.getElementById("latest-model-badge"),
  latestAnswerText: document.getElementById("latest-answer-text"),
  latestSources: document.getElementById("latest-sources"),
  refreshHistoryBtn: document.getElementById("refresh-history-btn"),
  historyCount: document.getElementById("history-count"),
  historyList: document.getElementById("history-list"),
};

let recordsCache = [];

function applyDemoModeUI(demoEnabled, maxLen) {
  isDemoMode = Boolean(demoEnabled);
  if (typeof maxLen === "number" && maxLen > 0) {
    maxQuestionLength = maxLen;
  }
  document.body.classList.toggle("demo-mode", isDemoMode);
  els.questionInput.maxLength = maxQuestionLength;
  if (els.askLimitHint) {
    els.askLimitHint.textContent = isDemoMode ? `Max ${maxQuestionLength} chars` : "";
  }
}

function showFeedback(el, message, kind = "error") {
  el.textContent = message;
  el.className = `feedback ${kind === "ok" ? "feedback-ok" : "feedback-error"}`;
}

function clearFeedback(el) {
  el.textContent = "";
  el.className = "feedback hidden";
}

function formatDateTime(isoString) {
  if (!isoString) return "";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return isoString;
  return dt.toLocaleString();
}

function formatErrorDetail(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload.detail === "string") return payload.detail;
  if (Array.isArray(payload.detail)) {
    return payload.detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "input";
        return `${loc}: ${item.msg}`;
      })
      .join("; ");
  }
  return fallback;
}

async function apiFetch(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  if (response.status === 204) return null;
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const err = new Error(formatErrorDetail(data, `Request failed (HTTP ${response.status})`));
    err.status = response.status;
    throw err;
  }
  return data;
}

function makePill(label, className) {
  const span = document.createElement("span");
  span.className = `pill ${className}`;
  span.textContent = label;
  return span;
}

function createSourceChips(container, recordIds, sources) {
  container.textContent = "";
  if (!recordIds || recordIds.length === 0) {
    const span = document.createElement("span");
    span.textContent = "Sources used: none (no matching records)";
    container.appendChild(span);
    return;
  }
  const label = document.createElement("span");
  label.textContent = "Sources used:";
  container.appendChild(label);

  const sourceMap = new Map((sources || []).map((s) => [s.id, s]));
  for (const id of recordIds) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "source-btn";
    const info = sourceMap.get(id);
    btn.textContent = info ? `#${id} · ${info.title}` : `#${id} (deleted)`;
    btn.addEventListener("click", () => focusRecord(id));
    container.appendChild(btn);
  }
}

async function focusRecord(recordId) {
  let card = document.getElementById(`record-card-${recordId}`);
  if (!card && (els.filterType.value || els.filterStatus.value)) {
    els.filterType.value = "";
    els.filterStatus.value = "";
    await loadRecords();
    card = document.getElementById(`record-card-${recordId}`);
  }
  if (!card) return;
  card.scrollIntoView({ behavior: "smooth", block: "center" });
  card.classList.add("highlight");
  setTimeout(() => card.classList.remove("highlight"), 2200);
}

async function loadHealth() {
  try {
    const health = await apiFetch("/health");
    applyDemoModeUI(health.demo_mode, health.max_question_length);
    if (health.status === "ok") {
      els.healthPill.className = "health-pill health-ok";
      els.healthText.textContent = health.demo_mode
        ? `Read-only demo · ${health.model}`
        : `Ready · DB ok · ${health.model}`;
    } else {
      els.healthPill.className = "health-pill health-degraded";
      const parts = [];
      if (health.database !== "ok") parts.push("DB error");
      if (health.ollama !== "ok") parts.push("Ollama unreachable");
      else if (health.model_status !== "available") parts.push(`${health.model} missing`);
      els.healthText.textContent = `Degraded: ${parts.join(", ") || "check /health"}`;
    }
  } catch {
    els.healthPill.className = "health-pill health-error";
    els.healthText.textContent = "API unreachable";
  }
}

function renderRecords(records) {
  els.recordCount.textContent = String(records.length);
  els.recordsList.textContent = "";

  if (records.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = isDemoMode
      ? "No sample records match the current filter."
      : "No records match the current filter. Add a notice, task, or note above.";
    els.recordsList.appendChild(empty);
    return;
  }

  for (const rec of records) {
    const card = document.createElement("article");
    card.className = "record-item";
    card.id = `record-card-${rec.id}`;

    const top = document.createElement("div");
    top.className = "item-top";

    const badges = document.createElement("div");
    badges.className = "badges";
    badges.appendChild(makePill(`#${rec.id}`, "pill-neutral"));
    badges.appendChild(makePill(rec.type, `pill-${rec.type}`));
    badges.appendChild(
      makePill(rec.status.replace("_", " "), rec.status === "done" ? "pill-ok" : "pill-neutral")
    );

    top.appendChild(badges);

    if (!isDemoMode) {
      const actions = document.createElement("div");
      actions.className = "item-actions write-only";

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "btn btn-ghost btn-sm";
      editBtn.textContent = "Edit";
      editBtn.addEventListener("click", () => startEditRecord(rec));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => handleDeleteRecord(rec));

      actions.appendChild(editBtn);
      actions.appendChild(delBtn);
      top.appendChild(actions);
    }

    const title = document.createElement("h3");
    title.className = "record-title";
    title.textContent = rec.title;

    const content = document.createElement("p");
    content.className = "record-content";
    content.textContent = rec.content;

    const meta = document.createElement("div");
    meta.className = "record-meta";
    if (rec.due_date) {
      const dueSpan = document.createElement("span");
      dueSpan.textContent = `Due: ${rec.due_date}`;
      meta.appendChild(dueSpan);
    }
    const updSpan = document.createElement("span");
    updSpan.textContent = `Updated: ${formatDateTime(rec.updated_at)}`;
    meta.appendChild(updSpan);

    card.appendChild(top);
    card.appendChild(title);
    card.appendChild(content);
    card.appendChild(meta);
    els.recordsList.appendChild(card);
  }
}

async function loadRecords() {
  const params = new URLSearchParams();
  if (els.filterType.value) params.set("type", els.filterType.value);
  if (els.filterStatus.value) params.set("status", els.filterStatus.value);
  const query = params.toString() ? `?${params.toString()}` : "";
  try {
    recordsCache = await apiFetch(`/records${query}`);
    renderRecords(recordsCache);
  } catch (err) {
    els.recordsList.textContent = "";
    const p = document.createElement("p");
    p.className = "empty-state";
    p.textContent = `Could not load records: ${err.message}`;
    els.recordsList.appendChild(p);
  }
}

function resetRecordForm() {
  els.recordId.value = "";
  els.formHeading.textContent = "Add Record";
  els.saveRecordBtn.textContent = "Save Record";
  els.cancelEditBtn.classList.add("hidden");
  els.recordForm.reset();
  els.recordType.value = "task";
  els.recordStatus.value = "pending";
}

function startEditRecord(rec) {
  if (isDemoMode) return;
  clearFeedback(els.recordFeedback);
  els.recordId.value = String(rec.id);
  els.formHeading.textContent = `Edit Record #${rec.id}`;
  els.saveRecordBtn.textContent = "Update Record";
  els.cancelEditBtn.classList.remove("hidden");
  els.recordType.value = rec.type;
  els.recordStatus.value = rec.status;
  els.recordDueDate.value = rec.due_date ? rec.due_date.slice(0, 10) : "";
  els.recordTitle.value = rec.title;
  els.recordContent.value = rec.content;
  els.recordForm.scrollIntoView({ behavior: "smooth", block: "start" });
  els.recordTitle.focus();
}

async function handleSaveRecord(event) {
  event.preventDefault();
  if (isDemoMode) return;
  clearFeedback(els.recordFeedback);

  const payload = {
    type: els.recordType.value,
    status: els.recordStatus.value,
    title: els.recordTitle.value.trim(),
    content: els.recordContent.value.trim(),
    due_date: els.recordDueDate.value ? els.recordDueDate.value : null,
  };

  if (!payload.title || !payload.content) {
    showFeedback(els.recordFeedback, "Please enter both a title and content.");
    return;
  }

  const editId = els.recordId.value;
  els.saveRecordBtn.disabled = true;
  try {
    if (editId) {
      await apiFetch(`/records/${editId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showFeedback(els.recordFeedback, `Updated record #${editId}.`, "ok");
    } else {
      const created = await apiFetch("/records", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showFeedback(els.recordFeedback, `Saved record #${created.id}.`, "ok");
    }
    resetRecordForm();
    await loadRecords();
    await loadHistory();
  } catch (err) {
    showFeedback(els.recordFeedback, err.message);
  } finally {
    els.saveRecordBtn.disabled = false;
  }
}

async function handleDeleteRecord(rec) {
  if (isDemoMode) return;
  if (!window.confirm(`Delete record #${rec.id} ("${rec.title}")?`)) return;
  clearFeedback(els.recordFeedback);
  try {
    await apiFetch(`/records/${rec.id}`, { method: "DELETE" });
    if (els.recordId.value === String(rec.id)) resetRecordForm();
    showFeedback(els.recordFeedback, `Deleted record #${rec.id}.`, "ok");
    await loadRecords();
    await loadHistory();
  } catch (err) {
    showFeedback(els.recordFeedback, err.message);
  }
}

function renderLatestAnswer(item) {
  els.latestAnswer.classList.remove("hidden");
  els.latestGroundedBadge.className = `pill ${item.grounded ? "pill-ok" : "pill-warn"}`;
  els.latestGroundedBadge.textContent = item.grounded ? "Grounded" : "No Matching Records";
  els.latestModelBadge.textContent = item.model;
  els.latestAnswerText.textContent = item.answer;
  createSourceChips(els.latestSources, item.record_ids, item.sources);
}

function renderHistory(items) {
  els.historyCount.textContent = String(items.length);
  els.historyList.textContent = "";

  if (items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No questions asked yet.";
    els.historyList.appendChild(empty);
    return;
  }

  for (const item of items) {
    const card = document.createElement("article");
    card.className = "history-item";

    const top = document.createElement("div");
    top.className = "item-top";

    const badges = document.createElement("div");
    badges.className = "badges";
    badges.appendChild(
      makePill(item.grounded ? "Grounded" : "No Match", item.grounded ? "pill-ok" : "pill-warn")
    );
    badges.appendChild(makePill(item.model, "pill-neutral"));

    const time = document.createElement("span");
    time.className = "muted-text";
    time.textContent = formatDateTime(item.created_at);

    top.appendChild(badges);
    top.appendChild(time);

    const q = document.createElement("p");
    q.className = "history-q";
    q.textContent = `Q: ${item.question}`;

    const a = document.createElement("p");
    a.className = "history-answer";
    a.textContent = item.answer;

    const sources = document.createElement("div");
    sources.className = "sources-row";
    createSourceChips(sources, item.record_ids, item.sources);

    card.appendChild(top);
    card.appendChild(q);
    card.appendChild(a);
    card.appendChild(sources);
    els.historyList.appendChild(card);
  }
}

async function loadHistory() {
  if (isDemoMode) return;
  try {
    const items = await apiFetch("/ai/history?limit=25");
    renderHistory(items);
  } catch (err) {
    els.historyList.textContent = "";
    const p = document.createElement("p");
    p.className = "empty-state";
    p.textContent = `Could not load history: ${err.message}`;
    els.historyList.appendChild(p);
  }
}

async function handleAsk(event) {
  event.preventDefault();
  clearFeedback(els.askFeedback);

  const question = els.questionInput.value.trim();
  if (!question) {
    showFeedback(els.askFeedback, "Please enter a question.");
    return;
  }
  if (question.length > maxQuestionLength) {
    showFeedback(els.askFeedback, `Question must be at most ${maxQuestionLength} characters.`);
    return;
  }

  const startedAt = Date.now();
  els.askBtn.disabled = true;
  els.askStatus.textContent = "Searching records & asking local Llama…";
  const timer = setInterval(() => {
    const secs = Math.floor((Date.now() - startedAt) / 1000);
    els.askStatus.textContent = `Thinking locally… (${secs}s)`;
  }, 1000);

  try {
    const result = await apiFetch("/ai/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
    renderLatestAnswer(result);
    if (!isDemoMode) {
      await loadHistory();
    }
    await loadHealth();
  } catch (err) {
    showFeedback(els.askFeedback, `${err.message}`);
  } finally {
    clearInterval(timer);
    els.askBtn.disabled = false;
    els.askStatus.textContent = "";
  }
}

els.recordType.addEventListener("change", () => {
  if (!els.recordId.value) {
    els.recordStatus.value = els.recordType.value === "task" ? "pending" : "active";
  }
});
els.recordForm.addEventListener("submit", handleSaveRecord);
els.cancelEditBtn.addEventListener("click", () => {
  clearFeedback(els.recordFeedback);
  resetRecordForm();
});
els.filterType.addEventListener("change", loadRecords);
els.filterStatus.addEventListener("change", loadRecords);
els.refreshRecordsBtn.addEventListener("click", loadRecords);
els.askForm.addEventListener("submit", handleAsk);
if (els.refreshHistoryBtn) {
  els.refreshHistoryBtn.addEventListener("click", loadHistory);
}

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    els.questionInput.value = chip.dataset.q || "";
    els.questionInput.focus();
  });
}

applyDemoModeUI(isDemoMode, maxQuestionLength);
loadHealth();
loadRecords();
if (!isDemoMode) {
  loadHistory();
}
setInterval(loadHealth, 30000);
