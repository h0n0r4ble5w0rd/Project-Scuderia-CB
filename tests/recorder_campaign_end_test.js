// Recorder 5.0: a race that belongs to a test campaign must reach the sheet.
// 4.13/4.14 called a helper that did not exist where the race's end is handled, so every campaign race stopped before it was sent
// (the runner then called the race lost and, after 3, stopped). The test plays a campaign race to its flag and checks the whole chain:
// no script error, the result sent, the runner counts it, and the safety nets hold (a failed test note never blocks the upload;
// a result that was never handed to the uploader is sent again by itself).
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
let src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//")
  .replace('var UPLOAD_URL = "";', 'var UPLOAD_URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec";').replace('var UPLOAD_KEY = "";', 'var UPLOAD_KEY = "k";')
  .replace("var DIRECT_RUNS = false;", "var DIRECT_RUNS = true;").replace('var RUNNER_MAP = "";', 'var RUNNER_MAP = "Albert Park Circuit";');
const mustReplace = (a, b) => { assert.ok(src.includes(a), "test hook target missing: " + a.slice(0, 50)); src = src.replace(a, b); };
mustReplace("    deliver(rec, false);\n  }\n  // Where a finished race goes", "    if (!window.__skipDeliver) deliver(rec, false);\n  }\n  // Where a finished race goes");   // lets the test make the hand-over fail
mustReplace("Date.now() - doneAt > 20000", "Date.now() - doneAt > 1500");
const fx = JSON.parse(fs.readFileSync("tests/fixtures/new_map_race.json", "utf8"));
const K = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
const init = (initial) => `window.__store=JSON.parse(sessionStorage.getItem("st")||"null")||${JSON.stringify(initial)};sessionStorage.setItem("st",JSON.stringify(window.__store));
window.GM_getValue=(k,d)=>(k in window.__store?window.__store[k]:d);window.GM_setValue=(k,v)=>{window.__store[k]=v;sessionStorage.setItem("st",JSON.stringify(window.__store))};
window.GM_registerMenuCommand=()=>{};window.unsafeWindow=window;window.__posts=[];
window.GM_xmlhttpRequest=o=>{const b=JSON.parse(o.data);window.__posts.push(b);const a=b.action;let r;
  if(a==="ping")r={ok:true,version:"x",raceReceiptVersion:1,sheet:"PLLRanked",rig:true};
  else if(a==="runs")r={ok:true,added:1,duplicates:0,errors:[]};
  else if(a==="next")r={ok:true,none:true};
  else r={ok:true};
  setTimeout(()=>o.onload({status:200,responseText:JSON.stringify(r)}),5)};
window.WebSocket=class{constructor(u){this.url=u;this.readyState=1;this.L=[];window.__ws=this}addEventListener(t,f){this.L.push(f)}send(d){}};window.__early=new WebSocket("wss://racing.mdesigns.dk/rt?room=E");`;
const comp = (items) => ({ kind: "all", map: "Albert Park Circuit", points: "12/18/8", changes: 2, chassis: "formula", repeats: 2, offsets: [0, 1], lapList: [4], source: "custom", customKey: K, items, total: 4, done: {}, roomLaps: 4 });
const goodItems = [{ key: K, tag: "Engine +0", offset: 0, laps: 4 }, { key: K, tag: "Engine +1", offset: 1, laps: 4 }];
const item = { key: K, tag: "Engine +0", idx: 0, wx: "", filler: false, planId: "Engine +0, run 1/2" };
const runner = (o) => JSON.stringify(Object.assign({ on: true, stage: "racing", count: 0, t: Date.now(), runId: "x", prev: "", laps: 4, item, compare: comp(goodItems) }, o));
const stored = (p) => p.evaluate(() => { const s = JSON.parse(sessionStorage.getItem("st") || "{}"); return { runner: JSON.parse(s.pll_runner || "{}"), queue: s.pll_run_upload_queue_v1 || [], receipts: s.pll_run_upload_receipts_v1 || [] }; });
const ui = async (p) => { await p.evaluate(() => { document.querySelectorAll("[data-pll-ui] details").forEach(d => { d.open = true; }); }); await p.waitForTimeout(1200); return p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join("\n")); };   // 5.8: status lines sit under "Show details"
(async () => {
  const b = await chromium.launch();
  const open = async (initial, hook) => {
    const p = await (await b.newContext()).newPage(); p.errs = []; p.on("pageerror", e => p.errs.push(e.message));
    await p.route("https://racing.mdesigns.dk/**", r => r.fulfill({ contentType: "text/html", body: "<body><button>Create room</button></body>" }));
    await p.addInitScript(init(initial)); if (hook) await p.addInitScript(hook);
    await p.goto("https://racing.mdesigns.dk/live"); await p.evaluate(src); return p;
  };
  const flag = async (p) => {   // one finished race, as the game's socket delivers it
    await p.evaluate(fxr => {
      const w = window.__early; w.send("{}");
      w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) }));
      Object.assign(window.__pllRec, { hello: fxr.hello, snapshots: fxr.snapshots, events: fxr.events });
      w.L.forEach(f => f({ data: JSON.stringify(Object.assign({ type: "finish" }, fxr.finish)) }));
    }, fx);
  };
  const base = { pll_app_url: "https://script.google.com/macros/s/AKfycbTEST_123/exec", pll_app_key: "k", pll_run_map: "Albert Park Circuit", pll_run_direct: true };
  const tick = 4200;
  // 1. the plain case: a campaign race to the flag: nothing throws, the result is sent and written, the runner counts it
  let p = await open(Object.assign({}, base, { pll_runner: runner() }));
  await flag(p); await p.waitForTimeout(tick);
  let s = await stored(p), t = await ui(p);
  assert.deepStrictEqual(p.errs, [], "a script error at the flag: " + p.errs.join(" | "));
  assert.ok((await p.evaluate(() => window.__posts.map(x => x.action))).includes("runs"), "the result was sent to the sheet");
  assert.strictEqual(s.queue.length, 0, "nothing is left waiting"); assert.strictEqual(s.receipts.length, 1, "the race has its receipt");
  assert.strictEqual(s.runner.count, 1, "the runner counted the race: " + JSON.stringify(s.runner)); assert.notStrictEqual(s.runner.stage, "racing");
  assert.ok(!s.runner.fails || !s.runner.fails.save, "no 'lost race' was worked around: " + JSON.stringify(s.runner.fails));
  assert.match(t, /Run upload: 1 run\(s\) written/, "the status line says the race was written: " + t);
  assert.doesNotMatch(t, /Earlier race/, "the race's own message is not filed under an earlier race");
  const ctx = await p.evaluate(() => window.__pllRec && window.__pllRec.testContext);
  assert.ok(ctx && ctx.campaign === "all" && ctx.tag === "Engine +0" && ctx.setupIndex === 1, "the race carries its test note: " + JSON.stringify(ctx));
  assert.ok(!(s.runner.log || []).some(l => /test note/.test(l.why)), "writing the note did not fail: " + JSON.stringify(s.runner.log));
  console.log("campaign race: sent, written, counted, no script error");
  // 2. a campaign state the note code cannot read (a list with no items and no offsets): the note fails, the result is still sent
  p = await open(Object.assign({}, base, { pll_runner: runner({ compare: Object.assign(comp([]), { offsets: undefined }) }) }));
  await flag(p); await p.waitForTimeout(tick);
  s = await stored(p); assert.deepStrictEqual(p.errs, [], p.errs.join(" | "));
  assert.ok((await p.evaluate(() => window.__posts.map(x => x.action))).includes("runs"), "the result is sent although the note failed");
  assert.ok((s.runner.log || []).some(l => /test note could not be written/.test(l.why)), "the failed note is in the runner log: " + JSON.stringify(s.runner.log));
  console.log("a failed test note never blocks the upload");
  // 3. the hand-over to the uploader did not happen (nothing queued, nothing confirmed): the runner sends the result again from the recording
  p = await open(Object.assign({}, base, { pll_runner: runner() }), "window.__skipDeliver = true;");
  await flag(p); await p.waitForTimeout(500);
  assert.deepStrictEqual(await p.evaluate(() => window.__posts.map(x => x.action).filter(a => a === "runs")), [], "the first hand-over was held back");
  await p.waitForTimeout(tick + 1500);
  s = await stored(p), t = await ui(p);
  assert.ok((await p.evaluate(() => window.__posts.map(x => x.action))).includes("runs"), "the runner sent the result again: " + t);
  assert.strictEqual(s.runner.count, 1, "and counted it: " + JSON.stringify(s.runner)); assert.ok(!s.runner.fails || !s.runner.fails.save, JSON.stringify(s.runner.fails));
  console.log("a result that never reached the uploader is sent again by itself");
  await b.close(); console.log("campaign end ok");
})().catch(e => { console.error(e); process.exit(1); });
