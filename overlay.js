// Draws captions, title and pop-up graphics as transparent PNG frames.
// node overlay.js data.json outdir worker workers
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const [, , file, out, w, n] = process.argv;
// The project's own fonts, so every computer draws the same letters
const face = (name, f) => { const p = path.join(__dirname, 'fonts', f); return fs.existsSync(p) ? `@font-face{font-family:"${name}";font-weight:700;src:url(data:font/ttf;base64,${fs.readFileSync(p, 'base64')})}\n` : ''; };
const FONTS = face('Editor Sans', 'NotoSans-Bold.ttf') + face('Editor Myanmar', 'NotoSansMyanmar-Bold.ttf');
const FAMILY = '"Editor Sans","Editor Myanmar","Noto Sans","Noto Sans Myanmar","Noto Color Emoji","Apple Color Emoji"';
const loaded = p => p.evaluate(() => Promise.all([...document.fonts].map(f => f.load())));
if (file === '--test') test(); else main();

// Used by `editor.py doctor`: can this computer draw Burmese letters and emoji?
async function test() {
  const b = await chromium.launch(), p = await b.newPage();
  await p.setContent(`<!doctype html><meta charset=utf-8><style>${FONTS}</style>`); await loaded(p);
  const r = await p.evaluate(F => {
    const draw = s => { const c = document.createElement('canvas'); c.width = c.height = 80; const g = c.getContext('2d'); g.font = `700 50px ${F}`; g.fillText(s, 5, 60); return [...g.getImageData(0, 0, 80, 80).data]; };
    const box = draw('\u{10fffd}').join(), my = draw('\u1000'), em = draw('\u{1f600}');
    return { burmese: my.some(v => v) && my.join() !== box, emoji: em.some((v, i) => i % 4 === 0 && em[i + 3] > 99 && Math.abs(v - em[i + 2]) > 60) };
  }, FAMILY);
  console.log(JSON.stringify({ ...r, chromium: b.version() })); await b.close();
}

async function main() {
const D = JSON.parse(fs.readFileSync(file));
const U = Math.min(D.W, D.H) / 1080;
const html = `<!doctype html><meta charset=utf-8><style>
${FONTS}*{margin:0;box-sizing:border-box}
body{width:${D.W}px;height:${D.H}px;overflow:hidden;background:transparent;font-family:${FAMILY};font-weight:700;color:#fff}
.abs{position:absolute}
#cap{left:5%;right:5%;bottom:${D.bottom * 100}%;display:flex;flex-wrap:wrap;justify-content:center;gap:${4 * U}px 0}
.w{position:relative;padding:${6 * U}px ${15 * U}px;font-size:calc(var(--fit,1)*${64 * U * D.size}px);line-height:1.55;white-space:nowrap;will-change:transform;
 -webkit-text-stroke:${13 * U}px #111;paint-order:stroke fill;text-shadow:0 ${5 * U}px ${12 * U}px #000a}
.w.tight{padding-left:${8 * U}px;padding-right:${8 * U}px}
.w.em{color:${D.accent}}
.w.on{color:#111;-webkit-text-stroke:0;text-shadow:none;z-index:2}
.pill{position:absolute;inset:${8 * U}px ${1 * U}px;background:${D.accent};border-radius:${20 * U}px;z-index:-1;display:none;box-shadow:0 ${6 * U}px ${20 * U}px #0007}
.w.tight .pill{inset:${8 * U}px ${-4 * U}px}
.w.on .pill{display:block}
.w>span{position:relative}
#title{left:4%;right:4%;top:7%;text-align:center}
#title div{display:inline-block;background:${D.accent};color:#111;font-size:${74 * U}px;line-height:1.6;padding:${8 * U}px ${34 * U}px;border-radius:${26 * U}px;box-shadow:0 ${10 * U}px ${30 * U}px #0008;margin:${5 * U}px}
#title div:nth-of-type(even){background:#111;color:#fff}
.emo{line-height:1;filter:drop-shadow(0 ${8 * U}px ${14 * U}px #0008)}
.tag{background:#fff;color:#111;border-radius:${30 * U}px;padding:${10 * U}px ${30 * U}px;font-size:${52 * U}px;line-height:1.6;white-space:nowrap;box-shadow:0 ${8 * U}px ${26 * U}px #0007}
.list{left:50%;width:${660 * U}px;margin-left:${-330 * U}px}
.row{display:flex;align-items:center;gap:${22 * U}px;background:#fffffff2;color:#111;border-radius:${26 * U}px;padding:${4 * U}px ${28 * U}px;margin-bottom:${14 * U}px;font-size:${50 * U}px;line-height:1.75;box-shadow:0 ${6 * U}px ${22 * U}px #0006}
.row b{margin-left:auto;background:#19b35a;color:#fff;border-radius:50%;width:${58 * U}px;height:${58 * U}px;line-height:${58 * U}px;text-align:center;font-size:${38 * U}px}
.giant{left:0;width:100%;text-align:center;white-space:nowrap;font-weight:900;line-height:1;color:${D.accent};text-shadow:0 ${8 * U}px ${40 * U}px #0005}
body.back #cap,body.back #title,body.back #st,body:not(.back) #bk{display:none!important}
</style><body><div id=cap class=abs></div><div id=title class=abs></div><div id=st></div><div id=bk></div>`;

function setup(D) {
  const el = (c, p, t) => { const e = document.createElement('div'); e.className = c; if (t) e.textContent = t; p.append(e); return e; };
  // 0 -> 1 with a small overshoot
  const pop = t => t <= 0 ? 0 : 1 - Math.exp(-11 * t) * Math.cos(15 * t);
  const out = (t, b) => Math.max(0, Math.min(1, (b - t) / .16));
  const cap = document.getElementById('cap'), title = document.getElementById('title'), st = document.getElementById('st');
  const bk = document.getElementById('bk');
  // Heavy blur that clears as things land, and returns as they leave
  const soft = (t, o, m) => { const q = Math.max(0, Math.min(1, t / .32)), b = m * ((1 - q) ** 3 + (1 - o)) * Math.min(D.W, D.H) / 1080; return b > .4 ? `blur(${b.toFixed(1)}px)` : 'none'; };
  document.body.classList.add('back');         // must be visible to be measured
  const giants = D.behind.map(g => { const e = el('abs giant', bk, g.text); e.style.top = g.y * 100 + '%'; e.style.fontSize = '200px'; const r = document.createRange(); r.selectNodeContents(e); e.style.fontSize = Math.min(g.max * D.W, 200 * .9 * D.W / r.getBoundingClientRect().width) + 'px'; return e; });
  document.body.classList.remove('back');
  let shown = -1;
  D.title.lines.forEach(l => { el('', title, l); title.append(document.createElement('br')); });
  const items = D.stickers.map(s => {
    let e;
    if (s.list) { e = el('abs list', st); e.style.top = s.y * 100 + '%'; s.els = s.list.map(r => { const x = el('row', e); x.innerHTML = '<span></span><span></span><b>✓</b>'; x.children[0].textContent = r.emoji; x.children[1].textContent = r.text; return x; }); }
    else { e = el('abs ' + (s.emoji ? 'emo' : 'tag'), st, s.emoji || s.text); e.style.left = s.x * 100 + '%'; e.style.top = s.y * 100 + '%'; if (s.emoji) e.style.fontSize = (s.size || 190) * Math.min(D.W, D.H) / 1080 + 'px'; }
    return e;
  });
  window.draw = t => {
    const i = D.caps.findIndex(c => t >= c.a && t < c.b);
    if (i !== shown) {
      cap.replaceChildren(); shown = i;
      if (i >= 0) D.caps[i].words.forEach(w => { const e = el('w' + (w.em ? ' em' : '') + (w.tight ? ' tight' : ''), cap); el('pill', e); const s = document.createElement('span'); s.textContent = w.t; e.append(s); });
      // Last safety: a word wider than the screen is drawn smaller instead of being cut off
      cap.style.removeProperty('--fit');
      const wide = Math.max(0, ...[...cap.children].map(e => e.offsetWidth)) / cap.clientWidth;
      if (wide > 1) cap.style.setProperty('--fit', .98 / wide);
    }
    if (i >= 0) D.caps[i].words.forEach((w, k) => {
      const e = cap.children[k], on = t >= w.a && t < w.b, p = pop(t - D.caps[i].a - k * .035 + .03);
      e.classList.toggle('on', on);
      const s = on ? 1 + .04 * pop((t - w.a) * 1.3) : 1;
      e.style.opacity = Math.min(1, p * 1.6);
      e.style.filter = soft(t - D.caps[i].a - k * .035 + .03, 1, 26);
      e.style.transform = `translateY(${(1 - p) * 46}px) scale(${s * (.75 + .25 * p)})`;
    });
    [...title.querySelectorAll('div')].forEach((e, k) => {
      const p = pop(t - .02 - k * .13), o = out(t, D.title.b);
      e.style.opacity = t < D.title.b ? Math.min(1, p * 2) * o : 0;
      e.style.filter = soft(t - .02 - k * .13, o, 44);
      e.style.transform = `translateX(${(1 - p) * (k % 2 ? 260 : -260)}px) rotate(${(k % 2 ? 1 : -1) * 1.5 * p}deg) scale(${.9 + .1 * o})`;
    });
    D.behind.forEach((g, k) => {
      const e = giants[k], q = t - g.a, o = out(t, g.b), z = 1 - Math.exp(-9 * Math.max(0, q));
      e.style.display = t >= g.a && t < g.b ? '' : 'none'; e.style.opacity = Math.min(1, q * 7) * o; e.style.filter = soft(q, o, 70);
      e.style.transform = `translateY(${(1 - z) * 150}px) scale(${1.18 - .18 * z + .03 * q})`;
    });
    D.stickers.forEach((s, k) => {
      const e = items[k], live = t >= s.a && t < s.b; e.style.display = live ? '' : 'none'; if (!live) return;
      const o = out(t, s.b);
      if (s.list) { e.style.opacity = o; s.els.forEach((x, j) => { const q = t - s.list[j].a, p = pop(q); x.style.opacity = Math.min(1, p * 2); x.style.filter = soft(q, o, 34); x.style.transform = `translateX(${(1 - p) * -220}px)`; x.children[2].style.transform = `scale(${pop(q - .3)})`; }); return; }
      const p = pop(t - s.a); e.style.filter = soft(t - s.a, o, 30) === 'none' ? '' : soft(t - s.a, o, 30);
      e.style.opacity = o;
      e.style.transform = `translate(-50%,-50%) translateY(${Math.sin((t - s.a) * 4) * 9}px) scale(${Math.max(0, p) * (.7 + .3 * o)}) rotate(${(1 - p) * -35 + Math.sin((t - s.a) * 5) * (s.emoji ? 5 : 1.2)}deg)`;
    });
  };
}
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: D.W, height: D.H } });
  await p.setContent(html); await loaded(p); await p.evaluate(setup, D); await p.evaluate(() => document.fonts.ready);
  for (let f = +w; f < D.frames; f += +n) {
    await p.evaluate(t => draw(t), f / D.fps);
    const back = D.behind.some(g => f / D.fps >= g.a && f / D.fps < g.b);
    if (back) {
      await p.evaluate(() => document.body.classList.add('back'));
      await p.screenshot({ path: path.join(out, 'b' + String(f).padStart(5, '0') + '.png'), omitBackground: true });
      await p.evaluate(() => document.body.classList.remove('back'));
    }
    await p.screenshot({ path: path.join(out, String(f).padStart(5, '0') + '.png'), omitBackground: true });
  }
  await b.close();
}
process.on('unhandledRejection', e => { console.error(e); process.exit(1); });
