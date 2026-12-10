// ==UserScript==
// @name         PLL Telemetry Recorder and Advisory
// @namespace    pll-assistant
// @version      3.8
// @description  Records race telemetry, sends each finished race to your PLL Assistant sheet, and shows read-only observations with league history read from your sheet. It only listens while you race. The optional test runner (off by default) can set the lobby and send strategy, pace and defend changes during its own test races.
// @match        https://racing.mdesigns.dk/*
// @run-at       document-start
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @grant        unsafeWindow
// @grant        GM.xmlHttpRequest
// @grant        GM.getValue
// @grant        GM.setValue
// @noframes
// @inject-into  page
// @connect      127.0.0.1
// @connect      script.google.com
// @connect      script.googleusercontent.com
// @connect      googleusercontent.com
// @connect      google.com
// ==/UserScript==
(function (GM_getValue, GM_setValue, GM_registerMenuCommand, GM_xmlhttpRequest, unsafeWindow) {
  "use strict";
  // ===== SET THESE TWO LINES (keep the quotes) =====
  var UPLOAD_URL = ""; // your Apps Script web app URL, ends in /exec
  var UPLOAD_KEY = ""; // the same value as UPLOAD_KEY in Apps Script
  var UPLOAD_LABEL = ""; // optional: your driver name
  var RUNNER_MAP = ""; // test runner (needs DIRECT_RUNS): the map to test, exactly as its tab is named in PLLRanked, e.g. "Albert Park Circuit". Blank = runner menu hidden.
  var RUNNER_START_KEY = ""; // setup key to calibrate on when the map has no runs yet, e.g. "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"
  var RUNNER_MAX_RACES = 6; // the runner stops by itself after this many races each time it is started
  var RUNNER_SEATS = 1;   // player seats in the test room (1 = just this account; raise it when other accounts join the room by code to test in tandem)
  var RUNNER_BOTS = "";   // AI cars in the room; blank keeps the game's default
  var RUNNER_RETRY_MS = 45000, RUNNER_RETRIES = 20;   // another runner holds the last open test: ask again after this long, up to this many times (about 15 minutes), instead of stopping
  var RUNNER_POINTS = "12/18/8";   // the standard setup points a test room gives: car / driver / pit crew. The room is built with exactly these, and the sheet fits every plan row to them
  var RUNNER_CHASSIS = "formula"; // test runner: the chassis used when the plan row's Car type part is blank: formula or v1 capsule (the lobby is switched to it and checked)
  var RUNNER_CHANGES = "";        // test runner: changes made while the race runs, for every test. lap:what=value, separated by ; e.g. 3:pace=push;4:defend=on (strategy safe|balanced|attack, pace conserve|neutral|push, defend on|off)
  var DIRECT_RUNS = false; // true only for the PLLRanked test rig: the finished race is turned into run rows here and written straight into the workbook by the script (no app sync)
  (function () {   // settings made from the Tampermonkey menu ("Configure test runner") win over the values above, so nobody has to edit the script
    var g = function (k, d) { try { var v = GM_getValue("pll_run_" + k, undefined); return v === undefined || v === null ? d : v; } catch (_) { return d; } };
    DIRECT_RUNS = g("direct", DIRECT_RUNS) === true || g("direct", DIRECT_RUNS) === "true";
    RUNNER_MAP = g("map", RUNNER_MAP); RUNNER_START_KEY = g("startkey", RUNNER_START_KEY); RUNNER_CHASSIS = g("chassis", RUNNER_CHASSIS);
    RUNNER_CHANGES = g("changes", RUNNER_CHANGES); RUNNER_SEATS = Number(g("seats", RUNNER_SEATS)) || 1; RUNNER_BOTS = g("bots", RUNNER_BOTS); RUNNER_POINTS = String(g("points", RUNNER_POINTS) || "12/18/8");
    RUNNER_MAX_RACES = Number(g("max", RUNNER_MAX_RACES)) || 6;
  })();
  // =================================================
// ==RUNNER CORE START==
// Test-runner page helpers: read a plan row's setup key, and drive the game's room form and lobby by their visible labels (the game's own buttons, clicked one at a time).
// Pasted unchanged into tools/pll_recorder.user.js; tests/runner_dom_test.js runs it against a mock of the lobby.
var RUN = (function () {
  var GROUPS = { car: ["engine", "handling", "aero", "reliability"], driver: ["pace", "focus", "control", "racecraft", "intellect", "nerve"], crew: ["tyre gun", "fuel rig", "mechanics", "calm"] };
  var COMP = { soft: "SOFT", medium: "MED", med: "MED", hard: "HARD" };
  function n_(x) { var v = parseInt(String(x).trim(), 10); return isNaN(v) ? null : v; }
  // "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||" -> targets per stat, tyre, fuel and the point budgets the room needs (stats start at 1; budget = sum - count)
  function parseKey(key) {
    var p = String(key || "").split("|");
    if (p.length < 16) return null;
    var car = p.slice(0, 4).map(n_), drv = p.slice(4, 10).map(n_), crew = p.slice(12, 16).map(n_);
    if (car.concat(drv, crew).some(function (v) { return v === null || v < 1 || v > 10; })) return null;
    var sum = function (a) { return a.reduce(function (x, y) { return x + y; }, 0); };
    return { stats: { car: car, driver: drv, crew: crew }, comp: COMP[String(p[10]).trim().toLowerCase()] || "", fuel: n_(p[11]),
             budgets: { car: sum(car) - 4, driver: sum(drv) - 6, crew: sum(crew) - 4 },
             chassis: chassisOf(p[16]), tactics: { aggression: normAggr(p[17]), pace: normPace(p[18]), defend: normDefend(p[19]) } };
  }
  // ---- what the game takes during a race: {type:"input", aggression:"safe|balanced|attack"}, {type:"input", pace:"conserve|neutral|push"}, {type:"input", defend:true|false} (seen on the live race screen)
  function chassisOf(x) { var t = String(x || "").trim().toLowerCase(); return /formula/.test(t) ? "formula" : /capsule|v1/.test(t) ? "v1 capsule" : ""; }
  function normAggr(x) { var t = String(x || "").trim().toLowerCase(); return t === "safe" || t === "balanced" || t === "attack" ? t : ""; }
  function normPace(x) { var t = String(x || "").trim().toLowerCase(); return t === "conserve" || t === "push" ? t : t === "balanced" || t === "neutral" ? "neutral" : ""; }
  function normDefend(x) { var t = String(x || "").trim().toLowerCase(); return ["on", "true", "yes", "defend"].indexOf(t) >= 0 ? true : ["off", "false", "no"].indexOf(t) >= 0 ? false : null; }
  // "3:pace=push;4:defend=on;2:strategy=safe" -> [{lap, msg}] sorted by lap (a change made from that lap on, while the race runs)
  function parseChanges(text) {
    var out = [];
    String(text || "").split(";").forEach(function (tok) {
      var m = /^\s*(\d+)\s*:\s*(strategy|pace|defend)\s*=\s*([a-z]+)\s*$/i.exec(tok);
      if (!m) return;
      var k = m[2].toLowerCase(), v = m[3], msg = { type: "input" };
      if (k === "strategy") { v = normAggr(v); if (!v) return; msg.aggression = v; }
      else if (k === "pace") { v = normPace(v); if (!v) return; msg.pace = v; }
      else { v = normDefend(v); if (v === null) return; msg.defend = v; }
      out.push({ lap: parseInt(m[1], 10), msg: msg });
    });
    return out.sort(function (a, b) { return a.lap - b.lap; });
  }
  // The messages to send now. state = {started: false, done: []}: the plan's own tactics go out once when the race starts, each scheduled change once when its lap comes.
  function tacticMessages(tactics, changes, lap, state) {
    var out = [];
    if (!state.started) {
      state.started = true;
      if (tactics && tactics.aggression) out.push({ type: "input", aggression: tactics.aggression });
      if (tactics && tactics.pace) out.push({ type: "input", pace: tactics.pace });
      if (tactics && tactics.defend !== null && tactics.defend !== undefined) out.push({ type: "input", defend: tactics.defend });
    }
    (changes || []).forEach(function (c, i) { if (lap >= c.lap && state.done.indexOf(i) < 0) { state.done.push(i); out.push(c.msg); } });
    return out;
  }
  // The chassis tile the lobby shows as chosen ("YOUR CAR" then the name), and the tile to click for a wanted chassis.
  function chassisNow(doc) { var t = ((doc || document).body.innerText || ""), m = /YOUR CAR\s*\n\s*([^\n]+)/i.exec(t); return m ? chassisOf(m[1]) : ""; }
  async function chooseChassis(want, doc, pause) {   // "" when the lobby shows the wanted chassis afterwards, else why not
    doc = doc || document; pause = pause === undefined ? 300 : pause;
    if (!want) return "";
    if (chassisNow(doc) === want) return "";
    var re = want === "formula" ? /^formula/i : /^v1 capsule/i, tile = buttons(doc).filter(function (b) { return re.test(txt(b)); })[0];
    if (!tile) return "the " + want + " chassis tile was not found";
    tile.click(); await sleep(pause);
    return chassisNow(doc) === want ? "" : "the lobby did not switch to the " + want + " chassis";
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function txt(el) { return (el.getAttribute("aria-label") || el.textContent || "").replace(/\s+/g, " ").trim(); }
  function buttons(doc) { return Array.prototype.slice.call((doc || document).querySelectorAll("button")).filter(function (b) { return !b.closest("[data-pll-ui]"); }); }   // the recorder's own buttons are never the game's
  function findBtn(re, doc) { var all = buttons(doc).filter(function (b) { return re.test(txt(b)) && !b.disabled; }); return all.length ? all[all.length - 1] : null; }
  function setNative(el, value) {
    var proto = el.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype, d = Object.getOwnPropertyDescriptor(proto, "value");
    d.set.call(el, String(value));
    el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function rangeBy(re, doc) {
    var all = Array.prototype.slice.call((doc || document).querySelectorAll('input[type="range"]'));
    for (var i = 0; i < all.length; i++) {
      var l = all[i].closest("label"), t = l ? l.textContent : (all[i].parentElement ? all[i].parentElement.textContent : "");
      if (re.test(t)) return all[i];
    }
    return null;
  }
  function dialogSubmit(doc) {   // the form's own Create room button (the page also has a Create room button that opens the form)
    var r = rangeBy(/bots/i, doc), el = r;
    while (el && el.parentElement) {
      el = el.parentElement;
      var bs = Array.prototype.slice.call(el.querySelectorAll("button")).filter(function (b) { return /create room/i.test(txt(b)) && !b.disabled; });
      if (bs.length) return bs[bs.length - 1];
    }
    return null;
  }
  function state(doc) {   // which screen the game is showing
    doc = doc || document;
    if (findBtn(/^ready up$/i, doc) || findBtn(/^(un)?ready$/i, doc) || findBtn(/^start$/i, doc)) return "lobby";
    if (rangeBy(/bots/i, doc)) return "dialog";
    if (findBtn(/create room/i, doc)) return "live";
    return "other";
  }
  function pointsLeft(doc) {   // [car, driver, crew] "N points left" in page order, or null
    var out = [], els = Array.prototype.slice.call((doc || document).querySelectorAll("*")).filter(function (e) { return !e.children.length && /^\d+ points? left$/i.test(e.textContent.trim()); });
    els.forEach(function (e) { out.push(parseInt(e.textContent, 10)); });
    return out.length >= 3 ? out.slice(0, 3) : null;
  }
  function modeBtn(re, doc) { var l = buttons(doc).filter(function (b) { return re.test(txt(b)); }); return l.length ? l[0] : null; }
  async function fillDialog(plan, track, laps, doc, pause, seats, bots) {   // the Create room form: PRIVATE + SETUP POINTS tiles, seats, bots, laps, track, pit racing (the point budgets are set in the lobby; older builds had sliders for them here)
    doc = doc || document; pause = pause === undefined ? 120 : pause;
    var set = function (re, v) { var r = rangeBy(re, doc); if (r) { setNative(r, Math.max(Number(r.min || 0), Math.min(Number(r.max || v), v))); } return !!r; };
    var priv = modeBtn(/^private/i, doc), sp = modeBtn(/^setup points/i, doc);
    if (!priv || !sp) return "the room form's PRIVATE / SETUP POINTS tiles were not found";
    priv.click(); sp.click();
    await sleep(pause);
    set(/player seats/i, seats || 1);
    if (bots !== "" && bots !== undefined && bots !== null) set(/bots/i, Number(bots));
    set(/car setup points/i, plan.budgets.car); set(/driver setup points/i, plan.budgets.driver); set(/pit crew points/i, plan.budgets.crew);
    if (laps) set(/laps/i, laps);
    var sel = Array.prototype.slice.call(doc.querySelectorAll("select")).filter(function (s) { return Array.prototype.some.call(s.options, function (o) { return /pit lane|circuit|park/i.test(o.text); }); })[0];
    if (sel && track) {
      var norm = function (x) { return String(x).toLowerCase().replace(/\s*[\u00b7].*$/, "").replace(/[^a-z0-9]+/g, " ").trim(); }, want = norm(track);
      var opt = Array.prototype.filter.call(sel.options, function (o) { return norm(o.text) === want || o.value === want.replace(/ /g, "-"); })[0] || Array.prototype.filter.call(sel.options, function (o) { return norm(o.text).indexOf(want) === 0; })[0];
      if (!opt) return "track not in the list: " + track;
      setNative(sel, opt.value);
    }
    var pit = Array.prototype.slice.call(doc.querySelectorAll('input[type="checkbox"]')).filter(function (c) { return /pit racing/i.test((c.closest("label") || c.parentElement || {}).textContent || ""); })[0];
    if (pit && !pit.checked) pit.click();
    await sleep(pause);
    return "";
  }
  async function applyLobby(plan, doc, pause) {   // tyre, fuel, then every stat reset to 1 and every stat raised to the target. Returns "" when all three budgets end at 0 left.
    doc = doc || document; pause = pause === undefined ? 40 : pause;
    if (plan.comp) { var tb = buttons(doc).filter(function (b) { return txt(b).toUpperCase() === plan.comp; })[0]; if (tb) tb.click(); await sleep(pause); }
    if (plan.fuel) { var fr = rangeBy(/fuel load/i, doc); if (fr) setNative(fr, Math.max(Number(fr.min || 0), Math.min(Number(fr.max || plan.fuel), plan.fuel))); }
    var errs = [], todo = [];
    for (var g in GROUPS) for (var i = 0; i < GROUPS[g].length; i++) {
      var name = GROUPS[g][i];
      if (!findBtnAny("remove point from " + name, doc) || !findBtnAny("add point to " + name, doc)) { errs.push("no buttons for " + name); continue; }
      todo.push({ g: g, i: i, name: name });
    }
    // Every stat back to 1 first, then the adds: a lobby that is reused still holds the last test's points, so adding to one stat before the others are reset can run out of points
    for (var t = 0; t < todo.length; t++) { var rem = findBtnAny("remove point from " + todo[t].name, doc); for (var k = 0; k < 9; k++) { if (rem) rem.click(); await sleep(pause); } }
    for (t = 0; t < todo.length; t++) { var add = findBtnAny("add point to " + todo[t].name, doc); for (k = 1; k < plan.stats[todo[t].g][todo[t].i]; k++) { if (add) add.click(); await sleep(pause); } }
    await sleep(200);
    var left = pointsLeft(doc);
    if (!left) errs.push("could not read 'points left'");
    else if (left.some(function (v) { return v !== 0; })) errs.push("points left " + left.join("/") + " (expected 0/0/0)");
    return errs.join("; ");
  }
  // ---- after a race: the game's results screen is drawn on a canvas whose only button ("< Back") closes the room and lands on the Ranked menu; opening the room's own link instead returns to the same lobby
  function roomOf(search) { var m = /[?&]room=([A-Za-z0-9]{4,12})/.exec(String(search || "")); return m ? m[1] : ""; }
  // r = {back, room, t, tc}. -> "none" (not returning to a room) | "reuse" (the room's lobby is open: carry on in it) | "click" (the results screen is up: press its Back to lobby button) | "wait" | "gone" (the room closed or did not come back in time: carry on from the Ranked screen)
  // A room that has finished its race is dropped by the game when the page is opened again by its link, so the way back is the results screen's own button, pressed without leaving the page.
  function backStep(r, st, search, text, now) {
    if (!r || !r.back) return "none";
    if (st === "lobby" && r.room && roomOf(search) === r.room) return "reuse";
    if (/room no longer exists|race just finished/i.test(String(text || "")) || now - (r.t || 0) > 60000 || st === "live" || st === "dialog") return "gone";
    if (st === "other" && now - (r.t || 0) >= 2500 && now - (r.tc || 0) >= 3000) return "click";
    return "wait";
  }
  // The results screen is drawn on the game's canvas. Back to lobby is the green button left of Leave in the bottom control strip: the pair is centred, each min(430, (W-104)/2) wide and 88 high, the strip is 215 high for a driver. Canvas pixels.
  function lobbyPoint(w, h) { var a = Math.min(430, (w - 104) / 2); return { x: w / 2 - a / 2 - 12, y: h - 107.5 }; }
  function clickToLobby(doc) {   // press and release on the canvas at that point; resolves false when there is no canvas to press
    doc = doc || document;
    var c = doc.querySelector("canvas"); if (!c || !c.width || !c.height) return Promise.resolve(false);
    var r = c.getBoundingClientRect(); if (!r.width || !r.height) return Promise.resolve(false);
    var p = lobbyPoint(c.width, c.height), x = r.left + p.x * r.width / c.width, y = r.top + p.y * r.height / c.height;
    var win = doc.defaultView || window, PE = win.PointerEvent || win.MouseEvent;
    function ev(t, down) { return new PE(t, { bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: 1, pointerType: "mouse", isPrimary: true, button: 0, buttons: down ? 1 : 0 }); }
    c.dispatchEvent(ev("pointermove", false)); c.dispatchEvent(ev("pointerdown", true));
    return new Promise(function (res) { setTimeout(function () { c.dispatchEvent(ev("pointerup", false)); res(true); }, 120); });
  }
  function sameRoom(r, laps) { return !!(r && r.room && r.roomLaps && laps && Number(laps) === Number(r.roomLaps)); }   // the lap count is fixed when a room is created
  function findBtnAny(label, doc) { var l = label.toLowerCase(); return buttons(doc).filter(function (b) { return (b.getAttribute("aria-label") || "").toLowerCase() === l; })[0] || null; }
  return { parseKey: parseKey, parseChanges: parseChanges, tacticMessages: tacticMessages, chassisNow: chassisNow, chooseChassis: chooseChassis, dialogSubmit: dialogSubmit, state: state, roomOf: roomOf, backStep: backStep, lobbyPoint: lobbyPoint, clickToLobby: clickToLobby, sameRoom: sameRoom, fillDialog: fillDialog, applyLobby: applyLobby, findBtn: findBtn, pointsLeft: pointsLeft, sleep: sleep };
})();
// ==RUNNER CORE END==

// ==CORE START==
// Ranked test-rig core: turns one finished recording into run rows. A line-for-line port of pll_testloop.py / pll_telemetry.py / pll_merge.py (own perspective only).
// This block is pasted unchanged into tools/pll_recorder.user.js; tests/node_core_test.js runs it against the Python output.
var RK = (function () {
  var SETUP_COLS = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"];
  var EXTRA_COLS = ["Car type", "Strategy", "Pace mode", "Defend"];
  var TYRES = { 0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet" };
  var BUILD_SKIP = { banner: 1, country: 1, avatar: 1, icon: 1, color: 1, colour: 1, flag: 1 };
  function isNum(x) { return typeof x === "number" && isFinite(x); }
  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function r3(x) { return Math.round(x * 1000) / 1000; }
  function median(a) {
    if (!a.length) return null;
    var s = a.slice().sort(function (x, y) { return x - y; }), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  function sortedSnaps(rec, need) {
    return (rec.snapshots || []).filter(function (s) { return isObj(s) && "tick" in s && (!need || need(s)); }).sort(function (a, b) { return a.tick - b.tick; });
  }
  function flat(d, pre, out, depth) {
    pre = pre || ""; out = out || {}; depth = depth || 0;
    Object.keys(d || {}).forEach(function (k) {
      if (BUILD_SKIP[k]) return;
      var v = d[k], key = pre + k;
      if (isObj(v) && depth < 2) flat(v, key + ".", out, depth + 1);
      else if (typeof v === "string" || typeof v === "number" || typeof v === "boolean" || v === null) out[key] = v;
      else if (Array.isArray(v) && v.length <= 12 && v.every(function (x) { return typeof x === "string" || typeof x === "number"; })) out[key] = v.join(", ");
    });
    return out;
  }
  function racers(rec) {
    var out = [];
    ((rec.hello || {}).racers || []).forEach(function (r0, i) {
      var r = isObj(r0) ? r0 : {}, f = flat(r), name = "";
      ["handle", "name", "driver", "displayName", "username"].some(function (k) { if (r[k]) { name = String(r[k]); return true; } return false; });
      if (!name) name = "Racer " + (i + 1);
      var o = { idx: i, name: name };
      Object.keys(f).forEach(function (k) { o[k] = f[k]; });
      o.idx = i; o.name = name;
      out.push(o);
    });
    return out;
  }
  function perspectives(rec) {
    var h = rec.hello || {}, names = racers(rec).map(function (r) { return r.name; }), out = [];
    (h.perspectives || []).forEach(function (p) { if (isObj(p) && Number.isInteger(p.idx)) out.push(p); });
    var me = h.myIdx, ys = h.youStats;
    if (Number.isInteger(me) && isObj(ys) && !out.some(function (p) { return p.idx === me; }))
      out.push({ idx: me, name: me >= 0 && me < names.length ? names[me] : "Racer " + (me + 1), youStats: ys, recordedAt: rec.recordedAt || "" });
    return out;
  }
  function series(rec) {
    var length = Number(((rec.hello || {}).track || {}).length || 0);
    var snaps = sortedSnaps(rec, function (s) { return Array.isArray(s.s); });
    if (!snaps.length) return { ticks: [], cols: [] };
    var n = snaps[0].s.length, ticks = [], cols = [], last = [], off = [], i;
    for (i = 0; i < n; i++) { cols.push([]); last.push(0); off.push(0); }
    snaps.forEach(function (s) {
      if ((ticks.length && s.tick === ticks[ticks.length - 1]) || s.s.length !== n) return;
      s.s.forEach(function (x0, i) {
        var x = Number(x0 || 0);
        if (length && x < last[i] - length / 2) off[i] += length * Math.max(1, Math.round((last[i] - x) / length));
        last[i] = x;
        cols[i].push(x + off[i]);
      });
      ticks.push(s.tick);
    });
    return { ticks: ticks, cols: cols };
  }
  function laps(rec) {
    var h = rec.hello || {}, length = Number((h.track || {}).length || 0), rate = Number(h.tickRate || 30) || 30;
    var se = series(rec), ticks = se.ticks, cols = se.cols;
    if (!ticks.length || !cols.length || length <= 0) return null;
    var n = cols.length, k, t0 = ticks[0];
    for (k = 0; k < ticks.length; k++) { if (cols.some(function (c) { return c[k] > 0.5; })) { t0 = ticks[k]; break; } }
    var total = parseInt(h.laps || 0, 10);
    if (!total) total = Math.max.apply(null, cols.map(function (c) { return Math.floor(c[c.length - 1] / length); }));
    var marks = [], lap, i;
    for (lap = 0; lap < total; lap++) { var row = []; for (i = 0; i < n; i++) row.push(null); marks.push(row); }
    cols.forEach(function (c, i) {
      var k = 0;
      for (var lap = 1; lap <= total; lap++) {
        var target = lap * length;
        while (k < c.length && c[k] < target) k++;
        if (k >= c.length) break;
        var tk;
        if (k === 0 || c[k] === c[k - 1]) tk = ticks[k];
        else tk = ticks[k - 1] + (ticks[k] - ticks[k - 1]) * (target - c[k - 1]) / (c[k] - c[k - 1]);
        marks[lap - 1][i] = r3((tk - t0) / rate);
      }
    });
    var times = [];
    for (lap = 0; lap < total; lap++) {
      var tr = [];
      for (i = 0; i < n; i++) {
        var a = lap ? marks[lap - 1][i] : 0.0, b = marks[lap][i];
        tr.push(a === null || b === null ? null : r3(b - a));
      }
      times.push(tr);
    }
    return { length: length, rate: rate, laps: total, times: times, marks: marks };
  }
  function results(rec, names) {
    var rows = [];
    (((rec.finish || {}).results) || []).forEach(function (r) {
      if (!isObj(r)) return;
      var i = r.racerIdx;
      rows.push({ Pos: r.finishPos === undefined ? null : r.finishPos, Racer: Number.isInteger(i) && i < names.length ? names[i] : "Racer " + i, "Best lap": r.bestLap === undefined ? null : r.bestLap,
        "Gap to winner": r.gapToWinner === undefined ? null : r.gapToWinner, Stops: r.stops === undefined ? null : r.stops, DNF: r.dnf ? "yes" + (r.dnfReason ? " (" + r.dnfReason + ")" : "") : "" });
    });
    return rows.sort(function (a, b) { var an = a.Pos === null, bn = b.Pos === null; return an !== bn ? (an ? 1 : -1) : (a.Pos || 0) - (b.Pos || 0); });
  }
  function setupOf(you) {
    you = you || {};
    var car = you.stats || {}, drv = you.driver || {}, crew = you.crew || {}, t = you.tyres, comp;
    if (typeof t === "string") comp = t; else comp = t === undefined || t === null ? "" : (TYRES[t] !== undefined ? TYRES[t] : "Code " + t);
    var vals = [car.engine, car.handling, car.aero, car.reliability, drv.pace, drv.focus, drv.control, drv.racecraft, drv.intellect, drv.nerve, comp, you.fuelStart, crew.tyreGun, crew.fuelRig, crew.mechanics, crew.calm];
    return vals.map(function (v) { return v === undefined || v === null ? "" : v; });
  }
  function keyOf(setup) { return setup.map(function (v) { return v === null || v === undefined ? "" : String(v); }).join("|"); }
  function nk(k) { return String(k).toLowerCase().replace(/[^a-z0-9]/g, ""); }
  function vocab(v, words) { var t = String(v).trim().toLowerCase(); for (var i = 0; i < words.length; i++) if (t.indexOf(words[i].toLowerCase()) >= 0) return words[i]; return ""; }
  function tacticsOf(rec, idx) {
    var h = rec.hello || {}, flats = [], rs = racers(rec);
    if (idx >= 0 && idx < rs.length) flats.push(rs[idx]);
    perspectives(rec).forEach(function (p) { if (p.idx === idx && isObj(p.youStats)) flats.push(flat(p.youStats)); });
    if (h.myIdx === idx && isObj(h.youStats)) flats.push(flat(h.youStats));
    var out = { car: "", strategy: "", mode: "", defend: "" };
    flats.forEach(function (f) {
      Object.keys(f).forEach(function (k) {
        var v = f[k], n = nk(k);
        if (v === null || v === undefined || typeof v === "object") return;
        if (!out.strategy && n.indexOf("strateg") >= 0) out.strategy = vocab(v, ["Safe", "Balanced", "Attack"]);
        else if (!out.mode && (/mode$/.test(n) || n.indexOf("stance") >= 0 || n.indexOf("pacing") >= 0) && n.indexOf("weather") < 0 && n.indexOf("wx") < 0) out.mode = vocab(v, ["Conserve", "Balanced", "Push"]);
        else if (!out.defend && (n.indexOf("defend") >= 0 || n.indexOf("defens") >= 0)) {
          var t = String(v).trim().toLowerCase();
          out.defend = ["on", "true", "1", "yes", "active", "defend"].indexOf(t) >= 0 ? "On" : ["off", "false", "0", "no", "none"].indexOf(t) >= 0 ? "Off" : "";
        } else if (!out.car && (/cartype$/.test(n) || ["cartypeid", "cartypename", "carclass", "carmodel", "carname", "chassistype"].indexOf(n) >= 0)) out.car = String(v).trim().slice(0, 40);
      });
    });
    if (!out.car) {   // the chassis the game reports for the racer (formula, v1 capsule ...)
      for (var q = 0; q < flats.length && !out.car; q++) { var mdl = flats[q].model; if (typeof mdl === "string" && mdl.trim()) out.car = mdl.trim().toLowerCase().slice(0, 40); }
    }
    if (h.myIdx === idx) {   // what this recorder sent to the game during the race (the stream does not carry strategy, pace or defend)
      var sent = inputTactics(rec);
      ["strategy", "mode", "defend"].forEach(function (k) { if (!out[k] && sent[k]) out[k] = sent[k]; });
    }
    return out;
  }
  var PACE_WORDS = { conserve: "Conserve", neutral: "Balanced", balanced: "Balanced", push: "Push" };
  function inputTactics(rec) {   // the strategy, pace and defend the race started with (rec.inputs = [{at, msg, by}]). The page re-sends its own last values when a race starts, and they are left over from the previous race's clicks; what the test runner then set is the setup that was tested, so it wins. With no runner message the first value sent is used.
    var first = {}, ran = {};
    function take(store, k, v) { if (!(k in store)) store[k] = v; }
    (rec.inputs || []).forEach(function (i) {
      var m = isObj(i) ? i.msg : null;
      if (!isObj(m)) return;
      var both = i.by === "runner" ? [first, ran] : [first];
      both.forEach(function (st) {
        if ("aggression" in m) take(st, "strategy", vocab(m.aggression, ["Safe", "Balanced", "Attack"]));
        if ("pace" in m) take(st, "mode", PACE_WORDS[String(m.pace).trim().toLowerCase()] || "");
        if ("defend" in m) take(st, "defend", m.defend === true ? "On" : m.defend === false ? "Off" : "");
      });
    });
    var out = {};
    ["strategy", "mode", "defend"].forEach(function (k) { if (k in ran) out[k] = ran[k]; else if (k in first) out[k] = first[k]; });
    return out;
  }
  function inputLog(rec) {   // [ms since the first input, message] pairs for the run's Raw JSON (at most 40)
    var ins = (rec.inputs || []).filter(function (i) { return isObj(i) && isObj(i.msg); });
    if (!ins.length) return [];
    var t0 = ins[0].at || 0;
    return ins.slice(0, 40).map(function (i) { return [Math.floor((i.at || t0) - t0), i.msg]; });
  }
  function nitroUses(rec, idx) {
    var h = rec.hello || {}, length = Number((h.track || {}).length || 0), snaps = sortedSnaps(rec), ticks = snaps.map(function (x) { return x.tick; });
    function place(tick) {
      if (!length || !ticks.length) return "";
      var j;
      if (ticks.length < 4000) { j = 0; var bd = Infinity; ticks.forEach(function (t, i) { var d = Math.abs(t - tick); if (d < bd) { bd = d; j = i; } }); }
      else { j = ticks.length - 1; for (var i = 0; i < ticks.length; i++) if (ticks[i] >= tick) { j = i; break; } }
      var s_ = snaps[j].s || [];
      if (!(idx >= 0 && idx < s_.length) || s_[idx] === null || s_[idx] === undefined) return "";
      var d = Number(s_[idx]);
      return "L" + (Math.floor(d / length) + 1) + " " + Math.round(100 * (d - length * Math.floor(d / length)) / length) + "%";
    }
    var ev = (rec.events || []).filter(function (e) { return isObj(e) && String(e.type === undefined ? "" : e.type).toLowerCase().indexOf("nitro") >= 0 && (e.racerIdx === idx || e.racerIdx === null || e.racerIdx === undefined); });
    if (ev.length) return [ev.length, ev.map(function (e) { return place(e.t || 0); }).filter(Boolean).join("; ")];
    var uses = [], last = null, falling = false;
    snaps.forEach(function (x) {
      var v = x.nitro;
      if (!Array.isArray(v) || !(idx >= 0 && idx < v.length) || !isNum(v[idx])) return;
      var cur = Number(v[idx]);
      if (last !== null) {
        if (cur < last - 1e-6 && !falling) { falling = true; uses.push(place(x.tick)); }
        else if (cur >= last - 1e-6) falling = false;
      }
      last = cur;
    });
    return [uses.length, uses.filter(Boolean).join("; ")];
  }
  function clean(times) {
    var pts = [], i;
    times.forEach(function (t, i) { if (t !== null && t !== undefined && i > 0 && t > 0) pts.push([i + 1, Number(t)]); });
    var dropped = times.length && times[0] !== null && times[0] !== undefined ? [1] : [];
    if (pts.length >= 3) {
      for (var rep = 0; rep < 2; rep++) {
        var m = median(pts.map(function (p) { return p[1]; })), mad = median(pts.map(function (p) { return Math.abs(p[1] - m); }));
        var lim = m + Math.max(3 * 1.4826 * mad, 0.03 * m), keep = pts.filter(function (p) { return p[1] <= lim; });
        pts.forEach(function (p) { if (p[1] > lim) dropped.push(p[0]); });
        if (keep.length === pts.length) break;
        pts = keep;
      }
    }
    var slope = null;
    if (pts.length >= 3) {
      var xs = pts.map(function (p) { return p[0]; }), ys = pts.map(function (p) { return p[1]; });
      var mx = xs.reduce(function (a, b) { return a + b; }, 0) / xs.length, my = ys.reduce(function (a, b) { return a + b; }, 0) / ys.length, den = 0, nu = 0;
      xs.forEach(function (x, i) { den += (x - mx) * (x - mx); nu += (x - mx) * (ys[i] - my); });
      slope = den ? Math.round(nu / den * 10000) / 10000 : null;
    }
    var uniq = dropped.filter(function (v, i, a) { return a.indexOf(v) === i; }).sort(function (a, b) { return a - b; });
    return { clean: pts, median: pts.length ? r3(median(pts.map(function (p) { return p[1]; }))) : null, n: pts.length, slope: slope, dropped: uniq };
  }
  function wxState(w) {
    if (isObj(w)) w = isObj(w.out) ? w.out.now : w.now;
    return typeof w === "string" ? w.trim().toLowerCase() : "";
  }
  function weatherByLap(rec, idx, length, total) {
    var out = [], cur = "", j;
    for (j = 0; j < total; j++) out.push("");
    (rec.snapshots || []).forEach(function (sn) {
      var st = wxState((sn || {}).wx), pos = (sn || {}).s, lap;
      try { lap = length && pos ? Math.min(total, Math.floor(pos[idx] / length) + 1) : 1; if (!isFinite(lap)) lap = 1; } catch (e) { lap = 1; }
      if (st) cur = st;
      if (lap - 1 >= 0 && lap - 1 < total && cur) out[lap - 1] = cur;
    });
    var last = "";
    for (j = 0; j < total; j++) { if (out[j]) last = out[j]; else if (last) out[j] = last; }
    return out;
  }
  function weatherOf(rec, idx, length, total, dropped) {
    var per = [];
    if (total && length) per = weatherByLap(rec, idx, length, total);
    else (rec.snapshots || []).forEach(function (sn) { var st = wxState((sn || {}).wx); if (st && (!per.length || per[per.length - 1] !== st)) per.push(st); });
    var known = per.filter(Boolean);
    if (!known.length) return ["unknown", false, per];
    var drop = dropped || [], cl = per.filter(function (w, n) { return w && drop.indexOf(n + 1) < 0; });
    if (!cl.length) cl = known;
    var uniq = cl.filter(function (v, i, a) { return a.indexOf(v) === i; }).sort(), top = uniq[0];
    uniq.forEach(function (u) { if (cl.filter(function (x) { return x === u; }).length > cl.filter(function (x) { return x === top; }).length) top = u; });
    var kset = known.filter(function (v, i, a) { return a.indexOf(v) === i; });
    return [top, kset.length > 1, per];
  }
  function fuelUse(rec, idx, length, total, start) {
    var snaps = sortedSnaps(rec), pts = [];
    snaps.forEach(function (x) {
      var v = x.fuel;
      if (Array.isArray(v) && idx >= 0 && idx < v.length && isNum(v[idx])) {
        var s_ = x.s || [], d = idx < s_.length && isNum(s_[idx]) ? Number(s_[idx]) : null;
        pts.push([Number(v[idx]), d]);
      }
    });
    var out = { start: isNum(start) ? start : null, end: null, used: null, per_lap: null, added: null, by_lap: "" };
    if (!pts.length) return out;
    if (out.start === null) out.start = pts[0][0];
    var used = 0, added = 0, i;
    for (i = 0; i + 1 < pts.length; i++) {
      var a = pts[i][0], b = pts[i + 1][0];
      if (b < a - 1e-9) used += a - b; else if (b > a + 1e-9) added += b - a;
    }
    out.end = r3(pts[pts.length - 1][0]); out.used = r3(used); out.added = r3(added);
    var laps_ = Math.max(1, parseInt(total || 0, 10));
    if (length && total) {
      out.per_lap = r3(used / laps_);
      var marks = [];
      for (var lap = 1; lap <= laps_; lap++) {
        var seen = pts.filter(function (p) { return p[1] !== null && p[1] <= lap * length; });
        if (seen.length) marks.push("L" + lap + " " + Math.round(seen[seen.length - 1][0] * 100) / 100);
      }
      out.by_lap = marks.join("; ");
    }
    return out;
  }
  function extrasOf(rec, idx, you, length, total) {   // 22 more facts about one racer's race (mirror of pll_testloop.extras_of)
    var h = rec.hello || {}; you = you || {};
    var rs = h.racers || [], me = idx >= 0 && idx < rs.length && isObj(rs[idx]) ? rs[idx] : {}, snaps = sortedSnaps(rec);
    var series = function (key) {
      var out = [];
      snaps.forEach(function (x) { var v = x[key]; if (Array.isArray(v) && idx >= 0 && idx < v.length && isNum(v[idx])) { var s_ = x.s || []; out.push([Number(v[idx]), idx < s_.length && isNum(s_[idx]) ? Number(s_[idx]) : null]); } });
      return out;
    };
    var bl = function (v) { return v === null || v === undefined ? "" : v; }, first = function (v) { return v ? v : null; };
    var wear = series("wear"), hp = series("hp"), dmg = series("dmg"), press = series("press"), speed = series("v"), byLap = "";
    var mx = function (a) { return Math.max.apply(null, a.map(function (p) { return p[0]; })); }, mn = function (a) { return Math.min.apply(null, a.map(function (p) { return p[0]; })); };
    var rnd = function (v) { return Math.floor(v + 0.5); };   // python round() is banker's; recorded values here are whole numbers or .x so half-up matches
    if (wear.length && length && total) {
      var marks = [];
      for (var lap = 1; lap <= Math.max(1, parseInt(total, 10)); lap++) { var seen = wear.filter(function (p) { return p[1] !== null && p[1] <= lap * length; }); if (seen.length) marks.push("L" + lap + " " + rnd(seen[seen.length - 1][0])); }
      byLap = marks.join("; ");
    }
    var ev = (rec.events || []).filter(isObj), mine = function (e) { return e.racerIdx === idx; }, both = function (e) { return e.racerIdx === idx || e.racerIdx2 === idx; };
    var count = function (t, f) { return ev.filter(function (e) { return e.type === t && f(e); }).length; };
    var sling = ev.filter(function (e) { return e.type === "slingshot" && mine(e); });
    var fin = ((rec.finish || {}).results || []).filter(function (r) { return isObj(r) && r.racerIdx === idx; })[0] || null;
    var kind = [h.kind, h.visibility, h.carSource].map(function (x) { return x || ""; }).join("/").replace(/^\/+|\/+$/g, ""), pit = h.pit || {};
    var secs = sling.reduce(function (a, e) { return a + Number(e.dur || 0); }, 0);
    return [bl(first(you.model) || me.model), bl(you.nitro), you.fuelStart === null || you.fuelStart === undefined ? "auto" : you.fuelStart, wear.length ? rnd(wear[wear.length - 1][0]) : "", byLap,
      hp.length ? rnd(mn(hp)) : "", dmg.length ? rnd(mx(dmg)) : "", press.length ? rnd(mx(press)) : "", speed.length ? Math.round(mx(speed) * 10) / 10 : "", count("mistake", mine), count("contact", both),
      sling.length, Math.round(secs * 100) / 100, count("battle", both), count("overtake", mine), fin ? bl(fin.finishPos) : "", fin ? bl(fin.gapToWinner) : "", fin ? (fin.dnf ? "yes" : "no") : "", rs.length || "", kind, bl(pit.wearX), bl(pit.tank)];
  }
  function runRows(rec, raceId) {
    var L = laps(rec);
    if (!L) return [];
    var rs = racers(rec), names = rs.map(function (r) { return r.name; });
    var per = names.map(function (_, i) { return clean(L.times.map(function (row) { return row[i]; })); });
    var res = {};
    results(rec, names).forEach(function (r) { res[r.Racer] = r; });
    var h = rec.hello || {}, tk = h.track || {}, track = String(tk.name || tk.id || h.trackSlug || ""), out = [];
    perspectives(rec).forEach(function (p) {
      var i = p.idx;
      if (!(i >= 0 && i < names.length)) return;
      var times = L.times.map(function (row) { return row[i]; }), valid = times.filter(function (t) { return t; });
      if (!valid.length) return;
      var others = []; names.forEach(function (_, j) { if (j !== i && per[j].median) others.push(per[j].median); });
      var other = others.length ? r3(median(others)) : null, c = per[i];
      var wx = weatherOf(rec, i, L.length, L.laps, c.dropped), weather = wx[0], changed = wx[1], wxl = wx[2];
      var stops = (res[names[i]] || {}).Stops;
      var pitted = (isNum(stops) && stops > 0) || c.dropped.some(function (d) { return d > 1; }) ? "yes" : "no";
      var setup = setupOf(p.youStats), tac = tacticsOf(rec, i), nit = nitroUses(rec, i), fuel = fuelUse(rec, i, L.length, L.laps, (p.youStats || {}).fuelStart), extra = extrasOf(rec, i, p.youStats, L.length, L.laps);
      var full = setup.concat([tac.car, tac.strategy, tac.mode, tac.defend]), setupObj = {};
      SETUP_COLS.concat(EXTRA_COLS).forEach(function (k, n) { setupObj[k] = full[n]; });
      var raw = { race: raceId, track: track, laps: L.laps, driver: names[i], weather: weather, weatherChanged: changed, weatherByLap: wxl, setup: setupObj, nitro: { uses: nit[0], where: nit[1] }, fuel: fuel, times: times, dropped: c.dropped, others: {}, result: res[names[i]] || {} };
      names.forEach(function (nm, j) { if (j !== i) raw.others[nm] = L.times.map(function (row) { return row[j]; }); });
      var ilog = h.myIdx === i ? inputLog(rec) : [];
      if (ilog.length) raw.inputs = ilog;
      var text = JSON.stringify(raw);
      if (text.length > 45000) { delete raw.others; text = JSON.stringify(raw); }
      var sum = valid.reduce(function (a, b) { return a + b; }, 0);
      out.push({ driver: names[i], track: track, setup: setup, key: keyOf(full), car: tac.car, strategy: tac.strategy, mode: tac.mode, defend: tac.defend, nitro_n: nit[0], nitro_where: nit[1], fuel: fuel, extra: extra,
        fastest: r3(Math.min.apply(null, valid)), slowest: r3(Math.max.apply(null, valid)), average: r3(sum / valid.length), total: r3(sum), laps: valid.length, pitted: pitted, raw: text,
        weather: weather, changed: changed ? "yes" : "no", other: other, clean_n: c.n, clean_median: c.median, slope: c.slope, race_id: raceId });
    });
    return out;
  }
  function sheetCells(run) {   // columns B to AF (31 cells): the Run # in column A is added by the sheet script
    return run.setup.concat([run.fastest, run.slowest, run.average, run.total, run.laps, run.pitted, run.raw, "", "", run.weather, run.changed, run.other === null ? "" : run.other, run.clean_n, run.clean_median === null ? "" : run.clean_median, run.slope === null ? "" : run.slope]);
  }
  function tailCells(run) {
    var f = run.fuel || {}, bl = function (v) { return v === null || v === undefined ? "" : v; };
    return [run.race_id, run.car, run.strategy, run.mode, run.defend, run.nitro_n, run.nitro_where, bl(f.start), bl(f.end), bl(f.used), bl(f.per_lap), bl(f.added), f.by_lap || ""].concat(run.extra || []);
  }
  function mapIntel(rec) {
    var h = rec.hello || {}, t = h.track || {}, name = String(t.name || t.id || h.trackSlug || "").trim(), fastest = null, who = "", L = laps(rec), names = racers(rec).map(function (r) { return r.name; });
    if (L) L.times.forEach(function (row) { row.forEach(function (x, i) { if (x && x > 0 && (fastest === null || x < fastest)) { fastest = r3(x); who = i < names.length ? names[i] : ""; } }); });
    var seen = [];
    (rec.snapshots || []).forEach(function (s) { var now = ((((s || {}).wx || {}).out) || {}).now; if (typeof now === "string" && now && seen.indexOf(now) < 0) seen.push(now); });
    return { map: name, id: String(t.id || h.trackSlug || ""), length: t.length || "", laps: h.laps || "", fastest: fastest, by: who, weather: seen, ranked: !!h.ranked, data: JSON.stringify(flat(t)).slice(0, 3000) };
  }
  return { laps: laps, racers: racers, clean: clean, runRows: runRows, sheetCells: sheetCells, tailCells: tailCells, mapIntel: mapIntel, weatherOf: weatherOf, fuelUse: fuelUse, nitroUses: nitroUses, tacticsOf: tacticsOf, setupOf: setupOf, keyOf: keyOf, perspectives: perspectives };
})();
// ==CORE END==

  // Grants run in Tampermonkey's isolated world; intercept the page's socket.
  var page = unsafeWindow;
  var NativeWS = page.WebSocket;
  if (!NativeWS || page.__pllRec || page.__pllAdvisoryInstalled) return;
  page.__pllAdvisoryInstalled = true;
  var rec = null, button = null, panel = null, latest = {}, lastMessage = 0, done = false, lastSentId = "";
  var warnCache = [], warnAt = 0, retries = 0;
  var appStatus = "App upload: not configured", runStatus = "", rigKnown = null, appSending = false, guide = null, guideStatus = "";
  var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit"];
  var tyreNames = { 0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet" };

  function cfg() {
    return { url: GM_getValue("pll_app_url", "") || UPLOAD_URL, key: GM_getValue("pll_app_key", "") || UPLOAD_KEY, label: GM_getValue("pll_app_label", "") || UPLOAD_LABEL };
  }
  var URL_OK = /^https:\/\/script\.google\.com\/(?:a\/macros\/[A-Za-z0-9.\-]+|macros(?:\/u\/\d+)?)\/s\/[A-Za-z0-9_-]+\/exec(?:\?.*)?$/;   // also the Google Workspace form: /a/macros/<domain>/s/<id>/exec
  function appConfigured() { var c = cfg(); return !!(c.url && c.key); }
  function resetAppStatus() { rigKnown = null; runStatus = ""; appStatus = appConfigured() ? "App upload: ready" : "App upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"; }
  resetAppStatus();

  function fresh(hello) {
    rec = { v: 1, app: "pll-recorder", recordedAt: new Date().toISOString(), url: location.href, hello: hello, snapshots: [], events: [], phases: [], inputs: [], finish: null, n: 0 };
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
    deliver(rec, false);
  }
  // Where a finished race goes. The recording always goes to the uploads tab (the app's Telemetry). When the receiving workbook is a test workbook (it has the hidden Template tabs) the run rows
  // are ALSO written straight into the map's tab, so a manual run, on any map, updates the sheet by itself and a map the sheet has not seen yet gets its tabs made. Test-runner mode sends only the runs.
  function deliver(race, force) {
    if (DIRECT_RUNS) { sendRuns(race, 0, false); return; }
    sendToApp(race, force);
    withRig(function () { sendRuns(race, 0, true); });
  }
  function withRig(go) {   // asks the script once (and remembers) whether it sits in a test workbook; an older script does not say, so nothing is sent to it
    if (rigKnown === true) { go(); return; }
    if (rigKnown === false) return;
    var c = cfg();
    if (!c.url || !c.key) return;
    post(c.url, { key: c.key, action: "ping" }, function (r) {
      if (!(r && r.ok)) return;
      rigKnown = r.rig === true;
      if (rigKnown) go();
      else if (r.rig === undefined) runStatus = "Runs: the sheet script is older than this recorder, so runs are only written by the app's sync (paste the latest pll_upload.gs and Deploy a new version)";
    }, function () {}, 30000);
  }
  // Test rig: compute the run rows here and have the script write them into the map tab, the plan and Map intel. A failed send is retried; the script ignores a repeat.
  function gameBuild() {   // which version of the game is running: the file names of its live page and layout scripts change with every deploy
    try {
      var names = performance.getEntriesByType("resource").map(function (e) { return e.name; }), pick = function (re) { for (var i = 0; i < names.length; i++) { var m = re.exec(names[i]); if (m) return m[1]; } return ""; };
      var live = pick(/\/app\/live\/page-([0-9a-f]+)\.js/), lay = pick(/\/app\/layout-([0-9a-f]+)\.js/);
      return live || lay ? "live-" + (live || "?") + "/layout-" + (lay || "?") : "";
    } catch (_) { return ""; }
  }
  function sendRuns(race, attempt, side) {
    var c = cfg(), say = function (m) { if (side) runStatus = m; else appStatus = m; };   // side: the runs sent next to the upload report on their own line and never touch the upload's status
    if (!c.url || !c.key) { say("Run upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"); return; }
    var id = raceId(race), runs;
    try { runs = RK.runRows(race, id); } catch (e) { say("Run upload: could not read the race (" + e + ")"); return; }
    if (!runs.length) { say("Run upload: no lap times in this race, nothing written"); return; }
    var payload = { key: c.key, action: "runs", raceId: id, build: gameBuild(), intel: RK.mapIntel(race), runs: runs.map(function (r) { return { track: r.track, key: r.key, weather: r.weather, raw: r.raw, cells: RK.sheetCells(r), tail: RK.tailCells(r) }; }) };
    say("Run upload: sending");
    post(c.url, payload, function (r, resp) {
      if (r && r.ok) { if (!side) lastSentId = id; say("Run upload: " + r.added + " run(s) written" + (r.duplicates ? ", " + r.duplicates + " already there" : "") + (r.newMaps && r.newMaps.length ? ", new map tab: " + r.newMaps.join(", ") : "") + (r.planTicked ? ", " + r.planTicked + " plan row(s) ticked" : "") + (r.errors && r.errors.length ? " (" + r.errors.length + " problem(s): " + r.errors[0] + ")" : "")); }
      else if (r && r.error === "not a test workbook") { rigKnown = false; say(side ? "" : "Run upload rejected: this workbook has no Template tabs, so there is nowhere to write runs"); }
      else if (r && r.error) say("Run upload rejected: " + (r.error === "no id" ? "the PLLRanked script is out of date (paste the latest pll_upload.gs and deploy a new version)" : r.error) + (r.error === "bad key" ? " (check the key)" : ""));
      else retry("HTTP " + (resp && resp.status));
    }, function (why) { retry(why); }, 120000);
    function retry(why) { say("Run upload failed (" + why + ")."); if (attempt < 3) setTimeout(function () { sendRuns(race, attempt + 1, side); }, 30000); }
  }
  // Smaller upload: round long decimals (3 places is far finer than the telemetry needs).
  function compact(race) { return JSON.stringify(race, function (k, v) { return typeof v === "number" && !Number.isInteger(v) ? Math.round(v * 1000) / 1000 : v; }); }
  var netWhy = "";   // the last reason a request got no usable answer, in plain words (shown by "Test sheet connection")
  function classify(r) {   // what a reply that is not the script's JSON means
    var t = String((r && r.responseText) || ""), st = r && r.status;
    if (/accounts\.google\.com|ServiceLogin|Sign in/i.test(t)) return "Google asked for a sign-in: in Apps Script use Deploy > Manage deployments > edit, set Who has access to Anyone, and Deploy a new version";
    if (/Script function not found|doPost/i.test(t)) return "the deployment has no doPost: paste the latest pll_upload.gs and Deploy a new version";
    if (st === 404 || /Page Not Found|not found/i.test(t)) return "Google answered 404: the web app URL is wrong or the deployment was removed";
    if (st === 401 || st === 403) return "Google answered " + st + ": the web app is not shared with Anyone";
    if (/^\s*</.test(t)) return "Google sent a web page, not the script's answer (HTTP " + st + "): check the URL ends in /exec and Who has access is Anyone";
    return "the answer was not readable (HTTP " + st + ")";
  }
  function post(url, obj, ok, fail, timeout) {
    var data = JSON.stringify(obj), finished = false, tried = [];
    function good(r) { if (finished) return; finished = true; var j = null; try { j = JSON.parse(r.responseText); } catch (_) {} netWhy = j ? "" : classify(r); ok(j, r); }
    function bad(why) { if (finished) return; finished = true; netWhy = why; fail(why); }
    function viaFetch(why) {   // the same request made by the page itself: needs no userscript-manager permission
      tried.push(why);
      if (typeof fetch !== "function") return bad(tried.join("; "));
      var ctl = typeof AbortController === "function" ? new AbortController() : null, tm = ctl ? setTimeout(function () { ctl.abort(); }, timeout || 60000) : 0;
      fetch(url, { method: "POST", headers: { "Content-Type": "text/plain;charset=utf-8" }, body: data, redirect: "follow", signal: ctl ? ctl.signal : undefined })
        .then(function (res) { return res.text().then(function (t) { clearTimeout(tm); good({ responseText: t, status: res.status }); }); })
        .catch(function (e) { clearTimeout(tm); bad("no connection (" + tried.join("; ") + "; then the page's own request failed: " + ((e && e.message) || e) + "). Check that the Apps Script web app is deployed with access Anyone and that this computer is online"); });
    }
    if (typeof GM_xmlhttpRequest !== "function") return viaFetch("this userscript manager gives no request permission");
    try {
      GM_xmlhttpRequest({ method: "POST", url: url, timeout: timeout, headers: { "Content-Type": "text/plain" }, data: data,
        onload: function (r) { good(r); },
        onerror: function () { viaFetch("the userscript manager refused or lost the request (allow script.google.com and script.googleusercontent.com when it asks)"); },
        ontimeout: function () { bad("timed out"); } });
    } catch (e) { viaFetch("request error: " + e); }
  }
  // "Test sheet connection": one small request that says exactly where a failure is (URL, access, key, or an old script).
  function testConnection(done) {
    var c = cfg();
    if (!c.url) return done("No web app URL yet. Open Settings and paste the Apps Script URL.");
    if (!URL_OK.test(c.url)) return done("The URL does not look like an Apps Script web app URL (it must start with https://script.google.com/ and end in /exec).");
    if (!c.key) return done("No upload key yet. Open Settings and enter the same key as the UPLOAD_KEY script property.");
    post(c.url, { key: c.key, action: "ping" }, function (r) {
      if (r && r.ok) done("Connected: the sheet script answered and accepted the key" + (r.sheet ? " (" + r.sheet + ")" : "") + (r.version ? ", script version " + r.version : "") + ".");
      else if (r && r.error === "bad key") done("Reached the script, but the key is wrong. It must match the UPLOAD_KEY script property exactly.");
      else if (r && r.error) done("Reached the script and the key works. It is an older version (" + r.error + "): paste the latest pll_upload.gs and Deploy a new version to get the test runner and this check.");
      else done("Not connected: " + (netWhy || "no usable answer") + ".");
    }, function (why) { done("Not connected: " + why + "."); }, 30000);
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

  // ===== Test runner: builds each planned test in a private room and starts it, one race at a time. It only clicks the game's own room form and lobby buttons by their labels. =====
  var runnerStatus = "off", runnerBusy = false;
  function rget() { try { return JSON.parse(GM_getValue("pll_runner", "{}")) || {}; } catch (_) { return {}; } }
  function rput(o) { GM_setValue("pll_runner", JSON.stringify(o)); }
  function runnerWho() {   // the name a runner claims tests under: the label from Settings plus a short id that belongs to this browser, so two runners with the same label never share claims
    var id = GM_getValue("pll_run_id", "");
    if (!id) { id = Math.random().toString(36).slice(2, 6); GM_setValue("pll_run_id", id); }
    return String(cfg().label || "runner").replace(/[^A-Za-z0-9 _.\-]/g, "").slice(0, 24) + "-" + id;
  }
  function releaseClaim(r) {   // a test the runner claimed but did not finish goes back to the queue at once, not after the sheet's 25-minute timeout
    if (!r || !r.item || r.dry || !appConfigured()) return;
    var c = cfg();
    try { post(c.url, { key: c.key, action: "release", map: RUNNER_MAP, who: runnerWho() }, function () {}, function () {}, 20000); } catch (_) {}
  }
  function rstop(why) {   // stop the runner; a lobby it left open is closed so the next start finds the Ranked screen
    var r = rget(); releaseClaim(r); r.item = null; r.on = false; rput(r); runnerStatus = "stopped: " + why;
    try { if (RUN.state() === "lobby" && !(r.stage === "racing")) { var lv = RUN.findBtn(/^leave the room$/i); if (lv) lv.click(); } } catch (_) {}
  }
  function runnerAvailable() { return DIRECT_RUNS && !!RUNNER_MAP && appConfigured(); }
  function runnerStart(dry) {
    if (!runnerAvailable()) {
      var miss = [];
      if (!appConfigured()) miss.push("the sheet URL and key (Settings)");
      if (!DIRECT_RUNS || !RUNNER_MAP) miss.push("the map to test (Settings)");
      runnerStatus = "cannot start: needs " + miss.join(" and ");
      ctlNote = "The test runner needs " + miss.join(" and ") + ". Press Settings.";
      return;
    }
    rput({ on: true, stage: "idle", item: null, count: 0, dry: !!dry, t: Date.now() });
    runnerStatus = dry ? "dry run starting" : "starting";
    if (!/\/live/.test(location.pathname)) location.href = "/live";
  }
  function stdPoints() {   // "12/18/8" -> {car, driver, crew}; anything unreadable falls back to the standard 12/18/8
    var m = /^\s*(\d+)\s*\/\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(String(RUNNER_POINTS || ""));
    return m ? { car: +m[1], driver: +m[2], crew: +m[3] } : { car: 12, driver: 18, crew: 8 };
  }
  function nextItem(cb, dry) {
    var c = cfg();
    post(c.url, { key: c.key, action: "next", map: RUNNER_MAP, startKey: RUNNER_START_KEY, points: RUNNER_POINTS, who: runnerWho(), dry: !!dry }, function (r) { cb(r && r.ok ? r : null, r && r.error === "no id" ? "the PLLRanked script is out of date: paste the latest pll_upload.gs, then Deploy > Manage deployments > edit > New version" : r && r.error); }, function (why) { cb(null, why); }, 60000);
  }
  (function () { var r0 = rget(); if (r0.on && Date.now() - (r0.t || 0) > 30 * 60000) { r0.on = false; rput(r0); } })();   // a runner left on by an old session does not start moving by itself
  var tState = { race: "", started: false, done: [], lap: 1, pos: null };
  function myLap() {   // the lap the driver is on: a snapshot's s[i] is the position on the lap, so a drop of more than half a lap since the last look is a new lap
    try {
      var h = rec.hello, len = Number((h.track || {}).length) || 0, last = rec.snapshots[rec.snapshots.length - 1];
      if (!last || !len || !Array.isArray(last.s) || typeof last.s[h.myIdx] !== "number") return tState.lap;
      var pos = last.s[h.myIdx];
      if (tState.pos !== null && pos < tState.pos - len / 2) tState.lap++;
      tState.pos = pos;
    } catch (_) {}
    return tState.lap;
  }
  function tacticTick() {   // while a test race runs: send the plan's strategy, pace and defend once at the start, then each change at its lap
    var r = rget();
    if (!r.on || r.stage !== "racing" || !rec || done || !rec.n) return;
    var id = raceId(rec);
    if (tState.race !== id) tState = { race: id, started: false, done: [], lap: 1, pos: null };
    var changes = RUN.parseChanges(RUNNER_CHANGES), plan = r.plan || {}, msgs = RUN.tacticMessages(plan.tactics, changes, myLap(), tState);
    msgs.forEach(function (m) { if (!sendInput(m)) { tState.started = false; tState.done = []; } });   // socket not ready: try again next second
  }
  setInterval(tacticTick, 1000);
  async function runnerTick() {
    var r = rget();
    if (!r.on || runnerBusy) return;
    runnerBusy = true;
    try {
      var st = RUN.state();
      if (r.stage === "racing") {
        var cur = !!rec && raceId(rec) !== r.prev;   // this race's recording: the page is not reloaded between races now, so the last race's finished recording is still held until the new one starts
        if (cur && done && lastSentId === raceId(rec) && /Run upload: \d+ run/.test(appStatus)) {
          r.count = (r.count || 0) + 1; r.stage = "idle"; r.item = null; r.t = Date.now();
          // The results screen's "< Back" and Leave close the room, and opening the room's link after its race is over is refused. Its green "Back to lobby" button is the way back to the lobby the race started from (the loadout is kept), pressed from here without leaving the page
          r.back = !!r.room; r.tc = 0; r.closing = r.count >= RUNNER_MAX_RACES; rput(r);
          if (!r.room && r.closing) { rstop(r.count + " races done"); return; }
          runnerStatus = "race " + r.count + " saved; " + (r.room ? "back to the lobby" : "next one") + " in a few seconds";
          if (!r.room) setTimeout(function () { location.href = "/live"; }, 5000);
        } else if (cur && done && /no lap times|could not read/.test(appStatus)) rstop("the race could not be turned into a run: " + appStatus);
        else if (cur && /rejected/.test(appStatus)) rstop("the sheet script rejected the race: " + appStatus);
        else if ((!cur || !rec.n) && Date.now() - r.t > 90000) rstop("the race started but this script heard nothing from it (the page opened its race connection before the script ran). Reload the game page so the script loads first; in Tampermonkey set Settings > Config mode > Advanced > Inject mode to Instant");
        else if (Date.now() - r.t > 20 * 60000) rstop("the race did not finish and save within 20 minutes");
        else runnerStatus = "race " + ((r.count || 0) + 1) + " of " + RUNNER_MAX_RACES + (r.item ? " (" + r.item.planId + ")" : "") + " running";
        return;
      }
      if (r.stage === "idle") {
        var bs = RUN.backStep(r, st, location.search, document.body ? document.body.innerText : "", Date.now());
        if (bs === "wait") { runnerStatus = "going back to the lobby"; return; }
        if (bs === "click") {   // never while a race is being recorded: a press in the middle of a race could land on a pit or tyre control
          if (rec && !done) { runnerStatus = "waiting for the results screen"; return; }
          r.tc = Date.now(); rput(r); runnerStatus = "pressing Back to lobby"; await RUN.clickToLobby(document); return;
        }
        if (bs === "gone") {   // the room closed (or never reopened): finish, or carry on from the Ranked screen with a new room
          if (r.closing) { rstop(r.count + " races done"); return; }
          r.back = false; r.room = ""; r.t = Date.now(); rput(r);
          if (!/\/live\/?$/.test(location.pathname) || /[?&]room=/.test(location.search)) { location.href = "/live"; return; }
        }
        if (bs === "reuse" && r.closing) { rstop(r.count + " races done"); return; }   // done: rstop leaves the room it is in
        if (st === "other" && !/\/live/.test(location.pathname)) { location.href = "/live"; return; }
        if (st === "lobby" && !r.item && bs !== "reuse") { var lv = RUN.findBtn(/leave the room/i); if (lv) { runnerStatus = "leaving the previous room"; lv.click(); return; } }
        if (st !== "live" && st !== "lobby") { if (Date.now() - (r.t || 0) > 90000) rstop("the game page is not on the Ranked screen (is a race or another page open?)"); return; }
        if (r.nextAsk && Date.now() < r.nextAsk) { runnerStatus = "waiting for a free test, asking again in " + Math.ceil((r.nextAsk - Date.now()) / 1000) + " s"; return; }
        runnerStatus = "asking the sheet for the next test";
        var got = await new Promise(function (res) { nextItem(function (x, e) { res(x ? x : { err: e || "no answer" }); }, r.dry); });
        if (got.err) { rstop("could not get the next test (" + got.err + ")"); return; }
        if (got.none) {
          if (got.retry && (r.waits || 0) < RUNNER_RETRIES) { r.waits = (r.waits || 0) + 1; r.nextAsk = Date.now() + RUNNER_RETRY_MS; rput(r); runnerStatus = "waiting for a free test: " + got.reason; return; }   // the sheet script says another runner holds it
          rstop(got.reason); return;
        }
        r.waits = 0; r.nextAsk = 0;
        r.item = got.item; r.laps = Number(got.laps) || 0; r.plan = RUN.parseKey(got.item.key); rput(r);   // saved at once: if anything stops the runner now, rstop gives the claimed test back
        if (!r.plan) { rstop("the plan row has no usable setup: " + got.item.key); return; }
        var std = stdPoints(), bud = r.plan.budgets, over = [];   // the room is built with the standard points; the sheet has already fitted the row to them
        if (std.car > 20) over.push("car " + std.car + " (the form allows 20)"); if (std.driver > 40) over.push("driver " + std.driver + " (the form allows 40)"); if (std.crew > 36) over.push("crew " + std.crew + " (the form allows 36)");
        if (over.length) { rstop("the standard setup points in Settings are more than the room form allows: " + over.join(", ")); return; }
        if (bud.car !== std.car || bud.driver !== std.driver || bud.crew !== std.crew) {
          rstop("the plan row (" + got.item.planId + ") uses " + bud.car + "/" + bud.driver + "/" + bud.crew + " setup points but the standard is " + std.car + "/" + std.driver + "/" + std.crew +
            ("released" in got ? ", and the sheet could not fit it" : ". The sheet script is older than this runner: paste the latest pll_upload.gs, then Deploy > Manage deployments > edit > New version, and it fits every row to the standard points"));
          return;
        }
        if (got.fitted) ctlNote = "Plan row " + got.item.planId + " " + got.fitted + ".";
        r.t = Date.now();
        if (bs === "reuse" && RUN.sameRoom(r, r.laps) && (!r.roomPoints || r.roomPoints === RUNNER_POINTS)) { r.stage = "lobby"; r.back = false; rput(r); runnerStatus = "same lobby again for " + r.item.planId; return; }   // same room, same lap count: only the setup changes
        r.back = false;
        if (st === "lobby") { r.room = ""; r.stage = "leaving"; rput(r); var lv2 = RUN.findBtn(/leave the room/i); if (lv2) lv2.click(); return; }   // a different lap count needs a new room
        r.stage = "dialog"; rput(r);
        if (st === "live") { var b = RUN.findBtn(/create room/i); if (b) b.click(); }
        return;
      }
      if (r.stage === "leaving") {
        if (st === "lobby") { if (Date.now() - r.t > 30000) rstop("could not leave the room"); return; }
        if (st !== "live") { if (Date.now() - r.t > 30000) rstop("the Ranked screen did not open after leaving the room"); return; }
        var b2 = RUN.findBtn(/create room/i); if (b2) { r.stage = "dialog"; r.t = Date.now(); rput(r); b2.click(); }
        return;
      }
      if (r.stage === "dialog") {
        if (st !== "dialog") { if (Date.now() - r.t > 30000) rstop("the Create room form did not open"); return; }
        runnerStatus = "creating room for " + r.item.planId;
        var why = await RUN.fillDialog(r.plan, RUNNER_MAP, r.laps, document, 120, RUNNER_SEATS, RUNNER_BOTS);
        if (why) { rstop(why); return; }
        var cb = RUN.dialogSubmit() || RUN.findBtn(/create room/i); if (!cb) { rstop("no Create room button"); return; }
        r.stage = "lobby"; r.t = Date.now(); rput(r); cb.click();
        return;
      }
      if (r.stage === "lobby") {
        if (st !== "lobby") { if (Date.now() - r.t > 30000) rstop("the room lobby did not open"); return; }
        runnerStatus = "setting up " + r.item.planId + " (" + r.item.key.split("|").slice(0, 16).join("|") + ")";
        var err = await RUN.applyLobby(r.plan);
        if (err) { rstop("lobby setup did not match the plan: " + err); return; }
        var cerr = await RUN.chooseChassis(r.plan.chassis || RUN.parseKey("1|1|1|1|1|1|1|1|1|1|hard||1|1|1|1|" + RUNNER_CHASSIS).chassis);
        if (cerr) { rstop(cerr); return; }
        if (r.dry) { rstop("dry run done: the lobby is set up, nothing was started"); return; }
        var ready = RUN.findBtn(/^ready up$/i); if (ready) { ready.click(); await RUN.sleep(1500); }
        var go = RUN.findBtn(/^start$/i);
        if (!go) { rstop("no Start button (is this room hosted by you?)"); return; }
        r.prev = rec ? raceId(rec) : ""; go.click(); r.stage = "racing"; r.t = Date.now(); r.room = RUN.roomOf(location.search) || r.room || ""; r.roomLaps = r.laps; r.roomPoints = RUNNER_POINTS; rput(r);   // the room's code, to come back to after the flag
      }
    } catch (e) { rstop("error: " + e); }
    finally { runnerBusy = false; }
  }
  setInterval(runnerTick, 2500);

  // ===== On-page controls: every action of the userscript-manager menu, as buttons on the page, so nothing depends on finding the menu =====
  var ctl = null, ctlStatus = null, ctlSheet = null, ctlNoteEl = null, ctlBody = null, ctlChip = null, ctlNote = "", modal = null;
  function mk(parent, tag, text, css) { var e = document.createElement(tag); if (text != null) e.textContent = text; if (css) e.style.cssText = css; if (parent) parent.appendChild(e); return e; }
  function cbtn(parent, label, fn) {
    var b = mk(parent, "button", label, "padding:5px 9px;border-radius:8px;border:1px solid #4a4f5a;background:#1d2128;color:#f4f5f8;font:12px system-ui;cursor:pointer;margin:2px 4px 2px 0");
    b.addEventListener("click", function (ev) { ev.stopPropagation(); ev.preventDefault(); try { fn(); } catch (e) { ctlNote = "Error: " + e; } refreshCtl(); });
    return b;
  }
  function buildCtl() {
    ctl = mk(null, "div", null, "position:fixed;left:12px;bottom:12px;z-index:2147483647;font:12px system-ui;color:#f4f5f8;background:#12151b;border:1px solid #30343d;border-radius:12px;padding:8px 10px;width:290px;max-width:calc(100vw - 30px)");
    ctl.setAttribute("data-pll-ui", "1");
    var head = mk(ctl, "div", null, "display:flex;justify-content:space-between;align-items:center;gap:8px;cursor:pointer");
    mk(head, "strong", "PLL auto runner", "font-size:13px");
    ctlChip = mk(head, "span", "off", "border-radius:12px;padding:2px 8px;background:#272b33;color:#c2c5cc;font-size:11px");
    ctlBody = mk(ctl, "div", null, "margin-top:8px");
    head.addEventListener("click", function () { var open = ctlBody.style.display === "none"; ctlBody.style.display = open ? "" : "none"; GM_setValue("pll_ctl_open", open); });
    if (GM_getValue("pll_ctl_open", true) === false) ctlBody.style.display = "none";
    ctlStatus = mk(ctlBody, "div", "", "padding:2px 0;word-break:break-word");
    ctlSheet = mk(ctlBody, "div", "", "padding:2px 0;color:#a4a7b0;word-break:break-word");
    ctlNoteEl = mk(ctlBody, "div", "", "padding:2px 0;color:#edb512;word-break:break-word");
    var row = mk(ctlBody, "div", null, "margin-top:6px");
    cbtn(row, "Start", function () { ctlNote = ""; runnerStart(false); });
    cbtn(row, "Dry run", function () { ctlNote = ""; runnerStart(true); });
    cbtn(row, "Stop", function () { rstop("stopped by you"); });
    var row2 = mk(ctlBody, "div", null, "");
    cbtn(row2, "Settings", openSettings);
    cbtn(row2, "Test sheet", function () { ctlNote = "Testing the sheet connection..."; testConnection(function (m) { ctlNote = m; refreshCtl(); }); });
  }
  function refreshCtl() {
    if (!ctl) return;
    var on = !!rget().on;
    ctlChip.textContent = on ? "RUNNING" : "off"; ctlChip.style.background = on ? "#3a2f08" : "#272b33"; ctlChip.style.color = on ? "#edb512" : "#c2c5cc";
    ctlStatus.textContent = "Runner: " + runnerStatus + (RUNNER_MAP ? "  |  map: " + RUNNER_MAP : "  |  no map set");
    ctlSheet.textContent = "Sheet: " + appStatus + (runStatus ? " | " + runStatus : "");
    ctlNoteEl.textContent = ctlNote;
  }
  function openSettings() {
    if (modal) { modal.remove(); modal = null; return; }
    var c = cfg();
    var fields = [
      ["url", "Sheet web app URL (Apps Script, ends in /exec)", c.url], ["key", "Upload key (same as the UPLOAD_KEY script property)", c.key], ["label", "Your name (optional)", c.label],
      ["map", "Map to test, exactly as its tab is named in PLLRanked (blank = runner off)", RUNNER_MAP], ["startkey", "Start setup key for a map with no runs yet (optional)", RUNNER_START_KEY],
      ["chassis", "Chassis when the plan row has none: formula or v1 capsule", RUNNER_CHASSIS], ["changes", "Changes during the race (optional), e.g. 3:pace=push;4:defend=on", RUNNER_CHANGES],
      ["seats", "Player seats in the test room (1 = only this account)", String(RUNNER_SEATS)], ["bots", "AI cars in the room (blank = game default)", RUNNER_BOTS], ["max", "Stop by itself after this many races", String(RUNNER_MAX_RACES)],
      ["points", "Standard setup points: car/driver/crew (rooms are built with these, plan rows are fitted to them)", RUNNER_POINTS]
    ];
    modal = mk(document.body, "div", null, "position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;font:13px system-ui");
    modal.setAttribute("data-pll-ui", "1");
    var box = mk(modal, "div", null, "background:#12151b;color:#f4f5f8;border:1px solid #30343d;border-radius:14px;padding:16px;width:420px;max-width:calc(100vw - 30px);max-height:90vh;overflow:auto");
    mk(box, "strong", "PLL recorder settings", "font-size:15px;display:block;margin-bottom:8px");
    var inputs = {};
    fields.forEach(function (f) {
      mk(box, "label", f[1], "display:block;margin:8px 0 3px;color:#a4a7b0;font-size:12px");
      var i = mk(box, "input", null, "width:100%;box-sizing:border-box;padding:6px 8px;border-radius:7px;border:1px solid #4a4f5a;background:#0c0e12;color:#f4f5f8;font:13px system-ui");
      i.type = f[0] === "key" ? "password" : "text"; i.value = f[2] == null ? "" : String(f[2]); i.autocomplete = "off"; inputs[f[0]] = i;
    });
    var msg = mk(box, "div", "", "margin-top:10px;color:#edb512;min-height:16px;word-break:break-word");
    var row = mk(box, "div", null, "margin-top:8px");
    cbtn(row, "Save", function () {
      var v = {}; Object.keys(inputs).forEach(function (k) { v[k] = inputs[k].value.trim(); });
      if (v.url && !URL_OK.test(v.url)) { msg.textContent = "The URL must start with https://script.google.com/ and end in /exec."; return; }
      if (v.points && !/^\d+\s*\/\s*\d+\s*\/\s*\d+$/.test(v.points)) { msg.textContent = "Standard setup points are three numbers like 12/18/8 (car/driver/crew)."; return; }
      GM_setValue("pll_app_url", v.url); GM_setValue("pll_app_key", v.key); GM_setValue("pll_app_label", v.label); GM_setValue("pll_run_points", v.points || "12/18/8");
      GM_setValue("pll_run_map", v.map); GM_setValue("pll_run_direct", !!v.map); GM_setValue("pll_run_startkey", v.startkey); GM_setValue("pll_run_chassis", v.chassis || "formula");
      GM_setValue("pll_run_changes", v.changes); GM_setValue("pll_run_seats", Number(v.seats) || 1); GM_setValue("pll_run_bots", v.bots); GM_setValue("pll_run_max", Number(v.max) || 6);
      DIRECT_RUNS = !!v.map; RUNNER_MAP = v.map; RUNNER_START_KEY = v.startkey; RUNNER_CHASSIS = v.chassis || "formula"; RUNNER_CHANGES = v.changes;
      RUNNER_POINTS = v.points || "12/18/8"; RUNNER_SEATS = Number(v.seats) || 1; RUNNER_BOTS = v.bots; RUNNER_MAX_RACES = Number(v.max) || 6;
      resetAppStatus(); modal.remove(); modal = null; ctlNote = "Saved. Press Test sheet to check the connection.";
    });
    cbtn(row, "Test sheet", function () {
      var v = {}; Object.keys(inputs).forEach(function (k) { v[k] = inputs[k].value.trim(); });
      if (v.url && !URL_OK.test(v.url)) { msg.textContent = "The URL must start with https://script.google.com/ and end in /exec."; return; }
      GM_setValue("pll_app_url", v.url); GM_setValue("pll_app_key", v.key); msg.textContent = "Testing...";
      testConnection(function (m) { msg.textContent = m; });
    });
    cbtn(row, "Close", function () { modal.remove(); modal = null; });
  }
  GM_registerMenuCommand("Settings (sheet connection and test runner)", openSettings);
  GM_registerMenuCommand("Test sheet connection", function () { testConnection(function (m) { ctlNote = m; try { alert(m); } catch (_) {} }); });
  setInterval(refreshCtl, 1000);
  GM_registerMenuCommand("Test runner: dry run (set up the lobby, do not start)", function () { runnerStart(true); });
  GM_registerMenuCommand("Test runner: start", function () { runnerStart(false); });
  GM_registerMenuCommand("Test runner: stop", function () { rstop("stopped by you"); });
  GM_registerMenuCommand("Send current race to PLL app", function () {
    if (rec) deliver(rec, true); else alert("No race is currently recorded.");
  });
  GM_registerMenuCommand("Save current race as a file", function () { save(); });
  GM_registerMenuCommand("Disable PLL app upload", function () {
    GM_setValue("pll_app_url", ""); GM_setValue("pll_app_key", ""); GM_setValue("pll_app_label", "");
    resetAppStatus();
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
    if (appConfigured()) deliver(rec, true); else save();
  }
  function mount() {
    if (!document.body) return false;
    if (!button) {
      button = document.createElement("button");
      button.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:2147483647;padding:8px 12px;border-radius:10px;border:1px solid #888;background:#1b1b1f;color:#eee;font:12px system-ui;cursor:pointer";
      button.setAttribute("data-pll-ui", "1");
      button.addEventListener("click", onClick);
      button.textContent = "PLL telemetry: Waiting for race";
    }
    if (!button.isConnected) document.body.appendChild(button);
    if (!panel) {
      panel = document.createElement("div");
      panel.setAttribute("data-pll-ui", "1");
      panel.style.cssText = "position:fixed;right:12px;bottom:55px;z-index:2147483646;padding:18px;background:#12151b;color:#f4f5f8;border:1px solid #30343d;border-radius:16px;width:340px;max-width:calc(100vw - 60px);max-height:70vh;overflow:auto;box-sizing:border-box;font:12px/1.45 system-ui;box-shadow:0 12px 40px #0008";
    }
    if (!panel.isConnected) document.body.appendChild(panel);
    if (!ctl) buildCtl();
    if (!ctl.isConnected) document.body.appendChild(ctl);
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
    element(panel,"div",rget().on?"TEST RUNNER ON (it clicks room and lobby buttons)":"ADVISORY · READ ONLY",rget().on?"color:#edb512;font-size:10px;letter-spacing:.7px;margin-top:6px":"color:#a4a7b0;font-size:10px;letter-spacing:.7px;margin-top:6px");
    if (!rec) { section("Race"); row("Status","Waiting for race"); section("Upload"); row("App",appStatus); if(runStatus) row("Runs",runStatus); if(runnerAvailable()) row("Runner",runnerStatus); return; }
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
    if(runStatus) row("Runs",runStatus);
    if(runnerAvailable()) row("Runner",runnerStatus);
    element(panel,"div","Advisory only. You control the car.","color:#a4a7b0;margin-top:10px");
  }
  var gameWs = null;
  var nativeSend = NativeWS.prototype.send;
  function adopt(ws, url) {   // listen to the game's race socket; works for one made after this script and, through send(), for one the page opened before it
    if (!ws || ws.__pll) return;
    var u = String(url || ws.url || "");
    if (u.indexOf("/rt") < 0) return;
    ws.__pll = true; gameWs = ws; adopted++;
    ws.addEventListener("message", onMsg);
  }
  var adopted = 0, runnerSending = false;
  NativeWS.prototype.send = function (data) {   // every input the game's own page sends (your clicks) or this script sends (the test runner) is kept with the race, so the strategy, pace and defend settings are known
    try {
      if (!this.__pll) adopt(this);
      if (this.__pll) { var m = typeof data === "string" ? JSON.parse(data) : null; if (m && m.type === "input" && rec && !done) rec.inputs.push({ at: Date.now(), tick: rec.snapshots.length ? rec.snapshots[rec.snapshots.length - 1].tick : null, msg: m, by: runnerSending ? "runner" : "page" }); }
    } catch (_) {}
    return nativeSend.apply(this, arguments);
  };
  function PLLWS(url, protocols) {
    var ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    try { adopt(ws, url); } catch (_) {}
    return ws;
  }
  function sendInput(msg) {   // test runner only: the same message the game's own race buttons send (marked as the runner's in the recording)
    if (!gameWs || gameWs.readyState !== 1) return false;
    runnerSending = true;
    try { gameWs.send(JSON.stringify(msg)); return true; } catch (_) { return false; } finally { runnerSending = false; }
  }
  PLLWS.prototype = NativeWS.prototype;
  ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach(function (key) { PLLWS[key] = NativeWS[key]; });
  page.WebSocket = PLLWS;
  setInterval(updatePanel, 750);
  // A stalled stream remains paused. Use the menu to save a partial recording.
})(
  // The script keeps working when a userscript manager (or a reformatted copy) does not provide a GM_ function: settings fall back to the page's own storage, the menu to nothing, requests to fetch.
  typeof GM_getValue === "function" ? GM_getValue : function (k, d) { try { var v = localStorage.getItem("pll_gm_" + k); return v === null ? d : JSON.parse(v); } catch (_) { return d; } },
  typeof GM_setValue === "function" ? GM_setValue : function (k, v) { try { localStorage.setItem("pll_gm_" + k, JSON.stringify(v)); } catch (_) {} },
  typeof GM_registerMenuCommand === "function" ? GM_registerMenuCommand : function () {},
  typeof GM_xmlhttpRequest === "function" ? GM_xmlhttpRequest : (typeof GM !== "undefined" && GM && typeof GM.xmlHttpRequest === "function" ? function (o) { return GM.xmlHttpRequest(o); } : null),
  typeof unsafeWindow !== "undefined" ? unsafeWindow : window
);
