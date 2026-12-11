#!/usr/bin/env python3
"""Copy tools/pll_runner_core.js into tools/pll_recorder.user.js between its markers (the core file carries the markers itself)."""
import sys
core = open("tools/pll_runner_core.js").read().rstrip("\n")
r = open("tools/pll_recorder.user.js").read()
a, b = "// ==RUNNER CORE START==", "// ==RUNNER CORE END=="
ia = r.index(a); ib = r.index(b, ia) + len(b)
out = r[:ia] + core + r[ib:]
assert out.count(a) == 1 and out.count(b) == 1, "markers must stay single"
open("tools/pll_recorder.user.js", "w").write(out)
print("embedded", len(core), "bytes")
