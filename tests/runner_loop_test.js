// Loads the whole recorder in a headless browser with the game's pages mocked, and checks the runner loop: ask for a test, create the room, set the lobby, start (or stop on a dry run).
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
let src = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
src = src.replace('var UPLOAD_URL = "";', 'var UPLOAD_URL = "https://script.example/exec";').replace('var UPLOAD_KEY = "";', 'var UPLOAD_KEY = "k";').replace("var DIRECT_RUNS = false;", "var DIRECT_RUNS = true;").replace('var RUNNER_MAP = "";', 'var RUNNER_MAP = "Albert Park Circuit";');
const stats = { car: ["engine", "handling", "aero", "reliability"], driver: ["pace", "focus", "control", "racecraft", "intellect", "nerve"], crew: ["tyre gun", "fuel rig", "mechanics", "calm"] };
const page = `<body><div id=root></div><script>
var S={},B={car:12,driver:18,crew:8},G=${JSON.stringify(stats)},mode='live',started=0,chassis='V1 CAPSULE';window.__chassis=()=>chassis;Object.keys(G).forEach(g=>G[g].forEach(n=>S[n]=1));window.__S=S;if(/[?&]pre=1/.test(location.search)){S.engine=8;S.handling=6}
function left(g){return B[g]-G[g].reduce((a,n)=>a+S[n]-1,0)}
function draw(){var h='';
 if(mode=='live')h='<button id=cr>Create room</button>';
 if(mode=='dialog')h='<button id=pv onclick="window.__m=(window.__m||[]).concat(1)">PRIVATEInvite-only</button><button id=sp2 onclick="window.__m=(window.__m||[]).concat(2)">SETUP POINTSLevel field</button><label>PLAYER SEATS: 4<input type=range min=1 max=4 value=4 id=seats></label><label>BOTS: 2<input type=range min=0 max=3 value=2></label><label>LAPS: 4<input type=range min=2 max=12 value=4 id=laps></label><select><option>Albert Park Circuit · PIT LANE</option></select><label><input type=checkbox> Pit racing</label><button id=cr2>Create room</button>';
 if(mode=='lobby'){h='<div>YOUR CAR</div><div>'+chassis+'</div><button class=ch>V1 CAPSULE</button><button class=ch>FORMULA</button><button>SOFT</button><button>MED</button><button>HARD</button>'+(/[?&]wx=1/.test(location.search)?'<button>INTER</button><button>WET</button>':'')+(/[?&]fc=(rain|dry|heavy)/.test(location.search)?'<div>FORECAST</div><div>'+({rain:'Rain all race',dry:'Dry all race',heavy:'Heavy rain'})[/[?&]fc=([a-z]+)/.exec(location.search)[1]]+'</div>':'');Object.keys(G).forEach(g=>{h+='<div>'+left(g)+' points left</div>';G[g].forEach(n=>{h+='<button aria-label="remove point from '+n+'">-</button><button aria-label="add point to '+n+'">+</button>'})});h+='<button id=ru>Ready up</button><button id=st>Start</button><button id=lv>Leave the room</button>'}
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
async function startViaMenu(p) {   // 5.8: the menu's "start" opens the campaign preview; "Start campaign" confirms it
  await p.evaluate(() => window.__menu["Test runner: start"]());
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some(b => b.textContent === "Start campaign"), null, { timeout: 5000 });
  await p.evaluate(() => [...document.querySelectorAll("button")].find(b => b.textContent === "Start campaign").click());
}
(async () => {
  const b = await chromium.launch();
  for (const dry of [true, false]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message)); p.on("console", m => { if (/error|fail/i.test(m.text())) console.log("CONSOLE", m.text()); });
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(() => {   // the userscript's grants
      window.__store = { pll_run_campaign: "sheet" }; window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); if (a.action === "request") { setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, none: true }) }), 5); return; } window.__asked = (window.__asked || []).concat(a.action);
        setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, item: { round: 1, planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }) }), 10); };
    });
    await p.goto("https://racing.mdesigns.dk/live");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    if (dry) await p.evaluate(`(window.__menu["Test runner: dry run (set up the lobby, do not start)"])()`); else await startViaMenu(p);
    for (let i = 0; i < 40 && (await p.evaluate(() => window.__mode())) !== (dry ? "lobby" : "race"); i++) await p.waitForTimeout(500);
    await p.waitForTimeout(dry ? 14000 : 500);
    const S = await p.evaluate(() => window.__S), form = await p.evaluate(() => window.__form), asked = await p.evaluate(() => window.__asked), started = await p.evaluate(() => window.__started());
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner));
    assert.deepStrictEqual(asked, dry ? ["next"] : ["next", "next"]);   // a real start asks once for the test and once more from the lobby, with the forecast (the weather check before every race)
    assert.strictEqual(await p.evaluate(() => window.__chassis()), "FORMULA");
    assert.deepStrictEqual(form, { laps: "6", seats: "1", m: "1,2" });
    assert.deepStrictEqual([S.engine, S.handling, S.pace, S.nerve, S["tyre gun"], S["fuel rig"]], [9, 5, 10, 10, 6, 4]);
    if (dry) { assert.strictEqual(started, 0); assert.strictEqual(rs.on, false); }
    else { assert.strictEqual(started, 1); assert.strictEqual(rs.stage, "racing"); assert.strictEqual(rs.on, true); }
    console.log(dry ? "dry run ok (lobby set, nothing started)" : "start ok (room built, race started)");
    await ctx.close();
  }
  // coming back to the room after a saved race: same room, same laps -> no new room form, just the setup and the start
  for (const sc of [{ name: "same room (lobby still holds the last test: engine 8, handling 6)", roomLaps: 6, wantForm: undefined, wantLeft: 0, pre: true }, { name: "different laps", roomLaps: 4, wantForm: { laps: "6", seats: "1", m: "1,2" }, wantLeft: 1 }]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript((roomLaps) => {
      window.__store = { pll_runner: JSON.stringify({ on: true, stage: "idle", item: null, count: 1, back: true, room: "ABC123", roomLaps, t: Date.now() }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); if (a.action === "request") { setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, none: true }) }), 5); return; } window.__asked = (window.__asked || []).concat(a.action);
        setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, item: { round: 2, planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }) }), 10); };
    }, sc.roomLaps);
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123&results=1" + (sc.pre ? "&pre=1" : ""));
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
    assert.strictEqual(rs.on, false); assert.strictEqual(left, 0, "the room is left open when a run completes (version 4.11 behaviour)"); assert.strictEqual(asked, undefined);
    assert.ok((await p.evaluate(() => window.__toLobby)) >= 1, "last race: pressed Back to lobby first");
    console.log("last race of a run ok (back in the room, left it open, asked for nothing more)");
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
  // Two races in the same page (it is no longer reloaded between races): the second race must not be counted as finished from the first one's recording, and the runner does not press anything while it records
  {
    const fx = JSON.parse(fs.readFileSync("tests/fixtures/new_map_race.json", "utf8")), K = "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||";
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([K]) => {
      window.__store = { pll_runner: JSON.stringify({ on: true, stage: "racing", item: { planId: "CAL1", key: K }, plan: null, count: 0, room: "ABC123", roomLaps: 6, laps: 6, prev: "", t: Date.now() }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window; window.__asked = [];
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__asked.push(a.action || (a.data ? "upload" : "check")); let r = { ok: true, shortId: "R1" };
        if (a.action === "next") r = { ok: true, item: { round: 2, planId: "CAL2", key: K, why: "x", map: "Albert Park Circuit" }, laps: 6 };
        else if (a.action === "runs") r = { ok: true, added: 1, duplicates: 0 }; else if (a.action === "guidance") r = { ok: false, error: "no" };
        setTimeout(() => o.onload({ status: 200, responseText: JSON.stringify(r) }), 10); };
      window.WebSocket = class { constructor(u) { this.url = u; this.readyState = 1; this.L = []; window.__ws = this; } addEventListener(t, f) { this.L.push(f); } send() {} };
      window.__early = new WebSocket("wss://racing.mdesigns.dk/rt?room=ABC123");
    }, [K]);
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123&results=1");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    const feed = () => p.evaluate(fxr => { const w = window.__early; w.send("{}");
      w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "ABC123", myIdx: 0, laps: 6, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) }));
      Object.assign(window.__pllRec, { hello: fxr.hello, snapshots: fxr.snapshots, events: fxr.events });
      w.L.forEach(f => f({ data: JSON.stringify(Object.assign({ type: "finish" }, fxr.finish)) })); }, fx);
    const rs = () => p.evaluate(() => JSON.parse(window.__store.pll_runner));
    await feed();
    for (let i = 0; i < 120 && !((await rs()).stage === "racing" && (await rs()).count === 1 && (await p.evaluate(() => window.__started())) === 1); i++) await p.waitForTimeout(500);
    let r1 = await rs();
    assert.strictEqual(r1.count, 1, "first race counted"); assert.strictEqual(r1.stage, "racing", "second race started in the same room");
    assert.ok((await p.evaluate(() => window.__toLobby)) >= 1, "pressed Back to lobby after the first race"); assert.ok(r1.prev, "the first race's recording is remembered");
    await p.waitForTimeout(6500);   // two runner ticks with the first race's finished recording still held
    r1 = await rs(); assert.strictEqual(r1.count, 1, "the held recording of the last race was not counted as this race"); assert.strictEqual(r1.stage, "racing");
    await p.waitForTimeout(1500); await feed();
    for (let i = 0; i < 30 && (await rs()).count < 2; i++) await p.waitForTimeout(500);
    r1 = await rs(); assert.strictEqual(r1.count, 2, "second race counted when it finished"); assert.strictEqual(r1.back, true);
    console.log("two races in one page ok (the last recording is not counted for the next race)");
    await ctx.close();
  }
  // the standard setup points: a row that does not use them stops the runner before any room is made and gives the claimed test back; an older sheet script is told apart from one that tried to fit
  for (const sc of [{ name: "the sheet fitted it and it still does not fit", reply: { released: 0 }, want: /uses 14\/18\/8 setup points but the standard is 12\/18\/8, and the sheet could not fit it/ },
                    { name: "an older sheet script", reply: {}, want: /older than this runner/ }]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([reply]) => {
      window.__store = { pll_run_campaign: "sheet" }; window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window; window.__posts = [];
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__posts.push(a); let r = { ok: true };
        if (a.action === "next") r = Object.assign({ ok: true, item: { round: 1, planId: "R1-3", key: "10|6|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }, reply);
        setTimeout(() => o.onload({ status: 200, responseText: JSON.stringify(r) }), 10); };
    }, [sc.reply]);
    await p.goto("https://racing.mdesigns.dk/live");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript=="  , "//"));
    await startViaMenu(p);
    for (let i = 0; i < 40 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner || "{}").on)) !== false; i++) await p.waitForTimeout(500);
    await p.waitForTimeout(1000);
    const text = await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join(" ")), posts = await p.evaluate(() => window.__posts);
    assert.ok(sc.want.test(text), sc.name + ": " + text);
    assert.strictEqual(await p.evaluate(() => window.__mode()), "live", "no room was made"); assert.strictEqual(await p.evaluate(() => window.__form), undefined);
    const nx = posts.find(x => x.action === "next"), rel = posts.find(x => x.action === "release");
    assert.strictEqual(nx.points, "12/18/8", "the runner tells the sheet its standard points"); assert.ok(/^runner-[a-z0-9]{4}$/.test(nx.who), "claims are made under the label plus this browser's id: " + nx.who);
    assert.ok(rel && rel.who === nx.who && rel.map === "Albert Park Circuit", "the claimed test is given back when the runner stops");
    console.log("standard points ok (" + sc.name + ")");
    await ctx.close();
  }
  // another runner holds the last open test: the runner waits and asks again instead of stopping; a plain "none" (the stop switch, a bad key) still stops it
  const fast = src.replace("var RUNNER_RETRY_MS = 45000", "var RUNNER_RETRY_MS = 1500");
  for (const sc of [{ name: "held by another runner", reply: { ok: true, none: true, retry: true, reason: "no test for Albert Park Circuit is free: 1 claimed by B-1 (1)" }, wantOn: true }, { name: "the stop switch", reply: { ok: true, none: true, reason: "the Runner switch on the Plan tab (B4) is set to STOP" }, wantOn: false }]) {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([reply]) => {
      window.__store = { pll_run_campaign: "sheet" }; window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window; window.__nexts = 0;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); let r = { ok: true };
        if (a.action === "next") { window.__nexts++; r = window.__nexts === 1 ? reply : { ok: true, item: { round: 1, planId: "R1-3", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }; }
        setTimeout(() => o.onload({ status: 200, responseText: JSON.stringify(r) }), 10); };
    }, [sc.reply]);
    await p.goto("https://racing.mdesigns.dk/live");
    await p.evaluate(fast.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    await startViaMenu(p);
    const text = () => p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join(" "));
    const on = () => p.evaluate(() => JSON.parse(window.__store.pll_runner || "{}").on);
    if (sc.wantOn) {
      for (let i = 0; i < 20 && !/waiting for a free test/.test(await text()); i++) await p.waitForTimeout(250);
      assert.ok(/waiting for a free test: .*claimed by B-1/.test(await text()), sc.name + ": " + await text()); assert.strictEqual(await on(), true, "still running while it waits");
      for (let i = 0; i < 40 && (await p.evaluate(() => window.__nexts)) < 2; i++) await p.waitForTimeout(250);
      assert.ok((await p.evaluate(() => window.__nexts)) >= 2, "it asked again"); assert.strictEqual(await on(), true);
      for (let i = 0; i < 40 && (await p.evaluate(() => window.__mode())) === "live"; i++) await p.waitForTimeout(250);
      assert.notStrictEqual(await p.evaluate(() => window.__mode()), "live", "and went on to build the room for the test it got");
    } else {
      for (let i = 0; i < 40 && (await on()) !== false; i++) await p.waitForTimeout(250);
      for (let i = 0; i < 20 && !/stopped: the Runner switch/.test(await text()); i++) await p.waitForTimeout(250);   // the panel redraws on its own timer
      assert.strictEqual(await on(), false); assert.ok(/stopped: the Runner switch/.test(await text()), await text()); assert.strictEqual(await p.evaluate(() => window.__nexts), 1);
    }
    console.log("retry ok (" + sc.name + ")");
    await ctx.close();
  }
  // a tyre campaign: the second setup is a 4-lap race but the room holds 6 laps, so the runner leaves the room and builds a new one with 4 laps; a campaign started from nothing builds its list from the sheet's baseline
  {
    const K = "9|5|1|1|10|1|1|1|1|10|%T||6|4|1|1|formula|Balanced|Balanced|Off", compare = { kind: "tyres", map: "Albert Park Circuit", points: "12/18/8", changes: "", chassis: "formula", seats: 1, bots: "", roomLaps: 6, repeats: 3, offsets: [0], lapList: [4, 6], source: "sheet", customKey: "", keys: null,
      items: [{ tag: "tyre soft @6", key: K.replace("%T", "soft"), laps: 6 }, { tag: "tyre soft @4", key: K.replace("%T", "soft"), laps: 4 }], total: 6 };
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([c]) => {
      window.__store = { pll_run_campaign: "tyres", pll_runner: JSON.stringify({ on: false, paused: true, stage: "idle", item: null, count: 3, room: "ABC123", roomLaps: 6, compare: c, t: Date.now(), runId: "x" }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window; window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); if (a.action === "request") { setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, none: true }) }), 5); return; } window.__asked = (window.__asked || []).concat(a.action); };
    }, [compare]);
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    await p.waitForTimeout(800); await p.waitForFunction(() => [...document.querySelectorAll("[data-pll-ui] button")].some(b => /^Resume/.test(b.textContent)), null, { timeout: 5000 }); await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui] button")].find(b => /^Resume/.test(b.textContent)).click());   // a campaign is paused when the page loads: Resume carries on from the room
    for (let i = 0; i < 80 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner).stage)) !== "racing"; i++) await p.waitForTimeout(500);
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner)), left = await p.evaluate(() => window.__left), form = await p.evaluate(() => window.__form);
    assert.strictEqual(left, 1, "left the 6-lap room: " + rs.lastReason); assert.strictEqual(form.laps, "4", "and made a 4-lap room: " + JSON.stringify(form));
    assert.strictEqual(rs.item.tag, "tyre soft @4"); assert.strictEqual(rs.item.laps, 4); assert.strictEqual(rs.on, true); assert.strictEqual(rs.stage, "racing"); assert.strictEqual(rs.roomLaps, 4, "the new room is a 4-lap room");
    assert.strictEqual((await p.evaluate(() => window.__asked || [])).filter(x => x === "next").length, 0, "a campaign with its list built asks the sheet for no test");
    console.log("tyre campaign ok (a different race length means a new room)");
    await ctx.close();
  }
  // the same campaign when the 6-lap room already fits: it keeps the room (nothing left, no new form)
  {
    const K = "9|5|1|1|10|1|1|1|1|10|soft||6|4|1|1|formula|Balanced|Balanced|Off", compare = { kind: "tyres", map: "Albert Park Circuit", points: "12/18/8", changes: "", chassis: "formula", seats: 1, bots: "", roomLaps: 6, repeats: 3, offsets: [0], lapList: [6], source: "sheet", customKey: "", keys: null,
      items: [{ tag: "tyre soft @6", key: K, laps: 6 }], total: 3 };
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([c]) => {
      window.__store = { pll_run_campaign: "tyres", pll_runner: JSON.stringify({ on: false, paused: true, stage: "idle", item: null, count: 1, room: "ABC123", roomLaps: 6, compare: c, t: Date.now(), runId: "x" }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window; window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); if (a.action === "request") { setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, none: true }) }), 5); return; } window.__asked = (window.__asked || []).concat(a.action); };
    }, [compare]);
    await p.goto("https://racing.mdesigns.dk/live?room=ABC123");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    await p.waitForTimeout(800); await p.waitForFunction(() => [...document.querySelectorAll("[data-pll-ui] button")].some(b => /^Resume/.test(b.textContent)), null, { timeout: 5000 }); await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui] button")].find(b => /^Resume/.test(b.textContent)).click());
    for (let i = 0; i < 80 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner).stage)) !== "racing"; i++) await p.waitForTimeout(500);
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner));
    assert.strictEqual(await p.evaluate(() => window.__left), 0, rs.lastReason); assert.strictEqual(await p.evaluate(() => window.__form), undefined); assert.strictEqual(rs.item.planId, "tyre soft @6, run 2/3"); assert.strictEqual(rs.stage, "racing"); assert.strictEqual(await p.evaluate(() => window.__started()), 1);
    console.log("tyre campaign ok (same race length keeps the room)");
    await ctx.close();
  }
  // a modes campaign started from the Ranked screen builds its list of 18 setups from the sheet's baseline (a preview, nothing claimed) and sets up the first one
  {
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(() => {
      window.__store = { pll_run_campaign: "modes" }; window.__posts = [];
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window;
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); if (a.action === "request") { setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, none: true }) }), 5); return; } window.__posts.push(a);
        setTimeout(() => o.onload({ responseText: JSON.stringify({ ok: true, item: { round: 1, planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", why: "x", map: "Albert Park Circuit" }, laps: 6 }) }), 10); };
    });
    await p.goto("https://racing.mdesigns.dk/live");
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
    await p.evaluate(() => window.__menu["Test runner: dry run (set up the lobby, do not start)"]());
    for (let i = 0; i < 60 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner || "{}").on)) !== false; i++) await p.waitForTimeout(500);
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner)), posts = await p.evaluate(() => window.__posts), S = await p.evaluate(() => window.__S);
    assert.strictEqual(rs.compare.kind, "modes"); assert.strictEqual(rs.compare.items.length, 18); assert.strictEqual(rs.compare.total, 54, "18 setups, 3 races each");
    assert.strictEqual(rs.compare.items[0].tag, "safe/conserve/defend off"); assert.deepStrictEqual(rs.plan.tactics, { aggression: "safe", pace: "conserve", defend: false });
    assert.ok(/dry run done/.test(rs.lastReason || ""), rs.lastReason); assert.deepStrictEqual(posts.map(x => x.action + (x.dry ? ":dry" : "")), ["next:dry"], "one preview of the baseline, no test claimed");
    assert.deepStrictEqual([S.engine, S.handling], [9, 5]);
    console.log("modes campaign ok (list built from the sheet's baseline)");
    await ctx.close();
  }
  // weather before every race: a rain test goes first when the lobby's forecast shows rain; a dry lobby carries on with the ordinary test; a request from the sheet comes before the campaign; a room with no rain tyres never stops the runner
  const KW = "9|5|1|1|10|1|1|1|1|10|%T||6|4|1|1|formula|Balanced|Balanced|Off";
  for (const sc of [
    { name: "rain lobby: the rain test", url: "?room=ABC123&fc=rain&wx=1", want: "rain tyre inter", tyre: "INTER", planId: "rain tyre inter, run 1/2" },
    { name: "dry lobby: the ordinary test", url: "?room=ABC123&fc=dry&wx=1", want: "tyre hard", tyre: "HARD", planId: "tyre hard, run 2/2" },
    { name: "a room with no weather: the ordinary test", url: "?room=ABC123", want: "tyre hard", tyre: "HARD", planId: "tyre hard, run 2/2" },
    { name: "a request from the sheet goes first", url: "?room=ABC123&fc=dry", want: "request", tyre: "MED", planId: "REQ-3-1", request: { key: KW.replace("%T", "medium"), planId: "REQ-3-1", laps: 6 } },
    { name: "a request for rain tyres in a room that has none: another test, no stop", url: "?room=ABC123", want: "tyre hard", tyre: "HARD", planId: "tyre hard, run 2/2", request: { key: KW.replace("%T", "inter"), planId: "REQ-4-1", laps: 6 }, once: true }
  ]) {
    const compare = { kind: "full", map: "Albert Park Circuit", points: "12/18/8", changes: "", chassis: "formula", seats: 1, bots: "", roomLaps: 6, repeats: 2, offsets: [0], lapList: [6], source: "sheet", customKey: "", keys: null, done: { 0: 1, 1: 0 }, cur: 0,
      items: [{ tag: "tyre hard", key: KW.replace("%T", "hard"), laps: 6 }, { tag: "rain tyre inter", key: KW.replace("%T", "inter"), laps: 6, wx: "rain" }], total: 4 };
    const ctx = await b.newContext(); const p = await ctx.newPage(); p.on("pageerror", e => console.log("PAGEERR", e.message));
    await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: page }));
    await p.addInitScript(([c, rq, once]) => {
      window.__store = { pll_run_campaign: "full", pll_runner: JSON.stringify({ on: false, paused: true, stage: "idle", item: null, count: 1, room: "ABC123", roomLaps: 6, compare: c, t: Date.now(), runId: "x" }) };
      window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
      window.GM_registerMenuCommand = (n, f) => { (window.__menu = window.__menu || {})[n] = f; }; window.unsafeWindow = window; window.__reqs = 0;
      document.addEventListener("click", e => { const t = e.target.closest && e.target.closest("button"); if (t && /^(SOFT|MED|HARD|INTER|WET)$/.test(t.textContent.trim())) window.__tyre = t.textContent.trim(); }, true);
      window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__posts = (window.__posts || []).concat([a]);
        let res = { ok: true, none: true };
        if (a.action === "request" && rq && (!once || window.__reqs === 0)) { window.__reqs++; res = { ok: true, request: true, item: { round: "REQ", planId: rq.planId, key: rq.key, why: "Request", map: "Albert Park Circuit" }, laps: rq.laps }; }
        setTimeout(() => o.onload({ responseText: JSON.stringify(res) }), 5); };
    }, [compare, sc.request || null, !!sc.once]);
    await p.goto("https://racing.mdesigns.dk/live" + sc.url);
    await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript=="  , "//"));
    await p.waitForTimeout(800); await p.waitForFunction(() => [...document.querySelectorAll("[data-pll-ui] button")].some(b => /^Resume/.test(b.textContent)), null, { timeout: 5000 }); await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui] button")].find(b => /^Resume/.test(b.textContent)).click());
    for (let i = 0; i < 80 && (await p.evaluate(() => JSON.parse(window.__store.pll_runner).stage)) !== "racing"; i++) await p.waitForTimeout(500);
    const rs = await p.evaluate(() => JSON.parse(window.__store.pll_runner)), posts = await p.evaluate(() => window.__posts || []);
    assert.strictEqual(rs.stage, "racing", "it started a race: " + (rs.lastReason || "")); assert.strictEqual(rs.on, true);
    assert.strictEqual(rs.item.tag, sc.want, sc.name + ": " + JSON.stringify(rs.item)); assert.strictEqual(rs.item.planId, sc.planId);
    assert.strictEqual(await p.evaluate(() => window.__tyre), sc.tyre, sc.name + ": the lobby's tyre"); assert.strictEqual(!!rs.item.request, !!sc.request && !sc.once);
    assert.ok(posts.some(x => x.action === "request"), "the sheet's Requests tab was looked at before the race");
    if (/rain lobby/.test(sc.name)) assert.ok(posts.some(x => x.action === "request" && x.weather === "rain" && x.wxOn === true && x.lobby === true), "and told the weather: " + JSON.stringify(posts[0]));
    console.log("weather ok (" + sc.name + ")");
    await ctx.close();
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
