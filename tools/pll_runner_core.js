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
    if (p.length < 16) return null;
    var car = p.slice(0, 4).map(n_), drv = p.slice(4, 10).map(n_), crew = p.slice(12, 16).map(n_);
    if (car.concat(drv, crew).some(function (v) { return v === null || v < 1 || v > 10; })) return null;
    var sum = function (a) { return a.reduce(function (x, y) { return x + y; }, 0); };
    return { stats: { car: car, driver: drv, crew: crew }, comp: COMP[String(p[10]).trim().toLowerCase()] || "", fuel: n_(p[11]),
             budgets: { car: sum(car) - 4, driver: sum(drv) - 6, crew: sum(crew) - 4 },
             chassis: chassisOf(p[16]), tactics: { aggression: normAggr(p[17]), pace: normPace(p[18]), defend: normDefend(p[19]) },
             pit: parsePit(p[20]), nitro: parseNitro(p[21]) };
  }
  // ---- pit and nitro plans (setup key fields 20 and 21; blank = the runner sends nothing, as before)
  // pit:   off | auto[:limit][:compound][:follow] | lap:N[:compound][:follow] | follow
  //        auto = stop only when the tyres will not last: the wear predicted at the end of the race is over `limit` % (default 85) and a stop still pays; compound = soft|medium|hard|inter|wet|same|auto.
  //        lap:N = stop at the pit entry on lap N. follow = also change to inter/wet when rain comes (and back to slicks when it dries).
  // nitro: off | longest | second | third | all | late
  //        a charge is fired just before the Nth longest straight; all = a charge on each of the three longest straights, late = only on the longest in the last laps.
  function parsePit(x) {
    var t = String(x || "").trim().toLowerCase(); if (!t) return null;
    var p = t.split(":"), mode = p[0];
    if (mode === "off") return { mode: "off", limit: 0, compound: "", lap: 0, wx: false };
    if (["auto", "lap", "follow"].indexOf(mode) < 0) return null;
    var o = { mode: mode, limit: 85, compound: "auto", lap: 0, wx: mode === "follow" };
    for (var i = 1; i < p.length; i++) {
      var q = p[i].trim();
      if (/^\d+$/.test(q)) { var n = parseInt(q, 10); if (mode === "lap") o.lap = Math.max(1, Math.min(50, n)); else o.limit = Math.max(40, Math.min(100, n)); }
      else if (COMPOUNDS.indexOf(q) >= 0 || q === "same" || q === "auto") o.compound = q;
      else if (q === "follow") o.wx = true;
      else return null;
    }
    return o;
  }
  function parseNitro(x) {
    var t = String(x || "").trim().toLowerCase(); if (!t) return null;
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
  // Nitro: fire just before a straight. c = {cum, v, len, laps, charges, pit, straights}; st = {fired: {}}. -> messages to send now.
  function nitroStep(plan, st, c) {
    if (!plan || plan.mode === "off" || !(c.charges > 0) || !c.straights || !c.straights.length || !(c.len > 0) || c.cum < 0 || c.pit) return [];
    var ranks = plan.mode === "second" ? [1] : plan.mode === "third" ? [2] : plan.mode === "all" ? [0, 1, 2] : [0];
    var lapNow = Math.floor(c.cum / c.len) + 1, pos = c.cum % c.len, lead = Math.max(15, (c.v || 60) * 0.4);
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
  // Pit: decide from the tyre wear. c = {cum, len, laps, wear, stops, armed, compound, nextCompound, wx, pitEntry, now}; st = {stops, samples, armedAt, sent, wxClass, wxAt}. -> messages to send now ({compound} then {pit:true}).
  function pitStep(plan, st, c) {
    if (!plan || plan.mode === "off" || !(c.len > 0) || c.cum < 0 || c.pitEntry === null || c.pitEntry === undefined || !isFinite(c.wear)) return [];
    if (st.stops !== c.stops) { st.stops = c.stops; st.samples = []; st.sent = ""; st.armedAt = 0; }
    st.samples = st.samples || [];
    var last = st.samples[st.samples.length - 1];
    if (!last || c.cum - last[0] >= 5) { st.samples.push([c.cum, c.wear]); if (st.samples.length > 600) st.samples.splice(1, 1); }
    var pos = c.cum % c.len, dEntry = (c.pitEntry - pos + c.len) % c.len;
    if (dEntry < 40) dEntry += c.len;   // too close to arm for this pass: the next one
    var remLaps = (c.laps * c.len - c.cum) / c.len, after = remLaps - dEntry / c.len;
    var first = st.samples[0], span = (c.cum - first[0]) / c.len, rate = span >= 0.25 ? Math.max(0, (c.wear - first[1]) / span) : null;
    var cls = wxClass(c.wx);
    if (cls !== st.wxClass) { st.wxClass = cls; st.wxAt = c.now; }
    var want = "", stop = false, curName = COMPOUNDS[c.compound] || "";
    if (plan.mode === "auto" && rate !== null && (c.stops || 0) < 2 && after >= 0.8) {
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
    var out = [];
    if (!stop) return out;
    if (want && want !== (COMPOUNDS[c.nextCompound] || "") && st.sent !== want) { out.push({ type: "input", compound: want }); st.sent = want; }
    if (!c.armed && c.now - (st.armedAt || 0) > 4000) { out.push({ type: "input", pit: true }); st.armedAt = c.now; }
    return out;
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
    if (findBtn(/^ready up/i,doc)||findBtn(/(un)?ready/i, doc) || findBtn(/^start$/i, doc)) return "lobby";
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
  async function fillDialog(plan, track, laps, doc, pause, seats, bots, requireExact) {   // the Create room form: PRIVATE + SETUP POINTS tiles, seats, bots, laps, track, pit racing (the point budgets are set in the lobby; older builds had sliders for them here)
    doc = doc || document; pause = pause === undefined ? 120 : pause;
    var set = function (re, v) { var r = rangeBy(re, doc); if (r) { setNative(r, Math.max(Number(r.min || 0), Math.min(Number(r.max || v), v))); } return !!r; };
    var priv = modeBtn(/^private/i, doc), sp = modeBtn(/^setup points/i, doc);
    if (!priv || !sp) return "the room form's PRIVATE / SETUP POINTS tiles were not found";
    priv.click(); sp.click();
    await sleep(pause);
    set(/player seats/i, seats || 1);
    if (bots !== "" && bots !== undefined && bots !== null) set(/bots/i, Number(bots));
    set(/car setup points/i, plan.budgets.car); set(/driver setup points/i, plan.budgets.driver); set(/pit crew points/i, plan.budgets.crew);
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
  async function applyLobby(plan, doc, pause, keepGoing) {   // tyre, fuel, then every stat reset to 1 and every stat raised to the target. Returns "" when all three budgets end at 0 left.
    doc = doc || document; pause = pause === undefined ? 40 : pause;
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
    for (var g in GROUPS) for (var i = 0; i < GROUPS[g].length; i++) {
      var name = GROUPS[g][i];
      if (!findBtnAny("remove point from " + name, doc) || !findBtnAny("add point to " + name, doc)) { errs.push("no buttons for " + name); continue; }
      todo.push({ g: g, i: i, name: name });
    }
    // Every stat back to 1 first, then the adds: a lobby that is reused still holds the last test's points, so adding to one stat before the others are reset can run out of points
    for (var t = 0; t < todo.length; t++) { var rem = findBtnAny("remove point from " + todo[t].name, doc); for (var k = 0; k < 9; k++) { if (keepGoing && !keepGoing()) return "cancelled"; if (rem) rem.click(); await sleep(pause); } }
    for (t = 0; t < todo.length; t++) { var add = findBtnAny("add point to " + todo[t].name, doc); for (k = 1; k < plan.stats[todo[t].g][todo[t].i]; k++) { if (keepGoing && !keepGoing()) return "cancelled"; if (add) add.click(); await sleep(pause); } }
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
  return { COMPOUNDS: COMPOUNDS, parsePit: parsePit, parseNitro: parseNitro, wxClass: wxClass, forecastOf: forecastOf, wxMatches: wxMatches, straights: straights, pitEntryPos: pitEntryPos, lapOf: lapOf, nitroStep: nitroStep, pitStep: pitStep, parseKey: parseKey, parseChanges: parseChanges, tacticMessages: tacticMessages, chassisNow: chassisNow, chooseChassis: chooseChassis, dialogSubmit: dialogSubmit, state: state, roomOf: roomOf, backStep: backStep, lobbyPoint: lobbyPoint, clickToLobby: clickToLobby, sameRoom: sameRoom, fillDialog: fillDialog, applyLobby: applyLobby, findBtn: findBtn, pointsLeft: pointsLeft, sleep: sleep };
})();
// ==RUNNER CORE END==