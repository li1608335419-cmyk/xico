const form = document.querySelector("#chat-form");
const question = document.querySelector("#question");
const conversation = document.querySelector("#conversation");
const send = document.querySelector("#send");
const statusLabel = document.querySelector("#status");
const thinkingToggle = document.querySelector("#thinking-toggle");
const searchToggle = document.querySelector("#search-toggle");
const modelInputs = document.querySelectorAll('input[name="model"]');
const quickActions = document.querySelectorAll("[data-prompt]");
const authScreen = document.querySelector("#auth-screen");
const authForm = document.querySelector("#auth-form");
const authTitle = document.querySelector("#auth-title");
const authSubmit = document.querySelector("#auth-submit");
const authSwitch = document.querySelector("#auth-switch");
const authName = document.querySelector("#auth-name");
const authEmail = document.querySelector("#auth-email");
const authPassword = document.querySelector("#auth-password");
const authError = document.querySelector("#auth-error");
const historyNav = document.querySelector("#history");
const newChat = document.querySelector(".new-chat");
const logout = document.querySelector("#logout");
const accountEmail = document.querySelector("#account-email");
const accountAvatar = document.querySelector("#account-avatar");
const sessionTitle = document.querySelector("#session-title");

let authMode = "login";
let currentUser = null;
let currentSessionId = null;
let sessions = [];

function setStatus(text, busy = false) {
  if (statusLabel) {
    statusLabel.lastChild.textContent = ` ${text}`;
  }
  send.disabled = busy;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(errorMessage(payload));
  }
  return payload;
}

function errorMessage(payload) {
  if (typeof payload.detail === "string") return payload.detail;
  if (Array.isArray(payload.detail)) {
    return payload.detail.map((item) => item.msg || JSON.stringify(item)).join("；");
  }
  if (payload.detail) return JSON.stringify(payload.detail);
  if (typeof payload.error === "string") return payload.error;
  if (payload.error) return JSON.stringify(payload.error);
  return "请求失败";
}

function showAuth(show) {
  authScreen.classList.toggle("active", show);
}

function setAuthMode(mode) {
  authMode = mode;
  const registering = mode === "register";
  authTitle.textContent = registering ? "注册 xico" : "登录 xico";
  authSubmit.textContent = registering ? "注册并进入" : "登录";
  authSwitch.textContent = registering ? "已有账号？登录" : "没有账号？注册";
  authName.hidden = !registering;
  authPassword.autocomplete = registering ? "new-password" : "current-password";
  authError.textContent = "";
}

async function bootstrap() {
  try {
    const payload = await api("/api/auth/me");
    setCurrentUser(payload.user);
    showAuth(false);
    await loadSessions();
    if (!currentSessionId) {
      resetConversation();
    }
  } catch {
    showAuth(true);
  }
}

function setCurrentUser(user) {
  currentUser = user;
  accountEmail.textContent = user.email;
  accountAvatar.textContent = (user.display_name || user.email || "x").slice(0, 1).toUpperCase();
}

async function loadSessions() {
  const payload = await api("/api/sessions");
  sessions = payload.sessions || [];
  renderSessions();
  if (!currentSessionId && sessions.length > 0) {
    await selectSession(sessions[0].id);
  }
}

function renderSessions() {
  historyNav.innerHTML = "<p>会话</p>";
  if (sessions.length === 0) {
    const empty = document.createElement("div");
    empty.className = "history-empty";
    empty.textContent = "暂无历史会话";
    historyNav.append(empty);
    return;
  }

  for (const session of sessions) {
    const row = document.createElement("div");
    row.className = `history-row ${session.id === currentSessionId ? "active" : ""}`;

    const button = document.createElement("button");
    button.className = "history-item";
    button.type = "button";
    button.textContent = session.title || "新对话";
    button.addEventListener("click", () => selectSession(session.id));

    const remove = document.createElement("button");
    remove.className = "history-delete";
    remove.type = "button";
    remove.setAttribute("aria-label", "删除会话");
    remove.textContent = "×";
    remove.addEventListener("click", (event) => {
      event.stopPropagation();
      deleteSession(session.id);
    });

    row.append(button, remove);
    historyNav.append(row);
  }
}

async function selectSession(sessionId) {
  currentSessionId = sessionId;
  const session = sessions.find((item) => item.id === sessionId);
  sessionTitle.textContent = session?.title || "新对话";
  renderSessions();
  resetConversation(false);

  const payload = await api(`/api/sessions/${sessionId}/messages`);
  for (const message of payload.messages || []) {
    addMessage(message.role, message.content);
  }
}

async function createSession() {
  const payload = await api("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ title: "新对话" }),
  });
  currentSessionId = payload.session.id;
  sessionTitle.textContent = payload.session.title;
  resetConversation();
  await loadSessions();
}

async function deleteSession(sessionId) {
  const session = sessions.find((item) => item.id === sessionId);
  const title = session?.title || "该会话";
  if (!confirm(`确定删除「${title}」吗？此操作不可恢复。`)) {
    return;
  }

  await api(`/api/sessions/${sessionId}`, { method: "DELETE" });
  if (currentSessionId === sessionId) {
    currentSessionId = null;
    sessionTitle.textContent = "新对话";
    resetConversation();
  }
  await loadSessions();
}

function resetConversation(showWelcome = true) {
  conversation.innerHTML = "";
  if (showWelcome) {
    const source = document.createElement("article");
    source.className = "source-line";
    source.innerHTML = `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M11 4a7 7 0 015.6 11.2l3.1 3.1-1.4 1.4-3.1-3.1A7 7 0 1111 4zm0 2a5 5 0 100 10 5 5 0 000-10z"></path>
      </svg>
      已连接 LangChain 工具
    `;
    conversation.append(source);
    addMessage("assistant", "你好，我是 xico。你可以直接发消息，也可以打开深度思考查看推理过程，并在 Flash 和 Pro 模型之间切换。");
  }
}

function addMessage(role, content) {
  const article = document.createElement("article");
  article.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  if (role === "user") {
    avatar.textContent = "你";
  } else {
    avatar.classList.add("logo-avatar");
    const logo = document.createElement("img");
    logo.src = "./xico-logo.svg?v=20260429-8";
    logo.alt = "";
    avatar.append(logo);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  renderMessage(bubble, content);

  article.append(avatar, bubble);
  conversation.append(article);
  conversation.scrollTop = conversation.scrollHeight;
  return bubble;
}

function addAssistantResponse(showReasoning) {
  const article = document.createElement("article");
  article.className = "message assistant";

  const avatar = document.createElement("div");
  avatar.className = "avatar logo-avatar";
  const logo = document.createElement("img");
  logo.src = "./xico-logo.svg?v=20260429-8";
  logo.alt = "";
  avatar.append(logo);

  const container = document.createElement("div");
  container.className = "response-stack";

  const reasoning = document.createElement("details");
  reasoning.className = "reasoning";
  reasoning.hidden = !showReasoning;

  const summary = document.createElement("summary");
  summary.textContent = "思考过程";

  const reasoningBody = document.createElement("div");
  reasoningBody.className = "reasoning-body";
  reasoning.append(summary, reasoningBody);

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  renderMessage(bubble, "");

  container.append(reasoning, bubble);
  article.append(avatar, container);
  conversation.append(article);
  conversation.scrollTop = conversation.scrollHeight;

  return { bubble, reasoning, reasoningBody };
}

function renderMessage(bubble, rawText) {
  bubble.dataset.rawText = rawText;
  bubble.innerHTML = renderMarkdown(rawText);
}

function appendMessageChunk(bubble, chunk) {
  const rawText = (bubble.dataset.rawText || "") + chunk;
  renderMessage(bubble, rawText);
}

function appendReasoningChunk(reasoning, reasoningBody, chunk) {
  reasoning.hidden = false;
  const rawText = (reasoningBody.dataset.rawText || "") + chunk;
  reasoningBody.dataset.rawText = rawText;
  reasoningBody.innerHTML = renderMarkdown(rawText);
}

function renderMarkdown(text) {
  const escaped = escapeHtml(text);
  const lines = escaped.split("\n");
  let listType = null;
  const html = [];

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];

    if (isTableStart(lines, index)) {
      if (listType) {
        html.push(`</${listType}>`);
        listType = null;
      }
      const tableLines = [line, lines[index + 1]];
      index += 2;
      while (index < lines.length && isTableRow(lines[index])) {
        tableLines.push(lines[index]);
        index += 1;
      }
      index -= 1;
      html.push(renderTable(tableLines));
      continue;
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      if (listType) {
        html.push(`</${listType}>`);
        listType = null;
      }
      const level = headingMatch[1].length;
      html.push(`<h${level}>${renderInlineMarkdown(headingMatch[2])}</h${level}>`);
      continue;
    }

    const unorderedMatch = line.match(/^\s*[-*]\s+(.+)$/);
    if (unorderedMatch) {
      if (listType !== "ul") {
        if (listType) html.push(`</${listType}>`);
        html.push("<ul>");
        listType = "ul";
      }
      html.push(`<li>${renderInlineMarkdown(unorderedMatch[1])}</li>`);
      continue;
    }

    const orderedMatch = line.match(/^\s*\d+\.\s+(.+)$/);
    if (orderedMatch) {
      if (listType !== "ol") {
        if (listType) html.push(`</${listType}>`);
        html.push("<ol>");
        listType = "ol";
      }
      html.push(`<li>${renderInlineMarkdown(orderedMatch[1])}</li>`);
      continue;
    }

    if (listType) {
      html.push(`</${listType}>`);
      listType = null;
    }

    if (line.trim() === "") {
      html.push("<br>");
    } else {
      html.push(`<p>${renderInlineMarkdown(line)}</p>`);
    }
  }

  if (listType) {
    html.push(`</${listType}>`);
  }

  return html.join("");
}

function isTableStart(lines, index) {
  return isTableRow(lines[index]) && isTableSeparator(lines[index + 1] || "");
}

function isTableRow(line) {
  const trimmed = line.trim();
  return trimmed.startsWith("|") && trimmed.endsWith("|") && trimmed.slice(1, -1).includes("|");
}

function isTableSeparator(line) {
  if (!isTableRow(line)) return false;
  return splitTableRow(line).every((cell) => /^:?-{3,}:?$/.test(cell.trim()));
}

function splitTableRow(line) {
  return line.trim().slice(1, -1).split("|").map((cell) => cell.trim());
}

function renderTable(lines) {
  const headers = splitTableRow(lines[0]);
  const rows = lines.slice(2).map(splitTableRow);
  const headerHtml = headers
    .map((header) => `<th>${renderInlineMarkdown(header)}</th>`)
    .join("");
  const bodyHtml = rows
    .map((row) => {
      const cells = headers.map((_, index) => row[index] || "");
      return `<tr>${cells.map((cell) => `<td>${renderInlineMarkdown(cell)}</td>`).join("")}</tr>`;
    })
    .join("");

  return `<div class="table-wrap"><table><thead><tr>${headerHtml}</tr></thead><tbody>${bodyHtml}</tbody></table></div>`;
}

function renderInlineMarkdown(text) {
  return text
    .replace(
      /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>',
    )
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function resizeTextarea() {
  question.style.height = "auto";
  question.style.height = `${Math.min(question.scrollHeight, 150)}px`;
}

function selectedModel() {
  const checked = [...modelInputs].find((input) => input.checked);
  return checked?.value || "deepseek-v4-flash";
}

async function sendQuestion(text) {
  const prompt = text.trim();
  if (!prompt || !currentUser) return;

  addMessage("user", prompt);
  const thinking = thinkingToggle.checked;
  const webSearch = searchToggle.checked;
  const model = selectedModel();
  const assistantResponse = addAssistantResponse(thinking);
  question.value = "";
  resizeTextarea();
  setStatus(thinking ? "Thinking" : "Streaming", true);

  try {
    const response = await fetch("/api/chat/stream", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: prompt,
        thinking,
        web_search: webSearch,
        model,
        session_id: currentSessionId,
      }),
    });
    if (!response.ok) {
      const payload = await response.json();
      throw new Error(payload.detail || payload.error || "请求失败");
    }
    if (!response.body) {
      throw new Error("当前浏览器不支持流式响应");
    }

    await readEventStream(response, assistantResponse);
    setStatus("Ready", false);
    await loadSessions();
  } catch (error) {
    renderMessage(assistantResponse.bubble, `调用失败：${error.message}`);
    setStatus("Error", false);
  }
}

async function readEventStream(response, assistantResponse) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const rawEvent of events) {
      const parsed = parseServerEvent(rawEvent);
      if (!parsed) continue;

      if (parsed.event === "session") {
        currentSessionId = parsed.data.id;
      }
      if (parsed.event === "token") {
        appendMessageChunk(assistantResponse.bubble, parsed.data.content || "");
        conversation.scrollTop = conversation.scrollHeight;
      }
      if (parsed.event === "reasoning") {
        appendReasoningChunk(
          assistantResponse.reasoning,
          assistantResponse.reasoningBody,
          parsed.data.content || "",
        );
        conversation.scrollTop = conversation.scrollHeight;
      }
      if (parsed.event === "tool") {
        appendReasoningChunk(
          assistantResponse.reasoning,
          assistantResponse.reasoningBody,
          `\n\n工具调用：${parsed.data.content || ""}\n\n`,
        );
        conversation.scrollTop = conversation.scrollHeight;
      }
      if (parsed.event === "error") {
        throw new Error(parsed.data.error || "流式调用失败");
      }
    }
  }
}

function parseServerEvent(rawEvent) {
  const lines = rawEvent.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event: "));
  const dataLine = lines.find((line) => line.startsWith("data: "));
  if (!eventLine || !dataLine) return null;

  return {
    event: eventLine.slice(7),
    data: JSON.parse(dataLine.slice(6)),
  };
}

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  authError.textContent = "";
  try {
    const path = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload = await api(path, {
      method: "POST",
      body: JSON.stringify({
        email: authEmail.value,
        password: authPassword.value,
        display_name: authName.value || undefined,
      }),
    });
    setCurrentUser(payload.user);
    showAuth(false);
    await loadSessions();
    if (!currentSessionId) resetConversation();
  } catch (error) {
    authError.textContent = error.message;
  }
});

authSwitch.addEventListener("click", () => {
  setAuthMode(authMode === "login" ? "register" : "login");
});

logout.addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
  currentUser = null;
  currentSessionId = null;
  sessions = [];
  showAuth(true);
  setAuthMode("login");
});

newChat.addEventListener("click", createSession);

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendQuestion(question.value);
});

question.addEventListener("input", resizeTextarea);
question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

quickActions.forEach((button) => {
  button.addEventListener("click", () => {
    question.value = button.dataset.prompt;
    resizeTextarea();
    question.focus();
  });
});

setAuthMode("login");
bootstrap();
