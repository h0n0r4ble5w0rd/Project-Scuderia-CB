// The tactics a test race started with. The game page re-sends its own last strategy / pace / defend values when a race starts (left over from the previous race's clicks),
// then the test runner sends the plan's: the run's setup key must carry the plan's values, or the finished race matches no plan row and its claim is left hanging.
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
const grab = re => { const m = re.exec(src); assert.ok(m, "missing in the recorder: " + re); return m[0]; };
const code = [grab(/function isObj\(x\)[^\n]*\n/), grab(/function vocab\(v, words\)[^\n]*\n/), grab(/var PACE_WORDS = [^\n]*\n/),
  src.slice(src.indexOf("function inputTactics(rec)"), src.indexOf("function inputLog(rec)"))].join("\n");
const inputTactics = new Function(code + "\nreturn inputTactics;")();
const page = (m) => ({ at: 1, msg: Object.assign({ type: "input" }, m), by: "page" }), run = (m) => ({ at: 2, msg: Object.assign({ type: "input" }, m), by: "runner" });

// stale page values, then the runner's: the runner's are the setup
assert.deepStrictEqual(inputTactics({ inputs: [page({ aggression: "safe", pace: "push", defend: false }), run({ aggression: "balanced" }), run({ pace: "neutral" }), run({ defend: false })] }),
  { strategy: "Balanced", mode: "Balanced", defend: "Off" });
// the runner's first value of a kind wins over its own later (scheduled) change
assert.deepStrictEqual(inputTactics({ inputs: [page({ aggression: "safe" }), run({ aggression: "attack" }), run({ pace: "neutral" }), run({ pace: "push" })] }),
  { strategy: "Attack", mode: "Balanced" });
// a kind the runner never set falls back to the page's first value
assert.deepStrictEqual(inputTactics({ inputs: [page({ aggression: "safe", pace: "push", defend: true }), run({ aggression: "attack" })] }),
  { strategy: "Attack", mode: "Push", defend: "On" });
// a hand-played race (no runner message): the first value sent, as before; recordings from older builds have no "by" and behave the same
assert.deepStrictEqual(inputTactics({ inputs: [page({ aggression: "safe", pace: "push", defend: false }), page({ aggression: "attack" })] }), { strategy: "Safe", mode: "Push", defend: "Off" });
assert.deepStrictEqual(inputTactics({ inputs: [{ at: 1, msg: { type: "input", aggression: "attack" } }, { at: 2, msg: { type: "input", aggression: "safe" } }] }), { strategy: "Attack" });
assert.deepStrictEqual(inputTactics({ inputs: [] }), {});
console.log("start tactics test ok");
