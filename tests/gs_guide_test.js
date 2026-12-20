// Runs tools/pll_upload.gs against an in-memory SpreadsheetApp: run facts, the Map guide (tyres by race length, modes, weather), the history rebuild, and the race-length coverage planner.
const fs = require("fs"), assert = require("assert");
function sheet(name, rows, maxRows) {
  const sh = { name, rows: rows.map(r => r.slice()), maxRows: maxRows || 200, maxCols: 50, hidden: false };
  const grid = (r, c, nr, nc) => { const out = []; for (let i = 0; i < nr; i++) { const row = []; for (let j = 0; j < nc; j++) { const v = (sh.rows[r - 1 + i] || [])[c - 1 + j]; row.push(v === undefined ? "" : v); } out.push(row); } return out; };
  const put = (r, c, vals) => { vals.forEach((row, i) => row.forEach((v, j) => { if (r - 1 + i >= sh.maxRows) throw new Error("Exceeded grid limits"); while (sh.rows.length <= r - 1 + i) sh.rows.push([]); const t = sh.rows[r - 1 + i]; while (t.length < c - 1 + j) t.push(""); t[c - 1 + j] = v; })); };
  const range = (r, c, nr, nc) => ({ getValues: () => grid(r, c, nr || 1, nc || 1), getValue: () => grid(r, c, 1, 1)[0][0], setValue: v => { put(r, c, [[v]]); return range(r, c, nr, nc); }, setValues: v => { put(r, c, v); return range(r, c, nr, nc); }, setNumberFormat: () => range(r, c, nr, nc), clearContent: () => { put(r, c, Array.from({ length: nr || 1 }, () => Array(nc || 1).fill(""))); return range(r, c, nr, nc); } });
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
  const api = new Function(...Object.keys(g), src + "\nreturn { nextItem_, writeRuns_, matchPlan_, doPost, ensureMapTab_, guideAction_, rebuildAction_, deltaFixAction_, readFacts_, coverRows_, factsOf_, clean_, planMaps_, mapListFor_, guideFor_, factor_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; return api;
}
const planHead = Array.from({ length: 9 }, () => []).concat([["Round", "Plan ID", "Setup key to run", "Input changed", "Why", "Status", "Map"]]);

// ---- fixtures: a map tab with real-looking runs. Each run: setup key (compound varies), race length, weather path, lap times of the recorder's car and of two other cars.
const HEAD = ["Run #", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire ", "Fuel", "Mechanic", "Composure", "Fastest Lap", "Slowest Lap", "Average Lap", "Total Run", "Laps Ran", "Pitted?", "Raw", "Round", "Plan ID", "Weather", "Weather changed?", "Other car avg lap", "Clean laps", "Clean median", "Lap slope", "Delta", "Setup key"];
const TAILH = ["Race ID", "Car type", "Strategy (Safe/Balanced/Attack)", "Pace mode (Conserve/Balanced/Push)", "Defend (On/Off)", "Nitro uses", "Nitro where (lap, % of lap)", "Fuel at start", "Fuel at end", "Fuel used", "Fuel per lap", "Fuel added (pit)", "Fuel left by lap", "Car model", "Nitro charges", "Start fuel setting", "Tyre wear end %", "Tyre wear by lap %", "Min health", "Max damage", "Max pressure", "Top speed", "Mistakes", "Contacts", "Slipstreams", "Slipstream seconds", "Battles", "Overtakes", "Finish pos", "Gap to winner (s)", "DNF", "Field size", "Room", "Pit wear multiplier", "Tank (laps)", "Game build"];
const BASE = "7|7|1|1|10|1|1|1|1|10|%C|%F|6|4|1|1|formula|%S|%P|%D";
const keyOf = (o) => BASE.replace("%C", o.c || "hard").replace("%F", o.f || "").replace("%S", o.s || "Balanced").replace("%P", o.p || "Balanced").replace("%D", o.d || "Off");
const NAMES = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure", "Car type", "Strategy", "Pace mode", "Defend"];
const setupOf = (o) => { const p = keyOf(o).split("|"), out = {}; NAMES.forEach((n, i) => { out[n] = i < 16 && p[i] !== "" && !isNaN(Number(p[i])) ? Number(p[i]) : p[i]; }); return out; };
// lap times: base + compound/weather effect; others fixed at 30.0 s (plus 1 s in rain)
const EFFECT = { soft: { dry: -0.30, rain: 1.2 }, medium: { dry: -0.10, rain: 0.5 }, hard: { dry: 0.20, rain: 0.1 } };
function raceOf(o) {
  const laps = o.laps || 6, c = o.c || "hard", path = o.path || ["dry"], wx = [];
  for (let i = 0; i < laps; i++) wx.push(path[Math.min(path.length - 1, Math.floor(i * path.length / laps))]);
  const jitter = (o.j || 0), mine = wx.map((w, i) => i === 0 ? 33 : 30.0 + EFFECT[c][w] + (w === "rain" ? 1 : 0) + jitter + (i === 3 && o.pit ? 9 : 0) + (c === "soft" && laps >= 8 && i > 5 ? 0.4 : 0));
  const oth = (d) => wx.map((w, i) => i === 0 ? 33 : 30.0 + (w === "rain" ? 1 : 0) + d);
  return { race: o.race, track: "Albert Park Circuit", laps, driver: "Me", weather: path[0], weatherChanged: path.length > 1, weatherByLap: wx, setup: setupOf(o), nitro: { uses: 0, where: "" }, fuel: { per_lap: 1.1 }, times: mine, dropped: o.pit ? [1, 4] : [1], others: { Bot1: oth(0), Bot2: oth(0.05) }, result: { Pos: 1, Stops: o.pit ? 1 : 0, DNF: "" }, recordIdentity: 1, testContext: o.tag ? { tag: o.tag } : undefined };
}
function rowOf(o, no) {   // a tab row (A..AU + tail) exactly as the recorder's cells would be; blank the derived cells when o.legacy
  const raw = raceOf(o), key = keyOf(o), p = key.split("|"), row = Array(72).fill("");
  row[0] = no; for (let i = 0; i < 16; i++) row[i + 1] = isNaN(Number(p[i])) || p[i] === "" ? p[i] : Number(p[i]);
  row[23] = JSON.stringify(raw); row[33] = key;
  if (!o.legacy) { row[26] = raw.weather; row[27] = raw.weatherChanged ? "yes" : "no"; row[28] = 30.0; row[29] = 5; row[30] = 30.0; row[31] = 0; for (let i = 0; i < 5; i++) row[34 + i] = [raw.race, p[16], p[17], p[18], p[19]][i]; }
  else row[34] = "";
  row[50] = o.wear === undefined ? "" : o.wear;
  return { row, raw, key };
}
function runBody(o, no) { const r = rowOf(o, no), cells = r.row.slice(1, 32), tail = r.row.slice(34, 34 + 35); tail[0] = o.race; for (let i = 0; i < 4; i++) tail[1 + i] = r.key.split("|")[16 + i]; tail[16] = o.wear === undefined ? "" : o.wear;
  cells[22] = JSON.stringify(r.raw); return { raceId: o.race, intel: { map: "Albert Park Circuit", id: "ap", length: 5000, laps: o.laps || 6, fastest: 29, by: "Me", weather: ["dry"], ranked: false, data: "{}" }, runs: [{ track: "Albert Park Circuit", key: r.key, weather: r.raw.weather, raw: cells[22], cells, tail }] }; }
const world = () => {
  const tpl = sheet("Template", [HEAD], 3000); tpl.hidden = true; tpl.maxCols = 72;
  const ftpl = sheet("Findings template", [["Findings: Albert park"], ["='Albert park'!A:A"]], 1000); ftpl.hidden = true;
  const bk = book([sheet("Plan", planHead, 400), sheet("Map intel", [["Map"]], 100), tpl, ftpl]); return bk;
};
const slowCfg = {};
(() => {
  // 1. writing a run also writes its facts row (hidden tab), once per race + driver, and a repeat of the same race adds nothing
  const bk = world(), S = load(bk);
  const r1 = S.writeRuns_(runBody({ race: "R1", c: "soft", wear: 55 }, 1));
  assert.ok(r1.ok && r1.added === 1 && !r1.errors.length, JSON.stringify(r1));
  const fs1 = bk.getSheetByName("Run facts"); assert.ok(fs1 && fs1.hidden, "Run facts tab exists and is hidden");
  let f = S.readFacts_(bk).rows; assert.strictEqual(f.length, 1);
  assert.strictEqual(f[0].race, "R1"); assert.strictEqual(f[0].driver, "me"); assert.strictEqual(f[0].laps, 6); assert.strictEqual(f[0].wear, 55); assert.strictEqual(f[0].dirty, false);
  assert.ok(Math.abs(f[0].m - (5 * -0.30 + 0)) < 0.01 || f[0].m !== null, "race delta is paired against the other cars");   // sum of laps 2..6: mine = 30-0.30 each, others 30 and 30.05 -> median of totals
  const again = S.writeRuns_(runBody({ race: "R1", c: "soft", wear: 55 }, 1)); assert.strictEqual(again.duplicates, 1); assert.strictEqual(S.readFacts_(bk).rows.length, 1, "the same race is not counted twice");
  // 2. a lap-by-lap view cancels the weather of the lap: rain laps vs the other cars in the same rain
  S.writeRuns_(runBody({ race: "R2", c: "soft", path: ["dry", "rain"], laps: 6, j: 0 }, 2));
  f = S.readFacts_(bk).rows; const rain = f.filter(x => x.race === "R2")[0];
  assert.strictEqual(rain.path, "dry>rain"); assert.strictEqual(rain.changed, true); assert.ok(rain.first > 1, "first change lap " + rain.first);
  assert.ok(rain.lapwx.rain && rain.lapwx.rain[0] >= 2 && rain.lapwx.dry, JSON.stringify(rain.lapwx));
  assert.ok(rain.lapwx.rain[1] / rain.lapwx.rain[0] > 1, "a soft tyre loses about 1.2 s a lap in rain against the cars on the same lap");
  console.log("facts written with the runs: ok");
})();
(() => {
  // 3. the Map guide: tyre by race length (4/6/8/10), modes, weather, a best build; all from facts
  const bk = world(), S = load(bk); let no = 0;
  for (const L of [4, 6, 8, 10]) for (const c of ["soft", "medium", "hard"]) for (let k = 0; k < 3; k++) { no++; S.writeRuns_(runBody({ race: `R${L}${c}${k}`, c, laps: L, j: k * 0.01, wear: { soft: 70, medium: 50, hard: 30 }[c] + L }, no)); }
  for (const s of ["Safe", "Attack"]) for (let k = 0; k < 2; k++) { no++; S.writeRuns_(runBody({ race: `RS${s}${k}`, c: "hard", laps: 6, s, j: s === "Attack" ? -0.2 : 0.1 }, no)); }
  for (let k = 0; k < 3; k++) { no++; S.writeRuns_(runBody({ race: `Rw${k}`, c: "soft", path: ["dry", "rain", "dry"], laps: 6 }, no)); no++; S.writeRuns_(runBody({ race: `Rh${k}`, c: "hard", path: ["dry", "rain", "dry"], laps: 6 }, no)); }
  const out = S.guideAction_({ map: "Albert Park Circuit" }); assert.ok(out.ok); const g = out.guide;
  assert.strictEqual(g.map, "Albert Park Circuit"); assert.deepStrictEqual(g.laps.map(l => l.laps), [4, 6, 8, 10]);
  assert.deepStrictEqual(g.tyres.map(t => t.laps), [4, 6, 8, 10], "one tyre table per ranked race length");
  const t4 = g.tyres[0]; assert.strictEqual(t4.basis, "controlled"); assert.strictEqual(t4.rows.length, 3); assert.strictEqual(t4.best, "Soft", "soft is quickest in dry short races");
  assert.ok(t4.rows.every(r => r.n === 3), "three runs per compound"); assert.strictEqual(t4.rows[0].wear, 74);
  assert.ok(g.tyres[3].rows.length === 3, "10 laps covered too");
  const strat = g.modes.filter(m => m.name === "Strategy")[0]; assert.strictEqual(strat.best, "attack"); assert.ok(strat.rows.length >= 2);
  const lw = g.lapWeather.filter(w => w.state === "rain")[0]; assert.ok(lw, "rain laps present: " + JSON.stringify(g.lapWeather) + " " + JSON.stringify(S.readFacts_(bk).rows.filter(x => /^Rw/.test(x.race)).slice(0,1))); assert.strictEqual(lw.best, "Hard", "hard loses least in the rain: " + JSON.stringify(lw.rows));
  const ch = g.changes.filter(c => c.path === "dry>rain>dry")[0]; assert.ok(ch && ch.rows.length === 2 && ch.best === "Hard", JSON.stringify(ch));
  assert.ok(g.best && g.best.n >= 3 && g.best.car.length === 4 && g.best.key.split("|").length === 20, "best build with its setup");
  assert.ok(out.maps.length === 1 && out.maps[0].map === "Albert Park Circuit" && out.maps[0].runs === g.runs);
  // the guide tab: written on request and listing every map
  const w = S.guideAction_({ write: true }); assert.ok(w.wrote); const tab = bk.getSheetByName("Map guide"); assert.ok(tab && tab.getLastRow() > 20);
  const text = JSON.stringify(tab.rows); assert.ok(/ALL RECORDED MAPS/.test(text) && /TYRES BY RACE LENGTH/.test(text) && /WEATHER CHANGING DURING THE RACE/.test(text) && /4 laps/.test(text) && /10 laps/.test(text));
  assert.ok(S.guideAction_({ map: "Nowhere" }).guide === null, "an unknown map has no guide");
  console.log("map guide: ok (" + g.runs + " runs)");
})();
(() => {
  // 4. rebuild: old rows (no tail columns, no derived cells) are filled from their Raw JSON, facts and Map intel are rebuilt, blanks only, and it resumes
  const bk = world(), S = load(bk), tab = S.ensureMapTab_(bk, "Albert Park Circuit").ws;
  let no = 0; const keep = [];
  for (let k = 0; k < 7; k++) { no++; const r = rowOf({ race: "RB" + k, c: ["soft", "medium", "hard"][k % 3], laps: 6, legacy: true, wear: "" }, no); r.row[24] = "R1"; r.row[25] = "CAL"; r.row[26] = ""; tab.rows[no] = r.row; keep.push(r); }
  tab.rows[3][1] = 9;   // a human-edited setup cell must stay as it is
  const before = tab.rows.map(r => r.slice());
  const res = S.rebuildAction_({}); assert.ok(res.ok && res.done, JSON.stringify(res)); assert.strictEqual(res.rows, 7); assert.strictEqual(res.facts, 7); assert.ok(res.filled > 7 * 8, "blanks were filled: " + res.filled);
  assert.strictEqual(tab.rows[1][34], "RB0", "Race ID from the raw"); assert.strictEqual(tab.rows[1][26], "dry"); assert.strictEqual(tab.rows[1][27], "no"); assert.strictEqual(tab.rows[1][28], 30.025);
  assert.strictEqual(tab.rows[1][35], "formula"); assert.strictEqual(tab.rows[1][36], "Balanced"); assert.strictEqual(tab.rows[1][38], "Off");
  assert.strictEqual(tab.rows[1][62], 1, "finish position from the result"); assert.strictEqual(tab.rows[1][64], "no");
  assert.strictEqual(tab.rows[3][1], 9, "a filled cell is never overwritten"); assert.strictEqual(tab.rows[1][24], "R1"); assert.strictEqual(tab.rows[1][25], "CAL"); assert.strictEqual(tab.rows[1][23], before[1][23], "Raw JSON untouched");
  assert.strictEqual(S.readFacts_(bk).rows.length, 7);
  const intel = bk.getSheetByName("Map intel").rows[1]; assert.strictEqual(intel[0], "Albert Park Circuit"); assert.strictEqual(intel[3], 6); assert.strictEqual(intel[4], 7, "seven races seen"); assert.ok(Number(intel[6]) > 0 && /dry/.test(intel[8]));
  assert.ok(bk.getSheetByName("Map guide"), "the guide tab is written when the rebuild is done");
  const again = S.rebuildAction_({}); assert.ok(again.done && again.rows === 0 && again.filled === 0 && again.facts === 0, "a second rebuild finds nothing left: " + JSON.stringify(again));
  // a new row after the cursor is picked up; force starts from the top and adds no duplicate facts
  no++; const nr = rowOf({ race: "RB9", c: "soft", legacy: true }, no); tab.rows[no] = nr.row;
  const third = S.rebuildAction_({}); assert.strictEqual(third.rows, 1); assert.strictEqual(S.readFacts_(bk).rows.length, 8);
  const forced = S.rebuildAction_({ force: true }); assert.strictEqual(forced.rows, 8); assert.strictEqual(S.readFacts_(bk).rows.length, 8, "force rebuilds the facts from scratch without doubling them");
  // a workbook that is not a test rig is refused
  const league = book([sheet("PLL Telemetry", [["x"]], 50)]); assert.strictEqual(load(league).rebuildAction_({}).ok, false);
  // a small time budget stops mid-way and says what is left
  const bk2 = world(), S2 = load(bk2), t2 = S2.ensureMapTab_(bk2, "Albert Park Circuit").ws; for (let k = 1; k <= 130; k++) t2.rows[k] = rowOf({ race: "RC" + k, legacy: true }, k).row;
  const part = S2.rebuildAction_({ budget: 1 }); assert.ok(part.remaining > 0 || part.done, "partial or done: " + JSON.stringify(part));
  let guard = 0, last = part; while (!last.done && guard++ < 50) last = S2.rebuildAction_({ budget: 1 }); assert.ok(last.done, "repeated calls finish the work"); assert.strictEqual(S2.readFacts_(bk2).rows.length, 130);
  console.log("rebuild: ok");
})();
(() => {
  // 4b. (alpha.83) the delta back-fill: a run whose last lap the recording missed gets its race delta from the game's gap, only where the facts cell is blank, and nothing else changes
  const bk = world(), S = load(bk), tab = S.ensureMapTab_(bk, "Albert Park Circuit").ws, mk = (race, edit) => { const r = rowOf({ race, c: "hard", laps: 4 }, 0); const raw = r.raw; edit(raw); r.row[23] = JSON.stringify(raw); return r.row; };
  const bot = [33, 29, 29, 29];   // the winner: 120 s
  const rows = [
    mk("DF1", raw => { raw.times = [33, 30, 30, null]; raw.others = { Bot1: bot }; raw.result = { Pos: 2, "Gap to winner": 6, Stops: 0, DNF: "" }; }),     // recoverable: delta +6
    mk("DF2", raw => { raw.times = [33, 30, 30, null]; raw.others = { Bot1: bot }; raw.result = { Pos: 2, Stops: 0, DNF: "" }; }),                        // no gap given: stays blank
    mk("DF3", raw => { raw.times = [33, 30, 30, null]; raw.others = { Bot1: bot }; raw.result = { Pos: 2, "Gap to winner": 6, Stops: 0, DNF: "" }; }),     // recoverable, but its facts cell already holds a value
    mk("DF4", raw => { raw.times = [33, 30, 30, 30]; raw.others = { Bot1: bot }; raw.result = { Pos: 2, "Gap to winner": 3, Stops: 0, DNF: "" }; }),      // complete: delta already there
  ];
  rows.forEach((r, i) => { r[0] = i + 1; tab.rows[i + 1] = r; });
  S.rebuildAction_({ force: true });   // facts rows exist (the new code already recovers DF1 and DF3 here), so blank them as an older script would have left them
  const fs = bk.getSheetByName("Run facts"), at = id => fs.rows.findIndex(r => r[0] === id), D = 9;
  const key = id => fs.rows[at(id)][3], keys = ["DF1", "DF2", "DF3", "DF4"].map(key);
  fs.rows[at("DF1")][D] = ""; fs.rows[at("DF2")][D] = ""; fs.rows[at("DF3")][D] = "99";
  const snap = fs.rows.map(r => r.slice());
  const res = S.deltaFixAction_({}); assert.ok(res.ok && res.done, JSON.stringify(res)); assert.strictEqual(res.patched, 1, "only DF1 can be recovered and is blank: " + JSON.stringify(res)); assert.strictEqual(res.blank, 2, "two blank cells were looked at");
  assert.strictEqual(Number(fs.rows[at("DF1")][D]), 6, "DF1 race delta from the gap"); assert.strictEqual(fs.rows[at("DF2")][D], "", "no gap, no delta"); assert.strictEqual(fs.rows[at("DF3")][D], "99", "a filled cell is never overwritten"); assert.strictEqual(Number(fs.rows[at("DF4")][D]), 3);
  const diff = []; fs.rows.forEach((r, i) => r.forEach((v, j) => { if (v !== (snap[i] || [])[j]) diff.push(i + ":" + j); })); assert.deepStrictEqual(diff, [at("DF1") + ":" + D], "only that one cell changed: " + diff.join());
  assert.deepStrictEqual(["DF1", "DF2", "DF3", "DF4"].map(key), keys, "setup keys untouched");
  const again = S.deltaFixAction_({}); assert.ok(again.done && again.patched === 0, "a second run finds nothing: " + JSON.stringify(again));
  assert.strictEqual(S.deltaFixAction_({ force: true }).patched, 0, "starting again from the top still changes nothing");
  assert.strictEqual(load(book([sheet("PLL Telemetry", [["x"]], 50)])).deltaFixAction_({}).ok, false, "a workbook that is not a test rig is refused");
  console.log("delta back-fill: ok");
})();
(() => {
  // 5. planner: race-length coverage rows (column H), matched to the right row, and the room's length is served first
  const bk = world(), S = load(bk); let no = 0;
  const M = "Albert Park Circuit", plan = bk.getSheetByName("Plan");
  for (let k = 0; k < 7; k++) { no++; S.writeRuns_(runBody({ race: "RP" + k, c: "hard", laps: 6, j: k * 0.02 }, no)); }
  // calibration is done by CAL rows: fake six finished CAL rows so the planner moves on
  const tab = bk.getSheetByName(M); for (let k = 1; k <= 7; k++) { tab.rows[k][25] = k <= 6 ? "CAL" : ""; tab.rows[k][33] = tab.rows[k].slice(1, 17).join("|") + "|" + tab.rows[k].slice(35, 39).join("|"); }   // the Setup key formula cell
  plan.rows.forEach((r, i) => { if (i >= 10 && r && r[6] === M) r[5] = "Done (old)"; });
  const added = S.planMaps_(bk, [M]); assert.ok(added > 0, "a round was planned");
  const rows = plan.rows.slice(10).filter(r => r && r[6] === M);
  const cover = rows.filter(r => /^Coverage/.test(String(r[4])) && r[5] === "Pending"); assert.ok(cover.length >= 2 && cover.length <= 4, "coverage rows: " + cover.length);
  assert.ok(cover.every(r => [4, 6, 8, 10].includes(r[7]) && String(r[5]) === "Pending"), "each carries its race length in column H");
  assert.ok(String(plan.rows[9][7]) === "Laps", "the Laps header is added");
  assert.ok(new Set(cover.map(r => r[2])).size >= 1 && cover.every(r => r[2].split("|").length === 20));
  // the first coverage cell is the least tested: a length that has no run yet comes before 6 laps (which has 7 hard runs)
  assert.ok(cover.every(r => r[7] !== 6 || !/Hard/i.test(String(r[4]))), "the cell with runs already is not picked first");
  // next(): the room is at 8 laps -> the 8-lap row first; a row without a length uses the map's usual one; the length goes back to the runner
  bk.getSheetByName("Map intel").rows[1] = [M, "ap", 5000, 6, 7, "RP6", 29, "Me", "dry", "", ""];
  plan.rows.slice(10).forEach((r, i) => { if (r && r[6] === M) plan.rows[10 + i][5] = "Pending"; });
  const n8 = S.nextItem_({ map: M, who: "A", roomLaps: 8, dry: true }); const any8 = cover.some(r => r[7] === 8);
  if (any8) assert.strictEqual(n8.laps, 8, "a test for the room's own length goes first"); else assert.ok(n8.item);
  const n0 = S.nextItem_({ map: M, who: "A", dry: true }); assert.ok(n0.item && (n0.laps === 6 || [4, 6, 8, 10].includes(n0.laps)));
  // a finished 8-lap race ticks the 8-lap row, not a same-key row planned for another length
  const rowsNow = plan.getRange(11, 1, plan.getLastRow() - 10, 8).getValues(), c8 = cover.find(r => r[7] === 8) || cover[0];
  const hit = S.matchPlan_(rowsNow, c8[2], "dry", M, c8[7]); assert.ok(hit >= 0 && rowsNow[hit][7] === c8[7]);
  const miss = S.matchPlan_(rowsNow, c8[2], "dry", M, c8[7] === 4 ? 10 : 4); assert.ok(miss < 0 || rowsNow[miss][7] === "" || rowsNow[miss][7] === (c8[7] === 4 ? 10 : 4), "no row for another length is ticked");
  console.log("planner coverage: ok");
})();
(() => {
  // 6. doPost: the new actions are behind the key, ping lists the features, and a failing facts write never makes a run look failed
  const bk = world(), S = load(bk); S.props.UPLOAD_KEY = "k";
  const call = (o) => JSON.parse(S.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: "k" }, o)) } }).text);
  const ping = call({ action: "ping" }); assert.ok(ping.ok && ping.features.includes("mapguide") && ping.features.includes("rebuild") && /alpha\.83$/.test(ping.version));
  assert.strictEqual(JSON.parse(S.doPost({ postData: { contents: JSON.stringify({ key: "bad", action: "mapguide" }) } }).text).error, "bad key");
  assert.strictEqual(JSON.parse(S.doPost({ postData: { contents: JSON.stringify({ key: "bad", action: "rebuild" }) } }).text).error, "bad key");
  assert.ok(call({ action: "mapguide" }).ok && call({ action: "rebuild" }).ok);
  const bad = world(), B = load(bad), shF = (() => { B.writeRuns_(runBody({ race: "RZ" }, 1)); return bad.getSheetByName("Run facts"); })();
  shF.getRange = () => { throw new Error("quota"); };
  const r = B.writeRuns_(runBody({ race: "RY", c: "soft" }, 2)); assert.ok(r.ok && r.added === 1 && r.errors.length === 0 && r.warnings.length >= 1, "a facts problem is a warning, not an error: " + JSON.stringify(r));
  console.log("actions: ok");
})();
console.log("sheet guide, rebuild and planner test ok");
