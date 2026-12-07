// ==UserScript==
// @name         PLL Telemetry Recorder
// @namespace    pll-assistant
// @version      1.0
// @description  Passively copies the live race data your own browser already receives on the Pit Lane Legends /live page, so you can upload it to PLL Assistant. It never sends anything to the game.
// @match        https://racing.mdesigns.dk/*
// @run-at       document-start
// @grant        none
// ==/UserScript==
(function () {
  "use strict";
  var NativeWS = window.WebSocket;
  if (!NativeWS || window.__pllRec) return;
  var rec = null, ui = null;
  var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit"];  // slower-changing fields, kept about 5 times a second
  function fresh(hello) {
    rec = { v: 1, app: "pll-recorder", recordedAt: new Date().toISOString(), url: location.href, hello: hello, snapshots: [], events: [], phases: [], finish: null, n: 0 };
    window.__pllRec = rec;
    show("Recording a race…", false);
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
      rec.n++;
      var o = { tick: m.tick, s: m.s, v: m.v };
      if (rec.n % 6 === 1) { for (var i = 0; i < KEEP.length; i++) if (m[KEEP[i]] !== undefined) o[KEEP[i]] = m[KEEP[i]]; if (m.wx) o.wx = m.wx; }
      rec.snapshots.push(o);
    } else if (m.type === "event") {
      for (var j = 0; j < (m.events || []).length; j++) rec.events.push(m.events[j]);
    } else if (m.type === "phase" || m.type === "lobby") {
      rec.phases.push({ type: m.type, phase: m.phase, goInMs: m.goInMs, at: Date.now() });
    } else if (m.type === "finish") {
      rec.finish = m;
      show("Race finished. Click to save the telemetry file.", true);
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
  function show(msg, ready) {
    if (!document.body) { document.addEventListener("DOMContentLoaded", function () { show(msg, ready); }); return; }
    if (!ui) {
      ui = document.createElement("button");
      ui.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:2147483647;padding:8px 12px;border-radius:10px;border:1px solid #888;background:#1b1b1f;color:#eee;font:12px system-ui;cursor:pointer;opacity:.85";
      ui.addEventListener("click", save);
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
