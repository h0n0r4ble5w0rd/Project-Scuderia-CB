// Recorder 5.4 (first written for 4.14): the runner works around problems instead of stopping, and one refused result no longer blocks the ones behind it.
// Part 1: what counts as a saved result (a duplicate with a side note), a refusal that does not block the next race, a refusal that passes by itself.
// Part 2: the runner's own recoveries (a race that goes silent, a Start press that did not take, a sheet that does not answer, an error in a stage, a page that reloads) and the limit after which it still stops.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//")
  .replace('var UPLOAD_URL = "";', 'var UPLOAD_URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec";').replace('var UPLOAD_KEY = "";', 'var UPLOAD_KEY = "k";')
  .replace("var DIRECT_RUNS = false;", "var DIRECT_RUNS = true;").replace('var RUNNER_MAP = "";', 'var RUNNER_MAP = "Albert Park Circuit";').replace("RUNNER_STALL_MS = 120000", "RUNNER_STALL_MS = 2500");
assert.ok(/RUNNER_STALL_MS = 2500/.test(src), "the stall limit was shortened for the test");
const fx = JSON.parse(fs.readFileSync("tests/fixtures/new_map_race.json", "utf8"));
// the userscript manager's storage lives in sessionStorage here, so it survives the page reloads the runner makes on purpose
const init = (initial) => `window.__store=JSON.parse(sessionStorage.getItem("st")||"null")||${JSON.stringify(initial)};sessionStorage.setItem("st",JSON.stringify(window.__store));
window.GM_getValue=(k,d)=>(k in window.__store?window.__store[k]:d);window.GM_setValue=(k,v)=>{window.__store[k]=v;sessionStorage.setItem("st",JSON.stringify(window.__store))};
window.GM_registerMenuCommand=()=>{};window.unsafeWindow=window;sessionStorage.setItem("nav",String(Number(sessionStorage.getItem("nav")||0)+1));window.__posts=[];
window.GM_xmlhttpRequest=o=>{const b=JSON.parse(o.data);window.__posts.push(b);const a=b.action;let r;
  if(a==="ping")r={ok:true,version:"x",raceReceiptVersion:1,sheet:"PLLRanked",rig:true};
  else if(a==="runs"){const q=window.__replies||[];r=q.length>1?q.shift():(q[0]||{ok:true,added:1,duplicates:0,errors:[]});if(r&&r.raceId==="whatever")r=Object.assign({},r,{raceId:b.raceId})}   // 5.8 checks the receipt names this very race
  else if(a==="next")r=window.__next||{ok:true,none:true};
  else r={ok:true};
  setTimeout(()=>o.onload({status:200,responseText:JSON.stringify(r)}),5)};
window.WebSocket=class{constructor(u){this.url=u;this.readyState=1;this.L=[];window.__ws=this}addEventListener(t,f){this.L.push(f)}send(d){}};window.__early=new WebSocket("wss://racing.mdesigns.dk/rt?room=E");`;
const runner = (o) => JSON.stringify(Object.assign({ on: true, stage: "racing", count: 0, t: Date.now(), runId: "x" }, o));
// the runner reloads the page on purpose, so a read that lands in the middle of a reload is tried again once the new page is up
const again = async (p, f) => { for (let i = 0; ; i++) { try { return await f(); } catch (e) { if (i >= 5 || !/context was destroyed|navigation/i.test(String(e && e.message))) throw e; await p.waitForLoadState("domcontentloaded").catch(() => {}); await p.waitForTimeout(150); } } };
const stored = (p) => again(p, () => p.evaluate(() => { const s = JSON.parse(sessionStorage.getItem("st") || "{}"); return { runner: JSON.parse(s.pll_runner || "{}"), queue: s.pll_run_upload_queue_v1 || [] }; }));
const ui = (p) => again(p, async () => { await p.evaluate(() => { document.querySelectorAll("[data-pll-ui] details").forEach(d => { d.open = true; }); }); await p.waitForTimeout(1200); return p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join("\n")); });   // 5.8: status lines sit under "Show details"
(async () => {
  const b = await chromium.launch();
  const open = async (initial, body, url, load) => {
    const p = await (await b.newContext()).newPage(); p.errs = []; p.on("pageerror", e => p.errs.push(e.message));
    await p.route("https://racing.mdesigns.dk/**", r => r.fulfill({ contentType: "text/html", body: "<body>" + (body || "") + "</body>" }));
    await p.addInitScript(init(initial)); if (load === "auto") await p.addInitScript(src);   // "auto": the script runs on every load, as a userscript does (the runner reloads the page on purpose)
    await p.goto("https://racing.mdesigns.dk" + (url || "/live"));
    if (load !== "auto") await p.evaluate(src); return p;
  };
  const feed = async (p) => {   // one finished race, as the game's socket would deliver it
    await p.evaluate(fxr => {
      const w = window.__early; w.send("{}");
      w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) }));
      Object.assign(window.__pllRec, { hello: fxr.hello, snapshots: fxr.snapshots, events: fxr.events });
      w.L.forEach(f => f({ data: JSON.stringify(Object.assign({ type: "finish" }, fxr.finish)) }));
    }, fx);
    await p.waitForTimeout(1500);
  };
  const base = { pll_app_url: "https://script.google.com/macros/s/AKfycbTEST_123/exec", pll_app_key: "k", pll_run_map: "Albert Park Circuit", pll_run_direct: true, pll_run_campaign: "sheet" };
  // ---------------------------------------------------------------- part 1: uploads
  // 1. the sheet already holds this exact result and adds a side note (a view it could not refresh): saved, not rejected, nothing left in the queue
  let p = await open(base);
  await p.evaluate(() => { window.__replies = [{ ok: true, raceReceiptVersion: 1, raceId: "whatever", added: 0, duplicates: 1, errors: ["publish: Exception: Service timed out"], warnings: [] }]; });
  await feed(p); let s = await stored(p), t = await ui(p);
  assert.match(t, /Run upload: 1 run\(s\) written \(already on the sheet\)/, t); assert.doesNotMatch(t, /rejected|check the race ID/); assert.deepStrictEqual(s.queue, []); assert.deepStrictEqual(p.errs, []);
  // 2. added, with an error from a step after the row was written: saved, the remark is shown as a note
  p = await open(base); await p.evaluate(() => { window.__replies = [{ ok: true, raceReceiptVersion: 1, raceId: "whatever", added: 1, duplicates: 0, errors: ["plan tick: Exception: boom"] }]; });
  await feed(p); s = await stored(p); t = await ui(p);
  assert.match(t, /Run upload: 1 run\(s\) written.*\(note: plan tick/s, t); assert.deepStrictEqual(s.queue, []);
  // 3. a refused result stays queued for a look, and the next race still goes through behind it
  p = await open(base); await p.evaluate(() => { window.__replies = [{ ok: false, errors: ["Albert Park: result columns do not match the recorded race"], error: "result columns do not match the recorded race" }, { ok: true, added: 1, duplicates: 0, errors: [] }]; });
  await feed(p); s = await stored(p); t = await ui(p);
  assert.strictEqual(s.queue.length, 1); assert.strictEqual(s.queue[0].state, "review"); assert.match(t, /Run upload rejected: sheet reported: Albert Park/);
  await feed(p); s = await stored(p); t = await ui(p);
  assert.match(t, /Run upload: 1 run\(s\) written/, "the second race was sent although the first one is waiting for a look: " + t); assert.strictEqual(s.queue.length, 1, "only the refused one is left"); assert.strictEqual(s.queue[0].state, "review");
  // 3b. Retry upload sends the parked one again (now the sheet accepts it)
  await p.evaluate(() => { window.__replies = [{ ok: true, added: 1, duplicates: 0, errors: [] }]; });
  await p.evaluate(() => [...document.querySelectorAll("[data-pll-ui] button")].find(b => b.textContent === "Retry upload").click()); await p.waitForTimeout(1500);
  s = await stored(p); assert.deepStrictEqual(s.queue, [], "Retry upload cleared the parked result");
  // 4. a refusal that can pass (a busy sheet) is retried by itself, later: it waits, then goes through when its time comes
  p = await open(base); await p.evaluate(() => { window.__replies = [{ ok: false, errors: ["Exception: Service Spreadsheets timed out while accessing document"] }, { ok: true, added: 1, duplicates: 0, errors: [] }]; });
  await feed(p); s = await stored(p); t = await ui(p);
  assert.strictEqual(s.queue[0].state, "waiting"); assert.strictEqual(s.queue[0].autoTries, 1); assert.ok(s.queue[0].retryAt > Date.now() + 60000); assert.match(t, /trying again in 2 min/);
  await p.evaluate(() => { const st = JSON.parse(sessionStorage.getItem("st")); st.pll_run_upload_queue_v1[0].retryAt = 0; sessionStorage.setItem("st", JSON.stringify(st)); window.__store = st; });
  await p.waitForFunction(() => { try { return JSON.parse(sessionStorage.getItem("st")).pll_run_upload_queue_v1.length === 0; } catch (_) { return false; } }, null, { timeout: 15000 });
  console.log("uploads ok (a duplicate with a note is saved; a refusal does not block; a transient refusal retries itself)");
  // ---------------------------------------------------------------- part 2: the runner
  const tickWait = 4200;
  // 5. a race the script heard nothing from: starts over from the Ranked screen instead of stopping
  p = await open(Object.assign({}, base, { pll_runner: runner({ t: Date.now() - 100000 }) }), "<button>Create room</button>", "/live", "auto");
  await p.waitForTimeout(tickWait + 1500); s = await stored(p); t = await ui(p);
  assert.strictEqual(s.runner.on, true, JSON.stringify(s.runner)); assert.strictEqual(s.runner.fails.nosignal, 1); assert.strictEqual(s.runner.log[0].kind, "nosignal"); assert.ok(s.runner.stage !== "racing", "stage: " + s.runner.stage);
  assert.ok(Number(await p.evaluate(() => sessionStorage.getItem("nav"))) >= 2, "it loaded a fresh page"); assert.match(t, /Worked around\s+1 problem so far; last: \S/, t);
  // 6. ...and when that keeps happening it still stops, saying what kept happening
  p = await open(Object.assign({}, base, { pll_runner: runner({ t: Date.now() - 100000, fails: { nosignal: 2 } }) }), "<button>Create room</button>", "/live", "auto");
  await p.waitForTimeout(tickWait); s = await stored(p);
  assert.strictEqual(s.runner.on, false); assert.match(s.runner.lastReason, /heard nothing from it.*worked around 2 times in a row/s, s.runner.lastReason);
  // 7. telemetry that goes quiet in the middle of a race (snapshots stopped, no finish): the race is given up and the cycle starts again
  p = await open(Object.assign({}, base, { pll_runner: runner({ t: Date.now() - 10000, prev: "zzz" }) }), "<button>Create room</button>", "/live", "auto");
  await p.evaluate(() => { const w = window.__early; w.send("{}"); w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) })); w.L.forEach(f => f({ data: JSON.stringify({ type: "snapshot", tick: 1, s: [0], v: [0] }) })); });
  await p.waitForFunction(() => { try { return JSON.parse(JSON.parse(sessionStorage.getItem("st")).pll_runner).fails.stall === 1; } catch (_) { return false; } }, null, { timeout: 12000 });
  s = await stored(p); assert.strictEqual(s.runner.on, true); assert.match(s.runner.log[0].why, /telemetry stopped/);
  // 8. the lobby is still on screen after Start: the button is pressed again (up to three times) before anything is given up
  p = await open(Object.assign({}, base, { pll_runner: runner({ t: Date.now() - 30000, prev: "zzz" }) }), "<button onclick=\"sessionStorage.setItem('starts',String(Number(sessionStorage.getItem('starts')||0)+1))\">START</button>", "/live?room=ABC123", "auto");
  await p.waitForTimeout(tickWait); s = await stored(p);
  assert.strictEqual(s.runner.startTries, 1); assert.strictEqual(await p.evaluate(() => sessionStorage.getItem("starts")), "1"); assert.strictEqual(s.runner.on, true);
  // 9. the sheet does not answer when the next test is asked for: it asks again after a pause (8 s, 16 s, 32 s...), the runner stays on
  p = await open(Object.assign({}, base, { pll_runner: runner({ stage: "idle" }) }), "<button>Create room</button>", "/live", "auto");
  await p.evaluate(() => { window.__next = { ok: false, error: "service unavailable" }; });
  await p.waitForFunction(() => { try { return JSON.parse(JSON.parse(sessionStorage.getItem("st")).pll_runner).fails.ask === 1; } catch (_) { return false; } }, null, { timeout: 12000 });
  s = await stored(p); t = await ui(p); assert.strictEqual(s.runner.on, true); assert.ok(s.runner.holdUntil > Date.now(), "it waits before asking again"); assert.match(s.runner.log[0].why, /could not get the next test \(service unavailable\)/);
  // 10. an error inside a stage is a workaround too (a lobby stage with no test in hand makes the stage throw)
  p = await open(Object.assign({}, base, { pll_runner: runner({ stage: "lobby", item: null, dry: false }) }), "<button>START</button>", "/live?room=ABC123", "auto");
  await p.waitForFunction(() => { try { return JSON.parse(JSON.parse(sessionStorage.getItem("st")).pll_runner).fails.exception >= 1; } catch (_) { return false; } }, null, { timeout: 12000 });
  s = await stored(p); assert.strictEqual(s.runner.on, true); assert.match(s.runner.log[0].why, /^error: /);
  // 11. a race that finished but was refused by the sheet: it does not stop the runner; the next test follows, and the refused result stays queued
  p = await open(Object.assign({}, base, { pll_runner: runner({ t: Date.now() - 20000, prev: "old", item: { planId: "CAL", key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", idx: -1 } }) }), "<button>Create room</button>", "/live", "auto");
  await p.evaluate(() => { window.__replies = [{ ok: false, errors: ["Albert Park: result columns do not match the recorded race"], error: "result columns do not match the recorded race" }]; });
  await feed(p);
  await p.waitForFunction(() => { try { return JSON.parse(JSON.parse(sessionStorage.getItem("st")).pll_runner).fails.save === 1; } catch (_) { return false; } }, null, { timeout: 12000 });
  s = await stored(p); assert.strictEqual(s.runner.on, true, JSON.stringify(s.runner.lastReason)); assert.strictEqual(s.runner.stage, "idle"); assert.strictEqual(s.runner.count, 0, "a lost race is not counted"); assert.strictEqual(s.queue[0].state, "review");
  assert.ok((await p.evaluate(() => window.__posts)).some(x => x.action === "release"), "the claimed test went back to the queue");
  // 12. a page that reloads by itself no longer pauses the runner...
  p = await open(Object.assign({}, base, { pll_runner: runner({ stage: "idle", compare: { total: 5, repeats: 1, kind: "engine", offsets: [0], items: null, map: "Albert Park Circuit" } }) }), "<button>Create room</button>", "/live", "auto");
  await p.waitForTimeout(1400); s = await stored(p); t = await ui(p);   // before the runner's first tick (2.5 s)
  assert.strictEqual(s.runner.on, true); assert.match(t, /continuing after a page reload/); assert.strictEqual(s.runner.reloads.length, 1);
  // 13. ...unless it keeps reloading (more than five times in ten minutes)
  const now = Date.now();
  p = await open(Object.assign({}, base, { pll_runner: runner({ stage: "idle", reloads: [now - 5000, now - 4000, now - 3000, now - 2000, now - 1000] }) }), "<button>Create room</button>", "/live", "auto");
  await p.waitForTimeout(600); s = await stored(p); t = await ui(p);
  assert.strictEqual(s.runner.on, false); assert.match(s.runner.lastReason, /reloaded 6 times in 10 minutes/);
  // 14. a runner left on by an old session still does not start by itself
  p = await open(Object.assign({}, base, { pll_runner: runner({ stage: "idle", t: Date.now() - 3 * 3600 * 1000 }) }), "<button>Create room</button>", "/live", "auto");
  await p.waitForTimeout(600); s = await stored(p); assert.strictEqual(s.runner.on, false);
  console.log("runner recovery ok (silent race, Start press, sheet not answering, stage error, refused result, reloads, limits)");
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
