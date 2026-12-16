// Maps with no pit lane (alpha.81) in tools/pll_upload.gs, in the in-memory SpreadsheetApp of gs_mock_test.js: no pit crew in the key, no tyre or fuel tests, points fitted without a crew, the runner told noPit, and typo map names refused.
const fs = require("fs"), assert = require("assert");
function sheet(name, rows, maxRows) {
  const sh = { name, rows: rows.map(r => r.slice()), maxRows: maxRows || 200, maxCols: 50, hidden: false };
  const grid = (r, c, nr, nc) => { const out = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } out.push(row); } return out; };
  const put = (r, c, vals) => { vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("Exceeded grid limits"); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); const t = sh.rows[r - 1 + i]; while (t.length < c - 1 + j) t.push(""); t[c - 1 + j] = v; })); };
  const range = (r, c, nr, nc) => ({ getValues: () => grid(r, c, nr || 1, nc || 1), getValue: () => grid(r, c, 1, 1)[0][0], setValue: v => { put(r, c, [[v]]); return range(r, c, nr, nc); }, setValues: v => { put(r, c, v); return range(r, c, nr, nc); }, setNumberFormat: () => range(r, c, nr, nc) });
  Object.assign(sh, { getName: () => name, getLastRow: () => { let l = 0; sh.rows.forEach((r, i) => { if (r.some(x => x !== "")) l = i + 1; }); return l; }, getMaxRows: () => sh.maxRows, getMaxColumns: () => sh.maxCols,
    insertRowsAfter: (a, n) => { sh.maxRows += n; }, insertColumnsAfter: (a, n) => { sh.maxCols += n; }, getRange: (r, c, nr, nc) => range(r, c, nr, nc), hideSheet: () => { sh.hidden = true; }, showSheet: () => { sh.hidden = false; },
    createTextFinder: t => { const o = { matchCase: () => o, matchFormulaText: () => o, replaceAllWith: r => { sh.rows = sh.rows.map(row => row.map(v => typeof v === "string" ? v.split(t).join(r) : v)); return 1; } }; return o; }, setName: n => { sh.name = n; name = n; return sh; }, copyTo: ss => { const c = sheet("Copy of " + sh.name, sh.rows, sh.maxRows); c.hidden = sh.hidden; c.maxCols = sh.maxCols; ss.sheets.push(c); return c; } });
  return sh;
}
function book(sheets) { const bk = { sheets, getName: () => "Test workbook", getSheetByName: n => sheets.find(s => s.name === n) || null, getSheets: () => sheets, insertSheet: n => { const s = sheet(n, []); sheets.push(s); return s; }, deleteSheet: s => { const i = sheets.indexOf(s); if (i >= 0) sheets.splice(i, 1); } }; return bk; }
function load(bk) {
  const props = {}; const lock = { waitLock() {}, releaseLock() {} };
  const g = { SpreadsheetApp: { getActiveSpreadsheet: () => bk }, LockService: { getScriptLock: () => lock }, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null, setProperty: (k, v) => { props[k] = v; } }) },
    Utilities: { formatDate: (d, tz, f) => { const p = n => String(n).padStart(2, "0"); return d.getUTCFullYear() + "-" + p(d.getUTCMonth() + 1) + "-" + p(d.getUTCDate()) + " " + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes()); }, computeDigest: (a, t) => Array.from(require("crypto").createHash("md5").update(String(t)).digest()), DigestAlgorithm: { MD5: 0 }, newBlob: () => ({}) }, ContentService: { createTextOutput: t => ({ text: t, setMimeType() { return this; } }), MimeType: { JSON: "json" } } };
  const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
  const api = new Function(...Object.keys(g), src + "\nreturn { noPitSet_, nearMap_, crewTxt_, neighbours_, explore_, pointsErr_, noCrew_, planRound_, nextItem_, writeRuns_, reconcilePlan_, matchPlan_, doPost, ensureMapTab_, mapTabName_, releaseAction_, keyPoints_, fitKey_, pointsOf_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; return api;
}
const planHead = Array.from({ length: 9 }, () => []).concat([["Round", "Plan ID", "Setup key to run", "Input changed", "Why", "Status", "Map"]]);

// ---- maps with no pit lane (alpha.81): Circuito da Guia, Red Bull Ring and Sketch Ring give no pit crew, start tyre or fuel plan; their keys leave fields 11 to 16 blank
const TD_PIT = '{"slug":"x","name":"x","viewBox.x":0,"length":2000,"startIdx":5,"realKm":4,"pit.entryS":100,"pit.span":300,"pathDs":"M0,0L1,1"}';
const TD_NOPIT = '{"slug":"x","name":"x","viewBox.x":0,"length":2000,"startIdx":5,"pathDs":"M0,0L1,1"}';
const intelHead = ["Map", "Track id", "Length", "Laps (latest)", "Races seen", "Last race", "Fastest lap seen (s)", "Set by", "Weather seen", "Ranked seen", "Track data"];
const run = (crew) => [1, 7, 7, 1, 1, 10, 1, 1, 1, 1, 10, "", "", crew[0], crew[1], crew[2], crew[3], 30, 31, 30.5, 100, 4, "no"];
const KN = "7|5|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off";   // no pit crew, no tyre, no fuel
const KP = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
const world = (planRows) => book([
  sheet("Plan", planHead.concat(planRows), 400),
  sheet("Map intel", [intelHead, ["Sketch Ring", "sketch", 1088, 3, 1, "R1", 14, "me", "dry", "", TD_NOPIT], ["Red Bull Ring", "rb", 2616, 6, 3, "R2", 24, "me", "dry", "", TD_NOPIT], ["Hungaroring", "hu", 3432, 4, 142, "R3", 29, "me", "dry", "", TD_PIT], ["Guia Noted", "gn", 2268, 4, 7, "R4", 33, "me", "dry", "", TD_NOPIT], ["Fresh Map", "fm", 2000, 4, 0, "", "", "", "", "", ""]]),
  sheet("Sketch Ring", [["Run #"], run(["", "", "", ""])], 100),
  sheet("Red Bull Ring", [["Run #"], run(["", "", "", ""]), run(["", "", "", ""])], 100),
  sheet("Hungaroring", [["Run #"], run([6, 4, 1, 1])], 100),
  sheet("Guia Noted", [["Run #"], run([6, 4, 1, 1])], 100),   // a pit crew was recorded here once: the map has a pit lane whatever its track data says
]);
(() => {
  const S = load(world([]));
  const bk = world([]), S2 = load(bk), set = S2.noPitSet_(bk);
  assert.deepStrictEqual(Object.keys(set).sort(), ["red bull ring", "sketch ring"], "only maps whose track data has no pit lane and whose runs never had a crew");
  assert.strictEqual(S.crewTxt_(["", "", "", ""]), "No pit crew"); assert.strictEqual(S.crewTxt_([6, 4, 1, 1]), "6 / 4 / 1 / 1");
  // points and fitting
  assert.strictEqual(S.keyPoints_(KN), null, "unchanged for a map with a pit lane: a key with no crew is not usable");
  assert.strictEqual(S.keyPoints_(KN, true), 10 + 18, "no pit lane: car and driver points only");
  assert.strictEqual(S.keyPoints_(KP, true), 12 + 18 + 8);
  const f = S.fitKey_(KN, [12, 18, 8], true);
  assert.strictEqual(f.key, "7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off"); assert.ok(f.changed);
  assert.ok(!S.fitKey_(KN, [12, 18, 8], false).changed, "a pit-lane map's key with no crew is left alone");
  assert.strictEqual(S.fitKey_(KP, [12, 18, 8], true).changed, false, "a full key already fits");
  assert.strictEqual(S.pointsErr_("7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off", [12, 18, 8], true), "");
  assert.ok(/pit crew/.test(S.pointsErr_("7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off", [12, 18, 8], false)));
  // the planner: no tyre, fuel or crew change on such a map
  const names = (k, np) => S.neighbours_(k, np).map(x => x[1]).concat(S.explore_(k, np).map(x => x[1])).join(" ; ");
  assert.ok(!/Tire|Fuel|Mechanic|Composure/.test(names("7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off", true)));
  assert.ok(/Engine|Handling|Pace|Strategy/.test(names("7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off", true)), "car, driver and tactics are still tested");
  assert.ok(/Tire Compound/.test(names("7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off", false)), "a pit-lane map still tests tyres");
  const cal = S.planRound_([], [], "Sketch Ring", { noPit: true }); assert.strictEqual(cal.length, 6, "calibration rows are planned for a map with no runs of its own");
})();
(() => {   // the runner's ask: a map with no pit lane gets its row, fitted to the room's points, flagged noPit
  const bk = world([[1, "CAL", KN, "none", "x", "Pending", "Sketch Ring"], [1, "CAL", KP, "none", "x", "Pending", "Hungaroring"]]), S = load(bk), plan = bk.getSheetByName("Plan");
  const a = S.nextItem_({ map: "Sketch Ring", who: "A", points: "12/18/8" });
  assert.ok(a.ok && !a.none, JSON.stringify(a)); assert.strictEqual(a.noPit, true); assert.strictEqual(a.laps, 3, "the map's usual race length");
  assert.strictEqual(a.item.key, "7|7|1|1|10|1|1|1|1|10|||||||formula|Balanced|Balanced|Off"); assert.ok(a.fitted);
  assert.strictEqual(plan.rows[10][2], a.item.key, "the row carries the key that is really run");
  const h = S.nextItem_({ map: "Hungaroring", who: "B", points: "12/18/8" });
  assert.ok(h.ok && !h.none && h.noPit === false, "a map with a pit lane is not flagged");
})();
(() => {   // a typo in the runner's Map setting queues nothing; a genuinely new map still starts its calibration
  const bk = world([]), S = load(bk), plan = bk.getSheetByName("Plan"), before = plan.rows.length;
  const t = S.nextItem_({ map: "Hungaroing", who: "A", startKey: KP, points: "12/18/8" });
  assert.ok(t.ok && t.none && /Did you mean "Hungaroring"/.test(t.reason), JSON.stringify(t)); assert.strictEqual(plan.rows.length, before, "nothing was queued");
  const n = S.nextItem_({ map: "Bernardo", who: "A", startKey: KP, points: "12/18/8" });
  assert.ok(n.ok && !n.none && n.item.planId === "CAL", "a map no known name is near is a new map: " + JSON.stringify(n));
  const ex = S.nextItem_({ map: "Albert Park", who: "A", startKey: KP, points: "12/18/8" });   // the same map as "Albert Park Circuit": not a typo of anything
  assert.ok(ex.ok, JSON.stringify(ex));
  assert.strictEqual(S.nearMap_(bk, "Hungaroring"), ""); assert.strictEqual(S.nearMap_(bk, "Monza"), "", "short names are never matched");
})();
(() => {   // a row whose setup key no runner can set up (a stat of 11) is marked and skipped, not handed out again and again
  const BAD = "11|11|10|10|10|10|10|7|||hard|8|6|5|4|4|formula|Balanced|Balanced|Off";
  const mkw = () => world([[1, "CAL", BAD, "none", "x", "Pending", "Hungaroring"], [1, "CAL", BAD, "none", "x", "Pending", "Hungaroring"], [1, "CAL", KP, "none", "x", "Pending", "Hungaroring"]]);
  let bk = mkw(), S = load(bk), plan = bk.getSheetByName("Plan");
  const d = S.nextItem_({ map: "Hungaroring", who: "A", points: "12/18/8", dry: true });
  assert.ok(d.ok && !d.none && d.item.key === KP, "a dry ask also steps over the bad rows: " + JSON.stringify(d));
  assert.strictEqual(plan.rows[10][5], "Pending", "a dry ask writes nothing");
  const a = S.nextItem_({ map: "Hungaroring", who: "A", points: "12/18/8" });
  assert.ok(a.ok && !a.none && a.item.key === KP, JSON.stringify(a));
  assert.strictEqual(plan.rows[10][5], "Skipped: not a usable setup key"); assert.strictEqual(plan.rows[11][5], "Skipped: not a usable setup key");
  assert.ok(/^Running since/.test(plan.rows[12][5]), "the usable row is the one claimed: " + plan.rows[12][5]);
  // a key with no pit crew is a usable key (four-lap races, or a map with no pit lane): never skipped by this rule
  bk = world([[1, "CAL", KN, "none", "x", "Pending", "Hungaroring"]]); S = load(bk);
  const c = S.nextItem_({ map: "Hungaroring", who: "A", points: "12/18/8" });
  assert.ok(c.ok && !c.none && /^Running since/.test(bk.getSheetByName("Plan").rows[10][5]), JSON.stringify(c));
})();
console.log("gs no-pit-lane tests ok");
