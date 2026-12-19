// alpha.82 planner and cleaning rules in tools/pll_upload.gs (pure functions, no spreadsheet needed).
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
const S = new Function("Utilities", src + "\nreturn { clean_, impossible_, planRound_, LEAD_CAP, MAX_RUNS };")({ formatDate: () => "" });

// 1. a lap under half the usual time is a glitch: it is dropped from the clean laps and the race total is not trusted
const c = S.clean_([33, 30, 30, 12.2, 30.2, 29.9, 30.1]);
assert.ok(c.dropped.indexOf(4) >= 0, "lap 4 dropped: " + JSON.stringify(c.dropped)); assert.strictEqual(c.n, 5);
assert.ok(S.impossible_([33, 30, 30, 12.2, 30]), "impossible lap seen"); assert.ok(!S.impossible_([33, 30, 30, 29, 31]), "normal race is fine"); assert.ok(!S.impossible_([30, 12]), "two laps are too few to judge");
const slow = S.clean_([33, 30, 30, 45, 30.2, 29.9]); assert.ok(slow.dropped.indexOf(4) >= 0, "a slow lap is still dropped"); assert.strictEqual(S.clean_([33, 30, 30, 29.5, 30.2]).dropped.join(), "1", "a normal fast lap is kept");
console.log("impossible laps: ok");

// 2. planner: the leader is not repeated once it has LEAD_CAP runs, and a setup with MAX_RUNS runs is not picked as a challenger again
const K = (e, h) => `${e}|${h}|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off`;
const run = (key, delta, plan) => ({ key, median: 31, delta, weather: "dry", changed: false, round: 1, planId: plan || "", disturbed: false });
const lead = K(7, 7), side = K(8, 6);
const mk = (nLead, nSide) => [].concat(Array.from({ length: 6 }, (_, i) => run(lead, 0.1 * (i % 3), "CAL")), Array.from({ length: nLead }, (_, i) => run(lead, -0.5 + 0.02 * (i % 5))), Array.from({ length: nSide }, (_, i) => run(side, -0.3 + 0.02 * (i % 5))));
const rep = (rows) => rows.filter(r => /^Repeat the leader/.test(r[4])).length, plan = (runs) => S.planRound_(runs, [], "Albert");
assert.ok(rep(plan(mk(S.LEAD_CAP - 7, 3))) >= 1, "a leader under the cap is repeated");   // 6 CAL + (cap-7) = cap-1 runs
assert.strictEqual(rep(plan(mk(S.LEAD_CAP, 3))), 0, "a leader at the cap is not repeated");
const heavy = plan(mk(S.LEAD_CAP, S.MAX_RUNS)), asks = heavy.filter(r => r[2] === side);
assert.strictEqual(asks.length, 0, "a setup that already has MAX_RUNS runs is not queued again: " + JSON.stringify(heavy.map(r => r[4])));
assert.ok(heavy.length > 0, "the round is still filled with other setups");
console.log("leader and challenger caps: ok");
console.log("ALPHA82 ALL OK");
