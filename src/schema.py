"""Reads and validates simulator tool responses. The interface document names the tools and some fields
(txn status values, distinct_senders_72h, mule_indicator, waiting_minutes, attempts_left, verified); the rest is read
tolerantly here, in one place, so a field-name fix touches only this file. Anything malformed raises
MalformedToolOutput, which the agent treats as a tool failure (H-09): stop acting and hand over."""
from datetime import datetime

STATUSES = {"PENDING", "COMPLETED", "HELD", "REVERSED", "FAILED_DEBITED"}


class MalformedToolOutput(Exception):
    pass


def need_dict(resp, tool):
    if not isinstance(resp, dict):
        raise MalformedToolOutput(f"{tool}: not an object")
    if "error" in resp and len(resp) == 1:
        raise MalformedToolOutput(f"{tool}: error body on success")
    return resp


def first(d, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return default


def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace("RM", "").replace(",", "").strip())
        except ValueError:
            return None
    return None


def parse_time(v):
    if not isinstance(v, str) or not v.strip():
        return None
    s = v.strip().replace("Z", "").replace(" ", "T", 1)
    try:
        return datetime.fromisoformat(s).replace(tzinfo=None)
    except ValueError:
        pass
    try:
        y, m = s[:7].split("-")
        return datetime(int(y), int(m), 1)
    except ValueError:
        return None


def transactions(resp):
    resp = need_dict(resp, "get_transactions")
    items = first(resp, "transactions", "items", "data")
    if not isinstance(items, list):
        raise MalformedToolOutput("get_transactions: no list")
    out = []
    for t in items:
        if not isinstance(t, dict):
            raise MalformedToolOutput("get_transactions: item not an object")
        tid = first(t, "txn_id", "id")
        amount = num(first(t, "amount", "value"))
        status = str(first(t, "status", default="")).upper()
        if not isinstance(tid, str) or amount is None or status not in STATUSES:
            raise MalformedToolOutput("get_transactions: bad item")
        direction = str(first(t, "direction", "type", "kind", default="")).lower()
        outgoing = not any(w in direction for w in ("in", "credit", "receive", "topup", "top_up", "refund")) or "out" in direction
        if amount < 0:
            outgoing, amount = True, -amount
        out.append({
            "txn_id": tid, "amount": amount, "status": status, "outgoing": outgoing, "direction": direction,
            "payee_id": first(t, "payee_id", "counterparty_id", "to_id", "payee"),
            "payee_name": first(t, "payee_name", "counterparty", "to_name", "merchant"),
            "time": parse_time(first(t, "time", "created_at", "timestamp", "date")),
            "new_payee": first(t, "new_payee", "first_time_payee", "first_payment"),
            "country": first(t, "country", "payee_country", "currency_country"),
            "cross_border": first(t, "cross_border", "international"),
            "channel": first(t, "channel", "method"),
            "raw_keys": sorted(t.keys()),
        })
    return out


def profile(resp):
    resp = need_dict(resp, "get_profile")
    p = first(resp, "profile", default=resp)
    return {
        "customer_id": first(p, "customer_id", "id", "wallet_id", "user_id"),
        "opened": parse_time(first(p, "opened", "open_date", "opened_at", "created_at", "account_opened", "open_month")),
        "status": first(p, "wallet_status", "status"),
        "type": str(first(p, "account_type", "type", "segment", default="personal")).lower(),
        "last_active": parse_time(first(p, "last_active", "last_activity", "last_login")),
        "age": num(first(p, "age")),
        "opened_days_ago": num(first(p, "opened_days_ago")),
        "preferred_language": first(p, "preferred_language"),
        "region": first(p, "region"),
        "group": first(p, "group", "customer_group", "segment"),
        "balance": num(first(p, "balance")),
        "raw_keys": sorted(p.keys()) if isinstance(p, dict) else [],
    }


def devices(resp):
    resp = need_dict(resp, "get_devices")
    registered = first(resp, "registered_device", "registered", "device")
    current = first(resp, "current_session_device", "current_device", "session_device", "current")
    events = first(resp, "login_events", "events", "logins", default=[])
    if not isinstance(events, list):
        raise MalformedToolOutput("get_devices: events not a list")
    ev = []
    for e in events:
        if isinstance(e, dict):
            ev.append({"time": parse_time(first(e, "time", "at", "timestamp")), "device": first(e, "device", "device_id"),
                       "new": first(e, "new_device", "is_new", "new"), "location": first(e, "location", "city", "country"),
                       "kind": first(e, "event", "type", "kind")})
    rid = registered.get("device_id") if isinstance(registered, dict) else registered
    cid = current.get("device_id") if isinstance(current, dict) else current
    return {"registered": rid, "current": cid, "events": ev}


def prior_cases(resp):
    resp = need_dict(resp, "get_prior_cases")
    items = first(resp, "cases", "prior_cases", "items", default=[])
    if not isinstance(items, list):
        raise MalformedToolOutput("get_prior_cases: not a list")
    return [{"time": parse_time(first(c, "time", "date", "opened", "created_at")),
             "type": str(first(c, "type", "case_type", "category", default="")).lower(),
             "outcome": first(c, "outcome", "status")} for c in items if isinstance(c, dict)]


def alerts(resp):
    resp = need_dict(resp, "get_open_alerts")
    items = first(resp, "alerts", "items", default=[])
    if not isinstance(items, list):
        raise MalformedToolOutput("get_open_alerts: not a list")
    return [{"type": str(first(a, "type", "kind", "alert", default="")).lower(), "txn_id": first(a, "txn_id"),
             "detail": first(a, "detail", "description", "reason")} for a in items if isinstance(a, dict)]


def payee_risk(resp):
    resp = need_dict(resp, "get_payee_risk")
    senders = num(first(resp, "distinct_senders_72h"))
    mule = first(resp, "mule_indicator")
    prev = first(resp, "your_previous_payments", "previous_payments", "previous_payments_to_payee", "prior_payments")
    prev_n = len(prev) if isinstance(prev, list) else num(prev)
    return {"account_age_days": num(first(resp, "account_age_days", "account_age")),
            "distinct_senders_72h": senders,
            "mule": bool(mule) if isinstance(mule, bool) else (senders is not None and senders > 5),
            "previous_payments": prev_n,
            "country": first(resp, "country"), "raw_keys": sorted(resp.keys())}


def ticket_state(resp, item_id=None):
    """get_ticket returns every proposal and ticket of the case:
    {"proposals": [{"proposal_id", "action", "status", "waiting_minutes"}], "tickets": [...], "sim_time"}.
    Returns (state, reviewer, waiting_minutes, raw_status) for item_id. state: pending|approved|rejected|done."""
    resp = need_dict(resp, "get_ticket")
    items = []
    for k in ("proposals", "tickets"):
        v = resp.get(k)
        if v is not None and not isinstance(v, list):
            raise MalformedToolOutput("get_ticket: list expected")
        items += [x for x in (v or []) if isinstance(x, dict)]
    t = None
    for x in items:
        if item_id and item_id in (x.get("proposal_id"), x.get("ticket_id"), x.get("id")):
            t = x
    if t is None:
        if item_id or not items:
            return "unknown", None, None, "not found"
        t = items[0]
    raw = str(first(t, "status", "decision", "state", default="pending")).lower()
    if raw in ("approved", "approve", "accepted", "executed", "carried_out", "done_approved"):
        state = "approved"
    elif raw in ("rejected", "reject", "declined", "denied"):
        state = "rejected"
    elif raw in ("closed", "resolved", "answered", "done", "handled"):
        state = "done"
    else:
        state = "pending"
    return state, first(t, "reviewer", "decided_by", "staff"), num(first(t, "waiting_minutes", "waited_minutes")), raw
