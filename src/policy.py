"""Loads the machine-readable policy (policy/policy.json). The policy file is the only source of thresholds:
no policy value is written in the code. A trial overlay (policy/candidates/<CR>.json) can be switched on with
POLICY_TRIAL=<CR id> for change-request experiments; the audit then names the trial version."""
import copy
import json
import pathlib

from service import setting

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _merge(base, overlay):
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


class Policy:
    def __init__(self, path=None, trial=None):
        path = pathlib.Path(path or setting("POLICY_FILE", str(ROOT / "policy" / "policy.json")))
        self.doc = json.loads(path.read_text(encoding="utf-8"))
        self.version = self.doc["version"]
        self.trial = None
        trial = trial if trial is not None else setting("POLICY_TRIAL", "")
        if trial:
            cand = json.loads((ROOT / "policy" / "candidates" / f"{trial}.json").read_text(encoding="utf-8"))
            _merge(self.doc["rules"], cand["overlay"])
            self.version = cand["trial_version"]
            self.trial = trial
        self.r = self.doc["rules"]

    # convenience getters -------------------------------------------------
    @property
    def matrix(self):
        return self.r["decision_matrix"]

    def action(self, action_id):
        return self.r["actions"][action_id]

    def tool_to_action(self, tool):
        for aid, a in self.r["actions"].items():
            if a.get("tool") == tool and aid != "A-02":
                return aid
        return None

    def alone_min(self, action_id):
        conf = self.matrix["confidence"]
        return conf.get("alone_min_by_action", {}).get(action_id, conf["alone_min"])

    def public(self):
        """What GET /policy returns."""
        out = {"version": self.version, "approved_by": self.doc["approved_by"] if not self.trial else "NOT APPROVED (trial)",
               "approved_date": self.doc.get("approved_date"), "rules": self.r, "history": self.doc.get("history", []),
               "change_requests": self.doc.get("change_requests", [])}
        if self.trial:
            out["trial_of"] = self.trial
        return out
