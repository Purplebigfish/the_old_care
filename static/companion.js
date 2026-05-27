const conversationListEl = document.getElementById('conversation-list');
const companionFormEl = document.getElementById('companion-form');
const companionInputEl = document.getElementById('companion-input');
const activityEl = document.getElementById('companion-activity');
const physicalStateEl = document.getElementById('companion-physical-state');
const riskLevelEl = document.getElementById('companion-risk-level');
const confidenceEl = document.getElementById('companion-confidence');
const stateSummaryEl = document.getElementById('companion-state-summary');
const proactiveStatusEl = document.getElementById('proactive-status');
const triggerStatusEl = document.getElementById('trigger-status');
const cooldownStatusEl = document.getElementById('cooldown-status');
const markReadButtonEl = document.getElementById('mark-read-button');
const remindLaterButtonEl = document.getElementById('remind-later-button');
const thinkingIndicatorEl = document.getElementById('thinking-indicator');
const thinkingTextEl = document.getElementById('thinking-text');
const clearHistoryButtonEl = document.getElementById('clear-history-button');
const resetDataStateButtonEl = document.getElementById('reset-data-state-button');
const savePolicyButtonEl = document.getElementById('save-policy-button');
const policyStyleSelectEl = document.getElementById('policy-style-select');
const policyMinConfidenceInputEl = document.getElementById('policy-min-confidence-input');
const policyInactivityThresholdInputEl = document.getElementById('policy-inactivity-threshold-input');
const policyInactivityCooldownInputEl = document.getElementById('policy-inactivity-cooldown-input');
const policyWarningCooldownInputEl = document.getElementById('policy-warning-cooldown-input');
const policyHighRiskCooldownInputEl = document.getElementById('policy-high-risk-cooldown-input');
const policyRemindLaterInputEl = document.getElementById('policy-remind-later-input');
const quickPromptButtons = document.querySelectorAll('.quick-prompt-button');

let lastRenderedSignature = null;
let isBusy = false;

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function formatTime(timestamp) {
  const date = new Date(timestamp);
  return `${date.getHours().toString().padStart(2, '0')}:${date.getMinutes().toString().padStart(2, '0')}`;
}

function buildMessageBubble(message) {
  const bubbleClass = message.role === 'user' ? 'user-message' : 'assistant-message';
  const meta = message.intent ? `${message.message_type.replaceAll('_', ' ')} · ${message.intent}` : message.message_type.replaceAll('_', ' ');
  return `
    <article class="message-bubble ${bubbleClass}">
      <div class="message-meta">${escapeHtml(formatTime(message.created_at))} · ${escapeHtml(meta)}</div>
      <p>${escapeHtml(message.content)}</p>
    </article>
  `;
}

function renderMessages(messages) {
  const signature = JSON.stringify(messages.map((message) => [message.created_at, message.role, message.content]));
  if (signature === lastRenderedSignature) {
    return;
  }
  lastRenderedSignature = signature;
  conversationListEl.innerHTML = messages.length
    ? messages.map(buildMessageBubble).join('')
    : '<div class="message-bubble assistant-message"><p>Hello. I am here with you.</p></div>';
  conversationListEl.scrollTop = conversationListEl.scrollHeight;
}

function renderSemanticSummary(semantic) {
  if (!semantic) {
    activityEl.textContent = '--';
    physicalStateEl.textContent = '--';
    riskLevelEl.textContent = '--';
    confidenceEl.textContent = '--';
    stateSummaryEl.textContent = 'Waiting for the latest sensor summary...';
    return;
  }
  activityEl.textContent = semantic.activity;
  physicalStateEl.textContent = semantic.physical_state;
  riskLevelEl.textContent = semantic.risk_level;
  confidenceEl.textContent = `${Math.round((semantic.confidence || 0) * 100)}%`;
  stateSummaryEl.textContent = semantic.state_summary || 'No summary available.';
}

function renderTriggerState(triggerState) {
  if (!triggerState) {
    proactiveStatusEl.textContent = 'No recent proactive message';
    triggerStatusEl.textContent = 'Idle';
    cooldownStatusEl.textContent = '--';
    updateProactiveButtons(false);
    return;
  }

  if (triggerState.triggered) {
    proactiveStatusEl.textContent = triggerState.reply_text || 'A proactive check-in was sent.';
    triggerStatusEl.textContent = `Triggered · ${triggerState.trigger_key || 'assistant'}`;
    cooldownStatusEl.textContent = `${triggerState.cooldown_seconds || 0} sec`;
    updateProactiveButtons(true);
    return;
  }

  proactiveStatusEl.textContent = 'No new proactive message';
  triggerStatusEl.textContent = triggerState.reason ? triggerState.reason.replaceAll('_', ' ') : 'Idle';
  cooldownStatusEl.textContent = triggerState.cooldown_remaining ? `${triggerState.cooldown_remaining} sec remaining` : '--';
  updateProactiveButtons(false);
}

function updateProactiveButtons(enabled) {
  markReadButtonEl.disabled = !enabled || isBusy;
  remindLaterButtonEl.disabled = !enabled || isBusy;
}

function renderPolicySettings(policySettings) {
  if (!policySettings) {
    return;
  }
  policyStyleSelectEl.value = policySettings.proactive_style_hint || 'natural';
  policyMinConfidenceInputEl.value = Number(policySettings.minimum_confidence ?? 0.65).toFixed(2);
  policyInactivityThresholdInputEl.value = policySettings.inactivity_trigger_seconds ?? 120;
  policyInactivityCooldownInputEl.value = policySettings.inactivity_cooldown_seconds ?? 600;
  policyWarningCooldownInputEl.value = policySettings.warning_cooldown_seconds ?? 300;
  policyHighRiskCooldownInputEl.value = policySettings.high_risk_cooldown_seconds ?? 120;
  policyRemindLaterInputEl.value = policySettings.remind_later_seconds ?? 900;
}

function getPolicyPayload() {
  return {
    proactive_style_hint: policyStyleSelectEl.value,
    minimum_confidence: Number(policyMinConfidenceInputEl.value),
    inactivity_trigger_seconds: Number(policyInactivityThresholdInputEl.value),
    inactivity_cooldown_seconds: Number(policyInactivityCooldownInputEl.value),
    warning_cooldown_seconds: Number(policyWarningCooldownInputEl.value),
    high_risk_cooldown_seconds: Number(policyHighRiskCooldownInputEl.value),
    remind_later_seconds: Number(policyRemindLaterInputEl.value),
  };
}

function setThinkingState(active, message = 'Thinking...') {
  isBusy = active;
  thinkingIndicatorEl.classList.toggle('hidden', !active);
  thinkingTextEl.textContent = message;
  companionInputEl.disabled = active;
  companionFormEl.querySelector('button[type="submit"]').disabled = active;
  clearHistoryButtonEl.disabled = active;
  resetDataStateButtonEl.disabled = active;
  savePolicyButtonEl.disabled = active;
  quickPromptButtons.forEach((button) => {
    button.disabled = active;
  });
  updateProactiveButtons(!active && triggerStatusEl.textContent.startsWith('Triggered'));
}

async function refreshSession() {
  const response = await fetch('/api/companion/session');
  const data = await response.json();
  renderMessages(data.messages || []);
  renderSemanticSummary(data.semantic_latest);
  renderTriggerState(data.trigger_state);
  renderPolicySettings(data.policy_settings);
}

async function checkProactiveTrigger() {
  setThinkingState(true, 'Checking whether a proactive reminder is needed...');
  try {
    const response = await fetch('/api/companion/proactive-check', {
      method: 'POST',
    });
    const data = await response.json();
    renderTriggerState(data);
    await refreshSession();
  } finally {
    setThinkingState(false);
  }
}

async function sendMessage(messageText) {
  setThinkingState(true, 'Thinking about a reply...');
  try {
    const response = await fetch('/api/companion/message', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: messageText }),
    });
    const data = await response.json();
    renderMessages(data.messages || []);
    companionInputEl.value = '';
  } finally {
    setThinkingState(false);
  }
}

async function applyProactiveAction(action) {
  setThinkingState(true, action === 'mark_read' ? 'Marking this reminder as read...' : 'The assistant will remind you later...');
  try {
    const response = await fetch('/api/companion/proactive-action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    });
    const data = await response.json();
    renderTriggerState(data);
    await refreshSession();
  } finally {
    setThinkingState(false);
  }
}

async function clearHistory() {
  const confirmed = window.confirm('Clear all conversation history on the server?');
  if (!confirmed) {
    return;
  }
  setThinkingState(true, 'Clearing conversation history...');
  try {
    const response = await fetch('/api/companion/clear', {
      method: 'POST',
    });
    const data = await response.json();
    lastRenderedSignature = null;
    renderMessages(data.messages || []);
    renderSemanticSummary(data.semantic_latest);
    renderTriggerState(data.trigger_state);
  } finally {
    setThinkingState(false);
  }
}

async function resetDataState() {
  const confirmed = window.confirm('Reset current sensor and semantic state to a clean baseline?');
  if (!confirmed) {
    return;
  }
  setThinkingState(true, 'Resetting current data state...');
  try {
    const response = await fetch('/api/system/reset-data-state', {
      method: 'POST',
    });
    await response.json();
    lastRenderedSignature = null;
    await refreshSession();
  } finally {
    setThinkingState(false);
  }
}

async function savePolicySettings() {
  setThinkingState(true, 'Saving proactive strategy settings...');
  try {
    const response = await fetch('/api/companion/policy', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(getPolicyPayload()),
    });
    const data = await response.json();
    renderPolicySettings(data.policy_settings);
    await refreshSession();
  } finally {
    setThinkingState(false);
  }
}

companionFormEl.addEventListener('submit', async (event) => {
  event.preventDefault();
  const message = companionInputEl.value.trim();
  if (!message) {
    return;
  }
  await sendMessage(message);
});

companionInputEl.addEventListener('keydown', async (event) => {
  // Enter to send; Shift+Enter for newline.
  if (event.key !== 'Enter') {
    return;
  }
  if (event.shiftKey || event.isComposing) {
    return;
  }
  event.preventDefault();
  const message = companionInputEl.value.trim();
  if (!message || isBusy) {
    return;
  }
  await sendMessage(message);
});

quickPromptButtons.forEach((button) => {
  button.addEventListener('click', async () => {
    await sendMessage(button.dataset.message);
  });
});

markReadButtonEl.addEventListener('click', async () => {
  await applyProactiveAction('mark_read');
});

remindLaterButtonEl.addEventListener('click', async () => {
  await applyProactiveAction('remind_later');
});

clearHistoryButtonEl.addEventListener('click', async () => {
  await clearHistory();
});

resetDataStateButtonEl.addEventListener('click', async () => {
  await resetDataState();
});

savePolicyButtonEl.addEventListener('click', async () => {
  await savePolicySettings();
});

setThinkingState(false);
refreshSession();
setInterval(refreshSession, 8000);
setTimeout(checkProactiveTrigger, 1500);
setInterval(checkProactiveTrigger, 20000);
