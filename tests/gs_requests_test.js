// Requests tab, weather gates, the Leaders tab and the weather backfill in tools/pll_upload.gs (alpha.73), run against the same in-memory SpreadsheetApp as gs_keybuilds_test.js.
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
  const api = new Function(...Object.keys(g), src + "\nreturn { keysAction_, writeKeysTab_, keyBuildRows_, publishMaps_, publishPlaceholders_, mapKey_, planCounts_, knownMaps_, nextItem_, writeRuns_, matchPlan_, doPost, ensureMapTab_, guideAction_, rebuildAction_, readFacts_, coverRows_, factsOf_, clean_, planMaps_, mapListFor_, guideFor_, factor_, requestAction_, expandRequests_, recheckItem_, backfillWeather_, rankClass_, writeLeadersTab_, releaseClaims_, reconcilePlan_, runsFromSheet_, keysMatch_, gateOf_, gateFits_, applyChanges_, PLAN_FIRST: PLAN_FIRST };")(...Object.values(g));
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

const call = (S, o) => JSON.parse(S.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: "k" }, o)) } }).text);
const withKey = (S) => { S.props.UPLOAD_KEY = "k"; return S; };
const planRows = (bk) => { const sh = bk.getSheetByName("Plan"); return sh.rows.slice(10).filter(r => r.some(x => x !== "")); };
const reqTab = (bk) => bk.getSheetByName("Requests");
const addReq = (bk, row) => { const sh = reqTab(bk); while (sh.rows.length < 5) sh.rows.push([]); sh.rows.push(row); return sh.rows.length; };
const BASEKEY = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
const ask = { map: "Albert Park Circuit", who: "Zen", points: "12/18/8" };
const rainLobby = { lobby: true, weather: "rain", wxOn: true }, dryLobby = { lobby: true, weather: "dry", wxOn: true }, noWxLobby = { lobby: true, weather: "", wxOn: false };

(() => {
  // 1. the Requests tab appears by itself; an empty one hands out nothing and never stops anybody
  const bk = world(), S = withKey(load(bk));
  const r0 = call(S, Object.assign({ action: "request" }, ask));
  assert.deepStrictEqual([r0.ok, r0.none], [true, true]);
  const rt = reqTab(bk); assert.ok(rt, "Requests tab made"); assert.strictEqual(rt.rows[4][1], "Changes"); assert.strictEqual(rt.rows[4][9], "Request #");
  console.log("requests tab: ok");
})();
(() => {
  // 2. a request row becomes Plan rows with the changes applied; rain tyres need rain; a plain tweak needs no weather
  const bk = world(), S = withKey(load(bk));
  call(S, Object.assign({ action: "request" }, ask));
  const a = addReq(bk, ["Albert Park Circuit", "engine=+1; handling=-1", BASEKEY, "", "", 3, "", "", "", ""]);
  const b = addReq(bk, ["Albert Park Circuit", "tyre=inter; pit=auto:80:hard; nitro=longest", BASEKEY, 6, "", 2, "", "", "", ""]);
  const c = addReq(bk, ["Albert Park Circuit", "engine=+1", BASEKEY, "", "", 1, "", "", "", ""]);   // adds a point: refused
  const d = addReq(bk, ["Albert Park Circuit", "turbo=3", BASEKEY, "", "", 1, "", "", "", ""]);
  const e = addReq(bk, ["Albert Park Circuit", "pit=sometimes", BASEKEY, "", "", 1, "", "", "", ""]);
  call(S, Object.assign({ action: "request", dry: true }, ask));
  const rt = reqTab(bk).rows;
  assert.strictEqual(rt[a - 1][6], "Queued"); assert.strictEqual(rt[a - 1][7], "0/3 done"); assert.strictEqual(rt[a - 1][8], "8|6|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off");
  assert.ok(/^Error: car points 13/.test(rt[c - 1][6]), rt[c - 1][6]); assert.ok(/unknown field "turbo"/.test(rt[d - 1][6]), rt[d - 1][6]); assert.ok(/pit is not a pit plan/.test(rt[e - 1][6]), rt[e - 1][6]);
  const plan = planRows(bk), r1 = plan.filter(r => /^REQ-/.test(r[1]));
  assert.strictEqual(r1.length, 5, "3 + 2 plan rows: " + r1.map(r => r[1]));
  const first = r1.filter(r => r[1].startsWith("REQ-1-")), second = r1.filter(r => r[1].startsWith("REQ-2-"));
  assert.ok(first.every(r => r[5] === "Pending" && r[8] === ""), "a plain tweak needs no weather");
  assert.ok(second.every(r => r[5] === "Waiting: weather rain" && r[8] === "rain" && r[7] === 6), "rain tyres and a rain-following pit plan wait for rain: " + JSON.stringify(second[0]));
  assert.ok(second[0][2].endsWith("|auto:80:hard|longest") && /inter/.test(second[0][2]), second[0][2]);
  assert.ok(/Pit plan/.test(second[0][3]) && /Nitro plan/.test(second[0][3]) && /Tire Compound/.test(second[0][3]), second[0][3]);
  console.log("request expansion: ok");
})();
(() => {
  // 3. which weather gets which test, through the request action and the ordinary next
  const bk = world(), S = withKey(load(bk));
  call(S, Object.assign({ action: "request" }, ask));
  addReq(bk, ["Albert Park Circuit", "tyre=inter", BASEKEY, 6, "", 2, "", "", "", ""]);
  addReq(bk, ["Albert Park Circuit", "engine=+1; handling=-1", BASEKEY, 6, "", 2, "", "", "", ""]);
  let r = call(S, Object.assign({ action: "request" }, ask, dryLobby, { dry: true }));
  assert.ok(r.request && r.item.planId.startsWith("REQ-2-"), "a dry lobby gets the plain request, not the rain one: " + JSON.stringify(r));
  r = call(S, Object.assign({ action: "request" }, ask, rainLobby));
  assert.ok(r.request && r.item.planId === "REQ-1-1", "a rain lobby gets the rain request first: " + JSON.stringify(r)); assert.strictEqual(r.weather, "rain"); assert.strictEqual(r.laps, 6);
  assert.ok(/^Running since/.test(planRows(bk).find(r => r[1] === "REQ-1-1")[5]));
  r = call(S, Object.assign({ action: "request" }, ask, noWxLobby, { dry: true })); assert.ok(r.request && r.item.planId.startsWith("REQ-2-"), "a room with no weather never gets a rain test: " + JSON.stringify(r));
  r = call(S, Object.assign({ action: "request" }, ask));   // asked again from the same runner: the earlier claim was never saved, so it is given back first, and with no lobby a rain request is not offered
  assert.ok(r.request && r.item.planId.startsWith("REQ-2-"), JSON.stringify(r));
  assert.strictEqual(planRows(bk).find(r => r[1] === "REQ-1-1")[5], "Waiting: weather rain", "an unfinished rain test goes back to WAITING, not to plain Pending");
  // the ordinary next: requests first, a rain row only in rain
  const r2 = call(S, Object.assign({ action: "next" }, ask, { who: "Chrome" }, dryLobby, { dry: true }));
  assert.ok(r2.ok && r2.item && r2.item.planId.startsWith("REQ-2-") && r2.request === true, JSON.stringify(r2));
  console.log("weather gates for requests: ok");
})();
(() => {
  // 4. weather alone never stops the runner: a rain row waits, an ordinary row is handed out; with ONLY rain rows left it is told to retry, not to stop
  const bk = world(), S = withKey(load(bk));
  addPlan(bk, [planRow("Albert Park Circuit", "Waiting: weather rain", "W1"), planRow("Albert Park Circuit", "Pending", "P1")]);
  let r = call(S, Object.assign({ action: "next", dry: true }, ask, dryLobby)); assert.strictEqual(r.item.planId, "P1", "dry lobby: the ordinary test");
  r = call(S, Object.assign({ action: "next", dry: true }, ask)); assert.strictEqual(r.item.planId, "P1", "no lobby seen yet: the ordinary test");
  r = call(S, Object.assign({ action: "next", dry: true }, ask, rainLobby)); assert.strictEqual(r.item.planId, "W1", "rain lobby: the rain test first"); assert.strictEqual(r.weather, "rain");
  r = call(S, Object.assign({ action: "next" }, ask, rainLobby)); assert.strictEqual(r.item.planId, "W1");
  const sheetRow = planRows(bk).find(x => x[1] === "W1"); assert.ok(/^Running since/.test(sheetRow[5])); assert.strictEqual(sheetRow[8], "rain", "the need is kept in column I");
  S.releaseClaims_(bk.getSheetByName("Plan"), "Zen", "Albert Park Circuit"); assert.strictEqual(planRows(bk).find(x => x[1] === "W1")[5], "Waiting: weather rain");
  const bk2 = world(), S2 = withKey(load(bk2)); addPlan(bk2, [planRow("Albert Park Circuit", "Waiting: weather rain", "W1"), planRow("Albert Park Circuit", "Done (R0001)", "D1")]);
  r = call(S2, Object.assign({ action: "next", dry: true }, ask, dryLobby));
  assert.ok(r.ok && (r.item || r.none), JSON.stringify(r)); if (r.none) assert.ok(r.retry || r.weather === undefined, "weather alone is a retry: " + JSON.stringify(r));
  const bk3 = world(), S3 = withKey(load(bk3)); addPlan(bk3, [planRow("Albert Park Circuit", "Waiting: weather rain", "W1"), planRow("Albert Park Circuit", "Waiting: weather heavy", "W2")]);
  S3.planMaps_ = S3.planMaps_;   // no runs to plan from: only waiting rows remain
  r = call(S3, Object.assign({ action: "next", dry: true }, ask, dryLobby)); assert.ok(r.none === true && r.retry === true && r.weather === true, JSON.stringify(r));
  console.log("weather never stops the runner: ok");
})();
(() => {
  // 5. the weather is checked again in the lobby: a held ordinary test is swapped for a rain test, never the other way
  const bk = world(), S = withKey(load(bk));
  addPlan(bk, [planRow("Albert Park Circuit", "Waiting: weather rain", "W1"), planRow("Albert Park Circuit", "Pending", "P1"), planRow("Albert Park Circuit", "Pending", "P2")]);
  let r = call(S, Object.assign({ action: "next" }, ask)); assert.strictEqual(r.item.planId, "P1");
  r = call(S, Object.assign({ action: "next", recheck: true, current: "P1", roomLaps: 6 }, ask, dryLobby)); assert.strictEqual(r.same, true);
  assert.ok(/^Running since/.test(planRows(bk).find(x => x[1] === "P1")[5]), "the claim is untouched");
  r = call(S, Object.assign({ action: "next", recheck: true, current: "P1", roomLaps: 6 }, ask, rainLobby));
  assert.ok(r.swapped && r.item.planId === "W1" && r.weather === "rain", JSON.stringify(r));
  assert.strictEqual(planRows(bk).find(x => x[1] === "P1")[5], "Pending", "the ordinary test is given back"); assert.ok(/^Running since/.test(planRows(bk).find(x => x[1] === "W1")[5]));
  r = call(S, Object.assign({ action: "next", recheck: true, current: "W1", roomLaps: 6 }, ask, rainLobby)); assert.strictEqual(r.same, true, "already on the rain test");
  r = call(S, Object.assign({ action: "next", recheck: true, current: "W1", roomLaps: 6 }, ask, dryLobby)); assert.strictEqual(r.same, true, "a test is never swapped for an ordinary one");
  console.log("weather re-check in the lobby: ok");
})();
(() => {
  // 6. a pit or nitro plan: the run keeps the plan in its key, ticks only its own row, is marked EXP, and the planner leaves it out
  const bk = world(), S = withKey(load(bk));
  addPlan(bk, [planRow("Albert Park Circuit", "Pending", "P1")]); bk.getSheetByName("Plan").rows[bk.getSheetByName("Plan").rows.length - 1][2] = BASEKEY.replace("|hard|", "|soft|");
  call(S, Object.assign({ action: "request" }, ask));
  addReq(bk, ["Albert Park Circuit", "pit=auto:80:hard; nitro=longest", BASEKEY, 6, "any", 1, "", "", "", ""]);
  const rq = call(S, Object.assign({ action: "request" }, ask)); assert.ok(rq.request, JSON.stringify(rq));
  const body = runBody({ race: "RQ1", c: "hard" }, 1); body.runs[0].key = rq.item.key; assert.ok(rq.item.key.endsWith("|auto:80:hard|longest"));
  const w = S.writeRuns_(body); assert.ok(w.ok && w.added === 1 && w.planTicked === 1, JSON.stringify(w));
  assert.ok(/^Done/.test(planRows(bk).find(x => x[1] === rq.item.planId)[5]), "its own row is ticked");
  assert.ok(/^Pending/.test(planRows(bk).find(x => x[1] === "P1")[5]), "a plain row is not ticked by a run that had a plan");
  const ws = bk.getSheetByName("Albert Park Circuit"); assert.strictEqual(ws.rows[1][25], "EXP " + rq.item.planId, "the row is marked");
  const facts = S.readFacts_(bk).rows; assert.strictEqual(facts.length, 1); assert.ok(facts[0].key.endsWith("|auto:80:hard|longest"), "the facts keep the plan: " + facts[0].key);
  const runs = S.runsFromSheet_(ws.getRange(1, 1, ws.getLastRow(), 47).getValues()); assert.strictEqual(runs.length, 0, "the planner's runs leave it out");
  const plain = S.writeRuns_(runBody({ race: "PL1", c: "hard" }, 2)); assert.ok(plain.added === 1);
  assert.strictEqual(S.runsFromSheet_(ws.getRange(1, 1, ws.getLastRow(), 47).getValues()).length, 1, "a plain run counts as before");
  assert.strictEqual(S.keysMatch_(BASEKEY, BASEKEY + "|auto|"), false); assert.strictEqual(S.keysMatch_(BASEKEY, BASEKEY), true); assert.strictEqual(S.keysMatch_(BASEKEY.split("|").slice(0, 16).join("|"), BASEKEY), true);
  console.log("pit and nitro plans in the key: ok");
})();
(() => {
  // 7. Leaders: #1 per map and weather, #2's margin, a log row when #1 changes; and the backfill of weather tests
  const bk = world(), S = withKey(load(bk));
  const hard = { c: "hard" }, soft = { c: "soft" };
  ["A1", "A2", "A3"].forEach((r, i) => S.writeRuns_(runBody(Object.assign({ race: r }, hard), i + 1)));
  ["B1", "B2", "B3"].forEach((r, i) => S.writeRuns_(runBody(Object.assign({ race: r }, soft), i + 4)));
  S.props.LAST_GUIDE = "0";
  const res = call(S, { action: "keybuilds" }); assert.ok(res.ok && !res.errors.length && !res.warnings.length, JSON.stringify(res));
  const lt = tab(bk, "Leaders"); const rows = lt.slice(3);
  assert.deepStrictEqual(lt[2].slice(0, 6), ["Map", "Weather", "Status", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)"]);
  const dry = rows.find(r => r[0] === "Albert Park Circuit" && r[1] === "Dry"); assert.ok(dry, JSON.stringify(rows.map(r => r.slice(0, 3))));
  assert.strictEqual(dry[2], "Confirmed"); assert.strictEqual(dry[3], 3); assert.ok(/soft/i.test(dry[9]), "soft is faster in the fixture: " + dry[9]); assert.ok(dry[5] !== "", "margin over #2"); assert.ok(dry[14].indexOf("Tire Compound") >= 0, "what #2 differs by: " + dry[14]);
  assert.ok(dry[15].split("|").length >= 16 && dry[16] !== "", "key and since");
  const log = tab(bk, "Leader log"); assert.strictEqual(log.length, 3, "the first upload's refresh logged its single run as #1 (hard), then soft took over: " + JSON.stringify(log)); assert.strictEqual(log[1][2], "Dry"); assert.strictEqual(log[1][4], "", "first #1 has no predecessor");
  assert.ok(/soft/.test(log[2][3]) && /hard/.test(log[2][4]) && log[2][5] === 3, JSON.stringify(log[2]));
  call(S, { action: "keybuilds" }); assert.strictEqual(tab(bk, "Leader log").length, 3, "no change, no new log row");
  // a new setup with a lower delta takes over
  ["C1", "C2", "C3"].forEach((r, i) => S.writeRuns_(runBody({ race: r, c: "medium", j: -1.5 }, i + 7)));
  call(S, { action: "keybuilds" }); const log2 = tab(bk, "Leader log"); assert.strictEqual(log2.length, 4); assert.ok(/medium/i.test(log2[3][3]) && /soft/i.test(log2[3][4]), JSON.stringify(log2[3]));
  assert.ok(/medium/i.test(tab(bk, "Leaders").slice(3).find(r => r[1] === "Dry")[9]));
  // a rain race on the map: the weather backfill queues the best dry setups (and the leader on inter tyres) for rain, once
  S.writeRuns_(runBody({ race: "W1", c: "hard", path: ["rain"] }, 10)); S.props.LAST_GUIDE = "0";
  S.writeRuns_(runBody({ race: "W2", c: "hard", path: ["rain"] }, 11)); call(S, { action: "keybuilds" });
  const bf = planRows(bk).filter(r => /^BF-/.test(r[1]));
  assert.ok(bf.length >= 2 && bf.every(r => r[5] === "Waiting: weather rain" && r[8] === "rain" && r[6] === "Albert Park Circuit"), JSON.stringify(bf.map(r => [r[1], r[5]])));
  assert.ok(bf.some(r => /\|inter\|/i.test(r[2])), "the leader on rain tyres");
  const n = planRows(bk).length; call(S, { action: "keybuilds" }); assert.strictEqual(planRows(bk).length, n, "backfill is not repeated");
  const lead = tab(bk, "Leaders").slice(3).filter(r => r[0] === "Albert Park Circuit").map(r => r[1]); assert.ok(lead.includes("Wet"), "a wet row shows once there are rain runs");
  console.log("leaders, log and backfill: ok");
})();
console.log("REQUESTS AND WEATHER ALL OK");
