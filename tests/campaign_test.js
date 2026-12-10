// The recorder's test campaigns: which setups each campaign plays, in what order, at what race length, and how a race's length is checked.
// The functions are cut out of the recorder's own source, so this tests the shipped code.
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
const between = (a, b) => { const i = src.indexOf(a), j = src.indexOf(b, i); assert.ok(i >= 0 && j > i, "markers " + a + " .. " + b); return src.slice(i, j); };
const runner = between("// ==RUNNER CORE START==", "// ==RUNNER CORE END==");
const region = between("  function comparisonKeys(baseKey, offsets) {", "  function sameTrack(actual, expected) {");
const api = new Function("window", "document", runner + "\nvar RUNNER_CHASSIS = 'formula';\n" + region + "\nreturn { RUN: typeof RUN !== 'undefined' ? RUN : null, comparisonKeys: comparisonKeys, parseLapList: parseLapList, keyWith: keyWith, itemSig: itemSig, campaignItems: campaignItems, expectedLaps: expectedLaps };")({}, {});
const { campaignItems, parseLapList, expectedLaps, itemSig } = api;

const BASE = "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off";
const field = (k, i) => k.split("|")[i];
const sigs = (items) => new Set(items.map(i => itemSig(i.key, i.laps)));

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
console.log("campaign builders ok");
