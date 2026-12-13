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
