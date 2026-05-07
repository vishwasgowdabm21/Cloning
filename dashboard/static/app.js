const laneOrder = [
  "idea_inbox",
  "research_swarm",
  "evidence_graph",
  "script_lab",
  "visual_lab",
  "edit_brain",
  "publish_queue",
];

const laneTone = {
  idea_inbox: "tone-spark",
  research_swarm: "tone-research",
  evidence_graph: "tone-evidence",
  script_lab: "tone-script",
  visual_lab: "tone-visual",
  edit_brain: "tone-edit",
  publish_queue: "tone-launch",
};

const uiState = {
  selectedCardId: null,
  filterQuery: "",
  writerContext: "",
  currentView: "studio",
  stageFilter: "all",
  lastState: null,
  factoryState: null,
};

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function jsQuote(value = "") {
  return JSON.stringify(String(value ?? ""));
}

async function fetchState() {
  const response = await fetch("/api/state");
  return response.json();
}

async function fetchWriterContext() {
  const response = await fetch("/api/writer-context");
  return response.json();
}

async function fetchFactoryState() {
  const response = await fetch("/api/factory/state");
  return response.json();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let detail = `Request failed: ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch (error) {
      // Keep the HTTP status fallback.
    }
    throw new Error(detail);
  }
  return response.json();
}

function showToast(message, tone = "info") {
  const stack = document.getElementById("toast-stack");
  const toast = document.createElement("div");
  toast.className = `toast ${tone}`;
  toast.textContent = message;
  stack.appendChild(toast);
  requestAnimationFrame(() => toast.classList.add("visible"));
  setTimeout(() => {
    toast.classList.remove("visible");
    setTimeout(() => toast.remove(), 220);
  }, 2600);
}

async function runAction(message, action, successMessage) {
  try {
    showToast(message);
    const result = await action();
    showToast(successMessage || "Updated.", "success");
    await updateApp();
    return result;
  } catch (error) {
    console.error(error);
    showToast(error.message || "Action failed.", "error");
    throw error;
  }
}

function setView(view) {
  uiState.currentView = view;
  ["factory", "studio", "doctrine", "memory", "video"].forEach((name) => {
    const btn = document.getElementById(`view-${name}`);
    const panel = document.getElementById(`view-panel-${name}`);
    if (btn) btn.classList.toggle("active", name === view);
    if (panel) panel.classList.toggle("active", name === view);
  });
  if (view === "video") loadRenderHistory();
}

function formatDateTime(value = "") {
  if (!value) {
    return "No timestamp";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}

function compactCount(value = 0) {
  const number = Number(value || 0);
  if (number >= 1000) {
    return `${(number / 1000).toFixed(1)}k`;
  }
  return `${number}`;
}

function renderFactorySummary(factoryState) {
  const summary = factoryState?.summary || {};
  const cloud = factoryState?.cloud || {};
  const runs = factoryState?.runs || [];
  document.getElementById("factory-summary").innerHTML = `
    <article class="factory-metric">
      <span class="micro-label">Signals</span>
      <strong>${compactCount(summary.signals_found || 0)}</strong>
      <span>${escapeHtml((summary.subreddits_scanned || []).join(", ") || "No scans yet")}</span>
    </article>
    <article class="factory-metric">
      <span class="micro-label">Cloud Runs</span>
      <strong>${compactCount(runs.length || 0)}</strong>
      <span>${escapeHtml(cloud.project_id || "No project")}</span>
    </article>
    <article class="factory-metric">
      <span class="micro-label">Render Job</span>
      <strong>${escapeHtml(cloud.render_job?.status || "unknown")}</strong>
      <span>${escapeHtml(cloud.render_job?.name || "No job configured")}</span>
    </article>
  `;
}

function renderWorkflowGraph(factoryState) {
  const graph = factoryState?.graph || { nodes: [] };
  document.getElementById("workflow-graph").innerHTML = `
    <div class="workflow-track">
      ${(graph.nodes || [])
      .map(
        (node, index) => `
            <div class="workflow-segment">
              <article class="workflow-node ${escapeHtml(node.status || "idle")}">
                <div class="workflow-node-head">
                  <span class="status-dot ${escapeHtml(node.status || "idle")}"></span>
                  <span class="micro-label">Stage ${index + 1}</span>
                </div>
                <strong>${escapeHtml(node.title || node.id)}</strong>
                <span>${escapeHtml(node.meta || "")}</span>
              </article>
              ${index < (graph.nodes || []).length - 1 ? '<div class="workflow-link">→</div>' : ""}
            </div>
          `,
      )
      .join("")}
    </div>
  `;
}

function renderCloudExecutions(factoryState) {
  const executions = factoryState?.cloud?.recent_executions || [];
  document.getElementById("cloud-executions").innerHTML = executions
    .map(
      (execution) => `
        <article class="execution-card">
          <div class="execution-head">
            <strong>${escapeHtml(execution.title || execution.id)}</strong>
            <span class="status-pill ${escapeHtml(execution.status || "idle")}">${escapeHtml(execution.status || "unknown")}</span>
          </div>
          <span class="micro-label">${escapeHtml(execution.job_name || "cloud-run-job")}</span>
          <span class="execution-time">${escapeHtml(formatDateTime(execution.started_at || execution.completed_at || ""))}</span>
          ${execution.log_uri ? `<a class="text-link" href="${escapeHtml(execution.log_uri)}" target="_blank" rel="noreferrer">Open logs</a>` : ""}
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">No executions yet.</div>';
}

function renderOutputs(factoryState) {
  const outputs = factoryState?.cloud?.outputs || [];
  const htmlOut = outputs
    .map(
      (output) => `
        <article class="output-card">
          <strong>${escapeHtml(output.name || "artifact")}</strong>
          <span>${escapeHtml(formatDateTime(output.updated_at || ""))}</span>
          <span>${escapeHtml(compactCount(output.size || 0))} bytes</span>
          ${output.url ? `<a class="text-link" href="${escapeHtml(output.url)}" target="_blank" rel="noreferrer">Open Video</a>` : ""}
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">No render artifacts yet.</div>';

  document.getElementById("render-outputs").innerHTML = htmlOut;
  const videoVault = document.getElementById("video-render-outputs");
  if (videoVault) {
    videoVault.innerHTML = htmlOut;
  }
}

function renderCommunitySignals(factoryState) {
  const signals = factoryState?.signals || [];
  document.getElementById("community-signals").innerHTML = signals
    .map(
      (signal) => `
        <article class="signal-card">
          <div class="signal-head">
            <span class="meta-pill subtle">${escapeHtml(signal.subreddit ? `r/${signal.subreddit}` : signal.source || "signal")}</span>
            <span class="signal-score">${escapeHtml(compactCount(signal.score || 0))} upvotes</span>
          </div>
          <strong>${escapeHtml(signal.title || "Untitled signal")}</strong>
          <p>${escapeHtml(signal.summary || "No summary.")}</p>
          <div class="meta-row">
            ${(signal.tags || []).map((tag) => `<span class="meta-pill">${escapeHtml(tag)}</span>`).join("")}
          </div>
          ${signal.url ? `<a class="text-link" href="${escapeHtml(signal.url)}" target="_blank" rel="noreferrer">Open source</a>` : ""}
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">Run a community scan to populate live signal.</div>';
}

function renderCommunityRepos(factoryState) {
  const repos = factoryState?.repos || [];
  document.getElementById("community-repos").innerHTML = repos
    .map(
      (repo) => `
        <article class="repo-card">
          <div class="repo-head">
            <strong>${escapeHtml(repo.name || repo.slug)}</strong>
            <span class="repo-stars">★ ${escapeHtml(compactCount(repo.stars || 0))}</span>
          </div>
          <p>${escapeHtml(repo.description || "No description.")}</p>
          <div class="meta-row">
            <span class="meta-pill subtle">${escapeHtml(repo.language || "n/a")}</span>
            ${(repo.topics || []).slice(0, 3).map((topic) => `<span class="meta-pill">${escapeHtml(topic)}</span>`).join("")}
          </div>
          <a class="text-link" href="${escapeHtml(repo.url || "#")}" target="_blank" rel="noreferrer">Open repo</a>
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">No repos studied yet.</div>';
}

function renderFactoryRecommendations(factoryState) {
  const recommendations = factoryState?.recommendations || [];
  document.getElementById("factory-recommendations").innerHTML = recommendations
    .map(
      (item) => `
        <article class="recommendation-card">
          <span class="micro-label">Recommendation</span>
          <strong>${escapeHtml(item.title || "Untitled")}</strong>
          <p>${escapeHtml(item.reason || "")}</p>
          <div class="recommendation-action">${escapeHtml(item.action || "")}</div>
          <span class="recommendation-evidence">${escapeHtml(item.evidence || "")}</span>
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">No recommendations yet.</div>';
}

function formatStageLabel(stage = "") {
  return stage
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function renderFactoryJobs(factoryState) {
  const jobs = factoryState?.cloud?.jobs || [];
  document.getElementById("factory-jobs").innerHTML = jobs
    .map(
      (job) => `
        <article class="job-card">
          <div class="execution-head">
            <strong>${escapeHtml(job.name || "job")}</strong>
            <span class="status-pill ${escapeHtml(job.status || "idle")}">${escapeHtml(job.status || "unknown")}</span>
          </div>
          <span class="micro-label">${escapeHtml(job.latest_created_execution ? job.latest_created_execution.split("/").pop() : "No execution yet")}</span>
        </article>
      `,
    )
    .join("") || '<div class="empty-copy">No jobs discovered.</div>';
}

function renderFactoryRuns(factoryState) {
  const runs = factoryState?.runs || [];
  document.getElementById("factory-runs").innerHTML = runs
    .map((run) => {
      const stageMarkup = (run.stages || [])
        .map(
          (stage) => `
            <span class="stage-chip ${escapeHtml(stage.status || "idle")}">
              <span>${escapeHtml(formatStageLabel(stage.stage || ""))}</span>
              <strong>${escapeHtml(stage.status || "idle")}</strong>
            </span>
          `,
        )
        .join("");
      return `
        <article class="run-card">
          <div class="run-card-head">
            <div>
              <span class="micro-label">Run ${escapeHtml(run.id)}</span>
              <h3>${escapeHtml(run.title || run.topic || run.id)}</h3>
            </div>
            <span class="status-pill ${escapeHtml(run.status || "idle")}">${escapeHtml(run.status || "idle")}</span>
          </div>
          <p>${escapeHtml(run.angle || "Cloud-first production run. Start with signal, then escalate into writing and edit planning.")}</p>
          <div class="run-meta-row">
            <span>${escapeHtml(formatDateTime(run.updated_at || run.created_at || ""))}</span>
            ${run.creator_url ? `<a class="text-link" href="${escapeHtml(run.creator_url)}" target="_blank" rel="noreferrer">Creator seed</a>` : ""}
          </div>
          <div class="run-stage-row">
            ${stageMarkup || '<span class="empty-copy">No stage reports yet.</span>'}
          </div>
          <div class="run-card-actions">
            <button class="mini-button" type="button" onclick="launchFactoryStage(${jsQuote(run.id)}, 'writer_room')">Run Writer</button>
            <button class="mini-button" type="button" onclick="launchFactoryStage(${jsQuote(run.id)}, 'edit_plan')">Build Edit Plan</button>
            <button class="mini-button" type="button" onclick="launchFactoryStage(${jsQuote(run.id)}, 'creator_intel')">Refresh Creator Intel</button>
          </div>
        </article>
      `;
    })
    .join("") || '<div class="empty-copy">No cloud runs yet. Launch one from the composer.</div>';
}

function renderFactory(factoryState) {
  uiState.factoryState = factoryState;
  renderFactorySummary(factoryState);
  renderWorkflowGraph(factoryState);
  renderCloudExecutions(factoryState);
  renderFactoryJobs(factoryState);
  renderFactoryRuns(factoryState);
  renderOutputs(factoryState);
  renderCommunitySignals(factoryState);
  renderCommunityRepos(factoryState);
  renderFactoryRecommendations(factoryState);
}

function togglePalette(show) {
  const palette = document.getElementById("command-palette");
  palette.classList.toggle("hidden", !show);
  palette.setAttribute("aria-hidden", show ? "false" : "true");
  if (show) {
    const search = document.getElementById("command-search");
    search.focus();
    filterCommandPalette(search.value || "");
  }
}

function openDrawer(name) {
  document.getElementById("drawer-backdrop").classList.remove("hidden");
  ["brief", "feedback", "bible"].forEach((id) => {
    document.getElementById(`drawer-${id}`).classList.toggle("hidden", id !== name);
  });
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  ["brief", "feedback", "bible"].forEach((id) => {
    document.getElementById(`drawer-${id}`).classList.add("hidden");
  });
}

function filterCommandPalette(query) {
  const normalized = query.trim().toLowerCase();
  document.querySelectorAll("#command-grid .command-item").forEach((button) => {
    const haystack = `${button.textContent} ${button.dataset.command || ""}`.toLowerCase();
    button.classList.toggle("hidden", Boolean(normalized) && !haystack.includes(normalized));
  });
}

function getAllCards(board) {
  return (board?.lanes || []).flatMap((lane) => lane.cards || []);
}

function getFilteredCards(board) {
  const filtered = [];
  for (const lane of board?.lanes || []) {
    if (uiState.stageFilter !== "all" && lane.id !== uiState.stageFilter) {
      continue;
    }
    for (const card of filterCards(lane.cards || [])) {
      filtered.push(card);
    }
  }
  return filtered;
}

function selectAdjacentCard(direction) {
  const state = uiState.lastState;
  if (!state) {
    return;
  }
  const cards = getFilteredCards(state.board || { lanes: [] });
  if (!cards.length) {
    return;
  }
  const currentIndex = cards.findIndex((card) => card.id === uiState.selectedCardId);
  const nextIndex = currentIndex === -1 ? 0 : (currentIndex + direction + cards.length) % cards.length;
  uiState.selectedCardId = cards[nextIndex].id;
  renderFocusDeck(state.board || { lanes: [] });
  renderBoard(state.board || { lanes: [] });
}

function renderAgentRoster(roster) {
  document.getElementById("agent-roster").innerHTML = roster
    .map(
      (agent) => `
        <article class="agent-chip">
          <span class="agent-dot ${agent.status === "online" ? "live" : "standby"}"></span>
          <div>
            <div class="agent-name">${escapeHtml(agent.name)}</div>
            <div class="agent-role">${escapeHtml(agent.role)}</div>
          </div>
        </article>
      `,
    )
    .join("");
}

function renderBrief(brief) {
  const creators = (brief.target_creators || []).map((creator) => `<span class="meta-pill">${escapeHtml(creator)}</span>`).join("");
  const constraints = (brief.constraints || []).map((constraint) => `<span class="meta-pill subtle">${escapeHtml(constraint)}</span>`).join("");
  document.getElementById("active-brief").innerHTML = `
    <div class="brief-title">${escapeHtml(brief.title || "No active brief")}</div>
    <div class="brief-copy">${escapeHtml(brief.angle || "")}</div>
    <div class="brief-grid">
      <div><span class="field-label">Audience</span><strong>${escapeHtml(brief.audience || "YouTube")}</strong></div>
      <div><span class="field-label">Trend Window</span><strong>${escapeHtml(brief.trend_window || "7d")}</strong></div>
    </div>
    <div class="goal-card">${escapeHtml(brief.goal || "")}</div>
    <div class="meta-row">${creators || '<span class="meta-pill">No creator targets</span>'}</div>
    <div class="meta-row">${constraints || '<span class="meta-pill subtle">No constraints</span>'}</div>
  `;
}

function filterCards(cards) {
  const query = uiState.filterQuery.trim().toLowerCase();
  if (!query) {
    return cards;
  }
  return cards.filter((card) => {
    const haystack = [
      card.title,
      card.summary,
      ...(card.tags || []),
      ...(card.context?.target_creators || []),
      ...(card.context?.constraints || []),
      card.context?.notes || "",
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(query);
  });
}

function renderStageFilters(board) {
  const filterRow = document.getElementById("stage-filter-row");
  const lanes = board?.lanes || [];
  filterRow.innerHTML = [
    {
      id: "all",
      title: "All",
      count: lanes.reduce((sum, lane) => sum + (lane.cards || []).length, 0),
    },
    ...lanes.map((lane) => ({
      id: lane.id,
      title: lane.title,
      count: (lane.cards || []).length,
    })),
  ]
    .map(
      (lane) => `
        <button
          type="button"
          class="filter-chip ${uiState.stageFilter === lane.id ? "active" : ""}"
          onclick="setStageFilter('${lane.id}')"
        >
          <span>${escapeHtml(lane.title)}</span>
          <strong>${lane.count}</strong>
        </button>
      `,
    )
    .join("");
}

function renderBoard(board) {
  const lanes = (board.lanes || [])
    .filter((lane) => uiState.stageFilter === "all" || lane.id === uiState.stageFilter)
    .map((lane) => ({ ...lane, cards: filterCards(lane.cards || []) }));
  const total = lanes.reduce((sum, lane) => sum + lane.cards.length, 0);
  document.getElementById("task-count").textContent = `${total} runs`;

  document.getElementById("board").innerHTML = lanes
    .map((lane) => {
      const cards = lane.cards
        .map((card) => {
          const laneIndex = laneOrder.indexOf(lane.id);
          const prevLane = laneIndex > 0 ? laneOrder[laneIndex - 1] : null;
          const nextLane = laneIndex < laneOrder.length - 1 ? laneOrder[laneIndex + 1] : null;
          const creators = (card.context?.target_creators || []).slice(0, 2);
          return `
            <article class="story-card ${laneTone[lane.id] || ""} ${uiState.selectedCardId === card.id ? "selected" : ""}" onclick="selectCard('${card.id}')">
              <div class="story-head">
                <span class="story-badge">${escapeHtml(card.priority || "medium")}</span>
                <span class="story-owner">${escapeHtml(card.owner || "Lead Orchestrator")}</span>
              </div>
              <h3 class="story-title">${escapeHtml(card.title || "Untitled")}</h3>
              <p class="story-copy">${escapeHtml(card.summary || "")}</p>
              <div class="progress-meta">
                <span>${escapeHtml(card.status || "Queued")}</span>
                <span>${Number(card.progress || 0)}%</span>
              </div>
              <div class="progress-bar"><div class="progress-fill" style="width:${Number(card.progress || 0)}%"></div></div>
              <div class="meta-row">
                ${(card.tags || []).slice(0, 3).map((tag) => `<span class="meta-pill subtle">${escapeHtml(tag)}</span>`).join("")}
              </div>
              <div class="meta-row">
                ${creators.map((creator) => `<span class="meta-pill">${escapeHtml(creator)}</span>`).join("")}
              </div>
              <div class="story-actions">
                <button type="button" class="mini-button" ${prevLane ? "" : "disabled"} onclick="moveCard(event, '${card.id}', '${prevLane}')">Back</button>
                <button type="button" class="mini-button" ${nextLane ? "" : "disabled"} onclick="moveCard(event, '${card.id}', '${nextLane}')">Forward</button>
              </div>
            </article>
          `;
        })
        .join("");

      return `
        <section class="lane-shell ${laneTone[lane.id] || ""}">
          <div class="lane-head">
            <div class="lane-title">${escapeHtml(lane.title)}</div>
            <div class="lane-count">${lane.cards.length}</div>
          </div>
          <div class="lane-body">${cards || '<div class="empty-card">No runs here.</div>'}</div>
        </section>
      `;
    })
    .join("");
}

function findSelectedCard(board) {
  for (const lane of board.lanes || []) {
    for (const card of lane.cards || []) {
      if (card.id === uiState.selectedCardId) {
        return card;
      }
    }
  }
  const cards = getFilteredCards(board);
  return cards[0] || null;
}

function renderFocusDeck(board) {
  const card = findSelectedCard(board);
  if (card && !uiState.selectedCardId) {
    uiState.selectedCardId = card.id;
  }

  const deck = document.getElementById("focus-deck");
  const inspector = document.getElementById("inspector-summary");
  const memory = document.getElementById("inspector-memory");
  const telemetry = document.getElementById("selection-telemetry");

  if (!card) {
    deck.innerHTML = '<div class="empty-card">Create or select a run.</div>';
    inspector.innerHTML = '<div class="empty-card">No selected run.</div>';
    memory.innerHTML = '<div class="empty-card">No related memory.</div>';
    telemetry.innerHTML = '<div class="empty-card">No telemetry yet.</div>';
    return;
  }

  const checklist = (card.checklist || [])
    .map(
      (item, index) => `
        <button type="button" class="check-toggle ${item.done ? "done" : ""}" onclick="toggleChecklist(event, '${card.id}', ${index})">
          <span>${item.done ? "■" : "□"}</span>
          <span>${escapeHtml(item.label)}</span>
        </button>
      `,
    )
    .join("");

  deck.innerHTML = `
    <div class="focus-title">${escapeHtml(card.title || "Untitled")}</div>
    <p class="focus-copy">${escapeHtml(card.summary || "")}</p>
    <div class="focus-grid">
      <div><span class="field-label">Goal</span><strong>${escapeHtml(card.context?.goal || "No goal")}</strong></div>
      <div><span class="field-label">Trend Window</span><strong>${escapeHtml(card.context?.trend_window || "7d")}</strong></div>
      <div><span class="field-label">Audience</span><strong>${escapeHtml(card.context?.audience || "YouTube")}</strong></div>
      <div><span class="field-label">Operator</span><strong>${escapeHtml(card.owner || "Lead Orchestrator")}</strong></div>
    </div>
    <div class="meta-row">
      ${(card.context?.target_creators || []).map((creator) => `<span class="meta-pill">${escapeHtml(creator)}</span>`).join("") || '<span class="meta-pill">No creator targets</span>'}
    </div>
    <div class="meta-row">
      ${(card.context?.constraints || []).map((constraint) => `<span class="meta-pill subtle">${escapeHtml(constraint)}</span>`).join("") || '<span class="meta-pill subtle">No constraints</span>'}
    </div>
    <div class="focus-notes">${escapeHtml(card.context?.notes || "No notes captured.")}</div>
    <div class="focus-checklist">${checklist || '<div class="empty-card">No checklist items.</div>'}</div>
  `;

  inspector.innerHTML = `
    <div class="inspector-line"><span>Status</span><strong>${escapeHtml(card.status || "Queued")}</strong></div>
    <div class="inspector-line"><span>Progress</span><strong>${Number(card.progress || 0)}%</strong></div>
    <div class="inspector-line"><span>Owner</span><strong>${escapeHtml(card.owner || "Lead Orchestrator")}</strong></div>
    <div class="inspector-line"><span>Stage</span><strong>${escapeHtml(card.stage || "idea_inbox")}</strong></div>
  `;

  memory.innerHTML = `
    <div class="memory-note">${escapeHtml(card.context?.notes || "No notes bound to this run.")}</div>
    <div class="meta-row">
      ${(card.tags || []).map((tag) => `<span class="meta-pill subtle">${escapeHtml(tag)}</span>`).join("")}
    </div>
  `;

  const completed = (card.checklist || []).filter((item) => item.done).length;
  telemetry.innerHTML = `
    <div class="telemetry-line"><span>Checklist</span><strong>${completed}/${(card.checklist || []).length}</strong></div>
    <div class="telemetry-line"><span>Signal</span><strong>${(card.context?.target_creators || []).length} creators</strong></div>
    <div class="telemetry-line"><span>Pressure</span><strong>${escapeHtml(card.priority || "medium")}</strong></div>
  `;
}

function renderScene(scene) {
  const img = document.getElementById("preview-canvas");
  if (scene.preview_url) {
    img.src = scene.preview_url;
    img.style.display = "block";
  } else {
    img.removeAttribute("src");
    img.style.display = "none";
  }
  document.getElementById("scene-title").textContent = scene.title || "No live scene";
  document.getElementById("scene-timed").textContent = scene.timestamp || "00:00";
}

function renderChannelBibles(channelBibles) {
  document.getElementById("channel-bibles").innerHTML = channelBibles
    .filter((bible) => {
      if (!uiState.filterQuery) {
        return true;
      }
      return `${bible.name} ${bible.thesis} ${bible.voice}`.toLowerCase().includes(uiState.filterQuery.toLowerCase());
    })
    .map(
      (bible) => `
        <article class="bible-card" onclick="seedBibleEditor(${jsQuote(bible.name)}, ${jsQuote(bible.thesis)}, ${jsQuote(bible.voice)}, ${jsQuote(bible.current_experiment || "")}, ${jsQuote((bible.guardrails || []).join(", "))})">
          <div class="micro-label">${escapeHtml(bible.status || "active")}</div>
          <h3 class="card-title">${escapeHtml(bible.name)}</h3>
          <p class="card-copy">${escapeHtml(bible.thesis || "")}</p>
          <div class="card-copy"><strong>Voice:</strong> ${escapeHtml(bible.voice || "")}</div>
          <div class="card-copy"><strong>Experiment:</strong> ${escapeHtml(bible.current_experiment || "")}</div>
          <div class="meta-row">${(bible.guardrails || []).map((guardrail) => `<span class="meta-pill subtle">${escapeHtml(guardrail)}</span>`).join("")}</div>
        </article>
      `,
    )
    .join("") || '<div class="empty-card">No doctrine loaded.</div>';
}

function renderCreatorProfiles(profiles) {
  document.getElementById("creator-profiles").innerHTML = profiles
    .filter((profile) => {
      if (!uiState.filterQuery) {
        return true;
      }
      return `${profile.creator || ""} ${(profile.sample_hooks || []).join(" ")}`.toLowerCase().includes(uiState.filterQuery.toLowerCase());
    })
    .map(
      (profile) => `
        <article class="creator-card" onclick="seedCreator(${jsQuote(profile.id || profile.creator || "")}, ${jsQuote(profile.creator || "")})">
          <div class="creator-head">
            <strong>${escapeHtml(profile.creator || profile.id || "Unknown creator")}</strong>
            <span class="meta-pill subtle">${Number(profile.videos_analyzed || 0)} videos</span>
          </div>
          <div class="creator-metrics">
            <div><span class="field-label">Question Ratio</span><strong>${Number(profile.question_title_ratio || 0)}</strong></div>
            <div><span class="field-label">Transcript Count</span><strong>${Number(profile.transcript_count || 0)}</strong></div>
          </div>
          <div class="card-copy"><strong>Title patterns:</strong> ${(profile.top_title_phrases || []).slice(0, 3).map((item) => escapeHtml(Array.isArray(item) ? item[0] : item)).join(" / ") || "None"}</div>
          <div class="meta-row">${(profile.sample_hooks || []).slice(0, 2).map((hook) => `<span class="meta-pill subtle">${escapeHtml(hook.slice(0, 72))}</span>`).join("")}</div>
          <button type="button" class="mini-button" onclick="generateBibleForCreator(event, ${jsQuote(profile.id || profile.creator || "")}, ${jsQuote(profile.creator || "")})">Generate Doctrine</button>
        </article>
      `,
    )
    .join("") || '<div class="empty-card">No creator intel yet.</div>';
}

function renderMemory(feedbackEngine, runs, logs) {
  document.getElementById("learned-rules").innerHTML = (feedbackEngine.learned_rules || [])
    .map((rule) => `<article class="memory-card">${escapeHtml(rule)}</article>`)
    .join("") || '<div class="empty-card">No lessons.</div>';

  document.getElementById("recent-edits").innerHTML = (feedbackEngine.recent_edits || [])
    .map(
      (edit) => `
        <article class="memory-card">
          <div class="micro-label">${escapeHtml(edit.timestamp || "")}</div>
          <strong>${escapeHtml((edit.channels || []).join(", ") || "global")}</strong>
          <div class="card-copy">${escapeHtml(edit.change || "")}</div>
          <div class="card-copy">${escapeHtml(edit.lesson || "")}</div>
        </article>
      `,
    )
    .join("") || '<div class="empty-card">No edits captured.</div>';

  document.getElementById("run-history").innerHTML = (runs || [])
    .map(
      (run) => `
        <article class="memory-card">
          <div class="micro-label">${escapeHtml(run.status || "active")}</div>
          <strong>${escapeHtml(run.title || "Untitled run")}</strong>
          <div class="card-copy">${escapeHtml(run.angle || "")}</div>
        </article>
      `,
    )
    .join("") || '<div class="empty-card">No recent runs.</div>';

  document.getElementById("logs").innerHTML = (logs || [])
    .map(
      (log) => `
        <div class="log-entry">
          <span class="log-time">${escapeHtml(log.timestamp || "")}</span>
          <span class="log-agent">${escapeHtml(log.agent || "")}</span>
          <span class="log-message">${escapeHtml(log.message || "")}</span>
        </div>
      `,
    )
    .join("");
}

function renderPulse(state) {
  const board = state.board || { lanes: [] };
  const cards = getAllCards(board);
  const selected = findSelectedCard(board);
  const bottleneck = (board.lanes || []).reduce(
    (largest, lane) => ((lane.cards || []).length > largest.count ? { title: lane.title, count: (lane.cards || []).length } : largest),
    { title: "No pressure", count: 0 },
  );
  const avgProgress = cards.length
    ? Math.round(cards.reduce((sum, card) => sum + Number(card.progress || 0), 0) / cards.length)
    : 0;
  document.getElementById("pulse-now").textContent = selected ? selected.title : "No active run";
  document.getElementById("pulse-bottleneck").textContent = bottleneck.count ? `${bottleneck.title} (${bottleneck.count})` : "No pressure";
  document.getElementById("pulse-momentum").textContent = cards.length ? `${avgProgress}% average run energy` : "Cold start";
}

function renderMetrics(state) {
  const board = state.board || { lanes: [] };
  const cards = getAllCards(board);
  const selected = findSelectedCard(board);
  document.getElementById("open-runs").textContent = `${cards.length}`;
  document.getElementById("creator-count").textContent = `${(state.creator_profiles || []).length}`;
  document.getElementById("memory-count").textContent = `${(state.feedback_engine?.learned_rules || []).length}`;
  document.getElementById("active-lane").textContent = selected?.stage ? selected.stage.replaceAll("_", " ") : "idea inbox";
}

async function updateApp() {
  const [state, writerContextPayload, factoryState] = await Promise.all([fetchState(), fetchWriterContext(), fetchFactoryState()]);
  uiState.lastState = state;
  uiState.writerContext = writerContextPayload.context || "";

  renderAgentRoster(state.agent_roster || []);
  renderBrief(state.active_brief || {});
  renderStageFilters(state.board || { lanes: [] });
  renderBoard(state.board || { lanes: [] });
  renderFocusDeck(state.board || { lanes: [] });
  renderScene(state.current_scene || {});
  renderChannelBibles(state.channel_bibles || []);
  renderCreatorProfiles(state.creator_profiles || []);
  renderMemory(state.feedback_engine || {}, state.recent_runs || [], state.logs || []);
  renderPulse(state);
  renderMetrics(state);
  renderFactory(factoryState);

  document.getElementById("writer-context-preview").textContent = uiState.writerContext || "No writer context yet.";
}

async function moveCard(event, cardId, laneId) {
  event.stopPropagation();
  if (!laneId) {
    return;
  }
  uiState.selectedCardId = cardId;
  await runAction(
    "Updating stage.",
    () => postJson("/api/board/move", { card_id: cardId, to_lane_id: laneId }),
    "Stage updated.",
  );
}

function selectCard(cardId) {
  uiState.selectedCardId = cardId;
  if (uiState.lastState) {
    renderBoard(uiState.lastState.board || { lanes: [] });
    renderFocusDeck(uiState.lastState.board || { lanes: [] });
    renderMetrics(uiState.lastState);
    renderPulse(uiState.lastState);
  }
}

async function toggleChecklist(event, cardId, index) {
  event.stopPropagation();
  const state = uiState.lastState || (await fetchState());
  for (const lane of state.board.lanes || []) {
    for (const card of lane.cards || []) {
      if (card.id === cardId) {
        const checklist = [...(card.checklist || [])];
        if (!checklist[index]) {
          return;
        }
        checklist[index] = { ...checklist[index], done: !checklist[index].done };
        uiState.selectedCardId = cardId;
        await runAction(
          "Saving checklist.",
          () => postJson("/api/board/card", { ...card, checklist }),
          "Checklist saved.",
        );
        return;
      }
    }
  }
}

function seedCreator(creatorId, creatorName) {
  document.getElementById("bible-source-creator").value = creatorId || creatorName;
  document.getElementById("bible-generated-name").value = creatorName ? `${creatorName} Remix` : "";
  openDrawer("bible");
}

function seedBibleEditor(name, thesis, voice, experiment, guardrails) {
  document.getElementById("bible-name").value = name;
  document.getElementById("bible-thesis").value = thesis;
  document.getElementById("bible-voice").value = voice;
  document.getElementById("bible-experiment").value = experiment;
  document.getElementById("bible-guardrails").value = guardrails;
  openDrawer("bible");
}

async function generateBibleForCreator(event, creatorId, creatorName) {
  event.stopPropagation();
  await runAction(
    "Generating doctrine.",
    () =>
      postJson("/api/channel-bible/generate", {
        creator: creatorId || creatorName,
        channel_name: creatorName ? `${creatorName} Remix` : "",
      }),
    "Doctrine generated.",
  );
}

async function advanceSelected() {
  const state = uiState.lastState || (await fetchState());
  if (!uiState.selectedCardId) {
    showToast("Select a run first.", "error");
    return;
  }
  for (const lane of state.board.lanes || []) {
    for (const card of lane.cards || []) {
      if (card.id === uiState.selectedCardId) {
        const idx = laneOrder.indexOf(lane.id);
        const next = laneOrder[idx + 1];
        if (!next) {
          showToast("This run is already at the final stage.");
          return;
        }
        await runAction(
          "Advancing selected run.",
          () => postJson("/api/board/move", { card_id: card.id, to_lane_id: next }),
          "Run advanced.",
        );
        return;
      }
    }
  }
}

async function copyWriterContext() {
  if (!uiState.writerContext) {
    showToast("No writer context yet.", "error");
    return;
  }
  try {
    await navigator.clipboard.writeText(uiState.writerContext);
    showToast("Writer context copied.", "success");
  } catch (error) {
    console.error("Clipboard write failed", error);
    showToast("Clipboard write failed.", "error");
  }
}

async function triggerFactoryStart() {
  const state = uiState.lastState || (await fetchState());
  const selected = findSelectedCard(state.board || { lanes: [] });
  if (!selected) {
    showToast("Create a run first.", "error");
    return;
  }
  uiState.selectedCardId = selected.id;
  await runAction(
    "Launching swarm.",
    () =>
      postJson("/api/factory/start", {
        run_id: selected.id,
        topic: selected.title,
      }),
    "Swarm launched.",
  );
}

async function launchFactoryPipeline() {
  const title = document.getElementById("factory-run-title").value.trim();
  if (!title) {
    showToast("Run title is required.", "error");
    return;
  }
  await runAction(
    "Launching cloud pipeline.",
    () =>
      postJson("/api/factory/pipeline", {
        title,
        angle: document.getElementById("factory-run-angle").value.trim(),
        goal: document.getElementById("factory-run-goal").value.trim(),
        notes: document.getElementById("factory-run-notes").value.trim(),
        creator_url: document.getElementById("factory-run-creator-url").value.trim(),
        video_url: document.getElementById("factory-run-video-url").value.trim(),
        channel_name: document.getElementById("factory-run-channel").value.trim() || "Main YouTube",
        target_creators: document.getElementById("factory-run-creators").value.split(",").map((value) => value.trim()).filter(Boolean),
        max_videos: Number(document.getElementById("factory-run-max-videos").value || 10),
      }),
    "Cloud pipeline launched.",
  );
  document.getElementById("factory-launch-form").reset();
  document.getElementById("factory-run-max-videos").value = 10;
  document.getElementById("factory-run-channel").value = "Main YouTube";
}

async function launchFactoryStage(runId, stage) {
  const run = (uiState.factoryState?.runs || []).find((item) => item.id === runId) || {};
  await runAction(
    `Launching ${formatStageLabel(stage)}.`,
    () =>
      postJson("/api/factory/stage", {
        run_id: runId,
        stage,
        topic: run.topic || run.title || "",
        channel_name: "Main YouTube",
      }),
    `${formatStageLabel(stage)} started.`,
  );
}

async function runFactoryScan() {
  await runAction(
    "Scanning Reddit and GitHub.",
    () => postJson("/api/factory/scan", {}),
    "Community signal refreshed.",
  );
}

async function triggerRenderJob() {
  await runAction(
    "Triggering Cloud Run render.",
    () => postJson("/api/factory/render-job", {}),
    "Cloud render job triggered.",
  );
}

async function refreshFactoryState() {
  try {
    const factoryState = await fetchFactoryState();
    renderFactory(factoryState);
    showToast("Factory state refreshed.", "success");
  } catch (error) {
    console.error(error);
    showToast(error.message || "Factory refresh failed.", "error");
  }
}

function setStageFilter(stageId) {
  uiState.stageFilter = stageId;
  if (uiState.lastState) {
    renderStageFilters(uiState.lastState.board || { lanes: [] });
    renderBoard(uiState.lastState.board || { lanes: [] });
    renderFocusDeck(uiState.lastState.board || { lanes: [] });
  }
}

document.getElementById("brief-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await runAction(
    "Igniting run.",
    () =>
      postJson("/api/brief", {
        title: document.getElementById("brief-title").value.trim(),
        angle: document.getElementById("brief-angle").value.trim(),
        audience: "YouTube",
        goal: document.getElementById("brief-goal").value.trim(),
        notes: document.getElementById("brief-notes").value.trim(),
        trend_window: document.getElementById("brief-trend-window").value.trim() || "7d",
        target_creators: document.getElementById("brief-creators").value.split(",").map((v) => v.trim()).filter(Boolean),
        constraints: document.getElementById("brief-constraints").value.split(",").map((v) => v.trim()).filter(Boolean),
      }),
    "Run created.",
  );
  event.target.reset();
  document.getElementById("brief-trend-window").value = "7d";
  closeDrawer();
});

document.getElementById("feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await runAction(
    "Saving lesson.",
    () =>
      postJson("/api/feedback", {
        change: document.getElementById("feedback-change").value.trim(),
        lesson: document.getElementById("feedback-lesson").value.trim(),
        channels: document.getElementById("feedback-channels").value.split(",").map((v) => v.trim()).filter(Boolean),
        systems: document.getElementById("feedback-systems").value.split(",").map((v) => v.trim()).filter(Boolean),
      }),
    "Lesson locked.",
  );
  event.target.reset();
  closeDrawer();
});

document.getElementById("channel-bible-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await runAction(
    "Updating doctrine.",
    () =>
      postJson("/api/channel-bible", {
        name: document.getElementById("bible-name").value.trim(),
        thesis: document.getElementById("bible-thesis").value.trim(),
        voice: document.getElementById("bible-voice").value.trim(),
        current_experiment: document.getElementById("bible-experiment").value.trim(),
        guardrails: document.getElementById("bible-guardrails").value.split(",").map((v) => v.trim()).filter(Boolean),
        status: "active",
      }),
    "Doctrine updated.",
  );
  closeDrawer();
});

document.getElementById("channel-bible-generate-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await runAction(
    "Generating doctrine.",
    () =>
      postJson("/api/channel-bible/generate", {
        creator: document.getElementById("bible-source-creator").value.trim(),
        channel_name: document.getElementById("bible-generated-name").value.trim(),
      }),
    "Doctrine generated.",
  );
  closeDrawer();
});

document.getElementById("creator-intake-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const creatorUrl = document.getElementById("creator-intake-url").value.trim();
  const videoUrl = document.getElementById("creator-video-url").value.trim();
  await runAction(
    "Ingesting creator intelligence.",
    () =>
      postJson("/api/creator-intel/ingest", {
        creator_url: creatorUrl,
        video_url: videoUrl,
        label: document.getElementById("creator-intake-label").value.trim() || creatorUrl || videoUrl,
        max_videos: Number(document.getElementById("creator-max-videos").value || 12),
        keywords: document.getElementById("creator-keywords").value.split(",").map((v) => v.trim()).filter(Boolean),
      }),
    "Creator intelligence ingested.",
  );
  event.target.reset();
  document.getElementById("creator-max-videos").value = 12;
});

document.getElementById("factory-launch-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  await launchFactoryPipeline();
});

document.getElementById("global-search").addEventListener("input", (event) => {
  uiState.filterQuery = event.target.value || "";
  if (uiState.lastState) {
    renderStageFilters(uiState.lastState.board || { lanes: [] });
    renderBoard(uiState.lastState.board || { lanes: [] });
    renderFocusDeck(uiState.lastState.board || { lanes: [] });
    renderChannelBibles(uiState.lastState.channel_bibles || []);
    renderCreatorProfiles(uiState.lastState.creator_profiles || []);
  }
});

document.getElementById("command-search").addEventListener("input", (event) => {
  filterCommandPalette(event.target.value || "");
});

document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    togglePalette(true);
    return;
  }
  if (event.key === "Escape") {
    togglePalette(false);
    closeDrawer();
    return;
  }
  if (event.target.matches("input, textarea")) {
    return;
  }
  if (event.key.toLowerCase() === "j") {
    event.preventDefault();
    selectAdjacentCard(1);
  }
  if (event.key.toLowerCase() === "k") {
    event.preventDefault();
    selectAdjacentCard(-1);
  }
  if (event.key === "]") {
    event.preventDefault();
    advanceSelected();
  }
  if (event.key === "[") {
    event.preventDefault();
    const state = uiState.lastState;
    if (!state || !uiState.selectedCardId) {
      return;
    }
    for (const lane of state.board.lanes || []) {
      for (const card of lane.cards || []) {
        if (card.id === uiState.selectedCardId) {
          const idx = laneOrder.indexOf(lane.id);
          const prev = laneOrder[idx - 1];
          if (prev) {
            postJson("/api/board/move", { card_id: card.id, to_lane_id: prev })
              .then(updateApp)
              .catch((error) => showToast(error.message || "Move failed.", "error"));
          }
          return;
        }
      }
    }
  }
  if (event.key === "1") {
    setView("factory");
  }
  if (event.key === "2") {
    setView("studio");
  }
  if (event.key === "3") {
    setView("doctrine");
  }
  if (event.key === "4") {
    setView("memory");
  }
});

updateApp();
setView("factory");
setInterval(updateApp, 4000);

window.togglePalette = togglePalette;
window.openDrawer = openDrawer;
window.closeDrawer = closeDrawer;
window.setView = setView;
window.moveCard = moveCard;
window.selectCard = selectCard;
window.toggleChecklist = toggleChecklist;
window.seedCreator = seedCreator;
window.seedBibleEditor = seedBibleEditor;
window.generateBibleForCreator = generateBibleForCreator;
window.advanceSelected = advanceSelected;
window.copyWriterContext = copyWriterContext;
window.setStageFilter = setStageFilter;
window.triggerFactoryStart = triggerFactoryStart;
window.launchFactoryPipeline = launchFactoryPipeline;
window.launchFactoryStage = launchFactoryStage;
window.runFactoryScan = runFactoryScan;
window.triggerRenderJob = triggerRenderJob;
window.refreshFactoryState = refreshFactoryState;

let videoQueueState = [];
let currentVideoFilter = "All";

async function launchVideoRenderJob() {
  const title = document.getElementById("video-engine-title").value.trim();
  const channel = document.getElementById("video-engine-channel").value.trim();
  const duration = Number(document.getElementById("video-engine-duration").value) || 60;
  const audio_url = document.getElementById("video-engine-audio").value.trim();
  const bg_url = document.getElementById("video-engine-bg").value.trim();
  const fg_url = document.getElementById("video-engine-fg").value.trim();
  const mode = document.getElementById("video-engine-mode").value.trim();

  await runAction(
    "Queueing video render pipeline.",
    () => postJson("/api/video/render", {
      title, channel, duration, audio_url, bg_url, fg_url, mode
    }),
    "Video render queued."
  );

  videoQueueState.unshift({ title, channel, mode, status: "queued", time: new Date().toLocaleTimeString() });
  renderVideoQueue();
}

function filterVideoQueue(channel) {
  currentVideoFilter = channel;
  document.querySelectorAll("#video-channel-filters .filter-chip").forEach(el => {
    el.classList.toggle("active", el.innerText === channel);
  });
  renderVideoQueue();
}

function renderVideoQueue() {
  const container = document.getElementById("video-engine-queue");
  const filtered = videoQueueState.filter(v => currentVideoFilter === "All" || v.channel === currentVideoFilter);

  if (filtered.length === 0) {
    container.innerHTML = '<div class="empty-copy">Queue is currently empty. Run a job above to start the pipeline.</div>';
    return;
  }

  container.innerHTML = filtered.map(v => `
      <div class="execution-card">
          <div class="execution-head">
              <div style="display:flex; align-items:center; gap:10px;">
                <span class="status-dot ${v.status === 'queued' ? 'ready' : 'running'}"></span>
                <strong>${escapeHtml(v.title)}</strong>
              </div>
              <span class="status-pill ${v.status === 'queued' ? 'ready' : 'running'}">${escapeHtml(v.status)}</span>
          </div>
          <div style="font-size:12px; color:var(--muted); margin-top:5px; display:flex; justify-content:space-between;">
              <span>Channel: ${escapeHtml(v.channel)}</span>
              <span>Mode: ${escapeHtml(v.mode)}</span>
          </div>
      </div>
  `).join("");
}

function refreshRenderJobs() {
  showToast("Pipeline refreshed.", "success");
  renderVideoQueue();
}

window.launchVideoRenderJob = launchVideoRenderJob;
window.filterVideoQueue = filterVideoQueue;
window.refreshRenderJobs = refreshRenderJobs;

// ═══════════════════════════════════════════════════════════
// RENDER STUDIO
// ═══════════════════════════════════════════════════════════

const studioState = {
  audioGcsUrl: "",
  audioDuration: 60,
  activeExecution: null,
  logSse: null,
};

// ── Audio upload ──────────────────────────────────────────

function handleAudioDrop(event) {
  event.preventDefault();
  document.getElementById("drop-zone").classList.remove("drop-hover");
  const file = event.dataTransfer.files[0];
  if (file) handleAudioFile(file);
}

async function handleAudioFile(file) {
  if (!file) return;
  const dz = document.getElementById("drop-zone");
  const nameEl = document.getElementById("drop-filename");
  const hintEl = document.getElementById("drop-hint");
  const status = document.getElementById("audio-status");

  nameEl.textContent = file.name;
  hintEl.textContent = "Uploading to GCS…";
  status.style.display = "block";
  status.textContent = "⏳ Uploading…";
  dz.style.pointerEvents = "none";

  try {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/render/upload-audio", { method: "POST", body: form });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();

    studioState.audioGcsUrl = data.gcs_url;
    studioState.audioDuration = data.duration;

    hintEl.textContent = `${Math.floor(data.duration / 60)}m ${data.duration % 60}s · ready`;
    status.textContent = `✅ Uploaded: ${data.filename}`;
    status.style.background = "rgba(34,197,94,0.1)";
    status.style.color = "#22c55e";
    status.style.border = "1px solid rgba(34,197,94,0.2)";

    const durRow = document.getElementById("render-duration-row");
    durRow.style.display = "flex";
    document.getElementById("render-duration-display").textContent =
      `${Math.floor(data.duration / 60)}m ${data.duration % 60}s`;
  } catch (err) {
    status.textContent = `❌ Upload failed: ${err.message}`;
    status.style.background = "rgba(239,68,68,0.1)";
    status.style.color = "#ef4444";
    hintEl.textContent = "Upload failed — try again";
  } finally {
    dz.style.pointerEvents = "";
  }
}

// ── Pipeline stage helpers ────────────────────────────────

const STAGE_KEYWORDS = {
  "ps-script":   ["Generating script", "CreativeDirector", "Script override", "✍️"],
  "ps-research": ["ImageAgent", "Searching Pexels", "image search", "downloaded"],
  "ps-assets":   ["AssetSelector", "vision QA", "scored", "selected", "manifest"],
  "ps-render":   ["remotion", "Rendering", "frames", "ffmpeg", "encoded"],
  "ps-upload":   ["Uploading output", "Upload complete", "gs://", "DONE"],
};

function detectStage(msg) {
  for (const [stageId, keywords] of Object.entries(STAGE_KEYWORDS)) {
    if (keywords.some(kw => msg.toLowerCase().includes(kw.toLowerCase()))) {
      return stageId;
    }
  }
  return null;
}

function setStageActive(stageId) {
  const stageOrder = ["ps-script", "ps-research", "ps-assets", "ps-render", "ps-upload"];
  const idx = stageOrder.indexOf(stageId);
  stageOrder.forEach((id, i) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.remove("ps-active", "ps-done", "ps-error");
    if (i < idx) el.classList.add("ps-done");
    else if (i === idx) el.classList.add("ps-active");
  });
}

function setAllStagesDone() {
  ["ps-script", "ps-research", "ps-assets", "ps-render", "ps-upload"].forEach(id => {
    const el = document.getElementById(id);
    if (el) { el.classList.remove("ps-active", "ps-error"); el.classList.add("ps-done"); }
  });
}

function setAllStagesError() {
  ["ps-script", "ps-research", "ps-assets", "ps-render", "ps-upload"].forEach(id => {
    const el = document.getElementById(id);
    if (el && el.classList.contains("ps-active")) {
      el.classList.remove("ps-active");
      el.classList.add("ps-error");
    }
  });
}

function resetPipelineStages() {
  ["ps-script", "ps-research", "ps-assets", "ps-render", "ps-upload"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.remove("ps-active", "ps-done", "ps-error");
  });
}

// ── Terminal helpers ──────────────────────────────────────

function termAppend(msg, type = "") {
  const term = document.getElementById("render-terminal");
  if (!term) return;
  const line = document.createElement("span");
  line.className = `term-line ${type}`;

  // Detect line type from content
  if (!type) {
    if (msg.includes("✅") || msg.includes("complete") || msg.includes("DONE")) type = "term-success";
    else if (msg.includes("❌") || msg.includes("ERROR") || msg.includes("FATAL")) type = "term-error";
    else if (msg.includes("WARNING") || msg.includes("⚠️")) type = "term-warn";
    else if (msg.includes("remotion") || msg.includes("frame")) type = "term-render";
    line.className = `term-line ${type}`;
  }

  line.textContent = msg;
  term.appendChild(line);
  term.scrollTop = term.scrollHeight;

  // Keep max 500 lines
  while (term.children.length > 500) term.removeChild(term.firstChild);
}

function termClear() {
  const term = document.getElementById("render-terminal");
  if (term) term.innerHTML = "";
}

function setBadge(status) {
  const badge = document.getElementById("monitor-badge");
  if (!badge) return;
  badge.className = "monitor-badge";
  if (status === "running") { badge.classList.add("badge-running"); badge.textContent = "● running"; }
  else if (status === "done") { badge.classList.add("badge-done"); badge.textContent = "✓ done"; }
  else if (status === "error") { badge.classList.add("badge-error"); badge.textContent = "✗ failed"; }
  else { badge.textContent = "idle"; }
}

// ── Start render ──────────────────────────────────────────

async function launchRender() {
  const topic = document.getElementById("render-topic").value.trim();
  if (!topic) { alert("Please enter a topic."); return; }

  const btn = document.getElementById("launch-btn");
  const btnText = document.getElementById("launch-btn-text");
  btn.disabled = true;
  btnText.textContent = "Launching…";

  termClear();
  resetPipelineStages();
  setBadge("running");
  termAppend("Submitting job to Google Cloud Run…", "term-sys");

  try {
    const payload = {
      topic,
      audio_gcs_url: studioState.audioGcsUrl,
      duration: studioState.audioDuration,
      fast: document.getElementById("render-fast").checked,
      image_topic: document.getElementById("render-image-topic").value.trim(),
      script_text: document.getElementById("render-script").value.trim(),
    };

    const res = await fetch("/api/render/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err);
    }
    const data = await res.json();
    studioState.activeExecution = data.execution;

    document.getElementById("monitor-execution").textContent = data.execution;
    termAppend(`Job started: ${data.execution}`, "term-success");
    termAppend(`Output file: ${data.output_file}`, "term-sys");

    startLogStream(data.execution);
  } catch (err) {
    termAppend(`❌ Failed to start: ${err.message}`, "term-error");
    setBadge("error");
  } finally {
    btn.disabled = false;
    btnText.textContent = "Launch Render";
  }
}

// ── SSE log streaming ─────────────────────────────────────

function startLogStream(execution) {
  if (studioState.logSse) {
    studioState.logSse.close();
    studioState.logSse = null;
  }

  termAppend("Connecting to log stream…", "term-sys");
  const sse = new EventSource(`/api/render/logs/${encodeURIComponent(execution)}`);
  studioState.logSse = sse;

  sse.onmessage = (event) => {
    try {
      const d = JSON.parse(event.data);
      if (d.type === "log") {
        const ts = d.ts ? new Date(d.ts).toLocaleTimeString("en-GB", { hour12: false }) : "";
        termAppend(`[${ts}] ${d.msg}`);
        const stage = detectStage(d.msg);
        if (stage) setStageActive(stage);
      } else if (d.type === "done") {
        termAppend(d.msg, "term-success");
        setAllStagesDone();
        setBadge("done");
        sse.close();
        loadRenderHistory();
      } else if (d.type === "error") {
        termAppend(d.msg, "term-error");
        setAllStagesError();
        setBadge("error");
        sse.close();
      } else if (d.type === "timeout") {
        termAppend(d.msg, "term-warn");
        sse.close();
      }
    } catch (e) {
      termAppend(event.data);
    }
  };

  sse.onerror = () => {
    termAppend("Log stream disconnected.", "term-warn");
    sse.close();
  };
}

// ── History ───────────────────────────────────────────────

async function loadRenderHistory() {
  const grid = document.getElementById("render-history-grid");
  if (!grid) return;
  grid.innerHTML = '<div class="history-empty">Loading…</div>';
  try {
    const res = await fetch("/api/render/history");
    const data = await res.json();
    const execs = data.executions || [];
    if (!execs.length) {
      grid.innerHTML = '<div class="history-empty">No renders yet.</div>';
      return;
    }
    grid.innerHTML = execs.map(ex => {
      const dotClass = ex.status === "done" ? "dot-done" : ex.status === "running" ? "dot-running" : "dot-failed";
      const date = ex.created ? new Date(ex.created).toLocaleDateString("en-GB", { month:"short", day:"numeric", hour:"2-digit", minute:"2-digit" }) : "—";
      const dlBtn = ex.download_url
        ? `<a class="history-dl" href="${ex.download_url}" download>⬇ Download</a>`
        : ex.status === "running"
        ? `<button class="history-dl" onclick="startLogStream('${ex.name}')">▶ View Logs</button>`
        : `<span class="history-meta">${ex.status}</span>`;
      return `
        <div class="history-card">
          <div class="history-status-dot ${dotClass}"></div>
          <div class="history-topic">${escapeHtml(ex.topic || ex.name)}</div>
          <div class="history-meta">${date}</div>
          ${dlBtn}
        </div>`;
    }).join("");
  } catch (err) {
    grid.innerHTML = `<div class="history-empty">Error loading history: ${escapeHtml(err.message)}</div>`;
  }
}

// Auto-load history when switching to video view
const _origSetView = typeof setView === "function" ? setView : null;
if (_origSetView) {
  window.__studioSetViewHooked = true;
}

document.addEventListener("DOMContentLoaded", () => {
  // Load history on page load if video tab is active
  if (document.getElementById("view-panel-video")?.classList.contains("active")) {
    loadRenderHistory();
  }
});
