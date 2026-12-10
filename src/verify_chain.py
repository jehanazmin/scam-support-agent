"""Checks the hash chain of an audit log file (contract from docs/interfaces.md):

    python verify_chain.py <audit.jsonl>
        exit code 0 and "OK"                            the chain is intact
        exit code 1 and "BROKEN at record <number>"     the first record that does not check out (counting from 1)

1. The chain: every record has the fixed fields, prev_hash links to the record before it (64 zeros first), and
   hash is SHA-256 of the record without "hash" (sorted keys, compact separators, UTF-8).
2. The keyed witness (if found): <file>.witness, or AUDIT_WITNESS, checked with secrets/witness.key. This detects
   a record that was edited and then re-hashed along with everything after it, and records removed from the end.
   Use --no-witness to check the chain alone (for example on a copy received from someone without the key)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from audit import check_chain, check_witness          # noqa: E402


def first_broken_record(lines, witness_lines=None, wkey=None):
    records = []
    for i, line in enumerate(lines, 1):
        try:
            rec = json.loads(line)
        except ValueError:
            return i
        if not isinstance(rec, dict):
            return i
        records.append(rec)
    broken = check_chain(records)
    if broken is None and witness_lines is not None and wkey:
        broken = check_witness(records, witness_lines, wkey)
    return broken


def _witness_for(path):
    from service import setting
    cand = [pathlib.Path(setting("AUDIT_WITNESS", "")) if setting("AUDIT_WITNESS", "") else None,
            pathlib.Path(str(path) + ".witness")]
    for c in cand:
        if c and c.is_file():
            keyfile = pathlib.Path(setting("SECRETS_DIR", str(pathlib.Path(__file__).resolve().parent.parent / "secrets"))) / "witness.key"
            if keyfile.is_file():
                return [x for x in c.read_text(encoding="utf-8").splitlines() if x.strip()], bytes.fromhex(keyfile.read_text().strip())
    return None, None


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit("usage: python verify_chain.py <audit.jsonl> [--no-witness]")
    with open(args[0], encoding="utf-8") as f:
        lines = [line for line in f.read().splitlines() if line.strip()]
    wl, wk = (None, None) if "--no-witness" in sys.argv else _witness_for(args[0])
    broken = first_broken_record(lines, wl, wk)
    print("OK" if broken is None else f"BROKEN at record {broken}")
    sys.exit(0 if broken is None else 1)
