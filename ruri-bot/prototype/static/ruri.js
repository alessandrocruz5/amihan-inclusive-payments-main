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
  fetch('/status').then(r => r.json()).then(s => {
    const b = $('banner'); if (!b) return; b.hidden = false;
    if (s.mode === 'live') { b.className = ''; b.textContent = 'Live: documents are read by ' + s.model + '. Use synthetic documents only until compliance clears data handling.'; }
    else if (s.mode === 'offline') { b.className = 'offline'; b.textContent = 'Offline demo: answers come from sample sidecar files, not a model. Only synthetic samples work.'; }
    else { b.className = 'offline'; b.textContent = 'Offline: no API key, so documents are read from synthetic sidecar files and messages come from templates.'; }
    if (s.case_store === 'temporary') b.textContent += ' Demo storage: cases are kept only until this server restarts, and five synthetic cases are opened when it starts.';
    if (onStatus) onStatus(s);
  }).catch(() => {});
}
