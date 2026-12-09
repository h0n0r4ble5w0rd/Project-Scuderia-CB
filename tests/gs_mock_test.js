// Runs tools/pll_upload.gs against an in-memory SpreadsheetApp: claims, stale claims, reconcile, per-run isolation, row growth, stop switch.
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
  const api = new Function(...Object.keys(g), src + "\nreturn { nextItem_, writeRuns_, reconcilePlan_, matchPlan_, doPost, ensureMapTab_, mapTabName_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; return api;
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
})();
(() => {
  // A manual run on a map the workbook has never seen: its tabs are made from the hidden templates and the run, Map intel row and the first plan rows land in them
  const HEAD = ["Run #", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire ", "Fuel", "Mechanic", "Composure", "Fastest Lap", "Slowest Lap", "Average Lap", "Total Run", "Laps Ran", "Pitted?", "Raw", "Round", "Plan ID", "Weather", "Weather changed?", "Other car avg lap", "Clean laps", "Clean median", "Lap slope (s/lap)", "Delta vs other car", "Setup key", "Race ID"];
  const world = () => {
    const tpl = sheet("Template", [HEAD], 2000); tpl.hidden = true; tpl.maxCols = 72;
    const ftpl = sheet("Findings template", [["Findings: Albert park (lower lap time is better)"], ["='Albert park'!A:A"]], 1000); ftpl.hidden = true;
    return book([sheet("Plan", planHead, 200), sheet("Map intel", [["Map"]], 50), tpl, ftpl]);
  };
  const NAME = "Autódromo Hermanos Rodríguez";
  const run = (track, id) => { const cells = Array(31).fill(""); const set = (n, v) => { cells[HEAD.indexOf(n) - 1] = v; };
    K.split("|").slice(0, 16).forEach((v, i) => { cells[i] = isNaN(Number(v)) || v === "" ? v : Number(v); });
    set("Clean median", 30.3); set("Other car avg lap", 31.0); set("Weather", "dry"); set("Raw", JSON.stringify({ driver: "x", times: [31.2, 30.1, 30.3, 30.0] }));
    return { track, key: K, weather: "dry", raw: JSON.stringify({ driver: "x", times: [31.2, 30.1, 30.3, 30.0] }), cells, tail: [id, "Balanced", "Balanced", "Balanced", "Off"] }; };
  const body = id => ({ raceId: id, build: "", intel: { map: NAME, id: "aut-dromo", length: 2204.8, laps: 4, fastest: 29.6, by: "bot_1", weather: ["dry"], ranked: false, data: "{}" }, runs: [run(NAME, id)] });
  const bk = world(), S = load(bk), r = S.writeRuns_(body("R70"));
  assert.ok(r.ok && r.added === 1 && r.newMaps.join() === NAME && !r.errors.length, JSON.stringify(r));
  const tab = bk.getSheetByName(NAME), fnd = bk.getSheetByName(NAME + " Findings");
  assert.ok(tab && fnd && !tab.hidden && !fnd.hidden, "both tabs exist and are visible");
  assert.ok(fnd.rows[1][0].includes(NAME) && !JSON.stringify(fnd.rows).includes("Albert park"), "Findings formulas point at the new run tab");
  assert.strictEqual(tab.rows[1][0], 1); assert.strictEqual(tab.rows[1][34], "R70"); assert.strictEqual(tab.rows[0][34], "Race ID");
  assert.strictEqual(bk.getSheetByName("Map intel").rows[1][0], NAME); assert.strictEqual(bk.getSheetByName("Map intel").rows[1][4], 1);
  const planRows = bk.getSheetByName("Plan").rows.slice(10).filter(x => x[0] !== undefined && String(x[6]) === NAME);
  assert.ok(r.planned > 0 && planRows.length === r.planned, "the new map gets its first plan rows: " + r.planned);
  // the same race again adds nothing; a second race on the same map reuses the tab and counts in Map intel
  const again = S.writeRuns_(body("R70")); assert.strictEqual(again.added, 0); assert.strictEqual(again.duplicates, 1);
  const r2 = body("R71"); r2.runs[0].raw = JSON.stringify({ driver: "x", times: [31.0, 30.5, 30.4, 30.1] }); r2.runs[0].tail[0] = "R71";
  const second = S.writeRuns_(r2); assert.strictEqual(second.added, 1); assert.deepStrictEqual(second.newMaps, []);
  assert.strictEqual(bk.getSheets().filter(w => w.name === NAME).length, 1); assert.strictEqual(tab.rows[2][0], 2); assert.strictEqual(bk.getSheetByName("Map intel").rows[1][4], 2);
  // a workbook that is not a test workbook (the league one) is refused before anything is created, and says so in a ping
  const league = book([sheet("PLL Telemetry", [["x"]], 50)]), L = load(league);
  const refused = L.writeRuns_(body("R1")); assert.deepStrictEqual([refused.ok, refused.error], [false, "not a test workbook"]); assert.strictEqual(league.getSheetByName("Run sigs"), null);
  L.props.UPLOAD_KEY = "k"; S.props.UPLOAD_KEY = "k";
  const ping = (X) => JSON.parse(X.doPost({ postData: { contents: JSON.stringify({ key: "k", action: "ping" }) } }).text);
  assert.strictEqual(ping(L).rig, false); assert.strictEqual(ping(S).rig, true); assert.ok(ping(S).ok);
  // the Findings copy fails once: the run tab still gets the run, and the next run on that map finishes the Findings tab
  const bk3 = world(), S3 = load(bk3), real = bk3.getSheetByName("Findings template").copyTo; let boom = true;
  bk3.getSheetByName("Findings template").copyTo = ss => { if (boom) { boom = false; throw new Error("quota"); } return real(ss); };
  const h1 = S3.writeRuns_(body("R80")); assert.ok(h1.ok && h1.added === 1 && bk3.getSheetByName(NAME) && !bk3.getSheetByName(NAME + " Findings"));
  const h2 = S3.writeRuns_(r2); assert.ok(h2.ok && bk3.getSheetByName(NAME + " Findings"), "Findings tab made on the next run");
  // a rename that fails leaves no stray "Copy of Template" behind
  const bk4 = world(), S4 = load(bk4), t4 = bk4.getSheetByName("Template"), cp = t4.copyTo;
  t4.copyTo = ss => { const c = cp(ss); c.setName = () => { throw new Error("bad name"); }; return c; };
  assert.throws(() => S4.ensureMapTab_(bk4, NAME), /bad name/); assert.ok(!bk4.getSheets().some(w => /^Copy of/.test(w.name)), "no stray copy");
  // names the workbook keeps for itself get a suffix
  assert.strictEqual(S.mapTabName_("Changes"), "Changes (map)"); assert.strictEqual(S.mapTabName_("Run sigs"), "Run sigs (map)"); assert.strictEqual(S.mapTabName_("It's [a] map?"), "Its a map");
})();
console.log("apps script mock test ok");
