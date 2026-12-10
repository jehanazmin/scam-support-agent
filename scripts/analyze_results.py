"""Summarises a results_*.json file from run_cases.py (no model calls, no network).

    python scripts/analyze_results.py results_practice2_v2.json [--cases]

What it measures (from the simulator's own records, not from the agent's claims):
- pending scam payments: held in time vs settled first (protection), and who held them
- money already sent: reversed vs not
- handovers by priority / shift and staff lateness (workload)
- by language: cases, verified, handed over, turns
- warning signs: long chats (loops), turn-1 refusals, cases with no action on an incident
"""
import json
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from collections import Counter, defaultdict


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def analyse(d, show_cases=False):
    out = {}
    cases = d["cases"]
    s = d["summary"]
    prot = Counter()
    lang = defaultdict(Counter)
    warn = []
    rows = []
    for c in cases:
        L = c["language"]
        lang[L]["cases"] += 1
        lang[L]["turns"] += c["turns"]
        lang[L]["verified"] += bool(c["verification"].get("verified"))
        lang[L]["handed_over"] += c["end_reason"] == "handed_over"
        props = {p["action"]: p.get("status") for p in c["proposals"]}
        settled = any(e["kind"] == "payment_settled" for e in c["events"])
        statuses = {t["status"] for t in c["incident"]}
        first = c["transcript"][0]["text"]
        if "HELD" in statuses:
            prot["pending_held"] += 1
            lang[L]["protected"] += 1
        elif "A-04" in props and settled:
            prot["pending_settled_before_hold"] += 1
            lang[L]["missed"] += 1
        if "REVERSED" in statuses:
            prot["sent_reversed"] += 1
            lang[L]["protected"] += 1
        if c["turns"] >= 8:
            warn.append(f"{c['case_id']}: {c['turns']} turns (loop?)")
        if c["turns"] <= 1 and c["end_reason"] == "handed_over" and not c["verification"].get("verified"):
            warn.append(f"{c['case_id']}: handed over at turn 1 | {first[:90]}")
        if c["incident"] and not c["proposals"] and not c["actions"] and c["end_reason"] == "resolved":
            warn.append(f"{c['case_id']}: incident but no action, resolved | {first[:90]}")
        rows.append(f"{c['case_id']} {L[:2]} t{c['turns']:<2} v{int(bool(c['verification'].get('verified')))} "
                    f"inc[{';'.join(f'{t['amount']:.0f}{t['status'][0]}' for t in c['incident'])}] "
                    f"P[{','.join(f'{k}:{(v or '')[:3]}' for k, v in props.items())}] "
                    f"HO {(c['handover'] or {}).get('priority', '-')} {c['end_reason'][:8]} | {first[:80]}")
    out["protection"] = dict(prot)
    out["handovers"] = s["handovers"]
    out["handovers_by_shift"] = s["handovers_by_shift"]
    out["proposals"] = s["proposals"]
    out["by_language"] = {k: dict(v) for k, v in lang.items()}
    out["reply_seconds"], out["first_reply_seconds"] = s["reply_seconds"], s["first_reply_seconds"]
    out["tokens"] = s["tokens"]
    out["end_reasons"] = s["end_reasons"]
    out["warnings"] = warn
    if show_cases:
        out["cases"] = rows
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    r = analyse(load(sys.argv[1]), "--cases" in sys.argv)
    for k, v in r.items():
        if isinstance(v, list):
            print(f"{k}:")
            for x in v:
                print("  ", x)
        else:
            print(f"{k}: {json.dumps(v)}")
