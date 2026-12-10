"""Checks the model settings in .env with one small request.   python scripts\\check_model.py
Prints the model's answer and the time taken, or the exact error the provider returned (never the key)."""
import pathlib
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
import model     # noqa: E402
import nlu       # noqa: E402

print("model:", model.setting("MODEL_NAME"), "at", model.setting("MODEL_BASE_URL"))
t = time.time()
try:
    out, usage = nlu.understand("Tolong, pegawai bank call suruh saya transfer RM450, masih pending!", [])
    print(f"OK in {time.time() - t:.1f}s  tokens={usage}  request settings dropped={sorted(model._adapt['drop'])} max_key={model._adapt['max_key']}")
    print({k: out[k] for k in ("language", "intent", "case_type", "case_type_confidence", "amount_mentioned", "payment_state", "impersonation", "pressure")})
except model.ModelUnavailable as e:
    print(f"FAILED after {time.time() - t:.1f}s: {e}")
    sys.exit(1)
