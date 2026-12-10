"""Privacy helpers (FR-24, NFR-04).
- tokens: keyed HMAC tokens replace personal identifiers in the audit log. The key that re-identifies them lives in
  secrets/ (outside the log, never committed). Re-identification = recompute the token for a candidate value.
- redact(): removes personal data from text before it goes to the model or into a log."""
import hashlib
import hmac
import os
import pathlib
import re
import secrets
import threading

from service import setting

ROOT = pathlib.Path(__file__).resolve().parent.parent
_lock = threading.Lock()
_keys = {}


def key(name):
    """Loads (or creates once) a 32-byte key in the secrets folder. Separate keys for tokens and the audit witness."""
    with _lock:
        if name in _keys:
            return _keys[name]
        folder = pathlib.Path(setting("SECRETS_DIR", str(ROOT / "secrets")))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{name}.key"
        if not path.exists():
            path.write_text(secrets.token_hex(32), encoding="utf-8")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        _keys[name] = bytes.fromhex(path.read_text(encoding="utf-8").strip())
        return _keys[name]


def token(value, kind="id"):
    """tok_<kind>_<12 hex>: stable for the same value, meaningless without the key."""
    if value is None or value == "":
        return None
    digest = hmac.new(key("reid"), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()[:12]
    return f"tok_{kind}_{digest}"


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+?6?0)[\s-]?1\d[\s-]?\d{3,4}[\s-]?\d{4}")
LONGNUM = re.compile(r"\b\d{9,19}\b")                  # account / card / IC-like numbers
IC = re.compile(r"\b\d{6}-\d{2}-\d{4}\b")              # Malaysian IC format
OTP = re.compile(r"\b\d{6}\b")


def redact(text):
    """Text safe to send to a model provider or write to a log: no emails, phones, ICs, long numbers or codes."""
    text = IC.sub("[IC]", text)
    text = EMAIL.sub("[EMAIL]", text)
    text = PHONE.sub("[PHONE]", text)
    text = LONGNUM.sub("[NUMBER]", text)
    text = OTP.sub("[CODE]", text)
    return text


def text_ref(text):
    """Reference to a customer message without storing it: keyed hash + length."""
    return {"ref": token(text, "msg"), "chars": len(text)}
