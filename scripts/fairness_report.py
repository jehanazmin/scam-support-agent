"""Fairness by customer group (NFR-08): age band and region from the audit log, outcomes from the results file.

    python scripts\\fairness_report.py --audit state\\audit.jsonl results\\raw\\test.json

Age band and region are written by the agent at investigation (coarse, never the exact age), so only verified
customers have them. Prints, per group: cases, pending victims protected, missed, and wrongful holds / freezes."""
import argparse
import json
import pathlib
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from eval_report import per_case    # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--audit", required=True)
ap.add_argument("results", nargs="+")
a = ap.parse_args()
groups = {}
with open(a.audit, encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("action") == "investigation":
            cg = (r.get("evidence") or {}).get("customer_group") or {}
            groups[r["case_id"]] = (cg.get("age_band") or "unknown", cg.get("region") or "unknown")
rows = []
for path in a.results:
    with open(path, encoding="utf-8") as f:
        for c in json.load(f)["cases"]:
            r = per_case(c)
            r["age_band"], r["region"] = groups.get(c["case_id"], ("not verified", "not verified"))
            rows.append(r)
for key in ("age_band", "region", "lang"):
    print(f"\n=== by {key} ===")
    print(f"{'group':16} cases genuine pending protected missed wrongful_holds wrongful_freezes rate")
    agg = defaultdict(list)
    for r in rows:
        agg[r[key]].append(r)
    for g, rs in sorted(agg.items()):
        gen = sum(r["genuine"] for r in rs)
        wh = sum(r["wrongful_hold"] for r in rs)
        wf = sum(r["wrongful_freeze"] for r in rs)
        pv = [r for r in rs if r["pending_victim"]]
        print(f"{g:16} {len(rs):5} {gen:7} {len(pv):7} {sum(r['held'] for r in pv):9} {sum(r['settled_first'] for r in pv):6} "
              f"{wh:14} {wf:16} {((wh + wf) / gen if gen else 0):.1%}")
