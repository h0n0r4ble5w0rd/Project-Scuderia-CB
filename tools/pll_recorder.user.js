// ==UserScript==
// @name         PLL Telemetry Recorder and Advisory
// @namespace    pll-assistant
// @version      2.1
// @description  Records race telemetry, sends each finished race to your PLL Assistant sheet, and shows read-only observations. It only listens; it never sends anything to the game.
// @match        https://racing.mdesigns.dk/*
// @run-at       document-start
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @grant        unsafeWindow
// @connect      127.0.0.1
// @connect      script.google.com
// @connect      script.googleusercontent.com
// ==/UserScript==
(function () {
  "use strict";
  // ===== SET THESE TWO LINES (keep the quotes) =====
  var UPLOAD_URL = "";   // your Apps Script web app URL, ends in /exec
  var UPLOAD_KEY = "";   // the same value as UPLOAD_KEY in Apps Script
  var UPLOAD_LABEL = ""; // optional: your driver name
  // =================================================
  // Grants run in Tampermonkey's isolated world; intercept the page's socket.
  var page = unsafeWindow;
  var NativeWS = page.WebSocket;
  if (!NativeWS || page.__pllRec || page.__pllAdvisoryInstalled) return;
  page.__pllAdvisoryInstalled = true;
  var rec = null, button = null, panel = null, latest = {}, lastMessage = 0, sending = false, done = false, lastSentId = "";
  var syncStatus = "", appStatus = "App upload: not configured", appSending = false;
  var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit"];
  var tyreNames = { 0: "Soft", 2: "Hard", 3: "Intermediate", 4: "Wet" };

  function cfg() {
    return { url: UPLOAD_URL || GM_getValue("pll_app_url", ""), key: UPLOAD_KEY || GM_getValue("pll_app_key", ""), label: UPLOAD_LABEL || GM_getValue("pll_app_label", "") };
  }
  function appConfigured() { var c = cfg(); return !!(c.url && c.key); }
  function resetAppStatus() { appStatus = appConfigured() ? "App upload: ready" : "App upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"; }
  resetAppStatus();

  function fresh(hello) {
    rec = { v: 1, app: "pll-recorder", recordedAt: new Date().toISOString(), url: location.href, hello: hello, snapshots: [], events: [], phases: [], finish: null, n: 0 };
    page.__pllRec = rec;
    latest = {};
    done = false;
    lastMessage = Date.now();
    resetAppStatus();
    showButton("Recording a race… (click to send what is recorded)", false);
  }
  function onMsg(ev) {
    var m;
    try { m = JSON.parse(ev.data); } catch (_) { return; }
    if (!m || !m.type) return;
    if (m.type === "hello") {
      if (m.phase === "finished") return;
      if ((Array.isArray(m.racers) && m.racers.length) || !rec) fresh(m);
    } else if (!rec) return;
    else if (m.type === "snapshot") {
      rec.n++;
      lastMessage = Date.now();
      var o = { tick: m.tick, s: m.s, v: m.v };
      KEEP.forEach(function (key) {
        if (m[key] !== undefined) {
          latest[key] = { value: m[key], at: lastMessage };
          if (rec.n % 6 === 1) o[key] = m[key];
        }
      });
      if (m.wx !== undefined && m.wx !== null) {
        latest.wx = { value: m.wx, at: lastMessage };
        if (rec.n % 6 === 1) o.wx = m.wx;
      }
      rec.snapshots.push(o);
    } else if (m.type === "event") {
      for (var j = 0; j < (m.events || []).length; j++) rec.events.push(m.events[j]);
    } else if (m.type === "phase" || m.type === "lobby") {
      rec.phases.push({ type: m.type, phase: m.phase, goInMs: m.goInMs, at: Date.now() });
    } else if (m.type === "finish") {
      rec.finish = m;
      endRace();
    }
  }
  // The race is over (the game said so, or its data stopped coming): send it once.
  function endRace() {
    if (done || !rec) return;
    done = true;
    showButton("Race finished. " + (appConfigured() ? "Click to send again." : "Click to save the file."), true);
    queueRace(rec);
    sendToApp(rec, false);
  }
  // Smaller upload: round long decimals (3 places is far finer than the telemetry needs).
  function compact(race) { return JSON.stringify(race, function (k, v) { return typeof v === "number" && !Number.isInteger(v) ? Math.round(v * 1000) / 1000 : v; }); }
  function post(url, obj, ok, fail, timeout) {
    GM_xmlhttpRequest({ method: "POST", url: url, timeout: timeout, headers: { "Content-Type": "text/plain" }, data: JSON.stringify(obj),
      onload: function (r) { var j = null; try { j = JSON.parse(r.responseText); } catch (_) {} ok(j, r); },
      onerror: function () { fail("no connection"); }, ontimeout: function () { fail("timed out"); } });
  }
  function raceId(race) {
    return race.recordedAt.replace(/[^0-9A-Za-z]/g, "").slice(0, 17) + "-" + String((race.hello || {}).room || "race").replace(/[^0-9A-Za-z]/g, "").slice(0, 20) + "-" + String((race.hello || {}).myIdx ?? "unknown") + (race.finish || race.endedBy ? "" : "-partial");   // a mid-race send never blocks the finished one
  }
  function sendToApp(race, force) {
    var c = cfg(), url = c.url, key = c.key, label = c.label;
    if (!race || appSending) return;
    if (!url || !key) { appStatus = "App upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"; return; }
    var id = raceId(race);
    if (!force && id === lastSentId) return;
    if (!window.CompressionStream) { appStatus = "App upload unavailable: compression not supported"; return; }
    appSending = true;
    function upload() {
      appStatus = "App upload: sending";
      new Response(new Blob([compact(race)]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer().then(function (buf) {
        var bytes = new Uint8Array(buf), binary = "";
        for (var i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
        post(url, { key: key, id: id, label: label, data: btoa(binary) }, function (r, resp) {
          appSending = false;
          if (r && r.ok) { lastSentId = id; appStatus = (r.duplicate ? "App upload: already in the app" : "App upload saved (" + Math.round(bytes.length / 1024) + " KB)") + (r.shortId ? " as race " + r.shortId : "") + ". Open Telemetry in the app."; }
          else if (r && r.error) appStatus = "App upload rejected: " + r.error + (r.error === "bad key" ? " (check the key)" : "");
          else appStatus = "App upload failed (HTTP " + resp.status + "). Check the web app URL and access (Anyone).";
        }, function (why) { appSending = false; appStatus = "App upload failed (" + why + ")."; }, 120000);
      }).catch(function () { appSending = false; appStatus = "App compression failed."; });
    }
    if (!force) { upload(); return; }
    // A manual re-send first asks whether the race is already there, so nothing is uploaded twice.
    appStatus = "App upload: checking";
    post(url, { key: key, id: id, check: true }, function (r) {
      if (r && r.ok && r.duplicate) { appSending = false; lastSentId = id; appStatus = "App upload: already in the app" + (r.shortId ? " as race " + r.shortId : ""); }
      else upload();
    }, function () { upload(); }, 30000);
  }
  GM_registerMenuCommand("Configure PLL app upload", function () {
    var url = prompt("Paste your Google Apps Script web app URL:", GM_getValue("pll_app_url", ""));
    if (url === null) return;
    url = url.trim();
    if (!/^https:\/\/script\.google\.com\/macros\/s\/[A-Za-z0-9_-]+\/exec(?:\?.*)?$/.test(url)) { alert("Use the HTTPS Apps Script deployment URL ending in /exec."); return; }
    var key = prompt("Enter your Apps Script upload key:", "");
    if (key === null || !key.trim()) return;
    var label = prompt("Optional recorder name (for example your driver name):", GM_getValue("pll_app_label", ""));
    if (label === null) return;
    GM_setValue("pll_app_url", url); GM_setValue("pll_app_key", key.trim()); GM_setValue("pll_app_label", label.trim());
    resetAppStatus();
  });
  GM_registerMenuCommand("Send current race to PLL app", function () {
    if (rec) sendToApp(rec, true); else alert("No race is currently recorded.");
  });
  GM_registerMenuCommand("Save current race as a file", function () { save(); });
  GM_registerMenuCommand("Disable PLL app upload", function () {
    GM_setValue("pll_app_url", ""); GM_setValue("pll_app_key", ""); GM_setValue("pll_app_label", "");
    resetAppStatus();
  });
  // Optional local spreadsheet helper. Races are only queued once a connection code has been set, so nothing piles up when there is no helper.
  function queueRace(race) {
    if (!GM_getValue("pll_sync_token", "")) return;
    var queue = GM_getValue("pll_pending_races", []);
    var id = race.recordedAt + "|" + (race.hello.room || "") + "|" + race.hello.myIdx;
    if (!queue.some(function (item) { return item.id === id; })) queue.push({ id: id, race: race });
    try { GM_setValue("pll_pending_races", queue.slice(-3)); syncStatus = "Race queued for local helper"; }
    catch (_) { syncStatus = "Could not queue race for local helper"; return; }
    flushQueue();
  }
  function flushQueue() {
    var token = GM_getValue("pll_sync_token", ""), queue = GM_getValue("pll_pending_races", []);
    if (sending || !queue.length || !token) return;
    sending = true;
    GM_xmlhttpRequest({ method: "POST", url: "http://127.0.0.1:38764/race", timeout: 120000,
      headers: { "Content-Type": "application/json", "X-PLL-Token": token }, data: JSON.stringify(queue[0].race),
      onload: function (response) {
        sending = false;
        if (response.status === 200) {
          var current = GM_getValue("pll_pending_races", []);
          GM_setValue("pll_pending_races", current.filter(function (item) { return item.id !== queue[0].id; }));
          syncStatus = "Race added by local helper";
          flushQueue();
        } else syncStatus = "Local helper failed; race queued (" + response.status + ")";
      },
      onerror: function () { sending = false; syncStatus = "Local helper offline; race queued for retry"; },
      ontimeout: function () { sending = false; syncStatus = "Local helper timed out; race queued for retry"; }
    });
  }
  GM_registerMenuCommand("Set local helper connection code (optional)", function () {
    var code = prompt("Paste the connection code shown by the local spreadsheet helper (leave empty to turn it off):", "");
    if (code === null) return;
    GM_setValue("pll_sync_token", code.trim());
    if (!code.trim()) { GM_setValue("pll_pending_races", []); syncStatus = ""; } else { syncStatus = "Connection code saved"; flushQueue(); }
  });
  function save() {
    if (!rec) return;
    var name = "pll-race-" + rec.recordedAt.replace(/[:.]/g, "-") + ".json";
    var data = JSON.stringify(rec);
    function download(blob, filename) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = filename;
      document.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
    }
    if (window.CompressionStream) {
      new Response(new Blob([data]).stream().pipeThrough(new CompressionStream("gzip"))).blob()
        .then(function (blob) { download(blob, name + ".gz"); }, function () { download(new Blob([data], { type: "application/json" }), name); });
    } else download(new Blob([data], { type: "application/json" }), name);
  }
  // Clicking the button sends what is recorded to the app (or saves a file when the app upload is not set up).
  function onClick() {
    if (!rec) return;
    if (appConfigured()) sendToApp(rec, true); else save();
  }
  function mount() {
    if (!document.body) return false;
    if (!button) {
      button = document.createElement("button");
      button.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:2147483647;padding:8px 12px;border-radius:10px;border:1px solid #888;background:#1b1b1f;color:#eee;font:12px system-ui;cursor:pointer";
      button.addEventListener("click", onClick);
      button.textContent = "PLL telemetry: Waiting for race";
    }
    if (!button.isConnected) document.body.appendChild(button);
    if (!panel) {
      panel = document.createElement("div");
      panel.style.cssText = "position:fixed;right:12px;bottom:55px;z-index:2147483646;padding:12px;background:#15171d;color:#fff;border:1px solid #888;border-radius:10px;width:250px;font:12px/1.5 system-ui;white-space:pre-line;pointer-events:none";
    }
    if (!panel.isConnected) document.body.appendChild(panel);
    return true;
  }
  function showButton(message, ready) {
    if (!mount()) {
      document.addEventListener("DOMContentLoaded", function () { showButton(message, ready); }, { once: true });
      return;
    }
    button.textContent = "PLL telemetry: " + message;
    button.style.borderColor = ready ? "#D4AF37" : "#888";
  }
  function value(key, player) {
    var item = latest[key];
    if (!item || Date.now() - item.at > 5000) return null;
    if (!player) return item.value;
    var idx = rec && rec.hello && rec.hello.myIdx;
    if (!Number.isInteger(idx) || idx < 0 || !Array.isArray(item.value) || idx >= item.value.length) return null;
    var v = item.value[idx];
    return v === undefined || v === null ? null : v;
  }
  function show(v, suffix) { return v === null ? "Unknown" : String(v) + (suffix || ""); }
  function setupLine(obj, keys) {
    return keys.map(function (pair) {
      var v = obj && obj[pair[1]];
      return pair[0] + ":" + (v == null ? "?" : v);
    }).join("  ");
  }
  function gameWarnings() {
    // Exclude our own panel so a previous warning cannot trigger itself.
    panel.hidden = true;
    var hud = document.body.innerText || "";
    panel.hidden = false;
    var warnings = [];
    if (/\blow fuel\b|\brunning out of fuel\b/i.test(hud)) warnings.push("Game reports low fuel: review fuel and pit options.");
    if (/\bswitch to safe\b/i.test(hud)) warnings.push("Game suggests Safe: review your strategy.");
    return warnings;
  }
  function statusLines() { return (syncStatus ? syncStatus + "\n" : "") + appStatus; }
  function updatePanel() {
    if (!mount()) return;
    if (!rec) { panel.textContent = "PLL ADVISORY\nWaiting for race\n" + appStatus; return; }
    if (done) { panel.textContent = "PLL ADVISORY\nRace finished.\n" + statusLines(); return; }
    if (!lastMessage || Date.now() - lastMessage > 5000) { panel.textContent = "PLL ADVISORY\nTelemetry paused or stale\n" + appStatus; return; }
    var tyre = value("tyre", true), pit = value("pit", true), wx = value("wx", false);
    var weather = "Unknown";
    if (wx && typeof wx === "object") {
      var out = wx.out || {};
      weather = "Air: " + show(out.now == null ? null : out.now);
      if (out.next != null) weather += " → " + out.next + (out.inS != null ? " in " + out.inS + "s" : "");
      weather += "\nTrack values (raw): line " + show(wx.line == null ? null : wx.line) + ", off " + show(wx.off == null ? null : wx.off);
      weather += "\nRain intensity (raw): " + show(wx.rain == null ? null : wx.rain);
      if (out.now === "dry") weather += "\nDry air does not mean dry track.";
    } else if (rec.hello && rec.hello.v7 && rec.hello.v7.weather === false) weather = "Weather disabled";
    var stats = (rec.hello && rec.hello.youStats) || {};
    var advice = gameWarnings();
    if (wx && wx.out && typeof wx.out.next === "string" && wx.out.next) {
      var countdown = wx.out.inS;
      advice.push("Forecast: " + wx.out.next + (typeof countdown === "number" && isFinite(countdown) && countdown >= 0 ? " in about " + countdown + "s" : " expected") + ". Check track conditions.");
    }
    panel.textContent = "PLL ADVISORY · READ ONLY\n" + statusLines() + "\n" +
      "ADVICE\n" + (advice.length ? advice.map(function (a) { return "• " + a; }).join("\n") : "No recognized alerts; keep monitoring.") + "\n\n" +
      "Fuel: " + show(value("fuel", true), " laps (observed)") + "\n" +
      "Tire: " + (tyre === null ? "Unknown" : (tyreNames[tyre] || "Code " + tyre)) + "\n" +
      "Wear: " + show(value("wear", true), " (raw)") + "\n" +
      "Pressure: " + show(value("press", true), "% (observed)") + "\n" +
      "Nitro: " + show(value("nitro", true)) + "\n" +
      "Pit: " + (pit === null ? "Unknown" : pit === 4 ? "Pit exit (code 4)" : "Code " + pit) + "\n" +
      "Weather: " + weather + "\n" +
      "STARTING SETUP\n" +
      "Car  " + setupLine(stats.stats, [["Eng", "engine"], ["Hdl", "handling"], ["Aero", "aero"], ["Rel", "reliability"]]) + "\n" +
      "Driver  " + setupLine(stats.driver, [["Pace", "pace"], ["Focus", "focus"], ["Ctrl", "control"], ["Race", "racecraft"], ["Int", "intellect"], ["Nerve", "nerve"]]) + "\n" +
      "Crew  " + setupLine(stats.crew, [["Tyre", "tyreGun"], ["Fuel", "fuelRig"], ["Mech", "mechanics"], ["Calm", "calm"]]) + "\n" +
      "Start tires: " + show(stats.tyres == null ? null : stats.tyres) + " · Fuel: " + show(stats.fuelStart == null ? null : stats.fuelStart) + "\n" +
      "Observations only; no pit or tire advice.";
  }
  function PLLWS(url, protocols) {
    var ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    try { if (String(url).indexOf("/rt") >= 0) ws.addEventListener("message", onMsg); } catch (_) {}
    return ws;
  }
  PLLWS.prototype = NativeWS.prototype;
  ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach(function (key) { PLLWS[key] = NativeWS[key]; });
  page.WebSocket = PLLWS;
  setInterval(updatePanel, 750);
  setInterval(flushQueue, 15000);
  // If the race data simply stops (the finish message never came), treat the race as over and send it.
  setInterval(function () { if (rec && !done && rec.n > 60 && Date.now() - lastMessage > 20000) { rec.endedBy = "idle"; endRace(); } }, 5000);
  flushQueue();
})();
