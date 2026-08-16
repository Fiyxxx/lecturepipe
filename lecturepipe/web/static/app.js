const state = {
  currentRunId: null,
  pollTimer: null,
  chatHistory: [],
  chatSelection: null,
};

function showView(name) {
  document.querySelectorAll(".view").forEach((el) => el.classList.add("hidden"));
  document.getElementById(`view-${name}`).classList.remove("hidden");
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.view === name);
  });
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    const view = btn.dataset.view;
    showView(view);
    if (view === "history") loadHistory();
    if (view === "settings") loadSettings();
  });
});

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `request failed (${res.status})`);
  }
  return res.json();
}

// ---- New run ----

document.getElementById("btn-generate").addEventListener("click", async () => {
  const url = document.getElementById("panopto-url").value.trim();
  const errorEl = document.getElementById("new-run-error");
  errorEl.classList.add("hidden");
  if (!url) {
    errorEl.textContent = "Paste a Panopto link first.";
    errorEl.classList.remove("hidden");
    return;
  }
  try {
    const { run_id } = await api("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    state.currentRunId = run_id;
    showView("progress");
    pollRun(run_id);
  } catch (e) {
    errorEl.textContent = e.message;
    errorEl.classList.remove("hidden");
  }
});

document.getElementById("btn-connect").addEventListener("click", async () => {
  const statusEl = document.getElementById("auth-status");
  statusEl.classList.remove("hidden");
  statusEl.textContent = "Opening a browser window — log in there, then come back.";
  await api("/api/auth/refresh", { method: "POST" });
  const poll = setInterval(async () => {
    const status = await api("/api/auth/status");
    if (status.status === "done") {
      clearInterval(poll);
      statusEl.textContent = "Connected.";
    } else if (status.status === "error") {
      clearInterval(poll);
      statusEl.textContent = `Connection failed: ${status.error}`;
    }
  }, 2000);
});

// ---- Progress ----

const STAGE_ORDER = ["acquisition", "audio", "visual", "align", "synthesis"];
const STAGE_LABELS = {
  acquisition: "Downloading video",
  audio: "Transcribing audio",
  visual: "Detecting slide changes",
  align: "Aligning transcript",
  synthesis: "Writing notes",
};

function renderStages(stages) {
  const list = document.getElementById("stage-list");
  list.innerHTML = "";
  STAGE_ORDER.forEach((name) => {
    const stage = stages[name] || { status: "pending" };
    const li = document.createElement("li");
    li.innerHTML = `
      <span class="stage-dot ${stage.status}"></span>
      <span class="stage-name">${STAGE_LABELS[name]}</span>
      <span class="stage-status">${stage.status}</span>
    `;
    list.appendChild(li);
  });
}

function pollRun(runId) {
  if (state.pollTimer) clearInterval(state.pollTimer);
  const errorEl = document.getElementById("progress-error");
  errorEl.classList.add("hidden");

  state.pollTimer = setInterval(async () => {
    try {
      const run = await api(`/api/runs/${runId}`);
      renderStages(run.stages);
      if (run.status === "complete") {
        clearInterval(state.pollTimer);
        await loadNotes(runId);
        showView("notes");
      } else if (run.status === "failed") {
        clearInterval(state.pollTimer);
        const failedStage = Object.entries(run.stages).find(([, s]) => s.status === "failed");
        errorEl.textContent = failedStage ? `Failed at ${STAGE_LABELS[failedStage[0]]}: ${failedStage[1].error}` : "Run failed.";
        errorEl.classList.remove("hidden");
      }
    } catch (e) {
      clearInterval(state.pollTimer);
      errorEl.textContent = e.message;
      errorEl.classList.remove("hidden");
    }
  }, 2000);
}

// ---- Notes ----

async function loadNotes(runId) {
  state.currentRunId = runId;
  const data = await api(`/api/runs/${runId}/notes`);
  document.getElementById("notes-content").innerHTML = marked.parse(data.content);
  closeChat();
}

document.getElementById("btn-download").addEventListener("click", () => {
  if (state.currentRunId) window.location.href = `/api/runs/${state.currentRunId}/notes/download`;
});

document.getElementById("notes-content").addEventListener("mouseup", () => {
  const selection = window.getSelection().toString().trim();
  if (selection.length > 0) openChat(selection);
});

function openChat(selection) {
  state.chatSelection = selection;
  state.chatHistory = [];
  document.getElementById("chat-selection").textContent = selection;
  document.getElementById("chat-log").innerHTML = "";
  document.getElementById("chat-panel").classList.remove("hidden");
}

function closeChat() {
  document.getElementById("chat-panel").classList.add("hidden");
}

document.getElementById("chat-close").addEventListener("click", closeChat);

function appendChatMessage(role, text) {
  const log = document.getElementById("chat-log");
  const div = document.createElement("div");
  div.className = `chat-msg ${role}`;
  div.textContent = text;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function sendChat() {
  const input = document.getElementById("chat-input");
  const message = input.value.trim();
  if (!message || !state.currentRunId) return;
  input.value = "";
  appendChatMessage("user", message);
  try {
    const { reply } = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        run_id: state.currentRunId,
        message,
        history: state.chatHistory,
        selection: state.chatSelection,
      }),
    });
    state.chatHistory.push({ role: "user", content: message });
    state.chatHistory.push({ role: "assistant", content: reply });
    appendChatMessage("assistant", reply);
  } catch (e) {
    appendChatMessage("assistant", `Error: ${e.message}`);
  }
}

document.getElementById("chat-send").addEventListener("click", sendChat);
document.getElementById("chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendChat();
});

// ---- History ----

async function loadHistory() {
  const runs = await api("/api/runs");
  const list = document.getElementById("history-list");
  if (runs.length === 0) {
    list.innerHTML = '<p class="muted">No runs yet.</p>';
    return;
  }
  list.innerHTML = "";
  runs.forEach((run) => {
    const row = document.createElement("div");
    row.className = "history-row";
    row.innerHTML = `
      <div>
        <strong>${run.run_id}</strong>
        <span class="pill ${run.status}">${run.status}</span>
      </div>
      <button ${run.has_notes ? "" : "disabled"}>Open</button>
    `;
    row.querySelector("button").addEventListener("click", async () => {
      await loadNotes(run.run_id);
      showView("notes");
    });
    list.appendChild(row);
  });
}

// ---- Settings ----

async function loadSettings() {
  const cfg = await api("/api/config");
  document.getElementById("s-panopto").value = cfg.PANOPTO_BASE_URL || "";
  document.getElementById("s-llm-model").value = cfg.LLM_MODEL || "";
  document.getElementById("s-llm-key").value = cfg.LLM_API_KEY || "";
  document.getElementById("s-whisper-key").value = cfg.WHISPER_API_KEY || "";
}

document.getElementById("btn-save-settings").addEventListener("click", async () => {
  await api("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      PANOPTO_BASE_URL: document.getElementById("s-panopto").value.trim(),
      LLM_PROVIDER: document.getElementById("s-llm-provider").value,
      LLM_MODEL: document.getElementById("s-llm-model").value.trim(),
      LLM_API_KEY: document.getElementById("s-llm-key").value.trim(),
      WHISPER_PROVIDER: document.getElementById("s-whisper-provider").value,
      WHISPER_API_KEY: document.getElementById("s-whisper-key").value.trim(),
    }),
  });
  const saved = document.getElementById("settings-saved");
  saved.classList.remove("hidden");
  setTimeout(() => saved.classList.add("hidden"), 2000);
});
