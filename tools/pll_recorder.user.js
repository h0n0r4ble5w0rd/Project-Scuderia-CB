// ==UserScript==
// @name         PLL Telemetry Recorder
// @namespace    pll-assistant
// @version      1.2
// @description  Passively copies the live race data your own browser already receives on the Pit Lane Legends /live page, so you can upload it to PLL Assistant. It never sends anything to the game.
// @match        https://racing.mdesigns.dk/*
// @run-at       document-start
// @grant        none
// @connect      script.google.com
// @connect      script.googleusercontent.com
// ==/UserScript==
(function () {
  "use strict";
  var NativeWS = window.WebSocket;
  if (!NativeWS || window.__pllRec) return;
  // Optional: send each finished race straight to your sheet (see tools/pll_upload.gs). Leave both empty to only download the file.
  var UPLOAD_URL = "";   // the Web app URL from the Apps Script deployment
  var UPLOAD_KEY = "";   // the UPLOAD_KEY you set in the script's properties
  var UPLOAD_LABEL = ""; // optional short name for who recorded it, for example your driver name
  var rec = null, ui = null, sent = false, lastAt = 0, idle = null;
  var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit"];  // slower-changing fields, kept about 5 times a second
  function fresh(hello) {
    rec = { v: 1, app: "pll-recorder", recordedAt: new Date().toISOString(), url: location.href, hello: hello, snapshots: [], events: [], phases: [], finish: null, n: 0 };
    window.__pllRec = rec;
    sent = false; lastAt = Date.now();
    if (!idle) idle = setInterval(function () {   // the race data stopped coming: treat the race as finished
      if (rec && !sent && !rec.finish && rec.n > 60 && Date.now() - lastAt > 20000) finish();
    }, 5000);
    show("Recording a race… (click to send or save what is recorded so far)", false);
  }
  function onMsg(ev) {
    var m;
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (!m || !m.type) return;
    if (m.type === "hello") {
      if (m.phase === "finished") return;
      if (Array.isArray(m.racers) && m.racers.length) fresh(m); else if (!rec) fresh(m);
    } else if (!rec) { return; }
    else if (m.type === "snapshot") {
      rec.n++; lastAt = Date.now();
      var o = { tick: m.tick, s: m.s, v: m.v };
      if (rec.n % 6 === 1) { for (var i = 0; i < KEEP.length; i++) if (m[KEEP[i]] !== undefined) o[KEEP[i]] = m[KEEP[i]]; if (m.wx) o.wx = m.wx; }
      rec.snapshots.push(o);
    } else if (m.type === "event") {
      for (var j = 0; j < (m.events || []).length; j++) rec.events.push(m.events[j]);
    } else if (m.type === "phase" || m.type === "lobby") {
      rec.phases.push({ type: m.type, phase: m.phase, goInMs: m.goInMs, at: Date.now() });
    } else if (m.type === "finish") {
      rec.finish = m;
      finish();
    }
  }
  function save() {
    if (!rec) return;
    var name = "pll-race-" + rec.recordedAt.replace(/[:.]/g, "-") + ".json";
    var text = JSON.stringify(rec);
    function dl(blob, fn) { var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = fn; document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500); }
    if (window.CompressionStream) {
      new Response(new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"))).blob().then(function (b) { dl(b, name + ".gz"); }, function () { dl(new Blob([text], { type: "application/json" }), name); });
    } else dl(new Blob([text], { type: "application/json" }), name);
  }
  function finish() {
    if (UPLOAD_URL && UPLOAD_KEY) upload(); else show("Race finished. Click to save the telemetry file.", true);
  }
  function onClick() {
    if (!rec) return;
    if (UPLOAD_URL && UPLOAD_KEY && !sent) upload(); else save();
  }
  function gz(cb) {
    var text = JSON.stringify(rec);
    if (!window.CompressionStream) { cb(null); return; }
    new Response(new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer().then(function (buf) {
      var bytes = new Uint8Array(buf), bin = "";
      for (var i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
      cb(btoa(bin));
    }, function () { cb(null); });
  }
  function upload() {
    if (sent || !rec) return;
    sent = true;
    show("Race finished. Sending to your sheet…", false);
    gz(function (b64) {
      if (!b64) { show("Race finished. Click to save the telemetry file.", true); return; }
      var id = rec.recordedAt.replace(/[^0-9A-Za-z]/g, "").slice(0, 17) + "-" + Math.random().toString(36).slice(2, 6);
      // no-cors + text/plain: a plain POST the browser sends without a preflight; the reply is not readable, so the app's Telemetry page confirms it arrived
      fetch(UPLOAD_URL, { method: "POST", mode: "no-cors", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ key: UPLOAD_KEY, id: id, label: UPLOAD_LABEL, data: b64 }) })
        .then(function () { show("Sent to your sheet (check the app). Click to also save a file.", true); },
              function () { show("Could not send. Click to save the telemetry file.", true); });
    });
  }
  function show(msg, ready) {
    if (!document.body) { document.addEventListener("DOMContentLoaded", function () { show(msg, ready); }); return; }
    if (!ui) {
      ui = document.createElement("button");
      ui.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:2147483647;padding:8px 12px;border-radius:10px;border:1px solid #888;background:#1b1b1f;color:#eee;font:12px system-ui;cursor:pointer;opacity:.85";
      ui.addEventListener("click", onClick);
      document.body.appendChild(ui);
    }
    ui.textContent = "PLL telemetry: " + msg;
    ui.style.borderColor = ready ? "#D4AF37" : "#888";
  }
  // A subclass, so the page sees an ordinary WebSocket. The recorder only listens; it never sends.
  function PLLWS(url, protocols) {
    var ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    try { if (String(url).indexOf("/rt") >= 0) ws.addEventListener("message", onMsg); } catch (e) {}
    return ws;
  }
  PLLWS.prototype = NativeWS.prototype;
  ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach(function (k) { PLLWS[k] = NativeWS[k]; });
  window.WebSocket = PLLWS;
})();
