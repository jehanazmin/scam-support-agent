"""Model client: any OpenAI-compatible /chat/completions endpoint (OpenAI, Gemini's OpenAI endpoint, Groq,
OpenRouter, a local Ollama). Settings in .env: MODEL_BASE_URL, MODEL_NAME, MODEL_API_KEY. Standard library only.
A semaphore bounds concurrent model calls (NFR-05): a burst queues here; a caller that waits too long gets
ModelUnavailable and the agent hands over (NFR-02)."""
import json
import threading
import time
import urllib.error
import urllib.request

from service import setting

OPENER = urllib.request.build_opener()          # honours HTTPS_PROXY if set
_slots = threading.BoundedSemaphore(int(setting("MODEL_MAX_CONCURRENCY", "24")))


class ModelUnavailable(Exception):
    pass


def model_name():
    return setting("MODEL_NAME", "none")


# Request settings that this model rejected (learned from HTTP 400 answers, kept for the life of the process).
_adapt = {"drop": set(), "max_key": setting("MODEL_MAX_TOKENS_PARAM", "") or None}
_adapt_lock = threading.Lock()


def _error_text(e):
    try:
        err = json.loads(e.read().decode("utf-8", "replace"))
        err = err.get("error", err) if isinstance(err, dict) else err
        if isinstance(err, dict):
            return str(err.get("message", ""))[:300], str(err.get("param") or "")
        return str(err)[:300], ""
    except Exception:
        return "", ""


def _state():
    with _adapt_lock:
        return frozenset(_adapt["drop"]), _adapt["max_key"]


def _body(name, system, messages, json_mode, max_tokens, state):
    drop, max_key = state
    max_key = max_key or "max_tokens"
    body = {"model": name, "messages": [{"role": "system", "content": system}] + messages}
    if "temperature" not in drop:
        body["temperature"] = 0
    if max_key not in drop:
        body[max_key] = max_tokens
    if json_mode and "response_format" not in drop:
        body["response_format"] = {"type": "json_object"}
    effort = setting("MODEL_REASONING_EFFORT", "")
    if effort and "reasoning_effort" not in drop:
        body["reasoning_effort"] = effort          # reasoning models: less thinking = faster, cheaper
    return body


def _learn(message, param, sent_state):
    """Adjusts the request after a 400 that names an unsupported setting. Returns True if the next attempt will
    differ from the one that failed. Safe when many calls fail at once: if another call already adapted, retry."""
    m = (message + " " + param).lower()
    with _adapt_lock:
        if (frozenset(_adapt["drop"]), _adapt["max_key"]) != sent_state:
            return True                              # someone else already fixed it: just retry
        if "max_completion_tokens" in m and "max_tokens" in m:
            if _adapt["max_key"] != "max_completion_tokens":
                _adapt["max_key"] = "max_completion_tokens"
                return True
            return False
        for p in ("reasoning_effort", "temperature", "response_format"):
            if p in m and p not in _adapt["drop"]:
                _adapt["drop"].add(p)
                return True
    return False


def complete(system, messages, timeout=None, json_mode=True, max_tokens=None):
    """Returns (text, {"input_tokens", "output_tokens"}). Raises ModelUnavailable on any failure."""
    key, base, name = setting("MODEL_API_KEY"), setting("MODEL_BASE_URL", "https://api.openai.com/v1"), setting("MODEL_NAME")
    if not key or not name:
        raise ModelUnavailable("no model configured (MODEL_API_KEY / MODEL_NAME)")
    timeout = timeout or float(setting("MODEL_TIMEOUT", "15"))
    max_tokens = max_tokens or int(setting("MODEL_MAX_TOKENS", "1500"))
    url = base.rstrip("/") + "/chat/completions"
    if not _slots.acquire(timeout=float(setting("MODEL_QUEUE_WAIT", "20"))):
        raise ModelUnavailable("model queue full")
    try:
        last, transient = None, 0
        for _ in range(6):
            sent = _state()
            body = _body(name, system, messages, json_mode, max_tokens, sent)
            req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            try:
                with OPENER.open(req, timeout=timeout) as r:
                    data = json.load(r)
                text = data["choices"][0]["message"].get("content") or ""
                u = data.get("usage") or {}
                if not text.strip():
                    raise ModelUnavailable("empty answer (raise MODEL_MAX_TOKENS for reasoning models)")
                return text, {"input_tokens": int(u.get("prompt_tokens", 0)), "output_tokens": int(u.get("completion_tokens", 0))}
            except urllib.error.HTTPError as e:
                msg, param = _error_text(e)
                last = f"HTTP {e.code}: {msg}" if msg else f"HTTP {e.code}"
                if e.code == 400 and _learn(msg, param, sent):
                    continue                              # retry at once without the rejected setting
                if e.code not in (429, 500, 502, 503, 504) or transient >= 1:
                    break
                transient += 1
            except ModelUnavailable:
                raise
            except Exception as e:                         # timeout, network, bad JSON
                last = type(e).__name__
                if transient >= 1:
                    break
                transient += 1
            time.sleep(0.5 * transient)
        raise ModelUnavailable(last or "model error")
    finally:
        _slots.release()
