// ==UserScript==
// @name         PLL Telemetry Recorder and Advisory
// @namespace    pll-assistant
// @version      2.4
// @description  Records race telemetry, sends each finished race to your PLL Assistant sheet, and shows read-only observations with league history read from your sheet. It only listens; it never sends anything to the game.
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
  var UPLOAD_URL = ""; // your Apps Script web app URL, ends in /exec
  var UPLOAD_KEY = ""; // the same value as UPLOAD_KEY in Apps Script
  var UPLOAD_LABEL = ""; // optional: your driver name
  // =================================================
  // Grants run in Tampermonkey's isolated world; intercept the page's socket.
  var page = unsafeWindow;
  var NativeWS = page.WebSocket;
  if (!NativeWS || page.__pllRec || page.__pllAdvisoryInstalled) return;
  page.__pllAdvisoryInstalled = true;
  var rec = null, button = null, panel = null, latest = {}, lastMessage = 0, sending = false, done = false, lastSentId = "";
  var warnCache = [], warnAt = 0, retries = 0;
  var syncStatus = "", appStatus = "App upload: not configured", appSending = false, guide = null, guideStatus = "";
  var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit"];
  var tyreNames = { 0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet" };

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
    done = false; retries = 0; warnCache = []; warnAt = 0;
    lastMessage = Date.now();
    resetAppStatus();
    loadGuidance(hello);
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
        if (m[key] !== undefined) latest[key] = { value: m[key], at: lastMessage };
        if (rec.n % 6 === 1 && latest[key]) o[key] = latest[key].value;       // sampled snapshots carry the latest reading, even if it arrived in an earlier message
      });
      if (m.wx !== undefined && m.wx !== null) {
        var changedWx = !latest.wx || JSON.stringify(latest.wx.value) !== JSON.stringify(m.wx);
        latest.wx = { value: m.wx, at: lastMessage };
        if (changedWx) o.wx = m.wx;                                           // every weather change is kept, never only the ones landing on a sampled tick
      }
      if (rec.n % 6 === 1 && latest.wx && o.wx === undefined) o.wx = latest.wx.value;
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
  // Only a finish message automatically ends and uploads a race.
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
        }, function (why) { appSending = false; appStatus = "App upload failed (" + why + ")."; if (!force && retries++ < 2) setTimeout(function () { if (rec === race) sendToApp(race, true); }, 30000); }, 120000);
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
  // League history: asks the Apps Script to read the PLL Telemetry tab of your sheet for this track (past results, lap record, how many stops podium finishers made, your own record).
  function loadGuidance(h) {
    guide = null;
    var c = cfg();
    if (!c.url || !c.key) { guideStatus = "Set the app upload to see league history"; return; }
    var t = h.track || {}, tn = t.name || h.trackSlug || "", ti = t.id || h.trackSlug || "";
    var meR = (h.racers || [])[h.myIdx] || {}, racer = meR.handle || meR.name || meR.driver || meR.displayName || meR.username || "";
    var ck = "pll_guide|" + (ti || tn) + "|" + (h.laps || "") + "|" + racer;
    var cached = GM_getValue(ck, null);
    if (cached && cached.g && Date.now() - cached.at < 6 * 3600 * 1000) { guide = cached.g; guideStatus = ""; return; }
    guideStatus = "Reading your sheet…";
    post(c.url, { key: c.key, action: "guidance", track: String(tn), trackId: String(ti), laps: h.laps || 0, racer: String(racer) }, function (r, resp) {
      if (r && r.ok) { guide = r; guideStatus = ""; try { GM_setValue(ck, { at: Date.now(), g: r }); } catch (_) {} }
      else if (r && r.error === "bad key") guideStatus = "History: bad key";
      else if (r && r.error) guideStatus = "History needs the updated Apps Script";
      else guideStatus = "History unavailable (HTTP " + resp.status + ")";
    }, function (why) { guideStatus = "History unavailable (" + why + ")"; }, 30000);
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
    var data = compact(rec);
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
      panel.style.cssText = "position:fixed;right:12px;bottom:55px;z-index:2147483646;padding:18px;background:#12151b;color:#f4f5f8;border:1px solid #30343d;border-radius:16px;width:340px;max-width:calc(100vw - 60px);max-height:70vh;overflow:auto;box-sizing:border-box;font:12px/1.45 system-ui;box-shadow:0 12px 40px #0008";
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
    // Pit-wall advice is game-provided text, not our own prediction.
    var pitWall = hud.match(/\bpit wall\b[\s:–—-]*(box for (?:inter|wet|soft|med(?:ium)?|hard)|stay out)\b/i);
    if (pitWall) warnings.push("Game pit wall: " + pitWall[1] + ". Check conditions before acting.");
    return warnings;
  }
  function updatePanel() {
    if (!mount()) return;
    // Inspect page warnings before rebuilding the panel; no race text is treated as HTML.
    if (document.hidden) return;   // nothing to draw in a background tab
    if (rec && !done && Date.now() - warnAt > 3000) { warnCache = gameWarnings(); warnAt = Date.now(); }
    var warnings = rec && !done ? warnCache.slice() : [];
    panel.replaceChildren();
    function element(parent, tag, text, style) {
      var e = document.createElement(tag); e.textContent = text == null ? "" : String(text);
      if (style) e.style.cssText = style; parent.appendChild(e); return e;
    }
    function row(label, val) {
      var r = element(panel, "div", "", "display:flex;justify-content:space-between;gap:10px;padding:4px 0");
      element(r, "span", label, "color:#a4a7b0"); element(r, "span", val, "text-align:right");
    }
    function section(name) { element(panel, "div", name, "border-top:1px solid #30343d;padding-top:12px;margin-top:12px;margin-bottom:7px;font-weight:650;font-size:12px"); }
    function metric(label, val, pct, color) {
      row(label, val);
      var track=element(panel,"div","","height:6px;border-radius:6px;background:#30343d;margin:2px 0 8px;overflow:hidden");
      if (typeof pct === "number" && isFinite(pct)) element(track,"div","","height:100%;border-radius:6px;width:"+Math.max(0,Math.min(100,pct))+"%;background:"+color);
    }
    var header=element(panel,"div","","display:flex;justify-content:space-between;align-items:center;gap:8px");
    element(header,"strong","PLL Assistant","font-size:20px;letter-spacing:-.3px");
    var state = !rec ? "Waiting" : done ? "Finished" : (!lastMessage || Date.now()-lastMessage>5000) ? "Paused" : "Live";
    element(header,"span",state,"border-radius:20px;padding:3px 9px;background:"+(state==="Live"?"#123a28;color:#45de87":"#272b33;color:#c2c5cc"));
    element(panel,"div","ADVISORY · READ ONLY","color:#a4a7b0;font-size:10px;letter-spacing:.7px;margin-top:6px");
    if (!rec) { section("Race"); row("Status","Waiting for race"); section("Upload"); row("App",appStatus); return; }
    var h=rec.hello||{}, stats=h.youStats||{}, car=stats.stats||{}, driver=stats.driver||{}, crew=stats.crew||{};
    var paused = !done && (!lastMessage || Date.now()-lastMessage>5000);
    section("Race");
    row("Track",(h.track && h.track.name)||h.trackSlug||"Unknown");
    row("Position / lap / gap","Not verified");
    if (done || paused) {
      row("Status",done?"Race finished":"Telemetry paused or stale");
    } else {
      var tyre=value("tyre",true), wear=value("wear",true), pressure=value("press",true), fuel=value("fuel",true), nitro=value("nitro",true), pit=value("pit",true), wx=value("wx",false);
      metric("Tire wear (raw)",show(wear),wear,"#edb512");
      metric("Pressure",show(pressure,"%"),pressure,"#2bc872");
      row("Tire",tyre===null?"Unknown":(tyreNames[tyre]||"Code "+tyre));
      row("Fuel",show(fuel," laps"));
      row("Nitro",show(nitro));
      row("Pit",pit===null?"Unknown":pit===4?"Pit exit (code 4)":"Code "+pit);
      var out=wx && wx.out || {}, weather=wx ? show(out.now==null?null:out.now) : h.v7 && h.v7.weather===false ? "Disabled" : "Unknown";
      if (wx && out.next != null) weather += " → "+out.next+(out.inS!=null?" in "+out.inS+"s":"");
      row("Weather",weather);
      if (wx) row("Track line / off (raw)",show(wx.line==null?null:wx.line)+" / "+show(wx.off==null?null:wx.off));
      if(wx && out.now==="dry") element(panel,"div","Dry air does not mean dry track.","color:#a4a7b0;margin-top:5px");
      section("Advice");
      if (wx && typeof out.next==="string" && out.next) warnings.push("Forecast: "+out.next+(typeof out.inS==="number" && isFinite(out.inS) && out.inS>=0?" in about "+out.inS+"s":" expected")+". Check track conditions.");
      if (guide && guide.podiumStops != null) warnings.push("League history: podium finishers here made about " + guide.podiumStops + " stop(s). An observation from past races, not advice.");
      if (!warnings.length) warnings.push("Check fuel, tires and the game pit wall.");
      warnings.forEach(function(w){element(panel,"div",w,"padding:4px 0;color:#e0e2e7")});
    }
    section("Starting setup");
    row("Car",setupLine(car,[["Eng","engine"],["Hdl","handling"],["Aero","aero"],["Rel","reliability"]]));
    row("Driver",setupLine(driver,[["Pace","pace"],["Focus","focus"],["Ctrl","control"],["Race","racecraft"],["Int","intellect"],["Nerve","nerve"]]));
    row("Crew",setupLine(crew,[["Tyre","tyreGun"],["Fuel","fuelRig"],["Mech","mechanics"],["Calm","calm"]]));
    row("Starting tires / fuel",show(stats.tyres==null?null:stats.tyres)+" / "+show(stats.fuelStart==null?null:stats.fuelStart));
    section("League history (your sheet)");
    if (guide) {
      if (!guide.races) row("Races logged here", "None yet");
      else {
        row("Races logged here", guide.races + (guide.laps ? " (" + guide.laps + " laps)" : ""));
        if (guide.record) row("Lap record", guide.record.lap + "s · " + guide.record.racer);
        if (guide.winnerBest != null) row("Winners' best lap (avg)", guide.winnerBest + "s");
        if (guide.podiumStops != null) row("Podium stops (avg)", guide.podiumStops);
        if (guide.topSpeed != null) row("Top speed seen", guide.topSpeed);
        if (guide.mine && guide.mine.races) row("You here", guide.mine.races + " race(s), best " + (guide.mine.best == null ? "?" : guide.mine.best + "s") + ", avg finish " + (guide.mine.avgFinish == null ? "?" : guide.mine.avgFinish));
      }
    } else row("Status", guideStatus || "Not loaded");
    section("Recording");
    row("App",appStatus);
    if(syncStatus) row("Local",syncStatus);
    element(panel,"div","Advisory only. You control the car.","color:#a4a7b0;margin-top:10px");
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
  // A stalled stream remains paused. Use the menu to save a partial recording.
  flushQueue();
})();