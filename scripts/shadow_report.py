"""Shadow-mode and staged-autonomy report from the agent's own records (FR-16 to FR-19, A6).

    python scripts\\shadow_report.py --out docs\\SHADOW_REPORT.md

Reads state/stages.json (every proposal and the human decision on it) and state/audit.jsonl (stage changes, kill
switch, emergency holds, policy checks). Writes Markdown to stdout. No model calls, no personal data."""
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
state = ROOT / "state"
stages = json.loads((state / "stages.json").read_text(encoding="utf-8"))
audit = [json.loads(x) for x in (state / "audit.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
policy = json.loads((ROOT / "policy" / "policy.json").read_text(encoding="utf-8"))
NAMES = {k: v["name"] for k, v in policy["rules"]["actions"].items()}
out = []
w = out.append

w("# Shadow-mode and staged-autonomy report\n")
w(f"Generated from `state/stages.json` and `state/audit.jsonl` ({len(audit)} audit records). "
  "Agreement = the human approved the agent's proposal. A critical disagreement = a human rejected a proposed "
  "high-impact action (A-05 to A-08). Rules: A6 (promote: 200 cases, 95% agreement, 0 critical; "
  "demote: more than 3 errors in the latest 100, or any critical failure) and A7 (a named role approves).\n")
w("## 1. Agreement by action type\n")
w("| Action | Stage now | Proposed | Reviewed | Approved | Rejected | Agreement | Critical | Waiting |")
w("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
for a, v in sorted(stages["actions"].items()):
    oc = v["outcomes"]
    rev = [o for o in oc if o.get("reviewed")]
    ap = sum(1 for o in rev if o["agree"])
    rj = len(rev) - ap
    cr = sum(1 for o in rev if o.get("critical"))
    ag = f"{ap / len(rev):.1%}" if rev else "-"
    w(f"| {a} {NAMES.get(a, '')} | {v['stage']} | {len(oc)} | {len(rev)} | {ap} | {rj} | {ag} | {cr} | {len(oc) - len(rev)} |")
w("\n## 2. Disagreements (proposals a human rejected)\n")
w("Each one is a recommendation the agent got wrong (or that the reviewer judged differently). They are the "
  "first place to look for error analysis.\n")
w("| Action | Case | Stage when proposed | Critical |")
w("| --- | --- | --- | --- |")
n = 0
for a, v in sorted(stages["actions"].items()):
    for o in v["outcomes"]:
        if o.get("reviewed") and not o["agree"]:
            n += 1
            w(f"| {a} | {o['case_id']} | {o.get('stage')} | {'yes' if o.get('critical') else 'no'} |")
if not n:
    w("| none | | | |")
w("\n## 3. Stage changes, promotions and kill switch (from the audit log)\n")
w("| Time | Record | Actor | Detail |")
w("| --- | --- | --- | --- |")
for r in audit:
    if r["action"] in ("stage_change", "stage_promotion_proposed", "stage_promotion_refused", "kill_switch"):
        ev = r.get("evidence") or {}
        detail = r.get("outcome") or ""
        if ev.get("action_type"):
            detail = f"{ev['action_type']}: {detail}"
        if ev.get("reason"):
            detail += f" ({ev['reason']})"
        w(f"| {r['time']} | {r['action']} | {r['actor']} | {detail} |")
w("\n## 4. What the agent did on its own after promotion\n")
emer = [r for r in audit if r["action"] == "A-04 place_hold"]
pol = [r for r in audit if r["action"] == "policy_check" and (r.get("evidence") or {}).get("action_type") == "A-04"]
w(f"- A-04 policy checks: {len(pol)} ({dict(Counter(r['outcome'] for r in pol))})")
w(f"- Holds executed by the agent: {len(emer)} ({dict(Counter(r['outcome'] for r in emer))}), all under the A8 emergency rule "
  "(stage Approval: nothing else is executed alone)")
w(f"- Policy versions seen in the log: {dict(Counter(r.get('policy_version') for r in audit))}")
w("\n## 5. Current stages (as served by GET /stages)\n")
w("| Action | Stage | Max stage (A3) | Pending promotion |")
w("| --- | --- | --- | --- |")
for a, v in sorted(stages["actions"].items()):
    pp = v.get("pending_promotion")
    w(f"| {a} | {v['stage']} | {policy['rules']['actions'][a].get('max_stage', 'approval')} | {pp['to'] + ' (awaiting ' + pp['needs_approval_by'] + ')' if pp else '-'} |")
w(f"\nKill switch: {'ON' if stages.get('kill_switch', {}).get('on') else 'off'}")
text = "\n".join(out) + "\n"
if "--out" in sys.argv:
    target = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
    target.write_text(text, encoding="utf-8")       # UTF-8 file (PowerShell's ">" would write UTF-16)
    print(f"written {target}")
else:
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
