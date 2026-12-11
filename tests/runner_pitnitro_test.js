// The runner core's pit, nitro, weather and lap logic (pure functions), run against a real track's geometry (tests/fixtures/albert_park_track.json).
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_runner_core.js", "utf8");
const RUN = new Function("window", "document", src + "\nreturn RUN;")({}, {});
const track = JSON.parse(fs.readFileSync("tests/fixtures/albert_park_track.json", "utf8"));
const L = track.length;

// ---- key fields 20 (pit) and 21 (nitro); a key without them is read as before
const BASE = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
let k = RUN.parseKey(BASE); assert.strictEqual(k.pit, null); assert.strictEqual(k.nitro, null);
k = RUN.parseKey(BASE + "|auto:80:hard:follow|longest");
assert.deepStrictEqual(k.pit, { mode: "auto", limit: 80, compound: "hard", lap: 0, wx: true, explicit: true }); assert.deepStrictEqual(k.nitro, { mode: "longest" });
assert.deepStrictEqual(RUN.parsePit("lap:3:medium"), { mode: "lap", limit: 85, compound: "medium", lap: 3, wx: false, explicit: false });
assert.deepStrictEqual(RUN.parsePit("off"), { mode: "off", limit: 0, compound: "", lap: 0, wx: false });
assert.strictEqual(RUN.parsePit("follow").wx, true); assert.strictEqual(RUN.parsePit("sideways"), null); assert.strictEqual(RUN.parsePit("auto:xx"), null); assert.strictEqual(RUN.parsePit("auto:5").limit, 40);
assert.strictEqual(RUN.parseNitro("late").mode, "late"); assert.strictEqual(RUN.parseNitro("sometimes"), null);
assert.strictEqual(RUN.parseKey(BASE.replace("|hard|", "|inter|")).comp, "INTER"); assert.strictEqual(RUN.parseKey(BASE.replace("|hard|", "|wet|")).comp, "WET");

// ---- weather words and forecast gates
assert.deepStrictEqual(["Rain all race", "Heavy rain later", "Dry", "No rain expected", "Dry then rain later", "Showers", "Thunderstorm", "Sunny"].map(RUN.wxClass), ["rain", "heavy", "dry", "dry", "rain", "rain", "heavy", "dry"]);
const fc = (on, state, wetStart) => ({ on, state, wetStart: !!wetStart });
assert.ok(RUN.wxMatches("", null) && RUN.wxMatches("any", null)); assert.ok(!RUN.wxMatches("rain", null), "a gated test needs a forecast");
assert.ok(RUN.wxMatches("rain", fc(true, "rain")) && RUN.wxMatches("rain", fc(true, "heavy")) && !RUN.wxMatches("rain", fc(true, "dry")) && !RUN.wxMatches("rain", fc(false, "")));
assert.ok(RUN.wxMatches("heavy", fc(true, "heavy")) && !RUN.wxMatches("heavy", fc(true, "rain")));
assert.ok(RUN.wxMatches("dry", fc(false, "")) && RUN.wxMatches("dry", fc(true, "dry")) && !RUN.wxMatches("dry", fc(true, "rain")));
function fakeDoc(text, buttons) { return { body: { innerText: text }, querySelectorAll: (q) => q === "button" ? buttons.map(t => ({ textContent: t, getAttribute: () => null, closest: () => null, disabled: false })) : [] }; }
let f = RUN.forecastOf(fakeDoc("ROOM\nFORECAST\nRain all race\nWet track at the start — WET recommended\nIntermediates and full wets can be fitted", ["SOFT", "MED", "HARD", "INTER", "WET"]));
assert.deepStrictEqual([f.on, f.state, f.wetStart], [true, "rain", true]);
f = RUN.forecastOf(fakeDoc("FORECAST Heavy rain\nRain at 40% of the race", ["HARD"])); assert.deepStrictEqual([f.on, f.state], [true, "heavy"]);
f = RUN.forecastOf(fakeDoc("ROOM\nLaps 4", ["SOFT", "MED", "HARD"])); assert.deepStrictEqual([f.on, f.state], [false, ""]);
f = RUN.forecastOf(fakeDoc("ROOM\nLaps 4", ["SOFT", "MED", "HARD", "INTER", "WET"])); assert.strictEqual(f.on, true, "the picker lists INTER and WET only in a room with weather");

// ---- straights from the game's curvature
const st = RUN.straights(track);
assert.ok(st.length >= 3, "found straights: " + st.length);
assert.ok(st[0].len > 280 && st[0].len < 400, "the main straight is the longest: " + st[0].len);
assert.ok(st.every((s, i) => i === 0 || st[i - 1].len >= s.len), "longest first");
assert.ok(st.every(s => s.from >= 0 && s.from < L));
assert.ok(st[0].from > L - 400 || st[0].from < 100, "the main straight runs over the start line: it starts at " + st[0].from);
assert.deepStrictEqual(RUN.straights({ curvature: [0, 0], s: [0, 1], length: 10 }), []);
const pe = RUN.pitEntryPos(track); assert.ok(pe > 2200 && pe < 2400, "the pit entry is just before the start line: " + pe);

// ---- laps: metres since the start line (the game's own numbers) and a position that wraps
let ls = {}; assert.strictEqual(RUN.lapOf(-9.8, L, ls), 1); assert.strictEqual(RUN.lapOf(L + 5, L, ls), 2); assert.strictEqual(RUN.lapOf(3 * L + 1, L, ls), 4);
ls = {}; RUN.lapOf(L - 50, L, ls); assert.strictEqual(RUN.lapOf(30, L, ls), 2); assert.strictEqual(RUN.lapOf(L - 10, L, ls), 2); assert.strictEqual(RUN.lapOf(20, L, ls), 3);

// ---- nitro: drive 4 laps at 70 m/s in 100 ms steps and see where each charge goes
function drive(mode, charges, laps) {
  const plan = RUN.parseNitro(mode), s = {}, shots = []; let ch = charges;
  for (let t = 0; t * 7 < laps * L; t++) {
    const cum = t * 7, msgs = RUN.nitroStep(plan, s, { cum: cum, v: 70, len: L, laps: laps, charges: ch, pit: 0, straights: st });
    msgs.forEach(m => { assert.deepStrictEqual(m, { type: "input", nitro: true }); ch--; shots.push({ cum, lap: Math.floor(cum / L) + 1, dist: ((st[mode === "second" ? 1 : mode === "third" ? 2 : 0].from - cum % L) + L) % L }); });
  }
  return shots;
}
let shots = drive("longest", 3, 4);
assert.strictEqual(shots.length, 3, "one charge per lap until they are gone"); assert.deepStrictEqual(shots.map(x => x.lap), [1, 2, 3]);
assert.ok(shots.every(x => x.dist > 2 && x.dist <= 70 * 0.4 + 7), "fired within a lead of the straight, not on it: " + JSON.stringify(shots.map(x => x.dist)));
shots = drive("late", 3, 4); assert.deepStrictEqual(shots.map(x => x.lap), [2, 3, 4], "late keeps the charges for the last laps");
shots = drive("second", 3, 4); assert.ok(shots.length >= 3); assert.strictEqual(drive("off", 3, 4).length, 0); assert.strictEqual(drive("longest", 0, 4).length, 0);
shots = drive("all", 3, 4); assert.strictEqual(shots.length, 3, "never more than the charges"); assert.ok(drive("all", 9, 4).length >= 8, "up to three a lap");
assert.deepStrictEqual(RUN.nitroStep(RUN.parseNitro("longest"), {}, { cum: st[0].from - 20 + L, v: 70, len: L, laps: 4, charges: 2, pit: 1, straights: st }), [], "not in the pit lane");

// ---- pit: tyres that will not last make one stop; tyres that will last make none
function race(planText, opts) {
  opts = opts || {}; const plan = RUN.parsePit(planText), s = {}, sent = []; let wear = 0, stops = 0, armed = 0, comp = 2, next = 2, armedAtLap = 0;
  const laps = opts.laps || 4, perLap = opts.perLap || 21, entry = RUN.pitEntryPos(track);
  for (let t = 0; t * 7 < laps * L; t++) {
    const cum = t * 7, now = t * 100;
    const msgs = RUN.pitStep(plan, s, { cum, len: L, laps, wear, stops, armed, compound: comp, nextCompound: next, wx: opts.wx ? opts.wx(now) : "dry", pitEntry: entry, now });
    msgs.forEach(m => { sent.push({ t, lap: Math.floor(cum / L) + 1, m }); if (m.pit) armed = 1; if (m.compound) next = RUN.COMPOUNDS.indexOf(m.compound); });
    const before = (cum - 7) % L, p = cum % L;
    if (armed && before > p && cum > 100) { stops++; armed = 0; wear = 0; comp = next; }   // crossed the pit entry... close enough: the stop happens when the car comes by the entry (modelled at the lap line)
    else wear += perLap * 7 / L;
  }
  return { sent, stops, wear };
}
let r = race("auto:70:soft");
assert.strictEqual(r.sent.filter(x => x.m.pit).length, 1, "exactly one stop is asked for"); assert.ok(r.sent[0].m.compound === "soft" && r.sent[1].m.pit === true, "the compound goes first, then the stop");
assert.deepStrictEqual(race("auto:70:hard").sent.map(x => x.m), [{ type: "input", pit: true }], "the next stop is already on hard: only the stop is sent");
assert.ok(r.sent[0].lap >= 2, "not before there is a wear reading to go on: lap " + r.sent[0].lap);
r = race("auto:100:hard", { perLap: 18 }); assert.strictEqual(r.sent.length, 0, "tyres that last the race: no stop");
r = race("auto:70:auto"); assert.ok(["hard", "medium", "soft"].includes(r.sent[0].m.compound), "auto picks a slick in the dry");
r = race("lap:2:soft"); assert.deepStrictEqual(r.sent.map(x => x.m), [{ type: "input", compound: "soft" }, { type: "input", pit: true }], "a fixed-lap stop"); assert.strictEqual(r.sent[0].lap, 2);
assert.strictEqual(race("off").sent.length, 0);
r = race("auto:70:hard", { laps: 1 }); assert.strictEqual(r.sent.length, 0, "no stop in a one-lap race: nothing left to gain");
// rain: stable 6 s -> inter, heavy -> wet, dry again for 20 s -> back on slicks
r = race("follow", { laps: 6, perLap: 5, wx: (now) => now < 3000 ? "dry" : "rain" });
assert.ok(r.sent.length >= 2 && r.sent[0].m.compound === "inter" && r.sent[1].m.pit === true, "rain: inter and a stop: " + JSON.stringify(r.sent.slice(0, 3)));
r = race("follow", { laps: 6, perLap: 5, wx: (now) => now < 3000 ? "dry" : "heavy" }); assert.strictEqual(r.sent[0].m.compound, "wet");
r = race("follow", { laps: 6, perLap: 5, wx: () => "dry" }); assert.strictEqual(r.sent.length, 0, "dry race: nothing to change");
r = race("follow", { laps: 6, perLap: 5, wx: (now) => now < 3000 ? "dry" : now < 3300 ? "rain" : "dry" }); assert.strictEqual(r.sent.length, 0, "a passing 0.3 s shower is not a reason to stop");
// a stop that already happened resets the wear estimate
const pl = RUN.parsePit("auto:70:hard"), s2 = {}; RUN.pitStep(pl, s2, { cum: 1000, len: L, laps: 4, wear: 40, stops: 0, armed: 0, compound: 2, nextCompound: 2, wx: "dry", pitEntry: pe, now: 0 });
assert.ok(s2.samples.length === 1); RUN.pitStep(pl, s2, { cum: 1010, len: L, laps: 4, wear: 3, stops: 1, armed: 0, compound: 2, nextCompound: 2, wx: "dry", pitEntry: pe, now: 100 }); assert.strictEqual(s2.samples.length, 1, "new tyres, new estimate");
console.log("runner pit/nitro test ok");
