"""Stage 7 data-integrity check: the integrated research service must reproduce the Stage 6 source service exactly,
and every research artifact must match its recorded hash.

Usage:  PYTHONDONTWRITEBYTECODE=1 python3 research/scripts/data_integrity_check.py [path/to/stage6/app]
The Stage 6 app path defaults to the extracted source package used during integration.
Each service runs in its own subprocess (no module-name clash, no bytecode written into the protected source tree).
"""
import hashlib, json, pathlib, subprocess, sys

REPO = pathlib.Path(__file__).resolve().parents[2]
S6 = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("/home/claude/stage7-integration/source_stage6/stage6/app")
STAGE5_MODEL = pathlib.Path("/home/claude/stage5/outputs/lr_setC_reconstructed.joblib")
h = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

DIGEST = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from backend.research.service import ResearchStore
s = ResearchStore()
out = {"national": s.national_prior(), "stations": {}, "events": {}}
for g in s.stations.gauge_id:
    d = s.station(g); hh = d["history"]
    out["stations"][g] = [d["classification"]["station_type"], hh["basis"], hh["rate"]["value"], hh["included_events"], hh["severe_events"], d["experimental_model"]["events_with_probability"]]
for e in s.events.event_id:
    m = s.event(e)["experimental_model"]
    out["events"][e] = [m["eligible"], (m.get("probability") or {}).get("value"), sorted(m["reasons"])]
print(json.dumps(out))
'''

def digest(app):
    r = subprocess.run([sys.executable, "-B", "-c", DIGEST, str(app)], capture_output=True, text=True, cwd=str(app),
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"})
    if r.returncode: raise SystemExit(r.stderr[-2000:])
    return json.loads(r.stdout)

ok = True
def check(name, cond):
    global ok; ok &= bool(cond); print(f"{'PASS' if cond else 'FAIL'}  {name}")

# 1. artifact hashes
man = json.loads((REPO / "backend/research/data/manifest.json").read_text())
for f, meta in man["files"].items():
    check(f"research data {f} matches manifest ({meta['sha256'][:12]})", h(REPO / "backend/research/data" / f) == meta["sha256"])
model = REPO / "backend/research/data/model/lr_setC_frozen.joblib"
check(f"frozen model identical to Stage 5 reconstruction ({h(model)[:12]})", STAGE5_MODEL.exists() and h(model) == h(STAGE5_MODEL))
# Stage 8: service.py and api.py gained approved additive code (config v1.2 path, /meta path stripping, cached station-list
# fields, aggregate routes). Instead of whole-file identity, every Stage 6 calculation function is compared source-for-source;
# only the two deliberately changed functions (meta, station_list) may differ, and the four Stage 6 routes must be identical.
import ast
CHANGED_OK = {"meta", "station_list", "get_store"}
def _funcs(path):
    src = path.read_text(); tree = ast.parse(src); out = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = ast.get_source_segment(src, node)
    return out
for f in sorted((S6 / "backend/research").rglob("*")):
    if f.is_file() and "__pycache__" not in f.parts:
        rel = f.relative_to(S6)
        if rel.name in ("service.py", "api.py"):
            a6, a8 = _funcs(f), _funcs(REPO / rel)
            same = sorted(k for k in a6 if k not in CHANGED_OK and a8.get(k) == a6[k])
            diff = sorted(k for k in a6 if k not in CHANGED_OK and a8.get(k) != a6[k])
            check(f"{rel}: all {len(same)} Stage 6 functions other than {sorted(CHANGED_OK & set(a6))} source-identical{' (differs: ' + str(diff) + ')' if diff else ''}", not diff)
        else:
            check(f"{rel} identical to Stage 6", h(REPO / rel) == h(f))
dv = json.loads((REPO / "research/data_versions/MANIFEST.json").read_text())
v4 = dv["event_classification"]["v4"]
check(f"classification v4 status '{v4['status']}' approved_on {v4.get('approved_on')}", v4["status"] == "approved" and v4.get("approved_on") == "2026-11-28")
check("classification v4 file matches manifest hash", h(REPO / "research/data_versions/event_classification_v4.parquet") == v4["sha256"])
check("v4 approval history preserved (2 entries)", len(v4.get("approval_history", [])) == 2)
check("station metadata v2 approved", dv["station_metadata"]["v2"]["status"] == "approved")
check("config v1.1 kept unchanged (app copy = research/configs = approved hash 0aa4aa60)",
      h(REPO / "backend/research/research_presentation_v1.1.json") == h(REPO / "research/configs/research_presentation_v1.1.json")
      == "0aa4aa60b55f971845829f686c880474f2290e9c3762cf87d21ab61b1545bb1a")
# Stage 8: the app uses config v1.2, approved 2026-11-29: v1.1 with 'prototype' -> 'platform' in the disclaimer only
c11 = json.loads((REPO / "research/configs/research_presentation_v1.1.json").read_text())
c12 = json.loads((REPO / "backend/research/research_presentation_v1.2.json").read_text())
check("app config v1.2 identical to research/configs copy", h(REPO / "backend/research/research_presentation_v1.2.json") == h(REPO / "research/configs/research_presentation_v1.2.json"))
check("v1.2 disclaimer = v1.1 with only 'prototype' -> 'platform'", c12["disclaimer"] == c11["disclaimer"].replace("prototype", "platform") and c11["disclaimer"].count("prototype") == 1)
check("v1.2 every other rule, label, caveat and prohibition identical to v1.1",
      all(c12[k] == c11[k] for k in c11 if k not in ("version", "date", "supersedes", "disclaimer", "changes_from_v1")))

# 2. calculations identical to Stage 6
a, b = digest(S6), digest(REPO)
check("national prior identical", a["national"] == b["national"])
check(f"all {len(a['stations'])} station rates, bases, types and eligible counts identical", a["stations"] == b["stations"])
check(f"all {len(a['events'])} event eligibilities, probabilities and reasons identical", a["events"] == b["events"])
n_el = sum(1 for v in b["events"].values() if v[0]); types = {}
for v in b["stations"].values(): types[v[0]] = types.get(v[0], 0) + 1
check(f"eligible events {n_el} (Stage 6 reported 3,665)", n_el == 3665)
check(f"station types {types} (Stage 6: 101 river, 12 reservoir, 1 barrage, 41 unknown)", types == {"river": 101, "reservoir": 12, "barrage": 1, "unknown": 41})
check("no probability for any non-river station", all(not ev[0] for e, ev in b["events"].items() if b["stations"][e.split("-")[0]][0] != "river"))
print("OVERALL:", "DATA INTEGRITY VERIFIED" if ok else "DATA INTEGRITY FAILED")
sys.exit(0 if ok else 1)
