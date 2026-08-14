const USERS = ["Usuario A", "Usuario B"];
const POLL_INTERVAL_MS = 2500;

const userSelect = document.querySelector("#current-user");
const recipientName = document.querySelector("#recipient-name");
const messagesArea = document.querySelector("#messages");
const emptyState = document.querySelector("#empty-state");
const form = document.querySelector("#message-form");
const messageInput = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const errorAlert = document.querySelector("#error-alert");

let currentUser = sessionStorage.getItem("chat-current-user") || USERS[0];
let knownMessageIds = new Set();
let loadingMessages = false;
let viewVersion = 0;

if (!USERS.includes(currentUser)) currentUser = USERS[0];
userSelect.value = currentUser;
updateRecipient();

function otherUser() {
  return currentUser === USERS[0] ? USERS[1] : USERS[0];
}

function updateRecipient() {
  recipientName.textContent = otherUser();
}

function showError(message) {
  errorAlert.textContent = message;
  errorAlert.classList.remove("d-none");
}

function clearError() {
  errorAlert.classList.add("d-none");
  errorAlert.textContent = "";
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = "La operación no pudo completarse.";
    try {
      const body = await response.json();
      if (body.detail) message = body.detail;
    } catch (_error) {
      // Keep the generic message when the server did not return JSON.
    }
    throw new Error(message);
  }
  return response.json();
}

function formatTime(timestamp) {
  return new Intl.DateTimeFormat("es", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(timestamp));
}

function nextPaint() {
  return new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
}

function createMessageElement(message, expectedView) {
  const row = document.createElement("article");
  row.className = `message-row ${message.sender === currentUser ? "sent" : "received"}`;
  row.dataset.messageId = message.id;

  const bubble = document.createElement("div");
  bubble.className = `message-bubble${message.is_demo ? " demo-message" : ""}`;

  const author = document.createElement("div");
  author.className = "message-author";
  author.textContent = message.is_demo ? `${message.sender} · COPIA ALTERADA` : message.sender;

  const text = document.createElement("div");
  text.className = "message-text text-secondary";
  text.textContent = "Descifrando mensaje...";

  const meta = document.createElement("div");
  meta.className = "message-meta";

  const time = document.createElement("time");
  time.dateTime = message.timestamp;
  time.textContent = formatTime(message.timestamp);

  const status = document.createElement("span");
  status.className = "integrity-status";
  status.textContent = "No verificado";

  meta.append(time, status);
  bubble.append(author, text, meta);

  if (!message.is_demo) {
    const demoButton = document.createElement("button");
    demoButton.className = "demo-button";
    demoButton.type = "button";
    demoButton.textContent = "DEMO: crear copia alterada";
    demoButton.addEventListener("click", () => createTamperedCopy(message.id));
    bubble.append(demoButton);
  }

  row.append(bubble);
  messagesArea.append(row);
  processMessage(message.id, text, status, expectedView);
}

async function processMessage(messageId, textElement, statusElement, expectedView) {
  // Allow the browser to display "No verificado" before starting CIA calls.
  await nextPaint();
  try {
    const content = await apiRequest(`/api/messages/${messageId}/content`);
    if (expectedView !== viewVersion) return;
    textElement.textContent = content.plaintext;
    textElement.classList.remove("text-secondary");

    // A short pause makes the required status transition observable.
    await new Promise((resolve) => setTimeout(resolve, 220));
    const result = await apiRequest(`/api/messages/${messageId}/verify`, {method: "POST"});
    if (expectedView !== viewVersion) return;

    if (result.valid) {
      statusElement.textContent = "Mensaje verificado";
      statusElement.classList.add("verified");
    } else {
      statusElement.textContent = "Integridad comprometida";
      statusElement.classList.add("compromised");
    }
  } catch (error) {
    if (expectedView !== viewVersion) return;
    textElement.textContent = "No se pudo procesar el contenido cifrado.";
    statusElement.textContent = "Integridad comprometida";
    statusElement.classList.add("compromised");
    showError(error.message);
  }
}

async function loadMessages() {
  if (loadingMessages) return;
  loadingMessages = true;
  const expectedView = viewVersion;
  try {
    const data = await apiRequest(`/api/messages?user=${encodeURIComponent(currentUser)}`);
    if (expectedView !== viewVersion) return;

    for (const message of data.messages) {
      if (knownMessageIds.has(message.id)) continue;
      knownMessageIds.add(message.id);
      emptyState.classList.add("d-none");
      createMessageElement(message, expectedView);
    }

    if (data.messages.length > 0) messagesArea.scrollTop = messagesArea.scrollHeight;
  } catch (error) {
    if (expectedView === viewVersion) showError(error.message);
  } finally {
    loadingMessages = false;
  }
}

async function createTamperedCopy(messageId) {
  clearError();
  try {
    await apiRequest(`/api/demo/messages/${messageId}/tamper`, {method: "POST"});
    await loadMessages();
  } catch (error) {
    showError(error.message);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  const message = messageInput.value.trim();
  if (!message) return;

  sendButton.disabled = true;
  messageInput.disabled = true;
  try {
    await apiRequest("/api/messages", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        sender: currentUser,
        recipient: otherUser(),
        message,
      }),
    });
    messageInput.value = "";
    await loadMessages();
  } catch (error) {
    showError(error.message);
  } finally {
    sendButton.disabled = false;
    messageInput.disabled = false;
    messageInput.focus();
  }
});

userSelect.addEventListener("change", () => {
  currentUser = userSelect.value;
  sessionStorage.setItem("chat-current-user", currentUser);
  viewVersion += 1;
  knownMessageIds = new Set();
  messagesArea.querySelectorAll(".message-row").forEach((element) => element.remove());
  emptyState.classList.remove("d-none");
  clearError();
  updateRecipient();
  loadMessages();
});

loadMessages();
setInterval(loadMessages, POLL_INTERVAL_MS);
