// The Ranked tab's receiver (action ranked_v1), the house format it applies, and the plan's "Done (id)" status read back by the reconcile step. A small in-memory SpreadsheetApp.
const fs = require("fs"), assert = require("assert");
function sheet(name, rows) {
  const sh = { name, rows: (rows || []).map(r => r.slice()), maxRows: 30, hidden: false, frozen: 0, widths: {}, tab: null, fills: {}, bold: {}, fmt: {}, wrap: {} };
  const grid = (r, c, nr, nc) => { const o = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } o.push(row); } return o; };
  const put = (r, c, vals) => vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("The coordinates of the range are outside the dimensions of the sheet."); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); sh.rows[r - 1 + i][c - 1 + j] = v; }));
  const rng = (r, c, nr, nc) => { nr = nr || 1; nc = nc || 1; const o = {
    getValues: () => grid(r, c, nr, nc), getValue: () => grid(r, c, 1, 1)[0][0], setValues: v => { put(r, c, v); return o; }, setValue: v => { put(r, c, [[v]]); return o; },
    setFontWeight: w => { sh.bold[r + ":" + c] = w; return o; }, setBackground: b => { sh.fills[r + ":" + c] = b; return o; }, setNumberFormat: f => { sh.fmt[r + ":" + c] = f; return o; }, setWrapStrategy: w => { sh.wrap[r + ":" + c] = w; return o; },
    createTextFinder: t => ({ matchEntireCell: () => ({ findNext: () => { for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) if (String(grid(r + i, c + j, 1, 1)[0][0]) === t) return { getRow: () => r + i }; return null; } }) }) }; return o; };
  Object.assign(sh, { getName: () => name, getLastRow: () => { let l = 0; sh.rows.forEach((row, i) => { if (row.some(v => v !== "" && v !== undefined)) l = i + 1; }); return l; }, getMaxRows: () => sh.maxRows, getMaxColumns: () => 40, insertRowsAfter: (a, n) => { sh.maxRows += n; },
    getRange: rng, setFrozenRows: n => { sh.frozen = n; }, setColumnWidth: (c, w) => { sh.widths[c] = w; }, getTabColor: () => sh.tab, setTabColor: c => { sh.tab = c; }, hideSheet: () => { sh.hidden = true; } });
  return sh;
}
function world(sheets) { const bk = { sheets, getSheetByName: n => sheets.find(s => s.name === n) || null, getSheets: () => sheets, insertSheet: n => { const s = sheet(n, []); sheets.push(s); return s; }, getName: () => "PLLRanked" }; return bk; }
function load(bk) {
  const src = fs.readFileSync("tools/pll_upload.gs", "utf8"), props = { UPLOAD_KEY: "k" }, lock = { waitLock() {}, releaseLock() {} };
  const g = { SpreadsheetApp: { getActiveSpreadsheet: () => bk, WrapStrategy: { CLIP: "CLIP" } }, LockService: { getScriptLock: () => lock }, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null }) },
    ContentService: { createTextOutput: s => ({ s, setMimeType() { return this; } }), MimeType: { JSON: "json" } }, Utilities: { formatDate: () => "2026-12-13 00:00" } };
  return new Function(...Object.keys(g), src + "\nreturn { doPost, rankedV1Append_, rankedV1Status_, reconcilePlan_, RANKED_V1_HEADER_, PLAN_FIRST };")(...Object.values(g));
}
const post = (api, body) => JSON.parse(api.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: "k" }, body)) } }).s);
const race = (o) => Object.assign({ ranked: true, id: "20261213T100000Z-ABCDEF-0", recordedAt: "2026-12-13 10:00", driver: "gregory", track: "Albert Park Circuit", laps: 6, position: 2, dnf: false, bestLap: 29.512, cleanMedian: 30.1, stops: 1, weather: "dry",
  car: "7/7/1/1", driverSetup: "10/1/1/1/1/10", crew: "6/4/1/1", startTyre: "soft", nitroUsed: 2, ratingBefore: 1500, ratingAfter: 1512.5, ratingDelta: 12.5, decisions: "pit lap 3", details: { laps: [30.1, 29.9] } }, o || {});

// 1. status needs the key; the receiver says it is there
let bk = world([]), api = load(bk);
assert.strictEqual(post(api, { action: "ranked_v1_status" }).protocol, "pll-ranked-v1");
assert.strictEqual(JSON.parse(api.doPost({ postData: { contents: JSON.stringify({ key: "bad", action: "ranked_v1_status" }) } }).s).error, "bad key");
assert.ok(post(api, { action: "ping" }).features.includes("rankedv1"));

// 2. the first race makes the tab: header, house format, one row; the same race again is a duplicate and adds nothing
let r = post(api, { action: "ranked_v1", race: race() });
assert.ok(r.ok && r.added, JSON.stringify(r));
const tab = bk.getSheetByName("Ranked"); assert.ok(tab, "Ranked tab made");
assert.deepStrictEqual(tab.rows[0], api.RANKED_V1_HEADER_);
assert.strictEqual(tab.rows[1][0], "20261213T100000Z-ABCDEF-0"); assert.strictEqual(tab.rows[1][6], "No"); assert.strictEqual(tab.rows[1][4], 6); assert.strictEqual(tab.rows[1][18], 12.5);
assert.strictEqual(tab.rows[1][20], JSON.stringify({ laps: [30.1, 29.9] }));
assert.strictEqual(tab.frozen, 1, "header row frozen"); assert.strictEqual(tab.fills["1:1"], "#d7d7d7", "header fill"); assert.strictEqual(tab.bold["1:1"], "bold"); assert.strictEqual(tab.tab, "#f19933", "orange: data that comes in"); assert.ok(tab.widths[21] > 300, "the details column is wide");
r = post(api, { action: "ranked_v1", race: race() }); assert.ok(r.ok && r.duplicate && !r.added); assert.strictEqual(tab.getLastRow(), 2);

// 3. what is refused: not ranked, bad id, no track, details too large; formulas are neutralised; a tab with another header is never written
assert.strictEqual(post(api, { action: "ranked_v1", race: race({ ranked: false }) }).error, "ranked race required");
assert.strictEqual(post(api, { action: "ranked_v1", race: race({ id: "short" }) }).error, "invalid race id");
assert.strictEqual(post(api, { action: "ranked_v1", race: race({ id: "20261213T100001Z-ABCDEF-0", track: " " }) }).error, "track required");
assert.strictEqual(post(api, { action: "ranked_v1", race: race({ id: "20261213T100002Z-ABCDEF-0", details: { x: "y".repeat(44000) } }) }).error, "race details too large");
r = post(api, { action: "ranked_v1", race: race({ id: "20261213T100003Z-ABCDEF-0", driver: "=HYPERLINK(\"x\")", dnf: null, position: "2", bestLap: NaN }) });
assert.ok(r.ok && r.added); const last = tab.rows[tab.getLastRow() - 1]; assert.strictEqual(last[2], "'=HYPERLINK(\"x\")"); assert.strictEqual(last[6], "Unknown"); assert.strictEqual(last[5], ""); assert.strictEqual(last[7], "");
const other = sheet("Ranked", [["Map", "Setup"], ["a", "b"]]); bk = world([other]); api = load(bk);
assert.strictEqual(post(api, { action: "ranked_v1", race: race() }).error, "Ranked tab has a different header; no changes made"); assert.strictEqual(other.rows.length, 2, "nothing written");

// 4. a full grid grows instead of failing
bk = world([]); api = load(bk); post(api, { action: "ranked_v1", race: race() }); const t4 = bk.getSheetByName("Ranked"); t4.maxRows = t4.getLastRow();
r = post(api, { action: "ranked_v1", race: race({ id: "20261213T100004Z-ABCDEF-0" }) }); assert.ok(r.ok && r.added, JSON.stringify(r));

// 5. the plan's "Done (id)" status: a finished test whose race is in a run tab stays Done; one that is in none goes back to Pending; "Done id" is read the same way, without brackets in the id
const runTab = sheet("Albert Park Circuit", [[]]); runTab.rows[0][34] = "Race ID"; runTab.rows[1] = []; runTab.rows[1][34] = "RACE-IN-TAB-1"; runTab.rows[2] = []; runTab.rows[2][34] = "RACE-IN-TAB-2";
const plan = sheet("Plan", []); bk = world([plan, runTab]); api = load(bk);
const rows = [["1", "CAL", "k", "none", "w", "Done (RACE-IN-TAB-1)", "Albert Park Circuit"], ["1", "CAL", "k", "none", "w", "Done RACE-IN-TAB-2", "Albert Park Circuit"], ["1", "CAL", "k", "none", "w", "Done (GONE-1)", "Albert Park Circuit"]];
api.reconcilePlan_(bk, plan, rows);
assert.strictEqual(rows[0][5], "Done (RACE-IN-TAB-1)", "a result that is in a run tab stays Done");
assert.strictEqual(rows[1][5], "Done RACE-IN-TAB-2", "the id is read without brackets");
assert.notStrictEqual(rows[2][5], "Done (GONE-1)", "a result that is in no tab goes back in the queue");
console.log("ranked receiver, house format and Done status ok");
