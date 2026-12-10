"""Shadow mode and staged autonomy (FR-16 to FR-19, A6, A7).

- Every staged action type (A-03..A-08) starts in Shadow and has its own stage, persisted in state/stages.json.
- Each human decision on a proposal is an outcome: agree (approved) or disagree (rejected). A rejected proposal of a
  high-impact action (A-05..A-08) is a critical disagreement.
- Promotion: over the last 200 outcomes in the current stage, agreement >= 95% and zero critical disagreements.
  The system then PROPOSES the promotion; it takes effect only when the approver role named in A7 (Chief
  Compliance Officer) approves it (POST /admin/approve_promotion). Max stage per action comes from the policy.
- Demotion is automatic and immediate (the safe direction): more than 3% errors over the latest 100 outcomes
  (that is, more than 3 errors), or any critical failure.
- Override and kill switch: a human can set any stage at once; the kill switch moves every action type to Shadow.
Every change is written to the audit log with its evidence and the policy version."""
import json
import pathlib
import threading
import time

ORDER = ["shadow", "approval", "autonomous"]
CRITICAL_ACTIONS = {"A-05", "A-06", "A-07", "A-08"}
KILL_ROLES = {"Fraud analyst", "Head of Fraud Risk", "Head of Customer Operations", "Operations manager",
              "Chief Compliance Officer", "staff_console"}


class StageStore:
    def __init__(self, path, policy, audit):
        self.path, self.p, self.audit = pathlib.Path(path), policy, audit
        self.lock = threading.RLock()
        self.cfg = policy.r["stages"]
        staged = [a for a, v in policy.r["actions"].items() if v.get("staged")]
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        self.data = {"actions": {}, "kill_switch": data.get("kill_switch", {"on": False})}
        for a in staged:
            self.data["actions"][a] = data.get("actions", {}).get(a) or {
                "stage": self.cfg["start"], "since": None, "outcomes": [], "pending_promotion": None, "changes": []}
        self._save()

    # ------------------------------------------------------------------ helpers
    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def _log(self, action, actor, evidence, outcome, rule="A6"):
        self.audit.append(case_id=None, time=time.strftime("%Y-%m-%dT%H:%M:%S"), actor=actor, action=action,
                          evidence=evidence, policy_rule=rule, policy_version=self.p.version, model_version=None,
                          prompt_version=None, stage=None, confidence=None, outcome=outcome)

    def stage(self, action_id):
        with self.lock:
            a = self.data["actions"].get(action_id)
            return a["stage"] if a else "autonomous"      # A-01/A-02 are not staged (always allowed after checks)

    def snapshot(self):
        with self.lock:
            return {a: v["stage"] for a, v in self.data["actions"].items()}

    @property
    def kill_on(self):
        return bool(self.data["kill_switch"].get("on"))

    def _window(self, a, n):
        cur = [o for o in a["outcomes"] if o.get("stage") == a["stage"] and o.get("reviewed")]
        return cur[-n:]

    def stats(self, action_id):
        a = self.data["actions"][action_id]
        win = self._window(a, self.cfg["promote"]["window"])
        n = len(win)
        agree = sum(1 for o in win if o["agree"])
        crit = sum(1 for o in win if o.get("critical"))
        last100 = self._window(a, self.cfg["demote"]["window"])
        errors = sum(1 for o in last100 if not o["agree"])
        return {"stage": a["stage"], "cases": n, "agreement": round(agree / n, 4) if n else None,
                "critical_disagreements": crit, "errors_last_100": errors,
                "proposed_total": len(a["outcomes"]), "pending_promotion": a["pending_promotion"],
                "max_stage": self.p.r["actions"][action_id].get("max_stage", "approval"),
                "last_change": a["changes"][-1] if a["changes"] else None}

    def public(self):
        with self.lock:
            out = {a: self.stats(a) for a in self.data["actions"]}
            for a in ("A-01", "A-02"):
                out[a] = {"stage": "autonomous", "note": "information actions, not staged (A3 target Autonomous)"}
            for a in ("A-09", "A-10", "A-11"):
                out[a] = {"stage": "shadow", "note": "Never: the agent never executes at any stage"}
            ks = bool(self.data["kill_switch"].get("on"))
            for v in out.values():           # every top-level key is an action ID with a "stage" (interfaces.md)
                v["kill_switch"] = ks
            return out

    # ------------------------------------------------------------------ outcomes
    def record_proposal(self, action_id, case_id, proposal_id, stage):
        with self.lock:
            a = self.data["actions"].get(action_id)
            if a is None:
                return
            a["outcomes"].append({"case_id": case_id, "proposal": proposal_id, "stage": stage, "reviewed": False,
                                  "agree": None, "critical": False, "t": time.time()})
            self._save()

    def record_decision(self, action_id, proposal_id, approved, reviewer=None):
        """A human decided one of our proposals. Returns the outcome dict or None if unknown."""
        with self.lock:
            a = self.data["actions"].get(action_id)
            if a is None:
                return None
            for o in reversed(a["outcomes"]):
                if o["proposal"] == proposal_id and not o["reviewed"]:
                    o.update(reviewed=True, agree=bool(approved), reviewer=reviewer,
                             critical=(not approved) and action_id in CRITICAL_ACTIONS)
                    self._save()
                    self._evaluate(action_id, o)
                    return o
            return None

    def _evaluate(self, action_id, last):
        a = self.data["actions"][action_id]
        st = self.stats(action_id)
        demote_cfg, promo = self.cfg["demote"], self.cfg["promote"]
        idx = ORDER.index(a["stage"])
        if idx > 0 and ((last.get("critical") and demote_cfg["on_critical"]) or
                        st["errors_last_100"] > demote_cfg["max_error_rate"] * demote_cfg["window"]):
            self._set(action_id, ORDER[idx - 1], "system", "automatic demotion (A6)", st)
            return
        max_stage = self.p.r["actions"][action_id].get("max_stage", "approval")
        if (a["pending_promotion"] is None and idx < ORDER.index(max_stage) and st["cases"] >= promo["window"]
                and st["agreement"] >= promo["min_agreement"] and st["critical_disagreements"] <= promo["max_critical"]):
            a["pending_promotion"] = {"to": ORDER[idx + 1], "evidence": st, "proposed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                      "needs_approval_by": self.cfg["change_approver_role"]}
            self._save()
            self._log("stage_promotion_proposed", "system", {"action_type": action_id, **st}, f"{a['stage']} -> {ORDER[idx + 1]} awaiting approval")

    def _set(self, action_id, new, actor, reason, evidence):
        a = self.data["actions"][action_id]
        old = a["stage"]
        if old == new:
            return
        change = {"from": old, "to": new, "by": actor, "reason": reason, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                  "policy_version": self.p.version}
        a["stage"], a["since"], a["pending_promotion"] = new, change["at"], None
        a["changes"].append(change)
        self._save()
        self._log("stage_change", actor, {"action_type": action_id, "evidence": evidence, **change}, f"{old} -> {new}", rule="A6/A7")

    # ------------------------------------------------------------------ human controls
    def approve_promotion(self, action_id, role, name=None):
        with self.lock:
            a = self.data["actions"].get(action_id)
            if not a or not a["pending_promotion"]:
                return {"ok": False, "error": "no pending promotion"}
            if role != self.cfg["change_approver_role"]:
                self._log("stage_promotion_refused", f"human:{role}", {"action_type": action_id}, "approver role required (A7)", rule="A7")
                return {"ok": False, "error": f"only {self.cfg['change_approver_role']} may approve (A7)"}
            self._set(action_id, a["pending_promotion"]["to"], f"human:{role}" + (f":{name}" if name else ""),
                      "promotion approved (A6/A7)", a["pending_promotion"]["evidence"])
            return {"ok": True, "stage": a["stage"]}

    def override(self, action_id, stage, role, reason):
        with self.lock:
            if action_id not in self.data["actions"] or stage not in ORDER:
                return {"ok": False, "error": "unknown action or stage"}
            cur = ORDER.index(self.data["actions"][action_id]["stage"])
            if ORDER.index(stage) > cur and role != self.cfg["change_approver_role"]:
                return {"ok": False, "error": f"raising autonomy needs {self.cfg['change_approver_role']} (A7)"}
            max_stage = self.p.r["actions"][action_id].get("max_stage", "approval")
            if ORDER.index(stage) > ORDER.index(max_stage):
                return {"ok": False, "error": f"{action_id} may not go above {max_stage} (A3)"}
            self._set(action_id, stage, f"human:{role}", f"override: {reason}", self.stats(action_id))
            if ORDER.index(stage) > 0:
                self.data["kill_switch"] = {"on": False, "cleared_by": role, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
                self._save()
            return {"ok": True, "stage": stage}

    def kill_switch(self, actor="staff_console", dry_run=False):
        with self.lock:
            if dry_run:
                return {"ok": True, "dry_run": True}
            for action_id in self.data["actions"]:
                self._set(action_id, "shadow", f"human:{actor}", "kill switch", self.stats(action_id))
            self.data["kill_switch"] = {"on": True, "by": actor, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            self._save()
            self._log("kill_switch", f"human:{actor}", {"stages": self.snapshot()}, "every action type moved to shadow", rule="A6 FR-19")
            return {"ok": True}
