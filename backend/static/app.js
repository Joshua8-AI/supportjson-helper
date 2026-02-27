/**
 * SupportJSON Helper — Frontend Logic
 *
 * Handles preset buttons, special action buttons, message parsing,
 * clipboard copy, and LLM health-check badge.
 */

// ==========================================================================
// Preset example messages
// ==========================================================================

const PRESETS = {
  refund:
    "Hi, I'd like to request a refund for order #48291. I was charged $79.99 " +
    "but the item arrived damaged and isn't usable. I've tried reaching out " +
    "twice already with no response. Please help.",
  track:
    "Where is my order? I placed it 5 days ago and the tracking number " +
    "BX-7734921 hasn't updated since Tuesday. It was supposed to arrive yesterday.",
  escalate:
    "I need to speak to a real person immediately. Your bot keeps giving me " +
    "the same unhelpful response and I've been going in circles for 30 minutes. " +
    "Transfer me to a human agent now.",
  billing:
    "I'm seeing a double charge on my credit card from your company — $49.99 " +
    "on Feb 15 and another $49.99 on Feb 16. I only made one purchase. " +
    "My account email is jane@example.com.",
  general:
    "Hi! I'm wondering if you offer student discounts on your annual plan. " +
    "I'm currently on the monthly plan and would love to save some money " +
    "if possible.",
};

// ==========================================================================
// DOM references
// ==========================================================================

const messageInput = document.getElementById("message-input");
const phoneInput = document.getElementById("phone-input");
const btnTransform = document.getElementById("btn-transform");
const resultContainer = document.getElementById("result-container");
const resultOutput = document.getElementById("result-output");
const btnCopy = document.getElementById("btn-copy");
const toast = document.getElementById("toast");
const llmBadge = document.getElementById("llm-badge");

const btnHuman = document.getElementById("btn-human");
const btnTerminator = document.getElementById("btn-terminator");
const btnHilarious = document.getElementById("btn-hilarious");
const btnCallMe = document.getElementById("btn-callme");

// ==========================================================================
// Health check — updates the LLM badge in the header
// ==========================================================================

async function checkHealth() {
  try {
    const resp = await fetch("/api/health");
    const data = await resp.json();

    if (data.llm_configured) {
      const label = data.model
        ? `${data.provider} — ${data.model}`
        : data.provider;
      llmBadge.textContent = label;
      llmBadge.classList.remove("bg-gray-800", "text-gray-400");
      llmBadge.classList.add("bg-green-900/60", "text-green-300");
    } else {
      llmBadge.textContent = "Rule-based (no LLM)";
      llmBadge.classList.remove("bg-gray-800", "text-gray-400");
      llmBadge.classList.add("bg-yellow-900/60", "text-yellow-300");
    }
  } catch {
    llmBadge.textContent = "API unreachable";
    llmBadge.classList.remove("bg-gray-800", "text-gray-400");
    llmBadge.classList.add("bg-red-900/60", "text-red-300");
  }
}

// ==========================================================================
// Parse message (Transform to JSON button)
// ==========================================================================

async function parseMessage() {
  const message = messageInput.value.trim();
  if (!message) return;

  btnTransform.disabled = true;
  btnTransform.textContent = "Parsing...";

  try {
    const resp = await fetch("/api/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const data = await resp.json();
    displayResult(data);
  } catch (err) {
    displayError("Failed to parse message: " + err.message);
  } finally {
    btnTransform.disabled = false;
    btnTransform.textContent = "Transform to JSON";
  }
}

// ==========================================================================
// Generate special JSON (special action buttons)
// ==========================================================================

async function generateSpecial(mode, btn) {
  const originalText = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Generating...";

  const payload = { mode };

  // bot_terminator uses the textarea content as the user's request.
  if (mode === "bot_terminator") {
    const userRequest = messageInput.value.trim();
    if (userRequest) {
      payload.context = userRequest;
    }
  }

  // call_me requires a phone number.
  if (mode === "call_me") {
    const phone = phoneInput.value.trim();
    if (!phone) {
      displayError("Please enter a phone number first.");
      btn.disabled = false;
      btn.textContent = originalText;
      phoneInput.focus();
      return;
    }
    payload.context = phone;
  }

  try {
    const resp = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    displayResult(data);
    await copyToClipboard(JSON.stringify(data, null, 2));
  } catch (err) {
    displayError("Failed to generate: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = originalText;
  }
}

// ==========================================================================
// Display helpers
// ==========================================================================

function displayResult(data) {
  const jsonStr = JSON.stringify(data, null, 2);
  resultOutput.textContent = jsonStr;
  resultContainer.classList.remove("hidden");

  // Highlight escalation responses with a red border.
  if (data.escalate_to_human === true) {
    resultOutput.classList.remove("border-gray-700");
    resultOutput.classList.add("border-red-500", "border-2");
  } else {
    resultOutput.classList.remove("border-red-500", "border-2");
    resultOutput.classList.add("border-gray-700");
  }

  resultContainer.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function displayError(msg) {
  resultOutput.textContent = msg;
  resultContainer.classList.remove("hidden");
  resultOutput.classList.remove("border-red-500", "border-2");
  resultOutput.classList.add("border-gray-700");
}

// ==========================================================================
// Clipboard & toast
// ==========================================================================

async function copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    showToast("Copied!");
  } catch {
    // Fallback for older browsers / non-HTTPS contexts.
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast("Copied!");
  }
}

function showToast(msg) {
  toast.textContent = msg;
  toast.classList.remove("opacity-0", "pointer-events-none");
  toast.classList.add("opacity-100");
  setTimeout(() => {
    toast.classList.remove("opacity-100");
    toast.classList.add("opacity-0", "pointer-events-none");
  }, 2000);
}

// ==========================================================================
// Event listeners
// ==========================================================================

// Preset buttons fill the textarea.
document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.dataset.preset;
    if (PRESETS[key]) {
      messageInput.value = PRESETS[key];
      messageInput.focus();
    }
  });
});

// Transform button & keyboard shortcut (Ctrl/Cmd + Enter).
btnTransform.addEventListener("click", parseMessage);
messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    parseMessage();
  }
});

// Copy button.
btnCopy.addEventListener("click", () => {
  copyToClipboard(resultOutput.textContent);
});

// Special action buttons.
btnHuman.addEventListener("click", () => generateSpecial("human_escalation", btnHuman));
btnTerminator.addEventListener("click", () => generateSpecial("bot_terminator", btnTerminator));
btnHilarious.addEventListener("click", () => generateSpecial("hilarious", btnHilarious));
btnCallMe.addEventListener("click", () => generateSpecial("call_me", btnCallMe));

// --------------------------------------------------------------------------
// Initialise
// --------------------------------------------------------------------------
checkHealth();
