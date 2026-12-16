// The ranking engine, the Release and Weather release tabs, Leaders, Findings, the PLLStats publishing and the Ladder tab (alpha.80), in an in-memory SpreadsheetApp (the harness of gs_keybuilds_test.js). Synthetic data only.
const fs = require("fs"), assert = require("assert");
function sheet(name, rows, maxRows) {
  const sh = { name, rows: rows.map(r => r.slice()), maxRows: maxRows || 200, maxCols: 50, hidden: false };
  const grid = (r, c, nr, nc) => { const out = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } out.push(row); } return out; };
  const put = (r, c, vals) => { vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("Exceeded grid limits"); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); const t = sh.rows[r - 1 + i]; while (t.length < c - 1 + j) t.push(""); t[c - 1 + j] = v; })); };
  const range = (r, c, nr, nc) => ({ getValues: () => grid(r, c, nr || 1, nc || 1), getValue: () => grid(r, c, 1, 1)[0][0], setValue: v => { put(r, c, [[v]]); return range(r, c, nr, nc); }, setValues: v => { put(r, c, v); return range(r, c, nr, nc); }, setNumberFormat: () => range(r, c, nr, nc), clearContent: () => { put(r, c, Array.from({ length: nr || 1 }, () => Array(nc || 1).fill(""))); return range(r, c, nr, nc); },
    createTextFinder: t => ({ matchEntireCell: () => ({ findNext: () => { for (let i = 0; i < (nr || 1); i++) for (let j = 0; j < (nc || 1); j++) if (String(grid(r + i, c + j, 1, 1)[0][0]) === t) return { getRow: () => r + i }; return null; } }) }) });
  Object.assign(sh, { getName: () => name, getLastColumn: () => sh.rows.reduce((m, r) => { let l = 0; r.forEach((x, i) => { if (x !== "") l = i + 1; }); return Math.max(m, l); }, 0), getLastRow: () => { let l = 0; sh.rows.forEach((r, i) => { if (r.some(x => x !== "")) l = i + 1; }); return l; }, getMaxRows: () => sh.maxRows, getMaxColumns: () => sh.maxCols,
    insertRowsAfter: (a, n) => { sh.maxRows += n; }, insertColumnsAfter: (a, n) => { sh.maxCols += n; }, getRange: (r, c, nr, nc) => range(r, c, nr, nc), hideSheet: () => { sh.hidden = true; }, showSheet: () => { sh.hidden = false; },
    createTextFinder: t => { const o = { matchCase: () => o, matchFormulaText: () => o, replaceAllWith: r => { sh.rows = sh.rows.map(row => row.map(v => typeof v === "string" ? v.split(t).join(r) : v)); return 1; } }; return o; }, setName: n => { sh.name = n; name = n; return sh; }, copyTo: ss => { const c = sheet("Copy of " + sh.name, sh.rows, sh.maxRows); c.hidden = sh.hidden; c.maxCols = sh.maxCols; ss.sheets.push(c); return c; } });
  return sh;
}
function book(sheets) { const bk = { sheets, getName: () => "Test workbook", getSheetByName: n => sheets.find(s => s.name === n) || null, getSheets: () => sheets, insertSheet: n => { const s = sheet(n, []); sheets.push(s); return s; }, deleteSheet: s => { const i = sheets.indexOf(s); if (i >= 0) sheets.splice(i, 1); } }; return bk; }
function load(bk) {
  const props = {}, stats = {}; const lock = { waitLock() {}, releaseLock() {} };
  const g = { SpreadsheetApp: { getActiveSpreadsheet: () => bk, openById: id => { if (!stats[id]) throw new Error("no such sheet " + id); return stats[id]; } }, LockService: { getScriptLock: () => lock }, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null, setProperty: (k, v) => { props[k] = v; } }) },
    Utilities: { formatDate: (d, tz, f) => { const p = n => String(n).padStart(2, "0"); return d.getUTCFullYear() + "-" + p(d.getUTCMonth() + 1) + "-" + p(d.getUTCDate()) + " " + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes()); }, computeDigest: (a, t) => Array.from(require("crypto").createHash("md5").update(String(t)).digest()), DigestAlgorithm: { MD5: 0 }, newBlob: () => ({}) }, ContentService: { createTextOutput: t => ({ text: t, setMimeType() { return this; } }), MimeType: { JSON: "json" } } };
  const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
  const api = new Function(...Object.keys(g), src + "\nreturn { writeReleaseTab_, releaseState_, releasedBuild_, refreshViews_, keysAction_, publishMaps_, readFacts_, writeLeadersTab_, writeFindings_, writeLadderTab_, closeCalls_, backfillWeather_, engineAll_, engineMap_, rankSetups_, releaseDecision_, scenarioOf_, canonKey_, displayKey_, leaderPool_, rankClass_, mapKey_, FACTS_HEADER, RANKED_V1_HEADER_, ENG_, doPost, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; api.stats = stats; return api;
}


const planHead = Array.from({ length: 9 }, () => []).concat([["Round", "Plan ID", "Setup key to run", "Input changed", "Why", "Status", "Map", "Laps", "Weather"]]);
const KEY = (e, h, tyre, st, pace, extra) => [e, h, 1, 1, 10, 1, 1, 1, 1, 10, tyre || "hard", "", 6, 4, 1, 1, "formula", st === undefined ? "Balanced" : st, pace === undefined ? "Balanced" : pace, "Off"].join("|") + (extra || "");
// a tiny deterministic noise source, so the tests do not depend on luck
let seed = 12345; const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; }; const noise = (sd) => (rnd() + rnd() + rnd() - 1.5) * 2 * sd;
let rid = 0;
// one Run facts row: race delta = perLap * laps (4 laps), the weather path as given
function fact(map, key, perLap, o) {
  o = o || {}; const laps = o.laps || 4, path = o.path || "dry", changed = path.indexOf(">") >= 0 ? "yes" : "no", first = path.split(">")[0];
  return ["T" + (++rid), "me", map, key, laps, o.weather || first, changed, path, "", o.noRaceDelta ? "" : String(Math.round(perLap * laps * 1000) / 1000), o.clean === undefined ? "" : String(o.clean), "", "no", 1, 1.1, o.dirty ? 1 : 0, "{}", "", "2026-12-14 10:00"];
}
const many = (map, key, mean, n, o) => Array.from({ length: n }, () => fact(map, key, mean + noise(0.18), o));
function world(facts) {
  const head = sheet("Run facts", [FACTS_H().slice()], 8000); head.hidden = true;
  const bk = book([sheet("Plan", planHead.slice(), 400), sheet("Map intel", [["Map"]], 100), sheet("Findings template", [["x"]]), sheet("Template", [["x"]]), head]);
  return bk;
}
let FH = null; const FACTS_H = () => FH;
{ const probe = load(book([])); FH = probe.FACTS_HEADER; }
const addFacts = (bk, rows) => rows.forEach(r => bk.getSheetByName("Run facts").rows.push(r));
const tab = (bk, name) => (bk.getSheetByName(name) || { rows: [] }).rows;
const relHead = (bk, name) => tab(bk, name)[3];
const col = (bk, name, h) => relHead(bk, name).indexOf(h);
const rowFor = (bk, name, map, scen) => tab(bk, name).slice(4).find(r => r[0] === map && (!scen || r[col(bk, name, "Scenario")] === scen));
const MAP = "Albert Park Circuit", K1 = KEY(9, 5), K2 = KEY(8, 6), K3 = KEY(7, 7), K4 = KEY(6, 8, "soft");
const refresh = (api, bk) => { const w = []; api.refreshViews_(bk, w); return w; };

// 1. the engine's building blocks
(() => {
  const api = load(book([]));
  assert.strictEqual(api.scenarioOf_({ path: "dry>dry", changed: false, weather: "dry" }), "dry");
  assert.strictEqual(api.scenarioOf_({ path: "rain>heavy", changed: true, weather: "rain" }), "wet");
  assert.strictEqual(api.scenarioOf_({ path: "dry>rain", changed: true, weather: "dry" }), "mixed");
  assert.strictEqual(api.scenarioOf_({ path: "unknown", changed: false, weather: "heavy" }), "wet", "no readable path: the race's own weather word decides");
  assert.strictEqual(api.scenarioOf_({ path: "", changed: true, weather: "dry" }), "mixed");
  assert.strictEqual(api.canonKey_("7|7|1|1|10|1|1|1|1|10|Hard||6|4|1|1|formula|Balanced|Neutral|Off|follow|"), api.canonKey_("7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|balanced|balanced|off|follow"), "case, neutral and an empty trailing nitro plan do not make a new setup");
  const K16 = K1.split("|").slice(0, 16).join("|"); assert.strictEqual(api.canonKey_(K16), api.canonKey_(K16 + "||||"), "a 16-part key is the 20-part key with blank tactics"); assert.ok(api.canonKey_(K16) !== api.canonKey_(K1), "a key with tactics is another setup");
  assert.strictEqual(api.displayKey_(api.canonKey_(K1)), K1, "display form: capitalised tactics");
  assert.ok(api.displayKey_("7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|safe|push|off|follow|").endsWith("|Safe|Push|Off|follow|"));
  // a lucky single run does not outrank a setup with repeats; one freak run does not move a setup
  const mk = (xs) => xs.map(x => ({ x, w: 1 })), it = (k, xs) => ({ raw: k, v: mk(xs), fuel: [] });
  const items = {}; items[api.canonKey_(K1)] = it(K1, [-1.0, -1.1, -0.9, -1.05, -0.95]); items[api.canonKey_(K2)] = it(K2, [-0.5, -0.6, -0.45, -0.55]); items[api.canonKey_(K3)] = it(K3, [-2.0]);
  let rk = api.rankSetups_(items).rows, single = rk.find(r => r.n === 1); assert.ok(single.est > -1.2 && single.mean < -1.9, "a single lucky run (-2.0) is pulled toward the map's average: " + single.est);
  assert.strictEqual(api.leaderPool_(rk)[0].key, K1, "and cannot lead: a leader needs 3 runs");
  items[api.canonKey_(K1)] = it(K1, [-1.0, -1.1, -0.9, -1.05, -0.95, 6.0]); rk = api.rankSetups_(items).rows;
  const k1 = rk.find(r => r.n === 6); assert.ok(k1.mean < -0.4, "one freak run is clipped, the setup stays good: " + k1.mean);
  assert.deepStrictEqual(api.rankSetups_({}).rows, []);
  // the decision: first release, a near-tie holds, a clear gain switches, a missing incumbent switches
  const rows = (o) => Object.keys(o).map(k => Object.assign({ ckey: api.canonKey_(k), key: k, partial: false, se: 0.15, W: o[k].n }, o[k])).sort((a, b) => a.est - b.est);
  let d = api.releaseDecision_(rows({ [K1]: { n: 4, est: -1.0 }, [K2]: { n: 5, est: -0.7 } }), ""); assert.strictEqual(d.action, "first"); assert.strictEqual(d.pick.key, K1);
  d = api.releaseDecision_(rows({ [K1]: { n: 4, est: -1.0 }, [K2]: { n: 5, est: -1.03 } }), K1); assert.strictEqual(d.action, "hold"); assert.ok(d.cand === null || d.cand.key === K2, "a 0.03 gain is inside the doubt");
  d = api.releaseDecision_(rows({ [K1]: { n: 4, est: -1.0 }, [K2]: { n: 5, est: -1.09 } }), K1); assert.strictEqual(d.action, "hold"); assert.strictEqual(d.cand.key, K2, "better, but not by more than the doubt: shown as the challenger");
  d = api.releaseDecision_(rows({ [K1]: { n: 4, est: -1.0 }, [K2]: { n: 5, est: -1.4 } }), K1); assert.strictEqual(d.action, "switch"); assert.match(d.why, /^Faster by 0\.400 s\/lap/);
  d = api.releaseDecision_(rows({ [K2]: { n: 5, est: -1.4 } }), K1); assert.strictEqual(d.action, "switch"); assert.match(d.why, /no runs/);
  d = api.releaseDecision_(rows({ [K1]: { n: 2, est: -2.0 }, [K2]: { n: 5, est: -0.5 } }), ""); assert.strictEqual(d.pick.key, K2, "a setup needs 3 runs to be released");
  assert.strictEqual(api.releaseDecision_(rows({ [K1]: { n: 2, est: -2.0 } }), "").action, "none");
  const part = KEY(1, 1, "hard", "", "");   // tactics not recorded
  const pr = rows({ [part]: { n: 6, est: -2.0, partial: true }, [K2]: { n: 3, est: -0.3 } }); pr.forEach(r => { r.partial = r.key === part; });
  assert.strictEqual(api.releaseDecision_(pr, "").pick.key, K2, "a setup without recorded tactics cannot be released while a complete one exists");
  assert.strictEqual(api.releaseDecision_(pr, part).action, "switch", "and a release like that is replaced");
  console.log("engine and release rule: ok");
})();

// 2. first release, the tab's columns and the Release log; a refresh with nothing new changes nothing
let bk = world(), api = load(bk), warns;
addFacts(bk, [].concat(many(MAP, K1, -1.0, 4), many(MAP, K2, -0.4, 4), many(MAP, K3, -0.2, 2), many("Circuit de Monaco", K4, -0.6, 3), many("Shanghai International Circuit", K1, -0.5, 2)));
warns = refresh(api, bk); assert.deepStrictEqual(warns, [], JSON.stringify(warns));
let rel = tab(bk, "Release"); assert.strictEqual(rel[3][0], "Map"); assert.ok(/^Release:/.test(rel[0][0]));
assert.deepStrictEqual(rel[3].slice(0, 8), ["Map", "Status", "Release #", "Released (UTC)", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)", "Noise floor (s/lap)"]);
assert.strictEqual(rel[3].length, 38); assert.strictEqual(rel[3][31], "Setup key"); assert.strictEqual(rel[3][34], "App feed"); assert.strictEqual(rel[3][35], "Scenario");
let r = rowFor(bk, "Release", MAP), H = (n) => col(bk, "Release", n);
assert.strictEqual(r[H("Status")], "Released"); assert.strictEqual(String(r[H("Release #")]), "1"); assert.strictEqual(r[H("Setup key")], K1); assert.strictEqual(String(r[H("Runs")]), "4"); assert.strictEqual(r[H("Tyre text for the app")], "H(Balanced)");
assert.strictEqual(String(r[H("Engine")]), "9"); assert.strictEqual(String(r[H("Handling")]), "5"); assert.strictEqual(r[H("Scenario")], "Dry"); assert.ok(Number(r[H("Avg lap delta (s/lap)")]) < -0.5, r[H("Avg lap delta (s/lap)")]); assert.ok(Number(r[H("Uncertainty (s/lap)")]) > 0);
assert.match(r[H("App feed")], /^Not linked/, "no STATS_ID: the sheet says so"); assert.strictEqual(r[H("Decision")], "First release");
r = rowFor(bk, "Release", "Circuit de Monaco"); assert.strictEqual(r[H("Tyre text for the app")], "S(Balanced)");
r = rowFor(bk, "Release", "Shanghai International Circuit"); assert.strictEqual(r[H("Status")], "Waiting for runs"); assert.strictEqual(r[H("Setup key")], ""); assert.match(r[H("Candidate (not released yet)")], /2 runs, needs 3/);
let log = tab(bk, "Release log"); assert.strictEqual(log.length, 3, "one log row per first release"); assert.strictEqual(log[0].length, 10); assert.strictEqual(log[0][9], "Scenario"); assert.match(log[1].join("\t"), /First release/);
const at0 = rowFor(bk, "Release", MAP)[H("Released (UTC)")];
refresh(api, bk); r = rowFor(bk, "Release", MAP); assert.strictEqual(String(r[H("Release #")]), "1"); assert.strictEqual(r[H("Released (UTC)")], at0); assert.strictEqual(tab(bk, "Release log").length, 3);
assert.strictEqual(api.releasedBuild_(bk, MAP).key, K1); assert.strictEqual(api.releasedBuild_(bk, "Shanghai International Circuit"), null);
console.log("first release: ok");

// 3. a near-tie does not flip the release; a clear gain does, once, with its reason
addFacts(bk, many(MAP, K3, -1.05, 5));   // K3 now has 7 runs and is about as good as K1
refresh(api, bk); r = rowFor(bk, "Release", MAP);
const st3 = r[H("Setup key")]; assert.ok(st3 === K1 || st3 === K3);
const n1 = tab(bk, "Release log").length;
addFacts(bk, many(MAP, K3, -1.0, 4)); refresh(api, bk); addFacts(bk, many(MAP, K1, -1.0, 4)); refresh(api, bk);
assert.ok(tab(bk, "Release log").length <= n1 + 1, "near-ties do not make the release flip back and forth: " + (tab(bk, "Release log").length - n1) + " changes");
addFacts(bk, many(MAP, K2, -2.2, 6)); refresh(api, bk); r = rowFor(bk, "Release", MAP);
assert.strictEqual(r[H("Setup key")], K2, "a setup that is a second better per lap takes over"); assert.ok(Number(r[H("Release #")]) >= 2); assert.ok(r[H("Previous release")] === K1 || r[H("Previous release")] === K3);
log = tab(bk, "Release log"); assert.match(log[log.length - 1][8], /^Faster by|no runs/, log[log.length - 1][8]); assert.strictEqual(log[log.length - 1][9], "Dry");
const rel2 = Number(r[H("Release #")]); refresh(api, bk); assert.strictEqual(Number(rowFor(bk, "Release", MAP)[H("Release #")]), rel2, "stable once settled");
console.log("hysteresis: ok");

// 4. wet races and races whose weather changes: their own releases on the Weather release tab, the dry release untouched
const K5 = KEY(5, 9, "inter"), K6 = KEY(5, 9, "hard", "Balanced", "Balanced", "|follow|");
addFacts(bk, [].concat(many(MAP, K5, -0.8, 4, { path: "rain", weather: "rain" }), many(MAP, K1, 0.9, 4, { path: "rain", weather: "rain" }), many(MAP, K6, -0.9, 4, { path: "dry>rain" }), many(MAP, K1, 0.2, 4, { path: "dry>rain" })));
refresh(api, bk);
const WH = (n) => col(bk, "Weather release", n);
let w = rowFor(bk, "Weather release", MAP, "Wet"); assert.ok(w, "a Wet row"); assert.strictEqual(w[WH("Status")], "Released"); assert.strictEqual(w[WH("Setup key")], K5); assert.strictEqual(w[WH("Tyre")], "inter");
w = rowFor(bk, "Weather release", MAP, "Weather changes"); assert.ok(w); assert.strictEqual(w[WH("Setup key")], displayKey_ok(K6)); assert.strictEqual(w[WH("Pit plan")], "follow");
function displayKey_ok(k) { return load(book([])).displayKey_(k); }
assert.strictEqual(rowFor(bk, "Release", MAP)[H("Setup key")], K2, "the dry release did not move for rain results");
assert.ok(!tab(bk, "Release").slice(4).some(x => x[H("Scenario")] !== "Dry"), "only dry rows on the Release tab");
const lead = tab(bk, "Leaders").slice(4).filter(x => x[0] === MAP).map(x => x[1]); assert.deepStrictEqual(lead.sort(), ["Dry", "Weather changes", "Wet"]);
// a wet or changing-weather build that is slower than the other car is not released; it is shown as the best so far
{
  const bkw = world(), aw = load(bkw), MON = "Circuit de Monaco";
  addFacts(bkw, [].concat(many(MON, K1, -1.0, 4), many(MON, K5, 0.6, 4, { path: "rain", weather: "rain" }), many(MON, K6, -0.5, 4, { path: "dry>rain" })));
  refresh(aw, bkw); const WHw = (n) => col(bkw, "Weather release", n);
  const wet = rowFor(bkw, "Weather release", MON, "Wet"); assert.strictEqual(wet[WHw("Status")], "No build beats the other car yet"); assert.strictEqual(wet[WHw("Setup key")], ""); assert.strictEqual(wet[WHw("Release #")], ""); assert.match(wet[WHw("Candidate (not released yet)")], /best so far \+0\.\d+ s\/lap, 4 runs/);
  const mix = rowFor(bkw, "Weather release", MON, "Weather changes"); assert.strictEqual(mix[WHw("Status")], "Released"); assert.strictEqual(mix[WHw("Setup key")], K6);
  assert.strictEqual(rowFor(bkw, "Release", MON)[col(bkw, "Release", "Setup key")], K1, "the dry release is not gated");
  // a wet release that the data later turns against the other car is withdrawn
  addFacts(bkw, many(MON, KEY(4, 4, "inter"), -1.2, 4, { path: "rain", weather: "rain" })); refresh(aw, bkw);
  assert.strictEqual(rowFor(bkw, "Weather release", MON, "Wet")[WHw("Status")], "Released");
}
console.log("weather scenarios: ok");

// 5. the Leaders tab says what happened to its #1; the Findings tab is rewritten from the same ranking
const L = tab(bk, "Leaders"), lh = L[3]; assert.strictEqual(lh[4], "Avg lap delta (s/lap)"); assert.strictEqual(lh[20], "Release");
const ld = L.slice(4).find(x => x[0] === MAP && x[1] === "Dry"); assert.strictEqual(ld[15], K2); assert.match(ld[20], /release/i);
const ft = bk.sheets.find(s => s.name === MAP + " Findings") || bk.insertSheet(MAP + " Findings");
ft.rows = [["Findings: " + MAP], [], [], [], [], [], ["=SPILL()"]]; warns = refresh(api, bk); assert.deepStrictEqual(warns, [], JSON.stringify(warns));
const f = tab(bk, MAP + " Findings"); assert.strictEqual(f[3][3], "Average lap delta (s/lap)"); assert.match(f[6][1], /^DRY RACES: \d+ runs/); assert.strictEqual(f[7][1], K2); assert.strictEqual(f[7][6], "Leader"); assert.ok(f.slice(6).some(x => /^WET RACES/.test(String(x[1]))));
assert.ok(f.slice(6).every(x => String(x[0]) !== "=SPILL()"), "the old spill formula is gone");
console.log("leaders and findings: ok");

// 6. the old Release tab (alpha.78: Median delta, 35 columns) is read: its release number carries on, its setup is the incumbent
const bk6 = world(), a6 = load(bk6), oldHead = ["Map", "Status", "Release #", "Released (UTC)", "Runs", "Median delta (s)", "Margin over #2 (s)", "Noise floor (s)", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire", "Fuel", "Mechanic", "Composure", "Tyre", "Fuel laps", "Chassis", "Strategy", "Pace mode", "Defend", "Tyre text for the app", "Pit plan", "Nitro plan", "Setup key", "Previous release", "Candidate (not released yet)", "App feed"];
const oldRow = Array(35).fill(""); oldRow[0] = MAP; oldRow[1] = "Released"; oldRow[2] = "7"; oldRow[3] = "2026-12-12 09:00"; oldRow[4] = "4"; oldRow[5] = "-1.5"; oldRow[31] = K2.replace("Balanced|Balanced|Off", "Balanced|Neutral|Off");
bk6.sheets.push(sheet("Release", [["Release: old"], ["Updated (UTC)", "x"], [], oldHead, oldRow]));
addFacts(bk6, [].concat(many(MAP, K2, -1.0, 4), many(MAP, K1, -1.02, 4)));
refresh(a6, bk6); r = rowFor(bk6, "Release", MAP); const H6 = (n) => col(bk6, "Release", n);
assert.strictEqual(String(r[H6("Release #")]), "7", "the old key (written with 'Neutral') is still the incumbent: a 0.02 s/lap difference does not flip it"); assert.strictEqual(r[H6("Setup key")], oldRow[31]);
console.log("old Release tab: ok");

// 7. publishing to PLLStats: the released dry build, the app's note, only differences, a person's differently named row only gets numbers; the Release tab's App feed says what happened
const RH = ["Map", "Priority", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Pits", "4 Lap tires", "6 Lap tires", "8 Lap tires", "10 Lap tires", "Notes, Comments, Future Testing"];
const bk7 = world(), a7 = load(bk7), human = ["Albert Park", "Handling", 7, 7, 1, 1, 10, 5, 1, 1, 1, 5, "6/4/1/1", "H(Balanced)", "", "", "", "my own note"], ranked = book([sheet("Ranked", [RH, human, ["Circuit de Monaco", "Aero"]], 100)]);
a7.stats.STATS = ranked; a7.props.STATS_ID = "STATS";
addFacts(bk7, [].concat(many(MAP, K1, -1.0, 4), many("Circuit de Monaco", K4, -0.6, 3)));
refresh(a7, bk7); const errs = []; const done = a7.publishMaps_(bk7, [], errs); assert.deepStrictEqual(errs, []); assert.deepStrictEqual(done.sort(), ["Albert Park Circuit", "Circuit de Monaco"], "both rows changed (Albert Park only in its numbers): " + JSON.stringify(done));
const RR = ranked.getSheetByName("Ranked").rows, rc = (n) => RH.indexOf(n);
const mon = RR.find(x => x[0] === "Circuit de Monaco"); assert.strictEqual(mon[rc("Engine")], "6"); assert.strictEqual(mon[rc("6 Lap tires")], "S(Balanced)"); assert.strictEqual(mon[rc("Priority")], "Aero"); assert.match(mon[rc("Notes, Comments, Future Testing")], /^Auto: release 1, 3 runs, avg [+-]\d+\.\d{3} s\/lap vs the other car$/);
const ap = RR[1]; assert.strictEqual(ap[rc("Notes, Comments, Future Testing")], "my own note"); assert.strictEqual(ap[rc("4 Lap tires")], "H(Balanced)", "tyre plans of a row somebody named differently are theirs"); assert.strictEqual(String(ap[rc("Handling")]), "5", "the numbers follow the release");
assert.match(rowFor(bk7, "Release", "Circuit de Monaco")[col(bk7, "Release", "App feed")], /^Published to PLLStats Ranked/);
const again = a7.publishMaps_(bk7, [], []); assert.deepStrictEqual(again, [], "nothing changed, nothing written");
assert.match(rowFor(bk7, "Release", "Circuit de Monaco")[col(bk7, "Release", "App feed")], /^Published/, "the feed text stays");
// a release that changes is published on the next call, with the note's numbers
addFacts(bk7, many("Circuit de Monaco", KEY(3, 3, "hard"), -2.5, 8)); refresh(a7, bk7); const d2 = a7.publishMaps_(bk7, [], []); assert.deepStrictEqual(d2, ["Circuit de Monaco"]);
assert.match(RR.find(x => x[0] === "Circuit de Monaco")[rc("Notes, Comments, Future Testing")], /^Auto: release 2, 8 runs/);
// PLLStats unreachable: said on the tab, the rest carries on
const bk8 = world(), a8 = load(bk8); a8.props.STATS_ID = "NOPE"; addFacts(bk8, many(MAP, K1, -1.0, 3)); refresh(a8, bk8); const e8 = []; assert.deepStrictEqual(a8.publishMaps_(bk8, [], e8), []); assert.ok(e8.length === 1 && /cannot open PLLStats/.test(e8[0]));
assert.match(rowFor(bk8, "Release", MAP)[col(bk8, "Release", "App feed")], /^Publish failed/);
console.log("publishing: ok");

// 8. close calls and the rain-following variant queue plan rows once
const bk9 = world(), a9 = load(bk9);
addFacts(bk9, [].concat(many(MAP, K1, -1.0, 4), many(MAP, K2, -1.04, 3), many(MAP, K1, 0.3, 2, { path: "rain", weather: "rain" })));
refresh(a9, bk9); const plan = () => tab(bk9, "Plan").slice(10);
const rc9 = plan().filter(x => /^RC-/.test(x[1])); assert.ok(rc9.length >= 1 && rc9.length <= 4, JSON.stringify(rc9.map(x => x[1]))); assert.ok(rc9.every(x => x[5] === "Pending" && x[6] === MAP && x[8] === ""), "dry close calls need no weather");
const bf9 = plan().filter(x => /^BF-/.test(x[1])); assert.ok(bf9.some(x => /\|follow\|/.test(x[2])), "the dry leader with a rain-following pit plan is queued for rain"); assert.ok(bf9.every(x => x[8] === "rain"));
const n9 = plan().length; refresh(a9, bk9); assert.strictEqual(plan().length, n9, "not queued twice");
console.log("close calls and follow variant: ok");

// 9. the Ladder tab counts the ranked races of the Ranked tab
const bkL = world(), aL = load(bkL), LH = aL.RANKED_V1_HEADER_;
const lr = (id, at, drv, track, fin, wx, b, a, car, tyre, dnf) => [id, at, drv, track, 4, fin, dnf || "No", 30, 31, 1, wx, car || "7/7/1/1", "10/5/1/1/1/6", "6/4/1/1", tyre || "hard", 1, b, a, a - b, "", "{}"];
bkL.sheets.push(sheet("Ranked", [LH, lr("r1", "2026-12-13T10:00:00.000Z", "d1", "Bahrain", 1, "dry", 1200, 1210), lr("r2", "2026-12-13T10:20:00.000Z", "d1", "Bahrain", 5, "rain", 1210, 1204), lr("r3", "2026-12-13T10:40:00.000Z", "d1", "Monaco", 3, "dry", 1204, 1207), lr("r4", "2026-12-13T11:00:00.000Z", "d2", "Monaco", 2, "dry", 1000, 1008, "7/7/1/1", "hard", "Yes")]));
assert.ok(aL.writeLadderTab_(bkL) > 10); const lt = tab(bkL, "Ladder"), lf = (t) => lt.find(x => x[0] === t);
assert.match(lt[1][2], /Nothing here is estimated/); const d1 = lf("d1"); assert.deepStrictEqual(d1.slice(1, 4).map(String), ["3", "1", "2"], "races, wins, podiums"); assert.strictEqual(String(d1[6]), "1200"); assert.strictEqual(String(d1[7]), "1207"); assert.strictEqual(d1[8], "+7");
const dd2 = lf("d2"); assert.strictEqual(String(dd2[1]), "1"); assert.strictEqual(String(dd2[5]), "1", "a DNF is counted and not averaged into the finish"); assert.strictEqual(String(dd2[4]), "", "no finishing race: no average finish");
assert.ok(lf("Bahrain") && lf("rain") && lt.some(x => /^RATING HISTORY/.test(x[0])), "track, weather and history sections");
console.log("ladder: ok");
// 10. the Leaders tab written outside a refresh (the guide's write path) still says what the Release tabs hold; the Ladder follows a new ranked race, throttled
(() => {
  const bkx = world(), ax = load(bkx);
  addFacts(bkx, [].concat(many(MAP, K1, -1.0, 4), many(MAP, K2, -0.4, 4)));
  refresh(ax, bkx);
  const facts = ax.readFacts_(bkx).rows; ax.writeLeadersTab_(bkx, facts);   // no eng, no rel
  const row = tab(bkx, "Leaders").slice(4).find(x => x[0] === MAP && x[1] === "Dry");
  assert.strictEqual(row[20], "Released (this is the release)", row[20]);
  // a ranked race through the receiver rebuilds the Ladder once; a second one inside 30 s does not
  const rr = (id, pos) => ({ key: "k", action: "ranked_v1", race: { id, ranked: true, track: "Bahrain", laps: 4, position: pos, dnf: false, driver: "d1", recordedAt: "2026-12-14T10:00:00.000Z", weather: "dry", ratingBefore: 1000, ratingAfter: 1005, ratingDelta: 5, details: {} } });
  const post = (b) => ax.doPost({ postData: { contents: JSON.stringify(b) } });
  ax.props.UPLOAD_KEY = "k"; ax.props.UPLOAD_KEYS = ""; 
  post(rr("RACE-AAAA-0001", 1));
  const first = tab(bkx, "Ladder"); assert.ok(first.length > 5, "Ladder built after the first race");
  const n1 = JSON.stringify(first); post(rr("RACE-AAAA-0002", 2));
  assert.strictEqual(JSON.stringify(tab(bkx, "Ladder")), n1, "a race inside the throttle window does not rebuild it");
  ax.props.LADDER_AT = "1"; post(rr("RACE-AAAA-0003", 3)); assert.strictEqual(tab(bkx, "Ranked").length, 4, "three ranked races stored");
  assert.notStrictEqual(JSON.stringify(tab(bkx, "Ladder")), n1, "after the window it follows");
  console.log("leaders fallback and ladder throttle: ok");
})();
console.log("RELEASE ENGINE ALL OK");
