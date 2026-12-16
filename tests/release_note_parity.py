"""The words the sheet script writes in a Ranked row's note (releaseNote_ in tools/pll_upload.gs) are the words the app writes (pll_release.release_note), so the two never fight over the same cell.
Synthetic numbers only. Needs node; skipped without it."""
import json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_release as R

HEAD = ["Map", "Status", "Release #", "Runs", R.AVG, "Candidate (not released yet)", "Setup key"]
CASES = [(1, 3, -0.123456, False), (4, 12, -1.2345, True), (7, 5, 0.0004, False), (2, 30, 2.5, True), (9, 4, -0.0004, False), (3, 6, 0, False)]


def main():
    if not shutil.which("node"):
        print("note parity skipped, node missing"); return
    py = []
    for n, runs, avg, cand in CASES:
        row = {"Map": "X", "Status": "Released", "Release #": str(n), "Runs": str(runs), R.AVG: str(avg), "Candidate (not released yet)": "a build" if cand else "", "Setup key": "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Balanced|Balanced|Off"}
        py.append(R.release_note(row))
    js = """var fs=require('fs');var src=fs.readFileSync('tools/pll_upload.gs','utf8');
var S=new Function('SpreadsheetApp','LockService','PropertiesService','Utilities','ContentService',src+'\\nreturn {releaseNote_:releaseNote_};')({},{},{},{},{});
var C=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify(C.map(function(c){return S.releaseNote_({rel:c[0],runs:c[1],avg:c[2],cand:c[3]});})));"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(CASES), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-600:]
    got = json.loads(out.stdout)
    for a, b in zip(py, got):
        assert a == b, (a, b)   # including the values that round to 0.000
    print("release note parity ok:", len(py), "cases")


if __name__ == "__main__":
    main()
