// The recorder's Map guide section and Rebuild history button, against a fake sheet script; and that an idle panel is not redrawn.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//");
const URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec";
const guide = {
  ok: true, version: "1.0-alpha.71",
  maps: [
    { map: "Albert Park Circuit", runs: 46, races: 38, laps: [4, 6, 8, 10], weather: ["dry", "rain"], best: "Hard 12/18/8", tyres: [{ laps: 4, runs: 9, best: "Soft", verdict: "clear" }, { laps: 6, runs: 12, best: "Medium", verdict: "close" }, { laps: 8, runs: 9, best: "Hard", verdict: "clear" }, { laps: 10, runs: 6, best: "", verdict: "thin" }] },
    { map: "Monza", runs: 3, races: 3, laps: [6], weather: ["dry"], best: "", tyres: [{ laps: 4, runs: 0, best: "", verdict: "none" }, { laps: 6, runs: 3, best: "", verdict: "thin" }, { laps: 8, runs: 0, best: "", verdict: "none" }, { laps: 10, runs: 0, best: "", verdict: "none" }] }],
  guide: {
    map: "Albert Park Circuit", runs: 46, races: 38, laps: [{ laps: 4, runs: 9 }, { laps: 6, runs: 12 }], weather: [{ state: "dry", runs: 40 }, { state: "rain", runs: 6 }],
    best: { key: "8|6|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Attack|Balanced|Off", n: 4, median: -0.45, thin: false, car: [8, 6, 1, 1], driver: [10, 1, 1, 1, 1, 10], crew: [6, 4, 1, 1], tyre: "Hard", fuelLaps: "", chassis: "formula", strategy: "Attack", pace: "Balanced", defend: "Off" },
    tyres: [{ laps: 4, runs: 9, basis: "controlled", best: "Soft", verdict: "clear", rows: [{ tyre: "Soft", n: 3, delta: -0.7, sd: 0.1, wear: 40, pitted: 0 }, { tyre: "Hard", n: 3, delta: 0.2, sd: 0.1, wear: 20, pitted: 0 }] },
      { laps: 10, runs: 0, basis: "all runs", best: "", verdict: "none", rows: [] }],
    modes: [{ name: "Strategy", basis: "controlled", best: "attack", verdict: "close", rows: [{ v: "attack", n: 3, delta: -0.5, sd: 0.2 }, { v: "safe", n: 3, delta: 0.1, sd: 0.2 }] }, { name: "Defend", basis: "all runs", best: "off", verdict: "only one tested", rows: [{ v: "off", n: 9, delta: 0, sd: 0.3 }] }],
    lapWeather: [{ state: "rain", best: "Hard", rows: [{ tyre: "Hard", laps: 12, perLap: 0.1 }, { tyre: "Soft", laps: 12, perLap: 1.2 }] }],
    changes: [{ path: "dry>rain>dry", runs: 6, best: "Hard", rows: [{ tyre: "Hard", n: 3, delta: -0.2 }, { tyre: "Soft", n: 3, delta: 1.5 }] }]
  }
};
async function open(b, extra, reply) {
  const p = await (await b.newContext()).newPage(); const errs = []; p.on("pageerror", e => errs.push(e.message)); p.errs = errs;
  await p.route("https://racing.mdesigns.dk/**", r => r.fulfill({ contentType: "text/html", body: "<body></body>" }));
  await p.addInitScript(([url, ex, rep]) => {
    window.__store = Object.assign({ pll_app_url: url, pll_app_key: "k" }, ex); window.__posts = []; window.__rebuilds = 0;
    window.GM_getValue = (k, d) => (k in window.__store ? window.__store[k] : d); window.GM_setValue = (k, v) => { window.__store[k] = v; }; window.GM_registerMenuCommand = () => {};
    window.GM_xmlhttpRequest = o => { const a = JSON.parse(o.data); window.__posts.push(a); let r = { ok: true };
      if (a.action === "mapguide") r = rep.mapguide; else if (a.action === "rebuild") { window.__rebuilds++; r = window.__rebuilds < 3 ? { ok: true, rows: 120, filled: 900, facts: 100, done: false, remaining: 130 } : { ok: true, rows: 10, filled: 70, facts: 8, done: true, remaining: 0, errors: [] }; }
      setTimeout(() => o.onload({ status: 200, responseText: JSON.stringify(r) }), 5); };
  }, [URL, extra || {}, reply]);
  await p.goto("https://racing.mdesigns.dk/live"); await p.evaluate(src); await p.waitForTimeout(900); return p;
}
const all = async p => { await p.evaluate(() => { document.querySelectorAll("[data-pll-ui] details").forEach(d => { d.open = true; }); }); await p.waitForTimeout(1200); return p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].map(e => e.innerText).join("\n")); };   // 5.8: sections sit under "Show details"
const click = (p, label) => p.evaluate(l => [...document.querySelectorAll("[data-pll-ui] button")].find(b => b.textContent === l).click(), label);
(async () => {
  const b = await chromium.launch();
  // 1. the guide: all maps, then the chosen map's best build, tyres by race length, modes and weather
  let p = await open(b, { pll_run_map: "Albert Park Circuit", pll_run_direct: true }, { mapguide: guide });
  assert.match(await all(p), /Map guide · recorded maps and best setups/);
  await click(p, "Map guide"); await p.waitForTimeout(2500);
  let t = await all(p);
  assert.ok((await p.evaluate(() => window.__posts.filter(x => x.action === "mapguide")))[0].map === "Albert Park Circuit", "asks for the map set in Settings");
  assert.match(t, /ALL RECORDED MAPS \(2\)/); assert.match(t, /Albert Park Circuit · 46 runs · 38 races/); assert.match(t, /Monza · 3 runs/);
  assert.match(t, /best tyre by race length: 4: Soft · 6: Medium · 8: Hard · 10: –/);
  assert.match(t, /car 8\/6\/1\/1 · driver 10\/1\/1\/1\/1\/10 · crew 6\/4\/1\/1/); assert.match(t, /Attack \/ Balanced \/ Off/); assert.match(t, /-0\.45 s per race · 4 run\(s\)/);
  assert.match(t, /TYRES BY RACE LENGTH/); assert.match(t, /4 laps[\s\S]*Soft \(clear\) · 9 runs/); assert.match(t, /Soft -0\.70 s · n=3 · wear 40% · pitted 0%/); assert.match(t, /10 laps[\s\S]*no runs yet/);
  assert.match(t, /Strategy[\s\S]*attack \(close\)/); assert.match(t, /Defend[\s\S]*only off tested/);
  assert.match(t, /rain laps[\s\S]*Hard best · Hard \+0\.10 s\/lap \(12\), Soft \+1\.20 s\/lap \(12\)/); assert.match(t, /dry → rain → dry[\s\S]*Hard best/); assert.match(t, /Weather cannot be forced/);
  assert.deepStrictEqual(p.errs, []);
  // 2. an idle panel is not rebuilt: an element marked now is still the same one after a while; it is rebuilt when something on it changes
  await p.evaluate(() => { document.querySelector("details[data-section=mapguide]").__mark = 1; });
  await p.waitForTimeout(2500); assert.strictEqual(await p.evaluate(() => document.querySelector("details[data-section=mapguide]").__mark), 1, "the idle panel was redrawn");
  await p.evaluate(() => { window.__store.pll_run_upload_queue_v1 = [{ id: "x", state: "review", reason: "check it", rows: [], summaries: [], next: 0 }]; });   // something on the panel changes: a result waiting in the upload queue
  await p.waitForTimeout(1500);
  assert.notStrictEqual(await p.evaluate(() => document.querySelector("details[data-section=mapguide]").__mark), 1, "a change (the upload queue) redrew it");
  assert.ok((await p.evaluate(() => document.querySelector("details[data-section=mapguide]").open)), "and the section stayed open");
  // 3. rebuild history: repeats until the sheet script says it is done, and says what it did
  await click(p, "Rebuild history"); await p.waitForTimeout(2500);
  assert.strictEqual(await p.evaluate(() => window.__rebuilds), 3); t = await all(p);
  assert.match(t, /History rebuilt: 250 rows read, 1870 blank cells filled, 208 races added/); assert.deepStrictEqual(p.errs, []);
  // 4. not a test workbook / an older script: a plain sentence, not an error
  for (const [reply, want] of [[{ ok: false, error: "not a test workbook" }, /This sheet is not a test workbook/], [{ ok: false, error: "unknown action" }, /needs the updated Apps Script/]]) {
    p = await open(b, { pll_guide_open: true }, { mapguide: reply }); await p.waitForTimeout(2500);
    assert.match(await all(p), want); assert.deepStrictEqual(p.errs, []);
  }
  // 5. the runner running: no rebuild (it would hold the sheet while races upload)
  p = await open(b, { pll_runner: JSON.stringify({ on: true, stage: "idle", t: Date.now() }) }, { mapguide: guide });
  await p.evaluate(() => { window.__store.pll_runner = JSON.stringify({ on: true, stage: "racing", t: Date.now(), compare: null }); });
  await click(p, "Rebuild history"); await p.waitForTimeout(600);
  assert.strictEqual(await p.evaluate(() => window.__rebuilds), 0); assert.match(await all(p), /Stop the runner before rebuilding history/);
  console.log("recorder map guide test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
