// A race the recorder missed the start of (no player slot: paused or joined late) has no result to send. It is skipped with a plain note, nothing is queued, and entries parked by older versions are cleared.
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
async function finishRace(p, noMe) {
  await p.evaluate(src);
  await p.evaluate(([fxr, noMe]) => {
    const w = window.__early; w.send("{}");
    w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) }));
    Object.assign(window.__pllRec, { hello: noMe ? Object.assign({}, fxr.hello, { myIdx: null, youStats: null, perspectives: [] }) : fxr.hello, snapshots: fxr.snapshots, events: fxr.events });
    w.L.forEach(f => f({ data: JSON.stringify(Object.assign({ type: "finish" }, fxr.finish)) }));
  }, [fx, !!noMe]);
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
  const queue = p => p.evaluate(() => (window.__store.pll_run_upload_queue_v1 || []).map(j => ({ id: j.id, state: j.state, reason: j.reason })));
  // 1. a race with no player slot: skipped with a plain note, nothing queued, nothing sent, and the panel does not ask for attention
  let p = await open(base, true, [ok]), r = await finishRace(p, true), q = await queue(p);
  assert.deepStrictEqual(q, [], "nothing is queued: " + JSON.stringify(q));
  assert.ok(!r.posts.includes("runs"), "no result was sent: " + JSON.stringify(r.posts));
  assert.match(r.ui, /Race skipped: the recorder missed its own start/); assert.doesNotMatch(r.ui, /Needs attention|rejected/); assert.deepStrictEqual(p.errs, []);
  // 2. an ordinary race still goes through, so the skip is only for the missing-player case
  p = await open(base, true, [ok]); r = await finishRace(p, false); q = await queue(p);
  assert.ok(r.posts.includes("runs"), "a normal race is still sent"); assert.deepStrictEqual(q, []); assert.doesNotMatch(r.ui, /Race skipped/);
  // 3. entries parked by older versions for this reason are cleared at start; any other parked reason is left for a person
  const old = [{ id: "old-1", state: "needs-data", reason: "no player result could be prepared", rows: [], next: 0, destination: URL },
               { id: "old-2", state: "needs-data", reason: "track unavailable; cannot choose the correct sheet", rows: [], next: 0, destination: URL }];
  p = await open(Object.assign({ pll_run_upload_queue_v1: old }, base), true, [ok]); await p.evaluate(src); await p.waitForTimeout(800);
  q = await queue(p); assert.deepStrictEqual(q.map(j => j.id), ["old-2"], JSON.stringify(q));
  console.log("recorder no-player test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
