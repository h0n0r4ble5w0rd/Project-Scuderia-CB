"""The Combos page picture, as one self-contained HTML block (no Streamlit imports, so it can be tested).

Top: a drawn formula car with one pin per part. A pin shows the part's level (red under 5, amber 5 to 9, green 10 and up) and has a ring
in the colour of the area it improves. Below: one card per combo, listing the parts it needs with a level bar for each, the weakest part
marked, and − / + to try other levels. Pick a combo or a part and the car lights up exactly the parts involved. No lines cross anything."""
from __future__ import annotations

import json

from pll_car import CAR_SVG, PIN_POS

TEMPLATE = r"""
<div id="root"></div>
<style>
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:__TEXT__;--bad:#E5484D;--mid:#F5A524;--ok:#30A46C}
  #top{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin:0 0 8px}
  #sum{font-size:13px}#sum b{font-size:15px}
  button{font:inherit;color:inherit;cursor:pointer}
  .btn{border:1px solid __BORDER__;background:transparent;border-radius:8px;padding:3px 10px;font-size:12px}
  .btn:hover{border-color:__ACCENT__}
  #carwrap{background:__CARD__;border:1px solid __BORDER__;border-radius:14px;padding:6px 8px 8px;margin-bottom:12px;
    }
  #car .shape *{fill:__TEXT__;fill-opacity:.12;stroke:__TEXT__;stroke-opacity:.5}
  #car .shape .soft{fill-opacity:.06;stroke-opacity:.3}
  #car .shape .line{fill:none;stroke-opacity:.5}
  #car .tyre{fill:__TEXT__;fill-opacity:.3;stroke:none}#car .rim{fill:__TEXT__;fill-opacity:.16;stroke:__TEXT__;stroke-opacity:.35}
  #car .gnd{stroke:__TEXT__;stroke-opacity:.3}
  #car{width:100%;height:auto;display:block;max-height:270px}
  #cartip{display:flex;justify-content:space-between;gap:10px;align-items:center;font-size:12px;min-height:22px;flex-wrap:wrap;padding:2px 4px 0}
  .leg{display:flex;gap:12px;flex-wrap:wrap;opacity:.9}.leg i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;border:2px solid;vertical-align:-1px}
  .pin{cursor:pointer;transition:opacity .2s}
  .pk{transform:scale(var(--k,1))}
  .pin circle.dot{stroke-width:3.2;transition:r .15s}
  .pin text.n{font:800 11px system-ui,sans-serif;fill:#fff;text-anchor:middle;dominant-baseline:central;pointer-events:none}
  .pin text.lab{font:700 11px system-ui,sans-serif;fill:__TEXT__;paint-order:stroke;stroke:__CARD__;stroke-width:4px;stroke-linejoin:round;text-anchor:middle;pointer-events:none;opacity:0}
  .pin.on text.lab,.pin:hover text.lab{opacity:1}
  .pin.dim{opacity:.18}
  .pin.on circle.dot{r:14}
  .pin.need circle.halo{opacity:1;animation:pu 1s ease-in-out infinite}
  .pin circle.halo{fill:none;stroke:var(--bad);stroke-width:3;opacity:0}
  @keyframes pu{50%{opacity:.25}}
  .shape{transition:opacity .2s}
  #tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 8px}
  .chip{border:1px solid __BORDER__;background:transparent;border-radius:999px;padding:3px 11px;font-size:12px}
  .chip.act{background:__ACCENT__;border-color:__ACCENT__;color:#fff;font-weight:700}
  select{font:inherit;font-size:12px;color:inherit;background:__CARD__;border:1px solid __BORDER__;border-radius:8px;padding:3px 6px}
  #grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(255px,1fr));gap:10px}
  .card{background:__CARD__;border:1px solid __BORDER__;border-radius:14px;padding:10px 12px;cursor:pointer;transition:opacity .2s,border-color .2s;position:relative}
  .card.sel{border-color:__ACCENT__;box-shadow:0 0 0 1px __ACCENT__}
  .card.dim{opacity:.3}
  .card .h{display:flex;justify-content:space-between;align-items:center;gap:8px}
  .card .h b{font-size:15px}
  .pill{font-size:10px;font-weight:700;color:#fff;border-radius:999px;padding:2px 8px;white-space:nowrap}
  .meter{position:relative;height:8px;border-radius:5px;background:__BORDER__;margin:8px 0 3px;overflow:hidden}
  .meter div{height:100%;transition:width .25s}
  .meter:after{content:"";position:absolute;left:50%;top:0;bottom:0;width:2px;background:__CARD__}
  .meta{display:flex;justify-content:space-between;gap:6px;font-size:11px;opacity:.8;flex-wrap:wrap}
  .area{display:inline-flex;gap:4px;align-items:center}.area i{width:8px;height:8px;border-radius:50%;display:inline-block}
  .row{display:grid;grid-template-columns:minmax(0,1fr) 52px auto;gap:6px;align-items:center;margin-top:7px;font-size:12px;border-radius:8px;padding:2px 4px}
  .row.pickd{background:__BORDER__}
  .row.weakrow{box-shadow:inset 2px 0 0 var(--bad);padding-left:6px}
  .row.weakrow .nm{font-weight:700}
  .row .nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .row .nm em{font-style:normal;font-size:10px;font-weight:700;margin-left:6px;color:var(--bad)}
  .lv{position:relative;height:6px;border-radius:4px;background:__BORDER__}
  .lv div{height:100%;border-radius:4px;transition:width .2s}
  .lv:after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:__TEXT__;opacity:.45}
  .num{display:flex;align-items:center;gap:3px;font-weight:800}
  .num button{width:20px;height:20px;border-radius:6px;border:1px solid __BORDER__;background:transparent;padding:0;line-height:1;font-size:13px}
  .num button:hover{background:__BORDER__}
  .num span{min-width:20px;text-align:center}
  .next{margin-top:8px;font-size:11.5px;padding:5px 8px;border-radius:8px;background:__BORDER__}
  .boost{margin-top:6px;font-size:11.5px;opacity:.8;display:none}
  .card.sel .boost{display:block}
  #empty{font-size:13px;opacity:.7;padding:14px 4px}
</style>
<script>
const DATA = __DATA__;
const POS = __POS__;
const LV0 = Object.assign({}, DATA.levels);
let lv = Object.assign({}, DATA.levels);
let sel = null, filt = 'ALL', order = 'close';
const CAT = {E:'Engine',H:'Handling',A:'Aero',R:'Reliability',P:'Pit'};
const CC = {E:'#E5484D',H:'#30A46C',A:'#3E8EF7',R:'#F5A524',P:'#A78BFA'};
const stColor = v => v >= 10 ? 'var(--ok)' : v >= 5 ? 'var(--mid)' : 'var(--bad)';
const partOf = n => DATA.parts.find(p => p.n === n) || (DATA.car || []).find(p => p.n === n);
const inCombo = n => DATA.combos.some(c => c.p.includes(n));
function state(c){
  const low = Math.min(...c.p.map(n => lv[n] || 0));
  const strength = low >= 5 ? Math.min(100, low * 10) : 0;
  const status = low >= 10 ? 'FULL' : low >= 5 ? 'ACTIVE' : 'LOCKED';
  const weak = c.p.filter(n => (lv[n] || 0) === low);
  const tgt = low < 5 ? 5 : Math.min(10, low + 1);
  const cost = c.p.reduce((s, n) => s + Math.max(0, tgt - (lv[n] || 0)), 0);   // levels to buy for the next step
  return {low, strength, status, weak, tgt, cost};
}
const sKey = s => s === 'FULL' ? 'var(--ok)' : s === 'ACTIVE' ? 'var(--mid)' : 'var(--bad)';
function related(){
  if (!sel) return null;
  if (sel.kind === 'combo'){ const c = DATA.combos.find(x => x.n === sel.id); return {parts:new Set(c.p), combos:new Set([c.n])}; }
  const cs = DATA.combos.filter(c => c.p.includes(sel.id));
  return {parts:new Set([sel.id]), combos:new Set(cs.map(c => c.n))};
}
function build(){
  const pins = (DATA.car || []).filter(p => POS[p.n]).map(p => {
    const [x, y] = POS[p.n];
    return `<g class="pin" data-p="${p.n}" transform="translate(${x} ${y})"><title>${p.n}</title><g class="pk">
      <circle class="halo" r="19"/><circle class="dot" r="12" style="stroke:${CC[p.c] || '#8a94a3'}"/><text class="n">0</text><text class="lab" y="-21">${p.n}</text></g></g>`;
  }).join('');
  document.getElementById('root').innerHTML = `
    <div id="top"><div id="sum"></div><button class="btn" id="reset">Reset levels</button></div>
    ${DATA.car ? `<div id="carwrap">${__CARSVG_JS__}<div id="cartip"><span id="tiptxt"></span>
      <span class="leg"><span><i style="border-color:${CC.E}"></i>Engine</span><span><i style="border-color:${CC.H}"></i>Handling</span><span><i style="border-color:${CC.A}"></i>Aero</span><span><i style="border-color:${CC.R}"></i>Reliability</span></span></div></div>` : ''}
    <div id="tools"><span style="font-size:12px;opacity:.7">Show</span>
      ${['ALL','E','H','A','R'].map(k => `<button class="chip" data-f="${k}">${k === 'ALL' ? 'All' : CAT[k]}</button>`).join('')}
      <span style="flex:1"></span><span style="font-size:12px;opacity:.7">A red edge marks the weakest part. Order</span>
      <select id="ord"><option value="close">Closest to the next step</option><option value="strong">Strongest first</option><option value="weak">Weakest first</option><option value="name">Name</option></select></div>
    <div id="grid"></div>`;
  if (DATA.car) document.getElementById('car').insertAdjacentHTML('beforeend', `<g id="pins">${pins}</g>`);
  document.getElementById('reset').onclick = () => { lv = Object.assign({}, LV0); render(); };
  document.getElementById('ord').onchange = e => { order = e.target.value; cards(); render(); };
  document.querySelectorAll('.chip').forEach(b => b.onclick = () => { filt = b.dataset.f; cards(); render(); });
  document.querySelectorAll('.pin').forEach(g => {
    g.onclick = () => pick('part', g.dataset.p);
    g.onmouseenter = () => say(g.dataset.p); g.onmouseleave = () => say(null);
  });
  fit(); window.addEventListener('resize', fit);
  cards();
}
function fit(){
  const c = document.getElementById('car'); if (!c) return;
  c.style.setProperty('--k', Math.max(1, Math.min(1.35, 520 / Math.max(1, c.getBoundingClientRect().width))));
}
function pick(kind, id){ sel = (sel && sel.kind === kind && sel.id === id) ? null : {kind, id}; render(); }
function visible(){
  let cs = DATA.combos.filter(c => filt === 'ALL' || c.cats.includes(filt));
  const k = c => state(c);
  const by = {close: (a, b) => (k(a).status === 'FULL') - (k(b).status === 'FULL') || k(a).cost - k(b).cost || a.n.localeCompare(b.n),
              strong: (a, b) => k(b).strength - k(a).strength || a.n.localeCompare(b.n),
              weak: (a, b) => k(a).strength - k(b).strength || a.n.localeCompare(b.n),
              name: (a, b) => a.n.localeCompare(b.n)}[order];
  return cs.sort(by);
}
function cards(){
  const g = document.getElementById('grid'), cs = visible();
  g.innerHTML = cs.length ? cs.map(c => `
    <div class="card" data-c="${c.n}">
      <div class="h"><b>${c.n}</b><span class="pill"></span></div>
      <div class="meter"><div></div></div>
      <div class="meta"><span class="pct"></span><span class="area">${c.cats.split('').map(x => `<i style="background:${CC[x]}"></i>${CAT[x]}`).join(' ')}</span></div>
      ${c.p.map(n => `<div class="row" data-p="${n}"><span class="nm">${n}</span><span class="lv"><div></div></span>
        <span class="num"><button data-d="-1" aria-label="Lower ${n}">−</button><span></span><button data-d="1" aria-label="Raise ${n}">+</button></span></div>`).join('')}
      <div class="next"></div>
      <div class="boost">${c.b}</div>
    </div>`).join('') : '<div id="empty">No combos in this area.</div>';
  g.querySelectorAll('.card').forEach(el => {
    el.onclick = e => {
      const b = e.target.closest('button'), row = e.target.closest('.row');
      if (b && row){ const n = row.dataset.p, p = partOf(n); lv[n] = Math.max(0, Math.min(p.top, (lv[n] || 0) + Number(b.dataset.d))); render(); return; }
      if (row){ pick('part', row.dataset.p); return; }
      pick('combo', el.dataset.c);
    };
  });
  render();
}
function say(n){
  const t = document.getElementById('tiptxt'); if (!t) return;
  if (n){ const p = partOf(n); t.textContent = `${n} · ${CAT[p.c]} · level ${lv[n] || 0}${inCombo(n) ? '' : ' · not part of a combo'}`; return; }
  t.textContent = !sel ? 'Pins show part levels. Click a pin or a combo to follow the links.'
    : sel.kind === 'combo' ? `${sel.id}: the lit pins are its parts. A red pulse means below level 5.` : `${sel.id}: the combos that use it are lit below.`;
}
function render(){
  const rel = related();
  const all = DATA.combos.map(c => state(c));
  const act = all.filter(s => s.status !== 'LOCKED').length, full = all.filter(s => s.status === 'FULL').length;
  document.getElementById('sum').innerHTML = `<b>${act} of ${DATA.combos.length}</b> combos active · <b>${full}</b> at full strength`;
  document.querySelectorAll('.chip').forEach(b => b.classList.toggle('act', b.dataset.f === filt));
  document.querySelectorAll('.pin').forEach(g => {
    const n = g.dataset.p, v = lv[n] || 0, on = !!rel && rel.parts.has(n);
    g.querySelector('.dot').style.fill = stColor(v); g.querySelector('.n').textContent = v;
    g.classList.toggle('on', on);
    g.classList.toggle('dim', !!rel && !on && !(sel.kind === 'part' && false));
    const cs = sel && sel.kind === 'combo';
    g.classList.toggle('need', on && cs && v < 5);
  });
  document.querySelectorAll('.card').forEach(el => {
    const c = DATA.combos.find(x => x.n === el.dataset.c), s = state(c), k = sKey(s.status);
    const pill = el.querySelector('.pill'); pill.textContent = s.status; pill.style.background = k;
    const m = el.querySelector('.meter div'); m.style.width = s.strength + '%'; m.style.background = k;
    el.querySelector('.pct').textContent = s.status === 'LOCKED' ? 'Locked: every part needs level 5' : `${s.strength}% of the full bonus`;
    el.querySelectorAll('.row').forEach(r => {
      const n = r.dataset.p, v = lv[n] || 0, top = 10;
      const bar = r.querySelector('.lv div'); bar.style.width = Math.min(100, v / top * 100) + '%'; bar.style.background = stColor(v);
      const num = r.querySelector('.num span'); num.textContent = v; num.style.color = stColor(v);
      r.classList.toggle('pickd', !!sel && sel.kind === 'part' && sel.id === n);
      r.classList.toggle('weakrow', s.status !== 'FULL' && s.weak.includes(n) && c.p.length > 1 && s.weak.length < c.p.length);
    });
    const need = c.p.filter(n => (lv[n] || 0) < s.tgt).map(n => `${n} ${lv[n] || 0}→${s.tgt}`);
    el.querySelector('.next').textContent = s.status === 'FULL' ? 'Every part is at 10: full bonus.' : `Next: ${need.join(', ')} → ${s.tgt === 5 ? 'unlocks at 50%' : s.tgt * 10 + '%'}`;
    el.classList.toggle('sel', !!sel && sel.kind === 'combo' && sel.id === c.n);
    el.classList.toggle('dim', !!rel && !rel.combos.has(c.n));
  });
  say(null);
}
build();
</script>
"""


def build_html(parts, combos, levels, theme, car=None):
    """parts = [{'n','c','top'}] (the parts combos use), combos = [{'n','b','p':[part names],'cats':'ER'}], levels = {part: level}.
    car = [{'n','c','top'}] for every car part: when given, the formula car with level pins is drawn above the cards."""
    names = [p["n"] for p in parts] + [p["n"] for p in (car or [])]
    data = {"parts": parts, "combos": combos, "levels": {n: int(levels.get(n, 0)) for n in names}}
    if car:
        data["car"] = car
    html = TEMPLATE.replace("__CARSVG_JS__", json.dumps(CAR_SVG).replace("</", "<\\/") if car else '""')
    for k, v in {"__TEXT__": theme["text"], "__CARD__": theme["card"], "__BORDER__": theme["border"], "__ACCENT__": theme["accent"]}.items():
        html = html.replace(k, v)
    return html.replace("__POS__", json.dumps(PIN_POS)).replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
