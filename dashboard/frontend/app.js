// PK/PD Model Studio — frontend logic: file tree, chat, figures panel, and
// the "#" model-mention dropdown. No build step / framework — plain DOM.

const API = {
  chat: "/api/chat",
  tree: "/api/tree",
  models: "/api/models",
  figure: (name) => `/api/figures/${encodeURIComponent(name)}`,
};

let sessionId = null;
let models = [];
let mentionActive = false;
let mentionStart = -1; // index of '#' in the textarea when menu is open
let mentionIndex = 0;  // highlighted item in dropdown

const els = {
  tree: document.getElementById("tree"),
  messages: document.getElementById("messages"),
  composer: document.getElementById("composer"),
  input: document.getElementById("input"),
  sendBtn: document.getElementById("sendBtn"),
  mentionMenu: document.getElementById("mentionMenu"),
  figures: document.getElementById("figures"),
  statusPill: document.getElementById("statusPill"),
  newChatBtn: document.getElementById("newChatBtn"),
  lightbox: document.getElementById("lightbox"),
  lightboxImg: document.getElementById("lightboxImg"),
};

// ---------------- file tree ----------------

const FILE_ICONS = { py: "🐍", md: "📄", json: "🧾", txt: "📄", yaml: "🧾", yml: "🧾", png: "🖼️", csv: "📊", cfg: "⚙️" };

function iconFor(node) {
  if (node.type === "dir") return "📁";
  const ext = node.name.split(".").pop();
  return FILE_ICONS[ext] || "📄";
}

function renderTree(node, container, depth = 0) {
  if (node.type === "dir") {
    const wrap = document.createElement("div");
    wrap.className = "tree-node";
    const row = document.createElement("div");
    row.className = "tree-row";
    const isModelDir = depth === 1 && node.name && ["two_compartment", "two_compartment_tmdd", "indirect_response", "minpbpk"].includes(node.name);
    row.innerHTML = `<span class="chevron">▸</span><span class="tree-icon">${iconFor(node)}</span><span class="${isModelDir ? "tree-file-name model" : ""}">${node.name}</span>`;
    const childrenEl = document.createElement("div");
    childrenEl.className = "tree-children";
    (node.children || []).forEach((c) => renderTree(c, childrenEl, depth + 1));
    row.addEventListener("click", () => {
      row.classList.toggle("open");
      childrenEl.classList.toggle("open");
    });
    if (depth === 0) {
      row.classList.add("open");
      childrenEl.classList.add("open");
    }
    wrap.appendChild(row);
    wrap.appendChild(childrenEl);
    container.appendChild(wrap);
  } else {
    const row = document.createElement("div");
    row.className = "tree-row";
    row.style.marginLeft = "18px";
    row.innerHTML = `<span class="tree-icon">${iconFor(node)}</span><span>${node.name}</span>`;
    container.appendChild(row);
  }
}

async function loadTree() {
  try {
    const res = await fetch(API.tree);
    const data = await res.json();
    els.tree.innerHTML = "";
    (data.children || []).forEach((c) => renderTree(c, els.tree, 0));
  } catch (e) {
    els.tree.innerHTML = `<div class="figures-empty">Could not load file tree.</div>`;
  }
}

// ---------------- models / mention dropdown ----------------

async function loadModels() {
  try {
    const res = await fetch(API.models);
    models = await res.json();
  } catch (e) {
    models = [];
  }
}

function currentMentionQuery() {
  const text = els.input.value;
  const caret = els.input.selectionStart;
  const hashIdx = text.lastIndexOf("#", caret - 1);
  if (hashIdx === -1) return null;
  const between = text.slice(hashIdx + 1, caret);
  if (/\s/.test(between)) return null; // '#' was followed by a completed word + space
  return { hashIdx, query: between };
}

function openMentionMenu(query) {
  const q = query.toLowerCase();
  const matches = models.filter((m) =>
    m.trigger.toLowerCase().includes(q) ||
    m.aliases.some((a) => a.toLowerCase().replace(/[\s-]/g, "").includes(q.replace(/[\s-]/g, "")))
  );
  const list = matches.length ? matches : models;
  els.mentionMenu.innerHTML = "";
  list.forEach((m, i) => {
    const item = document.createElement("div");
    item.className = "mention-item" + (i === mentionIndex ? " active" : "");
    item.innerHTML = `<span class="mention-trigger">#${m.trigger}</span><span class="mention-desc">${m.display_name}</span>`;
    item.addEventListener("mousedown", (e) => {
      e.preventDefault();
      applyMention(m);
    });
    els.mentionMenu.appendChild(item);
  });
  els.mentionMenu.classList.remove("hidden");
  els.mentionMenu.dataset.list = JSON.stringify(list.map((m) => m.trigger));
  mentionActive = true;
}

function closeMentionMenu() {
  mentionActive = false;
  mentionIndex = 0;
  els.mentionMenu.classList.add("hidden");
}

function applyMention(model) {
  const info = currentMentionQuery();
  if (!info) return closeMentionMenu();
  const text = els.input.value;
  const before = text.slice(0, info.hashIdx);
  const after = text.slice(els.input.selectionStart);
  const insert = `#${model.trigger} `;
  els.input.value = before + insert + after;
  const caret = (before + insert).length;
  els.input.setSelectionRange(caret, caret);
  closeMentionMenu();
  els.input.focus();
}

els.input.addEventListener("input", () => {
  autoGrow();
  const info = currentMentionQuery();
  if (info) openMentionMenu(info.query);
  else closeMentionMenu();
});

els.input.addEventListener("keydown", (e) => {
  if (mentionActive) {
    const list = JSON.parse(els.mentionMenu.dataset.list || "[]");
    if (e.key === "ArrowDown") { e.preventDefault(); mentionIndex = Math.min(mentionIndex + 1, list.length - 1); openMentionMenu(currentMentionQuery().query); return; }
    if (e.key === "ArrowUp") { e.preventDefault(); mentionIndex = Math.max(mentionIndex - 1, 0); openMentionMenu(currentMentionQuery().query); return; }
    if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      const trigger = list[mentionIndex] || list[0];
      const model = models.find((m) => m.trigger === trigger);
      if (model) applyMention(model);
      return;
    }
    if (e.key === "Escape") { closeMentionMenu(); return; }
  }
  if (e.key === "Enter" && !e.shiftKey && !mentionActive) {
    e.preventDefault();
    els.composer.requestSubmit();
  }
});

function autoGrow() {
  els.input.style.height = "auto";
  els.input.style.height = Math.min(els.input.scrollHeight, 160) + "px";
}

// ---------------- chat ----------------

function addMessage({ role, html, tools, figures, isError, resultsFolder }) {
  const row = document.createElement("div");
  row.className = `msg msg-${role}` + (isError ? " msg-error" : "");
  const avatar = document.createElement("div");
  avatar.className = `msg-avatar avatar-${role}`;
  avatar.textContent = role === "user" ? "You" [0] : "✦";
  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML = html;

  if (tools && tools.length) {
    const toolsEl = document.createElement("div");
    toolsEl.className = "msg-tools";
    tools.forEach((t) => {
      const chip = document.createElement("span");
      chip.className = "tool-chip";
      chip.textContent = t.tool.replace("mcp__pkpd__", "");
      toolsEl.appendChild(chip);
    });
    bubble.appendChild(toolsEl);
  }

  if (figures && figures.length) {
    const figWrap = document.createElement("div");
    figWrap.className = "msg-figrefs";
    figures.forEach((f) => {
      const img = document.createElement("img");
      img.src = API.figure(f);
      img.addEventListener("click", () => openLightbox(img.src));
      figWrap.appendChild(img);
    });
    bubble.appendChild(figWrap);
  }

  if (figures && figures.length && resultsFolder) {
    const savedEl = document.createElement("div");
    savedEl.className = "msg-savepath";
    savedEl.textContent = `Saved to ${resultsFolder}/`;
    bubble.appendChild(savedEl);
  }

  row.appendChild(avatar);
  row.appendChild(bubble);
  els.messages.appendChild(row);
  els.messages.scrollTop = els.messages.scrollHeight;
  return row;
}

function addThinkingIndicator() {
  const row = document.createElement("div");
  row.className = "msg msg-assistant msg-thinking";
  row.id = "thinkingRow";
  row.innerHTML = `<div class="msg-avatar avatar-assistant">✦</div><div class="msg-bubble"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>`;
  els.messages.appendChild(row);
  els.messages.scrollTop = els.messages.scrollHeight;
}

function removeThinkingIndicator() {
  const el = document.getElementById("thinkingRow");
  if (el) el.remove();
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Minimal markdown: bold, inline code, line breaks, and pipe tables.
function renderMarkdown(text) {
  const lines = text.split("\n");
  let html = "";
  let i = 0;
  while (i < lines.length) {
    if (lines[i].trim().startsWith("|") && lines[i + 1] && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1])) {
      const tableLines = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) { tableLines.push(lines[i]); i++; }
      html += renderTable(tableLines);
      continue;
    }
    const line = escapeHtml(lines[i])
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    if (line.trim()) html += `<p>${line}</p>`;
    i++;
  }
  return html || `<p>${escapeHtml(text)}</p>`;
}

function renderTable(tableLines) {
  const rows = tableLines.filter((l, idx) => idx !== 1).map((l) =>
    l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim())
  );
  const [header, ...body] = rows;
  let html = "<table><thead><tr>";
  header.forEach((h) => (html += `<th>${escapeHtml(h)}</th>`));
  html += "</tr></thead><tbody>";
  body.forEach((r) => {
    html += "<tr>";
    r.forEach((c) => (html += `<td>${escapeHtml(c)}</td>`));
    html += "</tr>";
  });
  html += "</tbody></table>";
  return html;
}

function addFigureToPanel(filename, caption) {
  const empty = els.figures.querySelector(".figures-empty");
  if (empty) empty.remove();
  const card = document.createElement("div");
  card.className = "figure-card";
  const img = document.createElement("img");
  img.src = API.figure(filename);
  img.addEventListener("click", () => openLightbox(img.src));
  card.appendChild(img);
  const cap = document.createElement("div");
  cap.className = "figure-caption";
  cap.textContent = caption || filename;
  card.appendChild(cap);
  els.figures.prepend(card);
}

function openLightbox(src) {
  els.lightboxImg.src = src;
  els.lightbox.classList.remove("hidden");
}
els.lightbox.addEventListener("click", () => els.lightbox.classList.add("hidden"));

function setStatus(state) {
  els.statusPill.className = "pill pill-" + state;
  els.statusPill.textContent = state === "busy" ? "thinking…" : state === "error" ? "error" : "idle";
}

async function sendMessage(text) {
  addMessage({ role: "user", html: `<p>${escapeHtml(text)}</p>` });
  addThinkingIndicator();
  setStatus("busy");
  els.sendBtn.disabled = true;

  try {
    const res = await fetch(API.chat, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text }),
    });
    const data = await res.json();
    removeThinkingIndicator();

    if (!res.ok) {
      addMessage({ role: "assistant", html: `<p>Something went wrong: ${escapeHtml(data.detail || res.statusText)}</p>`, isError: true });
      setStatus("error");
      return;
    }

    sessionId = data.session_id;
    const html = renderMarkdown(data.text || "(no response text)");
    addMessage({ role: "assistant", html, tools: data.tool_calls, figures: data.figures, isError: data.is_error, resultsFolder: data.results_folder });
    (data.figures || []).forEach((f) => addFigureToPanel(f, text.slice(0, 60)));
    setStatus(data.is_error ? "error" : "idle");
  } catch (err) {
    removeThinkingIndicator();
    addMessage({ role: "assistant", html: `<p>Network error: ${escapeHtml(String(err))}</p>`, isError: true });
    setStatus("error");
  } finally {
    els.sendBtn.disabled = false;
  }
}

els.composer.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = els.input.value.trim();
  if (!text) return;
  els.input.value = "";
  autoGrow();
  closeMentionMenu();
  sendMessage(text);
});

els.newChatBtn.addEventListener("click", async () => {
  if (sessionId) {
    fetch(`/api/chat/${sessionId}/reset`, { method: "POST" }).catch(() => {});
  }
  sessionId = null;
  els.messages.innerHTML = "";
  addMessage({ role: "assistant", html: `<p>New chat started. Ask me to run a simulation — type <code>#</code> to pick a model.</p>` });
  setStatus("idle");
});

// ---------------- init ----------------

loadTree();
loadModels();
autoGrow();
