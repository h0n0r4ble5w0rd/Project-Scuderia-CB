// Where a finished race goes. A manual run (no test-runner map in Settings) is uploaded AND, when the sheet script says it sits in a test workbook, its runs are written straight into the
// map's tab, so a map the sheet has never seen gets its tabs. A league workbook only gets the upload; an older script is told apart and nothing is sent to it; runner mode sends only the runs.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//");
const fx = JSON.parse(fs.readFileSync("tests/fixtures/new_map_race.json", "utf8"));
const URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec", MAP = "Autódromo Hermanos Rodríguez";
const init = (store, rig, runReply) => `window.__store=${JSON.stringify(store)};window.GM_getValue=(k,d)=>(k in window.__store?window.__store[k]:d);window.GM_setValue=(k,v)=>{window.__store[k]=v};window.GM_registerMenuCommand=()=>{};
window.__posts=[];window.__rig=${JSON.stringify(rig)};
window.GM_xmlhttpRequest=o=>{const b=JSON.parse(o.data);window.__posts.push(b);const a=b.action;let r;
  if(a==="ping")r={ok:true,version:"x",sheet:"PLLRanked",rig:window.__rig};
  else if(a==="runs")r=${JSON.stringify(runReply)};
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
  const base = { pll_app_url: URL, pll_app_key: "k" };
  const ok = { ok: true, added: 1, duplicates: 0, newMaps: [MAP], planTicked: 0, errors: [] };
  // 1. a manual run, test workbook: the upload AND the runs, and the run rows carry the map the race was on
  let p = await open(base, true, ok), r = await finishRace(p);
  assert.ok(r.posts.includes("upload") && r.posts.includes("ping") && r.posts.includes("runs"), r.posts.join());
  assert.strictEqual(r.runs.runs[0].track, MAP); assert.strictEqual(r.runs.intel.map, MAP); assert.ok(r.runs.runs[0].cells.length === 31 && r.runs.runs[0].tail.length > 5);
  assert.match(r.ui, /App upload saved/); assert.match(r.ui, new RegExp("new map tab: " + MAP)); assert.deepStrictEqual(p.errs, []);
  // 2. the league workbook (not a test workbook): only the upload, no runs, nothing alarming on screen
  p = await open(base, false, ok); r = await finishRace(p);
  assert.ok(r.posts.includes("upload") && !r.posts.includes("runs"), r.posts.join()); assert.match(r.ui, /App upload saved/); assert.doesNotMatch(r.ui, /Run upload|Runs:/);
  // 3. an older script that does not say: only the upload, and the screen says why runs are not written
  p = await open(base, undefined, ok); r = await finishRace(p);
  assert.ok(r.posts.includes("upload") && !r.posts.includes("runs"), r.posts.join()); assert.match(r.ui, /Runs: the sheet script is older/);
  // 4. the script refuses the runs ("not a test workbook" although it said it was one): quiet, upload unaffected
  p = await open(base, true, { ok: false, error: "not a test workbook" }); r = await finishRace(p);
  assert.match(r.ui, /App upload saved/); assert.doesNotMatch(r.ui, /Run upload/);
  // 5. a real problem with the runs is shown on its own line and does not hide the upload's result
  p = await open(base, true, { ok: false, error: "no runs" }); r = await finishRace(p);
  assert.match(r.ui, /App upload saved/); assert.match(r.ui, /Run upload rejected: sheet rejected the result: no runs/);
  // 6. test-runner mode (a map set in Settings): only the runs go out, no upload and no ping
  p = await open(Object.assign({}, base, { pll_run_map: "Albert Park Circuit", pll_run_direct: true }), true, ok); r = await finishRace(p);
  assert.ok(r.posts.includes("runs") && !r.posts.includes("upload"), r.posts.join());   // the queue asks the script first (ping) which receipt protocol it speaks
  console.log("recorder delivery test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
