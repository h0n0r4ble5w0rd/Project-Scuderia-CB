// The recorder, with a fake game socket, in a test race: the plan's tactics go out once at the start, a scheduled change at its lap, and all of it lands in rec.inputs.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
let src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace('var RUNNER_CHANGES = "";', 'var RUNNER_CHANGES = "2:pace=push";');
(async () => {
  const b = await chromium.launch(), p = await (await b.newContext()).newPage();
  await p.route("**/*", r => r.fulfill({ contentType: "text/html", body: "<body></body>" }));
  await p.addInitScript(() => {
    window.__store = { pll_runner: JSON.stringify({ on: true, stage: "racing", count: 0, t: Date.now(), plan: { tactics: { aggression: "attack", pace: "neutral", defend: true } } }) };
    window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; };
    window.GM_registerMenuCommand = () => {}; window.unsafeWindow = window; window.GM_xmlhttpRequest = () => {};
    window.__sent = [];
    window.WebSocket = class { constructor(u) { this.url = u; this.readyState = 1; this.L = []; window.__ws = this; } addEventListener(t, f) { this.L.push(f); } send(d) { window.__sent.push(JSON.parse(d)); } };
  });
  await p.goto("https://racing.mdesigns.dk/live");
  await p.evaluate(src.replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//"));
  await p.evaluate(() => {
    const ws = new WebSocket("wss://racing.mdesigns.dk/rt?room=X"); window.__ws = ws;
    const push = o => ws.L.forEach(f => f({ data: JSON.stringify(o) }));
    window.__push = push;
    push({ type: "hello", room: "X", kind: "match", visibility: "open", myIdx: 0, laps: 4, track: { name: "T", length: 1000 }, racers: [{ name: "a" }, { name: "b" }] });
    push({ type: "phase", phase: "racing" });   // 5.8: the plan's tactics go out only while the race is live
    push({ type: "snapshot", tick: 1, s: [100, 80] });
  });
  await p.waitForTimeout(2500);
  let sent = await p.evaluate(() => window.__sent);
  assert.deepStrictEqual(sent, [{ type: "input", aggression: "attack" }, { type: "input", pace: "neutral" }, { type: "input", defend: true }]);
  await p.evaluate(() => { __push({ type: "snapshot", tick: 2, s: [900, 880] }); });
  await p.waitForTimeout(1500);
  await p.evaluate(() => { __push({ type: "snapshot", tick: 3, s: [50, 30] }); });   // the lap line: lap 2 starts, the scheduled change is due
  await p.waitForTimeout(2500);
  sent = await p.evaluate(() => window.__sent);
  assert.deepStrictEqual(sent.slice(3), [{ type: "input", pace: "push" }]);
  await p.waitForTimeout(2500);
  assert.strictEqual((await p.evaluate(() => window.__sent)).length, 4, "nothing is sent twice");
  const kept = await p.evaluate(() => window.__pllRec.inputs.map(i => i.msg));
  assert.deepStrictEqual(kept, sent);
  assert.ok((await p.evaluate(() => window.__pllRec.inputs.map(i => i.by))).every(x => x === "runner"), "every message the runner sent is marked as the runner's");
  console.log("runner tactics test ok");
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
