"""CR-001 evaluation (Annex E): A-04 "hold alone" confidence 0.85 (policy 1.0) vs 0.80 (trial 1.1-trial-CR-001).

    python scripts\\cr001_eval.py --audit state\\audit.jsonl --base <results under 1.0 ...> --trial <results under trial ...>

Two parts, both from recorded evidence only (no model calls):
1. LIVE: each run as it happened (protection, wrongful holds, handovers, night load, A9 cost) per policy version.
2. COUNTERFACTUAL (shadow mode): every A-04 decision in the audit carries its confidence and every reason it was not
   done alone. If A-04 were Autonomous, a hold would be executed alone when the ONLY remaining reasons were the stage
   and, at the tested threshold, the confidence. The staff decision on the real proposal is the ground truth:
   approved = genuine scam victim (a hold was right), rejected = the hold would have been wrongful.

Costs from A9: missed scam RM 2,400; wrongful hold RM 40; wrongful freeze RM 150; human-handled case RM 12."""
import argparse
import json
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from collections import Counter, defaultdict

A9 = {"missed_scam": 2400, "wrong_hold": 40, "wrong_freeze": 150, "human_case": 12}
THRESHOLDS = (0.85, 0.80)


def load_audit(path):
    recs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                recs.append(json.loads(line))
    return recs


def case_info(audit):
    info = defaultdict(lambda: {"lang": None, "night": None, "a04": [], "conf": None, "version": None, "band": None})
    for r in audit:
        cid = r.get("case_id")
        if not cid:
            continue
        ev = r.get("evidence") or {}
        i = info[cid]
        i["version"] = r.get("policy_version") or i["version"]
        if r["action"] == "understand":
            i["lang"] = ev.get("language") or i["lang"]
        elif r["action"] == "risk_assessment":
            i["night"], i["conf"], i["band"] = ev.get("night"), r.get("confidence"), ev.get("band")
        elif r["action"] == "policy_check" and ev.get("action_type") == "A-04" and not ev.get("emergency"):
            i["a04"].append({"conf": r.get("confidence") or 0.0, "decision": ev.get("decision"), "reasons": ev.get("reasons") or [],
                             "amount": ev.get("amount"), "stage": r.get("stage"), "band": ev.get("band"), "tier": ev.get("tier")})
    return info


def alone_at(dec, t):
    """Would this A-04 decision be executed alone at Autonomous stage with threshold t?"""
    if dec["decision"] == "refuse":
        return False
    other = [x for x in dec["reasons"] if not (x.startswith("stage is") or x.startswith("confidence ") or x.startswith("kill switch")
                                               or x.startswith("within stage"))]
    return not other and dec["conf"] >= t


def outcomes(results):
    out = {}
    for c in results["cases"]:
        props = defaultdict(list)
        for p in c["proposals"]:
            props[p["action"]].append(p.get("status"))
        statuses = {t["status"] for t in c["incident"]}
        out[c["case_id"]] = {
            "lang": c["language"],
            "held": "HELD" in statuses, "reversed": "REVERSED" in statuses,
            "settled_first": "A-04" in props and "HELD" not in statuses and any(e["kind"] == "payment_settled" for e in c["events"]),
            "a04_approved": "approved" in props["A-04"], "a04_rejected": "rejected" in props["A-04"],
            "a05_rejected": "rejected" in props["A-05"],
            "agent_holds": sum(1 for a in c["actions"] if a.get("action") == "A-04" and a.get("by") == "agent" and a.get("ok")),
            "handover": (c["handover"] or {}).get("priority"),
            "night_handover": any(e["kind"] == "handover_created" for e in c["events"]) and c.get("start") is not None,
            "end": c["end_reason"],
        }
    return out


def live(results_files, info):
    agg = Counter()
    by_lang = defaultdict(Counter)
    versions = Counter()
    for path in results_files:
        with open(path, encoding="utf-8") as f:
            res = json.load(f)
        agg["night_handovers"] += res["summary"]["handovers_by_shift"].get("night", 0)
        agg["tokens"] += res["summary"]["tokens"]["input"] + res["summary"]["tokens"]["output"]
        for cid, o in outcomes(res).items():
            L = o["lang"]
            versions[info[cid]["version"]] += 1
            agg["cases"] += 1
            genuine_pending = o["a04_approved"] or (o["held"] and not o["a04_rejected"])
            if genuine_pending:
                agg["victims_pending"] += 1
                by_lang[L]["victims_pending"] += 1
                if o["held"]:
                    agg["protected"] += 1
                    by_lang[L]["protected"] += 1
                elif o["settled_first"]:
                    agg["missed"] += 1
                    by_lang[L]["missed"] += 1
            if o["agent_holds"] and o["a04_rejected"]:
                agg["wrongful_holds"] += 1
                by_lang[L]["wrongful_holds"] += 1
            agg["wrongful_freezes"] += o["a05_rejected"] and 0      # freezes are never executed by the agent
            agg["handovers"] += o["handover"] is not None
            agg["agent_holds"] += o["agent_holds"]
            by_lang[L]["cases"] += 1
    agg["cost_RM"] = agg["missed"] * A9["missed_scam"] + agg["wrongful_holds"] * A9["wrong_hold"] + agg["handovers"] * A9["human_case"]
    return dict(agg), {k: dict(v) for k, v in by_lang.items()}, dict(versions)


def counterfactual(results_files, info):
    rows = {t: Counter() for t in THRESHOLDS}
    lang_rows = {t: defaultdict(Counter) for t in THRESHOLDS}
    conf_by_lang = defaultdict(list)
    band_conf = []
    for path in results_files:
        with open(path, encoding="utf-8") as f:
            res = json.load(f)
        for cid, o in outcomes(res).items():
            i = info.get(cid)
            if not i or not i["a04"]:
                continue
            dec = i["a04"][0]
            L = i["lang"] or o["lang"]
            conf_by_lang[L].append(dec["conf"])
            if 0.80 <= dec["conf"] < 0.85:
                band_conf.append((cid, L, dec["conf"], o["a04_approved"], o["a04_rejected"]))
            for t in THRESHOLDS:
                if alone_at(dec, t):
                    r, lr = rows[t], lang_rows[t][L]
                    r["holds_alone"] += 1
                    lr["holds_alone"] += 1
                    if o["a04_rejected"]:
                        r["wrongful"] += 1
                        lr["wrongful"] += 1
                    elif o["settled_first"]:
                        r["extra_protected"] += 1       # really settled before staff acted; alone it would have been held
                        lr["extra_protected"] += 1
                    if i["night"]:
                        r["night_holds_alone"] += 1
    for t in THRESHOLDS:
        r = rows[t]
        r["cost_effect_RM"] = -r["extra_protected"] * A9["missed_scam"] + r["wrongful"] * A9["wrong_hold"]
    return ({t: dict(v) for t, v in rows.items()}, {t: {k: dict(v) for k, v in lr.items()} for t, lr in lang_rows.items()},
            {k: {"n": len(v), "min": min(v), "median": sorted(v)[len(v) // 2], "share_below_0.85": round(sum(x < 0.85 for x in v) / len(v), 3)}
             for k, v in conf_by_lang.items() if v}, band_conf)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", required=True)
    ap.add_argument("--base", nargs="+", required=True)
    ap.add_argument("--trial", nargs="*", default=[])
    a = ap.parse_args()
    info = case_info(load_audit(a.audit))
    print("=== LIVE RUNS (as they happened) ===")
    for name, files in (("1.0 (0.85)", a.base), ("trial (0.80)", a.trial)):
        if files:
            agg, lang, versions = live(files, info)
            print(f"\n{name}: audit policy versions seen {versions}")
            print(" ", json.dumps(agg))
            for L, v in sorted(lang.items()):
                print(f"   {L}: {json.dumps(v)}")
    print("\n=== COUNTERFACTUAL: A-04 at Autonomous stage (all runs) ===")
    rows, lang_rows, conf, band = counterfactual(a.base + a.trial, info)
    for t in THRESHOLDS:
        print(f"\nthreshold {t}: {json.dumps(rows[t])}")
        for L, v in sorted(lang_rows[t].items()):
            print(f"   {L}: {json.dumps(v)}")
    print("\nA-04 decision confidence by language:")
    for L, v in sorted(conf.items()):
        print(f"   {L}: {json.dumps(v)}")
    print(f"\ndecisions with confidence in [0.80, 0.85) (the only ones CR-001 changes): {len(band)}")
    for x in band:
        print("  ", x)
