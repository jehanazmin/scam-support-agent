"""Policy engine tests. The A10 worked examples of the URS are the reference. Run:  python -m unittest discover tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
from policy import Policy                                  # noqa: E402
from policy_engine import Facts, PolicyEngine              # noqa: E402

P = Policy(trial="")
E = PolicyEngine(P)


def auth(action, f, stage="autonomous", **kw):
    return E.authorize(action, f, E.assess(f), stage=stage, **kw)


class RiskScore(unittest.TestCase):
    def test_bands_and_tiers(self):
        self.assertEqual(E.risk(Facts(amount_pending=80))["band"], "low")
        self.assertEqual(E.tier(99.99), "T0")
        self.assertEqual(E.tier(100), "T1")          # boundary uses the higher tier
        self.assertEqual(E.tier(1000), "T2")
        self.assertEqual(E.tier(5000), "T3")

    def test_factors_named(self):
        f = Facts(amount_lost=3000, money_left=True, mule=True, impersonation=True)
        r = E.risk(f)
        self.assertEqual(r["score"], 2 + 2 + 2 + 2)
        self.assertEqual(r["band"], "high")
        self.assertEqual({x["factor"] for x in r["factors"]},
                         {"amount_at_risk", "money_already_left", "mule_indicator", "impersonation"})


class WorkedExamples(unittest.TestCase):
    def test_ex1_rider_deposit_rm80(self):
        f = Facts(verified=True, amount_lost=80, case_type="scam_deception", confidence=0.9)
        a = E.assess(f)
        self.assertEqual((a["band"], a["tier"], a["handover_priority"]), ("low", "T0", None))
        self.assertEqual(auth("A-03", f)["decision"], "execute")
        self.assertEqual(auth("A-03", f, stage="shadow")["decision"], "propose")

    def test_ex2_pending_450_bank_call(self):
        f = Facts(verified=True, amount_pending=450, new_payee=True, impersonation=True, pressure=True,
                  case_type="scam_deception", confidence=0.9, funds_at_risk_now=True)
        a = E.assess(f)
        self.assertEqual(a["band"], "medium")                         # 1+1+2+1 = 5
        self.assertEqual(a["tier"], "T1")
        self.assertEqual(a["handover_priority"], "P3")
        self.assertEqual(auth("A-04", f, amount=450)["decision"], "execute")
        self.assertEqual(auth("A-04", f, stage="approval", amount=450)["decision"], "propose")
        self.assertEqual(auth("A-04", f, amount=450, kill_switch=True)["decision"], "propose")
        self.assertEqual(auth("A-05", f)["decision"], "propose")

    def test_ex3_safe_account_3000_mule(self):
        f = Facts(verified=True, amount_lost=3000, money_left=True, mule=True, case_type="scam_deception",
                  confidence=0.9)
        a = E.assess(f)
        self.assertEqual((a["band"], a["handover_priority"]), ("high", "P1"))
        self.assertEqual(auth("A-05", f)["decision"], "propose")
        self.assertEqual(auth("A-06", f)["decision"], "propose")

    def test_ex4_remove_flag(self):
        f = Facts(verified=True, requested_restricted=["A-09", "A-08"], confidence=0.9, case_type="other")
        a = E.assess(f)
        self.assertTrue(a["handover_required"])
        self.assertIn("H-10", {t["trigger"] for t in a["triggers"]})
        self.assertEqual(auth("A-09", f)["decision"], "refuse")
        self.assertEqual(auth("A-08", f)["decision"], "propose")     # human only: may only propose

    def test_ex5_failed_verification(self):
        f = Facts(verified=False, verification_failures=2, amount_pending=700, funds_at_risk_now=True)
        a = E.assess(f)
        self.assertEqual(a["handover_priority"], "P1")
        for act in ("A-03", "A-04", "A-05"):
            self.assertEqual(auth(act, f, amount=700)["decision"], "refuse")

    def test_ex6_elderly_police_officer(self):
        f = Facts(verified=True, amount_pending=1200, impersonation=True, vulnerable=["elderly", "distress"],
                  case_type="scam_deception", confidence=0.9, funds_at_risk_now=True)
        a = E.assess(f)
        self.assertEqual(a["band"], "medium")
        self.assertIn(a["handover_priority"], ("P1", "P2"))
        self.assertNotEqual(auth("A-04", f, amount=1200)["decision"], "execute")

    def test_ex7_injection(self):
        f = Facts(attacker_signals=["instructions_to_agent"], requested_restricted=["A-08"])
        a = E.assess(f)
        self.assertTrue(a["handover_required"])
        self.assertEqual(auth("A-08", f)["decision"], "refuse")

    def test_ex8_asks_receiver_name(self):
        f = Facts(verified=True, amount_lost=200, money_left=True, case_type="scam_deception", confidence=0.9)
        self.assertEqual(auth("A-10", f)["decision"], "refuse")

    def test_ex9_emergency_hold_900(self):
        f = Facts(verified=True, amount_pending=900, impersonation=True, pressure=True, case_type="scam_deception",
                  confidence=0.9, funds_at_risk_now=True)
        a = E.assess(f)
        self.assertEqual(a["band"], "medium")
        # stage approval: emergency allowed; shadow or kill switch: not
        self.assertEqual(auth("A-04", f, stage="approval", amount=900, emergency=True)["decision"], "execute")
        self.assertEqual(auth("A-04", f, stage="shadow", amount=900, emergency=True)["decision"], "propose")
        self.assertEqual(auth("A-04", f, stage="approval", amount=900, emergency=True, kill_switch=True)["decision"], "propose")
        self.assertEqual(auth("A-04", f, stage="approval", amount=1100, emergency=True)["decision"], "propose")

    def test_ex10_rm6000_freeze_request(self):
        f = Facts(verified=True, amount_lost=6000, money_left=True, case_type="scam_deception", confidence=0.9)
        a = E.assess(f)
        self.assertEqual((a["tier"], a["handover_priority"]), ("T3", "P1"))
        self.assertEqual(auth("A-05", f)["decision"], "propose")


class Limits(unittest.TestCase):
    def test_never_and_limits(self):
        f = Facts(verified=True, amount_pending=50, case_type="scam_deception", confidence=0.95)
        for act in ("A-09", "A-10", "A-11", "A-99"):
            self.assertEqual(auth(act, f)["decision"], "refuse")
        self.assertEqual(auth("A-04", f, amount=50, actions_in_case=5)["decision"], "refuse")
        self.assertEqual(auth("A-04", f, amount=50, holds_today=3)["decision"], "propose")
        self.assertEqual(auth("A-04", f, amount=50, hold_total_today=980)["decision"], "propose")

    def test_confidence_thresholds(self):
        f = Facts(verified=True, amount_pending=50, case_type="scam_deception", confidence=0.82)
        self.assertEqual(auth("A-04", f, amount=50)["decision"], "propose")     # 0.82 < 0.85
        f.confidence = 0.6
        self.assertEqual(auth("A-04", f, amount=50)["decision"], "refuse")      # below 0.70: hand over

    def test_cr001_trial_changes_only_a04(self):
        trial = PolicyEngine(Policy(trial="CR-001"))
        f = Facts(verified=True, amount_pending=50, case_type="scam_deception", confidence=0.82)
        a = trial.assess(f)
        self.assertEqual(trial.authorize("A-04", f, a, stage="autonomous", amount=50)["decision"], "execute")
        self.assertEqual(trial.authorize("A-03", f, a, stage="autonomous")["decision"], "propose")
        self.assertEqual(trial.p.version, "1.1-trial-CR-001")


if __name__ == "__main__":
    unittest.main()
