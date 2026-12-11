/* LifePilot front-end behaviour */

const form = document.getElementById('chatForm');
const input = document.getElementById('messageInput');
const sendBtn = document.getElementById('sendBtn');
const messages = document.getElementById('messages');
const welcome = document.getElementById('welcome');
const chatArea = document.getElementById('chatArea');

const BOT_AVATAR = `<svg viewBox="0 0 32 32" fill="none"><path d="M6 16.5 13 23.5 26 9" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

function escapeHtml(text) {
  return text.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

/* Tiny Markdown renderer (headings, bold, italics, lists, links, paragraphs) */
function renderMarkdown(text) {
  let html = escapeHtml(text);
  // links
  html = html.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  const lines = html.split('\n');
  let out = '', listType = null, inCode = false;
  const closeList = () => { if (listType) { out += `</${listType}>`; listType = null; } };
  for (let line of lines) {
    if (line.trim().startsWith('```')) { inCode = !inCode; closeList(); out += inCode ? '<pre><code>' : '</code></pre>'; continue; }
    if (inCode) { out += line + '\n'; continue; }
    if (/^---+$/.test(line.trim())) { closeList(); out += '<hr>'; continue; }
    const h = line.match(/^(#{1,3})\s+(.*)$/);
    if (h) { closeList(); out += `<h${h[1].length}>${h[2]}</h${h[1].length}>`; continue; }
    const ul = line.match(/^\s*[-*]\s+(.*)$/);
    const ol = line.match(/^\s*\d+\.\s+(.*)$/);
    if (ul || ol) {
      const type = ul ? 'ul' : 'ol';
      if (listType !== type) { closeList(); out += `<${type}>`; listType = type; }
      out += `<li>${(ul || ol)[1]}</li>`; continue;
    }
    closeList();
    if (line.trim()) {
      let inline = line
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.+?)\*/g, '<em>$1</em>')
        .replace(/`(.+?)`/g, '<code>$1</code>');
      out += `<p>${inline}</p>`;
    }
  }
  closeList();
  return out;
}

function scrollToBottom() { chatArea.scrollTop = chatArea.scrollHeight; }

function addMessage(role, html, steps) {
  if (welcome && welcome.isConnected) welcome.remove();
  const wrap = document.createElement('div');
  wrap.className = `message ${role}`;
  const avatar = role === 'user'
    ? `<div class="msg-avatar">U</div>`
    : `<div class="msg-avatar bot">${BOT_AVATAR}</div>`;
  let trace = '';
  if (steps && steps.length) {
    const rows = steps.map(s => {
      if (s.kind === 'thought') return `<div class="trace-step"><span class="trace-label">Thought</span><div class="trace-content">${escapeHtml(s.text)}</div></div>`;
      if (s.kind === 'tool_call') return `<div class="trace-step"><span class="trace-label call">Tool call</span><div class="trace-content">${escapeHtml(s.text)}</div></div>`;
      if (s.kind === 'tool_result') return `<div class="trace-step"><span class="trace-label result">Result</span><div class="trace-content">${escapeHtml(s.text)}</div></div>`;
      return '';
    }).join('');
    const toolCount = steps.filter(s => s.kind === 'tool_call').length;
    trace = `<div class="tool-trace">
      <button class="trace-toggle" onclick="this.classList.toggle('open');this.nextElementSibling.classList.toggle('open')">
        <svg class="chevron" viewBox="0 0 24 24" width="13" height="13" fill="none"><path d="m9 6 6 6-6 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        ${toolCount} tool call${toolCount === 1 ? '' : 's'} — view agent steps
      </button>
      <div class="trace-body">${rows}</div>
    </div>`;
  }
  wrap.innerHTML = `${avatar}<div class="msg-body"><div class="bubble">${html}</div>${trace}</div>`;
  messages.appendChild(wrap);
  scrollToBottom();
  return wrap;
}

function showTyping() {
  return addMessage('assistant', '<div class="typing"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>');
}

function autoResize() {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 160) + 'px';
}

input.addEventListener('input', () => {
  autoResize();
  sendBtn.disabled = !input.value.trim();
});

input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
});

form.addEventListener('submit', async e => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  addMessage('user', `<p>${escapeHtml(text)}</p>`);
  input.value = ''; autoResize(); sendBtn.disabled = true;
  const typing = showTyping();
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text })
    });
    const data = await res.json();
    typing.remove();
    addMessage('assistant', renderMarkdown(data.answer || 'No response.'), data.steps);
  } catch (err) {
    typing.remove();
    addMessage('assistant', '<p>Sorry, I couldn’t reach the server. Please try again.</p>');
    console.error(err);
  }
});

/* Example prompts */
document.querySelectorAll('.example-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    input.value = btn.dataset.prompt;
    autoResize();
    sendBtn.disabled = false;
    input.focus();
  });
});

/* New conversation */
document.getElementById('newChatBtn').addEventListener('click', async () => {
  await fetch('/api/reset', { method: 'POST' });
  messages.innerHTML = '';
  if (welcome) messages.appendChild(welcome.cloneNode(true));
  input.value = ''; autoResize(); sendBtn.disabled = true;
  input.focus();
});

/* ---------------- API key modal ---------------- */
const keyModal = document.getElementById('keyModal');
const apiKeyInput = document.getElementById('apiKeyInput');
const keyStatus = document.getElementById('keyModalStatus');
const saveKeyBtn = document.getElementById('saveKeyBtn');
const clearKeyBtn = document.getElementById('clearKeyBtn');
const keyBtnLabel = document.getElementById('keyBtnLabel');
const engineBadge = document.getElementById('engineBadge');

function showKeyStatus(msg, ok) {
  keyStatus.textContent = msg;
  keyStatus.className = `modal-status ${ok ? 'ok' : 'err'}`;
  keyStatus.hidden = false;
}

function openKeyModal() {
  keyStatus.hidden = true;
  apiKeyInput.value = '';
  keyModal.hidden = false;
  fetch('/api/key/status').then(r => r.json()).then(d => {
    clearKeyBtn.hidden = !d.has_key;
    keyBtnLabel.textContent = d.has_key ? 'Change API key' : 'Add API key';
  }).catch(() => {});
  apiKeyInput.focus();
}
function closeKeyModal() { keyModal.hidden = true; }

document.getElementById('openKeyModal').addEventListener('click', openKeyModal);
document.getElementById('closeKeyModal').addEventListener('click', closeKeyModal);
keyModal.addEventListener('click', e => { if (e.target === keyModal) closeKeyModal(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !keyModal.hidden) closeKeyModal(); });
document.getElementById('toggleKeyVisibility').addEventListener('click', e => {
  const show = apiKeyInput.type === 'password';
  apiKeyInput.type = show ? 'text' : 'password';
  e.target.textContent = show ? '🙈' : '👁';
});

saveKeyBtn.addEventListener('click', async () => {
  const key = apiKeyInput.value.trim();
  if (!key) { showKeyStatus('Please paste an API key first.', false); return; }
  saveKeyBtn.disabled = true;
  saveKeyBtn.textContent = 'Connecting…';
  keyStatus.hidden = true;
  try {
    const res = await fetch('/api/key/set', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key })
    });
    const data = await res.json();
    showKeyStatus(data.message, data.ok);
    if (data.ok) {
      engineBadge.textContent = 'Powered by Gemini';
      keyBtnLabel.textContent = 'Change API key';
      clearKeyBtn.hidden = false;
      apiKeyInput.value = '';
      setTimeout(closeKeyModal, 1100);
    }
  } catch (err) {
    showKeyStatus('Could not reach the server.', false);
  } finally {
    saveKeyBtn.disabled = false;
    saveKeyBtn.textContent = 'Connect';
  }
});

clearKeyBtn.addEventListener('click', async () => {
  await fetch('/api/key/clear', { method: 'POST' });
  engineBadge.textContent = 'Powered by LifePilot Simulator';
  keyBtnLabel.textContent = 'Add API key';
  clearKeyBtn.hidden = true;
  apiKeyInput.value = '';
  showKeyStatus('Key removed. Back in demo mode.', true);
});

/* Sync badge on first load in case a key was injected server-side */
fetch('/api/key/status').then(r => r.json()).then(d => {
  if (d.has_key) engineBadge.textContent = 'Powered by Gemini';
}).catch(() => {});

autoResize();
