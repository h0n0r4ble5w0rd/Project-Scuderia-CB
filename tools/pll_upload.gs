/**
 * PLL race upload: receives a recorded race from the PLL Telemetry Recorder and stores it in the "PLL Race Uploads" tab of PLLStats.
 * Setup (once, about 3 minutes):
 *  1. Open the PLLStats sheet, then Extensions > Apps Script. Paste this whole file over the sample code and save.
 *  2. Project Settings (gear) > Script properties > Add: name  UPLOAD_KEY  value  a long random password (20+ characters). Keep it private.
 *  3. Deploy > New deployment > type Web app. Execute as: Me. Who has access: Anyone. Deploy and approve the permissions.
 *  4. Copy the Web app URL. In the Tampermonkey script, set UPLOAD_URL to it and UPLOAD_KEY to the same password.
 * The script only ever appends rows to one tab, and only when the key matches.
 */
var TAB = "PLL Race Uploads";
var HEADER = ["Race ID", "Part", "Parts", "Uploaded (UTC)", "Label", "Data"];
var CHUNK = 45000;

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents);
    var key = PropertiesService.getScriptProperties().getProperty("UPLOAD_KEY");
    if (!key || body.key !== key) return out_({ ok: false, error: "bad key" });
    var data = String(body.data || "");
    if (!/^[A-Za-z0-9+\/=]+$/.test(data) || data.length > 6000000) return out_({ ok: false, error: "bad data" });
    var id = String(body.id || "").replace(/[^A-Za-z0-9:_.\-]/g, "").slice(0, 60);
    var label = String(body.label || "").replace(/[=+\-@]/, "").slice(0, 40);   // no leading formula characters
    if (!id) return out_({ ok: false, error: "no id" });
    var parts = [];
    for (var i = 0; i < data.length; i += CHUNK) parts.push(data.substr(i, CHUNK));
    lock.waitLock(20000);
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sh = ss.getSheetByName(TAB) || ss.insertSheet(TAB);
    if (sh.getLastRow() === 0) sh.appendRow(HEADER);
    var existing = sh.getRange(1, 1, Math.max(sh.getLastRow(), 1), 1).getValues();
    for (var r = 0; r < existing.length; r++) if (existing[r][0] === id) return out_({ ok: true, duplicate: true });
    var now = Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm");
    var rows = parts.map(function (p, n) { return [id, n + 1, parts.length, now, label, p]; });
    var start = sh.getLastRow() + 1;
    sh.getRange(start, 1, rows.length, 6).setNumberFormat("@").setValues(rows);   // text, so nothing is read as a formula or number
    return out_({ ok: true, parts: parts.length });
  } catch (err) {
    return out_({ ok: false, error: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (x) {}
  }
}

function doGet() { return out_({ ok: true, hello: "PLL race upload is running" }); }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
