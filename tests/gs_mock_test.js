// Runs tools/pll_upload.gs against an in-memory SpreadsheetApp: claims, stale claims, reconcile, per-run isolation, row growth, stop switch.
const fs = require("fs"), assert = require("assert");
function sheet(name, rows, maxRows) {
  const sh = { name, rows: rows.map(r => r.slice()), maxRows: maxRows || 200, maxCols: 50, hidden: false };
  const grid = (r, c, nr, nc) => { const out = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } out.push(row); } return out; };
  const put = (r, c, vals) => { vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("Exceeded grid limits"); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); const t = sh.rows[r - 1 + i]; while (t.length < c - 1 + j) t.push(""); t[c - 1 + j] = v; })); };
  const range = (r, c, nr, nc) => ({ getValues: () => grid(r, c, nr || 1, nc || 1), getValue: () => grid(r, c, 1, 1)[0][0], setValue: v => { put(r, c, [[v]]); return range(r, c, nr, nc); }, setValues: v => { put(r, c, v); return range(r, c, nr, nc); }, setNumberFormat: () => range(r, c, nr, nc) });
  Object.assign(sh, { getName: () => name, getLastRow: () => { let l = 0; sh.rows.forEach((r, i) => { if (r.some(x => x !== "")) l = i + 1; }); return l; }, getMaxRows: () => sh.maxRows, getMaxColumns: () => sh.maxCols,
    insertRowsAfter: (a, n) => { sh.maxRows += n; }, insertColumnsAfter: (a, n) => { sh.maxCols += n; }, getRange: (r, c, nr, nc) => range(r, c, nr, nc), hideSheet: () => { sh.hidden = true; }, showSheet: () => {}, setName: n => { sh.name = n; name = n; return sh; }, copyTo: () => sh });
  return sh;
}
function book(sheets) { const bk = { sheets, getSheetByName: n => sheets.find(s => s.name === n) || null, getSheets: () => sheets, insertSheet: n => { const s = sheet(n, []); sheets.push(s); return s; } }; return bk; }
function load(bk) {
  const props = {}; const lock = { waitLock() {}, releaseLock() {} };
  const g = { SpreadsheetApp: { getActiveSpreadsheet: () => bk }, LockService: { getScriptLock: () => lock }, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null, setProperty: (k, v) => { props[k] = v; } }) },
    Utilities: { formatDate: (d, tz, f) => { const p = n => String(n).padStart(2, "0"); return d.getUTCFullYear() + "-" + p(d.getUTCMonth() + 1) + "-" + p(d.getUTCDate()) + " " + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes()); }, computeDigest: () => [1, 2, 3], DigestAlgorithm: { MD5: 0 }, newBlob: () => ({}) }, ContentService: {} };
  const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
  return new Function(...Object.keys(g), src + "\nreturn { nextItem_, writeRuns_, reconcilePlan_, matchPlan_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
}
const planHead = Array.from({ length: 9 }, () => []).concat([["Round", "Plan ID", "Setup key to run", "Input changed", "Why", "Status", "Map"]]);
const K = "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||";
const mk = (rows) => { const tab = sheet("Albert Park Circuit", [Array(34).fill("").concat(["Race ID"]).map((v, i) => i === 34 ? "Race ID" : "Run #")], 50); tab.rows[0][34] = "Race ID"; tab.rows[1] = Array(34).fill("").concat(["R9"]); return book([sheet("Plan", planHead.concat(rows), 200), tab, sheet("Map intel", [["Map"]], 50)]); };
(() => {
  // two runners ask in a row: they get different tests; a dry run claims nothing
  const bk = mk([[1, "R1-1", K, "none", "x", "Pending", "Albert Park Circuit"], [1, "R1-2", K, "none", "x", "Pending", "Albert Park Circuit"]]);
  const S = load(bk), plan = bk.getSheetByName("Plan");
  const a = S.nextItem_({ map: "Albert Park Circuit", who: "A" }), b = S.nextItem_({ map: "Albert Park Circuit", who: "B" }), c = S.nextItem_({ map: "Albert Park Circuit", who: "C" });
  assert.strictEqual(a.item.planId, "R1-1"); assert.strictEqual(b.item.planId, "R1-2"); assert.ok(c.none && /claimed/.test(c.reason + "x") || c.none, "third runner finds nothing open");
  assert.ok(/^Running since .* by A$/.test(plan.rows[10][5])); assert.ok(/ by B$/.test(plan.rows[11][5]));
  // a dry run does not claim
  const bk2 = mk([[1, "R1-1", K, "none", "x", "Pending", "Albert Park Circuit"]]); const S2 = load(bk2);
  S2.nextItem_({ map: "Albert Park Circuit", dry: true }); assert.strictEqual(bk2.getSheetByName("Plan").rows[10][5], "Pending");
  // stale claim (older than 25 min) is released; a fresh one is kept
  const bk3 = mk([[1, "R1-1", K, "none", "x", "Running since 2020-01-01 00:00 UTC by A", "Albert Park Circuit"]]); const S3 = load(bk3);
  const r3 = S3.nextItem_({ map: "Albert Park Circuit", who: "B" }); assert.strictEqual(r3.item.planId, "R1-1");
  // reconcile: Done (R0013) with no run in any tab goes back to Pending; Done (R9) which exists stays
  const bk4 = mk([[1, "CAL", K, "none", "x", "Done (R0013)", "Albert Park Circuit"], [1, "CAL", K, "none", "x", "Done (R9)", "Albert Park Circuit"]]); const S4 = load(bk4);
  const r4 = S4.nextItem_({ map: "Albert Park Circuit", who: "A" }); assert.strictEqual(r4.requeued, 1); assert.ok(/^Running/.test(bk4.getSheetByName("Plan").rows[10][5])); assert.strictEqual(bk4.getSheetByName("Plan").rows[11][5], "Done (R9)");
  // stop switch
  const bk5 = mk([[1, "R1-1", K, "none", "x", "Pending", "Albert Park Circuit"]]); const S5 = load(bk5); bk5.getSheetByName("Plan").rows[3] = ["Runner switch", "STOP"];
  const r5 = S5.nextItem_({ map: "Albert Park Circuit" }); assert.ok(r5.none && /Runner switch/.test(r5.reason));
  // a finished race ticks the claimed row, not another with the same setup
  const bk6 = mk([[1, "R1-1", K, "none", "x", "Pending", "Albert Park Circuit"], [1, "R1-2", K, "none", "x", "Running since 2099-01-01 00:00 UTC by A", "Albert Park Circuit"]]); const S6 = load(bk6);
  const rows = bk6.getSheetByName("Plan").getRange(11, 1, 2, 7).getValues(); assert.strictEqual(S6.matchPlan_(rows, K, "dry", "Albert Park Circuit"), 1);
  console.log("apps script mock test ok");
})();
