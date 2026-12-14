// The sheet script and its one lock: a result write waits longest, polls wait a little and get a plain "busy" answer, and a lock error from anywhere becomes the same answer.
const fs = require("fs"), assert = require("assert");
function load(lockImpl) {
  const props = { UPLOAD_KEY: "k" };
  const g = {
    SpreadsheetApp: { getActiveSpreadsheet: () => { throw new Error("the sheet must not be touched when the lock was not obtained"); } },
    LockService: { getScriptLock: () => lockImpl },
    PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null }) },
    ContentService: { MimeType: { JSON: "json" }, createTextOutput: s => ({ text: s, setMimeType() { return this; } }) },
    Utilities: { formatDate: () => "2026-01-01 00:00" },
  };
  const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
  return new Function(...Object.keys(g), src + "\nreturn { doPost };")(...Object.values(g));
}
const post = (S, body) => JSON.parse(S.doPost({ postData: { contents: JSON.stringify(Object.assign({ key: "k" }, body)) } }).text);

(() => {
  // every action that takes the lock: how long it waits, and what it answers when the lock never comes
  const waits = []; const lock = { waitLock(ms) { waits.push(ms); throw new Error("Exception: Lock timeout: another process was holding the lock for too long."); }, releaseLock() {} };
  const S = load(lock);
  const cases = [
    [{ action: "runs", raceId: "r1", runs: [] }, 60000],
    [{ action: "next", map: "X" }, 12000],
    [{ action: "request", map: "X" }, 12000],
    [{ action: "release", map: "X" }, 12000],
    [{ action: "mapguide", map: "X", write: true }, 12000],
    [{ action: "rebuild" }, 30000],
    [{ action: "keybuilds" }, 30000],
    [{ action: "ranked_v1", race: {} }, 60000],
    [{ id: "R1", data: "QUJD", label: "x" }, 60000],
  ];
  cases.forEach(([body, ms]) => {
    waits.length = 0;
    const r = post(S, body);
    assert.deepStrictEqual(waits, [ms], (body.action || "upload") + " waits " + ms);
    assert.strictEqual(r.ok, false); assert.strictEqual(r.busy, true); assert.strictEqual(r.error, "sheet busy");
    assert.ok(r.retryAfter >= 10 && r.retryAfter <= 60, "tells the runner when to come back");
  });
  // a result write is the one that waits longest
  assert.ok(60000 > 12000);
})();

(() => {
  // a ping never waits for the lock at all
  const lock = { waitLock() { throw new Error("must not be asked"); }, releaseLock() {} };
  const props = { UPLOAD_KEY: "k" };
  const book = { getName: () => "W", getSheetByName: () => null, getSheets: () => [] };
  const env = { SpreadsheetApp: { getActiveSpreadsheet: () => book }, LockService: { getScriptLock: () => lock }, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null }) },
    ContentService: { MimeType: { JSON: "json" }, createTextOutput: s => ({ text: s, setMimeType() { return this; } }) }, Utilities: { formatDate: () => "x" } };
  const S = new Function(...Object.keys(env), fs.readFileSync("tools/pll_upload.gs", "utf8") + "\nreturn { doPost };")(...Object.values(env));
  const r = post(S, { action: "ping" });
  assert.strictEqual(r.ok, true); assert.strictEqual(r.raceReceiptVersion, 1);
})();

(() => {
  // a lock error raised from deeper in an action is the same plain answer, not an exception text
  let n = 0; const lock = { waitLock() {}, releaseLock() {} };
  const g = load(lock);
  const bad = { getScriptLock: () => lock };
  const S2 = (() => {
    const props = { UPLOAD_KEY: "k" };
    const env = { SpreadsheetApp: { getActiveSpreadsheet: () => { n++; throw new Error("Exception: Lock timeout: another process was holding the lock for too long."); } }, LockService: bad,
      PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null }) }, ContentService: { MimeType: { JSON: "json" }, createTextOutput: s => ({ text: s, setMimeType() { return this; } }) }, Utilities: { formatDate: () => "x" } };
    return new Function(...Object.keys(env), fs.readFileSync("tools/pll_upload.gs", "utf8") + "\nreturn { doPost };")(...Object.values(env));
  })();
  const r = post(S2, { action: "runs", raceId: "r1", runs: [{}] });
  assert.strictEqual(n > 0, true); assert.strictEqual(r.busy, true); assert.strictEqual(r.error, "sheet busy");
  // any other error is still reported as itself
  const props = { UPLOAD_KEY: "k" };
  const env = { SpreadsheetApp: { getActiveSpreadsheet: () => { throw new Error("quota exceeded"); } }, LockService: bad, PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] || null }) },
    ContentService: { MimeType: { JSON: "json" }, createTextOutput: s => ({ text: s, setMimeType() { return this; } }) }, Utilities: { formatDate: () => "x" } };
  const S3 = new Function(...Object.keys(env), fs.readFileSync("tools/pll_upload.gs", "utf8") + "\nreturn { doPost };")(...Object.values(env));
  const r3 = post(S3, { action: "runs", raceId: "r1", runs: [{}] });
  assert.strictEqual(r3.ok, false); assert.ok(!r3.busy); assert.ok(/quota/.test(r3.error));
})();
console.log("sheet script lock test ok");
