// Loads the whole recorder in a headless browser with the game's pages mocked, and checks the runner loop: ask for a test, create the room, set the lobby, start (or stop on a dry run).
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
let src = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
src = src.replace('var UPLOAD_URL = "";', 'var UPLOAD_URL = "https://script.example/exec";').replace('var UPLOAD_KEY = "";', 'var UPLOAD_KEY = "k";').replace("var DIRECT_RUNS = false;", "var DIRECT_RUNS = true;").replace('var RUNNER_MAP = "";', 'var RUNNER_MAP = "Albert Park Circuit";');
const stats = { car: ["engine", "handling", "aero", "reliability"], driver: ["pace", "focus", "control", "racecraft", "intellect", "nerve"], crew: ["tyre gun", "fuel rig", "mechanics", "calm"] };
const page = `<body><div id=root></div><script>
var S={},B={car:12,driver:18,crew:8},G=${JSON.stringify(stats)},mode='live',started=0,chassis='V1 CAPSULE';window.__chassis=()=>chassis;Object.keys(G).forEach(g=>G[g].forEach(n=>S[n]=1));window.__S=S;
function left(g){return B[g]-G[g].reduce((a,n)=>a+S[n]-1,0)}
function draw(){var h='';
 if(mode=='live')h='<button id=cr>Create room</button>';
 if(mode=='dialog')h='<button id=pv onclick="window.__m=(window.__m||[]).concat(1)">PRIVATEInvite-only</button><button id=sp2 onclick="window.__m=(window.__m||[]).concat(2)">SETUP POINTSLevel field</button><label>PLAYER SEATS: 4<input type=range min=1 max=4 value=4 id=seats></label><label>BOTS: 2<input type=range min=0 max=3 value=2></label><label>LAPS: 4<input type=range min=2 max=12 value=4 id=laps></label><select><option>Albert Park Circuit · PIT LANE</option></select><label><input type=checkbox> Pit racing</label><button id=cr2>Create room</button>';
 if(mode=='lobby'){h='<div>YOUR CAR</div><div>'+chassis+'</div><button class=ch>V1 CAPSULE</button><button class=ch>FORMULA</button><button>SOFT</button><button>MED</button><button>HARD</button>';Object.keys(G).forEach(g=>{h+='<div>'+left(g)+' points left</div>';G[g].forEach(n=>{h+='<button aria-label="remove point from '+n+'">-</button><button aria-label="add point to '+n+'">+</button>'})});h+='<button id=ru>Ready up</button><button id=st>Start</button><button id=lv>Leave the room</button>'}
 if(mode=='race')h='<div>LIVE RACE</div>';
 if(mode=='results')h='<canvas id=cv width=1071 height=1904 style="width:536px;height:953px;display:block"></canvas>';
 document.getElementById('root').innerHTML=h;
 var q=id=>document.getElementById(id);
 var cv=document.getElementById('cv');
 if(cv){var W=cv.width,H=cv.height,aw=Math.min(430,(W-104)/2),lob={x:(W-(2*aw+24))/2,y:H-215+(215-88)/2,w:aw,h:88},lv={x:lob.x+aw+24,y:lob.y,w:aw,h:88},hit=null;  // the game's own geometry for the finished screen
  var pt=e=>{var r=cv.getBoundingClientRect();return{x:(e.clientX-r.left)*W/r.width,y:(e.clientY-r.top)*H/r.height}},inR=(p,r)=>p.x>=r.x&&p.x<=r.x+r.w&&p.y>=r.y&&p.y<=r.y+r.h;
  cv.onpointerdown=e=>{var p=pt(e);hit=inR(p,lob)?'lobby':inR(p,lv)?'leave':null};
  cv.onpointerup=e=>{var p=pt(e),h=inR(p,lob)?'lobby':inR(p,lv)?'leave':null;if(h&&h==hit){if(h=='lobby'){window.__toLobby=(window.__toLobby||0)+1;if(!window.__lobbyPending){window.__lobbyPending=1;setTimeout(()=>{if(!window.__noWayBack){mode='lobby';draw()}},1200)}}else{window.__leaveClicks=(window.__leaveClicks||0)+1;mode='live';draw()}}hit=null}
 }
 if(q('cr'))q('cr').onclick=()=>{mode='dialog';draw()};
 if(q('cr2'))q('cr2').onclick=()=>{window.__form={laps:q('laps').value,seats:q('seats').value,m:(window.__m||[]).join()};mode='lobby';draw()};
 if(q('lv'))q('lv').onclick=()=>{window.__left++;mode='live';draw()};
 if(q('st'))q('st').onclick=()=>{started++;mode='race';draw()};
 document.querySelectorAll('button.ch').forEach(b=>b.onclick=()=>{chassis=b.textContent;draw()});
 document.querySelectorAll('button[aria-label]').forEach(b=>b.onclick=()=>{var m=/^(add|remove) point (?:to|from) (.+)$/.exec(b.getAttribute('aria-label'));var n=m[2],g=Object.keys(G).find(k=>G[k].includes(n));
  if(m[1]=='add'&&S[n]<10&&left(g)>0)S[n]++;if(m[1]=='remove'&&S[n]>1)S[n]--;var y=scrollY;draw()})}
if(/[?&]room=/.test(location.search))mode='lobby';if(/[?&]results=1/.test(location.search))mode='results';window.__noWayBack=/[?&]noway=1/.test(location.search);window.__left=0;window.__mode=()=>mode;window.__started=()=>started;draw();</script></body>`;
(async () => {
  const b = await chromium.launch();
  for (const dry of [true, false]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message)); p.on("console", m => { if (/error|fail/i.test(m.text())) console.log("CONSOLE", m.text()); });
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(() => {   // the userscript's grants
      window.__store = {}; window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__asked = (window.__asked || []).concat(a.action);
        setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, item: { round: 1, planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }) }), 10); };
    });
    await p.goto("https://racing.mdesigns.dk/live");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    await p.evaluate(`(window.__menu["Test runner: ${dry ? "dry run (set up the lobby, do not start)" : "start"}"])()`);
    for (let i = 0; i < 40 && (await p.evaluate(() => window.__mode())) !== (dry ? "lobby" : "race"); i++) await p.waitForTimeout(500);
    await p.waitForTimeout(dry ? 14000 : 500);
    const S = await p.evaluate(() => window.__S), form = await p.evaluate(() => window.__form), asked = await p.evaluate(() => window.__asked), started = await p.evaluate(() => window.__started());
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner));
    assert.deepStrictEqual(asked, ["next"]);
    assert.strictEqual(await p.evaluate(() => window.__chassis()), "FORMULA");
    assert.deepStrictEqual(form, { laps: "6", seats: "1", m: "1,2" });
    assert.deepStrictEqual([S.engine, S.handling, S.pace, S.nerve, S["tyre gun"], S["fuel rig"]], [9, 5, 10, 10, 6, 4]);
    if (dry) { assert.strictEqual(started, 0); assert.strictEqual(rs.on, false); }
    else { assert.strictEqual(started, 1); assert.strictEqual(rs.stage, "racing"); assert.strictEqual(rs.on, true); }
    console.log(dry ? "dry run ok (lobby set, nothing started)" : "start ok (room built, race started)");
    await ctx.close();
  }
  // coming back to the room after a saved race: same room, same laps -> no new room form, just the setup and the start
  for (const sc of [{ name: "same room", roomLaps: 6, wantForm: undefined, wantLeft: 0 }, { name: "different laps", roomLaps: 4, wantForm: { laps: "6", seats: "1", m: "1,2" }, wantLeft: 1 }]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript((roomLaps) => {
      window.__store = { pll_runner: JSON.stringify({ on: true, stage: "idle", item: null, count: 1, back: true, room: "ABC123", roomLaps, t: Date.now() }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__asked = (window.__asked || []).concat(a.action);
        setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, item: { round: 2, planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }) }), 10); };
    }, sc.roomLaps);
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123&results=1");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    for (let i = 0; i < 60 && (await p.evaluate(() => window.__mode())) !== "race"; i++) await p.waitForTimeout(500);
    const form = await p.evaluate(() => window.__form), left = await p.evaluate(() => window.__left), started = await p.evaluate(() => window.__started());
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner)), S = await p.evaluate(() => window.__S);
    assert.deepStrictEqual(form, sc.wantForm, sc.name + ": room form");
    assert.strictEqual(left, sc.wantLeft, sc.name + ": times the room was left");
    assert.ok((await p.evaluate(() => window.__toLobby)) >= 1, sc.name + ": pressed Back to lobby on the results screen");
    assert.strictEqual(await p.evaluate(() => window.__leaveClicks || 0), 0, sc.name + ": never pressed Leave on the results screen");
    assert.strictEqual(started, 1, sc.name + ": started");
    assert.strictEqual(rs.stage, "racing"); assert.strictEqual(rs.back, false); assert.strictEqual(rs.count, 1);
    assert.deepStrictEqual([S.engine, S.handling, S.pace], [9, 5, 10]);
    console.log("return to the room ok: " + sc.name);
    await ctx.close();
  }
  // the room is gone: the runner stops waiting and builds a new one; the last race of a run leaves the room it came back to
  {
    const ctx = await b.newContext(); const p = await ctx.newPage();
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(() => {
      window.__store = { pll_runner: JSON.stringify({ on: true, stage: "idle", item: null, count: 6, back: true, closing: true, room: "ABC123", roomLaps: 6, t: Date.now() }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window; window.GM_xmlhttpRequest = o => { window.__asked = (window.__asked || []).concat("x"); };
    });
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123&results=1");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    for (let i = 0; i < 20 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner).on)); i++) await p.waitForTimeout(500);
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner)), left = await p.evaluate(() => window.__left), asked = await p.evaluate(() => window.__asked);
    assert.strictEqual(rs.on, false); assert.strictEqual(left, 1); assert.strictEqual(asked, undefined);
    assert.ok((await p.evaluate(() => window.__toLobby)) >= 1, "last race: pressed Back to lobby first");
    console.log("last race of a run ok (back in the room, left it, asked for nothing more)");
    await ctx.close();
  }
  // Back to lobby does nothing (the room is gone): after its time is up the runner leaves for the Ranked screen and carries on from there
  {
    const ctx = await b.newContext(); const p = await ctx.newPage();
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(() => {
      window.__store = { pll_runner: JSON.stringify({ on: true, stage: "idle", item: null, count: 1, back: true, room: "ABC123", roomLaps: 6, t: Date.now() - 57500 }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window; window.GM_xmlhttpRequest = o => {};
    });
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123&results=1&noway=1");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    for (let i = 0; i < 20 && /room=/.test(p.url()); i++) await p.waitForTimeout(500);
    assert.ok(!/room=/.test(p.url()), "no way back: went to the Ranked screen, at " + p.url());
    console.log("no way back ok (gave up after its time and went to the Ranked screen)");
    await ctx.close();
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
