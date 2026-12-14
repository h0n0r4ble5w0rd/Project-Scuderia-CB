// A busy sheet (its lock was taken for too long) is only a wait: the result stays queued, the panel says the sheet is busy instead of "Needs attention", and it is sent again by itself.
// (copied helpers from the delivery test)
// Where a finished race goes. A manual run (no test-runner map in Settings) is uploaded AND, when the sheet script says it sits in a test workbook, its runs are written straight into the
// map's tab, so a map the sheet has never seen gets its tabs. A league workbook only gets the upload; an older script is told apart and nothing is sent to it; runner mode sends only the runs.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//");
const fx = JSON.parse(fs.readFileSync("tests/fixtures/new_map_race.json", "utf8"));
const URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec", MAP = "Autódromo Hermanos Rodríguez";
const init = (store, rig, runReply) => `window.__store=${JSON.stringify(store)};window.GM_getValue=(k,d)=>(k in window.__store?window.__store[k]:d);window.GM_setValue=(k,v)=>{window.__store[k]=v};window.GM_registerMenuCommand=()=>{};
window.__posts=[];window.__rig=${JSON.stringify(rig)};window.__replies=${JSON.stringify(runReply)};
window.GM_xmlhttpRequest=o=>{const b=JSON.parse(o.data);window.__posts.push(b);const a=b.action;let r;
  if(a==="ping")r={ok:true,version:"x",sheet:"PLLRanked",rig:window.__rig,raceReceiptVersion:1};
  else if(a==="runs"){const q=window.__replies;r=q.length>1?q.shift():q[0];}
  else if(a==="guidance")r={ok:false,error:"no"};
  else r={ok:true,parts:1,shortId:"R0068"};
  setTimeout(()=>o.onload({status:200,responseText:JSON.stringify(r)}),5)};
window.WebSocket=class{constructor(u){this.url=u;this.readyState=1;this.L=[];window.__ws=this}addEventListener(t,f){this.L.push(f)}send(d){}};window.__early=new WebSocket("wss://racing.mdesigns.dk/rt?room=E");`;
async function finishRace(p) {
  await p.evaluate(src);
  await p.evaluate(fxr => {
    const w = window.__early; w.send("{}");
    w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) }));
    Object.assign(window.__pllRec, { hello: fxr.hello, snapshots: fxr.snapshots, events: fxr.events });
    w.L.forEach(f => f({ data: JSON.stringify(Object.assign({ type: "finish" }, fxr.finish)) }));
  }, fx);
  await p.waitForTimeout(2500);
  await p.evaluate(() => document.querySelectorAll("[data-pll-ui] details").forEach(d => { d.open = true; })); await p.waitForTimeout(1500);   // 5.8: the status lines sit under "Show details"
  return p.evaluate(() => ({ posts: window.__posts.map(b => b.action || (b.data ? "upload" : b.check ? "check" : "?")), runs: window.__posts.find(b => b.action === "runs") || null,
    ui: [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join("\n") }));
}
(async () => {
  const b = await chromium.launch();
  const open = async (store, rig, reply) => { const p = await (await b.newContext()).newPage(); p.errs = []; p.on("pageerror", e => p.errs.push(e.message));
    await p.route("https://racing.mdesigns.dk/**", r => r.fulfill({ contentType: "text/html", body: "<body></body>" })); await p.addInitScript(init(store, rig, reply)); await p.goto("https://racing.mdesigns.dk/live"); return p; };
  const base = { pll_app_url: URL, pll_app_key: "k", pll_run_map: "Albert Park Circuit", pll_run_direct: true };
  const ok = { ok: true, added: 1, duplicates: 0, newMaps: [MAP], planTicked: 0, errors: [] };
  const busy = { ok: false, error: "sheet busy", busy: true, retryAfter: 60 };
  const oldBusy = { ok: false, error: "Exception: Lock timeout: another process was holding the lock for too long." };
  const queue = p => p.evaluate(() => (window.__store.pll_run_upload_queue_v1 || []).map(j => ({ state: j.state, busy: !!j.busy, busyTries: j.busyTries || 0, reason: j.reason, wait: (j.retryAt || 0) - Date.now() })));
  // 1. the new script says it is busy: the race stays queued, waits seconds (not minutes), and nothing says "Needs attention"
  let p = await open(base, true, [busy, ok]), r = await finishRace(p), q = await queue(p);
  assert.strictEqual(q.length, 1, JSON.stringify(q)); assert.strictEqual(q[0].state, "waiting"); assert.strictEqual(q[0].busy, true); assert.strictEqual(q[0].busyTries, 1);
  assert.ok(q[0].wait > 0 && q[0].wait <= 20500, "first retry within 20 seconds, got " + q[0].wait);
  assert.match(r.ui, /Sheet busy/); assert.doesNotMatch(r.ui, /Needs attention/); assert.match(r.ui, /the sheet is busy; trying again in 20 s/); assert.deepStrictEqual(p.errs, []);
  // 2. the same race goes through at the next try, the queue empties, and the busy wait leaves no trace
  await p.evaluate(() => { const q = window.__store.pll_run_upload_queue_v1; q[0].retryAt = 0; window.__store.pll_run_upload_queue_v1 = q; });
  await p.waitForTimeout(11500);
  q = await queue(p); assert.strictEqual(q.length, 0, "sent on the retry: " + JSON.stringify(q));
  assert.strictEqual(await p.evaluate(() => window.__posts.filter(b => b.action === "runs").length), 2);
  // 3. an older script reports the lock as an exception text: the same quiet wait, even though it never sent receipts' words
  p = await open(base, true, [oldBusy]); r = await finishRace(p); q = await queue(p);
  assert.strictEqual(q[0].state, "waiting"); assert.strictEqual(q[0].busy, true); assert.match(r.ui, /Sheet busy/); assert.doesNotMatch(r.ui, /Needs attention/);
  // 4. the waits grow: after the fifth busy answer the race is parked for a person, with the reason in words
  p = await open(base, true, [busy]); r = await finishRace(p);
  for (let i = 0; i < 5; i++) {
    await p.evaluate(() => { const q = window.__store.pll_run_upload_queue_v1; if (q[0]) { q[0].retryAt = 0; window.__store.pll_run_upload_queue_v1 = q; } });
    await p.waitForTimeout(10800);
  }
  q = await queue(p); assert.strictEqual(q[0].state, "review", JSON.stringify(q)); assert.match(q[0].reason, /stayed busy/);
  await p.evaluate(() => document.querySelectorAll("[data-pll-ui] details").forEach(d => { d.open = true; })); await p.waitForTimeout(600);
  const ui = await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join("\n")); assert.match(ui, /Needs attention/);
  // 5. any other refusal is still a problem to look at, as before
  p = await open(base, true, [{ ok: false, error: "no runs" }]); r = await finishRace(p); q = await queue(p);
  assert.strictEqual(q[0].state, "review"); assert.match(r.ui, /Needs attention/);
  console.log("recorder busy-sheet test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
