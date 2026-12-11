"""
llm.py — بوابة الاتصال بالنموذج اللغوي (مشتركة بين كل الـ Agents)
المسؤولية:
  1) إرسال الطلب إلى Ollama أو نموذج سحابي حسب config.py
  2) استخراج JSON حتى لو النموذج لف الرد بكلام زائد أو علامات ```
  3) الـ Fallback: لو فشل أي شيء نرجع None بدل ما نرمي خطأ،
     وكل Agent عنده بديل بالقواعد البسيطة، فالسيرفر مايقعش أبداً.
"""
import json
import re
import time
import requests
import config

_down_until = 0.0   # لو النموذج مش شغال نتجنب إعادة المحاولة لفترة قصيرة


def _call(messages: list[dict], json_mode: bool) -> str:
    """نداء واحد خام للنموذج (قد يرمي استثناء، والمعالجة في الدوال تحت)."""
    if config.LLM_PROVIDER == "ollama":
        payload = {"model": config.OLLAMA_MODEL, "messages": messages, "stream": False}
        if json_mode:
            payload["format"] = "json"
        r = requests.post(f"{config.OLLAMA_URL}/api/chat", json=payload, timeout=config.LLM_TIMEOUT)
        r.raise_for_status()
        return r.json()["message"]["content"]
    if config.LLM_PROVIDER == "openai_compatible":
        payload = {"model": config.CLOUD_MODEL, "messages": messages}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        r = requests.post(f"{config.CLOUD_BASE_URL}/chat/completions", json=payload, timeout=config.LLM_TIMEOUT,
                          headers={"Authorization": f"Bearer {config.CLOUD_API_KEY}"})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    raise RuntimeError("LLM disabled")


def _safe(messages, json_mode):
    """يرجع النص أو None، ويفعّل فترة الراحة لو الاتصال فشل."""
    global _down_until
    if config.LLM_PROVIDER == "none" or time.time() < _down_until:
        return None
    try:
        return _call(messages, json_mode)
    except Exception as e:
        print("[LLM ERROR]:", repr(e))
        if hasattr(e, "response") and e.response is not None:
            print("[LLM BODY]:", e.response.text)
        _down_until = time.time() + config.LLM_COOLDOWN
        return None


def extract_json(text: str):
    """يحاول تحويل رد النموذج إلى dict بعدة طرق (Fallback لفشل JSON)."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def ask_json(system: str, user: str):
    """يرجع dict أو None. المحاولة الثانية تذكّر النموذج بصيغة JSON."""
    msgs = [{"role": "system", "content": system + "\nReturn ONLY valid JSON, no extra text."},
            {"role": "user", "content": user}]
    for _ in range(2):
        data = extract_json(_safe(msgs, True))
        if data is not None:
            return data
        msgs.append({"role": "user", "content": "Your last reply was not valid JSON. Reply with JSON only."})
    return None


def ask_text(system: str, history: list[dict], user: str):
    """رد نصي حر (للشات). يرجع None عند الفشل."""
    msgs = [{"role": "system", "content": system}] + history[-8:] + [{"role": "user", "content": user}]
    out = _safe(msgs, False)
    return out.strip() if out else None


def is_available() -> bool:
    """فحص سريع لحالة النموذج (يظهر في شريط الحالة بالواجهة)."""
    if config.LLM_PROVIDER == "none":
        return False
    if config.LLM_PROVIDER == "ollama":
        try:
            return requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=2).ok
        except Exception:
            return False
    return bool(config.CLOUD_API_KEY)