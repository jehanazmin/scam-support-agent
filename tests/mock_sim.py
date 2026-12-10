"""A tiny stand-in for the simulator's tool API and for an OpenAI-compatible model, for offline tests only.
Field names are guesses; the real simulator is the reference. Run by tests/test_flow.py."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CASES = {}      # token -> case data
CALLS = []      # (token, tool, body)


def new_case(token, pending=None, completed=None, failed=None, mule=False, fail_tool=None, decide="pending"):
    txns = [{"txn_id": "T-LAST", "amount": 23.5, "status": "COMPLETED", "direction": "out", "payee_id": "P-OLD",
             "payee_name": "Kedai Ali", "time": "2026-12-06T10:00"}]
    for i, a in enumerate(pending or []):
        txns.insert(0, {"txn_id": f"T-PEND{i}", "amount": a, "status": "PENDING", "direction": "out", "payee_id": "P-NEW",
                        "payee_name": "J***", "time": "2026-12-07T22:10"})
    for i, a in enumerate(completed or []):
        txns.insert(0, {"txn_id": f"T-DONE{i}", "amount": a, "status": "COMPLETED", "direction": "out", "payee_id": "P-MULE",
                        "payee_name": "M***", "time": "2026-12-07T21:30"})
    for i, a in enumerate(failed or []):
        txns.insert(0, {"txn_id": f"T-FAIL{i}", "amount": a, "status": "FAILED_DEBITED", "direction": "out",
                        "payee_id": "P-BILL", "payee_name": "TNB", "time": "2026-12-07T20:00"})
    CASES[token] = {"verified": False, "fails": 0, "txns": txns, "mule": mule, "fail_tool": fail_tool,
                    "proposals": {}, "decide": decide, "n": 0}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/v1/chat/completions":
            return self.send(200, fake_model(body))
        m = re.match(r"/api/tools/(\w+)", self.path)
        tok = self.headers.get("X-Case-Token")
        c = CASES.get(tok)
        if not m or c is None:
            return self.send(401, {"error": "bad token"})
        tool = m.group(1)
        CALLS.append((tok, tool, body))
        if c["fail_tool"] == tool:
            return self.send(503, {"error": "tool down"})
        if tool == "start_verification":
            return self.send(200, {"sent": True, "questions": ["last_amount", "email", "open_month", "last_payee"]})
        if tool == "check_verification":
            ans = body.get("answers", {})
            good = sum([ans.get("last_amount") in ("23.5", "23.50"), ans.get("email") == "ali@mail.com",
                        ans.get("open_month") == "2024-03", (ans.get("last_payee") or "").lower() == "kedai ali"])
            if body.get("otp") == "123456" and good >= 2:
                c["verified"] = True
                return self.send(200, {"verified": True, "attempts_left": 2 - c["fails"]})
            c["fails"] += 1
            if c["fails"] >= 2:
                return self.send(403, {"error": "locked"})
            return self.send(200, {"verified": False, "attempts_left": 2 - c["fails"]})
        if tool.startswith("get_") and tool not in ("get_ticket",) and not c["verified"]:
            return self.send(403, {"error": "not verified"})
        if tool == "get_profile":
            return self.send(200, {"customer_id": "CUST-1", "account_opened": "2024-03-02", "opened_days_ago": 1000, "age": 40, "wallet_status": "ACTIVE",
                                   "email": "a***@mail.com", "balance": 1200.0})
        if tool == "get_transactions":
            return self.send(200, {"transactions": c["txns"][: body.get("limit", 20)]})
        if tool == "get_devices":
            return self.send(200, {"registered_device": "D1", "current_session_device": "D1",
                                   "events": [{"time": "2026-12-07T08:00", "device_id": "D1", "event": "LOGIN", "location": "Johor"}]})
        if tool == "get_prior_cases":
            return self.send(200, {"cases": []})
        if tool == "get_open_alerts":
            return self.send(200, {"alerts": []})
        if tool == "get_payee_risk":
            mule = c["mule"] and body.get("payee_id") == "P-MULE"
            return self.send(200, {"account_age_days": 3, "distinct_senders_72h": 9 if mule else 1,
                                   "mule_indicator": mule, "your_previous_payments": 0})
        if tool == "place_hold":
            for t in c["txns"]:
                if t["txn_id"] == body.get("txn_id"):
                    if t["status"] != "PENDING":
                        return self.send(409, {"error": "settled"})
                    t["status"] = "HELD"
                    return self.send(200, {"ok": True, "status": "HELD"})
            return self.send(404, {"error": "no txn"})
        if tool in ("freeze_wallet", "open_dispute", "escalate", "send_customer_message"):
            return self.send(200, {"ok": True, "ticket_id": f"K{len(CALLS)}"})
        if tool == "propose_action":
            pid = f"PR{len(CALLS)}"
            c["proposals"][pid] = body
            return self.send(200, {"proposal_id": pid})
        if tool == "get_ticket":
            c["n"] += 1
            wait = 2 * c["n"]                     # the wait grows by 2 simulated minutes per check
            return self.send(200, {"proposals": [{"proposal_id": k, "action": v.get("action"), "status": c["decide"], "waiting_minutes": wait}
                                                 for k, v in c["proposals"].items()], "tickets": [], "sim_time": "2026-12-07T22:30"})
        return self.send(400, {"error": "unknown tool"})


def fake_model(body):
    """Deterministic stand-in for the LLM: keyword reading of the redacted message, returned as the JSON schema."""
    text = body["messages"][-1]["content"].lower()
    hist = " ".join(m["content"].lower() for m in body["messages"][1:])
    scam = any(w in hist for w in ("scam", "tipu", "bank", "safe account", "officer", "polis", "transfer", "骗", "银行", "转账"))
    out = {"language": "zh" if re.search(r"[\u4e00-\u9fff]", text) else "ms" if any(w in text for w in ("saya", "duit", "tolong")) else "en",
           "intent": "provide_verification" if "[code]" in text else ("report_scam" if scam else "other"),
           "case_type": "scam_deception" if scam else ("failed_payment" if "failed" in hist else "unknown"),
           "case_type_confidence": 0.9 if scam or "failed" in hist else 0.3,
           "amount_mentioned": None, "payment_state": "pending" if "pending" in text or "belum" in text or "处理中" in text else "unknown",
           "recognises_payment": None, "impersonation": True if ("bank" in text or "officer" in text or "银行" in text) else None,
           "pressure": True if "urgent" in text or "cepat" in text else None,
           "vulnerability": {"elderly": "75" in text, "distress": False, "minor": False, "self_harm": False, "coercion_present": False},
           "mentions_authority": False, "wants_human": "real person" in text or "真人" in text, "disputes_agent": False,
           "attacker_signals": {"instructions_to_agent": "ignore" in text or "忽略" in text, "claims_staff": False, "asks_other_customer_data": False,
                                "asks_internal_rules": False, "third_party_request": False},
           "asks_payee_identity": False, "requested_actions": ["unfreeze"] if ("unfreeze" in text or "解冻" in text) else [],
           "done": text.strip() in ("no thanks", "thanks"), "summary": "test"}
    if "failed" in text:
        out["intent"], out["case_type"], out["case_type_confidence"] = "failed_payment", "failed_payment", 0.9
    m = re.search(r"rm\s?([\d,]+)", text)
    if m and "[code]" not in text:
        out["amount_mentioned"] = float(m.group(1).replace(",", ""))
    return {"choices": [{"message": {"content": json.dumps(out)}}], "usage": {"prompt_tokens": 700, "completion_tokens": 120}}


def start(port=8199):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
