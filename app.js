/* static/app.js - UI logic. Each section owns one concern:
   1) Utilities  2) Progress + toasts  3) Slide-over layers  4) State and loading  5) Quick Start
   6) Filters and ordering  7) Cards and status  8) Application Pack  9) Quick Compare  10) CV Studio
   11) Sync  12) AI Copilot. No emojis anywhere. Nothing is ever hidden from the student. */

/* ===== 1) Utilities ===== */
const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(url, body) {
  const r = await fetch(url, body !== undefined ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)} : undefined);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Something went wrong. Please try again.');
  return r.json();
}
const copy = (t, btn) => navigator.clipboard.writeText(t).then(() => { const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => btn.textContent = o, 1200); });
const fmtDate = (iso) => new Date(iso).toLocaleString([], {dateStyle:'medium', timeStyle:'short'});
const fmtEvery = (sec) => sec % 3600 === 0 ? `${sec / 3600}h` : sec >= 3600 ? `${(sec / 3600).toFixed(1)}h` : `${Math.round(sec / 60)}m`;

/* ===== 2) Progress bar + toasts ===== */
const PROG = {n:0, v:0, timer:null};
function setProg() {
  const v = Math.min(100, PROG.v);
  $('#progressFill').style.width = v + '%'; $('#busyFill').style.width = v + '%'; $('#busyPct').textContent = Math.round(v) + '%';
}
function progStart(text) {
  PROG.n++; $('#busyText').textContent = text;
  $('#progress').classList.add('on'); $('#busy').classList.add('on');
  if (PROG.n === 1) {
    PROG.v = 6; setProg();
    PROG.timer = setInterval(() => { PROG.v += (92 - PROG.v) * 0.07; setProg(); }, 200);   // eases toward 92% until the job finishes
  }
}
function progEnd() {
  PROG.n = Math.max(0, PROG.n - 1);
  if (PROG.n) return;
  clearInterval(PROG.timer); PROG.v = 100; setProg();
  setTimeout(() => {
    if (PROG.n) return;
    $('#progress').classList.remove('on'); $('#busy').classList.remove('on');
    setTimeout(() => { if (!PROG.n) { PROG.v = 0; setProg(); } }, 400);
  }, 550);
}
async function busy(text, job) {
  progStart(text);
  try { return await job(); } finally { progEnd(); }
}
function toast(text, kind = '') {
  const t = document.createElement('div'); t.className = 'toast ' + kind; t.textContent = text; $('#toasts').append(t);
  setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 320); }, 5200);
}

/* ===== 3) Slide-over layers (drawers and modal) ===== */
let OPEN = null, LAST_FOCUS = null;
function openModal(id) {
  if (OPEN && OPEN !== id) closeModal(OPEN, true);
  const el = $('#' + id);
  LAST_FOCUS = LAST_FOCUS || document.activeElement;
  el.removeAttribute('inert'); el.setAttribute('aria-hidden', 'false');
  requestAnimationFrame(() => el.classList.add('open'));
  $('#scrim').classList.add('show'); document.body.classList.add('lock'); OPEN = id;
  setTimeout(() => el.querySelector('[data-autofocus]')?.focus({preventScroll:true}), 350);
}
function closeModal(id, switching = false) {
  const el = $('#' + id);
  el.classList.remove('open'); el.setAttribute('inert', ''); el.setAttribute('aria-hidden', 'true');
  if (OPEN === id) OPEN = null;
  if (!switching) {
    $('#scrim').classList.remove('show'); document.body.classList.remove('lock');
    LAST_FOCUS?.focus?.({preventScroll:true}); LAST_FOCUS = null;
  }
}
document.querySelectorAll('[data-close]').forEach(b => b.onclick = () => closeModal(b.dataset.close));
$('#scrim').onclick = () => OPEN && closeModal(OPEN);
document.addEventListener('keydown', e => { if (e.key === 'Escape' && OPEN) closeModal(OPEN); });

/* ===== 4) State and loading ===== */
const PAY = { paid_to_student:['Paid Stipend','paid'], free:['Free','free'], student_pays_fee:['Fee Required','fee'], unspecified:['Unspecified',''] };
const RANK = { 'In Your Zone':0, 'Adjacent Match':1, 'General Explore':2 };
const BADGE_CLASS = { 'In Your Zone':'zone', 'Adjacent Match':'adj', 'General Explore':'' };
let OPPS = [], FILTER = 'all', FOCUS = null, HISTORY = [], FIELDS = [];
let PREFS = JSON.parse(localStorage.getItem('prefs') || '{"field":"","mode":"","pay":""}');
let COMPARE = new Set();

async function refresh(animate = true) {
  const st = await api('/api/status');
  FIELDS = st.fields;
  const syncEl = $('#syncBtn');
  if (syncEl) syncEl.hidden = true;
  $('#aiState').innerHTML = `<i class="dot ${st.llm_available ? 'on' : 'fb'}"></i><span>AI Engine: ${st.llm_available ? 'Active' : 'Rule Fallback'}</span>`;
  const sc = st.scout, via = sc.search_api ? 'Search API' : 'source feeds';
  $('#scoutState').innerHTML = sc.enabled
    ? `<i class="dot ${sc.failures ? 'fb' : 'on'}"></i><span>Auto-search every ${fmtEvery(sc.interval_seconds)} via ${via}</span>`
    : `<i class="dot"></i><span>Auto-search off</span>`;
  $('#syncState').textContent = 'Last sync: ' + (st.last_sync ? fmtDate(st.last_sync) : 'never (sample data)') + (sc.enabled && sc.next_run ? ' | Next: ' + fmtDate(sc.next_run) : '');
  const p = st.profile;
  $('#profileState').textContent = p.full_name ? `Profile: ${p.full_name}${st.has_cv ? ', CV ready' : ', no CV yet'}` : (p.interests[0] ? `Quick start: ${p.interests[0]}. Add a CV any time, your field is kept.` : 'No profile yet. Pick a field below or build a CV.');
  $('#dlCv').hidden = !st.has_cv;
  if (!PREFS.field && p.interests[0]) PREFS.field = p.interests[0];
  OPPS = await api('/api/opportunities');
  render(animate);
}

/* ===== 5) Quick Start ===== */
function renderStart() {
  const make = (el, key, values) => {
    $(el).innerHTML = ['Any', ...values].map(v => `<button type="button" class="chip ${(PREFS[key] || 'Any') === v ? 'on' : ''}" data-v="${esc(v)}">${esc(v)}</button>`).join('');
    $(el).querySelectorAll('button').forEach(b => b.onclick = async () => {
      PREFS[key] = b.dataset.v === 'Any' ? '' : b.dataset.v;
      localStorage.setItem('prefs', JSON.stringify(PREFS));
      if (key === 'field') { await api('/api/quickstart', {field: PREFS.field}); await refresh(); } else render(true);
    });
  };
  make('#qField', 'field', FIELDS); make('#qMode', 'mode', ['Online', 'Offline', 'Hybrid']); make('#qPay', 'pay', ['Paid Stipend', 'Free']);
}

/* ===== 6) Filters and ordering (reorder only, never hide) ===== */
const FILTERS = [
  ['all','All', () => true], ['paid','Paid Stipend', o => o.classification.financial === 'paid_to_student'],
  ['free','Free', o => o.classification.financial === 'free'], ['fee','Fee Required', o => o.classification.financial === 'student_pays_fee'],
  ['online','Online', o => o.classification.mode === 'Online'], ['offline','Offline', o => o.classification.mode === 'Offline'],
  ['hybrid','Hybrid', o => o.classification.mode === 'Hybrid'], ['zone','In Your Zone', o => o.proximity.badge === 'In Your Zone'],
  ['adj','Adjacent Match', o => o.proximity.badge === 'Adjacent Match'],
];
function prefScore(o) {
  let s = 0;
  if (PREFS.mode && o.classification.mode === PREFS.mode) s -= 4;
  if (PREFS.pay && PAY[o.classification.financial][0] === PREFS.pay) s -= 4;
  return s + RANK[o.proximity.badge];
}
const STAT_ICONS = {
  all:'<path d="M4 8h16v11H4zM9 8V6a1 1 0 011-1h4a1 1 0 011 1v2M4 13h16"/>',
  paid:'<circle cx="12" cy="12" r="8"/><path d="M12 8v8M9.5 10.2c0-1 1-1.7 2.5-1.7s2.5.7 2.5 1.7-1 1.5-2.5 1.8-2.5.8-2.5 1.8 1 1.7 2.5 1.7 2.5-.7 2.5-1.7"/>',
  zone:'<path d="M12 21s7-5.6 7-11a7 7 0 10-14 0c0 5.4 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>',
};
function renderStats() {
  const paid = OPPS.filter(FILTERS[1][2]).length, zone = OPPS.filter(FILTERS[7][2]).length;
  const items = [['all', OPPS.length, 'Opportunities loaded', '37 99 235'], ['paid', paid, 'Paid stipend', '16 185 129'], ['zone', zone, 'In your zone', '124 58 237']];
  $('#stats').innerHTML = items.map(([k, n, l, c], i) => `<div class="stat" style="--i:${i};--c:${c}"><span class="stat-ico"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${STAT_ICONS[k]}</svg></span><div><b>${n}</b><span>${l}</span></div></div>`).join('');
}
function render(animate = false) {
  renderStart(); renderStats();
  $('#filters').innerHTML = FILTERS.map(([k, l]) => `<button type="button" class="chip ${k === FILTER ? 'on' : ''}" data-k="${k}">${l}</button>`).join('');
  $('#filters').querySelectorAll('button').forEach(b => b.onclick = () => { FILTER = b.dataset.k; render(true); });
  const fn = FILTERS.find(f => f[0] === FILTER)[2];
  const list = OPPS.filter(fn).sort((a, b) => prefScore(a) - prefScore(b));
  $('#count').textContent = `Showing ${list.length} of ${OPPS.length} opportunities`;
  $('#grid').innerHTML = list.length ? list.map((o, i) => card(o, i, animate)).join('') : `<div class="empty"><svg width="96" height="96" viewBox="0 0 96 96" fill="none" aria-hidden="true"><circle cx="42" cy="42" r="22" stroke="#7C3AED" stroke-width="5"/><path d="M58 58l20 20" stroke="#2563EB" stroke-width="6" stroke-linecap="round"/><path d="M34 42h16" stroke="#F97316" stroke-width="5" stroke-linecap="round"/></svg>No opportunities match this filter. Try another one.</div>`;
  updateCmpBar();
}

/* ===== 7) Cards, category visuals and status ===== */
const G = (p) => `<svg width="22" height="22" viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const CATS = [   // order matters: first match wins. rgb values are dark enough for readable labels.
  {name:'Cyber Security', rgb:'67 56 202', re:/cyber|security|infosec|\bsoc\b|penetration|network/i, svg:G('<path d="M14 4l8 3v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V7l8-3z"/><path d="M10.5 14l2.5 2.5 4.5-5"/>')},
  {name:'Software & Web', rgb:'37 99 235', re:/software|\bweb\b|front-?end|back-?end|full.?stack|developer|react|python|java\b|javascript|devops|mobile|\bapi\b|programming/i, svg:G('<path d="M9 8l-5 6 5 6M19 8l5 6-5 6M16 6l-4 16"/>')},
  {name:'Data & AI', rgb:'124 58 237', re:/\bdata\b|analytics|analyst|machine learning|\bml\b|\bai\b|statistic|business intelligence|\bsql\b/i, svg:G('<path d="M5 22V13M11 22V7M17 22V16M23 22V10"/>')},
  {name:'Design & UX', rgb:'162 28 175', re:/design|\bux\b|\bui\b|figma|graphic|brand/i, svg:G('<circle cx="11" cy="11" r="6"/><rect x="12" y="12" width="11" height="11" rx="2"/>')},
  {name:'Marketing & Content', rgb:'194 65 12', re:/marketing|content|\bseo\b|social media|copywrit|growth|campaign/i, svg:G('<path d="M5 12v4h4l9 5V7L9 12H5z"/><path d="M21 11a4 4 0 010 6"/>')},
  {name:'Engineering', rgb:'180 83 9', re:/mechanical|industrial|electrical|civil|manufactur|autocad|hardware|engineering/i, svg:G('<circle cx="14" cy="14" r="4"/><path d="M14 3v4M14 21v4M3 14h4M21 14h4M6.2 6.2L9 9M19 19l2.8 2.8M21.8 6.2L19 9M9 19l-2.8 2.8"/>')},
  {name:'Business & Finance', rgb:'14 116 144', re:/finance|account|audit|\bhr\b|human resources|recruit|operations|business|sales|bookkeep/i, svg:G('<rect x="4" y="9" width="20" height="14" rx="3"/><path d="M10 9V7a2 2 0 012-2h4a2 2 0 012 2v2M4 15h20"/>')},
];
const CAT_GENERAL = {name:'Explore', rgb:'71 85 105', svg:G('<circle cx="14" cy="14" r="9"/><path d="M18.5 9.5l-2.5 6.5-6.5 2.5 2.5-6.5z"/>')};
const catOf = (o) => CATS.find(c => c.re.test(o.title)) || CATS.find(c => c.re.test(o.title + ' ' + o.description)) || CAT_GENERAL;
const DECOS = [   // three geometric header decorations, alternated for variety
  '<circle cx="78" cy="22" r="26" fill="currentColor" opacity=".10"/><circle cx="108" cy="58" r="14" fill="none" stroke="currentColor" stroke-width="2" opacity=".35"/><rect x="46" y="46" width="14" height="14" rx="3" fill="currentColor" opacity=".18" transform="rotate(20 53 53)"/>',
  '<path d="M60 70 90 14l30 56z" fill="currentColor" opacity=".10"/><circle cx="52" cy="26" r="6" fill="currentColor" opacity=".25"/><circle cx="112" cy="26" r="16" fill="none" stroke="currentColor" stroke-width="2" opacity=".3"/>',
  '<rect x="64" y="-8" width="48" height="48" rx="14" fill="currentColor" opacity=".10" transform="rotate(18 88 16)"/><circle cx="56" cy="56" r="9" fill="currentColor" opacity=".2"/><path d="M96 56h26M96 64h16" stroke="currentColor" stroke-width="3" stroke-linecap="round" opacity=".3"/>',
];
function card(o, i, animate) {
  const c = o.classification, [pl, pc] = PAY[c.financial], cat = catOf(o), bc = BADGE_CLASS[o.proximity.badge];
  const mode = c.mode + (c.place ? ' - ' + c.place : '');
  const seg = ['Saved', 'Prepared', 'Applied'].map(s => `<button type="button" data-st="${s}" data-id="${esc(o.id)}" class="${o.status === s ? 'on' : ''}" aria-pressed="${o.status === s}">${s}</button>`).join('');
  return `<article class="card ${animate ? 'in' : ''}" style="--cat-rgb:${cat.rgb};--i:${Math.min(i, 14)}" data-id="${esc(o.id)}">
    <div class="card-top"><span class="ico">${cat.svg}</span><span class="cat-name">${cat.name}</span>
      <svg class="deco" viewBox="0 0 130 70" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">${DECOS[i % 3]}</svg></div>
    <div class="card-body">
      <div><h3>${esc(o.title)}</h3><p class="company">${esc(o.company)}</p><p class="snippet">${esc(o.description)}</p></div>
      <div class="tags"><span class="tag ${pc}">${pl}</span><span class="tag">${esc(mode)}</span><span class="tag ${bc}">${o.proximity.badge}</span></div>
      <p class="fit ${bc}">${esc(o.proximity.message)}</p>
      <div class="actions">
        <button type="button" class="btn sm" data-act="pack" data-id="${esc(o.id)}">Prepare Pack</button>
        <button type="button" class="btn ghost sm" data-act="ask" data-id="${esc(o.id)}">Ask Copilot</button>
        <span class="seg" role="group" aria-label="Status">${seg}</span>
        <label class="cmp"><input type="checkbox" data-cmp="${esc(o.id)}" ${COMPARE.has(o.id) ? 'checked' : ''}>Compare</label>
      </div></div></article>`;
}
function patchCard(id) {            // update one card in place so the others do not re-animate
  const el = document.querySelector(`.card[data-id="${CSS.escape(id)}"]`), o = OPPS.find(x => x.id === id);
  if (el && o) el.outerHTML = card(o, [...document.querySelectorAll('.card')].indexOf(el), false);
}
$('#grid').addEventListener('click', async (e) => {
  const act = e.target.closest('[data-act]'), st = e.target.closest('[data-st]');
  if (act) return ACTIONS[act.dataset.act](act.dataset.id);
  if (st) {
    const o = OPPS.find(x => x.id === st.dataset.id), next = o.status === st.dataset.st ? null : st.dataset.st;   // same button again clears the status
    try { await api('/api/track', {opportunity_id: o.id, status: next}); o.status = next; patchCard(o.id); } catch (err) { toast(err.message, 'err'); }
  }
});
$('#grid').addEventListener('change', (e) => {
  const b = e.target.closest('[data-cmp]'); if (!b) return;
  if (b.checked && COMPARE.size >= 3) { b.checked = false; toast('You can compare up to 3 opportunities.', 'warn'); return; }
  b.checked ? COMPARE.add(b.dataset.cmp) : COMPARE.delete(b.dataset.cmp); updateCmpBar();
});
const ACTIONS = {
  ask(id) { setFocus(id); openModal('chat'); },
  async pack(id) { /* ===== 8) Application Pack ===== */
    openModal('appModal'); $('#appBody').innerHTML = '<div class="block"><p class="mute">Preparing your pack...</p></div>';
    try {
      const r = await busy('AI is tailoring your summary and cover letter', () => api('/api/application', {opportunity_id: id}));
      const a = r.application, p = r.prep;
      const fields = Object.entries(p.copy_fields).map(([k, v]) => `<div class="row"><span class="mute">${esc(k)}</span><span>${esc(v)} <button type="button" class="btn ghost sm" data-val="${esc(v)}">Copy</button></span></div>`).join('') || '<p class="mute">Build or upload a CV to fill these in.</p>';
      $('#appBody').innerHTML = `
        <div class="block" style="--i:0"><h4>Tailored Summary <button type="button" class="btn ghost sm" data-copy="#t1">Copy</button></h4><textarea id="t1" rows="3" readonly>${esc(p.tailored_summary)}</textarea></div>
        <div class="block" style="--i:1"><h4><span>Cover Letter ${a.used_llm ? '' : '<span class="mute small">Template (AI offline)</span>'}</span> <button type="button" class="btn ghost sm" data-copy="#t2">Copy</button></h4><textarea id="t2" rows="9" readonly>${esc(p.cover_letter)}</textarea></div>
        <div class="block" style="--i:2"><h4>Details to copy</h4>${fields}</div>
        ${p.cv_path ? '<a class="btn ghost" href="/api/cv/download">Download CV (PDF)</a>' : ''}
        <ol class="steps">${p.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>
        <label class="review"><input type="checkbox" id="rev"> <span>I reviewed everything and will submit it myself.</span></label>
        <a id="openApp" class="btn" aria-disabled="true" target="_blank" rel="noopener">Open application page</a>
        ${p.url ? '' : '<p class="mute">This listing has no direct application link. Search for the employer on its website.</p>'}`;
      const link = $('#openApp');
      $('#rev').onchange = e => {          // mandatory human review: the link only exists once the box is checked
        if (e.target.checked && p.url) { link.href = p.url; link.setAttribute('aria-disabled', 'false'); } else { link.removeAttribute('href'); link.setAttribute('aria-disabled', 'true'); }
      };
      document.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => copy($(b.dataset.copy).value, b));
      document.querySelectorAll('[data-val]').forEach(b => b.onclick = () => copy(b.dataset.val, b));
      const o = OPPS.find(x => x.id === id); o.status = r.status; patchCard(id);
    } catch (e) { $('#appBody').innerHTML = `<div class="block">${esc(e.message)}</div>`; }
  },
};

/* ===== 9) Quick Compare ===== */
function updateCmpBar() {
  $('#cmpBar').hidden = COMPARE.size === 0;
  $('#cmpCount').textContent = `${COMPARE.size} selected (pick 2 to 3)`;
  $('#cmpGo').disabled = COMPARE.size < 2;
}
$('#cmpClear').onclick = () => { COMPARE.clear(); document.querySelectorAll('[data-cmp]').forEach(b => b.checked = false); updateCmpBar(); };
$('#cmpGo').onclick = async () => {
  try {
    const {rows} = await api('/api/compare', {ids: [...COMPARE]});
    const line = (label, key) => `<tr><th>${label}</th>${rows.map(r => `<td>${esc(r[key])}</td>`).join('')}</tr>`;
    $('#cmpBody').innerHTML = `<table class="cmp-t"><tr><th></th>${rows.map(r => `<td><b>${esc(r.title)}</b><br><span class="mute">${esc(r.company)}</span></td>`).join('')}</tr>
      ${line('Pay', 'pay')}${line('Work mode', 'mode')}${line('City', 'city')}${line('Fit', 'fit')}${line('Key point', 'highlight')}</table>`;
    openModal('cmpModal');
  } catch (e) { toast(e.message, 'err'); }
};

/* ===== 10) CV Studio ===== */
const STEPS = ['Step 1 of 4: Basics', 'Step 2 of 4: Education', 'Step 3 of 4: Courses and projects', 'Step 4 of 4: Skills and languages'];
let step = 0;
function showStep() {
  document.querySelectorAll('[data-step]').forEach(d => d.hidden = +d.dataset.step !== step);
  $('#stepTitle').textContent = STEPS[step]; $('#prevBtn').style.visibility = step ? 'visible' : 'hidden';
  $('#nextBtn').textContent = step === 3 ? 'Generate CV (PDF)' : 'Next';
  document.querySelectorAll('#stepper i').forEach((b, i) => b.classList.toggle('done', i <= step));
}
const list = (s) => (s || '').split(',').map(x => x.trim()).filter(Boolean);
function collectCV() {
  const f = Object.fromEntries(new FormData($('#cvForm')));
  return { full_name:f.full_name, phone:f.phone, email:f.email, linkedin:f.linkedin, city:f.city, military_status:f.military_status || null, target_role:f.target_role,
    education:{university:f.university, city:f.edu_city, major:f.major, grad_year:f.grad_year},
    training:(f.training || '').split('\n').filter(l => l.trim()).map(l => { const [org, title, duration, description] = l.split('|').map(x => x.trim()); return {org:org || '', title:title || org || '', duration:duration || '', description:description || ''}; }),
    technical_skills:{Skills:list(f.tech)}, soft_skills:list(f.soft),
    languages:list(f.langs).map(x => { const [name, level] = x.split(':').map(y => y.trim()); return {name, level:level || ''}; }) };
}
$('#openCv').onclick = () => openModal('cvModal');
$('#prevBtn').onclick = () => { step--; showStep(); };
$('#nextBtn').onclick = async () => {
  if (step < 3) { if (step === 0 && !$('#cvForm [name=full_name]').value.trim()) return $('#cvResult').textContent = 'Enter your name first.'; step++; $('#cvResult').textContent = ''; return showStep(); }
  try {
    const r = await busy('Generating your CV', () => api('/api/cv/build', collectCV()));
    $('#cvResult').innerHTML = `<div class="result-ok"><b>Your CV is ready.</b><p class="mute">${esc(r.profile.summary)}</p><a class="btn" href="${r.download_url}">Download CV (PDF)</a></div>`;
    refresh(false);
  } catch (e) { $('#cvResult').textContent = e.message; }
};
$('#cvFile').onchange = async (e) => {
  const fd = new FormData(); fd.append('file', e.target.files[0]);
  const r = await busy('Reading your CV', () => fetch('/api/cv/upload', {method:'POST', body:fd}));
  if (!r.ok) toast((await r.json().catch(() => ({}))).detail || 'Could not read that file.', 'err'); else { toast('CV uploaded. Your matches were updated.', 'ok'); refresh(false); }
  e.target.value = '';
};

/* ===== 11) Sync (manual sync disabled; auto-scout runs every 24h in background) ===== */
if ($('#syncBtn')) {
  $('#syncBtn').hidden = true;
  $('#syncBtn').onclick = null;
}

/* ===== 12) AI Copilot (internship questions only; the server enforces the scope) ===== */
const addMsg = (cls, text) => { const d = document.createElement('div'); d.className = 'msg ' + cls; d.textContent = text; $('#msgs').append(d); $('#msgs').scrollTop = 1e9; return d; };
function setFocus(id) {
  FOCUS = id;
  const o = id && OPPS.find(x => x.id === id);
  $('#ctxRow').hidden = !o; $('#ctx').textContent = o ? o.title : '';
}
const SUGGESTIONS = ['Which are paid?', 'Best matches for me', 'Tailor my CV', 'Draft a cover letter'];
$('#suggest').innerHTML = SUGGESTIONS.map(s => `<button type="button" class="chip">${s}</button>`).join('');
$('#suggest').querySelectorAll('button').forEach(b => b.onclick = () => send(b.textContent));
async function send(text) {
  const m = (text || $('#chatIn').value).trim(); if (!m || $('#chatSend').disabled) return;
  $('#chatIn').value = ''; addMsg('me', m); $('#chatSend').disabled = true;
  const typing = addMsg('bot typing', ''); typing.innerHTML = '<i></i><i></i><i></i>';
  try {
    const r = await busy('AI Copilot is thinking', () => api('/api/chat', {message:m, history:HISTORY, opportunity_id:FOCUS}));
    typing.remove(); addMsg('bot' + (r.declined ? ' declined' : ''), r.reply);
    if (!r.declined) HISTORY.push({role:'user', content:m}, {role:'assistant', content:r.reply});    // declined turns never enter the context
  } catch (e) { typing.remove(); addMsg('bot', e.message); }
  finally { $('#chatSend').disabled = false; $('#chatIn').focus(); }
}
$('#chatToggle').onclick = () => openModal('chat');
$('#ctxClear').onclick = () => setFocus(null);
$('#chatSend').onclick = () => send(); $('#chatIn').onkeydown = e => { if (e.key === 'Enter') send(); };
addMsg('bot', 'Hi, I am AI Copilot. Ask me about the internships in your list, how well they fit you, how to tailor your CV, or how to write a cover letter.');

showStep();
$('#grid').innerHTML = Array.from({length: 6}, () => '<div class="skeleton"></div>').join('');
refresh();