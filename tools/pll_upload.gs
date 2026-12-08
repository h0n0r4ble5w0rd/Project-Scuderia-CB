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
    if (body.action === "guidance") return out_(guidance_(body));   // read-only: summaries for the recorder's panel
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
var RESERVED = ["findings", "findings template", "template", "plan", "how it works", "map intel", "pll race uploads", "run sigs"];
var PLAN_FIRST = 11;   // the Plan tab's queue starts under its header row 10
var INTEL_COLS = 11;
var TAIL_HEADER = ["Race ID", "Car type", "Strategy (Safe/Balanced/Attack)", "Pace mode (Conserve/Balanced/Push)", "Defend (On/Off)", "Nitro uses", "Nitro where (lap, % of lap)", "Fuel at start", "Fuel at end", "Fuel used", "Fuel per lap", "Fuel added (pit)", "Fuel left by lap"];

function mapTabName_(name) {
  var n = String(name || "").replace(/[\[\]:*?\/\\'"]/g, "").trim().slice(0, 90).trim() || "Unknown map";
  var l = n.toLowerCase();
  return RESERVED.indexOf(l) >= 0 || /\sfindings$/.test(l) ? n + " (map)" : n;
}
function sig_(raw) {   // the same race sent by two players' recorders: same driver and lap times
  try {
    var j = JSON.parse(raw), t = (j.times || []).map(function (x) { return x === null ? "" : Math.round(Number(x) * 1000); });
    if (!t.length) return "";
    var d = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(j.driver || "").trim().toLowerCase() + "|" + t.join(","));
    return d.map(function (b) { return ("0" + (b & 255).toString(16)).slice(-2); }).join("");
  } catch (e) { return ""; }
}
function keysMatch_(plan, run) {
  var a = plan.split("|"), b = run.split("|");
  if (a.length !== b.length) return false;
  for (var i = 0; i < a.length; i++) if (b[i] !== "" && a[i] !== b[i]) return false;
  return true;
}
function matchPlan_(rows, key, weather, mapName) {
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i], pm = String(r[6] || "").trim();
    if (pm && pm.toLowerCase() !== mapName.trim().toLowerCase()) continue;
    var status = String(r[5] || "").trim(), sl = status.toLowerCase();
    if (!(sl.indexOf("pending") === 0 || sl.indexOf("waiting") === 0)) continue;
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
function ensureMapTab_(ss, name) {
  var title = mapTabName_(name), ws = ss.getSheetByName(title);
  if (ws) return { ws: ws, made: false };
  var tpl = ss.getSheetByName("Template"), ftpl = ss.getSheetByName("Findings template");
  if (!tpl || !ftpl) throw new Error("the Template and Findings template tabs are missing");
  ws = tpl.copyTo(ss).setName(title); ws.showSheet();
  var f = ftpl.copyTo(ss).setName(title + " Findings"); f.showSheet();
  f.createTextFinder("Albert park").matchCase(true).matchFormulaText(true).replaceAllWith(title);
  ws.getRange(1, 35, 1, TAIL_HEADER.length).setValues([TAIL_HEADER]);
  return { ws: ws, made: true };
}
function nextRunNo_(ws) {
  var v = ws.getRange(1, 1, Math.max(ws.getLastRow(), 1), 1).getValues(), last = 1;   // first empty cell in A below the header (rows can be cleared in the middle)
  for (var i = 1; i < v.length; i++) if (String(v[i][0]).trim() !== "") last = i + 1;
  return { row: last + 1, no: (last >= 2 ? Number(ws.getRange(last, 1).getValue()) || (last - 1) : 0) + 1 };
}
function writeRuns_(b) {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), runs = b.runs || [], rid = String(b.raceId || "").replace(/[^A-Za-z0-9:_.\-]/g, "").slice(0, 60);
  if (!runs.length) return { ok: false, error: "no runs" };
  var sigSh = ss.getSheetByName("Run sigs");
  if (!sigSh) { sigSh = ss.insertSheet("Run sigs"); sigSh.getRange(1, 1, 1, 3).setValues([["Signature", "Race ID", "Added (UTC)"]]); sigSh.hideSheet(); }
  var seen = {};
  if (sigSh.getLastRow() > 1) sigSh.getRange(2, 1, sigSh.getLastRow() - 1, 1).getValues().forEach(function (r) { seen[r[0]] = 1; });
  var planSh = ss.getSheetByName("Plan"), intelSh = ss.getSheetByName("Map intel");
  var plan = planSh && planSh.getLastRow() >= PLAN_FIRST ? planSh.getRange(PLAN_FIRST, 1, planSh.getLastRow() - PLAN_FIRST + 1, 7).getValues() : [];
  var added = 0, dupes = 0, tabs = [], now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm"), planDone = 0, newSigs = [];
  runs.forEach(function (r) {
    var sg = sig_(r.raw);
    if (sg && seen[sg]) { dupes++; return; }
    if (sg) { seen[sg] = 1; newSigs.push([sg, rid, now]); }
    var mt = ensureMapTab_(ss, r.track), ws = mt.ws;
    if (mt.made) tabs.push(ws.getName());
    var i = matchPlan_(plan, String(r.key), String(r.weather || ""), ws.getName()), rnd = "", pid = "";
    if (i >= 0) { rnd = plan[i][0]; pid = plan[i][1]; plan[i][5] = "Done (" + rid + ")"; planSh.getRange(PLAN_FIRST + i, 6).setValue(plan[i][5]); planDone++; }
    var pos = nextRunNo_(ws), cells = [pos.no].concat(r.cells);   // r.cells = columns B..AF
    cells[24] = rnd; cells[25] = pid;   // Y Round, Z Plan ID
    ws.getRange(pos.row, 1, 1, 32).setValues([cells]);
    ws.getRange(pos.row, 35, 1, r.tail.length).setValues([r.tail]);
    added++;
  });
  if (newSigs.length) sigSh.getRange(sigSh.getLastRow() + 1, 1, newSigs.length, 3).setNumberFormat("@").setValues(newSigs);
  if (b.intel && b.intel.map && intelSh && added) {
    var iv = intelSh.getLastRow() >= 2 ? intelSh.getRange(2, 1, intelSh.getLastRow() - 1, INTEL_COLS).getValues() : [], at = -1;
    for (var k = 0; k < iv.length; k++) if (String(iv[k][0]).trim().toLowerCase() === b.intel.map.trim().toLowerCase()) { at = k; break; }
    var m = mergeIntel_(at >= 0 ? iv[at] : null, b.intel, rid);
    intelSh.getRange(at >= 0 ? at + 2 : iv.length + 2, 1, 1, INTEL_COLS).setValues([m]);
  }
  return { ok: true, added: added, duplicates: dupes, newMaps: tabs, planTicked: planDone };
}

function doGet() { return out_({ ok: true, hello: "PLL race upload is running" }); }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
