let sessionId = '';

const $ = id => document.getElementById(id);
const chatMessages = $('chatMessages');
const userInput = $('userInput');
const sendBtn = $('sendBtn');

const PHASE_LABELS = {
  route: '路由',
  search: '检索',
  fetch: '抓取',
  answer: '回答',
  done: '完成',
};

const AGENT_COLORS = {
  Router: 'text-purple-600',
  Search: 'text-green-600',
  ConferenceSearch: 'text-teal-600',
  Fetch: 'text-amber-600',
  LeadAgent: 'text-indigo-600',
};

let statusTimer = null;
let elapsedSec = 0;

userInput.addEventListener('input', () => {
  sendBtn.disabled = !userInput.value.trim();
});
userInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});
sendBtn.addEventListener('click', sendMessage);

$('newSessionBtn').addEventListener('click', resetSession);

function resetSession() {
  sessionId = '';
  stopStatusTimer();
  chatMessages.innerHTML = `
    <div class="msg-bot border rounded-lg px-4 py-3 text-sm text-gray-600">
      你好！我是技术调研助理。你可以问我某个技术领域的最新进展，例如：<br><br>
      <span class="text-gray-800 font-medium">「解读 PerceptionRubrics 这篇论文的核心贡献」</span>
    </div>`;
  $('tracePanel').innerHTML = '<p class="text-xs text-gray-400 text-center mt-8">发送消息后，执行步骤将在此显示</p>';
  $('sourcesPanel').innerHTML = '<p class="text-xs text-gray-400 text-center mt-4">引用来源将在此显示</p>';
  $('statusText').textContent = '';
}

function startStatusTimer() {
  elapsedSec = 0;
  stopStatusTimer();
  $('statusText').textContent = 'Lead Agent 思考中（预计 30–90 秒）... 0s';
  statusTimer = setInterval(() => {
    elapsedSec += 1;
    const min = Math.floor(elapsedSec / 60);
    const sec = elapsedSec % 60;
    const timeStr = min > 0 ? `${min}分${sec}秒` : `${sec}秒`;
    const statusEl = $('statusText');
    if (statusEl) {
      statusEl.textContent = `Lead Agent 处理中... 已等待 ${timeStr}（右侧轨迹实时更新）`;
    }
  }, 1000);
}

function stopStatusTimer() {
  if (statusTimer) {
    clearInterval(statusTimer);
    statusTimer = null;
  }
}

async function sendMessage() {
  const msg = userInput.value.trim();
  if (!msg) return;

  appendMessage('user', msg);
  userInput.value = '';
  sendBtn.disabled = true;
  startStatusTimer();
  $('tracePanel').innerHTML = '<p class="text-xs text-gray-400 text-center mt-4">等待路由...</p>';

  try {
    const resp = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, message: msg }),
    });

    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || '请求失败');
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = JSON.parse(line.slice(6));

        if (payload.type === 'start') {
          sessionId = payload.session_id;
        } else if (payload.type === 'trace') {
          appendTraceStep(payload.event);
        } else if (payload.type === 'done') {
          const data = payload.data;
          sessionId = data.session_id;
          appendMessage('bot', data.reply, true);
          renderTrace(data.trace || []);
          renderSources(data.citations || []);
        } else if (payload.type === 'error') {
          throw new Error(payload.detail);
        }
      }
    }
    $('statusText').textContent = '';
  } catch (e) {
    appendMessage('bot', `处理失败: ${e.message}`);
    $('statusText').textContent = '';
  }

  stopStatusTimer();
  sendBtn.disabled = !userInput.value.trim();
}

function appendTraceStep(step) {
  const panel = $('tracePanel');
  if (panel.querySelector('p.text-center')) {
    panel.innerHTML = '';
  }

  const phase = step.phase || 'route';
  const agentColor = AGENT_COLORS[step.agent_name] || 'text-gray-600';
  const div = document.createElement('div');
  div.className = `trace-step phase-${phase} bg-white rounded-md p-2.5 text-xs`;
  const duration = step.duration_ms ? ` · ${(step.duration_ms / 1000).toFixed(1)}s` : '';
  div.innerHTML = `
    <div class="flex items-center gap-1.5 mb-0.5">
      <span class="${agentColor} font-semibold">${esc(step.agent_name)}</span>
      <span class="text-gray-400">· ${PHASE_LABELS[phase] || phase}${duration}</span>
    </div>
    <div class="text-gray-600">${esc(step.summary)}</div>`;
  panel.appendChild(div);
  panel.scrollTop = panel.scrollHeight;
}

function appendMessage(role, text, isMarkdown) {
  const cls = role === 'user' ? 'msg-user' : 'msg-bot';
  const label = role === 'user' ? '你' : 'Research Assistant';
  const labelColor = role === 'user' ? 'text-indigo-600' : 'text-green-600';
  const div = document.createElement('div');
  div.className = `${cls} border rounded-lg px-4 py-3 text-sm`;
  const content = isMarkdown ? renderMarkdown(text) : esc(text);
  div.innerHTML = `<span class="${labelColor} font-semibold text-xs">${label}</span><div class="mt-1 text-gray-700 prose text-sm">${content}</div>`;
  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderTrace(trace) {
  const panel = $('tracePanel');
  if (!trace.length) {
    panel.innerHTML = '<p class="text-xs text-gray-400 text-center mt-8">无执行轨迹</p>';
    return;
  }
  panel.innerHTML = '';
  trace.forEach(step => appendTraceStep(step));
}

function renderSources(citations) {
  const panel = $('sourcesPanel');
  if (!citations.length) {
    panel.innerHTML = '<p class="text-xs text-gray-400 text-center mt-4">本次回答无外部引用</p>';
    return;
  }
  panel.innerHTML = '';
  citations.forEach(c => {
    const div = document.createElement('div');
    div.className = 'source-card bg-white rounded-md p-2.5 text-xs border border-gray-100';
    const typeLabel = { paper: '论文', blog: '博客', doc: '文档', news: '新闻', other: '其他' };
    div.innerHTML = `
      <div class="font-semibold text-gray-700">[${c.index}] ${esc(c.title)}</div>
      <div class="text-gray-400 mt-0.5">${typeLabel[c.source_type] || c.source_type}</div>
      <a href="${esc(c.url)}" target="_blank" rel="noopener" class="text-indigo-500 hover:underline mt-0.5 block truncate">${esc(c.url)}</a>`;
    panel.appendChild(div);
  });
}

function renderMarkdown(text) {
  if (!text) return '';
  let html = esc(text);
  html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
  html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
  html = html.replace(/^# (.+)$/gm, '<h2>$1</h2>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');
  html = html.replace(/\[(\d+)\]/g, '<sup class="text-indigo-500 font-medium">[$1]</sup>');
  html = html.replace(/^- (.+)$/gm, '<li>$1</li>');
  html = html.replace(/(<li>.*<\/li>\n?)+/g, m => `<ul>${m}</ul>`);
  html = html.replace(/\n\n/g, '</p><p>');
  html = html.replace(/\n/g, '<br>');
  return `<p>${html}</p>`;
}

function esc(s) {
  if (!s) return '';
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}
