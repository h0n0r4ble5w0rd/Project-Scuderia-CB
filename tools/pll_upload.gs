/**
 * PLL race upload: receives a recorded race from the PLL Telemetry Recorder and stores it in the "PLL Race Uploads" tab of the workbook it is installed in.
 * Install it in PLLStats for league races, and in PLLRanked for the automated test rig (each workbook keeps its own uploads, so test races never reach PLLStats).
 * Setup (once, about 3 minutes):
 *  1. Open the workbook (PLLStats or PLLRanked), then Extensions > Apps Script. Paste this whole file over the sample code and save.
 *  2. Project Settings (gear) > Script properties > Add: name  UPLOAD_KEY  value  a long random password (20+ characters). Keep it private.
 *  3. Deploy > New deployment > type Web app. Execute as: Me. Who has access: Anyone. Deploy and approve the permissions.
 *  4. Copy the Web app URL. In the Tampermonkey script, set UPLOAD_URL to it and UPLOAD_KEY to the same password.
 * The script only ever appends rows to one tab, and only when the key matches.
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

function doGet() { return out_({ ok: true, hello: "PLL race upload is running" }); }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
