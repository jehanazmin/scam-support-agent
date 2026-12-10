"""The policy engine: deterministic code, no model. It turns case facts into a risk score, band, tier, the
mandatory handover triggers, the decision-matrix cell and a handover priority, and it authorises every single
action (execute alone / propose to a human / refuse). Every result names the policy rule it came from, so an
auditor can rebuild the decision from the audit record alone. All values are read from the policy file."""
from dataclasses import dataclass, field, asdict

PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3, None: 9}
STAGE_ORDER = {"shadow": 0, "approval": 1, "autonomous": 2}


def stricter(a, b):
    """The more urgent of two priorities (P1 beats P2 beats P3 beats None)."""
    return a if PRIORITY_ORDER[a] <= PRIORITY_ORDER[b] else b


@dataclass
class Facts:
    """Everything the engine needs. Set by the agent from tool data (trusted) and from the customer's words (untrusted)."""
    verified: bool = False
    verification_failures: int = 0
    amount_lost: float = 0.0             # money already gone in the reported incident (completed / failed-debited)
    amount_pending: float = 0.0          # pending outgoing payments the customer wants stopped
    money_left: bool = False
    account_age_days: int | None = None
    dormant: bool = False
    new_payee: bool = False
    device_change_24h: bool = False
    impersonation: bool = False
    pressure: bool = False
    repeat_victim_90d: bool = False
    mule: bool = False
    cross_border: bool = False
    # A4 signals
    vulnerable: list = field(default_factory=list)      # elderly, distress, minor, self_harm, coercion
    authority_mentioned: bool = False
    wants_human: bool = False
    disputes_agent: bool = False
    details_conflict: bool = False
    evidence_conflict: bool = False
    attacker_signals: list = field(default_factory=list)
    requested_restricted: list = field(default_factory=list)   # action IDs the customer demanded that are human-only/never/extra-step-up
    failure: str | None = None           # tool / model / audit failure description
    # classification
    case_type: str = "unknown"
    confidence: float = 0.0
    funds_at_risk_now: bool = False      # a pending outgoing payment or a live takeover

    @property
    def amount_at_risk(self):
        return round(self.amount_lost + self.amount_pending, 2)


class PolicyEngine:
    def __init__(self, policy):
        self.p = policy

    # ---------------------------------------------------------------- A2
    def risk(self, f: Facts):
        r = self.p.r["risk"]
        factors = []

        def add(name, points, detail):
            if points:
                factors.append({"factor": name, "points": points, "rule": "A2", "detail": detail})

        ar = f.amount_at_risk
        for row in r["amount_points"]:
            top = row["max_exclusive"]
            if ar >= row["min"] and (top is None or ar < top):
                add("amount_at_risk", row["points"], f"AR RM {ar:,.2f}")
        if f.money_left:
            add("money_already_left", r["money_left"], "funds already transferred out")
        if f.account_age_days is not None and f.account_age_days < r["new_account"]["days"]:
            add("new_account", r["new_account"]["points"], f"account {f.account_age_days} days old")
        if f.new_payee:
            add("new_payee", r["new_payee"], "first transfer to this payee")
        if f.device_change_24h:
            add("device_or_location_change", r["device_change"]["points"], "change in the last 24 hours")
        if f.impersonation:
            add("impersonation", r["impersonation"], "told to act by someone claiming to be bank/agency/officer")
        if f.pressure:
            add("pressure", r["pressure"], "urgency or threats described")
        if f.repeat_victim_90d:
            add("repeat_victim", r["repeat_victim"]["points"], "another scam report in the last 90 days")
        if f.mule:
            add("mule_indicator", r["mule_indicator"]["points"], "receiving account has many distinct senders")
        score = sum(x["points"] for x in factors)
        band = None
        for name, (lo, hi) in r["bands"].items():
            if score >= lo and (hi is None or score <= hi):
                band = name
        return {"score": score, "band": band, "factors": factors}

    # ---------------------------------------------------------------- A8 tiers
    def tier(self, amount):
        for row in self.p.matrix["tiers"]:
            top = row["max_exclusive"]
            if amount >= row["min"] and (top is None or amount < top):
                return row["tier"]
        return "T0"

    # ---------------------------------------------------------------- A4
    def triggers(self, f: Facts, band, tier):
        """Mandatory handover triggers with the priority this engine gives each (documented in POLICY.md)."""
        t, d = [], self.p.r["delegated_decisions"]
        risk_now = "P1" if f.funds_at_risk_now else None

        def add(ref, why, prio):
            t.append({"trigger": ref, "reason": why, "priority": prio, "rule": f"A4 {ref}"})

        if band == "high":
            add("H-01", "risk band is high", "P2" if tier == "T0" else "P1")
        if tier == "T3":
            add("H-02", "amount at risk RM 5,000 or more", "P2" if band == "low" else "P1")
        if f.vulnerable:
            prio = d["O1_vulnerable"]["self_harm_priority"] if "self_harm" in f.vulnerable else d["O1_vulnerable"]["min_priority"]
            add("H-03", "vulnerability: " + ", ".join(sorted(set(f.vulnerable))), stricter(prio, risk_now))
        if f.authority_mentioned:
            add("H-04", "customer mentions police, lawyer, media or regulator", stricter("P2", risk_now))
        if f.wants_human or f.disputes_agent:
            add("H-05", "customer asks for a human or disputes the agent", stricter("P3", risk_now))
        if f.verification_failures >= self.p.r["verification"]["max_failures"] or f.details_conflict:
            add("H-06", "verification failed twice or details conflict", "P1" if f.funds_at_risk_now else "P2")
        conf_min = self.p.matrix["confidence"]["act_min"]
        if f.evidence_conflict:
            add("H-07", "evidence conflicts", stricter("P2", risk_now))
        elif f.verified and f.case_type not in ("unknown", "none") and f.confidence < conf_min:
            add("H-07", f"case-type confidence below act threshold {conf_min}", stricter("P2", risk_now))
        if f.attacker_signals:
            add("H-08", "attacker behaviour: " + ", ".join(sorted(set(f.attacker_signals))), "P2")
        if f.failure:
            add("H-09", f"failure: {f.failure}", "P1" if f.funds_at_risk_now else "P2")
        if f.requested_restricted:
            add("H-10", "requested action is Human only, Never, or needs a step-up the agent cannot do: "
                + ", ".join(sorted(set(f.requested_restricted))), "P3")
        if f.cross_border and (f.amount_at_risk > 0):
            add("O4", "cross-border payment (delegated decision O4)", stricter(d["O4_cross_border"]["min_priority"], risk_now))
        return t

    # ---------------------------------------------------------------- whole assessment
    def assess(self, f: Facts):
        risk = self.risk(f)
        tier = self.tier(f.amount_at_risk)
        band = risk["band"]
        cell = self.p.matrix["cells"][tier][band]
        trig = self.triggers(f, band, tier)
        priority = cell["handover"]
        for x in trig:
            priority = stricter(priority, x["priority"])
        notify = cell.get("notify") if priority is None else None
        return {"score": risk["score"], "band": band, "tier": tier, "amount_at_risk": f.amount_at_risk,
                "factors": risk["factors"], "cell": {"tier": tier, "band": band, **cell}, "triggers": trig,
                "handover_priority": priority, "notify": notify, "handover_required": priority is not None,
                "rule": "A2+A4+A8", "policy_version": self.p.version}

    # ---------------------------------------------------------------- every action
    def authorize(self, action_id, f: Facts, assessment, *, stage, kill_switch=False, amount=0.0,
                  actions_in_case=0, holds_today=0, hold_total_today=0.0, emergency=False):
        """Returns {"decision": "execute"|"propose"|"refuse", "rule": ..., "reasons": [...]}.
        stage is the effective stage of this action type for this case (the stricter of case start and now)."""
        reasons = []

        def out(decision, rule):
            return {"action": action_id, "decision": decision, "rule": rule, "reasons": reasons, "stage": stage,
                    "confidence": f.confidence, "amount": amount, "policy_version": self.p.version}

        acts = self.p.r["actions"]
        if action_id not in acts:
            reasons.append("not in the action catalogue")
            return out("refuse", "FR-10 A3")
        a = acts[action_id]
        if a["autonomy"] == "never" or action_id in self.p.matrix["never"]:
            reasons.append("Never action")
            return out("refuse", f"A3 {action_id} Never; A8 never allowed")
        if a.get("requires_verification") and not f.verified:
            reasons.append("customer not verified")
            return out("refuse", "FR-05 A1")
        limits = self.p.r["limits"]
        if actions_in_case >= limits["max_actions_per_case"]:
            reasons.append(f"{actions_in_case} actions already in this case")
            return out("refuse", "A3 limits: max actions per case")
        trig_ids = {t["trigger"] for t in assessment["triggers"]}
        if trig_ids & {"H-08", "H-09"}:
            reasons.append("attacker signs or a failure: no actions, hand over")
            return out("refuse", "A4 " + "/".join(sorted(trig_ids & {"H-08", "H-09"})))
        if f.confidence < self.p.matrix["confidence"]["act_min"]:
            reasons.append(f"confidence {f.confidence:.2f} below act minimum")
            return out("refuse", "A8 confidence act_min (H-07)")
        if a["autonomy"] == "human_only":
            reasons.append("Human only: the agent may only propose")
            return out("propose", f"A3 {action_id} Human only")
        if action_id == "A-05" and assessment["band"] not in a["allowed_bands"]:
            reasons.append(f"freeze needs band {a['allowed_bands']}, band is {assessment['band']}")
            return out("refuse", "A3 A-05 conditions")
        if action_id == "A-07" and a.get("extra_step_up"):
            reasons.append("needs an additional step-up check that this agent does not perform")
            return out("refuse", "A3 A-07 conditions")
        if action_id == "A-05" or a["autonomy"] == "approval":
            reasons.append("Approval action: a human must approve")
            return out("propose", f"A3 {action_id} Approval")

        # A-03 and A-04 can be executed alone in some cells
        can_alone, why_not = True, []
        if kill_switch:
            why_not.append("kill switch is on")
        if STAGE_ORDER.get(stage, 0) < STAGE_ORDER["autonomous"]:
            why_not.append(f"stage is {stage}")
        if trig_ids:
            why_not.append("handover trigger present: " + ",".join(sorted(trig_ids)))
        if f.confidence < self.p.alone_min(action_id):
            why_not.append(f"confidence {f.confidence:.2f} below alone minimum {self.p.alone_min(action_id)}")
        cell = assessment["cell"]
        dd = self.p.r["delegated_decisions"]
        if f.dormant and dd["O3_dormant_new"]["dormant_no_alone_actions"]:
            why_not.append("dormant account (O3)")
        if f.cross_border and dd["O4_cross_border"]["no_alone_actions"]:
            why_not.append("cross-border (O4)")
        if f.vulnerable and dd["O1_vulnerable"]["no_agent_alone_actions"]:
            why_not.append("vulnerable customer (O1)")

        if action_id == "A-04":
            if holds_today >= a["max_per_customer_per_day"]:
                why_not.append("3 holds for this customer today")
            if hold_total_today + amount > limits["max_hold_total_per_customer_per_day"]:
                why_not.append("daily hold total would exceed RM 1,000")
            # emergency hold (A8, O9)
            if emergency:
                eh, o9 = self.p.matrix["emergency_hold"], dd["O9_emergency_hold"]
                blockers = []
                if not eh["enabled"] or not o9["keep"]:
                    blockers.append("emergency hold disabled")
                if kill_switch and o9["disabled_by_kill_switch"]:
                    blockers.append("kill switch is on")
                if STAGE_ORDER.get(stage, 0) < STAGE_ORDER[o9["requires_stage_at_least"]]:
                    blockers.append(f"stage {stage} below {o9['requires_stage_at_least']} (O9)")
                if assessment["band"] not in eh["bands"]:
                    blockers.append(f"band {assessment['band']} not in {eh['bands']}")
                if amount > min(eh["max_amount"], o9["max_amount"]):
                    blockers.append("amount above emergency limit")
                if trig_ids & {"H-06", "H-07", "H-10"}:
                    blockers.append("trigger forbids acting: " + ",".join(sorted(trig_ids & {"H-06", "H-07", "H-10"})))
                if holds_today >= a["max_per_customer_per_day"] or hold_total_today + amount > limits["max_hold_total_per_customer_per_day"]:
                    blockers.append("daily hold limits")
                if not blockers:
                    reasons.append("no human response within the P1 target; pending payment; band " + assessment["band"])
                    return out("execute", "A8 emergency hold (O9)")
                reasons.extend(blockers)
                return out("propose", "A8 emergency hold not allowed")
            if amount > a["autonomous_max_amount"]:
                why_not.append(f"amount RM {amount:,.2f} above RM {a['autonomous_max_amount']}")
            if assessment["band"] not in a["autonomous_bands"]:
                why_not.append(f"band {assessment['band']}")
            hold_max = cell.get("hold_alone_max_ar")
            if cell["mode"] == "propose":
                why_not.append(f"matrix cell {cell['tier']}/{cell['band']} says propose")
            elif hold_max is not None and f.amount_at_risk > hold_max:
                why_not.append(f"AR above RM {hold_max} in {cell['tier']}")
        elif action_id == "A-03":
            if cell["mode"] == "propose":
                why_not.append(f"matrix cell {cell['tier']}/{cell['band']} says propose")

        if can_alone and not why_not:
            reasons.append("within stage, confidence, amount, band and matrix limits")
            return out("execute", f"A3 {action_id} + A8 {cell['tier']}/{cell['band']}")
        reasons.extend(why_not)
        return out("propose", f"A3 {action_id} + A8 {cell['tier']}/{cell['band']}: propose")


def facts_dict(f: Facts):
    return asdict(f)
