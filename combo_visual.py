"""Interactive part -> combo map rendered as one self-contained HTML page (no Streamlit imports, so it can be tested)."""
from __future__ import annotations

import json

TEMPLATE = r"""
<div id="root"></div>
<style>
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:__TEXT__}
  #wrap{position:relative;display:grid;grid-template-columns:minmax(210px,1fr) 70px minmax(230px,1.1fr);gap:0;padding:4px 2px}
  @media (max-width:560px){#wrap{grid-template-columns:minmax(0,1fr) 34px minmax(0,1.05fr)}.part{padding:4px 5px;gap:4px;font-size:12px}}
  #lines{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}
  .col{display:flex;flex-direction:column;gap:6px;z-index:1}
  .hd{font-size:11px;letter-spacing:.07em;text-transform:uppercase;opacity:.65;margin:0 0 2px}
  .part{display:flex;align-items:center;gap:6px;background:__CARD__;border:1px solid __BORDER__;border-radius:10px;padding:5px 8px;cursor:pointer;transition:opacity .15s,border-color .15s}
  .part .cat{font-size:10px;font-weight:700;border-radius:5px;padding:1px 5px;background:__BORDER__}
  .part .nm{flex:1;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .part .lv{font-weight:800;font-size:14px;min-width:26px;text-align:center}
  .part button{width:22px;height:22px;border-radius:6px;border:1px solid __BORDER__;background:transparent;color:inherit;cursor:pointer;font-size:14px;line-height:1;padding:0}
  .part button:hover{background:__BORDER__}
  .combo{background:__CARD__;border:1px solid __BORDER__;border-radius:12px;padding:8px 10px;cursor:pointer;transition:opacity .15s,border-color .15s}
  .combo .top{display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:700}
  .pill{font-size:10px;color:#fff;border-radius:999px;padding:2px 8px}
  .bar{height:6px;border-radius:4px;background:__BORDER__;margin:6px 0 2px;overflow:hidden}
  .bar div{height:100%;transition:width .25s}
  .sub{font-size:11px;opacity:.75}
  .dim{opacity:.25}
  .sel{border-color:__ACCENT__ !important;box-shadow:0 0 0 1px __ACCENT__}
  #detail{margin-top:10px;background:__CARD__;border:1px solid __BORDER__;border-radius:12px;padding:10px 12px;font-size:13px;min-height:74px}
  #detail b{font-size:14px}
  #bar2{display:flex;gap:8px;align-items:center;margin-bottom:8px;font-size:12px;opacity:.9;flex-wrap:wrap}
  #bar2 button{border:1px solid __BORDER__;background:transparent;color:inherit;border-radius:8px;padding:3px 10px;cursor:pointer}

  #carwrap{position:relative;background:__CARD__;border:1px solid __BORDER__;border-radius:14px;padding:8px 10px 6px;margin-bottom:10px;
    --line:__BORDER__;--body1:__CARD__;--body2:__BORDER__;--tyre:#0e1115;--rim:#39414b}
  #car{width:100%;height:auto;display:block;max-height:250px}
  #cartip{display:flex;justify-content:space-between;gap:10px;align-items:center;font-size:12px;min-height:22px;flex-wrap:wrap}
  #cartip .leg{display:flex;gap:10px;opacity:.9}
  #cartip .leg i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px;vertical-align:0}
  .z{cursor:pointer;--g:.15;--c:#8a94a3;filter:drop-shadow(0 0 calc(var(--g) * 9px) var(--c));transition:filter .25s}
  .z path,.z rect,.z circle,.z ellipse{fill:var(--c);fill-opacity:calc(.05 + var(--g) * .6);stroke:var(--c);stroke-opacity:calc(.3 + var(--g) * .7);stroke-width:1.4;transition:fill-opacity .25s,stroke-opacity .25s}
  .z .ln{fill:none;stroke-width:1.6}
  .z .lnw{fill:none;stroke-width:4;stroke-linecap:round;stroke-linejoin:round;stroke-opacity:calc(.35 + var(--g) * .65)}
  .z .ring{fill:none;stroke-width:7}
  .z .dot{fill:var(--c);fill-opacity:1;stroke:none}
  .z .flow{fill:none;stroke-width:2.6;stroke-linecap:round;stroke-dasharray:12 9;animation:fl 1.3s linear infinite}
  .z.hot{animation:pu 1.6s ease-in-out infinite}
  .z.need{animation:pu .9s ease-in-out infinite}
  .z.need path,.z.need rect,.z.need circle,.z.need ellipse{stroke-dasharray:5 3}
  @keyframes pu{50%{opacity:.5}}
  @keyframes fl{to{stroke-dashoffset:-42}}
</style>
<script>
const DATA = __DATA__;
const LV0 = Object.assign({}, DATA.levels);
let lv = Object.assign({}, DATA.levels);
let sel = null;   // {kind:'part'|'combo', id:string}
const CAT = {E:'Engine',H:'Handling',A:'Aero',R:'Reliability',P:'Pit'};
const col = v => v >= 10 ? '#2E9E5B' : v >= 5 ? '#E0A100' : '#C0392B';
function comboState(c){
  const low = Math.min(...c.p.map(n => lv[n] || 0));
  const strength = low >= 5 ? Math.min(100, low * 10) : 0;
  const status = low >= 10 ? 'FULL' : low >= 5 ? 'ACTIVE' : 'LOCKED';
  return {low, strength, status};
}
function build(){
  const root = document.getElementById('root');
  const partRows = DATA.parts.map(p => `
    <div class="part" data-part="${p.n}">
      <span class="cat">${p.c}</span><span class="nm" title="${CAT[p.c]||''}">${p.n}</span>
      <button data-d="-1" title="Lower">−</button><span class="lv"></span><button data-d="1" title="Raise">+</button>
    </div>`).join('');
  const comboRows = DATA.combos.map(c => `
    <div class="combo" data-combo="${c.n}">
      <div class="top"><span>${c.n}</span><span class="pill"></span></div>
      <div class="bar"><div></div></div>
      <div class="sub"></div>
    </div>`).join('');
  root.innerHTML = `
    ${DATA.car ? `<div id="carwrap">__CARSVG__<div id="cartip"><span id="tiptxt">Hover a part. Click it to follow its combos.</span><span class="leg"><span><i style="background:#E5484D"></i>Engine</span><span><i style="background:#30A46C"></i>Handling</span><span><i style="background:#3E8EF7"></i>Aero</span><span><i style="background:#F5A524"></i>Reliability</span><span><i style="background:#A78BFA"></i>Pit</span></span></div></div>` : ''}
    <div id="bar2"><span>Click a part or combo to follow its links. Use − and + to try levels.</span><button id="reset">Reset levels</button></div>
    <div id="wrap">
      <svg id="lines"></svg>
      <div class="col" id="pcol"><div class="hd">Parts</div>${partRows}</div>
      <div></div>
      <div class="col" id="ccol"><div class="hd">Combos</div>${comboRows}</div>
    </div>
    <div id="detail">Pick a combo to see what it needs.</div>`;
  root.querySelectorAll('.part').forEach(el => {
    el.addEventListener('click', e => {
      const b = e.target.closest('button');
      const n = el.dataset.part, p = DATA.parts.find(x => x.n === n);
      if (b){ lv[n] = Math.max(0, Math.min(p.top, (lv[n]||0) + Number(b.dataset.d))); render(); return; }
      sel = (sel && sel.kind === 'part' && sel.id === n) ? null : {kind:'part', id:n}; render();
    });
  });
  root.querySelectorAll('.combo').forEach(el => el.addEventListener('click', () => {
    const n = el.dataset.combo;
    sel = (sel && sel.kind === 'combo' && sel.id === n) ? null : {kind:'combo', id:n}; render();
  }));
  document.getElementById('reset').addEventListener('click', () => { lv = Object.assign({}, LV0); render(); });
  window.addEventListener('resize', drawLines);
}
function related(){
  if (!sel) return {parts:null, combos:null};
  if (sel.kind === 'combo'){ const c = DATA.combos.find(x => x.n === sel.id); return {parts:new Set(c.p), combos:new Set([c.n])}; }
  const cs = DATA.combos.filter(c => c.p.includes(sel.id));
  return {parts:new Set([sel.id].concat(...cs.map(c => c.p))), combos:new Set(cs.map(c => c.n))};
}
function render(){
  const rel = related();
  document.querySelectorAll('.part').forEach(el => {
    const n = el.dataset.part, v = lv[n] || 0;
    el.querySelector('.lv').textContent = v; el.querySelector('.lv').style.color = col(v);
    el.classList.toggle('dim', !!rel.parts && !rel.parts.has(n));
    el.classList.toggle('sel', !!sel && sel.kind === 'part' && sel.id === n);
  });
  document.querySelectorAll('.combo').forEach(el => {
    const c = DATA.combos.find(x => x.n === el.dataset.combo), s = comboState(c), k = s.status === 'FULL' ? '#2E9E5B' : s.status === 'ACTIVE' ? '#E0A100' : '#C0392B';
    const pill = el.querySelector('.pill'); pill.textContent = s.status; pill.style.background = k;
    const bar = el.querySelector('.bar div'); bar.style.width = s.strength + '%'; bar.style.background = k;
    el.querySelector('.sub').textContent = `${s.strength}% · improves ${c.cats.split('').map(x => CAT[x]).join(' + ')}`;
    el.classList.toggle('dim', !!rel.combos && !rel.combos.has(c.n));
    el.classList.toggle('sel', !!sel && sel.kind === 'combo' && sel.id === c.n);
  });
  detail(); drawLines(); paintCar();
}
const CC = {E:'#E5484D',H:'#30A46C',A:'#3E8EF7',R:'#F5A524',P:'#A78BFA'};
function paintCar(){
  if (!DATA.car) return;
  const rel = related(), cs = sel && sel.kind === 'combo' ? DATA.combos.find(x => x.n === sel.id) : null;
  document.querySelectorAll('#car .z').forEach(z => {
    const n = z.dataset.z, p = DATA.car.find(x => x.n === n);
    if (!p){ z.style.setProperty('--g', 0.05); return; }
    let g, c = CC[p.c] || '#8a94a3', cls = '';
    const v = lv[n] || 0, base = Math.min(1, v / (p.top || 10));
    if (!sel){ g = 0.12 + 0.55 * base; }
    else if (rel.parts && rel.parts.has(n)){
      if (cs && v < 5){ g = 0.95; c = '#FF5A5F'; cls = 'need'; }
      else if (sel.kind === 'part' && sel.id !== n){ g = 0.7; }
      else { g = 1; cls = 'hot'; }
    } else { g = 0.04; }
    z.style.setProperty('--g', g); z.style.setProperty('--c', c);
    z.classList.toggle('hot', cls === 'hot'); z.classList.toggle('need', cls === 'need');
  });
  const tip = document.getElementById('tiptxt');
  if (tip) tip.textContent = sel ? (sel.kind === 'combo' ? `${sel.id}: lit parts are what it uses. A red pulse means below level 5.` : `${sel.id} and the combos it feeds.`) : 'Hover a part. Click it to follow its combos.';
}
function wireCar(){
  const tip = document.getElementById('tiptxt'); if (!tip) return;
  const say = z => { const n = z.dataset.z, p = DATA.car.find(x => x.n === n); return p ? `${n} · ${CAT[p.c]} · level ${lv[n]||0}` + (DATA.parts.find(x => x.n === n) ? '' : ' · not in a combo') : n; };
  document.querySelectorAll('#car .z').forEach(z => {
    z.addEventListener('mouseenter', () => { tip.textContent = say(z); });
    z.addEventListener('mouseleave', () => { tip.textContent = sel ? (sel.kind === 'combo' ? `${sel.id}: glowing parts are what it needs. Red pulse = below level 5.` : `${sel.id} and the combos it feeds.`) : 'Hover a part. Click it to follow its combos.'; });
    z.addEventListener('click', () => {
      const n = z.dataset.z; if (!DATA.parts.find(x => x.n === n)) return;
      sel = (sel && sel.kind === 'part' && sel.id === n) ? null : {kind:'part', id:n}; render();
    });
  });
}
function detail(){
  const d = document.getElementById('detail');
  if (!sel){ d.innerHTML = 'Pick a combo to see what it needs, or a part to see which combos it feeds.'; return; }
  if (sel.kind === 'combo'){
    const c = DATA.combos.find(x => x.n === sel.id), s = comboState(c);
    const tgt = s.low < 5 ? 5 : Math.min(10, s.low + 1);
    const need = c.p.filter(n => (lv[n]||0) < tgt).map(n => `${n} ${lv[n]||0}→${tgt}`);
    d.innerHTML = `<b>${c.n}</b> — ${s.strength}% of full bonus<br>${c.b}<br>` +
      `<span class="sub">Base: each part also improves its own category (${c.p.map(n => `${n} = ${CAT[DATA.parts.find(x => x.n === n).c]}`).join(', ')}).</span><br>` +
      (s.low >= 10 ? 'Every part is at 10: full bonus.' : `Next: ${need.join(', ')} → ${tgt === 5 ? 'unlocks at 50%' : (tgt * 10) + '%'}`);
  } else {
    const p = DATA.parts.find(x => x.n === sel.id), cs = DATA.combos.filter(c => c.p.includes(p.n));
    d.innerHTML = `<b>${p.n}</b> (${CAT[p.c]}) at level ${lv[p.n]||0}<br>` +
      (cs.length ? 'Feeds: ' + cs.map(c => `${c.n} (${comboState(c).strength}%)`).join(', ') : 'Not part of any combo.');
  }
}
function drawLines(){
  const svg = document.getElementById('lines'), wrap = document.getElementById('wrap');
  if (!svg || !wrap) return;
  const w = wrap.getBoundingClientRect(); svg.setAttribute('viewBox', `0 0 ${w.width} ${w.height}`);
  const rel = related(); let out = '';
  DATA.combos.forEach(c => {
    const ce = document.querySelector(`.combo[data-combo="${c.n}"]`).getBoundingClientRect(), s = comboState(c);
    const k = s.status === 'FULL' ? '#2E9E5B' : s.status === 'ACTIVE' ? '#E0A100' : '#C0392B';
    c.p.forEach(n => {
      const pe = document.querySelector(`.part[data-part="${n}"]`).getBoundingClientRect();
      const x1 = pe.right - w.left, y1 = pe.top + pe.height/2 - w.top, x2 = ce.left - w.left, y2 = ce.top + ce.height/2 - w.top, mx = (x1 + x2) / 2;
      const on = !rel.combos || (rel.combos.has(c.n) && rel.parts.has(n));
      out += `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${k}" stroke-width="${on ? 2.4 : 1}" opacity="${on ? 0.95 : 0.12}"/>`;
    });
  });
  svg.innerHTML = out;
}
build(); wireCar(); render();
setTimeout(drawLines, 60);
</script>
"""


def build_html(parts, combos, levels, theme, car=None):
    """parts = [{'n','c','top'}], combos = [{'n','b','p':[part names],'cats':'ER'}], levels = {part: level}.
    car = [{'n','c','top'}] for every car part: when given, a glowing formula car is drawn above the map."""
    names = [p["n"] for p in parts] + [p["n"] for p in (car or [])]
    data = {"parts": parts, "combos": combos, "levels": {n: int(levels.get(n, 0)) for n in names}}
    if car:
        data["car"] = car
    html = TEMPLATE
    if car:
        from pll_car import CAR_SVG
        html = html.replace("__CARSVG__", CAR_SVG)
    for k, v in {"__TEXT__": theme["text"], "__CARD__": theme["card"], "__BORDER__": theme["border"], "__ACCENT__": theme["accent"]}.items():
        html = html.replace(k, v)
    return html.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
