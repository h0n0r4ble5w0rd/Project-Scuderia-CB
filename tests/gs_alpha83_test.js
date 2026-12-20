// alpha.83: a final lap the recording missed is recovered from the game's gap to the winner (pure functions in tools/pll_upload.gs, synthetic races only).
const fs = require("fs"), assert = require("assert");
const src = fs.readFileSync("tools/pll_upload.gs", "utf8");
const S = new Function("Utilities", src + "\nreturn { factsOf_, lastLapFromGap_ };")({ formatDate: () => "2026-12-19 12:00" });
const KEY = "5|5|5|5|5|5|5|5|5|5|medium||4|4|4|4|v1|Balanced|Balanced|Off";
const DELTA = 9, LAPS = 5;   // columns of the facts row: race delta, clean delta
const facts = (j) => S.factsOf_(Object.assign({ race: "r1", driver: "tester", laps: 4, weather: "dry", weatherChanged: false, weatherByLap: [], times: [], others: {}, result: {} }, j), KEY, [], "Test map");
const rd = (f) => f[DELTA];

// 1. both lists complete: the race delta is the difference of the totals, as before
const full = facts({ times: [32, 30, 30, 30], others: { bot_1: [31, 29, 29, 29] }, result: { Pos: 2, "Gap to winner": 4 } });
assert.strictEqual(rd(full), 4, "complete race: " + rd(full));

// 2. our last lap is missing and we finished behind: it is the winner's total plus the gap minus our other laps (118 + 6 = 124; 124 - 92 = 32)
const lost = facts({ times: [32, 30, 30, null], others: { bot_1: [31, 29, 29, 29] }, result: { Pos: 2, "Gap to winner": 6 } });
assert.strictEqual(rd(lost), 6, "recovered race delta is the gap: " + rd(lost));
assert.strictEqual(S.lastLapFromGap_([32, 30, 30, null], 4, { Pos: 2, "Gap to winner": 6 }, 118), 124, "recovered race total");
// the same race with the lap present gives the same delta (the recovery changes nothing when the lap was recorded)
const same = facts({ times: [32, 30, 30, 32], others: { bot_1: [31, 29, 29, 29] }, result: { Pos: 2, "Gap to winner": 6 } });
assert.strictEqual(rd(same), rd(lost), "recovered and recorded agree");

// 3. nothing is made up when the gap is missing, we won, we did not finish, there are several other cars, or the lap would be out of range
const none = (j) => assert.strictEqual(rd(facts(j)), "", "no race delta expected for " + JSON.stringify(j.result) + " " + Object.keys(j.others).length + " other(s)");
const lap4 = { times: [32, 30, 30, null], others: { bot_1: [31, 29, 29, 29] } };
none(Object.assign({}, lap4, { result: { Pos: 2 } }));                                         // the game gave no gap
none(Object.assign({}, lap4, { result: { Pos: 2, "Gap to winner": null } }));
none(Object.assign({}, lap4, { result: { Pos: 1, "Gap to winner": 6 } }));                      // we are not behind the winner
none(Object.assign({}, lap4, { result: { Pos: 2, "Gap to winner": 6, DNF: "yes (mechanical)" } }));
none(Object.assign({}, lap4, { result: { Pos: 2, "Gap to winner": 0 } }));
none(Object.assign({}, lap4, { result: { Pos: 2, "Gap to winner": 400 } }));                    // a last lap of 5 minutes is not a lap
none(Object.assign({}, lap4, { result: { Pos: 2, "Gap to winner": -3 } }));
none({ times: [32, 30, 30, null], others: { bot_1: [31, 29, 29, 29], bot_2: [31, 29, 29, 29] }, result: { Pos: 3, "Gap to winner": 6 } });   // two other cars: the winner is not known
none({ times: [32, 30, null, 30], others: { bot_1: [31, 29, 29, 29] }, result: { Pos: 2, "Gap to winner": 6 } });                           // a missing lap in the middle is not the final lap
none({ times: [32, 30, 30, null], others: { bot_1: [31, 29, 29, null] }, result: { Pos: 2, "Gap to winner": 6 } });                         // the winner's own list is not complete
console.log("recovered final lap: ok");

// 4. the recovered total feeds the same delta as a recorded one in a longer race, and a pit-lap-sized last lap is still accepted
const long = facts({ laps: 6, times: [33, 30, 30, 30, 30, null], others: { bot_1: [31, 29, 29, 29, 29, 29] }, result: { Pos: 2, "Gap to winner": 9 } });
assert.strictEqual(rd(long), 9, "six-lap race: " + rd(long));
assert.ok(S.lastLapFromGap_([33, 30, 30, 30, 30, null], 6, { Pos: 2, "Gap to winner": 40 }, 176) !== null, "a slow last lap (a pit stop) is still within range");
console.log("longer race: ok");
console.log("ALPHA83 ALL OK");
