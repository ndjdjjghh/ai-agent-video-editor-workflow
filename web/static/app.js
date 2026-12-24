'use strict';
/* No secrets are in this file: the password is checked on the server, and the login cookie cannot be read here. */
const page = document.getElementById('page'), head = document.querySelector('header'), toastBox = document.getElementById('toast');
let limits = {}, timer = 0, view = 0, leave = null, sending = null;
const sound = new Audio();

// ------------------------------------------------------------ small helpers
function h(tag, props, ...kids) {              // text is always added as text, never as HTML
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== 'list') e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat(Infinity).filter(x => x !== null && x !== undefined && x !== false));
  return e;
}
class Failure extends Error { constructor(text, status, data) { super(text); this.status = status; this.data = data; } }
async function api(method, path, data, raw) {
  let r;
  try {
    r = await fetch('/api/' + path, { method, headers: { 'X-Editor': '1', ...(raw ? {} : { 'Content-Type': 'application/json' }) }, body: raw || (data ? JSON.stringify(data) : undefined) });
  } catch { throw new Failure('အင်တာနက် မရပါ။ ပြန်စမ်းပါ။', 0); }
  const d = await r.json().catch(() => ({}));
  if (r.ok) return d;
  if (r.status === 401 && path !== 'login') showLogin();
  throw new Failure(d.error || 'တစ်ခုခု မှားသွားပါတယ်။ ပြန်စမ်းပါ။', r.status, d);
}
let toastTimer;
function toast(text) { toastBox.textContent = text; toastBox.className = 'on'; clearTimeout(toastTimer); toastTimer = setTimeout(() => toastBox.className = '', 4000); }
const guarded = f => async e => { const b = e && e.currentTarget; if (b) b.disabled = true; try { await f(e); } catch (x) { toast(x.message); } finally { if (b) b.disabled = false; } };
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const mb = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : Math.max(.1, n / 1e6).toFixed(1) + ' MB';
const show = (...kids) => { clearTimeout(timer); view++; page.replaceChildren(...kids.flat(Infinity).filter(Boolean)); return view; };
const go = hash => { if (location.hash === hash) route(); else location.hash = hash; };

// ------------------------------------------------------------ login
function showLogin() {
  head.hidden = true; leave = null; sound.pause();
  const pw = h('input', { type: 'password', autocomplete: 'current-password', required: true, id: 'pw' });
  const msg = h('p', { className: 'danger', role: 'alert' }), b = h('button', { className: 'go big' }, 'ဝင်မယ်');
  show(h('form', { className: 'login', onsubmit: async e => {
    e.preventDefault(); b.disabled = true; msg.textContent = '';
    try { await api('POST', 'login', { password: pw.value }); pw.value = ''; route(); }
    catch (x) { msg.textContent = x.message; pw.select(); } finally { b.disabled = false; }
  } }, h('img', { src: '/icon.svg', width: 56, height: 56, alt: '' }), h('h1', {}, 'Video တည်းဖြတ်ခန်း'), h('label', { htmlFor: 'pw' }, 'Password'), pw, msg, b));
  pw.focus();
}
document.getElementById('logout').onclick = guarded(async () => { if (leave) await leave(); await api('POST', 'logout', {}); showLogin(); });

// ------------------------------------------------------------ home
const STATE = { uploading: 'တင်နေဆဲ', ready: 'ပုံစံရွေးရန်', queued: 'စောင့်နေ', analyzing: 'လုပ်နေ', review: 'စာတန်းစစ်ရန်', rendering: 'လုပ်နေ', done: 'ပြီးပြီ', failed: 'မအောင်မြင်' };
function picker(onfile) {
  const input = h('input', { type: 'file', accept: 'video/*,.mkv', onchange: () => { if (input.files[0]) onfile(input.files[0]); input.value = ''; } });
  const box = h('label', { className: 'drop' }, input, h('b', {}, 'Video ရွေးမယ်'), h('span', { className: 'soft' }, `${limits.max_minutes} မိနစ်၊ ${mb(limits.max_bytes)} အထိ`));
  box.ondragover = e => { e.preventDefault(); box.classList.add('over'); };
  box.ondragleave = () => box.classList.remove('over');
  box.ondrop = e => { e.preventDefault(); box.classList.remove('over'); if (e.dataTransfer.files[0]) onfile(e.dataTransfer.files[0]); };
  return box;
}
async function home() {
  const d = await api('GET', 'projects'); limits = d; head.hidden = false;
  show(h('h1', {}, 'Video အသစ် တည်းဖြတ်မယ်'), h('p', { className: 'soft' }, 'ရိုက်ထားတဲ့ video ကို ရွေးလိုက်ပါ။ ကျန်တာကို လုပ်ပေးပါမယ်။'), picker(upload),
    d.projects.length ? [h('h2', {}, 'ကျွန်တော့် video များ'), h('ul', { className: 'list' }, d.projects.map(p => h('li', {}, h('a', { href: '#/' + p.id }, h('b', {}, p.name), h('span', { className: 'state ' + p.state }, STATE[p.state])))))] : null,
    h('p', { className: 'soft' }, `${limits.keep_days} ရက် မဖွင့်တဲ့ video ကို အလိုလို ဖျက်ပါတယ်။`));
  if (d.projects.some(p => p.elapsed !== null)) { const v = view; timer = setTimeout(() => v === view && home().catch(() => {}), 5000); }
}

// ------------------------------------------------------------ upload, in pieces, continuing after a lost connection
const wait = ms => new Promise(r => setTimeout(r, ms));
async function upload(file) {
  if (sending) return toast('Video တစ်ခု တင်နေတုန်းပါ။ ပြီးမှ နောက်တစ်ခု တင်ပါ။');
  let lock = null;
  try {
    const p = await api('POST', 'projects', { name: file.name, size: file.size, modified: file.lastModified });
    sending = { id: p.id, sent: p.received, size: file.size, stop: false };
    try { lock = await navigator.wakeLock.request('screen'); } catch { /* not offered by every browser */ }
    go('#/' + p.id);
    let at = p.received, misses = 0;
    while (at < file.size && !sending.stop) {
      try {
        const r = await api('PUT', `projects/${p.id}/data?offset=${at}`, null, file.slice(at, at + p.chunk));
        misses = 0; at = r.state === 'uploading' ? r.received : file.size; sending.sent = at; sending.lost = false;
      } catch (x) {
        if (x.status === 409) { at = x.data.received; continue; }
        if (x.status >= 400 && x.status < 500 || ++misses > 60) throw x;
        sending.lost = true; await wait(Math.min(10000, 1000 * misses));
        try { const now = await api('GET', 'projects/' + p.id); at = now.state === 'uploading' ? now.received : file.size; } catch (y) { if (y.status === 404 || y.status === 401) throw y; }
      }
    }
  } catch (x) { toast(x.message); if (sending && location.hash === '#/' + sending.id) { sending = null; go('#/'); } }
  finally { sending = null; if (lock) lock.release().catch(() => {}); }
}
addEventListener('beforeunload', e => { if (sending) e.preventDefault(); });

// ------------------------------------------------------------ one video
const STYLES = [['lively', 'လှုပ်ရှား', 'စာလုံးတွေ လှုပ်၊ အသံ effect ပါ'], ['calm', 'အေးဆေး', 'စာလုံးတွေ ညင်သာ၊ အသံ effect မပါ'], ['simple', 'ရိုးရှင်း', 'သာမန် စာတန်းဖြူ']];
function options(p, first) {
  const field = (label, name, rows) => { const s = h('select', { name }, rows.map(([v, t]) => h('option', { value: v, selected: p[name] === v }, t))); return [h('label', {}, h('span', { className: 'soft' }, label), s), s]; };
  const styles = h('div', { className: 'styles', role: 'radiogroup', 'aria-label': 'ပုံစံ' }, STYLES.map(([v, name, about]) => h('label', { className: 'pick ' + v }, h('input', { type: 'radio', name: 'style', value: v, checked: p.style === v }),
    h('span', {}, h('i', {}, h('div', {}, 'ဒီလို ', h('em', {}, 'စာတန်း'))), h('b', {}, name), h('small', {}, about)))));
  const [shapeBox, shape] = field('Video ပုံသဏ္ဌာန်', 'format', [['auto', 'အလိုလို ရွေးပေးပါ'], ['vertical', 'ဒေါင်လိုက် (TikTok, Reels)'], ['horizontal', 'အလျားလိုက် (YouTube)'], ['square', 'လေးထောင့် (Facebook)'], ['original', 'မူရင်းအတိုင်း']]);
  const [langBox, lang] = field('ပြောတဲ့ ဘာသာစကား', 'lang', [['my', 'မြန်မာ'], ['en', 'English'], ['th', 'ไทย'], ['auto', 'အလိုလို စစ်ပေးပါ']]);
  const check = h('input', { type: 'checkbox', checked: p.check });
  return { boxes: [h('h2', {}, 'ပုံစံ ရွေးပါ'), styles, h('div', { className: 'two' }, shapeBox, first && langBox),
      first && h('label', { className: 'tick' }, check, h('span', {}, 'Video မထုတ်ခင် စာတန်းကို ကိုယ်တိုင် စစ်မယ်', h('br'), h('span', { className: 'soft' }, 'အကြံပြုပါတယ်။ AI က စာလုံးတချို့ မှားတတ်ပါတယ်။')))],
    get: () => ({ style: styles.querySelector(':checked').value, format: shape.value, lang: lang.value, check: check.checked }) };
}
const remove = p => h('button', { className: 'quiet danger', onclick: guarded(async () => {
  if (!confirm(`"${p.name}" နဲ့ ထုတ်ပြီးသား ဖိုင်အားလုံးကို ဖျက်မလား။ ပြန်မရနိုင်ပါ။`)) return;
  if (sending && sending.id === p.id) sending.stop = true;
  leave = null; await api('DELETE', 'projects/' + p.id); go('#/');
}) }, 'ဒီ video ကို ဖျက်မယ်');
const title = (p, text) => [h('a', { href: '#/', className: 'soft' }, '← Video များ'), h('h1', {}, text), h('p', { className: 'soft' }, p.name + (p.seconds ? ` · ${clock(p.seconds)}` : ''))];
const notes = p => p.notices.map(n => h('p', { className: 'note' }, n));
const start = (p, what, opts) => guarded(async () => { if (leave) await leave(); leave = null; await api('POST', `projects/${p.id}/${what}`, opts()); await project(p.id); });

async function project(id, screen) {
  const p = await api('GET', 'projects/' + id); head.hidden = false;
  if (!limits.keep_days) limits = await api('GET', 'projects');
  if (p.state === 'uploading') return uploading(p);
  if (p.elapsed !== null) return busy(p);
  if (p.state === 'failed') return failed(p);
  if (screen === 'captions' || p.state === 'review') return captions(p);
  if (p.state === 'done') return done(p);
  const o = options(p, true);
  show(title(p, 'ဘယ်လို လုပ်ပေးရမလဲ'), o.boxes, h('button', { className: 'go big', onclick: start(p, 'analyze', o.get) }, 'AI နဲ့ တည်းဖြတ်မယ်'), h('div', { className: 'row' }, remove(p)));
}
function again(p, ms, same) { const v = view; timer = setTimeout(async () => { if (v !== view) return; try { const n = await api('GET', 'projects/' + p.id); if (v !== view) return; if (!same(n)) project(p.id).catch(x => toast(x.message)); } catch (x) { if (x.status === 404) go('#/'); else if (v === view) again(p, 4000, same); } }, ms); }

function uploading(p) {
  const mine = sending && sending.id === p.id, fill = h('div'), text = h('p', { role: 'status' });
  show(title(p, mine ? 'Video တင်နေပါတယ်' : 'Video တင်တာ မပြီးသေးပါ'), h('div', { className: 'bar' }, fill), text,
    mine ? h('p', { className: 'note' }, 'တင်လို့ မပြီးမချင်း ဒီစာမျက်နှာကို ဖွင့်ထားပါ။') : [h('p', {}, 'စောစောက video ကိုပဲ ပြန်ရွေးပါ။ ကျန်တဲ့နေရာကနေ ဆက်တင်ပါမယ်။'), picker(upload)], h('div', { className: 'row' }, remove(p)));
  const draw = got => { const q = Math.floor(100 * got / p.size); fill.style.width = q + '%'; text.textContent = `${q}% (${mb(got)} / ${mb(p.size)})` + (sending && sending.lost ? ' · အင်တာနက် ပြန်ရအောင် စောင့်နေ…' : ''); };
  draw(p.received || 0);
  if (!mine) return;
  const v = view; (function tick() { if (v !== view) return; if (!sending) return project(p.id).catch(() => {}); draw(sending.sent); timer = setTimeout(tick, 400); })();
}

const STEPS = { analyze: [['listen', 'စကားသံ နားထောင်ပြီး စာတန်းရေးနေ', .9]], render: [['cut', 'တိတ်နေတဲ့အပိုင်း ဖြတ်ပြီး အသံညှိနေ', .1], ['draw', 'စာတန်း ဆွဲနေ', .35], ['build', 'Video ပေါင်းနေ', .53]] };
function busy(p) {
  const steps = p.style === 'simple' && p.todo === 'render' ? [['cut', 'တိတ်နေတဲ့အပိုင်း ဖြတ်ပြီး စာတန်းထိုးနေ', .97]] : STEPS[p.todo];
  const fill = h('div'), items = steps.map(s => h('li', {}, s[1])), text = h('p', { className: 'soft' });
  show(title(p, p.todo === 'analyze' ? 'Video ကို စစ်နေပါတယ်' : 'Video ထုတ်နေပါတယ်'), h('div', { className: 'bar' }, fill), text, h('ul', { className: 'steps' }, items),
    h('p', { className: 'note' }, 'ဒီစာမျက်နှာကို ပိတ်ထားလို့ရပါတယ်။ နောက်မှ ပြန်ဝင်ကြည့်ပါ။'),
    h('div', { className: 'row' }, h('button', { onclick: guarded(async () => { await api('POST', `projects/${p.id}/cancel`, {}); await project(p.id); }) }, 'ရပ်မယ်')));
  let since = Date.now(), stage = '';
  const draw = n => {
    const k = Math.max(0, steps.findIndex(s => s[0] === n.stage));
    if (n.stage !== stage) { stage = n.stage; since = Date.now(); }
    // Only drawing reports its exact share; for the other steps the bar creeps by time
    const part = n.part || (n.stage === 'wait' || n.stage === 'draw' ? 0 : 1 - Math.exp(-(Date.now() - since) / 1000 / (3 * (p.seconds || 30))));
    fill.style.width = 100 * (.02 + steps.slice(0, k).reduce((a, s) => a + s[2], 0) + steps[k][2] * part) + '%';
    items.forEach((li, i) => li.className = n.stage === 'wait' ? '' : i < k ? 'past' : i === k ? 'now' : '');
    text.textContent = (n.stage === 'wait' ? 'အလှည့် စောင့်နေ' : n.stage === 'download' ? 'ပထမဆုံးအကြိမ်မို့ လိုအပ်တဲ့ဖိုင် ယူနေ' : `အဆင့် ${k + 1}/${steps.length}`) + ` · ကြာချိန် ${clock(n.elapsed)}`;
  };
  draw(p);
  const same = n => { if (n.elapsed === null || n.todo !== p.todo) return false; draw(n); again(p, 2000, same); return true; };
  again(p, 1500, same);
}

function failed(p) {
  const o = options(p, !p.planned);
  show(title(p, 'မအောင်မြင်ပါ'), h('p', { className: 'note bad', role: 'alert' }, p.error), notes(p), o.boxes,
    h('button', { className: 'go big', onclick: start(p, p.planned ? 'render' : 'analyze', o.get) }, 'ပြန်စမ်းမယ်'),
    h('div', { className: 'row' }, p.planned && h('button', { onclick: guarded(() => captions(p)) }, 'စာတန်း ပြန်ကြည့်မယ်'), remove(p)),
    p.detail && h('details', {}, h('summary', {}, 'နည်းပညာအချက်အလက် (အကူအညီတောင်းရင် သုံးရန်)'), h('pre', { lang: 'en' }, p.detail)));
}

// ------------------------------------------------------------ captions
async function captions(p) {
  const d = await api('GET', `projects/${p.id}/captions`), o = options(p, false);
  let saved = true, saveTimer = 0, playing = null, chain = Promise.resolve();
  const state = h('p', { className: 'soft', role: 'status' }), left = h('p', { className: 'soft' });
  const lines = [0, 1].map(i => h('input', { type: 'text', maxLength: 60, value: d.title[i] || '', placeholder: i ? 'ဒုတိယလိုင်း (မထည့်လည်းရ)' : 'ဥပမာ - App မသုံးတတ်လည်း ရတယ်', 'aria-label': `ခေါင်းစဉ် လိုင်း ${i + 1}`, oninput: () => touch() }));
  const body = () => ({ title: lines.map(x => x.value), captions: rows.map(r => ({ i: r.c.i, text: r.text.value, review: r.c.review })) });
  // One save after another, so an older text can never arrive last
  const save = () => { clearTimeout(saveTimer); if (saved) return chain; saved = true; const data = body(); chain = chain.catch(() => {}).then(() => api('PUT', `projects/${p.id}/captions`, data)).then(() => { if (saved) state.textContent = 'သိမ်းပြီးပါပြီ'; }).catch(x => { saved = false; state.textContent = 'မသိမ်းရသေးပါ။ ' + x.message; throw x; }); return chain; };
  const touch = () => { saved = false; state.textContent = 'သိမ်းနေ…'; clearTimeout(saveTimer); saveTimer = setTimeout(() => save().catch(() => {}), 1200); count(); };
  const count = () => { const n = rows.filter(r => r.c.review && r.text.value.trim()).length; left.textContent = n ? `မစစ်ရသေးတဲ့ မသေချာတဲ့လိုင်း ${n} ခု ရှိပါတယ်` : 'မသေချာတဲ့လိုင်း မကျန်တော့ပါ'; };
  const stop = () => { sound.pause(); if (playing) playing.textContent = '▶ နားထောင်'; playing = null; };
  sound.onended = stop;
  const rows = d.captions.map(c => {
    const box = h('section', { className: 'cap', 'aria-label': 'စာတန်း ' + clock(c.start) });
    const text = h('textarea', { value: c.text, rows: 1, maxLength: 500, spellcheck: false, 'aria-label': 'စာတန်း ' + clock(c.start), oninput: () => { draw(); touch(); } });
    const play = h('button', { onclick: () => { const mine = playing === play; stop(); if (mine) return; playing = play; play.textContent = '■ ရပ်'; sound.src = `/api/projects/${p.id}/sound/${c.i}`; sound.play().catch(() => { stop(); toast('အသံ ဖွင့်လို့မရပါ။'); }); } }, '▶ နားထောင်');
    const hl = h('button', { title: 'စာလုံးကို ရွေးပြီး ဒီခလုတ်နှိပ်ပါ', onclick: () => {
      let a = text.selectionStart, b = text.selectionEnd; const v = text.value;
      while (a < b && v[a] === ' ') a++; while (b > a && v[b - 1] === ' ') b--;
      if (a === b) return toast('အရောင်တင်ချင်တဲ့ စာလုံးကို အရင်ရွေးပါ။');
      const s = v.slice(a, b);
      text.value = s.includes('*') ? v.slice(0, a) + s.replaceAll('*', '') + v.slice(b) : v.slice(0, a) + '*' + s + '*' + v.slice(b);
      draw(); touch(); } }, 'အရောင်တင်');
    const undo = h('button', { onclick: () => { text.value = c.first; draw(); touch(); } }, 'မူလအတိုင်း');
    const del = h('button', { onclick: () => { text.value = ''; draw(); touch(); } }, 'ဖျက်');
    const ok = h('input', { type: 'checkbox', onchange: () => { c.review = !ok.checked; draw(); touch(); } });
    const flagged = c.review, why = [c.unsure.length ? 'မသေချာတဲ့ စာလုံး - ' + c.unsure.join('၊ ') : flagged ? 'အသံ သိပ်မကြည်ပါ။' : '', c.spelling ? 'စာလုံးပေါင်း မှားနေနိုင်ပါတယ်။' : ''].filter(Boolean);
    const tick = flagged ? h('label', { className: 'tick' }, ok, 'ဒီလိုင်းကို စစ်ပြီးပြီ') : null;
    function draw() {
      const gone = !text.value.trim();
      box.className = 'cap' + (c.review && !gone ? ' look' : ''); undo.hidden = text.value === c.first; del.hidden = gone;
      text.placeholder = gone ? 'ဒီစာတန်း မပေါ်တော့ပါ' : '';
      text.style.height = 'auto'; text.style.height = text.scrollHeight + 2 + 'px';
    }
    box.append(h('div', { className: 'top' }, h('span', { className: 'time' }, clock(c.start)), play, hl, undo, del), text, ...why.map(w => h('p', { className: 'why' }, w)), ...(tick ? [tick] : []));
    return { c, text, box, draw };
  });
  const make = start(p, 'render', o.get);
  show(title(p, 'စာတန်းကို စစ်ပါ'), notes(p),
    h('h2', {}, 'ခေါင်းစဉ် (video အစမှာ ပေါ်မယ်)'), h('div', { className: 'two' }, lines),
    rows.length ? [h('h2', {}, `စာတန်း ${rows.length} ကြောင်း`), h('p', { className: 'soft' }, 'အဝါရောင်လိုင်းတွေက AI မသေချာတာတွေပါ။ ကျန်တဲ့လိုင်းတွေမှာလည်း စာလုံး မှားနိုင်လို့ တစ်ချက်ဖတ်ကြည့်ပါ။ *ကြယ်နှစ်ခုကြား* က စာလုံးတွေ အရောင်နဲ့ ပေါ်ပါမယ်။'), rows.map(r => r.box)] : null,
    h('details', {}, h('summary', {}, 'ပုံစံ ပြောင်းမယ်'), o.boxes),
    h('div', { className: 'foot' }, h('button', { className: 'go big', onclick: e => {
      const n = rows.filter(r => r.c.review && r.text.value.trim()).length;
      if (n && !confirm(`မစစ်ရသေးတဲ့ မသေချာတဲ့လိုင်း ${n} ခု ရှိပါသေးတယ်။ ဒီအတိုင်း video ထုတ်မလား။`)) return;
      stop(); make(e); } }, 'Video ထုတ်မယ်'), rows.length ? left : null, state),
    h('div', { className: 'row' }, p.files && Object.keys(p.files).some(k => k !== 'srt' && k !== 'picture') && p.state === 'done' ? h('button', { onclick: guarded(async () => { stop(); await save(); leave = null; await project(p.id); }) }, 'ပြန်မယ်') : null, remove(p)));
  rows.forEach(r => r.draw()); count();
  leave = async () => { stop(); await save(); };
}
addEventListener('beforeunload', () => { if (leave) leave().catch(() => {}); });
document.addEventListener('visibilitychange', () => { if (document.hidden && leave) leave().catch(() => {}); });

// ------------------------------------------------------------ finished
function done(p) {
  const kind = Object.keys(p.files).find(k => k !== 'srt' && k !== 'picture'), url = k => `/api/projects/${p.id}/file/${k}`, o = options(p, false);
  if (!kind) return failed({ ...p, error: 'ထုတ်ထားတဲ့ video ဖိုင် မရှိတော့ပါ။ ပြန်ထုတ်ပါ။', notices: [] });
  show(title(p, 'Video ရပါပြီ'), notes(p), h('video', { src: `${url(kind)}?v=${p.made}`, controls: true, playsInline: true, preload: 'metadata' }),
    h('a', { className: 'button go big', href: url(kind) + '?download', download: '' }, `Video ယူမယ် (${mb(p.files[kind])})`),
    h('div', { className: 'row' }, p.files.picture && h('a', { className: 'button', href: url('picture') + '?download', download: '' }, 'မျက်နှာဖုံးပုံ'), p.files.srt && h('a', { className: 'button', href: url('srt') + '?download', download: '' }, 'စာတန်းဖိုင် (SRT)')),
    h('p', { className: 'soft' }, 'iPhone မှာဆိုရင် Files ထဲ ရောက်ပါတယ်။ အဲဒီမှာ Share ကိုနှိပ်ပြီး Save Video ရွေးရင် Photos ထဲ ရောက်ပါမယ်။'),
    h('h2', {}, 'ပြင်ချင်သေးလား'), h('div', { className: 'row' }, h('button', { onclick: guarded(() => captions(p)) }, 'စာတန်း၊ ခေါင်းစဉ် ပြင်မယ်')),
    h('details', {}, h('summary', {}, 'ပုံစံ ပြောင်းပြီး ပြန်ထုတ်မယ်'), o.boxes, h('div', { className: 'row' }, h('button', { className: 'go', onclick: start(p, 'render', o.get) }, 'ပြန်ထုတ်မယ်'))),
    h('div', { className: 'row' }, remove(p)));
}

// ------------------------------------------------------------ which page
async function route() {
  const old = leave; leave = null;
  if (old) await old().catch(() => {});
  sound.pause(); scrollTo(0, 0);
  const id = location.hash.slice(2);
  try { await (id ? project(id) : home()); }
  catch (x) { if (x.status === 404) { toast(x.message); go('#/'); } else if (x.status !== 401) { toast(x.message); show(h('p', { className: 'note bad' }, x.message), h('button', { onclick: route }, 'ပြန်စမ်းမယ်')); } }
}
addEventListener('hashchange', route);
route();
