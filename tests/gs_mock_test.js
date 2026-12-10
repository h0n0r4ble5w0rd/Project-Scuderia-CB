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
  const api = new Function(...Object.keys(g), src + "\nreturn { nextItem_, writeRuns_, reconcilePlan_, matchPlan_, doPost, ensureMapTab_, mapTabName_, releaseAction_, keyPoints_, fitKey_, pointsOf_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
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

(() => {
  // Two runners on one map: a runner that asks again gives back the test it still holds (its race matched no row, or it stopped); the other runner's claim is never touched
  const M = "Albert Park Circuit";
  const bk = mk([[1, "R1-1", K, "none", "x", "Pending", M], [1, "R1-2", K, "none", "x", "Pending", M]]);
  const S = load(bk), plan = bk.getSheetByName("Plan");
  const a1 = S.nextItem_({ map: M, who: "A-1" }), b1 = S.nextItem_({ map: M, who: "B-1" });
  assert.strictEqual(a1.item.planId, "R1-1"); assert.strictEqual(b1.item.planId, "R1-2");
  const a2 = S.nextItem_({ map: M, who: "A-1" });
  assert.strictEqual(a2.released, 1, "A's dead claim is given back"); assert.strictEqual(a2.item.planId, "R1-1");
  assert.ok(/ by A-1$/.test(plan.rows[10][5])); assert.ok(/ by B-1$/.test(plan.rows[11][5]), "B keeps its claim");
  // the release action (a runner that stops): exact runner only ("A" is not "A-1"), only the named map
  assert.strictEqual(S.releaseAction_({ who: "A", map: M }).released, 0);
  assert.strictEqual(S.releaseAction_({ who: "A-1", map: "Somewhere Else" }).released, 0);
  assert.strictEqual(S.releaseAction_({ who: "A-1", dry: true, map: M }).released, 0);
  assert.strictEqual(S.releaseAction_({ who: "A-1", map: M }).released, 1); assert.strictEqual(plan.rows[10][5], "Pending"); assert.ok(/ by B-1$/.test(plan.rows[11][5]));
  // nothing free: the reason names who holds the tests
  const c = S.nextItem_({ map: M, who: "C-1" }); assert.ok(c.item, "R1-1 is free again");
  const d = S.nextItem_({ map: M, who: "D-1" }); assert.ok(d.none, "both rows are held"); assert.ok(/claimed by .*B-1 \(1\)/.test(d.reason) && /C-1 \(1\)/.test(d.reason), d.reason);
})();
(() => {
  // The standard setup points (12/18/8) and fitting a plan row to them
  const ONES = "1|1|1|1|1|1|1|1|1|1|hard||1|1|1|1|formula|Balanced|Balanced|Off", GOOD = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
  const bk = mk([]), S = load(bk), plan = bk.getSheetByName("Plan"), STD = [12, 18, 8];
  assert.deepStrictEqual(S.pointsOf_(""), STD); assert.deepStrictEqual(S.pointsOf_("junk"), STD); assert.deepStrictEqual(S.pointsOf_(" 10 / 16/6 "), [10, 16, 6]);
  assert.strictEqual(S.keyPoints_(GOOD), 38); assert.strictEqual(S.keyPoints_(ONES), 0); assert.strictEqual(S.keyPoints_("7|7|1"), null); assert.strictEqual(S.keyPoints_(GOOD.replace("7|7", "x|7")), null); assert.strictEqual(S.keyPoints_(GOOD.replace("7|7", "11|7")), null);
  const fit = (k, pts) => S.fitKey_(k, pts || STD);
  assert.deepStrictEqual(fit(GOOD), { key: GOOD, changed: false }, "the standard build already uses 12/18/8");
  assert.deepStrictEqual(fit("9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"), { key: "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", changed: false });
  assert.deepStrictEqual(fit(ONES), { key: GOOD, changed: true }, "no points at all: the standard build");
  assert.strictEqual(fit("9|9|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Safe|Push|On").key, "5|9|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Safe|Push|On", "4 points too many come off Engine first (Handling is kept); the tail is untouched");
  assert.strictEqual(fit("4|4|1|1|10|1|1|1|1|10|hard||6|4|1|1").key, "4|10|1|1|10|1|1|1|1|10|hard||6|4|1|1", "6 points short go to Handling first");
  assert.strictEqual(fit("7|7|1|1|10|1|1|1|1|10|hard|3|6|4|1|1").key, "7|7|1|1|10|1|1|1|1|10|hard|3|6|4|1|1", "tyre and fuel fields are never touched");
  assert.strictEqual(fit(GOOD, [8, 12, 4]).key, "3|7|1|1|10|1|1|1|1|4|hard||5|1|1|1|formula|Balanced|Balanced|Off", "other point values: the set follows them");
  assert.strictEqual(fit(GOOD, [20, 18, 8]).key.split("|").slice(0, 4).join("|"), "10|10|3|1", "more points than the build holds: Handling then Engine fill to 10, then Aero");
  // handed out by next: the key is fitted, the Plan row is rewritten to match (so the race ticks it), a dry run only reports it
  const M = "Albert Park Circuit", OVER = "9|9|1|1|10|1|1|1|1|10|hard||6|4|1|1";
  const bk2 = mk([[1, "R1-1", OVER, "none", "x", "Pending", M]]), S2 = load(bk2), p2 = bk2.getSheetByName("Plan");
  const d = S2.nextItem_({ map: M, who: "A-1", dry: true }); assert.ok(d.item.key.indexOf("5|9|1|1|") === 0 && /standard 12\/18\/8/.test(d.fitted), JSON.stringify(d)); assert.strictEqual(p2.rows[10][2], OVER, "a dry run changes nothing");
  const n = S2.nextItem_({ map: M, who: "A-1" }); assert.strictEqual(n.item.key, "5|9|1|1|10|1|1|1|1|10|hard||6|4|1|1"); assert.strictEqual(p2.rows[10][2], n.item.key, "the row now carries the key that is run");
  assert.strictEqual(S2.matchPlan_(p2.getRange(11, 1, 1, 7).getValues(), n.item.key, "dry", M), 0, "and the finished race matches it");
  const same = S2.nextItem_({ map: M, who: "B-1" }); assert.ok(same.none);
  const bk3 = mk([[1, "R1-1", GOOD, "none", "x", "Pending", M]]), S3 = load(bk3);
  const o = S3.nextItem_({ map: M, who: "A-1", points: "8/12/4" }); assert.ok(o.item.key.indexOf("3|7|1|1|") === 0 && o.fitted, JSON.stringify(o));
  const g = load(mk([[1, "R1-1", GOOD, "none", "x", "Pending", M]])).nextItem_({ map: M, who: "A-1", points: STD.join("/") }); assert.strictEqual(g.fitted, "", "nothing to fit, nothing reported");
  // an all-ones start key on a map the workbook has never seen seeds the standard build (it used to seed rows nobody could set up); an unusable one is refused
  const before = plan.getLastRow();
  const bad = S.nextItem_({ map: "Nowhere Ring", who: "A-1", startKey: "7|7|1|1|ten|1|1|1|1|10|hard||6|4|1|1" }); assert.ok(bad.none && /not a usable/.test(bad.reason), bad.reason); assert.strictEqual(plan.getLastRow(), before);
  const ok = S.nextItem_({ map: "Nowhere Ring", who: "A-1", startKey: ONES }); assert.ok(ok.item && ok.item.planId === "CAL" && ok.item.key === GOOD, JSON.stringify(ok));
  assert.ok(plan.rows.slice(before).every(r => r[2] === GOOD), "all six seeded rows hold the standard build");
})();
(() => {
  // Waiting rows never hold a map up: three "Waiting: weather" rows and nothing else used to stop the runner for good; now a new round is planned. A held test is worth asking for again.
  const M = "Bahrain International Circuit", B = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
  const head = Array(47).fill(""); [["Run #", 0], ["Round", 24], ["Plan ID", 25], ["Weather", 26], ["Weather changed?", 27], ["Other car avg lap", 28], ["Clean median", 30], ["Setup key", 33], ["Race ID", 34]].forEach(([n, i]) => { head[i] = n; });
  const runRow = (i, pid, med, wx) => { const r = Array(47).fill(""); r[0] = i; r[24] = 1; r[25] = pid; r[26] = wx; r[27] = "no"; r[28] = 30; r[30] = med; r[33] = B; r[34] = "RID" + i; return r; };
  const world = (planRows) => { const tab = sheet(M, [head].concat([0, 1, 2, 3, 4, 5].map(i => runRow(i + 1, "CAL", 30 + (i % 2 ? 0.1 : -0.1), "dry")), [6, 7, 8, 9, 10, 11, 12, 13].map(i => runRow(i + 1, "", 29.7 + (i % 3) * 0.1, "dry"))), 100);
    return book([sheet("Plan", planHead.concat(planRows), 200), tab, sheet("Map intel", [["Map"]], 50)]); };
  const wait = w => [3, "R3-" + w, B, "none (leader)", "Run the leader when the weather is " + w, "Waiting: weather " + w, M];
  const bk = world([wait("rain"), wait("heavy"), wait("drizzle")]), S = load(bk), plan = bk.getSheetByName("Plan");
  const a = S.nextItem_({ map: M, who: "A-1" });
  assert.ok(a.item && !a.none, "a new round is planned although only waiting rows are left: " + JSON.stringify(a));
  assert.ok(a.item.planId.indexOf("R4-") === 0 || a.item.planId.indexOf("R1-") === 0 || /^R\d+-1$/.test(a.item.planId), a.item.planId);
  const mine = plan.rows.slice(10).filter(r => String(r[6]) === M), pend = mine.filter(r => /^Pending|^Running/.test(String(r[5])));
  assert.ok(pend.length >= 8 && pend.length <= 16, "a round of 8 to 16 tests: " + pend.length); assert.strictEqual(mine.filter(r => /^Waiting/.test(String(r[5]))).length, 3, "the three waiting rows are kept, none added twice");
  const keys = {}; pend.forEach(r => { keys[r[2]] = (keys[r[2]] || 0) + 1; }); assert.ok(Object.keys(keys).length >= 5, "many setups: " + JSON.stringify(Object.keys(keys).length));
  assert.ok(Object.keys(keys).filter(k => k !== B).every(k => keys[k] === 2), "every challenger is planned twice");
  // another runner takes the rest of the round: the next ask is told to try again (retry), a runner whose map has nothing held is not
  const bk2 = world([[1, "R1-1", B, "none", "x", "Running since 2099-01-01 00:00 UTC by B-1", M]]), S2 = load(bk2);
  const c = S2.nextItem_({ map: M, who: "A-1" }); assert.ok(c.none && c.retry === true && /B-1/.test(c.reason), JSON.stringify(c));
  const bk3 = mk([[1, "R1-1", K, "none", "x", "Pending", "Albert Park Circuit"]]), S3 = load(bk3); bk3.getSheetByName("Plan").rows[3] = ["Runner switch", "STOP"];
  const d = S3.nextItem_({ map: "Albert Park Circuit", who: "A-1" }); assert.ok(d.none && !d.retry, "the stop switch is not retried");
})();
console.log("apps script mock test ok");
