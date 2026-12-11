// The recorder's test campaigns: which setups each campaign plays, in what order, at what race length, and how a race's length is checked.
// The functions are cut out of the recorder's own source, so this tests the shipped code.
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
const between = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, "markers " + a + " .. " + b); return src.slice(i, j); };
const runner = between("// ==RUNNER CORE START==", "// ==RUNNER CORE END==");
const region = between("  function comparisonKeys(baseKey, offsets) {", "  function sameTrack(actual, expected) {");
const wx = between("  function wxState(w) {", "  function weatherByLap("), isObjFn = src.match(/function isObj\([^)]*\)[^\n]*/)[0];
const api = new Function("window", "document", runner + "\n" + isObjFn + "\n" + wx + "\nvar RK = { wxState: wxState };\nvar RUNNER_CHASSIS = 'formula';\n" + region + "\nreturn { RUN: typeof RUN !== 'undefined' ? RUN : null, comparisonKeys: comparisonKeys, parseLapList: parseLapList, keyWith: keyWith, itemSig: itemSig, campaignItems: campaignItems, expectedLaps: expectedLaps, pickItem: pickItem, raceForecast: raceForecast };")({}, {});
const { campaignItems, parseLapList, expectedLaps, itemSig, pickItem, raceForecast } = api;

const BASE = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
const field = (k, i) => k.split("|")[i];
const sigs = (items) => new Set(items.map(i => itemSig(i.key, i.laps) + (i.wx ? "|" + i.wx : "")));   // a rain test and the dry test with the same setup are two tests

// lap lists
assert.deepStrictEqual(parseLapList("4,6,8,10"), [4, 6, 8, 10]); assert.deepStrictEqual(parseLapList(" 6 "), [6]);
for (const bad of ["", "4,,6", "0", "51", "4,4", "a", "1,2,3,4,5,6,7,8,9", "4.5", "-2"]) assert.strictEqual(parseLapList(bad), null, "rejects " + JSON.stringify(bad));

// modes: strategy x pace x defend = 18 distinct setups, every other field untouched
let r = campaignItems("modes", BASE, 6, {});
assert.strictEqual(r.items.length, 18); assert.strictEqual(sigs(r.items).size, 18);
assert.ok(r.items.every(i => i.laps === 6 && i.key.split("|").slice(0, 16).join("|") === BASE.split("|").slice(0, 16).join("|") && field(i.key, 16) === "formula"));
assert.deepStrictEqual([...new Set(r.items.map(i => field(i.key, 17)))].sort(), ["Attack", "Balanced", "Safe"]);
assert.deepStrictEqual([...new Set(r.items.map(i => field(i.key, 18)))].sort(), ["Balanced", "Conserve", "Push"]);
assert.deepStrictEqual([...new Set(r.items.map(i => field(i.key, 19)))].sort(), ["Off", "On"]);

// tactics: the balanced baseline and one change at a time (6 setups)
r = campaignItems("tactics", BASE, 6, {});
assert.deepStrictEqual(r.items.map(i => i.tag), ["tactics baseline", "strategy safe", "strategy attack", "pace conserve", "pace push", "defend on"]);
assert.ok(r.items.every(i => [field(i.key, 17) !== "Balanced", field(i.key, 18) !== "Balanced", field(i.key, 19) !== "Off"].filter(Boolean).length <= 1), "one input at a time");

// chassis
r = campaignItems("chassis", BASE, 6, {});
assert.deepStrictEqual(r.items.map(i => field(i.key, 16)), ["formula", "v1 capsule"]);

// tyres at 4/6/8/10 from a 6-lap baseline: the base length first (the room can stay), then the others short to long; each length has all three compounds
r = campaignItems("tyres", BASE, 6, { laps: [4, 6, 8, 10] });
assert.strictEqual(r.items.length, 12);
assert.deepStrictEqual(r.items.map(i => i.laps), [6, 6, 6, 4, 4, 4, 8, 8, 8, 10, 10, 10]);
assert.deepStrictEqual(r.items.slice(0, 3).map(i => field(i.key, 10)), ["soft", "medium", "hard"]);
assert.ok(r.items.every(i => i.key.split("|").slice(0, 10).join("|") === BASE.split("|").slice(0, 10).join("|")), "car and driver stay as they are");
assert.strictEqual(r.items[0].tag, "tyre soft @6");
// a baseline fuel setting shorter than the race is cleared for the longer races only
const FUELED = BASE.replace("|hard||6|4|1|1|", "|hard|6|6|4|1|1|");
r = campaignItems("tyres", FUELED, 6, { laps: [4, 6, 8, 10] });
const fuelAt = {}; r.items.forEach(i => { fuelAt[i.laps] = field(i.key, 11); });
assert.deepStrictEqual(fuelAt, { 4: "6", 6: "6", 8: "", 10: "" });
// without a lap list the tyres are tested at the base length only
assert.strictEqual(campaignItems("tyres", BASE, 8, {}).items.length, 3);

// engine: the old comparison, as items with an offset
r = campaignItems("engine", BASE, 6, { offsets: [0, 1, -1] });
assert.deepStrictEqual(r.items.map(i => i.offset), [0, 1, -1]); assert.deepStrictEqual(r.items.map(i => field(i.key, 0) + "/" + field(i.key, 1)), ["7/7", "8/6", "6/8"]);
assert.ok(campaignItems("engine", BASE, 6, { offsets: [9] }).error, "an engine change past 10 is refused");
assert.ok(campaignItems("modes", "not a key", 6, {}).error);

// all: every campaign once, the same setup is never played twice
r = campaignItems("all", BASE, 6, { offsets: [0, 1], laps: [4, 6, 8, 10] });
assert.strictEqual(r.items.length, 19, "1 baseline + engine +1 + 5 tactics + v1 capsule + 11 other tyre/length cells = " + r.items.length);
assert.strictEqual(sigs(r.items).size, r.items.length);
assert.deepStrictEqual(r.items.map(i => i.laps).slice(0, 3), [6, 6, 6], "the base length comes first");
const lens = r.items.map(i => i.laps), firstOther = lens.findIndex(l => l !== 6); assert.ok(lens.slice(firstOther).every((l, i, a) => i === 0 || a[i - 1] <= l), "then the other lengths, short to long");

// the length a race must have
assert.strictEqual(expectedLaps({ compare: { kind: "tyres" }, item: { laps: 8 } }), 8);
assert.strictEqual(expectedLaps({ compare: { kind: "all" }, item: { laps: 4 } }), 4);
assert.strictEqual(expectedLaps({ compare: { kind: "engine", actualLaps: 6 }, item: { laps: 8 } }), 6, "the engine comparison keeps the length of its first race");
assert.strictEqual(expectedLaps({ compare: { actualLaps: 5 } }), 5, "a comparison saved by an older version is an engine comparison");
assert.strictEqual(expectedLaps({ compare: { createdLaps: 4 } }), 4);
assert.strictEqual(expectedLaps({ compare: { kind: "modes" }, item: null }), 0);

// ---- the experiments added in recorder 4.13: driver, crew, pit, nitro and rain tests
const keys = (items) => items.map(i => i.key);
r = campaignItems("driver", BASE, 4, {});
assert.ok(r.items.length >= 8 && r.items.length <= 14, "driver tests: " + r.items.length);
assert.ok(r.items.every(i => i.key.split("|").slice(0, 4).join("|") === BASE.split("|").slice(0, 4).join("|") && i.key.split("|").slice(10).join("|") === BASE.split("|").slice(10).join("|")), "only the six driver stats change");
assert.ok(r.items.every(i => i.key.split("|").slice(4, 10).reduce((a, b) => a + Number(b), 0) === 24), "every driver setup spends the same 18 points (the six stats add to 24 because each starts at 1)");
assert.ok(r.items.every(i => i.key.split("|").slice(4, 10).every(v => v >= 1 && v <= 10)));
assert.ok(r.items.some(i => /even spread/.test(i.tag)) && r.items.some(i => /\+3 racecraft \(-3 nerve\)/.test(i.tag)));
r = campaignItems("crew", BASE, 4, {});
assert.ok(r.items.length >= 6 && r.items.every(i => i.key.split("|").slice(12, 16).reduce((a, b) => a + Number(b), 0) === 12), "crew tests keep the 8 crew points");
r = campaignItems("pit", BASE, 4, { laps: [4, 8] });
assert.deepStrictEqual([...new Set(r.items.map(i => i.laps))].sort(), [4, 8], "stops are tried at the base length and the longest one");
assert.ok(r.items.every(i => field(i.key, 20) && RUN_PIT(field(i.key, 20))), "every item has a pit plan the runner can read");
assert.strictEqual(new Set(r.items.map(i => i.laps + field(i.key, 20))).size, r.items.length);
function RUN_PIT(x) { return api.RUN.parsePit(x) !== null; }
assert.ok(r.items.filter(i => i.laps === 8).every(i => field(i.key, 11) === "" || Number(field(i.key, 11)) >= 8), "a longer race does not keep the shorter race's fuel");
r = campaignItems("nitro", BASE, 4, {});
assert.deepStrictEqual(r.items.map(i => field(i.key, 21)), ["off", "longest", "second", "third", "all", "late"]);
assert.ok(r.items.every(i => api.RUN.parseNitro(field(i.key, 21)) !== null && field(i.key, 20) === undefined || field(i.key, 20) === ""));
r = campaignItems("wet", BASE, 4, {});
assert.strictEqual(r.items.length, 7); assert.strictEqual(r.items[0].tag, "dry baseline"); assert.ok(!r.items[0].wx, "the dry baseline needs no weather: it is what runs while the rain tests wait");
assert.ok(r.items.slice(1).every(i => i.wx === "rain"), "every rain test waits for rain");
assert.deepStrictEqual(r.items.slice(1).map(i => field(i.key, 10)), ["medium", "hard", "inter", "wet", "hard", "inter"]); assert.deepStrictEqual(r.items.slice(5).map(i => field(i.key, 20)), ["follow", "follow"]);
const all = campaignItems("all", BASE, 4, { offsets: [0, 1], laps: [4] }).items, full = campaignItems("full", BASE, 4, { offsets: [0, 1], laps: [4] }).items;
assert.ok(all.every(i => !i.wx && field(i.key, 20) === undefined && field(i.key, 21) === undefined), "all is what it was: none of the new experiments");
assert.ok(full.length > all.length + 25 && sigs(full).size === full.length, "full = all + driver + crew + pit + nitro + rain: " + full.length + " vs " + all.length);
assert.ok(full.some(i => i.wx) && full.some(i => field(i.key, 20)) && full.some(i => field(i.key, 21)) && full.some(i => /^driver/.test(i.tag)) && full.some(i => /^crew/.test(i.tag)));
assert.strictEqual(expectedLaps({ compare: { kind: "engine", actualLaps: 6 }, item: { laps: 8, request: true } }), 8, "a request brings its own race length");

// ---- which test next: the forecast, the room and the weather-gated tests
const mk = (wx, laps) => ({ tag: "t", key: BASE, laps: laps || 4, wx: wx || "" });
const FC = (state, on) => ({ on: on !== false, state, wetStart: false });
let items = [mk(), mk(), mk("rain"), mk("rain", 6)];
assert.deepStrictEqual(pickItem(items, {}, 3, null, 0, null, 0, 60), { index: 0 }, "blind (no lobby yet): the first ordinary test");
assert.deepStrictEqual(pickItem(items, { 0: 3 }, 3, FC("dry"), 4, 0, 0, 60), { index: 1 }, "dry lobby: on with the next ordinary test");
assert.deepStrictEqual(pickItem(items, { 0: 1 }, 3, FC("dry"), 4, 0, 0, 60), { index: 0 }, "a test being repeated is repeated");
assert.deepStrictEqual(pickItem(items, { 0: 1 }, 3, FC("rain"), 4, 0, 0, 60), { index: 2 }, "rain in a 4-lap room: the rain test of that length goes first, even in the middle of a repeat");
assert.deepStrictEqual(pickItem(items, { 0: 1 }, 3, FC("heavy"), 6, 0, 0, 60), { index: 3 }, "heavy rain in a 6-lap room: the 6-lap rain test");
assert.deepStrictEqual(pickItem(items, { 0: 1 }, 3, FC("rain"), 8, 0, 0, 60), { index: 0 }, "no rain test fits an 8-lap room: carry on with the ordinary one");
assert.deepStrictEqual(pickItem(items, { 0: 1 }, 3, FC("", false), 4, 0, 0, 60), { index: 0 }, "a room with no weather: no rain test");
assert.deepStrictEqual(pickItem(items, { 0: 3, 1: 3, 2: 3, 3: 0 }, 3, FC("dry"), 4, null, 0, 60), { index: 0, filler: true }, "only a rain test left and it is dry: repeat the least-run ordinary test instead of waiting");
assert.deepStrictEqual(pickItem(items, { 0: 3, 1: 2, 2: 3, 3: 0 }, 3, FC("dry"), 4, null, 5, 60), { index: 1 }, "an ordinary test with races left is not a filler");
assert.deepStrictEqual(pickItem(items, { 0: 3, 1: 3, 2: 3, 3: 0 }, 3, FC("dry"), 4, null, 60, 60), { index: 0, filler: true }, "weather alone never stops it: after any number of fillers it carries on with the least-run ordinary test");
assert.deepStrictEqual(pickItem(items, { 0: 3, 1: 3, 2: 3, 3: 3 }, 3, FC("rain"), 4, null, 0, 60), { none: "done" });
assert.deepStrictEqual(pickItem([mk("rain")], {}, 3, FC("dry"), 4, null, 0, 60).none.slice(0, 5), "every");
// what a recorded race really had
const wxRec = (states, on) => ({ hello: { v7: { weather: on } }, snapshots: states.map(w => ({ wx: w === null ? undefined : { out: { now: w } } })) });
assert.deepStrictEqual([raceForecast(wxRec(["dry", "dry"], true)).state, raceForecast(wxRec(["dry", "rain"], true)).state, raceForecast(wxRec(["rain", "heavy"], true)).state, raceForecast(wxRec([null], false)).on], ["dry", "rain", "heavy", false]);
console.log("campaign builders ok");
