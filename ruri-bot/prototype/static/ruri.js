// Helpers shared by both screens. Every value from the server goes into the page via textContent.
const $ = id => document.getElementById(id);
function el(tag, text, cls) { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; }
function cell(tr, text, cls) { const td = el('td', text, cls); tr.appendChild(td); return td; }
function pill(status) { return el('span', status.replace(/_/g, ' '), 'pill ' + status); }
function chips(list) { const s = el('span'); (list || []).forEach(c => s.appendChild(el('span', c, 'chip'))); return s; }
async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  let j = null; try { j = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error((j && (typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail))) || ('HTTP ' + r.status));
  return j;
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
    if (onStatus) onStatus(s);
  }).catch(() => {});
}
