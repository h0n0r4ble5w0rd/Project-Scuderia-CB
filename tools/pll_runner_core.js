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
    if (plan.comp) { var tb = buttons(doc).filter(function (b) { return txt(b).toUpperCase() === plan.comp; })[0]; if (tb) tb.click(); await sleep(pause); }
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
  return { parseKey: parseKey, parseChanges: parseChanges, tacticMessages: tacticMessages, chassisNow: chassisNow, chooseChassis: chooseChassis, dialogSubmit: dialogSubmit, state: state, roomOf: roomOf, backStep: backStep, lobbyPoint: lobbyPoint, clickToLobby: clickToLobby, sameRoom: sameRoom, fillDialog: fillDialog, applyLobby: applyLobby, findBtn: findBtn, pointsLeft: pointsLeft, sleep: sleep };
})();
// ==RUNNER CORE END==