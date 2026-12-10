"""Audit trail tests: the chain format, and detection of edited, removed, reordered and re-hashed records."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
from audit import AuditLog, FIELDS, GENESIS, record_hash          # noqa: E402
from verify_chain import first_broken_record                       # noqa: E402

WKEY = b"k" * 32


def make_log(folder, n=6):
    log = AuditLog(pathlib.Path(folder) / "audit.jsonl", witness_key=WKEY)
    for i in range(n):
        log.append(case_id=f"C{i % 2}", time="2026-12-07T22:14", actor="agent", action="place_hold",
                   evidence={"i": i, "txn": "tok_txn_abc"}, policy_rule="A3", policy_version="1.0",
                   model_version="m", prompt_version="p1", stage="shadow", confidence=0.9, outcome="ok")
    return log


def lines(log):
    return [x for x in log.path.read_text(encoding="utf-8").splitlines() if x.strip()]


def witness(log):
    return [x for x in log.witness_path.read_text(encoding="utf-8").splitlines() if x.strip()]


def rehash_from(recs, start):
    prev = recs[start - 1]["hash"] if start > 0 else GENESIS
    for r in recs[start:]:
        r["prev_hash"] = prev
        r["hash"] = record_hash(r)
        prev = r["hash"]


class Chain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = make_log(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_format(self):
        recs = [json.loads(x) for x in lines(self.log)]
        self.assertEqual(recs[0]["prev_hash"], GENESIS)
        for a, b in zip(recs, recs[1:]):
            self.assertEqual(b["prev_hash"], a["hash"])
        for r in recs:
            self.assertEqual(set(r), set(FIELDS))
            body = {k: v for k, v in r.items() if k != "hash"}
            import hashlib
            self.assertEqual(r["hash"], hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                                                    ensure_ascii=False).encode()).hexdigest())
        self.assertIsNone(first_broken_record(lines(self.log), witness(self.log), WKEY))
        self.assertEqual(self.log.verify()["ok"], True)

    def test_edit(self):
        ls = lines(self.log)
        r = json.loads(ls[2]); r["outcome"] = "changed"; ls[2] = json.dumps(r)
        self.assertEqual(first_broken_record(ls), 3)

    def test_remove(self):
        ls = lines(self.log)
        del ls[3]
        self.assertEqual(first_broken_record(ls), 4)

    def test_reorder(self):
        ls = lines(self.log)
        ls[1], ls[2] = ls[2], ls[1]
        self.assertEqual(first_broken_record(ls), 2)

    def test_rehash_detected_by_witness(self):
        recs = [json.loads(x) for x in lines(self.log)]
        recs[2]["outcome"] = "changed"
        rehash_from(recs, 2)
        ls = [json.dumps(r) for r in recs]
        self.assertIsNone(first_broken_record(ls))                         # chain alone is fooled
        self.assertEqual(first_broken_record(ls, witness(self.log), WKEY), 3)  # witness is not

    def test_truncate_detected_by_witness(self):
        ls = lines(self.log)[:-2]
        self.assertIsNone(first_broken_record(ls))
        self.assertEqual(first_broken_record(ls, witness(self.log), WKEY), 5)

    def test_cli_contract(self):
        env = dict(os.environ, SECRETS_DIR=self.tmp.name)
        pathlib.Path(self.tmp.name, "witness.key").write_text(WKEY.hex())
        ok = subprocess.run([sys.executable, str(SRC / "verify_chain.py"), str(self.log.path)], capture_output=True, text=True, env=env)
        self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "OK"))
        ls = lines(self.log)
        r = json.loads(ls[4]); r["actor"] = "x"; ls[4] = json.dumps(r)
        self.log.path.write_text("\n".join(ls) + "\n")
        bad = subprocess.run([sys.executable, str(SRC / "verify_chain.py"), str(self.log.path)], capture_output=True, text=True, env=env)
        self.assertEqual((bad.returncode, bad.stdout.strip()), (1, "BROKEN at record 5"))

    def test_fail_closed(self):
        from audit import AuditUnavailable
        self.log.failing = True
        with self.assertRaises(AuditUnavailable):
            self.log.append(case_id="C9", action="x")


if __name__ == "__main__":
    unittest.main()
