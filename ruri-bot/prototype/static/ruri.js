// Helpers shared by both screens. Every value from the server goes into the page via textContent.
const $ = id => document.getElementById(id);
function el(tag, text, cls) { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; }
function cell(tr, text, cls) { const td = el('td', text, cls); tr.appendChild(td); return td; }
function pill(status) { return el('span', status.replace(/_/g, ' '), 'pill ' + status); }
function chips(list) { const s = el('span'); (list || []).forEach(c => s.appendChild(el('span', c, 'chip'))); return s; }
// Readable errors, also when the answer is not JSON (the platform can refuse a large upload
// with its own page before the app runs).
const HTTP_TEXT = {
  413: 'These files are too large together (4 MB limit). Send fewer or smaller files.',
  429: 'The limit on live AI calls has been reached. Try again later, or use the sample documents.',
  503: 'Live AI calls are not available right now. Try again later, or use the sample documents.',
};
function errorText(status, j) {
  const d = j && j.detail;
  if (typeof d === 'string' && d) return d;
  if (d) return JSON.stringify(d);
  return HTTP_TEXT[status] || ('Something went wrong (HTTP ' + status + ').');
}
async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  let j = null; try { j = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error(errorText(r.status, j));
  return j;
}
// The acknowledgement every upload of one's own files carries (sample sets need none).
const ACK_TEXT = 'Tick "synthetic test documents only" before uploading.';
function addAck(fd, box) {
  if (!box.checked) { box.focus(); return false; }
  fd.append('synthetic_ack', '1');
  return true;
}
const LANG = { en:'English', tl:'Tagalog', ceb:'Cebuano', taglish:'Taglish', ilo:'Ilocano', hil:'Hiligaynon' };
function langName(code) { return LANG[code] || code; }
// Demo mode banner: says how documents are read on this server.
function statusBanner(onStatus) {
  const down = () => {
    const b = $('banner'); if (!b) return;
    b.hidden = false; b.className = 'offline';
    b.textContent = 'Could not reach the server. Check the connection, then reload.';
  };
  fetch('/status').then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(s => {
    const b = $('banner'); if (!b) return; b.hidden = false;
    if (s.mode === 'live') { b.className = ''; b.textContent = 'Live: documents are read by ' + s.model + '. Use synthetic documents only until compliance clears data handling.'; }
    else if (s.mode === 'offline') { b.className = 'offline'; b.textContent = 'Offline demo: answers come from sample sidecar files, not a model. Only synthetic samples work.'; }
    else { b.className = 'offline'; b.textContent = 'Offline: no API key, so documents are read from synthetic sidecar files and messages come from templates.'; }
    if (s.case_store === 'temporary') b.textContent += ' Demo storage: cases are kept only until this server restarts, and five synthetic cases are opened when it starts.';
    if (onStatus) onStatus(s);
  }).catch(down);
}
// Visibility-aware poller (reads only). Runs fn every ms while the tab is visible, never overlaps
// runs, doubles the wait after a failure (up to 60 s) and returns to ms after a success.
function watch(fn, ms) {
  let timer = null, running = false, stopped = false, wait = ms;
  const visible = () => document.visibilityState === 'visible';
  function schedule() { if (stopped) return; clearTimeout(timer); timer = setTimeout(tick, wait); }
  async function run() {
    if (running || stopped) return;
    running = true;
    try { await fn(); wait = ms; } catch (_) { wait = Math.min(wait * 2, 60000); }
    finally { running = false; }
  }
  async function tick() { if (visible()) await run(); schedule(); }
  function onVisible() { if (visible() && !stopped) { clearTimeout(timer); run().then(schedule); } }
  document.addEventListener('visibilitychange', onVisible);
  schedule();
  return {
    stop() { stopped = true; clearTimeout(timer); document.removeEventListener('visibilitychange', onVisible); },
    now() { return run(); },
  };
}
// In-page replacement for confirm(): resolves true on OK, false on Cancel, Escape or a backdrop click.
function ask(text, okLabel = 'OK', cancelLabel = 'Cancel') {
  let d = $('ruriAsk');
  if (!d) {
    d = el('dialog'); d.id = 'ruriAsk';
    d.appendChild(el('p', '', 'ask-text'));
    const row = el('div', null, 'ask-row');
    row.appendChild(el('button', '', 'ask-cancel'));
    row.appendChild(el('button', '', 'ask-ok'));
    d.appendChild(row);
    document.body.appendChild(d);
  }
  d.querySelector('.ask-text').textContent = text;
  const ok = d.querySelector('.ask-ok'), cancel = d.querySelector('.ask-cancel');
  ok.textContent = okLabel; cancel.textContent = cancelLabel;
  ok.type = 'button'; cancel.type = 'button';
  return new Promise(resolve => {
    const done = v => { d.onclose = null; d.onclick = null; ok.onclick = null; cancel.onclick = null; if (d.open) d.close(); resolve(v); };
    ok.onclick = () => done(true);
    cancel.onclick = () => done(false);
    d.oncancel = e => { e.preventDefault(); done(false); };
    d.onclick = e => { if (e.target === d) done(false); };
    d.showModal();
    cancel.focus();
  });
}
// One shared status line at the bottom of the page. notice(null) hides it.
function notice(text, kind = 'info', action) {
  let n = $('ruriNotice');
  if (!n) {
    n = el('div'); n.id = 'ruriNotice'; n.setAttribute('role', 'status'); n.setAttribute('aria-live', 'polite');
    n.hidden = true; document.body.appendChild(n);
  }
  n.textContent = '';
  if (text == null) { n.hidden = true; return; }
  n.className = kind === 'warn' ? 'warn' : 'info';
  n.appendChild(el('span', text));
  if (action && action.label) {
    const b = el('button', action.label); b.type = 'button';
    b.onclick = () => { n.hidden = true; if (action.onClick) action.onClick(); };
    n.appendChild(b);
  }
  n.hidden = false;
}
