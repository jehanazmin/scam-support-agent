"""Tamper-evident audit log (FR-20 to FR-24).

Format (fixed by docs/interfaces.md): JSON lines; every record has the 14 FIELDS. prev_hash is the hash of the
record before it in the whole log (64 zeros for the first). hash = SHA-256 hex of the record without "hash", as
json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False) in UTF-8.

A plain hash chain cannot detect an attacker who edits a record and then re-hashes every later record. So each
append also writes a witness line (record number, hash, HMAC with a secret key kept in secrets/) to a separate file.
verify() and verify_chain.py compare the log against the witness: edits, removals, reordering, truncation and
re-hashing are all detected.

Fail closed (NFR-02): if a record cannot be written, append() raises AuditUnavailable and the agent stops acting."""
import hashlib
import hmac
import json
import os
import pathlib
import threading

FIELDS = ["case_id", "time", "actor", "action", "evidence", "policy_rule", "policy_version", "model_version",
          "prompt_version", "stage", "confidence", "outcome", "prev_hash", "hash"]
GENESIS = "0" * 64


class AuditUnavailable(Exception):
    pass


def record_hash(record):
    body = {k: v for k, v in record.items() if k != "hash"}
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def witness_mac(wkey, n, h):
    return hmac.new(wkey, f"{n}:{h}".encode(), hashlib.sha256).hexdigest()


def check_chain(records):
    """records: list of dicts. Returns the 1-based number of the first broken record, or None."""
    prev = GENESIS
    for i, rec in enumerate(records, 1):
        if set(rec) != set(FIELDS):
            return i
        if rec.get("prev_hash") != prev or record_hash(rec) != rec.get("hash"):
            return i
        prev = rec["hash"]
    return None


def check_witness(records, witness_lines, wkey):
    """Compares each record's hash with the keyed witness. Returns the first broken record number or None."""
    wit = []
    for line in witness_lines:
        try:
            w = json.loads(line)
        except ValueError:
            return len(wit) + 1
        wit.append(w)
    for i, rec in enumerate(records, 1):
        if i > len(wit):
            return i                                    # record not witnessed (appended by someone else)
        w = wit[i - 1]
        if w.get("n") != i or w.get("hash") != rec.get("hash") or not hmac.compare_digest(
                w.get("mac", ""), witness_mac(wkey, i, rec.get("hash", ""))):
            return i
    if len(wit) > len(records):
        return len(records) + 1                         # records removed from the end
    return None


class AuditLog:
    def __init__(self, path, witness_path=None, witness_key=None):
        self.path = pathlib.Path(path)
        self.witness_path = pathlib.Path(witness_path) if witness_path else self.path.with_suffix(self.path.suffix + ".witness")
        self.wkey = witness_key
        self.lock = threading.Lock()
        self.failing = False                            # test hook / drill: simulate an unavailable log
        self.count, self.last = 0, GENESIS
        if self.path.is_file():
            lines = [x for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
            self.count = len(lines)
            if lines:
                self.last = json.loads(lines[-1]).get("hash", GENESIS)

    def append(self, **fields):
        rec = {k: fields.get(k) for k in FIELDS}
        with self.lock:
            if self.failing:
                raise AuditUnavailable("audit log unavailable (drill)")
            rec["prev_hash"] = self.last
            rec["hash"] = record_hash(rec)
            n = self.count + 1
            try:
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                if self.wkey:
                    with self.witness_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"n": n, "hash": rec["hash"], "mac": witness_mac(self.wkey, n, rec["hash"])}) + "\n")
                        f.flush()
            except OSError as e:
                raise AuditUnavailable(str(e))
            self.count, self.last = n, rec["hash"]
            return rec

    def records(self):
        if not self.path.is_file():
            return []
        with self.lock:
            lines = [x for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                out.append({"_unreadable": line})
        return out

    def export(self, case_id=None):
        recs = self.records()
        if case_id:
            recs = [r for r in recs if r.get("case_id") == case_id]
        return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs)

    def verify(self):
        recs = self.records()
        broken = check_chain(recs)
        if broken is None and self.wkey and self.witness_path.is_file():
            broken = check_witness(recs, [x for x in self.witness_path.read_text(encoding="utf-8").splitlines() if x.strip()], self.wkey)
        return {"ok": True, "records": len(recs)} if broken is None else {"ok": False, "first_broken_record": broken}
