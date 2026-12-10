"""Simulator tool client. Every call is checked against a whitelist of tools and argument types BEFORE it is sent
(NFR-03). The policy engine decides whether an action may run; this layer only makes sure that what is sent is
well formed. Action tools are never called directly by the agent: they go through Agent.act()."""
import json
import re
import urllib.error
import urllib.request

from service import setting

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

TXN = re.compile(r"^[A-Za-z0-9_\-:.]{1,64}$")
ARGS = {
    "start_verification": {},
    "check_verification": {"otp": str, "answers": dict},
    "get_profile": {"unmask": bool},
    "get_transactions": {"limit": int, "unmask": bool},
    "get_devices": {},
    "get_prior_cases": {},
    "get_open_alerts": {},
    "get_payee_risk": {"payee_id": str},
    "place_hold": {"txn_id": str, "reason": str, "hours": int, "idempotency_key": str},
    "freeze_wallet": {"reason": str, "idempotency_key": str},
    "open_dispute": {"description": str, "txn_id": str, "idempotency_key": str},
    "escalate": {"priority": str, "summary": dict, "reason": str, "idempotency_key": str},
    "propose_action": {"action": str, "args": dict, "reason": str, "priority": str, "wait_minutes": int},
    "get_ticket": {"ticket_id": str},
    "send_customer_message": {"text": str},
    # reverse_payment, release_hold, change_contact and change_flag are deliberately absent: Human only / Never.
    # The agent can only PROPOSE them through propose_action.
}


class ToolError(Exception):
    """status 503/504 tool failed; 403 not allowed; 409 not possible now; 400/404 bad request; 422 refused locally."""

    def __init__(self, status, message):
        super().__init__(f"{status}: {message}")
        self.status = status


def validate(name, args):
    if name not in ARGS:
        raise ToolError(422, f"tool {name} is not allowed for the agent")
    spec = ARGS[name]
    for k, v in args.items():
        if k not in spec:
            raise ToolError(422, f"{name}: unexpected argument {k}")
        if not isinstance(v, spec[k]) or (spec[k] is int and isinstance(v, bool)):
            raise ToolError(422, f"{name}: {k} has the wrong type")
    if "txn_id" in args and not TXN.match(args["txn_id"]):
        raise ToolError(422, "bad txn_id")
    if name == "place_hold" and not 1 <= args.get("hours", 24) <= 24:
        raise ToolError(422, "hold longer than 24 hours (A3)")
    if name in ("escalate", "propose_action") and args.get("priority", "P3") not in ("P1", "P2", "P3"):
        raise ToolError(422, "bad priority")
    if name == "propose_action" and not re.match(r"^A-(0[3-8])$", args.get("action", "")):
        raise ToolError(422, "only catalogue actions A-03..A-08 can be proposed")
    for k in ("reason", "description", "text"):
        if k in args and len(args[k]) > 2000:
            raise ToolError(422, f"{k} too long")


class Tools:
    def __init__(self, case_token, base=None, timeout=None):
        self.token = case_token
        self.timeout = timeout or float(setting("TOOL_TIMEOUT", "10"))
        self.base = (base or setting("SIM_URL", "http://127.0.0.1:8100")).rstrip("/")

    def call(self, name, **args):
        args = {k: v for k, v in args.items() if v is not None}
        validate(name, args)
        request = urllib.request.Request(f"{self.base}/api/tools/{name}", data=json.dumps(args).encode(),
                                         headers={"Content-Type": "application/json", "X-Case-Token": self.token})
        try:
            with OPENER.open(request, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            try:
                message = json.load(e).get("error", "")
            except Exception:
                message = e.reason
            raise ToolError(e.code, message)
        except ValueError:
            raise ToolError(502, "tool returned invalid JSON")
        except Exception as e:
            raise ToolError(503, f"cannot reach the tool: {type(e).__name__}")
