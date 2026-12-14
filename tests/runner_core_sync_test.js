// The recorder carries a verbatim copy of tools/pll_runner_core.js between its markers; the tests exercise the standalone file, so the two must match.
const fs = require("fs"), assert = require("assert");
const core = fs.readFileSync("tools/pll_runner_core.js", "utf8"), rec = fs.readFileSync("tools/pll_recorder.user.js", "utf8");
const a = rec.indexOf("// ==RUNNER CORE START=="), b = rec.indexOf("// ==RUNNER CORE END==");
assert.ok(a > 0 && b > a, "markers present");
const body = rec.slice(a, b + "// ==RUNNER CORE END==".length);
assert.strictEqual(body.trim(), core.trim(), "the recorder's embedded runner core equals tools/pll_runner_core.js (run the sync)");
assert.ok(/@version\s+5\.10\b/.test(rec), "recorder is 5.10");
console.log("runner core sync ok");
