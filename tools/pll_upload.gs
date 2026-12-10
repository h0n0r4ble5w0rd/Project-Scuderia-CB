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
var TAB = "PLL Race Uploads";
var HEADER = ["Race ID", "Part", "Parts", "Uploaded (UTC)", "Label", "Data", "Short ID"];   // Short ID (R0001, R0002, ...) is the number people use; Race ID stays as the internal key
var CHUNK = 45000;
var MAX_ROWS = 2900;   // keep the tab small: the oldest whole races are removed past this (the app reads the first 3000 rows)

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents);
    var key = PropertiesService.getScriptProperties().getProperty("UPLOAD_KEY");
    if (!key || body.key !== key) return out_({ ok: false, error: "bad key" });
    if (body.action === "ping") return out_({ ok: true, ping: true, raceReceiptVersion: 1, version: "1.0-alpha.70", sheet: SpreadsheetApp.getActiveSpreadsheet().getName(), rig: isRig_(SpreadsheetApp.getActiveSpreadsheet()) });   // the recorder's "Test sheet connection"
    if (body.action === "guidance") return out_(guidance_(body));   // read-only: summaries for the recorder's panel
    if (body.action === "next") { lock.waitLock(30000); return out_(nextItem_(body)); }   // PLLRanked only: the next test the runner should set up
    if (body.action === "release") { lock.waitLock(30000); return out_(releaseAction_(body)); }   // PLLRanked only: a runner that stops gives its claimed test back at once
    if (body.action === "runs") {   // PLLRanked only: finished test runs written straight into the map tabs (see writeRuns_ below)
      lock.waitLock(30000);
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
    lock.waitLock(20000);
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
var RESERVED = ["findings", "findings template", "template", "plan", "how it works", "map intel", "pll race uploads", "run sigs", "changes"];
function isRig_(ss) { return !!(ss.getSheetByName("Template") && ss.getSheetByName("Findings template")); }   // only a test workbook has the hidden tabs a new map's tabs are copied from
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
  for (var i = 0; i < n; i++) { var x = String(a[i] || "").trim().toLowerCase(), y = String(b[i] || "").trim().toLowerCase(); if (x !== "" && y !== "" && x !== y) return false; }
  return true;
}
function matchPlan_(rows, key, weather, mapName) {   // a row the runner has claimed ("Running") wins over an unclaimed one with the same setup
  for (var pass = 0; pass < 2; pass++) for (var i = 0; i < rows.length; i++) {
    var r = rows[i], pm = String(r[6] || "").trim();
    if (pm && pm.toLowerCase() !== mapName.trim().toLowerCase()) continue;
    var status = String(r[5] || "").trim(), sl = status.toLowerCase();
    if (pass === 0 ? sl.indexOf("running") !== 0 : !(sl.indexOf("pending") === 0 || sl.indexOf("waiting") === 0)) continue;
    if (sl.indexOf("waiting") === 0 && weather && sl.indexOf(weather.toLowerCase()) < 0) continue;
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
  if (!sh) { sh = ss.insertSheet("Changes"); sh.getRange(1, 1, 1, 4).setValues([["Time (UTC)", "What", "Detail", "Runs before this on all map tabs"]]); }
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
  var plan = planSh && planSh.getLastRow() >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, planSh.getLastRow() - PLAN_FIRST + 1, 7).getValues() : [];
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
            dupes++; return;
          }
          if (seen[sg]) throw new Error("race receipt exists but its result row is missing");
        }
        var i = matchPlan_(plan, String(r.key), String(r.weather || ""), ws.getName()), rnd = "", pid = "";
        if (i >= 0) { rnd = plan[i][0]; pid = plan[i][1]; }
        var pos = nextRunNo_(ws), cells = [pos.no].concat(r.cells);
        cells[24] = rnd; cells[25] = pid;
        ensureRows_(ws, pos.row + 5);
        var needCols = 35 + r.tail.length + 1; if (ws.getMaxColumns() < needCols) ws.insertColumnsAfter(ws.getMaxColumns(), needCols - ws.getMaxColumns());
        ws.getRange(pos.row, 1, 1, 32).setValues([cells]);
        ws.getRange(pos.row, 35, 1, r.tail.length).setValues([r.tail]);
        if (build) ws.getRange(pos.row, 35 + r.tail.length).setValue(build);
        added++; touched[ws.getName()] = 1;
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
  var planned = 0;
  if (added || repaired) { try { planned = planMaps_(ss, Object.keys(touched)); } catch (e5) { errors.push("plan: " + e5); } }
  var published = [];
  if (added || repaired) { try { published = publishMaps_(ss, Object.keys(touched), errors); } catch (e6) { errors.push("publish: " + e6); } }
  return { ok: added > 0 || dupes > 0, raceReceiptVersion: 1, raceId: rid, published: published, added: added, duplicates: dupes, newMaps: tabs, planTicked: planDone, planned: planned, notes: buildNote, errors: errors, error: added === 0 && dupes === 0 ? (errors[0] || "nothing written") : undefined };
}


// ---------------------------------------------------------------- Publishing (port of pll_testloop.py best_build / publish_fields): the best build to date becomes the only build on the map's row of PLLStats' Ranked tab.
// Needs the script property STATS_ID (the PLLStats workbook's id). Without it nothing is published. PUBLISH_LAPS (default 6) is the run length the tyre plan is written for.
var PUBLISH_MIN_RUNS = 3, AUTO_TAG = "Auto:", RANKED_LAPS = [4, 6, 8, 10], LETTER_ = { soft: "S", medium: "M", hard: "H" };
function bestBuild_(runs) {
  var sr = stable_(runs), st = stats_(sr, noiseFloor_(sr)), best = null;
  Object.keys(st).forEach(function (k) { if (st[k].n >= PUBLISH_MIN_RUNS && (best === null || st[k].score < st[best].score)) best = k; });
  return best === null ? null : { key: best, entry: st[best] };
}
function tireText_(key) {
  var p = key.split("|"), c = LETTER_[String(p[10] || "").trim().toLowerCase()] || "";
  if (!c) return "";
  var mode = String(p[18] || "").trim(); if (mode === "Neutral") mode = "Balanced";
  return mode ? c + "(" + mode + ")" : c;
}
function publishFields_(key, entry, header, row, laps, runsN) {   // {column: text or null}; null clears the cell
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
    var note = AUTO_TAG + " best build of " + entry.n + " runs" + (runsN ? " (of " + runsN + " on this map)" : "") + ", median " + (entry.median >= 0 ? "+" : "") + entry.median.toFixed(3) + "s" + (entry.delta ? " vs the other car" : "");
    out[NC] = (human ? human + " | " : "") + note;
  }
  var res = {}; Object.keys(out).forEach(function (k) { if (header.indexOf(k) >= 0) res[k] = out[k]; });
  return res;
}
function publishMaps_(ss, titles, errors) {
  var props = PropertiesService.getScriptProperties(), sid = props.getProperty("STATS_ID");
  if (!sid) return [];
  var laps = parseInt(props.getProperty("PUBLISH_LAPS") || "6", 10) || 6, done = [], target;
  try { target = SpreadsheetApp.openById(sid).getSheetByName("Ranked"); } catch (e) { errors.push("publish: cannot open PLLStats (" + e + ")"); return []; }
  if (!target) { errors.push("publish: PLLStats has no Ranked tab"); return []; }
  titles.forEach(function (t) {
    var ws = ss.getSheetByName(t);
    if (!ws || ws.getLastRow() < 2) return;
    var runs = runsFromSheet_(ws.getRange(1, 1, Math.min(ws.getLastRow(), 2000), 47).getValues()), best = bestBuild_(runs);
    if (!best) return;
    var vals = target.getRange(1, 1, Math.max(target.getLastRow(), 1), Math.max(target.getLastColumn(), 1)).getValues(), header = vals[0].map(function (h) { return String(h).trim(); }), at = -1;
    for (var i = 1; i < vals.length; i++) if (String(vals[i][0]).trim().toLowerCase() === t.trim().toLowerCase()) { at = i; break; }
    var row = {}; if (at >= 0) header.forEach(function (h, j) { row[h] = vals[at][j]; });
    var f = publishFields_(best.key, best.entry, header, row, laps, runs.length), same = at >= 0 && Object.keys(f).every(function (k) { return String(row[k] == null ? "" : row[k]).trim() === String(f[k] == null ? "" : f[k]).trim(); });
    if (same) return;
    var r = at >= 0 ? at + 1 : Math.max(target.getLastRow(), 1) + 1;
    if (at < 0) { ensureRows_(target, r); target.getRange(r, 1).setValue(t); }
    Object.keys(f).forEach(function (k) { target.getRange(r, header.indexOf(k) + 1).setValue(f[k] === null ? "" : f[k]); });
    logChange_(ss, "Best build published: " + t, "Before: " + header.filter(function (h) { return h in f && String(row[h] == null ? "" : row[h]).trim(); }).map(function (h) { return h + "=" + row[h]; }).join(", ").slice(0, 300) + ". Now: " + best.key.split("|").slice(0, 16).join("|"));
    done.push(t);
  });
  return done;
}

// ---------------------------------------------------------------- Planner (port of pll_testloop.py plan_round): decides the next round and writes it to the Plan tab.
var SETUP_COLS = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"];
var CAL_NEEDED = 6;
// How a round is built (mirror of pll_testloop.py; tests/node_plan_parity.py keeps the two identical)
var BUDGET = 16;       // runs in a round, at most
var REPS = 2;          // runs a challenger gets each time it is planned: a setup is never judged on one lap time
var LEAD_MIN = 3;      // runs a setup needs before it can be the leader (a lucky single run must not take over the repeats)
var MAX_RUNS = 10;     // a challenger that is still close to the leader is followed up until it has this many runs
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
function neighbours_(key) {
  var p = key.split("|"), out = [], comps = ["Soft", "Medium", "Hard"];
  if (p.length !== 16 && p.length !== 20) return out;
  comps.forEach(function (c) {
    if (c.toLowerCase() !== p[10].toLowerCase()) { var q = p.slice(); q[10] = p[10] && p[10] === p[10].toLowerCase() ? c.toLowerCase() : c; out.push([q.join("|"), "Tire Compound " + (p[10] || "?") + " to " + c]); }
  });
  var f = num_(p[11]);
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
  if (p.length === 20) [[17, ["Safe", "Balanced", "Attack"], "Strategy"], [18, ["Conserve", "Balanced", "Push"], "Pace mode"], [19, ["On", "Off"], "Defend"]].forEach(function (t) {
    t[1].forEach(function (o) { if (o !== p[t[0]]) { var q = p.slice(); q[t[0]] = o; out.push([q.join("|"), t[2] + " " + (p[t[0]] || "?") + " to " + o]); } });
  });
  return out;
}
var NAMES_ = SETUP_COLS.concat(["Car type", "Strategy", "Pace mode", "Defend"]);
function describe_(a, b) {   // what differs between two setup keys, in the Plan tab's words: "Aero 1 to 2, Engine 7 to 6"
  var pa = a.split("|"), pb = b.split("|"), out = [], n = Math.min(pa.length, pb.length, 20);
  for (var i = 0; i < n; i++) if (pa[i].trim() !== pb[i].trim()) out.push(NAMES_[i] + " " + (pa[i].trim() || "?") + " to " + (pb[i].trim() || "?"));
  return out.join(", ");
}
function explore_(key) {   // bigger steps than one input: two points moved at once inside a group (car, driver, pit crew), or strategy and pace mode both changed
  var p = key.split("|"), out = [];
  if (p.length !== 16 && p.length !== 20) return out;
  [[0, 4], [4, 10], [12, 16]].forEach(function (g) {
    for (var a = g[0]; a < g[1]; a++) for (var b = g[0]; b < g[1]; b++) {
      var x = num_(p[a]), y = num_(p[b]);
      if (a !== b && x !== null && y !== null && x <= 8 && y >= 3) { var q = p.slice(); q[a] = String(x + 2); q[b] = String(y - 2); out.push([q.join("|"), describe_(key, q.join("|"))]); }
    }
  });
  if (p.length === 20) ["Safe", "Balanced", "Attack"].forEach(function (s) { ["Conserve", "Balanced", "Push"].forEach(function (m) { if (s !== p[17] && m !== p[18]) { var q = p.slice(); q[17] = s; q[18] = m; out.push([q.join("|"), describe_(key, q.join("|"))]); } }); });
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
function planRound_(runs, planRows, mapName) {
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
  var nl = Math.min(ls.n < 6 ? 3 : ls.n < 12 ? 2 : 1, BUDGET), used = {}; used[lead] = 1;
  var cmpKey = function (x, y) { return x < y ? -1 : x > y ? 1 : 0; };
  var fol = Object.keys(st).filter(function (k) { var s = st[k]; return k !== lead && s.n >= 1 && s.n < MAX_RUNS && !behind(s) && (noise === null || s.score - ls.score <= noise); })
    .map(function (k) { return [st[k].score - ls.score, k]; }).sort(function (x, y) { return x[0] - y[0] || cmpKey(x[1], y[1]); }).slice(0, FOLLOW);
  fol.forEach(function (f) { used[f[1]] = 1; });
  var groupsF = fol.map(function (f) { var k = f[1], d = describe_(lead, k); return [k, d, "Follow-up: " + d + " (" + st[k].n + " run(s) so far, close to the leader)", Math.min(REPS, MAX_RUNS - st[k].n)]; });
  var pool = [];
  neighbours_(lead).forEach(function (kw) { var s = st[kw[0]]; if (!used[kw[0]] && !(s && behind(s))) pool.push([s ? s.n : 0, kw[0], kw[1]]); });
  var pri = function (w) { var f = w.split(" ")[0]; return ["Engine", "Handling", "Aero", "Reliability"].indexOf(f) >= 0 ? 0 : /^(Tire|Fuel)/.test(w) ? 1 : ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"].indexOf(f) >= 0 ? 3 : 2; };
  var byKind = {};
  KINDS_.forEach(function (kd) { byKind[kd] = pool.filter(function (c) { return kind_(c[2]) === kd; }).sort(function (x, y) { return x[0] - y[0] || pri(x[2]) - pri(y[2]) || cmpKey(x[2], y[2]); }); });   // least tested first inside a kind
  var shift = (rnd - 1) % KINDS_.length, order = KINDS_.slice(shift).concat(KINDS_.slice(0, shift)), picked = [], oi = 0;   // which kind goes first rotates from round to round
  while (picked.length < NEIGH && KINDS_.some(function (kd) { return byKind[kd].length; })) { var kd0 = order[oi % order.length]; oi++; if (byKind[kd0].length) picked.push(byKind[kd0].shift()); }
  picked.forEach(function (c) { used[c[1]] = 1; });
  var groupsN = picked.map(function (c) { return [c[1], c[2], "Challenger: " + c[2] + (c[0] ? " (" + c[0] + " run(s) so far)" : " (untested)"), REPS]; });
  var ex = [];
  explore_(lead).forEach(function (kw) { var s = st[kw[0]]; if (!used[kw[0]] && !(s && behind(s))) ex.push([s ? s.n : 0, hash_(rnd + "|" + kw[0]), kw[0], kw[1]]); });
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
  titles.forEach(function (t) {
    var ws = ss.getSheetByName(t);
    if (!ws || ws.getLastRow() < 2) return;
    var runs = runsFromSheet_(ws.getRange(1, 1, Math.min(ws.getLastRow(), 2000), 47).getValues());
    var last = planSh.getLastRow(), raw = last >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, last - PLAN_FIRST + 1, 7).getValues() : [];
    var rows = planRound_(runs, raw, t);
    if (!rows.length) return;
    planSh.getRange(Math.max(last, PLAN_FIRST - 1) + 1, 1, rows.length, 7).setValues(rows);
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
    var st = String(r[5] || ""), m = /^Done \((.+)\)$/.exec(st.trim());
    if (m && haveTabs && !ids[m[1]]) { r[5] = "Pending"; planSh.getRange(PLAN_FIRST + i, 6).setValue("Pending"); changed++; return; }
    var c = /^Running since (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)/.exec(st.trim());
    if (c && now - Date.UTC(+c[1], +c[2] - 1, +c[3], +c[4], +c[5]) > CLAIM_MINUTES * 60000) { r[5] = "Pending"; planSh.getRange(PLAN_FIRST + i, 6).setValue("Pending"); changed++; }
  });
  return changed;
}
function whoOf_(x) { return String(x || "runner").replace(/[^A-Za-z0-9 _.\-]/g, "").slice(0, 30) || "runner"; }
// A runner asks for its next test only after it finished or dropped the last one, so a test it still holds on that map is dead: give it back. Claims of other runners are never touched.
function releaseClaims_(planSh, who, map) {
  var last = planSh.getLastRow(); if (last < PLAN_FIRST) return 0;
  var rows = planSh.getRange(PLAN_FIRST, 1, last - PLAN_FIRST + 1, 7).getValues(), n = 0, tail = " UTC by " + who;
  rows.forEach(function (r, i) {
    var st = String(r[5] || "").trim(), pm = String(r[6] || "").trim();
    if (st.indexOf("Running since ") !== 0 || st.slice(-tail.length) !== tail) return;
    if (pm && map && pm.toLowerCase() !== String(map).toLowerCase()) return;
    planSh.getRange(PLAN_FIRST + i, 6).setValue("Pending"); n++;
  });
  return n;
}
function releaseAction_(b) {
  var planSh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName("Plan");
  if (!planSh) return { ok: false, error: "no Plan tab" };
  return { ok: true, released: b.dry ? 0 : releaseClaims_(planSh, whoOf_(b.who), String(b.map || "").trim()) };
}
// Points a setup key gives the room to spend (stats start at 1): 0 means every stat is 1 and the lobby would show no buttons; null = not a usable key.
function keyPoints_(key) {
  var p = String(key || "").split("|"); if (p.length < 16) return null;
  var car = p.slice(0, 4), drv = p.slice(4, 10), crew = p.slice(12, 16), all = car.concat(drv, crew), bad = false, s = function (a) { return a.reduce(function (x, y) { return x + Number(y); }, 0); };
  all.forEach(function (v) { var n = parseInt(String(v).trim(), 10); if (isNaN(n) || n < 1 || n > 10) bad = true; });
  return bad ? null : (s(car) - 4) + (s(drv) - 6) + (s(crew) - 4);
}
// The standard setup points a test room gives: car / driver / pit crew. The runner sends its own (Settings); a plan row is fitted to them so the room has exactly enough points for the setup.
var STD_POINTS = [12, 18, 8];
function pointsOf_(x) { var m = /^\s*(\d+)\s*\/\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(String(x || "")); return m ? [+m[1], +m[2], +m[3]] : STD_POINTS.slice(); }
// Each group: the key field it starts at, the order extra points are added in (Handling, Engine, Aero, Reliability / Pace, Nerve, Control, Focus, Racecraft, Intellect / Tyre gun, Fuel rig, Mechanics, Calm; points are taken away in the reverse order), and the standard build used when a group has no points at all.
var FIT_GROUPS = [{ from: 0, n: 4, order: [1, 0, 2, 3], std: [7, 7, 1, 1] }, { from: 4, n: 6, order: [0, 5, 2, 1, 3, 4], std: [10, 1, 1, 1, 1, 10] }, { from: 12, n: 4, order: [0, 1, 2, 3], std: [6, 4, 1, 1] }];
// Fits a setup key to the points the room gives. A group with the right number of points is left alone; an all-ones group becomes the standard build; otherwise points are added (each stat up to 10) or taken away (down to 1) in the order above. Fields after the 16th (chassis, tactics) are kept as they are.
function fitKey_(key, pts) {
  var p = String(key || "").split("|"), changed = false;
  if (keyPoints_(key) === null) return { key: String(key || ""), changed: false };
  FIT_GROUPS.forEach(function (g, gi) {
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
function nextItem_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), planSh = ss.getSheetByName("Plan"), map = String(b.map || "").trim(), who = whoOf_(b.who);
  if (!planSh || !map) return { ok: false, error: "no Plan tab or no map" };
  var sw = planSh.getRange(4, 2).getValue();   // the remote stop switch: type STOP in Plan!B4 and every runner stops at its next ask
  if (String(planSh.getRange(4, 1).getValue()).trim() === "") { planSh.getRange(4, 1, 1, 3).setValues([["Runner switch", "ON", "Type STOP here to make every runner stop at its next test. ON lets them run."]]); sw = "ON"; }
  if (/^(stop|off|pause|paused)$/i.test(String(sw).trim())) return { ok: true, none: true, reason: "the Runner switch on the Plan tab (B4) is set to " + String(sw).trim() };
  var read = function () { var l = planSh.getLastRow(); return l >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, l - PLAN_FIRST + 1, 7).getValues() : []; };
  var freed = 0; if (!b.dry) { try { freed = releaseClaims_(planSh, who, map); } catch (e00) {} }
  var reconciled = 0; try { reconciled = reconcilePlan_(ss, planSh, read()); } catch (e0) {}
  var find = function (rows) {
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i], pm = String(r[6] || "").trim();
      if ((pm === "" || pm.toLowerCase() === map.toLowerCase()) && String(r[5]).trim().toLowerCase().indexOf("pending") === 0) return { row: PLAN_FIRST + i, r: r };
    }
    return null;
  };
  var hit = find(read());
  if (!hit) { try { planMaps_(ss, [mapTabName_(map)]); } catch (e) {} hit = find(read()); }
  if (!hit) {   // the map has rows but none is free: say who holds them. A brand-new map has no runs to plan from: start with calibration on the key the runner was given
    var cur = read().filter(function (r) { return String(r[6] || "").trim().toLowerCase() === map.toLowerCase(); });
    if (cur.length) return { ok: true, none: true, retry: cur.some(function (r) { return /^Running since /.test(String(r[5] || "").trim()); }), reason: noneReason_(read(), map) };   // retry: another runner holds the last open test, so ask again soon instead of stopping
    var start = String(b.startKey || "");
    if (!start || start.split("|").length < 16) return { ok: true, none: true, reason: "nothing pending (other runners may hold the open tests) and no runs to plan from" };
    if (keyPoints_(start) === null) return { ok: true, none: true, reason: "the Start setup key in the runner's Settings is not a usable setup key (16 or more fields, every stat 1 to 10)" };
    var sfit = fitKey_(start, pointsOf_(b.points)).key;   // an all-ones start key becomes the standard build: a room with no points to spend has no stat buttons to set up
    var rows0 = []; for (var k = 0; k < CAL_NEEDED; k++) rows0.push([1, "CAL", sfit, "none", "Calibration: the same setup in both cars measures the noise floor", "Pending", map]);
    planSh.getRange(Math.max(planSh.getLastRow(), PLAN_FIRST - 1) + 1, 1, rows0.length, 7).setValues(rows0);
    hit = find(read());
  }
  if (!b.dry) planSh.getRange(hit.row, 6).setValue("Running since " + Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm") + " UTC by " + who);
  var intel = ss.getSheetByName("Map intel"), laps = "";
  if (intel && intel.getLastRow() >= 2) intel.getRange(2, 1, intel.getLastRow() - 1, 4).getValues().forEach(function (r) { if (String(r[0]).trim().toLowerCase() === map.toLowerCase()) laps = r[3]; });
  var rowKey = String(hit.r[2]), key = rowKey, pts = pointsOf_(b.points);
  if (key.indexOf("(") === 0) key = String(b.startKey || key);   // calibration with no leader yet
  var fit = key.indexOf("(") === 0 ? { key: key, changed: false } : fitKey_(key, pts);
  if (fit.changed && !b.dry && rowKey.indexOf("(") !== 0) planSh.getRange(hit.row, 3).setValue(fit.key);   // the row carries the key that is really run, so the finished race ticks it
  return { ok: true, item: { round: hit.r[0], planId: String(hit.r[1]), key: fit.key, why: String(hit.r[4]), map: map }, laps: laps, requeued: reconciled, released: freed, fitted: fit.changed ? "was fitted to the standard " + pts.join("/") + " setup points (was " + key.split("|").slice(0, 16).join("|") + ")" : "" };
}

function doGet() { return out_({ ok: true, hello: "PLL race upload is running" }); }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
