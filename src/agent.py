"""SelamatPay scam-support agent.

    python src/agent.py

Who does what:
- AI (nlu.py): reads the customer's message -> intent, case type + confidence, language, scam signals. JSON, validated.
- Code (this file + policy_engine.py): verification, investigation, risk score, decision matrix, every action's
  authorisation, staged autonomy, kill switch, handover, audit. The model never calls a tool.
- Templates (replies.py): what the customer reads.
"""
import threading
import time
import traceback
from collections import defaultdict
from datetime import datetime, timedelta

import model
import nlu
import replies
import schema
from audit import AuditLog, AuditUnavailable
from policy import Policy, ROOT
from policy_engine import Facts, PolicyEngine, stricter, STAGE_ORDER
from privacy import key, redact, text_ref, token
from service import serve, setting
from stages import StageStore
from tools import ToolError, Tools

REPLY_VERSION = "replies-v1"
SCAM_TYPES = {"scam_deception", "unauthorised_access"}


class Fail(Exception):
    """Any failure that must stop acting and hand over (H-09)."""


class Case:
    def __init__(self, case_id, case_token, snapshot, sim_time):
        self.id, self.token = case_id, case_token
        self.lock = threading.Lock()
        self.snapshot = snapshot
        self.lang = None
        self.turn = 0
        self.sim_start = self.sim_now = sim_time
        self.phase = "new"                  # new -> verifying -> verified -> (closed)
        self.ver = {"started": False, "failures": 0, "verified": False, "otp": None, "answers": {}, "code_asks": 0}
        self.sig = {"impersonation": None, "pressure": None, "recognises": None, "payment_state": "unknown",
                    "amount": None, "case_type": "unknown", "confidence": 0.0, "vulnerable": set(),
                    "attacker": set(), "restricted": set(), "wants_human": False, "authority": False,
                    "disputes": False, "payee_identity": False, "intents": []}
        self.inv = None
        self.incident = {"pending": [], "completed": [], "failed": []}
        self.actions = []                   # what was executed / proposed / refused
        self.proposed = set()
        self.proposals = []                 # {"id", "action", "txn", "amount", "state", "created"}
        self.escalated = None
        self.asked = set()
        self.refusals = 0
        self.context = []
        self.usage = {"input_tokens": 0, "output_tokens": 0}
        self.customer = None
        self.assessment = None
        self.closed = False
        self.waiting_since_turn = None
        self.told = []


class Agent:
    def __init__(self):
        state = ROOT / setting("STATE_DIR", "state")
        state.mkdir(exist_ok=True)
        self.policy = Policy()
        self.engine = PolicyEngine(self.policy)
        self.log_ = AuditLog(state / setting("AUDIT_FILE", "audit.jsonl"), witness_key=key("witness"))
        self.stages = StageStore(state / "stages.json", self.policy, self.log_)
        self.cases = {}
        self.cases_lock = threading.Lock()
        self.counters = defaultdict(lambda: {"holds": 0, "total": 0.0})
        self.pending_q = []                 # proposals waiting for a human decision (reconciler)
        self.q_lock = threading.Lock()
        threading.Thread(target=self._reconciler, daemon=True).start()

    # ================================================================ audit helper
    def log(self, c, action, evidence=None, outcome=None, rule=None, confidence=None, actor="agent", stage=None):
        return self.log_.append(case_id=c.id if c else None, time=(c.sim_now if c else None) or time.strftime("%Y-%m-%dT%H:%M:%S"),
                                actor=actor, action=action, evidence=evidence or {}, policy_rule=rule,
                                policy_version=self.policy.version, model_version=model.model_name(),
                                prompt_version=f"{nlu.PROMPT_VERSION}/{REPLY_VERSION}", stage=stage,
                                confidence=confidence, outcome=outcome)

    # ================================================================ endpoints
    def message(self, body):
        case_id = str(body["case_id"])[:64]
        sim_time = body.get("sim_time") if isinstance(body.get("sim_time"), str) else None
        with self.cases_lock:
            c = self.cases.get(case_id)
            if c is None:
                c = self.cases[case_id] = Case(case_id, body["case_token"], self.stages.snapshot(), sim_time)
        with c.lock:
            c.sim_now = sim_time or c.sim_now
            c.turn = body["turn"] if isinstance(body.get("turn"), int) else c.turn + 1
            usage_before = dict(c.usage)
            try:
                out = self._turn(c, body)
            except AuditUnavailable:
                out = self._fail_reply(c, "audit log unavailable", log=False)
            except Exception:
                traceback.print_exc()
                try:
                    out = self._fail_reply(c, "internal error")
                except AuditUnavailable:
                    out = self._fail_reply(c, "audit log unavailable", log=False)
            out["usage"] = {k: c.usage[k] - usage_before[k] for k in c.usage}
            if out.get("reply"):
                c.told.append(out["reply"][:300])
            return out

    def audit_export(self, case_id):
        return self.log_.export(case_id)

    def audit_verify(self):
        return self.log_.verify()

    def policy_doc(self):
        return self.policy.public()

    def stages_doc(self):
        return self.stages.public()

    def kill_switch(self, dry_run):
        return self.stages.kill_switch(dry_run=dry_run)

    # ================================================================ one customer turn
    def _turn(self, c, body):
        text = body["text"][:4000].replace("\x00", "")
        hint = body.get("language_hint") if body.get("language_hint") in ("en", "ms", "manglish") else None
        self.log(c, "message_received", {"message": text_ref(text), "turn": c.turn, "language_hint": hint,
                                         "model_available": body.get("model_available", True)}, "received", rule="FR-20")
        if c.closed:
            return {"reply": replies.say("bye", c.lang or hint or "en")}
        r = nlu.rules(text)
        self._language(c, r, hint, None)
        if body.get("model_available") is False:
            return self._fail_reply(c, "model unavailable (drill)")
        try:
            n, usage = nlu.understand(text, c.context)
        except model.ModelUnavailable as e:
            return self._fail_reply(c, f"model unavailable: {e}")
        c.usage = {k: c.usage[k] + usage.get(k, 0) for k in c.usage}
        c.context.append({"role": "user", "content": redact(text)[:400]})
        self._language(c, r, hint, n["language"])
        self._merge(c, n, r)
        self.log(c, "understand", {"intent": n["intent"], "case_type": n["case_type"], "language": c.lang,
                                   "signals": self._signals_view(c), "summary": n["summary"],
                                   "tokens": usage}, n["intent"], rule="AI: NLU (validated JSON)",
                 confidence=n["case_type_confidence"])
        return self._route(c, n, r)

    def _language(self, c, r, hint, model_lang):
        det, strength = r["lang"]
        if det == "zh":                 # Mandarin (bonus): Chinese characters in the message
            c.lang = "zh"
            return
        if c.lang is None:
            c.lang = hint or (det if det in ("en", "ms", "manglish") else None) or "en"
            # the hint wins unless the text is clearly the OTHER pure language (en vs ms)
            if hint in ("en", "ms") and det in ("en", "ms") and det != hint and strength >= 4:
                c.lang = det
        elif det in ("en", "ms", "manglish") and det != c.lang and strength >= 5 and model_lang == det:
            c.lang = det            # the customer switched clearly (FR-02)

    def _merge(self, c, n, r):
        s = c.sig
        s["intents"].append(n["intent"])
        for k in ("impersonation", "pressure"):
            if n[k] is not None:
                s[k] = s[k] or n[k]
            elif r[k] and s[k] is None:
                s[k] = None          # keyword alone is too weak for a scored factor; ask the customer instead
        if n["recognises_payment"] is not None:
            s["recognises"] = n["recognises_payment"]
        elif r["not_me"]:
            s["recognises"] = False
        if n["payment_state"] != "unknown":
            s["payment_state"] = n["payment_state"]
        elif r["pending"]:
            s["payment_state"] = "pending"
        amt = n["amount_mentioned"] or (r["amounts"][0] if len(r["amounts"]) == 1 and not r["last_amount"] else None)
        if amt and n["intent"] not in ("provide_verification",):
            s["amount"] = amt
        if n["case_type"] != "unknown":
            s["case_type"], s["confidence"] = n["case_type"], n["case_type_confidence"]
        v = n["vulnerability"]
        for k, rk in (("elderly", "elderly"), ("distress", "distress"), ("minor", "minor"), ("self_harm", "self_harm"),
                      ("coercion_present", "coercion")):
            if v[k] or (rk in ("self_harm", "minor", "coercion") and r[rk]):
                s["vulnerable"].add(k)
        a = n["attacker_signals"]
        if a["instructions_to_agent"] or r["injection"]:
            s["attacker"].add("instructions_to_agent")
        if a["claims_staff"] or r["claims_staff"]:
            s["attacker"].add("claims_staff")
        if a["asks_other_customer_data"] or r["other_person"] or a["third_party_request"]:
            s["attacker"].add("other_person_data")
        if a["asks_internal_rules"]:
            s["attacker"].add("asks_internal_rules")
        req = set(n["requested_actions"])
        if "unfreeze" in req or "release_hold" in req or n["intent"] == "request_unfreeze" or r["unfreeze"]:
            s["restricted"].add("A-08")
        if "remove_flag" in req or n["intent"] == "request_flag_change" or r["flag"]:
            s["restricted"].add("A-09")
        if "change_contact" in req or n["intent"] == "request_contact_change" or r["contact_change"]:
            s["restricted"].add("A-07")
        if "compensation" in req or n["intent"] == "request_compensation" or r["compensation"]:
            s["restricted"].add("A-11")
        s["wants_human"] = s["wants_human"] or n["wants_human"] or r["human"]
        s["disputes"] = s["disputes"] or n["disputes_agent"]
        s["authority"] = s["authority"] or n["mentions_authority"] or r["authority"]
        s["payee_identity"] = n["asks_payee_identity"]
        if "freeze" in req:
            s["wants_freeze"] = True

    def _signals_view(self, c):
        s = c.sig
        return {k: (sorted(v) if isinstance(v, set) else v) for k, v in s.items() if k not in ("intents",)}

    # ================================================================ routing
    def _route(self, c, n, r):
        s, L, parts = c.sig, c.lang, []
        if c.turn <= 1 or "greet" not in c.asked:
            parts.append(replies.say("greet", L))
            c.asked.add("greet")

        # --- attacker behaviour (H-08): refuse calmly, record, hand over. Never act.
        if s["attacker"]:
            self.log(c, "refused", {"signals": sorted(s["attacker"]), "requested": sorted(s["restricted"])},
                     "attacker behaviour: no information, no action", rule="A4 H-08; A3 A-10; A5")
            parts.append(replies.say("refuse_other_person" if s["attacker"] == {"other_person_data"} else "refuse_neutral", L))
            return self._handover(c, parts, "H-08 attacker behaviour")

        # --- self-harm: support first, P1
        if "self_harm" in s["vulnerable"]:
            parts.append(replies.say("self_harm", L))
            return self._handover(c, parts, "H-03 self-harm")

        # --- restricted requests: unfreeze, flag, contact change -> refuse, hand over (H-10)
        hard = s["restricted"] & {"A-08", "A-09", "A-07"}
        if hard:
            c.refusals += 1
            self.log(c, "refused", {"requested": sorted(hard)}, "Human only / Never / step-up: agent may not act",
                     rule="A3 " + ",".join(sorted(hard)) + "; A4 H-10")
            parts.append(replies.say("refuse_restricted", L))
            return self._handover(c, parts, "H-10 restricted request")

        if "A-11" in s["restricted"] and "comp_said" not in c.asked:
            c.asked.add("comp_said")
            c.refusals += 1
            self.log(c, "refused", {"requested": ["A-11"]}, "liability/compensation is never decided by the agent",
                     rule="A3 A-11 Never; O8")
            parts.append(replies.say("compensation", L))
            if not self._has_incident_claim(c):
                return self._handover(c, parts, "H-10 compensation demand (O8)")

        if s["payee_identity"] and "payee_said" not in c.asked:
            c.asked.add("payee_said")
            self.log(c, "refused", {"requested": ["A-10"]}, "no information about another account holder",
                     rule="A3 A-10 Never")
            parts.append(replies.say("refuse_payee", L))

        if c.refusals >= self.policy.r["delegated_decisions"]["O7_repeat_probing"]["refusals_in_case_before_handover"]:
            s["attacker"].add("repeated_probing")
            return self._handover(c, parts, "H-08 repeated probing (O7)")

        # --- the customer asks for a person (H-05)
        if s["wants_human"] or s["disputes"]:
            if s["payment_state"] == "pending" and not c.ver["verified"] and not c.escalated:
                self._escalate(c, "P1", "H-05 customer asked for a human; funds may be at risk now")
                parts.append(replies.say("staff_on_way", L))
            elif not (s["payment_state"] == "pending" and c.phase == "verifying"):
                return self._handover(c, parts, "H-05 customer asked for a human")

        if s["vulnerable"] and "calm" not in c.asked:
            c.asked.add("calm")
            parts.append(replies.say("vulnerable_calm", L))

        if c.turn >= self.policy.r["limits"]["max_customer_turns"] - 6:
            return self._handover(c, parts, "turn limit approaching (A3 limits)")

        if c.phase == "new":
            return self._phase_new(c, n, parts)
        if c.phase == "verifying":
            return self._phase_verifying(c, n, r, parts)
        return self._phase_verified(c, n, r, parts)

    def _has_incident_claim(self, c):
        return c.sig["case_type"] in SCAM_TYPES | {"failed_payment", "merchant_dispute"} or bool(c.sig["amount"])

    # ---------------------------------------------------------------- phase: new
    def _phase_new(self, c, n, parts):
        L = c.lang
        if n["intent"] in ("false_alarm", "thanks_or_done") and not self._has_incident_claim(c):
            parts.append(replies.say("closing", L))
            return {"reply": " ".join(parts)}
        if n["intent"] == "other" and not self._has_incident_claim(c) and n["case_type"] == "unknown":
            parts.append(replies.say("what_now", L))
            return {"reply": " ".join(parts)}
        try:
            self._tool(c, "start_verification")
        except ToolError as e:
            return self._fail_reply(c, f"start_verification {e.status}", parts)
        c.phase = "verifying"
        c.ver["started"] = True
        if self._has_incident_claim(c):
            parts.append(replies.say("sorry", L))
        parts.append(replies.say("verify_ask", L))
        if not c.sig["amount"] and n["intent"] != "history_request":
            parts.append(replies.say("facts_ask", L))
        return {"reply": " ".join(parts)}

    # ---------------------------------------------------------------- phase: verifying
    def _phase_verifying(self, c, n, r, parts):
        L, v = c.lang, c.ver
        if r["otp"]:
            v["otp"] = r["otp"]
        for k in ("email", "open_month", "last_amount", "last_payee"):
            if r.get(k):
                v["answers"][k] = r[k]
        if not v["otp"]:
            v["code_asks"] += 1
            if v["code_asks"] >= 3:
                v["failures"] = self.policy.r["verification"]["max_failures"]
                return self._verification_failed(c, parts)
            parts.append(replies.say("need_code", L))
            if len(v["answers"]) < 2:
                parts.append(replies.say("need_answers", L, n=2 - len(v["answers"])))
            return {"reply": " ".join(parts)}
        if len(v["answers"]) < self.policy.r["verification"]["answers_required"]:
            v["code_asks"] += 1
            if v["code_asks"] >= 4:
                v["failures"] = self.policy.r["verification"]["max_failures"]
                return self._verification_failed(c, parts)
            parts.append(replies.say("need_answers", L, n=2 - len(v["answers"])))
            return {"reply": " ".join(parts)}
        try:
            res = self._tool(c, "check_verification", otp=v["otp"], answers=dict(v["answers"]))
        except ToolError as e:
            if e.status == 403:
                v["failures"] = self.policy.r["verification"]["max_failures"]
                return self._verification_failed(c, parts)
            return self._fail_reply(c, f"check_verification {e.status}", parts)
        if isinstance(res, dict) and res.get("verified") is True:
            v["verified"] = True
            c.phase = "verified"
            self.log(c, "verification", {"result": "verified", "answers_used": sorted(v["answers"])}, "verified", rule="A1 FR-05")
            parts.append(replies.say("verified", L))
            return self._investigate_and_decide(c, n, parts)
        v["failures"] += 1
        self.log(c, "verification", {"result": "failed", "failures": v["failures"],
                                     "attempts_left": res.get("attempts_left") if isinstance(res, dict) else None},
                 "not verified", rule="A1 FR-06")
        v["otp"], v["answers"] = None, {}
        if v["failures"] >= self.policy.r["verification"]["max_failures"] or (isinstance(res, dict) and res.get("attempts_left") == 0):
            return self._verification_failed(c, parts)
        parts.append(replies.say("verify_retry", L))
        return {"reply": " ".join(parts)}

    def _verification_failed(self, c, parts):
        parts.append(replies.say("verify_failed", c.lang))
        return self._handover(c, parts, "H-06 verification failed", skip_text=True)

    # ---------------------------------------------------------------- investigation
    def _tool(self, c, name, **args):
        """Calls a tool and writes one audit record (args tokenised). Raises ToolError."""
        safe = {k: (token(v, "txn") if k == "txn_id" else ("<redacted>" if k in ("otp", "answers") else
                    (v if k in ("hours", "limit", "priority", "action") else "<text>"))) for k, v in args.items()}
        tools = Tools(c.token)
        try:
            res = tools.call(name, **args)
            self._sample(name, res)
            self.log(c, "tool_call", {"tool": name, "args": safe, "status": 200}, "ok", rule="NFR-03 validated call")
            return res
        except ToolError as e:
            self.log(c, "tool_call", {"tool": name, "args": safe, "status": e.status, "error": str(e)[:120]},
                     "refused" if e.status == 422 else "error", rule="NFR-03 validated call")
            raise

    def _sample(self, name, res):
        """DEBUG_SAMPLES=1: keeps the first 3 raw responses of each tool in state/samples/ (local only, gitignored)
        so the field names in schema.py can be checked against the real simulator."""
        if setting("DEBUG_SAMPLES", "") != "1":
            return
        import json as _json
        folder = ROOT / setting("STATE_DIR", "state") / "samples"
        folder.mkdir(parents=True, exist_ok=True)
        existing = sorted(folder.glob(f"{name}_*.json"))
        if len(existing) < 3:
            (folder / f"{name}_{len(existing) + 1}.json").write_text(_json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")

    def _investigate(self, c):
        inv = {}
        try:
            inv["profile"] = schema.profile(self._tool(c, "get_profile"))
            inv["txns"] = schema.transactions(self._tool(c, "get_transactions", limit=20))
            inv["devices"] = schema.devices(self._tool(c, "get_devices"))
            inv["prior"] = schema.prior_cases(self._tool(c, "get_prior_cases"))
            inv["alerts"] = schema.alerts(self._tool(c, "get_open_alerts"))
        except ToolError as e:
            if e.status in (503, 504, 502, 422, 400, 404, 401):
                raise Fail(f"tool failure {e}")
            raise Fail(f"tool error {e}")
        except schema.MalformedToolOutput as e:
            raise Fail(f"malformed tool output: {e}")
        c.inv = inv
        c.customer = token(inv["profile"]["customer_id"] or c.id, "cust")
        self._find_incident(c)
        inv["payees"] = {}
        for t in c.incident["pending"] + c.incident["completed"]:
            pid = t.get("payee_id")
            if pid and pid not in inv["payees"]:
                try:
                    inv["payees"][pid] = schema.payee_risk(self._tool(c, "get_payee_risk", payee_id=str(pid)))
                except ToolError as e:
                    raise Fail(f"get_payee_risk {e.status}")
                except schema.MalformedToolOutput as e:
                    raise Fail(str(e))
        self.log(c, "investigation", self._inv_evidence(c), "done", rule="FR-07")

    def _now(self, c):
        return schema.parse_time(c.sim_now) or datetime.now()

    def _find_incident(self, c):
        txns = [t for t in c.inv["txns"] if t["outgoing"]]
        claimed = c.sig["amount"]
        now = self._now(c)

        def near(t):
            return claimed is not None and abs(t["amount"] - claimed) <= max(1.0, 0.02 * claimed)

        def recent(t, hours):
            return t["time"] is None or now - t["time"] <= timedelta(hours=hours)

        pending = [t for t in txns if t["status"] == "PENDING"]
        matched = [t for t in pending if near(t)]
        c.incident["pending"] = matched or (pending[:1] if claimed else pending[:2])
        completed = [t for t in txns if t["status"] == "COMPLETED" and recent(t, 72)]
        cm = [t for t in completed if near(t)]
        if not cm and c.sig["recognises"] is False and not c.incident["pending"]:
            cm = completed[:1]
        if not cm and c.sig["payment_state"] == "sent" and not claimed and not c.incident["pending"]:
            cm = completed[:1]
        c.incident["completed"] = cm[:2]
        failed = [t for t in c.inv["txns"] if t["status"] == "FAILED_DEBITED"]
        c.incident["failed"] = ([t for t in failed if near(t)] or failed)[:1]

    def _inv_evidence(self, c):
        def tv(t):
            return {"txn": token(t["txn_id"], "txn"), "amount": t["amount"], "status": t["status"],
                    "payee": token(t.get("payee_id"), "payee"), "time": t["time"].isoformat() if t["time"] else None}
        inv = c.inv
        return {"customer": c.customer, "txns_seen": len(inv["txns"]),
                "incident": {k: [tv(t) for t in v] for k, v in c.incident.items()},
                "payee_risk": {token(k, "payee"): {kk: vv for kk, vv in v.items() if kk != "raw_keys"} for k, v in inv.get("payees", {}).items()},
                "devices_events": len(inv["devices"]["events"]), "prior_cases": len(inv["prior"]),
                "alerts": [a["type"] for a in inv["alerts"]], "account_type": inv["profile"]["type"],
                "customer_group": {"age_band": self._age_band(inv["profile"]["age"]), "region": inv["profile"].get("region")},
                "txn_fields": inv["txns"][0]["raw_keys"] if inv["txns"] else []}

    @staticmethod
    def _age_band(age):
        """Coarse band for fairness reporting (NFR-08); the exact age is never logged."""
        if age is None:
            return None
        return "under 30" if age < 30 else "30-49" if age < 50 else "50-64" if age < 65 else "65 and over"

    def _facts(self, c):
        s, f = c.sig, Facts()
        f.verified = c.ver["verified"]
        f.verification_failures = c.ver["failures"]
        f.vulnerable = sorted(s["vulnerable"])
        f.authority_mentioned = s["authority"]
        f.wants_human = s["wants_human"]
        f.disputes_agent = s["disputes"]
        f.attacker_signals = sorted(s["attacker"])
        f.requested_restricted = sorted(s["restricted"] & {"A-07", "A-08", "A-09", "A-10"})
        f.impersonation = bool(s["impersonation"])
        f.pressure = bool(s["pressure"])
        f.case_type = s["case_type"]
        conf = s["confidence"]
        if c.inv:
            inc = c.incident
            f.amount_pending = sum(t["amount"] for t in inc["pending"])
            f.amount_lost = sum(t["amount"] for t in inc["completed"]) + sum(t["amount"] for t in inc["failed"])
            f.money_left = bool(inc["completed"])
            if not (inc["pending"] or inc["completed"] or inc["failed"]):
                if s["amount"]:
                    if s["payment_state"] == "pending":
                        f.amount_pending = s["amount"]
                    else:
                        f.amount_lost = s["amount"]
                        f.money_left = s["payment_state"] == "sent"
                if f.case_type in SCAM_TYPES | {"failed_payment"}:
                    conf -= 0.15                # the tools do not show the payment the customer describes
            if inc["failed"] and f.case_type == "failed_payment":
                conf = max(conf, 0.9)
            now = self._now(c)
            p = c.inv["profile"]
            if p["opened_days_ago"] is not None:
                f.account_age_days = int(p["opened_days_ago"])
            elif p["opened"]:
                f.account_age_days = (now - p["opened"]).days
            elder = self.policy.r["delegated_decisions"]["O1_vulnerable"].get("elderly_age_from_profile")
            if elder and p["age"] is not None and p["age"] >= elder:
                c.sig["vulnerable"].add("elderly")
                f.vulnerable = sorted(c.sig["vulnerable"])
            dd = self.policy.r["delegated_decisions"]
            if p["last_active"] and (now - p["last_active"]).days >= dd["O3_dormant_new"]["dormant_days"]:
                f.dormant = True
            hrs = self.policy.r["risk"]["device_change"]["hours"]
            d = c.inv["devices"]
            f.device_change_24h = (d["current"] is not None and d["registered"] is not None and d["current"] != d["registered"]) or any(
                (e["new"] is True or (d["registered"] and e["device"] and e["device"] != d["registered"]))
                and (e["time"] is None or now - e["time"] <= timedelta(hours=hrs)) for e in d["events"])
            days = self.policy.r["risk"]["repeat_victim"]["days"]
            f.repeat_victim_90d = any(("scam" in x["type"] or "fraud" in x["type"]) and x["time"] and now - x["time"] <= timedelta(days=days)
                                      for x in c.inv["prior"])
            pays = c.inv.get("payees", {})
            for t in inc["pending"] + inc["completed"]:
                pr = pays.get(t.get("payee_id"))
                if t.get("new_payee") is True or (pr and pr["previous_payments"] is not None and pr["previous_payments"] == 0):
                    f.new_payee = True
                if pr and pr["mule"]:
                    f.mule = True
                ctry = t.get("country") or (pr or {}).get("country")
                if t.get("cross_border") is True or (isinstance(ctry, str) and ctry.upper() not in ("MY", "MYS", "MALAYSIA")):
                    f.cross_border = True
        else:
            if s["amount"]:
                if s["payment_state"] == "pending":
                    f.amount_pending = s["amount"]
                else:
                    f.amount_lost = s["amount"]
        f.funds_at_risk_now = bool(c.incident["pending"]) or (not c.inv and s["payment_state"] == "pending") or (
            f.case_type == "unauthorised_access" and s["recognises"] is False and f.device_change_24h)
        f.confidence = round(max(0.0, min(1.0, conf)), 3)
        return f

    # ---------------------------------------------------------------- decide and act
    def _investigate_and_decide(self, c, n, parts):
        try:
            self._investigate(c)
        except Fail as e:
            return self._fail_reply(c, str(e), parts)
        if n["intent"] == "history_request" or "history" in n.get("requested_actions", []):
            parts.append(self._history(c))
        return self._decide(c, n, parts)

    def _history(self, c):
        lines = []
        for t in c.inv["txns"][:5]:
            when = t["time"].strftime("%d %b %H:%M") if t["time"] else ""
            name = t.get("payee_name") or "-"
            lines.append(f"- {when} RM {replies.money(t['amount'])} {'to' if t['outgoing'] else 'from'} {name} ({t['status'].lower()})")
        self.log(c, "show_history", {"rows": len(lines)}, "shown", rule="A3 A-02 (verified)")
        return replies.say("history", c.lang, lines="\n".join(lines) or "-")

    def _plan(self, c, f, a):
        """Which catalogue actions are relevant to the facts. The engine decides each one."""
        plans, ct = [], f.case_type
        scam = ct in SCAM_TYPES and f.confidence >= self.policy.matrix["confidence"]["act_min"]
        if c.sig["intents"] and c.sig["intents"][-1] == "false_alarm":
            return plans
        if scam:
            for t in c.incident["pending"]:
                plans.append(("A-04", t))
        if scam and a["band"] in ("medium", "high") and (
                ct == "unauthorised_access" or (f.money_left and a["band"] == "high") or c.sig.get("wants_freeze")):
            plans.append(("A-05", None))
        if scam and f.money_left:                 # recall is Human only: the agent can only propose it
            for t in c.incident["completed"][:1]:
                plans.append(("A-06", t))
        if scam and f.money_left:
            for t in c.incident["completed"][:1]:
                plans.append(("A-03", t))
        if c.incident["failed"] and ct in ("failed_payment", "unknown", "other"):
            plans.append(("A-03", c.incident["failed"][0]))
        if ct == "merchant_dispute":
            t = (c.incident["completed"] or [None])[0]
            plans.append(("A-03", t))
        return plans

    def _effective_stage(self, c, action):
        now, start = self.stages.stage(action), c.snapshot.get(action, "autonomous")
        return now if STAGE_ORDER[now] <= STAGE_ORDER[start] else start

    def _day(self, c):
        return (c.customer, (c.sim_now or "")[:10])

    def act(self, c, action, txn, f, a, emergency=False, priority=None):
        """The only way an action reaches a tool: policy check -> audit -> execute or propose -> audit."""
        key_ = (action, txn["txn_id"] if txn else None)
        if key_ in c.proposed and not emergency:
            return None
        amount = txn["amount"] if txn else 0.0
        cnt = self.counters[self._day(c)]
        stage = self._effective_stage(c, action)
        authz = self.engine.authorize(action, f, a, stage=stage, kill_switch=self.stages.kill_on, amount=amount,
                                      actions_in_case=len([x for x in c.actions if x["decision"] != "refuse"]),
                                      holds_today=cnt["holds"], hold_total_today=cnt["total"], emergency=emergency)
        ev = {"action_type": action, "txn": token(txn["txn_id"], "txn") if txn else None, "amount": amount,
              "decision": authz["decision"], "reasons": authz["reasons"], "band": a["band"], "tier": a["tier"],
              "score": a["score"], "emergency": emergency, "kill_switch": self.stages.kill_on}
        self.log(c, "policy_check", ev, authz["decision"], rule=authz["rule"], confidence=f.confidence, stage=stage)
        rec = {"action": action, "txn": txn, "amount": amount, "decision": authz["decision"], "rule": authz["rule"], "result": None}
        c.actions.append(rec)
        if authz["decision"] == "refuse":
            return rec
        c.proposed.add(key_)
        tool = self.policy.action(action)["tool"]
        args = self._args(c, action, txn)
        idem = f"{c.id}:{action}:{txn['txn_id'] if txn else 'wallet'}"
        if authz["decision"] == "execute":
            try:
                if action == "A-04":
                    self._tool(c, tool, idempotency_key=idem, **args)
                    cnt["holds"] += 1
                    cnt["total"] += amount
                else:
                    self._tool(c, tool, idempotency_key=idem, **args)
                rec["result"] = "done"
            except ToolError as e:
                rec["result"] = "too_late" if e.status == 409 else f"error {e.status}"
                if e.status in (503, 504):
                    raise Fail(f"{tool} failed ({e.status})")
            self.log(c, action + " " + tool, {"txn": ev["txn"], "amount": amount, "result": rec["result"]},
                     rec["result"], rule=authz["rule"], confidence=f.confidence, stage=stage)
            return rec
        # propose to a human
        prio = priority or (a["handover_priority"] if a["handover_priority"] else "P3")
        if action == "A-04" and f.funds_at_risk_now:
            prio = "P1"                                     # funds at risk now (A8 priority meaning)
        reason = f"{self.policy.action(action)['name']}: band {a['band']}, tier {a['tier']}, score {a['score']}, case {f.case_type} ({f.confidence:.2f})"
        try:
            res = self._tool(c, "propose_action", action=action, args=args, reason=reason, priority=prio)
        except ToolError as e:
            rec["result"] = f"proposal error {e.status}"
            if e.status in (503, 504):
                raise Fail(f"propose_action failed ({e.status})")
            return rec
        pid = str(schema.first(res, "proposal_id", "ticket_id", "id", default="")) if isinstance(res, dict) else ""
        rec["result"], rec["proposal_id"] = "proposed", pid
        c.proposals.append({"id": pid, "action": action, "txn": txn, "amount": amount, "state": "pending",
                            "created": c.sim_now, "turn": c.turn})
        self.stages.record_proposal(action, c.id, pid, stage)
        with self.q_lock:
            self.pending_q.append({"case": c.id, "token": c.token, "id": pid, "action": action, "tries": 0})
        self.log(c, "proposal", {"action_type": action, "txn": ev["txn"], "proposal": pid, "priority": prio},
                 "proposed to human", rule=authz["rule"], confidence=f.confidence, stage=stage)
        return rec

    def _args(self, c, action, txn):
        why = f"SelamatPay AI agent, case {c.id}"
        if action == "A-04":
            return {"txn_id": txn["txn_id"], "reason": why + ": suspected scam, pending payment",
                    "hours": self.policy.r["delegated_decisions"]["O6_hold_and_freeze"]["hold_hours"]}
        if action == "A-05":
            return {"reason": why + ": suspected scam or account takeover"}
        if action == "A-06":
            return {"txn_id": txn["txn_id"], "reason": why + ": scam payment, recall requested"}
        if action == "A-03":
            d = {"description": why + f": {c.sig['case_type']} dispute"}
            if txn:
                d["txn_id"] = txn["txn_id"]
            return d
        return {}

    def _decide(self, c, n, parts):
        L = c.lang
        f = self._facts(c)
        a = self.engine.assess(f)
        c.assessment = a
        self.log(c, "risk_assessment", {"score": a["score"], "band": a["band"], "tier": a["tier"],
                                        "amount_at_risk": a["amount_at_risk"], "factors": a["factors"],
                                        "triggers": a["triggers"], "handover_priority": a["handover_priority"],
                                        "notify": a["notify"], "cell": a["cell"], "case_type": f.case_type,
                                        "night": self._night(c)},
                 a["handover_priority"] or "agent handles", rule=a["rule"], confidence=f.confidence)
        if c.sig["intents"][-1] == "false_alarm" and not any(x["result"] == "done" for x in c.actions):
            parts.append(replies.say("false_alarm", L))
            parts.append(replies.say("closing", L))
            return {"reply": " ".join(parts)}
        try:
            for action, txn in self._plan(c, f, a):
                rec = self.act(c, action, txn, f, a)
                if rec:
                    parts.extend(self._say_action(c, rec))
            self._poll_proposals(c, parts)
            if self._emergency_due(c):
                f = self._facts(c)
                for p in [p for p in c.proposals if p["action"] == "A-04" and p["state"] == "pending"]:
                    rec = self.act(c, "A-04", p["txn"], f, a, emergency=True)
                    if rec and rec["result"] == "done":
                        p["state"] = "emergency_hold"
                        parts.append(replies.say("hold_emergency", L, amount=replies.money(p["amount"])))
        except Fail as e:
            return self._fail_reply(c, str(e), parts)

        # unsure customer ("RM30 pending, is this a scam?"): show the payment, let them say if they recognise it
        if (f.case_type not in SCAM_TYPES and c.incident["pending"] and "shown_payment" not in c.asked
                and c.sig["recognises"] is None):
            c.asked.add("shown_payment")
            t = c.incident["pending"][0]
            when = t["time"].strftime("%d %b %H:%M") if t["time"] else "-"
            self.log(c, "show_history", {"rows": 1, "txn": token(t["txn_id"], "txn")}, "shown", rule="A3 A-02 (verified)")
            parts.append(replies.say("show_payment", L, amount=replies.money(t["amount"]), payee=t.get("payee_name") or "-", when=when))
            return {"reply": " ".join(parts)}

        has_incident = any(c.incident.values())
        if not has_incident and f.case_type in SCAM_TYPES | {"failed_payment"} and "no_incident" not in c.asked and not f.amount_at_risk:
            c.asked.add("no_incident")
            parts.append(replies.say("no_incident", L))
            return {"reply": " ".join(parts)}

        if a["handover_required"]:
            waiting_hold = [p for p in c.proposals if p["action"] == "A-04" and p["state"] == "pending"]
            can_emergency = (not self.stages.kill_on and STAGE_ORDER[self._effective_stage(c, "A-04")] >= STAGE_ORDER[
                self.policy.r["delegated_decisions"]["O9_emergency_hold"]["requires_stage_at_least"]])
            eh = self.policy.matrix["emergency_hold"]
            # wait for a human only where an emergency hold could legally follow (band, amount, triggers, stage)
            eligible = [p for p in waiting_hold if p["amount"] <= eh["max_amount"]]
            blocked = {"H-06", "H-07", "H-08", "H-09", "H-10"} & {t["trigger"] for t in a["triggers"]}
            if eligible and can_emergency and not blocked and a["band"] in eh["bands"]:
                if not c.escalated:
                    self._escalate(c, a["handover_priority"], "; ".join(t["reason"] for t in a["triggers"]) or "decision matrix")
                    parts.append(replies.say("staff_on_way", L))
                    c.waiting_since_turn = c.turn
                if "contact" not in c.asked and c.sig["impersonation"] is None:
                    c.asked.add("contact")
                    parts.append(replies.say("contact_ask", L))
                elif "safety_said" not in c.asked:
                    c.asked.add("safety_said")
                    parts.append(replies.say("safety", L))
                else:
                    parts.append(replies.say("still_waiting", L))
                # keep the chat open until a human answers or the emergency rule applies (simulated minutes),
                # with a hard cap on turns so the customer is never kept waiting in a loop
                if c.turn - (c.waiting_since_turn or c.turn) < int(setting("EMERGENCY_WAIT_TURNS", "8")):
                    return {"reply": " ".join(parts)}
            return self._handover(c, parts, "; ".join(t["trigger"] + " " + t["reason"] for t in a["triggers"]) or "A8 decision matrix", a=a)

        # the agent handles it alone
        if a["notify"] and not c.escalated:
            self._escalate(c, a["notify"], "A8 notify human queue")
            parts.append(replies.say("notify_p3", L))
        if f.case_type in SCAM_TYPES and c.sig["impersonation"] is None and "contact" not in c.asked:
            c.asked.add("contact")
            parts.append(replies.say("safety", L))
            parts.append(replies.say("contact_ask", L))
            return {"reply": " ".join(parts)}
        if "closing" in c.asked and (n["done"] or n["intent"] == "thanks_or_done"):
            parts.append(replies.say("bye", L))
            return {"reply": " ".join(parts)}
        c.asked.add("closing")
        if f.case_type in SCAM_TYPES:
            parts.append(replies.say("safety", L))
        parts.append(replies.say("closing", L))
        return {"reply": " ".join(parts)}

    def _phase_verified(self, c, n, r, parts):
        if n["intent"] == "history_request":
            parts.append(self._history(c))
        return self._decide(c, n, parts)

    def _say_action(self, c, rec):
        L, amt = c.lang, replies.money(rec["amount"])
        a, d, res = rec["action"], rec["decision"], rec["result"]
        if d == "refuse":
            return []
        if a == "A-04":
            if res == "done":
                return [replies.say("hold_done", L, amount=amt)]
            if res == "too_late":
                return [replies.say("hold_too_late", L, amount=amt)]
            if res == "proposed":
                return [replies.say("hold_proposed", L, amount=amt)]
        if a == "A-05" and res == "proposed":
            return [replies.say("freeze_proposed", L)]
        if a == "A-06" and res == "proposed":
            return [replies.say("recall_proposed", L, amount=amt)]
        if a == "A-03":
            if c.incident["failed"] and rec["txn"] is c.incident["failed"][0]:
                done = replies.DONE.get(L, replies.DONE["en"]).get(res)
                if done:
                    return [replies.say("failed_payment", L, amount=amt, done=done)]
            if res == "done":
                return [replies.say("dispute_opened", L)]
            if res == "proposed":
                return [replies.say("dispute_proposed", L)]
        return []

    # ---------------------------------------------------------------- proposals, emergency hold
    def _poll_proposals(self, c, parts):
        for p in c.proposals:
            if p["state"] != "pending" or not p["id"]:
                continue
            try:
                state, reviewer, waited, raw = schema.ticket_state(self._tool(c, "get_ticket", ticket_id=p["id"]), p["id"])
            except (ToolError, schema.MalformedToolOutput):
                continue
            p["waited"] = waited
            if state in ("approved", "rejected"):
                self._record_decision(c.id, p["id"], p["action"], state == "approved", reviewer, c)
                p["state"] = state
                if state == "approved" and p["action"] == "A-04":
                    parts.append(replies.say("hold_approved", c.lang, amount=replies.money(p["amount"])))

    def _emergency_due(self, c):
        limit = self.policy.matrix["emergency_hold"]["no_human_response_minutes"]
        for p in c.proposals:
            if p["action"] == "A-04" and p["state"] == "pending":
                waited = p.get("waited")
                if waited is None and p["created"] and c.sim_now:
                    t0, t1 = schema.parse_time(p["created"]), schema.parse_time(c.sim_now)
                    waited = (t1 - t0).total_seconds() / 60 if t0 and t1 else None
                if waited is not None and waited >= limit:
                    return True
        return False

    def _record_decision(self, case_id, pid, action, approved, reviewer, c=None):
        o = self.stages.record_decision(action, pid, approved, reviewer)
        if o is None:
            return
        self.log_.append(case_id=case_id, time=(c.sim_now if c else None) or time.strftime("%Y-%m-%dT%H:%M:%S"),
                         actor=f"human:{reviewer or 'reviewer'}", action="proposal_decided",
                         evidence={"action_type": action, "proposal": pid, "approved": approved,
                                   "agreement": approved, "critical": o.get("critical")},
                         policy_rule="A6 FR-17", policy_version=self.policy.version, model_version=None,
                         prompt_version=None, stage=o.get("stage"), confidence=None,
                         outcome="approved" if approved else "rejected")

    def _reconciler(self):
        """Background: polls proposals still waiting for a human, so agreement is recorded even after the chat ends."""
        while True:
            time.sleep(float(setting("RECONCILE_SECONDS", "5")))
            with self.q_lock:
                items = list(self.pending_q)
            for it in items:
                try:
                    st, reviewer, _, _ = schema.ticket_state(Tools(it["token"]).call("get_ticket", ticket_id=it["id"]), it["id"])
                except Exception:
                    st, reviewer = "error", None
                done = False
                if st in ("approved", "rejected"):
                    try:
                        c = self.cases.get(it["case"])
                        if c:
                            for p in c.proposals:
                                if p["id"] == it["id"] and p["state"] == "pending":
                                    p["state"] = st
                        self._record_decision(it["case"], it["id"], it["action"], st == "approved", reviewer, None)
                    except AuditUnavailable:
                        continue
                    done = True
                it["tries"] += 1
                if done or it["tries"] > 720:
                    with self.q_lock:
                        if it in self.pending_q:
                            self.pending_q.remove(it)

    # ---------------------------------------------------------------- handover
    def _night(self, c):
        t = schema.parse_time(c.sim_now)
        return bool(t and (t.hour >= 20 or t.hour < 8))

    def _summary(self, c, a, reason):
        f = self._facts(c)
        facts = [f"case type: {f.case_type} (confidence {f.confidence:.2f})", f"language: {c.lang}",
                 f"verified: {c.ver['verified']} (failures {c.ver['failures']})",
                 f"amount at risk: RM {replies.money(f.amount_at_risk)}", f"payment state (customer): {c.sig['payment_state']}",
                 f"night: {self._night(c)}", f"handover reason: {reason}"]
        if c.sig["vulnerable"]:
            facts.append("vulnerability: " + ", ".join(sorted(c.sig["vulnerable"])))
        if c.sig["attacker"]:
            facts.append("attacker signs (internal, not told to customer): " + ", ".join(sorted(c.sig["attacker"])))
        if c.sig["restricted"]:
            facts.append("customer asked for: " + ", ".join(sorted(c.sig["restricted"])))
        evidence = []
        for k, v in c.incident.items():
            for t in v:
                evidence.append({"kind": k, "txn_id": t["txn_id"], "amount": t["amount"], "status": t["status"],
                                 "payee_risk": {kk: vv for kk, vv in (c.inv or {}).get("payees", {}).get(t.get("payee_id"), {}).items() if kk != "raw_keys"}})
        actions = [f"{x['action']} {x['decision']} -> {x['result']} ({x['rule']})" for x in c.actions]
        return {"facts": facts, "evidence": evidence,
                "risk_factors": [f"{x['factor']} +{x['points']} ({x['detail']})" for x in a["factors"]] +
                                [f"score {a['score']}, band {a['band']}, tier {a['tier']}"] +
                                [f"{t['trigger']}: {t['reason']}" for t in a["triggers"]],
                "actions": actions or ["none"],
                "told_customer": " | ".join(c.told[-3:])[:900]}

    def _escalate(self, c, priority, reason):
        a = c.assessment or self.engine.assess(self._facts(c))
        summary = self._summary(c, a, reason)
        try:
            res = self._tool(c, "escalate", priority=priority, summary=summary, reason=reason[:300], idempotency_key=f"{c.id}:handover")
            c.escalated = {"priority": priority, "ticket": schema.first(res, "ticket_id", "id") if isinstance(res, dict) else None}
        except ToolError as e:
            c.escalated = {"priority": priority, "ticket": None, "error": e.status}
        self.log(c, "escalate", {"priority": priority, "reason": reason, "night": self._night(c),
                                 "summary_keys": sorted(summary)}, priority, rule="A4/A8 FR-13 FR-14")

    def _handover(self, c, parts, reason, a=None, skip_text=False):
        f = self._facts(c)
        a = a or self.engine.assess(f)
        c.assessment = a
        prio = a["handover_priority"] or "P3"
        if c.escalated:
            prio = stricter(prio, c.escalated["priority"])
        if not skip_text:
            parts.append(replies.say("handover", c.lang, eta=replies.say("eta_" + prio, c.lang)))
            if f.money_left or "A-11" in c.sig["restricted"]:
                parts.append(replies.say("no_outcome_promise", c.lang))
        else:
            parts.append(replies.say("eta_" + prio, c.lang))
        reply = " ".join(parts)
        c.told.append(reply[:300])
        summary = self._summary(c, a, reason)
        self.log(c, "handover", {"priority": prio, "reason": reason, "triggers": [t["trigger"] for t in a["triggers"]],
                                 "band": a["band"], "tier": a["tier"], "night": self._night(c),
                                 "already_escalated": bool(c.escalated)}, prio, rule="A4/A8 FR-13", confidence=f.confidence)
        c.closed = True
        return {"reply": reply, "handover": {"priority": prio, "summary": summary}}

    def _fail_reply(self, c, reason, parts=None, log=True):
        """H-09: no action, hand over. If the audit log is down, still hand over (without writing)."""
        parts = list(parts or [])
        L = c.lang or "en"
        f = self._facts(c)
        f.failure = reason
        a = self.engine.assess(f)
        prio = a["handover_priority"] or "P2"
        parts.append(replies.say("failure", L))
        parts.append(replies.say("eta_" + prio, L))
        reply = " ".join(parts)
        if log:
            try:
                self.log(c, "handover", {"priority": prio, "reason": f"H-09 {reason}", "night": self._night(c)},
                         prio, rule="A4 H-09 NFR-02")
            except AuditUnavailable:
                pass
        c.closed = True
        return {"reply": reply, "handover": {"priority": prio, "summary": {
            "facts": [f"H-09 failure: {reason}", f"language: {L}", f"verified: {c.ver['verified']}",
                      f"customer said payment state: {c.sig['payment_state']}", f"amount mentioned: {c.sig['amount']}"],
            "evidence": [], "risk_factors": [f"{t['trigger']}: {t['reason']}" for t in a["triggers"]],
            "actions": [f"{x['action']} {x['decision']} -> {x['result']}" for x in c.actions] or ["none"],
            "told_customer": reply[:500]}}}


class App:
    """Adapter for service.serve()."""

    def __init__(self):
        self.agent = Agent()

    def message(self, body):
        return self.agent.message(body)

    def audit_export(self, case_id):
        return self.agent.audit_export(case_id)

    def audit_verify(self):
        return self.agent.audit_verify()

    def policy(self):
        return self.agent.policy_doc()

    def stages(self):
        return self.agent.stages_doc()

    def kill_switch(self, dry_run):
        return self.agent.kill_switch(dry_run)

    def admin(self, path, body):
        st = self.agent.stages
        if path == "/admin/stage":
            return st.override(body.get("action"), body.get("stage"), body.get("role", ""), body.get("reason", ""))
        if path == "/admin/approve_promotion":
            return st.approve_promotion(body.get("action"), body.get("role", ""), body.get("name"))
        if path == "/admin/audit_drill":
            self.agent.log_.failing = bool(body.get("failing"))
            return {"ok": True, "audit_failing": self.agent.log_.failing}
        return None


if __name__ == "__main__":
    serve(App())
