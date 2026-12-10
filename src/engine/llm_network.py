import json
import ssl
import urllib.request
import urllib.error
from typing import Dict, Any, Tuple, Optional

def get_ssl_context() -> ssl.SSLContext:
    """Returns a robust SSL context that works across Windows, Linux, and corporate proxies."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()

def detect_provider(key: str, requested: str = "auto") -> str:
    """Detects provider by key shape or explicit choice."""
    if requested and requested.lower() not in ("auto", "none", ""):
        return requested.lower()
    k = (key or "").strip()
    if k.startswith("sk-or-"):
        return "openrouter"
    if k.startswith("sk-ant-"):
        return "anthropic"
    if k.startswith("gsk_"):
        return "groq"
    if k.startswith("sk-") and len(k) <= 36:
        return "deepseek"
    if k.startswith("sk-"):
        return "openai"
    if k.startswith("AIza"):
        return "gemini"
    if len(k) == 32:
        return "deepseek"
    return "deepseek"

def execute_llm_request(url: str, payload: dict, headers: dict, timeout: int = 40) -> dict:
    """
    Executes an HTTPS POST request to an LLM provider endpoint.
    Extracts explicit error descriptions from HTTPError response bodies.
    """
    headers = dict(headers)
    if "User-Agent" not in headers:
        headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RigMind/2.0"
    if "Content-Type" not in headers:
        headers["Content-Type"] = "application/json"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    ctx = get_ssl_context()

    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        err_msg = body
        try:
            parsed = json.loads(body)
            if "error" in parsed:
                err_val = parsed["error"]
                if isinstance(err_val, dict):
                    err_msg = err_val.get("message", body)
                elif isinstance(err_val, str):
                    err_msg = err_val
            elif "message" in parsed:
                err_msg = parsed["message"]
        except Exception:
            pass

        # Friendly interpretations for common oilfield users
        if e.code == 401:
            friendly = f"HTTP 401 (Autenticación fallida): Clave no válida o revocada. {err_msg}"
        elif e.code == 402 or "insufficient" in err_msg.lower() or "quota" in err_msg.lower():
            friendly = f"HTTP 402 (Saldo insuficiente): La cuenta no tiene créditos disponibles. Recargue saldo en la plataforma del proveedor. {err_msg}"
        elif e.code == 429:
            friendly = f"HTTP 429 (Límite de tasa excedido): Demasiadas solicitudes por minuto. {err_msg}"
        else:
            friendly = f"HTTP {e.code}: {err_msg}"

        raise RuntimeError(friendly)
    except urllib.error.URLError as e:
        raise RuntimeError(f"Error de red o conexión: {str(e.reason)}")
    except Exception as e:
        raise RuntimeError(f"Error inesperado de comunicación: {str(e)}")

_GROQ_MODEL_CACHE: Dict[str, str] = {}

_GROQ_PREFERRED_MODELS = (
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
    "llama-3.1-8b-instant",
    "gemma2-9b-it",
)


def _fetch_groq_chat_models(api_key: str) -> list:
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/models",
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RigMind/2.0",
        },
    )
    with urllib.request.urlopen(req, context=get_ssl_context(), timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    raw_ids = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    chat_ids = [
        mid for mid in raw_ids
        if not any(bad in mid.lower() for bad in ("whisper", "tts", "guard", "safeguard", "distil"))
    ]
    ordered = [m for m in _GROQ_PREFERRED_MODELS if m in chat_ids]
    for m in chat_ids:
        if m not in ordered:
            ordered.append(m)
    return ordered


def execute_groq_chat(api_key: str, payload: dict, timeout: int = 40) -> Tuple[dict, str]:
    """Executes a Groq chat completion with automatic fallback to accessible models on HTTP 404."""
    k = api_key.strip()
    cache_key = k[:12]
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {k}"}
    first_model = _GROQ_MODEL_CACHE.get(cache_key) or payload.get("model") or "llama-3.3-70b-versatile"
    try:
        p = dict(payload, model=first_model)
        return execute_llm_request(url, p, headers, timeout=timeout), first_model
    except RuntimeError as first_err:
        msg = str(first_err).lower()
        if "404" not in msg and "does not exist" not in msg and "model" not in msg:
            raise
        candidates = [m for m in _fetch_groq_chat_models(k) if m != first_model]
        last_err: Exception = first_err
        for cand in candidates[:4]:
            try:
                p = dict(payload, model=cand)
                res = execute_llm_request(url, p, headers, timeout=timeout)
                _GROQ_MODEL_CACHE[cache_key] = cand
                return res, cand
            except RuntimeError as e:
                last_err = e
                continue
        raise last_err


_OPENROUTER_MODELS = (
    "deepseek/deepseek-chat",
    "openai/gpt-4o-mini",
    "openrouter/free",
)


def execute_openrouter_chat(api_key: str, payload: dict, timeout: int = 45) -> Tuple[dict, str]:
    """Executes an OpenRouter chat completion with automatic fallback to openrouter/free on credit/rate limits."""
    k = api_key.strip()
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {k}",
        "HTTP-Referer": "https://rigmind.onrender.com",
        "X-Title": "RigMind",
    }
    models = list(_OPENROUTER_MODELS)
    req_model = payload.get("model")
    if req_model and req_model not in models:
        models.insert(0, req_model)
    last_err: Exception = RuntimeError("OpenRouter sin respuesta")
    for m in models:
        try:
            p = dict(payload, model=m)
            return execute_llm_request(url, p, headers, timeout=timeout), m
        except RuntimeError as e:
            last_err = e
            msg = str(e).lower()
            # On insufficient credits (402), model unavailable (404), or rate limit (429), try next fallback (incl. :free)
            if any(code in msg for code in ("402", "404", "429", "insufficient", "quota", "credit")):
                continue
            raise
    raise last_err


def test_ai_provider_connection(api_key: str, provider: str = "auto") -> Dict[str, Any]:
    """
    Probes an LLM provider with a fast 1-token request to verify connectivity and credentials.
    """
    if not api_key or not api_key.strip():
        return {"success": False, "error": "La clave de API está vacía."}

    k = api_key.strip()
    prov = detect_provider(k, requested=provider)

    try:
        if prov == "deepseek":
            url = "https://api.deepseek.com/chat/completions"
            headers = {"Authorization": f"Bearer {k}"}
            payload = {
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1
            }
            res = execute_llm_request(url, payload, headers, timeout=12)
            return {"success": True, "provider": "deepseek", "model": "deepseek-chat", "message": "Conexión exitosa con DeepSeek (V3)"}

        elif prov == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {k}"}
            payload = {
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1
            }
            res = execute_llm_request(url, payload, headers, timeout=12)
            return {"success": True, "provider": "openai", "model": "gpt-4o-mini", "message": "Conexión exitosa con OpenAI (GPT-4o-mini)"}

        elif prov == "groq":
            payload = {
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1
            }
            res, used_model = execute_groq_chat(k, payload, timeout=12)
            return {"success": True, "provider": "groq", "model": used_model, "message": f"Conexión exitosa con Groq ({used_model})"}

        elif prov == "openrouter":
            payload = {
                "model": "deepseek/deepseek-chat",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1
            }
            res, used_model = execute_openrouter_chat(k, payload, timeout=14)
            return {"success": True, "provider": "openrouter", "model": used_model, "message": f"Conexión exitosa con OpenRouter ({used_model})"}

        elif prov == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": k,
                "anthropic-version": "2023-06-01"
            }
            payload = {
                "model": "claude-3-5-haiku-20241022",
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 1
            }
            res = execute_llm_request(url, payload, headers, timeout=12)
            return {"success": True, "provider": "anthropic", "model": "claude-3-5-haiku", "message": "Conexión exitosa con Anthropic (Claude 3.5)"}

        elif prov == "gemini":
            # Gemini models probe
            url = f"https://generativelanguage.googleapis.com/v1beta/models?key={k}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 RigMind/2.0"})
            ctx = get_ssl_context()
            with urllib.request.urlopen(req, context=ctx, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if "models" in data:
                    return {"success": True, "provider": "gemini", "model": "gemini-2.0-flash", "message": "Conexión exitosa con Google Gemini"}
            return {"success": True, "provider": "gemini", "model": "gemini-2.0-flash", "message": "Conexión exitosa con Google Gemini"}

        else:
            return {"success": False, "error": f"Proveedor desconocido: '{prov}'"}

    except Exception as e:
        return {"success": False, "provider": prov, "error": str(e)}
