// Recorder 5.1 - 5.4: the pit cost-benefit rule, the fuel guard, auto strategy / pace and the nitro position plan in tools/pll_runner_core.js.
// The core is loaded the way the recorder embeds it (a plain script that defines RUN).
const fs = require("fs"), assert = require("assert");
global.window = global; global.document = { body: { innerText: "" }, querySelectorAll: () => [] };
const RUN = new Function(fs.readFileSync("tools/pll_runner_core.js", "utf8") + "\nreturn RUN;")();
const LEN = 2204.8, ENTRY = 1700;

// ---- parsing
let p = RUN.parsePit("auto"); assert.strictEqual(p.explicit, false); assert.strictEqual(p.limit, 85);
p = RUN.parsePit("auto:80:hard"); assert.strictEqual(p.explicit, true); assert.strictEqual(p.limit, 80); assert.strictEqual(p.compound, "hard");
assert.deepStrictEqual(RUN.parseNitro("at:30"), { mode: "at", pct: 30 });
assert.deepStrictEqual(RUN.parseNitro("AT:5"), { mode: "at", pct: 5 });
assert.strictEqual(RUN.parseNitro("at:100"), null); assert.strictEqual(RUN.parseNitro("at:"), null); assert.strictEqual(RUN.parseNitro("at:x"), null);
assert.deepStrictEqual(RUN.parseNitro("longest"), { mode: "longest" });
const k = "7|5|3|1|10|1|1|1|1|10|hard||6|4|1|1|formula|auto|auto|Off";
const pk = RUN.parseKey(k); assert.strictEqual(pk.tactics.aggression, "auto"); assert.strictEqual(pk.tactics.pace, "auto");
// auto fields are not sent at the start (autoStep decides), the fixed ones still are, and a scheduled change cannot be auto
let st = { started: false, done: [] };
assert.deepStrictEqual(RUN.tacticMessages({ aggression: "auto", pace: "push", defend: false }, [], 1, st), [{ type: "input", pace: "push" }, { type: "input", defend: false }]);
assert.deepStrictEqual(RUN.parseChanges("3:strategy=auto;4:pace=auto;5:pace=push"), [{ lap: 5, msg: { type: "input", pace: "push" } }]);
console.log("parsing ok");

// ---- the laps a position plan fires on
assert.deepStrictEqual(RUN.nitroLaps(10, 3), [2, 6, 9]);
assert.deepStrictEqual(RUN.nitroLaps(3, 3), [1, 2, 3]);
assert.deepStrictEqual(RUN.nitroLaps(2, 3), [1, 2]);
assert.deepStrictEqual(RUN.nitroLaps(1, 3), [1]);

// ---- nitro at a spot: drive a car round 10 laps at 100 m/s; every charge goes off at that spot on those laps and nowhere else
function drive(pct, laps) {
  const plan = RUN.parseNitro("at:" + pct), s = { fired: {} }, fires = []; let charges = 3;
  for (let cum = 0; cum < laps * LEN; cum += 3.3) {
    RUN.nitroStep(plan, s, { cum, v: 100, len: LEN, laps, charges, pit: 0, straights: [{ from: 0, len: 500 }] }).forEach(() => { charges--; fires.push([Math.floor(cum / LEN) + 1, Math.round((cum % LEN) / LEN * 100)]); });
  }
  return fires;
}
for (const pct of [0, 12, 37, 50, 68, 93]) {
  const f = drive(pct, 10);
  assert.deepStrictEqual(f.map(x => x[0] + (pct < 3 && x[1] > 50 ? 1 : 0)), [2, 6, 9], "laps for " + pct + ": " + JSON.stringify(f));   // a spot on the start line is reached at the end of the lap before
  f.forEach(x => assert.ok(Math.abs(((x[1] - pct + 150) % 100) - 50) <= 52 && Math.min(Math.abs(x[1] - pct), 100 - Math.abs(x[1] - pct)) <= 1, "spot " + pct + " fired at " + x[1]));
}
assert.strictEqual(drive(40, 10).length, 3);
{ // a map with no known straights (a new map): the fixed-spot nitro still fires, the straight-based modes stay quiet
  const ctx = { cum: 0.4 * LEN + 1 * LEN - 5, v: 100, len: LEN, laps: 10, charges: 3, pit: 0, straights: [] };   // 5 m before 40 % of lap 2, one of the laps 10 laps / 3 charges use
  assert.deepStrictEqual(RUN.nitroStep(RUN.parseNitro("at:40"), { fired: {} }, ctx), [{ type: "input", nitro: true }], "at:NN needs no straights");
  assert.deepStrictEqual(RUN.nitroStep(RUN.parseNitro("longest"), { fired: {} }, ctx), [], "longest needs the straights");
  assert.deepStrictEqual(RUN.nitroStep(RUN.parseNitro("at:40"), { fired: {} }, Object.assign({}, ctx, { straights: undefined })), [{ type: "input", nitro: true }]);
}
assert.deepStrictEqual(RUN.nitroStep(RUN.parseNitro("at:40"), { fired: {} }, { cum: 0.4 * LEN + 2 * LEN - 5, v: 100, len: LEN, laps: 10, charges: 0, pit: 0, straights: [{ from: 0, len: 500 }] }), [], "no charge, no message");
console.log("nitro at ok");

// ---- the stop: when it pays
function stopLap(laps, rate, extra) {
  for (let lap = 1; lap <= laps; lap++) {
    const cum = (lap - 1) * LEN + 300, R = (laps * LEN - cum) / LEN, w = Math.min(100, rate * cum / LEN);
    const pl = RUN.planStop(Object.assign({ wear: w, compound: 1, stops: 0, fuel: 10.6 - 1.08 * cum / LEN, fmode: 1 }, extra || {}), rate, R, (ENTRY - 300) / LEN, 0);
    if (pl.now) return { lap, comp: pl.comp, gain: pl.gain };
  }
  return null;
}
let sl = stopLap(10, 17.6); assert.ok(sl && sl.lap >= 4 && sl.lap <= 6 && sl.comp === "hard", "10 laps on mediums stop around lap 5 on hards: " + JSON.stringify(sl));
assert.strictEqual(stopLap(6, 17.6), null, "6 laps: the set lasts, no stop");
assert.strictEqual(stopLap(8, 17.6), null, "8 laps: a stop would cost more than the worn tyres");
sl = stopLap(12, 17.6); assert.ok(sl && sl.lap >= 4 && sl.lap <= 6, "12 laps: a stop too: " + JSON.stringify(sl));
assert.strictEqual(stopLap(10, 8), null, "hards that wear 8 a lap last 10 laps");
assert.ok(RUN.tyrePen(50) === 0 && RUN.tyrePen(94) > 1.4 && RUN.tyrePen(100) > 2 && RUN.tyrePen(130) > RUN.tyrePen(110) && RUN.tyrePen(300) <= 16);
// a car that would run dry must stop even where the tyres alone would last, and only on a pass the tank reaches
let pl = RUN.planStop({ wear: 30, compound: 2, stops: 0, fuel: 2, fmode: 1 }, 8, 7, 0.3, 3);
assert.ok(pl.gain > 50, "running dry costs more than any stop: " + JSON.stringify(pl));
pl = RUN.planStop({ wear: 30, compound: 2, stops: 0, fuel: 2, fmode: 1 }, 8, 7, 0.3, 3, 1.5);
assert.ok(pl.j <= 1, "the stop must come before the fuel is gone: " + JSON.stringify(pl));
assert.deepStrictEqual(RUN.planStop({ wear: 100, compound: 1, stops: 0, fuel: 5, fmode: 1 }, 17, 0.5, 0.3, 0), { now: false, j: -1, comp: "", gain: 0, stay: RUN.wearCost(100, 17, 0.5), at: null }, "less than a lap and a half left: no stop");
console.log("planStop ok");

// ---- pitStep end to end: a 10-lap race on mediums arms the stop with a compound near lap 5, once
function runRace(plan, laps, rate, fuelPerLap) {
  const st = {}, sent = []; let now = 1e6, armed = false, stops = 0, wear = 0, fuel = 10.6, last = 0;
  for (let cum = 0; cum < laps * LEN; cum += 8) {
    const lapF = cum / LEN; wear = Math.min(100, (cum - last) / LEN * rate); fuel = 10.6 - fuelPerLap * lapF; now += 80;
    const c = { cum, len: LEN, laps, wear, stops, armed, compound: stops ? 2 : 1, nextCompound: stops ? 2 : 1, wx: "", pitEntry: ENTRY, now, fuel, fmode: 1 };
    RUN.pitStep(plan, st, c).forEach(m => { sent.push([Math.floor(cum / LEN) + 1, m]); if (m.pit) armed = true; });
    if (armed && cum % LEN > ENTRY + 20) { armed = false; stops++; last = cum; }   // the stop happens at the pit entry
  }
  return sent;
}
let msgs = runRace(RUN.parsePit("auto"), 10, 17.6, 1.08);
const pits = msgs.filter(x => x[1].pit), comps = msgs.filter(x => x[1].compound);
assert.ok(pits.length >= 1 && pits.length <= 2 && pits[0][0] >= 4 && pits[0][0] <= 6, "armed on lap 4 to 6: " + JSON.stringify(msgs));
assert.ok(comps.length && comps[0][1].compound === "hard", "hards for the last five laps: " + JSON.stringify(comps));
assert.strictEqual(runRace(RUN.parsePit("auto"), 6, 17.6, 1.0).filter(x => x[1].pit).length, 0, "6 laps: nothing sent");
msgs = runRace(RUN.parsePit("auto:80:hard"), 10, 17.6, 1.08); assert.ok(msgs.filter(x => x[1].pit).length >= 1, "an explicit limit keeps the old rule");
console.log("pitStep ok");

// ---- the engine map
const fst = {}; let now = 5e6; const log = [];
for (let cum = 0; cum < 5 * LEN; cum += 8) {
  now += 80;
  const fuel = 10.6 - 1.08 * cum / LEN, out = RUN.fuelStep(fst, { cum, len: LEN, laps: 10, fuel, fmode: fst.cur === undefined ? 1 : fst.cur, stops: 0, now });
  out.forEach(m => { log.push([+(cum / LEN).toFixed(2), m.fuelMode]); fst.cur = m.fuelMode === "lean" ? 0 : m.fuelMode === "rich" ? 2 : 1; });
}
assert.ok(log.length >= 1 && log[0][1] === "lean" && log[0][0] < 2, "10.6 units for 10 laps at 1.08: lean from the first laps: " + JSON.stringify(log));
assert.strictEqual(log.length, 1, "and no flip-flopping: " + JSON.stringify(log));
const f2 = {}; let n2 = 6e6, m2 = [];
for (let cum = 0; cum < 3 * LEN; cum += 8) { n2 += 80; m2 = m2.concat(RUN.fuelStep(f2, { cum, len: LEN, laps: 6, fuel: 10.6 - 1.0 * cum / LEN, fmode: 1, stops: 0, now: n2 })); }
assert.strictEqual(m2.length, 0, "enough fuel: the map stays as it is");
// after a stop that refuels, lean goes back to standard
const f3 = {}; let n3 = 7e6, m3 = [], fm = 0;
for (let cum = 0; cum < 2 * LEN; cum += 8) { n3 += 80; m3 = m3.concat(RUN.fuelStep(f3, { cum, len: LEN, laps: 10, fuel: 12 - 0.9 * cum / LEN, fmode: fm, stops: 1, now: n3 })); }
assert.deepStrictEqual(m3.map(x => x.fuelMode), ["standard"], "refuelled with 12 units: standard again " + JSON.stringify(m3));
console.log("fuelStep ok");

// ---- auto strategy and pace
function auto(tac, mk, laps) {
  const st = {}, sent = []; let now = 9e6;
  for (let cum = 0; cum < laps * LEN; cum += 8) {
    now += 80; const c = Object.assign({ cum, len: LEN, laps: 10, wear: Math.min(100, 17.6 * cum / LEN), fuel: 12 - 1.0 * cum / LEN, fmode: 1, stops: 0, armed: false, pit: 0, now, dmg: 0, gapAhead: null, gapBehind: null }, mk(cum / LEN));
    RUN.autoStep(tac, st, c).forEach(m => sent.push([+(cum / LEN).toFixed(2), m]));
  }
  return sent;
}
let a = auto({ aggression: "auto", pace: "auto" }, () => ({}), 1);
assert.deepStrictEqual(a.slice(0, 2).map(x => x[1]), [{ type: "input", pace: "neutral" }, { type: "input", aggression: "balanced" }], "starts balanced / neutral");
assert.deepStrictEqual(RUN.autoStep({ aggression: "balanced", pace: "push" }, {}, { cum: 100, len: LEN, laps: 10, wear: 10, now: 1 }), [], "nothing auto: nothing sent");
// tyres that last and fuel to spare: push
a = auto({ aggression: "balanced", pace: "auto" }, () => ({ wear: 5, fuel: 20 }), 2);
assert.ok(a.some(x => x[1].pace === "push"), "comfortable: push " + JSON.stringify(a));
// a set about to be finished with no stop coming: conserve
a = auto({ aggression: "balanced", pace: "auto" }, (l) => ({ wear: 70 + 3 * l, stops: 1, fuel: 12 }), 6);
assert.ok(a.some(x => x[1].pace === "conserve"), "in the worn-tyre zone with no stop to come: conserve " + JSON.stringify(a));
// a stop is next: the tyres are not worth saving
a = auto({ aggression: "balanced", pace: "auto" }, () => ({ wear: 90, armed: true, fuel: 20 }), 2);
assert.ok(!a.some(x => x[1].pace === "conserve"), "stop armed: no conserve " + JSON.stringify(a));
// strategy: a car in reach attacks, damage goes safe, clear road stays balanced
a = auto({ aggression: "auto", pace: "balanced" }, () => ({ gapAhead: 20, wear: 30 }), 2);
assert.ok(a.some(x => x[1].aggression === "attack"), "car 20 m ahead: attack " + JSON.stringify(a));
a = auto({ aggression: "auto", pace: "balanced" }, () => ({ gapAhead: 20, dmg: 12, wear: 30 }), 2);
assert.ok(a.some(x => x[1].aggression === "safe") && !a.some(x => x[1].aggression === "attack"), "damaged: safe " + JSON.stringify(a));
a = auto({ aggression: "auto", pace: "balanced" }, () => ({ gapAhead: 200, wear: 30 }), 2);
assert.ok(!a.some(x => x[1].aggression === "attack" || x[1].aggression === "safe"), "clear road: balanced " + JSON.stringify(a));
// no flip-flopping: the gap flips every second, the strategy may change at most once in six seconds of race time (66 s simulated)
a = auto({ aggression: "auto", pace: "auto" }, (l) => ({ gapAhead: Math.floor(l * 20) % 2 ? 20 : 200, wear: 30 }), 3);
const changes = a.filter(x => x[1].aggression && x[0] > 0.01);
assert.ok(changes.length >= 2 && changes.length <= 11, "limited changes: " + changes.length);
console.log("autoStep ok");

// ---- a planned stop: the fuel only has to reach it, a stop adds the fuel the laps after it need, and fresh tyres are not judged on a short lap
const f4 = {}; let n4 = 8e6, m4 = [];
for (let cum = 0; cum < 3 * LEN; cum += 8) { n4 += 80; m4 = m4.concat(RUN.fuelStep(f4, { cum, len: LEN, laps: 10, fuel: 10.6 - 1.08 * cum / LEN, fmode: 1, stops: 0, stopIn: 4.2 - cum / LEN, now: n4 })); }
assert.strictEqual(m4.length, 0, "a stop that refuels comes in 4 laps: no lean map for it " + JSON.stringify(m4));
let pl2 = RUN.planStop({ wear: 73, compound: 1, stops: 0, fuel: 6, fmode: 1 }, 17.6, 5.3, 0.1, 0);
assert.ok(pl2.now && pl2.at !== null && Math.abs(pl2.at - 0.1) < 1e-9, "the stop it plans: " + JSON.stringify(pl2));
assert.strictEqual(RUN.planStop({ wear: 20, compound: 1, stops: 0, fuel: 9, fmode: 1 }, 6, 8, 0.3, 0).at, null, "no stop pays: no stop planned");
function raceFuel(laps) {
  const st = {}, sent = []; let now = 1e6;
  for (let cum = 0; cum < laps * LEN; cum += 8) {
    now += 80; const lapF = cum / LEN, c = { cum, len: LEN, laps, wear: Math.min(100, 17.6 * lapF), stops: 0, armed: false, compound: 1, nextCompound: 1, wx: "", pitEntry: ENTRY, now, fuel: 10.6 - 1.08 * lapF, fmode: 1, tank: 12 };
    RUN.pitStep(RUN.parsePit("auto"), st, c).forEach(m => sent.push(m));
    if (sent.some(m => m.pit)) break;
  }
  return sent;
}
const sf = raceFuel(10), pf = sf.find(m => m.pitFuel !== undefined);
assert.ok(pf && pf.pitFuel > 0.5 && pf.pitFuel <= 8, "a refuel for the laps after the stop, before the pit message: " + JSON.stringify(sf));
assert.ok(sf.findIndex(m => m.pitFuel !== undefined) < sf.findIndex(m => m.pit), "fuel first, then pit");
assert.strictEqual(sf.filter(m => m.pitFuel !== undefined).length, 1, "once");
// fresh tyres: the first 0.9 lap after a stop gives no pace change
const sa = {}; let na = 2e7, ma = [];
for (let cum = 0; cum < 0.9 * LEN; cum += 8) { na += 80; ma = ma.concat(RUN.autoStep({ aggression: "balanced", pace: "auto" }, sa, { cum, len: LEN, laps: 10, wear: 4 + 22 * cum / LEN, fuel: 12, fmode: 1, stops: 1, now: na, stopIn: undefined })); }
assert.deepStrictEqual(ma.map(m => m.pace), ["neutral"], "only the start message in the first lap: " + JSON.stringify(ma));
console.log("planned stop ok");
console.log("runner smart ok");
