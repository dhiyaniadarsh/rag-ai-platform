const state = {
  conversations: [],
  activeConversationId: null,
  isStreaming: false,
  abortController: null,
  feedbackTarget: null,
};

const els = {
  sidebar: document.getElementById("sidebar"),
  sidebarBackdrop: document.getElementById("sidebarBackdrop"),
  openSidebarBtn: document.getElementById("openSidebarBtn"),
  closeSidebarBtn: document.getElementById("closeSidebarBtn"),
  newChatBtn: document.getElementById("newChatBtn"),
  openDocsBtn: document.getElementById("openDocsBtn"),
  manualCountBadge: document.getElementById("manualCountBadge"),
  conversationList: document.getElementById("conversationList"),
  healthStatus: document.getElementById("healthStatus"),
  healthText: document.getElementById("healthText"),
  modelMeta: document.getElementById("modelMeta"),
  activeChatTitle: document.getElementById("activeChatTitle"),
  refreshStatusBtn: document.getElementById("refreshStatusBtn"),
  errorBanner: document.getElementById("errorBanner"),
  errorBannerText: document.getElementById("errorBannerText"),
  dismissErrorBtn: document.getElementById("dismissErrorBtn"),
  messagesContainer: document.getElementById("messagesContainer"),
  welcomeState: document.getElementById("welcomeState"),
  messagesList: document.getElementById("messagesList"),
  chatForm: document.getElementById("chatForm"),
  questionInput: document.getElementById("questionInput"),
  sendBtn: document.getElementById("sendBtn"),
  stopBtn: document.getElementById("stopBtn"),
  pdfDrawer: document.getElementById("pdfDrawer"),
  pdfDrawerTitle: document.getElementById("pdfDrawerTitle"),
  pdfDrawerMeta: document.getElementById("pdfDrawerMeta"),
  pdfSnippetBox: document.getElementById("pdfSnippetBox"),
  pdfExternalLink: document.getElementById("pdfExternalLink"),
  pdfFrame: document.getElementById("pdfFrame"),
  docxPreviewContainer: document.getElementById("docxPreviewContainer"),
  closePdfBtn: document.getElementById("closePdfBtn"),
  docsModal: document.getElementById("docsModal"),
  closeDocsBtn: document.getElementById("closeDocsBtn"),
  uploadZone: document.getElementById("uploadZone"),
  pdfFileInput: document.getElementById("pdfFileInput"),
  chooseFileBtn: document.getElementById("chooseFileBtn"),
  syncAllBtn: document.getElementById("syncAllBtn"),
  jobStatusBar: document.getElementById("jobStatusBar"),
  documentsList: document.getElementById("documentsList"),
  feedbackModal: document.getElementById("feedbackModal"),
  closeFeedbackBtn: document.getElementById("closeFeedbackBtn"),
  cancelFeedbackBtn: document.getElementById("cancelFeedbackBtn"),
  submitFeedbackBtn: document.getElementById("submitFeedbackBtn"),
  feedbackCommentInput: document.getElementById("feedbackCommentInput"),
};

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderMarkdown(rawText) {
  const escaped = escapeHtml(rawText || "");
  const codeBlocks = [];
  let text = escaped.replace(/```([\w-]*)\n([\s\S]*?)```/g, (_, _lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre><code>${code.trimEnd()}</code></pre>`);
    return `@@CODEBLOCK_${idx}@@`;
  });

  text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  text = text.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");

  const lines = text.split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      out.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      out.push("</ol>");
      inOl = false;
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (/^@@CODEBLOCK_\d+@@$/.test(trimmed)) {
      closeLists();
      out.push(trimmed);
    } else if (/^#{1,3}\s+/.test(trimmed)) {
      closeLists();
      out.push(`<p><strong>${trimmed.replace(/^#{1,3}\s+/, "")}</strong></p>`);
    } else if (/^[-*]\s+/.test(trimmed)) {
      if (inOl) {
        out.push("</ol>");
        inOl = false;
      }
      if (!inUl) {
        out.push("<ul>");
        inUl = true;
      }
      out.push(`<li>${trimmed.replace(/^[-*]\s+/, "")}</li>`);
    } else if (/^\d+\.\s+/.test(trimmed)) {
      if (inUl) {
        out.push("</ul>");
        inUl = false;
      }
      if (!inOl) {
        out.push("<ol>");
        inOl = true;
      }
      out.push(`<li>${trimmed.replace(/^\d+\.\s+/, "")}</li>`);
    } else if (!trimmed) {
      closeLists();
    } else {
      closeLists();
      out.push(`<p>${trimmed}</p>`);
    }
  }
  closeLists();

  let html = out.join("");
  codeBlocks.forEach((block, idx) => {
    html = html.replace(`@@CODEBLOCK_${idx}@@`, block);
  });
  return html || "<p></p>";
}

function showError(message) {
  els.errorBannerText.textContent = message;
  els.errorBanner.classList.remove("hidden");
}

function clearError() {
  els.errorBanner.classList.add("hidden");
}

function toggleSidebar(open) {
  els.sidebar.classList.toggle("open", open);
  els.sidebarBackdrop.classList.toggle("hidden", !open);
}

async function apiJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const err = await response.json();
      if (err && err.detail) detail = err.detail;
    } catch (_) {}
    throw new Error(detail);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function loadStatus() {
  try {
    const [ready, info] = await Promise.all([
      fetch("/health/ready").then((r) => r.json()),
      apiJson("/api/v1/info"),
    ]);
    els.manualCountBadge.textContent = info.manual_count ?? 0;
    els.modelMeta.textContent = `${info.llm_model} • ${info.chunk_count} chunks`;

    const ollamaStatus = ready?.checks?.ollama?.status;
    els.healthStatus.className = "health-pill";
    if (ready.status === "ready" && ollamaStatus === "ok") {
      els.healthStatus.classList.add("ready");
      els.healthText.textContent = "System ready";
    } else if (ready.status === "ready") {
      els.healthStatus.classList.add("degraded");
      els.healthText.textContent = "Ollama unreachable";
    } else {
      els.healthStatus.classList.add("error");
      els.healthText.textContent = "Backend degraded";
    }
  } catch (err) {
    els.healthStatus.className = "health-pill error";
    els.healthText.textContent = "API offline";
  }
}

async function loadConversations() {
  const data = await apiJson("/api/v1/conversations");
  state.conversations = data.conversations || [];
  renderConversations();
}

function renderConversations() {
  els.conversationList.innerHTML = "";
  if (state.conversations.length === 0) {
    const empty = document.createElement("div");
    empty.className = "model-meta";
    empty.style.padding = "8px";
    empty.textContent = "No conversations yet.";
    els.conversationList.appendChild(empty);
    return;
  }

  for (const conv of state.conversations) {
    const item = document.createElement("div");
    item.className = `conv-item${conv.id === state.activeConversationId ? " active" : ""}`;
    item.onclick = () => selectConversation(conv.id);

    const title = document.createElement("span");
    title.className = "conv-title";
    title.textContent = conv.title;

    const actions = document.createElement("div");
    actions.className = "conv-actions";

    const renameBtn = document.createElement("button");
    renameBtn.className = "conv-action-btn";
    renameBtn.title = "Rename";
    renameBtn.textContent = "✎";
    renameBtn.onclick = async (e) => {
      e.stopPropagation();
      const nextTitle = prompt("Rename conversation:", conv.title);
      if (!nextTitle || !nextTitle.trim()) return;
      await apiJson(`/api/v1/conversations/${conv.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: nextTitle.trim() }),
      });
      await loadConversations();
      if (conv.id === state.activeConversationId) {
        els.activeChatTitle.textContent = nextTitle.trim();
      }
    };

    const deleteBtn = document.createElement("button");
    deleteBtn.className = "conv-action-btn";
    deleteBtn.title = "Delete";
    deleteBtn.textContent = "🗑";
    deleteBtn.onclick = async (e) => {
      e.stopPropagation();
      await apiJson(`/api/v1/conversations/${conv.id}`, { method: "DELETE" });
      if (conv.id === state.activeConversationId) {
        startNewConversation();
      }
      await loadConversations();
    };

    actions.append(renameBtn, deleteBtn);
    item.append(title, actions);
    els.conversationList.appendChild(item);
  }
}

function startNewConversation() {
  state.activeConversationId = null;
  els.activeChatTitle.textContent = "New conversation";
  els.messagesList.innerHTML = "";
  els.welcomeState.classList.remove("hidden");
  renderConversations();
  toggleSidebar(false);
  els.questionInput.focus();
}

async function selectConversation(conversationId) {
  clearError();
  const data = await apiJson(`/api/v1/conversations/${conversationId}`);
  state.activeConversationId = data.id;
  els.activeChatTitle.textContent = data.title;
  els.messagesList.innerHTML = "";
  els.welcomeState.classList.add("hidden");

  for (const msg of data.messages || []) {
    appendMessageRow(msg);
  }
  renderConversations();
  scrollToBottom();
  toggleSidebar(false);
}

function scrollToBottom() {
  els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
}

function appendMessageRow(msg) {
  els.welcomeState.classList.add("hidden");
  const row = document.createElement("div");
  row.className = `message-row ${msg.role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = msg.role === "user" ? "U" : "AI";

  const bubbleWrap = document.createElement("div");
  bubbleWrap.className = "bubble-wrap";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  if (msg.role === "user") {
    bubble.textContent = msg.content;
  } else {
    bubble.innerHTML = renderMarkdown(msg.content);
  }
  bubbleWrap.appendChild(bubble);

  let sourcesEl = null;
  let footerEl = null;
  if (msg.role === "assistant") {
    sourcesEl = document.createElement("div");
    sourcesEl.className = "sources-row";
    renderSourceChips(sourcesEl, msg.sources || []);
    bubbleWrap.appendChild(sourcesEl);

    footerEl = document.createElement("div");
    footerEl.className = "message-footer";
    renderMessageFooter(footerEl, msg);
    bubbleWrap.appendChild(footerEl);
  }

  row.append(avatar, bubbleWrap);
  els.messagesList.appendChild(row);
  scrollToBottom();
  return { row, bubble, sourcesEl, footerEl };
}

function renderSourceChips(container, sources) {
  container.innerHTML = "";
  for (const src of sources) {
    if (!src || !src.source) continue;
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "source-chip";
    const pageLabel = src.page ? `p. ${src.page}` : `chunk ${src.chunk_index ?? 0}`;
    const sectionLabel = src.section ? ` • ${src.section}` : "";
    const scoreLabel = src.score != null ? ` · ${Math.round(src.score * 100)}%` : "";
    chip.innerHTML = `<span>📎 ${escapeHtml(src.source)} (${escapeHtml(pageLabel)}${escapeHtml(sectionLabel)})</span><span class="source-score">${escapeHtml(scoreLabel)}</span>`;
    chip.onclick = () => openPdfPreview(src);
    container.appendChild(chip);
  }
}

function renderMessageFooter(container, msg) {
  container.innerHTML = "";
  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "feedback-btn";
  copyBtn.textContent = "Copy";
  copyBtn.onclick = async () => {
    await navigator.clipboard.writeText(msg.content || "");
    copyBtn.textContent = "Copied ✓";
    setTimeout(() => (copyBtn.textContent = "Copy"), 1500);
  };
  container.appendChild(copyBtn);

  if (msg.id) {
    const upBtn = document.createElement("button");
    upBtn.type = "button";
    upBtn.className = `feedback-btn${msg.feedback === 1 ? " active-up" : ""}`;
    upBtn.textContent = "👍";
    upBtn.title = "Helpful";
    upBtn.onclick = () => sendFeedback(msg, 1, null, container);

    const downBtn = document.createElement("button");
    downBtn.type = "button";
    downBtn.className = `feedback-btn${msg.feedback === -1 ? " active-down" : ""}`;
    downBtn.textContent = "👎";
    downBtn.title = "Needs improvement";
    downBtn.onclick = () => openFeedbackModal(msg, -1, container);

    container.append(upBtn, downBtn);
  }

  const meta = document.createElement("span");
  const latency = msg.latency_ms != null ? `${(msg.latency_ms / 1000).toFixed(1)}s` : "";
  meta.textContent = [msg.model, latency].filter(Boolean).join(" • ");
  container.appendChild(meta);
}

async function sendFeedback(msg, rating, comment, footerEl) {
  const updated = await apiJson(`/api/v1/messages/${msg.id}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ feedback: rating, comment }),
  });
  msg.feedback = updated.feedback;
  renderMessageFooter(footerEl, msg);
}

function openFeedbackModal(msg, rating, footerEl) {
  state.feedbackTarget = { msg, rating, footerEl };
  els.feedbackCommentInput.value = "";
  els.feedbackModal.classList.remove("hidden");
  els.feedbackCommentInput.focus();
}

function closeFeedbackModal() {
  state.feedbackTarget = null;
  els.feedbackModal.classList.add("hidden");
}

async function openPdfPreview(src) {
  const filename = src.source || src.filename;
  if (!filename) return;
  const parsedPage = Number(src.page);
  const page = Number.isFinite(parsedPage) && parsedPage > 0 ? parsedPage : 1;
  const encoded = encodeURIComponent(filename);
  const isDocx = filename.toLowerCase().endsWith(".docx");

  els.pdfDrawerTitle.textContent = filename;
  const metaParts = [];
  if (src.page) metaParts.push(`Page ${src.page}`);
  if (src.section) metaParts.push(src.section);
  if (src.chunk_index != null) metaParts.push(`Chunk ${src.chunk_index}`);
  els.pdfDrawerMeta.textContent = metaParts.join(" • ") || "Manual Preview";

  if (src.snippet) {
    els.pdfSnippetBox.textContent = `Excerpt: "${src.snippet}"`;
    els.pdfSnippetBox.classList.remove("hidden");
  } else {
    els.pdfSnippetBox.classList.add("hidden");
  }

  els.pdfDrawer.classList.remove("hidden");

  if (isDocx) {
    const fileUrl = `/api/v1/documents/${encoded}/file`;
    els.pdfExternalLink.href = fileUrl;
    els.pdfFrame.classList.add("hidden");
    els.pdfFrame.src = "";
    els.docxPreviewContainer.classList.remove("hidden");
    els.docxPreviewContainer.innerHTML = '<div class="modal-sub">Loading DOCX preview...</div>';
    try {
      const data = await apiJson(`/api/v1/documents/${encoded}/preview`);
      els.docxPreviewContainer.innerHTML = "";
      let targetCard = null;
      for (const item of data.pages || []) {
        const card = document.createElement("div");
        const isMatch = item.page === page;
        card.className = `docx-page-card${isMatch ? " highlighted" : ""}`;
        const heading = item.section ? `Page ${item.page} — ${item.section}` : `Page ${item.page}`;
        card.innerHTML = `<div class="docx-page-heading">${escapeHtml(heading)}</div><div class="docx-page-body">${escapeHtml(item.text)}</div>`;
        els.docxPreviewContainer.appendChild(card);
        if (isMatch) targetCard = card;
      }
      if (targetCard) {
        targetCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    } catch (err) {
      els.docxPreviewContainer.innerHTML = `<div class="modal-sub">Could not load preview: ${escapeHtml(err.message)}</div>`;
    }
  } else {
    const url = `/api/v1/documents/${encoded}/file#page=${page}`;
    els.pdfExternalLink.href = url;
    els.docxPreviewContainer.classList.add("hidden");
    els.docxPreviewContainer.innerHTML = "";
    els.pdfFrame.classList.remove("hidden");
    els.pdfFrame.src = url;
  }
}

function setStreamingUi(active) {
  state.isStreaming = active;
  els.sendBtn.disabled = active;
  els.stopBtn.classList.toggle("hidden", !active);
}

async function sendQuestion(question) {
  const clean = question.trim();
  if (!clean || state.isStreaming) return;
  clearError();

  appendMessageRow({ role: "user", content: clean });
  const assistantUi = appendMessageRow({
    role: "assistant",
    content: "",
    sources: [],
    model: "",
  });
  assistantUi.bubble.classList.add("streaming-cursor");
  assistantUi.bubble.innerHTML = "<p>Searching manuals...</p>";

  const controller = new AbortController();
  state.abortController = controller;
  setStreamingUi(true);

  let streamedText = "";
  let currentSources = [];

  try {
    const response = await fetch("/api/v1/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: clean,
        conversation_id: state.activeConversationId,
      }),
      signal: controller.signal,
    });

    if (!response.ok || !response.body) {
      throw new Error(`Chat request failed (${response.status})`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const handleEventBlock = (block) => {
      const lines = block.split("\n");
      let eventName = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) return;
      const payload = JSON.parse(dataStr);

      if (eventName === "start") {
        if (payload.conversation_id) {
          state.activeConversationId = payload.conversation_id;
        }
      } else if (eventName === "status") {
        assistantUi.bubble.innerHTML = `<p>${escapeHtml(payload.message || "Working...")}</p>`;
      } else if (eventName === "sources") {
        currentSources = payload.sources || [];
        renderSourceChips(assistantUi.sourcesEl, currentSources);
      } else if (eventName === "delta") {
        streamedText += payload.text || "";
        assistantUi.bubble.innerHTML = renderMarkdown(streamedText);
        scrollToBottom();
      } else if (eventName === "done") {
        const finalMsg = {
          id: payload.message_id,
          role: "assistant",
          content: payload.answer || streamedText,
          sources: payload.sources || currentSources,
          model: payload.model,
          latency_ms: payload.latency_ms,
          feedback: null,
        };
        assistantUi.bubble.innerHTML = renderMarkdown(finalMsg.content);
        renderSourceChips(assistantUi.sourcesEl, finalMsg.sources);
        renderMessageFooter(assistantUi.footerEl, finalMsg);
      } else if (eventName === "error") {
        throw new Error(payload.message || "Streaming failed.");
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const part of parts) {
        if (part.trim()) handleEventBlock(part);
      }
    }
    if (buffer.trim()) handleEventBlock(buffer);

    await loadConversations();
    const active = state.conversations.find((c) => c.id === state.activeConversationId);
    if (active) els.activeChatTitle.textContent = active.title;
  } catch (err) {
    if (err.name === "AbortError") {
      assistantUi.bubble.innerHTML = renderMarkdown(streamedText || "_(Generation stopped)_");
      await loadConversations();
    } else {
      showError(err.message || "Failed to get response.");
      assistantUi.bubble.innerHTML = renderMarkdown(
        streamedText || "Unable to complete request. Verify Ollama is running and manuals are indexed."
      );
    }
  } finally {
    assistantUi.bubble.classList.remove("streaming-cursor");
    state.abortController = null;
    setStreamingUi(false);
    scrollToBottom();
  }
}

// Documents Modal
async function openDocsModal() {
  els.docsModal.classList.remove("hidden");
  await loadDocuments();
}

function closeDocsModal() {
  els.docsModal.classList.add("hidden");
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / Math.pow(1024, idx)).toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

async function loadDocuments() {
  const data = await apiJson("/api/v1/documents");
  const docs = data.documents || [];
  els.manualCountBadge.textContent = docs.length;
  els.documentsList.innerHTML = "";

  if (docs.length === 0) {
    els.documentsList.innerHTML = '<div class="modal-sub">No PDF manuals found yet. Upload one above to begin.</div>';
    return;
  }

  for (const doc of docs) {
    const row = document.createElement("div");
    row.className = "doc-row";

    const info = document.createElement("div");
    info.className = "doc-info";
    info.innerHTML = `
      <div class="doc-name">${escapeHtml(doc.filename)}</div>
      <div class="doc-meta">${escapeHtml((doc.file_type || "pdf").toUpperCase())} • ${formatBytes(doc.file_size)} • ${doc.page_count || 0} pages • ${doc.chunk_count || 0} chunks</div>
    `;

    const controls = document.createElement("div");
    controls.className = "doc-controls";

    const badge = document.createElement("span");
    badge.className = `doc-status ${doc.status || "pending"}`;
    badge.textContent = doc.status || "pending";

    const previewBtn = document.createElement("button");
    previewBtn.className = "ghost-btn";
    previewBtn.textContent = "View";
    previewBtn.onclick = () => {
      closeDocsModal();
      openPdfPreview({ source: doc.filename, page: 1 });
    };

    const reingestBtn = document.createElement("button");
    reingestBtn.className = "secondary-btn";
    reingestBtn.textContent = "Re-index";
    reingestBtn.onclick = async () => {
      const job = await apiJson(`/api/v1/documents/${encodeURIComponent(doc.filename)}/reingest`, {
        method: "POST",
      });
      await pollJob(job.job_id);
    };

    const deleteBtn = document.createElement("button");
    deleteBtn.className = "ghost-btn";
    deleteBtn.textContent = "Delete";
    deleteBtn.style.color = "var(--danger)";
    deleteBtn.onclick = async () => {
      if (!confirm(`Delete "${doc.filename}" and its vector index?`)) return;
      await apiJson(`/api/v1/documents/${encodeURIComponent(doc.filename)}`, {
        method: "DELETE",
      });
      await Promise.all([loadDocuments(), loadStatus()]);
    };

    controls.append(badge, previewBtn, reingestBtn, deleteBtn);
    row.append(info, controls);
    els.documentsList.appendChild(row);
  }
}

async function uploadPdfFile(file) {
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  els.jobStatusBar.classList.remove("hidden");
  els.jobStatusBar.textContent = `Uploading ${file.name}...`;

  try {
    const job = await apiJson("/api/v1/documents/upload", {
      method: "POST",
      body: formData,
    });
    await pollJob(job.job_id);
  } catch (err) {
    els.jobStatusBar.textContent = `Upload failed: ${err.message}`;
  }
}

async function pollJob(jobId) {
  els.jobStatusBar.classList.remove("hidden");
  for (let i = 0; i < 120; i++) {
    const job = await apiJson(`/api/v1/jobs/${jobId}`);
    els.jobStatusBar.textContent = `Job status: ${job.status} (${job.stage}) — ${job.chunks_indexed} chunks`;
    if (job.status === "completed") {
      await Promise.all([loadDocuments(), loadStatus()]);
      return;
    }
    if (job.status === "failed") {
      els.jobStatusBar.textContent = `Ingestion failed: ${job.error_message || "Unknown error"}`;
      await loadDocuments();
      return;
    }
    await new Promise((r) => setTimeout(r, 800));
  }
}

// Event bindings
els.openSidebarBtn.onclick = () => toggleSidebar(true);
els.closeSidebarBtn.onclick = () => toggleSidebar(false);
els.sidebarBackdrop.onclick = () => toggleSidebar(false);
els.newChatBtn.onclick = startNewConversation;
els.refreshStatusBtn.onclick = loadStatus;
els.dismissErrorBtn.onclick = clearError;
els.closePdfBtn.onclick = () => {
  els.pdfDrawer.classList.add("hidden");
  els.pdfFrame.src = "";
  els.docxPreviewContainer.innerHTML = "";
};

els.openDocsBtn.onclick = openDocsModal;
els.closeDocsBtn.onclick = closeDocsModal;
els.chooseFileBtn.onclick = () => els.pdfFileInput.click();
els.pdfFileInput.onchange = () => {
  if (els.pdfFileInput.files[0]) uploadPdfFile(els.pdfFileInput.files[0]);
  els.pdfFileInput.value = "";
};
els.syncAllBtn.onclick = async () => {
  const job = await apiJson("/api/v1/documents/ingest", { method: "POST" });
  await pollJob(job.job_id);
};

els.uploadZone.ondragover = (e) => {
  e.preventDefault();
  els.uploadZone.classList.add("dragover");
};
els.uploadZone.ondragleave = () => els.uploadZone.classList.remove("dragover");
els.uploadZone.ondrop = (e) => {
  e.preventDefault();
  els.uploadZone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) uploadPdfFile(file);
};

els.closeFeedbackBtn.onclick = closeFeedbackModal;
els.cancelFeedbackBtn.onclick = closeFeedbackModal;
els.submitFeedbackBtn.onclick = async () => {
  if (!state.feedbackTarget) return;
  const { msg, rating, footerEl } = state.feedbackTarget;
  const comment = els.feedbackCommentInput.value.trim();
  closeFeedbackModal();
  await sendFeedback(msg, rating, comment, footerEl);
};

document.querySelectorAll(".starter-card").forEach((btn) => {
  btn.onclick = () => sendQuestion(btn.dataset.prompt || "");
});

els.chatForm.onsubmit = (e) => {
  e.preventDefault();
  const q = els.questionInput.value;
  if (!q.trim()) return;
  els.questionInput.value = "";
  els.questionInput.style.height = "auto";
  sendQuestion(q);
};

els.questionInput.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    els.chatForm.requestSubmit();
  }
};

els.questionInput.oninput = () => {
  els.questionInput.style.height = "auto";
  els.questionInput.style.height = `${Math.min(160, els.questionInput.scrollHeight)}px`;
};

els.stopBtn.onclick = () => {
  if (state.abortController) {
    state.abortController.abort();
  }
};

// Initial load
loadStatus();
loadConversations();
