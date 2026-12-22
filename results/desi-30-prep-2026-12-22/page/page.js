(() => {
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
document.documentElement.classList.add('js');
const G = $$('.galaxy').map((el, i) => ({el, i, id: el.id, z: +el.dataset.z, zt: el.dataset.z,
  s: +el.dataset.s, kinds: el.dataset.k.split(' '), on: true}));
const names = $$('.sample > h2').map(h => h.dataset.name);
const kind = $('#kind') || {value: '', addEventListener() {}}, jumps = $$('.groups button'), find = $('#find'), list = $('#list'), lines = $('.lines'), tip = $('.lines output');
let cur = G[0];

/* redshift plate */
const zs = G.map(g => g.z), lo = Math.floor(Math.min(...zs) * 50) / 50, hi = Math.ceil(Math.max(...zs) * 50) / 50;
const X = z => (z - lo) / (hi - lo) * 100, NS = 'http://www.w3.org/2000/svg';
const svg = lines.querySelector('svg');
const add = (tag, at) => { const e = document.createElementNS(NS, tag);
  for (const k in at) e.setAttribute(k, at[k]); return svg.appendChild(e); };
jumps.forEach((b, s) => { /* each group: its range on the strip, and a button above it */
  const own = G.filter(g => g.s === s), a = X(own[0].z), c = X(own[own.length - 1].z);
  add('rect', {x: a + '%', width: c - a + '%', y: 0, height: 26}); b.style.left = `min(${(a + c) / 2}%, 100% - 8px)`; /* 44 px wide, 14 px phone margin: stays on the screen */
  b.onclick = () => { const g = own.find(g => g.on); g.el.parentNode.querySelector('h2').scrollIntoView({block: 'start', behavior: 'instant'}); setCur(g); };
});
for (const g of G) g.line = add('line', {x1: X(g.z) + '%', x2: X(g.z) + '%', y1: 3, y2: 23});
function setCur(g) {
  cur.line.classList.remove('cur'); cur = g; g.line.classList.add('cur'); svg.append(g.line);
  jumps.forEach((b, s) => s === g.s ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current'));
  if (document.activeElement !== find) find.value = g.id;
}
function go(g) {
  if (!g.on) { kind.value = ''; filter(); }
  g.el.scrollIntoView({block: 'start', behavior: 'instant'}); setCur(g);
}
let near = null;
function nearest(e) {
  const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * 100;
  return G.filter(g => g.on).reduce((a, b) => Math.abs(X(b.z) - x) < Math.abs(X(a.z) - x) ? b : a);
}
function clearNear() { if (near) near.line.classList.remove('near'); near = null; tip.hidden = true; }
function point(e) {
  if (!e.buttons && matchMedia('(hover:none)').matches) return;
  const g = nearest(e); if (near !== g) { clearNear(); near = g; g.line.classList.add('near'); }
  tip.hidden = false; tip.textContent = g.id + '  ' + g.zt;
  const w = lines.clientWidth, h = tip.offsetWidth / 2;
  tip.style.left = Math.min(w - h, Math.max(h, X(g.z) / 100 * w)) + 'px';
}
lines.addEventListener('pointerdown', e => { lines.setPointerCapture(e.pointerId); point(e); });
lines.addEventListener('pointermove', point);
lines.addEventListener('pointerup', () => { if (near) go(near); clearNear(); });
lines.addEventListener('pointerleave', clearNear);
lines.addEventListener('pointercancel', clearNear);

/* galaxy at the top of the window */
let tick = false;
function onScroll() {
  tick = false; const y = $('.plate').offsetHeight + innerHeight * .25;
  let g = null; for (const c of G) if (c.on) { if (g && c.el.getBoundingClientRect().top > y) break; g = c; }
  if (g && g !== cur) setCur(g);
}
addEventListener('scroll', () => { if (!tick) { tick = true; requestAnimationFrame(onScroll); } }, {passive: true});

/* one kind only */
function filter() {
  const k = kind.value, n = jumps.map(() => 0), all = [...n];
  for (const g of G) {
    g.on = !k || g.kinds.includes(k); all[g.s]++; if (g.on) n[g.s]++;
    g.el.classList.toggle('hide', !g.on); g.line.classList.toggle('off', !g.on);
  }
  $$('dt').forEach(d => d.classList.toggle('hit', d.dataset.k === k));
  $$('.sample > h2 span').forEach((s, i) => s.textContent = (k ? n[i] + ' of ' + all[i] : all[i]) + (all[i] === 1 ? ' galaxy' : ' galaxies'));
  $$('.sample').forEach((s, i) => { s.classList.toggle('hide', !n[i]); jumps[i].disabled = !n[i]; });
}
kind.addEventListener('change', () => { const keep = cur; filter(); go(kind.value ? G.find(g => g.on) : keep); });

/* find by ID or z */
let hits = [], at = -1;
function mark(i) {
  at = i; list.querySelectorAll('[role=option]').forEach((li, j) => {
    li.classList.toggle('on', j === i); li.setAttribute('aria-selected', j === i);
    if (j === i) { find.setAttribute('aria-activedescendant', li.id);
      const t = li.offsetTop, b = t + li.offsetHeight;
      if (t < list.scrollTop + 36) list.scrollTop = t - 36; else if (b > list.scrollTop + list.clientHeight) list.scrollTop = b - list.clientHeight; }
  });
  if (i < 0) find.removeAttribute('aria-activedescendant');
}
function show(q) {
  q = q.trim().toLowerCase();
  hits = G.filter(g => q ? g.id.toLowerCase().includes(q) || g.zt.startsWith(q) : g.on);
  list.replaceChildren(); let s = -1;
  hits.forEach((g, i) => {
    if (g.s !== s) { s = g.s; const h = document.createElement('li'); h.setAttribute('role', 'presentation'); h.textContent = names[s]; list.append(h); }
    const li = document.createElement('li'), a = document.createElement('span'), b = document.createElement('span');
    li.setAttribute('role', 'option'); li.id = 'o' + i; a.textContent = g.id; b.textContent = g.zt; li.append(a, b); list.append(li);
  });
  if (!hits.length) { const li = document.createElement('li'); li.setAttribute('role', 'presentation'); li.textContent = 'No match'; list.append(li); }
  list.hidden = false; find.setAttribute('aria-expanded', 'true');
  mark(q ? (hits.length ? 0 : -1) : hits.indexOf(cur));
}
function shut() { list.hidden = true; find.setAttribute('aria-expanded', 'false'); mark(-1); }
function pick(g) { shut(); find.blur(); go(g); }
find.addEventListener('focus', () => { find.placeholder = cur.id; find.value = ''; show(''); });
find.addEventListener('click', () => { if (list.hidden) show(find.value); });
find.addEventListener('input', () => show(find.value));
find.addEventListener('blur', () => { shut(); find.value = cur.id; });
find.addEventListener('keydown', e => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (list.hidden) show(''); else if (hits.length) mark(Math.min(hits.length - 1, Math.max(0, at + (e.key === 'ArrowDown' ? 1 : -1)))); }
  else if (e.key === 'Enter' && hits[at]) { e.preventDefault(); pick(hits[at]); }
  else if (e.key === 'Escape') find.blur();
});
list.addEventListener('mousedown', e => e.preventDefault());
list.addEventListener('click', e => { const li = e.target.closest('[role=option]'); if (li) pick(hits[+li.id.slice(1)]); });

/* enlarged panel */
const dlg = $('dialog'), stage = $('.stage'), big = stage.querySelector('img'), tabs = $$('.tabs button');
let vg, vp, S = 1, x = 0, y = 0, W, H, start;
const step = d => { let i = vg.i + d; while (G[i] && !G[i].on) i += d; return G[i]; };
const fit = () => Math.min(stage.clientWidth / W, stage.clientHeight / H);
function place() {
  const w = stage.clientWidth, h = stage.clientHeight, c = (p, v, s) => s <= v ? (v - s) / 2 : Math.min(0, Math.max(v - s, p));
  x = c(x, w, W * S); y = c(y, h, H * S);
  big.style.transform = `translate(${x}px,${y}px) scale(${S})`; stage.classList.toggle('big', S > fit() * 1.02);
}
function zoom(s, px, py) { /* keep the image point under (px, py) still */
  s = Math.min(4, Math.max(fit(), s)); x = px - (px - x) * s / S; y = py - (py - y) * s / S; S = s; place();
}
function centre(fx, fy) { x = stage.clientWidth / 2 - fx * W * S; y = stage.clientHeight / 2 - fy * H * S; place(); }
const panelOf = (g, p) => g ? g.el.querySelector('.p' + p) : $('#' + p);
function load(g, p) { /* no g: a figure of the groups, p its id */
  vg = g; vp = p; const im = panelOf(g, p).querySelector('img');
  W = +im.getAttribute('width'); H = +im.getAttribute('height');
  big.width = W; big.height = H; big.src = im.src; big.alt = im.alt; stage.classList.remove('ease');
  dlg.classList.toggle('single', !g); $('#who').firstChild.data = g ? g.id : im.alt; $('#who span').hidden = !g;
  if (!g) return;
  $('#who span').lastChild.data = ' = ' + g.zt;
  tabs.forEach(t => t.setAttribute('aria-pressed', t.value === p));
  $('#prev').disabled = !step(-1); $('#next').disabled = !step(1);
}
function first(fx, fy) { const f = fit(); S = f < .6 ? .75 : Math.min(f, 1.5); centre(fx, fy); }
function move(d) { /* same place in the next galaxy */
  const g = vg && step(d); if (!g) return;
  const fx = (stage.clientWidth / 2 - x) / (W * S), fy = (stage.clientHeight / 2 - y) / (H * S), whole = S <= fit() * 1.02;
  load(g, vp); if (whole) S = Math.min(fit(), 1.5); centre(fx, fy);
}
$$('.panel').forEach(b => b.addEventListener('click', e => {
  const g = G.find(g => g.el.contains(b)), r = b.getBoundingClientRect();
  start = g; dlg.showModal(); stage.focus(); load(g, g ? b.value : b.id);
  first(...(e.detail ? [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height] : [.5, .5]));
}));
dlg.addEventListener('close', () => {
  if (vg !== start) go(vg); panelOf(vg, vp).focus({preventScroll: true}); big.removeAttribute('src');
});
$('#close').onclick = () => dlg.close();
$('#prev').onclick = () => move(-1); $('#next').onclick = () => move(1);
tabs.forEach(t => t.onclick = () => { load(vg, t.value); first(.5, .5); });
dlg.addEventListener('keydown', e => {
  const d = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (d) { e.preventDefault(); move(d); }
  if ('+=-'.includes(e.key)) zoom(S * (e.key === '-' ? 1 / 1.4 : 1.4), stage.clientWidth / 2, stage.clientHeight / 2);
});
const P = new Map(); let moved = 0;
const local = e => { const r = stage.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
stage.addEventListener('pointerdown', e => { stage.setPointerCapture(e.pointerId); if (!P.size) moved = 0; else moved = 99; P.set(e.pointerId, local(e)); stage.classList.remove('ease'); stage.classList.add('drag'); });
stage.addEventListener('pointermove', e => {
  if (!P.has(e.pointerId)) return;
  const a = P.get(e.pointerId), b = local(e), o = [...P].find(([i]) => i !== e.pointerId);
  moved += Math.hypot(b[0] - a[0], b[1] - a[1]); P.set(e.pointerId, b);
  if (o) { const q = o[1], m = [(b[0] + q[0]) / 2, (b[1] + q[1]) / 2];
    x += (b[0] - a[0]) / 2; y += (b[1] - a[1]) / 2;
    zoom(S * Math.hypot(b[0] - q[0], b[1] - q[1]) / Math.max(1, Math.hypot(a[0] - q[0], a[1] - q[1])), ...m);
  } else { x += b[0] - a[0]; y += b[1] - a[1]; place(); }
});
const up = e => {
  const tap = e.type === 'pointerup' && P.size === 1 && moved < 6; P.delete(e.pointerId); if (!P.size) stage.classList.remove('drag');
  if (tap) { stage.classList.add('ease'); const f = fit(); zoom(S > f * 1.02 ? f : Math.max(2 * f, 1), ...local(e)); }
};
stage.addEventListener('pointerup', up); stage.addEventListener('pointercancel', up);
stage.addEventListener('wheel', e => { e.preventDefault(); stage.classList.remove('ease');
  if (e.ctrlKey) zoom(S * Math.exp(-e.deltaY / 100), ...local(e)); else { x -= e.deltaX; y -= e.deltaY; place(); } }, {passive: false});
let g0; /* trackpad pinch in Safari */
stage.addEventListener('gesturestart', e => { e.preventDefault(); g0 = S; });
stage.addEventListener('gesturechange', e => { e.preventDefault(); if (!P.size) zoom(g0 * e.scale, ...local(e)); });
addEventListener('resize', () => { if (dlg.open) { S = Math.max(S, fit()); place(); } });

const size = () => document.documentElement.style.setProperty('--bar', $('.plate').offsetHeight + 'px');
addEventListener('resize', size); size();
filter(); setCur(cur); onScroll();
})();
