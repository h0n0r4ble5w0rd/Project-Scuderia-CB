// Release tab (alpha.75): the setup the app releases for each map, read from the Findings tabs, in an in-memory SpreadsheetApp (the harness of gs_keybuilds_test.js).
const fs = require("fs"), assert = require("assert");
function sheet(name, rows, maxRows) {
  const sh = { name, rows: rows.map(r => r.slice()), maxRows: maxRows || 200, maxCols: 50, hidden: false };
  const grid = (r, c, nr, nc) => { const out = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } out.push(row); } return out; };
  const put = (r, c, vals) => { vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("Exceeded grid limits"); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); const t = sh.rows[r - 1 + i]; while (t.length < c - 1 + j) t.push(""); t[c - 1 + j] = v; })); };
  const range = (r, c, nr, nc) => ({ getValues: () => grid(r, c, nr || 1, nc || 1), getValue: () => grid(r, c, 1, 1)[0][0], setValue: v => { put(r, c, [[v]]); return range(r, c, nr, nc); }, setValues: v => { put(r, c, v); return range(r, c, nr, nc); }, setNumberFormat: () => range(r, c, nr, nc), clearContent: () => { put(r, c, Array.from({ length: nr || 1 }, () => Array(nc || 1).fill(""))); return range(r, c, nr, nc); } });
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
  const api = new Function(...Object.keys(g), src + "\nreturn { writeReleaseTab_, findingsLeaders_, releaseState_, releasedBuild_, refreshViews_, REL_MIN_RUNS, keysAction_, writeKeysTab_, keyBuildRows_, publishMaps_, publishPlaceholders_, mapKey_, planCounts_, knownMaps_, nextItem_, writeRuns_, matchPlan_, doPost, ensureMapTab_, guideAction_, rebuildAction_, readFacts_, coverRows_, factsOf_, clean_, planMaps_, mapListFor_, guideFor_, factor_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; api.stats = stats; return api;
}

const planHead = Array.from({ length: 9 }, () => []).concat([["Round", "Plan ID", "Setup key to run", "Input changed", "Why", "Status", "Map"]]);
const KEY = (e, h, tyre, st, pace) => [e, h, 1, 1, 10, 1, 1, 1, 1, 10, tyre || "hard", "", 6, 4, 1, 1, "formula", st || "Balanced", pace || "Balanced", "Off"].join("|");
// a Findings tab as the sheet builds it: title, note, blank, header on row 4, two blank rows, then the ranked table (A-H) and the noise floor at J1
function findings(map, ranks, floor) {
  const rows = [["Findings: " + map + " (lower lap time is better)", "", "", "", "", "", "", "", "Noise floor (s)", floor === undefined ? 6.03 : floor], ["Built from the run rows."], [],
    ["Rank", "Setup key", "Runs", "Median delta vs other car (s)", "Spread", "Score", "Status", "Fuel per lap"], [], []];
  ranks.forEach((r, i) => rows.push([String(i + 1), r.key, String(r.runs), String(r.med), "0.7", String(r.score), i === 0 ? "Leader" : "Within noise of leader", "1.075"]));
  return sheet(map + " Findings", rows);
}
const wb = (sheets) => book([sheet("Plan", planHead.concat([])), sheet("Map intel", [["Map"]]), sheet("Findings template", [["x"]]), sheet("Template", [["x"]])].concat(sheets));
const text = (sh) => sh.rows.map(r => r.join("\t")).join("\n");
const rowOf = (sh, map) => sh.rows.slice(4).find(r => r[0] === map);
const H = (name) => { const i = ["Map", "Status", "Release #", "Released (UTC)", "Runs", "Median delta (s)", "Margin over #2 (s)", "Noise floor (s)", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire", "Fuel", "Mechanic", "Composure", "Tyre", "Fuel laps", "Chassis", "Strategy", "Pace mode", "Defend", "Tyre text for the app", "Pit plan", "Nitro plan", "Setup key", "Previous release", "Candidate (not released yet)", "App feed"].indexOf(name); assert.ok(i >= 0, name); return i; };

// 1. first release: the leader of each Findings tab with 3+ runs is released as release 1, with its setup split into columns and the tyre text the app uses
let a = findings("Albert Park Circuit", [{ key: KEY(9, 5), runs: 4, med: -1.36, score: -1.0 }, { key: KEY(8, 6), runs: 4, med: -1.2, score: -0.6 }]);
let b = findings("Circuit de Monaco", [{ key: KEY(7, 7, "medium", "Attack", "Push"), runs: 5, med: -0.5, score: -0.3 }]);
let bk = wb([a, b]); let api = load(bk);
assert.ok(api.writeReleaseTab_(bk) >= 2);
let rel = bk.getSheetByName("Release"); assert.ok(rel, "the Release tab is created");
let r = rowOf(rel, "Albert Park Circuit");
assert.strictEqual(r[H("Status")], "Released"); assert.strictEqual(String(r[H("Release #")]), "1"); assert.strictEqual(String(r[H("Runs")]), "4"); assert.strictEqual(r[H("Median delta (s)")], "-1.36");
assert.strictEqual(String(r[H("Engine")]), "9"); assert.strictEqual(String(r[H("Handling")]), "5"); assert.strictEqual(r[H("Tyre")], "hard"); assert.strictEqual(r[H("Strategy")], "Balanced"); assert.strictEqual(r[H("Tyre text for the app")], "H(Balanced)");
assert.strictEqual(r[H("Setup key")], KEY(9, 5)); assert.strictEqual(String(r[H("Margin over #2 (s)")]), "+0.4", "margin: how far ahead of #2 the leader is");
assert.match(r[H("App feed")], /Not linked/);
r = rowOf(rel, "Circuit de Monaco"); assert.strictEqual(r[H("Tyre text for the app")], "M(Push)"); assert.strictEqual(r[H("Strategy")], "Attack");
let log = bk.getSheetByName("Release log"); assert.ok(log && log.rows.length === 3, "one log row per first release: " + (log && log.rows.length)); assert.match(text(log), /First release/);
console.log("first release ok");

// 2. nothing changed: a refresh keeps the release number, the time and adds no log row
const at0 = rowOf(rel, "Albert Park Circuit")[H("Released (UTC)")];
api.writeReleaseTab_(bk); r = rowOf(bk.getSheetByName("Release"), "Albert Park Circuit");
assert.strictEqual(String(r[H("Release #")]), "1"); assert.strictEqual(r[H("Released (UTC)")], at0); assert.strictEqual(bk.getSheetByName("Release log").rows.length, 3);
console.log("no change ok");

// 3. a new leader with enough runs takes over: release 2, the old key is kept as the previous release, one log row
a.rows = findings("Albert Park Circuit", [{ key: KEY(8, 6), runs: 3, med: -1.5, score: -1.1 }, { key: KEY(9, 5), runs: 4, med: -1.36, score: -1.0 }]).rows;
api.writeReleaseTab_(bk); r = rowOf(bk.getSheetByName("Release"), "Albert Park Circuit");
assert.strictEqual(String(r[H("Release #")]), "2"); assert.strictEqual(r[H("Setup key")], KEY(8, 6)); assert.strictEqual(r[H("Previous release")], KEY(9, 5)); assert.strictEqual(r[H("Status")], "Released");
log = bk.getSheetByName("Release log"); assert.strictEqual(log.rows.length, 4); assert.match(log.rows[3].join("\t"), /New #1 on the Findings page/);
console.log("takeover ok");

// 4. a newer leader with too few runs is only a candidate: the released setup stays, its numbers follow the Findings tab, the log gets nothing
a.rows = findings("Albert Park Circuit", [{ key: KEY(6, 8), runs: 1, med: -2.0, score: -1.9 }, { key: KEY(8, 6), runs: 5, med: -1.4, score: -1.0 }, { key: KEY(9, 5), runs: 4, med: -1.36, score: -0.9 }]).rows;
api.writeReleaseTab_(bk); r = rowOf(bk.getSheetByName("Release"), "Albert Park Circuit");
assert.strictEqual(r[H("Setup key")], KEY(8, 6), "still the released one"); assert.strictEqual(String(r[H("Release #")]), "2"); assert.strictEqual(String(r[H("Runs")]), "5", "its run count follows the Findings tab");
assert.match(r[H("Status")], /newer #1 is waiting/); assert.match(r[H("Candidate (not released yet)")], /1 run, needs 3/); assert.strictEqual(bk.getSheetByName("Release log").rows.length, 4);
console.log("held candidate ok");

// 5. a map whose leader has too few runs and no release yet: nothing is released, the candidate is shown; a map with no Findings tab is listed as not tested
let c = findings("Silverstone Circuit", [{ key: KEY(7, 7), runs: 2, med: -0.4, score: -0.2 }]);
bk.sheets.push(c); bk.getSheetByName("Plan").rows.push(["1", "CAL", KEY(7, 7), "none", "x", "Pending", "Hungaroring"]);
api.writeReleaseTab_(bk); rel = bk.getSheetByName("Release");
r = rowOf(rel, "Silverstone Circuit"); assert.strictEqual(r[H("Status")], "Waiting for runs"); assert.strictEqual(r[H("Setup key")], ""); assert.match(r[H("Candidate (not released yet)")], /2 runs, needs 3/); assert.strictEqual(r[H("Release #")], "");
r = rowOf(rel, "Hungaroring"); assert.ok(r, "a map only in the Plan is listed"); assert.strictEqual(r[H("Status")], "Not tested yet");
assert.strictEqual(rel.rows[3][0], "Map", "header on row 4"); assert.ok(/^Release:/.test(rel.rows[0][0]));
console.log("waiting ok");

// 6. the app's Ranked publishing uses the released setup
const lines = bk.getSheetByName("Release").rows.slice(4).map(x => x[H("Status")]);
assert.deepStrictEqual(api.releasedBuild_(bk, "Albert Park Circuit").key, KEY(8, 6)); assert.strictEqual(api.releasedBuild_(bk, "Silverstone Circuit"), null); assert.ok(lines.length >= 4);
console.log("release tab ok");
