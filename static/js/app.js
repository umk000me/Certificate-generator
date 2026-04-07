/**
 * AI-THON 1.0 · Certificate Generator v2 · Frontend
 * © UMK · 2026
 */

// ─── Shorthand helper ────────────────────────────
const $ = id => document.getElementById(id);
const show = id => $(id) && $(id).classList.remove('hidden');
const hide = id => $(id) && $(id).classList.add('hidden');
const sleep = ms => new Promise(r => setTimeout(r, ms));
function esc(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ─── Global state ────────────────────────────────
const STATE = {
  templateLoaded: false,
  participants:   [],
  xOffset: 0,
  yOffset: 0,
  generatedCount: 0,
  gmailConnected: false,
  gmailSender: ''
};

// ─── Batch config ────────────────────────────────
const BATCH_SIZE = 50;

function chunkArray(arr, size) {
  const chunks = [];
  for (let i = 0; i < arr.length; i += size) {
    chunks.push(arr.slice(i, i + size));
  }
  return chunks;
}

async function appendBatchResults(results, isSend, offset) {
  const logBody = $('log-body');
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    const globalIdx = offset + i;
    const isOk = r.status === 'done' || r.status === 'sent';

    const badge = $(`badge-${globalIdx}`);
    if (badge) {
      badge.textContent = isOk ? (isSend ? 'Sent ✓' : 'Done ✓') : 'Error ✗';
      badge.className = `badge ${isOk ? (isSend ? 'badge-sent' : 'badge-done') : 'badge-error'}`;
    }

    const row = document.createElement('div');
    row.className = `log-row ${isOk ? 'ok' : 'err'}`;
    row.innerHTML = `
      <span>${isOk ? '✅' : '❌'}</span>
      <span class="log-name">${esc(r.name)}</span>
      <span class="log-email">${esc(r.email || '—')}</span>
      <span class="log-msg">${isOk ? (isSend ? 'Sent' : 'Generated') : esc(r.error || 'Error')}</span>
    `;
    logBody.appendChild(row);
    logBody.scrollTop = logBody.scrollHeight;
  }
}

// ─── Init ────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  setupDropZone('tpl-zone',  'tpl-file',  uploadTemplate, ['png','jpg','jpeg','pdf']);
  setupDropZone('xlsx-zone', 'xlsx-file', uploadExcel,    ['xlsx','xls','csv']);

  $('tpl-file').addEventListener('change', e => {
    if (e.target.files[0]) uploadTemplate(e.target.files[0]);
  });
  $('xlsx-file').addEventListener('change', e => {
    if (e.target.files[0]) uploadExcel(e.target.files[0]);
  });

  // Sync offset sliders to send panel display
  $('x-offset').addEventListener('input', () => {
    STATE.xOffset = parseInt($('x-offset').value);
    $('send-xoff').textContent = STATE.xOffset;
  });
  $('y-offset').addEventListener('input', () => {
    STATE.yOffset = parseInt($('y-offset').value);
    $('send-yoff').textContent = STATE.yOffset;
  });

  // Check URL params (Gmail redirect)
  if (location.search.includes('gmail=connected')) {
    history.replaceState({}, '', '/');
    checkGmailStatus();
    switchPanelById('panel-gmail');
  } else {
    checkGmailStatus();
  }

  // Check if template already exists (bundled)
  fetch('/api/template-preview').then(r => {
    if (r.ok) {
      STATE.templateLoaded = true;
      showTemplateThumbnail();
      updateSummary();
    }
  }).catch(() => {});
});

// ─── Panel switching ─────────────────────────────
function switchPanel(btn) {
  document.querySelectorAll('.rail-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  const panelId = btn.dataset.panel;
  $(panelId).classList.add('active');

  // Refresh summary when entering Generate panel
  if (panelId === 'panel-send') updateSummary();
}

function switchPanelById(id) {
  const btn = document.querySelector(`[data-panel="${id}"]`);
  if (btn) switchPanel(btn);
}

// ─── Drag & Drop ─────────────────────────────────
function setupDropZone(zoneId, inputId, handler, exts) {
  const zone = $(zoneId);
  const input = $(inputId);

  zone.addEventListener('click', () => input.click());
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (!file) return;
    const ext = file.name.split('.').pop().toLowerCase();
    if (!exts.includes(ext)) {
      showStatus(zoneId.replace('zone','status'), `❌ Invalid file type. Use: ${exts.join(', ')}`, 'err');
      return;
    }
    handler(file);
  });
}

// ─── Template Upload ─────────────────────────────
async function uploadTemplate(file) {
  const fd = new FormData();
  fd.append('file', file);
  showStatus('tpl-status', '⏳ Uploading...', 'inf');
  try {
    const data = await postForm('/api/upload-template', fd);
    STATE.templateLoaded = true;
    showStatus('tpl-status', `✅ ${data.message}`, 'ok');
    showTemplateThumbnail();
    updateSummary();
  } catch (e) {
    showStatus('tpl-status', `❌ ${e.message}`, 'err');
  }
}

function showTemplateThumbnail() {
  const img = $('tpl-thumb');
  img.src = `/api/template-preview?t=${Date.now()}`;
  show('tpl-thumb-wrap');
}

// ─── Excel Upload ─────────────────────────────────
async function uploadExcel(file) {
  const fd = new FormData();
  fd.append('file', file);
  showStatus('xlsx-status', '⏳ Parsing...', 'inf');
  try {
    const data = await postForm('/api/upload-excel', fd);
    STATE.participants = data.participants;
    showStatus('xlsx-status', `✅ ${data.message}`, 'ok');
    renderTable(STATE.participants);
    $('rb-excel').textContent = data.count;
    show('rb-excel');
    updateSummary();
  } catch (e) {
    showStatus('xlsx-status', `❌ ${e.message}`, 'err');
  }
}

function renderTable(participants) {
  const tbody = $('ptable-body');
  tbody.innerHTML = '';
  participants.forEach((p, i) => {
    const tr = document.createElement('tr');
    tr.id = `tr-${i}`;
    tr.innerHTML = `
      <td style="color:var(--muted);font-size:11px">${i+1}</td>
      <td><strong>${esc(p.name)}</strong></td>
      <td style="color:var(--text2)">${esc(p.email || '—')}</td>
      <td><span class="badge badge-pending" id="badge-${i}">Pending</span></td>
    `;
    tbody.appendChild(tr);
  });
  $('ptable-count').textContent = `${participants.length} Participants Loaded`;
  show('table-wrap');
}

function clearExcel() {
  STATE.participants = [];
  hide('table-wrap');
  hide('xlsx-status');
  $('xlsx-file').value = '';
  hide('rb-excel');
  updateSummary();
}

// ─── Preview ──────────────────────────────────────
async function doPreview() {
  if (!STATE.templateLoaded) {
    alert('Upload a certificate template first (Template tab).');
    return;
  }
  const name = $('prev-name').value.trim() || 'Sample Name';

  show('prev-loader'); hide('prev-result');
  try {
    await postJSON('/api/preview', {
      name,
      x_offset: parseInt($('x-offset').value),
      y_offset: parseInt($('y-offset').value)
    });
    const img = $('prev-img');
    img.onload = () => { hide('prev-loader'); show('prev-result'); };
    img.src = `/api/preview-image?t=${Date.now()}`;
  } catch (e) {
    hide('prev-loader');
    alert('Preview error: ' + e.message);
  }
}

// ─── Generate All ─────────────────────────────────
async function doGenerateAll() {
  if (!checkReady()) return;

  // Clear old generated
  STATE.generatedCount = 0;
  updateSummary();

  const total = STATE.participants.length;
  const batches = chunkArray(STATE.participants, BATCH_SIZE);

  showProgress('Generating certificates...', 0, total);
  $('log-body').innerHTML = '';
  $('log-summary').textContent = '';
  show('log-wrap');

  const allResults = [];
  let processed = 0;

  for (let b = 0; b < batches.length; b++) {
    showProgress(`Generating batch ${b + 1}/${batches.length}...`, processed, total);
    try {
      const data = await postJSON('/api/generate-all', {
        participants: batches[b],
        x_offset: STATE.xOffset,
        y_offset: STATE.yOffset,
        clear: b === 0
      });
      allResults.push(...data.results);
      await appendBatchResults(data.results, false, processed);
      processed += batches[b].length;
      showProgress(`Generating batch ${b + 1}/${batches.length}...`, processed, total);
    } catch (e) {
      for (const p of batches[b]) {
        allResults.push({name: p.name, email: p.email || '', status: 'error', error: e.message});
      }
      await appendBatchResults(
        batches[b].map(p => ({name: p.name, email: p.email || '', status: 'error', error: e.message})),
        false, processed
      );
      processed += batches[b].length;
    }
  }

  const ok = allResults.filter(r => r.status === 'done').length;
  const err = allResults.filter(r => r.status !== 'done').length;
  STATE.generatedCount = ok;
  updateSummary();
  $('btn-zip').disabled = false;

  $('prog-fill').style.width = '100%';
  $('prog-label').textContent = '✅ Complete';
  $('prog-count').textContent = `${ok} / ${total}`;
  $('log-summary').textContent = `✅ ${ok} ok  ❌ ${err} errors`;
  $('log-summary').style.color = err > 0 ? 'var(--yellow)' : 'var(--green)';
}

// ─── Send via Gmail ───────────────────────────────
async function doSendGmail() {
  if (!checkReady()) return;
  if (!STATE.gmailConnected) {
    alert('Please connect your Gmail account first (Gmail tab).');
    switchPanelById('panel-gmail');
    return;
  }

  const noEmail = STATE.participants.filter(p => !p.email);
  if (noEmail.length === STATE.participants.length) {
    alert('No email addresses found in the participant list. Add an Email column to your Excel file.');
    return;
  }
  if (noEmail.length > 0) {
    if (!confirm(`${noEmail.length} participant(s) have no email and will be skipped. Continue?`)) return;
  }

  if (!confirm(`Send ${STATE.participants.length} certificate(s) via Gmail? This will send real emails.`)) return;

  const total = STATE.participants.length;
  const batches = chunkArray(STATE.participants, BATCH_SIZE);

  showProgress('Generating & sending...', 0, total);
  $('log-body').innerHTML = '';
  $('log-summary').textContent = '';
  show('log-wrap');

  const allResults = [];
  let processed = 0;

  for (let b = 0; b < batches.length; b++) {
    showProgress(`Sending batch ${b + 1}/${batches.length}...`, processed, total);
    try {
      const data = await postJSON('/api/send-gmail', {
        participants:  batches[b],
        sender_email:  STATE.gmailSender || '',
        x_offset:      STATE.xOffset,
        y_offset:      STATE.yOffset
      });
      allResults.push(...data.results);
      await appendBatchResults(data.results, true, processed);
      processed += batches[b].length;
      showProgress(`Sending batch ${b + 1}/${batches.length}...`, processed, total);
    } catch (e) {
      for (const p of batches[b]) {
        allResults.push({name: p.name, email: p.email || '', status: 'error', error: e.message});
      }
      await appendBatchResults(
        batches[b].map(p => ({name: p.name, email: p.email || '', status: 'error', error: e.message})),
        true, processed
      );
      processed += batches[b].length;
    }
  }

  const ok = allResults.filter(r => r.status === 'sent').length;
  const err = allResults.filter(r => r.status !== 'sent').length;
  STATE.generatedCount = ok;
  updateSummary();
  $('btn-zip').disabled = false;

  $('prog-fill').style.width = '100%';
  $('prog-label').textContent = '✅ Complete';
  $('prog-count').textContent = `${ok} / ${total}`;
  $('log-summary').textContent = `✅ ${ok} ok  ❌ ${err} errors`;
  $('log-summary').style.color = err > 0 ? 'var(--yellow)' : 'var(--green)';
}

// ─── Download ZIP ─────────────────────────────────
function downloadZip() {
  window.location.href = '/api/download-zip';
}

// ─── Progress helpers ─────────────────────────────
function showProgress(label, done, total) {
  show('prog-wrap');
  const pct = total > 0 ? Math.round(done / total * 100) : 0;
  $('prog-fill').style.width = pct + '%';
  $('prog-label').textContent = label;
  $('prog-count').textContent = `${done} / ${total}`;
}
function hideProgress() { hide('prog-wrap'); }

async function renderResults(results, isSend) {
  const logBody = $('log-body');
  const logSummary = $('log-summary');
  logBody.innerHTML = '';
  show('log-wrap');

  let ok = 0, err = 0;
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    const isOk = r.status === 'done' || r.status === 'sent';

    // Update table badge
    const badge = $(`badge-${i}`);
    if (badge) {
      badge.textContent = isOk ? (isSend ? 'Sent ✓' : 'Done ✓') : 'Error ✗';
      badge.className = `badge ${isOk ? (isSend ? 'badge-sent' : 'badge-done') : 'badge-error'}`;
    }

    // Log row
    const row = document.createElement('div');
    row.className = `log-row ${isOk ? 'ok' : 'err'}`;
    row.innerHTML = `
      <span>${isOk ? '✅' : '❌'}</span>
      <span class="log-name">${esc(r.name)}</span>
      <span class="log-email">${esc(r.email || '—')}</span>
      <span class="log-msg">${isOk ? (isSend ? 'Sent' : 'Generated') : esc(r.error || 'Error')}</span>
    `;
    logBody.appendChild(row);
    logBody.scrollTop = logBody.scrollHeight;

    isOk ? ok++ : err++;
    showProgress(isSend ? 'Sending...' : 'Generating...', i + 1, results.length);
    if (results.length > 5) await sleep(60);
  }

  $('prog-fill').style.width = '100%';
  $('prog-label').textContent = '✅ Complete';
  $('prog-count').textContent = `${ok} / ${results.length}`;
  logSummary.textContent = `✅ ${ok} ok  ❌ ${err} errors`;
  logSummary.style.color = err > 0 ? 'var(--yellow)' : 'var(--green)';
}

// ─── Summary update ───────────────────────────────
function updateSummary() {
  $('sum-template').textContent = STATE.templateLoaded ? '✅' : '❌';
  $('sum-participants').textContent = STATE.participants.length;
  $('sum-generated').textContent = STATE.generatedCount;
}

// ─── Gmail status check ───────────────────────────
async function checkGmailStatus() {
  try {
    const r = await fetch('/api/gmail-status');
    const d = await r.json();
    STATE.gmailConnected = d.connected;
    updateGmailUI(d.connected, d.message);
  } catch (e) {
    updateGmailUI(false, 'Cannot check Gmail status');
  }
}

function updateGmailUI(connected, msg) {
  const dot   = $('gmail-dot');
  const label = $('gmail-label');
  dot.className   = `gdot ${connected ? 'gdot-on' : 'gdot-off'}`;
  label.textContent = connected ? 'Gmail: Connected ✓' : 'Gmail: Not Connected';

  if (connected) {
    show('gmail-connected-view');
    hide('gmail-disconnected-view');
  } else {
    hide('gmail-connected-view');
    show('gmail-disconnected-view');
  }
}

function toggleGmailPanel() {
  switchPanelById('panel-gmail');
}

async function disconnectGmail() {
  if (!confirm('Disconnect Gmail?')) return;
  await fetch('/api/gmail-disconnect');
  STATE.gmailConnected = false;
  updateGmailUI(false, 'Disconnected');
}

// Auto-save gmail sender
document.addEventListener('DOMContentLoaded', () => {
  const si = $('gmail-sender');
  if (si) si.addEventListener('input', () => { STATE.gmailSender = si.value.trim(); });
});

// ─── Validity check ───────────────────────────────
function checkReady() {
  if (!STATE.templateLoaded) {
    alert('Please upload a certificate template first (Template tab).');
    switchPanelById('panel-template');
    return false;
  }
  if (!STATE.participants.length) {
    alert('Please upload an Excel/CSV file first (Excel tab).');
    switchPanelById('panel-excel');
    return false;
  }
  return true;
}

// ─── Status bar helper ────────────────────────────
function showStatus(id, msg, type) {
  const el = $(id);
  if (!el) return;
  el.textContent = msg;
  el.className = `status-bar ${type}`;
  el.classList.remove('hidden');
}

// ─── API helpers ──────────────────────────────────
async function postForm(url, formData) {
  const r = await fetch(url, { method: 'POST', body: formData });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || 'Request failed');
  return d;
}

async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || 'Request failed');
  return d;
}
