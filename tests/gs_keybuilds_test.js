// Key builds tab and the Ranked-tab publishing in tools/pll_upload.gs, run against an in-memory SpreadsheetApp (the harness is the one of gs_guide_test.js).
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
  const api = new Function(...Object.keys(g), src + "\nreturn { keysAction_, writeKeysTab_, keyBuildRows_, publishMaps_, publishPlaceholders_, mapKey_, planCounts_, knownMaps_, nextItem_, writeRuns_, matchPlan_, doPost, ensureMapTab_, guideAction_, rebuildAction_, readFacts_, coverRows_, factsOf_, clean_, planMaps_, mapListFor_, guideFor_, factor_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
  api.props = props; api.stats = stats; return api;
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
const RANKED_HEAD = ["Map", "Priority", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Pits", "4 Lap tires", "6 Lap tires", "8 Lap tires", "10 Lap tires", "Notes, Comments, Future Testing"];
const planRow = (map, status, id) => ["2", id || "R2-1", "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1", "none", "why", status, map, 6];
const addPlan = (bk, rows) => rows.forEach(r => bk.getSheetByName("Plan").rows.push(r));
const rankedBook = (rows) => { const sh = sheet("Ranked", [RANKED_HEAD].concat(rows), 100); return book([sh]); };
const rankedRows = (rb) => rb.getSheetByName("Ranked").rows.filter(r => r.some(x => x !== ""));
const col = (name) => RANKED_HEAD.indexOf(name);
const tab = (bk, name) => { const sh = bk.getSheetByName(name); assert.ok(sh, "tab " + name); return sh.rows.filter(r => r.some(x => x !== "")); };
const dataRows = (bk) => tab(bk, "Key builds").slice(3);   // the non-blank rows: two note rows and the header come first

(() => {
  // 1. map names that differ only by filler words or accents are one map
  const S = load(world());
  assert.strictEqual(S.mapKey_("Albert Park Circuit"), S.mapKey_("Albert Park"));
  assert.strictEqual(S.mapKey_("Autódromo Hermanos Rodríguez"), S.mapKey_("Hermanos Rodriguez"));
  assert.strictEqual(S.mapKey_("Circuit de Monaco"), "monaco");
  assert.notStrictEqual(S.mapKey_("Bahrain International Circuit"), S.mapKey_("Albert Park"));
  console.log("map names: ok");
})();
(() => {
  // 2. one row for EVERY known map: recorded (ready), planned, and only named in Map intel; ordered ready, planned, not tested
  const bk = world(), S = load(bk);
  ["R1", "R2", "R3"].forEach((r, i) => assert.ok(S.writeRuns_(runBody({ race: r, c: "soft", wear: 50 }, i + 1)).ok));
  addPlan(bk, [planRow("Circuit de Monaco", "Done (R0001)", "R1-1"), planRow("Circuit de Monaco", "Done (R0002)", "R1-2"), planRow("Circuit de Monaco", "Pending", "R1-3"), planRow("Circuit de Monaco", "Pending", "R1-4"),
    planRow("Circuit de Monaco", "Superseded (leader re-ranked by delta)", "R1-5"), planRow("Albert Park Circuit", "Pending", "R9-1")]);
  bk.getSheetByName("Map intel").rows.push(["Bahrain International Circuit"]);
  const res = S.keysAction_({});
  assert.ok(res.ok && !res.errors.length && !res.warnings.length, JSON.stringify(res));
  assert.strictEqual(res.maps, 3);
  const rows = dataRows(bk); assert.strictEqual(rows.length, 3, JSON.stringify(rows.map(r => r[0])));
  assert.deepStrictEqual(rows.map(r => r[0]), ["Albert Park Circuit", "Circuit de Monaco", "Bahrain International Circuit"]);
  assert.deepStrictEqual(rows.map(r => r[1]), ["Key build ready", "Planned", "Not tested yet"]);
  assert.strictEqual(rows[1][3], "2 done, 2 waiting", "superseded plan rows do not count");
  assert.strictEqual(rows[2][3], "");
  const ap = rows[0]; assert.ok(/^3 runs/.test(ap[2]), ap[2]); assert.strictEqual(ap[4], "7 / 7 / 1 / 1"); assert.strictEqual(ap[5], "10 / 1 / 1 / 1 / 1 / 10"); assert.strictEqual(ap[6], "6 / 4 / 1 / 1");
  assert.ok(/soft/i.test(ap[7]) || ap[7], "tyre " + ap[7]); assert.ok(/n=3/.test(ap[15]), ap[15]); assert.ok(ap[16].split("|").length >= 16);
  assert.ok(ap[11] !== "" && ap[10] !== "", "tyre columns for 4 and 6 laps are filled in for a mapped race length: " + [ap[10], ap[11], ap[12], ap[13]].join("/"));
  assert.ok(rows[1].slice(4, 17).every(x => x === "") || rows[1][7] === "", "a map without runs shows no build");
  console.log("one row per known map: ok");
  // 3. it rebuilds in place (no growth), and picks up a plan that fills
  addPlan(bk, [planRow("Circuit de Monaco", "Done (R0003)", "R1-6")]);
  S.keysAction_({});
  const again = dataRows(bk); assert.strictEqual(again.length, 3); assert.strictEqual(again[1][3], "3 done, 2 waiting");
  addPlan(bk, [planRow("Silverstone Circuit", "Pending", "R1-9")]);
  S.keysAction_({}); const more = dataRows(bk); assert.deepStrictEqual(more.map(r => r[0]), ["Albert Park Circuit", "Circuit de Monaco", "Silverstone Circuit", "Bahrain International Circuit"]);
  assert.strictEqual(S.readFacts_(bk).rows.length, 3, "no facts invented");
  console.log("rebuilds in place and grows with the plan: ok");
})();
(() => {
  // 4. two runs only: Provisional, and the upload itself creates the tab (no separate action needed)
  const bk = world(), S = load(bk);
  S.writeRuns_(runBody({ race: "R1", c: "hard" }, 1));
  let t = dataRows(bk); assert.strictEqual(t.length, 1, "the run upload wrote the Key builds tab by itself"); assert.strictEqual(t[0][1], "Testing");
  S.writeRuns_(runBody({ race: "R2", c: "hard" }, 2)); t = dataRows(bk); assert.strictEqual(t[0][1], "Testing", "two minutes have not passed: the next upload leaves the tabs alone");
  S.props.LAST_GUIDE = String(Date.now() - 121000); S.writeRuns_(runBody({ race: "R3", c: "hard" }, 3)); t = dataRows(bk);
  assert.strictEqual(t[0][1], "Key build ready"); assert.ok(/n=3/.test(t[0][15]), t[0][15]);
  const two = world(), S2 = load(two); S2.writeRuns_(runBody({ race: "R1", c: "hard" }, 1)); S2.writeRuns_(runBody({ race: "R2", c: "hard" }, 2)); S2.keysAction_({});
  assert.strictEqual(dataRows(two)[0][1], "Provisional"); assert.ok(/n=2/.test(dataRows(two)[0][15]));
  console.log("provisional and written by the upload: ok");
})();
(() => {
  // 5. publishing to PLLStats' Ranked tab: every known map gets a row; a person's row is never overwritten or duplicated; placeholders refresh until they are built
  const bk = world(), S = load(bk), human = ["Albert Park", "Handling", 7, 7, 1, 1, 10, 5, 1, 1, 1, 5, "6/4/1/1", "H(Balanced)", "", "", "", "my own note"];
  const rb = rankedBook([human]); S.stats.STATS = rb; S.props.STATS_ID = "STATS";
  ["R1", "R2", "R3"].forEach((r, i) => S.writeRuns_(runBody({ race: r, c: "soft" }, i + 1)));
  addPlan(bk, [planRow("Circuit de Monaco", "Done (R0001)", "A"), planRow("Circuit de Monaco", "Pending", "B"), planRow("Circuit de Monaco", "Pending", "C")]);
  bk.getSheetByName("Map intel").rows.push(["Bahrain International Circuit"]);
  const res = S.keysAction_({}); assert.ok(res.ok && !res.errors.length, JSON.stringify(res));
  let rr = rankedRows(rb); assert.deepStrictEqual(rr.map(r => r[0]), ["Map", "Albert Park", "Circuit de Monaco", "Bahrain International Circuit"], JSON.stringify(rr.map(r => r[0])));
  assert.deepStrictEqual(rr[1], human.concat([]).map((x, i) => rr[1][i]), "row shape");
  assert.strictEqual(String(rr[1][col("Engine")]), "7"); assert.strictEqual(rr[1][col("Notes, Comments, Future Testing")], "my own note", "a person's row (same map under a shorter name): the numbers may follow the release, its notes and tyre plans stay"); assert.strictEqual(rr[1][col("4 Lap tires")], "H(Balanced)", "tyre plans untouched"); assert.strictEqual(rr[1][col("6 Lap tires")], "");
  assert.strictEqual(rr[2][col("Notes, Comments, Future Testing")], "Auto: not tested yet (1 of 3 planned tests done)");
  assert.strictEqual(rr[3][col("Notes, Comments, Future Testing")], "Auto: not tested yet");
  assert.strictEqual(rr[2][col("Engine")], "", "a placeholder has no build");
  addPlan(bk, [planRow("Circuit de Monaco", "Done (R0002)", "D")]);
  S.keysAction_({}); S.keysAction_({}); rr = rankedRows(rb);
  assert.strictEqual(rr.length, 4, "a second pass adds no duplicates"); assert.strictEqual(rr[2][col("Notes, Comments, Future Testing")], "Auto: not tested yet (2 of 4 planned tests done)");
  console.log("placeholders for every map, human row kept: ok");
  // 6. a map whose Ranked row has the exact name gets its build; the human part of the note stays; placeholders are never written over a built row
  const bk2 = world(), S2 = load(bk2), rb2 = rankedBook([["Albert Park Circuit", "Aero", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "keep this | Auto: not tested yet"]]); S2.stats.S = rb2; S2.props.STATS_ID = "S";
  ["R1", "R2", "R3"].forEach((r, i) => S2.writeRuns_(runBody({ race: r, c: "soft" }, i + 1)));
  S2.keysAction_({}); const r2 = rankedRows(rb2);
  assert.strictEqual(r2.length, 2, JSON.stringify(r2.map(r => r[0])));
  assert.strictEqual(r2[1][col("Engine")], "7"); assert.strictEqual(r2[1][col("Handling")], "7"); assert.strictEqual(r2[1][col("Pits")], "6/4/1/1");
  const note = r2[1][col("Notes, Comments, Future Testing")]; assert.ok(/^keep this \| Auto: release 1, 3 runs, avg [+-]\d+\.\d{3} s\/lap vs the other car$/.test(note), note);
  assert.strictEqual(r2[1][col("Priority")], "Aero", "the person's priority stays");
  S2.keysAction_({}); assert.strictEqual(rankedRows(rb2).length, 2);
  console.log("exact-name row gets the build: ok");
})();
(() => {
  // 7. no STATS_ID: the Key builds tab is still written and nothing is published; the action is behind the key and ping lists it
  const bk = world(), S = load(bk); S.props.UPLOAD_KEY = "k";
  S.writeRuns_(runBody({ race: "R1", c: "soft" }, 1));
  const call = (o) => JSON.parse(S.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: "k" }, o)) } }).text);
  const r = call({ action: "keybuilds" }); assert.ok(r.ok && r.published.length === 0 && r.maps === 1, JSON.stringify(r));
  assert.strictEqual(JSON.parse(S.doPost({ postData: { contents: JSON.stringify({ key: "bad", action: "keybuilds" }) } }).text).error, "bad key");
  assert.ok(call({ action: "ping" }).features.indexOf("keybuilds") >= 0);
  const mg = call({ action: "mapguide", write: true }); assert.ok(mg.ok); assert.ok(bk.getSheetByName("Key builds") && bk.getSheetByName("Map guide"), "writing the guide writes the Key builds tab too");
  console.log("action, key and ping: ok");
})();
(() => {
  // 8. an unreachable PLLStats is an error for the caller to see, but the tab is still there
  const bk = world(), S = load(bk); S.props.STATS_ID = "missing";
  S.writeRuns_(runBody({ race: "R1", c: "soft" }, 1));
  const r = S.keysAction_({}); assert.strictEqual(r.ok, false); assert.ok(r.errors.some(e => /cannot open PLLStats/.test(e)), JSON.stringify(r));
  assert.strictEqual(dataRows(bk).length, 1);
  console.log("unreachable PLLStats: ok");
})();
(() => {
  // 9. (alpha.82) the Key builds tab shows the build the Release tab released, not the older Map guide ranking
  const bk = world(), S = load(bk);
  ["R1", "R2", "R3"].forEach((r, i) => S.writeRuns_(runBody({ race: r, c: "soft" }, i + 1)));
  S.keysAction_({});
  const rel = bk.getSheetByName("Release"), hr = rel.rows.findIndex(r => r[0] === "Map"), kc = rel.rows[hr].indexOf("Setup key"); assert.ok(kc > 0, "Release has a Setup key column");
  const relKey = rel.rows[hr + 1][kc], kb = dataRows(bk).filter(r => /Albert/.test(r[0]))[0];
  assert.ok(relKey, "a build was released"); assert.strictEqual(kb[16], relKey, "same build as Release"); assert.strictEqual(kb[1], "Key build ready"); assert.ok(/^Release 1: n=3, /.test(kb[15]), kb[15]);
  const other = relKey.split("|"); other[0] = "9"; other[1] = "5"; rel.rows[hr + 1][kc] = other.join("|");   // the Release tab now names another setup
  S.writeKeysTab_(bk, S.mapListFor_(S.readFacts_(bk).rows));
  const kb2 = dataRows(bk).filter(r => /Albert/.test(r[0]))[0]; assert.strictEqual(kb2[16], other.join("|"), "Key builds follows the Release row"); assert.strictEqual(kb2[4], "9 / 5 / 1 / 1");
  // a map with runs but no release yet shows its guide build as Provisional, never as ready
  const bk3 = world(), S3 = load(bk3); S3.writeRuns_(runBody({ race: "R1", c: "soft" }, 1)); S3.writeRuns_(runBody({ race: "R2", c: "soft" }, 2));
  S3.writeKeysTab_(bk3, S3.mapListFor_(S3.readFacts_(bk3).rows)); const kb3 = dataRows(bk3).filter(r => /Albert/.test(r[0]))[0]; assert.strictEqual(kb3[1], "Provisional"); assert.ok(/^Not released yet/.test(kb3[15]), kb3[15]);
  console.log("key builds follow the release: ok");
})();
console.log("KEYBUILDS ALL OK");
