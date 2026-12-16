// Maps with no pit lane (recorder 5.90): the runner's "pit crew setup is required for races other than four laps" rule must not apply when the sheet says the map has no pit lane.
const fs = require("fs"), assert = require("assert");
const RUN = new Function(fs.readFileSync("tools/pll_runner_core.js", "utf8") + "\nreturn RUN;")();
const rec = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
const doc = { querySelectorAll: () => [], querySelector: () => null, body: { innerText: "" } };   // an empty page: only the early refusal is looked at
const REFUSAL = "a pit crew setup is required for races other than four laps";
(async () => {
  const noCrew = RUN.parseKey("8|6|1|1|10|4|1|1|1|7|||||||v1||Conserve|Off");
  assert.strictEqual(noCrew.crewSpecified, false); assert.strictEqual(noCrew.budgets.crew, null);
  assert.strictEqual(await RUN.applyLobby(noCrew, doc, 0, null, 6), REFUSAL, "a map with a pit lane: six laps without a crew is still refused");
  assert.notStrictEqual(await RUN.applyLobby(noCrew, doc, 0, null, 4), REFUSAL, "four laps stay allowed");
  for (const laps of [3, 4, 6, 10]) {
    const p = RUN.parseKey("8|6|1|1|10|4|1|1|1|7|||||||v1||Conserve|Off"); p.noPitLane = true;
    assert.notStrictEqual(await RUN.applyLobby(p, doc, 0, null, laps), REFUSAL, "no pit lane: " + laps + " laps are not refused");
  }
  const full = RUN.parseKey("7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off"); assert.strictEqual(full.crewSpecified, true);
  // the recorder: every place that refuses a crewless key lets a no-pit-lane plan through, and the flag comes from the sheet's answer
  const refusals = rec.match(/crewSpecified === false && Number\((r\.laps|laps)\) !== 4[^)]*\)/g) || [];
  assert.ok(refusals.length >= 3 && refusals.every(x => /noPitLane/.test(x)), "every crewless-key refusal checks noPitLane: " + refusals.join(" | "));
  assert.ok(/skipCrew = plan && plan\.crewSpecified === false && \(Number\(laps\) === 4 \|\| !!plan\.noPitLane\)/.test(rec), "the starting-setup comparison skips the crew on such a map");
  assert.ok(/r\.plan\.noPitLane = !!got\.noPit/.test(rec), "the flag is read from the sheet's answer");
  assert.ok(/np2 = !!\(r\.plan && r\.plan\.noPitLane\)[^}]*r\.plan\.noPitLane = true/.test(rec), "a weather switch to another plan row keeps the flag");
  console.log("runner no-pit-lane tests ok");
})().catch(e => { console.error(e); process.exit(1); });
