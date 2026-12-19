'use strict';
const $ = (id) => document.getElementById(id);
const state = { repos: [], repo: null, files: [], graph: null, result: null, busy: false, generation: 'evidence-only', selectedFile: '', sourceRequest: 0, ready: false, deployment: 'local' };
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
let toastTimer;
function toast(message) {
  $('toast').textContent = message; $('toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $('toast').hidden = true, 6500);
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status}).`);
  }
  return response.status === 204 ? null : response.json();
}
function setBusy(busy, text = '') {
  state.busy = busy;
  ['ask-button', 'demo-button', 'github-submit', 'zip-file', 'delete-repo', 'add-repo'].forEach(id => $(id).disabled = busy);
  $('import-progress').hidden = !text; $('import-progress').textContent = text;
  $('ask-button').textContent = busy ? 'Working…' : 'Investigate ↗';
  $('ask-button').classList.toggle('loading', busy);
  document.querySelectorAll('.repo-item').forEach(button => button.disabled = busy);
}
async function refreshRepos(preferred) {
  state.repos = await api('/api/repos');
  const saved = preferred || localStorage.getItem('repoatlas.repository');
  const repo = state.repos.find(r => r.id === saved) || state.repos[0];
  $('repo-list').replaceChildren();
  for (const r of state.repos) {
    const button = element('button', undefined, 'repo-item');
    button.append(element('span', '◇'), element('span', r.name));
    button.dataset.id = r.id;
    button.addEventListener('click', () => selectRepo(r).catch(e => toast(e.message)));
    $('repo-list').append(button);
  }
  if (repo) await selectRepo(repo);
  else {
    state.repo = null; state.files = []; state.graph = null; state.result = null;
    localStorage.removeItem('repoatlas.repository');
    $('repo-name').textContent = 'Code intelligence'; $('stat-files').textContent = '—'; $('stat-chunks').textContent = '—';
    $('stat-retrieval').textContent = 'Ready to connect'; $('stat-revision').textContent = '—';
    $('retrieval-description').textContent = 'Source-grounded by design';
    $('stat-date').textContent = 'Your repository, in context'; $('composer-hint').textContent = 'Connect a repository to begin';
    $('delete-repo').hidden = true; $('welcome').hidden = false; $('answer-area').hidden = true;
    $('history').replaceChildren(element('p', 'Your investigation starts here.'));
    $('explorer-path').textContent = 'Select a file'; $('explorer-content').replaceChildren();
    closeSource(); renderFiles(); renderGraph(); showTab('ask');
  }
}
async function selectRepo(repo) {
  state.repo = repo; state.result = null; state.selectedFile = ''; state.ready = false;
  state.files = []; state.graph = null;
  $('file-filter').value = ''; $('question').value = '';
  renderFiles(); renderGraph(); renderHistory([]);
  localStorage.setItem('repoatlas.repository', repo.id);
  document.querySelectorAll('.repo-item').forEach(b => b.classList.toggle('active', b.dataset.id === repo.id));
  $('repo-name').textContent = repo.name; $('stat-files').textContent = repo.file_count.toLocaleString();
  $('stat-chunks').textContent = repo.chunk_count.toLocaleString();
  const hybrid = repo.embedding_model && state.generation === 'openai';
  $('stat-retrieval').textContent = hybrid ? 'Hybrid search' : 'Lexical search';
  $('retrieval-description').textContent = hybrid ? 'BM25 + dense vectors + reranking' : 'BM25 + symbol reranking';
  $('stat-revision').textContent = repo.revision ? repo.revision.slice(0, 12) : 'ZIP snapshot';
  $('stat-date').textContent = 'Indexed ' + new Date(repo.created_at).toLocaleDateString();
  $('composer-hint').textContent = `${repo.file_count} files in context · Enter to ask`;
  $('delete-repo').hidden = state.deployment === 'demo'; $('welcome').hidden = false; $('answer-area').hidden = true;
  const suggestions = repo.origin === 'demo' ? [
    ['What happens to inventory when a payment is declined?', '↳ Trace a failure path', 'What happens when a payment fails?'],
    ['How does calculate_total apply discounts and delivery charges?', '↳ Understand the implementation', 'How are discounts and delivery calculated?'],
    ['How does the TTL cache expire entries?', '↳ Find the mechanism', 'Where does cache expiration happen?']
  ] : [
    ['Where are exceptions and errors handled?', '↳ Trace a failure path', 'Where are exceptions and errors handled?'],
    ['How is application configuration loaded?', '↳ Understand the implementation', 'How is application configuration loaded?'],
    ['Which modules handle data storage and persistence?', '↳ Find the mechanism', 'Where does data storage happen?']
  ];
  document.querySelectorAll('[data-question]').forEach((button, i) => {
    button.dataset.question = suggestions[i][0];
    button.replaceChildren(document.createTextNode(suggestions[i][1]), element('span', suggestions[i][2]));
  });
  closeSource();
  $('explorer-path').textContent = 'Select a file'; $('explorer-content').replaceChildren();
  const [files, graph, history] = await Promise.all([
    api(`/api/repos/${repo.id}/files`), api(`/api/repos/${repo.id}/graph`), api(`/api/repos/${repo.id}/history`)
  ]);
  if (state.repo?.id !== repo.id) return;
  state.files = files; state.graph = graph;
  state.ready = true;
  renderFiles(); renderGraph(); renderHistory(history);
}
function renderHistory(history) {
  $('history').replaceChildren();
  if (!history.length) $('history').append(element('p', 'Your investigation starts here.'));
  history.forEach(result => {
    const button = element('button', result.question);
    button.addEventListener('click', () => { showTab('ask'); renderAnswer(result); });
    $('history').append(button);
  });
}
function showTab(name) {
  document.querySelectorAll('.tab').forEach(tab => {
    tab.classList.toggle('active', tab.dataset.tab === name);
    tab.setAttribute('aria-current', tab.dataset.tab === name ? 'page' : 'false');
  });
  document.querySelectorAll('.view').forEach(view => view.hidden = view.id !== `view-${name}`);
  if (name === 'evaluation') loadEvaluation().catch(e => toast(e.message));
}
function renderAnswer(result) {
  state.result = result;
  $('welcome').hidden = true; $('answer-area').hidden = false;
  $('question-title').textContent = result.question;
  $('answer-meta').replaceChildren(...[
    result.mode === 'generated' ? 'AI answer' : result.mode === 'insufficient-evidence' ? 'Insufficient evidence' : 'Evidence only',
    result.retrieval, `${result.latency_ms.toLocaleString()} ms`, `${result.sources.length} sources`
  ].map(t => element('span', t)));
  $('answer-warning').hidden = !result.warning; $('answer-warning').textContent = result.warning || '';
  $('answer-text').replaceChildren();
  const parts = result.answer.split(/(\[\d+\])/g);
  parts.forEach(part => {
    const match = part.match(/^\[(\d+)\]$/);
    const source = match && result.sources[Number(match[1]) - 1];
    if (source) {
      const button = element('button', part, 'citation-link');
      button.setAttribute('aria-label', `Open source ${match[1]}: ${source.path}`);
      button.addEventListener('click', () => openSource(source).catch(e => toast(e.message)));
      $('answer-text').append(button);
    } else $('answer-text').append(document.createTextNode(part));
  });
  $('sources').replaceChildren();
  result.sources.forEach(source => {
    const button = element('button', undefined, 'source-card');
    button.append(element('strong', `[${source.citation}] ${source.path}`));
    button.append(element('small', `L${source.start_line}–${source.end_line}  ·  BM25 ${source.bm25}${source.similarity !== null ? `  ·  cosine ${source.similarity}` : ''}${source.symbol ? `  ·  ${source.symbol}` : ''}`));
    button.addEventListener('click', () => openSource(source).catch(e => toast(e.message)));
    $('sources').append(button);
  });
  closeSource();
}
function fillCode(target, content, start = 0, end = 0) {
  target.replaceChildren();
  content.split('\n').forEach((text, i) => {
    const line = element('span', undefined, 'code-line');
    line.classList.toggle('highlight', i + 1 >= start && i + 1 <= end);
    line.append(element('span', String(i + 1), 'line-number'), document.createTextNode(text));
    target.append(line);
  });
  const first = target.querySelector('.highlight');
  target.scrollTop = first ? first.offsetTop - target.offsetTop - 50 : 0;
}
async function openSource(source) {
  if (!state.repo) return;
  const request = ++state.sourceRequest;
  const repoId = state.repo.id;
  const file = await api(`/api/repos/${repoId}/source?path=${encodeURIComponent(source.path)}`);
  if (state.repo?.id !== repoId || request !== state.sourceRequest) return;
  $('source-empty').hidden = true; $('source-view').hidden = false;
  $('source-path').textContent = file.path;
  fillCode($('source-code'), file.content, source.start_line, source.end_line);
  if (window.innerWidth < 1150) $('source-view').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}
function closeSource() { state.sourceRequest++; $('source-empty').hidden = false; $('source-view').hidden = true; }
async function askQuestion(event) {
  event.preventDefault();
  if (state.busy) return;
  if (!state.repo) { $('connect-dialog').showModal(); return; }
  if (!state.ready) { toast('Repository context is still loading. Please try again in a moment.'); return; }
  const question = $('question').value.trim();
  if (question.length < 2) { toast('Enter a question with at least two characters.'); return; }
  setBusy(true);
  try {
    const id = state.repo.id;
    const result = await api(`/api/repos/${id}/ask`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }) });
    if (state.repo?.id !== id) return;
    renderAnswer(result); $('question').value = '';
    const history = await api(`/api/repos/${id}/history`);
    if (state.repo?.id === id) renderHistory(history);
  } catch (e) { toast(e.message); }
  finally { setBusy(false); }
}
function renderFiles() {
  $('file-list').replaceChildren();
  const filtered = state.files.filter(file => file.path.toLowerCase().includes($('file-filter').value.toLowerCase()));
  if (!filtered.length) $('file-list').append(element('p', state.repo ? 'No files match this filter.' : 'Connect a repository first.', 'empty'));
  filtered.forEach(file => {
    const button = element('button', file.path, file.path === state.selectedFile ? 'selected' : '');
    button.addEventListener('click', async () => {
      try {
        const repoId = state.repo.id;
        state.selectedFile = file.path; renderFiles();
        const source = await api(`/api/repos/${repoId}/source?path=${encodeURIComponent(file.path)}`);
        if (state.repo?.id !== repoId || state.selectedFile !== file.path) return;
        $('explorer-path').textContent = source.path; fillCode($('explorer-content'), source.content);
      } catch (e) { toast(e.message); }
    });
    $('file-list').append(button);
  });
}
function svgNode(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
  return node;
}
function renderGraph(focus) {
  $('graph-canvas').replaceChildren(); $('graph-details').replaceChildren();
  if (!state.graph) { $('graph-focus').replaceChildren(); $('graph-scope').textContent = ''; $('graph-canvas').append(element('p', 'Connect a repository to explore its dependencies.', 'empty')); return; }
  const { nodes, edges, scope } = state.graph;
  if (!focus) focus = edges[0]?.source || nodes[0];
  $('graph-focus').replaceChildren(...nodes.map(path => { const o = element('option', path); o.value = path; return o; }));
  $('graph-focus').value = focus; $('graph-scope').textContent = scope;
  const imports = [...new Set(edges.filter(e => e.source === focus).map(e => e.target))];
  const dependents = [...new Set(edges.filter(e => e.target === focus).map(e => e.source))];
  const svg = svgNode('svg', { viewBox: '0 0 900 360', role: 'img', 'aria-label': `Dependencies of ${focus}. Left: importers; right: imported modules.` });
  const left = dependents.slice(0, 6), right = imports.slice(0, 6);
  function y(index, total) { return 180 + (index - (total - 1) / 2) * 52; }
  left.forEach((_, i) => svg.append(svgNode('line', { x1: 255, y1: y(i, left.length), x2: 335, y2: 180 })));
  right.forEach((_, i) => svg.append(svgNode('line', { x1: 565, y1: 180, x2: 645, y2: y(i, right.length) })));
  function addNode(path, x, yPos, focused) {
    const group = svgNode('g', { class: focused ? 'focus' : '', tabindex: '0', role: 'button', 'aria-label': `Focus ${path}` });
    group.append(svgNode('rect', { x, y: yPos - 18, width: 230, height: 36 }));
    const text = svgNode('text', { x: x + 12, y: yPos + 4 }); text.textContent = path.length > 29 ? '…' + path.slice(-28) : path;
    const title = svgNode('title', {}); title.textContent = path; group.append(text, title);
    group.addEventListener('click', () => renderGraph(path));
    group.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); renderGraph(path); } });
    svg.append(group);
  }
  addNode(focus, 335, 180, true);
  left.forEach((path, i) => addNode(path, 25, y(i, left.length), false));
  right.forEach((path, i) => addNode(path, 645, y(i, right.length), false));
  $('graph-canvas').append(svg);
  [['Imported by', dependents], ['Imports', imports]].forEach(([title, paths]) => {
    const block = element('div'); block.append(element('h3', `${title} · ${paths.length}`));
    if (!paths.length) block.append(element('p', 'No resolved local imports.'));
    paths.forEach(path => { const button = element('button', path + ' ↗'); button.addEventListener('click', () => renderGraph(path)); block.append(button); });
    $('graph-details').append(block);
  });
}
async function loadEvaluation() {
  const result = await api('/api/evaluation');
  const box = $('evaluation-content'); box.replaceChildren();
  if (result.status === 'not-run') { box.append(element('p', result.message, 'notice')); return; }
  box.append(element('p', result.scope, 'notice'));
  const cards = element('div', undefined, 'eval-grid');
  [['Hit rate @ 5', `${Math.round(result.hit_rate_at_5 * 100)}%`], ['Mean reciprocal rank', result.mrr.toFixed(3)], ['Benchmark questions', String(result.questions)]].forEach(([label, value]) => {
    const card = element('div', undefined, 'eval-card'); card.append(element('span', label), element('strong', value)); cards.append(card);
  });
  box.append(cards, element('p', `Mode: ${result.mode} · ${result.chunks} chunks · ${result.generated_at}`, 'subtle'));
  const table = element('table'); const header = element('tr'); ['QUESTION', 'EXPECTED FILE', 'RANK'].forEach(t => header.append(element('th', t)));
  const thead = element('thead'); thead.append(header); table.append(thead); const tbody = element('tbody');
  result.results.forEach(r => { const tr = element('tr'); tr.append(element('td', r.question), element('td', r.expected), element('td', r.rank ? String(r.rank) : 'Miss', r.rank ? 'pass' : 'fail')); tbody.append(tr); });
  table.append(tbody); box.append(table);
}
async function importRepo(action) {
  if (state.busy) return;
  setBusy(true, 'Reading source, building chunks, and indexing. Large repositories may take a few minutes…');
  try {
    const repo = await action();
    await refreshRepos(repo.id); showTab('ask'); $('connect-dialog').close();
    toast(`Indexed ${repo.file_count} files and ${repo.chunk_count} chunks. ${repo.skipped} unsupported or excluded files skipped.`);
  } catch (e) { toast(e.message); }
  finally { setBusy(false); $('zip-file').value = ''; }
}
function exportAnswer() {
  if (!state.result) return;
  const r = state.result;
  const text = `# ${r.question}\n\nRepository: ${state.repo.name}\nSnapshot: ${state.repo.revision || 'uploaded ZIP'}\nMode: ${r.mode}\n\n${r.answer}\n\n## Sources\n\n` + r.sources.map(s => `- [${s.citation}] ${s.path}:${s.start_line}-${s.end_line}${s.url ? ` — ${s.url}` : ''}`).join('\n');
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }));
  const a = element('a'); a.href = url; a.download = 'repoatlas-investigation.md'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.querySelectorAll('.tab').forEach(tab => tab.addEventListener('click', () => showTab(tab.dataset.tab)));
document.querySelectorAll('[data-question]').forEach(button => button.addEventListener('click', () => { $('question').value = button.dataset.question; $('question').focus(); }));
$('add-repo').addEventListener('click', () => $('connect-dialog').showModal());
$('close-dialog').addEventListener('click', () => $('connect-dialog').close());
$('close-source').addEventListener('click', closeSource);
$('ask-form').addEventListener('submit', askQuestion);
$('question').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('ask-form').requestSubmit(); } });
$('file-filter').addEventListener('input', renderFiles);
$('graph-focus').addEventListener('change', e => renderGraph(e.target.value));
$('export-answer').addEventListener('click', exportAnswer);
$('demo-button').addEventListener('click', () => importRepo(() => api('/api/repos/demo', { method: 'POST' })));
$('connect-form').addEventListener('submit', e => {
  e.preventDefault();
  if (!$('github-url').value.trim()) { toast('Enter a public GitHub URL or choose a ZIP file.'); return; }
  importRepo(() => api('/api/repos/github', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: $('github-url').value.trim(), branch: $('github-branch').value.trim() }) }));
});
$('zip-file').addEventListener('change', e => {
  const file = e.target.files[0]; if (!file) return;
  if (file.size > 20 * 1024 * 1024) { toast('Choose a ZIP smaller than 20 MB.'); e.target.value = ''; return; }
  importRepo(() => api(`/api/repos/upload?name=${encodeURIComponent(file.name.replace(/\.zip$/i, ''))}`, { method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file }));
});
$('delete-repo').addEventListener('click', async () => {
  if (!state.repo || !confirm(`Delete the indexed snapshot of ${state.repo.name} and its question history? The original repository will not be changed.`)) return;
  setBusy(true);
  try { await api(`/api/repos/${state.repo.id}`, { method: 'DELETE' }); await refreshRepos(); toast('Repository snapshot deleted.'); }
  catch (e) { toast(e.message); }
  finally { setBusy(false); }
});
(async () => {
  try {
    const health = await api('/api/health'); state.generation = health.generation; state.deployment = health.deployment;
    if (health.deployment === 'demo') {
      $('add-repo').hidden = true;
      document.querySelector('.local-badge').textContent = 'PUBLIC SAMPLE DEMO';
      $('mode-label').textContent = 'Sample evidence demo';
      $('privacy-note').textContent = 'Public demo uses the bundled fictional codebase. Run locally to import your own repository and enable AI generation.';
    } else {
      $('mode-label').textContent = health.generation === 'openai' ? 'AI generation enabled' : 'Evidence-only mode';
      $('privacy-note').textContent = health.generation === 'openai'
      ? 'AI mode is enabled. Indexed source is sent to OpenAI for embeddings; questions and retrieved evidence are sent for answers. Common secret files are excluded; review your archive before uploading.'
      : 'Offline evidence mode: source stays on this server. Hidden files, dependency folders, and common credential files are excluded. Enable AI generation in the server configuration.';
    }
    await refreshRepos();
  } catch (e) { $('mode-label').textContent = 'Connection unavailable'; toast(e.message); }
})();
