// ==UserScript==
// @name         PLL Telemetry Recorder and Advisory
// @namespace    pll-assistant
// @version      5.90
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
  var RUNNER_START_KEY = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"; // setup key to calibrate on when the map has no runs yet, e.g. "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"
  var RUNNER_MAX_RACES = 6; // the runner stops by itself after this many races each time it is started
  var RUNNER_ROOM_LAPS = 4; // used when a new comparison room has no sheet-provided lap count
  var RUNNER_SEATS = 1;   // player seats in the test room (1 = just this account; raise it when other accounts join the room by code to test in tandem)
  var RUNNER_BOTS = "";   // AI cars in the room; blank keeps the game's default
  var RUNNER_FILL_MAX = 60;   // kept for the progress line: races that repeated an ordinary test while every test left was waiting for rain. The runner never stops for weather, so there is no limit
  var RUNNER_RETRY_MS = 45000, RUNNER_RETRIES = 20;   // another runner holds the last open test: ask again after this long, up to this many times (about 15 minutes), instead of stopping
  var RUNNER_POINTS = "12/18/8";   // the standard setup points a test room gives: car / driver / pit crew. The room is built with exactly these, and the sheet fits every plan row to them
  var RUNNER_CHASSIS = "formula"; // test runner: the chassis used when the plan row's Car type part is blank: formula or v1 capsule (the lobby is switched to it and checked)
  var RUNNER_CHANGES = "";        // test runner: changes made while the race runs, for every test. lap:what=value, separated by ; e.g. 3:pace=push;4:defend=on (strategy safe|balanced|attack, pace conserve|neutral|push, defend on|off)
  var CAMPAIGNS = ["sheet", "engine", "modes", "tactics", "tyres", "chassis", "driver", "crew", "pit", "nitro", "wet", "all", "full"];   // sheet = the sheet's own planner; the others are fixed test campaigns (campaignItems below)
  var CAMPAIGN = "engine", CAMPAIGN_LAPS = "4,6,8,10";   // the race lengths the tyre campaign tests each compound at
  var COMPARE_ENABLED = true, COMPARE_REPEATS = 3, COMPARE_OFFSETS = "0,+1,-1,+2,-2", COMPARE_SOURCE = "sheet";
  var DIRECT_RUNS = false; // true only for the PLLRanked test rig: the finished race is turned into run rows here and written straight into the workbook by the script (no app sync)
  (function () {   // settings made from the Tampermonkey menu ("Configure test runner") win over the values above, so nobody has to edit the script
    var g = function (k, d) { try { var v = GM_getValue("pll_run_" + k, undefined); return v === undefined || v === null ? d : v; } catch (_) { return d; } };
    DIRECT_RUNS = g("direct", DIRECT_RUNS) === true || g("direct", DIRECT_RUNS) === "true";
    RUNNER_MAP = g("map", RUNNER_MAP); RUNNER_START_KEY = g("startkey", RUNNER_START_KEY); RUNNER_CHASSIS = g("chassis", RUNNER_CHASSIS);
    RUNNER_CHANGES = g("changes", RUNNER_CHANGES); RUNNER_SEATS = Number(g("seats", RUNNER_SEATS)) || 1; RUNNER_BOTS = g("bots", RUNNER_BOTS); RUNNER_POINTS = String(g("points", RUNNER_POINTS) || "12/18/8");
    RUNNER_MAX_RACES = Number(g("max", RUNNER_MAX_RACES)) || 6; RUNNER_ROOM_LAPS = Number(g("room_laps", RUNNER_ROOM_LAPS)) || 4;
    COMPARE_ENABLED = g("compare", true) === true || g("compare", true) === "true";
    COMPARE_REPEATS = Number(g("compare_repeats", 3)) || 3; COMPARE_OFFSETS = String(g("compare_offsets", COMPARE_OFFSETS)); COMPARE_SOURCE = String(g("compare_source", COMPARE_SOURCE));
    CAMPAIGN = String(g("campaign", COMPARE_ENABLED ? "engine" : "sheet")).toLowerCase(); if (CAMPAIGNS.indexOf(CAMPAIGN) < 0) CAMPAIGN = COMPARE_ENABLED ? "engine" : "sheet";
    COMPARE_ENABLED = CAMPAIGN !== "sheet"; CAMPAIGN_LAPS = String(g("campaign_laps", CAMPAIGN_LAPS));   // the older yes/no "compare" setting still decides when no campaign was ever chosen
  })();
  // =================================================
// ==RUNNER CORE START==
// Test-runner page helpers: read a plan row's setup key, and drive the game's room form and lobby by their visible labels (the game's own buttons, clicked one at a time).
// Pasted unchanged into tools/pll_recorder.user.js; tests/runner_dom_test.js runs it against a mock of the lobby.
var RUN = (function () {
  var GROUPS = { car: ["engine", "handling", "aero", "reliability"], driver: ["pace", "focus", "control", "racecraft", "intellect", "nerve"], crew: ["tyre gun", "fuel rig", "mechanics", "calm"] };
  var COMP = { soft: "SOFT", medium: "MED", med: "MED", hard: "HARD", inter: "INTER", intermediate: "INTER", wet: "WET" };   // the lobby's start-tyre buttons; INTER and WET exist only in rooms with weather
  var COMPOUNDS = ["soft", "medium", "hard", "inter", "wet"];   // the game's own order: the number in a snapshot's tyre / tyreNext list is an index into it, and {compound: name} picks the next stop's tyre
  function n_(x) { var v = parseInt(String(x).trim(), 10); return isNaN(v) ? null : v; }
  // "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||" -> targets per stat, tyre, fuel and the point budgets the room needs (stats start at 1; budget = sum - count)
  function parseKey(key) {
    var p = String(key || "").split("|");
 if (p.length < 10) return null;
 while (p.length < 16) p.push("");
    var car = p.slice(0, 4).map(n_), drv = p.slice(4, 10).map(n_), crew = p.slice(12, 16).map(n_);
 var missingCrew = p.slice(12, 16).every(function (v) { return String(v).trim() === ""; });
 if (car.concat(drv, missingCrew ? [] : crew).some(function (v) { return v === null || v < 1 || v > 10; })) return null;
    var sum = function (a) { return a.reduce(function (x, y) { return x + y; }, 0); };
 return { stats: { car: car, driver: drv, crew: missingCrew ? [] : crew }, crewSpecified: !missingCrew, comp: COMP[String(p[10]).trim().toLowerCase()] || "", fuel: n_(p[11]),
 budgets: { car: sum(car) - 4, driver: sum(drv) - 6, crew: missingCrew ? null : sum(crew) - 4 },
             chassis: chassisOf(p[16]), tactics: { aggression: normAggr(p[17]), pace: normPace(p[18]), defend: normDefend(p[19]) },
             pit: parsePit(p[20]), nitro: parseNitro(p[21]) };
  }
  // ---- pit and nitro plans (setup key fields 20 and 21; blank = the runner sends nothing, as before)
  // pit:   off | auto[:limit][:compound][:follow] | lap:N[:compound][:follow] | follow
  //        auto = stop only when the tyres will not last: the wear predicted at the end of the race is over `limit` % (default 85) and a stop still pays; compound = soft|medium|hard|inter|wet|same|auto.
  //        lap:N = stop at the pit entry on lap N. follow = also change to inter/wet when rain comes (and back to slicks when it dries).
  // nitro: off | longest | second | third | all | late | at:NN
  //        a charge is fired just before the Nth longest straight; all = a charge on each of the three longest straights, late = only on the longest in the last laps.
  function parsePit(x) {
    var t = String(x || "").trim().toLowerCase(); if (!t) return null;
    var p = t.split(":"), mode = p[0];
    if (mode === "off") return { mode: "off", limit: 0, compound: "", lap: 0, wx: false };
    if (["auto", "lap", "follow"].indexOf(mode) < 0) return null;
    var o = { mode: mode, limit: 85, compound: "auto", lap: 0, wx: mode === "follow", explicit: false };   // explicit: the key names a wear limit (auto:80); without one auto weighs the stop against the lap time the worn tyres cost (5.1)
    for (var i = 1; i < p.length; i++) {
      var q = p[i].trim();
      if (/^\d+$/.test(q)) { var n = parseInt(q, 10); if (mode === "lap") o.lap = Math.max(1, Math.min(50, n)); else { o.limit = Math.max(40, Math.min(100, n)); o.explicit = true; } }
      else if (COMPOUNDS.indexOf(q) >= 0 || q === "same" || q === "auto") o.compound = q;
      else if (q === "follow") o.wx = true;
      else return null;
    }
    return o;
  }
  function parseNitro(x) {
    var t = String(x || "").trim().toLowerCase(); if (!t) return null;
    var at = /^at:(\d{1,2})$/.exec(t);   // at:NN = fire at NN % of the lap, on three laps spread over the race (a position sweep round the track; see nitroLaps)
    if (at) return { mode: "at", pct: Math.min(99, parseInt(at[1], 10)) };
    return ["off", "longest", "second", "third", "all", "late"].indexOf(t) >= 0 ? { mode: t } : null;
  }
  function wxClass(s) {   // a weather word from the game ("rain", "heavy", "dry", "Heavy rain later", ...) -> "dry" | "rain" | "heavy" | ""
    var t = String(s || "").toLowerCase();
    if (/heavy|storm|downpour|thunder|torrential|deluge/.test(t)) return "heavy";
    if (/rain|shower|drizzle|wet|damp/.test(t)) return /\bno rain\b|\bdry\b/.test(t) && !/rain (later|at|from)|then/.test(t) ? "dry" : "rain";
    if (/\bdry\b|clear|sunny|\bfine\b/.test(t)) return "dry";
    return "";
  }
  // The lobby's weather forecast panel ("FORECAST", then the kind of weather, then a line about the start). on = the room has weather at all (its start-tyre picker lists INTER and WET, and the forecast panel is there).
  function forecastOf(doc) {
    doc = doc || document;
    var text = (doc.body && doc.body.innerText) || "", hasWetBtn = buttons(doc).some(function (b) { return /^(inter|wet)/i.test(txt(b)); });
    var m = /forecast/i.exec(text);
    if (!m) return { on: hasWetBtn, state: "", wetStart: false, text: "" };
    var lines = text.slice(m.index).split(/\n+/).map(function (x) { return x.replace(/\s+/g, " ").trim(); }).filter(Boolean).slice(0, 4);
    var kind = lines[0].replace(/^forecast[:\s-]*/i, "") || lines[1] || "", rest = lines.slice(kind === lines[0] ? 1 : 2).join(" ");
    return { on: true, state: wxClass(kind) || wxClass(rest.split(/\bwet track\b/i)[0]), wetStart: /wet track at the start|wet start|starts? wet|track is wet/i.test(lines.join(" ")), text: lines.join(" | ").slice(0, 200) };
  }
  // Does a forecast satisfy a test's weather gate? gate: "" / "any" always; "dry" a dry (or weather-free) race; "rain" rain or heavy; "heavy" heavy rain. fc = null (not looked at yet) satisfies only an ungated test.
  function wxMatches(gate, fc) {
    var g = String(gate || "").trim().toLowerCase();
    if (!g || g === "any") return true;
    if (!fc) return false;
    if (g === "dry") return !fc.on || fc.state === "dry";
    if (g === "rain" || g === "wet") return fc.state === "rain" || fc.state === "heavy" || (fc.state === "" && fc.wetStart);
    if (g === "heavy") return fc.state === "heavy";
    return false;
  }
  // ---- the track: straights from the game's own curvature list (hello.track: curvature[], s[], length, startIdx, pit.entryS)
  // -> [{from, len}] in lap position (metres past the start line, 0..length), longest first; a straight that runs over the start line is one piece.
  function straights(track) {
    var cur = track && track.curvature, S = track && track.s, L = Number(track && track.length);
    if (!Array.isArray(cur) || !Array.isArray(S) || cur.length !== S.length || cur.length < 50 || !(L > 0)) return [];
    var n = cur.length, a = cur.map(Math.abs), sorted = a.slice().sort(function (x, y) { return x - y; });
    var thr = Math.min(0.01, Math.max(0.002, sorted[Math.floor(n * 0.45)])), i0 = Math.max(0, Math.min(n - 1, Number(track.startIdx) || 0)), s0 = S[i0];
    var pos = function (k) { var v = S[(i0 + k) % n] - s0; return v < 0 ? v + L : v; };
    var runs = [], st = -1, k;
    for (k = 0; k < n; k++) {
      var low = a[(i0 + k) % n] <= thr;
      if (low && st < 0) st = k;
      if ((!low || k === n - 1) && st >= 0) { var en = low ? k : k - 1; runs.push({ a: st, b: en }); st = -1; }
    }
    if (runs.length > 1 && runs[0].a === 0 && runs[runs.length - 1].b === n - 1) { var first = runs.shift(), last = runs.pop(); runs.push({ a: last.a, b: first.b + n }); }   // one straight over the start line
    var step = L / n, out = runs.map(function (r) { return { from: pos(r.a), len: (r.b - r.a + 1) * step }; }).filter(function (x) { return x.len >= 0.04 * L; });
    return out.sort(function (x, y) { return y.len - x.len; });
  }
  function pitEntryPos(track) {   // lap position of the pit entry, or null
    try {
      var S = track.s, L = Number(track.length), i0 = Number(track.startIdx) || 0, e = Number(track.pit && track.pit.entryS);
      if (!Array.isArray(S) || !(L > 0) || !isFinite(e)) return null;
      var v = (e - S[Math.max(0, Math.min(S.length - 1, i0))]) % L; return v < 0 ? v + L : v;
    } catch (_) { return null; }
  }
  // The lap a car is on, from a snapshot position. The game sends metres since the start line (growing past the lap length); a position that wraps back is counted too. st = {wraps, last}.
  function lapOf(pos, len, st) {
    if (typeof pos !== "number" || !(len > 0)) return st && st.lap || 1;
    if (st.last !== undefined && pos < st.last - len / 2) st.wraps = (st.wraps || 0) + 1;
    st.last = pos;
    st.lap = Math.max(1, Math.floor(Math.max(0, pos) / len) + (st.wraps || 0) + 1);
    return st.lap;
  }
  // The laps a position-sweep plan fires on: n of them spread from lap 2 to the lap before the last (10 laps, 3 charges: 2, 6 and 9).
  function nitroLaps(laps, n) {
    laps = Math.max(1, Math.floor(Number(laps) || 1)); n = Math.max(1, Math.floor(n || 1));
    var lo = laps >= 4 ? 2 : 1, hi = laps >= 4 ? laps - 1 : laps, out = [];
    for (var i = 0; i < n; i++) { var v = n === 1 ? lo : Math.round(lo + i * (hi - lo) / (n - 1)); if (out.indexOf(v) < 0) out.push(v); }
    return out;
  }
  // Nitro: fire just before a straight. c = {cum, v, len, laps, charges, pit, straights}; st = {fired: {}}. -> messages to send now.
  function nitroStep(plan, st, c) {
    if (!plan || plan.mode === "off" || !(c.charges > 0) || !(c.len > 0) || c.cum < 0 || c.pit) return [];
    if (plan.mode !== "at" && (!c.straights || !c.straights.length)) return [];   // the straight-based modes need the map's straights; "at" is a fixed spot on the lap and does not
    var ranks = plan.mode === "second" ? [1] : plan.mode === "third" ? [2] : plan.mode === "all" ? [0, 1, 2] : [0];
    var lapNow = Math.floor(c.cum / c.len) + 1, pos = c.cum % c.len, lead = Math.max(15, (c.v || 60) * 0.4);
    if (plan.mode === "at") {   // a fixed spot on the lap: fire as the car reaches plan.pct % of the lap, on the laps nitroLaps names
      var tgt = plan.pct / 100 * c.len, dd = (tgt - pos + c.len) % c.len, onLap = Math.floor((c.cum + dd) / c.len) + 1, kk = onLap + ":at";
      st.fired = st.fired || {};
      if (dd > Math.max(8, (c.v || 60) * 0.15) || st.fired[kk] || nitroLaps(c.laps, 3).indexOf(onLap) < 0) return [];
      st.fired[kk] = 1; return [{ type: "input", nitro: true }];
    }
    if (plan.mode === "late" && c.laps - lapNow + 1 > c.charges) return [];   // keep the charges for the last laps
    st.fired = st.fired || {};
    for (var q = 0; q < ranks.length; q++) {
      var s = c.straights[ranks[q]]; if (!s) continue;
      var dist = (s.from - pos + c.len) % c.len;   // metres until that straight starts
      if (dist > lead || dist < 2) continue;
      var key = Math.floor((c.cum + dist) / c.len) + ":" + ranks[q];
      if (st.fired[key]) continue;
      st.fired[key] = 1; return [{ type: "input", nitro: true }];
    }
    return [];
  }
  // ---- tyres, fuel and what a stop costs (5.1). Measured on 10-lap races at Mexico (medium tyres, 17-18 % wear a lap): lap time is flat up to about 70 % wear, loses 1.6 s a lap by 94 %,
  // and a finished set (100 %) loses 6 s a lap and more with every further lap (6 to 8 s, in one race 12 and 22 s), so a stop that costs about 21 s in all (pit lane, stand-still, slow out lap) pays as soon as more than three finished-tyre laps are left.
  var PEN = [[0, 0], [70, 0], [80, 0.15], [88, 0.7], [94, 1.6], [100, 3.3], [106, 6], [125, 10], [160, 16]];
  var PIT_LOSS = 21, MIN_GAIN = 2;   // a stop must save at least this many seconds to be taken
  var FACTOR = { soft: 1.3, medium: 1, hard: 0.75, inter: 1, wet: 1 };   // wear a lap against the medium set (estimates; the real rate is measured after the stop)
  var FUEL_X = { lean: 0.86, standard: 1, rich: 1.24 };   // fuel a lap against the standard engine map (measured: about 0.9, 1.05 and 1.3 units a lap)
 function fuelMapName(v) {
 if (v === 0 || v === "lean") return "lean";
 if (v === 1 || v === "standard") return "standard";
 if (v === 2 || v === "rich") return "rich";
 return "";
 }
  var CONSERVE_SAVE = 2, CONSERVE_COST = 0.3;   // conserve pace: about 2 wear points a lap less, about 0.3 s a lap slower than push (measured)
  function tyrePen(w) {   // seconds a lap lost to tyre wear w (%, may be over 100)
    if (!(w > 0)) return 0;
    for (var i = 1; i < PEN.length; i++) if (w <= PEN[i][0]) return PEN[i - 1][1] + (PEN[i][1] - PEN[i - 1][1]) * (w - PEN[i - 1][0]) / (PEN[i][0] - PEN[i - 1][0]);
    return PEN[PEN.length - 1][1];
  }
  function wearCost(w0, rate, laps) {   // seconds lost over the next `laps` laps starting at wear w0 and wearing `rate` points a lap
    var sum = 0, step = 0.25;
    for (var x = step / 2; x < laps; x += step) sum += tyrePen(w0 + rate * x) * step;
    return sum;
  }
  function pickCompound(base, laps) {   // the softest set that is still under 80 % at the flag; base = medium-set wear a lap
    var order = ["soft", "medium", "hard"];
    for (var i = 0; i < order.length; i++) if (base * FACTOR[order[i]] * laps <= 80) return order[i];
    return "hard";
  }
  // change of a value per lap over the last `span` laps from samples kept in st[key]; null until at least minCover (default 0.4) of a lap is covered
  function perLap(st, key, cum, val, len, span, minCover) {
    var a = st[key] = st[key] || [], l = a[a.length - 1];
    if (!l || cum - l[0] >= 5) { a.push([cum, val]); if (a.length > 800) a.splice(1, 1); }
    var i = 0; while (i < a.length - 1 && cum - a[i][0] > span * len) i++;
    var covered = (cum - a[i][0]) / len;
    return covered >= (minCover || 0.4) ? (val - a[i][1]) / covered : null;
  }
  // Fuel left at the flag against what the lean engine map could still save. fuelRate = units a lap at the current map; -> laps of fuel missing even on lean (0 = it lasts)
  function fuelShort(c, fuelRate, R) {
    if (!isFinite(c.fuel) || fuelRate === null || !(fuelRate > 0)) return 0;
 var cur = fuelMapName(c.fmode); if (!cur) return 0;
 var lean = fuelRate / FUEL_X[cur] * FUEL_X.lean;
    var miss = lean * R - (c.fuel - 0.05);
    return miss > 0 ? miss / lean : 0;
  }
  function fuelLaps(c, fuelRate) {   // laps the fuel lasts on the lean map; Infinity when unknown
    if (!isFinite(c.fuel) || fuelRate === null || !(fuelRate > 0)) return Infinity;
 var cur = fuelMapName(c.fmode); if (!cur) return Infinity;
    return Math.max(0, (c.fuel - 0.05) / (fuelRate / FUEL_X[cur] * FUEL_X.lean));
  }
  // The stop that costs least. R laps to the flag, e laps to the next pit entry, rate = wear a lap on this set, maxX = laps the fuel still lasts on the lean map. -> {now, j, comp, gain, stay, at}: j = which pass (0 = this one), gain = seconds saved against staying out.
  function planStop(c, rate, R, e, short, maxX) {
    var cur = COMPOUNDS[c.compound] || "medium", base = rate / (FACTOR[cur] || 1);
    var stay = wearCost(c.wear, rate, R) + (short > 0 && !(c.stops > 0) ? 100 + short * 100 : 0);   // a car that runs dry does not finish: a stop that refuels wins whatever it costs
    var plans = [];
    for (var j = 0; e + j <= R - 0.8 + 1e-9; j++) {
      if (e + j > (maxX === undefined || maxX === null ? Infinity : maxX)) break;   // the tank is empty before that pass
      var x = e + j, comp = pickCompound(base, R - x), cost = wearCost(c.wear, rate, x) + PIT_LOSS + wearCost(0, base * FACTOR[comp], R - x);
      plans.push({ j: j, comp: comp, cost: cost });
    }
    if (!plans.length) return { now: false, j: -1, comp: "", gain: 0, stay: stay, at: null };
    var min = plans.reduce(function (m, p) { return p.cost < m ? p.cost : m; }, Infinity), pick = plans[0];
    plans.forEach(function (p) { if (p.cost <= min + 0.2) pick = p; });   // among equal plans the later stop: the tyres might still last
    var gain = stay - pick.cost;
    return { now: pick.j === 0 && gain >= MIN_GAIN, j: pick.j, comp: pick.comp, gain: gain, stay: stay, at: gain >= MIN_GAIN ? e + pick.j : null };   // at = laps until the stop it would make, null when no stop pays
  }
  // Pit: decide from the tyre wear. c = {cum, len, laps, wear, stops, armed, compound, nextCompound, wx, pitEntry, now}; st = {stops, samples, armedAt, sent, wxClass, wxAt}. -> messages to send now ({compound} then {pit:true}).
  function pitStep(plan, st, c) {
    if (!plan || plan.mode === "off" || !(c.len > 0) || c.cum < 0 || c.pitEntry === null || c.pitEntry === undefined || !isFinite(c.wear)) return [];
    if (st.stops !== c.stops) { st.stops = c.stops; st.samples = []; st.fs = []; st.plan = null; st.sent = ""; st.armedAt = 0; }
    st.samples = st.samples || [];
    var last = st.samples[st.samples.length - 1];
    if (!last || c.cum - last[0] >= 5) { st.samples.push([c.cum, c.wear]); if (st.samples.length > 600) st.samples.splice(1, 1); }
    var pos = c.cum % c.len, dEntry = (c.pitEntry - pos + c.len) % c.len;
    if (dEntry < 40) dEntry += c.len;   // too close to arm for this pass: the next one
    var remLaps = (c.laps * c.len - c.cum) / c.len, after = remLaps - dEntry / c.len;
    var first = st.samples[0], span = (c.cum - first[0]) / c.len, rate = span >= 0.25 ? Math.max(0, (c.wear - first[1]) / span) : null;
    var cls = wxClass(c.wx);
    if (cls !== st.wxClass) { st.wxClass = cls; st.wxAt = c.now; }
    var want = "", stop = false, curName = COMPOUNDS[c.compound] || "", out0 = [];
    if (plan.mode === "auto" && !plan.explicit && rate !== null && (c.stops || 0) < 2 && after >= 0.8) {   // 5.1: weigh the stop against the lap time the worn tyres (and a dry tank) would cost
 var fr = isFinite(c.fuel) && fuelMapName(c.fmode) ? perLap(st, "fs", c.cum, -c.fuel, c.len, 1) : null, pl = planStop(c, rate, remLaps, dEntry / c.len, fuelShort(c, fr, remLaps), fuelLaps(c, fr));
      st.plan = pl;
      if (pl.now) {
        stop = true; want = plan.compound === "same" ? curName : plan.compound === "auto" ? (cls === "heavy" ? "wet" : cls === "rain" ? "inter" : pl.comp) : plan.compound;
        if (fr !== null && fr > 0 && isFinite(c.fuel) && c.tank > 0 && st.fuelSent !== c.stops) {   // fuel for the laps after the stop, a little over, never more than the tank takes
 var curMap = fuelMapName(c.fmode), atStop = c.fuel - fr * dEntry / c.len, add = Math.max(0, Math.min(c.tank - Math.max(0, atStop), fr / FUEL_X[curMap] * after + 0.6 - Math.max(0, atStop)));
          st.fuelSent = c.stops; if (add > 0.05) out0.push({ type: "input", pitFuel: Math.round(add * 10) / 10 });
        }
      }
    }
    if (plan.mode === "auto" && plan.explicit && rate !== null && (c.stops || 0) < 2 && after >= 0.8) {
      var atEntry = c.wear + rate * dEntry / c.len, atEnd = c.wear + rate * remLaps;
      if (atEnd > plan.limit && atEntry + rate > plan.limit) stop = true;   // will not last, and the next pass after this one would already be over the limit
      if (stop) want = plan.compound === "same" ? curName : plan.compound === "auto" ? (cls === "heavy" ? "wet" : cls === "rain" ? "inter" : after > 5 ? "hard" : after > 2.5 ? "medium" : "soft") : plan.compound;
    }
    if (plan.mode === "lap" && plan.lap && !st.lapDone && Math.floor(c.cum / c.len) + 1 === plan.lap && after >= 0.8) { stop = true; want = plan.compound === "same" ? curName : plan.compound === "auto" ? "hard" : plan.compound; st.lapDone = true; }
    if (plan.wx && after >= 0.8 && cls && c.now - st.wxAt >= (cls === "dry" ? 20000 : 6000)) {   // rain: inter or wet; dry again: back to slicks
      var wet = cls === "heavy" ? "wet" : cls === "rain" ? "inter" : "", cur = c.compound >= 3;
      if (wet && curName !== wet && (curName !== "wet" || cls === "heavy")) { stop = true; want = wet; }
      else if (!wet && cur && after >= 1.5) { stop = true; want = plan.dryCompound || "medium"; }
    }
    var out = out0;
    if (!stop) return [];
    if (want && want !== (COMPOUNDS[c.nextCompound] || "") && st.sent !== want) { out.push({ type: "input", compound: want }); st.sent = want; }
    if (!c.armed && c.now - (st.armedAt || 0) > 4000) { out.push({ type: "input", pit: true }); st.armedAt = c.now; }
    return out;
  }
  // ---- Auto strategy, auto pace and the fuel guard (5.2). setup key fields 17 / 18 = auto: the runner picks them during the race from the telemetry.
  // c = {cum, len, laps, wear, fuel, fmode, stops, armed, pit, stopSoon, dmg, gapAhead, gapBehind, now}; st = per-race state. -> messages ({type:"input", ...}) to send now.
  //  pace:     push when the tyres and fuel are comfortable (a stop is near, or they last), neutral when the fuel is tight, conserve only when it saves more lap time in worn-tyre loss than it costs.
  //  strategy: balanced, attack while a car is within reach ahead and the tyres are good, safe once the car is damaged or the tyres are finished.
  function autoStep(tac, st, c) {
    var out = [];
    if (!tac || (tac.aggression !== "auto" && tac.pace !== "auto") || !(c.len > 0) || c.cum < 0 || !isFinite(c.wear)) return out;
    if (st.stops !== c.stops) { st.stops = c.stops; st.w = []; st.f = []; }
    var R = Math.max(0, (c.laps * c.len - c.cum) / c.len), wr = perLap(st, "w", c.cum, c.wear, c.len, 1, 0.95), fr = isFinite(c.fuel) ? perLap(st, "f", c.cum, -c.fuel, c.len, 1, 0.95) : null;   // a full lap of data: fresh tyres wear faster at first
    if (c.stopIn !== undefined && c.stopIn !== null) R = Math.min(R, c.stopIn);   // what the tyres do after a planned stop does not matter
    if (!st.init) {
      st.init = true; st.pace = "neutral"; st.aggr = "balanced"; st.paceAt = st.aggrAt = c.now;
      if (tac.pace === "auto") out.push({ type: "input", pace: "neutral" });
      if (tac.aggression === "auto") out.push({ type: "input", aggression: "balanced" });
      return out;
    }
    var soon = !!(c.stopSoon || c.armed || c.pit > 0) || R < 0.15;   // R is the laps to the flag, or to the planned stop
    if (tac.pace === "auto" && wr !== null && c.now - st.paceAt >= 8000) {
      var base = wr + (st.pace === "conserve" ? CONSERVE_SAVE : 0), next = "neutral";   // base = wear a lap at neutral (push wears the same)
 var curMap = fuelMapName(c.fmode), fuelOk = !!curMap && fr !== null && isFinite(c.fuel) && c.fuel - fr / FUEL_X[curMap] * R > 0.8;
      if (soon) next = fuelOk ? "push" : "neutral";
      else {
        var keep = wearCost(c.wear, base, R), save = wearCost(c.wear, Math.max(0, base - CONSERVE_SAVE), R) + R * CONSERVE_COST;
        if (save < keep - 0.3) next = "conserve"; else if (fuelOk && base * R + c.wear <= 85) next = "push";
      }
      if (next !== st.pace) { st.pace = next; st.paceAt = c.now; out.push({ type: "input", pace: next }); }
    }
    if (tac.aggression === "auto" && c.now - st.aggrAt >= 6000) {
      var a = "balanced";
      if ((isFinite(c.dmg) && c.dmg > 0) || c.wear >= 97) a = "safe";
      else if (c.gapAhead !== null && c.gapAhead !== undefined && c.gapAhead < 35 && c.wear < 88 && R > 0.3) a = "attack";
      if (a !== st.aggr) { st.aggr = a; st.aggrAt = c.now; out.push({ type: "input", aggression: a }); }
    }
    return out;
  }
  // The engine map: lean as soon as the fuel will not last at the map it is on, standard again after a stop has refuelled the car. st = per-race state.
  function fuelStep(st, c) {
    var out = [];
    if (!(c.len > 0) || c.cum < 0 || !isFinite(c.fuel)) return out;
    if (st.stops !== c.stops) { st.stops = c.stops; st.f = []; st.relax = true; }
    var R = Math.max(0, (c.laps * c.len - c.cum) / c.len), fr = perLap(st, "f", c.cum, -c.fuel, c.len, 1);
    if (c.stopIn !== undefined && c.stopIn !== null) R = Math.min(R, c.stopIn + 0.3);   // a stop that refuels is planned: the fuel only has to reach it
    if (fr === null || !(fr > 0) || R < 0.1 || c.now - (st.mapAt || 0) < 5000) return out;
 var cur = fuelMapName(c.fmode); if (!cur) return out;
 var std = fr / FUEL_X[cur], want = cur;
    if (c.fuel - std * R < 0.3) want = "lean";                                  // would run dry or nearly: lean
    else if (cur === "lean" && st.relax && c.fuel - std * R > 0.8) want = "standard";   // refuelled: back to standard
    if (want !== cur) { st.mapAt = c.now; st.relax = false; out.push({ type: "input", fuelMode: want }); }
    return out;
  }
  // ---- what the game takes during a race: {type:"input", aggression:"safe|balanced|attack"}, {type:"input", pace:"conserve|neutral|push"}, {type:"input", defend:true|false} (seen on the live race screen)
  function chassisOf(x) { var t = String(x || "").trim().toLowerCase(); return /formula/.test(t) ? "formula" : /capsule|v1/.test(t) ? "v1 capsule" : ""; }
  function normAggr(x) { var t = String(x || "").trim().toLowerCase(); return t === "safe" || t === "balanced" || t === "attack" || t === "auto" ? t : ""; }   // auto = the runner decides during the race (autoStep)
  function normPace(x) { var t = String(x || "").trim().toLowerCase(); return t === "conserve" || t === "push" || t === "auto" ? t : t === "balanced" || t === "neutral" ? "neutral" : ""; }
  function normDefend(x) { var t = String(x || "").trim().toLowerCase(); return ["on", "true", "yes", "defend"].indexOf(t) >= 0 ? true : ["off", "false", "no"].indexOf(t) >= 0 ? false : null; }
  // "3:pace=push;4:defend=on;2:strategy=safe" -> [{lap, msg}] sorted by lap (a change made from that lap on, while the race runs)
  function parseChanges(text) {
    var out = [];
    String(text || "").split(";").forEach(function (tok) {
      var m = /^\s*(\d+)\s*:\s*(strategy|pace|defend)\s*=\s*([a-z]+)\s*$/i.exec(tok);
      if (!m) return;
      var k = m[2].toLowerCase(), v = m[3], msg = { type: "input" };
      if (k === "strategy") { v = normAggr(v); if (!v || v === "auto") return; msg.aggression = v; }
      else if (k === "pace") { v = normPace(v); if (!v || v === "auto") return; msg.pace = v; }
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
      if (tactics && tactics.aggression && tactics.aggression !== "auto") out.push({ type: "input", aggression: tactics.aggression });
      if (tactics && tactics.pace && tactics.pace !== "auto") out.push({ type: "input", pace: tactics.pace });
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
    if (findBtn(/^ready up/i,doc)||findBtn(/(un)?ready/i, doc) || findBtn(/^start$/i, doc)) return "lobby";
    if (rangeBy(/bots/i, doc)) return "dialog";
    if (findBtn(/create room/i, doc)) return "live";
    return "other";
  }
 function pointsLeft(doc, minimum) { // [car, driver, crew] "N points left" in page order, or null
    var out = [], els = Array.prototype.slice.call((doc || document).querySelectorAll("*")).filter(function (e) { return !e.children.length && /^\d+ points? left$/i.test(e.textContent.trim()); });
    els.forEach(function (e) { out.push(parseInt(e.textContent, 10)); });
 return out.length >= (minimum || 3) ? out.slice(0, 3) : null;
  }
  function modeBtn(re, doc) { var l = buttons(doc).filter(function (b) { return re.test(txt(b)); }); return l.length ? l[0] : null; }
  async function fillDialog(plan, track, laps, doc, pause, seats, bots, requireExact) {   // the Create room form: PRIVATE + SETUP POINTS tiles, seats, bots, laps, track, pit racing (the point budgets are set in the lobby; older builds had sliders for them here)
    doc = doc || document; pause = pause === undefined ? 120 : pause;
    var set = function (re, v) { var r = rangeBy(re, doc); if (r) { setNative(r, Math.max(Number(r.min || 0), Math.min(Number(r.max || v), v))); } return !!r; };
    var priv = modeBtn(/^private/i, doc), sp = modeBtn(/^setup points/i, doc);
    if (!priv || !sp) return "the room form's PRIVATE / SETUP POINTS tiles were not found";
    priv.click(); sp.click();
    await sleep(pause);
    set(/player seats/i, seats || 1);
    if (bots !== "" && bots !== undefined && bots !== null) set(/bots/i, Number(bots));
 set(/car setup points/i, plan.budgets.car); set(/driver setup points/i, plan.budgets.driver); if (plan.crewSpecified !== false) set(/pit crew points/i, plan.budgets.crew);
    if (laps) {
      var haveLaps = set(/laps/i, laps), lr = rangeBy(/laps/i, doc);
      if (requireExact && (!haveLaps || !lr || Number(lr.value) !== Number(laps))) return "the room form could not set exactly " + laps + " laps";
    }
    var sel = Array.prototype.slice.call(doc.querySelectorAll("select")).filter(function (s) { return Array.prototype.some.call(s.options, function (o) { return /pit lane|circuit|park/i.test(o.text); }); })[0];
    if (requireExact && track && !sel) return "the track selector was not found";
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
 async function applyLobby(plan, doc, pause, keepGoing, laps) { // tyre, fuel, then every stat reset to 1 and every stat raised to the target. Returns "" when all three budgets end at 0 left.
    doc = doc || document; pause = pause === undefined ? 40 : pause;
 if (plan.crewSpecified === false && Number(laps) !== 4 && !plan.noPitLane) return "a pit crew setup is required for races other than four laps";   // noPitLane: the sheet says the map has no pit lane, so there is no pit crew to set up at any race length
    if (keepGoing && !keepGoing()) return "cancelled";
    if (plan.comp) {
      var wantC = plan.comp, wetC = wantC === "INTER" || wantC === "WET";
      var tb = buttons(doc).filter(function (b) { var u = txt(b).toUpperCase(); return u === wantC || (wetC && u.indexOf(wantC) === 0); })[0];
      if (!tb && wetC) return "wx:this room has no " + wantC + " tyre button (a room without weather)";   // a plain "wx:" answer: the runner skips this test for this room instead of stopping
      if (tb) tb.click(); await sleep(pause);
    }
    if (keepGoing && !keepGoing()) return "cancelled";
    if (plan.fuel) { var fr = rangeBy(/fuel load/i, doc); if (fr) setNative(fr, Math.max(Number(fr.min || 0), Math.min(Number(fr.max || plan.fuel), plan.fuel))); }
    var errs = [], todo = [];
 for (var g in GROUPS) { if (g === "crew" && plan.crewSpecified === false) continue; for (var i = 0; i < GROUPS[g].length; i++) {
      var name = GROUPS[g][i];
      if (!findBtnAny("remove point from " + name, doc) || !findBtnAny("add point to " + name, doc)) { errs.push("no buttons for " + name); continue; }
      todo.push({ g: g, i: i, name: name });
 } }
    // Every stat back to 1 first, then the adds: a lobby that is reused still holds the last test's points, so adding to one stat before the others are reset can run out of points
    for (var t = 0; t < todo.length; t++) { var rem = findBtnAny("remove point from " + todo[t].name, doc); for (var k = 0; k < 9; k++) { if (keepGoing && !keepGoing()) return "cancelled"; if (rem) rem.click(); await sleep(pause); } }
    for (t = 0; t < todo.length; t++) { var add = findBtnAny("add point to " + todo[t].name, doc); for (k = 1; k < plan.stats[todo[t].g][todo[t].i]; k++) { if (keepGoing && !keepGoing()) return "cancelled"; if (add) add.click(); await sleep(pause); } }
    await sleep(200);
 var left = pointsLeft(doc, plan.crewSpecified === false ? 2 : 3);
    if (!left) errs.push("could not read 'points left'");
 else if (left.slice(0, plan.crewSpecified === false ? 2 : 3).some(function (v) { return v !== 0; })) errs.push("points left " + left.join("/") + " (car and driver" + (plan.crewSpecified === false ? "" : " and crew") + " must be 0)");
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
    var direct = findBtn(/^(back to|return to) lobby$/i, doc);
    if (direct) { direct.click(); return Promise.resolve(true); }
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
 return { COMPOUNDS: COMPOUNDS, parsePit: parsePit, parseNitro: parseNitro, wxClass: wxClass, forecastOf: forecastOf, wxMatches: wxMatches, straights: straights, pitEntryPos: pitEntryPos, lapOf: lapOf, nitroStep: nitroStep, nitroLaps: nitroLaps, pitStep: pitStep, planStop: planStop, fuelLaps: fuelLaps, fuelShort: fuelShort, fuelMapName: fuelMapName, tyrePen: tyrePen, wearCost: wearCost, autoStep: autoStep, fuelStep: fuelStep, parseKey: parseKey, parseChanges: parseChanges, tacticMessages: tacticMessages, chassisNow: chassisNow, chooseChassis: chooseChassis, dialogSubmit: dialogSubmit, state: state, roomOf: roomOf, backStep: backStep, lobbyPoint: lobbyPoint, clickToLobby: clickToLobby, sameRoom: sameRoom, fillDialog: fillDialog, applyLobby: applyLobby, findBtn: findBtn, pointsLeft: pointsLeft, sleep: sleep };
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
    if (Number.isInteger(me) && (isObj(ys) || rec.finish) && !out.some(function (p) { return p.idx === me; }))
      out.push({ idx: me, name: me >= 0 && me < names.length ? names[me] : "Racer " + (me + 1), youStats: isObj(ys) ? ys : {}, recordedAt: rec.recordedAt || "" });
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
  function planTail(rec, mine) {   // "|pit|nitro" for my own run when the test had a pit or nitro plan (setup key fields 20 and 21), so those tests are told apart from the same setup without them
    var t = mine && rec && rec.testContext;
    return t && (t.pit || t.nitro) ? "|" + (t.pit || "") + "|" + (t.nitro || "") : "";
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
    (rec.inputs || []).forEach(function (i) {   // the runner decided this during the race (setup field 17 / 18 = auto): that is the setup that was tested
      var m = isObj(i) ? i.msg : null;
      if (isObj(m) && i.by === "auto") { if ("aggression" in m) out.strategy = "Auto"; if ("pace" in m) out.mode = "Auto"; }
    });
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
 // Keep observations separate from the game's stated reason: they do not establish a cause.
 function dnfReview(rec, idx, finish) {
 var snaps = sortedSnaps(rec), rate = Number((rec.hello || {}).tickRate) || 30;
 var event = (rec.events || []).filter(function (e) { return e && String(e.type).toLowerCase() === "dnf" && e.racerIdx === idx && isNum(e.t); })[0];
 var tick = event ? event.t * rate : null, first = snaps.length ? snaps[0].tick : 0, last = snaps.length ? snaps[snaps.length - 1].tick : 0;
 var timed = tick !== null && tick >= first && tick <= last + rate;
 var end = timed ? tick : last;
 function readings(key) {
 var values = snaps.filter(function (s) { return s.tick <= end && s.tick >= end - 30 * rate && Array.isArray(s[key]) && isNum(s[key][idx]); }).map(function (s) { return s[key][idx]; });
 return values.length ? { first: values[0], last: values[values.length - 1], min: Math.min.apply(null, values), max: Math.max.apply(null, values), samples: values.length } : null;
 }
 return { reason: finish.dnfReason || "Unknown", window: timed ? "30 seconds before reported DNF" : "Last recorded 30 seconds; failure time unavailable", health: readings("hp"), damage: readings("dmg") };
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
    var L = laps(rec), rs = racers(rec), names = rs.map(function (r) { return r.name; });
    if (!L) {
      if (!rec.finish || !names.length) return [];
      var expected = Math.max(0, Math.min(50, parseInt((rec.hello || {}).laps || 0, 10) || 0));
      L = { length: Number((((rec.hello || {}).track) || {}).length) || 0, laps: expected,
        times: Array.from({ length: expected }, function () { return names.map(function () { return null; }); }) };
    }
    var per = names.map(function (_, i) { return clean(L.times.map(function (row) { return row[i]; })); });
    var res = {};
    results(rec, names).forEach(function (r) { res[r.Racer] = r; });
    var h = rec.hello || {}, tk = h.track || {}, track = String(tk.name || tk.id || h.trackSlug || ""), out = [];
    perspectives(rec).forEach(function (p) {
      var i = p.idx;
      if (!(i >= 0 && i < names.length)) return;
      var times = L.times.map(function (row) { return row[i]; }), valid = times.filter(function (t) { return t; });
      if (!valid.length && !rec.finish) return;
      var others = []; names.forEach(function (_, j) { if (j !== i && per[j].median) others.push(per[j].median); });
      var other = others.length ? r3(median(others)) : null, c = per[i];
      var wx = weatherOf(rec, i, L.length, L.laps, c.dropped), weather = wx[0], changed = wx[1], wxl = wx[2];
      var stops = (res[names[i]] || {}).Stops;
      var pitted = (isNum(stops) && stops > 0) || c.dropped.some(function (d) { return d > 1; }) ? "yes" : isNum(stops) || valid.length ? "no" : "";
      var setup = setupOf(p.youStats), tac = tacticsOf(rec, i), nit = nitroUses(rec, i), fuel = fuelUse(rec, i, L.length, L.laps, (p.youStats || {}).fuelStart), extra = extrasOf(rec, i, p.youStats, L.length, L.laps);
      var full = setup.concat([tac.car, tac.strategy, tac.mode, tac.defend]), setupObj = {};
      SETUP_COLS.concat(EXTRA_COLS).forEach(function (k, n) { setupObj[k] = full[n]; });
      var raw = { race: raceId, track: track, laps: L.laps, driver: names[i], weather: weather, weatherChanged: changed, weatherByLap: wxl, setup: setupObj, nitro: { uses: nit[0], where: nit[1] }, fuel: fuel, times: times, dropped: c.dropped, others: {}, result: res[names[i]] || {} };
      raw.recordedAt = rec.recordedAt || "";
 raw.performance = { cleanMedian: c.median, cleanLaps: c.n, completedLaps: valid.length, fastest: valid.length ? r3(Math.min.apply(null, valid)) : null };
 var finishRecord = ((rec.finish || {}).results || []).filter(function (x) { return x && x.racerIdx === i; })[0];
 if (finishRecord && finishRecord.dnf) raw.dnfReview = dnfReview(rec, i, finishRecord);

      raw.recordIdentity = 1; // race ID + driver identifies this result for a compatible receiver
      raw.recordQuality = { lapTimes: valid.length ? "observed" : "unavailable", setup: setup.slice(0, 10).concat(setup.slice(12, 16)).every(function (v) { return typeof v === "number" && isFinite(v); }) ? "observed" : "incomplete" };
      raw.opponents = names.filter(function (_, j) { return j !== i; });
      if (rec.testContext && i === h.myIdx) raw.testContext = rec.testContext;
      names.forEach(function (nm, j) { if (j !== i) raw.others[nm] = L.times.map(function (row) { return row[j]; }); });
      var ilog = h.myIdx === i ? inputLog(rec) : [];
      if (ilog.length) raw.inputs = ilog;
 if (h.myIdx === i && Array.isArray(rec.notes) && rec.notes.length) raw.decisions = rec.notes.slice(-40);
      var text = JSON.stringify(raw);
      ["others", "decisions", "dnfReview", "inputs"].forEach(function (k) { if (text.length > 45000 && raw[k] !== undefined) { delete raw[k]; text = JSON.stringify(raw); } });   // the cell holds 50000 characters: the least useful parts go first, so a long race is never refused for its size
      var sum = valid.reduce(function (a, b) { return a + b; }, 0);
      out.push({ driver: names[i], track: track, setup: setup, key: keyOf(full) + planTail(rec, i === h.myIdx), car: tac.car, strategy: tac.strategy, mode: tac.mode, defend: tac.defend, nitro_n: nit[0], nitro_where: nit[1], fuel: fuel, extra: extra,
        fastest: valid.length ? r3(Math.min.apply(null, valid)) : null, slowest: valid.length ? r3(Math.max.apply(null, valid)) : null, average: valid.length ? r3(sum / valid.length) : null, total: valid.length ? r3(sum) : null, laps: valid.length, pitted: pitted, raw: text,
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
  return { laps: laps, racers: racers, clean: clean, runRows: runRows, sheetCells: sheetCells, tailCells: tailCells, mapIntel: mapIntel, weatherOf: weatherOf, fuelUse: fuelUse, nitroUses: nitroUses, tacticsOf: tacticsOf, setupOf: setupOf, keyOf: keyOf, perspectives: perspectives, wxState: wxState };
})();
// ==CORE END==

  // Grants run in Tampermonkey's isolated world; intercept the page's socket.
  var page = unsafeWindow;
  var NativeWS = page.WebSocket;
  if (!NativeWS || page.__pllRec || page.__pllAdvisoryInstalled) return;
  page.__pllAdvisoryInstalled = true;
  var rec = null, button = null, panel = null, latest = {}, lastMessage = 0, done = false, doneAt = 0, lastSentId = "";
  var warnCache = [], warnAt = 0, retries = 0;
  var wearHistory = [], wearPrediction = null, panelInteractionAt = 0;
  var appStatus = "App upload: not configured", runStatus = "", rigKnown = null, appSending = false, guide = null, guideStatus = "";
 var KEEP = ["nitro", "hp", "tyre", "wear", "fuel", "heat", "press", "dmg", "stops", "pit", "armed", "tyreNext", "fmode"];
  var tyreNames = { 0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet" };

  function cfg() {
    return { url: GM_getValue("pll_app_url", "") || UPLOAD_URL, key: GM_getValue("pll_app_key", "") || UPLOAD_KEY, label: GM_getValue("pll_app_label", "") || UPLOAD_LABEL };
  }
  var URL_OK = /^https:\/\/script\.google\.com\/(?:a\/macros\/[A-Za-z0-9.\-]+|macros(?:\/u\/\d+)?)\/s\/[A-Za-z0-9_-]+\/exec(?:\?.*)?$/;   // also the Google Workspace form: /a/macros/<domain>/s/<id>/exec
  function appConfigured() { var c = cfg(); return !!(c.url && c.key); }
  function resetAppStatus() { rigKnown = null; runStatus = ""; appStatus = appConfigured() ? "App upload: ready" : "App upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"; }
  resetAppStatus();

  function fresh(hello) {
    rec = { v: 1, app: "pll-recorder", recordingId: Math.random().toString(36).slice(2, 12), recordedAt: new Date().toISOString(), url: location.href, hello: hello, snapshots: [], events: [], phases: [], inputs: [], finish: null, n: 0 };
    page.__pllRec = rec;
    latest = {};
 simplePositions = [];
 resetNitroRace();
    wearHistory = []; wearPrediction = null;
    done = false; doneAt = 0; retries = 0; warnCache = []; warnAt = 0;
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
      if (rec.n % 6 === 1) { sampleWear(m); trackWearAccuracy(); }
      rec.snapshots.push(o);
 simpleTrack(m);
 nitroOnSnapshot(m);
    } else if (m.type === "event") {
 for (var j = 0; j < (m.events || []).length; j++) { rec.events.push(m.events[j]); nitroOnEvent(m.events[j]); }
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
    done = true; doneAt = Date.now();
    var rs = rget();
    try {   // what the race was for is a note on the recording; a problem in writing it must never stop the result from being sent
    if (rs.compare && rs.stage === "racing" && rs.item && !rs.skipCount && raceId(rec) !== rs.prev) {
      var it1 = rs.item, si = it1.idx !== undefined && it1.idx >= 0 ? it1.idx : Math.floor((rs.count || 0) / rs.compare.repeats), many = rs.compare.items && rs.compare.items.length || rs.compare.offsets.length, cur = !it1.request && rs.compare.items && rs.compare.items[si] || {};   // the test this race really is (a request or a filler is not the one the count points at)
      var pk1 = RUN.parseKey(it1.key || cur.key || "") || {}, pl1 = String(it1.key || "").split("|");
 rec.testContext = { version: 2, comparison: true, sessionId: rs.compare.sessionId || "", campaign: it1.request ? "request" : rs.compare.kind || "engine", tag: it1.request ? String(it1.planId || "request") : (cur.tag || it1.tag || ""), setupIndex: si + 1,
        setupCount: many, repeat: it1.request ? 1 : ((rs.compare.done || {})[si] || 0) + 1, repeats: rs.compare.repeats, laps: it1.laps || cur.laps || 0,
        engineOffset: cur.offset !== undefined ? cur.offset : (rs.compare.offsets || [])[si], baselineSource: rs.compare.source,
        pit: pk1.pit ? String(pl1[20] || "") : "", nitro: pk1.nitro ? String(pl1[21] || "") : "", wx: it1.wx || "", weather: raceForecast(rec).state };
    } else if (!rs.compare && rs.stage === "racing" && rs.item && raceId(rec) !== rs.prev && rs.plan && (rs.plan.pit || rs.plan.nitro)) {   // a test from the sheet that has a pit or nitro plan: the plan travels with the race
      var pl2 = String(rs.item.key || "").split("|");
      rec.testContext = { version: 2, comparison: false, campaign: "sheet", tag: String(rs.item.planId || ""), pit: rs.plan.pit ? String(pl2[20] || "") : "", nitro: rs.plan.nitro ? String(pl2[21] || "") : "", weather: raceForecast(rec).state };
    }
    } catch (e) { try { var rl = rget(); rl.log = (rl.log || []).concat([{ at: Date.now(), kind: "note", n: 1, why: "the race's test note could not be written (" + (e && e.message || e) + "); the result is sent anyway" }]).slice(-30); rput(rl); } catch (_) {} }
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
  function sendRunsLegacy(race, attempt, side) {
    var c = cfg(), say = function (m) { if (side) runStatus = m; else appStatus = m; };   // side: the runs sent next to the upload report on their own line and never touch the upload's status
    if (!c.url || !c.key) { say("Run upload: not configured (fill in UPLOAD_URL and UPLOAD_KEY)"); return; }
    var id = raceId(race), runs;
    try { runs = RK.runRows(race, id); } catch (e) { say("Run upload: could not read the race (" + e + ")"); return; }
    if (!runs.length) { say("Run upload: no lap times in this race, nothing written"); return; }
    var payload = { key: c.key, action: "runs", raceId: id, build: gameBuild(), intel: RK.mapIntel(race), runs: runs.map(function (r) { return { track: r.track, key: r.key, weather: r.weather, raw: r.raw, cells: RK.sheetCells(r), tail: RK.tailCells(r) }; }) };
    say("Run upload: sending");
    post(c.url, payload, function (r, resp) {
      // Advance only after the sheet confirms a written or already-present run without errors.
      var confirmedCount = r ? Number(r.added || 0) + Number(r.duplicates || 0) : 0;
      if (r && r.ok && ((r.errors && r.errors.length) || !Number.isFinite(confirmedCount) || confirmedCount < runs.length)) {
        say("Run upload rejected: " + (r.errors && r.errors.length ? String(r.errors[0]) : "no run was confirmed in the spreadsheet")); return;
      }
      if (r && r.ok) { if (!side) { lastSentId = id; rememberConfirmedRace(race, id, runs); } say("Run upload: " + r.added + " run(s) written" + (r.duplicates ? ", " + r.duplicates + " already there" : "") + (r.newMaps && r.newMaps.length ? ", new map tab: " + r.newMaps.join(", ") : "") + (r.planTicked ? ", " + r.planTicked + " plan row(s) ticked" : "") + (r.errors && r.errors.length ? " (" + r.errors.length + " problem(s): " + r.errors[0] + ")" : "")); }
      else if (r && r.error === "not a test workbook") { rigKnown = false; say(side ? "" : "Run upload rejected: this workbook has no Template tabs, so there is nowhere to write runs"); }
      else if (r && r.error) say("Run upload rejected: " + (r.error === "no id" ? "the PLLRanked script is out of date (paste the latest pll_upload.gs and deploy a new version)" : r.error) + (r.error === "bad key" ? " (check the key)" : ""));
      else retry("HTTP " + (resp && resp.status));
    }, function (why) { retry(why); }, 120000);
    function retry(why) { say("Run upload failed (" + why + ")."); if (attempt < 3) setTimeout(function () { sendRunsLegacy(race, attempt + 1, side); }, 30000); }
  }
  // Finished result rows are frozen before the first request. No credential is stored in the queue.
  var RUN_QUEUE_KEY = "pll_run_upload_queue_v1", RUN_RECEIPTS_KEY = "pll_run_upload_receipts_v1", runQueueBusy = false;
  function readRunQueue() {
    try { var q = GM_getValue(RUN_QUEUE_KEY, []); return Array.isArray(q) ? JSON.parse(JSON.stringify(q)) : []; } catch (_) { return []; }
  }
  function writeRunQueue(q) {
    try { GM_setValue(RUN_QUEUE_KEY, q); return JSON.stringify(GM_getValue(RUN_QUEUE_KEY, null)) === JSON.stringify(q); } catch (_) { return false; }
  }
  function queueMessage(job, msg) {   // the status line belongs to the race on screen; what is said about an earlier race's result goes to the Runs line, so it can never be taken for this race's own result
    if (job && job.side) runStatus = msg;
    else if (job && rec && job.id !== raceId(rec)) runStatus = "Earlier race: " + msg;
    else appStatus = msg;
  }
  function queueSummary() {
    var q = readRunQueue();
    if (!q.length) return "No pending race results";
    var j = q[0], text = q.length + " race result(s) pending";
    if (j.state === "uncertain" || j.state === "review" || j.state === "needs-data") text += " · " + (j.reason || "needs review");
    else if (j.state === "waiting") text += " · " + (j.reason || "connection unavailable") + "; waiting to retry";
    return text;
  }
  function queueUpdate(id, fn) {
    var q = readRunQueue(), i = q.findIndex(function (x) { return x.id === id; });
    if (i < 0) return false;
    fn(q[i], q, i);
    return writeRunQueue(q);
  }
  function compactHello(h) {
    h = h || {}; var t = h.track || {};
    return { myIdx: h.myIdx, laps: h.laps, trackSlug: h.trackSlug, track: { name: t.name, slug: t.slug },
      youStats: h.youStats || null, racers: (h.racers || []).map(function (x) { x = x || {}; return { handle: x.handle, name: x.name, driver: x.driver, displayName: x.displayName, username: x.username }; }) };
  }
  function sendRuns(race, attempt, side) {
    if (!race || !race.finish) { sendRunsLegacy(race, attempt, side); return; }
    var c = cfg(), id = raceId(race), q = readRunQueue();
    if (q.some(function (x) { return x.id === id; })) { drainRunQueue(); return; }
    var receipts = GM_getValue(RUN_RECEIPTS_KEY, []);
    if (Array.isArray(receipts) && receipts.some(function (x) { return x.id === id; })) {
      if (!side) lastSentId = id;
      queueMessage({ side: side, id: id }, "Run upload: 1 run(s) written (already confirmed)"); return;
    }
    var runs = [], problem = "";
    try { runs = RK.runRows(race, id); } catch (_) { problem = "could not read the race"; }
    if (!runs.length && !problem) {   // the recorder never saw which racer is the player (it was paused or joined after the start): there is no result of ours to send, so nothing is queued and nothing waits for review
      queueMessage({ side: side, id: id }, "Race skipped: the recorder missed its own start (paused or joined late), so this race has no result to send. The next race is unaffected."); return;
    }
    if (runs.some(function (r) { return !String(r.track || "").trim(); })) problem = "track unavailable; cannot choose the correct sheet";
    var job = { id: id, destination: c.url || "", side: !!side, createdAt: Date.now(), state: problem ? "needs-data" : "queued", reason: problem,
      next: 0, safeProtocol: null, build: gameBuild(), hello: compactHello(race.hello), rows: [], summaries: [] };
    if (problem) {
      try { job.backup = compact(race); } catch (_) { queueMessage(job, "Run upload: could not save a backup; use Save current race as a file"); return; }
    } else {
      try {
        job.rows = runs.map(function (r) { return { track: r.track, key: r.key, weather: r.weather, raw: r.raw, cells: RK.sheetCells(r), tail: RK.tailCells(r) }; });
 job.summaries = runs.map(function (r) { return { driver: r.driver, track: r.track, weather: r.weather, raw: r.raw, key: r.key, insight: localRaceDetails(race, r) }; });
        job.intel = RK.mapIntel(race);
        job = JSON.parse(JSON.stringify(job));
      } catch (_) { queueMessage(job, "Run upload: could not prepare the race; use Save current race as a file"); return; }
    }
    q.push(job);
    if (!writeRunQueue(q)) { queueMessage(job, "Run upload: could not save locally; use Save current race as a file"); return; }
    if (problem) { queueMessage(job, "Run upload rejected: " + problem + "; backup retained for recovery"); return; }
    queueMessage(job, "Run upload: queued"); drainRunQueue();
  }
  function drainRunQueue() {
    if (runQueueBusy) return;
    var q = readRunQueue(); if (!q.length) return;
    var blocked = function (j) { return j.state === "needs-data" || j.state === "review" || j.state === "uncertain"; };
    var job = q.filter(function (j) { return !blocked(j); })[0] || q[0], c = cfg();   // a result that needs a look no longer holds up the ones behind it
    if (job.state === "needs-data" || job.state === "review" || job.state === "uncertain") { queueMessage(job, "Run upload rejected: " + (job.reason || "needs review")); return; }
    if (job.state === "inflight" && !job.safeProtocol) { markRunReview(job.id, "upload was interrupted; check the sheet before retrying", true); return; }
    if (job.state === "waiting" && Date.now() < (job.retryAt || 0)) return;
    if (!c.url || !c.key || !job.destination || c.url !== job.destination) { queueMessage(job, "Run upload: restore the original spreadsheet connection to send the queued race"); return; }
    if (job.next >= job.rows.length) { finishRunJob(job); return; }
    runQueueBusy = true;
    if (job.safeProtocol === null || job.safeProtocol === undefined) {
      post(c.url, { key: c.key, action: "ping" }, function (r) {
        runQueueBusy = false;
        if (!r || !r.ok) { deferRunJob(job.id, r && r.error ? "sheet replied: " + String(r.error) : netWhy || "sheet did not return a valid response", false); return; }
        if (!queueUpdate(job.id, function (x) { x.safeProtocol = Number(r.raceReceiptVersion) >= 1; x.state = "queued"; })) { queueMessage(job, "Run upload: local queue could not be saved"); return; }
        drainRunQueue();
      }, function (why) { runQueueBusy = false; deferRunJob(job.id, why || "connection check failed", false); }, 30000);
      return;
    }
    if (!queueUpdate(job.id, function (x) { x.state = "inflight"; })) { runQueueBusy = false; queueMessage(job, "Run upload: local queue could not be saved"); return; }
    var payload = { key: c.key, action: "runs", raceId: job.id, build: job.build, intel: job.next === 0 ? job.intel : null, runs: [job.rows[job.next]] };
    queueMessage(job, "Run upload: sending result " + (job.next + 1) + "/" + job.rows.length);
    post(c.url, payload, function (r) {
      runQueueBusy = false;
      var added = r && Number(r.added || 0), duplicate = r && Number(r.duplicates || 0);
      // The result is on the sheet when it says it added it or that it already holds it. Whatever else it mentions (a plan row it could not tick, a view it could not refresh) is a note, not a refusal
 var exactDuplicate = r && Number(r.raceReceiptVersion) >= 1 && r.raceId === job.id && duplicate === 1;
 var exactReceipt = r && Number(r.raceReceiptVersion) >= 1 && r.raceId === job.id;
 var confirmedAdd = added === 1 && (!(r.errors && r.errors.length) || exactReceipt);
 if (r && r.ok && (confirmedAdd || exactDuplicate)) {
        if (!queueUpdate(job.id, function (x) { x.next++; x.state = "queued"; x.reason = ""; x.notes = mergeNotes(x.notes, r); if (!added && duplicate) x.notes.already = (x.notes.already || 0) + 1; })) { queueMessage(job, "Run upload: saved remotely but local confirmation failed; check the sheet"); return; }
        drainRunQueue(); return;
      }
      if (r && r.error === "not a test workbook" && job.side) {   // the runs were only a side copy of an upload that already saved the race: there is nowhere to write them, so they are dropped quietly instead of blocking the queue
        rigKnown = false; writeRunQueue(readRunQueue().filter(function (x) { return x.id !== job.id; })); queueMessage(job, ""); drainRunQueue(); return;
      }
 if (r && !r.ok && (r.busy === true || (r.error && BUSY_WHY.test(String(r.error))))) { busyDefer(job.id); return; }   // the sheet did not take the lock: nothing was written, so this is only a wait
 var why = r && r.ok && duplicate ? "sheet reports a matching result; check the race ID before retrying" : r && r.errors && r.errors.length ? "sheet reported: " + String(r.errors[0]) : r && r.error ? "sheet rejected the result: " + String(r.error) : "sheet did not confirm the result";
      markRunReview(job.id, why);
    }, function () {
      runQueueBusy = false;
      if (job.safeProtocol) deferRunJob(job.id, "connection interrupted", true);
      else markRunReview(job.id, "upload unconfirmed; check the sheet before retrying", true);
    }, 120000, true);
  }
  function mergeNotes(old, r) {   // what the sheet said about each result of a race (new map tabs, plan rows ticked, warnings), so the final line can say it
    var n = old || { maps: [], ticked: 0, planned: 0, warn: [] };
    (r.newMaps || []).forEach(function (m) { if (n.maps.indexOf(m) < 0) n.maps.push(m); });
    n.ticked += Number(r.planTicked || 0); n.planned += Number(r.planned || 0);
    (r.warnings || []).concat(r.errors || []).forEach(function (w) { if (n.warn.length < 3) n.warn.push(String(w).slice(0, 160)); });
    return n;
  }
  function deferRunJob(id, reason, wasUpload) {
    var q = readRunQueue(), job = q.filter(function (x) { return x.id === id; })[0]; if (!job) return;
    if (!queueUpdate(id, function (x) { x.state = "waiting"; x.reason = reason; x.retryAt = Date.now() + 30000; })) { queueMessage(job, "Run upload: local queue could not be saved"); return; }
    queueMessage(job, "Run upload: " + reason + "; queued for retry");
  }
  // A busy sheet (its one lock was taken for too long) wrote nothing, so a retry is always safe, with or without receipts. It is retried within seconds and is not a problem to look at.
  var BUSY_WHY = /sheet busy|lock timeout|holding the lock|could not obtain lock/i, BUSY_WAITS = [20000, 60000, 180000, 600000, 1800000];
  function busyDefer(id) {
    var job = readRunQueue().filter(function (x) { return x.id === id; })[0]; if (!job) return;
    var n = job.busyTries || 0;
    if (n >= BUSY_WAITS.length) {
      if (!queueUpdate(id, function (x) { x.state = "review"; x.busy = false; x.reason = "the sheet stayed busy through " + n + " tries; use Retry unfinished when it is quiet"; })) { queueMessage(job, "Run upload: local queue could not be saved"); return; }
      queueMessage(job, "Run upload rejected: the sheet stayed busy; use Retry unfinished when it is quiet"); return;
    }
    var wait = BUSY_WAITS[n];
    if (!queueUpdate(id, function (x) { x.busyTries = n + 1; x.state = "waiting"; x.busy = true; x.reason = "the sheet is busy"; x.retryAt = Date.now() + wait; })) { queueMessage(job, "Run upload: local queue could not be saved"); return; }
    queueMessage(job, "Run upload: the sheet is busy; trying again in " + (wait < 60000 ? Math.round(wait / 1000) + " s" : Math.round(wait / 60000) + " min"));
  }
  var TRANSIENT_WHY = /did not confirm|timed out|time-out|too many|service|try again|temporar|unavailable|lock|quota|server error|internal error|exception: |busy/i;
  function markRunReview(id, reason, uncertain) {
    var job = readRunQueue().filter(function (x) { return x.id === id; })[0]; if (!job) return;
    if (!uncertain && job.safeProtocol && TRANSIENT_WHY.test(String(reason)) && (job.autoTries || 0) < 3) {   // a retry cannot double-count (the race ID makes it safe), so a cause that can pass is retried by itself: after 2, 10 and 30 minutes
      var wait = [120000, 600000, 1800000][job.autoTries || 0];
      if (queueUpdate(id, function (x) { x.autoTries = (x.autoTries || 0) + 1; x.state = "waiting"; x.reason = reason; x.retryAt = Date.now() + wait; })) { queueMessage(job, "Run upload: " + reason + "; trying again in " + Math.round(wait / 60000) + " min"); return; }
    }
    if (!queueUpdate(id, function (x) { x.state = uncertain ? "uncertain" : "review"; x.reason = reason; })) { queueMessage(job, "Run upload: local queue could not be saved"); return; }
    queueMessage(job, "Run upload rejected: " + reason);
  }
  function finishRunJob(job) {
    try {
      var receipts = GM_getValue(RUN_RECEIPTS_KEY, []); if (!Array.isArray(receipts)) receipts = [];
      if (!receipts.some(function (x) { return x.id === job.id; })) receipts.unshift({ id: job.id, at: Date.now(), track: (job.summaries[0] || {}).track || "", count: job.rows.length });
      receipts = receipts.slice(0, 100); GM_setValue(RUN_RECEIPTS_KEY, receipts);
      if (JSON.stringify(GM_getValue(RUN_RECEIPTS_KEY, null)) !== JSON.stringify(receipts)) throw new Error("local receipt not saved");
      if (!job.side) { rememberConfirmedRace({ hello: job.hello }, job.id, job.summaries); lastSentId = job.id; }
      var q = readRunQueue().filter(function (x) { return x.id !== job.id; });
      if (!writeRunQueue(q)) throw new Error("local queue not saved");
      mapGuideAt = 0; var nt = job.notes || {};
      queueMessage(job, "Run upload: " + job.rows.length + " run(s) written" + (nt.already ? " (already on the sheet)" : "") + (nt.maps && nt.maps.length ? ", new map tab: " + nt.maps.join(", ") : "") + (nt.ticked ? ", " + nt.ticked + " plan row(s) ticked" : "") + (nt.planned ? ", " + nt.planned + " new plan row(s)" : "") + (nt.warn && nt.warn.length ? " (note: " + nt.warn[0] + ")" : ""));
      if (q.length) drainRunQueue();
    } catch (_) { queueMessage(job, "Run upload: sheet accepted the race, but local confirmation failed"); }
  }
 function deletePendingRuns() {
 if (rget().on) { ctlNote = "Stop the runner before deleting pending races."; return; }
 if (runQueueBusy) { ctlNote = "An upload or connection check is in progress. Wait for it to finish before deleting."; return; }
 var q = readRunQueue();
 if (!q.length) { ctlNote = "There are no pending races to delete."; return; }
 var ids = q.map(function (j) { return String(j.id || "Unknown race") + " (" + String(j.state || "unknown") + ")"; });
 var message = "Delete " + q.length + " pending race result(s) from this browser?\n\n" + ids.join("\n") +
 "\n\nThis cannot be undone. Some may already be partly uploaded or awaiting confirmation. Rows already in the spreadsheet will not be deleted. A paused test may need Retry unfinished.";
 if (!confirm(message)) { ctlNote = "Pending races were kept."; return; }
 if (rget().on || runQueueBusy || JSON.stringify(readRunQueue()) !== JSON.stringify(q)) { ctlNote = "The queue or runner changed; no pending races were deleted. Try again."; return; }
 if (!writeRunQueue([])) { ctlNote = "Could not delete the pending races from local storage."; return; }
 appStatus = "Pending uploads deleted locally"; runStatus = "";
 ctlNote = "Deleted " + q.length + " pending race result(s) from this browser. Spreadsheet rows were not changed.";
 }
  function retryQueuedRun() {
    var q = readRunQueue(); if (!q.length) { ctlNote = "No pending race results."; return; }
    var parked = q.filter(function (j) { return j.state === "uncertain" || j.state === "review" || j.state === "waiting"; });
    if (!parked.length) { ctlNote = q[0].state === "needs-data" ? "This race needs recovery; use Save pending backup." : "Nothing is waiting for a retry."; return; }
    if (parked.some(function (j) { return (j.state === "uncertain" || j.state === "review") && !j.safeProtocol; }) && !confirm("The sheet may already contain this race. Check its Race ID before retrying; the older receiver cannot guarantee a retry will avoid a duplicate. Retry now?")) return;
    var saved = true; parked.forEach(function (job) { saved = queueUpdate(job.id, function (x) { x.state = "queued"; x.reason = ""; x.retryAt = 0; x.safeProtocol = null; x.autoTries = 0; x.busyTries = 0; x.busy = false; }) && saved; });
    if (!saved) { ctlNote = "Could not update the local queue."; return; }
    ctlNote = parked.length > 1 ? "Retrying " + parked.length + " pending results." : "Retrying the pending result."; drainRunQueue();
  }
  function savePendingBackup() {
    var q = readRunQueue(), job = q.filter(function (x) { return x.backup; })[0];
    if (!job) { ctlNote = "No pending backup is available."; return; }
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([job.backup], { type: "application/json" })); a.download = "pll-pending-" + job.id + ".json";
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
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
  function post(url, obj, ok, fail, timeout, strictOnce) {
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
        onerror: function () { if (strictOnce) bad("connection lost; the sheet may have received the request"); else viaFetch("the userscript manager refused or lost the request (allow script.google.com and script.googleusercontent.com when it asks)"); },
        ontimeout: function () { bad("timed out"); } });
    } catch (e) { if (strictOnce) bad("could not start the request"); else viaFetch("request error: " + e); }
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
    return race.recordedAt.replace(/[^0-9A-Za-z]/g, "").slice(0, 19) + "-" + String((race.hello || {}).room || "race").replace(/[^0-9A-Za-z]/g, "").slice(0, 15) + "-" + String((race.hello || {}).myIdx ?? "unknown") + (race.recordingId ? "-" + String(race.recordingId).replace(/[^0-9A-Za-z]/g, "").slice(0, 10) : "") + (race.finish || race.endedBy ? "" : "-partial");   // a mid-race send never blocks the finished one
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
 var runnerStatus = "off", runnerBusy = false, automationStatus = "";
  function rget() { try { return JSON.parse(GM_getValue("pll_runner", "{}")) || {}; } catch (_) { return {}; } }
  function rput(o) { GM_setValue("pll_runner", JSON.stringify(o)); }
  // This compact local index is written only after the spreadsheet accepts the run.
  function rememberConfirmedRace(race, id, runs) {
    try {
      var h = race && race.hello || {}, racers = h.racers || [], me = Number.isInteger(h.myIdx) ? racers[h.myIdx] || {} : {};
      var name = me.handle || me.name || me.driver || me.displayName || me.username;
      var run = runs && (runs.filter(function (x) { return name && x.driver === String(name); })[0] || runs[0]);
      var raw = run && JSON.parse(run.raw || "{}");
      if (!run || !raw) return;
      var entry = { id: id, at: Date.now(), track: run.track || "Unknown", laps: raw.laps == null ? null : raw.laps,
        weather: run.weather || "Unknown", weatherChanged: !!raw.weatherChanged, opponents: Array.isArray(raw.opponents) ? raw.opponents.slice(0, 40) : Object.keys(raw.others || {}),
 position: raw.result && raw.result.Pos != null ? raw.result.Pos : null, setup: raw.setup || {}, comparison: raw.testContext || null,
 dnf: raw.result && Object.prototype.hasOwnProperty.call(raw.result, "DNF") ? /^yes/i.test(String(raw.result.DNF)) : null,
 dnfReview: raw.dnfReview || null, performance: raw.performance || null, setupKey: run.key || "", insight: run.insight || null };
 if (entry.insight && entry.insight.geometry) {
 try { var mapKey = "pll_track_shape_v1_" + encodeURIComponent(entry.track); GM_setValue(mapKey, entry.insight.geometry); entry.insight.geometry = null; entry.insight.mapKey = mapKey; } catch (_) { entry.insight.geometry = null; }
 }
      var recent = GM_getValue("pll_recent_test_runs_v1", []);
      if (!Array.isArray(recent)) recent = [];
 if (!recent.some(function (x) { return x.id === id; })) { recent.unshift(entry); GM_setValue("pll_recent_test_runs_v1", recent.slice(0, 300)); }
      var state = rget();
      if (!state.compare || state.stage !== "racing" || !state.item || state.prev === id || state.pendingConfirmed === id || (state.lastSaved && state.lastSaved.id === id)) return;
 if (compareActual(state.plan, race.hello && race.hello.youStats, race.hello && race.hello.laps)) return;
      var actualTrack = race.hello && (race.hello.track && (race.hello.track.name || race.hello.track.slug) || race.hello.trackSlug);
      if (!sameTrack(actualTrack, state.compare.map || RUNNER_MAP)) return;
      var actualLaps = Number(race.hello && race.hello.laps);
      var wantLaps = expectedLaps(state);
      if (!Number.isInteger(actualLaps) || actualLaps < 1 || actualLaps > 50 || (wantLaps && wantLaps !== actualLaps)) return;
      state.compare.actualLaps = actualLaps;
      state.pendingConfirmed = id; state.lastSaved = entry;
      var seconds = (Date.now() - state.raceStartedAt) / 1000;
      if (Number.isFinite(seconds) && seconds > 0 && seconds < 1800) { state.durations = (state.durations || []).concat([seconds]).slice(-5); }
      rput(state);
    } catch (_) { /* A local display failure must not affect the sheet upload. */ }
  }
  function recentTests() { try { var a = GM_getValue("pll_recent_test_runs_v1", []); return Array.isArray(a) ? a : []; } catch (_) { return []; } }
 function comparisonGroups(entries) {
 var groups = {};
 entries.forEach(function (x) {
 var setup = x.setup || {}, fields = ["Engine","Handling","Aero","Reliability","Pace","Focus","Control","Craft","Intel","Nerve","Tire Compound","Fuel Laps","Tire","Fuel","Mechanic","Composure","Car type","Strategy","Pace mode","Defend"];
 var key = JSON.stringify([x.track, x.laps, x.weather, !!x.weatherChanged, fields.map(function (k) { return setup[k] == null ? null : setup[k]; })]);
 var g = groups[key] || (groups[key] = { track:x.track, laps:x.laps, weather:x.weather, changed:!!x.weatherChanged, setup:setup, races:0, dnfs:0, known:0, medians:[] });
 g.races++; if (x.dnf === true || x.dnf === false) { g.known++; if (x.dnf) g.dnfs++; }
 if (x.performance && Number.isFinite(x.performance.cleanMedian)) g.medians.push(x.performance.cleanMedian);
 });
 return Object.keys(groups).map(function (k) { return groups[k]; });
 }
// Local evidence for confirmed results; unavailable inputs remain unknown.
function localRaceDetails(race, run) {
 var h = race.hello || {}, idx = h.myIdx, snaps = race.snapshots || [], tr = h.track || {}, len = Number(tr.length), rate = Number(h.tickRate) || 30;
 var raw; try { raw = JSON.parse(run.raw || '{}'); } catch (_) { raw = {}; }
 function values(k) { return snaps.map(function(s) { var v = s && s[k]; return Array.isArray(v) && Number.isInteger(idx) && Number.isFinite(v[idx]) ? v[idx] : null; }).filter(function(v) { return v !== null; }); }
 var wear = values('wear'), fuel = values('fuel'), flags = [], incidents = {}, points = [];
 if (raw.weatherChanged) flags.push('Weather changed');
 if (raw.result && /^yes/i.test(String(raw.result.DNF || ''))) flags.push('DNF');
 if (!(raw.performance && Number.isFinite(raw.performance.cleanMedian))) flags.push('Clean lap times unavailable');
 if (!wear.length) flags.push('Tyre wear unavailable');
 if (!fuel.length) flags.push('Fuel telemetry unavailable');
 if (raw.recordQuality && raw.recordQuality.setup === 'incomplete') flags.push('Setup incomplete');
 var ticks=snaps.map(function(s){return s&&s.tick;}).filter(Number.isFinite).sort(function(a,b){return a-b;});
 if (!ticks.length) flags.push('Race position telemetry unavailable');
 else if (ticks.some(function(t,i){return i>0 && t-ticks[i-1]>rate*2;})) flags.push('Telemetry gap over 2 seconds');
 var mine = (race.events || []).filter(function(e) { return e && (e.racerIdx === idx || e.racerIdx2 === idx); });
 mine.forEach(function(e) { var type = String(e.type || '').toLowerCase(); if (['contact','mistake','tyresdead'].indexOf(type) >= 0) incidents[type] = (incidents[type] || 0) + 1; });
 Object.keys(incidents).forEach(function(k) { flags.push(incidents[k] + ' ' + (k === 'tyresdead' ? 'tyres-dead event(s)' : k + ' event(s)')); });
 mine.filter(function(e) { return e.racerIdx === idx && String(e.type || '').toLowerCase() === 'nitro' && Number.isFinite(e.t); }).forEach(function(e) {
 var target=e.t*rate, best=null, diff=Infinity;
 snaps.forEach(function(s) { if (!s || !Number.isFinite(s.tick) || !Array.isArray(s.s) || !Number.isFinite(s.s[idx])) return; var d=Math.abs(s.tick-target); if(d<diff){diff=d;best=s;} });
 if(best && diff<=rate*2 && len>0) { var dist=best.s[idx]; points.push({lap:Math.floor(Math.max(0,dist)/len)+1, pct:((dist%len)+len)%len/len*100}); }
 });
 var geometry=null, pp=tr.points, ss=tr.s;
 if (len>0 && Array.isArray(pp) && Array.isArray(ss) && pp.length===ss.length && pp.length>=20) {
 var stride=Math.max(1,Math.ceil(pp.length/160)), start=Number.isFinite(h.startS) ? h.startS : ss[Number.isInteger(tr.startIdx)?tr.startIdx:0], p=[];
 for(var j=0;j<pp.length;j+=stride){ if(pp[j] && Number.isFinite(pp[j].x) && Number.isFinite(pp[j].y) && Number.isFinite(ss[j])) p.push([+pp[j].x.toFixed(2),+pp[j].y.toFixed(2),+ss[j].toFixed(2)]); }
 if(p.length>=20 && Number.isFinite(start)) geometry={points:p, length:len, start:start};
 }
 return {flags:flags, incidents:incidents, wearEnd:wear.length?wear[wear.length-1]:null, fuelUsed:raw.fuel && Number.isFinite(raw.fuel.used) && fuel.length?raw.fuel.used:null,
 durationSeconds:ticks.length>1 && ticks[ticks.length-1]>ticks[0] ? (ticks[ticks.length-1]-ticks[0])/rate : null, nitroPoints:points, nitroEvents:mine.filter(function(e){return e.racerIdx===idx && String(e.type||'').toLowerCase()==='nitro';}).length, nitroPlan:raw.testContext && raw.testContext.nitro || '', geometry:geometry};
}
function insightMedian(xs) { var a=xs.filter(Number.isFinite).slice().sort(function(a,b){return a-b;}), n=a.length; return n ? n%2 ? a[(n-1)/2] : (a[n/2-1]+a[n/2])/2 : null; }
var INSIGHT_FIELDS = ['Engine','Handling','Aero','Reliability','Pace','Focus','Control','Craft','Intel','Nerve','Tire Compound','Fuel Laps','Tire','Fuel','Mechanic','Composure','Car type','Strategy','Pace mode','Defend'];
function insightKey(x) { var s=x.setup||{}, c=x.comparison||{}; return JSON.stringify([x.track||'',x.laps==null?null:x.laps,x.weather||'Unknown',!!x.weatherChanged,INSIGHT_FIELDS.map(function(k){return s[k]==null?'':s[k];}),c.pit||'',c.nitro||'']); }
function insightGroups(entries) {
 var map={}; entries.forEach(function(x) { var key=insightKey(x), g=map[key] || (map[key]={key:key,track:x.track,laps:x.laps,weather:x.weather||'Unknown',changed:!!x.weatherChanged,setup:x.setup||{},pit:(x.comparison||{}).pit||'',nitro:(x.comparison||{}).nitro||'',entries:[],times:[],positions:[],wear:[],fuel:[],dnfs:0,known:0});
 g.entries.push(x); if(x.dnf===true || x.dnf===false){g.known++;if(x.dnf)g.dnfs++;} if(x.dnf===false && x.performance && Number.isFinite(x.performance.cleanMedian))g.times.push(x.performance.cleanMedian);
 if(Number.isFinite(x.position))g.positions.push(x.position); var d=x.insight||{}; if(Number.isFinite(d.wearEnd))g.wear.push(d.wearEnd); if(Number.isFinite(d.fuelUsed))g.fuel.push(d.fuelUsed);
 }); return Object.keys(map).map(function(k){var g=map[k];g.median=insightMedian(g.times);return g;}).sort(function(a,b){return (a.median===null?Infinity:a.median)-(b.median===null?Infinity:b.median);});
}
function insightLabel(g) { var s=g.setup||{}, v=function(k){return s[k]==null || s[k]===''?'?':s[k];};return 'Car '+['Engine','Handling','Aero','Reliability'].map(v).join('/')+' · Driver '+['Pace','Focus','Control','Craft','Intel','Nerve'].map(v).join('/')+' · Crew '+['Tire','Fuel','Mechanic','Composure'].map(v).join('/')+' · '+v('Tire Compound')+' · '+v('Car type')+' · '+v('Strategy')+'/'+v('Pace mode')+'/'+v('Defend')+(g.nitro?' · Nitro '+g.nitro:'')+(g.pit?' · Pit '+g.pit:''); }
function insightSuggestions(groups) {
 var out=[], fields=['Engine','Handling','Aero','Reliability','Pace','Focus','Control','Craft','Intel','Nerve','Tire','Fuel','Mechanic','Composure'];
 groups.forEach(function(a,i){ groups.slice(i+1).forEach(function(b){
 if(!a.track||!Number.isFinite(Number(a.laps))||!a.weather||String(a.weather).toLowerCase()==='unknown'||a.times.length<3||b.times.length<3||a.median===null||b.median===null||a.track!==b.track||a.laps!==b.laps||a.weather!==b.weather||a.changed!==b.changed||a.pit!==b.pit||a.nitro!==b.nitro)return;
 var diff=INSIGHT_FIELDS.filter(function(k){return String((a.setup||{})[k]??'')!==String((b.setup||{})[k]??'');});
 if(diff.length!==2||diff.some(function(k){return fields.indexOf(k)<0 || !Number.isFinite(Number(a.setup[k])) || !Number.isFinite(Number(b.setup[k]));}))return;
 var d0=Number(a.setup[diff[0]])-Number(b.setup[diff[0]]), d1=Number(a.setup[diff[1]])-Number(b.setup[diff[1]]); if(!d0 || d0!==-d1)return;
 var w=a.median<=b.median?a:b, l=w===a?b:a, inc=Number(w.setup[diff[0]])>Number(l.setup[diff[0]])?diff[0]:diff[1], dec=inc===diff[0]?diff[1]:diff[0];
 var sample=w.entries.filter(function(e){return typeof e.setupKey==='string' && e.setupKey.split('|').length>=16;})[0]; if(!sample)return;
 var keys=sample.setupKey.split('|'), wi=INSIGHT_FIELDS.indexOf(inc), di=INSIGHT_FIELDS.indexOf(dec), nv=Number(keys[wi])+1, dv=Number(keys[di])-1;
 if(!Number.isInteger(nv)||!Number.isInteger(dv)||nv>10||dv<1)return; keys[wi]=String(nv);keys[di]=String(dv);
 out.push({winner:w,loser:l,inc:inc,dec:dec,key:keys.join('|'),delta:Math.abs(a.median-b.median)});
 }); }); return out.sort(function(a,b){return b.delta-a.delta;});
}

  function comparisonProgress(r) {
    if (!r || !r.compare) return "";
 var total = r.compare.total, completed = doneCount(r);
 if (campaignFinished(r)) return completed + "/" + total + " qualifying races saved · complete";
 var idx = Number.isInteger(r.compare.cur) && r.compare.cur >= 0 ? r.compare.cur : Math.floor(completed / r.compare.repeats);
 var many = r.compare.items ? r.compare.items.length : r.compare.offsets.length, cur = r.compare.items && r.compare.items[idx];
 var repeat = r.compare.done ? Math.min(r.compare.repeats, (r.compare.done[idx] || 0) + 1) : completed % r.compare.repeats + 1;
 var text = (r.compare.kind && r.compare.kind !== "engine" ? r.compare.kind + ": " : "") + "Setup " + (idx + 1) + "/" + many + (cur && cur.tag ? " (" + cur.tag + ")" : "") + " · race " + repeat + "/" + r.compare.repeats + " · " + completed + "/" + total + " qualifying results saved";
    if (r.durations && r.durations.length) {
      var mean = r.durations.reduce(function (a, n) { return a + n; }, 0) / r.durations.length;
 text += " · ~" + Math.max(1, Math.round(mean * (total - completed) / 60)) + " min remaining (weather may take longer)";
    }
    return text;
  }
  function runnerResume(retryUnfinished) {
    var r = rget();
    if (r.on) { ctlNote = "The runner is already active."; return; }
 if (!r.compare || !r.paused || r.dry || campaignFinished(r)) { ctlNote = "No paused comparison to resume."; return; }
    if (!runnerAvailable()) { ctlNote = "Configure the sheet and map before resuming."; return; }
    var screen = RUN.state(), room = RUN.roomOf(location.search);
    if (rec && !done) { ctlNote = "Finish the current race before resuming."; return; }
    if (screen === "lobby" && r.room && room && room !== r.room) { ctlNote = "A different room is open. Return to Ranked or the original room."; return; }
    if (screen === "other" && !(rec && done)) { ctlNote = "Race status is unclear. Open the Ranked screen before resuming."; return; }
    if ((r.compare.map && r.compare.map !== RUNNER_MAP) || (r.compare.points && r.compare.points !== RUNNER_POINTS) ||
        (r.compare.changes !== undefined && r.compare.changes !== RUNNER_CHANGES) || (r.compare.chassis !== undefined && r.compare.chassis !== RUNNER_CHASSIS) ||
        (r.compare.seats !== undefined && r.compare.seats !== RUNNER_SEATS) || (r.compare.bots !== undefined && r.compare.bots !== RUNNER_BOTS)) {
      ctlNote = "Settings changed since the comparison started. Restore its map, points, chassis, seats, bots and race changes, or start a new comparison."; return;
    }
    if ((r.compare.kind || "engine") !== CAMPAIGN) { ctlNote = "The campaign setting changed since this one started (" + (r.compare.kind || "engine") + "). Restore it or start a new campaign."; return; }
 ensureComparisonDone(r);
    if (r.stage === "racing") {
 if (r.pendingConfirmed) {
 if (!r.lastSaved || r.lastSaved.id !== r.pendingConfirmed) { ctlNote = "The confirmed race details are unavailable. Check the sheet before retrying."; return; }
 var recordedWeather = r.lastSaved.comparison && r.lastSaved.comparison.weather || "";
 markCampaignResult(r, r.lastSaved, r.pendingConfirmed, { on: !!recordedWeather, state: recordedWeather, wetStart: false });
 r.count = (r.count || 0) + 1; r.pendingConfirmed = null;
 }
      else if (!retryUnfinished) { ctlNote = "The last race was not confirmed. Check the sheet; use Retry unfinished to repeat that race."; return; }
    }
 if (campaignFinished(r)) { r.on = false; r.paused = false; r.stage = "idle"; rput(r); runnerStatus = "comparison complete: " + doneCount(r) + " qualifying races saved"; ctlNote = ""; return; }
    r.on = true; r.paused = false; r.stage = "idle"; r.back = screen === "other" && !!r.room; r.backStarted = Date.now(); r.closing = false; r.item = null; r.plan = null;
    if (screen === "live") r.room = "";
    r.t = Date.now(); r.runId = Date.now() + "-" + Math.random().toString(36).slice(2); rput(r);
    runnerStatus = retryUnfinished ? "retrying the unconfirmed race" : "resuming comparison"; ctlNote = "";
  }
  function runnerWho() {   // the name a runner claims tests under: the label from Settings plus a short id that belongs to this browser, so two runners with the same label never share claims
    var id = GM_getValue("pll_run_id", "");
    if (!id) { id = Math.random().toString(36).slice(2, 6); GM_setValue("pll_run_id", id); }
    return String(cfg().label || "runner").replace(/[^A-Za-z0-9 _.\-]/g, "").slice(0, 24) + "-" + id;
  }
  function releaseClaim(r) {   // a test the runner claimed but did not finish goes back to the queue at once, not after the sheet's 25-minute timeout
    if (!r || !r.item || r.dry || r.compare || !appConfigured()) return;
    var c = cfg();
    try { post(c.url, { key: c.key, action: "release", map: RUNNER_MAP, who: runnerWho() }, function () {}, function () {}, 20000); } catch (_) {}
  }
 function ensureComparisonDone(r) {
 if (!r || !r.compare || r.compare.done || !r.compare.items) return;
 r.compare.done = {}; r.compare.items.forEach(function (_, i) { r.compare.done[i] = Math.max(0, Math.min(r.compare.repeats, (r.count || 0) - i * r.compare.repeats)); });
 }
 function doneCount(r) {
 var c = r && r.compare, d = c && c.done, n = 0;
 if (!d) return c ? Math.min(Number(c.total) || 0, Number(r.count) || 0) : 0;
 Object.keys(d).forEach(function (k) { n += Number(d[k]) || 0; }); return n;
 }
  function campaignFinished(r) { return !!(r && r.compare && r.compare.items && doneCount(r) >= r.compare.total); }
 function markCampaignResult(r, entry, id, weather) {
 if (!r || !r.compare || !r.item || r.skipCount || !id) return false;
 ensureComparisonDone(r);
 var c = r.compare, it = r.item;
 c.countedIds = c.countedIds || [];
 if (c.countedIds.indexOf(id) >= 0) return false;
 c.countedIds.push(id);
 if (it.filler) { c.fills = (c.fills || 0) + 1; return false; }
 if (it.request || !Number.isInteger(it.idx) || it.idx < 0 || !c.items || !c.items[it.idx]) return false;
 if (it.wx && !RUN.wxMatches(it.wx, weather)) { c.missed = (c.missed || 0) + 1; return false; }
 if ((c.done[it.idx] || 0) >= c.repeats) return false;
 c.done[it.idx] = Math.min(c.repeats, (c.done[it.idx] || 0) + 1);
 if (entry && entry.id === id && entry.comparison && entry.comparison.sessionId === c.sessionId && c.sessionId) {
 try {
 var key = "pll_comparison_records_" + c.sessionId, saved = GM_getValue(key, []);
 if (!Array.isArray(saved)) saved = [];
 if (!saved.some(function (x) { return x.id === id; })) { saved.push(entry); GM_setValue(key, saved); }
 if (campaignFinished(r)) GM_setValue("pll_last_comparison_report_v1", { sessionId: c.sessionId, total: c.total, at: Date.now(), kind: c.kind || "engine", setups: (c.items || []).map(function (x) { return { tag: x.tag, laps: x.laps }; }) });
 } catch (_) { /* Local report storage must not block the runner. */ }
 }
 return true;
 }
  function rstop(why) {   // stop the runner; a room it is in stays open (Start new or Resume carries on from it)
    var r = rget(); releaseClaim(r); r.on = false; r.lastReason = String(why || "stopped");
    if (r.compare && !r.dry && !campaignFinished(r)) r.paused = true;
    else { r.paused = false; r.item = null; }
    rput(r); runnerStatus = "stopped: " + why;
    // Leave the current room open, including when a run stops or completes.
  }
  // ---- Recovery. A problem the runner can usually get past is worked around, not turned into a stop. Each kind of problem has its own count of workarounds in a row
  // (a saved race starts the counts again); only when the same problem keeps coming does the runner stop, and then it says what kept happening.
  var RUNNER_SOFT_MAX = 4, RUNNER_STALL_MS = 120000;
  function rsoft(r, kind, why, max) {   // one workaround, noted in the runner's log; false means the limit for this kind is reached and the runner has stopped with the reason
    r.fails = r.fails || {}; var n = r.fails[kind] = (r.fails[kind] || 0) + 1, lim = max || RUNNER_SOFT_MAX;
    r.log = (r.log || []).concat([{ at: Date.now(), kind: kind, n: n, why: String(why).slice(0, 220) }]).slice(-30);
    if (n > lim) { rput(r); rstop(String(why) + " (worked around " + lim + " times in a row and it keeps happening)"); return false; }
    r.recovered = (r.recovered || 0) + 1;
    r.holdUntil = Date.now() + Math.min(300000, 8000 * Math.pow(2, n - 1)); r.holdRace = kind === "exception";   // 8 s, 16 s, 32 s... so a busy sheet or a slow page gets time
    rput(r); return true;
  }
  function rabandon(r, reload) {   // forget the race in hand and begin the cycle again from the Ranked screen; the test goes back to the queue (reload: also load a fresh page, "hard": even from the Ranked screen)
    releaseClaim(r);
    r.stage = "idle"; r.item = null; r.plan = null; r.resends = 0; r.back = false; r.room = ""; r.roomLaps = 0; r.closing = false; r.skipCount = null; r.nextAsk = 0; r.returnAfter = 0; r.t = Date.now();
    if (reload) r.autoNavUntil = Date.now() + 20000;
    rput(r);
    if (reload && (reload === "hard" || !/\/live\/?$/.test(location.pathname) || /[?&]room=/.test(location.search))) location.href = "/live";
  }
  function otherRoom(r) {   // a room that is not the runner's own: leave it and carry on from the Ranked screen (twice at most, then the runner stops and says so)
    if (!rsoft(r, "room", "a different room is open; the comparison was paused", 2)) return;
    var lv = RUN.findBtn(/leave the room/i); r.back = false; r.room = ""; r.roomLaps = 0; r.stage = "idle"; r.item = null; r.t = Date.now(); rput(r);
    runnerStatus = "a different room is open: leaving it"; if (lv) lv.click();
  }
  function stageFail(r, kind, why, max, how) {   // a stage that did not work (a form that did not open, a lobby that did not match): start the cycle again
    if (!rsoft(r, kind, why, max)) return false;
    runnerStatus = "worked around: " + why + "; starting this test again"; rabandon(r, how === undefined ? "hard" : how); return true;
  }
  function runnerAvailable() { return DIRECT_RUNS && !!RUNNER_MAP && appConfigured(); }
  function parseCompareOffsets(text) {
    var parts = String(text || "").split(","), out = [];
    if (!parts.length || parts.length > 19) return null;
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i].trim();
      if (!/^[+-]?\d+$/.test(p)) return null;
      var n = Number(p);
      if (!Number.isInteger(n) || Math.abs(n) > 9 || out.indexOf(n) >= 0) return null;
      out.push(n);
    }
    return out;
  }
  function comparisonKeys(baseKey, offsets) {
    var base = RUN.parseKey(baseKey);
    if (!base) return { error: "The baseline setup key is invalid." };
    var parts = String(baseKey).split("|"), keys = [];
    for (var i = 0; i < offsets.length; i++) {
      var engine = base.stats.car[0] + offsets[i], handling = base.stats.car[1] - offsets[i];
      if (engine < 1 || engine > 10 || handling < 1 || handling > 10)
        return { error: "Engine change " + offsets[i] + " would set engine to " + engine + " and handling to " + handling + "; both must be 1–10. Adjust the baseline or changes." };
      var k = parts.slice(); k[0] = String(engine); k[1] = String(handling);
      keys.push(k.join("|"));
    }
    return { keys: keys };
  }
  // ---- test campaigns: each one is a list of {tag, key, laps, offset?}; the runner plays every item COMPARE_REPEATS times. The key is the baseline with some fields replaced (field 10 tyre, 16 chassis, 17 strategy, 18 pace mode, 19 defend).
  var AGG = ["Safe", "Balanced", "Attack"], PACE = ["Conserve", "Balanced", "Push"], DEFEND = ["Off", "On"], CHASSIS_LIST = ["formula", "v1 capsule"], COMPOUND_LIST = ["soft", "medium", "hard"];
  function parseLapList(text) {   // "4,6,8,10" -> [4, 6, 8, 10]; null unless it is 1 to 8 distinct whole numbers from 1 to 50
    var parts = String(text || "").split(","), out = [];
    if (!parts.length || parts.length > 8) return null;
    for (var i = 0; i < parts.length; i++) { var q = parts[i].trim(); if (!/^\d+$/.test(q)) return null; var n = Number(q); if (n < 1 || n > 50 || out.indexOf(n) >= 0) return null; out.push(n); }
    return out;
  }
  function keyWith(baseKey, edits) {
    var q = String(baseKey).split("|"); while (q.length < 20) q.push("");
    Object.keys(edits).forEach(function (i) { q[Number(i)] = edits[i]; });
    return q.join("|");
  }
  function itemSig(key, laps) {   // the setup an item really runs, so the same setup asked for twice (engine +0 and the tactics baseline, say) is played once
    var pk = RUN.parseKey(key), def = RUN.parseKey("1|1|1|1|1|1|1|1|1|1|hard||1|1|1|1|" + RUNNER_CHASSIS);
    if (!pk) return key + "@" + laps;
    var t = pk.tactics || {};
    return [pk.stats.car.join(","), pk.stats.driver.join(","), pk.stats.crew.join(","), pk.comp, pk.fuel === null ? "" : pk.fuel, pk.chassis || (def && def.chassis) || "formula", t.aggression || "balanced", t.pace || "neutral", t.defend === true ? "on" : "off", laps,
 pk.pit ? [pk.pit.mode, pk.pit.limit, pk.pit.compound, pk.pit.lap, pk.pit.wx ? "w" : "", pk.pit.explicit ? "explicit" : "estimated"].join(",") : "", pk.nitro ? [pk.nitro.mode, pk.nitro.pct == null ? "" : pk.nitro.pct].join(",") : ""].join("|");
  }
  var DRIVER_STATS = ["pace", "focus", "control", "racecraft", "intellect", "nerve"], CREW_STATS = ["tyre gun", "fuel rig", "mechanics", "calm"];
  var PIT_PLANS = ["off", "auto:70:auto", "auto:80:auto", "auto:90:auto", "auto:85:soft", "auto:85:medium", "auto:85:hard", "lap:2:hard", "lap:3:medium"], NITRO_PLANS = ["off", "longest", "second", "third", "all", "late"];
  var RAIN_TESTS = [["rain tyre medium", { 10: "medium" }], ["rain tyre hard", { 10: "hard" }], ["rain tyre inter", { 10: "inter" }], ["rain tyre wet", { 10: "wet" }], ["rain follow from hard", { 10: "hard", 20: "follow" }], ["rain follow from inter", { 10: "inter", 20: "follow" }]];
  function shifts(vals, names, first, noun) {   // move 3 points from one stat to another (each stays 1 to 10), then an even spread: the setups that experiment with a stat group. -> [[tag, edits]]
    var out = [], n = vals.length, total = vals.reduce(function (a, b) { return a + b; }, 0), d, r, v, ed;
    for (d = 0; d < n; d++) if (vals[d] >= 4) for (r = 0; r < n; r++) if (r !== d && vals[r] <= 7) {
      v = vals.slice(); v[d] -= 3; v[r] += 3; ed = {}; v.forEach(function (x, i) { ed[first + i] = String(x); });
      out.push([noun + " +3 " + names[r] + " (-3 " + names[d] + ")", ed]);
    }
    var even = Math.floor(total / n), extra = total - even * n; v = vals.map(function (_, i) { return even + (i < extra ? 1 : 0); });
    if (even >= 1 && v.every(function (x) { return x <= 10; }) && v.join() !== vals.join()) { ed = {}; v.forEach(function (x, i) { ed[first + i] = String(x); }); out.push([noun + " even spread", ed]); }
    return out.slice(0, 14);
  }
  function campaignItems(kind, baseKey, baseLaps, opts) {
    opts = opts || {};
    var items = [], lens = opts.laps && opts.laps.length ? opts.laps : [baseLaps], add = function (tag, edits, laps, extra) { var it = { tag: tag, key: keyWith(baseKey, edits), laps: laps || baseLaps }; if (extra) Object.keys(extra).forEach(function (k) { it[k] = extra[k]; }); items.push(it); };
    if (!RUN.parseKey(baseKey)) return { error: "The baseline setup key is invalid." };
    if (kind === "engine" || kind === "all" || kind === "full") {
      var ck = comparisonKeys(baseKey, opts.offsets || [0]);
      if (ck.error) return { error: ck.error };
      ck.keys.forEach(function (k, i) { var o = (opts.offsets || [0])[i]; items.push({ tag: "engine " + (o > 0 ? "+" : "") + o, key: k, laps: baseLaps, offset: o }); });
    }
    if (kind === "modes") AGG.forEach(function (a) { PACE.forEach(function (m) { DEFEND.forEach(function (d) { add(a.toLowerCase() + "/" + m.toLowerCase() + "/defend " + d.toLowerCase(), { 17: a, 18: m, 19: d }); }); }); });
    if (kind === "tactics" || kind === "all" || kind === "full") {   // one input at a time around Balanced / Balanced / Off
      add("tactics baseline", { 17: "Balanced", 18: "Balanced", 19: "Off" });
      AGG.forEach(function (a) { if (a !== "Balanced") add("strategy " + a.toLowerCase(), { 17: a, 18: "Balanced", 19: "Off" }); });
      PACE.forEach(function (m) { if (m !== "Balanced") add("pace " + m.toLowerCase(), { 17: "Balanced", 18: m, 19: "Off" }); });
      add("defend on", { 17: "Balanced", 18: "Balanced", 19: "On" });
    }
    if (kind === "chassis" || kind === "all" || kind === "full") CHASSIS_LIST.forEach(function (c) { add("chassis " + c, { 16: c }); });
    var baseFuel = Number(String(baseKey).split("|")[11]);
    if (kind === "tyres" || kind === "all" || kind === "full") lens.forEach(function (L) { COMPOUND_LIST.forEach(function (c) { var ed = { 10: c }; if (L !== baseLaps && Number.isFinite(baseFuel) && baseFuel > 0 && baseFuel < L) ed[11] = ""; add("tyre " + c + " @" + L, ed, L); }); });   // a longer race than the baseline's fuel setting: leave the fuel at the game's own default so the tyre test is not also a fuel stop test
    var bk = RUN.parseKey(baseKey);
 if (bk.crewSpecified === false && (kind === "crew" || kind === "full")) return { error: "Crew and full campaigns need an explicit pit crew setup." };
    if (kind === "driver" || kind === "full") shifts(bk.stats.driver, DRIVER_STATS, 4, "driver").forEach(function (x) { add(x[0], x[1]); });
    if (kind === "crew" || kind === "full") shifts(bk.stats.crew, CREW_STATS, 12, "crew").forEach(function (x) { add(x[0], x[1]); });
    if (kind === "pit" || kind === "full") {   // stops at the base length and at the longest length asked for (a stop pays on a longer race)
      var longest = Math.max.apply(null, lens), pl = longest > baseLaps ? [baseLaps, longest] : [baseLaps];
      pl.forEach(function (L) { PIT_PLANS.forEach(function (pp) { var ed = { 20: pp }; if (L !== baseLaps && Number.isFinite(baseFuel) && baseFuel > 0 && baseFuel < L) ed[11] = ""; add("pit " + pp + " @" + L, ed, L); }); });
    }
    if (kind === "nitro" || kind === "full") NITRO_PLANS.forEach(function (np) { add("nitro " + np, { 21: np }); });
    if (kind === "wet") add("dry baseline", {});   // the test that runs while the rain tests wait for rain (the weather alone never stops the runner)
    if (kind === "wet" || kind === "full") RAIN_TESTS.forEach(function (x) { add(x[0], x[1], baseLaps, { wx: "rain" }); });   // these wait for rain: the runner looks at the lobby's forecast before every race
    var seen = {}, out = [];
    items.forEach(function (it, n) { var sg = itemSig(it.key, it.laps) + (it.wx ? "|" + it.wx : "");   /* a rain test is not the same test as the dry one with the same setup */ if (seen[sg]) return; seen[sg] = 1; it.n = n; out.push(it); });
    out.sort(function (a, b) { var la = a.laps === baseLaps ? -1 : a.laps, lb = b.laps === baseLaps ? -1 : b.laps; return la !== lb ? la - lb : a.n - b.n; });   // one race length after the other (a room is made for one length): the base length first, then the others from short to long
    out.forEach(function (it) { delete it.n; });
    return { items: out };
  }
  // Which campaign test to run next. items: [{tag, key, laps, wx?}]; done: {index: races counted}; fc: the lobby's forecast (null = not looked at yet); roomLaps: the lap count of the room the runner is in (0 = no room yet); cur: the test it is repeating; fills: filler races so far.
  // -> {index} | {index, filler: true} | {none: "done"} | {none: why}. A test that needs rain only runs when the forecast shows rain and the room's lap count fits; with every ordinary test finished and only rain tests left, an ordinary one is repeated instead of waiting.
  function pickItem(items, done, repeats, fc, roomLaps, cur, fills, fillMax) {
    done = done || {};
    var left = function (i) { return repeats - (done[i] || 0) > 0; }, gated = function (i) { return !!items[i].wx; };
    var ok = function (i) { return !gated(i) || (!!fc && RUN.wxMatches(items[i].wx, fc) && (!roomLaps || items[i].laps === roomLaps)); };
    var idxs = items.map(function (_, i) { return i; }).filter(left), rank = function (i) { return roomLaps && items[i].laps === roomLaps ? 0 : 1; };
    if (!idxs.length) return { none: "done" };
    var wet = !!fc && (fc.state === "rain" || fc.state === "heavy");
    if (wet) { var g = idxs.filter(function (i) { return gated(i) && ok(i); }); if (g.length) return { index: g.indexOf(cur) >= 0 ? cur : g[0] }; }
    if (cur !== undefined && cur !== null && left(cur) && ok(cur)) return { index: cur };
    var plain = idxs.filter(function (i) { return !gated(i); }).sort(function (a, b) { return rank(a) - rank(b) || a - b; });
    if (plain.length) return { index: plain[0] };
    var all = items.map(function (_, i) { return i; }).filter(function (i) { return !gated(i); }).sort(function (a, b) { return (done[a] || 0) - (done[b] || 0) || rank(a) - rank(b) || a - b; });
    return all.length ? { index: all[0], filler: true } : { none: "every test left needs rain" };
  }
  function raceForecast(rec, idx) {   // the weather a recorded race really had, in the forecast's own words: {on, state: dry|rain|heavy|""}
    var states = {}, on = !!(rec && rec.hello && rec.hello.v7 && rec.hello.v7.weather);
    ((rec && rec.snapshots) || []).forEach(function (sn) { var w = RUN.wxClass(RK.wxState((sn || {}).wx)); if (w) states[w] = 1; });
    return { on: on || Object.keys(states).length > 0, state: states.heavy ? "heavy" : states.rain ? "rain" : states.dry ? "dry" : "", wetStart: false };
  }
  function expectedLaps(r) {   // the race length a campaign race must have: the item's own for campaigns that vary it; for the engine comparison the length of its first race
    var c = (r && r.compare) || {};
    if (r && r.item && r.item.request && r.item.laps) return r.item.laps;
    if (c.kind && c.kind !== "engine" && r.item && r.item.laps) return r.item.laps;
    return c.actualLaps || c.createdLaps || 0;
  }
  function sameTrack(actual, expected) {
    function norm(x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s*[·].*$/, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
    return !!norm(actual) && !!norm(expected) && norm(actual) === norm(expected);
  }
 function compareActual(plan, you, laps) {
 var skipCrew = plan && plan.crewSpecified === false && (Number(laps) === 4 || !!plan.noPitLane);
 if (plan && plan.crewSpecified === false && !skipCrew) return "a pit crew setup is required for races other than four laps";
 if (!plan || !you || !you.stats || !you.driver || (!skipCrew && !you.crew)) return "the game's starting setup was unavailable";
    var actual = [you.stats.engine,you.stats.handling,you.stats.aero,you.stats.reliability,
 you.driver.pace,you.driver.focus,you.driver.control,you.driver.racecraft,you.driver.intellect,you.driver.nerve];
 if (!skipCrew) actual = actual.concat([you.crew.tyreGun,you.crew.fuelRig,you.crew.mechanics,you.crew.calm]);
 var want = plan.stats.car.concat(plan.stats.driver, skipCrew ? [] : plan.stats.crew);
    for (var i = 0; i < want.length; i++) {
      if (!Number.isFinite(actual[i]) || actual[i] !== want[i]) return "the game's starting stats did not match the planned setup";
    }
    return "";
  }
  // Navigate only as part of an explicitly started/resumed test session.
  function goToRanked(r) {
    if (rec && !done) { runnerStatus = "waiting for the active race to finish"; return false; }
    r.room = ""; r.back = false; r.stage = "idle"; r.t = Date.now(); r.autoNavUntil = Date.now() + 20000; rput(r);
    runnerStatus = "opening Ranked to create a test room";
    location.href = "/live"; return true;
  }
  function setCampaignItem(r, it, index, filler) {   // the test the next race plays: its key, a name for the Plan ID column, and which of the campaign's tests it counts toward
    var n = ((r.compare.done || {})[index] || 0) + 1;
    r.compare.cur = index; r.item = { key: it.key, tag: it.tag, idx: index, wx: it.wx || "", filler: !!filler, planId: it.tag + (filler ? ", filler (waiting for rain)" : ", run " + n + "/" + r.compare.repeats) };
  }
  function askRequest(r, fc, inRoom) {   // the sheet's Requests tab: a test somebody asked for goes before the campaign. Never fails the runner: no answer (or an older script that does not know the action) = no request
    var c = cfg(); if (!appConfigured() || r.noRequests) return Promise.resolve(null);
    return new Promise(function (res) {
      var timer = setTimeout(function () { res(null); }, 25000);
      try {
        post(c.url, { key: c.key, action: "request", map: RUNNER_MAP, who: runnerWho(), points: RUNNER_POINTS, dry: !!r.dry, roomLaps: Number(inRoom) || 0, weather: fc ? fc.state : "", wxOn: fc ? !!fc.on : null, lobby: !!fc },
          function (x) { clearTimeout(timer); if (x && x.error === "no id") { var q = rget(); q.noRequests = true; rput(q); } res(x && x.ok && x.item && x.request === true ? x : null); }, function () { clearTimeout(timer); res(null); }, 20000);
      } catch (_) { clearTimeout(timer); res(null); }
    });
  }
  async function comparisonIdle(r, st) {
    var currentRoom = RUN.roomOf(location.search), body = document.body ? document.body.innerText || "" : "";
    if (r.back) {
      if (rec && !done) { runnerStatus = "waiting for the race to finish"; return; }
      if (st === "lobby" && (!r.room || !currentRoom || currentRoom === r.room)) {
        r.room = currentRoom || r.room; r.back = false; r.backStarted = 0; r.t = Date.now(); rput(r);
      } else if (st === "lobby") { otherRoom(r); return; }
      else if (st === "other" && !/room no longer exists|race just finished/i.test(body) && Date.now() - (r.backStarted || r.t || 0) < 15000) {
        if (Date.now() - (r.tc || 0) < 3000) { runnerStatus = "waiting for the lobby"; return; }
        r.tc = Date.now(); r.autoNavUntil = Date.now() + 20000; rput(r); runnerStatus = "returning to the lobby";
        var clicked = await RUN.clickToLobby(document);
        if (!stillRunning(r)) return;
        if (clicked) return;
        r = rget();
      }
      if (r.back) {
        if (r.closing || campaignFinished(r)) { rstop(r.count + " comparison races saved"); return; }
        if (st === "live" && !currentRoom) { r.back = false; r.room = ""; r.t = Date.now(); rput(r); }
        else { goToRanked(r); return; }
      }
    }
    if (r.closing || campaignFinished(r)) { rstop(r.count + " comparison races saved"); return; }
    if (st === "lobby" && r.room && currentRoom && r.room !== currentRoom) { otherRoom(r); return; }
    if (st !== "live" && st !== "dialog" && st !== "lobby") {
      if (r.returnAfter && Date.now() < r.returnAfter) { runnerStatus = "waiting for race results"; return; }
      goToRanked(r); return;
    }
    if (!r.compare.items) {
      var baseline, baseLaps = r.compare.roomLaps || RUNNER_ROOM_LAPS;
      if (r.compare.keys && r.compare.keys.length && (r.compare.kind || "engine") === "engine") {   // a comparison saved by an older version: its keys become items
        r.compare.items = r.compare.keys.map(function (k, i) { return { tag: "engine " + (r.compare.offsets[i] > 0 ? "+" : "") + r.compare.offsets[i], key: k, laps: baseLaps, offset: r.compare.offsets[i] }; });
      } else {
        if (r.compare.source === "custom") baseline = r.compare.customKey;
        else {
          runnerStatus = "previewing the sheet's baseline setup";
          var got = await new Promise(function (resolve) { nextItem(function (x, e) { resolve(x || { err: e || "no answer" }); }, true); });
          if (!stillRunning(r)) return;
          if (got.err) { var bz1 = BUSY_WHY.test(String(got.err)); if (rsoft(r, "ask", "could not preview a baseline from the sheet: " + got.err, bz1 ? 40 : 8)) runnerStatus = bz1 ? "the sheet is busy; trying again shortly" : "the sheet did not answer; trying again shortly (" + got.err + ")"; return; }
          if (got.none || !got.item || !got.item.key) { rstop("could not preview a baseline from the sheet: " + (got.reason || "no setup available")); return; }
          baseline = got.item.key;
          if (Number.isInteger(Number(got.laps)) && Number(got.laps) >= 1 && Number(got.laps) <= 50) { r.compare.roomLaps = Number(got.laps); baseLaps = r.compare.roomLaps; }
        }
        var built = campaignItems(r.compare.kind || "engine", baseline, baseLaps, { offsets: r.compare.offsets, laps: r.compare.lapList });
        if (built.error) { rstop(built.error); return; }
        var b = RUN.parseKey(baseline).budgets, standard = stdPoints();
 if (b.crew === null && built.items.some(function (item) { return Number(item.laps) !== 4; })) { rstop("the pit crew can be omitted only when every race in the campaign is four laps"); return; }
 if (b.car !== standard.car || b.driver !== standard.driver || (b.crew !== null && b.crew !== standard.crew)) { rstop("baseline uses " + b.car + "/" + b.driver + "/" + b.crew + " setup points; Settings specifies " + standard.car + "/" + standard.driver + "/" + standard.crew); return; }
        r.compare.items = built.items; r.compare.keys = built.items.map(function (it) { return it.key; });
      }
      r.compare.total = r.compare.items.length * r.compare.repeats;   // the exact number of races, now that duplicate setups are gone
      rput(r);
      if (campaignFinished(r)) { rstop(r.count + " campaign races saved"); return; }
    }
    if (!r.compare.done) { r.compare.done = {}; r.compare.items.forEach(function (_, i) { r.compare.done[i] = Math.max(0, Math.min(r.compare.repeats, (r.count || 0) - i * r.compare.repeats)); }); rput(r); }   // a campaign saved by an older version: its race count becomes the per-test counts
    if (campaignFinished(r)) { rstop(r.count + " campaign races saved"); return; }
    var isEngine = (r.compare.kind || "engine") === "engine", fc = st === "lobby" ? RUN.forecastOf(document) : null, inRoom = st === "lobby" ? (r.roomLaps || 0) : 0;
    r.wxSeen = fc ? fc.state || (fc.on ? "?" : "none") : r.wxSeen;
    // 1. something typed into the sheet's Requests tab goes first (its weather has to fit this race)
    var rq = await askRequest(r, fc, inRoom);
    if (!stillRunning(r)) return; r = rget();
    var it, index = -1, filler = false, asked = null;
    if (rq && rq.item && rq.item.key && RUN.parseKey(rq.item.key)) {
      it = { key: rq.item.key, tag: "request", laps: Number(rq.laps) || inRoom || r.compare.actualLaps || r.compare.roomLaps || RUNNER_ROOM_LAPS };
      r.item = { key: it.key, tag: "request", planId: String(rq.item.planId || "request"), idx: -1, request: true, laps: it.laps }; isEngine = false;
    } else {
      // 2. the campaign: the next test the forecast allows (a rain test only in rain; an ordinary test otherwise; an ordinary one repeated when only rain tests are left)
      var dn = r.compare.done || {}, avoid = r.compare.avoid;
      if (avoid !== undefined && avoid !== null) { dn = JSON.parse(JSON.stringify(dn)); dn[avoid] = r.compare.repeats; r.compare.avoid = null; }
      var pk = pickItem(r.compare.items, dn, r.compare.repeats, fc, inRoom, r.compare.cur, r.compare.fills || 0, RUNNER_FILL_MAX);
      if (pk.none) { rstop(pk.none === "done" ? r.count + " campaign races saved" : pk.none); return; }
      index = pk.index; filler = !!pk.filler; it = r.compare.items[index];
      if (!it) { rstop("the campaign has no setup number " + (index + 1)); return; }
      setCampaignItem(r, it, index, filler);
    }
    r.plan = RUN.parseKey(it.key); r.laps = isEngine ? (r.compare.actualLaps || r.compare.roomLaps || RUNNER_ROOM_LAPS) : it.laps; r.item.laps = r.laps;
 if (r.plan.crewSpecified === false && Number(r.laps) !== 4 && !r.plan.noPitLane) { rstop("a pit crew setup is required for races other than four laps"); return; }
    if (r.item.request) runnerStatus = "request from the sheet: " + r.item.planId;
    r.back = false; r.t = Date.now();
    if (st === "lobby") {
      var sameLen = isEngine || (r.roomLaps && r.roomLaps === r.laps);   // a room is made for one race length: a different length (or one that is not known) means a new room
      if (!sameLen) { r.room = ""; r.stage = "leaving"; rput(r); runnerStatus = "leaving the room for a " + r.laps + "-lap race: " + r.item.planId; var lvr = RUN.findBtn(/leave the room/i); if (lvr) lvr.click(); return; }
      r.room = currentRoom || r.room || ""; r.stage = "lobby"; rput(r); runnerStatus = "using the current lobby: " + r.item.planId; return;
    }
    if (st === "dialog") { r.stage = "dialog"; rput(r); runnerStatus = "creating a room: " + r.item.planId; return; }
    var create = RUN.findBtn(/create room/i);
    if (!create) { rput(r); runnerStatus = "waiting for Create room"; return; }
    r.stage = "dialog"; rput(r); runnerStatus = "opening the room form"; create.click();
  }
  function stillRunning(r) { var active = rget(); return !!active.on && active.runId === r.runId; }
function campaignFingerprint() { return JSON.stringify([CAMPAIGN,RUNNER_MAP,RUNNER_START_KEY,RUNNER_POINTS,RUNNER_ROOM_LAPS,RUNNER_CHASSIS,RUNNER_CHANGES,RUNNER_SEATS,RUNNER_BOTS,COMPARE_REPEATS,COMPARE_OFFSETS,COMPARE_SOURCE,CAMPAIGN_LAPS]); }
function openCampaignPreview() {
 if(rec && !done) { ctlNote='Finish the current race before starting a new test.'; return; }
 if(rget().on) { ctlNote='Stop the active runner before starting a new campaign.'; return; }
 if(!runnerAvailable()) { ctlNote='Set the map and sheet connection in Settings first.'; return; }
 var overlay=mk(document.body,'div',null,'position:fixed;inset:0;z-index:2147483647;background:#000b;display:flex;align-items:center;justify-content:center;font:13px system-ui'); overlay.setAttribute('data-pll-ui','1');
 var box=mk(overlay,'div',null,'background:#12151b;color:#f4f5f8;border:1px solid #39434e;border-radius:14px;padding:16px;width:580px;max-width:calc(100vw - 30px);max-height:85vh;overflow:auto;box-sizing:border-box');
 mk(box,'strong','Campaign preview','font-size:19px'); var body=mk(box,'div','Preparing preview…','margin:12px 0;line-height:1.5'); var foot=mk(box,'div',null,'margin-top:12px'); cbtn(foot,'Close',function(){overlay.remove();});
 var fp=campaignFingerprint();
 function offer(preview) { cbtn(foot,'Start campaign',function(){ if(fp!==campaignFingerprint()){body.textContent='Settings changed. Close and reopen the preview.';return;} if(rget().on){body.textContent='The runner is already active.';return;} runnerStart(false,preview);overlay.remove(); }); }
 if(CAMPAIGN==='sheet') { body.textContent='The spreadsheet supplies each next test as the session runs, so the complete list cannot be known in advance. Maximum: '+RUNNER_MAX_RACES+' races. Map: '+RUNNER_MAP+'.';offer(null);return; }
 var offsets=parseCompareOffsets(COMPARE_OFFSETS), lens=parseLapList(CAMPAIGN_LAPS);
 if(!offsets||!lens||!Number.isInteger(COMPARE_REPEATS)||COMPARE_REPEATS<1||COMPARE_REPEATS>20){body.textContent='Check the offsets, race lengths and repeats in Settings.';return;}
 function render(baseline,laps) {
 if(!overlay.isConnected)return;
 var built=campaignItems(CAMPAIGN,baseline,laps,{offsets:offsets,laps:lens}), parsed=RUN.parseKey(baseline), standard=stdPoints();
 if(built.error||!parsed){body.textContent='Cannot preview: '+(built.error||'baseline setup is invalid');return;}
 var b=parsed.budgets;
 if((b.crew===null && built.items.some(function(x){return Number(x.laps)!==4;}))||b.car!==standard.car||b.driver!==standard.driver||(b.crew!==null&&b.crew!==standard.crew)) {body.textContent='Cannot start: check the baseline point totals and the four-lap-only rule for an omitted crew.';return;}
 var total=built.items.length*COMPARE_REPEATS, durations=rget().durations||[]; if(!durations.length)durations=recentTests().filter(function(x){return x.track===RUNNER_MAP && Number(x.laps)===Number(laps) && x.insight && Number.isFinite(x.insight.durationSeconds) && x.insight.durationSeconds>0 && x.insight.durationSeconds<1800;}).slice(0,10).map(function(x){return x.insight.durationSeconds;}); var mean=durations.length?durations.reduce(function(a,v){return a+v;},0)/durations.length:null;
 body.replaceChildren();mk(body,'div',RUNNER_MAP+' · '+CAMPAIGN+' · '+built.items.length+' setups × '+COMPARE_REPEATS+' = '+total+' qualifying races','font-weight:700');
 mk(body,'div',mean?'Estimated race time: ~'+Math.max(1,Math.round(mean*total/60))+' minutes, based on recent races; room setup and weather may add time.':'Duration estimate unavailable until this browser has timed completed tests.','color:#aeb7c2;margin-top:5px');
 mk(body,'div','Sheet requests and weather-dependent filler races can add races. Each setup below is frozen for this campaign.','color:#aeb7c2;margin:7px 0');
 built.items.forEach(function(it,i){var plan=RUN.parseKey(it.key), stats=plan.stats;var line=mk(body,'div',null,'border-top:1px solid #30343d;padding:8px 0');mk(line,'strong',(i+1)+'. '+it.tag+' · '+it.laps+' laps'+(it.wx?' · needs '+it.wx:''));mk(line,'div','Car '+stats.car.join('/')+' · Driver '+stats.driver.join('/')+' · Crew '+(plan.crewSpecified===false?'not specified':stats.crew.join('/'))+' · '+(plan.comp||'tyres unknown')+' · '+(plan.chassis||RUNNER_CHASSIS),'color:#aeb7c2;overflow-wrap:anywhere');mk(line,'div','Setup key: '+it.key,'font-size:11px;color:#83919e;overflow-wrap:anywhere');});
 offer({fingerprint:fp,items:built.items,laps:laps,total:total});
 }
 if(COMPARE_SOURCE==='custom')render(RUNNER_START_KEY,RUNNER_ROOM_LAPS);
 else nextItem(function(got,err){if(fp!==campaignFingerprint()){body.textContent='Settings changed. Close and reopen preview.';return;}if(!got||got.none||!got.item||!got.item.key){body.textContent='Could not read a baseline from the sheet: '+(err||(got&&got.reason)||'no setup available');return;}var l=Number(got.laps);render(got.item.key,Number.isInteger(l)&&l>=1&&l<=50?l:RUNNER_ROOM_LAPS);},true);
}

 function runnerStart(dry, preview) {
    if (!runnerAvailable()) {
      var miss = [];
      if (!appConfigured()) miss.push("the sheet URL and key (Settings)");
      if (!DIRECT_RUNS || !RUNNER_MAP) miss.push("the map to test (Settings)");
      runnerStatus = "cannot start: needs " + miss.join(" and ");
      ctlNote = "The test runner needs " + miss.join(" and ") + ". Press Settings.";
      return;
    }
    var state = { on: true, stage: "idle", item: null, count: 0, dry: !!dry, t: Date.now(), runId: Date.now() + "-" + Math.random().toString(36).slice(2) };
    if (COMPARE_ENABLED) {
      var room = RUN.roomOf(location.search), offsets = parseCompareOffsets(COMPARE_OFFSETS), screen = RUN.state(), wantsOffsets = CAMPAIGN === "engine" || CAMPAIGN === "all" || CAMPAIGN === "full", lapList = parseLapList(CAMPAIGN_LAPS);
      if (rec && !done) { runnerStatus = "cannot start while a race is active"; ctlNote = "Finish the current race before starting a comparison."; return; }
      if ((wantsOffsets && !offsets) || !Number.isInteger(COMPARE_REPEATS) || COMPARE_REPEATS < 1 || COMPARE_REPEATS > 20 || ["sheet", "custom"].indexOf(COMPARE_SOURCE) < 0) { runnerStatus = "cannot start: check comparison settings"; ctlNote = "Check comparison settings: 1–20 repeats, valid offsets, and sheet or custom baseline."; return; }
      if ((CAMPAIGN === "tyres" || CAMPAIGN === "all" || CAMPAIGN === "full") && !lapList) { runnerStatus = "cannot start: check the race lengths"; ctlNote = "Race lengths for the tyre campaign are whole numbers from 1 to 50 separated by commas, like 4,6,8,10."; return; }
      if (!offsets) offsets = [0];
      var guess = campaignItems(CAMPAIGN, "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|" + RUNNER_CHASSIS + "|Balanced|Balanced|Off", RUNNER_ROOM_LAPS, { offsets: offsets, laps: lapList || [RUNNER_ROOM_LAPS] });
      var many = guess.items ? guess.items.length : offsets.length;   // an estimate for the progress line until the exact list is built from the real baseline
      state.room = room; state.back = !!(room && screen === "other" && rec && done); state.backStarted = Date.now();
 state.compare = { sessionId: state.runId, kind: CAMPAIGN, map: RUNNER_MAP, points: RUNNER_POINTS, changes: RUNNER_CHANGES, chassis: RUNNER_CHASSIS, seats: RUNNER_SEATS, bots: RUNNER_BOTS, roomLaps: RUNNER_ROOM_LAPS, repeats: COMPARE_REPEATS, offsets: offsets, lapList: lapList || [], source: COMPARE_SOURCE, customKey: RUNNER_START_KEY, keys: null, items: null, total: many * COMPARE_REPEATS };
    }
 if (preview && state.compare && preview.fingerprint === campaignFingerprint()) { state.compare.items = preview.items; state.compare.keys = preview.items.map(function (it) { return it.key; }); state.compare.roomLaps = preview.laps; state.compare.total = preview.total; }
    rput(state);
    runnerStatus = dry ? "dry run starting" : "starting";
    if (!/\/live/.test(location.pathname)) goToRanked(state);
  }
  function stdPoints() {   // "12/18/8" -> {car, driver, crew}; anything unreadable falls back to the standard 12/18/8
    var m = /^\s*(\d+)\s*\/\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(String(RUNNER_POINTS || ""));
    return m ? { car: +m[1], driver: +m[2], crew: +m[3] } : { car: 12, driver: 18, crew: 8 };
  }
  function nextItem(cb, dry, roomLaps, fc, extra) {   // fc: the lobby's forecast when the runner is looking at a lobby (the sheet then hands out a test that needs this weather, or one that needs none); extra: more fields for the sheet (recheck, current)
    var c = cfg(), body = { key: c.key, action: "next", map: RUNNER_MAP, startKey: RUNNER_START_KEY, points: RUNNER_POINTS, who: runnerWho(), dry: !!dry, roomLaps: Number(roomLaps) || 0, weather: fc ? fc.state : "", wxOn: fc ? !!fc.on : null, lobby: !!fc };
    if (extra) Object.keys(extra).forEach(function (k) { body[k] = extra[k]; });
    post(c.url, body, function (r) { cb(r && r.ok ? r : null, r && r.error === "no id" ? "the PLLRanked script is out of date: paste the latest pll_upload.gs, then Deploy > Manage deployments > edit > New version" : r && r.error); }, function (why) { cb(null, why); }, 60000);
  }
  (function () { var r0 = rget();
    if (!r0.on) return;
    if (Date.now() - (r0.t || 0) > 30 * 60000) {   // a runner left on by an old session does not start moving by itself
      r0.on = false; if (r0.compare && !r0.dry) { r0.paused = true; r0.lastReason = "Page reloaded. Resume from the room or Ranked screen."; runnerStatus = "paused after reload"; } rput(r0); return;
    }
    var asked = r0.autoNavUntil && Date.now() <= r0.autoNavUntil;   // a reload the runner itself made (starting a test over) or one it did not (the game updated itself, the tab crashed)
    r0.reloads = (r0.reloads || []).filter(function (t) { return Date.now() - t < 600000; }); if (!asked) r0.reloads.push(Date.now());
    if (r0.reloads.length > 5) { r0.on = false; r0.paused = !!r0.compare && !r0.dry; r0.lastReason = "The page reloaded " + r0.reloads.length + " times in 10 minutes; resume when it is stable."; rput(r0); runnerStatus = "paused: the page keeps reloading"; return; }
    r0.autoNavUntil = 0; if (r0.stage !== "racing" && (asked || r0.compare)) r0.t = Date.now(); rput(r0);   // (the timers of a plain runner keep running through a reload, as they always did)   // a race that was running is found to be gone by the watchdog; everything else simply carries on
    runnerStatus = asked ? "continuing after room navigation" : "continuing after a page reload";
  })();
  var tState = { race: "", started: false, done: [], lap: 1, lapSt: {}, straights: null, pit: {}, nitro: {}, auto: {}, fuel: {} };
  function myLap() {   // the lap the driver is on. A snapshot's s[i] is metres since the start line (it keeps growing over the laps); a position that wraps back is counted as well
    try {
      var h = rec.hello, len = Number((h.track || {}).length) || 0, last = rec.snapshots[rec.snapshots.length - 1];
      if (!last || !len || !Array.isArray(last.s) || typeof last.s[h.myIdx] !== "number") return tState.lap;
      tState.lap = RUN.lapOf(last.s[h.myIdx], len, tState.lapSt);
    } catch (_) {}
    return tState.lap;
  }
  function gaps(snap, idx) {   // metres to the nearest running car ahead of and behind mine on the track (null when none is within 150 m)
    var me = snap.s[idx], ahead = null, behind = null;
    for (var i = 0; i < snap.s.length; i++) {
      if (i === idx || typeof snap.s[i] !== "number" || (Array.isArray(snap.dnf) && snap.dnf[i])) continue;
      var d = snap.s[i] - me;
      if (d > 0 && d < 150 && (ahead === null || d < ahead)) ahead = d;
      if (d < 0 && -d < 150 && (behind === null || -d < behind)) behind = -d;
    }
    return { ahead: ahead, behind: behind };
  }
 function raceLivePhase() {
 if (!rec || done) return false;
 var phases = Array.isArray(rec.phases) ? rec.phases : [];
 for (var i = phases.length - 1; i >= 0; i--) if (phases[i].phase) return phases[i].phase === "racing";
 return rec.hello && rec.hello.phase === "racing";
 }
  function raceCtx() {   // what the pit, tactics and nitro logic read from the live race: my position, speed, wear, tyres, charges and the weather. null until the first snapshots are in
    try {
      var h = rec.hello, tr = h.track || {}, idx = h.myIdx, len = Number(tr.length) || 0, last = rec.snapshots[rec.snapshots.length - 1];
 if (!raceLivePhase() || !last || !len || !lastMessage || Date.now() - lastMessage > 2500 || !Array.isArray(last.s) || typeof last.s[idx] !== "number") return null;
 var g = function (k) { var x = latest[k]; return x && Date.now() - x.at <= 5000 && Array.isArray(x.value) ? x.value[idx] : undefined; };
 if (!Number.isFinite(g("pit"))) return null;
      var near = gaps(last, idx);
      return { tank: Number((h.pit || {}).tank) || 0, fuel: g("fuel"), fmode: g("fmode"), dmg: g("dmg"), gapAhead: near.ahead, gapBehind: near.behind, track: tr, cum: last.s[idx], v: Array.isArray(last.v) && typeof last.v[idx] === "number" ? last.v[idx] : 60, len: len, laps: Number(h.laps) || 0, wear: g("wear"), stops: g("stops") || 0, armed: g("armed") === 1,
               compound: g("tyre"), nextCompound: g("tyreNext"), charges: g("nitro"), pit: g("pit") || 0, wx: RK.wxState(latest.wx && latest.wx.value), pitEntry: RUN.pitEntryPos(tr), now: Date.now() };
    } catch (_) { return null; }
  }
  function raceReset(id) {
    if (tState.race !== id) tState = { race: id, started: false, done: [], lap: 1, lapSt: {}, straights: null, pit: {}, nitro: {}, auto: {}, fuel: {} };
  }
  function tacticTick() {   // while a test race runs: send the plan's strategy, pace and defend once at the start, then each change at its lap; then the pit plan (a stop when the tyres will not last, or in the rain)
    var r = rget();
    if (!r.on || r.stage !== "racing" || !rec || done || !rec.n) return;
 if (!eligibleNitroRace(rec.hello, "runner")) { automationStatus = "Test controls paused: this is a ranked race"; return; }
 if (r.compare && (!r.verified || r.skipCount)) { automationStatus = "Test controls paused until the race setup is verified"; return; }
 if (!raceLivePhase() || !lastMessage || Date.now() - lastMessage > 2500) { automationStatus = "Live test telemetry unavailable or stale"; return; }
 if (!gameWs || gameWs.readyState !== 1) { automationStatus = "Test controls unavailable; waiting for the race connection"; return; }
    raceReset(raceId(rec));
    var changes = RUN.parseChanges(RUNNER_CHANGES), plan = r.plan || {}, msgs = RUN.tacticMessages(plan.tactics, changes, myLap(), tState);
    msgs.forEach(function (m) { if (!sendInput(m)) { tState.started = false; tState.done = []; } });   // socket not ready: try again next second
    var c = raceCtx(), tac = plan.tactics || {}, autoOn = tac.aggression === "auto" || tac.pace === "auto", pitAuto = !!(plan.pit && plan.pit.mode === "auto");
 automationStatus = !c ? "Live test telemetry unavailable or stale" : (autoOn || pitAuto) && !RUN.fuelMapName(c.fmode) ? "Fuel mode unavailable; automatic fuel guard paused" : "";
    if (c && plan.pit && plan.pit.mode !== "off") {
      plan.pit.dryCompound = { SOFT: "soft", MED: "medium", HARD: "hard" }[plan.comp] || "medium";
      RUN.pitStep(plan.pit, tState.pit, c).forEach(function (m) { if (sendInput(m)) rec.notes = (rec.notes || []).concat([{ at: Date.now(), tick: (rec.snapshots[rec.snapshots.length - 1] || {}).tick, pit: m, wear: c.wear, wx: c.wx, why: tState.pit.plan ? { gain: Math.round(tState.pit.plan.gain * 10) / 10, comp: tState.pit.plan.comp } : undefined }]).slice(-40); });
    }
    if (c && (autoOn || pitAuto)) {   // the engine map follows the fuel; auto pace and strategy follow the telemetry (5.1, 5.2)
      c.stopSoon = !!(tState.pit.plan && tState.pit.plan.now); c.stopIn = tState.pit.plan && tState.pit.plan.at !== null && tState.pit.plan.at !== undefined ? tState.pit.plan.at : undefined;   // laps to the stop the pit rule has planned
      RUN.fuelStep(tState.fuel, c).forEach(function (m) { if (sendInput(m, "auto")) noteInput(m, c); });
      if (autoOn) RUN.autoStep(tac, tState.auto, c).forEach(function (m) { if (sendInput(m, "auto")) noteInput(m, c); });
    }
  }
  function noteInput(m, c) {   // what the runner decided in the race, kept with the recording (the newest 40)
    rec.notes = (rec.notes || []).concat([{ at: Date.now(), tick: (rec.snapshots[rec.snapshots.length - 1] || {}).tick, auto: m, wear: c.wear, fuel: c.fuel }]).slice(-40);
  }
  function nitroTick() {   // every 0.1 s: a charge is fired just before the straight the plan names (the position comes from the newest snapshot)
    var r = rget();
    if (!r.on || r.stage !== "racing" || !rec || done || !rec.n || !r.plan || !r.plan.nitro || r.plan.nitro.mode === "off") return;
 if (!eligibleNitroRace(rec.hello, "runner")) return;
 if (r.compare && (!r.verified || r.skipCount)) return;
    raceReset(raceId(rec));
    var c = raceCtx(); if (!c || !(c.charges > 0)) return;
    if (!tState.straights) tState.straights = RUN.straights(c.track);
    c.straights = tState.straights;
 var proposed = JSON.parse(JSON.stringify(tState.nitro || {})), messages = RUN.nitroStep(r.plan.nitro, proposed, c);
 if (messages.length && messages.every(function (m) { return sendInput(m); })) { tState.nitro = proposed; campaignNitroPending = Date.now(); campaignNitroConfirmed = false; }
  }
  setInterval(tacticTick, 1000);
  setInterval(nitroTick, 100);
  async function runnerTick() {
    var r = rget();
    if (!r.on || runnerBusy) return;
    runnerBusy = true;
    try {
      var st = RUN.state();
      if (r.holdUntil && Date.now() < r.holdUntil && (r.stage !== "racing" || r.holdRace)) {   // a problem was just worked around: give it a moment before the next try
        var lg = (r.log || [])[(r.log || []).length - 1] || {}; runnerStatus = "worked around a problem (" + (lg.kind || "") + "): carrying on in " + Math.ceil((r.holdUntil - Date.now()) / 1000) + " s"; return;
      }
      if (r.stage === "racing") {
        var cur = !!rec && raceId(rec) !== r.prev;   // this race's recording: the page is not reloaded between races now, so the last race's finished recording is still held until the new one starts
        if (cur && r.compare && rec.n && !r.verified) {
          var bad = "", actualTrack = rec.hello && (rec.hello.track && (rec.hello.track.name || rec.hello.track.slug) || rec.hello.trackSlug), actualLaps = Number(rec.hello && rec.hello.laps), wantLaps = expectedLaps(r);
          if (!sameTrack(actualTrack, r.compare.map || RUNNER_MAP)) bad = "the race track differs from the selected map";
          else if (!Number.isInteger(actualLaps) || actualLaps < 1 || actualLaps > 50) bad = "could not verify the race lap count";
          else if (wantLaps && wantLaps !== actualLaps) bad = "the race lap count (" + actualLaps + ") differs from the test (" + wantLaps + ")";
 else { r.compare.actualLaps = actualLaps; var mismatch = compareActual(r.plan, rec.hello && rec.hello.youStats, actualLaps); if (mismatch) bad = "setup verification failed: " + mismatch; }
          if (bad) { if (!rsoft(r, "verify", bad + ". Finish this race manually; no further tests will start", 2)) return; r.skipCount = bad; r.holdUntil = 0; }   // the race runs on and is saved as what it really was; it just does not count as the test
          r.verified = true; rput(r);
        }
        var startBtn = (!cur || !rec.n) && st === "lobby" ? (RUN.findBtn(/^ready up/i) || RUN.findBtn(/\bstart\b/i)) : null;
        if (cur && done && lastSentId !== raceId(rec) && doneAt && Date.now() - doneAt > 20000 && (r.resends || 0) < 2 && !/Run upload: \d+ run/.test(appStatus) && !readRunQueue().some(function (x) { return x.id === raceId(rec); })) {
          // the race is over, nothing is queued and nothing was confirmed: the hand-over to the uploader did not happen. Send it again from the recording
          r.resends = (r.resends || 0) + 1; rput(r); runnerStatus = "the result was never handed to the uploader: sending it again (" + r.resends + "/2)";
          try { deliver(rec, true); } catch (e) { if (!rsoft(r, "exception", "sending the result failed: " + (e && e.message || e), 5)) return; }
          return;
        }
        var lostWhy = !cur ? "" : done ? (/no lap times|could not read|could not save|could not prepare|unconfirmed|check the race ID|local confirmation failed|rejected/.test(appStatus) ? "the race result was not saved: " + appStatus
          : lastMessage && Date.now() - lastMessage > 180000 && !/Run upload: \d+ run/.test(appStatus) ? "the upload had not finished 3 minutes after the flag: " + appStatus : "") : /rejected/.test(appStatus) ? "the race result was refused: " + appStatus : "";
        if (cur && done && lastSentId === raceId(rec) && /Run upload: \d+ run/.test(appStatus)) {
 ensureComparisonDone(r);
 markCampaignResult(r, r.lastSaved, raceId(rec), raceForecast(rec));
          r.count = (r.count || 0) + 1; r.pendingConfirmed = null; r.stage = "idle"; r.t = Date.now();
          r.item = null; r.resends = 0; if (!r.skipCount) { r.fails = {}; r.holdUntil = 0; } r.skipCount = null; r.startTries = 0;   // a saved race starts every count of workarounds again
          // The results screen's "< Back" and Leave close the room, and opening the room's link after its race is over is refused. Its green "Back to lobby" button is the way back to the lobby the race started from (the loadout is kept), pressed from here without leaving the page
          r.back = !!r.room; r.backStarted = Date.now(); r.tc = 0; r.returnAfter = Date.now() + 4000; r.closing = r.compare ? campaignFinished(r) : r.count >= RUNNER_MAX_RACES; rput(r);
          if (!r.room && r.closing) { rstop(r.count + " races done"); return; }
          runnerStatus = "race " + r.count + " saved; " + (r.room ? "back to the lobby" : "next one") + " in a few seconds";
          if (!r.room && !r.compare) setTimeout(function () { location.href = "/live"; }, 5000);
        } else if (lostWhy) {
          // The race is over but its result was not saved. It stays in the local queue (retried by itself when the cause can pass, or with Retry upload), the test goes back to the queue and the next race starts: one lost race is not a reason to stop
          if (!rsoft(r, "save", lostWhy, 3)) return;
          releaseClaim(r); r.stage = "idle"; r.item = null; r.resends = 0; r.skipCount = null; r.t = Date.now(); r.holdUntil = 0;
          r.back = !!r.room; r.backStarted = Date.now(); r.tc = 0; r.returnAfter = Date.now() + 4000; r.closing = false; rput(r);
          runnerStatus = lostWhy + "; it stays queued, carrying on with the next test";
          if (!r.room && !r.compare) setTimeout(function () { location.href = "/live"; }, 5000);
        } else if (startBtn && Date.now() - r.t > 25000 && (r.startTries || 0) < 3 && Date.now() - (r.lastStartTry || 0) > 25000) {   // the lobby is still on screen and nothing is racing: the press did not take
          r.startTries = (r.startTries || 0) + 1; r.lastStartTry = Date.now(); rput(r); runnerStatus = "the race has not started: pressing the button again (" + r.startTries + "/3)"; startBtn.click();
        } else if ((!cur || !rec.n) && Date.now() - r.t > 90000) {
          if (!rsoft(r, "nosignal", "the race started but this script heard nothing from it (the page opened its race connection before the script ran). Reload the game page so the script loads first; in Tampermonkey set Settings > Config mode > Advanced > Inject mode to Instant", 2)) return;
          runnerStatus = "no signal from the race: starting over from the Ranked screen"; rabandon(r, "hard");
        } else if (cur && rec.n && !done && lastMessage && Date.now() - lastMessage > RUNNER_STALL_MS) {
          if (!rsoft(r, "stall", "the race's telemetry stopped " + Math.round((Date.now() - lastMessage) / 1000) + " s before the finish", 3)) return;
          runnerStatus = "the race went quiet: starting over from the Ranked screen"; rabandon(r, "hard");
        } else if (Date.now() - r.t > Math.max(25, (r.laps || 4) * 3) * 60000) {
          if (!rsoft(r, "stall", "the race did not finish and save within " + Math.max(25, (r.laps || 4) * 3) + " minutes", 3)) return;
          runnerStatus = "the race took too long: starting over from the Ranked screen"; rabandon(r, "hard");
        } else runnerStatus = "race " + ((r.count || 0) + 1) + " of " + (r.compare ? r.compare.total : RUNNER_MAX_RACES) + (r.item ? " (" + r.item.planId + ")" : "") + " running";
        return;
      }
      if (r.stage === "idle") {
        if (r.compare) { await comparisonIdle(r, st); return; }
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
        if (st !== "live" && st !== "lobby") { if (Date.now() - (r.t || 0) > 90000) stageFail(r, "page", "the game page is not on the Ranked screen (is a race or another page open, or is the game signed out?)", 4); return; }
        if (r.nextAsk && Date.now() < r.nextAsk) { runnerStatus = "waiting for a free test, asking again in " + Math.ceil((r.nextAsk - Date.now()) / 1000) + " s"; return; }
        runnerStatus = "asking the sheet for the next test";
        var got = await new Promise(function (res) { nextItem(function (x, e) { res(x ? x : { err: e || "no answer" }); }, r.dry, r.roomLaps, st === "lobby" ? RUN.forecastOf(document) : null); });
        if (!stillRunning(r)) return;
        if (got.err) { var bz2 = BUSY_WHY.test(String(got.err)); if (rsoft(r, "ask", "could not get the next test (" + got.err + ")", bz2 ? 40 : 8)) runnerStatus = bz2 ? "the sheet is busy; trying again shortly" : "the sheet did not answer; trying again shortly (" + got.err + ")"; return; }
        if (got.none) {
          if (got.retry && (got.weather || (r.waits || 0) < RUNNER_RETRIES)) { if (!got.weather) r.waits = (r.waits || 0) + 1; r.nextAsk = Date.now() + RUNNER_RETRY_MS; rput(r); runnerStatus = "waiting for a free test: " + got.reason; return; }   // the sheet says another runner holds the last open test: ask again soon instead of stopping
          rstop(got.reason); return;
        }
        r.waits = 0; r.nextAsk = 0;
        r.item = got.item; r.laps = Number(got.laps) || 0; r.plan = RUN.parseKey(got.item.key); if (r.plan) r.plan.noPitLane = !!got.noPit; rput(r);   // saved at once: if anything stops the runner now, rstop gives the claimed test back
        if (!r.plan) { stageFail(r, "badrow", "the plan row has no usable setup: " + got.item.key, 3, false); return; }
 if (r.plan.crewSpecified === false && Number(r.laps) !== 4 && !r.plan.noPitLane) { rstop("a pit crew setup is required for races other than four laps"); return; }
        var std = stdPoints(), bud = r.plan.budgets, over = [];   // the room is built with the standard points; the sheet has already fitted the row to them
        if (std.car > 20) over.push("car " + std.car + " (the form allows 20)"); if (std.driver > 40) over.push("driver " + std.driver + " (the form allows 40)"); if (std.crew > 36) over.push("crew " + std.crew + " (the form allows 36)");
        if (over.length) { rstop("the standard setup points in Settings are more than the room form allows: " + over.join(", ")); return; }
 if (bud.car !== std.car || bud.driver !== std.driver || (bud.crew !== null && bud.crew !== std.crew)) {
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
        if (st === "lobby") { if (Date.now() - r.t > 30000) stageFail(r, "nav", "could not leave the room", 4); return; }
        if (st !== "live") { if (Date.now() - r.t > 30000) stageFail(r, "nav", "the Ranked screen did not open after leaving the room", 4); return; }
        var b2 = RUN.findBtn(/create room/i); if (b2) { r.stage = "dialog"; r.t = Date.now(); rput(r); b2.click(); }
        return;
      }
      if (r.stage === "dialog") {
        if (st !== "dialog") { if (Date.now() - r.t > 30000) stageFail(r, "nav", "the Create room form did not open", 4); return; }
        runnerStatus = "creating room for " + r.item.planId;
        var why = await RUN.fillDialog(r.plan, RUNNER_MAP, r.laps, document, 120, RUNNER_SEATS, RUNNER_BOTS, !!r.compare);
        if (!stillRunning(r)) return;
        if (why) { stageFail(r, "form", why, 3); return; }
        var cb = RUN.dialogSubmit() || RUN.findBtn(/create room/i); if (!cb) { stageFail(r, "nav", "no Create room button", 4); return; }
        if (r.compare) r.compare.createdLaps = r.laps;
        r.stage = "lobby"; r.t = Date.now(); rput(r); cb.click();
        return;
      }
      if (r.stage === "lobby") {
        if (st !== "lobby") { if (Date.now() - r.t > 30000) stageFail(r, "nav", "the room lobby did not open", 4); return; }
        var wxKey = r.count + ":" + (r.item && r.item.planId);
        if (r.wxFor !== wxKey && !r.dry && !(r.item && r.item.request)) {   // the weather is looked at before every race: a test that needs it takes this one, and a test that needs weather this room does not have gives way
          r.wxFor = wxKey; rput(r);
          var fc2 = RUN.forecastOf(document);
          if (r.compare && r.compare.items) {
            var again = pickItem(r.compare.items, r.compare.done || {}, r.compare.repeats, fc2, r.laps, r.compare.cur, r.compare.fills || 0, RUNNER_FILL_MAX);
            if (again.index !== undefined && again.index !== r.item.idx && r.compare.items[again.index].laps === r.laps) { setCampaignItem(r, r.compare.items[again.index], again.index, !!again.filler); r.item.laps = r.laps; r.plan = RUN.parseKey(r.item.key); rput(r); runnerStatus = "weather " + (fc2.state || (fc2.on ? "unknown" : "none")) + ": switching to " + r.item.planId; }
          } else if (!r.compare) {
            var chk = await new Promise(function (res) { nextItem(function (x) { res(x || null); }, false, r.laps, fc2, { recheck: true, current: r.item && r.item.planId }); });
            if (!stillRunning(r)) return; r = rget();
            if (chk && chk.item && chk.item.key && !chk.same && Number(chk.laps) === Number(r.laps) && RUN.parseKey(chk.item.key)) { var np2 = !!(r.plan && r.plan.noPitLane); r.item = chk.item; r.plan = RUN.parseKey(chk.item.key); if (np2) r.plan.noPitLane = true; rput(r); runnerStatus = "weather " + (fc2.state || "none") + ": switching to " + r.item.planId; }
          }
        }
        runnerStatus = "setting up " + r.item.planId + " (" + r.item.key.split("|").slice(0, 16).join("|") + ")";
 var err = await RUN.applyLobby(r.plan, document, undefined, function () { return stillRunning(r); }, r.laps);
        if (!stillRunning(r)) return;
        if (/^wx:/.test(err || "")) {   // the room has no weather, so no INTER / WET buttons: choose another test instead of stopping
          if (r.compare) { if (r.item && r.item.idx >= 0) r.compare.avoid = r.item.idx; } else releaseClaim(r);
          r.stage = "idle"; r.item = null; r.nextAsk = Date.now() + 2000; rput(r); runnerStatus = "this room has no rain tyres: choosing another test"; return;
        }
        if (err) { var lvx = RUN.findBtn(/leave the room/i); if (stageFail(r, "lobby", "lobby setup did not match the plan: " + err, 3, false) && lvx) lvx.click(); return; }
        var cerr = await RUN.chooseChassis(r.plan.chassis || RUN.parseKey("1|1|1|1|1|1|1|1|1|1|hard||1|1|1|1|" + RUNNER_CHASSIS).chassis);
        if (!stillRunning(r)) return;
        if (cerr) { var lvy = RUN.findBtn(/leave the room/i); if (stageFail(r, "lobby", cerr, 3, false) && lvy) lvy.click(); return; }
        if (r.dry) { rstop("dry run done: the lobby is set up, nothing was started"); return; }
        var ready = RUN.findBtn(/^ready up/i); if (ready) { ready.click(); await RUN.sleep(1500); }
        if (!stillRunning(r)) return;
        var go = RUN.findBtn(/^start$/i);
        if (!go) { r.startWait = r.startWait || Date.now(); rput(r); if (Date.now() - r.startWait < 20000) { runnerStatus = "waiting for the Start button"; return; } r.startWait = 0; var lvz = RUN.findBtn(/leave the room/i); if (stageFail(r, "start", "no Start button (is this room hosted by you?)", 3, false) && lvz) lvz.click(); return; }
        r.prev = rec ? raceId(rec) : ""; r.verified = false; r.skipCount = null; r.startTries = 0; r.startWait = 0; r.autoNavUntil = 0; r.raceStartedAt = Date.now(); go.click(); r.stage = "racing"; r.t = Date.now(); r.room = RUN.roomOf(location.search) || r.room || ""; r.roomLaps = r.laps; r.roomPoints = RUNNER_POINTS; rput(r);   // the room's code, to come back to after the flag
      }
    } catch (e) { var rc = rget(); if (rc.on) { if (rsoft(rc, "exception", "error: " + e, 5)) runnerStatus = "recovered from an error (" + e + ")"; } else runnerStatus = "error: " + e; }
    finally { runnerBusy = false; }
  }
  setInterval(runnerTick, 2500);

  // ===== Map guide: every recorded map, its best build, tyres by race length (4/6/8/10), modes and weather, read from the sheet (action mapguide) =====
  var mapGuide = null, mapGuideStatus = "", mapGuideAt = 0, mapGuideBusy = false, mapGuideMap = "", rebuildBusy = false, rebuildNote = "";
  function guideMapName() {   // the map the guide is about: the one set in Settings, else the one being raced
    var t = rec && rec.hello && (rec.hello.track && (rec.hello.track.name || rec.hello.track.slug) || rec.hello.trackSlug);
    return RUNNER_MAP || (t ? String(t) : "");
  }
  function loadMapGuide(force) {
    var c = cfg(), want = guideMapName();
    if (!c.url || !c.key) { mapGuideStatus = "Set the sheet in Settings to see the map guide"; return; }
    if (mapGuideBusy || (!force && mapGuide && want === mapGuideMap && Date.now() - mapGuideAt < 120000)) return;
    if (!force && !mapGuide && mapGuideAt && Date.now() - mapGuideAt < 30000) return;   // a failed read is not repeated every second
    mapGuideBusy = true; mapGuideAt = Date.now(); if (!mapGuide) mapGuideStatus = "Reading the sheet…";
    post(c.url, { key: c.key, action: "mapguide", map: want }, function (r) {
      mapGuideBusy = false;
      if (r && r.ok) { mapGuide = r; mapGuideMap = want; mapGuideStatus = r.maps && r.maps.length ? "" : "No runs recorded yet"; }
      else if (r && r.error === "not a test workbook") mapGuideStatus = "This sheet is not a test workbook";
      else if (r && r.error === "bad key") mapGuideStatus = "Map guide: bad key";
      else if (r && r.error) mapGuideStatus = "Map guide needs the updated Apps Script (" + String(r.error).slice(0, 60) + ")";
      else mapGuideStatus = "Map guide unavailable" + (netWhy ? ": " + netWhy : "");
    }, function (why) { mapGuideBusy = false; mapGuideStatus = "Map guide unavailable (" + why + ")"; }, 60000);
  }
  function rebuildHistory(force) {   // asks the sheet script to rebuild its facts, derived cells and map index from every recorded race; repeats until it says done
    if (rebuildBusy) { ctlNote = "A rebuild is already running."; return; }
    if (rget().on) { ctlNote = "Stop the runner before rebuilding history."; return; }
    var c = cfg(); if (!c.url || !c.key) { ctlNote = "Set the sheet in Settings first."; return; }
    rebuildBusy = true; rebuildNote = "Rebuilding history…"; var tot = { rows: 0, filled: 0, facts: 0, calls: 0 };
    (function step(first) {
      post(c.url, { key: c.key, action: "rebuild", force: !!(force && first) }, function (r) {
        if (!r || !r.ok) { rebuildBusy = false; rebuildNote = "Rebuild stopped: " + (r && r.error ? r.error : netWhy || "no answer") + (tot.calls ? " (" + tot.rows + " rows done; press again to continue)" : ""); ctlNote = rebuildNote; return; }
        tot.calls++; tot.rows += r.rows || 0; tot.filled += r.filled || 0; tot.facts += r.facts || 0;
        if (r.done || tot.calls >= 100) {
          rebuildBusy = false; mapGuideAt = 0; mapGuide = null; rebuildNote = (r.done ? "History rebuilt: " : "Rebuild paused (press again to continue): ") + tot.rows + " rows read, " + tot.filled + " blank cells filled, " + tot.facts + " races added to the facts" + (r.errors && r.errors.length ? " (" + r.errors.length + " problem(s): " + String(r.errors[0]).slice(0, 80) + ")" : "");
          ctlNote = rebuildNote; return;
        }
        rebuildNote = "Rebuilding history… " + tot.rows + " rows read" + (r.remaining != null ? ", " + r.remaining + " left" : ""); ctlNote = rebuildNote;
        setTimeout(function () { step(false); }, 400);
      }, function (why) { rebuildBusy = false; rebuildNote = "Rebuild stopped: " + why + (tot.calls ? " (" + tot.rows + " rows done; press again to continue)" : ""); ctlNote = rebuildNote; }, 300000);
    })(true);
  }
  function sgn2(x) { return x === null || x === undefined || !isFinite(x) ? "?" : (x > 0 ? "+" : "") + (Math.round(x * 100) / 100).toFixed(2); }
  // ===== On-page controls: every action of the userscript-manager menu, as buttons on the page, so nothing depends on finding the menu =====
  var ctl = null, ctlStatus = null, ctlProgress = null, ctlLast = null, ctlSheet = null, ctlQueue = null, ctlNoteEl = null, ctlBody = null, ctlChip = null, ctlNote = "", modal = null;
  function mk(parent, tag, text, css) { var e = document.createElement(tag); if (text != null) e.textContent = text; if (css) e.style.cssText = css; if (parent) parent.appendChild(e); return e; }
  function cbtn(parent, label, fn) {
    var b = mk(parent, "button", label, "padding:5px 9px;border-radius:8px;border:1px solid #4a4f5a;background:#1d2128;color:#f4f5f8;font:12px system-ui;cursor:pointer;margin:2px 4px 2px 0");
    b.addEventListener("click", function (ev) { ev.stopPropagation(); ev.preventDefault(); try { fn(); } catch (e) { ctlNote = "Error: " + e; } refreshCtl(); });
    return b;
  }
function openInsights(initialView) {
 var overlay=mk(document.body,'div',null,'position:fixed;inset:0;z-index:2147483647;background:#000b;display:flex;align-items:center;justify-content:center;font:13px system-ui');overlay.setAttribute('data-pll-ui','1');
 var box=mk(overlay,'div',null,'background:#12151b;color:#f4f5f8;border:1px solid #39434e;border-radius:14px;padding:16px;width:780px;max-width:calc(100vw - 24px);max-height:90vh;overflow:auto;box-sizing:border-box;line-height:1.45');
 var head=mk(box,'div',null,'display:flex;justify-content:space-between;align-items:center;gap:10px');mk(head,'strong','Test insights','font-size:20px');cbtn(head,'Close',function(){overlay.remove();});
 mk(box,'div','Confirmed results saved on this browser · earlier results may have missing details','color:#9baab1;margin:5px 0 12px');
 var bar=mk(box,'div',null,'display:flex;flex-wrap:wrap;gap:8px;align-items:center'), all=recentTests(), selection={track:'',laps:'',weather:'',view:initialView==='complete'?'complete':'leaderboard',a:'',b:'',mapKey:''}, selects={};
 function setOptions(el,values,current){el.replaceChildren();var o=mk(el,'option','All');o.value='';values.forEach(function(v){var x=mk(el,'option',v);x.value=v;});el.value=values.indexOf(current)>=0?current:'';return el.value;}
 function selector(label,key,values){var wrap=mk(bar,'label',label+' ','color:#aeb7c2');var sel=mk(wrap,'select',null,'background:#1d2128;color:#f4f5f8;border:1px solid #4a4f5a;border-radius:6px;padding:5px;max-width:180px');selects[key]=sel;setOptions(sel,values,'');sel.addEventListener('change',function(){selection[key]=sel.value;selection.a='';selection.b='';draw();});}
 function vals(key){return all.map(function(x){return String(x[key]==null?'Unknown':x[key]);}).filter(function(v,i,a){return a.indexOf(v)===i;}).sort();}
 selector('Track','track',vals('track'));selector('Laps','laps',vals('laps'));selector('Weather','weather',vals('weather'));
 var tabbar=mk(box,'div',null,'display:flex;flex-wrap:wrap;margin:12px 0 8px;border-bottom:1px solid #303a42;padding-bottom:7px'),content=mk(box,'div',null,'min-height:100px');
 [['leaderboard','Leaderboard'],['compare','Compare'],['quality','Race quality'],['nitro','Nitro'],['suggest','Suggestions'],['complete','Completion']].forEach(function(t){cbtn(tabbar,t[1],function(){selection.view=t[0];draw();});});
 function excluded(){var x=GM_getValue('pll_insight_excluded_v1',[]);return Array.isArray(x)?x:[];}
 function scope(){return all.filter(function(x){return ['track','laps','weather'].every(function(k){return !selection[k]||String(x[k]==null?'Unknown':x[k])===selection[k];});});}
 function active(){var ex=excluded();return scope().filter(function(x){return ex.indexOf(x.id)<0;});}
 function note(parent,text){mk(parent,'div',text,'color:#aeb7c2;margin:7px 0');}
 function metric(v,unit){return Number.isFinite(v)?v.toFixed(2)+(unit||''):'unavailable';}
 function card(parent){return mk(parent,'div',null,'border:1px solid #303a42;border-radius:9px;padding:10px;margin:8px 0;background:#151d21');}
 function textGroup(parent,g,rank) {var c=card(parent);mk(c,'strong',(rank?rank+'. ':'')+insightLabel(g));note(c,(g.track||'Unknown')+' · '+(g.laps==null?'?':g.laps)+' laps · '+g.weather+(g.changed?' · weather changed':'')+' · '+g.entries.length+' race(s) · '+g.dnfs+'/'+g.known+' known DNF');note(c,'Typical clean lap: '+metric(g.median,'s')+' · '+g.times.length+' timed non-DNF race(s)'+(g.times.length<3?' · few samples':''));var full=mk(c,'details',null,'color:#aeb7c2;font-size:11px');mk(full,'summary','Full recorded setup','cursor:pointer');mk(full,'div',INSIGHT_FIELDS.map(function(k){return k+': '+(g.setup[k]==null||g.setup[k]===''?'unknown':g.setup[k]);}).join(' · '),'overflow-wrap:anywhere');return c;}
 function chooseGroup(parent,label,groups,key){var wrap=mk(parent,'label',label+' ','display:block;margin:8px 0');var s=mk(wrap,'select',null,'background:#1d2128;color:#fff;max-width:100%;padding:5px');var o=mk(s,'option','Choose a setup');o.value='';groups.forEach(function(g,i){var x=mk(s,'option',(i+1)+'. '+insightLabel(g)+' · '+g.track+' / '+g.laps+' / '+g.weather);x.value=g.key;});s.value=selection[key];s.addEventListener('change',function(){selection[key]=s.value;draw();});}
 function mapSVG(parent,geom,entries){
 if(!geom||!Array.isArray(geom.points)||geom.points.length<20){note(parent,'Track shape is unavailable for these recordings. New confirmed recordings may provide it.');return;}
 var pts=geom.points,xs=pts.map(function(p){return p[0]}),ys=pts.map(function(p){return p[1]}), xmin=Math.min.apply(null,xs),xmax=Math.max.apply(null,xs),ymin=Math.min.apply(null,ys),ymax=Math.max.apply(null,ys),w=xmax-xmin||1,h=ymax-ymin||1;
 var scale=Math.min(320/w,190/h),px=function(x){return 20+(x-xmin)*scale},py=function(y){return 20+(y-ymin)*scale};
 var svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 '+(w*scale+40)+' '+(h*scale+40));svg.setAttribute('role','img');svg.setAttribute('aria-label','Track outline with recorded nitro activation points');svg.style.cssText='display:block;max-width:100%;max-height:240px;margin:8px auto;background:#0c1117;border-radius:8px';parent.appendChild(svg);
 var path=document.createElementNS('http://www.w3.org/2000/svg','polyline');path.setAttribute('points',pts.concat([pts[0]]).map(function(p){return px(p[0])+','+py(p[1]);}).join(' '));path.setAttribute('fill','none');path.setAttribute('stroke','#aeb7c2');path.setAttribute('stroke-width','4');path.setAttribute('stroke-linejoin','round');svg.appendChild(path);
 var n=0;entries.forEach(function(e){((e.insight||{}).nitroPoints||[]).forEach(function(p){if(!Number.isFinite(p.pct))return;var target=(geom.start+p.pct/100*geom.length)%geom.length,best=null,dist=Infinity;pts.forEach(function(q){var d=Math.abs(q[2]-target);d=Math.min(d,geom.length-d);if(d<dist){dist=d;best=q;}});if(!best)return;var dot=document.createElementNS('http://www.w3.org/2000/svg','circle');dot.setAttribute('cx',px(best[0]));dot.setAttribute('cy',py(best[1]));dot.setAttribute('r','4');dot.setAttribute('fill','#ffcc4d');var title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent='Lap '+p.lap+' · '+p.pct.toFixed(1)+'% of lap';dot.appendChild(title);svg.appendChild(dot);n++;});});
 note(parent,n+' recorded activation point(s); locations are approximate. Overlapping points may appear as one.');
 }
 function draw(){
 content.replaceChildren();var entries=active(), groups=insightGroups(entries), ex=excluded();
 if(selection.view==='leaderboard'){
 note(content,'Groups stay separate by track, laps, weather, setup, pit and nitro plan. Typical lap is the median of each non-DNF race’s clean-lap median; excluded races are omitted.');
 if(!groups.length)note(content,'No matching confirmed results.');
 var contexts={};groups.forEach(function(g){var k=JSON.stringify([g.track,g.laps,g.weather,g.changed]);(contexts[k]||(contexts[k]=[])).push(g);});
 Object.keys(contexts).sort().forEach(function(k){var bucket=contexts[k];mk(content,'strong',(bucket[0].track||'Unknown')+' · '+(bucket[0].laps==null?'?':bucket[0].laps)+' laps · '+bucket[0].weather+(bucket[0].changed?' · weather changed':''),'display:block;margin-top:14px');bucket.forEach(function(g,i){textGroup(content,g,i+1);});});
 } else if(selection.view==='compare'){
 note(content,'Choose two groups with the same track, race length and weather for a fairer comparison.');chooseGroup(content,'Setup A',groups,'a');chooseGroup(content,'Setup B',groups,'b');
 var a=groups.filter(function(g){return g.key===selection.a})[0],b=groups.filter(function(g){return g.key===selection.b})[0];
 if(a&&b){if(a.track!==b.track||a.laps!==b.laps||a.weather!==b.weather||a.changed!==b.changed)note(content,'These groups differ in track, laps or weather; differences may not be due to the setup.');
 var grid=mk(content,'div',null,'display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:8px');[a,b].forEach(function(g,i){var c=textGroup(grid,g,0);note(c,'Setup '+(i?'B':'A')+' · median finish '+metric(insightMedian(g.positions),'')+' ('+g.positions.length+' known)');note(c,'End tyre wear '+metric(insightMedian(g.wear),'')+' ('+g.wear.length+' known) · fuel used '+metric(insightMedian(g.fuel),'')+' ('+g.fuel.length+' known)');});
 }
 } else if(selection.view==='quality'){
 note(content,'Flags are observations, not proof of a cause. Excluding a race affects these local comparisons only; its spreadsheet row stays intact.');
 if(!scope().length)note(content,'No matching confirmed results.');
 scope().forEach(function(x){var c=card(content),d=x.insight, flags=d&&Array.isArray(d.flags)?d.flags:['Detailed quality data unavailable for this older result'];mk(c,'strong',(x.track||'Unknown')+' · '+(x.laps||'?')+' laps · '+(x.weather||'Unknown')+' · '+new Date(x.at).toLocaleString());note(c,flags.length?flags.join(' · '):'No selected issues were observed; absence of a flag is not proof of a clean race.');var off=ex.indexOf(x.id)>=0;cbtn(c,off?'Include in comparisons':'Exclude from comparisons',function(){var list=excluded().filter(function(id){return id!==x.id});if(!off)list.push(x.id);GM_setValue('pll_insight_excluded_v1',list);draw();});});
 } else if(selection.view==='nitro'){
 note(content,'Compare plans within the same track, laps, weather and setup. A plan label describes the intended strategy; yellow dots come from observed nitro events, not a guarantee of the best timing.');
 if(!selection.track)note(content,'Choose a track above to show its map.');
 var planGroups={};entries.forEach(function(e){var g=insightGroups([e])[0],key=g.key,pg=planGroups[key]||(planGroups[key]={group:g,entries:[]});pg.entries.push(e);});
 Object.keys(planGroups).forEach(function(k){var p=planGroups[k],g=insightGroups(p.entries)[0],c=textGroup(content,g,0),uses=0, locations=[];p.entries.forEach(function(e){var d=e.insight||{};uses+=Number(d.nitroEvents)||0;(d.nitroPoints||[]).forEach(function(x){locations.push('L'+x.lap+' '+x.pct.toFixed(1)+'%');});});note(c,'Plan: '+(g.nitro||'not recorded')+' · '+uses+' observed events · '+(locations.slice(0,12).join(', ')||'positions unavailable')+(locations.length>12?' …':''));});
 if(selection.track){var ml=mk(content,'label','Map results ','display:block;margin-top:12px'), ms=mk(ml,'select',null,'background:#1d2128;color:#fff;max-width:100%;padding:5px'), mo=mk(ms,'option','All shown plans');mo.value='';groups.forEach(function(g){var op=mk(ms,'option',insightLabel(g));op.value=g.key;});ms.value=selection.mapKey;ms.addEventListener('change',function(){selection.mapKey=ms.value;draw();});var selectedEntries=selection.mapKey?entries.filter(function(e){return insightKey(e)===selection.mapKey;}):entries;var shape=GM_getValue('pll_track_shape_v1_'+encodeURIComponent(selection.track),null);mapSVG(content,shape,selectedEntries);}
 } else if(selection.view==='suggest'){
 note(content,'Suggestions compare groups with the same track, laps, weather and other known recorded setup fields. At least three timed non-DNF races per group are required; missing settings, traffic and chance can affect results.');
 var suggestions=insightSuggestions(groups);if(!suggestions.length)note(content,'Not enough comparable measured races yet, or a usable setup key was not recorded.');
 suggestions.slice(0,10).forEach(function(s){var c=card(content);mk(c,'strong','Try +1 '+s.inc+' / −1 '+s.dec);note(c,s.winner.track+' · '+s.winner.laps+' laps · '+s.winner.weather+' · '+s.delta.toFixed(3)+'s difference in typical clean lap');note(c,'Faster group: '+s.winner.median.toFixed(3)+'s from '+s.winner.times.length+' timed races; other: '+s.loser.median.toFixed(3)+'s from '+s.loser.times.length+'. DNFs: '+s.winner.dnfs+'/'+s.winner.known+' vs '+s.loser.dnfs+'/'+s.loser.known+'.');
 cbtn(c,'Prepare this test',function(){if(rget().on){ctlNote='Stop the runner before preparing a suggestion.';note(c,ctlNote);return;}if(!RUN.parseKey(s.key)||!Number.isInteger(Number(s.winner.laps))){note(c,'The saved setup or lap count is incomplete.');return;} RUNNER_START_KEY=s.key;COMPARE_SOURCE='custom';CAMPAIGN='engine';COMPARE_ENABLED=true;COMPARE_OFFSETS='0';COMPARE_REPEATS=3;RUNNER_MAP=s.winner.track;RUNNER_ROOM_LAPS=Number(s.winner.laps);DIRECT_RUNS=true;[['startkey',RUNNER_START_KEY],['compare_source','custom'],['campaign','engine'],['compare',true],['compare_offsets','0'],['compare_repeats',3],['map',RUNNER_MAP],['room_laps',RUNNER_ROOM_LAPS],['direct',true]].forEach(function(p){GM_setValue('pll_run_'+p[0],p[1]);});ctlNote='Suggested single-setup test prepared. Review Settings, then Start new to preview.';note(c,ctlNote);});
 });
 } else {
 var report=GM_getValue('pll_last_comparison_report_v1',null);if(!report||!report.sessionId){note(content,'No completed campaign report on this browser yet.');return;}
 var session=GM_getValue('pll_comparison_records_'+report.sessionId,[]);if(!Array.isArray(session))session=[];var pending=readRunQueue().filter(function(j){return (j.summaries||[]).some(function(s){try{return JSON.parse(s.raw||'{}').testContext.sessionId===report.sessionId;}catch(_){return false;}});});
 note(content,'Last completed '+(report.kind||'')+' campaign · '+session.length+'/'+report.total+' qualifying races confirmed · '+session.filter(function(x){return x.dnf===false;}).length+' known finishes · '+pending.length+' pending upload(s) for this campaign · '+session.filter(function(x){return x.dnf===true;}).length+' known DNFs.');
 if(Array.isArray(report.setups))note(content,report.setups.length+' planned setups: '+report.setups.map(function(x){return x.tag+' ('+x.laps+' laps)';}).join(' · '));
 if(session.length<report.total)note(content,'Some confirmed local details are unavailable.');
 var cg=insightGroups(session.filter(function(x){return ex.indexOf(x.id)<0;}));if(!cg.length)note(content,'No locally available qualifying setup details.');var buckets={};cg.forEach(function(g){var k=JSON.stringify([g.track,g.laps,g.weather,g.changed]);(buckets[k]||(buckets[k]=[])).push(g);});Object.keys(buckets).sort().forEach(function(k){var gg=buckets[k];mk(content,'strong',(gg[0].track||'Unknown')+' · '+gg[0].laps+' laps · '+gg[0].weather+(gg[0].changed?' · weather changed':''),'display:block;margin-top:12px');gg.forEach(function(g,i){textGroup(content,g,i+1);});});
 note(content,'Comparisons exclude races you marked as excluded. Pending results have not been counted as confirmed.');
 }
 }
 draw();
}

 var fullMain=null, fullProgressBar=null, fullNitroButton=null, fullQuick=null, fullQuickText=null, fullQuickButton=null, fullQuickSig='';
 function uploadStatus() {
 var q=readRunQueue(),problem=q.filter(function(j){return ['waiting','review','uncertain','needs-data'].indexOf(j.state)>=0;})[0];
 if(problem&&problem.state==='waiting'&&problem.busy)return {label:'Sheet busy',detail:'The sheet was busy. This race result will be sent again shortly.',pending:q.length};
 if(problem)return {label:'Needs attention',detail:(problem.reason||'A race upload needs attention')};
 if(q.length)return {label:q.some(function(j){return j.state==='inflight';})?'Sending':'Queued',detail:'',pending:q.length};
 var text=[appStatus,runStatus].filter(Boolean).join(' · ');
 if(/rejected|failed|offline|unavailable|not configured|unconfirmed|could not/i.test(text))return {label:'Needs attention',detail:text};
 if(/sending|checking/i.test(text))return {label:'Sending',detail:''};
 if(/saved|written|already/i.test(appStatus))return {label:'Saved',detail:''};
 return {label:appConfigured()?'Ready to send':'Not configured',detail:appConfigured()?'':'Set the sheet connection in Settings'};
 }
 function nitroDisplay() {
 var r=rget(),p=r.on&&r.stage==='racing'&&rec&&!done&&r.plan&&r.plan.nitro;
 if(p){
 if(p.mode==='off')return 'Campaign plan: off';
 if(campaignNitroPending && Date.now()-campaignNitroPending>5000)return 'Campaign activation unconfirmed';
 if(campaignNitroPending)return 'Campaign activation sent; awaiting confirmation';
 if(campaignNitroConfirmed)return 'Campaign: last activation confirmed';
 if(!eligibleNitroRace(rec.hello,'runner'))return 'Campaign paused: ranked race';
 if(r.compare&&(!r.verified||r.skipCount))return 'Campaign waiting for setup verification';
 var ctx=raceCtx();if(!ctx)return 'Campaign waiting for live race data';if(!Number.isFinite(ctx.charges))return 'Campaign waiting for charge data';if(!(ctx.charges>0))return 'Campaign: no nitro charges available';
 return 'Campaign '+p.mode+': waiting for its trigger';
 }
 if(done&&campaignNitroPending)return Date.now()-campaignNitroPending>5000?'Last campaign activation unconfirmed':'Campaign activation sent; awaiting confirmation';
 if(done&&campaignNitroConfirmed)return 'Campaign: last activation confirmed';
 if(nitroLearning)return nitroStatus.replace(/^Nitro\s*:?\s*/i,'');
 if(nitroMode==='off')return nitroStatus==='Nitro off'?'Off':nitroStatus.replace(/^Nitro\s*:?\s*/i,'');
 if(nitroPending&&Date.now()-nitroPending.at>5000)return 'Activation unconfirmed';
 if(nitroPending)return 'Sent; awaiting confirmation';
 if(nitroRaceBlocked)return nitroStatus.replace(/^Nitro\s*:?\s*/i,'');
 if(!rec||done||!eligibleNitroRace(rec.hello,'test'))return 'Waiting for a private race';
 if(!lastMessage||Date.now()-lastMessage>5000)return 'Waiting for live race data';
 if(!nitroTarget)return 'Final straight unavailable';
 if(!validNitroCommand(GM_getValue('pll_nitro_command_v1',null)))return 'Learn nitro before using Test mode';
 if(/^Nitro confirmed/i.test(nitroStatus))return nitroStatus.replace(/^Nitro\s*:?\s*/i,'');
 if(/skipped|unavailable|unconfirmed|could not/i.test(nitroStatus))return nitroStatus.replace(/^Nitro\s*:?\s*/i,'');
 if(!raceLivePhase())return 'Waiting for the race to start';
 var charge=value('nitro',true),pit=value('pit',true);if(!Number.isFinite(charge))return 'Waiting for charge data';if(charge<1)return 'No nitro charges available';if(pit===null)return 'Waiting for pit status';if(pit!==0)return 'Waiting to leave the pit';
 return 'Waiting for the final straight';
 }
 function refreshQuickResults(state) {
 var report=GM_getValue('pll_last_comparison_report_v1',null), ex=GM_getValue('pll_insight_excluded_v1',[]);if(!Array.isArray(ex))ex=[];
 if(!report||!report.sessionId||state.on||state.paused){fullQuick.style.display='none';fullQuickSig='';return;}
 var entries=GM_getValue('pll_comparison_records_'+report.sessionId,[]);if(!Array.isArray(entries))entries=[];
 var sig=report.sessionId+'|'+entries.length+'|'+JSON.stringify(ex);if(sig===fullQuickSig)return;fullQuickSig=sig;
 var included=entries.filter(function(x){return ex.indexOf(x.id)<0;}),groups=insightGroups(included),buckets={};
 groups.forEach(function(g){var k=JSON.stringify([g.track,g.laps,g.weather,g.changed]);(buckets[k]||(buckets[k]=[])).push(g);});
 var first=Object.keys(buckets).sort(function(a,b){return buckets[b].reduce(function(n,g){return n+g.entries.length;},0)-buckets[a].reduce(function(n,g){return n+g.entries.length;},0);})[0],lines=[];
 lines.push(entries.length+'/'+report.total+' confirmed · '+entries.filter(function(e){return e.dnf===true;}).length+' known DNF(s)');
 if(first){var bucket=buckets[first].filter(function(g){return g.median!==null;});if(bucket.length){lines.push((bucket[0].track||'Unknown')+' · '+bucket[0].laps+' laps · '+bucket[0].weather+(bucket[0].changed?' (changed)':''));bucket.slice(0,2).forEach(function(g,i){lines.push((i+1)+'. '+insightLabel(g)+' · '+g.median.toFixed(3)+'s ('+g.times.length+' timed race'+(g.times.length===1?'':'s')+(g.times.length<3?', few samples':'')+')');});} }
 if(entries.length<report.total)lines.push('Some local race details are unavailable.');
 fullQuickText.textContent=lines.join('\n');fullQuick.style.display='';
 }
 function openRunnerLog() {
 var overlay=mk(document.body,'div',null,'position:fixed;inset:0;z-index:2147483647;background:#000b;display:flex;align-items:center;justify-content:center;font:13px system-ui');overlay.setAttribute('data-pll-ui','1');
 var box=mk(overlay,'div',null,'background:#12151b;color:#f4f5f8;border:1px solid #39434e;border-radius:14px;padding:16px;width:500px;max-width:calc(100vw - 30px);max-height:80vh;overflow:auto;box-sizing:border-box');
 mk(box,'strong','Runner log','font-size:17px');var lg=(rget().log||[]).slice(-30);
 if(!lg.length)mk(box,'div','No recent runner issues.','margin:12px 0;color:#aeb7c2');
 lg.forEach(function(e){mk(box,'div',new Date(e.at).toLocaleString()+' · '+e.kind+': '+e.why,'margin-top:8px;color:#c4ccd3;overflow-wrap:anywhere');});
 cbtn(box,'Close',function(){overlay.remove();});
 }
  function buildCtl() {
 ctl=mk(null,'div',null,'position:fixed;left:12px;bottom:12px;z-index:2147483647;font:13px/1.45 system-ui;color:#f4f5f8;background:#12151b;border:1px solid #30343d;border-radius:14px;padding:14px;width:350px;max-width:calc(100vw - 30px);box-sizing:border-box;box-shadow:0 12px 40px #0009');ctl.setAttribute('data-pll-ui','1');
 var head=mk(ctl,'div',null,'display:flex;justify-content:space-between;align-items:center;gap:8px');mk(head,'strong','PLL Assistant','font-size:16px');ctlChip=mk(head,'span','OFF','border-radius:12px;padding:3px 9px;background:#272b33;color:#c2c5cc;font-size:10px;font-weight:700');
 ctlBody=mk(ctl,'div',null,'margin-top:10px');ctlStatus=mk(ctlBody,'div','','font-weight:650;word-break:break-word');ctlProgress=mk(ctlBody,'div','','color:#c4ccd3;font-size:12px;margin-top:5px;word-break:break-word');ctlLast=mk(ctlBody,'div','','color:#8f9ba9;font-size:11px;margin-top:4px;word-break:break-word');
 var bar=mk(ctlBody,'div',null,'height:6px;border-radius:4px;background:#303740;margin-top:9px;overflow:hidden');fullProgressBar=mk(bar,'div',null,'height:100%;width:0;background:#48dc8a;border-radius:4px');
 ctlSheet=mk(ctlBody,'div','','color:#aeb7c2;font-size:12px;margin-top:9px;word-break:break-word');ctlNoteEl=mk(ctlBody,'div','','color:#edc36b;font-size:12px;margin-top:5px;word-break:break-word;white-space:pre-line');ctlNoteEl.setAttribute('role','status');
 fullQuick=mk(ctlBody,'div',null,'display:none;border-top:1px solid #30343d;margin-top:10px;padding-top:8px');mk(fullQuick,'strong','Last completed test','font-size:12px');fullQuickText=mk(fullQuick,'div','','white-space:pre-line;font-size:11px;color:#c4ccd3;margin-top:4px;overflow-wrap:anywhere');fullQuickButton=cbtn(fullQuick,'View full results',function(){openInsights('complete');});
 var actions=mk(ctlBody,'div',null,'display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:10px');
 fullMain=cbtn(actions,'Start test',function(){var r=rget();if(r.on){var resumable=!!r.compare&&!r.dry&&!campaignFinished(r);rstop(resumable?'paused by you; the current race continues':'stopped by you; the current race continues');ctlNote=resumable?'Runner paused. Finish any active race before resuming.':'Runner stopped. The current race continues.';}else if(r.paused){runnerResume(false);}else{ctlNote='';openCampaignPreview();}});
 cbtn(actions,'Settings',openSettings);cbtn(actions,'Results',function(){openInsights();});
 fullNitroButton=cbtn(actions,'Nitro: Off',function(){cycleNitroMode();if(/^Learning:|^Nitro learned|^Could not save/.test(ctlNote))ctlNote='';});fullNitroButton.title='The separate private-race control. A test campaign uses its own nitro plan.';
 var menu=mk(actions,'details',null,'position:relative');mk(menu,'summary','Menu ▾','cursor:pointer;list-style:none;border:1px solid #4a4f5a;border-radius:8px;padding:5px 10px;background:#1d2128');
 var items=mk(menu,'div',null,'position:absolute;left:0;bottom:34px;text-align:left;background:#171b21;border:1px solid #39434e;border-radius:10px;padding:7px;min-width:170px;max-height:60vh;overflow:auto;box-shadow:0 8px 26px #000b');
 function action(label,fn){var b=cbtn(items,label,function(){menu.open=false;fn();});b.style.display='block';b.style.width='100%';b.style.textAlign='left';}
 action('Learn nitro',function(){beginNitroLearning();ctlNote=nitroStatus;});
 action('Start a new test',function(){var r=rget();if(r.on){ctlNote='Pause the active test first.';return;}if(r.paused&&!confirm('Start a new test instead of resuming the paused one?'))return;openCampaignPreview();});
 var extra=mk(items,'details',null,'margin:5px 0 2px;color:#aeb7c2');mk(extra,'summary','More tools','cursor:pointer;padding:5px');
 function tool(label,fn){var b=cbtn(extra,label,function(){menu.open=false;fn();});b.style.display='block';b.style.width='100%';b.style.textAlign='left';}
 tool('Dry run',function(){if(rget().on){ctlNote='Pause the runner first.';return;}ctlNote='';runnerStart(true);});tool('Test sheet',function(){ctlNote='Testing the sheet connection…';testConnection(function(m){ctlNote=m;refreshCtl();});});tool('Retry unfinished',function(){runnerResume(true);});tool('Retry upload',retryQueuedRun);tool('Save pending backup',savePendingBackup);tool('Delete pending',deletePendingRuns);
 tool('Send current race',function(){if(rec)deliver(rec,true);else ctlNote='No race is recorded yet.';});tool('Save race file',function(){if(rec)save();else ctlNote='No race is recorded yet.';});
 tool('Map guide',function(){GM_setValue('pll_guide_open',true);try{var mg=document.querySelector('details[data-section=mapguide]');if(mg)mg.open=true;}catch(_){}openFullRaceDetails();loadMapGuide(true);ctlNote='Reading the map guide in race details.';});tool('Rebuild history',function(){rebuildHistory(false);});tool('Runner log',openRunnerLog);
  }
  function refreshCtl() {
 if(!ctl)return;var state=rget(),on=!!state.on,paused=!!state.paused;
 ctlChip.textContent=on?'RUNNING':paused?'PAUSED':'OFF';ctlChip.style.background=on?'#163d2a':'#272b33';ctlChip.style.color=on?'#63f6a0':'#c2c5cc';
 fullMain.textContent=on?(state.compare&&!state.dry?'Pause test':'Stop test'):paused?'Resume test':'Start test';fullNitroButton.textContent=nitroModeLabel();
 ctlStatus.textContent=(RUNNER_MAP||'Choose a map in Settings')+(state.compare&&state.compare.kind?' · '+state.compare.kind+' test':'');ctlProgress.textContent=comparisonProgress(state)||(on?runnerStatus:paused?'Test paused':'Ready when you are');ctlLast.textContent=on?runnerStatus:'';
 var total=state.compare&&Number(state.compare.total),completed=state.compare?doneCount(state):0;fullProgressBar.style.width=total>0?Math.max(0,Math.min(100,completed/total*100))+'%':'0%';
 var upload=uploadStatus();ctlSheet.textContent='Spreadsheet: '+upload.label+(upload.pending?' · '+upload.pending+' pending':'');
 var alerts=[];function alertOnce(v){if(v&&alerts.indexOf(v)<0)alerts.push(v);}
 if(upload.detail)alertOnce(upload.detail);if(!on&&paused)alertOnce(state.lastReason||'Test paused');else if(!on&&/^stopped: /.test(runnerStatus)&&!/^stopped: (stopped|paused) by you/.test(runnerStatus))alertOnce('Runner '+runnerStatus);   // why the runner stopped stays on screen (5.7 hid it unless a campaign was paused)
 var ns=nitroDisplay();if(/unconfirmed|could not|unavailable|blocked|paused|skipped/i.test(ns))alertOnce('Nitro: '+ns);
 if(rec&&!done&&lastMessage&&Date.now()-lastMessage<=5000){var estimate=tyreEstimate();if(estimate&&estimate.reached)alertOnce('Tyre wear 100 reached; check tyres.');else if(estimate&&estimate.laps<=1)alertOnce('Tyres may reach wear 100 within a lap.');if(warnCache.length)alertOnce(warnCache[0]);var wx=value('wx',false),forecast=wx&&wx.out||{};if(typeof forecast.next==='string'&&forecast.next&&forecast.next!==forecast.now)alertOnce('Weather change forecast: '+forecast.next+'.');}
 if(on&&automationStatus)alertOnce(automationStatus);if(ctlNote)alertOnce(ctlNote);
 ctlNoteEl.textContent=alerts.join('\n');ctlNoteEl.style.display=alerts.length?'':'none';refreshQuickResults(state);
  }
  function openSettings() {
    if (modal) { modal.remove(); modal = null; return; }
    var c = cfg();
    var fields = [
      ["url", "Sheet web app URL (Apps Script, ends in /exec)", c.url], ["key", "Upload key (same as the UPLOAD_KEY script property)", c.key], ["label", "Your name (optional)", c.label],
 ["map", "Map to test, exactly as its tab is named in PLLRanked (blank = runner off)", RUNNER_MAP], ["startkey", "Custom baseline setup key (four-lap races may leave all four pit crew fields blank)", RUNNER_START_KEY],
      ["chassis", "Chassis when the plan row has none: formula or v1 capsule", RUNNER_CHASSIS], ["changes", "Changes during the race (optional), e.g. 3:pace=push;4:defend=on", RUNNER_CHANGES],
      ["seats", "Player seats in the test room (1 = only this account)", String(RUNNER_SEATS)], ["bots", "AI cars in the room (blank = game default)", RUNNER_BOTS], ["max", "Maximum races in normal sheet-plan mode (not comparison mode)", String(RUNNER_MAX_RACES)],
      ["points", "Standard setup points: car/driver/crew (must match the room)", RUNNER_POINTS],
      ["room_laps", "New comparison room laps (used for custom baseline or when the sheet has no lap count)", String(RUNNER_ROOM_LAPS)],
      ["campaign", "Test campaign: sheet (the sheet's own plan), engine, modes, tactics, tyres, chassis, driver, crew, pit, nitro, wet, all (the first four kinds) or full (everything)", CAMPAIGN],
      ["compare_source", "Comparison baseline: sheet or custom (custom uses the setup key above)", COMPARE_SOURCE],
      ["compare_repeats", "Races per setup, from 1 to 20", String(COMPARE_REPEATS)],
      ["compare_offsets", "Engine changes in order; handling changes by the opposite amount", COMPARE_OFFSETS],
      ["campaign_laps", "Race lengths for the tyre campaign (a room is made for each), like 4,6,8,10", CAMPAIGN_LAPS]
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
      if (rget().on) { msg.textContent = "Stop the runner before changing settings."; return; }
      if (v.points && !/^\d+\s*\/\s*\d+\s*\/\s*\d+$/.test(v.points)) { msg.textContent = "Standard setup points are three numbers like 12/18/8 (car/driver/crew)."; return; }
      v.campaign = v.campaign.toLowerCase(); v.compare_source = v.compare_source.toLowerCase();
      var roomLaps = Number(v.room_laps);
      if (!Number.isInteger(roomLaps) || roomLaps < 1 || roomLaps > 50) { msg.textContent = "New room laps must be a whole number from 1 to 50; the game may apply a smaller limit."; return; }
      var n = Number(v.compare_repeats);
      if (CAMPAIGNS.indexOf(v.campaign) < 0 || ["sheet", "custom"].indexOf(v.compare_source) < 0 || !Number.isInteger(n) || n < 1 || n > 20 || !parseCompareOffsets(v.compare_offsets)) { msg.textContent = "Campaign is one of " + CAMPAIGNS.join(", ") + "; baseline is sheet or custom; 1–20 repeats; engine changes are distinct whole numbers from -9 to +9."; return; }
      if (!parseLapList(v.campaign_laps)) { msg.textContent = "Race lengths are whole numbers from 1 to 50 separated by commas, like 4,6,8,10 (at most 8)."; return; }
      if ((v.campaign === "engine" || v.campaign === "all" || v.campaign === "full") && v.compare_source === "custom") { var check = comparisonKeys(v.startkey, parseCompareOffsets(v.compare_offsets)); if (check.error) { msg.textContent = check.error; return; } }
      GM_setValue("pll_run_room_laps", roomLaps); RUNNER_ROOM_LAPS = roomLaps;
      GM_setValue("pll_run_campaign", v.campaign); GM_setValue("pll_run_campaign_laps", v.campaign_laps); GM_setValue("pll_run_compare", v.campaign !== "sheet"); GM_setValue("pll_run_compare_source", v.compare_source); GM_setValue("pll_run_compare_repeats", n); GM_setValue("pll_run_compare_offsets", v.compare_offsets);
      CAMPAIGN = v.campaign; CAMPAIGN_LAPS = v.campaign_laps; COMPARE_ENABLED = v.campaign !== "sheet"; COMPARE_SOURCE = v.compare_source; COMPARE_REPEATS = n; COMPARE_OFFSETS = v.compare_offsets;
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
  try { refreshCtl(); } catch (_) {}   // draw the real state at once (a paused campaign says Resume, not Start)
  setInterval(refreshCtl, 1000);
  GM_registerMenuCommand("Test runner: dry run (set up the lobby, do not start)", function () { runnerStart(true); });
 GM_registerMenuCommand("Test runner: start", function () { openCampaignPreview(); });
  GM_registerMenuCommand("Test runner: stop", function () { rstop("stopped by you"); });
  GM_registerMenuCommand("Retry pending race upload", retryQueuedRun);
  GM_registerMenuCommand("Save pending race backup", savePendingBackup);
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
    if (!panel) {
      panel = document.createElement("div");
      panel.setAttribute("data-pll-ui", "1");
      panel.addEventListener("pointerdown", function () { panelInteractionAt = Date.now(); });
      panel.style.cssText = "position:fixed;right:12px;bottom:55px;z-index:2147483646;padding:18px;background:#10151a;color:#f4f5f8;border:1px solid #39434e;border-radius:16px;width:360px;max-width:calc(100vw - 30px);max-height:75vh;overflow:auto;box-sizing:border-box;font:13px/1.45 system-ui;box-shadow:0 12px 40px #0009";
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
 }).join(" \x20");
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
  // Extrapolate only from this tyre stint. The target of 100 is a reference
  // observed in recordings; it has not been verified as a tyre failure point.
  function sampleWear(m) {
    var h = rec && rec.hello, idx = h && h.myIdx;
    var length = h && h.track && h.track.length;
    var wear = value("wear", true), tyre = value("tyre", true), pit = value("pit", true);
    var distance = Number.isInteger(idx) && Array.isArray(m.s) ? m.s[idx] : null;
    var tick = m.tick, last = wearHistory[wearHistory.length - 1];
    if (!Number.isFinite(length) || length <= 0 || !Number.isFinite(distance) ||
        !Number.isFinite(tick) || !Number.isFinite(wear) || wear < 0 || wear > 100 || tyre == null) {
      wearHistory = []; return;
    }
    if (pit !== null && pit !== 0) { wearHistory = []; return; }
    if (last && (tyre !== last.tyre || wear < last.wear || distance < last.distance || tick <= last.tick || Date.now() - last.at > 5000)) wearHistory = [];
    wearHistory.push({ tick: tick, distance: distance, wear: wear, tyre: tyre, at: Date.now() });
    if (wearHistory.length > 600) wearHistory.shift();
  }
  function tyreEstimate() {
    var current = value("wear", true), length = rec && rec.hello && rec.hello.track && rec.hello.track.length;
    if (!Number.isFinite(current) || !Number.isFinite(length) || length <= 0 || !wearHistory.length) return null;
    var end = wearHistory[wearHistory.length - 1];
    if (Date.now() - end.at > 5000 || current < end.wear || current - end.wear > 3) return null;
    if (current >= 100) return { reached: true };
    var start = end;
    for (var i = wearHistory.length - 2; i >= 0; i--) {
      var p = wearHistory[i];
      if ((end.distance - p.distance) / length > 1 || end.at - p.at > 120000) break;
      start = p;
    }
    var laps = (end.distance - start.distance) / length, delta = end.wear - start.wear;
    if (laps < 0.3 || delta < 2) return null;
    var remaining = (100 - current) * laps / delta;
    if (!Number.isFinite(remaining) || remaining < 0) return null;
    return { laps: remaining, rate: delta / laps };
  }
  function wearAccuracyKey(tyre) {
    var h = rec && rec.hello || {}, track = h.track && (h.track.slug || h.track.name) || h.trackSlug;
    return track && tyre != null ? String(track).toLowerCase() + "|" + String(tyre) : "";
  }
  function wearAccuracy(tyre) {
    try {
      var data = GM_getValue("pll_wear_accuracy_v1", {}), a = data && data[wearAccuracyKey(tyre)];
      if (!Array.isArray(a)) return null;
      var valid = a.filter(function (n) { return Number.isFinite(n) && n >= 0; });
      if (!valid.length) return null;
      return { n: valid.length, mean: valid.reduce(function (x, y) { return x + y; }, 0) / valid.length };
    } catch (_) { return null; }
  }
  // One forecast per observed stint, captured between wear 50 and 80. Compare it
  // only if this same stint actually reaches raw wear 100; pit/tyre resets discard it.
  function trackWearAccuracy() {
    if (!wearHistory.length) { wearPrediction = null; return; }
    if (wearHistory.length === 1) wearPrediction = null;
    var end = wearHistory[wearHistory.length - 1], h = rec && rec.hello, length = h && h.track && h.track.length;
    if (!Number.isFinite(length) || length <= 0) return;
    if (wearPrediction && !wearPrediction.done && end.wear >= 100) {
      var error = Math.abs(end.distance - wearPrediction.target) / length;
      if (Number.isFinite(error) && error <= 50) {
        try {
          var data = GM_getValue("pll_wear_accuracy_v1", {});
          if (!data || typeof data !== "object" || Array.isArray(data)) data = {};
          var values = Array.isArray(data[wearPrediction.key]) ? data[wearPrediction.key] : [];
          data[wearPrediction.key] = values.concat([error]).slice(-30); GM_setValue("pll_wear_accuracy_v1", data);
        } catch (_) {}
      }
      wearPrediction.done = true; return;
    }
    if (!wearPrediction && end.wear >= 50 && end.wear <= 80) {
      var estimate = tyreEstimate(), key = wearAccuracyKey(end.tyre);
      if (estimate && Number.isFinite(estimate.laps) && key) wearPrediction = { key: key, target: end.distance + estimate.laps * length, done: false };
    }
  }
  function mapGuidePanel(panel, element, row, open) {   // the "Map guide" section: all recorded maps, then the chosen map's best build, tyres per race length, modes and weather
    var box = element(panel, "details", "", "margin-top:12px;color:#d7dde3");
    box.setAttribute("data-section", "mapguide"); box.open = open;
    element(box, "summary", "Map guide · recorded maps and best setups", "cursor:pointer;font-weight:700;color:#9da9b5");
    if (!open) return;
    loadMapGuide(false);
    if (mapGuideStatus && !mapGuide) { row(box, "Status", mapGuideStatus); return; }
    if (!mapGuide) return;
    var maps = mapGuide.maps || [], g = mapGuide.guide;
    if (mapGuideStatus) row(box, "Status", mapGuideStatus);
    element(box, "div", "ALL RECORDED MAPS (" + maps.length + ")", "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1px;margin:10px 0 2px");
    maps.slice(0, 14).forEach(function (m) {
      var best = (m.tyres || []).map(function (t) { return t.best ? t.laps + ": " + t.best : t.laps + ": –"; }).join(" · ");
      var line = element(box, "div", "", "padding:5px 0;border-bottom:1px solid #292f38;line-height:1.35" + (g && g.map === m.map ? ";color:#f4f6f8" : ""));
      element(line, "div", m.map + " · " + m.runs + " runs · " + m.races + " races", "font-weight:650");
      element(line, "div", "laps seen " + ((m.laps || []).join(", ") || "–") + (m.weather && m.weather.length ? " · weather " + m.weather.join(", ") : ""), "color:#aeb7c2;font-size:11px");
      element(line, "div", "best tyre by race length: " + best, "color:#aeb7c2;font-size:11px");
    });
    if (maps.length > 14) element(box, "div", "+" + (maps.length - 14) + " more in the sheet's Map guide tab", "color:#8f9ba9;font-size:11px;padding:4px 0");
    if (!g) { element(box, "div", "No recorded runs for " + (mapGuideMap || "this map") + " yet.", "color:#8f9ba9;font-size:11px;margin-top:8px"); return; }
    element(box, "div", g.map.toUpperCase() + " · " + g.runs + " runs", "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1px;margin:12px 0 2px");
    if (g.best) {
      var b = g.best, stat = function (a) { return (a || []).join("/"); };
      row(box, "Best build", "car " + stat(b.car) + " · driver " + stat(b.driver) + " · crew " + stat(b.crew));
      row(box, "Tyre / fuel / chassis", (b.tyre || "?") + " · " + (b.fuelLaps || "default") + " · " + (b.chassis || "?"));
      row(box, "Strategy / pace / defend", (b.strategy || "–") + " / " + (b.pace || "–") + " / " + (b.defend || "–"));
      row(box, "Result vs the field", sgn2(b.median) + " s per race · " + b.n + " run(s)" + (b.thin ? " (few)" : ""));
    } else row(box, "Best build", "Not enough repeated runs yet");
    element(box, "div", "TYRES BY RACE LENGTH", "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1px;margin:10px 0 2px");
    (g.tyres || []).filter(function (t) { return t.runs > 0 || [4, 6, 8, 10].indexOf(t.laps) >= 0; }).forEach(function (t) {
      row(box, t.laps + " laps", t.runs ? (t.best ? t.best + " (" + t.verdict + ")" : "no clear tyre") + " · " + t.runs + " runs" : "no runs yet");
      (t.rows || []).forEach(function (r) { element(box, "div", r.tyre + " " + sgn2(r.delta) + " s · n=" + r.n + (r.wear != null ? " · wear " + r.wear + "%" : "") + (r.pitted != null ? " · pitted " + r.pitted + "%" : ""), "color:#aeb7c2;font-size:11px;padding:1px 0 1px 10px"); });
    });
    var modes = (g.modes || []).filter(function (m) { return m.rows && m.rows.length; });
    if (modes.length) element(box, "div", "MODES", "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1px;margin:10px 0 2px");
    modes.forEach(function (m) { row(box, m.name, m.rows.length > 1 ? (m.best || "?") + " (" + m.verdict + ") · " + m.rows.map(function (r) { return r.v + " " + sgn2(r.delta) + " n=" + r.n; }).join(", ") : "only " + m.rows[0].v + " tested"); });
    if ((g.lapWeather || []).length || (g.changes || []).length) element(box, "div", "WEATHER", "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1px;margin:10px 0 2px");
    (g.lapWeather || []).forEach(function (w) { row(box, w.state + " laps", (w.best ? w.best + " best · " : "") + w.rows.map(function (r) { return r.tyre + " " + sgn2(r.perLap) + " s/lap (" + r.laps + ")"; }).join(", ")); });
    (g.changes || []).forEach(function (c) { row(box, c.path.replace(/>/g, " → "), (c.best ? c.best + " best · " : "") + c.rows.map(function (r) { return r.tyre + " " + sgn2(r.delta) + " n=" + r.n; }).join(", ")); });
    element(box, "div", "Seconds are against the other cars in the same races (negative is faster). Weather cannot be forced, so weather results come only from races where it happened.", "color:#8f9ba9;font-size:11px;line-height:1.4;margin-top:8px");
  }
  var panelSig = "", panelBuiltAt = 0, panelEl = null;
 var simpleReadouts=null, simpleDetails=null, simpleDetailPanel=null, simplePositions=[];
 function simpleTrack(m) {
 var h=rec&&rec.hello||{},len=Number((h.track||{}).length),a=m&&m.s;
 if(!(len>0)||!Array.isArray(a))return;
 a.forEach(function(pos,i){if(!Number.isFinite(pos))return;var prev=simplePositions[i]||{last:null,offset:0};if(prev.last!==null&&pos<prev.last-len/2)prev.offset+=len;prev.last=pos;prev.distance=pos+prev.offset;simplePositions[i]=prev;});
 }
 function openFullRaceDetails() {
 if(!mount())return;if(!simpleReadouts)updatePanel();
 if(simpleDetails){simpleDetails.open=true;panelInteractionAt=0;panelSig="";updateDetailedPanel(simpleDetailPanel);}
 }
  function updatePanel() {
 if(!mount()||document.hidden)return;
 if(!simpleReadouts){
 panel.style.cssText="position:fixed;right:12px;bottom:12px;z-index:2147483646;padding:14px;background:#10151a;color:#f4f5f8;border:1px solid #39434e;border-radius:14px;width:340px;max-width:calc(100vw - 30px);max-height:75vh;overflow:auto;box-sizing:border-box;font:13px/1.45 system-ui;box-shadow:0 12px 40px #0009";
 var hd=mk(panel,"div",null,"display:flex;justify-content:space-between;gap:8px;align-items:center");mk(hd,"strong","Race","font-size:15px");var chip=mk(hd,"span","Waiting","color:#aeb7c2;font-size:11px");
 var track=mk(panel,"div","Waiting for a race","color:#aeb7c2;margin-top:6px");
 var grid=mk(panel,"div",null,"display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px");
 function stat(label){var box=mk(grid,"div",null,"");mk(box,"div",label,"font-size:11px;color:#9baab1");return mk(box,"div","—","font-weight:700;font-size:15px;margin-top:2px");}
 var pos=stat("Position (estimated)"),lap=stat("Lap"),tyre=stat("Tyres to wear 100"),fuel=stat("Fuel");
 var nitroLine=mk(panel,"div","Nitro: Off","border-top:1px solid #30343d;margin-top:12px;padding-top:10px;color:#c4ccd3;font-size:12px;overflow-wrap:anywhere");
 mk(panel,"div","Tyre life is estimated to wear 100, a reference point.","color:#8f9ba9;font-size:11px;margin-top:6px");
 simpleDetails=mk(panel,"details",null,"margin-top:12px;color:#aeb7c2");mk(simpleDetails,"summary","Show details","cursor:pointer;font-weight:650");simpleDetailPanel=mk(simpleDetails,"div",null,"margin-top:10px");
 simpleDetails.addEventListener("toggle",function(){if(simpleDetails.open){panelInteractionAt=0;panelSig="";updateDetailedPanel(simpleDetailPanel);}});
 simpleReadouts={chip:chip,track:track,pos:pos,lap:lap,tyre:tyre,fuel:fuel,nitro:nitroLine};
 }
 var h=rec&&rec.hello||{},live=!!rec&&!done&&!!lastMessage&&Date.now()-lastMessage<=5000,r=simpleReadouts;
 r.chip.textContent=!rec?"Waiting":done?"Finished":live?"Live":"Paused";
 r.chip.style.color=live?"#63f6a0":"#aeb7c2";
 r.track.textContent=rec?((h.track&&h.track.name)||h.trackSlug||"Unknown track"):"Waiting for a race";
 r.pos.textContent="—";r.lap.textContent="—";r.tyre.textContent="—";r.fuel.textContent="—";
 r.nitro.textContent="Nitro: "+nitroDisplay();
 if(live){
 var idx=h.myIdx,len=Number((h.track||{}).length),me=simplePositions[idx];
 if(Number.isInteger(idx)&&me&&Number.isFinite(me.distance)&&len>0){
 var total=Number(h.laps),lap=Math.floor(me.distance/len)+1;if(Number.isInteger(total)&&total>0)lap=Math.min(total,lap);r.lap.textContent=lap+(Number.isInteger(total)&&total>0?"/"+total:"");
 var dnf={};(rec.events||[]).forEach(function(e){if(e&&String(e.type||"").toLowerCase()==="dnf"&&Number.isInteger(e.racerIdx))dnf[e.racerIdx]=true;});
 var others=simplePositions.filter(function(p,i){return p&&Number.isFinite(p.distance)&&!dnf[i];});if(!dnf[idx]&&others.length>0)r.pos.textContent="~P"+(1+others.filter(function(p){return p.distance>me.distance;}).length);
 }
 var estimate=tyreEstimate(),f=value("fuel",true),wx=value("wx",false),out=wx&&wx.out||{};
 r.tyre.textContent=estimate?(estimate.reached?"100 reached":"~"+estimate.laps.toFixed(1)+" laps"):"Learning";
 r.fuel.textContent=Number.isFinite(f)?String(f)+" laps":"Unknown";
 if(Date.now()-warnAt>3000){warnCache=gameWarnings();warnAt=Date.now();}
 }
 if(simpleDetails.open)updateDetailedPanel(simpleDetailPanel);
 }


 function updateDetailedPanel(panel) {
 if (!mount() || document.hidden || Date.now() - panelInteractionAt < 1500 || (document.activeElement && panel.contains(document.activeElement) && document.activeElement.tagName === "SELECT")) return;
 var reportOpen = !!(panel.querySelector("details[data-section=report]") || {}).open, uploadsOpen = !!(panel.querySelector("details[data-section=uploads]") || {}).open;
    var rs0 = rget(), rn = recentTests();   // nothing on the panel changes while none of these do, so an idle panel is not rebuilt every 750 ms
    var sig = [rec ? rec.n : -1, done ? 1 : 0, !!rec && !done && !!lastMessage && Date.now() - lastMessage <= 5000 ? 1 : 0, appStatus, runStatus, runnerStatus, queueSummary(), rs0.on ? 1 : 0, rs0.paused ? 1 : 0, comparisonProgress(rs0), guideStatus, guide ? guide.races : "", mapGuideStatus, mapGuideAt, mapGuideBusy ? 1 : 0, rebuildNote, rn.length ? rn[0].id : "", rn.length, guideMapName(), rec && !done && warnCache.length ? warnCache.join("|") : ""].join("\u0001");
    if (sig === panelSig && panelEl === panel && panel.firstChild && Date.now() - panelBuiltAt < 15000) return;
    panelSig = sig; panelEl = panel; panelBuiltAt = Date.now();
    var oldSetup = panel.querySelector("details[data-section=setup]"), oldHistory = panel.querySelector("details[data-section=history]"), oldMg = panel.querySelector("details[data-section=mapguide]");
    var setupOpen = !!(oldSetup && oldSetup.open), historyOpen = !!(oldHistory && oldHistory.open), mgOpen = oldMg ? !!oldMg.open : GM_getValue("pll_guide_open", false) === true;
    if (oldMg) GM_setValue("pll_guide_open", mgOpen);
    if (rec && !done && Date.now() - warnAt > 3000) { warnCache = gameWarnings(); warnAt = Date.now(); }
    var warnings = rec && !done ? warnCache.slice() : [];
    panel.replaceChildren();
    function element(parent, tag, text, style) {
      var e = document.createElement(tag); e.textContent = text == null ? "" : String(text);
      if (style) e.style.cssText = style; parent.appendChild(e); return e;
    }
    function row(parent, label, val) {
      var r = element(parent, "div", "", "display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:8px 0;border-bottom:1px solid #292f38");
      element(r, "span", label, "color:#aeb7c2;flex:0 0 auto");
      element(r, "span", val, "color:#f4f6f8;font-weight:650;text-align:right;overflow-wrap:anywhere");
    }
    function section(name) { element(panel, "div", name.toUpperCase(), "color:#8f9ba9;font-size:10px;font-weight:750;letter-spacing:1.2px;margin:18px 0 4px"); }
    var h = rec && rec.hello || {}, live = !!rec && !done && !!lastMessage && Date.now()-lastMessage <= 5000;
    var state = !rec ? "Waiting" : done ? "Finished" : live ? "Live" : "Paused";
    var head = element(panel,"div","","display:flex;align-items:center;justify-content:space-between;gap:12px;border-left:3px solid #49e890;padding-left:11px");
    element(head,"strong","PLL Assistant", "font-size:21px;letter-spacing:-.5px;line-height:1.15");
    element(head,"span",state,"font-size:11px;font-weight:700;border-radius:20px;padding:4px 9px;white-space:nowrap;"+(live?"background:#163d2a;color:#63f6a0":"background:#252b33;color:#bbc4cd"));
    element(panel,"div",rget().on ? "TEST RUNNER ACTIVE · CONTROLS ON LEFT" : "RACE ADVISORY · CONTROLS ON LEFT","font-size:10px;letter-spacing:1px;color:"+(rget().on?"#f0c46b":"#8f9ba9")+";margin:10px 0 0");
    section("Race");
    if (!rec) row(panel,"Status","Waiting for race");
    else {
      row(panel,"Track",(h.track && h.track.name)||h.trackSlug||"Unknown");
      if (!live) row(panel,"Status",done?"Race finished":"Telemetry paused or stale");
      else {
        var tyre=value("tyre",true), wear=value("wear",true), pressure=value("press",true), fuel=value("fuel",true), nitro=value("nitro",true), pit=value("pit",true), wx=value("wx",false);
        var out=wx && wx.out || {}, estimate=tyreEstimate();
        row(panel,"Tyre",tyre===null?"Unknown":(tyreNames[tyre]||"Code "+tyre));
        row(panel,"Wear (raw)",show(wear));
        var card=element(panel,"div","","margin:12px 0;padding:12px;border:1px solid #3f8964;border-radius:10px;background:#12291f");
        element(card,"div","ESTIMATED TYRE LIFE","font-size:10px;letter-spacing:1px;font-weight:750;color:#a8dfc0");
        element(card,"div",estimate ? (estimate.reached ? "Wear 100 reached" : "~" + (Math.round(estimate.laps*10)/10).toFixed(1) + " laps to wear 100") : "Learning…","font-size:17px;line-height:1.3;font-weight:750;color:#f4fff8;margin:5px 0");
        element(card,"div",estimate ? "Based on recent wear. 100 is a reference, not a verified failure point." : "Needs recent distance and wear on the same tyres.","font-size:11px;color:#b7cbbc;line-height:1.4");
        var accuracy = wearAccuracy(tyre);
        element(card,"div",accuracy ? ("Past estimates on this track and tyre: average error " + accuracy.mean.toFixed(1) + " laps (" + accuracy.n + " " + (accuracy.n === 1 ? "stint" : "stints") + "). " + (accuracy.n < 3 ? "Few samples. " : "") + "Only stints reaching wear 100 count.") : "Accuracy history: no stints have reached wear 100 yet.","font-size:11px;color:#b7cbbc;line-height:1.4;margin-top:7px");
        row(panel,"Fuel",show(fuel," laps"));
        row(panel,"Pressure",show(pressure,"%"));
        row(panel,"Nitro",show(nitro));
        row(panel,"Pit",pit===null?"Unknown":pit===4?"Pit exit (code 4)":"Code "+pit);
        var weather=wx ? show(out.now==null?null:out.now) : h.v7 && h.v7.weather===false ? "Disabled" : "Unknown";
        row(panel,"Weather",weather);
        if (wx && out.next != null) row(panel,"Forecast",String(out.next)+(Number.isFinite(out.inS) && out.inS>=0?" in "+out.inS+"s":""));
        if (wx) row(panel,"Track line / off (raw)",show(wx.line==null?null:wx.line)+" / "+show(wx.off==null?null:wx.off));
        section("Advice");
        if (wx && typeof out.next === "string" && out.next && out.next !== out.now) warnings.push("Forecast: "+out.next+(Number.isFinite(out.inS) && out.inS>=0?" in about "+out.inS+"s":" expected")+". Check track conditions.");
        if (estimate && !estimate.reached && estimate.laps <= 1) warnings.push("Recent wear projects to 100 in about "+(Math.round(estimate.laps*10)/10).toFixed(1)+" laps. Check tyres and pit options.");
        if (estimate && estimate.reached) warnings.push("Wear has reached the 100 reference. Check your tyres and the game’s guidance.");
        if (Number.isFinite(fuel)) warnings.push("Fuel shows "+fuel+" laps; compare it with the distance remaining.");
        if (wx && out.now === "dry" && (Number(wx.line)>0 || Number(wx.off)>0)) warnings.push("Rain has stopped, but the track may still be wet.");
        if (!warnings.length) warnings.push("Monitor tyres, fuel, weather and the game pit wall.");
        var advice=element(panel,"div","","background:#142a20;border:1px solid #365c48;border-left:3px solid #49e890;border-radius:9px;padding:8px 11px;margin-top:8px");
 warnings.forEach(function(w){ element(advice,"div","• \x20"+w,"padding:4px 0;color:#e6f4eb;line-height:1.4;overflow-wrap:anywhere"); });
      }
      var stats=h.youStats||{}, car=stats.stats||{}, driver=stats.driver||{}, crew=stats.crew||{};
      var setup=element(panel,"details","","margin-top:16px;color:#d7dde3");
      setup.setAttribute("data-section", "setup"); setup.open = setupOpen;
      element(setup,"summary","Starting setup","cursor:pointer;font-weight:700;color:#9da9b5");
      row(setup,"Car",setupLine(car,[["Eng","engine"],["Hdl","handling"],["Aero","aero"],["Rel","reliability"]]));
      row(setup,"Driver",setupLine(driver,[["Pace","pace"],["Focus","focus"],["Ctrl","control"],["Race","racecraft"],["Int","intellect"],["Nerve","nerve"]]));
      row(setup,"Crew",setupLine(crew,[["Tyre","tyreGun"],["Fuel","fuelRig"],["Mech","mechanics"],["Calm","calm"]]));
      row(setup,"Starting tyres / fuel",show(stats.tyres==null?null:stats.tyres)+" / "+show(stats.fuelStart==null?null:stats.fuelStart));
      var history=element(panel,"details","","margin-top:12px;color:#d7dde3");
      history.setAttribute("data-section", "history"); history.open = historyOpen;
      element(history,"summary","League history","cursor:pointer;font-weight:700;color:#9da9b5");
      if (guide) {
        row(history,"Races logged here",guide.races ? guide.races+(guide.laps?" ("+guide.laps+" laps)":"") : "None yet");
        if (guide.record) row(history,"Lap record",guide.record.lap+"s · "+guide.record.racer);
        if (guide.winnerBest != null) row(history,"Winners' best lap (avg)",guide.winnerBest+"s");
        if (guide.podiumStops != null) row(history,"Podium stops (avg)",guide.podiumStops);
        if (guide.topSpeed != null) row(history,"Top speed seen",guide.topSpeed);
        if (guide.mine && guide.mine.races) row(history,"You here",guide.mine.races+" race(s), best "+(guide.mine.best==null?"?":guide.mine.best+"s")+", avg finish "+(guide.mine.avgFinish==null?"?":guide.mine.avgFinish));
      } else row(history,"Status",guideStatus||"Not loaded");
    }
    mapGuidePanel(panel, element, row, mgOpen);
    var recent = recentTests();
    if (recent.length) {
      section("Recent confirmed test results");
      element(panel,"div","Saved on this browser · full race details are also sent to the spreadsheet.","color:#8f9ba9;font-size:11px;line-height:1.4");
      recent.slice(0,3).forEach(function (x) {
        var box = element(panel,"div","","margin-top:9px;padding:9px;border:1px solid #303a42;border-radius:8px;background:#151d21");
        element(box,"div",(x.track || "Unknown track") + " · " + (x.position == null ? "result unknown" : "P" + x.position),"font-weight:700;color:#f4f6f8");
        element(box,"div",(x.laps == null ? "Laps unknown" : x.laps + " laps") + " · " + (x.weather || "Weather unknown") + (x.weatherChanged ? " (changed)" : ""),"color:#b6c2c8;margin-top:3px");
        var st=x.setup||{};
        if (st.Engine != null || st.Handling != null) element(box,"div","Engine " + (st.Engine == null ? "?" : st.Engine) + " · Handling " + (st.Handling == null ? "?" : st.Handling),"color:#b6c2c8;margin-top:3px");
        element(box,"div","Opponents: " + (x.opponents && x.opponents.length ? x.opponents.join(", ") : "Unknown"),"color:#9baab1;margin-top:3px;overflow-wrap:anywhere");
 if (x.dnfReview) {
 var d = x.dnfReview;
 element(box,"div","DNF: " + d.reason + " · " + d.window,"color:#f0c46b;margin-top:5px");
 [ ["Health",d.health], ["Damage",d.damage] ].forEach(function (p) { if (p[1]) element(box,"div",p[0] + " " + p[1].first + " → " + p[1].last + " (range " + p[1].min + "–" + p[1].max + "; " + p[1].samples + " readings)","color:#b6c2c8;margin-top:3px"); });
 }


      });
    }
 var report = element(panel,"details","","margin-top:15px"); report.setAttribute("data-section","report"); report.open = reportOpen;
 element(report,"summary","Compare saved tests","cursor:pointer;font-weight:700;color:#d7dde3");
 {
 var filters = GM_getValue("pll_report_filters_v1", {}); if (!filters || typeof filters !== "object") filters = {};
 [["track","Track"],["laps","Laps"],["weather","Weather"]].forEach(function (f) {
 var vals = recent.map(function (x) { return String(x[f[0]] == null ? "Unknown" : x[f[0]]); }).filter(function (v,i,a) { return a.indexOf(v) === i; }).sort();
 var label = element(report,"label",f[1]+" ","display:block;margin-top:8px;color:#aeb7c2");
 var select = element(label,"select","","background:#1d2128;color:#f4f5f8;border:1px solid #4a4f5a;border-radius:6px;padding:4px");
 var all = element(select,"option","All"); all.value = "";
 vals.forEach(function (v) { var o=element(select,"option",v); o.value=v; });
 select.value = filters[f[0]] || "";
 select.addEventListener("change",function () { filters[f[0]]=select.value; GM_setValue("pll_report_filters_v1",filters); select.blur(); panelInteractionAt=0; panelSig=""; updatePanel(); });
 });
 var filtered = recent.filter(function (x) { return ["track","laps","weather"].every(function (k) { return !filters[k] || String(x[k] == null ? "Unknown" : x[k]) === filters[k]; }); });
 element(report,"div",filtered.length + " confirmed result(s) on this browser. Groups keep track, laps, weather and complete setup separate.","color:#9baab1;margin-top:8px;font-size:11px");
 function showGroup(parent,g) {
 var s=g.setup, avg=g.medians.length ? g.medians.reduce(function(a,b){return a+b;},0)/g.medians.length : null;
 var b=element(parent,"div","","margin-top:8px;padding:8px;border:1px solid #303a42;border-radius:8px");
 element(b,"div",(g.track||"Unknown")+" · "+(g.laps==null?"?":g.laps)+" laps · "+(g.weather||"Unknown")+(g.changed?" (changed)":""),"font-weight:700");
 element(b,"div","Engine "+(s.Engine==null?"?":s.Engine)+" · Handling "+(s.Handling==null?"?":s.Handling)+" · "+g.races+" race(s)","color:#b6c2c8;margin-top:3px");
 element(b,"div","Tyre "+(s["Tire Compound"] || "?")+" · Chassis "+(s["Car type"] || "?")+" · Strategy "+(s.Strategy || "?")+" · Pace "+(s["Pace mode"] || "?")+" · Defend "+(s.Defend || "?"),"color:#b6c2c8;margin-top:3px;overflow-wrap:anywhere");
 var details=element(b,"details","","margin-top:4px;color:#9baab1;font-size:11px");
 element(details,"summary","Full recorded setup","cursor:pointer");
 element(details,"div",Object.keys(s).map(function(k){return k+": "+(s[k]===null || s[k]===undefined || s[k]===""?"unknown":String(s[k]));}).join(" · "),"overflow-wrap:anywhere");
 element(b,"div","DNFs "+g.dnfs+"/"+g.known+" known · clean-lap median average "+(avg===null?"unavailable":avg.toFixed(3)+"s ("+g.medians.length+" races"+(g.medians.length<3?", few samples":"")+")"),"color:#b6c2c8;margin-top:3px");
 }
 comparisonGroups(filtered).slice(0,30).forEach(function(g){showGroup(report,g);});
 var lastReport=GM_getValue("pll_last_comparison_report_v1",null);
 if(lastReport && lastReport.sessionId) {
 var session=GM_getValue("pll_comparison_records_"+lastReport.sessionId,[]); if(!Array.isArray(session)) session=[];
 element(report,"div","LAST COMPLETED TEST · "+session.length+"/"+lastReport.total+" confirmed", "color:#84e7a9;font-weight:700;margin-top:14px");
 if(session.length<lastReport.total) element(report,"div","Some confirmed details are unavailable on this browser.","color:#edb512;font-size:11px");
 comparisonGroups(session).forEach(function(g){showGroup(report,g);});
 }
 }
    section("Recording & runner");
    row(panel,"Spreadsheet",appStatus);
    row(panel,"Upload queue",queueSummary());
 var uploads=element(panel,"details","","margin-top:10px"); uploads.setAttribute("data-section","uploads"); uploads.open=uploadsOpen;
 element(uploads,"summary","Individual upload status","cursor:pointer;font-weight:700;color:#d7dde3");
 {
 var pending=readRunQueue(), receipts=GM_getValue(RUN_RECEIPTS_KEY,[]); if(!Array.isArray(receipts)) receipts=[];
 pending.forEach(function(j) { row(uploads,j.id,({queued:"Queued",waiting:"Waiting to retry",inflight:"Sending",uncertain:"Unconfirmed; check sheet",review:"Needs review", "needs-data":"Needs recovery"}[j.state] || j.state) + (j.reason ? ": "+j.reason : "")); });
 receipts.filter(function(r){return !pending.some(function(j){return j.id===r.id;});}).slice(0,20).forEach(function(r){row(uploads,r.id,"Saved · "+(r.track||"track unknown"));});
 if(!pending.length && !receipts.length) element(uploads,"div","No upload history on this browser.","color:#9baab1");
 }
    if(runStatus) row(panel,"Runs",runStatus);
    if(runnerAvailable() || rget().on || rget().paused) row(panel,"Test runner",runnerStatus);
    if(rget().recovered) row(panel,"Worked around",rget().recovered + " problem" + (rget().recovered > 1 ? "s" : "") + " so far; last: " + (((rget().log || [])[(rget().log || []).length - 1] || {}).why || ""));
    if(rget().compare) row(panel,"Progress",comparisonProgress(rget()));
    element(panel,"div","Use the separate runner controls to start, stop or change settings.","color:#8f9ba9;font-size:11px;margin-top:10px;line-height:1.4");
  }
 // Nitro is off until selected. Commands are learned from one manually confirmed
 // private-race activation, then reused; no unverified input is sent to the game.
 var campaignNitroPending = null, campaignNitroConfirmed = false;
 var nitroMode = GM_getValue("pll_nitro_mode_v1", "off"), nitroStatus = "Nitro off";
 if (["off", "test"].indexOf(nitroMode) < 0) nitroMode = "off";
 var nitroLearning = false, nitroCandidate = null, nitroPending = null, nitroPrev = null, nitroLastLap = null, nitroRaceBlocked = false, nitroTarget = null, nitroSending = false;
 function nitroModeLabel() { return "Nitro: " + (nitroMode === "test" ? "Test" : "Off"); }
 function cycleNitroMode() {
 nitroMode = nitroMode === "off" ? "test" : "off";
 GM_setValue("pll_nitro_mode_v1", nitroMode); nitroPrev = null; nitroRaceBlocked = false;
 nitroStatus = nitroMode === "off" ? "Nitro off" : nitroModeLabel() + " · waiting for eligible race";
 }
 function resetNitroRace() {
 campaignNitroPending = null; campaignNitroConfirmed = false;
 nitroLearning = false; nitroCandidate = null; nitroPending = null; nitroPrev = null; nitroLastLap = null; nitroRaceBlocked = false;
 nitroTarget = rec ? finalStraight(rec.hello) : null;
 nitroStatus = nitroMode === "off" ? "Nitro off" : nitroTarget ? nitroModeLabel() + " · waiting for eligible race" : "Nitro: track geometry unavailable";
 }
 function finalStraight(h) {
 var t = h && h.track || {}, len = Number(t.length), ss = t.s, curve = t.curvature, start = h && h.startS != null ? Number(h.startS) : NaN;
 if (!Number.isFinite(start) && Array.isArray(ss) && Number.isInteger(t.startIdx)) start = Number(ss[t.startIdx]);
 if (!Number.isFinite(len) || len <= 0 || !Number.isFinite(start) || start < 0 || start >= len || !Array.isArray(ss) || !Array.isArray(curve) || ss.length !== curve.length || ss.length < 50) return null;
 var last = -1, prior = -1, valid = 0;
 for (var i = 0; i < ss.length; i++) {
 var d = ss[i], c = curve[i];
 if (!Number.isFinite(d) || !Number.isFinite(c) || d < prior || d < 0 || d > len + 1) return null;
 prior = d; valid++;
 var rel = ((d - start + len) % len) / len;
 if (rel >= 0.55 && Math.abs(c) >= 0.006 && rel > last) last = rel;
 }
 if (valid < 50 || last < 0 || 1 - last < 0.02) return null;
 return len * (last + Math.min(0.008, (1 - last) * 0.3));
 }
 function eligibleNitroRace(h, mode) {   // "runner": the test runner's own rooms (open or private, never a ranked race); "test": the manual Nitro: Test button, private rooms only
 if (!h) return false;
 if (mode === "runner") return String(h.kind || "").toLowerCase() !== "ranked";
 var priv = String(h.visibility || "").toLowerCase() === "private";
 return mode === "test" && priv;
 }
 function validNitroCommand(m) {
 if (!m || typeof m !== "object" || Array.isArray(m)) return false;
 var keys = Object.keys(m);
 if (m.type === "nitro") return keys.length === 1;
 return m.type === "input" && keys.length === 2 && keys.indexOf("nitro") >= 0 && (m.nitro === true || m.nitro === 1);
 }
 function beginNitroLearning() {
 if (!rec || done || !eligibleNitroRace(rec.hello, "test") || Date.now() - lastMessage > 5000) { nitroStatus = "Start a private test race, then press Learn nitro"; return; }
 nitroLearning = true; nitroCandidate = null;
 nitroStatus = "Learning: press the game's Nitro button once";
 }
 function nitroObservePageInput(m) {
 if (!nitroLearning || nitroSending || !rec || done || !eligibleNitroRace(rec.hello, "test") || !validNitroCommand(m)) return;
 nitroCandidate = { msg: JSON.parse(JSON.stringify(m)), at: Date.now() };
 nitroStatus = "Nitro pressed; waiting for game confirmation";
 }
 function nitroOnEvent(e) {
 if (!e || String(e.type || "").toLowerCase() !== "nitro" || !rec || e.racerIdx !== rec.hello.myIdx) return;
 if (nitroCandidate && nitroLearning && Date.now() - nitroCandidate.at < 5000) {
 try { GM_setValue("pll_nitro_command_v1", nitroCandidate.msg); nitroStatus = "Nitro learned from a confirmed private-race activation"; }
 catch (_) { nitroStatus = "Could not save the learned nitro control"; }
 nitroLearning = false; nitroCandidate = null;
 if (/^Learning:/.test(ctlNote)) ctlNote = nitroStatus;
 }
 if (nitroPending && Date.now() - nitroPending.at < 5000) { nitroStatus = "Nitro confirmed on lap " + (nitroPending.lap + 1); nitroPending = null; }
 if (campaignNitroPending && Date.now() - campaignNitroPending < 5000) { campaignNitroConfirmed = true; campaignNitroPending = null; }
 }
 function nitroOnSnapshot(m) {
 if (!rec || done || nitroMode === "off" || nitroRaceBlocked) return;
 if (nitroPending && Date.now() - nitroPending.at > 5000) { nitroStatus = "Nitro unconfirmed; paused for this race"; nitroRaceBlocked = true; nitroPending = null; return; }
 var h = rec.hello || {}, idx = h.myIdx, len = Number((h.track || {}).length), s = Array.isArray(m.s) && m.s[idx], tick = Number(m.tick);
 var runner = rget(); if (runner.on && runner.stage === "racing" && runner.plan && runner.plan.nitro) { nitroStatus = "Nitro: test campaign controls nitro"; nitroPrev = null; return; }
 if (!eligibleNitroRace(h, nitroMode)) { nitroStatus = nitroModeLabel() + " · waiting for matching race"; nitroPrev = null; return; }
 if (!nitroTarget) { nitroStatus = "Nitro: final straight could not be identified"; return; }
 if (!Number.isInteger(idx) || !Number.isFinite(s) || !Number.isFinite(tick) || !Number.isFinite(len) || len <= 0) { nitroPrev = null; return; }
 var old = nitroPrev; nitroPrev = { s:s, tick:tick, at:Date.now() };
 if (!old || tick <= old.tick || Date.now() - old.at > 2000 || s < old.s || s - old.s > len * 0.1) return;
 var lap = Math.floor((s - nitroTarget) / len), before = Math.floor((old.s - nitroTarget) / len);
 if (lap < 0 || lap <= before || lap === nitroLastLap) return;
 if (Number.isInteger(h.laps) && lap >= h.laps) return;
 nitroLastLap = lap;
 var charge = value("nitro", true), pit = value("pit", true);
 if (!raceLivePhase() || !Number.isFinite(charge) || charge < 1 || pit !== 0 || nitroPending) { nitroStatus = "Nitro skipped: race, charge or pit state unavailable"; return; }
 var command = GM_getValue("pll_nitro_command_v1", null);
 if (!validNitroCommand(command)) { nitroStatus = "Nitro skipped: learn the control in a private test first"; return; }
 nitroPending = { lap:lap, at:Date.now() }; nitroSending = true;
 try {
 if (!sendInput(command, "auto-nitro")) { nitroPending = null; nitroRaceBlocked = true; nitroStatus = "Nitro control unavailable; paused for this race"; }
 else nitroStatus = "Nitro sent at estimated final straight; awaiting confirmation";
 } finally { nitroSending = false; }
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
  var adopted = 0, runnerSending = "";
  NativeWS.prototype.send = function (data) {   // every input the game's own page sends (your clicks) or this script sends (the test runner) is kept with the race, so the strategy, pace and defend settings are known
    try {
      if (!this.__pll) adopt(this);
 if (this.__pll) { var m = typeof data === "string" ? JSON.parse(data) : null; if (m && m.type === "input" && rec && !done) rec.inputs.push({ at: Date.now(), tick: rec.snapshots.length ? rec.snapshots[rec.snapshots.length - 1].tick : null, msg: m, by: runnerSending || "page" }); if (m && !runnerSending && !nitroSending) nitroObservePageInput(m); }
    } catch (_) {}
    return nativeSend.apply(this, arguments);
  };
  function PLLWS(url, protocols) {
    var ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    try { adopt(ws, url); } catch (_) {}
    return ws;
  }
  function sendInput(msg, by) {   // test runner only: the same message the game's own race buttons send (marked as the runner's in the recording; by = "auto" for the runner's own in-race decisions)
    if (!gameWs || gameWs.readyState !== 1) return false;
    runnerSending = by || "runner";
    try { gameWs.send(JSON.stringify(msg)); return true; } catch (_) { return false; } finally { runnerSending = ""; }
  }
  PLLWS.prototype = NativeWS.prototype;
  ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach(function (key) { PLLWS[key] = NativeWS[key]; });
  page.WebSocket = PLLWS;
  setInterval(updatePanel, 750);
  // Earlier versions parked a race with no player result under "Needs recovery" for good. It can never be sent, so it is cleared here.
  (function () { try { var q = readRunQueue(), keep = q.filter(function (j) { return !(j.state === "needs-data" && /^no player result could be prepared$/.test(String(j.reason || ""))); }); if (keep.length !== q.length) writeRunQueue(keep); } catch (_) { } })();
  setInterval(drainRunQueue, 10000);
  setTimeout(drainRunQueue, 1000);
  // A stalled stream remains paused. Use the menu to save a partial recording.
})(
  // The script keeps working when a userscript manager (or a reformatted copy) does not provide a GM_ function: settings fall back to the page's own storage, the menu to nothing, requests to fetch.
  typeof GM_getValue === "function" ? GM_getValue : function (k, d) { try { var v = localStorage.getItem("pll_gm_" + k); return v === null ? d : JSON.parse(v); } catch (_) { return d; } },
  typeof GM_setValue === "function" ? GM_setValue : function (k, v) { try { localStorage.setItem("pll_gm_" + k, JSON.stringify(v)); } catch (_) {} },
  typeof GM_registerMenuCommand === "function" ? GM_registerMenuCommand : function () {},
  typeof GM_xmlhttpRequest === "function" ? GM_xmlhttpRequest : (typeof GM !== "undefined" && GM && typeof GM.xmlHttpRequest === "function" ? function (o) { return GM.xmlHttpRequest(o); } : null),
  typeof unsafeWindow !== "undefined" ? unsafeWindow : window
);
