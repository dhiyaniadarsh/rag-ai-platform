const state = {
  conversations: [],
  activeConversationId: null,
  isStreaming: false,
  abortController: null,
  feedbackTarget: null,
  documents: [],
  manualJobs: new Map(),
  activeModal: null,
  modalReturnFocus: null,
  modalStack: [],
  confirmResolver: null,
};

const REFUSAL_ANSWER = "I couldn't find this information in the manual.";
const REFUSAL_HINT = "Try naming the module or screen, for example Examination, Programme or Student Portal.";
const SMALLTALK_REPLY_TEXTS = new Set([
  "Hello! I can answer questions about the Samarth eGov manuals, such as result processing, exam centers, grading setup, the student portal and importing students. What would you like to know?",
  "You're welcome! Ask me anything else about the manuals.",
  "Goodbye! Come back any time you have a question about the manuals.",
]);

function isRefusalAnswer(answer) {
  const normalized = String(answer || "").trim().toLocaleLowerCase().replace(/\.$/, "").trim();
  return normalized === REFUSAL_ANSWER.slice(0, -1).toLocaleLowerCase();
}

function isSmalltalkAnswer(answer) {
  return SMALLTALK_REPLY_TEXTS.has(String(answer || "").trim());
}

function renderAssistantAnswer(bubble, answer) {
  const refusal = isRefusalAnswer(answer);
  bubble.classList.toggle("refusal-card", refusal);
  bubble.innerHTML = renderMarkdown(answer || "");
  if (refusal) {
    const hint = document.createElement("p");
    hint.className = "refusal-hint";
    hint.textContent = REFUSAL_HINT;
    bubble.appendChild(hint);
  }
}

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
  systemDetails: document.getElementById("systemDetails"),
  modelMeta: document.getElementById("modelMeta"),
  welcomeSubtitle: document.getElementById("welcomeSubtitle"),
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
  manualSearchInput: document.getElementById("manualSearchInput"),
  manualCountText: document.getElementById("manualCountText"),
  confirmDeleteModal: document.getElementById("confirmDeleteModal"),
  confirmDeleteMessage: document.getElementById("confirmDeleteMessage"),
  cancelDeleteBtn: document.getElementById("cancelDeleteBtn"),
  confirmDeleteBtn: document.getElementById("confirmDeleteBtn"),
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
    const manualCount = Number(info.manual_count ?? 0);
    els.manualCountBadge.textContent = manualCount;
    els.welcomeSubtitle.textContent = `Answers come from ${manualCount} official Samarth eGov manuals, with the source shown for every answer.`;
    els.modelMeta.textContent = `${info.llm_model} • ${info.chunk_count} chunks`;

    const ollamaStatus = ready?.checks?.ollama?.status;
    els.healthStatus.className = "health-pill";
    if (ready.status === "ready" && ollamaStatus === "ok") {
      els.healthStatus.classList.add("ready");
      els.healthText.textContent = `System ready · ${manualCount} manuals`;
    } else if (ready.status === "ready") {
      els.healthStatus.classList.add("degraded");
      els.healthText.textContent = `Ollama unreachable · ${manualCount} manuals`;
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
    renderAssistantAnswer(bubble, msg.content);
  }
  bubbleWrap.appendChild(bubble);

  let sourcesEl = null;
  let footerEl = null;
  if (msg.role === "assistant") {
    sourcesEl = document.createElement("div");
    sourcesEl.className = "sources-row";
    const hideSources = isRefusalAnswer(msg.content) || isSmalltalkAnswer(msg.content) || msg.kind === "smalltalk";
    renderSourceChips(sourcesEl, hideSources ? [] : (msg.sources || []));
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
  const ranked = [...(Array.isArray(sources) ? sources : [])]
    .filter((src) => src && (src.source || src.filename))
    .sort((left, right) => (Number(right.score) || 0) - (Number(left.score) || 0));
  const unique = [];
  const seen = new Set();
  for (const src of ranked) {
    const filename = src.source || src.filename;
    const section = String(src.section || "").trim();
    const numericSection = /^\d+(?:\.\d+)*$/.test(section);
    const start = src.page_start ?? src.page;
    const end = src.page_end ?? src.page_start ?? src.page;
    const location = section && !numericSection ? `section:${section}` : (start != null ? `page:${start}-${end ?? start}` : "");
    const key = `${filename}\u0000${location}`;
    if (seen.has(key)) continue;
    seen.add(key);
    unique.push(src);
  }

  container.replaceChildren();
  if (!unique.length) {
    container.classList.add("hidden");
    container.dataset.showAll = "false";
    return;
  }
  container.classList.remove("hidden");
  const expanded = container.dataset.showAll === "true";
  const displayed = expanded ? unique : unique.slice(0, 3);
  for (const src of displayed) {
    const filename = src.source || src.filename;
    const title = manualTitle(filename);
    const isDocx = String(src.file_type || filename.split(".").pop()).toLowerCase() === "docx";
    const section = String(src.section || "").trim();
    const numericSection = /^\d+(?:\.\d+)*$/.test(section);
    let label = title;
    if (isDocx) {
      if (section && !numericSection) label += ` · ${section}`;
    } else {
      const pageStart = src.page_start ?? src.page;
      const pageEnd = src.page_end ?? src.page_start ?? src.page;
      if (pageStart != null && pageEnd != null && String(pageStart) !== String(pageEnd)) {
        label += ` · pp. ${pageStart}-${pageEnd}`;
      } else if (pageStart != null || pageEnd != null) {
        label += ` · p. ${pageStart ?? pageEnd}`;
      }
    }
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "source-chip";
    chip.textContent = `📎 ${label}`;
    chip.title = filename;
    chip.setAttribute("aria-label", `Open source ${label}`);
    chip.onclick = () => openPdfPreview(src);
    container.appendChild(chip);
  }

  if (unique.length > 3) {
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "source-toggle";
    toggle.textContent = expanded ? "Show less" : `Show all (${unique.length})`;
    toggle.setAttribute("aria-expanded", String(expanded));
    toggle.onclick = () => {
      container.dataset.showAll = String(!expanded);
      renderSourceChips(container, sources);
    };
    container.appendChild(toggle);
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

  if (msg.id && msg.kind !== "smalltalk" && !isSmalltalkAnswer(msg.content)) {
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

  if (msg.model) {
    const model = document.createElement("span");
    model.className = "message-model";
    model.textContent = msg.model;
    model.classList.toggle("hidden", !els.systemDetails.open);
    container.appendChild(model);
  }
  if (msg.latency_ms != null) {
    const latency = document.createElement("span");
    latency.className = "message-latency";
    latency.textContent = `${(msg.latency_ms / 1000).toFixed(1)} s`;
    container.appendChild(latency);
  }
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
  openAccessibleModal(els.feedbackModal, els.feedbackCommentInput);
}

function closeFeedbackModal() {
  state.feedbackTarget = null;
  closeAccessibleModal(els.feedbackModal);
}

function openAccessibleModal(modal, initialFocus) {
  if (state.activeModal && state.activeModal !== modal) {
    state.modalStack.push({ modal: state.activeModal, returnFocus: state.modalReturnFocus });
  }
  state.modalReturnFocus = document.activeElement;
  state.activeModal = modal;
  modal.classList.remove("hidden");
  const target = initialFocus || modal.querySelector("button, input, textarea, [tabindex]:not([tabindex='-1'])");
  (target || modal.querySelector(".modal-card") || modal).focus();
}

function closeAccessibleModal(modal) {
  if (!modal || modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  const returnFocus = state.modalReturnFocus;
  if (state.activeModal === modal) {
    const previous = state.modalStack.pop();
    state.activeModal = previous?.modal || null;
    state.modalReturnFocus = previous?.returnFocus || null;
  }
  if (returnFocus && typeof returnFocus.focus === "function") returnFocus.focus();
}

function closeActiveModal() {
  if (!state.activeModal) return;
  const modal = state.activeModal;
  if (modal === els.confirmDeleteModal && state.confirmResolver) {
    const resolve = state.confirmResolver;
    state.confirmResolver = null;
    closeAccessibleModal(modal);
    resolve(false);
    return;
  }
  if (modal === els.feedbackModal) state.feedbackTarget = null;
  closeAccessibleModal(modal);
}

document.addEventListener("keydown", (event) => {
  const modal = state.activeModal;
  if (!modal) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeActiveModal();
    return;
  }
  if (event.key !== "Tab") return;
  const focusable = Array.from(modal.querySelectorAll(
    "button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), a[href], [tabindex]:not([tabindex='-1'])"
  )).filter((item) => item.getClientRects().length > 0);
  if (!focusable.length) {
    event.preventDefault();
    modal.querySelector(".modal-card")?.focus();
    return;
  }
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && (document.activeElement === first || !modal.contains(document.activeElement))) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (document.activeElement === last || !modal.contains(document.activeElement))) {
    event.preventDefault();
    first.focus();
  }
});

async function openPdfPreview(src) {
  const filename = src.source || src.filename;
  if (!filename) return;
  const parsedPage = Number(src.page ?? src.page_start);
  const page = Number.isFinite(parsedPage) && parsedPage > 0 ? parsedPage : 1;
  const encoded = encodeURIComponent(filename);
  const isDocx = filename.toLowerCase().endsWith(".docx");

  els.pdfDrawerTitle.textContent = filename;
  const metaParts = [];
  if (src.page) metaParts.push(`Page ${src.page}`);
  if (src.section) metaParts.push(src.section);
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

  const searchStartedAt = Date.now();
  let searchCounterTimeout = null;
  let searchCounterInterval = null;
  let searchPlaceholderActive = true;
  const stopSearchCounter = () => {
    searchPlaceholderActive = false;
    clearTimeout(searchCounterTimeout);
    clearInterval(searchCounterInterval);
  };
  searchCounterTimeout = setTimeout(() => {
    if (!searchPlaceholderActive) return;
    const updateElapsed = () => {
      const seconds = Math.floor((Date.now() - searchStartedAt) / 1000);
      assistantUi.bubble.innerHTML = `<p>Searching manuals... <span class="search-elapsed">${seconds} s</span></p>`;
    };
    updateElapsed();
    searchCounterInterval = setInterval(updateElapsed, 1000);
  }, 3000);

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
        stopSearchCounter();
        assistantUi.bubble.innerHTML = `<p>${escapeHtml(payload.message || "Working...")}</p>`;
      } else if (eventName === "sources") {
        currentSources = payload.sources || [];
      } else if (eventName === "delta") {
        stopSearchCounter();
        streamedText += payload.text || "";
        assistantUi.bubble.innerHTML = renderMarkdown(streamedText);
        scrollToBottom();
      } else if (eventName === "done") {
        stopSearchCounter();
        const answer = payload.answer || streamedText;
        const smalltalk = payload.kind === "smalltalk" || isSmalltalkAnswer(answer);
        const refusal = isRefusalAnswer(answer);
        const finalMsg = {
          id: payload.message_id,
          role: "assistant",
          content: answer,
          kind: smalltalk ? "smalltalk" : undefined,
          sources: smalltalk || refusal
            ? []
            : (Array.isArray(payload.sources) ? payload.sources : currentSources),
          model: payload.model,
          latency_ms: payload.latency_ms,
          feedback: null,
        };
        renderAssistantAnswer(assistantUi.bubble, finalMsg.content);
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
    stopSearchCounter();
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
    stopSearchCounter();
    assistantUi.bubble.classList.remove("streaming-cursor");
    state.abortController = null;
    setStreamingUi(false);
    scrollToBottom();
  }
}

// Documents Modal
// Manuals window refresh and presentation helpers.
function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / Math.pow(1024, index)).toFixed(index < 2 ? 0 : 1)} ${units[index]}`;
}

async function openDocsModal() {
  openAccessibleModal(els.docsModal, els.closeDocsBtn);
  await loadDocuments();
}

function closeDocsModal() {
  closeAccessibleModal(els.docsModal);
}

async function loadDocuments() {
  const data = await apiJson("/api/v1/documents");
  state.documents = data.documents || [];
  els.manualCountBadge.textContent = state.documents.length;
  renderDocuments();
}

function manualTitle(filename) {
  return String(filename || "").replace(/^[_\s]+/, "").replace(/\.[^.]+$/, "");
}

function renderDocuments() {
  const docs = state.documents;
  const query = els.manualSearchInput.value.trim().toLocaleLowerCase();
  const filtered = docs.filter((doc) => manualTitle(doc.filename).toLocaleLowerCase().includes(query));
  els.manualCountText.textContent = query
    ? `${filtered.length} of ${docs.length} manuals`
    : `${docs.length} ${docs.length === 1 ? "manual" : "manuals"}`;
  els.documentsList.replaceChildren();

  const visibleDocs = [...filtered];
  for (const [filename, job] of state.manualJobs) {
    if (!docs.some((doc) => doc.filename === filename) && manualTitle(filename).toLocaleLowerCase().includes(query)) {
      visibleDocs.unshift({ filename, file_type: job.fileType, file_size: job.fileSize, status: job.status, __job: job });
    }
  }
  if (!visibleDocs.length) {
    const empty = document.createElement("div");
    empty.className = "modal-sub";
    empty.textContent = docs.length === 0 ? "No manuals found yet. Upload one above to begin." : "No manuals match your search.";
    els.documentsList.appendChild(empty);
    return;
  }

  for (const doc of visibleDocs) {
    const filename = doc.filename;
    const title = manualTitle(filename);
    const fileType = (doc.file_type || String(filename).split(".").pop() || "pdf").toUpperCase();
    const job = doc.__job || state.manualJobs.get(filename);
    const row = document.createElement("div");
    row.className = "doc-row";

    const info = document.createElement("div");
    info.className = "doc-info";
    const name = document.createElement("div");
    name.className = "doc-name";
    name.textContent = title;
    name.title = filename;
    info.appendChild(name);

    const meta = document.createElement("div");
    meta.className = "doc-meta";
    const parts = [fileType, formatBytes(doc.file_size)];
    if (fileType === "PDF") {
      const pages = Number(doc.page_count) || 0;
      parts.push(`${pages} ${pages === 1 ? "page" : "pages"}`);
    }
    meta.textContent = parts.join(" · ");
    info.appendChild(meta);

    if (!job) {
      const details = document.createElement("details");
      details.className = "doc-details";
      const summary = document.createElement("summary");
      summary.textContent = "Details";
      const chunkCount = document.createElement("span");
      chunkCount.textContent = `${doc.chunk_count || 0} chunks`;
      details.append(summary, chunkCount);
      info.appendChild(details);
    }

    const controls = document.createElement("div");
    controls.className = "doc-controls";
    const badge = document.createElement("span");
    badge.className = `doc-status ${job?.status === "failed" ? "failed" : job ? "pending" : (doc.status || "pending")}`;
    badge.textContent = job
      ? `${job.status === "failed" ? "failed" : "indexing"}${job.stage ? ` · ${job.stage}` : ""}`
      : (doc.status || "pending");
    badge.setAttribute("role", "status");
    controls.appendChild(badge);
    if (job && job.status !== "failed") {
      const progress = document.createElement("progress");
      progress.className = "doc-progress";
      progress.max = 100;
      progress.value = job.progress || 0;
      progress.setAttribute("aria-label", `Indexing progress for ${filename}`);
      controls.appendChild(progress);
    }

    if (doc.__job && job?.status === "failed") {
      row.classList.add("doc-row-job");
      const error = document.createElement("div");
      error.className = "doc-job-error";
      error.setAttribute("role", "alert");
      error.textContent = job.error || "The manual could not be indexed.";
      row.append(info, controls, error);
      els.documentsList.appendChild(row);
      continue;
    }

    if (job?.status === "failed") {
      const error = document.createElement("div");
      error.className = "doc-job-error";
      error.setAttribute("role", "alert");
      error.textContent = job.error || "The manual could not be indexed.";
      row.appendChild(error);
    }

    row.append(info, controls);
    if (job && job.status !== "failed") {
      els.documentsList.appendChild(row);
      continue;
    }

    const previewBtn = document.createElement("button");
    previewBtn.type = "button";
    previewBtn.className = "ghost-btn";
    previewBtn.textContent = "View";
    previewBtn.setAttribute("aria-label", `View ${title}`);
    previewBtn.onclick = () => {
      closeDocsModal();
      openPdfPreview({ source: filename, page: 1 });
    };

    const reingestBtn = document.createElement("button");
    reingestBtn.type = "button";
    reingestBtn.className = "secondary-btn";
    reingestBtn.textContent = "Re-index";
    reingestBtn.setAttribute("data-admin-only", "");
    reingestBtn.onclick = async () => {
      try {
        const result = await apiJson(`/api/v1/documents/${encodeURIComponent(filename)}/reingest`, { method: "POST" });
        await pollJob(result.job_id, { filename, fileSize: doc.file_size, fileType: fileType.toLowerCase() });
      } catch (error) {
        showJobError(filename, error.message, doc);
      }
    };

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "ghost-btn";
    deleteBtn.textContent = "Delete";
    deleteBtn.setAttribute("aria-label", `Delete ${title}`);
    deleteBtn.setAttribute("data-admin-only", "");
    deleteBtn.style.color = "var(--danger)";
    deleteBtn.onclick = async () => {
      if (!await confirmManualDelete(title)) return;
      try {
        await apiJson(`/api/v1/documents/${encodeURIComponent(filename)}`, { method: "DELETE" });
        await Promise.all([loadDocuments(), loadStatus()]);
      } catch (error) {
        showError(`Could not delete ${title}: ${error.message}`);
      }
    };

    controls.append(previewBtn, reingestBtn, deleteBtn);
    els.documentsList.appendChild(row);
  }
}

function confirmManualDelete(title) {
  els.confirmDeleteMessage.textContent = `Delete ${title} permanently? Answers will no longer use it.`;
  openAccessibleModal(els.confirmDeleteModal, els.cancelDeleteBtn);
  return new Promise((resolve) => { state.confirmResolver = resolve; });
}

function showJobError(filename, message, doc = {}) {
  state.manualJobs.set(filename, {
    status: "failed", stage: "failed", error: explainUploadError(message, filename),
    fileSize: doc.file_size || 0, fileType: doc.file_type || String(filename).split(".").pop(),
  });
  renderDocuments();
}

function explainUploadError(message, filename) {
  const lower = String(message || "").toLocaleLowerCase();
  if (lower.includes("unsupported") || lower.includes("format")) return "Unsupported file type. Choose a PDF or DOCX manual.";
  if (lower.includes("empty")) return "The file is empty.";
  if (lower.includes("no extractable text") || lower.includes("no text")) {
    return filename.toLowerCase().endsWith(".pdf") ? "This PDF has no text layer. Upload a text-based PDF." : "This DOCX contains no readable text.";
  }
  return message || "The manual could not be uploaded.";
}

async function uploadPdfFile(file) {
  if (!file) return;
  const fileType = String(file.name).split(".").pop().toLowerCase();
  els.jobStatusBar.classList.remove("hidden");
  if (!["pdf", "docx"].includes(fileType)) {
    els.jobStatusBar.textContent = "Upload failed: Unsupported file type. Choose a PDF or DOCX manual.";
    return;
  }
  if (!file.size) {
    els.jobStatusBar.textContent = "Upload failed: The selected file is empty.";
    return;
  }
  state.manualJobs.set(file.name, { status: "uploading", stage: "uploading", progress: 5, fileSize: file.size, fileType });
  renderDocuments();
  const formData = new FormData();
  formData.append("file", file);
  els.jobStatusBar.textContent = `Uploading ${file.name}...`;
  try {
    const job = await apiJson("/api/v1/documents/upload", { method: "POST", body: formData });
    await pollJob(job.job_id, { filename: job.filename || file.name, fileSize: file.size, fileType });
  } catch (error) {
    const message = explainUploadError(error.message, file.name);
    els.jobStatusBar.textContent = `Upload failed: ${message}`;
    showJobError(file.name, message, { file_size: file.size, file_type: fileType });
  }
}

async function pollJob(jobId, fileInfo = {}) {
  els.jobStatusBar.classList.remove("hidden");
  for (let attempt = 0; attempt < 120; attempt++) {
    const job = await apiJson(`/api/v1/jobs/${jobId}`);
    const filename = fileInfo.filename || job.filename;
    const progress = job.total_files
      ? Math.min(100, Math.round(((job.processed_files || 0) / job.total_files) * 100))
      : (job.status === "completed" ? 100 : 35);
    if (filename) {
      state.manualJobs.set(filename, {
        status: job.status, stage: job.stage, progress,
        fileSize: fileInfo.fileSize || 0,
        fileType: fileInfo.fileType || String(filename).split(".").pop().toLowerCase(),
        error: job.status === "failed" ? explainUploadError(job.error_message, filename) : "",
      });
      renderDocuments();
      els.jobStatusBar.textContent = `${manualTitle(filename)}: ${job.status === "completed" ? "complete" : job.status === "failed" ? explainUploadError(job.error_message, filename) : job.stage || "processing"}`;
    } else {
      els.jobStatusBar.textContent = `Syncing manuals: ${job.processed_files || 0} of ${job.total_files || 0} files`;
    }
    if (job.status === "completed") {
      if (filename) state.manualJobs.delete(filename);
      await Promise.all([loadDocuments(), loadStatus()]);
      return;
    }
    if (job.status === "failed") {
      await loadDocuments();
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 800));
  }
  if (fileInfo.filename) showJobError(fileInfo.filename, "Indexing is taking longer than expected.", fileInfo);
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
  try {
    const job = await apiJson("/api/v1/documents/ingest", { method: "POST" });
    await pollJob(job.job_id);
  } catch (err) {
    els.jobStatusBar.classList.remove("hidden");
    els.jobStatusBar.textContent = `Sync failed: ${err.message}`;
  }
};
els.manualSearchInput.oninput = renderDocuments;
els.systemDetails.addEventListener("toggle", () => {
  document.querySelectorAll(".message-model").forEach((model) => {
    model.classList.toggle("hidden", !els.systemDetails.open);
  });
});
els.cancelDeleteBtn.onclick = closeActiveModal;
els.confirmDeleteBtn.onclick = () => {
  if (!state.confirmResolver) return;
  const resolve = state.confirmResolver;
  state.confirmResolver = null;
  closeAccessibleModal(els.confirmDeleteModal);
  resolve(true);
};
for (const modal of [els.docsModal, els.feedbackModal, els.confirmDeleteModal]) {
  modal.addEventListener("click", (event) => {
    if (event.target === modal) closeActiveModal();
  });
}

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
  btn.onclick = () => {
    els.questionInput.value = btn.dataset.prompt || "";
    els.chatForm.requestSubmit();
  };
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
