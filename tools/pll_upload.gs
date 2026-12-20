/**
 * PLL race upload: receives a recorded race from the PLL Telemetry Recorder and stores it in the "PLL Race Uploads" tab of the workbook it is installed in.
 * Install it in PLLStats for league races, and in PLLRanked for the automated test rig (each workbook keeps its own uploads, so test races never reach PLLStats).
 * Setup (once, about 3 minutes):
 *  1. Open the workbook (PLLStats or PLLRanked), then Extensions > Apps Script. Paste this whole file over the sample code and save.
 *  2. Project Settings (gear) > Script properties > Add: name  UPLOAD_KEY  value  a long random password (20+ characters). Keep it private.
 *  3. Deploy > New deployment > type Web app. Execute as: Me. Who has access: Anyone. Deploy and approve the permissions.
 *  4. Copy the Web app URL. In the Tampermonkey script, set UPLOAD_URL to it and UPLOAD_KEY to the same password.
 * The script only ever appends rows to one tab, and only when the key matches. In the PLLRanked workbook it can also write finished test runs into the map tabs (action "runs").
 */
var ALPHA_ = "1.0-alpha.83";
var TAB = "PLL Race Uploads";
var HEADER = ["Race ID", "Part", "Parts", "Uploaded (UTC)", "Label", "Data", "Short ID"];   // Short ID (R0001, R0002, ...) is the number people use; Race ID stays as the internal key
var CHUNK = 45000;
var MAX_ROWS = 2900;   // keep the tab small: the oldest whole races are removed past this (the app reads the first 3000 rows)

// One lock keeps the workbook's writes in order. A result write is the one thing worth waiting for; a runner's polls (next test, requests, releasing a claim, refreshing the Map guide) wait only a little and are told
// the sheet is busy, so they do not pile up in front of the result writes. A busy answer is a plain {ok:false, busy:true}: the recorder retries it by itself and the race ID makes a retry safe.
var LOCK_RESULT_MS = 60000, LOCK_POLL_MS = 12000, LOCK_BULK_MS = 30000;
function busy_(ms) { return { ok: false, error: "sheet busy", busy: true, retryAfter: Math.round((ms || LOCK_POLL_MS) / 1000), version: ALPHA_ }; }
function lockFor_(lock, ms) { try { lock.waitLock(ms); return true; } catch (x) { return false; } }
function isLockError_(err) { return /lock timeout|could not obtain lock|holding the lock/i.test(String(err && err.message || err)); }

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents);
    var key = PropertiesService.getScriptProperties().getProperty("UPLOAD_KEY");
    if (!key || body.key !== key) return out_({ ok: false, error: "bad key" });
    if (body.action === "ranked_v1_status") return out_(rankedV1Status_());   // the Ranked tab's receiver (see the end of this file): read-only
    if (body.action === "ranked_v1") { if (!lockFor_(lock, LOCK_RESULT_MS)) return out_(busy_(LOCK_RESULT_MS)); return out_(rankedV1Append_(body)); }   // one finished ranked race appended to the Ranked tab
    if (body.action === "ping") return out_({ ok: true, ping: true, raceReceiptVersion: 1, version: ALPHA_, features: ["mapguide", "rebuild", "planlaps", "roomlaps", "keybuilds", "requests", "leaders", "weathergate", "rankedv1", "scenarios", "ladder"], sheet: SpreadsheetApp.getActiveSpreadsheet().getName(), rig: isRig_(SpreadsheetApp.getActiveSpreadsheet()) });   // the recorder's "Test sheet connection"
    if (body.action === "guidance") return out_(guidance_(body));   // read-only: summaries for the recorder's panel
    if (body.action === "next") { if (!lockFor_(lock, LOCK_POLL_MS)) return out_(busy_(LOCK_POLL_MS)); return out_(nextItem_(body)); }   // PLLRanked only: the next test the runner should set up
    if (body.action === "request") { if (!lockFor_(lock, LOCK_POLL_MS)) return out_(busy_(LOCK_POLL_MS)); return out_(requestAction_(body)); }   // PLLRanked only: a test somebody typed into the Requests tab (the runner asks before its planned tests)
    if (body.action === "mapguide") { if (body.write && !lockFor_(lock, LOCK_POLL_MS)) return out_(busy_(LOCK_POLL_MS)); return out_(guideAction_(body)); }   // read-only summaries for the recorder's Map guide (write: true also refreshes the Map guide tab)
    if (body.action === "keybuilds") { if (!lockFor_(lock, LOCK_BULK_MS)) return out_(busy_(LOCK_BULK_MS)); return out_(keysAction_(body)); }   // PLLRanked only: rebuild the Key builds tab now and publish to PLLStats' Ranked tab (when STATS_ID is set)
    if (body.action === "rebuild") { if (!lockFor_(lock, LOCK_BULK_MS)) return out_(busy_(LOCK_BULK_MS)); return out_(rebuildAction_(body)); }   // PLLRanked only: rework the stored history (fills blanks, Run facts, Map intel); the recorder repeats it until done
    if (body.action === "deltas") { if (!lockFor_(lock, LOCK_BULK_MS)) return out_(busy_(LOCK_BULK_MS)); return out_(deltaFixAction_(body)); }   // PLLRanked only: fills blank race deltas of the stored runs from the game's gap to the winner (alpha.83), nothing else
    if (body.action === "release") { if (!lockFor_(lock, LOCK_POLL_MS)) return out_(busy_(LOCK_POLL_MS)); return out_(releaseAction_(body)); }   // PLLRanked only: a runner that stops gives its claimed test back at once
    if (body.action === "runs") {   // PLLRanked only: finished test runs written straight into the map tabs (see writeRuns_ below)
      if (!lockFor_(lock, LOCK_RESULT_MS)) return out_(busy_(LOCK_RESULT_MS));
      return out_(writeRuns_(body));
    }
    var id = String(body.id || "").replace(/[^A-Za-z0-9:_.\-]/g, "").slice(0, 60);
    if (!id) return out_({ ok: false, error: "no id" });
    if (body.check) {   // quick "is this race already here?" without sending the data
      var sh0 = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(TAB);
      var f0 = sh0 && sh0.getLastRow() > 1 ? sh0.getRange(1, 1, sh0.getLastRow(), 1).createTextFinder(id).matchEntireCell(true).findNext() : null;
      return out_({ ok: true, duplicate: !!f0, shortId: f0 ? String(sh0.getRange(f0.getRow(), 7).getValue() || "") : "" });
    }
    var data = String(body.data || "");
    if (!/^[A-Za-z0-9+\/=]+$/.test(data) || data.length > 6000000) return out_({ ok: false, error: "bad data" });
    var label = String(body.label || "").replace(/[=+\-@]/, "").slice(0, 40);   // no leading formula characters
    var parts = [];
    for (var i = 0; i < data.length; i += CHUNK) parts.push(data.substr(i, CHUNK));
    if (!lockFor_(lock, LOCK_RESULT_MS)) return out_(busy_(LOCK_RESULT_MS));
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sh = ss.getSheetByName(TAB) || ss.insertSheet(TAB);
    if (sh.getLastRow() === 0) sh.appendRow(HEADER);
    else if (!sh.getRange(1, 7).getValue()) sh.getRange(1, 7).setValue("Short ID");
    var hit = sh.getLastRow() > 1 ? sh.getRange(1, 1, sh.getLastRow(), 1).createTextFinder(id).matchEntireCell(true).findNext() : null;
    if (hit) return out_({ ok: true, duplicate: true, shortId: String(sh.getRange(hit.getRow(), 7).getValue() || "") });
    var now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm");
    var shortId = nextShort_(sh);
    var rows = parts.map(function (p, n) { return [id, n + 1, parts.length, now, label, p, shortId]; });
    var start = sh.getLastRow() + 1;
    sh.getRange(start, 1, rows.length, 7).setNumberFormat("@").setValues(rows);   // text, so nothing is read as a formula or number
    prune_(sh);
    return out_({ ok: true, parts: parts.length, shortId: shortId });
  } catch (err) {
    if (isLockError_(err)) return out_(busy_());   // a lock taken deeper in an action ran out of time: the same plain answer
    return out_({ ok: false, error: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (x) {}
  }
}

// League history for the recorder's panel, read from the "PLL Telemetry" tab (one row per racer per saved race). Only summaries leave the sheet: counts, lap times and averages, plus the asking racer's own record.
function guidance_(b) {
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName("PLL Telemetry");
  if (!sh || sh.getLastRow() < 2) return { ok: true, races: 0 };
  var rows = sh.getRange(2, 1, Math.min(sh.getLastRow() - 1, 5000), 13).getValues();   // A:M = Logged .. Top speed
  var low = function (x) { return String(x == null ? "" : x).trim().toLowerCase(); };
  var tn = low(b.track), ti = low(b.trackId), laps = Number(b.laps) || 0, me = low(b.racer);
  var onTrack = rows.filter(function (r) { var t = low(r[3]); return t && (t === tn || t === ti); });
  var sameLaps = onTrack.filter(function (r) { return laps && Number(r[4]) === laps; });
  var use = sameLaps.length >= 3 ? sameLaps : onTrack;
  var num = function (x) { var n = Number(x); return isFinite(n) && x !== "" ? n : null; };
  var avg = function (a) { return a.length ? Math.round(a.reduce(function (s, x) { return s + x; }, 0) / a.length * 1000) / 1000 : null; };
  var races = {}, record = null, winBest = [], podStops = [], top = null, mine = { races: 0, best: null, fin: [] };
  use.forEach(function (r) {
    races[String(r[2])] = 1;
    var lap = num(r[9]), fin = num(r[8]), stops = num(r[11]), sp = num(r[12]);
    if (lap && (!record || lap < record.lap)) record = { lap: lap, racer: String(r[6]) };
    if (fin === 1 && lap) winBest.push(lap);
    if (fin && fin <= 3 && stops != null) podStops.push(stops);
    if (sp && (top == null || sp > top)) top = sp;
    if (me && low(r[6]) === me) {
      mine.races += 1;
      if (lap && (mine.best == null || lap < mine.best)) mine.best = lap;
      if (fin) mine.fin.push(fin);
    }
  });
  var n = Object.keys(races).length;
  return { ok: true, races: n, laps: use.length && use === sameLaps ? laps : 0, record: record, winnerBest: avg(winBest), podiumStops: avg(podStops),
           topSpeed: top, mine: { races: mine.races, best: mine.best, avgFinish: avg(mine.fin) } };
}

// The next race number: R0001, R0002, ... kept in a script property, so a number is never reused after old races are removed.
function nextShort_(sh) {
  var props = PropertiesService.getScriptProperties();
  var n = Number(props.getProperty("RACE_COUNTER") || 0);
  if (!n && sh.getLastRow() > 1) {   // first use on a tab that already has races: carry on after the highest number there
    sh.getRange(2, 7, sh.getLastRow() - 1, 1).getValues().forEach(function (r) { var m = /^R(\d+)$/.exec(String(r[0])); if (m) n = Math.max(n, Number(m[1])); });
  }
  n += 1;
  props.setProperty("RACE_COUNTER", String(n));
  return "R" + ("0000" + n).slice(-4);
}

// Run this once from the Apps Script editor to number races uploaded before numbers existed (oldest first).
function numberOldRaces() {
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(TAB);
  if (!sh || sh.getLastRow() < 2) return;
  sh.getRange(1, 7).setValue("Short ID");
  var ids = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues(), have = sh.getRange(2, 7, sh.getLastRow() - 1, 1).getValues(), seen = {};
  for (var i = 0; i < ids.length; i++) {
    var id = String(ids[i][0]);
    if (!id) continue;
    if (!seen[id]) seen[id] = String(have[i][0]) || nextShort_(sh);
    have[i][0] = seen[id];
  }
  sh.getRange(2, 7, have.length, 1).setNumberFormat("@").setValues(have);
}

// Remove the oldest whole races once the tab passes MAX_ROWS.
function prune_(sh) {
  var extra = sh.getLastRow() - MAX_ROWS;
  if (extra <= 0) return;
  sh.deleteRows(2, extra);
  var n = 0, parts = sh.getRange(2, 2, Math.min(60, Math.max(sh.getLastRow() - 1, 0)), 1).getValues();
  while (n < parts.length && Number(parts[n][0]) !== 1) n++;   // a race that lost its first rows cannot be read: drop its leftovers
  if (n > 0) sh.deleteRows(2, n);
}

// ---------------------------------------------------------------- Ranked test rig: the recorder computes each run's row; this writes it into the workbook (no app step).
// Needs the hidden tabs "Template" and "Findings template", and the tabs "Plan" and "Map intel", exactly as the PLLRanked workbook has them.
var RESERVED = ["findings", "findings template", "template", "plan", "how it works", "map intel", "pll race uploads", "run sigs", "changes", "requests", "leaders", "leader log", "release", "release log", "ranked", "key builds", "map guide", "run facts", "weather release", "ladder"];
function isRig_(ss) { return !!(ss.getSheetByName("Template") && ss.getSheetByName("Findings template")); }   // only a test workbook has the hidden tabs a new map's tabs are copied from
// ---- house format: the same look on every tab this script makes, so a tab it re-creates never comes back plain
var HOUSE_HEAD_ = "#d7d7d7";   // header row fill
var HOUSE_TAB_ = { input: "#f19933", computed: "#339966", guide: "#4b4b4b", system: "#666666" };   // orange = data that comes in, green = worked out by the script, dark grey = guide, mid grey = system
function houseHead_(sh, row, width) { try { sh.getRange(row, 1, 1, width).setFontWeight("bold").setBackground(HOUSE_HEAD_); } catch (e) {} }
function houseTab_(sh, kind) { try { if (!sh.getTabColor()) sh.setTabColor(HOUSE_TAB_[kind] || HOUSE_TAB_.system); } catch (e) {} }
function houseWidths_(sh, widths) { try { for (var i = 0; i < widths.length; i++) if (widths[i] > 0) sh.setColumnWidth(i + 1, widths[i]); } catch (e) {} }
var PLAN_FIRST = 11;   // the Plan tab's queue starts under its header row 10
var INTEL_COLS = 11;
var TAIL_HEADER = ["Race ID", "Car type", "Strategy (Safe/Balanced/Attack)", "Pace mode (Conserve/Balanced/Push)", "Defend (On/Off)", "Nitro uses", "Nitro where (lap, % of lap)", "Fuel at start", "Fuel at end", "Fuel used", "Fuel per lap", "Fuel added (pit)", "Fuel left by lap", "Car model", "Nitro charges", "Start fuel setting", "Tyre wear end %", "Tyre wear by lap %", "Min health", "Max damage", "Max pressure", "Top speed", "Mistakes", "Contacts", "Slipstreams", "Slipstream seconds", "Battles", "Overtakes", "Finish pos", "Gap to winner (s)", "DNF", "Field size", "Room (kind/visibility/car source)", "Pit wear multiplier", "Tank (laps)", "Game build"];

function mapTabName_(name) {
  var n = String(name || "").replace(/[\[\]:*?\/\\'"]/g, "").trim().slice(0, 90).trim() || "Unknown map";
  var l = n.toLowerCase();
  return RESERVED.indexOf(l) >= 0 || /\sfindings$/.test(l) ? n + " (map)" : n;
}
function sig_(raw, rid) {
  try {
    var j = JSON.parse(raw), identity = j.recordIdentity === 1;
    var driver = String(j.driver || "").trim().toLowerCase();
    var text;
    if (identity) {
      if (!rid || String(j.race || "") !== rid || !driver) return "";
      text = "pll-race-v1|" + rid + "|" + driver;
    } else {
      var t = (j.times || []).map(function (x) { return x === null ? "" : Math.round(Number(x) * 1000); });
      if (!t.length) return "";
      text = driver + "|" + t.join(",");
    }
    var d = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, text);
    var hash = d.map(function (b) { return ("0" + (b & 255).toString(16)).slice(-2); }).join("");
    return identity ? "v1:" + hash : hash;
  } catch (e) { return ""; }
}

// Find a previously started new-format row, even if an earlier request stopped
// after writing the row but before writing its signature. Column X is Raw JSON.
function pllFindRaceRow_(ws, rid, driver) {
  var last = ws.getLastRow(), found = [];
  if (last < 2) return found;
  ws.getRange(2, 24, last - 1, 1).getValues().forEach(function (row, i) {
    try {
      var text = String(row[0] || ""), j = JSON.parse(text);
      if (j.recordIdentity === 1 && String(j.race || "") === rid && String(j.driver || "").trim().toLowerCase() === driver)
        found.push({ row: i + 2, raw: text });
    } catch (_) {}
  });
  return found;
}

function keysMatch_(plan, run) {
  var a = plan.split("|"), b = run.split("|"), n = Math.max(a.length, b.length, 20);   // 16-part and 20-part (blank tactics) keys are the same setup
  for (var i = 0; i < n; i++) { var x = String(a[i] || "").trim().toLowerCase(), y = String(b[i] || "").trim().toLowerCase(); if (i >= 20 ? x !== y : (x !== "" && y !== "" && x !== y)) return false; }   // from the 21st field on (the pit and nitro plans) the two must agree exactly
  return true;
}
function matchPlan_(rows, key, weather, mapName, laps) {   // a row the runner has claimed ("Running") wins over an unclaimed one with the same setup
  for (var pass = 0; pass < 2; pass++) for (var i = 0; i < rows.length; i++) {
    var r = rows[i], pm = String(r[6] || "").trim();
    if (pm && pm.toLowerCase() !== mapName.trim().toLowerCase()) continue;
    var rl = num_(r[7]); if (rl !== null && laps && rl !== Number(laps)) continue;   // a row planned for a race length only takes a race of that length
    var status = String(r[5] || "").trim(), sl = status.toLowerCase();
    if (pass === 0 ? sl.indexOf("running") !== 0 : !(sl.indexOf("pending") === 0 || sl.indexOf("waiting") === 0)) continue;
    var gate = gateOf_(r);
    if (gate) { if (!gateFitsRace_(gate, weather)) continue; } else if (sl.indexOf("waiting") === 0 && weather && sl.indexOf(weather.toLowerCase()) < 0) continue;
    if (keysMatch_(String(r[2] || "").trim(), key) || (String(r[1]).trim() === "CAL" && String(r[2]).indexOf("(") === 0)) return i;
  }
  return -1;
}
function mergeIntel_(row, it, raceId) {
  row = (row || []).slice(); while (row.length < INTEL_COLS) row.push("");
  var best = row[6] === "" ? null : Number(row[6]); if (best !== null && !isFinite(best)) best = null;
  var newBest = it.fastest !== null && it.fastest !== undefined && (best === null || it.fastest < best);
  var wx = String(row[8]).split(", ").filter(String);
  (it.weather || []).forEach(function (w) { if (wx.indexOf(w) < 0) wx.push(w); });
  return [it.map, it.id || row[1], it.length || row[2], it.laps || row[3], (Number(row[4]) || 0) + 1, raceId, newBest ? it.fastest : row[6], newBest ? it.by : row[7], wx.join(", "),
          (it.ranked || row[9] === "yes") ? "yes" : "", it.data || row[10]];
}
function ensureFindings_(ss, title, ftpl) {   // the "<map> Findings" tab, copied from the hidden template with its formulas pointed at the map's run tab
  var name = title + " Findings", f = ss.getSheetByName(name);
  if (f) return false;
  f = ftpl.copyTo(ss);
  try { f.setName(name); f.showSheet(); f.createTextFinder("Albert park").matchCase(true).matchFormulaText(true).replaceAllWith(title); }
  catch (e) { try { ss.deleteSheet(f); } catch (x) {} throw e; }
  return true;
}
function ensureMapTab_(ss, name) {
  var title = mapTabName_(name), ws = ss.getSheetByName(title), tpl = ss.getSheetByName("Template"), ftpl = ss.getSheetByName("Findings template");
  if (!tpl || !ftpl) throw new Error("the Template and Findings template tabs are missing");
  if (ws) { try { ensureFindings_(ss, title, ftpl); } catch (e) {} return { ws: ws, made: false }; }   // an earlier attempt that stopped half way is finished here
  ws = tpl.copyTo(ss);
  try { ws.setName(title); ws.showSheet(); ws.getRange(1, 35, 1, TAIL_HEADER.length).setValues([TAIL_HEADER]); }
  catch (e) { try { ss.deleteSheet(ws); } catch (x) {} throw e; }   // never leave a half-made "Copy of Template" behind
  try { ensureFindings_(ss, title, ftpl); } catch (e) {}   // the run tab is what matters; the Findings tab is made again on the map's next run if this failed
  return { ws: ws, made: true };
}
function nextRunNo_(ws) {
  var v = ws.getRange(1, 1, Math.max(ws.getLastRow(), 1), 1).getValues(), last = 1;   // first empty cell in A below the header (rows can be cleared in the middle)
  for (var i = 1; i < v.length; i++) if (String(v[i][0]).trim() !== "") last = i + 1;
  return { row: last + 1, no: (last >= 2 ? Number(ws.getRange(last, 1).getValue()) || (last - 1) : 0) + 1 };
}
function logChange_(ss, what, detail) {   // the Changes tab: one row per thing that changed under the tests (game build, setup rules...), so old and new runs are not mixed up unknowingly
  var sh = ss.getSheetByName("Changes");
  if (!sh) { sh = ss.insertSheet("Changes"); sh.getRange(1, 1, 1, 4).setValues([["Time (UTC)", "What", "Detail", "Runs before this on all map tabs"]]); houseHead_(sh, 1, 4); houseWidths_(sh, [130, 220, 520, 170]); try { sh.setFrozenRows(1); } catch (e) {} houseTab_(sh, "system"); }
  var rows = 0; ss.getSheets().forEach(function (w) { if (w.getRange(1, 35).getValue() === "Race ID") rows += Math.max(0, w.getLastRow() - 1); });
  sh.getRange(sh.getLastRow() + 1, 1, 1, 4).setValues([[Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), what, detail, rows]]);
}
function checkBuild_(ss, build) {
  build = String(build || "").slice(0, 80);
  if (!build) return "";
  var props = PropertiesService.getScriptProperties(), last = props.getProperty("LAST_BUILD") || "";
  if (last === build) return "";
  props.setProperty("LAST_BUILD", build);
  if (!last) return "";   // first one seen: nothing changed yet
  logChange_(ss, "Game build changed", last + " to " + build + ". Runs before this may not be comparable: check the Findings before trusting them.");
  return "game build changed";
}
function ensureRows_(ws, need) { var have = ws.getMaxRows(); if (need > have) ws.insertRowsAfter(have, Math.max(200, need - have)); }
function writeRuns_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), runs = b.runs || [], rid = String(b.raceId || "").replace(/[^A-Za-z0-9:_.\-]/g, "").slice(0, 60);
  if (!isRig_(ss)) return { ok: false, error: "not a test workbook" };
  if (!runs.length) return { ok: false, error: "no runs" };
  var sigSh = ss.getSheetByName("Run sigs");
  if (!sigSh) { sigSh = ss.insertSheet("Run sigs"); sigSh.getRange(1, 1, 1, 3).setValues([["Signature", "Race ID", "Added (UTC)"]]); sigSh.hideSheet(); }
  var seen = {};
  if (sigSh.getLastRow() > 1) sigSh.getRange(2, 1, sigSh.getLastRow() - 1, 1).getValues().forEach(function (r) { seen[r[0]] = 1; });
  var planSh = ss.getSheetByName("Plan"), intelSh = ss.getSheetByName("Map intel");
  var plan = planSh ? readPlan_(planSh) : [], factRows = [], warns = [];
  var added = 0, dupes = 0, repaired = 0, tabs = [], now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), planDone = 0, newSigs = [], errors = [], touched = {}, build = String(b.build || "").slice(0, 80);
  var buildNote = ""; try { buildNote = checkBuild_(ss, build); } catch (e0) { errors.push("build check: " + e0); }
  try {
    runs.forEach(function (r) {
      try {
        var info = null; try { info = JSON.parse(r.raw); } catch (_) {}
        var modern = !!(info && info.recordIdentity === 1), sg = sig_(r.raw, rid);
        if (modern && !sg) throw new Error("missing or mismatched race ID or driver");
        if (!modern && sg && seen[sg]) { dupes++; return; }
        if (modern) {
          if (!Array.isArray(r.cells) || r.cells.length !== 31 || r.cells[22] !== r.raw || !Array.isArray(r.tail) || String(r.tail[0] || "") !== rid || String(info.track || "") !== String(r.track || ""))
            throw new Error("result columns do not match the recorded race");
          var names = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"];
          var keyParts = String(r.key || "").split("|");
          if (!info.setup || names.some(function (n, i) { var v = info.setup[n], cell = String(r.cells[i] == null ? "" : r.cells[i]); return String(v == null ? "" : v) !== cell || String(keyParts[i] || "") !== cell; }))
            throw new Error("setup columns do not match the recorded setup");
        }
        var mt = ensureMapTab_(ss, r.track), ws = mt.ws;
        if (mt.made) tabs.push(ws.getName());
        if (modern) {
          var matches = pllFindRaceRow_(ws, rid, String(info.driver).trim().toLowerCase());
          if (matches.length > 1) throw new Error("multiple rows already have this race ID and driver");
          if (matches.length === 1) {
            if (matches[0].raw !== r.raw) throw new Error("race ID already belongs to a different result");
            var rowNo = matches[0].row, old = ws.getRange(rowNo, 1, 1, 26).getValues()[0];
            var existingCells = [old[0]].concat(r.cells); existingCells[24] = old[24]; existingCells[25] = old[25];
            var requiredCols = 35 + r.tail.length + 1;
            if (ws.getMaxColumns() < requiredCols) ws.insertColumnsAfter(ws.getMaxColumns(), requiredCols - ws.getMaxColumns());
            ws.getRange(rowNo, 1, 1, 32).setValues([existingCells]);
            ws.getRange(rowNo, 35, 1, r.tail.length).setValues([r.tail]);
            if (build) ws.getRange(rowNo, 35 + r.tail.length).setValue(build);
            if (!seen[sg]) { seen[sg] = 1; newSigs.push([sg, rid, now]); repaired++; touched[ws.getName()] = 1; }
            try { factRows.push(factsOf_(info, String(r.key || ""), r.tail, ws.getName())); } catch (ef) { warns.push("facts: " + ef); }
            dupes++; return;
          }
          if (seen[sg]) throw new Error("race receipt exists but its result row is missing");
        }
        var i = matchPlan_(plan, String(r.key), String(r.weather || ""), ws.getName(), info && info.laps), rnd = "", pid = "";
        if (i >= 0) { rnd = plan[i][0]; pid = plan[i][1]; }
        var pos = nextRunNo_(ws), cells = [pos.no].concat(r.cells);
        cells[24] = rnd; cells[25] = pid;
        var xk = String(r.key || "").split("|"); if (xk.length > 20 && (String(xk[20] || "").trim() || String(xk[21] || "").trim())) cells[25] = "EXP" + (pid ? " " + pid : "");   // a pit or nitro plan travels in the key from the 21st field on; the sheet's own key column cannot show it, so the row is marked
        ensureRows_(ws, pos.row + 5);
        var needCols = 35 + r.tail.length + 1; if (ws.getMaxColumns() < needCols) ws.insertColumnsAfter(ws.getMaxColumns(), needCols - ws.getMaxColumns());
        ws.getRange(pos.row, 1, 1, 32).setValues([cells]);
        ws.getRange(pos.row, 35, 1, r.tail.length).setValues([r.tail]);
        if (build) ws.getRange(pos.row, 35 + r.tail.length).setValue(build);
        added++; touched[ws.getName()] = 1;
        if (info) { try { factRows.push(factsOf_(info, String(r.key || ""), r.tail, ws.getName())); } catch (ef2) { warns.push("facts: " + ef2); } }
        if (sg) { seen[sg] = 1; newSigs.push([sg, rid, now]); }
        if (i >= 0) { plan[i][5] = "Done (" + rid + ")"; try { planSh.getRange(PLAN_FIRST + i, 6).setValue(plan[i][5]); planDone++; } catch (e1) { errors.push("plan tick: " + e1); } }
      } catch (e2) { errors.push(String(r.track || "?") + ": " + e2); }
    });
  } finally {
    if (newSigs.length) { try { sigSh.getRange(sigSh.getLastRow() + 1, 1, newSigs.length, 3).setNumberFormat("@").setValues(newSigs); } catch (e3) { errors.push("run sigs: " + e3); } }
  }
  if (b.intel && b.intel.map && intelSh && (added || repaired)) {
    try {
      var iv = intelSh.getLastRow() >= 2 ? intelSh.getRange(2, 1, intelSh.getLastRow() - 1, INTEL_COLS).getValues() : [], at = -1;
      for (var k = 0; k < iv.length; k++) if (String(iv[k][0]).trim().toLowerCase() === b.intel.map.trim().toLowerCase()) { at = k; break; }
      var m = mergeIntel_(at >= 0 ? iv[at] : null, b.intel, rid);
      intelSh.getRange(at >= 0 ? at + 2 : iv.length + 2, 1, 1, INTEL_COLS).setValues([m]);
    } catch (e4) { errors.push("map intel: " + e4); }
  }
  if (factRows.length) { try { addFacts_(ss, factRows); } catch (e7) { warns.push("facts: " + e7); } }
  var planned = 0;
  if (added || repaired) { try { planned = planMaps_(ss, Object.keys(touched)); } catch (e5) { errors.push("plan: " + e5); } }
  if (added || repaired) { try { if (guideDue_()) refreshViews_(ss, warns); } catch (e8) { warns.push("guide: " + e8); } }
  var published = [];
  if (added || repaired) { try { published = publishMaps_(ss, Object.keys(touched), errors); } catch (e6) { errors.push("publish: " + e6); } }
  return { ok: added > 0 || dupes > 0, raceReceiptVersion: 1, raceId: rid, published: published, added: added, duplicates: dupes, newMaps: tabs, planTicked: planDone, planned: planned, notes: buildNote, warnings: warns, errors: errors, error: added === 0 && dupes === 0 ? (errors[0] || "nothing written") : undefined };
}


// ---------------------------------------------------------------- Publishing (port of pll_testloop.py best_build / publish_fields): the best build to date becomes the only build on the map's row of PLLStats' Ranked tab.
// Needs the script property STATS_ID (the PLLStats workbook's id). Without it nothing is published. PUBLISH_LAPS (default 6) is the run length the tyre plan is written for.
var PUBLISH_MIN_RUNS = 3, AUTO_TAG = "Auto:", RANKED_LAPS = [4, 6, 8, 10], LETTER_ = { soft: "S", medium: "M", hard: "H" }, PUBLISH_CAP = 10;
function bestBuild_(runs) {   // the planner's own best build (parity-tested with pll_testloop.best_build); the app's release comes from the Release tab, not from here
  var sr = stable_(runs), st = stats_(sr, noiseFloor_(sr)), best = null;
  Object.keys(st).forEach(function (k) { if (st[k].n >= PUBLISH_MIN_RUNS && (best === null || st[k].score < st[best].score)) best = k; });
  return best === null ? null : { key: best, entry: st[best] };
}
function tireText_(key) {
  var p = key.split("|"), c = LETTER_[String(p[10] || "").trim().toLowerCase()] || "";
  if (!c) return "";
  var mode = String(p[18] || "").trim(); if (mode.toLowerCase() === "neutral") mode = "Balanced";
  return mode ? c + "(" + mode + ")" : c;
}
function releaseNote_(st) {   // our own note on a Ranked row (the app writes the same words: pll_release.release_note)
  var avg = st.avg === null || st.avg === undefined ? 0 : st.avg;
  return AUTO_TAG + " release " + st.rel + ", " + (st.runs || 0) + " runs, avg " + (avg < 0 ? "-" : "+") + Math.abs(avg).toFixed(3) + " s/lap vs the other car" + (st.cand ? " (a challenger is being tested)" : "");
}
function publishFields_(key, entry, header, row, laps, runsN, note) {   // {column: text or null}; null clears the cell
  var p = key.split("|"), out = {};
  if (p.length < 16) return out;
  for (var i = 0; i < 10; i++) out[SETUP_COLS[i]] = String(p[i]).trim();
  out["Pits"] = [12, 13, 14, 15].map(function (j) { return String(p[j]).trim() || "1"; }).join("/");
  var fuel = num_(p[11]), have = fuel !== null && fuel > 0, col = laps + " Lap tires" + (have ? "/w fuel" : "");
  if (RANKED_LAPS.indexOf(laps) >= 0) {
    RANKED_LAPS.forEach(function (n) { out[n + " Lap tires"] = null; out[n + " Lap tires/w fuel"] = null; });
    var t = tireText_(key);
    if (have && t) t = t.indexOf("(") >= 0 ? t.replace("(", "/" + t.charAt(0) + "(") : t + "/" + t;
    out[col] = t || null;
  }
  var NC = "Notes, Comments, Future Testing";
  if (header.indexOf(NC) >= 0) {
    var old = String(row[NC] || "").trim(), human = old.split("|").map(function (x) { return x.trim(); }).filter(function (x) { return x && x.indexOf(AUTO_TAG) !== 0; }).join(" | ");
    var nt = note || (AUTO_TAG + " best build of " + entry.n + " runs" + (runsN ? " (of " + runsN + " on this map)" : "") + ", median " + (entry.median >= 0 ? "+" : "") + entry.median.toFixed(3) + "s" + (entry.delta ? " vs the other car" : ""));
    out[NC] = (human ? human + " | " : "") + nt;
  }
  var res = {}; Object.keys(out).forEach(function (k) { if (header.indexOf(k) >= 0) res[k] = out[k]; });
  return res;
}
function feedSetAll_(ss, feed) {   // {mapKey: text} -> the App feed cell of each map's row on the Release tab (only where it changed)
  var sh = ss.getSheetByName(REL_TAB); if (!sh || sh.getLastRow() < 5) return;
  var v = sh.getRange(1, 1, sh.getLastRow(), Math.max(REL_W, sh.getLastColumn())).getValues(), h = relHeadRow_(v); if (h < 0) return;
  var c = relIdx_(v[h])["App feed"]; if (c === undefined) return;
  for (var i = h + 1; i < v.length; i++) { var k = mapKey_(v[i][0]); if (k && feed[k] !== undefined && String(v[i][c]) !== feed[k]) sh.getRange(i + 1, c + 1).setValue(feed[k]); }
}
// The released dry build of every map goes to that map's row on PLLStats' Ranked tab (needs the script property STATS_ID). Only differences are written, at most PUBLISH_CAP maps a call (the next call carries on);
// a row somebody named differently ("Albert Park" for "Albert Park Circuit") only gets its numbers, never its tyre plans or notes. Each map's App feed cell on the Release tab says what happened.
function publishMaps_(ss, titles, errors) {
  var props = PropertiesService.getScriptProperties(), sid = props.getProperty("STATS_ID");
  if (!sid) return [];
  var laps = parseInt(props.getProperty("PUBLISH_LAPS") || "6", 10) || 6, done = [], feed = {}, now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), target;
  var state = releaseState_(ss, REL_TAB), keys = Object.keys(state).filter(function (k) { return /\|dry$/.test(k); });
  var failAll = function (why) { keys.forEach(function (k) { feed[k.replace(/\|dry$/, "")] = "Publish failed: " + why; }); try { feedSetAll_(ss, feed); } catch (e) {} };
  try { target = SpreadsheetApp.openById(sid).getSheetByName("Ranked"); } catch (e) { errors.push("publish: cannot open PLLStats (" + e + ")"); failAll("cannot open PLLStats"); return []; }
  if (!target) { errors.push("publish: PLLStats has no Ranked tab"); failAll("PLLStats has no Ranked tab"); return []; }
  var vals = target.getRange(1, 1, Math.max(target.getLastRow(), 1), Math.max(target.getLastColumn(), 1)).getValues(), header = vals[0].map(function (h) { return String(h).trim(); }), statCols = SETUP_COLS.slice(0, 10).concat(["Pits"]), changed = 0, nextRow = Math.max(target.getLastRow(), 1) + 1;
  keys.forEach(function (k) {
    var st = state[k], mk = k.replace(/\|dry$/, ""), t = st.name, at = -1, alias = false, i;
    for (i = 1; i < vals.length; i++) if (String(vals[i][0]).trim().toLowerCase() === t.trim().toLowerCase()) { at = i; break; }
    if (at < 0) for (i = 1; i < vals.length; i++) if (mapKey_(vals[i][0]) === mk) { at = i; alias = true; break; }
    var row = {}; if (at >= 0) header.forEach(function (h, j) { row[h] = vals[at][j]; });
    var f = publishFields_(st.key, { n: st.runs || 0, median: st.avg || 0, delta: true }, header, row, laps, null, releaseNote_(st));
    if (alias) { var g = {}; Object.keys(f).forEach(function (c) { if (statCols.indexOf(c) >= 0) g[c] = f[c]; }); f = g; }
    var same = at >= 0 && Object.keys(f).every(function (c) { return String(row[c] == null ? "" : row[c]).trim() === String(f[c] == null ? "" : f[c]).trim(); });
    if (same) { feed[mk] = /^Published/.test(st.feed) ? st.feed : "In sync with PLLStats Ranked"; return; }
    if (changed >= PUBLISH_CAP) { feed[mk] = "Waiting to publish"; return; }
    changed++;
    var r = at >= 0 ? at + 1 : nextRow;
    if (at < 0) { ensureRows_(target, r); target.getRange(r, 1).setValue(t); nextRow++; vals.push([t]); }
    Object.keys(f).forEach(function (c) { target.getRange(r, header.indexOf(c) + 1).setValue(f[c] === null ? "" : f[c]); });
    logChange_(ss, "Release published: " + t, "Before: " + header.filter(function (h) { return h in f && String(row[h] == null ? "" : row[h]).trim(); }).map(function (h) { return h + "=" + row[h]; }).join(", ").slice(0, 300) + ". Now: " + st.key.split("|").slice(0, 16).join("|"));
    done.push(t); feed[mk] = "Published to PLLStats Ranked (" + now + " UTC)";
  });
  try { feedSetAll_(ss, feed); } catch (e3) { errors.push("publish: feed column (" + e3 + ")"); }
  try { publishPlaceholders_(ss, target, errors); } catch (e2) { errors.push("publish: placeholders (" + e2 + ")"); }
  return done;
}
function publishPlaceholders_(ss, target, errors) {   // every other known map gets its row too, "not tested yet", so the Ranked tab lists every map and fills in as the plan fills
  var plan = planCounts_(ss), NC = "Notes, Comments, Future Testing", names = knownMaps_(ss, [], plan);   // the Plan's maps and Map intel's (every run adds its map to Map intel)
  if (!names.length) return;
  var vals = target.getRange(1, 1, Math.max(target.getLastRow(), 1), Math.max(target.getLastColumn(), 1)).getValues(), header = vals[0].map(function (h) { return String(h).trim(); }), nc = header.indexOf(NC);
  if (nc < 0) return;
  var have = {}; for (var i = 1; i < vals.length; i++) { var k = mapKey_(vals[i][0]); if (k && !(k in have)) have[k] = i; }
  var stats = header.slice(header.indexOf("Engine") >= 0 ? header.indexOf("Engine") : 2, header.indexOf("Pits") >= 0 ? header.indexOf("Pits") + 1 : 13);
  names.forEach(function (n) {
    var k = mapKey_(n), pc = plan[k], note = AUTO_TAG + " not tested yet" + (pc && pc.done + pc.waiting ? " (" + pc.done + " of " + (pc.done + pc.waiting) + " planned tests done)" : "");
    if (!(k in have)) {
      var r = Math.max(target.getLastRow(), 1) + 1; ensureRows_(target, r);
      target.getRange(r, 1).setValue(n); target.getRange(r, nc + 1).setValue(note); have[k] = r - 1; vals[r - 1] = [];
      logChange_(ss, "Map added to the Ranked tab: " + n, "No build yet; the row fills in when the map has enough runs.");
      return;
    }
    var row = vals[have[k]] || [], old = String(row[nc] || "").trim(), blank = stats.every(function (h) { var j = header.indexOf(h); return j < 0 || String(row[j] == null ? "" : row[j]).trim() === ""; });
    if (!blank || old.indexOf(AUTO_TAG + " not tested yet") < 0) return;   // only a placeholder that is still a placeholder is refreshed; a built row or a human's note stays as it is
    var human = old.split("|").map(function (x) { return x.trim(); }).filter(function (x) { return x && x.indexOf(AUTO_TAG) !== 0; }).join(" | "), want = (human ? human + " | " : "") + note;
    if (want !== old) target.getRange(have[k] + 1, nc + 1).setValue(want);
  });
}

// ---------------------------------------------------------------- Planner (port of pll_testloop.py plan_round): decides the next round and writes it to the Plan tab.
var SETUP_COLS = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"];
var CAL_NEEDED = 6;
// How a round is built (mirror of pll_testloop.py; tests/node_plan_parity.py keeps the two identical)
var BUDGET = 16;       // runs in a round, at most
var REPS = 2;          // runs a challenger gets each time it is planned: a setup is never judged on one lap time
var LEAD_MIN = 3;      // runs a setup needs before it can be the leader (a lucky single run must not take over the repeats)
var MAX_RUNS = 10;     // a challenger that is still close to the leader is followed up until it has this many runs; a setup with this many runs is not picked as a challenger or experiment again
var LEAD_CAP = 16;     // the leader stops being repeated once it has this many runs (alpha.82): more repeats of the same setup tell the ranking nothing new
var FOLLOW = 2, NEIGH = 3, EXPLORE = 2;   // setups per round: promising ones that need more runs, untested one-input changes, bigger experiments
var STABLE_MIN = 8;    // rank on runs from steady weather once there are this many; before that every run counts
var WET_WORDS = ["rain", "heavy", "drizzle", "storm", "wet", "shower"];
function num_(x) { var n = parseFloat(String(x).trim()); return isNaN(n) || String(x).trim() === "" ? null : n; }
function med_(a) { var s = a.slice().sort(function (x, y) { return x - y; }), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }
function sd_(a) { var m = a.reduce(function (x, y) { return x + y; }, 0) / a.length; return Math.sqrt(a.reduce(function (x, y) { return x + (y - m) * (y - m); }, 0) / (a.length - 1)); }
function runsFromSheet_(values) {
  var head = (values[0] || []).map(function (h) { return String(h).trim(); }), col = {};
  head.forEach(function (h, i) { col[h] = i; });
  var get = function (r, n) { return n in col && col[n] < r.length ? String(r[col[n]]).trim() : ""; }, out = [];
  for (var i = 1; i < values.length; i++) {
    var r = values[i];
    if (!r || !get(r, "Run #")) continue;
    if (/^EXP\b/.test(get(r, "Plan ID"))) continue;   // a test with a pit or nitro plan: the sheet's own key does not carry the plan, so the planner leaves it out (the Leaders tab uses the full key)
    var key = get(r, "Setup key");
    if (!key) { var parts = []; for (var j = 1; j <= 16; j++) parts.push(j < r.length ? String(r[j]).trim() : ""); key = parts.join("|"); }
    var med = num_(get(r, "Clean median")), oth = num_(get(r, "Other car avg lap"));
    var dmg = num_(get(r, "Max damage")), con = num_(get(r, "Contacts"));
    out.push({ key: key, median: med, delta: med !== null && oth !== null ? med - oth : null, weather: get(r, "Weather"), changed: get(r, "Weather changed?").toLowerCase() === "yes", round: num_(get(r, "Round")), planId: get(r, "Plan ID"),
      disturbed: (con || 0) > 0 || (dmg || 0) > 0 || get(r, "DNF").toLowerCase() === "yes" });   // contact, damage or a DNF: the lap times say little about the setup
  }
  var cars = {};
  out.forEach(function (o) { var p = o.key.split("|"); if (p.length > 16 && p[16].trim()) cars[p[16].trim()] = (cars[p[16].trim()] || 0) + 1; });
  var dom = null; Object.keys(cars).forEach(function (c) { if (dom === null || cars[c] > cars[dom]) dom = c; });
  if (dom !== null) out.forEach(function (o) { var p = o.key.split("|"); if (p.length > 16 && !p[16].trim()) { p[16] = dom; o.key = p.join("|"); } });   // runs from before the car model was recorded: same car as the rest
  return out;
}
function useDelta_(runs) { var dn = runs.filter(function (r) { return r.delta !== null; }).length; return dn >= Math.max(6, 0.75 * runs.length); }   // rank on the paired delta vs the other car when most runs have one (weather-proof)
function stats_(runs, noise) {
  var by = {}, out = {}, pen = typeof noise === "number" ? noise : 1.0, use = useDelta_(runs), field = use ? "delta" : "median";
  var dirty = {};
  runs.forEach(function (r) { if (r[field] !== null) ((r.disturbed ? dirty : by)[r.key] = (r.disturbed ? dirty : by)[r.key] || []).push(r[field]); });
  Object.keys(dirty).forEach(function (k) { if (!by[k]) by[k] = dirty[k]; });   // a setup with only disturbed runs keeps them
  Object.keys(by).forEach(function (k) {
    var v = by[k], n = v.length, sp = n >= 2 ? sd_(v) : null;
    out[k] = { n: n, median: med_(v), spread: sp, score: med_(v) + (n < 2 ? pen : sp / Math.sqrt(n)), delta: use };
  });
  return out;
}
function noiseFloor_(runs) {   // the larger of the calibration spread and the pooled within-setup spread of the delta (so calm-weather calibration cannot understate the noise)
  var d = runs.filter(function (r) { return r.planId === "CAL" && r.delta !== null; }).map(function (r) { return r.delta; });
  var cal = d.length >= CAL_NEEDED ? sd_(d) : null, by = {};
  runs.forEach(function (r) { if (r.delta !== null) (by[r.key] = by[r.key] || []).push(r.delta); });
  var vars = Object.keys(by).filter(function (k) { return by[k].length >= 3; }).map(function (k) { var x = sd_(by[k]); return x * x; });
  var pooled = vars.length ? Math.sqrt(vars.reduce(function (x, y) { return x + y; }, 0) / vars.length) : null;
  var got = [cal, pooled].filter(function (x) { return x !== null; });
  return got.length ? Math.max.apply(null, got) : null;
}
function isWet_(w) { var s = String(w || "").toLowerCase(); return WET_WORDS.some(function (x) { return s.indexOf(x) >= 0; }); }
// The runs a ranking rests on: weather that did not change during the race and was not wet. One wet or changing race moves a lap by 5 to 12 s and the other car does not move with it (tyres), so a few of them
// make the noise floor so large that no setup can ever be told apart. Until there are STABLE_MIN such runs every run counts.
function stable_(runs) { var s = runs.filter(function (r) { return !r.changed && !isWet_(r.weather); }); return s.length >= STABLE_MIN ? s : runs.slice(); }
function leader_(st) {   // the best score among setups with LEAD_MIN or more runs (a single lucky run does not lead); when none has that many, the best of all
  var keys = Object.keys(st), pool = keys.filter(function (k) { return st[k].n >= LEAD_MIN; }), best = null;
  if (!pool.length) pool = keys;
  pool.forEach(function (k) { if (best === null || st[k].score < st[best].score) best = k; });
  return best;
}
function neighbours_(key, noPit) {   // noPit: a map with no pit lane never changes the start tyre or the fuel
  var p = key.split("|"), out = [], comps = noPit ? [] : ["Soft", "Medium", "Hard"];
  if (p.length < 16 || (p.length > 16 && p.length < 20)) return out;
  comps.forEach(function (c) {
    if (c.toLowerCase() !== p[10].toLowerCase()) { var q = p.slice(); q[10] = p[10] && p[10] === p[10].toLowerCase() ? c.toLowerCase() : c; out.push([q.join("|"), "Tire Compound " + (p[10] || "?") + " to " + c]); }
  });
  var f = noPit ? null : num_(p[11]);
  if (f !== null) [-2, 2].forEach(function (d) { if (f + d > 0) { var q = p.slice(); q[11] = String(f + d); out.push([q.join("|"), "Fuel Laps " + p[11] + " to " + q[11]]); } });
  [[0, 4], [4, 10], [12, 16]].forEach(function (g) {   // car, driver, pit crew: one point from one input to another
    for (var a = g[0]; a < g[1]; a++) for (var b = g[0]; b < g[1]; b++) {
      var x = num_(p[a]), y = num_(p[b]);
      if (a !== b && x !== null && y !== null && x < 10 && y > 1) {
        var q = p.slice(); q[a] = String(x + 1); q[b] = String(y - 1);
        out.push([q.join("|"), SETUP_COLS[a] + " " + x + " to " + (x + 1) + ", " + SETUP_COLS[b] + " " + y + " to " + (y - 1)]);
      }
    }
  });
  if (p.length >= 20) [[17, ["Safe", "Balanced", "Attack", "Auto"], "Strategy"], [18, ["Conserve", "Balanced", "Push", "Auto"], "Pace mode"], [19, ["On", "Off"], "Defend"]].forEach(function (t) {
    t[1].forEach(function (o) { if (o !== p[t[0]]) { var q = p.slice(); q[t[0]] = o; out.push([q.join("|"), t[2] + " " + (p[t[0]] || "?") + " to " + o]); } });
  });
  return out;
}
var NAMES_ = SETUP_COLS.concat(["Car type", "Strategy", "Pace mode", "Defend", "Pit plan", "Nitro plan"]);
function describe_(a, b) {   // what differs between two setup keys, in the Plan tab's words: "Aero 1 to 2, Engine 7 to 6"
  var pa = a.split("|"), pb = b.split("|"), out = [], n = pa.length > 20 || pb.length > 20 ? Math.min(Math.max(pa.length, pb.length), 22) : Math.min(pa.length, pb.length, 20);   // keys with a pit or nitro plan are compared up to the 22nd field
  for (var i = 0; i < n; i++) { var da = String(pa[i] || "").trim(), db = String(pb[i] || "").trim(); if (da !== db) out.push(NAMES_[i] + " " + (da || "?") + " to " + (db || "?")); }
  return out.join(", ");
}
function explore_(key, noPit) {   // bigger steps than one input: two points moved at once inside a group (car, driver, pit crew), or strategy and pace mode both changed
  var p = key.split("|"), out = [];
  if (p.length < 16 || (p.length > 16 && p.length < 20)) return out;
  [[0, 4], [4, 10], [12, 16]].forEach(function (g) {
    for (var a = g[0]; a < g[1]; a++) for (var b = g[0]; b < g[1]; b++) {
      var x = num_(p[a]), y = num_(p[b]);
      if (a !== b && x !== null && y !== null && x <= 8 && y >= 3) { var q = p.slice(); q[a] = String(x + 2); q[b] = String(y - 2); out.push([q.join("|"), describe_(key, q.join("|"))]); }
    }
  });
  if (p.length >= 20) ["Safe", "Balanced", "Attack"].forEach(function (s) { ["Conserve", "Balanced", "Push"].forEach(function (m) { if (s !== p[17] && m !== p[18]) { var q = p.slice(); q[17] = s; q[18] = m; out.push([q.join("|"), describe_(key, q.join("|"))]); } }); });
  return out;
}
function hash_(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619) >>> 0; return h; }   // 32-bit FNV-1a: the same few lines in pll_testloop.py, so both pick the same experiments
var KINDS_ = ["car", "tactic", "tyre", "crew", "driver"];
function kind_(what) {
  var w = what.split(" ")[0];
  if (what.indexOf("Tire Compound") === 0 || what.indexOf("Fuel Laps") === 0) return "tyre";
  if (["Engine", "Handling", "Aero", "Reliability"].indexOf(w) >= 0) return "car";
  if (w === "Strategy" || w === "Defend" || what.indexOf("Pace mode") === 0) return "tactic";
  if (["Tire", "Fuel", "Mechanic", "Composure"].indexOf(w) >= 0) return "crew";
  return "driver";
}
// The next round of tests (port of pll_testloop.plan_round; read its docstring). A "Waiting: weather" row never holds a round up.
function planRound_(runs, planRows, mapName, opts) {
  var noPit = !!(opts && opts.noPit);   // the map has no pit lane
  var rows = planRows.filter(function (r) { return r.some(function (c) { return String(c).trim() !== ""; }); }).filter(function (r) { var m = String(r[6] || "").trim(); return m === "" || m === mapName; });
  var pending = rows.filter(function (r) { var s = String(r[5]).toLowerCase(); return s.indexOf("pending") === 0 || s.indexOf("running") === 0; });
  if (pending.length) return [];
  var rnd = Math.max.apply(null, [0].concat(rows.map(function (r) { return num_(r[0]) || 0; }), runs.map(function (r) { return r.round || 0; }))) + 1;
  var sr = stable_(runs), noise = noiseFloor_(sr), st = stats_(sr, noise), lead = leader_(st);
  var cal = runs.filter(function (r) { return r.planId === "CAL"; }).length;
  if (cal < CAL_NEEDED) {
    var base = lead || (runs.length ? runs[runs.length - 1].key : ""), o = [];
    for (var i = 0; i < CAL_NEEDED - cal; i++) o.push([rnd, "CAL", base || "(your usual setup, the same in both cars)", "none", "Calibration: the same setup in both cars measures the noise floor", "Pending", mapName]);
    return o;
  }
  if (lead === null) return [];
  var ls = st[lead], behind = function (s) { return s.n >= 3 && noise !== null && s.score - ls.score > noise; };
  var nl = ls.n >= LEAD_CAP ? 0 : Math.min(ls.n < 6 ? 3 : ls.n < 12 ? 2 : 1, BUDGET), used = {}; used[lead] = 1;
  var cmpKey = function (x, y) { return x < y ? -1 : x > y ? 1 : 0; };
  var fol = Object.keys(st).filter(function (k) { var s = st[k]; return k !== lead && s.n >= 1 && s.n < MAX_RUNS && !behind(s) && (noise === null || s.score - ls.score <= noise); })
    .map(function (k) { return [st[k].score - ls.score, k]; }).sort(function (x, y) { return x[0] - y[0] || cmpKey(x[1], y[1]); }).slice(0, FOLLOW);
  fol.forEach(function (f) { used[f[1]] = 1; });
  var groupsF = fol.map(function (f) { var k = f[1], d = describe_(lead, k); return [k, d, "Follow-up: " + d + " (" + st[k].n + " run(s) so far, close to the leader)", Math.min(REPS, MAX_RUNS - st[k].n)]; });
  var pool = [];
  neighbours_(lead, noPit).forEach(function (kw) { var s = st[kw[0]]; if (!used[kw[0]] && !(s && (behind(s) || s.n >= MAX_RUNS))) pool.push([s ? s.n : 0, kw[0], kw[1]]); });
  var pri = function (w) { var f = w.split(" ")[0]; return ["Engine", "Handling", "Aero", "Reliability"].indexOf(f) >= 0 ? 0 : /^(Tire|Fuel)/.test(w) ? 1 : ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"].indexOf(f) >= 0 ? 3 : 2; };
  var byKind = {};
  KINDS_.forEach(function (kd) { byKind[kd] = pool.filter(function (c) { return kind_(c[2]) === kd; }).sort(function (x, y) { return x[0] - y[0] || pri(x[2]) - pri(y[2]) || cmpKey(x[2], y[2]); }); });   // least tested first inside a kind
  var shift = (rnd - 1) % KINDS_.length, order = KINDS_.slice(shift).concat(KINDS_.slice(0, shift)), picked = [], oi = 0;   // which kind goes first rotates from round to round
  while (picked.length < NEIGH && KINDS_.some(function (kd) { return byKind[kd].length; })) { var kd0 = order[oi % order.length]; oi++; if (byKind[kd0].length) picked.push(byKind[kd0].shift()); }
  picked.forEach(function (c) { used[c[1]] = 1; });
  var groupsN = picked.map(function (c) { return [c[1], c[2], "Challenger: " + c[2] + (c[0] ? " (" + c[0] + " run(s) so far)" : " (untested)"), REPS]; });
  var ex = [];
  explore_(lead, noPit).forEach(function (kw) { var s = st[kw[0]]; if (!used[kw[0]] && !(s && (behind(s) || s.n >= MAX_RUNS))) ex.push([s ? s.n : 0, hash_(rnd + "|" + kw[0]), kw[0], kw[1]]); });
  ex.sort(function (x, y) { return x[0] - y[0] || x[1] - y[1] || cmpKey(x[2], y[2]) || cmpKey(x[3], y[3]); });
  var groupsE = ex.slice(0, EXPLORE).map(function (e) { return [e[2], e[3], "Experiment: " + e[3] + (e[0] ? " (" + e[0] + " run(s) so far)" : " (untested)"), REPS]; });
  var groups = [[lead, "none (leader)", "Repeat the leader (" + (ls.delta ? "median delta" : "median") + " " + ls.median.toFixed(3) + " s" + (ls.delta ? " vs the other car" : "") + ", " + ls.n + " run(s))", nl]], left = BUDGET - nl;
  for (var j = 0; j < Math.max(groupsF.length, groupsN.length, groupsE.length); j++) [groupsF, groupsN, groupsE].forEach(function (lst) {   // fill the round: follow-up, one-input change, experiment, then the next of each
    if (j < lst.length && left > 0) { var g = lst[j], take = Math.min(g[3], left); if (take > 0) { groups.push([g[0], g[1], g[2], take]); left -= take; } }
  });
  var out = [], n = 0, maxRep = Math.max.apply(null, groups.map(function (g) { return g[3]; }));
  for (var rep = 0; rep < maxRep; rep++) groups.forEach(function (g) {   // one run of each setup, then the next run of each: a drifting track or weather does not land on one setup
    if (rep < g[3]) { n++; out.push([rnd, "R" + rnd + "-" + n, g[0], g[1], g[2], "Pending", mapName]); }
  });
  var seen = {}, have = {}, waiting = {};
  runs.forEach(function (r) { if (r.weather && r.weather !== "unknown") seen[r.weather] = 1; if (r.key === lead && r.weather) have[r.weather] = 1; });
  rows.forEach(function (r) { var s = String(r[5]).toLowerCase(); if (s.indexOf("waiting") === 0) waiting[String(r[2]).trim() + "||" + s.trim()] = 1; });
  Object.keys(seen).sort().forEach(function (w) {
    if (have[w] || waiting[lead + "||waiting: weather " + w.toLowerCase()]) return;
    n++; out.push([rnd, "R" + rnd + "-" + n, lead, "none (leader)", "Run the leader when the weather is " + w, "Waiting: weather " + w, mapName]);
  });
  return out;
}
function planMaps_(ss, titles) {   // plan the next round for the given maps and append it under the Plan tab's table
  var planSh = ss.getSheetByName("Plan"), notes = [], total = 0;
  var nps = noPitSet_(ss);
  titles.forEach(function (t) {
    var ws = ss.getSheetByName(t);
    if (!ws || ws.getLastRow() < 2) return;
    var runs = runsFromSheet_(ws.getRange(1, 1, Math.min(ws.getLastRow(), 2000), 47).getValues());
    var last = planSh.getLastRow(), raw = last >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, last - PLAN_FIRST + 1, 8).getValues() : [];
    var rows = planRound_(runs, raw, t, { noPit: !!nps[mapKey_(t)] }).map(function (r) { return r.length >= 8 ? r : r.concat([""]); });   // column H: the race length a row is planned for (blank = the map's usual one)
    if (!rows.length) return;
    try { rows = rows.concat(coverRows_(ss, runs, rows, t)); } catch (ec) {}
    if (String(planSh.getRange(PLAN_FIRST - 1, 8).getValue()).trim() === "") planSh.getRange(PLAN_FIRST - 1, 8).setValue("Laps");
    planSh.getRange(Math.max(last, PLAN_FIRST - 1) + 1, 1, rows.length, 8).setValues(rows);
    total += rows.length;
  });
  return total;
}

// The runner asks for its next test: the oldest Pending row for the map (planning a round first when there is none). Waiting rows (weather) are skipped.
var CLAIM_MINUTES = 25;   // a claimed test that is not finished by then goes back in the queue
function reconcilePlan_(ss, planSh, rows) {   // safety net: a row ticked Done whose race is in no run tab goes back to Pending; a stale claim is released
  var ids = {}, haveTabs = 0;
  ss.getSheets().forEach(function (w) { if (w.getLastRow() >= 2 && w.getRange(1, 35).getValue() === "Race ID") { haveTabs++; w.getRange(2, 35, w.getLastRow() - 1, 1).getValues().forEach(function (r) { if (r[0] !== "") ids[String(r[0]).trim()] = 1; }); } });
  var changed = 0, now = new Date().getTime();
  rows.forEach(function (r, i) {
    var st = String(r[5] || ""), m = /^Done\s*\(?([^()]+?)\)?$/.exec(st.trim());   // "Done (id)" is what is written; "Done id" is read the same way, never with the brackets inside the id
    if (m && haveTabs && !ids[m[1]]) { r[5] = idleStatus_(r); planSh.getRange(PLAN_FIRST + i, 6).setValue(r[5]); changed++; return; }
    var c = /^Running since (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)/.exec(st.trim());
    if (c && now - Date.UTC(+c[1], +c[2] - 1, +c[3], +c[4], +c[5]) > CLAIM_MINUTES * 60000) { r[5] = idleStatus_(r); planSh.getRange(PLAN_FIRST + i, 6).setValue(r[5]); changed++; }
  });
  return changed;
}
function whoOf_(x) { return String(x || "runner").replace(/[^A-Za-z0-9 _.\-]/g, "").slice(0, 30) || "runner"; }
// A runner asks for its next test only after it finished or dropped the last one, so a test it still holds on that map is dead: give it back. Claims of other runners are never touched.
function releaseClaims_(planSh, who, map) {
  var last = planSh.getLastRow(); if (last < PLAN_FIRST) return 0;
  var rows = readPlan_(planSh), n = 0, tail = " UTC by " + who;
  rows.forEach(function (r, i) {
    var st = String(r[5] || "").trim(), pm = String(r[6] || "").trim();
    if (st.indexOf("Running since ") !== 0 || st.slice(-tail.length) !== tail) return;
    if (pm && map && pm.toLowerCase() !== String(map).toLowerCase() && mapKey_(pm) !== mapKey_(map)) return;
    planSh.getRange(PLAN_FIRST + i, 6).setValue(idleStatus_(r)); n++;
  });
  return n;
}
function releaseAction_(b) {
  var planSh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName("Plan");
  if (!planSh) return { ok: false, error: "no Plan tab" };
  return { ok: true, released: b.dry ? 0 : releaseClaims_(planSh, whoOf_(b.who), String(b.map || "").trim()) };
}
// Points a setup key gives the room to spend (stats start at 1): 0 means every stat is 1 and the lobby would show no buttons; null = not a usable key.
// A map with no pit lane (its track data has no pit fields and no run on it ever recorded a pit crew): the game gives no pit crew, start tyre or fuel plan there, so a setup key leaves fields 11 to 16 blank, tests never change them and a race of any length runs without a pit crew.
function noPitSet_(ss) {   // { mapKey: true } for every such map
  var out = {}, intel = ss.getSheetByName("Map intel");
  if (!intel || intel.getLastRow() < 2) return out;
  intel.getRange(2, 1, intel.getLastRow() - 1, 11).getValues().forEach(function (r) {
    var td = String(r[10] || ""), name = String(r[0] || "").trim();
    if (!name || td.indexOf('"startIdx"') < 0 || td.indexOf('"pit.') >= 0) return;   // no track data yet (unknown, treated as having a pit lane) or a pit lane is there
    var ws = ss.getSheetByName(mapTabName_(name)), crewSeen = false;
    if (ws && ws.getLastRow() >= 2) ws.getRange(2, 14, Math.min(ws.getLastRow() - 1, 2000), 4).getValues().forEach(function (v) { if (v.some(function (c) { return String(c).trim() !== ""; })) crewSeen = true; });
    if (!crewSeen) out[mapKey_(name)] = true;
  });
  return out;
}
function editDist_(a, b) {
  var prev = [], i, j;
  for (j = 0; j <= b.length; j++) prev.push(j);
  for (i = 1; i <= a.length; i++) { var cur = [i]; for (j = 1; j <= b.length; j++) cur.push(Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1))); prev = cur; }
  return prev[b.length];
}
// A map name one or two letters away from a map the workbook knows is a typo in the runner's Map setting: nothing is queued for it. "" when the name is known, or is not close to any known map (a genuinely new map).
function nearMap_(ss, map) {
  var k = mapKey_(map); if (k.length < 6) return "";
  var limit = k.length >= 9 ? 2 : 1, best = "", bd = limit + 1;
  knownMaps_(ss, [], planCounts_(ss)).forEach(function (name) {
    var kk = mapKey_(name); if (kk === k) { bd = -1; return; }
    var d = editDist_(k, kk); if (bd >= 0 && d < bd) { bd = d; best = name; }
  });
  return bd < 0 ? "" : best;
}
function noCrew_(p) { return p.slice(12, 16).every(function (v) { return String(v).trim() === ""; }); }
function crewTxt_(c) { return c.every(function (v) { return String(v).trim() === ""; }) ? "No pit crew" : c.join(" / "); }
var BADKEY_ = "Skipped: not a usable setup key";
function unrunnable_(r) {   // a plan row (not a request, not a "(your usual setup)" placeholder) whose key no runner can set up; a key with no pit crew is fine (a four-lap race, or a map with no pit lane)
  var k = String(r[2] || "").trim();
  return k.charAt(0) !== "(" && String(r[1] || "").indexOf("REQ-") !== 0 && keyPoints_(k, true) === null;
}
function keyPoints_(key, noPit) {   // noPit: a key with no pit crew at all is usable (car and driver points only)
  var p = String(key || "").split("|"); if (p.length < 16) return null;
  var nc = !!noPit && noCrew_(p), car = p.slice(0, 4), drv = p.slice(4, 10), crew = nc ? [] : p.slice(12, 16), all = car.concat(drv, crew), bad = false, s = function (a) { return a.reduce(function (x, y) { return x + Number(y); }, 0); };
  all.forEach(function (v) { var n = parseInt(String(v).trim(), 10); if (isNaN(n) || n < 1 || n > 10) bad = true; });
  return bad ? null : (s(car) - 4) + (s(drv) - 6) + (nc ? 0 : s(crew) - 4);
}
// The standard setup points a test room gives: car / driver / pit crew. The runner sends its own (Settings); a plan row is fitted to them so the room has exactly enough points for the setup.
var STD_POINTS = [12, 18, 8];
function pointsOf_(x) { var m = /^\s*(\d+)\s*\/\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(String(x || "")); return m ? [+m[1], +m[2], +m[3]] : STD_POINTS.slice(); }
// Each group: the key field it starts at, the order extra points are added in (Handling, Engine, Aero, Reliability / Pace, Nerve, Control, Focus, Racecraft, Intellect / Tyre gun, Fuel rig, Mechanics, Calm; points are taken away in the reverse order), and the standard build used when a group has no points at all.
var FIT_GROUPS = [{ from: 0, n: 4, order: [1, 0, 2, 3], std: [7, 7, 1, 1] }, { from: 4, n: 6, order: [0, 5, 2, 1, 3, 4], std: [10, 1, 1, 1, 1, 10] }, { from: 12, n: 4, order: [0, 1, 2, 3], std: [6, 4, 1, 1] }];
// Fits a setup key to the points the room gives. A group with the right number of points is left alone; an all-ones group becomes the standard build; otherwise points are added (each stat up to 10) or taken away (down to 1) in the order above. Fields after the 16th (chassis, tactics) are kept as they are.
function fitKey_(key, pts, noPit) {
  var p = String(key || "").split("|"), changed = false;
  if (keyPoints_(key, noPit) === null) return { key: String(key || ""), changed: false };
  var nc = !!noPit && noCrew_(p);   // a map with no pit lane: the pit crew group is left blank
  FIT_GROUPS.forEach(function (g, gi) {
    if (gi === 2 && nc) return;
    var v = [], base = 0, i;
    for (i = 0; i < g.n; i++) { v.push(parseInt(p[g.from + i], 10)); base += v[i]; }
    var have = base - g.n, want = pts[gi], sum = function (a) { return a.reduce(function (x, y) { return x + y; }, 0); };
    if (have === want) return;
    if (have === 0 && sum(g.std) - g.n === want) v = g.std.slice();
    else if (have < want) { var need = want - have; g.order.forEach(function (o) { var add = Math.min(10 - v[o], need); v[o] += add; need -= add; }); }
    else { var excess = have - want; g.order.slice().reverse().forEach(function (o) { var take = Math.min(v[o] - 1, excess); v[o] -= take; excess -= take; }); }
    for (i = 0; i < g.n; i++) if (String(v[i]) !== String(p[g.from + i]).trim()) { p[g.from + i] = String(v[i]); changed = true; }
  });
  return { key: p.join("|"), changed: changed };
}
// Why nothing is free for a map: who holds the open tests, how many wait for weather, whether every row is simply done.
function noneReason_(rows, map) {
  var mine = rows.filter(function (r) { return String(r[6] || "").trim().toLowerCase() === map.toLowerCase(); }), by = {}, running = 0, waiting = 0;
  mine.forEach(function (r) {
    var st = String(r[5] || "").trim(), m = /^Running since .* UTC by (.+)$/.exec(st);
    if (m) { running++; by[m[1]] = (by[m[1]] || 0) + 1; } else if (st.toLowerCase().indexOf("waiting") === 0) waiting++;
  });
  var who = Object.keys(by).map(function (k) { return k + " (" + by[k] + ")"; }).join(", "), out = [];
  if (running) out.push(running + " claimed by " + who + ": a claim frees itself after " + CLAIM_MINUTES + " minutes, or when that runner stops or asks again");
  if (waiting) out.push(waiting + " waiting for their weather");
  return "no test for " + map + " is free" + (out.length ? ": " + out.join("; ") : ": every row in the plan is done, and the next round could not be planned yet (it is planned from the finished runs)");
}
// ---------------------------------------------------------------- Weather, requests and the "what is #1" views (alpha.73)
// A plan row can need a weather: column I of the Plan tab holds dry / rain / heavy (blank or "any" = no need), and the old "Waiting: weather X" status says the same for rows made before column I existed.
// A row that needs weather is shown as "Waiting: weather X", so it never holds a round up, and it is handed out only when the runner is looking at a lobby whose forecast fits. In every other case the runner gets a test that needs no weather, so weather alone never stops it.
function wxWord_(w) { var s = String(w || "").trim().toLowerCase(); return /heavy|storm/.test(s) ? "heavy" : isWet_(s) ? "rain" : "dry"; }
function gateOf_(r) {   // the weather a plan row needs: "" (none), "dry", "rain" or "heavy"
  var g = String(r[8] || "").trim().toLowerCase();
  if (g === "wet") g = "rain";
  if (g === "any") return "";
  if (g) return g;
  var m = /^waiting: weather (.+)$/.exec(String(r[5] || "").trim().toLowerCase());
  return m ? wxWord_(m[1]) : "";
}
function idleStatus_(r) { var g = gateOf_(r); return g ? "Waiting: weather " + g : "Pending"; }   // what an unclaimed row is called: a row that needs weather goes back to waiting for it, never to plain Pending
function wxCtx_(b) { return { lobby: b.lobby === true, state: String(b.weather || "").toLowerCase(), on: b.wxOn === null || b.wxOn === undefined ? null : !!b.wxOn }; }
function gateFits_(gate, ctx) {   // the same rule as the recorder's wxMatches: an ask made away from a lobby (no forecast seen) fits only a test that needs no weather
  if (!gate) return true;
  if (!ctx.lobby) return false;
  if (gate === "dry") return ctx.on === false || ctx.state === "dry";
  if (gate === "rain") return ctx.state === "rain" || ctx.state === "heavy";
  if (gate === "heavy") return ctx.state === "heavy";
  return false;
}
function gateFitsRace_(gate, weather) {   // does a finished race's own weather word fit what the row needed? (a race with no readable weather fits anything)
  var w = String(weather || "").trim().toLowerCase();
  if (!gate || !w || w === "unknown") return true;
  if (gate === "dry") return !isWet_(w);
  if (gate === "rain") return isWet_(w);
  if (gate === "heavy") return /heavy|storm/.test(w);
  return true;
}
function ensurePlanCols_(planSh) {   // column I (weather) on the Plan tab
  try { if (planSh.getMaxColumns() < 9) planSh.insertColumnsAfter(planSh.getMaxColumns(), 9 - planSh.getMaxColumns()); } catch (e) {}
  try { if (String(planSh.getRange(PLAN_FIRST - 1, 9).getValue()).trim() === "") planSh.getRange(PLAN_FIRST - 1, 9).setValue("Weather"); } catch (e2) {}
}
function readPlan_(planSh) { ensurePlanCols_(planSh); var l = planSh.getLastRow(); return l >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, l - PLAN_FIRST + 1, 9).getValues() : []; }
function stopped_(planSh) {   // the remote stop switch: Plan!B4
  var sw = planSh.getRange(4, 2).getValue();
  if (String(planSh.getRange(4, 1).getValue()).trim() === "") { planSh.getRange(4, 1, 1, 3).setValues([["Runner switch", "ON", "Type STOP here to make every runner stop at its next test. ON lets them run."]]); sw = "ON"; }
  return /^(stop|off|pause|paused)$/i.test(String(sw).trim()) ? String(sw).trim() : "";
}
function usualLaps_(ss, map) {
  var intel = ss.getSheetByName("Map intel"), usual = 0;
  if (intel && intel.getLastRow() >= 2) intel.getRange(2, 1, intel.getLastRow() - 1, 4).getValues().forEach(function (r) { if (String(r[0]).trim().toLowerCase() === map.toLowerCase()) usual = Number(r[3]) || 0; });
  return usual;
}
// The plan row to hand out. Three groups, oldest first inside each: requests, then rows that need a weather that this forecast has (backfill and old Waiting rows), then ordinary Pending rows.
// o.roomLaps: a test for the race length of the room the runner sits in goes first (the room is not rebuilt for nothing); o.lapsOnly: only that race length; o.only: an id prefix ("REQ-").
function pickRow_(rows, map, ctx, o) {
  o = o || {};
  var mk = mapKey_(map), groups = [[], [], []];
  rows.forEach(function (r, i) {
    var pm = String(r[6] || "").trim(), st = String(r[5] || "").trim().toLowerCase(), id = String(r[1] || "");
    if (!(pm === "" || pm.toLowerCase() === map.toLowerCase() || mapKey_(pm) === mk)) return;
    if (!(st.indexOf("pending") === 0 || st.indexOf("waiting") === 0)) return;
    if (o.only && id.indexOf(o.only) !== 0) return;
    var gate = gateOf_(r);
    if (st.indexOf("waiting") === 0 && !gate) return;   // an old Waiting row with no readable weather is left alone
    if (!gateFits_(gate, ctx)) return;
    if (o.lapsOnly && (num_(r[7]) || o.usual || 0) !== o.lapsOnly) return;
    groups[id.indexOf("REQ-") === 0 ? 0 : gate ? 1 : 2].push({ row: PLAN_FIRST + i, r: r, gate: gate });
  });
  for (var g = 0; g < 3; g++) {
    if (!groups[g].length) continue;
    if (o.roomLaps) { var same = groups[g].filter(function (h) { return (num_(h.r[7]) || o.usual || 0) === o.roomLaps; })[0]; if (same) return same; }
    return groups[g][0];
  }
  return null;
}
function claimRow_(planSh, hit, who) {   // "Running since ..." on the row; a row that needs weather keeps its need in column I, so giving it back puts it back to waiting
  planSh.getRange(hit.row, 6).setValue("Running since " + Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm") + " UTC by " + who);
  if (hit.gate && String(hit.r[8] || "").trim() === "") planSh.getRange(hit.row, 9).setValue(hit.gate);
}

// ---- the Requests tab: ask the macro for specific tests. Each row is expanded into Plan rows (REQ-<no>-<n>) that go out before the planned rounds.
var REQ_TAB = "Requests", REQ_FIRST = 6, REQ_COLS = 10;
var REQ_FIELDS = { engine: 0, handling: 1, aero: 2, reliability: 3, pace: 4, focus: 5, control: 6, racecraft: 7, craft: 7, intellect: 8, intel: 8, nerve: 9, tyre: 10, tire: 10, compound: 10, fuel: 11, fuellaps: 11,
  tyregun: 12, tiregun: 12, fuelrig: 13, mechanics: 14, mechanic: 14, calm: 15, composure: 15, chassis: 16, strategy: 17, pacemode: 18, defend: 19, pit: 20, nitro: 21 };
function ensureRequestsTab_(ss) {
  var sh = ss.getSheetByName(REQ_TAB);
  if (sh) return sh;
  sh = ss.insertSheet(REQ_TAB);
  var notes = [["Ask the macro for specific tests. One row = one test, run Repeats times. These go before the planned rounds, and a runner that is already running picks them up at its next test."],
    ["Changes: field=value pairs separated by ;   for example  engine=+1; aero=-1    or    tyre=inter; pit=auto:80:hard; nitro=longest    or    pace=9; nerve=10.   A plain number sets the value, +n or -n moves it. Car, driver and pit crew points must still add up to the room's points, so move a point, do not add one."],
    ["Fields: engine handling aero reliability | pace focus control craft intel nerve | tyregun fuelrig mechanic calm | tyre (soft medium hard inter wet) fuel (laps, or auto) | chassis strategy (safe balanced attack) pacemode (conserve balanced push) defend (on off) | pit nitro."],
    ["pit: off | auto[:limit][:compound][:follow] | lap:N[:compound][:follow] | follow   (auto stops when the stop saves lap time over the worn tyres or a dry tank, with no limit given; follow swaps to inter or wet when rain comes).   nitro: off | longest | second | third | all | late | at:NN (fire at NN % of the lap on three laps spread over the race: a sweep round the track, for example nitro=at:20).   strategy and pace may be auto (the runner decides during the race).   Weather needed: leave blank for no need (rain is assumed for inter, wet and follow). Status: type Cancel to drop what is left of a request."]];
  var head = ["Map", "Changes", "Base setup key (blank = the map's current #1)", "Race laps (blank = the map's usual)", "Weather needed (any / dry / rain / heavy)", "Repeats (1 to 50, default 5)", "Status", "Progress", "Setup key that will be run", "Request #"];
  try { ensureRows_(sh, 60); } catch (e0) {}
  try { if (sh.getMaxColumns() < REQ_COLS) sh.insertColumnsAfter(sh.getMaxColumns(), REQ_COLS - sh.getMaxColumns()); } catch (e1) {}
  sh.getRange(1, 1, 4, 1).setValues(notes);
  sh.getRange(REQ_FIRST - 1, 1, 1, head.length).setValues([head]);
  try { sh.setFrozenRows(REQ_FIRST - 1); } catch (e) {}
  houseHead_(sh, REQ_FIRST - 1, head.length); houseTab_(sh, "input");
  return sh;
}
function reqValue_(idx, raw, cur) {   // one value of one field: {v} or {err}
  var t = String(raw).trim(), low = t.toLowerCase();
  if (idx <= 9 || (idx >= 12 && idx <= 15)) {
    var m = /^([+-]?)(\d+)$/.exec(t); if (!m) return { err: "needs a number (or +n / -n)" };
    var n = parseInt(m[2], 10), c = num_(cur);
    if (m[1]) { if (c === null) return { err: "has no value to move" }; n = c + (m[1] === "-" ? -n : n); }
    if (n < 1 || n > 10) return { err: "would end at " + n + " (it is 1 to 10)" };
    return { v: String(n) };
  }
  if (idx === 10) {
    var c2 = { soft: "Soft", medium: "Medium", med: "Medium", hard: "Hard", inter: "Inter", intermediate: "Inter", wet: "Wet" }[low];
    if (!c2) return { err: "is not soft, medium, hard, inter or wet" };
    return { v: String(cur || "") && String(cur) === String(cur).toLowerCase() ? c2.toLowerCase() : c2 };
  }
  if (idx === 11) { if (low === "" || low === "auto") return { v: "" }; var f = /^\d+$/.test(t) ? parseInt(t, 10) : -1; return f >= 1 && f <= 50 ? { v: String(f) } : { err: "is not 1 to 50 or auto" }; }
  if (idx === 16) return /^[A-Za-z0-9 _.\-]{1,24}$/.test(t) ? { v: t } : { err: "is not a car name" };
  if (idx === 17) { var s1 = { safe: "Safe", balanced: "Balanced", attack: "Attack", auto: "Auto" }[low]; return s1 ? { v: s1 } : { err: "is not safe, balanced, attack or auto" }; }
  if (idx === 18) { var s2 = { conserve: "Conserve", balanced: "Balanced", neutral: "Balanced", push: "Push", auto: "Auto" }[low]; return s2 ? { v: s2 } : { err: "is not conserve, balanced, push or auto" }; }
  if (idx === 19) { var s3 = { on: "On", off: "Off" }[low]; return s3 ? { v: s3 } : { err: "is not on or off" }; }
  if (idx === 20) return low === "" || validPit_(low) ? { v: low } : { err: "is not a pit plan (off, auto[:limit][:compound][:follow], lap:N[:compound][:follow] or follow)" };
  if (idx === 21) return low === "" || ["off", "longest", "second", "third", "all", "late"].indexOf(low) >= 0 || /^at:\d{1,2}$/.test(low) ? { v: low } : { err: "is not off, longest, second, third, all, late or at:0 to at:99" };
  return { err: "is not a field" };
}
function validPit_(t) {
  var p = t.split(":"), mode = p[0], num = false;
  if (mode === "off") return p.length === 1;
  if (["auto", "lap", "follow"].indexOf(mode) < 0) return false;
  for (var i = 1; i < p.length; i++) {
    var q = p[i];
    if (/^\d+$/.test(q)) { num = true; continue; }
    if (["soft", "medium", "hard", "inter", "wet", "same", "auto", "follow"].indexOf(q) < 0) return false;
  }
  return mode !== "lap" || num;
}
function applyChanges_(base, text) {
  var p = String(base).split("|"); while (p.length < 22) p.push("");
  var parts = String(text || "").split(/[;\n]+/).map(function (x) { return x.trim(); }).filter(String);
  for (var i = 0; i < parts.length; i++) {
    var s = parts[i], eq = s.indexOf("=");
    if (eq < 1) return { err: "\"" + s + "\" is not field=value" };
    var name = s.slice(0, eq).trim().toLowerCase().replace(/[^a-z]/g, ""), idx = REQ_FIELDS[name];
    if (idx === undefined) return { err: "unknown field \"" + s.slice(0, eq).trim() + "\"" };
    var v = reqValue_(idx, s.slice(eq + 1), p[idx]);
    if (v.err) return { err: name + " " + v.err };
    p[idx] = v.v;
  }
  while (p.length > 20 && !String(p[p.length - 1]).trim()) p.pop();
  return { key: p.join("|") };
}
function pointsErr_(key, pts, noPit) {
  var p = key.split("|"), errs = [], nc = !!noPit && noCrew_(p);
  [[0, 4, "car"], [4, 10, "driver"], [12, 16, "pit crew"]].forEach(function (x, i) { if (i === 2 && nc) return; var s = 0; for (var k = x[0]; k < x[1]; k++) s += parseInt(p[k], 10) - 1; if (s !== pts[i]) errs.push(x[2] + " points " + s + " (the room gives " + pts[i] + ")"); });
  return errs.length ? errs.join("; ") + ". Move a point instead of adding one (for example engine=+1; aero=-1)" : "";
}
function reqGateOf_(text, key, typed) {   // the weather a request needs: what was typed, else rain when it uses rain tyres or a rain-following pit plan
  var t = String(typed || "").trim().toLowerCase();
  if (t === "" ) { var p = key.split("|"); return /^(inter|wet)$/i.test(String(p[10] || "").trim()) || /inter|wet|follow/.test(String(p[20] || "").toLowerCase()) ? "rain" : ""; }
  if (t === "any") return "";
  if (t === "wet") return "rain";
  return ["dry", "rain", "heavy"].indexOf(t) >= 0 ? t : null;
}
function nextReqNo_() { var props = PropertiesService.getScriptProperties(), n = (Number(props.getProperty("REQ_SEQ")) || 0) + 1; props.setProperty("REQ_SEQ", String(n)); return String(n); }
function expandRequests_(ss, planSh, b) {   // rows typed into the Requests tab become Plan rows; progress and cancelling are kept up to date. A broken row only gets an Error status.
  var sh = ensureRequestsTab_(ss), last = sh.getLastRow();
  if (last < REQ_FIRST) return 0;
  var rows = sh.getRange(REQ_FIRST, 1, last - REQ_FIRST + 1, REQ_COLS).getValues(), pts = pointsOf_(b && b.points), plan = readPlan_(planSh), made = 0, facts = null;
  var counts = function (no) { var pre = "REQ-" + no + "-", c = { n: 0, done: 0, run: 0 }; plan.forEach(function (r) { if (String(r[1]).indexOf(pre) !== 0) return; var s = String(r[5]).toLowerCase(); if (s.indexOf("superseded") === 0) return; c.n++; if (s.indexOf("done") === 0) c.done++; else if (s.indexOf("running") === 0) c.run++; }); return c; };
  rows.forEach(function (r, i) {
    var at = REQ_FIRST + i, st = String(r[6] || "").trim(), sl = st.toLowerCase(), no = String(r[9] || "").trim();
    if (!String(r[0]).trim() && !String(r[1]).trim() && !String(r[2]).trim()) return;
    if (sl.indexOf("cancel") === 0 && sl !== "cancelled") {   // typed Cancel: what is not claimed yet is dropped
      plan.forEach(function (pr, pi) { if (no && String(pr[1]).indexOf("REQ-" + no + "-") === 0 && /^(pending|waiting)/i.test(String(pr[5]).trim())) { pr[5] = "Superseded (request cancelled)"; planSh.getRange(PLAN_FIRST + pi, 6).setValue(pr[5]); } });
      sh.getRange(at, 7).setValue("Cancelled"); return;
    }
    if (sl === "cancelled") return;
    if (no && (sl === "queued" || sl === "running" || sl === "done")) {   // keep the progress current
      var c = counts(no), now = c.n && c.done === c.n ? "Done" : c.run ? "Running" : "Queued", prog = c.done + "/" + c.n + " done";
      if (now !== st || String(r[7]) !== prog) sh.getRange(at, 7, 1, 2).setValues([[now, prog]]);
      return;
    }
    if (st !== "" && sl !== "new" && sl.indexOf("error") !== 0) return;   // anything else a person wrote in Status is left alone
    var fail = function (why) { var msg = "Error: " + why; if (st !== msg) sh.getRange(at, 7).setValue(msg); };
    var map = String(r[0]).trim(), known = knownMaps_(ss, [], planCounts_(ss)).filter(function (m) { return mapKey_(m) === mapKey_(map); })[0];
    if (!map) return fail("the Map is blank");
    map = known || map;
    var base = String(r[2]).trim(), gateTyped = String(r[4]).trim();
    if (!base) {   // the map's current #1 (on a wet race when the request needs rain)
      if (!facts) facts = readFacts_(ss).rows;
      var fs = facts.filter(function (f) { return mapKey_(f.map) === mapKey_(map); }), wantWet = /rain|heavy|wet/i.test(gateTyped) || /inter|wet|follow/i.test(String(r[1])), rk = rankClass_(fs, wantWet ? "wet" : "dry");
      if (!rk.length) rk = rankClass_(fs, wantWet ? "dry" : "wet");
      base = rk.length ? rk[0].key : String((b && b.startKey) || "");
      if (!base) return fail("no base setup: this map has no #1 yet, type a setup key in the third column");
    }
    if (keyPoints_(base, noPitSet_(ss)[mapKey_(map)]) === null) return fail("the base setup key is not usable (16 or more fields, every stat 1 to 10)");
    var ch = applyChanges_(base, r[1]);
    if (ch.err) return fail(ch.err);
    var pe = pointsErr_(ch.key, pts, noPitSet_(ss)[mapKey_(map)]); if (pe) return fail(pe);
    var gate = reqGateOf_(r[1], ch.key, gateTyped);
    if (gate === null) return fail("Weather needed is not any, dry, rain or heavy");
    var reps = String(r[5]).trim() === "" ? 5 : parseInt(r[5], 10);
    if (!(reps >= 1 && reps <= 50)) return fail("Repeats is 1 to 50");
    var laps = String(r[3]).trim() === "" ? "" : parseInt(r[3], 10);
    if (laps !== "" && !(laps >= 1 && laps <= 50)) return fail("Race laps is 1 to 50");
    if (!no) no = nextReqNo_();
    var out = [], status = gate ? "Waiting: weather " + gate : "Pending", why = "Request: " + (String(r[1]).trim() || "the base setup") + (gate ? " (needs " + gate + ")" : "");
    for (var k = 1; k <= reps; k++) out.push(["", "REQ-" + no + "-" + k, ch.key, describe_(base, ch.key) || "none (base)", why, status, map, laps, gate]);
    var from = Math.max(planSh.getLastRow(), PLAN_FIRST - 1) + 1;
    ensureRows_(planSh, from + out.length + 5);
    planSh.getRange(from, 1, out.length, 9).setValues(out);
    out.forEach(function (o) { plan.push(o); });
    sh.getRange(at, 7, 1, 4).setValues([["Queued", "0/" + reps + " done", ch.key, no]]);
    made += out.length;
  });
  return made;
}
function requestAction_(b) {   // the runner (campaign mode) asks only for requests; nothing is planned and nothing else is handed out
  var ss = SpreadsheetApp.getActiveSpreadsheet(), planSh = ss.getSheetByName("Plan"), map = String(b.map || "").trim(), who = whoOf_(b.who);
  if (!planSh || !map) return { ok: true, none: true };
  if (stopped_(planSh)) return { ok: true, none: true };
  if (!b.dry) { try { releaseClaims_(planSh, who, map); } catch (e0) {} try { reconcilePlan_(ss, planSh, readPlan_(planSh)); } catch (e1) {} }
  try { expandRequests_(ss, planSh, b); } catch (e2) {}
  var hit = pickRow_(readPlan_(planSh), map, wxCtx_(b), { only: "REQ-", usual: usualLaps_(ss, map) });
  if (!hit) return { ok: true, none: true };
  if (!b.dry) claimRow_(planSh, hit, who);
  return { ok: true, request: true, item: { round: hit.r[0], planId: String(hit.r[1]), key: String(hit.r[2]).trim(), why: String(hit.r[4]), map: map }, laps: num_(hit.r[7]) || usualLaps_(ss, map) || "", weather: hit.gate };
}
function recheckItem_(b, ss, planSh, map, who) {   // the runner is in a lobby and has read its forecast: it keeps the test it holds, or swaps it for a request or a test that needs this weather
  var rows = readPlan_(planSh), ctx = wxCtx_(b), cur = String(b.current || ""), usual = usualLaps_(ss, map), roomLaps = Number(b.roomLaps) || 0, tail = " UTC by " + who, held = -1;
  rows.forEach(function (r, i) { var st = String(r[5] || "").trim(); if (String(r[1]) === cur && st.indexOf("Running since ") === 0 && st.slice(-tail.length) === tail) held = i; });
  var hit = pickRow_(rows, map, ctx, { usual: usual, lapsOnly: roomLaps, roomLaps: roomLaps });
  if (!hit || (!hit.gate && String(hit.r[1]).indexOf("REQ-") !== 0)) return { ok: true, same: true };   // an ordinary test is never better than the one already held
  if (held >= 0) {
    var hr = rows[held], hg = gateOf_(hr), hreq = cur.indexOf("REQ-") === 0;
    if (hit.row === PLAN_FIRST + held) return { ok: true, same: true };
    if (hreq && String(hit.r[1]).indexOf("REQ-") !== 0) return { ok: true, same: true };
    if (hg && gateFits_(hg, ctx) && String(hit.r[1]).indexOf("REQ-") !== 0) return { ok: true, same: true };   // the held test already wants this weather
  }
  if (!b.dry) { if (held >= 0) planSh.getRange(PLAN_FIRST + held, 6).setValue(idleStatus_(rows[held])); claimRow_(planSh, hit, who); }
  return { ok: true, swapped: true, item: { round: hit.r[0], planId: String(hit.r[1]), key: String(hit.r[2]).trim(), why: String(hit.r[4]), map: map }, laps: num_(hit.r[7]) || usual || "", weather: hit.gate };
}
function nextItem_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), planSh = ss.getSheetByName("Plan"), map = String(b.map || "").trim(), who = whoOf_(b.who);
  if (!planSh || !map) return { ok: false, error: "no Plan tab or no map" };
  var sw = stopped_(planSh);   // the remote stop switch: type STOP in Plan!B4 and every runner stops at its next ask
  if (sw) return { ok: true, none: true, reason: "the Runner switch on the Plan tab (B4) is set to " + sw };
  if (b.recheck) return recheckItem_(b, ss, planSh, map, who);
  var skipRows = {};   // plan rows this ask found unrunnable
  var read = function () { var rows = readPlan_(planSh); rows.forEach(function (r, i) { if (skipRows[PLAN_FIRST + i]) r[5] = BADKEY_; }); return rows; };
  var freed = 0; if (!b.dry) { try { freed = releaseClaims_(planSh, who, map); } catch (e00) {} }
  var reconciled = 0; try { reconciled = reconcilePlan_(ss, planSh, read()); } catch (e0) {}
  try { expandRequests_(ss, planSh, b); } catch (e01) {}   // requests typed since the last ask
  var usual = usualLaps_(ss, map), ctx = wxCtx_(b), NP = !!noPitSet_(ss)[mapKey_(map)];   // NP: the map has no pit lane (no pit crew to set up, no tyre or fuel plan)
  var roomLaps = Number(b.roomLaps) || 0;   // the race length of the room the runner is sitting in: a test for that length goes first, so the room is not rebuilt for nothing
  var find = function (rows) { return pickRow_(rows, map, ctx, { roomLaps: roomLaps, usual: usual }); };
  var pick = function () {   // the next free row whose setup key can be run: one with a stat outside 1 to 10 or fewer than 16 fields would stop every runner on this map, so it is marked and the next row is taken
    var h = find(read()), n = 0;
    while (h && n++ < 40 && unrunnable_(h.r)) { skipRows[h.row] = true; if (!b.dry) planSh.getRange(h.row, 6).setValue(BADKEY_); h = find(read()); }
    return h;
  };
  var hit = pick();
  if (!hit) { try { planMaps_(ss, [mapTabName_(map)]); } catch (e) {} hit = pick(); }
  if (!hit) {   // the map has rows but none is free: say who holds them. A brand-new map has no runs to plan from: start with calibration on the key the runner was given
    var cur = read().filter(function (r) { return String(r[6] || "").trim().toLowerCase() === map.toLowerCase(); });
    if (cur.length) {
      var running = cur.some(function (r) { return /^Running since /.test(String(r[5] || "").trim()); }), waits = cur.some(function (r) { return /^waiting/i.test(String(r[5] || "").trim()); });
      return { ok: true, none: true, retry: running || waits, weather: waits && !running, reason: noneReason_(read(), map) };   // retry: another runner holds the last open test (or only weather tests are left), so ask again soon instead of stopping
    }
    var typo = nearMap_(ss, map); if (typo) return { ok: true, none: true, reason: "no map called \"" + map + "\" is known. Did you mean \"" + typo + "\"? Fix the Map setting in the runner (nothing was queued)" };
    var start = String(b.startKey || "");
    if (!start || start.split("|").length < 16) return { ok: true, none: true, reason: "nothing pending (other runners may hold the open tests) and no runs to plan from" };
    if (keyPoints_(start, NP) === null) return { ok: true, none: true, reason: "the Start setup key in the runner's Settings is not a usable setup key (16 or more fields, every stat 1 to 10)" };
    var sfit = fitKey_(start, pointsOf_(b.points), NP).key;   // an all-ones start key becomes the standard build: a room with no points to spend has no stat buttons to set up
    var rows0 = []; for (var k = 0; k < CAL_NEEDED; k++) rows0.push([1, "CAL", sfit, "none", "Calibration: the same setup in both cars measures the noise floor", "Pending", map]);
    planSh.getRange(Math.max(planSh.getLastRow(), PLAN_FIRST - 1) + 1, 1, rows0.length, 7).setValues(rows0);
    hit = pick();
  }
  if (!b.dry) claimRow_(planSh, hit, who);
  var isReq = String(hit.r[1]).indexOf("REQ-") === 0, laps = num_(hit.r[7]) || (usual || "");   // a row planned for a race length (column H) wins over the map's usual one
  var rowKey = String(hit.r[2]), key = rowKey, pts = pointsOf_(b.points);
  if (key.indexOf("(") === 0) key = String(b.startKey || key);   // calibration with no leader yet
  var fit = key.indexOf("(") === 0 || isReq ? { key: key, changed: false }   : fitKey_(key, pts, NP);   // a request was checked against the points when it was queued: never fitted again
  if (fit.changed && !b.dry && rowKey.indexOf("(") !== 0) planSh.getRange(hit.row, 3).setValue(fit.key);   // the row carries the key that is really run, so the finished race ticks it
  return { ok: true, item: { round: hit.r[0], planId: String(hit.r[1]), key: fit.key, why: String(hit.r[4]), map: map }, noPit: NP, laps: laps, requeued: reconciled, released: freed, weather: hit.gate, request: isReq, fitted: fit.changed ? "was fitted to the standard " + pts.join("/") + " setup points (was " + key.split("|").slice(0, 16).join("|") + ")" : "" };
}

// ---- who is #1: ONE ranking engine (alpha.80) behind the Leaders tab, the Release tabs, the Findings tabs, the Requests tab and the publishing, so they can never disagree.
// A setup is worth its average lap delta against the other cars on the same race (seconds per lap, lower is better), worked out separately for dry races, wet races and races whose weather changed.
// A run counts by its race delta divided by the laps (a run with no paired race delta counts little, a disturbed run counts less); a setup's average ignores one freak run (clipped at 3 sigma);
// a setup with few runs is pulled toward the map's average (so a lucky single run cannot lead); the release rule below only changes a released setup when the gain is bigger than the doubt about it.
var ENG_ = { S0: 0.9, NU0: 8, T0: 0.4, NUT: 4, TAU_MIN: 0.05, CLIP: 3, W_CLEAN: 0.12, W_DIRTY: 0.6, W_PAIR: 1.5, Z: 0.5, MIN_GAIN: 0.05 };
var SCEN_ = ["dry", "mixed", "wet"], SCEN_NAME_ = { dry: "Dry", mixed: "Weather changes", wet: "Wet" };
function scenarioOf_(f) {   // the weather a run was driven in: dry (no wet lap), wet (every lap wet) or mixed (the weather changed during the race)
  var states = String(f.path || "").split(">").map(function (s) { return s.trim(); }).filter(function (s) { return s && s !== "unknown"; });
  if (!states.length) return f.changed ? "mixed" : (f.weather && isWet_(f.weather) ? "wet" : "dry");
  var wet = states.filter(function (s) { return isWet_(s); }).length;
  return wet === 0 ? "dry" : wet === states.length ? "wet" : "mixed";
}
function canonKey_(k) {   // the identity of a setup: trimmed, lower case, "neutral" = "balanced", at least 20 fields, no empty trailing pit/nitro plan
  var p = String(k || "").split("|").map(function (x) { return String(x).trim().toLowerCase(); });
  for (var i = 16; i <= 19; i++) if (p[i] === "neutral") p[i] = "balanced";
  while (p.length < 20) p.push("");
  while (p.length > 20 && !p[p.length - 1]) p.pop();
  return p.join("|");
}
function keyPartial_(ck) { var p = ck.split("|"); return p.length < 20 || [16, 17, 18, 19].some(function (i) { return !p[i]; }); }   // car type, strategy, pace mode or defend not recorded: the setup cannot be reproduced exactly
function displayKey_(raw) {   // the key as the app and the planner read it: capitalised tactics, 20 fields, or 22 when a pit or nitro plan travels with it
  var p = String(raw || "").split("|").map(function (x) { return String(x).trim(); });
  while (p.length < 20) p.push("");
  if (p[18].toLowerCase() === "neutral") p[18] = "Balanced";
  [17, 18, 19].forEach(function (i) { if (p[i]) p[i] = p[i].charAt(0).toUpperCase() + p[i].slice(1); });
  if (p.length > 20) { while (p.length < 22) p.push(""); p = p.slice(0, 22); if (!p[20] && !p[21]) p = p.slice(0, 20); }
  return p.join("|");
}
function avgOf_(f) {   // one run -> {x: seconds per lap against the other cars, w: weight} or null when the run has no paired result
  var x, w;
  if (f.rd !== null && f.rd !== undefined && f.laps) { x = f.rd / f.laps; w = 1; }
  else if (f.clean !== null && f.clean !== undefined) { x = f.clean; w = ENG_.W_CLEAN; }
  else return null;
  if (f.dirty) w *= ENG_.W_DIRTY;
  return { x: x, w: w };
}
function huber_(v, c) {   // the setup's average, with a run far from the rest (more than c from the average) counted at c: one freak result cannot move it
  var mu = med_(v.map(function (a) { return a.x; }));
  for (var it = 0; it < 6; it++) { var W = 0, S = 0; v.forEach(function (a) { W += a.w; S += a.w * Math.min(mu + c, Math.max(mu - c, a.x)); }); mu = S / W; }
  return mu;
}
function rankSetups_(items) {   // items {canonKey: {raw, v: [{x, w}]}} -> {rows best first, sig2 (run noise), tau2 (spread between setups), mu0 (the map's average setup)}
  var E = ENG_, keys = Object.keys(items);
  if (!keys.length) return { rows: [], sig2: E.S0 * E.S0, tau2: E.T0 * E.T0, mu0: null };
  var res = [], df = 0;
  keys.forEach(function (k) { var v = items[k].v; if (v.length < 2) return; var m = med_(v.map(function (a) { return a.x; })); df += v.length - 1; v.forEach(function (a) { res.push(Math.abs(a.x - m)); }); });
  var sigRob = res.length ? 1.4826 * med_(res) : E.S0, sig2 = (E.NU0 * E.S0 * E.S0 + df * sigRob * sigRob) / (E.NU0 + df), c = E.CLIP * Math.sqrt(sig2), st = {}, cand = [];
  keys.forEach(function (k) { var v = items[k].v, W = sum_(v.map(function (a) { return a.w; })); st[k] = { n: v.length, W: W, mu: huber_(v, c) }; if (W >= E.W_PAIR) cand.push(st[k]); });
  var tau2 = E.T0 * E.T0;
  if (cand.length >= 2) {
    var mus = cand.map(function (s) { return s.mu; }), mm = sum_(mus) / mus.length, variance = sum_(mus.map(function (x) { return (x - mm) * (x - mm); })) / (mus.length - 1), noise = sum_(cand.map(function (s) { return sig2 / s.W; })) / cand.length, t2 = Math.max(variance - noise, 0);
    tau2 = (E.NUT * E.T0 * E.T0 + cand.length * t2) / (E.NUT + cand.length);
  }
  tau2 = Math.max(tau2, E.TAU_MIN * E.TAU_MIN);
  var wts = cand.map(function (s) { return 1 / (tau2 + sig2 / s.W); }), wsum = sum_(wts), mu0;
  if (cand.length) { mu0 = 0; cand.forEach(function (s, i) { mu0 += wts[i] * s.mu; }); mu0 /= wsum; } else mu0 = med_(keys.map(function (k) { return med_(items[k].v.map(function (a) { return a.x; })); }));
  var rows = keys.map(function (k) {
    var s = st[k], prec = s.W / sig2 + 1 / tau2, xs = items[k].v.map(function (a) { return a.x; });
    return { ckey: k, key: displayKey_(items[k].raw), n: s.n, W: s.W, mean: s.mu, est: (s.mu * s.W / sig2 + mu0 / tau2) / prec, se: Math.sqrt(1 / prec), sd: xs.length >= 2 ? sd_(xs) : null, partial: keyPartial_(k), fuel: items[k].fuel.length ? med_(items[k].fuel) : null };
  });
  rows.sort(function (a, b) { return (a.partial ? 1 : 0) - (b.partial ? 1 : 0) || a.est - b.est || b.n - a.n || (a.ckey < b.ckey ? -1 : a.ckey > b.ckey ? 1 : 0); });
  return { rows: rows, sig2: sig2, tau2: tau2, mu0: mu0 };
}
function engineMap_(facts) {   // the facts of ONE map -> {dry, mixed, wet: {rows, runs, sig2, tau2}}
  var out = {};
  SCEN_.forEach(function (s) {
    var items = {}, runs = 0;
    facts.forEach(function (f) {
      if (!f.key || scenarioOf_(f) !== s) return;
      var a = avgOf_(f); if (!a) return;
      var ck = canonKey_(f.key), it = items[ck] || (items[ck] = { raw: f.key, v: [], fuel: [] });
      it.raw = f.key; it.v.push(a); runs++;
      if (f.fuel !== null && f.fuel !== undefined) it.fuel.push(f.fuel);
    });
    var r = rankSetups_(items); r.runs = runs; out[s] = r;
  });
  return out;
}
function engineAll_(ss, facts) {   // every known map -> {mapKey: {name, scen: engineMap_}}
  var by = {}; facts.forEach(function (f) { if (f.map) { var k = mapKey_(f.map); (by[k] = by[k] || { name: f.map, rows: [] }).rows.push(f); } });
  var out = {};
  knownMaps_(ss, Object.keys(by).map(function (k) { return by[k].name; }), planCounts_(ss)).forEach(function (name) { var k = mapKey_(name); if (!out[k]) out[k] = { name: name, scen: engineMap_((by[k] || { rows: [] }).rows) }; });
  return out;
}
function leaderPool_(rows) {   // who may be called #1: 3 or more runs and a complete setup first, then 3 runs with missing tactics, then 2 runs, then whatever there is (the best of a thin map is still listed)
  var tiers = [[3, false], [3, true], [2, false], [2, true], [1, false], [1, true]];
  for (var i = 0; i < tiers.length; i++) { var t = tiers[i], p = rows.filter(function (r) { return r.n >= t[0] && (t[1] || !r.partial); }); if (p.length) return p; }
  return [];
}
function rankClass_(facts, cls) {   // cls "dry", "mixed" or "wet" -> the setups that may lead, best first ({key, n, mean, est, se, ...})
  return leaderPool_(engineMap_(facts)[cls === "wet" ? "wet" : cls === "mixed" ? "mixed" : "dry"].rows);
}
function releaseDecision_(rows, oldKey) {   // the release rule for one map and weather: -> {action: none|first|switch|hold, pick, inc, cand, gain, need, why}
  var E = ENG_, firm = rows.filter(function (r) { return r.n >= REL_MIN_RUNS; }), full = firm.filter(function (r) { return !r.partial; }), el = full.length ? full : firm, best = el[0] || null;
  if (!best) return { action: "none", pick: null, inc: null, cand: null };
  var second = el.filter(function (r) { return r.ckey !== best.ckey; })[0] || null;
  if (!oldKey) return { action: "first", pick: best, inc: null, cand: null, second: second, why: "First release" };
  var oc = canonKey_(oldKey), inc = rows.filter(function (r) { return r.ckey === oc; })[0] || null;
  if (!inc) return { action: "switch", pick: best, inc: null, cand: null, second: second, why: "The previous release has no runs in this weather" };
  if (inc.ckey === best.ckey) return { action: "hold", pick: inc, inc: inc, cand: null, second: el.filter(function (r) { return r.ckey !== inc.ckey; })[0] || null };
  if (inc.partial && !best.partial) return { action: "switch", pick: best, inc: inc, cand: null, second: second, why: "The previous release has no recorded car type, strategy, pace mode or defend" };
  var gain = inc.est - best.est, need = Math.max(E.MIN_GAIN, E.Z * Math.sqrt(inc.se * inc.se + best.se * best.se));
  if (gain <= 0) return { action: "hold", pick: inc, inc: inc, cand: null, second: best };   // the release is better than every other setup that has enough runs
  if (gain >= need) return { action: "switch", pick: best, inc: inc, cand: null, second: second, gain: gain, need: need, why: "Faster by " + r3_(gain).toFixed(3) + " s/lap (needed " + r3_(need).toFixed(3) + ")" };
  return { action: "hold", pick: inc, inc: inc, cand: best, gain: gain, need: need };
}
var LEAD_TAB = "Leaders", LOG_TAB = "Leader log", LEAD_W = 21;
function leaderEntries_(ss, facts, eng) {   // [{map, cls, rank (who may lead, best first), all (every setup), runs}] for each scenario that has runs; a map with none gets one "not tested" line
  eng = eng || engineAll_(ss, facts); var out = [];
  Object.keys(eng).forEach(function (k) {
    var e = eng[k], any = false;
    SCEN_.forEach(function (s) { var r = e.scen[s], pool = leaderPool_(r.rows); if (pool.length) { any = true; out.push({ map: e.name, cls: s, rank: pool, all: r.rows, runs: r.runs, sig2: r.sig2 }); } });
    if (!any) out.push({ map: e.name, cls: "dry", rank: [], all: [], runs: 0 });
  });
  var ci = function (c) { return SCEN_.indexOf(c); };
  out.sort(function (a, b) { return (a.rank.length ? 0 : 1) - (b.rank.length ? 0 : 1) || (a.map.toLowerCase() < b.map.toLowerCase() ? -1 : a.map.toLowerCase() > b.map.toLowerCase() ? 1 : 0) || ci(a.cls) - ci(b.cls); });
  return out;
}
function leaderLog_(ss, entries, now) {   // one log row whenever the #1 of a map and weather changes (the first time one is seen counts); returns when each current #1 took the lead
  var sh = ss.getSheetByName(LOG_TAB), last = {}, since = {};
  if (!sh) { sh = ss.insertSheet(LOG_TAB); sh.getRange(1, 1, 1, 8).setValues([["Time (UTC)", "Map", "Weather", "New #1 setup key", "Previous #1 setup key", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)"]]); try { sh.setFrozenRows(1); } catch (e) {} houseHead_(sh, 1, 8); houseTab_(sh, "computed"); houseWidths_(sh, [130, 190, 110, 340, 340, 60, 130, 130]); }
  if (sh.getLastRow() >= 2) sh.getRange(2, 1, sh.getLastRow() - 1, 8).getValues().forEach(function (r) { var k = mapKey_(r[1]) + "|" + String(r[2]).toLowerCase(), c = canonKey_(r[3]); last[k] = c; since[k + "|" + c] = String(r[0]); });
  var add = [];
  entries.forEach(function (e) {
    if (!e.rank.length) return;
    var name = SCEN_NAME_[e.cls], k = mapKey_(e.map) + "|" + name.toLowerCase(), top = e.rank[0], second = e.rank[1];
    if (last[k] === top.ckey) return;
    add.push([now, e.map, name, top.key, last[k] || "", top.n, r3_(top.est), second ? r3_(second.est - top.est) : ""]);
    since[k + "|" + top.ckey] = now; last[k] = top.ckey;
  });
  if (add.length) { ensureRows_(sh, sh.getLastRow() + add.length + 5); sh.getRange(sh.getLastRow() + 1, 1, add.length, 8).setNumberFormat("@").setValues(add); }
  return since;
}
function writeLeadersTab_(ss, facts, eng, rel) {   // rel (optional) {mapKey|scen: text}: what the release rule did with each #1, so a #1 that is not released says why
  if (!rel) {   // called outside a refresh (the guide's write path): the Release column says what the Release tabs hold now
    rel = {};
    try {
      var st = {}; [REL_TAB, WX_REL_TAB].forEach(function (tb) { var o = releaseState_(ss, tb); Object.keys(o).forEach(function (k) { st[k] = o[k]; }); });
      eng = eng || engineAll_(ss, facts || readFacts_(ss).rows);
      Object.keys(eng).forEach(function (mk) { SCEN_.forEach(function (c) { var r = eng[mk] && eng[mk].scen && eng[mk].scen[c], s0 = st[mk + "|" + c], top = r && leaderPool_(r.rows)[0]; if (top && s0 && s0.key) rel[mk + "|" + c] = canonKey_(s0.key) === top.ckey ? "Released (this is the release)" : "Not the release: release " + s0.rel + " is held"; }); });
    } catch (_) { rel = {}; }
  }
  var sh = ss.getSheetByName(LEAD_TAB) || ss.insertSheet(LEAD_TAB), W = LEAD_W, now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), entries = leaderEntries_(ss, facts, eng), since = leaderLog_(ss, entries, now);
  var pad = function (a) { a = a.slice(); while (a.length < W) a.push(""); return a.slice(0, W); }, sg = function (x) { return x === null || x === undefined || x === "" ? "" : (x > 0 ? "+" : "") + r3_(x); };
  var body = entries.map(function (e) {
    var wx = SCEN_NAME_[e.cls];
    if (!e.rank.length) return pad([e.map, wx, "Not tested yet"]);
    var t = e.rank[0], s = e.rank[1], p = t.key.split("|"), k = mapKey_(e.map) + "|" + wx.toLowerCase() + "|" + t.ckey, rk = mapKey_(e.map) + "|" + e.cls;
    return pad([e.map, wx, t.n >= PUBLISH_MIN_RUNS ? "Confirmed" : t.n >= GUIDE_MIN_N ? "Provisional" : "Single run", t.n, sg(t.est), s ? sg(r3_(s.est - t.est)) : "", p.slice(0, 4).join(" / "), p.slice(4, 10).join(" / "), crewTxt_(p.slice(12, 16)),
      tyreText_(p[10]) || "?", p[11] || "auto", [p[16], p[17], p[18], p[19]].map(function (x) { return String(x || "").trim() || "?"; }).join(" / "), p[20] || "", p[21] || "", s ? describe_(t.key, s.key) : "", t.key, since[k] || now, now,
      r3_(t.se), sg(r3_(t.mean)), rel && rel[rk] ? rel[rk] : ""]);
  });
  var rows = [pad(["Leaders: the setup that is #1 on each map for dry races, for races whose weather changed and for wet races, ranked by average lap delta against the other cars (seconds per lap, lower is better). Rebuilt by the sheet script after finished tests; every change of #1 is written to the Leader log tab."]),
    pad(["Updated (UTC)", now, "Confirmed = 3 or more runs, Provisional = 2, Single run = 1. Avg lap delta is the expected value: the setup's own runs, with the doubt about a setup that has few runs pulled toward the map's average. Margin = how far #2 is behind. Uncertainty = how far off the value could be. Release says whether #1 is the released build: a #1 that is only slightly better is held back until the gain is bigger than the doubt."]), pad([]),
    pad(["Map", "Weather", "Status", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)", "Car (Engine / Handling / Aero / Reliability)", "Driver (Pace / Focus / Control / Craft / Intel / Nerve)", "Pit crew (Tire / Fuel / Mechanic / Composure)", "Tyre", "Fuel laps", "Chassis / strategy / pace / defend",
      "Pit plan", "Nitro plan", "#2 differs from #1 by", "Setup key", "#1 since (UTC)", "Updated (UTC)", "Uncertainty (s/lap)", "Raw average (s/lap)", "Release"])].concat(body);
  ensureRows_(sh, rows.length + 5);
  try { if (sh.getMaxColumns() < W) sh.insertColumnsAfter(sh.getMaxColumns(), W - sh.getMaxColumns()); } catch (e1) {}
  var last = sh.getLastRow(); if (last > 0) { try { sh.getRange(1, 1, last, W).clearContent(); } catch (e0) { sh.getRange(1, 1, last, W).setValues(Array.apply(null, Array(last)).map(function () { return pad([]); })); } }
  sh.getRange(1, 1, rows.length, W).setValues(rows);
  try { sh.setFrozenRows(4); } catch (e) {}
  houseHead_(sh, 4, W); houseTab_(sh, "computed");
  return body.length;
}
// ---- backfill: weather tests that were never run. For every map that has shown rain, the best dry setups that have no run in that weather get Waiting rows (they run when a lobby's forecast has it), and so does the leader on the rain tyre.
var BF_PER_MAP = 8, BF_TOP = 3, BF_REPS = 2;
function backfillWeather_(ss, facts) {
  var planSh = ss.getSheetByName("Plan"); if (!planSh) return 0;
  var rows = readPlan_(planSh), by = {}, add = [], rnd = 1;
  rows.forEach(function (r) { rnd = Math.max(rnd, num_(r[0]) || 0); });
  facts.forEach(function (f) { if (f.map) (by[f.map] = by[f.map] || []).push(f); });
  var live = function (r) { var s = String(r[5] || "").trim().toLowerCase(); return s.indexOf("done") !== 0 && s.indexOf("superseded") !== 0 && s.indexOf("skip") !== 0; };
  var nps = noPitSet_(ss);
  Object.keys(by).forEach(function (map) {
    if (nps[mapKey_(map)]) return;   // no pit lane: no tyre or pit plan to back-fill
    var fs = by[map], seen = {};
    fs.forEach(function (f) { if (f.weather && f.weather !== "unknown") seen[wxWord_(f.weather)] = 1; Object.keys(f.lapwx || {}).forEach(function (w) { if (w && w !== "unknown") seen[wxWord_(w)] = 1; }); });
    var wet = ["rain", "heavy"].filter(function (w) { return seen[w]; });
    if (!wet.length) return;
    var dry = rankClass_(fs, "dry").filter(function (c) { return c.n >= GUIDE_MIN_N; });
    if (!dry.length) return;
    var mine = function () { return rows.concat(add).filter(function (r) { return mapKey_(r[6]) === mapKey_(map); }); };
    var waitingN = mine().filter(function (r) { return /^waiting/i.test(String(r[5]).trim()); }).length;
    var want = function (key, w, why) {
      if (waitingN >= BF_PER_MAP) return;
      var low = String(key).trim().toLowerCase();
      var ran = fs.some(function (f) { return String(f.key).trim().toLowerCase() === low && f.weather && !f.changed && gateFitsRace_(w, f.weather) && isWet_(f.weather); });
      var queued = mine().some(function (r) { return live(r) && String(r[2]).trim().toLowerCase() === low && gateOf_(r) === w; });
      if (ran || queued) return;
      for (var i = 0; i < BF_REPS; i++) add.push([rnd, "BF-" + (hash_(map + "|" + key + "|" + w) % 1000000) + "-" + (i + 1), key, describe_(dry[0].key, key) || "none (leader)", why, "Waiting: weather " + w, map, "", w]);
      waitingN += BF_REPS;
    };
    wet.forEach(function (w) {
      dry.slice(0, BF_TOP).forEach(function (c, ci) { want(c.key, w, "Backfill: the #" + (ci + 1) + " dry setup has no " + w + " race yet"); });
      var lead = dry[0].key.split("|"); lead[10] = String(lead[10] || "").trim() && String(lead[10]) === String(lead[10]).toLowerCase() ? (w === "heavy" ? "wet" : "inter") : (w === "heavy" ? "Wet" : "Inter");
      want(lead.join("|"), w, "Backfill: the #1 dry setup on " + (w === "heavy" ? "wet" : "inter") + " tyres has no " + w + " race yet");
      var fl = displayKey_(dry[0].key).split("|"); while (fl.length < 22) fl.push(""); if (!String(fl[20]).trim()) { fl[20] = "follow"; want(fl.join("|"), w, "Backfill: the #1 dry setup with a rain-following pit plan has no " + w + " race yet"); }   // starts on its dry tyre and changes to inter or wet when the rain comes
    });
  });
  if (!add.length) return 0;
  var from = Math.max(planSh.getLastRow(), PLAN_FIRST - 1) + 1;
  ensureRows_(planSh, from + add.length + 5);
  planSh.getRange(from, 1, add.length, 9).setValues(add);
  return add.length;
}

// ---------------------------------------------------------------- Release (alpha.80): the setup the app releases for each map, from the one ranking engine
// "Release" = the dry build (what the Ranked pages show). "Weather release" = the build for races whose weather changed and for wet races, so a driver can pick the build that fits the forecast.
// A setup is released once it has REL_MIN_RUNS runs. After that the release only changes when another setup is better by more than the doubt about the difference (releaseDecision_), so near-ties do not make it flip.
// Every change is numbered and written to the Release log. The Release tab is the row the app (and the PLLStats Ranked publishing) reads.
var REL_TAB = "Release", WX_REL_TAB = "Weather release", REL_LOG_TAB = "Release log", REL_W = 38, REL_MIN_RUNS = LEAD_MIN, REL_LOG_W = 10;
var REL_HEAD = ["Map", "Status", "Release #", "Released (UTC)", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)", "Noise floor (s/lap)", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve",
  "Tire", "Fuel", "Mechanic", "Composure", "Tyre", "Fuel laps", "Chassis", "Strategy", "Pace mode", "Defend", "Tyre text for the app", "Pit plan", "Nitro plan", "Setup key", "Previous release", "Candidate (not released yet)", "App feed",
  "Scenario", "Uncertainty (s/lap)", "Decision"];
var REL_LEGACY_ = { "Median delta (s)": "Avg lap delta (s/lap)", "Margin over #2 (s)": "Margin over #2 (s/lap)", "Noise floor (s)": "Noise floor (s/lap)" };
function relHeadRow_(v) { for (var i = 0; i < Math.min(v.length, 10); i++) if (String(v[i][0]).trim() === "Map") return i; return -1; }
function relIdx_(head) { var o = {}; head.forEach(function (h, i) { h = String(h).trim(); h = REL_LEGACY_[h] || h; if (h && !(h in o)) o[h] = i; }); return o; }
function scenFromName_(t) { t = String(t || "").trim().toLowerCase(); return t === "wet" ? "wet" : /change|mixed/.test(t) ? "mixed" : "dry"; }
function releaseState_(ss, tab) {   // what a Release tab said last time: {mapKey|scenario: {name, key, rel, at, runs, avg, margin, floor, feed, cand, scen}} (the old header names are read too)
  var sh = ss.getSheetByName(tab || REL_TAB), out = {};
  if (!sh || sh.getLastRow() < 5) return out;
  var v = sh.getRange(1, 1, sh.getLastRow(), Math.max(REL_W, sh.getLastColumn())).getValues(), h = relHeadRow_(v);
  if (h < 0) return out;
  var ix = relIdx_(v[h]), at = function (r, name, d) { var i = ix[name]; return i === undefined ? d : r[i]; };
  for (var i = h + 1; i < v.length; i++) {
    var r = v[i], k = mapKey_(r[0]), key = String(at(r, "Setup key", "") || "").trim();
    if (!k || !key) continue;
    var scen = scenFromName_(at(r, "Scenario", "Dry"));
    out[k + "|" + scen] = { name: String(r[0]).trim(), scen: scen, key: key, rel: num_(at(r, "Release #", "")) || 1, at: String(at(r, "Released (UTC)", "") || ""), runs: num_(at(r, "Runs", "")), avg: num_(at(r, "Avg lap delta (s/lap)", "")),
      margin: num_(at(r, "Margin over #2 (s/lap)", "")), floor: num_(at(r, "Noise floor (s/lap)", "")), feed: String(at(r, "App feed", "") || ""), cand: String(at(r, "Candidate (not released yet)", "") || "").trim(), se: num_(at(r, "Uncertainty (s/lap)", "")) };
  }
  return out;
}
function relCand_(d) { var p = d.cand.key.split("|"); return p.slice(0, 4).join("/") + " " + tyreText_(p[10]) + " (" + d.cand.n + " runs, " + r3_(d.gain).toFixed(3) + " s/lap better, needs " + r3_(d.need).toFixed(3) + ")"; }
function releaseRows_(ss, now, eng, state, scens, log) {   // -> {body (rows in REL_HEAD order), items (the released builds), text ({mapKey|scenario: what happened}, for the Leaders tab)}
  var props = PropertiesService.getScriptProperties(), linked = !!props.getProperty("STATS_ID"), sg = function (x) { return x === null || x === undefined || x === "" ? "" : (x > 0 ? "+" : "") + r3_(x); };
  var body = [], text = {}, items = [];
  Object.keys(eng).sort(function (a, b) { return eng[a].name.toLowerCase() < eng[b].name.toLowerCase() ? -1 : 1; }).forEach(function (mk) {
    var e = eng[mk];
    scens.forEach(function (s) {
      var R = e.scen[s], old = state[mk + "|" + s], rows = R.rows;
      if (s !== "dry") {   // a wet or changing-weather build is only released when it beats the other car: a "best" setup that still loses by seconds a lap is not a recommendation
        rows = R.rows.filter(function (r) { return r.est < 0; });
        if (old && !rows.some(function (r) { return r.ckey === canonKey_(old.key); })) old = null;
      }
      var d = releaseDecision_(rows, old && old.key), rel = null, status = "", cand = "", prev = "", decision = "", se = null;
      var feedNew = s !== "dry" ? "Read by the app from this tab" : linked ? "Waiting to publish" : "Not linked (set STATS_ID to publish)";
      if (d.action === "first" || d.action === "switch") {
        var pk = d.pick;
        rel = { key: pk.key, rel: old ? old.rel + 1 : 1, at: now, runs: pk.n, avg: pk.est, margin: d.second ? d.second.est - pk.est : null, floor: Math.sqrt(R.sig2), feed: feedNew };
        se = pk.se; prev = old ? old.key : ""; decision = d.why; status = "Released";
        log.push([now, e.name, rel.rel, pk.key, prev, pk.n, r3_(pk.est), rel.margin === null ? "" : r3_(rel.margin), d.why, SCEN_NAME_[s]]);
        text[mk + "|" + s] = "Released now (release " + rel.rel + ")";
      } else if (old) {
        var inc = d.inc;
        rel = { key: old.key, rel: old.rel, at: old.at, runs: inc ? inc.n : old.runs, avg: inc ? inc.est : old.avg, margin: d.cand ? -d.gain : (d.second && inc ? d.second.est - inc.est : old.margin), floor: R.rows.length ? Math.sqrt(R.sig2) : old.floor, feed: old.feed || feedNew };
        se = inc ? inc.se : old.se; status = "Released";
        if (d.cand) { cand = relCand_(d); status = "Released (a challenger is being tested)"; decision = "Held: the challenger's gain is smaller than the doubt about it"; text[mk + "|" + s] = "Not released yet: " + d.gain.toFixed(3) + " s/lap better than the release, needs more than " + d.need.toFixed(3); }
        else { decision = inc ? "Still the best" : "Kept (no new runs in this weather)"; text[mk + "|" + s] = inc ? "Released (this is the release)" : "Release kept"; }
      } else if (R.rows.length) {
        var firm = leaderPool_(R.rows)[0];
        cand = firm ? firm.key.split("|").slice(0, 4).join("/") + " " + tyreText_(firm.key.split("|")[10]) + " (" + firm.n + " run" + (firm.n === 1 ? "" : "s") + ", needs " + REL_MIN_RUNS + ")" : "";
        status = "Waiting for runs"; text[mk + "|" + s] = "Waiting for runs (a release needs " + REL_MIN_RUNS + ")";
        if (s !== "dry" && !rows.length) {   // runs exist, none of the setups beats the other car yet
          var best = leaderPool_(R.rows)[0]; status = "No build beats the other car yet"; decision = "Every setup tried in this weather is slower than the other car";
          cand = best ? best.key.split("|").slice(0, 4).join("/") + " " + tyreText_(best.key.split("|")[10]) + " (best so far " + sg(best.est) + " s/lap, " + best.n + " run" + (best.n === 1 ? "" : "s") + ")" : "";
          text[mk + "|" + s] = "No build beats the other car yet";
        }
      } else status = "Not tested yet";
      var p = rel ? rel.key.split("|") : [], cell = function (i) { return rel && p[i] !== undefined ? String(p[i]).trim() : ""; };
      if (rel && s === "dry") items.push({ map: e.name, key: rel.key, rel: rel.rel, runs: rel.runs, avg: rel.avg, cand: !!cand });
      body.push([e.name, status, rel ? rel.rel : "", rel ? rel.at : "", rel && rel.runs !== null ? rel.runs : "", rel ? sg(rel.avg) : "", rel ? sg(rel.margin) : "", rel && rel.floor !== null && rel.floor !== undefined ? r3_(rel.floor) : "",
        cell(0), cell(1), cell(2), cell(3), cell(4), cell(5), cell(6), cell(7), cell(8), cell(9), cell(12), cell(13), cell(14), cell(15), cell(10), cell(11) || (rel ? "auto" : ""), cell(16), cell(17), cell(18), cell(19), rel ? tireText_(rel.key) : "", cell(20), cell(21),
        rel ? rel.key : "", prev, cand, rel ? rel.feed : "", SCEN_NAME_[s], se === null || se === undefined ? "" : r3_(se), decision]);
    });
  });
  body.sort(function (a, b) { return (a[2] === "" ? 1 : 0) - (b[2] === "" ? 1 : 0) || (String(a[0]).toLowerCase() < String(b[0]).toLowerCase() ? -1 : String(a[0]).toLowerCase() > String(b[0]).toLowerCase() ? 1 : 0) || SCEN_.indexOf(scenFromName_(a[35])) - SCEN_.indexOf(scenFromName_(b[35])); });
  return { body: body, text: text, items: items };
}
function writeRelTab_(ss, tabName, note, body) {
  var sh = ss.getSheetByName(tabName) || ss.insertSheet(tabName), W = REL_W, now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm");
  var pad = function (a) { a = a.slice(); while (a.length < W) a.push(""); return a.slice(0, W); };
  var rows = [pad([note[0]]), pad(["Updated (UTC)", now, note[1]]), pad([]), pad(REL_HEAD)].concat(body.map(pad));
  ensureRows_(sh, rows.length + 5);
  try { if (sh.getMaxColumns() < W) sh.insertColumnsAfter(sh.getMaxColumns(), W - sh.getMaxColumns()); } catch (e1) {}
  var last = sh.getLastRow(); if (last > 0) { try { sh.getRange(1, 1, last, Math.max(W, sh.getLastColumn())).clearContent(); } catch (e0) { sh.getRange(1, 1, last, W).setValues(Array.apply(null, Array(last)).map(function () { return pad([]); })); } }
  sh.getRange(1, 1, rows.length, W).setNumberFormat("@").setValues(rows);   // text, so the time stays a time string and nothing turns into a date or a number
  try { sh.setFrozenRows(4); sh.setFrozenColumns(1); } catch (e) {}
  houseHead_(sh, 4, W); houseTab_(sh, "computed");
}
function writeReleaseTab_(ss, eng, facts) {   // rebuilds the Release tab (dry) and the Weather release tab (wet, weather changes) and the Release log; returns {count, text, items}
  var now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), log = [];
  eng = eng || engineAll_(ss, facts || readFacts_(ss).rows);
  var dry = releaseRows_(ss, now, eng, releaseState_(ss, REL_TAB), ["dry"], log), wx = releaseRows_(ss, now, eng, releaseState_(ss, WX_REL_TAB), ["mixed", "wet"], log);
  writeRelTab_(ss, REL_TAB, ["Release: the setup the app releases for each map for dry races, ranked by average lap delta against the other cars (seconds per lap, lower is better). A setup is released once it has " + REL_MIN_RUNS + " or more runs. After that the release only changes when another setup is better by more than the doubt about the difference, so near-ties do not make it flip. Rebuilt by the sheet script; do not type here.",
    "Release # counts the changes of a map's released setup (see the Release log tab). Avg lap delta is the expected value, with the doubt about a setup that has few runs pulled toward the map's average; Margin = how far #2 is behind (negative = a challenger is ahead but not by enough yet). Tyre text for the app is the form the Ranked tab uses, like H(Balanced). Wet races and races whose weather changes are on the Weather release tab."], dry.body);
  writeRelTab_(ss, WX_REL_TAB, ["Weather release: the best setup per map for races whose weather changes during the race and for fully wet races, so the build can be picked from the forecast. Same rules and columns as the Release tab (Scenario says which). Rebuilt by the sheet script; do not type here.",
    "Weather changes = the race started dry and became wet, or the other way round. Wet = every lap wet. A pit plan of 'follow' means the car changes to inter or wet tyres when the rain comes."], wx.body);
  if (log.length) {
    var lg = ss.getSheetByName(REL_LOG_TAB);
    if (!lg) { lg = ss.insertSheet(REL_LOG_TAB); lg.getRange(1, 1, 1, REL_LOG_W).setValues([["Time (UTC)", "Map", "Release #", "Released setup key", "Previous setup key", "Runs", "Avg lap delta (s/lap)", "Margin over #2 (s/lap)", "Why", "Scenario"]]); try { lg.setFrozenRows(1); } catch (e3) {} houseHead_(lg, 1, REL_LOG_W); houseTab_(lg, "computed"); houseWidths_(lg, [130, 190, 80, 340, 340, 60, 130, 130, 360, 130]); }
    else { try { if (lg.getMaxColumns() < REL_LOG_W) lg.insertColumnsAfter(lg.getMaxColumns(), REL_LOG_W - lg.getMaxColumns()); lg.getRange(1, 7, 1, 4).setValues([["Avg lap delta (s/lap)", "Margin over #2 (s/lap)", "Why", "Scenario"]]); } catch (e4) {} }
    ensureRows_(lg, lg.getLastRow() + log.length + 5);
    lg.getRange(lg.getLastRow() + 1, 1, log.length, REL_LOG_W).setNumberFormat("@").setValues(log);
  }
  var text = {}; Object.keys(dry.text).forEach(function (k) { text[k] = dry.text[k]; }); Object.keys(wx.text).forEach(function (k) { text[k] = wx.text[k]; });
  return { count: dry.body.length + wx.body.length, text: text, items: dry.items, switched: log.length };
}
function releasedBuild_(ss, map) {   // the released dry setup of a map: {key, entry: {n, median, delta}} or null when the Release tab has none yet
  var st = releaseState_(ss, REL_TAB)[mapKey_(map) + "|dry"];
  return st && st.key ? { key: st.key, entry: { n: st.runs || 0, median: st.avg === null || st.avg === undefined ? 0 : st.avg, delta: true } } : null;
}
// ---------------------------------------------------------------- Run facts, the Map guide and the history rebuild (alpha.71)
// "Run facts" is a hidden tab with one short row per run (race, driver, map, setup key, race length, weather path, paired result against the other cars, tyre wear...), worked out ONCE from the run's own Raw JSON
// when the run is written, or later by the "rebuild" action for runs that were written before. The Map guide reads only this tab, so it stays quick however many runs the map tabs hold.
var FACTS_TAB = "Run facts", GUIDE_TAB = "Map guide", GUIDE_MIN_N = 2, COMPOUNDS_ = ["soft", "medium", "hard"];
var FACTS_HEADER = ["Race ID", "Driver", "Map", "Setup key", "Race laps", "Weather", "Weather changed", "Weather path", "First change lap", "Race delta (s)", "Clean delta (s)", "Tyre wear end %", "Pitted", "Finish pos", "Fuel per lap", "Disturbed", "Lap delta by weather", "Tag", "Added (UTC)"];
var FX = {}; FACTS_HEADER.forEach(function (h, i) { FX[h] = i; });
function sum_(a) { return a.reduce(function (x, y) { return x + y; }, 0); }
function r3_(x) { return Math.round(x * 1000) / 1000; }
function isTime_(t) { return t !== null && t !== undefined && t !== "" && isFinite(Number(t)) && Number(t) > 0; }
var IMPOSSIBLE_LAP_ = 0.5;   // a lap shorter than this share of the car's median lap cannot be driven
function impossible_(times) {   // true when any lap is shorter than IMPOSSIBLE_LAP_ of the median: the race total cannot be trusted
  var v = times.filter(function (t) { return isTime_(t); }).map(Number); if (v.length < 3) return false;
  var m = med_(v); return v.some(function (x) { return x < IMPOSSIBLE_LAP_ * m; });
}
function clean_(times) {   // port of clean() in pll_ranked_core.js: lap 1 (standing start) and laps much slower than the stint (a pit lap, being held up) are left out
  var pts = [], dropped = [];
  times.forEach(function (t, i) { if (i > 0 && isTime_(t)) pts.push([i + 1, Number(t)]); });
  if (times.length && times[0] !== null && times[0] !== undefined && times[0] !== "") dropped.push(1);
  if (pts.length >= 3) {
    for (var rep = 0; rep < 2; rep++) {
      var vs = pts.map(function (p) { return p[1]; }), m = med_(vs), mad = med_(vs.map(function (x) { return Math.abs(x - m); })), lim = m + Math.max(3 * 1.4826 * mad, 0.03 * m), lo = IMPOSSIBLE_LAP_ * m;
      var keep = pts.filter(function (p) { return p[1] <= lim && p[1] >= lo; });   // alpha.82: a lap under half the usual time is a recording glitch, not a fast lap
      pts.forEach(function (p) { if (p[1] > lim || p[1] < lo) dropped.push(p[0]); });
      if (keep.length === pts.length) break;
      pts = keep;
    }
  }
  var slope = null;
  if (pts.length >= 3) {
    var xs = pts.map(function (p) { return p[0]; }), ys = pts.map(function (p) { return p[1]; }), mx = sum_(xs) / xs.length, my = sum_(ys) / ys.length, den = 0, nu = 0;
    xs.forEach(function (x, i) { den += (x - mx) * (x - mx); nu += (x - mx) * (ys[i] - my); });
    slope = den ? Math.round(nu / den * 10000) / 10000 : null;
  }
  return { pts: pts, median: pts.length ? r3_(med_(pts.map(function (p) { return p[1]; }))) : null, n: pts.length, slope: slope, dropped: dropped.filter(function (v, i, a) { return a.indexOf(v) === i; }).sort(function (a, b) { return a - b; }) };
}
function wxPath_(byLap) {   // ["dry","dry","rain"] -> {path: "dry>rain", first: 3}: the order of weather states a race went through and the lap the first change showed
  var seq = [], last = "", first = 0;
  (byLap || []).forEach(function (w, i) { w = String(w || "").trim().toLowerCase(); if (!w) return; if (w !== last) { if (last && !first) first = i + 1; seq.push(w); last = w; } });
  return { path: seq.join(">"), first: first };
}
// One run -> its facts row. raw = the Raw JSON (text or object), key = the 20-part setup key, tail = the tail cells from column AI on (may be short or empty).
// alpha.83: the recording ends a few seconds after the winner finishes, so a car that finishes further behind has no final lap in its list (about 28 % of the runs on the three big maps,
// every one of them a heavy loss, which left the worst races out of the ranking). The game still reports the gap to the winner, and in every race where both lists are complete that gap equals the
// difference of the two race totals to the hundredth. With one other car and our place 2 or lower, our missing final lap is therefore the winner's total plus that gap minus our other laps.
// Returns our race total, or null when the lap cannot be recovered with confidence (no gap, a DNF, more than one other car, a lap that is out of the usual range).
function lastLapFromGap_(mine, laps, res, winnerTot) {
  res = res || {};
  var gap = Number(res["Gap to winner"]), pos = Number(res.Pos), dnf = String(res.DNF || "").toLowerCase();
  if (!(laps >= 2) || mine.length !== laps || mine[laps - 1] !== null || winnerTot === null || !isFinite(gap) || !(gap > 0) || !(pos >= 2) || dnf.indexOf("yes") === 0) return null;
  var head = mine.slice(0, laps - 1);
  if (head.some(function (x) { return x === null; })) return null;
  var last = winnerTot + gap - sum_(head), usual = med_(head.length > 2 ? head.slice(1) : head);
  if (!(last >= 0.6 * usual && last <= 2.5 * usual)) return null;
  var all = head.concat([last]);
  return impossible_(all) ? null : sum_(all);
}
function factsOf_(raw, key, tail, map) {
  var j = typeof raw === "string" ? JSON.parse(raw) : raw; tail = tail || [];
  var mine = (j.times || []).map(function (x) { return isTime_(x) ? Number(x) : null; }), cm = clean_(mine), others = j.others || {};
  var oc = Object.keys(others).map(function (n) { var t = (others[n] || []).map(function (x) { return isTime_(x) ? Number(x) : null; }); return { t: t, c: clean_(t) }; });
  var laps = Number(j.laps) || mine.length, total = function (t) { var v = t.filter(function (x) { return x; }); return laps > 0 && v.length === laps && !impossible_(v) ? sum_(v) : null; };   // alpha.82: a race with an impossible lap has no usable total
  var myTot = total(mine), otTot = oc.map(function (o) { return total(o.t); }).filter(function (x) { return x !== null; });
  if (myTot === null && oc.length === 1 && otTot.length === 1) myTot = lastLapFromGap_(mine, laps, j.result, otTot[0]);   // alpha.83: the lap the recording missed, from the game's gap to the winner
  var oMed = oc.map(function (o) { return o.c.median; }).filter(function (x) { return x !== null; });
  var raceDelta = myTot !== null && otTot.length ? r3_(myTot - med_(otTot)) : "", cleanDelta = cm.median !== null && oMed.length ? r3_(cm.median - med_(oMed)) : "";
  var by = j.weatherByLap || [], acc = {}, ds = [], spike = false;
  for (var i = 1; i < mine.length; i++) {   // lap by lap against the other cars on the same lap, so the weather of that lap cancels out (a lap that is wet for both cars is NOT an outlier: only a lap far from the usual gap is, like a pit lap)
    var ref = [];
    oc.forEach(function (o) { if (o.t[i] !== null && o.t[i] !== undefined) ref.push(o.t[i]); });
    if (mine[i] === null || !ref.length) continue;
    ds.push({ i: i, d: mine[i] - med_(ref) });
  }
  if (ds.length) {   // each lap is judged against the usual gap in ITS OWN weather: a compound that loses a second in the rain is a result, a lap that loses ten seconds (a pit lap) is not
    var groups = {}, dall = med_(ds.map(function (x) { return x.d; }));
    ds.forEach(function (x) { x.w = String(by[x.i] || j.weather || "").trim().toLowerCase(); (groups[x.w] = groups[x.w] || []).push(x.d); });
    ds.forEach(function (x) {
      var g = groups[x.w], gm = g.length >= 3 ? med_(g) : dall, gmad = g.length >= 3 ? med_(g.map(function (y) { return Math.abs(y - gm); })) : 0, lim = Math.max(4 * 1.4826 * gmad, g.length >= 3 ? 2.5 : 4);
      if (x.d - gm > 4) spike = true;
      if (Math.abs(x.d - gm) > lim || !x.w || x.w === "unknown") return;
      var a = acc[x.w] || (acc[x.w] = [0, 0]); a[0]++; a[1] += x.d;
    });
  }
  Object.keys(acc).forEach(function (w) { acc[w] = [acc[w][0], r3_(acc[w][1])]; });
  var wp = wxPath_(by), res = j.result || {}, stops = Number(res.Stops), fuel = j.fuel || {}, ctx = j.testContext || {};
  var contacts = num_(tail[23]), dmg = num_(tail[19]), dnf = String(res.DNF || tail[30] || "").toLowerCase();
  var wear = num_(tail[16]), pos = res.Pos !== undefined && res.Pos !== null && res.Pos !== "" ? res.Pos : (tail[28] === undefined ? "" : tail[28]);
  return [String(j.race || tail[0] || ("t" + hash_(JSON.stringify(j.times || [])))), String(j.driver || "").trim().toLowerCase(), String(map || j.track || ""), String(key || ""), laps, String(j.weather || "").toLowerCase(), j.weatherChanged ? "yes" : "no", wp.path, wp.first || "",
    raceDelta, cleanDelta, wear === null ? "" : wear, (isFinite(stops) && stops > 0) || spike ? "yes" : "no", pos === null ? "" : pos, fuel.per_lap === null || fuel.per_lap === undefined ? "" : fuel.per_lap,
    (contacts || 0) > 0 || (dmg || 0) > 0 || dnf.indexOf("yes") === 0 ? 1 : 0, JSON.stringify(acc), String(ctx.tag || ctx.campaign || ""), Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm")];
}
function factsSheet_(ss) {
  var sh = ss.getSheetByName(FACTS_TAB);
  if (!sh) { sh = ss.insertSheet(FACTS_TAB); sh.getRange(1, 1, 1, FACTS_HEADER.length).setValues([FACTS_HEADER]); try { sh.hideSheet(); } catch (e) {} try { sh.setFrozenRows(1); } catch (e1) {} houseHead_(sh, 1, FACTS_HEADER.length); houseTab_(sh, "system"); }
  return sh;
}
function readFacts_(ss) {   // every facts row as an object, plus the lookup of what is there already
  var sh = ss.getSheetByName(FACTS_TAB), out = [], have = {};
  if (!sh || sh.getLastRow() < 2) return { rows: out, have: have };
  sh.getRange(2, 1, sh.getLastRow() - 1, FACTS_HEADER.length).getValues().forEach(function (r) {
    if (String(r[0]) === "" && String(r[1]) === "") return;
    var rid = String(r[FX["Race ID"]]), drv = String(r[FX["Driver"]]);
    have[rid + "|" + drv] = 1;
    var lw = {}; try { lw = JSON.parse(String(r[FX["Lap delta by weather"]]) || "{}"); } catch (e) {}
    var rd = num_(r[FX["Race delta (s)"]]), cd = num_(r[FX["Clean delta (s)"]]), laps = num_(r[FX["Race laps"]]) || 0;
    out.push({ race: rid, driver: drv, map: String(r[FX["Map"]]), key: String(r[FX["Setup key"]]), laps: laps, weather: String(r[FX["Weather"]]), changed: String(r[FX["Weather changed"]]) === "yes", path: String(r[FX["Weather path"]]),
      first: num_(r[FX["First change lap"]]), m: rd !== null ? rd : (cd !== null && laps ? r3_(cd * laps) : null), rd: rd, clean: cd, fuel: num_(r[FX["Fuel per lap"]]), wear: num_(r[FX["Tyre wear end %"]]), pitted: String(r[FX["Pitted"]]) === "yes", pos: num_(r[FX["Finish pos"]]),
      dirty: Number(r[FX["Disturbed"]]) === 1, lapwx: lw, tag: String(r[FX["Tag"]]) });
  });
  return { rows: out, have: have };
}
function addFacts_(ss, rows) {   // append facts rows that are not there yet (race + driver is the identity); returns how many were added
  if (!rows.length) return 0;
  var sh = factsSheet_(ss), cur = readFacts_(ss), add = [];
  rows.forEach(function (r) { var k = r[FX["Race ID"]] + "|" + r[FX["Driver"]]; if (cur.have[k]) return; cur.have[k] = 1; add.push(r); });
  if (add.length) { var at = Math.max(sh.getLastRow(), 1) + 1; ensureRows_(sh, at + add.length); sh.getRange(at, 1, add.length, FACTS_HEADER.length).setNumberFormat("@").setValues(add); }
  return add.length;
}
function keyOfRow_(row) {   // the 20-part setup key of a run tab row: the 16 setup cells, then car type, strategy, pace mode and defend from the tail
  var p = [], i;
  for (i = 1; i <= 16; i++) p.push(String(row[i] === undefined || row[i] === null ? "" : row[i]).trim());
  for (i = 35; i <= 38; i++) p.push(String(row[i] === undefined || row[i] === null ? "" : row[i]).trim());
  return p.join("|");
}

// ---- reading the facts back: statistics of one factor of the setup, and the whole guide of one map
function metricStats_(vals) { var v = vals.slice(), n = v.length; return { n: n, med: r3_(med_(v)), sd: n >= 2 ? r3_(sd_(v)) : null }; }
function field_(key, i) { var p = String(key).split("|"); return String(p[i] === undefined ? "" : p[i]).trim().toLowerCase(); }
function normField_(i, v) { v = String(v || "").trim().toLowerCase(); if (i === 18 && v === "neutral") v = "balanced"; return v; }
// How a setup factor (field i of the key: 10 tyre compound, 16 chassis, 17 strategy, 18 pace mode, 19 defend) changes the result. When some build was run with several values of the factor (and nothing else changed),
// the comparison is made on that build only ("controlled"); otherwise every run is grouped by the value ("all runs", weaker: other inputs differ between the groups).
function factor_(runs, idx) {
  var usable = runs.filter(function (f) { return f.m !== null && !f.dirty; });
  if (usable.length < 2) usable = runs.filter(function (f) { return f.m !== null; });
  var byRest = {}, all = {};
  usable.forEach(function (f) {
    var p = String(f.key).split("|"); while (p.length < 20) p.push("");
    var v = normField_(idx, p[idx]); if (!v) return;
    p[idx] = "*"; var rest = p.map(function (x) { return String(x).trim().toLowerCase(); }).join("|");
    var g = byRest[rest] || (byRest[rest] = { vals: {}, n: 0 }); (g.vals[v] = g.vals[v] || []).push(f.m); g.n++;
    (all[v] = all[v] || []).push(f.m);
  });
  var best = null;
  Object.keys(byRest).forEach(function (r) { var g = byRest[r], d = Object.keys(g.vals).length; if (best === null || d > best.d || (d === best.d && g.n > best.n)) best = { d: d, n: g.n, g: g.vals }; });
  var basis = best && best.d >= 2 ? "controlled" : "all runs", src = basis === "controlled" ? best.g : all;
  var rows = Object.keys(src).map(function (v) { var s = metricStats_(src[v]); s.v = v; return s; }).sort(function (a, b) { return a.med - b.med; });
  var verdict = "none";
  if (rows.length === 1) verdict = "only one tested";
  else if (rows.length > 1) {
    var sds = rows.filter(function (r) { return r.sd !== null; }).map(function (r) { return r.sd; }), noise = sds.length ? Math.sqrt(sum_(sds.map(function (x) { return x * x; })) / sds.length) : null;
    verdict = rows[0].n < GUIDE_MIN_N ? "thin" : (rows[1].med - rows[0].med) > (noise === null ? 0.3 : noise) ? "clear" : "close";
  }
  return { basis: basis, rows: rows, best: rows.length ? rows[0].v : "", verdict: verdict };
}
function tyreText_(v) { v = String(v || ""); return v ? v.charAt(0).toUpperCase() + v.slice(1) : ""; }
function guideFor_(facts, map) {
  var runs = facts.filter(function (f) { return f.map.toLowerCase() === String(map).toLowerCase(); }), races = {}, lapsSeen = {}, wxSeen = {};
  runs.forEach(function (f) { races[f.race] = 1; if (f.laps) lapsSeen[f.laps] = (lapsSeen[f.laps] || 0) + 1; if (f.weather) wxSeen[f.weather] = (wxSeen[f.weather] || 0) + 1; });
  var g = { map: map, runs: runs.length, races: Object.keys(races).length, laps: Object.keys(lapsSeen).map(Number).sort(function (a, b) { return a - b; }).map(function (n) { return { laps: n, runs: lapsSeen[n] }; }),
    weather: Object.keys(wxSeen).sort().map(function (w) { return { state: w, runs: wxSeen[w] }; }) };
  // best build overall: the lowest median paired result among builds with enough runs (a single lucky run does not count)
  var byKey = {};
  runs.filter(function (f) { return f.m !== null && !f.dirty && !f.changed; }).forEach(function (f) { (byKey[f.key] = byKey[f.key] || []).push(f.m); });
  var cand = Object.keys(byKey).map(function (k) { var s = metricStats_(byKey[k]); s.key = k; return s; }), pool = cand.filter(function (c) { return c.n >= PUBLISH_MIN_RUNS; });
  if (!pool.length) pool = cand.filter(function (c) { return c.n >= GUIDE_MIN_N; });
  pool.sort(function (a, b) { return (a.med + (a.sd === null ? 1 : a.sd / Math.sqrt(a.n))) - (b.med + (b.sd === null ? 1 : b.sd / Math.sqrt(b.n))); });
  if (pool.length) {
    var b = pool[0], p = b.key.split("|");
    g.best = { key: b.key, n: b.n, median: b.med, thin: b.n < PUBLISH_MIN_RUNS, car: p.slice(0, 4), driver: p.slice(4, 10), crew: p.slice(12, 16), tyre: tyreText_(p[10]), fuelLaps: p[11] || "", chassis: p[16] || "", strategy: p[17] || "", pace: p[18] || "", defend: p[19] || "" };
  }
  // tyres: compound by race length (4, 6, 8, 10 and any other length seen), on races without a weather change
  var lens = RANKED_LAPS.slice(); g.laps.forEach(function (l) { if (lens.indexOf(l.laps) < 0) lens.push(l.laps); }); lens.sort(function (a, b) { return a - b; });
  g.tyres = lens.map(function (L) {
    var at = runs.filter(function (f) { return f.laps === L; }), steady = at.filter(function (f) { return !f.changed; }), use = steady.filter(function (f) { return f.m !== null; }).length >= 2 ? steady : at, fc = factor_(use, 10), wear = {}, pit = {};
    use.forEach(function (f) { var c = field_(f.key, 10); if (!c) return; if (f.wear !== null) (wear[c] = wear[c] || []).push(f.wear); (pit[c] = pit[c] || []).push(f.pitted ? 1 : 0); });
    return { laps: L, runs: at.length, basis: fc.basis, best: tyreText_(fc.best), verdict: fc.verdict, rows: fc.rows.map(function (r) { return { tyre: tyreText_(r.v), n: r.n, delta: r.med, sd: r.sd, wear: wear[r.v] ? r3_(med_(wear[r.v])) : null, pitted: pit[r.v] ? Math.round(100 * sum_(pit[r.v]) / pit[r.v].length) : null }; }) };
  });
  // modes: strategy, pace mode, defend and chassis
  var st = runs.filter(function (f) { return !f.changed; }), pool2 = st.filter(function (f) { return f.m !== null; }).length >= 3 ? st : runs;
  g.modes = [["Strategy", 17], ["Pace mode", 18], ["Defend", 19], ["Chassis", 16]].map(function (m) { var fc = factor_(pool2, m[1]); return { name: m[0], basis: fc.basis, best: fc.best, verdict: fc.verdict, rows: fc.rows.map(function (r) { return { v: r.v, n: r.n, delta: r.med, sd: r.sd }; }) }; });
  // weather: lap by lap against the other cars, per compound and weather state; and whole races whose weather changed, per path and compound
  var lv = {};
  runs.forEach(function (f) { var c = field_(f.key, 10); if (!c) return; Object.keys(f.lapwx).forEach(function (w) { var a = (lv[w] = lv[w] || {})[c] || (lv[w][c] = [0, 0]); a[0] += f.lapwx[w][0]; a[1] += f.lapwx[w][1]; }); });
  g.lapWeather = Object.keys(lv).sort().map(function (w) {
    var rows = Object.keys(lv[w]).map(function (c) { return { tyre: tyreText_(c), laps: lv[w][c][0], perLap: lv[w][c][0] ? r3_(lv[w][c][1] / lv[w][c][0]) : null }; }).filter(function (r) { return r.perLap !== null; }).sort(function (a, b) { return a.perLap - b.perLap; });
    var ok = rows.filter(function (r) { return r.laps >= 6; });
    return { state: w, best: ok.length >= 2 ? ok[0].tyre : "", rows: rows };
  });
  var ch = {};
  runs.filter(function (f) { return f.changed && f.path && f.m !== null && !f.dirty; }).forEach(function (f) { var c = field_(f.key, 10); if (!c) return; ((ch[f.path] = ch[f.path] || {})[c] = ch[f.path][c] || []).push(f.m); });
  g.changes = Object.keys(ch).sort().map(function (p) {
    var rows = Object.keys(ch[p]).map(function (c) { var s = metricStats_(ch[p][c]); return { tyre: tyreText_(c), n: s.n, delta: s.med }; }).sort(function (a, b) { return a.delta - b.delta; });
    return { path: p, runs: sum_(rows.map(function (r) { return r.n; })), best: rows.length >= 2 && rows[0].n >= GUIDE_MIN_N ? rows[0].tyre : "", rows: rows };
  });
  return g;
}
function mapListFor_(facts) {   // every recorded map: runs, races, race lengths, weather and its best build, newest data last
  var by = {};
  facts.forEach(function (f) { if (f.map) (by[f.map] = by[f.map] || []).push(f); });
  return Object.keys(by).map(function (m) { var g = guideFor_(by[m], m); return { map: m, runs: g.runs, races: g.races, laps: g.laps.map(function (l) { return l.laps; }), weather: g.weather.map(function (w) { return w.state; }), best: g.best ? tyreText_(g.best.tyre) + " " + g.best.key.split("|").slice(0, 4).join("/") : "", g: g }; })
    .sort(function (a, b) { return b.runs - a.runs || (a.map < b.map ? -1 : 1); });
}
function scenarioGuide_(ss, facts) {   // per map and weather (dry, mixed = the weather changes, wet): the released build and the current #1, so a runner that has read its lobby's forecast can pick the build that fits it
  var eng = engineAll_(ss, facts), rel = releaseState_(ss, REL_TAB), wx = releaseState_(ss, WX_REL_TAB), out = {};
  Object.keys(eng).forEach(function (mk) {
    var o = {};
    SCEN_.forEach(function (s) {
      var R = eng[mk].scen[s], top = leaderPool_(R.rows)[0], st = (s === "dry" ? rel : wx)[mk + "|" + s];
      o[s] = { runs: R.runs, released: st ? { key: st.key, release: st.rel, runs: st.runs, avg: st.avg } : null, best: top ? { key: top.key, runs: top.n, avg: r3_(top.est), uncertainty: r3_(top.se) } : null };
    });
    out[mk] = o;
  });
  return out;
}
function guideAction_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), facts = readFacts_(ss).rows, want = String(b.map || "").trim(), list = mapListFor_(facts);
  var pick = want ? list.filter(function (m) { return m.map.toLowerCase() === want.toLowerCase(); })[0] : null;
  if (b.write) { try { writeGuideTab_(ss, list); } catch (e) { return { ok: false, error: "guide tab: " + e }; } try { writeKeysTab_(ss, list); } catch (e9) { return { ok: false, error: "key builds tab: " + e9 }; } try { writeLeadersTab_(ss, facts); } catch (e10) {} }
  var scen = {}; try { scen = scenarioGuide_(ss, facts); } catch (e11) {}
  return { ok: true, version: ALPHA_, maps: list.map(function (m) { return { map: m.map, runs: m.runs, races: m.races, laps: m.laps, weather: m.weather, best: m.best, tyres: RANKED_LAPS.map(function (L) { var t = m.g.tyres.filter(function (x) { return x.laps === L; })[0]; return { laps: L, runs: t ? t.runs : 0, best: t && t.best ? t.best : "", verdict: t ? t.verdict : "none" }; }), forecast: scen[mapKey_(m.map)] || null }; }), guide: pick ? pick.g : (want ? null : (list[0] ? list[0].g : null)), wrote: !!b.write };
}
// ---- the "Map guide" tab: an index of every recorded map, then one block per map (setup, tyres per race length, modes, weather)
function writeGuideTab_(ss, list) {
  var sh = ss.getSheetByName(GUIDE_TAB) || ss.insertSheet(GUIDE_TAB), rows = [], titles = [], put = function (r, title) { if (title) titles.push(rows.length + 1); rows.push(r); }, W = 9;
  var pad = function (a) { a = a.slice(); while (a.length < W) a.push(""); return a.slice(0, W); }, sg = function (x) { return x === null || x === undefined ? "" : (x > 0 ? "+" : "") + x; };
  put(pad(["Map guide: built from the Run facts tab by the sheet script (action mapguide / rebuild). Deltas are seconds per race against the other cars on the same race: lower is better."]), true);
  put(pad(["Updated (UTC)", Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm")]));
  put(pad([]));
  put(pad(["ALL RECORDED MAPS"]), true);
  put(pad(["Map", "Runs", "Races", "Race lengths seen", "Weather seen", "Best build (tyre, car points)", "Best tyre at 4 / 6 / 8 / 10 laps"]), true);
  list.forEach(function (m) { put(pad([m.map, m.runs, m.races, m.laps.join(", "), m.weather.join(", "), m.best, RANKED_LAPS.map(function (L) { var t = m.g.tyres.filter(function (x) { return x.laps === L; })[0]; return t && t.best ? t.best + (t.verdict === "clear" ? "" : " (" + t.verdict + ")") : "?"; }).join(" / ")])); });
  list.forEach(function (m) {
    var g = m.g;
    put(pad([])); put(pad([g.map.toUpperCase(), g.runs + " runs", g.races + " races"]), true);
    if (g.best) {
      put(pad(["Best build", "n=" + g.best.n + (g.best.thin ? " (few runs)" : ""), "median " + sg(g.best.median) + " s"]), true);
      put(pad(["Car (Engine / Handling / Aero / Reliability)", g.best.car.join(" / ")])); put(pad(["Driver (Pace / Focus / Control / Craft / Intel / Nerve)", g.best.driver.join(" / ")])); put(pad(["Pit crew (Tire / Fuel / Mechanic / Composure)", crewTxt_(g.best.crew)]));
      put(pad(["Tyre / fuel laps", (g.best.tyre || "?") + " / " + (g.best.fuelLaps || "auto")])); put(pad(["Chassis / strategy / pace / defend", [g.best.chassis, g.best.strategy, g.best.pace, g.best.defend].map(function (x) { return x || "?"; }).join(" / ")]));
      put(pad(["Setup key", g.best.key]));
    } else put(pad(["Best build", "not enough runs yet"]));
    put(pad(["TYRES BY RACE LENGTH", "Basis", "Best", "Tyre", "Runs", "Delta (s)", "Wear end %", "Pitted %"]), true);
    g.tyres.forEach(function (t) {
      if (!t.rows.length) { put(pad([t.laps + " laps", t.runs ? "no usable runs" : "no runs", "?"])); return; }
      t.rows.forEach(function (r, i) { put(pad([i === 0 ? t.laps + " laps" : "", i === 0 ? t.basis : "", i === 0 ? t.best + " (" + t.verdict + ")" : "", r.tyre, r.n, sg(r.delta), r.wear === null ? "" : r.wear, r.pitted === null ? "" : r.pitted])); });
    });
    put(pad(["MODES", "Basis", "Best", "Value", "Runs", "Delta (s)"]), true);
    g.modes.forEach(function (md) { if (!md.rows.length) { put(pad([md.name, "no runs"])); return; } md.rows.forEach(function (r, i) { put(pad([i === 0 ? md.name : "", i === 0 ? md.basis : "", i === 0 ? md.best + " (" + md.verdict + ")" : "", r.v, r.n, sg(r.delta)])); }); });
    put(pad(["WEATHER, LAP BY LAP", "Best tyre", "Tyre", "Laps", "Delta per lap (s)"]), true);
    if (!g.lapWeather.length) put(pad(["no per-lap weather recorded yet"]));
    g.lapWeather.forEach(function (w) { w.rows.forEach(function (r, i) { put(pad([i === 0 ? w.state : "", i === 0 ? (w.best || "?") : "", r.tyre, r.laps, sg(r.perLap)])); }); });
    put(pad(["WEATHER CHANGING DURING THE RACE", "Best tyre", "Tyre", "Runs", "Delta per race (s)"]), true);
    if (!g.changes.length) put(pad(["no race with a weather change yet"]));
    g.changes.forEach(function (c) { c.rows.forEach(function (r, i) { put(pad([i === 0 ? c.path.replace(/>/g, " then ") : "", i === 0 ? (c.best || "?") : "", r.tyre, r.n, sg(r.delta)])); }); });
  });
  ensureRows_(sh, rows.length + 5);
  if (sh.getMaxColumns() < W) sh.insertColumnsAfter(sh.getMaxColumns(), W - sh.getMaxColumns());
  var last = sh.getLastRow(); if (last > 0) { try { sh.getRange(1, 1, last, W).clearContent(); } catch (e0) { sh.getRange(1, 1, last, W).setValues(Array.apply(null, Array(last)).map(function () { return pad([]); })); } }
  sh.getRange(1, 1, rows.length, W).setValues(rows);
  titles.forEach(function (r) { try { sh.getRange(r, 1, 1, W).setFontWeight("bold"); } catch (e) {} });
  houseTab_(sh, "guide");
  return rows.length;
}

// ---- rebuild: the history of a workbook worked out again from what is stored in it. Safe to repeat; it only fills blanks, adds missing facts rows and Map intel rows, and never touches setup cells, plan columns or the Raw JSON.
var REBUILD_CHUNK = 120, REBUILD_BUDGET_MS = 25000;   // one call works for about this long (the script lock is held meanwhile); the recorder calls again until it says done
function isRunTab_(w) { return w.getLastRow() >= 1 && w.getRange(1, 35).getValue() === "Race ID" && String(w.getRange(1, 1).getValue()).trim() === "Run #"; }
function blank_(v) { return v === undefined || v === null || String(v).trim() === ""; }
function rebuildRow_(row, mapName) {   // -> {facts, fill: {colIndex: value}} for one run tab row (0-based indexes), or null when the row has no readable Raw JSON
  var raw = row[23], j;
  if (blank_(raw)) return null;
  try { j = JSON.parse(String(raw)); } catch (e) { return null; }
  if (!j || typeof j !== "object") return null;
  var fill = {}, set = function (i, v) { if (blank_(row[i]) && v !== null && v !== undefined && String(v) !== "") { fill[i] = v; row[i] = v; } };
  var mine = (j.times || []).map(function (x) { return isTime_(x) ? Number(x) : null; }), cm = clean_(mine);
  var oc = Object.keys(j.others || {}).map(function (n) { return clean_((j.others[n] || []).map(function (x) { return isTime_(x) ? Number(x) : null; })).median; }).filter(function (x) { return x !== null; });
  set(26, j.weather); set(27, j.weatherChanged === undefined ? "" : (j.weatherChanged ? "yes" : "no")); set(28, oc.length ? r3_(med_(oc)) : ""); set(29, cm.n); set(30, cm.median === null ? "" : cm.median); set(31, cm.slope === null ? "" : cm.slope);
  var su = j.setup || {}, fu = j.fuel || {}, nit = j.nitro || {}, res = j.result || {};
  set(34, j.race); set(35, su["Car type"]); set(36, su["Strategy"]); set(37, su["Pace mode"]); set(38, su["Defend"]); set(39, nit.uses); set(40, nit.where);
  set(41, fu.start); set(42, fu.end); set(43, fu.used); set(44, fu.per_lap); set(45, fu.added); set(46, fu.by_lap);
  set(62, res.Pos); set(63, res["Gap to winner"]); set(64, res.DNF ? "yes" : (res.Pos !== undefined && res.Pos !== null ? "no" : ""));
  return { facts: factsOf_(j, keyOfRow_(row), row.slice(34), mapName), fill: fill, raw: j, row: row };
}
function intelFromRows_(rows) {
  var a = { races: {}, laps: "", fastest: null, by: "", weather: {}, last: "" };
  rows.forEach(function (x) {
    var j = x.raw, rid = String(j.race || ""); if (rid) { a.races[rid] = 1; a.last = rid; }
    if (Number(j.laps)) a.laps = Number(j.laps);
    (j.weatherByLap || []).concat([j.weather]).forEach(function (w) { w = String(w || "").trim(); if (w && w !== "unknown") a.weather[w] = 1; });
    var all = [[j.driver, j.times]].concat(Object.keys(j.others || {}).map(function (n) { return [n, j.others[n]]; }));
    all.forEach(function (p) { (p[1] || []).forEach(function (t) { if (isTime_(t) && (a.fastest === null || Number(t) < a.fastest)) { a.fastest = r3_(Number(t)); a.by = String(p[0] || ""); } }); });
  });
  return a;
}
// alpha.83: the one-time back-fill of the race deltas lastLapFromGap_ can now recover. It works out each stored run's race delta again from its Raw JSON and writes ONLY a Race delta cell that is blank in the
// Run facts tab. No other facts cell, no setup key and nothing in the run tabs is touched (a full rebuild would also rebuild the setup keys, and those can differ from the stored ones). Safe to repeat; it
// resumes where it stopped. From the Apps Script editor run backfillDeltas (repeat until done is true); the recorder may also call action "deltas".
function deltaFixAction_(b) {
  b = b || {};
  var t0 = new Date().getTime(), ss = SpreadsheetApp.getActiveSpreadsheet(), props = PropertiesService.getScriptProperties(), budget = Math.min(Number(b.budget) || REBUILD_BUDGET_MS, 270000);
  if (!isRig_(ss)) return { ok: false, error: "not a test workbook" };
  var fs = ss.getSheetByName(FACTS_TAB), sum = { ok: true, tabs: 0, read: 0, blank: 0, patched: 0, remaining: 0, errors: [], done: false, version: ALPHA_ };
  if (!fs || fs.getLastRow() < 2) { sum.done = true; return sum; }
  if (b.force) props.setProperty("DELTA_CURSOR", "");
  var cur = {}; try { cur = JSON.parse(props.getProperty("DELTA_CURSOR") || "{}") || {}; } catch (e) { cur = {}; }
  var nF = fs.getLastRow() - 1, ids = fs.getRange(2, 1, nF, 2).getValues(), dcol = fs.getRange(2, FX["Race delta (s)"] + 1, nF, 1).getValues(), ix = {};
  ids.forEach(function (r, i) { ix[String(r[0]) + "|" + String(r[1])] = i; });
  var want = String(b.map || "").trim().toLowerCase(), tabs = ss.getSheets().filter(function (w) { return isRunTab_(w) && (!want || w.getName().toLowerCase() === want); }), left = 0;
  sum.tabs = tabs.length;
  for (var ti = 0; ti < tabs.length; ti++) {
    var ws = tabs[ti], name = ws.getName(), last = ws.getLastRow(), at = Number(cur[name]) || 2, lo = -1, hi = -1;
    while (at <= last && new Date().getTime() - t0 < budget) {
      var n = Math.min(REBUILD_CHUNK, last - at + 1), block = ws.getRange(at, 1, n, 35).getValues();
      block.forEach(function (row, k) {
        var raw = row[23]; if (blank_(raw)) return;
        try {
          var f = factsOf_(String(raw), "", row.slice(34), name), pos = ix[String(f[0]) + "|" + String(f[1])];
          if (pos === undefined) return;
          sum.read++;
          if (String(dcol[pos][0]) !== "") return;
          sum.blank++;
          if (f[FX["Race delta (s)"]] === "") return;
          dcol[pos][0] = f[FX["Race delta (s)"]]; sum.patched++; lo = lo < 0 ? pos : Math.min(lo, pos); hi = Math.max(hi, pos);
        } catch (e) { sum.errors.push(name + " row " + (at + k) + ": " + e); }
      });
      at += n;
      if (lo >= 0) { try { fs.getRange(2 + lo, FX["Race delta (s)"] + 1, hi - lo + 1, 1).setValues(dcol.slice(lo, hi + 1)); lo = -1; hi = -1; } catch (ew) { sum.errors.push(name + ": " + ew); return sum; } }   // written after every chunk, so a stop loses nothing
      cur[name] = at;
    }
    if (at <= last) left += last - at + 1;
    cur[name] = at;
  }
  props.setProperty("DELTA_CURSOR", JSON.stringify(cur));
  sum.remaining = left; sum.done = left === 0;
  if (sum.done) {
    try { var warns = []; refreshViews_(ss, warns); warns.forEach(function (w) { sum.errors.push(w); }); } catch (e4) { sum.errors.push("views: " + e4); }
    try { logChange_(ss, "Race deltas recovered", sum.patched + " blank race deltas filled from the game's gap to the winner (alpha.83)"); } catch (e5) {}
  }
  return sum;
}
function backfillDeltas() { var lock = LockService.getScriptLock(); lock.waitLock(30000); try { var r = deltaFixAction_({ budget: 270000 }); Logger.log(JSON.stringify(r)); return r; } finally { lock.releaseLock(); } }   // run this one from the Apps Script editor
function rebuildAction_(b) {
  var t0 = new Date().getTime(), ss = SpreadsheetApp.getActiveSpreadsheet(), props = PropertiesService.getScriptProperties(), budget = Math.min(Number(b.budget) || REBUILD_BUDGET_MS, 240000);
  if (!isRig_(ss)) return { ok: false, error: "not a test workbook" };
  if (b.force) { props.deleteProperty ? props.deleteProperty("REBUILD_CURSOR") : props.setProperty("REBUILD_CURSOR", ""); var fs0 = ss.getSheetByName(FACTS_TAB); if (fs0 && fs0.getLastRow() > 1) fs0.getRange(2, 1, fs0.getLastRow() - 1, FACTS_HEADER.length).clearContent(); }
  var cur = {}; try { cur = JSON.parse(props.getProperty("REBUILD_CURSOR") || "{}") || {}; } catch (e) { cur = {}; }
  var want = String(b.map || "").trim().toLowerCase(), tabs = ss.getSheets().filter(function (w) { return isRunTab_(w) && (!want || w.getName().toLowerCase() === want); });
  var sum = { ok: true, tabs: tabs.length, rows: 0, filled: 0, facts: 0, intel: 0, errors: [], done: false };
  var left = 0, intelSh = ss.getSheetByName("Map intel"), cols = TAIL_HEADER.length + 35;
  for (var ti = 0; ti < tabs.length; ti++) {
    var ws = tabs[ti], name = ws.getName(), last = ws.getLastRow(), at = Number(cur[name]) || 2, seen = [];
    while (at <= last && new Date().getTime() - t0 < budget) {
      var n = Math.min(REBUILD_CHUNK, last - at + 1), block = ws.getRange(at, 1, n, Math.min(Math.max(ws.getMaxColumns(), 47), cols)).getValues(), facts = [], touched = {};
      block.forEach(function (row, k) {
        try {
          while (row.length < cols) row.push("");
          var r = rebuildRow_(row, name); if (!r) return;
          seen.push(r); facts.push(r.facts); sum.rows++;
          var ids = Object.keys(r.fill).map(Number); if (ids.length) { touched[k] = ids; sum.filled += ids.length; }
        } catch (e) { sum.errors.push(name + " row " + (at + k) + ": " + e); }
      });
      [[26, 31], [34, 46], [62, 64]].forEach(function (sg) {   // the blanks that were filled are written back in at most three blocks per chunk; these columns hold values only (no formulas)
        var ks = Object.keys(touched).map(Number).filter(function (k) { return touched[k].some(function (c) { return c >= sg[0] && c <= sg[1]; }); }).sort(function (x, y) { return x - y; });
        if (!ks.length) return;
        var vals = block.slice(ks[0], ks[ks.length - 1] + 1).map(function (r) { return r.slice(sg[0], sg[1] + 1); });
        try { ws.getRange(at + ks[0], sg[0] + 1, vals.length, sg[1] - sg[0] + 1).setValues(vals); } catch (ew) { sum.errors.push(name + ": " + ew); }
      });
      try { sum.facts += addFacts_(ss, facts); } catch (e2) { sum.errors.push("facts: " + e2); }
      at += n; cur[name] = at;
      if (intelSh && seen.length) { try { sum.intel += fillIntel_(intelSh, name, intelFromRows_(seen)); } catch (e3) { sum.errors.push("intel: " + e3); } seen = []; }
    }
    if (at <= last) left += last - at + 1;
    cur[name] = at;
  }
  props.setProperty("REBUILD_CURSOR", JSON.stringify(cur));
  sum.remaining = left; sum.done = left === 0; sum.version = ALPHA_;
  if (sum.done) { try { var warns = []; refreshViews_(ss, warns); sum.guide = true; sum.keys = true; sum.leaders = true; warns.forEach(function (w) { sum.errors.push(w); }); } catch (e4) { sum.errors.push("views: " + e4); } try { logChange_(ss, "History rebuilt", sum.rows + " rows read, " + sum.filled + " blank cells filled, " + sum.facts + " facts rows added"); } catch (e5) {} }
  return sum;
}
function fillIntel_(intelSh, map, a) {   // a map with run rows but no (or a partly blank) Map intel row gets it; existing numbers are only improved (a lower fastest lap, more weather states), never replaced
  var iv = intelSh.getLastRow() >= 2 ? intelSh.getRange(2, 1, intelSh.getLastRow() - 1, INTEL_COLS).getValues() : [], at = -1;
  for (var k = 0; k < iv.length; k++) if (String(iv[k][0]).trim().toLowerCase() === map.trim().toLowerCase()) { at = k; break; }
  var row = at >= 0 ? iv[at].slice() : [map, "", "", "", 0, "", "", "", "", "", ""], before = JSON.stringify(row);
  var wx = String(row[8]).split(", ").filter(String); Object.keys(a.weather).forEach(function (w) { if (wx.indexOf(w) < 0) wx.push(w); });
  if (blank_(row[3]) && a.laps) row[3] = a.laps;
  if ((Number(row[4]) || 0) < Object.keys(a.races).length) row[4] = Object.keys(a.races).length;
  if (blank_(row[5]) && a.last) row[5] = a.last;
  if (a.fastest !== null && (blank_(row[6]) || a.fastest < Number(row[6]))) { row[6] = a.fastest; row[7] = a.by; }
  row[8] = wx.join(", ");
  if (JSON.stringify(row) === before) return 0;
  intelSh.getRange(at >= 0 ? at + 2 : iv.length + 2, 1, 1, INTEL_COLS).setValues([row]);
  return 1;
}

// ---- planner addition: race-length coverage. The hill-climbing rounds above never change the race length (a room's length is fixed when it is made), so the tyre choice for 4, 6, 8 and 10 laps would never be tested.
// Each round, once calibration is done, a few extra rows run the leader's build on each tyre compound at each ranked race length that has fewer than COVER_MIN runs. Column H of the plan row carries the length.
var COVER_MIN = 2, COVER_CELLS = 2;
function coverRows_(ss, runs, rows, mapName) {
  if (rows.some(function (r) { return String(r[1]) === "CAL"; })) return [];
  var sr = stable_(runs), st = stats_(sr, noiseFloor_(sr)), lead = leader_(st);
  if (!lead) return [];
  var p = lead.split("|"); if (p.length < 16 || !String(p[10]).trim()) return [];
  var lower = p[10] === p[10].toLowerCase(), facts = readFacts_(ss).rows.filter(function (f) { return f.map.toLowerCase() === String(mapName).toLowerCase() && !f.dirty; });
  var restOf = function (k) { var q = String(k).split("|"); while (q.length < 20) q.push(""); q[10] = "*"; return q.map(function (x) { return String(x).trim().toLowerCase(); }).join("|"); };
  var mine = restOf(lead), cells = [];
  RANKED_LAPS.forEach(function (L) {
    COMPOUNDS_.forEach(function (c) {
      var n = facts.filter(function (f) { return f.laps === L && restOf(f.key) === mine && field_(f.key, 10) === c; }).length;
      var q = p.slice(); q[10] = lower ? c : tyreText_(c);
      if (n < COVER_MIN) cells.push({ L: L, c: c, n: n, key: q.join("|") });
    });
  });
  cells.sort(function (a, b) { return a.n - b.n || a.L - b.L || COMPOUNDS_.indexOf(a.c) - COMPOUNDS_.indexOf(b.c); });
  var rnd = rows.length ? rows[0][0] : 1, n0 = rows.length, out = [];
  cells.slice(0, COVER_CELLS).forEach(function (x) {
    for (var i = x.n; i < COVER_MIN; i++) { n0++; out.push([rnd, "R" + rnd + "-" + n0, x.key, describe_(lead, x.key) || "none (leader)", "Coverage: " + tyreText_(x.c) + " at " + x.L + " laps (" + x.n + " run(s) so far)", "Pending", mapName, x.L]); }
  });
  return out;
}
// ---- the "Key builds" tab: one row for EVERY map the workbook knows about (run facts, Plan, Map intel), so the ranked sheet fills as the plan fills.
// A map with no runs yet still gets its row ("Planned" or "Not tested yet"); a map with enough runs shows its best build and the tyre for 4 / 6 / 8 / 10 laps.
var KEYS_TAB = "Key builds", KEYS_W = 18, KEY_ORDER_ = { "Key build ready": 0, "Provisional": 1, "Testing": 2, "Planned": 3, "Not tested yet": 4 }, MAP_NOISE_ = ["circuit", "international", "autodromo", "de", "del", "the", "gp", "grand", "prix"];
function mapKey_(name) {   // "Albert Park Circuit" and "Albert Park" are the same map; accents and filler words do not count
  var s = String(name || "").toLowerCase();
  try { s = s.normalize("NFD").replace(/[̀-ͯ]/g, ""); } catch (e) {}
  return s.replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(function (w) { return w && MAP_NOISE_.indexOf(w) < 0; }).join(" ");
}
function planCounts_(ss) {   // map (as the Plan names it) -> { name, done, waiting }; superseded rows do not count
  var sh = ss.getSheetByName("Plan"), by = {};
  if (!sh || sh.getLastRow() < PLAN_FIRST) return by;
  sh.getRange(PLAN_FIRST, 1, sh.getLastRow() - PLAN_FIRST + 1, 8).getValues().forEach(function (r) {
    var m = String(r[6] || "").trim(); if (!m || !String(r[2] || "").trim()) return;
    var c = by[mapKey_(m)] || (by[mapKey_(m)] = { name: m, done: 0, waiting: 0 }), s = String(r[5] || "").trim().toLowerCase();
    if (s.indexOf("done") === 0) c.done++; else if (s.indexOf("superseded") !== 0 && s.indexOf("skip") !== 0) c.waiting++;
  });
  return by;
}
function knownMaps_(ss, recorded, plan) {   // every map name the workbook has heard of, once each: recorded maps, then the Plan's, then Map intel's
  var seen = {}, out = [], add = function (m) { m = String(m || "").trim(); var k = mapKey_(m); if (!k || seen[k]) return; seen[k] = 1; out.push(m); };
  recorded.forEach(add);
  Object.keys(plan).forEach(function (k) { add(plan[k].name); });
  var intel = ss.getSheetByName("Map intel");
  if (intel && intel.getLastRow() >= 2) intel.getRange(2, 1, intel.getLastRow() - 1, 1).getValues().forEach(function (r) { add(r[0]); });
  return out;
}
function releasedBest_(st) {   // a Release row (alpha.82: the Key builds tab follows it) -> the same shape as the Map guide's best build
  var p = String(st.key || "").split("|");
  return { key: st.key, n: st.runs || 0, median: st.avg === null || st.avg === undefined ? null : st.avg, thin: false, released: st.rel || 1, car: p.slice(0, 4), driver: p.slice(4, 10), crew: p.slice(12, 16), tyre: tyreText_(p[10]), fuelLaps: p[11] || "", chassis: p[16] || "", strategy: p[17] || "", pace: p[18] || "", defend: p[19] || "" };
}
function keyBuildRows_(ss, list) {
  var plan = planCounts_(ss), byMap = {}, sg = function (x) { return x === null || x === undefined ? "" : (x > 0 ? "+" : "") + x; }, relState = {};
  try { relState = releaseState_(ss, REL_TAB) || {}; } catch (eR) {}   // the dry release is the one ranking the app and the Ranked tab use; this tab shows the same build
  list.forEach(function (m) { byMap[mapKey_(m.map)] = m; });
  var rows = knownMaps_(ss, list.map(function (m) { return m.map; }), plan).map(function (name) {
    var m = byMap[mapKey_(name)], g = m && m.g, pc = plan[mapKey_(name)], best = g && g.best, rs = relState[mapKey_(name) + "|dry"], released = !!(rs && rs.key);
    if (released) best = releasedBest_(rs);   // the released dry build, not the older Map guide ranking
    var status = best ? (released ? "Key build ready" : "Provisional") : (g && g.runs ? "Testing" : (pc && pc.done + pc.waiting ? "Planned" : "Not tested yet"));
    var tyre = function (L) { var t = g && g.tyres.filter(function (x) { return x.laps === L; })[0]; return t && t.best ? t.best + (t.verdict === "clear" ? "" : " (" + t.verdict + ")") : (g && g.runs ? "?" : ""); };
    var wx = g ? g.lapWeather.filter(function (w) { return w.best; }).map(function (w) { return w.state + ": " + w.best; }).concat(g.changes.filter(function (c) { return c.best; }).map(function (c) { return c.path.replace(/>/g, " then ") + ": " + c.best; })).join("; ").slice(0, 240) : "";
    return { rank: KEY_ORDER_[status], name: name, cells: [name, status, g ? g.runs + " runs / " + g.races + " races" : "", pc ? pc.done + " done, " + pc.waiting + " waiting" : "",
      best ? best.car.join(" / ") : "", best ? best.driver.join(" / ") : "", best ? crewTxt_(best.crew) : "", best ? best.tyre || "?" : "", best ? best.fuelLaps || "auto" : "",
      best ? [best.chassis, best.strategy, best.pace, best.defend].map(function (x) { return x || "?"; }).join(" / ") : "", tyre(4), tyre(6), tyre(8), tyre(10), wx,
      best ? (released ? "Release " + best.released + ": n=" + best.n + ", " + sg(best.median === null ? null : r3_(best.median)) + " s/lap vs the other car" : "Not released yet: n=" + best.n + ", median " + sg(best.median) + " s") : "", best ? best.key : "", Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm")] };
  });
  rows.sort(function (a, b) { return a.rank - b.rank || (a.name.toLowerCase() < b.name.toLowerCase() ? -1 : 1); });
  return rows.map(function (r) { return r.cells; });
}
function writeKeysTab_(ss, list) {
  var sh = ss.getSheetByName(KEYS_TAB) || ss.insertSheet(KEYS_TAB), body = keyBuildRows_(ss, list), W = KEYS_W;
  var pad = function (a) { a = a.slice(); while (a.length < W) a.push(""); return a.slice(0, W); };
  var rows = [pad(["Key builds: one row per map, rebuilt by the sheet script from the Run facts, Plan and Map intel tabs. A map appears as soon as it is in the Plan or has a run; the best build needs 3 or more runs (2 shows as Provisional)."]),
    pad(["Updated (UTC)", Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), "Tyre columns: best compound (and pace mode) for that race length; ? means not enough runs of that length yet. Weather: best tyre per weather state."]), pad([]),
    pad(["Map", "Status", "Runs", "Plan progress", "Car (Engine / Handling / Aero / Reliability)", "Driver (Pace / Focus / Control / Craft / Intel / Nerve)", "Pit crew (Tire / Fuel / Mechanic / Composure)", "Tyre", "Fuel laps", "Chassis / strategy / pace / defend",
      "4 lap tyres", "6 lap tyres", "8 lap tyres", "10 lap tyres", "Weather", "Evidence", "Setup key", "Updated (UTC)"])].concat(body.map(pad));
  ensureRows_(sh, rows.length + 5);
  if (sh.getMaxColumns() < W) sh.insertColumnsAfter(sh.getMaxColumns(), W - sh.getMaxColumns());
  var last = sh.getLastRow(); if (last > 0) { try { sh.getRange(1, 1, last, W).clearContent(); } catch (e0) { sh.getRange(1, 1, last, W).setValues(Array.apply(null, Array(last)).map(function () { return pad([]); })); } }
  sh.getRange(1, 1, rows.length, W).setValues(rows);
  try { sh.setFrozenRows(4); } catch (e) {}
  houseHead_(sh, 4, W); houseTab_(sh, "computed");
  return body.length;
}
// ---- the Findings tabs (alpha.80): each "<map> Findings" tab shows the same ranking as Leaders and Release, one block per weather, best setup first. The tab used to be a formula page with its own
// ranking (median plus spread, every run counted), which is why it could disagree; its A7 table is now written by the script. The weather table (I:K), the noise floor (J1) and the working columns (U:AB) are left as they were.
var FIND_ROWS = 15, FIND_CLEAR = 60, FIND_HEAD = ["Rank", "Setup key (Engine|Handling|Aero|Reliability|Pace|Focus|Control|Craft|Intel|Nerve|Compound|Fuel Laps|Tire|Fuel|Mechanic|Composure|Car type|Strategy|Pace mode|Defend)", "Runs", "Average lap delta (s/lap)", "Uncertainty (+/- s/lap)", "Expected (s/lap, ranked on this)", "Status", "Fuel per lap"];
function findingsRows_(e) {   // one map's engine result -> the rows of its Findings table (8 columns each)
  var rows = [], E = ENG_;
  SCEN_.forEach(function (s) {
    var R = e.scen[s]; if (!R.rows.length) return;
    var pool = leaderPool_(R.rows), rest = R.rows.filter(function (r) { return pool.indexOf(r) < 0; }), all = pool.concat(rest).slice(0, FIND_ROWS), lead = pool[0];
    rows.push(["", SCEN_NAME_[s].toUpperCase() + " RACES: " + R.runs + " runs, " + R.rows.length + " setups, run noise " + r3_(Math.sqrt(R.sig2)).toFixed(2) + " s/lap", "", "", "", "", "", ""]);
    all.forEach(function (r, i) {
      var need = Math.max(E.MIN_GAIN, E.Z * Math.sqrt(r.se * r.se + lead.se * lead.se)), st = r.n < REL_MIN_RUNS ? "Needs runs" : r.partial ? "Missing tactics" : i === 0 ? "Leader" : (r.est - lead.est) < need ? "Within noise of leader" : "Behind";
      rows.push([i + 1, r.key, r.n, r3_(r.mean), r3_(r.se), r3_(r.est), st, r.fuel === null ? "" : r3_(r.fuel)]);
    });
    rows.push(["", "", "", "", "", "", "", ""]);
  });
  if (!rows.length) rows.push(["", "No runs with a paired result yet.", "", "", "", "", "", ""]);
  return rows;
}
var FIND_NOTE = "Built by the sheet script from the Run facts, the same ranking as the Leaders and Release tabs: one block per weather, best setup first (lower is better). Do not type in this tab. Avg lap delta = seconds per lap against the other cars on the same race; Expected pulls a setup with few runs toward the map's average. The weather table on the right and the columns from U are the old working formulas and no longer decide anything.";
function writeFindings_(ss, eng) {
  var n = 0;
  ss.getSheets().forEach(function (sh) {
    var name = sh.getName(); if (!/ Findings$/.test(name) || name === "Findings template") return;
    var e = eng[mapKey_(name.replace(/ Findings$/, ""))]; if (!e) return;
    var rows = findingsRows_(e); while (rows.length < FIND_CLEAR) rows.push(["", "", "", "", "", "", "", ""]);
    rows = rows.slice(0, FIND_CLEAR);
    ensureRows_(sh, 7 + FIND_CLEAR);
    var cur = sh.getRange(7, 1, FIND_CLEAR, 8).getValues(), same = cur.length === rows.length && cur.every(function (r, i) { return r.every(function (c, j) { return String(c) === String(rows[i][j]); }); });
    if (!same) { sh.getRange(7, 1, FIND_CLEAR, 8).clearContent(); sh.getRange(7, 1, FIND_CLEAR, 8).setValues(rows); n++; }
    var hd = sh.getRange(4, 1, 1, 8).getValues()[0];   // the header and the note are written once, then only when they differ
    if (hd.some(function (c, j) { return String(c) !== String(FIND_HEAD[j]); })) sh.getRange(4, 1, 1, 8).setValues([FIND_HEAD]);
    if (String(sh.getRange(2, 1).getValue()) !== FIND_NOTE) sh.getRange(2, 1).setValue(FIND_NOTE);
  });
  return n;
}
// ---- close calls (alpha.80): when the best two setups of a map and weather are too close for the release rule to call, each gets another run until it has MAX_RUNS, so the rule can decide
var CC_PER_MAP = 4;
function closeCalls_(ss, eng) {
  var planSh = ss.getSheetByName("Plan"); if (!planSh) return 0;
  var rows = readPlan_(planSh), add = [], rnd = 1, E = ENG_;
  rows.forEach(function (r) { rnd = Math.max(rnd, num_(r[0]) || 0); });
  var live = function (r) { var s = String(r[5] || "").trim().toLowerCase(); return s.indexOf("done") !== 0 && s.indexOf("superseded") !== 0 && s.indexOf("skip") !== 0; };
  Object.keys(eng).forEach(function (mk) {
    var e = eng[mk], mine = function () { return rows.concat(add).filter(function (r) { return mapKey_(r[6]) === mk && live(r); }); }, queued = mine().filter(function (r) { return /^(RC-)/.test(String(r[1])); }).length;
    SCEN_.forEach(function (s) {
      var firm = e.scen[s].rows.filter(function (r) { return r.n >= REL_MIN_RUNS && !r.partial; });
      if (firm.length < 2) return;
      var best = firm[0], second = firm[1], need = Math.max(E.MIN_GAIN, E.Z * Math.sqrt(best.se * best.se + second.se * second.se));
      if (second.est - best.est > 2 * need) return;   // clearly apart: nothing to settle
      var gate = s === "dry" ? "" : "rain";
      [best, second].forEach(function (c) {
        if (c.n >= MAX_RUNS || queued >= CC_PER_MAP) return;
        if (mine().some(function (r) { return keysMatch_(String(r[2]).trim(), c.key) && gateOf_(r) === gate; })) return;
        add.push([rnd, "RC-" + (hash_(e.name + "|" + c.ckey + "|" + s) % 1000000) + "-1", c.key, describe_(best.key, c.key) || "none (leader)", "Close call on " + SCEN_NAME_[s].toLowerCase() + " races: " + best.n + " vs " + second.n + " runs, " + r3_(second.est - best.est).toFixed(3) + " s/lap apart", gate ? "Waiting: weather " + gate : "Pending", e.name, "", gate]);
        queued++;
      });
    });
  });
  if (!add.length) return 0;
  var from = Math.max(planSh.getLastRow(), PLAN_FIRST - 1) + 1;
  ensureRows_(planSh, from + add.length + 5);
  planSh.getRange(from, 1, add.length, 9).setValues(add);
  return add.length;
}
// ---- the Ladder tab (alpha.80): a summary of the finished ranked ladder races the "PLL Ranked v1" userscript posts into this workbook's Ranked tab (receiver: ranked_v1). Every number is counted from that tab; nothing is estimated.
var LADDER_TAB = "Ladder", LADDER_W = 11;
function ladderTime_(t) { return String(t || "").replace("T", " ").slice(0, 16); }
function ladderMean_(a) { return a.length ? r3_(sum_(a) / a.length) : ""; }
function writeLadderTab_(ss) {
  var src = ss.getSheetByName(RANKED_V1_TAB_); if (!src || src.getLastRow() < 2) return 0;
  var v = src.getRange(2, 1, src.getLastRow() - 1, RANKED_V1_HEADER_.length).getValues().filter(function (r) { return String(r[0]).trim(); });
  var R = v.map(function (r) { return { at: String(r[1]), drv: String(r[2]).trim(), track: String(r[3]).trim(), laps: num_(r[4]), pos: num_(r[5]), dnf: String(r[6]).toLowerCase() === "yes", wx: String(r[10]).trim().toLowerCase() || "unknown", car: String(r[11]).trim(), tyre: String(r[14]).trim().toLowerCase(), b: num_(r[16]), a: num_(r[17]), d: num_(r[18]) }; });
  R.sort(function (x, y) { return x.at < y.at ? -1 : x.at > y.at ? 1 : 0; });
  var W = LADDER_W, now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), rows = [], titles = [];
  var pad = function (a) { a = a.slice(); while (a.length < W) a.push(""); return a.slice(0, W); }, put = function (a, title) { if (title) titles.push(rows.length + 1); rows.push(pad(a)); }, sg = function (x) { return x === "" || x === null ? "" : (x > 0 ? "+" : "") + x; };
  var grp = function (key) { var o = {}; R.forEach(function (r) { var k = key(r); if (k) (o[k] = o[k] || []).push(r); }); return o; };
  var stat = function (a) { var f = a.filter(function (r) { return r.pos !== null && !r.dnf; }).map(function (r) { return r.pos; }), d = a.filter(function (r) { return r.d !== null; }).map(function (r) { return r.d; });
    return { n: a.length, win: a.filter(function (r) { return r.pos === 1 && !r.dnf; }).length, pod: a.filter(function (r) { return r.pos !== null && r.pos <= 3 && !r.dnf; }).length, fin: ladderMean_(f), dnf: a.filter(function (r) { return r.dnf; }).length, chg: ladderMean_(d), sumd: d.length ? sum_(d) : "" }; };
  put(["Ladder: every finished ranked race, counted from the Ranked tab of this workbook."], true);
  put(["Updated (UTC)", now, "Where the numbers come from: the 'PLL Ranked v1' userscript posts each finished ranked race (finish, laps, weather, setup, and the rating before and after taken from the game's own final data) to this workbook; the script stores it as one row in the Ranked tab. This tab only counts those rows. Nothing here is estimated."]);
  put([]);
  put(["BY DRIVER"], true); put(["Driver", "Races", "Wins", "Podiums", "Average finish", "Did not finish", "First rating", "Latest rating", "Net change", "Average change", "Last race (UTC)"], true);
  var gd = grp(function (r) { return r.drv; });
  Object.keys(gd).sort().forEach(function (k) { var a = gd[k], s = stat(a), rt = a.filter(function (r) { return r.b !== null && r.a !== null; }); put([k, s.n, s.win, s.pod, s.fin, s.dnf, rt.length ? rt[0].b : "", rt.length ? rt[rt.length - 1].a : "", rt.length ? sg(rt[rt.length - 1].a - rt[0].b) : "", sg(s.chg), ladderTime_(a[a.length - 1].at)]); });
  put([]); put(["BY TRACK"], true); put(["Track", "Races", "Wins", "Podiums", "Average finish", "Did not finish", "Average rating change", "Total rating change"], true);
  var gt = grp(function (r) { return r.track; });
  Object.keys(gt).sort(function (x, y) { return gt[y].length - gt[x].length || (x < y ? -1 : 1); }).forEach(function (k) { var s = stat(gt[k]); put([k, s.n, s.win, s.pod, s.fin, s.dnf, sg(s.chg), sg(s.sumd)]); });
  put([]); put(["BY WEATHER"], true); put(["Weather", "Races", "Wins", "Podiums", "Average finish", "Did not finish", "Average rating change", "Total rating change"], true);
  var gw = grp(function (r) { return r.wx; });
  Object.keys(gw).sort(function (x, y) { return gw[y].length - gw[x].length || (x < y ? -1 : 1); }).forEach(function (k) { var s = stat(gw[k]); put([k, s.n, s.win, s.pod, s.fin, s.dnf, sg(s.chg), sg(s.sumd)]); });
  put([]); put(["BY CAR SETUP AND START TYRE (2 or more races)"], true); put(["Car setup", "Start tyre", "Races", "Wins", "Podiums", "Average finish", "Average rating change"], true);
  var gs = grp(function (r) { return r.car ? r.car + "|" + (r.tyre || "?") : ""; });
  Object.keys(gs).filter(function (k) { return gs[k].length >= 2; }).sort(function (x, y) { return gs[y].length - gs[x].length || (x < y ? -1 : 1); }).forEach(function (k) { var s = stat(gs[k]), p = k.split("|"); put([p[0], p[1], s.n, s.win, s.pod, s.fin, sg(s.chg)]); });
  put([]); put(["RATING HISTORY (the last 30 races, newest last)"], true); put(["Recorded (UTC)", "Driver", "Track", "Weather", "Finish", "Rating before", "Rating after", "Change"], true);
  R.slice(-30).forEach(function (r) { put([ladderTime_(r.at), r.drv, r.track, r.wx, r.dnf ? "DNF" : (r.pos === null ? "" : r.pos), r.b === null ? "" : r.b, r.a === null ? "" : r.a, sg(r.d === null ? "" : r.d)]); });
  var sh = ss.getSheetByName(LADDER_TAB) || ss.insertSheet(LADDER_TAB);
  ensureRows_(sh, rows.length + 5);
  try { if (sh.getMaxColumns() < W) sh.insertColumnsAfter(sh.getMaxColumns(), W - sh.getMaxColumns()); } catch (e1) {}
  var last = sh.getLastRow(); if (last > 0) { try { sh.getRange(1, 1, last, W).clearContent(); } catch (e0) { sh.getRange(1, 1, last, W).setValues(Array.apply(null, Array(last)).map(function () { return pad([]); })); } }
  sh.getRange(1, 1, rows.length, W).setNumberFormat("@").setValues(rows);
  titles.forEach(function (r) { try { sh.getRange(r, 1, 1, W).setFontWeight("bold"); } catch (e) {} });
  houseTab_(sh, "computed"); houseWidths_(sh, [200, 120, 150, 90, 100, 110, 110, 110, 110, 110, 130]);
  return rows.length;
}
function refreshViews_(ss, warns) {   // the Map guide, Key builds, Release tabs, Leaders, Findings tabs, Requests tab, the weather backfill and the Ladder tab from one read of the facts; each one's failure is reported on its own and never blocks the others
  var facts = readFacts_(ss).rows, list = mapListFor_(facts), eng = null, rel = null;
  try { writeGuideTab_(ss, list); } catch (e1) { warns.push("guide: " + e1); }
  try { eng = engineAll_(ss, facts); } catch (e0) { warns.push("engine: " + e0); }
  if (eng) {
    try { rel = writeReleaseTab_(ss, eng); } catch (e6) { warns.push("release: " + e6); }
    try { writeKeysTab_(ss, list); } catch (e2) { warns.push("key builds: " + e2); }   // after the Release tab, so it shows the build just released
    try { writeLeadersTab_(ss, facts, eng, rel && rel.text); } catch (e3) { warns.push("leaders: " + e3); }
    try { writeFindings_(ss, eng); } catch (e7) { warns.push("findings: " + e7); }
  }
  if (!eng) { try { writeKeysTab_(ss, list); } catch (e2b) { warns.push("key builds: " + e2b); } }
  try { ensureRequestsTab_(ss); } catch (e4) { warns.push("requests: " + e4); }
  try { backfillWeather_(ss, facts); } catch (e5) { warns.push("weather backfill: " + e5); }
  if (eng) { try { closeCalls_(ss, eng); } catch (e8) { warns.push("close calls: " + e8); } }
  try { writeLadderTab_(ss); } catch (e9) { warns.push("ladder: " + e9); }
  return list;
}
function keysAction_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), warns = [], errors = [], list = [];
  try { list = refreshViews_(ss, warns); } catch (e) { return { ok: false, error: "key builds: " + e }; }
  var titles = list.map(function (m) { return m.map; }), published = [];
  try { published = publishMaps_(ss, titles, errors); } catch (e2) { errors.push("publish: " + e2); }
  return { ok: !errors.length, version: ALPHA_, maps: knownMaps_(ss, titles, planCounts_(ss)).length, published: published, linked: !!PropertiesService.getScriptProperties().getProperty("STATS_ID"), warnings: warns, errors: errors };
}
function guideDue_() {   // the Map guide and Key builds tabs are rebuilt at most every two minutes by the run writes (a test takes longer than that, so every finished test shows; the rebuild and the recorder's own request refresh them at once)
  var props = PropertiesService.getScriptProperties(), last = Number(props.getProperty("LAST_GUIDE") || 0), now = new Date().getTime();
  if (now - last < 120000) return false;
  props.setProperty("LAST_GUIDE", String(now));
  return true;
}

function doGet() { return out_({ ok: true, hello: "PLL race upload is running" }); }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

// ---- PLL Ranked v1: one finished ranked race per row in the "Ranked" tab (PLLRanked). The sender posts { key, action: "ranked_v1", race: {...} }; action "ranked_v1_status" only answers that the receiver is there.
var RANKED_V1_TAB_ = "Ranked";
var RANKED_V1_HEADER_ = ["Race ID", "Recorded UTC", "Driver", "Track", "Laps", "Finish", "DNF", "Best lap (s)", "Clean median lap (s)", "Stops", "Weather", "Car setup", "Driver setup", "Crew setup", "Start tyre", "Nitro used", "Rating before", "Rating after", "Rating change", "Decisions", "Race details"];
var RANKED_V1_WIDTHS_ = [250, 130, 110, 190, 55, 60, 65, 90, 120, 60, 90, 130, 170, 120, 85, 80, 90, 90, 95, 320, 420];
function rankedV1Status_() { return { ok: true, protocol: "pll-ranked-v1", version: 1 }; }
function rankedV1Text_(v, max) {   // text only; a leading formula character is neutralised
  var s = String(v == null ? "" : v).slice(0, max || 1000);
  return /^[\s]*[=+\-@]/.test(s) ? "'" + s : s;
}
function rankedV1Number_(v) { return typeof v === "number" && isFinite(v) ? v : ""; }
function rankedV1Format_(sh) {   // the house look: header, widths, frozen row, tab colour, number formats, long text clipped
  houseHead_(sh, 1, RANKED_V1_HEADER_.length); houseWidths_(sh, RANKED_V1_WIDTHS_); houseTab_(sh, "input");
  try {
    sh.setFrozenRows(1);
    sh.getRange(2, 8, Math.max(1, sh.getMaxRows() - 1), 2).setNumberFormat("0.000");
    sh.getRange(2, 17, Math.max(1, sh.getMaxRows() - 1), 3).setNumberFormat("0.##");
    sh.getRange(2, 20, Math.max(1, sh.getMaxRows() - 1), 2).setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  } catch (e) {}
}
function rankedV1Append_(body) {
  var r = body && body.race;
  if (!r || r.ranked !== true) return { ok: false, error: "ranked race required" };
  var id = String(r.id || ""); if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{7,99}$/.test(id)) return { ok: false, error: "invalid race id" };
  if (!String(r.track || "").trim()) return { ok: false, error: "track required" };
  var raw; try { raw = JSON.stringify(r.details || {}); } catch (_) { return { ok: false, error: "invalid race details" }; }
  if (raw.length > 43000) return { ok: false, error: "race details too large" };
  var ss = SpreadsheetApp.getActiveSpreadsheet(), sh = ss.getSheetByName(RANKED_V1_TAB_), fresh = false;
  if (sh && sh.getLastRow() > 0) {
    var header = sh.getRange(1, 1, 1, RANKED_V1_HEADER_.length).getValues()[0];
    if (header.some(function (v, i) { return String(v) !== RANKED_V1_HEADER_[i]; })) return { ok: false, error: "Ranked tab has a different header; no changes made" };   // never write into somebody else's tab
  }
  if (!sh) sh = ss.insertSheet(RANKED_V1_TAB_);
  if (sh.getLastRow() === 0) { sh.getRange(1, 1, 1, RANKED_V1_HEADER_.length).setValues([RANKED_V1_HEADER_]); fresh = true; }
  var hit = sh.getLastRow() > 1 ? sh.getRange(2, 1, sh.getLastRow() - 1, 1).createTextFinder(id).matchEntireCell(true).findNext() : null;
  if (hit) return { ok: true, protocol: "pll-ranked-v1", raceId: id, duplicate: true };
  var values = [id, rankedV1Text_(r.recordedAt, 80), rankedV1Text_(r.driver, 80), rankedV1Text_(r.track, 150), rankedV1Number_(r.laps), rankedV1Number_(r.position), r.dnf === true ? "Yes" : r.dnf === false ? "No" : "Unknown",
    rankedV1Number_(r.bestLap), rankedV1Number_(r.cleanMedian), rankedV1Number_(r.stops), rankedV1Text_(r.weather, 120), rankedV1Text_(r.car, 100), rankedV1Text_(r.driverSetup, 150), rankedV1Text_(r.crew, 100), rankedV1Text_(r.startTyre, 30),
    rankedV1Number_(r.nitroUsed), rankedV1Number_(r.ratingBefore), rankedV1Number_(r.ratingAfter), rankedV1Number_(r.ratingDelta), rankedV1Text_(r.decisions, 1000), raw];
  ensureRows_(sh, sh.getLastRow() + 10);   // a long season never runs out of grid
  sh.getRange(sh.getLastRow() + 1, 1, 1, values.length).setValues([values]);
  if (fresh || sh.getLastRow() <= 2) rankedV1Format_(sh);
  ladderSoon_(ss);
  return { ok: true, protocol: "pll-ranked-v1", raceId: id, added: true };
}
// the Ladder tab follows the Ranked tab: rebuilt after a new race, at most once every 30 s (a burst of races is one rebuild), and never a reason for the race to fail
var LADDER_EVERY_MS = 30000;
function ladderSoon_(ss) {
  try {
    var props = PropertiesService.getScriptProperties(), last = Number(props.getProperty("LADDER_AT") || 0), now = Date.now();
    if (now - last < LADDER_EVERY_MS) return false;
    props.setProperty("LADDER_AT", String(now));
    writeLadderTab_(ss); return true;
  } catch (_) { return false; }
}
